"""DESIGN page (MODS mode): own jerseys from the parts of the game's create-a-team editor, with logos of the game or own pictures anywhere on them.

Each has its own folder, <home>/custom/jerseys/<name>/: jersey.json, the pictures of its logos and preview.png. A jersey needs two things to be
in the game: its line and colours in a custom roster (nhl27core.jerseybuild, saved by app.jerseyunlock_page together with everything else
pending there), and its finished picture in the second game folder, in the place of one of the game's own designs ("slot"; app.scorebug_page makes
the folder). The name and the numbers are drawn by the game. Registered in QML as `Maker`; pictures are image://maker/<what>/..."""
from __future__ import annotations

import copy
import hashlib
import json
import queue
import random
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQml import QQmlImageProviderBase
from PySide6.QtQuick import QQuickImageProvider

from app import customs, gearview, jerseyart as A
from app.jerseyparts import Parts
from app.teams_page import PALETTE, colour, number
from nhl27core import faceoff as FO, jerseybuild as JB, rostertables as RT, store, tdb
from nhl27core.gamefiles import gamefolder as GF
from nhl27core.gamefiles.archive import GameFilesError

FILE, PREVIEW = "jersey.json", "preview.png"
ERRORS = (OSError, ValueError, LookupError, GameFilesError, StopIteration)
NEW = {"name": "", "team": -1, "cut": 2, "design": 7, "slot": 7, "variant": 0, "tie": False, "font": 0, "sock": 1, "pant": 0, "colours": {}, "logos": [], "was": [], "used": False}
PLACE = {"source": "", "x": 0.5, "y": 0.742, "size": 0.17, "turn": 0.0, "colours": []}
TABS = (("design", "DESIGN"), ("text", "NUMBERS"), ("logos", "LOGOS"), ("socks", "SOCKS"), ("pants", "PANTS"), ("gear", "GEAR"))
LIST = {"text": ("font", "fonts"), "socks": ("sock", "socks"), "pants": ("pant", "pants")}         # tab: part, list of the options
GEAR = {"helmet": 3, "gloves": 12}
SPOTS = {"CHEST": (0.5, 0.742, 0.17, 0), "LEFT SHOULDER": (0.61, 0.501, 0.055, -90), "RIGHT SHOULDER": (0.39, 0.501, 0.055, 90),
         "LEFT SLEEVE": (0.88, 0.501, 0.07, -90), "RIGHT SLEEVE": (0.12, 0.501, 0.07, 90), "BACK": (0.5, 0.07, 0.07, 180)}
SIZES = (0.008, 0.6)
UNDO = 60


def upright(x, y) -> int:
    """How a logo has to be turned to stand upright there: the jersey's picture shows the sleeves lying and the back upside down."""
    if x < 0.32 or x > 0.68:
        return 90 if x < 0.5 else -90
    if 0.43 < y < 0.58:                                     # the shoulders
        return 90 if x < 0.46 else -90 if x > 0.54 else 0
    return 180 if y <= 0.43 else 0


class MakerPictures(QQuickImageProvider):
    def __init__(self, board):
        super().__init__(QQmlImageProviderBase.ImageType.Image)
        self.board, self.stage, self.gear = board, A.blank(8, 8), {}

    def requestImage(self, name, size, wanted):
        im = self._find(*(name.split("/") + ["", "", ""])[:3])
        size.setWidth(im.width())
        size.setHeight(im.height())
        if 0 < wanted.width() < im.width():
            im = im.scaled(QSize(wanted.width(), max(1, wanted.height())), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return im

    def _find(self, what, a, b) -> QImage:
        if what == "stage":
            return self.stage
        if what == "glow":
            return A.glow()
        if what == "gear":
            return self.gear.get(a, A.blank(8, 8))
        if what == "logo":
            return QImage(str(self.board.parts.dir / "logos" / f"{int(a)}.png"))
        if what == "own":
            return QImage(str(self.board.preview(a)))
        if what == "placed":
            return self.board.placed(int(a))
        return self.board.tile(what, int(a))


class JerseyMaker(QObject):
    changed = Signal()
    tilesChanged = Signal()
    _done = Signal(object)

    def __init__(self, backend, unlock, scorebug):
        super().__init__()
        self.b, self.un, self.sb = backend, unlock, scorebug
        self.parts, self.picture = Parts(backend.home.root / "kit"), MakerPictures(self)
        self._all: dict[str, dict] = {}                      # folder name: the jersey
        self._pick, self._tab, self._view, self._find, self._logo = "", "design", "front", "", -1
        self._want: dict[str, bool] = {}                     # folder name: in the roster or not, as chosen since it was opened
        self._there, self._there_of = {}, None
        self._options, self._mem, self._asked, self._work = None, {}, set(), queue.Queue()
        self._reading, self._msg, self._ok, self._count, self._tiles = "", "", True, 0, 0
        self._undo: list[dict] = []
        self._held, self._filling = None, False
        self._state = None, ""
        self._load()
        self._pick = next(iter(self._all), "")
        self._draw_soon = QTimer(self, singleShot=True, interval=0)
        self._draw_soon.timeout.connect(self._draw)
        self._draw_fine = QTimer(self, singleShot=True, interval=140)     # every pixel, once nothing moves any more
        self._draw_fine.timeout.connect(lambda: self._draw(True))
        self._later_write = QTimer(self, singleShot=True, interval=500)
        self._later_write.timeout.connect(self._write)
        self._done.connect(lambda f: f())
        unlock.maker, scorebug.shirts = self, self
        unlock.changed.connect(self.changed)
        scorebug.changed.connect(self.changed)
        scorebug.changed.connect(unlock.changed)

    # ------------------------------------------------------------ folders
    def _dir(self) -> Path:
        return customs.place(self.b.home, "jerseys")

    def _load(self):
        for f in sorted(self._dir().glob(f"*/{FILE}"), key=lambda f: f.parent.name.lower()):
            try:
                d = self._checked(json.loads(f.read_text(encoding="utf-8")))
            except ERRORS:
                continue
            self._all[f.parent.name] = d

    @staticmethod
    def _checked(d) -> dict:
        """What was read, with everything a jersey needs and nothing of a wrong kind."""
        def like(got, want):
            return {k: got[k] if isinstance(got.get(k), (int, float) if isinstance(v, float) else type(v)) else copy.deepcopy(v) for k, v in want.items()}
        out = like(d, NEW)
        out["colours"] = {k: [int(c) & 0xFFFFFF for c in v][:15] for k, v in out["colours"].items() if k in JB.PARTS}
        for k in JB.PARTS:
            out["colours"].setdefault(k, 15 * [0])
        out["logos"] = [like(x, PLACE) for x in out["logos"] if isinstance(x, dict)]
        out["was"] = [[int(t), str(a)] for t, a in out["was"]]
        return out

    def _j(self) -> dict | None:
        return self._all.get(self._pick)

    def _write(self):
        d = self._j()
        if d:
            self._save_file(self._pick)
            if self._mem.get(("side", d["cut"], "front")) and self._base(d):
                flat = self._flat(d, text=False, chosen=False)
                self._drafts(("side", d["cut"], "front")).show(flat).scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(str(self._dir() / self._pick / PREVIEW))
                self.changed.emit()

    def _save_file(self, key):
        store.atomic_write_json(self._dir() / key / FILE, self._all[key])

    def flush(self):
        if self._later_write.isActive():
            self._later_write.stop()
            self._write()

    def preview(self, key) -> Path:
        return self._dir() / key / PREVIEW

    def _preview_url(self, key) -> str:
        try:
            return f"image://maker/own/{QUrl.toPercentEncoding(key).data().decode()}/{self.preview(key).stat().st_mtime_ns}"
        except OSError:
            return ""

    # ------------------------------------------------------------ reading the game, one thing after the other
    def _ask(self, key, make):
        """What `make` gives, when it has been read; None until then."""
        if key in self._mem:
            return self._mem[key]
        if key not in self._asked:
            self._asked.add(key)
            self._work.put((key, make))
            if not getattr(self, "_worker", None):
                self._worker = threading.Thread(target=self._run, daemon=True)
                self._worker.start()
        return None

    def _run(self):
        while True:
            key, make = self._work.get()
            try:
                got = make()
            except ERRORS as e:
                self._done.emit(lambda e=e, key=key: self._read_failed(key, e))
            else:
                self._done.emit(lambda got=got, key=key: self._read(key, got))

    def _read(self, key, got):
        self._mem[key] = got
        for kind, many in (("jersey", 3), ("seams", 4), ("side", 5)):          # the large ones: only the latest stay
            for old in [k for k in self._mem if k[0] == kind][:-many]:
                del self._mem[old]
                self._asked.discard(old)
                self._mem.pop(("draft", *old), None)
        if key[0] == "tile":
            self._new_tiles()
        if key == "options":
            self._options, self._reading = got, ""
            self._new_tiles()
            self._fix_slots()
            self._fill()
        self._redraw()

    def _read_failed(self, key, e):
        self._mem[key] = None
        self._reading = ""
        self._say(f"NOT READ: {e}", False)

    @Slot()
    def open(self):
        """The page is shown."""
        if self._options is None and "options" not in self._asked:
            game = self.sb.game()

            def make():
                self.parts.open(game)
                return self.parts.options()
            self._reading = "READING THE GAME"
            self._ask("options", make)
        self.un.refresh()
        self._redraw()

    def _fill(self):
        """The small pictures, beside everything else; the page shows them as they come."""
        last = [time.monotonic()]

        def tell():
            if time.monotonic() - last[0] > 1.5:
                last[0] = time.monotonic()
                self._done.emit(self._new_tiles)

        def run():
            try:
                self.parts.fill(self._options, tell)
            except ERRORS:
                pass                                         # the tiles stay empty; choosing them works
            self._done.emit(lambda: (setattr(self, "_filling", False), self._new_tiles()))
        self._filling = True
        threading.Thread(target=run, daemon=True).start()

    def _new_tiles(self):
        self._tiles += 1
        self.tilesChanged.emit()

    def busy(self) -> bool:
        """Something is still being read or drawn."""
        return any(k not in self._mem for k in self._asked) or self._draw_soon.isActive() or self._draw_fine.isActive() or self._filling

    # ------------------------------------------------------------ drawing
    def _option(self, kind, n, cut=None) -> dict:
        return next((x for x in (self._options or {}).get(kind, ()) if x["id"] == n and (cut is None or x["cut"] == cut)), {})

    def _part(self, kind, cut, n):
        return self._ask((kind, cut, n), lambda: self.parts.part(kind, cut, n)) if self._options else None

    def _base(self, d) -> QImage | None:
        part = self._part("jersey", d["cut"], d["design"])
        if part is None:
            return None
        key = d["cut"], d["design"], tuple(d["colours"]["jersey"])
        if getattr(self, "_mixed", (None,))[0] != key:
            self._mixed = key, part.mix(d["colours"]["jersey"], d["colours"]["jersey"][0])
        return self._mixed[1]

    def _art(self, logo, key=None) -> QImage | None:
        """The picture of a placed logo in its colours."""
        kind, _, name = logo["source"].partition(":")
        if kind == "file":
            at = self._dir() / (key or self._pick) / Path(name).name
            if ("file", str(at)) not in self._mem:
                im = QImage(str(at))
                self._mem["file", str(at)] = im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied) if not im.isNull() else None
            return self._mem["file", str(at)]
        one = self._option("logos", int(name) if name.isdigit() else -1)
        got = self._ask(("logo", one["id"]), lambda: self.parts.logo(one)) if one else None
        return self._coloured(one["id"], got, logo["colours"]) if got else None

    def _coloured(self, n, got, colours) -> QImage:
        if isinstance(got, QImage):
            return got
        key = "art", n, tuple(colours)
        if key not in self._mem:
            for old in [k for k in self._mem if k[0] == "art"][:-40]:
                del self._mem[old]
            self._mem[key] = A.trim(got[0].cut(colours, got[1]))
        return self._mem[key]

    def _flat(self, d, text=True, chosen=True) -> QImage:
        flat = self._base(d).copy()
        for n, logo in enumerate(d["logos"]):
            art = self._art(logo)
            if art and not art.isNull():
                A.put(flat, art, logo)
        if text:
            letters, spots = self._letters(d), self._ask(("spots", d["cut"], d["design"]), lambda: self.parts.spots(d["cut"], d["design"]))
            if letters and spots:
                letters.put(flat, letters.part.cut(d["colours"]["text"]), spots)
        if chosen:
            self._frame(d, flat)
        return flat

    def _frame(self, d, flat):
        if self._tab == "logos" and 0 <= self._logo < len(d["logos"]) and (art := self._art(d["logos"][self._logo])):
            A.frame(flat, art, d["logos"][self._logo])

    def _letters(self, d):
        part = self._part("font", 1, d["font"])
        if part and ("letters", d["font"]) not in self._mem:
            self._mem["letters", d["font"]] = A.Letters(part)
        return self._mem.get(("letters", d["font"]))

    def _redraw(self):
        self._draw_soon.start()
        self.changed.emit()

    def _drafts(self, key):
        """A side with fewer pixels, quick enough to follow the mouse."""
        if ("draft", *key) not in self._mem:
            self._mem["draft", *key] = self._mem[key].smaller(A.DRAFT)
        return self._mem["draft", *key]

    def _draw(self, fine=False):
        d = self._j()
        if d and self._options:
            base = self._base(d)
            side = self._ask(("side", d["cut"], self._view), lambda v=self._view: self.parts.side(d["cut"], v)) if self._view != "flat" else True
            if base and side:
                flat = self._flat(d, chosen=side is True)
                if side is not True:
                    seams = self._ask(("seams", d["cut"], d["design"]), lambda: self.parts.seams(d["cut"], d["design"]))
                    if seams:
                        A.lay(flat, seams)
                    self._frame(d, flat)
                    key = "side", d["cut"], self._view
                    if getattr(self, "_shown_side", key) != key and self._shown_side in self._mem:
                        self._mem[self._shown_side].rest()
                        self._drafts(self._shown_side).rest()
                    self._shown_side = key
                    if not fine:
                        side = self._drafts(key)
                        self._draw_fine.start()
                    elif seams:                              # the other sides, before someone wants them
                        for view in A.VIEWS:
                            self._ask(("side", d["cut"], view), lambda v=view: self.parts.side(d["cut"], v))
                    flat = side.show(flat)
                self.picture.stage = flat
                self._count += 1
            if not self.preview(self._pick).is_file() and base:
                self._ask(("side", d["cut"], "front"), lambda: self.parts.side(d["cut"], "front"))
                self._later_write.start()
            if self._tab == "gear":
                layers = self._ask("gear", lambda: gearview.layers(self.parts.game, self.b.home.root / "gear"))
                if layers:
                    self.picture.gear = {k: gearview.mix(layers[k], d["colours"][k]) for k in GEAR}
                    self._count += 1
        self.changed.emit()

    def tile(self, what, n) -> QImage:
        d = self._j()
        part = self.parts.small(what, d["cut"] if what == "jersey" else 1, n) if d and self._options else None
        if part is None:
            return A.blank(8, 8)
        colours = d["colours"][{"jersey": "jersey", "font": "text", "sock": "socks", "pant": "pants"}[what]]
        if what == "font":
            return A.trim(part.cut(colours))
        im = part.mix(colours, colours[0])
        if what != "jersey":
            return im
        side = self._ask(("tile", d["cut"]), lambda: self.parts.tile(d["cut"]))
        return side.show(im) if side else A.blank(8, 8)

    def placed(self, n) -> QImage:
        d = self._j()
        return (self._art(d["logos"][n]) if d and n < len(d["logos"]) else None) or A.blank(8, 8)

    # ------------------------------------------------------------ the roster (app.jerseyunlock_page)
    def _now(self) -> dict:
        """The built jerseys of the open roster."""
        dec = self.un._dec
        if self._there_of is not dec:
            self._there_of, self._there, self._want = dec, JB.there(dec) if dec else {}, {}
        return self._there

    def _built(self, d) -> dict:
        light = sum((d["colours"]["jersey"][0] >> s & 255) * k for s, k in ((16, 3), (8, 6), (0, 1))) > 1700
        return {"team": d["team"], "style": d["cut"], "design": d["slot"], "variant": d["variant"], "tie": d["tie"], "font": d["font"], "sock": d["sock"], "pant": d["pant"],
                "light": light, "colours": d["colours"]}

    def _lines(self, d) -> list[tuple[int, str]]:
        """Where it is in the open roster: only lines the app wrote for it."""
        return [(t, a) for t, a in d["was"] if (t, a) in self._now()]

    def _wanted(self, key) -> bool:
        there = bool(self._lines(self._all[key]))
        return self._want.get(key, there)

    def changes(self) -> tuple[list[dict], list[tuple[int, str]]]:
        """(jerseys to put into the open roster, lines to take out) for `rosters.save_new`."""
        add, out = [], []
        for key, d in self._all.items():
            have, j = self._lines(d), self._built(d)
            line = d["team"], JB.address(j)
            if self._wanted(key):
                if line not in have or not JB.same(j, self._now()[line]):
                    add.append(j)
                out += [x for x in have if x != line]
            else:
                out += have
        return add, out

    def pending(self) -> int:
        add, out = self.changes()
        return len({j["variant"] for j in add} | {int(a.split("_")[2]) for _, a in out})

    def extra(self, team=None) -> int:
        """How many lines more the roster gets; team: only its."""
        add, out = self.changes()
        have = self._now()
        return sum((j["team"], JB.address(j)) not in have for j in add if team in (None, j["team"])) - sum(t == team or team is None for t, _ in out)

    def menu(self, team, lines) -> list[str]:
        """The addresses of a team's menu with what is pending here."""
        add, out = self.changes()
        new = [JB.address(j) for j in add if j["team"] == team]
        return [a for a in lines if (team, a) not in out] + [a for a in new if a not in lines]

    def shown(self, team, address) -> dict | None:
        """{"name", "pic"} of a line that is a jersey of this page."""
        for key, d in self._all.items():
            if d["team"] == team and address == JB.address(self._built(d)) or [team, address] in d["was"]:
                return {"name": d["name"], "pic": self._preview_url(key)}
        return None

    def saved(self):
        """The roster was saved with `changes`; called before it is read again."""
        for key, d in self._all.items():
            if self._wanted(key):
                line = [d["team"], JB.address(self._built(d))]
                d["was"] = [x for x in d["was"] if x != line] + [line]
                d["used"] = True
                self._save_file(key)
        self._want = {}
        if not self._in_game():
            self.toGame()

    def _taken(self, but=None) -> set[tuple[int, int]]:
        """Designs whose picture is not free for another jersey."""
        got = {(d["cut"], d["slot"]) for k, d in self._all.items() if k != but}
        if self.un._dec:
            got |= JB.designs(self.un._dec, {(t, a) for d in self._all.values() for t, a in d["was"]})
        return got

    def _slot(self, d, but=None) -> int:
        """The design whose place the jersey takes: its own, which has the fitting seams, else one like it that nobody uses."""
        taken = self._taken(but)
        if (d["cut"], d["design"]) not in taken:
            return d["design"]
        alike = [x["id"] for x in self._options["designs"] if x["cut"] == d["cut"] and (d["cut"], x["id"]) not in taken]
        same = [n for n in alike if self._option("designs", n, d["cut"]).get("tie") == d["tie"]]
        got = next(iter(reversed(same or alike)), None)
        if got is None:
            raise ValueError("no design is left for another jersey of this cut")
        return got

    def _fix_slots(self):
        """Two jerseys never share a picture (a folder copied in by hand)."""
        seen = set()
        for key, d in self._all.items():
            if (d["cut"], d["slot"]) in seen or not self._option("designs", d["slot"], d["cut"]):
                d["design"] = d["design"] if self._option("designs", d["design"], d["cut"]) else next(x["id"] for x in self._options["designs"] if x["cut"] == d["cut"])
                d["slot"] = self._slot(d, key)
                self._save_file(key)
            seen.add((d["cut"], d["slot"]))

    def _variant(self, team) -> int:
        used = {d["variant"] for d in self._all.values()}
        free = JB.numbers(self.un._dec, team, self._art_number(team)) if self.un._dec else list(JB.FREE)
        got = next((v for v in free if v not in used), 0)
        if not got:
            raise ValueError("no number is left for another jersey")
        return got

    def _art_number(self, team) -> int:
        return next((n for n, row in self.un._owners.items() if row == team), -1)

    # ------------------------------------------------------------ the game folder (app.scorebug_page)
    def _mark(self, key) -> str:
        """What the finished picture of a jersey is made of."""
        d = self._all[key]
        h = hashlib.sha1(json.dumps([d["cut"], d["design"], d["colours"]["jersey"], d["logos"]], sort_keys=True).encode())
        for x in d["logos"]:
            if x["source"].startswith("file:"):
                f = self._dir() / key / Path(x["source"][5:]).name
                h.update(f.read_bytes() if f.is_file() else b"")
        return h.hexdigest()

    def state(self) -> str:
        """Which jerseys the game folder needs now; "" = none."""
        self.flush()
        return self._hash()

    def _hash(self) -> str:
        used = {k: json.dumps(d, sort_keys=True) for k, d in self._all.items() if d["used"]}
        if used != self._state[0]:
            self._state = used, hashlib.sha1("".join(f"{self._all[k]['cut']}/{self._all[k]['slot']}/{self._mark(k)}" for k in sorted(used)).encode()).hexdigest() if used else ""
        return self._state[1]

    def pictures(self):
        """Something to call off the main thread: {(cut, design): finished picture}."""
        self.flush()
        jobs = [(copy.deepcopy(d), key, self._mark(key)) for key, d in self._all.items() if d["used"]]
        folder, game = self._dir(), self.sb.game()

        def work():
            if not jobs:
                return {}
            parts = Parts(self.parts.home)
            parts.open(game)
            known = {x["id"]: x for x in parts.options()["logos"]}
            out = {}
            for d, key, mark in jobs:
                logos = []
                for x in d["logos"]:
                    kind, _, name = x["source"].partition(":")
                    if kind == "file":
                        im = QImage(str(folder / key / Path(name).name)).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
                    else:
                        got = parts.logo(known[int(name)])
                        im = got if isinstance(got, QImage) else A.trim(got[0].cut(x["colours"], got[1]))
                    if not im.isNull():
                        logos.append((im, x))
                out[d["cut"], d["slot"]] = parts.finished(d["cut"], d["design"], d["colours"]["jersey"], logos, mark)
            parts.only({mark for *_, mark in jobs})
            return out
        return work

    def _in_game(self) -> bool:
        made = GF.state(self.sb.folder())
        want = self._hash()
        return not want or bool(made and not made["old"]) and self.b.home.settings().get("jerseys_made", "") == want

    @Slot()
    def toGame(self):
        self.sb.again(self.changed.emit)

    # ------------------------------------------------------------ changing it
    def _say(self, text, ok=True):
        self._msg, self._ok = str(text).upper(), ok
        self.changed.emit()

    def _before(self):
        """Keeps the jersey as it is for UNDO."""
        d = self._j()
        if d and (not self._undo or self._undo[-1] != d):
            self._undo = [*self._undo[1 - UNDO:], copy.deepcopy(d)]

    def _edited(self, tiles=False):
        self._msg = ""
        self._later_write.start()
        if tiles:
            self._new_tiles()
        self._redraw()

    @Slot()
    def undo(self):
        d = self._j()
        while self._undo and self._undo[-1] == d:
            self._undo.pop()
        if self._undo and d:
            old = self._undo.pop()
            d.update({k: old[k] for k in ("team", "cut", "design", "slot", "tie", "font", "sock", "pant", "colours", "logos")})
            d["slot"] = self._slot(d, self._pick)
            self._logo = min(self._logo, len(d["logos"]) - 1)
            self._edited(True)

    def _team_colours(self, team) -> list[int]:
        if not self.un._dec:
            return [0x202020, 0xC8C8C8, 0xFFFFFF]
        t, c, low = tdb.TDB(self.un._dec).table(RT.TEAM), RT.codes(RT.TEAM), RT.lowest(RT.TEAM)
        row = RT.rows(t, c).get(team)
        got = [RT.read(t, c, row, n, low) for n in ("feprimarycolor", "fesecondarycolor", "fetertiarycolor")] if row is not None else []
        return list(dict.fromkeys(x for x in got if 0 <= x < 1 << 24)) or [0x202020]

    def _scheme(self, colours, rng=None) -> dict[str, list[int]]:
        """Colours for every part. rng: another mix of them each time."""
        c = list(dict.fromkeys([*colours[:2], 0xFFFFFF, *colours[2:]]))
        if rng:
            rng.shuffle(c)
        a, b, w = c[0], c[1 % len(c)], c[2 % len(c)]
        return {"jersey": ([a, b, w, a, w, b] * 3)[:15], "text": ([w if w != a else b, b, w if w != a else b] * 5)[:15], "socks": ([a, b, w] * 5)[:15], "pants": ([a, b, w] * 5)[:15],
                "helmet": [a, a, w] + 12 * [0], "gloves": ([a, a, b, w] * 4)[:15]}

    @Slot()
    def create(self):
        if not self._options:
            return
        self.flush()
        try:
            team = self._j()["team"] if self._j() else self.un._order_team()
            d = {**copy.deepcopy(NEW), "team": team, "colours": self._scheme(self._team_colours(team))}
            one = self._option("designs", d["design"], d["cut"]) or self._options["designs"][0]
            d.update(cut=one["cut"], design=one["id"], tie=one["tie"], variant=self._variant(team))
            d["slot"] = self._slot(d)
            folder = customs.make(self._dir(), "MY JERSEY")
        except ERRORS as e:
            return self._say(f"NOT MADE: {e}", False)
        d["name"] = folder.name
        self._all[folder.name] = d
        self._save_file(folder.name)
        self._open(folder.name)

    def _open(self, key):
        self.flush()
        self._pick, self._logo, self._undo, self._msg = key, -1, [], ""
        self._new_tiles()
        self._redraw()

    @Slot(str)
    def select(self, key):
        if key in self._all and key != self._pick:
            self._open(key)

    @Slot(str)
    def rename(self, text):
        text, d = " ".join(text.split())[:40], self._j()
        if not d or not text or text == d["name"] or self.sb._busy:
            return
        self.flush()
        d["name"] = text
        new = customs.rename(self._dir() / self._pick, text).name
        if new != self._pick:
            self._all = {new if k == self._pick else k: v for k, v in self._all.items()}
            if self._pick in self._want:
                self._want[new] = self._want.pop(self._pick)
            self._pick = new
            self._state = None, ""
        self._save_file(new)
        self.changed.emit()

    @Slot()
    def copy(self):
        d = self._j()
        if not d or not self._options:
            return
        self.flush()
        try:
            new = {**copy.deepcopy(d), "variant": self._variant(d["team"]), "was": [], "used": False}
            new["slot"] = self._slot(new)
            folder = customs.make(self._dir(), d["name"])
            for x in d["logos"]:
                if x["source"].startswith("file:"):
                    name = Path(x["source"][5:]).name
                    (folder / name).write_bytes((self._dir() / self._pick / name).read_bytes())
        except ERRORS as e:
            return self._say(f"NOT COPIED: {e}", False)
        new["name"] = folder.name
        self._all[folder.name] = new
        self._save_file(folder.name)
        self._open(folder.name)

    @Slot()
    def remove(self):
        """Its folder away (the page has asked). Not while the open roster has it."""
        d = self._j()
        if not d or self._lines(d) or self.sb._busy:
            return
        self._later_write.stop()
        keys = list(self._all)
        at = keys.index(self._pick)
        customs.remove(self._dir() / self._pick)
        del self._all[self._pick]
        self._want.pop(self._pick, None)
        keys.pop(at)
        self._open(keys[min(at, len(keys) - 1)] if keys else "")

    @Slot(str)
    def setTeam(self, label):
        row = next((r for r, name in self.un._teams().items() if name == label), None)
        d = self._j()
        if row is None or not d or row == d["team"]:
            return
        self._before()
        d["team"] = row
        if self.un._dec and [row, JB.address(self._built(d))] not in d["was"] and d["variant"] not in JB.numbers(self.un._dec, row, self._art_number(row)):
            d["variant"] = self._variant(row)
        self._edited()

    @Slot(str)
    def setTab(self, tab):
        self._tab = tab
        self._new_tiles()
        self._redraw()

    @Slot(str)
    def setView(self, view):
        if view == "flat" or view in A.VIEWS:
            self._view = view
            self._redraw()

    @Slot(int, int)
    def setDesign(self, cut, n):
        d, one = self._j(), self._option("designs", n, cut)
        if not d or not one or (d["cut"], d["design"]) == (cut, n):
            return
        self._before()
        new = {**d, "cut": cut, "design": n, "tie": one["tie"]}
        try:
            new["slot"] = self._slot(new, self._pick)
        except ValueError as e:
            return self._say(e, False)
        d.update(new)
        self._edited()

    @Slot(str)
    def setCut(self, label):
        cut = {"ADIDAS": 2, "CLASSIC": 1}.get(label)
        d = self._j()
        if d and cut and cut != d["cut"] and self._options:
            n = d["design"] if self._option("designs", d["design"], cut) else next(x["id"] for x in self._options["designs"] if x["cut"] == cut)
            self.setDesign(cut, n)
            self._new_tiles()

    @Slot(int)
    def choose(self, n):
        """A tile of the open tab."""
        d = self._j()
        if not d:
            return
        if self._tab == "design":
            self.setDesign(d["cut"], n)
        elif self._tab == "logos":
            self.addLogo(n)
        elif self._tab in LIST and self._option(LIST[self._tab][1], n) and d[LIST[self._tab][0]] != n:
            self._before()
            d[LIST[self._tab][0]] = n
            self._edited()

    @Slot(str, int, str)
    def setColour(self, part, zone, text):
        d, v = self._j(), number(text)
        if d and v is not None and part in d["colours"] and 0 <= zone < 15 and d["colours"][part][zone] != v:
            self._before()
            d["colours"][part][zone] = v
            self._edited(True)

    @Slot()
    def teamColours(self):
        self._recolour(None)

    @Slot()
    def shuffle(self):
        self._recolour(random.Random())

    def _recolour(self, rng):
        d = self._j()
        if d:
            self._before()
            d["colours"] = self._scheme(self._team_colours(d["team"]), rng)
            self._edited(True)

    # ------------------------------------------------------------ logos
    def _now_logo(self) -> dict | None:
        d = self._j()
        return d["logos"][self._logo] if d and 0 <= self._logo < len(d["logos"]) else None

    def _add(self, source, colours=()):
        d = self._j()
        self._before()
        spot = {"back": "BACK", "left": "LEFT SLEEVE", "right": "RIGHT SLEEVE"}.get(self._view, "CHEST")
        x, y, size, turn = SPOTS[spot]
        while any(abs(l["x"] - x) < 0.005 and abs(l["y"] - y) < 0.005 for l in d["logos"]):
            x, y = (x, y + 0.03) if y < 0.93 else (x, 0.66)
        d["logos"].append({**PLACE, "source": source, "x": x, "y": y, "size": size, "turn": float(turn), "colours": list(colours)})
        self._logo = len(d["logos"]) - 1
        self._edited()

    def addLogo(self, n):
        """A logo of the game; its colours are the jersey's that are as dark as the game's greys."""
        one, d = self._option("logos", n), self._j()
        if one and d:
            c = list(dict.fromkeys([*d["colours"]["jersey"][:3], 0xFFFFFF, 0x000000]))
            self._add(f"game:{n}", [] if one["fixed"] else ([c[1 % len(c)], 0xFFFFFF, 0x000000, c[0], c[2 % len(c)]] * 3)[:15])

    @Slot(str)
    def addPicture(self, url):
        """An own picture as a logo: kept beside the jersey."""
        if not self._j():
            return
        path = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)
        im = A.read(path)
        if im.isNull():
            return self._say("THIS PICTURE CAN'T BE READ OR IS TOO SMALL", False)
        folder = self._dir() / self._pick
        base, n = customs.clean(path.stem), 1
        name = f"{base}.png"
        while (folder / name).exists() or name.lower() == PREVIEW:
            n += 1
            name = f"{base} {n}.png"
        if not im.save(str(folder / name)):
            return self._say("THE PICTURE COULD NOT BE KEPT", False)
        self._add(f"file:{name}")

    @Slot(int)
    def pickLogo(self, n):
        self._logo = n
        self._redraw()

    @Slot()
    def dropLogo(self):
        d = self._j()
        if self._now_logo():
            self._before()
            del d["logos"][self._logo]                       # its picture stays in the folder: UNDO needs it
            self._logo = min(self._logo, len(d["logos"]) - 1)
            self._edited()

    @Slot(bool)
    def copyLogo(self, other):
        """Once more beside it, or on the other side of the jersey."""
        l = self._now_logo()
        if l:
            self._before()
            new = copy.deepcopy(l)
            if other:
                new["x"], new["turn"] = 1 - l["x"], -l["turn"]
            elif l["x"] < 0.32 or l["x"] > 0.68:             # along the sleeve
                new["x"] = l["x"] + (-1 if l["x"] < 0.5 else 1) * 1.15 * l["size"] if 0.06 < l["x"] < 0.94 else 0.5 + (l["x"] - 0.5) * 0.6
            else:
                new["y"] = min(0.97, l["y"] + 0.04)
            d = self._j()
            d["logos"].append(new)
            self._logo = len(d["logos"]) - 1
            self._edited()

    @Slot(int)
    def raiseLogo(self, by):
        d, n = self._j(), self._logo + by
        if self._now_logo() and 0 <= n < len(d["logos"]):
            self._before()
            d["logos"][self._logo], d["logos"][n] = d["logos"][n], d["logos"][self._logo]
            self._logo = n
            self._edited()

    @Slot(str)
    def toSpot(self, name):
        if self._now_logo() and name in SPOTS:
            x, y, size, turn = SPOTS[name]
            self._change(x=x, y=y, size=size, turn=turn)

    def _change(self, keep=True, **to):
        l = self._now_logo()
        if l:
            if keep:
                self._before()
            l.update({k: float(v) for k, v in to.items()})
            l["x"], l["y"] = min(max(l["x"], 0.0), 1.0), min(max(l["y"], 0.0), 1.0)
            l["size"] = min(max(l["size"], SIZES[0]), SIZES[1])
            l["turn"] = (l["turn"] + 180) % 360 - 180
            self._edited()

    @Slot(float)
    def setSize(self, v):
        self._change(size=v)

    @Slot(float)
    def setTurn(self, v):
        """As it is seen on the jersey: 0 = upright."""
        l = self._now_logo()
        if l:
            self._change(turn=upright(l["x"], l["y"]) + v)

    @Slot(float)
    def zoom(self, by):
        l = self._now_logo()
        if l and self._tab == "logos":
            self._change(size=l["size"] * by)

    @Slot(float, float)
    def nudge(self, dx, dy):
        """One small step, as it is seen."""
        l = self._now_logo()
        if l and self._tab == "logos":
            up = 0 if self._view == "flat" else upright(l["x"], l["y"])
            x, y = {0: (dx, dy), 90: (-dy, dx), -90: (dy, -dx), 180: (-dx, -dy)}[up]
            self._change(x=l["x"] + x / 400, y=l["y"] + y / 400)

    @Slot(int, str)
    def setLogoColour(self, zone, text):
        l, v = self._now_logo(), number(text)
        if l and v is not None and 0 <= zone < len(l["colours"]) and l["colours"][zone] != v:
            self._before()
            l["colours"][zone] = v
            self._edited()

    def _at(self, x, y):
        if self._view == "flat":
            return (x, y) if 0 <= x < 1 and 0 <= y < 1 else None
        side = self._mem.get(("side", self._j()["cut"], self._view)) if self._j() else None
        return side.place(x, y) if side else None

    @Slot(float, float, result=bool)
    def grab(self, x, y):
        """The logo under the mouse, the one on top first."""
        spot, d, self._held = self._at(x, y), self._j(), None
        if not spot or not d:
            return False
        for n in sorted(range(len(d["logos"])), key=lambda n: (n != self._logo or self._tab != "logos", -n)):
            art = self._art(d["logos"][n])
            if art and A.hit(d["logos"][n], art.height() / art.width(), *spot):
                self._before()
                self._logo, self._held = n, (d["logos"][n]["x"] - spot[0], d["logos"][n]["y"] - spot[1])
                if self._tab != "logos":
                    self.setTab("logos")
                self._redraw()
                return True
        if self._tab == "logos" and self._logo >= 0:
            self.pickLogo(-1)
        return False

    @Slot(float, float)
    def drag(self, x, y):
        spot, l = self._at(x, y), self._now_logo()
        if spot and l and self._held:
            to = spot[0] + self._held[0], spot[1] + self._held[1]
            was, now = upright(l["x"], l["y"]), upright(*to)
            if was != now:                                   # from the chest onto a sleeve: it stays upright
                self._held = 0.0, 0.0
                to = spot
                now = upright(*to)
            self._change(False, x=to[0], y=to[1], turn=l["turn"] + now - was)

    @Slot()
    def drop(self):
        self._held = None

    @Slot(str)
    def search(self, text):
        self._find = text
        self._new_tiles()

    # ------------------------------------------------------------ the roster and the game
    @Slot()
    def toggle(self):
        d = self._j()
        if d and self.un._dec and d["team"] in self.un._teams():
            now = self._wanted(self._pick)
            line = d["team"], JB.address(self._built(d))
            if not now and not d["was"] and line in self._now():        # the number is another jersey's in this roster
                try:
                    d["variant"] = self._variant(d["team"])
                except ValueError as e:
                    return self._say(e, False)
                self._save_file(self._pick)
            if not now and not self._lines(d):
                if self.un._room + len(self.un._out) - len(self.un._add) - self.extra() < 1:
                    return self._say("THE ROSTER IS FULL", False)
            self._want[self._pick] = not now
            self._msg = ""
            self.un.changed.emit()

    # ------------------------------------------------------------ what the page shows
    def _get_tiles(self) -> list[dict]:
        d, o = self._j(), self._options
        if not d or not o:
            return []
        if self._tab == "design":
            return [{"id": x["id"], "url": f"image://maker/jersey/{x['id']}/{self._tiles}"} for x in o["designs"] if x["cut"] == d["cut"]]
        if self._tab in LIST:
            part, key = LIST[self._tab]
            return [{"id": x["id"], "url": f"image://maker/{part}/{x['id']}/{self._tiles}"} for x in o[key]]
        if self._tab == "logos":
            words = self._find.lower().split()
            return [{"id": x["id"], "url": f"image://maker/logo/{x['id']}/{self._tiles if self._filling else 0}"} for x in o["logos"] if all(w in x["name"].lower() for w in words)]
        return []

    tiles = Property("QVariantList", _get_tiles, notify=tilesChanged)

    def _swatches(self, d) -> list[dict]:
        def row(part, zones, names=None):
            return [{"part": part, "zone": z, "label": names[z] if names else "", "value": colour(d["colours"][part][z])} for z in zones]
        if self._tab == "design":
            got = self._mem.get(("jersey", d["cut"], d["design"]))
            return row("jersey", [z - 1 for z in sorted(got.shares)] if got else range(min(15, self._option("designs", d["design"], d["cut"]).get("zones", 3))))
        if self._tab == "text":
            one = self._option("fonts", d["font"])
            return row("text", range(min(15, one.get("zones", 0))), self._ask(("names", d["font"]), lambda: self.parts.names(d["font"])))
        if self._tab in LIST:
            part, key = LIST[self._tab]
            got = self._ask(("zones", part, d[part]), lambda: self.parts.small(part, 1, d[part]))
            return row(self._tab, [z - 1 for z in sorted(got.shares)] if got else range(min(15, self._option(key, d[part]).get("zones", 1))))
        return [x for part, n in GEAR.items() for x in row(part, range(n))] if self._tab == "gear" else []

    def _logo_info(self, d) -> dict:
        l = self._now_logo()
        if not l:
            return {}
        kind, _, name = l["source"].partition(":")
        got = self._mem.get(("logo", int(name))) if kind == "game" and name.isdigit() else None
        zones = sorted(got[0].shares) if isinstance(got, tuple) else []
        return {"size": l["size"], "turn": (l["turn"] - upright(l["x"], l["y"]) + 180) % 360 - 180, "name": Path(name).stem if kind == "file" else self._option("logos", int(name)).get("name", "").replace("_", " "),
                "colours": [{"zone": z - 1, "value": colour(l["colours"][z - 1])} for z in zones if z <= len(l["colours"])], "first": self._logo == 0, "last": self._logo == len(d["logos"]) - 1}

    def _get_info(self) -> dict:
        d, un = self._j(), self.un
        teams = un._teams() if un._dec else {}
        rows = []
        for key, x in self._all.items():
            have, want = bool(self._lines(x)), self._wanted(key)
            rows.append({"key": key, "name": x["name"], "team": teams.get(x["team"], "").split(" · ")[0], "pic": self._preview_url(key), "on": key == self._pick,
                         "state": "IN ROSTER" if have and want else "NEW" if want else "TAKEN OUT" if have else ""})
        out = {"reading": self._reading, "ready": self._options is not None, "rows": rows, "has": d is not None, "msg": self._msg, "ok": self._ok, "palette": [], "tab": self._tab,
               "tabs": [{"key": k, "label": t, "on": k == self._tab} for k, t in TABS], "views": [{"key": k, "label": k.upper(), "on": k == self._view} for k in (*A.VIEWS, "flat")],
               "inGame": self._in_game(), "start": "" if not self._hash() or not self._in_game() else f"CHOOSE THIS GAME IN FACEOFF:  {self.sb.folder()}" if FO.WINDOWS and self.sb._game() != self.sb.folder() else "START IT FROM NHL 27 MANAGER", "working": self.sb._busy, "gameMsg": "" if self.sb._ok else self.sb._msg, "teams": list(teams.values()), "query": self._find}
        if d:
            own = list(dict.fromkeys(colour(c) for c in [*self._team_colours(d["team"]), *d["colours"]["jersey"][:6]]))[:8]
            shown = self.picture.stage.width() > 8
            out |= {"name": d["name"], "team": teams.get(d["team"], ""), "cut": {2: "ADIDAS", 1: "CLASSIC"}[d["cut"]], "stage": f"image://maker/stage/{self._count}" if shown else "", "flat": self._view == "flat",
                    "chosen": {"design": d["design"], **{t: d[p] for t, (p, _) in LIST.items()}}.get(self._tab, -1), "swatches": self._swatches(d), "palette": [*own, *(c for c in PALETTE if c not in own)][:32],
                    "logos": [{"pic": f"image://maker/placed/{n}/{abs(hash((x['source'], tuple(x['colours']), self._art(x) is None, self._pick)))}", "on": n == self._logo} for n, x in enumerate(d["logos"])], "logo": self._logo_info(d), "spots": list(SPOTS),
                    "inRoster": self._wanted(self._pick), "canRemove": not self._lines(d), "canAdd": bool(un._dec) and d["team"] in teams, "canUndo": any(x != d for x in self._undo),
                    "folder": str(self._dir() / self._pick), "gear": [{"key": k, "pic": f"image://maker/gear/{k}/{self._count}"} for k in GEAR] if self._tab == "gear" and self.picture.gear else []}
        return out

    info = Property("QVariantMap", _get_info, notify=changed)
