"""SCOREBUG page (MODS mode): finished score clocks brought into the game, and own ones from a logo, colours and two texts.

IMPORT takes a .swf or a mod pack of HMS, checks it (nhl27core.gamefiles.scorebug) and keeps a copy in <home>/scorebugs; a .png is a
finished picture for the front of the clock. NEW begins a design: <home>/scorebugs/<n>.clock (app.clockart), its picture beside it as
<n>.art. USE makes a
second game folder beside the game with it (nhl27core.gamefiles.gamefolder); the installed game is never written to. While one is in
use, every START of the app on Linux starts that folder (`Presets.root`); on Windows Faceoff starts the folder it was told, so the
player chooses it there once. After an update of the game the folder is out of date: it is not used until it is made again.
Registered in QML as `Scorebug`, the preview is image://clock/<n>. settings: scorebug (the file in use, "" = the game's own),
scorebug_made (which state of a design the folder holds)."""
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

from app import clockart as CA
from nhl27core import emulator, faceoff as FO, store
from nhl27core.gamefiles import gamefolder as GF, scorebug as SB
from nhl27core.gamefiles.archive import GameFilesError

ERRORS = (OSError, ValueError, LookupError, GameFilesError, zlib.error)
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
        presets.root = self.root
        presets.changed.connect(self.changed)

    # ------------------------------------------------------------ folders
    def _dir(self) -> Path:
        return self.b.home.root / "scorebugs"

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
        """For START: the second folder while a score clock is in use and the folder fits the game."""
        if self._used() and not FO.WINDOWS:
            made = GF.state(self.folder())
            if made and not made["old"]:
                return self.folder()
        return self._game()

    # ------------------------------------------------------------ own designs
    def _design(self, key) -> dict:
        if key not in self._designs:
            try:
                d = json.loads((self._dir() / key).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                d = {}
            self._designs[key] = {k: d[k] if isinstance(d.get(k), type(v)) else v for k, v in CA.NEW.items()}
        return self._designs[key]

    def _art_file(self, key) -> Path:
        return (self._dir() / key).with_suffix(".art")

    def _state(self, key) -> str:
        """Which state of a design this is; its name does not count."""
        h = hashlib.sha1(json.dumps({k: v for k, v in self._design(key).items() if k != "name"}, sort_keys=True).encode())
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
        if self._kit and self._pick.endswith(".clock"):
            self.picture.image = CA.preview(self._design(self._pick), self._picture(self._pick), self._kit)
            self._shown += 1

    def _with_kit(self):
        """The game's fonts and two logos, read once; the preview follows."""
        if self._kit or self._busy:
            return
        game = self.game()

        def after(kit):
            self._kit = kit.ready()
            self._busy = ""
            self._draw()
            self.changed.emit()
        self._later("READING THE GAME…", lambda: CA.Kit(game), after)

    def _keep(self, key, d):
        self._dir().mkdir(parents=True, exist_ok=True)
        store.atomic_write_json(self._dir() / key, d)
        self._designs[key] = d

    def _add(self, d, art=None) -> str:
        used = [int(p.stem) for p in self._dir().glob("*.clock") if p.stem.isdigit()]
        key = f"{max(used, default=0) + 1}.clock"
        names, name, n = {self._design(p.name)["name"] for p in self._dir().glob("*.clock")}, d["name"], 1
        while name in names:
            n += 1
            name = f"{d['name']} {n}"
        if art:
            self._dir().mkdir(parents=True, exist_ok=True)
            shutil.copyfile(art, self._art_file(key))
        self._keep(key, {**d, "name": name})
        return key

    @Slot()
    def new(self):
        """A new design, beginning like the picked one if that is a design too."""
        if self._busy:
            return
        like = self._pick if self._pick.endswith(".clock") and (self._dir() / self._pick).exists() else ""
        art = self._art_file(like) if like and self._art_file(like).is_file() else None
        self.pick(self._add({**CA.NEW, **(self._design(like) if like else {})}, art))

    @Slot(str, "QVariant")
    def set(self, what, value):
        """One value of the picked design."""
        key = self._pick
        if self._busy or not key.endswith(".clock") or what not in CA.NEW:
            return
        d = self._design(key)
        if what in CA.CHOICES:
            value = next((x for x in CA.CHOICES[what] if x == value), d[what])
        elif what in ("strip", "box"):
            value = CA.colour(value, d[what])
            value = CA.dark(value) if what == "box" else value
        elif isinstance(CA.NEW[what], bool):
            value = bool(value)
        else:
            value = re.sub(r"\s+", " ", str(value))[:60].upper()
            if what == "name" and not value.strip():
                return
        if value != d[what]:
            new = {**d, what: value}
            if what == "layout" and d["strip"] == (CA.SILVER if value == "rows" else CA.NEW["strip"]):
                new["strip"] = CA.NEW["strip"] if value == "rows" else CA.SILVER
            self._keep(key, new)
            self._msg = ""
            self._draw()
            self.changed.emit()

    @Slot(str)
    def logo(self, url):
        path, key = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url), self._pick
        if self._busy or not key.endswith(".clock"):
            return
        if CA.logo(path).isNull():
            self._say("this picture can't be read", False)
            return
        shutil.copyfile(path, self._art_file(key))
        self._keep(key, {**self._design(key), "whole": False})
        self._draw()
        self._say("")

    @Slot()
    def saveTemplate(self):
        """The picture in front of the clock as a PNG with its see-through parts, for another program."""
        if not self._kit or not self._pick.endswith(".clock"):
            return
        d, folder = self._design(self._pick), Path(self.b.csv_dir())
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w.-]+", "-", d["name"]).strip("-.") or "scorebug"
        ok = CA.template(d, self._picture(self._pick), self._kit).save(str(folder / f"{name}.png"))
        self._folder = str(folder) if ok else ""
        self._say(f"SAVED: {folder / name}.png" if ok else "could not be saved", ok)

    # ------------------------------------------------------------ what the page shows
    def _files(self) -> list[Path]:
        return sorted([*self._dir().glob("*.swf"), *self._dir().glob("*.clock")], key=lambda p: self._name(p.name))

    def _name(self, key) -> str:
        return self._design(key)["name"] if key.endswith(".clock") else key[:-4].upper()

    def _line(self, p: Path) -> dict:
        if p.name not in self._about:
            try:
                self._about[p.name] = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._about[p.name] = {}
        return self._about[p.name]

    def _info(self):
        used, made = self._used(), GF.state(self.folder())
        ready = bool(used and made and not made["old"])
        files = self._files()
        pick = self._pick if any(p.name == self._pick for p in files) else ""
        on = lambda key: key == used if ready else key == ""                             # noqa: E731
        rows = [{"key": "", "name": "NHL 27", "sub": "THE GAME'S OWN", "on": on(""), "picked": pick == ""}]
        rows += [{"key": p.name, "name": self._name(p.name), "sub": "", "on": on(p.name), "picked": p.name == pick} for p in files]
        facts, design, stale = [], {}, False
        if pick.endswith(".clock"):
            d = self._design(pick)
            design = {**d, "art": self._art_file(pick).is_file(), "strips": list(CA.STRIPS), "boxes": list(CA.BOXES), "picture": f"image://clock/{self._shown}" if self._shown else ""}
            stale = on(pick) and self._state(pick) != self.b.home.settings().get("scorebug_made", "")
        elif pick:
            a = self._line(self._dir() / pick)
            facts = [{"label": "FROM", "value": a.get("from", "")}, {"label": "SIZE", "value": f"{(self._dir() / pick).stat().st_size / 1024:.0f} KB"},
                     {"label": "CHANGED CODE", "value": f"{a.get('changed', '?')} OF {a.get('code', '?')} PARTS"}]
            if a.get("others"):
                facts.append({"label": "LEFT OUT", "value": f"{a['others']} OTHER FILE{'S' if a['others'] > 1 else ''} OF THE MOD PACK"})
        start = self._presets.info
        return {"rows": rows, "pick": pick, "name": self._name(pick) if pick else "NHL 27", "facts": facts, "design": design, "stale": stale, "saved": self._folder, "inUse": on(pick), "busy": self._busy, "msg": self._msg, "ok": self._ok,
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
        if key.endswith(".clock"):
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
        if path.suffix.lower() == ".png":
            if self._busy:
                return
            try:
                CA.whole(path)
                key = self._add({**CA.NEW, "name": path.stem.upper()[:60], "whole": True}, path)
            except ERRORS as e:
                self._say(f"NOT DONE: {e}", False)
            else:
                self.pick(key)
            return

        def work():
            data = SB.load(path)
            about = {**SB.check(data, SB.original(self.game())), "from": path.name, "others": SB.others(path)}
            self._dir().mkdir(parents=True, exist_ok=True)
            for p in self._dir().glob("*.swf"):
                if p.read_bytes() == data:
                    return p.name, True
            name, n = path.stem, 1
            while (self._dir() / f"{name}.swf").exists():
                n += 1
                name = f"{path.stem} {n}"
            store.atomic_write_json(self._dir() / f"{name}.json", about)
            (self._dir() / f"{name}.swf").write_bytes(data)
            return f"{name}.swf", False

        def after(got):
            self._pick = got[0]
            self._say("ALREADY HERE" if got[1] else "IMPORTED")
        self._later("CHECKING…", work, after)

    @Slot()
    def use(self):
        """The picked one into the game's second folder, or the game's own back."""
        pick, game, folder = self._info()["pick"], self.game(), self.folder()
        own = pick.endswith(".clock")
        if own and not self._kit:
            return self._with_kit()
        made = self._state(pick) if own else ""
        design, art = (dict(self._design(pick)), QImage(self._picture(pick))) if own else ({}, None)

        def work():
            if emulator.find_emulators():
                raise ValueError("close NHL 27 first")
            if not pick:
                GF.remove(folder)
                if folder.parent.is_dir() and not any(folder.parent.iterdir()):
                    folder.parent.rmdir()
            elif own:
                GF.make(game, folder, CA.clock(SB.original(game), design), design["name"], pictures=CA.pictures(design, art, self._kit))
            else:
                GF.make(game, folder, (self._dir() / pick).read_bytes(), pick[:-4])

        def after(_):
            self.b.home.save_settings(scorebug=pick, scorebug_made=made)
            self._say("")                                    # the list says what is in use
            self._presets.changed.emit()
        self._later("MAKING THE GAME FOLDER…" if pick else "PUTTING IT BACK…", work, after)

    @Slot()
    def remove(self):
        """The app's copy of the picked one away. The player's own file stays."""
        i = self._info()
        if i["pick"] and i["pick"] != self._used() and not self._busy:
            (self._dir() / i["pick"]).unlink(missing_ok=True)
            (self._dir() / i["pick"]).with_suffix(".json").unlink(missing_ok=True)
            if i["pick"].endswith(".clock"):
                self._art_file(i["pick"]).unlink(missing_ok=True)
                self._designs.pop(i["pick"], None)
            self._about.pop(i["pick"], None)
            self._pick = ""
            self._say("REMOVED")
