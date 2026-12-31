"""EDIT page of the BE A PRO mode: the pro's ratings, points, X-Factors and trait nodes changed in memory, then written into his
save on SAVE (nhl27core.beapro.folder: NHL 27 closed, verified backup first). Registered in QML as `ProEdit` (module Nhl27)."""
from __future__ import annotations

import copy
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import ratings as R
from nhl27core import store
from nhl27core.beapro import edit, folder, guide, traits, xp
from nhl27core.beapro.data import ATTRS, CODES, SHORT, load

POINTS = (("tp", "TRAIT POINTS"), ("xfp", "X-FACTOR POINTS"), ("energy", "ENERGY"))
TIERS = {1: "SPECIALIST", 2: "ALL-STAR", 3: "ELITE"}
NONE = "NONE"


def _empty() -> dict:
    return {"ratings": {}, "points": {}, "xfactors": None, "nodes": []}


class ProEdit(QObject):
    changed = Signal()
    toast = Signal(str, str)
    _saved = Signal(object)

    def __init__(self, board, backend):
        super().__init__()
        self.board, self.b = board, backend
        self.folder = folder.ProFolder(backend.home, board.save_dir)
        self._src = None                                         # edit.Pro as saved
        self._now = None                                         # with the edits on it
        self._why = ""                                           # why this save cannot be edited
        self._slot = self._hash = ""
        self._edit = _empty()
        self._save = {"state": "idle"}
        self._page = {}
        board.loadedChanged.connect(self._loaded)
        backend.headerChanged.connect(self.changed)              # NHL 27 opened or closed
        self._saved.connect(self._on_saved)
        self.toast.connect(backend.toast)

    # ------------------------------------------------------------------ the open save
    def _loaded(self):
        got = self.board.edit_source
        if not got or not self.board._pro:
            return
        same = got["slot"] == self._slot and self._src is not None and got["pro"] is not None \
            and got["pro"].rec[0x28:0x5A] == self._src.rec[0x28:0x5A]
        self._slot, self._hash, self._src, self._why = got["slot"], got["hash"], got["pro"], got["why"]
        if not same:
            self._edit = _empty()
        elif self._try(self._edit) is None:                      # the game saved meanwhile and an edit no longer fits
            self._edit = _empty()
            self.toast.emit("the save changed; your edits were dropped", "warn")
        self._build()

    def _clean(self, e: dict) -> dict:
        return {k: v for k, v in e.items() if v or (k == "xfactors" and v is not None)}

    def _try(self, e: dict):
        """The pro with the edit made, or None (and a toast with the reason)."""
        try:
            return edit.change(copy.deepcopy(self._src), self._clean(e))
        except edit.EditError as x:
            self.toast.emit(str(x), "warn")
            return None

    def _set(self, e: dict):
        if not self._src or self._save["state"] == "working":
            return
        now = self._try(e)
        if now is not None:
            self._edit, self._now = e, now
            self._build()

    def _next(self) -> dict:
        return copy.deepcopy(self._edit)

    # ------------------------------------------------------------------ edits
    def _rating(self, pro, a: int) -> int:
        return xp.rating(pro.key, a, pro.exp(a))

    @Slot(int, int)
    def setRating(self, a, r):
        if not self._src:
            return
        e = self._next()
        e["ratings"].pop(a, None)
        r = max(xp.rating(self._src.key, a, 0), min(edit.top_rating(self._src.key, a), r))
        base = self._try(e)
        if base is not None and r != self._rating(base, a):      # against the nodes added on this page too
            e["ratings"][a] = r
        self._set(e)

    @Slot(int, int)
    def stepRating(self, a, d):
        if self._now:
            self.setRating(a, self._rating(self._now, a) + d)

    def _point(self, pro, k):
        return int.from_bytes(pro.logic[edit.TP:edit.TP + 2], "little") if k == "tp" else pro.store().get(edit.KEYS[k])

    @Slot(str, int)
    def stepPoint(self, k, d):
        if not self._now or self._point(self._now, k) is None:
            return
        e, n = self._next(), max(0, min(edit.LIMITS[k], self._point(self._now, k) + d))
        e["points"].pop(k, None)
        if n != self._point(self._src, k):
            e["points"][k] = n
        self._set(e)

    def _held(self, pro) -> list[list[int]]:
        """All he owns, those in his slots first."""
        on = [list(x) for x in pro.equipped()]
        return on + [[i, t] for _, _, i, t in pro.xfactors() if [i, t] not in on]

    def _set_xf(self, rows):
        e = self._next()
        e["xfactors"] = None if sorted(rows) == sorted(self._held(self._src)) else rows
        self._set(e)

    @Slot(int, str)
    def pickXFactor(self, at, name):
        """The drop-down of slot `at`: another X-Factor at the same tier, a new one at tier 1, or NONE."""
        if not self._now:
            return
        rows = self._rows()
        i = next((int(k) for k, v in load("xfactors")["names"].items() if v == name), None)
        if i is None:
            rows = rows[:at] + rows[at + 1:]
        elif at < len(rows):
            rows[at] = [i, rows[at][1]]
        else:
            rows.append([i, 1])
        self._set_xf(rows)

    @Slot(int, int)
    def setTier(self, at, tier):
        rows = self._rows() if self._now else []
        if at < len(rows):
            rows[at] = [rows[at][0], tier]
            self._set_xf(rows)

    def _rows(self) -> list[list[int]]:
        """The X-Factors in the order shown: as picked, else as saved."""
        return copy.deepcopy(self._edit["xfactors"]) if self._edit["xfactors"] is not None else self._held(self._src)

    @Slot(int)
    def toggleNode(self, n):
        """Add a trait node, or take an added one back with those that need it."""
        e, tree = self._next(), traits.tree(False)
        if n in e["nodes"]:
            gone = {n}
            while more := {m for m in e["nodes"] if m not in gone and gone & set(tree[m]["requires"])}:
                gone |= more
            e["nodes"] = [m for m in e["nodes"] if m not in gone]
        else:
            e["nodes"].append(n)
        self._set(e)

    @Slot()
    def reset(self):
        self._set(_empty())

    # ------------------------------------------------------------------ saving
    def _last(self) -> dict:
        """The last save of this page, while the slot still holds it: {backup, hash}."""
        d = (self.board._read_state().get("lastEdit") or {}).get(self._slot) or {}
        return d if d.get("hash") == self._hash and Path(d.get("backup", "")).is_dir() else {}

    @Slot()
    def ask(self):
        if self._page.get("changes"):
            self._save = {"state": "ask", "undo": False}
            self.changed.emit()

    @Slot()
    def askUndo(self):
        if self._last():
            self._save = {"state": "ask", "undo": True}
            self.changed.emit()

    @Slot()
    def close(self):
        if self._save["state"] != "working":
            self._save = {"state": "idle"}
            self.changed.emit()

    @Slot()
    def go(self):
        if self._save["state"] != "ask" or self._blocked():
            return
        undo, slot, h, e, last = self._save["undo"], self._slot, self._hash, self._clean(self._edit), self._last()
        self._save = {"state": "working", "undo": undo}
        self.changed.emit()

        def work():
            try:
                if undo:
                    man = next(m for m in self.b.home.copies("backups", slot, self.folder.dir) if m["path"] == last["backup"])
                    self.folder.restore(slot, man)
                    out = {"ok": True, "undo": True}
                else:
                    out = {"ok": True, "undo": False, **self.folder.update(slot, e, h)}
            except (store.SafetyError, edit.EditError, OSError, ValueError, StopIteration) as x:
                traceback.print_exc()
                out = {"ok": False, "undo": undo, "why": str(x) or "the backup is gone"}
            self._saved.emit(out)
        threading.Thread(target=work, daemon=True).start()

    @Slot(object)
    def _on_saved(self, out):
        self._save = {"state": "done" if out["ok"] else "failed", "undo": out["undo"], "why": out.get("why", "")}
        if out["ok"]:
            all_ = self.board._read_state().get("lastEdit") or {}
            all_.pop(self._slot, None)
            if not out["undo"]:
                all_[self._slot] = {"backup": out["backup"], "hash": out["hash"]}
            self.board._write_state(lastEdit=all_)
            self._edit = _empty()
            self.board.load(self._slot)
        self.changed.emit()

    def _blocked(self) -> str:
        if not self._src:
            return self._why
        if not folder.is_writable_slot(self._slot):
            return "the game's own backup"
        return "NHL 27 is running" if self.b._lock.blocked else ""

    # ------------------------------------------------------------------ page data
    def _build(self):
        self._page = {}
        if self._src:
            if self._now is None or not self._clean(self._edit):
                self._now = copy.deepcopy(self._src)
            else:
                self._now = edit.change(copy.deepcopy(self._src), self._clean(self._edit))
            self._page = self._data(self._src, self._now)
        self.changed.emit()

    def _data(self, a, b) -> dict:
        ra, rb = a.rec, b.rec
        health = a.store().get(edit.KEYS["health"])
        comp = {c: o for o, c in edit.COMP["skater"].items()}
        groups = []
        for cat, codes in R.CARD["skater"]:
            rows = []
            for code in codes:
                i = CODES.index(code)
                rows.append({"attr": i, "name": SHORT[ATTRS[i]], "was": self._rating(a, i), "now": self._rating(b, i),
                             "min": xp.rating(a.key, i, 0), "max": edit.top_rating(a.key, i), "locked": i in edit.PHYSICAL and health != 100})
            groups.append({"name": R.label("skater", cat).upper(), "was": ra[comp[cat]], "now": rb[comp[cat]], "rows": rows})
        points = [{"key": k, "label": label, "was": self._point(a, k), "now": self._point(b, k), "max": edit.LIMITS[k]} for k, label in POINTS]
        d = load("xfactors")
        rows, had = self._rows(), dict(map(tuple, self._held(a)))
        taken = {i for i, _ in rows}
        free = [n for k, n in d["names"].items() if int(k) < 26 and int(k) not in edit.NO_XFACTOR | taken]
        xf = [{"name": d["names"][str(i)], "tier": t, "tip": d["desc"].get(str(i), "").replace("\\n", "\n"), "new": had.get(i) != t, "needs": self._needs(b, i, t),
               "options": [NONE, d["names"][str(i)], *sorted(free)]} for i, t in rows[:3]]
        xf += [{"name": NONE, "tier": 0, "tip": "", "new": False, "needs": {}, "options": [NONE, *sorted(free)]}] * (3 - len(xf))
        tree, added = traits.tree(False), self._edit["nodes"]
        own = self._own(a) | set(added)
        nodes = [self._node(tree[n], True) for n in added] + [self._node(n, False) for n in traits.frontier(own)]
        ch = [{"text": r["name"], "was": r["was"], "now": r["now"]} for g in groups for r in g["rows"] if r["was"] != r["now"]]
        if ch or ra[0x1C3] != rb[0x1C3]:
            ch.insert(0, {"text": "OVERALL", "was": ra[0x1C3], "now": rb[0x1C3]})
        ch += [{"text": p["label"], "was": p["was"], "now": p["now"]} for p in points if p["was"] != p["now"]]
        name = lambda i, t: f"{d['names'][str(i)]} · {TIERS[t]}"                         # noqa: E731
        new = dict(map(tuple, rows))
        ch += [{"text": d["names"][str(i)], "was": TIERS[had[i]] if i in had else "—", "now": TIERS[new[i]] if i in new else "REMOVED"}
               for i in sorted(set(had) | set(new)) if had.get(i) != new.get(i)]
        ch += [{"text": traits.label(tree[n]), "was": "—", "now": "ADDED"} for n in added]
        e = self._edit
        return {"groups": groups, "ovrWas": ra[0x1C3], "ovrNow": rb[0x1C3], "points": points, "xf": xf, "nodes": nodes, "changes": ch,
                "health": health, "count": len(e["ratings"]) + len(e["points"]) + len(e["nodes"])
                + (sum(1 for i in set(had) | set(new) if had.get(i) != new.get(i)))}

    def _needs(self, pro, i, tier) -> dict:
        """What the game asks for this tier: {text, ok}; below it he owns the X-Factor but cannot equip it."""
        n = guide.needs(i, tier)
        return {"text": "  ·  ".join(f"{SHORT[a]} {v}" for a, v in n),
                "ok": all(self._rating(pro, ATTRS.index(a)) >= v for a, v in n)} if n else {}

    def _own(self, pro) -> set[int]:
        return {n for n in traits.tree(False) for bit in [((n - 20001) // 100) * 20 + (n - 20001) % 100]
                if pro.logic[edit.NODES + bit // 8] >> (bit % 8) & 1}

    @staticmethod
    def _node(n, added) -> dict:
        return {"node": n["node"], "label": traits.label(n), "group": n["group"], "added": added, "tp": n["tp"],
                "exp": "  ·  ".join(f"{SHORT[a['attr']]} +{a['exp']:,}" for a in n["attrs"])}

    def _get_info(self):
        return {"ready": bool(self._page), "why": self._why, "slot": self._slot, "blocked": self._blocked(), "undo": bool(self._last()),
                "title": self.board._pro["title"] if self.board._pro else "", "save": self._save, **self._page}

    info = Property("QVariant", _get_info, notify=changed)
