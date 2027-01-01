"""TUNING page (MODS mode): the gameplay-preset editor.

Lists every setting of the player's own game that can be changed (read from its eboot.bin, nhl27core.gamepatch) by area, search
and favourites. What is typed makes a draft, kept in <home>/preset-draft.json until it is saved as a preset in <home>/presets.
Nothing is written to the game. Registered in QML as the singleton `Tuning`, its list as `Tuning.model`."""
from __future__ import annotations

import json
import math
import re
import threading

from PySide6.QtCore import Property, QAbstractListModel, QModelIndex, QObject, Qt, QTimer, Signal, Slot

from app.presets_page import _show
from nhl27core import gamepatch as GP, store, tuningtext as TT

ROLES = ("name", "label", "area", "kind", "normal", "range", "value", "error", "fav", "tip", "hint", "least", "most", "spot", "mid")
BASICS, FAVS, DRAFT, ALL = "*basics", "*fav", "*draft", ""       # the lists; any other key is an area, "=Puck" a group of BASICS
TEXTS = {"name": 60, "author": 40, "mod_version": 20, "description": 400}


def parse(kind, text):
    """The value that was typed: a number, True / False."""
    if kind == "bool":
        return text == "ON"
    t = text.strip().replace(",", ".")
    if not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d{1,2})?", t):
        raise GP.Refused("not a number")
    v = float(t)
    if kind == "int":
        if v != int(v):
            raise GP.Refused("needs a whole number")
        return int(v)
    return v


def typed(v):
    return _show(v) if isinstance(v, bool) else f"{v:.7g}" if isinstance(v, float) else str(v)


# The slider of a setting: the game's own value stands in the middle (at an end when there is nothing beyond it), so left is always
# less and right more. A range is often far wider than what makes sense (0 to 100 for a normal 0.1): halfway to an end is twice the
# normal value then, and the far end comes quickly after that.
def middle(s):
    return 0.0 if s.default <= s.least else 1.0 if s.default >= s.most else .5


def _half(s, span):
    """Which part of the way to an end lies in its first, even half; the rest is passed in growing steps."""
    return min(.5, max(1e-9, abs(s.default) / span)) if s.default else .5


def at(s, t):
    """The value at place t (0 to 1) of the slider."""
    m, t = middle(s), max(0.0, min(1.0, t))
    if abs(t - m) < .015:
        return s.default
    if s.type == "float" and t in (0.0, 1.0):
        return s.least if t == 0 else s.most
    normal = max(s.least, min(s.most, s.default))
    end, way = (s.most, (t - m) / (1 - m)) if t > m else (s.least, (m - t) / m)
    span = abs(end - normal)
    r = _half(s, span) if span else .5
    v = normal + (end - normal) * (2 * r * way if way <= .5 or r == .5 else r ** (2 - 2 * way))
    if s.type == "int":
        return int(max(s.least, min(s.most, round(v))))
    places = max(1 - math.floor(math.log10(x)) if (x := span * r) else 0, 2 - math.floor(math.log10(abs(v))) if v else 0)      # three digits, more in a narrow range
    return max(s.least, min(s.most, round(v, places)))


def spot(s, v):
    """Where a value stands on the slider."""
    m, normal = middle(s), max(s.least, min(s.most, s.default))
    v = max(s.least, min(s.most, v))
    end, room = (s.most, 1 - m) if v > normal else (s.least, -m)
    span = abs(end - normal)
    if not span or v == normal:
        return m
    r, part = _half(s, span), abs(v - normal) / span
    return m + room * (part / (2 * r) if part <= r or r == .5 else 1 - math.log(part) / math.log(r) / 2)


class SettingModel(QAbstractListModel):
    def __init__(self, board):
        super().__init__(board)
        self.board, self.names = board, []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.names)

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + i: ("s_" + r).encode() for i, r in enumerate(ROLES)}

    def data(self, index, role):
        i = role - Qt.ItemDataRole.UserRole
        if not index.isValid() or not 0 <= i < len(ROLES):
            return None
        return self.board.field(self.names[index.row()], ROLES[i])

    def show(self, names):
        self.beginResetModel()
        self.names = names
        self.endResetModel()

    def drop(self, name):
        """One row out, the others stay where they are."""
        if name in self.names:
            i = self.names.index(name)
            self.beginRemoveRows(QModelIndex(), i, i)
            del self.names[i]
            self.endRemoveRows()

    def touch(self, name=None):
        if self.names:
            a = self.names.index(name) if name in self.names else 0 if name is None else -1
            if a >= 0:
                self.dataChanged.emit(self.index(a), self.index(a if name else len(self.names) - 1))


class TuningBoard(QObject):
    changed = Signal()                       # the draft
    listChanged = Signal()                   # the settings, the filter
    saved = Signal()
    _read = Signal(object)

    def __init__(self, backend, presets):
        super().__init__()
        self.b, self.presets = backend, presets
        self._s: dict[str, tuple] = {}       # name -> (Setting, group, label on the page, the game's own label)
        self._where: dict[str, str] = {}     # name -> area
        self._side: set[str] = set()         # not about how a match plays: only shown when asked
        self._find: dict[str, str] = {}
        self._game = ("", "")
        self._state, self._error = "", ""    # "" | reading | ready | error
        self._query, self._area, self._areas = "", BASICS, []
        self._before = None                  # the list a search was started from
        self._more = bool(self.b.home.settings().get("tuning_all", False))
        self._sides = 0
        self._pending = None                 # a preset waiting for "discard the draft?"
        self._note = ""
        self.list = SettingModel(self)
        self._read.connect(self._on_read)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self._keep)
        self._d = self._blank()
        try:
            d = json.loads(self._file().read_text(encoding="utf-8"))
            if isinstance(d["texts"], dict) and all(isinstance(d[k], type(v)) for k, v in self._d.items()):
                self._d = {k: d[k] for k in self._d}
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def _file(self):
        return self.b.home.root / "preset-draft.json"

    def _blank(self):
        return {"key": "", "name": "", "author": str(self.b.home.settings().get("preset_author", "")), "mod_version": "1.0", "description": "",
                "tested": False, "dirty": False, "made_for": "", "texts": {}, "labels": {}}

    def _keep(self):
        try:
            store.atomic_write_json(self._file(), self._d)
        except OSError:
            pass

    def _touched(self, dirty=True):
        self._d["dirty"] = dirty
        self._note = ""
        self._timer.start()
        count = sum(n in self._find and all(w in self._find[n] for w in self._query.lower().split()) for n in self._d["texts"])
        if self._areas and self._areas[3]["count"] != count:
            self._areas[3]["count"] = count
            self.listChanged.emit()
        self.changed.emit()

    # ------------------------------------------------------------------ the settings of the game
    @Slot()
    def load(self):
        if self._state in ("reading", "ready"):
            return
        self._state = "reading"
        self.listChanged.emit()
        threading.Thread(target=self._read_worker, args=(self.presets.root(),), daemon=True).start()

    def _read_worker(self, root):
        try:
            g = GP.Game(root)
            self._read.emit(((g.title, g.version), self._named(g.all_settings())))
        except (GP.Refused, OSError, KeyError, ValueError) as e:
            self._read.emit(str(e) if isinstance(e, GP.Refused) else "NHL 27 not found")

    @staticmethod
    def _named(rows):
        return [(s, TT.group(s.name, g), TT.title(s.name, raw := GP.line(label, 160)), raw) for s, g, label in rows]

    @Slot(object)
    def _on_read(self, res):
        if isinstance(res, str):
            self._state, self._error = "error", res
        else:
            self._game, rows = res
            known = TT.basics()
            self._s = {r[0].name: r for r in rows}
            self._s = {n: self._s[n] for n in [n for n in known if n in self._s] + [n for n in self._s if n not in known]}    # BASICS first
            self._find = {n: f"{n} {label} {raw} {g} {f'{known[n].group} {known[n].tip}' if n in known else ''}".lower() for n, (_, g, label, raw) in self._s.items()}
            self._where = {n: TT.area(r[1]) for n, r in self._s.items()}
            self._side = {n for n, r in self._s.items() if TT.side(n, r[1])}
            self._state = "ready"
        self._filter()
        self.changed.emit()

    def field(self, name, what):
        s, group, label, _ = self._s[name]
        if what == "tip":
            return self._tip(name)
        if what == "area":
            b = TT.basics().get(name)
            return b.group if b else TT.where(group)
        if what == "hint":                   # under the name: what it does, else where it belongs
            b = TT.basics().get(name)
            return TT.where(group) if b is None else TT.effect(name) if self._area[:1] == "=" else f"{b.group}  ·  {TT.effect(name)}"
        if what in ("least", "most"):
            v = getattr(s, what)
            return "" if s.type == "bool" or v is None else _show(v)
        if what == "mid":
            return -1.0 if s.type == "bool" or s.least is None or s.most is None or s.most <= s.least else middle(s)
        if what == "spot":
            if self.field(name, "mid") < 0:
                return 0.0
            return spot(s, s.default if (v := self._value(name)) is None else v)
        if what == "range":
            return "" if s.type == "bool" else f"{'' if s.least is None else _show(s.least)} – {'' if s.most is None else _show(s.most)}"
        return {"name": name, "label": label, "kind": s.type, "normal": _show(s.default),
                "value": self._d["texts"].get(name, ""), "error": self._wrong(name).upper(), "fav": name in self._favs()}[what]

    def _tip(self, name):
        """What it changes (BASICS) or where it belongs and the game's own words for it (the rest); always the game's name."""
        _, group, label, raw = self._s[name]
        b = TT.basics().get(name)
        also = f"  ·  also {raw}" if GP.SECOND.fullmatch(raw) and raw != name else ""
        if b:
            return f"{b.title}\n{TT.tip(name)}{also}"
        said = [label] + ([raw] if raw.lower() != label.lower() and " " in raw else []) + [TT.where(group)]
        return "\n".join(said) + f"\n\nName in the game: {name}{also}"

    def _favs(self):
        return self.b.home.settings().get("preset_favourites", [])

    def _filter(self):
        words, favs, known = self._query.lower().split(), set(self._favs()), TT.basics()
        hits = [n for n, t in self._find.items() if all(w in t for w in words)]
        self._sides = sum(n in self._side for n in hits)
        if not self._more:                   # what is in the preset or a favourite always shows
            hits = [n for n in hits if n not in self._side or n in favs or n in self._d["texts"]]
        basic = [n for n in hits if n in known]
        a = self._area
        self._areas = [{"key": BASICS, "label": "BASICS", "count": len(basic)}, {"key": ALL, "label": "ALL SETTINGS", "count": len(hits)},
                       {"key": FAVS, "label": "★ FAVOURITES", "count": sum(n in favs for n in hits)},
                       {"key": DRAFT, "label": "IN THIS PRESET", "count": sum(n in self._d["texts"] for n in hits)}]
        if self._wide():
            count: dict[str, int] = {}
            for n in hits:
                count[self._where[n]] = count.get(self._where[n], 0) + 1
            self._areas += [{"key": x, "label": x.upper(), "count": count[x], "sub": True} for x in sorted(count, key=lambda x: (x == "Other", x.lower()))]
        else:
            groups = dict.fromkeys(b.group for b in known.values())
            count = {g: sum(known[n].group == g for n in basic) for g in groups}
            self._areas += [{"key": "=" + g, "label": g.upper(), "count": count[g], "sub": True} for g in groups]
        self.list.show([n for n in hits if a == ALL or (a == BASICS and n in known) or (a == FAVS and n in favs) or (a == DRAFT and n in self._d["texts"])
                        or (known[n].group == a[1:] if a[0] == "=" and n in known else self._where[n] == a)])
        self.listChanged.emit()

    def _wide(self):
        """The areas of all settings are listed, not the groups of BASICS."""
        return self._area == ALL or self._area[0] not in "*="

    @Slot(str)
    def search(self, text):
        self._query = text
        if text.strip() and self._area not in (ALL, FAVS, DRAFT):
            self._before, self._area = self._area, ALL          # a search looks everywhere
        elif not text.strip() and self._before is not None:
            self._area, self._before = self._before, None
        self._filter()

    @Slot(str)
    def setArea(self, key):
        self._area, self._before = key, None
        self._filter()

    @Slot()
    def toggleMore(self):
        """Also list what is not about how a match plays."""
        self._more = not self._more
        self.b.home.save_settings(tuning_all=self._more)
        if self._area not in {x["key"] for x in self._areas}:
            self._area = ALL
        self._filter()
        if self._area not in {x["key"] for x in self._areas}:
            self.setArea(ALL)

    @Slot(str)
    def toggleFavourite(self, name):
        favs = list(self._favs())
        favs.remove(name) if name in favs else favs.append(name)
        self.b.home.save_settings(preset_favourites=favs)
        self.list.touch(name)
        if self._areas:
            self._areas[2]["count"] += 1 if name in favs else -1
        if self._area == FAVS and name not in favs:
            self.list.drop(name)
        self.listChanged.emit()

    # ------------------------------------------------------------------ the draft
    def _wrong(self, name):
        """Why what was typed for this setting can't be used ("" = it can, or nothing was typed)."""
        text = self._d["texts"].get(name, "")
        if text == "" or self._state != "ready":
            return ""
        if name not in self._s:
            return "not in this game"
        try:
            GP.takes(self._s[name][0], parse(self._s[name][0].type, text))
        except GP.Refused as e:
            return str(e).removeprefix(name + ": ")
        return ""

    def _value(self, name):
        """What was typed, as a value; None = nothing, or nothing that can be used."""
        text = self._d["texts"].get(name, "")
        if text == "" or name not in self._s or self._wrong(name):
            return None
        return parse(self._s[name][0].type, text)

    def _same(self, name):
        """Typed, but it is the game's own value."""
        v = self._value(name)
        return v is not None and GP.same(self._s[name][0], v)

    @Slot(str)
    def settle(self, name):
        """The field was left: the game's own value is no change."""
        if self._same(name):
            self.reset(name)

    @Slot(str)
    def reset(self, name):
        self.setValue(name, "")
        if self._area == DRAFT:
            self.list.drop(name)
            self.listChanged.emit()

    @Slot(str, float, result=str)
    def at(self, name, t):
        """The value at a place of the slider, as text."""
        return typed(at(self._s[name][0], t))

    @Slot(str, float)
    def slide(self, name, t):
        v = at(s := self._s[name][0], t)
        self.setValue(name, "" if GP.same(s, v) else typed(v))

    @Slot(str, int)
    def nudge(self, name, way):
        """A small step up or down, also for whole numbers."""
        s = self._s[name][0]
        if self.field(name, "mid") < 0:
            return
        v = self._value(name)
        v = s.default if v is None else v
        if s.type == "int":
            new = max(s.least, min(s.most, v + way))
        else:
            new = at(s, spot(s, v) + .025 * way)
        self.setValue(name, "" if GP.same(s, new) else typed(new))

    @Slot(str, str)
    def setValue(self, name, text):
        """Typed text for a setting; "" = the game's own value again."""
        if self._d["texts"].get(name, "") == text:
            return
        if text:
            self._d["texts"][name] = text
        else:
            self._d["texts"].pop(name, None)
        self._d["tested"] = False            # other values than the ones that were tried
        self.list.touch(name)
        self._touched()

    @Slot(str)
    def flip(self, name):
        s = self._s[name][0]
        self.setValue(name, "" if self._d["texts"].get(name) else _show(not s.default))

    @Slot(str, str)
    def setText(self, what, text):
        if what in TEXTS and self._d[what] != text:
            self._d[what] = text[:TEXTS[what]]
            self._touched()

    @Slot()
    def toggleTested(self):
        self._d["tested"], self._d["made_for"] = not self._tested(), self._game[1]
        self._touched()

    def _tested(self):
        """Tried in the game: counts only for the version it was tried in."""
        return self._d["tested"] and self._d["made_for"] in ("", self._game[1])

    @Slot()
    def new(self):
        self._open(self._blank())

    @Slot(str)
    def edit(self, key, itself=True):
        """One of the presets into the editor; a built-in one as a copy."""
        p = next((x for x in self.presets._presets if x["key"] == key and x["changes"]), None)
        if p is None:
            return
        d, itself = self._blank(), itself and p["mine"]
        d.update({k: p[k] for k in TEXTS}, key=key if itself else "", tested=p["tested"] and itself,
                 texts={c["name"]: typed(c["value"]) for c in p["changes"]}, labels={c["name"]: c["label"] for c in p["changes"]})
        if not itself:
            d["name"] = (p["name"] + " copy")[:60]
        d["made_for"] = p["version"]
        self._open(d)

    @Slot(str)
    def copy(self, key):
        """A preset of the player's own as the start of another one."""
        p = next((x for x in self.presets._presets if x["key"] == key and x["changes"]), None)
        if p:
            self.edit(key, False)

    def _open(self, d):
        if self._d["dirty"] and self._d["texts"]:
            self._pending = d
            self.changed.emit()
        else:
            self._replace(d)

    def _replace(self, d):
        self._pending, self._d = None, d
        self._area = DRAFT if d["texts"] else BASICS
        self._query, self._before = "", None
        self._touched(False)
        if self._state == "ready":
            self._filter()
        self.listChanged.emit()

    @Slot(bool)
    def discard(self, yes):
        d, self._pending = self._pending, None
        if yes and d:
            self._replace(d)
        else:
            self.changed.emit()

    def _problem(self):
        t = self._d["texts"]
        if self._state != "ready":
            return self._error if self._state == "error" else "reading the game…"
        if all(self._same(n) for n in t):
            return "no value changed yet"
        if bad := next((n for n in t if self._wrong(n)), None):
            return f"{self._label(bad)}: {self._wrong(bad)}"
        if not GP.line(self._d["name"]):
            return "needs a name"
        return ""

    def _label(self, name):
        b = TT.basics().get(name)
        return b.title if b else self._d["labels"].get(name) or (self._s[name][2] if name in self._s else TT.title(name, GP.nice_name(name)))

    @Slot()
    def save(self):
        self._save(False)

    @Slot()
    def saveOn(self):
        """Saved and switched on, ready for START."""
        self._save(True)

    def _save(self, on):
        if self._problem():
            return
        for n in [n for n in self._d["texts"] if self._same(n)]:
            del self._d["texts"][n]
        d, out = self._d, []
        for n, text in d["texts"].items():
            out.append({"name": n, "label": self._label(n), "value": parse(self._s[n][0].type, text)})
        about = {k: GP.line(d[k], most) for k, most in TEXTS.items()}
        found = {"game": self._game[0], "version": self._game[1], "changes": out}
        folder = self.b.home.root / "presets"
        try:
            path = folder / (d["key"].split("/", 1)[1] + ".nhl27preset") if d["key"] else None
            if path and path.exists():
                store.atomic_write_json(path, GP.preset_file({**about, **found, "tested": self._tested()}))
            else:
                path = GP.save_preset(folder, about["name"], found, about["description"], author=about["author"],
                                      mod_version=about["mod_version"], tested=self._tested())
        except (GP.Refused, OSError) as e:
            self._note = str(e) if isinstance(e, GP.Refused) else "the preset cannot be saved"
            self.changed.emit()
            return
        if about["author"]:
            self.b.home.save_settings(preset_author=about["author"])
        d["key"] = "my/" + path.stem
        self._touched(False)
        if on:
            self.presets.switchOn(d["key"])
        self.presets.refresh()
        self.b.toast.emit(f"Preset saved: {about['name']}", "ok")
        self.saved.emit()

    # ------------------------------------------------------------------ for the page
    def _list_info(self):
        return {"state": self._state, "error": self._error.upper(), "query": self._query, "area": self._area, "areas": self._areas,
                "wide": self._wide(), "more": self._more, "sides": self._sides, "shown": len(self.list.names), "total": len(self._s), "version": self._game[1]}

    def _draft_info(self):
        d = self._d
        rows = []
        for n, text in d["texts"].items():
            v, was = self._value(n), self._s[n][0].default if n in self._s else None
            by = (v - was) / abs(was) * 100 if v is not None and was and not isinstance(was, bool) else 0
            rows.append({"name": n, "label": self._label(n).upper(), "was": _show(was),
                         "by": "" if not by else f"× {v / was:.3g}" if by >= 900 else f"{'+' if by > 0 else '−'}{max(1, round(abs(by)))} %",
                         "to": text if v is None else typed(v), "error": self._wrong(n).upper(), "tip": TT.tip(n)})
        on = bool(d["key"]) and d["key"] in self.presets._set("presets_on", [])
        return {**{k: d[k] for k in TEXTS}, "on": on, "tested": self._tested(), "dirty": d["dirty"], "editing": bool(d["key"]), "rows": rows,
                "problem": (self._note or self._problem()).upper(), "canSave": not self._problem() and (d["dirty"] or not d["key"]), "canOn": not self._problem() and (d["dirty"] or not on),
                "ask": self._pending is not None}

    info = Property("QVariantMap", _list_info, notify=listChanged)
    draft = Property("QVariantMap", _draft_info, notify=changed)
    model = Property(QObject, lambda self: self.list, constant=True)
