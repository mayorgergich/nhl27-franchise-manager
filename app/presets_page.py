"""Presets page (the MODS mode): gameplay presets switched on and off, and NHL 27 started with them in Faceoff.

Presets are the app's own (nhl27core/data/presets) and every .nhl27preset in <home>/presets. START makes one patch file of
the presets that are on, together with the Music Manager's part when that is open (nhl27core.gamepatch), and hands it to
Faceoff (nhl27core.faceoff): on Windows PLAY is pressed in Faceoff's own window, on Linux the game starts at once. The
game's files are only read. IMPORT takes a preset file from somebody else (checked, shown first, added switched off), EXPORT
writes one to share; the editor is app/tuning_page.py. IMPORT TUNED GAME reads the eboot.bin of a copy of the game that was
tuned with another tool and keeps the differences as a preset.
Presets are for offline play only. On Windows Faceoff goes online by itself when it has an online ID, on Linux the switch ONLINE PLAY
decides. START asks first then, also while a scorebug, headshots or new team names are in the game folder, and a patch with presets also holds the places of Faceoff's online patch (gamepatch.keep_offline):
Faceoff refuses the two together. Own music goes online when Faceoff takes several patch files (0.73), else it counts like a preset.
What runs in the game is read from Faceoff's own log, never assumed. Registered in QML as the singleton `Presets`.
settings: presets_on, presets_music, play_online (Linux), faceoff_dir (found next to the save folder unless chosen)."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QStandardPaths, QTimer, QUrl, Signal, Slot

from nhl27core import emulator, faceoff as FO, gamepatch as GP, store, tuningtext as TT

KEEP = 10                                    # seconds between two looks at the music in Faceoff's settings (Windows)
STARTING = 90                                # seconds the game may take to show up (Linux)


def _show(v):
    return "" if v is None else ("ON" if v else "OFF") if isinstance(v, bool) else f"{v:.5g}"


def about(p):
    return "  ·  ".join(x for x in ("BY " + p["author"].upper() if p["author"] else "", "V" + p["mod_version"].upper().lstrip("V") if p["mod_version"] else "") if x)


def _path(url):
    return Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)


class PresetsBoard(QObject):
    changed = Signal()
    _checked = Signal(object)
    _started = Signal(str)
    _compared = Signal(object)
    _looked = Signal(object)
    _kept = Signal(bool, str)

    def __init__(self, backend, save_dir=None, game_dir=None, allow_start=True):
        super().__init__()
        self.b, self.allow_start, self.save_dir, self.game_dir = backend, allow_start, save_dir, game_dir
        self._note = backend.home.root / "faceoff-options.json"
        self._lock = threading.RLock()       # one at a time in Faceoff's settings
        if allow_start:
            self._disarm()                   # left over from a crash
        self._presets: list[dict] = []
        self._found = None                   # Faceoff's folder
        self._state = ""                     # "" | checking | ask (offline?) | starting | play (Windows: waiting for PLAY in Faceoff)
        self._error = ""
        self._running = False
        self._began = 0.0                    # when START was pressed; 0 = the running game was started elsewhere
        self._wait_until = 0.0
        self._active: list[str] | None = None        # what Faceoff's log says; None = not known (yet)
        self._start_error = ""
        self._seen = False                   # a game started here with a patch file: its result is shown
        self._patched = False
        self.music_part = lambda root, title: FO.music_patch(self.faceoff(), title)       # with the MUSIC mode: its own (music_page.py)
        self.music_keep = None               # the music's part for games that are started in Faceoff itself; set by the MUSIC mode
        self._keeping = False                # Windows: own music is in Faceoff's settings now, without START
        self._keep_busy, self._keep_next, self._keep_made, self._keep_title, self._keep_error = False, 0.0, None, (None, ""), ""
        self._kept.connect(self._on_kept)
        self.music_used = lambda: False      # does the player have music of their own? Set by the MUSIC mode; asked only on Windows
        self.game = lambda: self.root()      # the installed game, also while a scorebug or headshot has a folder of its own (scorebug_page.py)
        self.game_changes = lambda: []       # what is changed in the folder that will be started: SCOREBUG, HEADSHOTS, TEAM NAMES (scorebug_page.py)
        self._offline = False                # the player said "play offline" for this start
        self._locked = False                 # this start has something that must stay out of online play
        self._closed = False
        self._checked.connect(self._on_checked)
        self._started.connect(self._on_started)
        self._import = {"state": ""}         # "" | reading | found | file | error
        self._looked.connect(self._on_looked)
        self._compared.connect(self._on_compared)
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.poll)
        if allow_start and FO.WINDOWS:
            self._timer.start()              # own music goes into Faceoff as soon as the app is open, whatever page is shown

    # ------------------------------------------------------------------ settings and folders
    def _set(self, key, default):
        return self.b.home.settings().get(key, default)

    def faceoff(self) -> Path | None:
        chosen = self._set("faceoff_dir", "")
        return FO.find(chosen) if chosen and FO.find(chosen) else FO.find(self.save_dir) if self.save_dir else None

    def root(self) -> Path:
        """The game the presets are checked against: the one that will be started."""
        return FO.game_folder(self.faceoff(), self.game_dir) or Path(self.game_dir or "")

    def _music(self):
        return bool(self._set("presets_music", True))

    def _disarm(self) -> bool:
        """Faceoff's settings without our patch file. False = they could not be changed."""
        try:
            with self._lock:
                self._keeping = False
                FO.disarm(self._note)
                fo = self.faceoff() if FO.WINDOWS else None
                if fo:
                    FO.sweep(fo)
            return True
        except (FO.Problem, OSError) as e:
            self.b.home.log({"event": "faceoff-options", "error": str(e)})
            return False

    def _without(self):
        """Before Faceoff opens without a patch file: nothing of an earlier start may be left in its settings."""
        if not self._disarm():
            raise FO.Problem("Faceoff's settings still hold the presets or the music and cannot be changed")

    @Slot()
    def close(self):
        """The window closes: Faceoff's settings as they were."""
        with self._lock:                     # a start or the music's own thread is through, or sees that the window is closed
            self._closed = True
            if self._state in ("starting", "play") or self._keeping:
                self._disarm()

    # ------------------------------------------------------------------ own music for games that are started in Faceoff itself
    def _wants_keep(self) -> bool:
        """Windows: may every game that Faceoff starts have the music? The rules of online play are those of START: together with an
        online ID only in a Faceoff that takes several patch files, and not with a changed game folder."""
        if not FO.WINDOWS or not self.allow_start or self._closed or self.music_keep is None or not self._music():
            return False
        fo = self.faceoff()
        return bool(fo) and self.music_used() and (not FO.online_id(fo) or FO.takes_several(fo) and not self.game_changes())

    def _keep(self):
        """Called by poll, with no START under way: own music is in Faceoff's settings, or nothing of ours is."""
        if not self._wants_keep():
            self._keep_error = ""
            if self._keeping:
                self._disarm()
            return
        if not self._keep_busy and (time.monotonic() >= self._keep_next or not self._keeping and not self._keep_error):
            self._keep_busy = True
            threading.Thread(target=self._keep_worker, daemon=True).start()

    def _keep_worker(self):
        on, error = False, ""
        try:
            on = self._keep_now()
        except (GP.Refused, FO.Problem, OSError, ValueError, KeyError) as e:
            error = str(e) or type(e).__name__
            with self._lock:
                if not self._state:          # a patch file that does not fit would keep the game from starting
                    self._disarm()
        self._kept.emit(on, error)

    def _keep_now(self) -> bool:
        root, fo = self.root(), self.faceoff()
        part = self.music_keep(root)
        if part is None:
            return self._leave()
        st = (root / "eboot.bin").stat()
        key = (str(root), st.st_mtime_ns, st.st_size)
        if self._keep_title[0] != key:
            self._keep_title = (key, GP.Game(root).title)
        title = self._keep_title[1]
        if FO.other_patch(fo, title):        # the Music Manager's, or somebody else's
            return self._leave()
        made = key, str(fo), [(str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in (part, *FO.trust_files(fo))], bool(self.game_changes()), FO.online_id(fo), FO.takes_several(fo)
        path = fo / FO.KEPT
        if made != self._keep_made or not path.is_file():
            path = self.build([], True, FO.KEPT, part)
            self._keep_made = made
        with self._lock:
            if self._closed or self._state or not self._wants_keep():        # meanwhile: closed, START, switched off
                return False
            if not FO.armed(fo, title, path):
                FO.arm(fo, title, path, self._note)
            self._keeping = True
        return True

    def _leave(self) -> bool:
        with self._lock:
            if not self._state and self._keeping:
                self._disarm()
        return False

    @Slot(bool, str)
    def _on_kept(self, on, error):
        self._keep_busy, self._keep_next = False, time.monotonic() + KEEP
        if error and error != self._keep_error:
            self.b.home.log({"event": "faceoff-music", "error": error})
        self._keep_error = error
        self.changed.emit()

    def kept(self) -> bool:
        """Does a game have own music now when it is started in Faceoff itself?"""
        return self._keeping

    @Slot(str)
    def chooseFaceoff(self, url):
        found = FO.find(_path(url))
        if not found:
            self._start_error = "NO FACEOFF IN THIS FOLDER"
            self.changed.emit()
            return
        self._start_error = ""
        self.b.home.save_settings(faceoff_dir=str(found))
        self.refresh()

    def _changes(self):
        """Does a start now change the game: presets or own music?"""
        return bool(self._on()) or self._music() and self.music_used()

    def running(self) -> bool:
        return self._running

    def _several(self):
        return bool(self._found) and FO.takes_several(self._found)

    def _offline_only(self):
        """Does a start now have something that must stay out of online play? Own music can go along in Faceoff 0.73 and later."""
        return bool(self._on()) or bool(self.game_changes()) or self._changes() and not self._several()

    def _online(self):
        """Would a start now go online?"""
        return bool(self._found) and FO.online_id(self._found) and (FO.WINDOWS or bool(self._set("play_online", False)))

    def _on(self):
        on = self._set("presets_on", [])
        return [p for p in self._presets if p["key"] in on]

    # ------------------------------------------------------------------ the list
    @Slot()
    def refresh(self):
        if not self._timer.isActive():
            self._timer.start()
        if self._state:
            return
        out = []
        for folder, mine in ((GP.BUILT_IN, False), (self.b.home.root / "presets", True)):
            for f in sorted(folder.glob("*.nhl27preset")):
                e = {"key": ("my/" if mine else "") + f.stem, "name": f.stem, "description": "", "author": "", "mod_version": "", "tested": False, "changes": [], "error": "",
                     "defaults": {}, "mine": mine}
                try:
                    e.update(GP.load_preset(f))
                except GP.Refused as x:
                    e["error"] = str(x)
                out.append(e)
        self._presets, self._state, self._error = out, "checking", ""
        self.poll()
        self.changed.emit()
        threading.Thread(target=self._check_worker, args=(out, self.root()), daemon=True).start()

    def _check_worker(self, presets, root):
        good = [p for p in presets if p["changes"]]
        try:
            res = dict(zip((p["key"] for p in good), GP.check(GP.Game(root), good)))
        except (GP.Refused, OSError, KeyError, ValueError) as e:
            res = str(e) if isinstance(e, GP.Refused) else "NHL 27 not found"
        self._checked.emit(res)

    @Slot(object)
    def _on_checked(self, res):
        if isinstance(res, str):
            self._error = res
        else:
            for p in self._presets:
                p.update(res.get(p["key"], {}))
        self._state = ""
        self.changed.emit()

    @Slot(str)
    def toggle(self, key):
        p = next((x for x in self._presets if x["key"] == key), None)
        if p is None or self._state in ("ask", "starting", "play"):
            return
        on = list(self._set("presets_on", []))
        if key in on:
            on.remove(key)
        elif not p["error"]:
            on.append(key)
        self.b.home.save_settings(presets_on=on)
        self.changed.emit()

    def switchOn(self, key):
        """For the editor: a preset it has just saved."""
        on = list(self._set("presets_on", []))
        if key not in on and self._state not in ("ask", "starting", "play"):
            self.b.home.save_settings(presets_on=on + [key])

    @Slot()
    def toggleOnline(self):
        """Linux: START goes online or not. On Windows that is Faceoff's own matter."""
        if not FO.WINDOWS and not self._state:
            self.b.home.save_settings(play_online=not self._set("play_online", False))
            self.changed.emit()

    @Slot()
    def toggleMusic(self):
        if self._state not in ("ask", "starting", "play"):
            self.b.home.save_settings(presets_music=not self._music())
            self.changed.emit()

    def _rows(self):
        on = self._on()
        clash = {}
        for label, a, b in GP.conflicts(on):
            clash.setdefault(a, f"{label} ALSO SET BY {b}".upper())
            clash.setdefault(b, f"{label} ALSO SET BY {a}".upper())
        out = []
        for p in self._presets:
            values = []
            for c in p["changes"]:
                was = p["defaults"].get(c["name"])
                values.append({"label": TT.label(c["name"], c["label"]).upper(), "was": _show(was), "to": _show(c["value"]),
                               "tip": TT.tip(c["name"])})
            out.append({"key": p["key"], "name": p["name"].upper(), "tip": p["description"], "about": about(p), "tested": p["tested"], "readable": bool(p["changes"]), "on": p in on, "mine": p["mine"],
                        "values": values, "error": p["error"].upper(), "conflict": clash.get(p["name"], "") if p in on else ""})
        return out

    rows = Property("QVariantList", _rows, notify=changed)

    @Slot(str)
    def remove(self, key):
        """One of the owner's own presets out of the list: its file goes to <home>/presets/removed."""
        p = next((x for x in self._presets if x["key"] == key and x["mine"]), None)
        if p is None or self._state:
            return
        folder = self.b.home.root / "presets"
        f, out = folder / (key.split("/", 1)[1] + ".nhl27preset"), folder / "removed"
        try:
            out.mkdir(exist_ok=True)
            f.rename(out / f"{f.stem}-{time.strftime('%Y%m%d-%H%M%S')}{f.suffix}")
        except OSError:
            pass
        self.b.home.save_settings(presets_on=[k for k in self._set("presets_on", []) if k != key])
        self.refresh()

    # ------------------------------------------------------------------ import from a tuned copy
    @Slot(str)
    def importFrom(self, url):
        path = _path(url)
        if self._import["state"] == "reading":
            return
        self._import = {"state": "reading", "path": path}
        self.changed.emit()
        threading.Thread(target=self._compare_worker, args=(path, self.root()), daemon=True).start()

    def _compare_worker(self, path, root):
        try:
            if path.resolve() in (root.resolve(), (root / "eboot.bin").resolve()):
                raise GP.Refused("this is the game itself, choose the tuned copy")
            self._compared.emit(GP.compare(GP.Game(root), path))
        except (GP.Refused, OSError, KeyError, ValueError) as e:
            self._compared.emit(str(e) if isinstance(e, GP.Refused) else "the tuned copy cannot be read")

    @Slot(object)
    def _on_compared(self, res):
        if self._import["state"] != "reading":
            return                                          # cancelled meanwhile
        if isinstance(res, str) or not res["changes"]:
            why = res if isinstance(res, str) else "no tuning found in this copy" if not res["refused"] else res["refused"][0]
            self._import = {"state": "error", "error": why}
        else:
            self._import = {"state": "found", "found": res}
        self.changed.emit()

    @Slot(str)
    def saveImport(self, name):
        if self._import["state"] != "found":
            return
        try:
            GP.save_preset(self.b.home.root / "presets", name, self._import["found"], "Imported from a tuned copy of the game.")
        except (GP.Refused, OSError) as e:
            self._import["note"] = str(e) if isinstance(e, GP.Refused) else "the preset cannot be saved"
            self.changed.emit()
            return
        self.closeImport()
        self.refresh()

    @Slot()
    def closeImport(self):
        self._import = {"state": ""}
        self.changed.emit()

    # ------------------------------------------------------------------ preset files from and for other people
    @Slot(str)
    def openFile(self, url):
        """Looks at a preset file: shown first, nothing is added yet."""
        if self._import["state"] == "reading":
            return
        try:
            p = GP.load_preset(_path(url))
        except GP.Refused as e:
            self._import = {"state": "error", "error": str(e)}
            self.changed.emit()
            return
        self._import = {"state": "reading", "preset": p}
        self.changed.emit()
        threading.Thread(target=self._look_worker, args=(p, self.root()), daemon=True).start()

    def _look_worker(self, p, root):
        try:
            self._looked.emit(GP.check(GP.Game(root), [p])[0])
        except (GP.Refused, OSError, KeyError, ValueError) as e:
            self._looked.emit({"error": str(e) if isinstance(e, GP.Refused) else "NHL 27 not found", "defaults": {}})

    @Slot(object)
    def _on_looked(self, res):
        p = self._import.get("preset")
        if self._import["state"] != "reading" or p is None:
            return
        there = any(GP.preset_file(x) == GP.preset_file(p) for x in self._presets if x["changes"])
        found = {"changes": [{**c, "was": res["defaults"].get(c["name"])} for c in p["changes"]]}
        self._import = {"state": "file", "preset": p, "found": found, "there": there,
                        "note": "already in your list" if there else res["error"]}
        self.changed.emit()

    @Slot()
    def addFile(self):
        """The preset that was looked at goes into the list, switched off. Written anew, so only what was checked gets in."""
        i = self._import
        if i["state"] != "file" or i["there"]:
            return
        p = i["preset"]
        try:
            GP.save_preset(self.b.home.root / "presets", p["name"], p, p["description"], author=p["author"], mod_version=p["mod_version"], tested=p["tested"])
        except (GP.Refused, OSError) as e:
            i["note"] = str(e) if isinstance(e, GP.Refused) else "the preset cannot be saved"
            self.changed.emit()
            return
        self.closeImport()
        self.refresh()

    @Slot(str, result=str)
    def exportUrl(self, key):
        """Where the file dialog starts: the documents folder, with a name made from the preset's."""
        p = next((x for x in self._presets if x["key"] == key), {"name": "preset"})
        return QUrl.fromLocalFile(os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation),
                                               GP.file_stem(p["name"]) + ".nhl27preset")).toString()

    @Slot(str, str)
    def exportFile(self, key, url):
        p = next((x for x in self._presets if x["key"] == key and x["changes"]), None)
        if p is None:
            return
        path = _path(url)
        if path.suffix.lower() != ".nhl27preset":
            path = path.with_name(path.name + ".nhl27preset")
            if path.exists():                                   # the file dialog asked about the name without the ending
                self.b.toast.emit(f"{path.name} is already there", "error")
                return
        try:
            store.atomic_write_json(path, GP.preset_file(p))
        except OSError:
            self.b.toast.emit("The preset cannot be saved there", "error")
            return
        self.b.toast.emit(f"Exported: {path.name}", "ok")

    def _import_info(self):
        p = self._import.get("preset") or {"name": "", "author": "", "mod_version": "", "description": "", "tested": False}
        i, f = self._import, self._import.get("found", {})
        return {"state": i["state"], "name": p["name"].upper(), "about": about(p), "tip": p["description"], "tested": p["tested"], "there": i.get("there", False),
                "error": i.get("error", "").upper(), "note": i.get("note", "").upper(),
                "rows": [{"label": TT.label(c["name"], c["label"]).upper(), "was": _show(c["was"]), "to": _show(c["value"]), "tip": TT.tip(c["name"])} for c in f.get("changes", [])],
                "refused": [x.upper() for x in f.get("refused", [])], "other": f.get("other", 0)}

    importInfo = Property("QVariantMap", _import_info, notify=changed)

    # ------------------------------------------------------------------ start
    def _problem(self):
        """Why START can't be pressed now ("" = it can)."""
        on = self._on()
        if self._state == "checking":
            return "CHECKING…"
        if self._error:
            return self._error.upper()
        if bad := next((p for p in on if p["error"]), None):
            return f"{bad['name']} DOES NOT FIT".upper()
        if GP.conflicts(on):
            return "TWO PRESETS DISAGREE"
        if self._found is None:
            return "FACEOFF NOT FOUND"
        return ""

    def _info(self):
        self._found = self.faceoff()
        on, problem = self._on(), self._problem()
        if self._running:
            text = "NHL 27 IS RUNNING"
        elif self._state == "starting":
            text = "STARTING…"
        elif self._state == "ask":
            text = "OFFLINE?"
        elif self._state == "play":
            text = "PRESS PLAY IN FACEOFF"
        else:
            text = problem or "READY"
        return {"canStart": not self._running and not self._state and not problem, "text": text, "running": self._running,
                "bad": bool(problem) and self._state != "checking" and not self._running, "error": self._start_error,
                "music": self._music(), "ownMusic": self._state == "ask" and self._music() and self.music_used(), "waiting": self._state == "play", "ask": self._state == "ask", "windows": FO.WINDOWS, "faceoff": str(self._found or ""),
                "canOnline": bool(self._found) and FO.online_id(self._found), "online": self._online(), "musicOnline": self._several(), "on": [p["name"].upper() for p in on],
                "noOnline": bool(self._found) and FO.no_online_play(self._found), "gameChanges": self.game_changes() if self._state == "ask" else [],
                "active": [a.upper() for a in self._active or []], "known": self._active is not None,
                "kept": self._keeping, "keepError": self._keep_error.upper() if not self._state and not self._running else "",
                "last": self._seen, "folder": str(self.b.home.root / "presets")}

    info = Property("QVariantMap", _info, notify=changed)

    @Slot()
    def start(self):
        self.poll()
        if not self._info()["canStart"] or not self.allow_start:
            return
        self._offline = False
        if self._online() and self._offline_only():
            self._state = "ask"
            self.changed.emit()
            return
        self._go()

    @Slot(str)
    def answer(self, what):
        """To "offline?": "offline" = start with the presets and the music, "online" = without what must stay out of online
        play, anything else = don't start."""
        if self._state != "ask":
            return
        self._state = ""
        if what == "offline":
            self._offline = True
            self._go()
            return
        if what == "online" and FO.WINDOWS and self.game_changes():      # only Faceoff can choose another folder
            self._start_error = "FOR ONLINE PLAY CHOOSE YOUR NORMAL GAME FOLDER IN FACEOFF"
            self.changed.emit()
            return
        if what == "online" and (not FO.WINDOWS or self._changes() and self._music() and self.music_used() and self._several()):
            self._go(without=True)
            return
        if what == "online":
            try:
                self._without()
                FO.start(self._found, self.root(), None)
                self._start_error = ""
            except FO.Problem as e:
                self._start_error = str(e).upper()
        self.changed.emit()

    def _go(self, without=False):
        """without: leave out what must stay out of online play."""
        on, music = self._on(), self._music()
        online = self._online() and not self._offline
        if without:
            on, music = [], music and self._several()
        self._state, self._start_error, self._active, self._seen = "starting", "", None, False
        # a changed folder is held offline by its patch, which has to stay: no second question for it
        self._locked, self._closed = bool(FO.WINDOWS and not self.game_changes() and (on or music and self.music_used() and not self._several())), False
        self.changed.emit()
        threading.Thread(target=self._start_worker, args=(on, music, online), daemon=True).start()

    def build(self, presets, music, name=FO.PATCH, part=None) -> Path | None:
        """The patch file for these presets and the music; None = nothing to patch. part: the music's, when it is there already."""
        root, fo = self.root(), self.faceoff()
        game = GP.Game(root)
        part = part or (self.music_part(root, game.title) if music else None)
        hold = FO.WINDOWS and bool(self.game_changes()) and bool(fo) and (self._online() or bool(FO.trust_files(fo)))
        if not presets and not part and not hold:
            return None
        parts = [GP.make(game, presets)] if presets else []
        try:
            if part:
                parts.append(json.loads(part.read_text(encoding="utf-8")))
            if hold and not presets:
                parts.append(GP.only_offline(game, FO.trust_files(fo)))
            elif presets or not (fo and FO.takes_several(fo)):
                GP.keep_offline(game, parts[0], FO.trust_files(fo) if fo else [])
            joined = GP.join(game, parts)
        except (GP.Refused, ValueError, KeyError, TypeError) as e:
            raise GP.Refused(f"Music: {e}" if part else str(e)) from e
        # on Windows in Faceoff's own folder: its path has to get through a script and a command line
        path = (fo if FO.WINDOWS else self.b.home.root / "game-patch") / name
        store.atomic_write_json(path, joined)
        return path

    def _start_worker(self, presets, music, online=False):
        try:
            fo = self.faceoff()
            if emulator.find_emulators():
                raise GP.Refused("NHL 27 is already running")
            patch = self.build(presets, music)
            self._patched = patch is not None
            if FO.WINDOWS and patch:
                other = FO.other_patch(fo, GP.Game(self.root()).title)
                if other and other.name != FO.MUSIC:
                    raise GP.Refused(f"Faceoff loads another patch file: {other.name}")
                with self._lock:
                    self._keeping = False
                    FO.arm(fo, GP.Game(self.root()).title, patch, self._note)
            elif FO.WINDOWS:
                self._without()
            if self._closed:                 # the window closed meanwhile
                self._disarm()
                return
            self._began = time.time()
            if online and not FO.WINDOWS:
                FO.start(fo, self.game(), patch, online=True)
            else:
                FO.start(fo, self.root(), patch)
            self._started.emit("")
        except (GP.Refused, FO.Problem, OSError, ValueError, KeyError) as e:
            self._disarm()
            self._started.emit(str(e) or type(e).__name__)

    @Slot()
    def cancel(self):
        """Windows: not playing after all."""
        if self._state == "play":
            self._disarm()
            self._state, self._began = "", 0.0
            self.changed.emit()

    @Slot(str)
    def _on_started(self, error):
        self._start_error = error.upper()
        if error:
            self._state, self._began = "", 0.0
        else:
            if FO.WINDOWS:
                self._state = "play"
            else:
                self._wait_until = time.time() + STARTING
            self.b.home.log({"event": "game-start", "presets": [p["key"] for p in self._on()], "music": self._music()})
        self.changed.emit()

    def _came(self):
        """A game was started in Faceoff itself: the music waits for it as after START, also when the window is closed now."""
        try:
            self.music_keep(self.root(), True)
        except (GP.Refused, OSError, ValueError) as e:
            self.b.home.log({"event": "faceoff-music", "error": str(e)})

    # ------------------------------------------------------------------ what runs
    @Slot()
    def poll(self):
        before = (self._running, self._state, self._start_error, self._active)
        was, self._running = self._running, bool(emulator.find_emulators())
        if self._running and not was and self._keeping and not self._state:
            threading.Thread(target=self._came, daemon=True).start()
        if self._running and (self._state == "play" or self._state == "starting" and self._wait_until):
            self._state, self._wait_until, self._seen = "", 0.0, self._patched
            self._disarm()                   # the game has its options: Faceoff's settings as they were, also for online play
        elif self._state == "play" and self._locked and not self._offline and self._found and FO.online_id(self._found):
            self._disarm()                   # Faceoff got its online ID after START: both out, the next START asks
            self._state, self._began, self._start_error = "", 0.0, "FACEOFF HAS AN ONLINE ID NOW: PRESS START AGAIN"
        elif self._wait_until and time.time() > self._wait_until:
            self._state, self._wait_until, self._start_error, self._began = "", 0.0, "NHL 27 DID NOT START", 0.0
        if self._running and self._began and self._patched and not self._active:
            self._active = FO.loaded(self.faceoff(), self._began)
        if was and not self._running:
            self._began = 0.0
        if not self._state:
            self._keep()
        if before != (self._running, self._state, self._start_error, self._active):
            self.changed.emit()
