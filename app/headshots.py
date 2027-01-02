"""Headshots: the player's own photos as portraits of the players of a custom roster (ROSTERS mode, the picture on a player's card).

A roster gives every player the number of a portrait (cPbu.artid) and says whether he has one (hasportrait); both proven in-game. The
game has thousands of portraits that no player uses: a photo takes the place of one of them in the game's second folder
(app.scorebug_page), and the player gets its number as a pending edit of the roster. After the roster is saved the folder is made again.
Each has its own folder, <home>/custom/headshots/<name> <id>/: photo.png, portrait.png (512 x 340), headshot.json. They stay when a photo
is taken off a player: another saved roster may still use the number.
Registered in QML as `Heads`; pictures are image://heads/<number>/<stamp> and image://heads/edit/<count>."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQml import QQmlImageProviderBase
from PySide6.QtQuick import QQuickImageProvider

from app import customs, headart as HA
from nhl27core import faceoff as FO, media as MD, store, tdb
from nhl27core.container import read_slot
from nhl27core.gamefiles import gamefolder as GF

FILE, PHOTO, PORTRAIT = "headshot.json", "photo.png", "portrait.png"
WHAT = {"number": 0, "pid": 0, "name": "", "size": 0.0, "x": 0.0, "y": 0.0, "cut": True, "was": [0, 0]}
ADDED = range(40000, 50000)     # numbers other mods add to the game (portrait packs, pictures of a save editor): a franchise may use them


def free_number(faces, taken) -> int:
    """The highest portrait of the game itself that nobody in `taken` has; 0 = none."""
    return max((n for n in set(faces) - set(taken) if 0 < n < 65535 and n not in ADDED), default=0)


PHOTOS = (".png", ".jpg", ".jpeg", ".webp")


def words(name) -> str:
    """A name as it is compared: no accents, capitals or punctuation."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", MD.plain(name)).split())


def match(files, players) -> tuple[list, list[str], list[str]]:
    """([(file, player)], files without a player, files that fit several players). A file is called like its player, "First Last.png";
    the player's ID may follow or stand alone, and decides between two players with one name."""
    by_name, by_pid = {}, {p.pid: p for p in players}
    for p in players:
        by_name.setdefault(words(p.name), []).append(p)
    found, none, several = {}, [], []
    for f in files:
        name, _, last = words(f.stem).rpartition(" ")
        p = by_pid.get(int(last)) if last.isdigit() and len(last) < 10 else None
        if p and name in ("", words(p.name)):
            found[p.pid] = (f, p)
            continue
        fits = by_name.get(words(f.stem)) or (by_name.get(name) if last.isdigit() else None) or []
        if len(fits) == 1:
            found.setdefault(fits[0].pid, (f, fits[0]))
        else:
            (several if fits else none).append(f.stem)
    return list(found.values()), none, several


class HeadPictures(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQmlImageProviderBase.ImageType.Image)
        self.files, self.edit = {}, QImage()

    def requestImage(self, name, size, wanted):
        kind = name.partition("/")[0]
        im = self.edit if kind == "edit" else QImage(str(self.files.get(int(kind), ""))) if kind.isdigit() else QImage()
        if im.isNull():
            return im
        size.setWidth(im.width())
        size.setHeight(im.height())
        if 0 < wanted.width() < im.width():
            im = im.scaled(QSize(wanted.width(), max(1, wanted.height())), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return im


class HeadshotBoard(QObject):
    changed = Signal()
    _done = Signal(object)

    def __init__(self, backend, rosters, scorebug):
        super().__init__()
        self.b, self.r, self.sb, self.picture = backend, rosters, scorebug, HeadPictures()
        self._busy, self._msg, self._shown = "", "", 0
        self._all: dict[int, dict] = {}                      # number -> headshot.json with "dir"
        self._pid, self._photo, self._cut = -1, QImage(), None          # the player being worked on; _cut: None = not tried, empty = not a plain backdrop
        self._state = None, ""
        self._import = {"busy": "", "msg": "", "ok": True, "left": ""}
        self._load()
        self._later_write = QTimer(self, singleShot=True, interval=400)
        self._later_write.timeout.connect(self._write)
        self._done.connect(lambda f: f())
        scorebug.heads, MD.own_face = self, self.url
        rosters.saved.connect(self._roster_saved)
        rosters.cardChanged.connect(self.changed)
        scorebug.changed.connect(self.changed)

    # ------------------------------------------------------------ folders
    def _dir(self) -> Path:
        return customs.place(self.b.home, "headshots")

    def _load(self):
        self._all = {}
        for f in sorted(self._dir().glob(f"*/{FILE}")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                d = {k: d[k] if isinstance(d.get(k), (int, float) if isinstance(v, float) else type(v)) else v for k, v in WHAT.items()}
            except (OSError, ValueError, AttributeError):
                continue
            if 0 < d["number"] < 65535 and (f.parent / PORTRAIT).is_file():
                self._all[d["number"]] = {**d, "dir": f.parent}
        self._files()

    def _files(self):
        self.picture.files = {n: d["dir"] / PORTRAIT for n, d in self._all.items()}

    def url(self, number) -> str:
        d = self._all.get(number)
        try:
            return f"image://heads/{number}/{(d['dir'] / PORTRAIT).stat().st_mtime_ns}" if d else ""
        except OSError:
            return ""

    # ------------------------------------------------------------ for the game folder (app.scorebug_page)
    def pictures(self) -> dict[str, bytes]:
        self.flush()
        out = {}
        for n, d in self._all.items():
            im = QImage(str(d["dir"] / PORTRAIT))
            if (im.width(), im.height()) == HA.SIZE:
                out[f"common/playerportraits/p{n}"] = HA.pixels(im)
        return out

    def state(self) -> str:
        """Which headshots there are now; "" = none."""
        self.flush()
        return self._hash()

    def _hash(self) -> str:
        at = tuple((n, self.url(n)) for n in sorted(self._all))
        if at != self._state[0]:
            h = hashlib.sha1()
            for n, _ in at:
                f = self._all[n]["dir"] / PORTRAIT
                h.update(f"{n}".encode() + (f.read_bytes() if f.is_file() else b""))
            self._state = at, h.hexdigest()
        return self._state[1] if self._all else ""

    def _in_game(self) -> bool:
        made = GF.state(self.sb.folder())
        return bool(made and not made["old"]) and self.b.home.settings().get("heads_made", "") == self._hash()

    def _roster_saved(self):
        if self._all and not self._in_game():
            self.toGame()

    @Slot()
    def toGame(self):
        self.sb.again(self.changed.emit)

    # ------------------------------------------------------------ the picture of one player
    def _player(self):
        return self.r._player(self._pid)

    def _now(self, p) -> tuple[int, int]:
        ed = self.r._edits.get(p.pid, {})
        return tuple(ed.get(k, v) for k, v in zip(("cPbu.rnOl", "cPbu.LcvS"), self.r.portrait(p)))

    def _mine(self) -> dict | None:
        """The headshot this player has now."""
        p = self._player()
        if p is None:
            return None
        art, has = self._now(p)
        return self._all.get(art) if has else None

    @Slot(int)
    def open(self, pid):
        self.flush()
        self._pid, self._msg, self._photo, self._cut = pid, "", QImage(), None
        d = self._mine()
        if d:
            self._photo = HA.read(d["dir"] / PHOTO)
            self._show()
        self.changed.emit()

    @Slot()
    def close(self):
        self.flush()
        self._pid, self._photo, self._cut = -1, QImage(), None
        self.changed.emit()

    def _image(self, d) -> QImage:
        """What is drawn: the photo, or the photo without its backdrop."""
        if HA.clear(self._photo) or not d["cut"]:
            return self._photo
        if self._cut is None:
            got = HA.cut(self._photo)
            self._cut = got if got.isNull() else HA.soften(got)
        return self._photo if self._cut.isNull() else self._cut

    def _show(self):
        d = self._mine()
        if d and not self._photo.isNull():
            self.picture.edit = HA.draw(self._image(d), d["size"], d["x"], d["y"], 2)
            self._shown += 1

    def _write(self):
        d = self._mine()
        if d and not self._photo.isNull():
            HA.draw(self._image(d), d["size"], d["x"], d["y"]).save(str(d["dir"] / PORTRAIT))
            store.atomic_write_json(d["dir"] / FILE, {k: d[k] for k in WHAT})
            self.r.cardChanged.emit()

    def flush(self):
        if self._later_write.isActive():
            self._later_write.stop()
            self._write()

    def _numbers(self) -> set[int]:
        """Every portrait number a player of any roster here has."""
        used = set()
        for x in self.r._lib:
            if x["locked"] or not x["path"]:
                continue
            try:
                t = tdb.TDB(read_slot(Path(x["path"])).dec).table("cPbu")
                used |= {t.get(i, "rnOl") for i in range(t.cur_records)}
            except (OSError, ValueError, LookupError):
                continue
        return used

    @Slot(str)
    def choose(self, url):
        """A photo for the player: cut out, placed, and his portrait from now on."""
        p, path = self._player(), Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)
        if p is None or self._busy or self._import["busy"]:
            return
        photo = HA.read(path)
        if photo.isNull():
            self._say("THIS PICTURE CAN'T BE READ OR IS TOO SMALL")
            return
        old, pid, name = self._mine(), p.pid, p.name
        had = old or next((d for d in self._all.values() if (d["pid"], d["name"]) == (pid, name)), None)
        now = self._now(p)
        self._busy, self._msg = "CUTTING OUT…", ""
        self.changed.emit()

        def work():
            cut = None if HA.clear(photo) else HA.cut(photo)
            if cut is not None and not cut.isNull():
                cut = HA.soften(cut)
            base = photo if cut is None or cut.isNull() else cut
            number = had["number"] if had else free_number(MD.faces(), self._numbers() | set(self._all))
            return cut, HA.auto(base), number

        def after(got):
            cut, (size, x, y), number = got
            self._busy = ""
            if self._pid != pid or self._player() is None:
                return self.changed.emit()
            if not number:
                return self._say("NO FREE PICTURE IN THE GAME")
            folder = had["dir"] if had else customs.make(self._dir(), f"{name} {pid}")
            photo.save(str(folder / PHOTO))
            was = had["was"] if had else list(now)
            self._photo, self._cut = photo, cut
            self._all[number] = {"number": number, "pid": pid, "name": name, "size": size, "x": x, "y": y, "cut": True, "was": was, "dir": folder}
            self._files()
            self.r.set_portrait(pid, number, 1)
            self._write()
            self._show()
            self._say("")
        self._run(work, after)

    @Slot(str)
    def importFolder(self, url):
        """Every photo of a folder for the player it is called after; pending edits of the open roster, like one photo."""
        ro, folder, im = self.r._r, Path(QUrl(url).toLocalFile() if url.startswith("file:") else url), self._import
        if ro is None or self._busy or im["busy"]:
            return
        self.flush()
        im.update(busy="READING…", msg="", left="")
        self.changed.emit()

        def step(text):
            im["busy"] = text
            self.changed.emit()

        def work():
            files = sorted((f for f in folder.iterdir() if f.suffix.lower() in PHOTOS and f.is_file()), key=lambda f: f.name.lower())
            found, none, several = match(files, ro.players)
            bad, got, mine = [], [], {(d["pid"], d["name"]): d for d in self._all.values()}
            taken = self._numbers() | set(self._all)
            for n, (f, p) in enumerate(found, 1):
                if self.r._r is not ro:
                    break
                self._done.emit(lambda n=n: step(f"PHOTO {n} OF {len(found)}"))
                photo, had = HA.read(f), mine.get((p.pid, p.name))
                number = 0 if photo.isNull() else had["number"] if had else free_number(MD.faces(), taken)
                if not number:
                    bad.append(f.stem)
                    continue
                taken.add(number)
                cut = QImage() if HA.clear(photo) else HA.cut(photo)
                base = photo if cut.isNull() else HA.soften(cut)
                size, x, y = HA.auto(base)
                at = had["dir"] if had else customs.make(self._dir(), f"{p.name} {p.pid}")
                photo.save(str(at / PHOTO))
                HA.draw(base, size, x, y).save(str(at / PORTRAIT))
                got.append((p, {"number": number, "pid": p.pid, "name": p.name, "size": size, "x": x, "y": y, "cut": True, "dir": at}, had))
            return len(files), got, none, several, bad

        def after(res):
            count, got, none, several, bad = res
            im["busy"] = ""
            if self.r._r is not ro:                          # another roster is open now: nothing of it stays
                for _, d, had in got:
                    if not had:
                        customs.remove(d["dir"])
                im.update(ok=False, msg="ANOTHER ROSTER WAS OPENED: NOTHING IMPORTED")
                return self.changed.emit()
            for p, d, had in got:
                d["was"] = had["was"] if had else list(self._now(p))
                self._all[d["number"]] = d
                store.atomic_write_json(d["dir"] / FILE, {k: d[k] for k in WHAT})
            self._files()
            self.r.set_portraits({p.pid: (d["number"], 1) for p, d, _ in got})
            left = [*(f"{x}: no such player" for x in none), *(f"{x}: several players, put the ID behind the name" for x in several), *(f"{x}: can't be read" for x in bad)]
            im.update(ok=bool(got), left="\n".join(left[:25]) + (f"\n… and {len(left) - 25} more" if len(left) > 25 else ""),
                      msg=" · ".join([f"{len(got)} PHOTO{'' if len(got) == 1 else 'S'} ADDED"] + ([f"{len(left)} LEFT OUT"] if left else [])) if count else "NO PICTURES IN THIS FOLDER")
            self.changed.emit()

        def failed(text):
            im.update(busy="", ok=False, msg=text)
            self.changed.emit()
        self._run(work, after, failed)

    def _run(self, work, after, failed=None):
        def run():
            try:
                got = work()
            except (OSError, ValueError, LookupError) as e:
                self._done.emit(lambda e=e: (failed or self._say)(f"NOT DONE: {e}".upper()))
            else:
                self._done.emit(lambda: after(got))
        threading.Thread(target=run, daemon=True).start()

    @Slot()
    def remove(self):
        """The portrait he had before."""
        d = self._mine()
        if d and not self._busy:
            self.flush()
            self.r.set_portrait(self._pid, *(d["was"] if len(d["was"]) == 2 else (0, 0)))
            self._photo, self._cut = QImage(), None
            self._say("")

    def _place(self, size, x, y, cut=None):
        d = self._mine()
        if not d or self._photo.isNull() or self._busy:
            return
        if cut is not None:
            d["cut"] = cut
        d["size"], d["x"], d["y"] = HA.limits(self._image(d), size, x, y)
        self._show()
        self._later_write.start()
        self.changed.emit()

    @Slot(float, float)
    def move(self, dx, dy):
        d = self._mine()
        if d:
            self._place(d["size"], d["x"] + dx, d["y"] + dy)

    @Slot(float)
    def zoom(self, by):
        """Bigger or smaller around the middle of the picture, a bit above it: where the face is."""
        d = self._mine()
        if d:
            mx, my = HA.SIZE[0] / 2, HA.SIZE[1] * 0.4
            new = HA.limits(self._photo, d["size"] * by, 0, 0)[0]
            k = new / d["size"]
            self._place(new, mx - (mx - d["x"]) * k, my - (my - d["y"]) * k)

    @Slot()
    def reset(self):
        d = self._mine()
        if d and not self._photo.isNull():
            self._place(*HA.auto(self._image(d)))

    @Slot()
    def toggleCut(self):
        d = self._mine()
        if d and not self._photo.isNull():
            d["cut"] = not d["cut"]
            self._place(*HA.auto(self._image(d)))

    # ------------------------------------------------------------ what the page shows
    def _say(self, text):
        self._busy, self._msg = "", str(text).upper()
        self.changed.emit()

    def _info(self):
        p, d = self._player(), self._mine()
        art, has = self._now(p) if p else (0, 0)
        sb, pending = self.sb, any("cPbu.rnOl" in e or "cPbu.LcvS" in e for e in self.r._edits.values())
        inside = self._in_game() if self._all and not sb._busy else False
        made = GF.state(sb.folder()) if self._all else None
        text = sb._busy if self._all else ""
        return {"import": dict(self._import), "can": self.r._r is not None and not self._import["busy"], "pid": self._pid, "name": p.name.upper() if p else "", "own": d is not None and not self._photo.isNull(), "cut": bool(d and d["cut"]),
                "plain": not (self._cut is not None and self._cut.isNull()), "clear": not self._photo.isNull() and HA.clear(self._photo),
                "picture": f"image://heads/edit/{self._shown}" if d and self._shown else MD.face(art) if has else "",
                "busy": self._busy, "msg": self._msg, "any": bool(self._all), "pending": pending, "inGame": inside, "working": text,
                "wait": bool(self._all) and not inside and not text, "error": "" if sb._ok else sb._msg, "folder": str(d["dir"]) if d else "",
                "all": str(self._dir()), "choose": str(sb.folder()) if FO.WINDOWS and made and sb._game() != sb.folder() else ""}

    info = Property("QVariantMap", _info, notify=changed)
