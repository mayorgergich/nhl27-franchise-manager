"""SCOREBUG page (MODS mode): finished score clocks brought into the game, and own ones from a logo, colours and two texts.

Each has its own folder, <home>/custom/scorebugs/<name>/ (app.customs). IMPORT takes a .swf or a mod pack of HMS, checks it
(nhl27core.gamefiles.scorebug) and keeps it there as clock.swf with about.json; a .png is a finished picture for the front of the clock;
a .nhlmbug (app.bugfile) holds one or many designs, and EXPORT makes one.
NEW begins a design: design.json (app.clockart), its picture beside it as picture.<kind>. USE makes a
second game folder beside the game with it (nhl27core.gamefiles.gamefolder); the installed game is never written to. While one is in
use, every START of the app on Linux starts that folder (`Presets.root`); on Windows Faceoff starts the folder it was told, so the
player chooses it there once. After an update of the game the folder is out of date: it is not used until it is made again.
Registered in QML as `Scorebug`, the preview is image://clock/<n>. settings: scorebug (the folder in use, "" = the game's own),
scorebug_made (which state of a design the game folder holds), heads_made (which state of the headshots, app.headshots)."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import zlib
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQml import QQmlImageProviderBase
from PySide6.QtQuick import QQuickImageProvider

from app import bugfile as BF, clockart as CA, customs
from nhl27core import emulator, faceoff as FO, store
from nhl27core.gamefiles import gamefolder as GF, scorebug as SB
from nhl27core.gamefiles.archive import GameFilesError

ERRORS = (OSError, ValueError, LookupError, GameFilesError, zlib.error)
DESIGN, CLOCK, ABOUT = "design.json", "clock.swf", "about.json"
PLACE = "NHL 27 Manager game"                                # beside the game's folder: the same drive


class ClockPicture(QQuickImageProvider):
    """The preview the page drew last."""

    def __init__(self):
        super().__init__(QQmlImageProviderBase.ImageType.Image)
        self.image = QImage(8, 8, QImage.Format.Format_ARGB32_Premultiplied)
        self.image.fill(0)

    def requestImage(self, id_, size, requested):
        return self.image


class ScorebugBoard(QObject):
    changed = Signal()
    _done = Signal(object)

    def __init__(self, backend, presets):
        super().__init__()
        self.b, self._presets = backend, presets
        self._game = presets.root                            # the installed game
        self._pick, self._busy, self._msg, self._ok, self._folder = "", "", "", True, ""
        self._about: dict[str, dict] = {}
        self.picture, self._shown = ClockPicture(), 0
        self._kit: CA.Kit | None = None
        self._kit_error, self._designs, self._art = "", {}, {}
        self._done.connect(lambda f: f())
        self.heads = None                                    # app.headshots: pictures() and state()
        presets.root = self.root
        presets.changed.connect(self.changed)

    # ------------------------------------------------------------ folders
    def _dir(self) -> Path:
        return customs.place(self.b.home, "scorebugs")

    def _used(self) -> str:
        return self.b.home.settings().get("scorebug", "")

    def game(self) -> Path:
        """The installed game, also when Faceoff on Windows was told to start our folder."""
        root = self._game()
        made = GF.state(root)
        return Path(made["game"][0]) if made else root

    def folder(self) -> Path:
        game = self.game()
        return game.parent / PLACE / game.name

    def root(self) -> Path:
        """For START: the second folder while a score clock or a headshot is in use and the folder fits the game."""
        if (self._used() or self.b.home.settings().get("heads_made")) and not FO.WINDOWS:
            made = GF.state(self.folder())
            if made and not made["old"]:
                return self.folder()
        return self._game()

    # ------------------------------------------------------------ own designs
    def _own(self, key) -> bool:
        return bool(key) and (key in self._designs or (self._dir() / key / DESIGN).is_file())

    def _design(self, key) -> dict:
        if key not in self._designs:
            try:
                d = json.loads((self._dir() / key / DESIGN).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                d = {}
            self._designs[key] = {k: d[k] if isinstance(d.get(k), type(v)) else v for k, v in CA.NEW.items()}
        return self._designs[key]

    def _art_file(self, key) -> Path:
        return next(iter((self._dir() / key).glob("picture.*")), self._dir() / key / "picture.png")

    def _put_art(self, key, path):
        for old in (self._dir() / key).glob("picture.*"):
            old.unlink()
        shutil.copyfile(path, self._dir() / key / f"picture{Path(path).suffix.lower()}")

    def _tidy(self):
        """The folder of a design that was renamed follows its name, but not while the page works."""
        if self._busy:
            return
        for p in self._dir().glob(f"*/{DESIGN}"):
            old = p.parent.name
            new = customs.rename(p.parent, self._design(old)["name"]).name
            if new != old:
                self._designs[new] = self._designs.pop(old)
                if self._pick == old:
                    self._pick = new
                if self._used() == old:
                    self.b.home.save_settings(scorebug=new)

    def _state(self, key) -> str:
        """Which state of a design this is; its name does not count."""
        h = hashlib.sha1(json.dumps({**{k: v for k, v in self._design(key).items() if k != "name" and CA.LATER.get(k) != v}, "look": CA.LOOK}, sort_keys=True).encode())
        if self._art_file(key).is_file():
            h.update(self._art_file(key).read_bytes())
        return h.hexdigest()

    def _picture(self, key) -> QImage:
        """The logo or the finished picture of a design, prepared once."""
        d, f = self._design(key), self._art_file(key)
        if not f.is_file():
            return QImage()
        at = key, d["cut"], d["whole"], f.stat().st_mtime_ns
        if at not in self._art:
            try:
                self._art = {at: CA.whole(f) if d["whole"] else CA.logo(f, d["cut"])}
            except ValueError:
                self._art = {at: QImage()}
        return self._art[at]

    def _draw(self):
        if self._kit and self._own(self._pick):
            self.picture.image = CA.preview(self._design(self._pick), self._picture(self._pick), self._kit)
            self._shown += 1

    def _with_kit(self, then=lambda: None):
        """The game's fonts and two logos, read once; the preview follows."""
        if self._kit or self._busy:
            return
        game = self.game()

        def after(kit):
            self._kit = kit.ready()
            self._busy = ""
            self._draw()
            self.changed.emit()
            then()
        self._later("READING THE GAME…", lambda: CA.Kit(game), after)

    def _keep(self, key, d):
        store.atomic_write_json(self._dir() / key / DESIGN, d)
        self._designs[key] = d

    def _add(self, d, art=None) -> str:
        names, name, n = {self._design(p.parent.name)["name"] for p in self._dir().glob(f"*/{DESIGN}")}, d["name"], 1
        while name in names:
            n += 1
            name = f"{d['name']} {n}"
        key = customs.make(self._dir(), name).name
        if isinstance(art, bytes):
            (self._dir() / key / "picture.png").write_bytes(art)
        elif art:
            self._put_art(key, art)
        self._keep(key, {**d, "name": name})
        return key

    @Slot()
    def new(self):
        """A new design, beginning like the picked one if that is a design too."""
        if self._busy:
            return
        like = self._pick if self._own(self._pick) else ""
        art = self._art_file(like) if like and self._art_file(like).is_file() else None
        self.pick(self._add({**CA.NEW, **(self._design(like) if like else {})}, art))

    @Slot(str, "QVariant")
    def set(self, what, value):
        """One value of the picked design."""
        key = self._pick
        if self._busy or not self._own(key) or what not in CA.NEW:
            return
        d = self._design(key)
        if what in CA.CHOICES:
            value = next((x for x in CA.CHOICES[what] if x == value), d[what])
            if what == "place" and d["whole"] and "full" in (value, d[what]):        # a finished picture fits only one of them
                return
        elif what in ("strip", "box"):
            value = CA.colour(value, d[what])
            value = CA.dark(value) if what == "box" else value
        elif isinstance(CA.NEW[what], bool):
            if what == "shots" and d["whole"]:              # it would need a longer picture
                return
            value = bool(value)
        else:
            value = CA.words(value)
            if what == "name" and not value.strip():
                return
        if value != d[what]:
            new = {**d, what: value}
            if value == "full":                              # always on one line
                new["layout"] = "line"
            elif value == "rows" and CA.full(d):
                new["place"] = "top"
            line = new["layout"] == "line"
            if new["layout"] != d["layout"] and d["strip"] == (CA.NEW["strip"] if line else CA.SILVER):
                new["strip"] = CA.SILVER if line else CA.NEW["strip"]
            self._keep(key, new)
            self._msg = ""
            self._draw()
            self.changed.emit()

    @Slot(str)
    def logo(self, url):
        path, key = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url), self._pick
        if self._busy or not self._own(key):
            return
        if CA.logo(path).isNull():
            self._say("this picture can't be read", False)
            return
        self._put_art(key, path)
        self._keep(key, {**self._design(key), "whole": False})
        self._draw()
        self._say("")

    @Slot()
    def saveTemplate(self):
        """The picture in front of the clock as a PNG with its see-through parts, for another program."""
        if not self._kit or not self._own(self._pick):
            return
        d, folder = self._design(self._pick), Path(self.b.csv_dir())
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w.-]+", "-", d["name"]).strip("-.") or "scorebug"
        ok = CA.template(d, self._picture(self._pick), self._kit).save(str(folder / f"{name}.png"))
        self._folder = str(folder) if ok else ""
        self._say(f"SAVED: {folder / name}.png" if ok else "could not be saved", ok)

    def _plain(self, key) -> QImage:
        """The picture of a design as the player chose it, for a file."""
        d, f = self._design(key), self._art_file(key)
        return QImage() if not f.is_file() else CA.whole(f) if d["whole"] else CA.raw(f)

    @Slot(bool)
    def exportFile(self, every):
        """The picked design, or all of them, as one file for others."""
        keys = [k for k in self._files() if self._own(k)] if every else [self._pick]
        if self._busy or not keys or not all(self._own(k) for k in keys):
            return
        folder = Path(self.b.csv_dir())
        name = customs.clean("SCOREBUGS" if every else self._design(keys[0])["name"])

        def work():
            folder.mkdir(parents=True, exist_ok=True)
            n, path = 1, folder / f"{name}{BF.ENDING}"
            while path.exists():
                n += 1
                path = folder / f"{name} {n}{BF.ENDING}"
            try:
                BF.write(path, [(self._design(k), self._plain(k)) for k in keys])
            except BaseException:
                path.unlink(missing_ok=True)
                raise
            return path

        def after(path):
            self._folder = str(folder)
            self._say(f"SAVED: {path}")
        self._later("SAVING…", work, after)

    def _import_designs(self, path):
        """Every scorebug of a .nhlmbug that is not here yet."""
        def like(d, im):
            im = im.convertToFormat(QImage.Format.Format_RGBA8888)          # kept: its pixels are read where they lie
            return json.dumps(d, sort_keys=True), b"" if im.isNull() else hashlib.sha1(bytes(im.constBits())).digest()

        def work():
            here = {like(self._design(k), self._plain(k)) for k in self._files() if self._own(k)}
            return [(d, png) for d, png in BF.read(path) if like(d, QImage.fromData(png) if png else QImage()) not in here]

        def after(new):
            first = ""
            try:
                for d, png in new:
                    key = self._add(d, png)
                    first = first or key
            except OSError as e:
                self._say(f"NOT DONE: {e}", False)
                return
            done = lambda: self._say("ALREADY HERE" if not new else f"IMPORTED: {len(new)}" if len(new) > 1 else "IMPORTED")                                     # noqa: E731
            self._busy = ""
            if first and not self._kit:                     # the preview needs the game's fonts first
                self._with_kit(done)
            if first:
                self.pick(first)
            if not self._busy:
                done()
        self._later("CHECKING…", work, after)

    # ------------------------------------------------------------ what the page shows
    def _files(self) -> list[str]:
        d = self._dir()
        return sorted((p.name for p in (d.iterdir() if d.is_dir() else ()) if (p / DESIGN).is_file() or (p / CLOCK).is_file()), key=self._name)

    def _name(self, key) -> str:
        return self._design(key)["name"] if self._own(key) else key.upper()

    def _line(self, key) -> dict:
        if key not in self._about:
            try:
                self._about[key] = json.loads((self._dir() / key / ABOUT).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._about[key] = {}
        return self._about[key]

    def _info(self):
        used, made = self._used(), GF.state(self.folder())
        ready = bool(used and made and not made["old"])
        files = self._files()
        pick = self._pick if self._pick in files else ""
        on = lambda key: key == used if ready else key == ""                             # noqa: E731
        rows = [{"key": "", "name": "NHL 27", "sub": "THE GAME'S OWN", "on": on(""), "picked": pick == ""}]
        rows += [{"key": k, "name": self._name(k), "sub": "", "on": on(k), "picked": k == pick} for k in files]
        facts, design, stale = [], {}, False
        if self._own(pick):
            d = self._design(pick)
            design = {**d, "art": self._art_file(pick).is_file(), "strips": list(CA.STRIPS), "boxes": list(CA.BOXES), "picture": f"image://clock/{self._shown}" if self._shown else ""}
            stale = on(pick) and self._state(pick) != self.b.home.settings().get("scorebug_made", "")
        elif pick:
            a = self._line(pick)
            facts = [{"label": "FROM", "value": a.get("from", "")}, {"label": "SIZE", "value": f"{(self._dir() / pick / CLOCK).stat().st_size / 1024:.0f} KB"},
                     {"label": "CHANGED CODE", "value": f"{a.get('changed', '?')} OF {a.get('code', '?')} PARTS"}]
            if a.get("others"):
                facts.append({"label": "LEFT OUT", "value": f"{a['others']} OTHER FILE{'S' if a['others'] > 1 else ''} OF THE MOD PACK"})
        start = self._presets.info
        return {"rows": rows, "pick": pick, "name": self._name(pick) if pick else "NHL 27", "facts": facts, "design": design, "stale": stale, "saved": self._folder, "owns": sum(self._own(k) for k in files), "inUse": on(pick), "busy": self._busy, "msg": self._msg, "ok": self._ok,
                "old": bool(used and made and made["old"]), "folder": str(self.folder()) if ready else "", "windows": FO.WINDOWS,
                "told": not FO.WINDOWS or self._game() == self.folder(), "running": start["running"], "canStart": start["canStart"] and not self._busy, "startText": start["error"] or start["text"],
                "startBad": bool(start["error"]) or start["bad"], "ask": start["ask"]}

    info = Property("QVariantMap", _info, notify=changed)

    def _say(self, text, ok=True):
        self._busy, self._msg, self._ok = "", str(text).upper(), ok
        self.changed.emit()

    @Slot(str)
    def pick(self, key):
        self._pick, self._msg, self._folder = key, "", ""
        self._tidy()
        if self._own(self._pick):
            self._with_kit()
            self._draw()
        self.changed.emit()

    # ------------------------------------------------------------ changes
    def _later(self, text, work, after):
        if self._busy:
            return
        self._busy, self._msg = text, ""
        self.changed.emit()

        def run():
            try:
                got = work()
            except ERRORS as e:
                self._done.emit(lambda e=e: self._say(f"NOT DONE: {e}", False))
            else:
                self._done.emit(lambda: after(got))
        threading.Thread(target=run, daemon=True).start()

    @Slot(str)
    def importFile(self, url):
        path = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)
        if path.suffix.lower() == BF.ENDING:
            self._import_designs(path)
            return
        if path.suffix.lower() == ".png":
            if self._busy:
                return
            try:
                im = CA.whole(path)
                long = {"place": "full", "layout": "line"} if im.width() * CA.C.SIZE[1] != im.height() * CA.C.SIZE[0] else {}
                key = self._add({**CA.NEW, "name": path.stem.upper()[:60], "whole": True, **long}, path)
            except ERRORS as e:
                self._say(f"NOT DONE: {e}", False)
            else:
                self.pick(key)
            return

        def work():
            data = SB.load(path)
            about = {**SB.check(data, SB.original(self.game())), "from": path.name, "others": SB.others(path)}
            for p in self._dir().glob(f"*/{CLOCK}"):
                if p.read_bytes() == data:
                    return p.parent.name, True
            new = customs.make(self._dir(), path.stem)
            store.atomic_write_json(new / ABOUT, about)
            (new / CLOCK).write_bytes(data)
            return new.name, False

        def after(got):
            self._pick = got[0]
            self._say("ALREADY HERE" if got[1] else "IMPORTED")
        self._later("CHECKING…", work, after)

    @Slot()
    def use(self):
        """The picked one into the game's second folder, or the game's own back."""
        self._make(self._info()["pick"])

    def again(self, then=lambda: None):
        """The second folder made again as it is used, with the headshots of now."""
        self._make(self._used(), then)

    def _make(self, pick, then=lambda: None):
        """The second folder with the score clock `pick` ("" = the game's own) and every headshot; none of them: no folder."""
        game, folder, own = self.game(), self.folder(), self._own(pick)
        if self._busy:
            return
        if own and not self._kit:
            return self._with_kit(lambda: self._make(pick, then))
        made, heads = self._state(pick) if own else "", self.heads
        design, art = (dict(self._design(pick)), QImage(self._picture(pick))) if own else ({}, None)
        faces, state = (heads.pictures(), heads.state()) if heads else ({}, "")

        def work():
            if emulator.find_emulators():
                raise ValueError("close NHL 27 first")
            if own:
                GF.make(game, folder, CA.clock(SB.original(game), design, not art.isNull()), design["name"], pictures={**CA.pictures(design, art, self._kit), **faces}, place=CA.place(design))
            elif pick:
                GF.make(game, folder, (self._dir() / pick / CLOCK).read_bytes(), pick, pictures=faces)
            elif faces:
                GF.make(game, folder, None, "", pictures=faces)
            else:
                GF.remove(folder)
                if folder.parent.is_dir() and not any(folder.parent.iterdir()):
                    folder.parent.rmdir()

        def after(_):
            self.b.home.save_settings(scorebug=pick, scorebug_made=made, heads_made=state)
            self._say("")                                    # the list says what is in use
            self._presets.changed.emit()
            then()
        self._later("MAKING THE GAME FOLDER…" if pick or faces else "PUTTING IT BACK…", work, after)

    @Slot()
    def remove(self):
        """The app's copy of the picked one away. The player's own file stays."""
        i = self._info()
        if i["pick"] and i["pick"] != self._used() and not self._busy:
            customs.remove(self._dir() / i["pick"])
            self._designs.pop(i["pick"], None)
            self._about.pop(i["pick"], None)
            self._pick = ""
            self._say("REMOVED")
