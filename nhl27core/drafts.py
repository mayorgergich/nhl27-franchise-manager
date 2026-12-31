"""Pending changes: drafts/<slot>.json, saved on every edit with the hash of the save they are based on, so a crash
or reboot loses nothing. Values are absolute ("Suzuki Passing = 97"); each also keeps the value it replaces
("from"), which is how changes made by the game meanwhile are detected (conflicts).

A draft also names the franchise it was made for ("franchise": id, team, GM, in-game date). Slot names are reused,
so when the slot holds another franchise the draft is parked in drafts/parked/ (kept, never applied) and comes back
when that franchise is in the slot again (Draft.claim)."""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

from . import ratings as R
from .franchise import EXTRA_KEYS
from .identity import FIELDS, label

EXTRA_LABELS = {"@target": "Growth target", "@tier": "Potential", "@acc": "Confidence"}


def _n(c: dict) -> int:
    """Changes in one player's entry: ratings + projection keys (growth target, potential label, confidence)."""
    return len(c.get("ratings", {})) + len(c.get("extra", {}))
from .store import Home, atomic_write_json, slot_file, stamp


def draft_path(home: Home, save_dir: Path, slot: str) -> Path:
    """drafts/<slot>.json for the game's save folder, drafts/<slot>@<folder hash>.json for any other folder."""
    return slot_file(home.sub("drafts"), save_dir, slot)


def parked_drafts(home: Home, save_dir: Path, slot: str) -> list[dict]:
    """Drafts of this slot parked because the slot held another franchise, newest first:
    {path, franchise, ratings, players, parked (time), reason}."""
    sd = str(Path(save_dir).resolve())
    out = []
    for f in (home.sub("drafts") / "parked").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("slot") != slot or d.get("save_dir") != sd:
            continue
        ch = d.get("changes", {})
        out.append({"path": str(f), "franchise": d.get("franchise") or {}, "players": len(ch),
                    "ratings": sum(_n(c) for c in ch.values()),
                    "parked": d.get("parked", {}).get("time", ""), "reason": d.get("parked", {}).get("reason", "")})
    out.sort(key=lambda x: (x["parked"], x["path"]), reverse=True)
    return out


class Draft:
    def __init__(self, home: Home, save_dir: Path, slot: str):
        self.home = home
        self.save_dir = str(Path(save_dir).resolve())
        self.slot = slot
        self.path = draft_path(home, save_dir, slot)
        self.base_hash = ""
        self.franchise: dict | None = None       # {id, team, gm, date} it was made for (None: made before ids)
        self.changes: dict[int, dict] = {}       # rec -> {first,last,born,kind,pos,team,ratings:{code:{from,to}},
        #                                                  extra:{"@target"|"@tier"|"@acc":{from,to}}}
        self.load()

    # ---------------------------------------------------------------- persistence
    def load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if d.get("save_dir") != self.save_dir:
            return
        self.base_hash = d.get("base_hash", "")
        self.franchise = d.get("franchise") or None
        self.changes = {int(k): v for k, v in d.get("changes", {}).items()}

    def save(self):
        if not self.changes:
            if self.path.exists():
                self.path.unlink()
            return
        atomic_write_json(self.path, {
            "slot": self.slot, "save_dir": self.save_dir, "base_hash": self.base_hash, "franchise": self.franchise,
            "updated": datetime.datetime.now().isoformat(timespec="seconds"),
            "changes": {str(k): v for k, v in sorted(self.changes.items())}})

    # ---------------------------------------------------------------- which franchise the draft belongs to
    def claim(self, franchise: dict, previous: dict | None = None) -> dict:
        """Tie the draft to the franchise the slot holds now (Home.franchise_now result, or {id, team, gm, date}).
        Pending changes made for another franchise are parked, never applied. A draft made before franchise ids
        belongs to `previous` (the slot's last known state {id, team, gm, date} before this look). With nothing
        pending, the newest parked draft of this franchise comes back.
        Returns {"parked": info | None, "restored": info | None}."""
        fid = franchise["id"]
        ident = franchise.get("identity") or franchise
        out = {"parked": None, "restored": None}
        if self.changes and self.franchise is None and previous and previous.get("id"):
            self.franchise = {"id": previous["id"], **{k: previous.get(k, "") for k in FIELDS}}
            self.save()
        owner = (self.franchise or {}).get("id")
        if self.changes and owner and owner != fid:
            out["parked"] = self.park(f"the slot now holds another franchise ({label(ident)})")
        if not self.changes and not self.path.exists():
            back = next((p for p in parked_drafts(self.home, Path(self.save_dir), self.slot)
                         if p["franchise"].get("id") == fid), None)
            if back:
                d = json.loads(Path(back["path"]).read_text(encoding="utf-8"))
                d.pop("parked", None)
                atomic_write_json(self.path, d)
                if json.loads(self.path.read_text(encoding="utf-8")) == d:
                    os.unlink(back["path"])
                self.load()
                out["restored"] = back
        self.franchise = {"id": fid, **{k: ident.get(k, "") for k in FIELDS}}
        if self.changes:
            self.save()
        return out

    def park(self, reason: str) -> dict:
        """Move the pending changes to drafts/parked/<name>-<time>.json (read back before the draft file goes) and
        start empty."""
        d = json.loads(self.path.read_text(encoding="utf-8"))
        d["parked"] = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "reason": reason}
        pdir = self.home.sub("drafts") / "parked"
        dest, n = pdir / f"{self.path.stem}-{stamp()}.json", 1
        while dest.exists():
            n += 1
            dest = pdir / f"{self.path.stem}-{stamp()}-{n}.json"
        atomic_write_json(dest, d)
        if json.loads(dest.read_text(encoding="utf-8")) != d:
            raise OSError(f"parking the pending changes in {dest} did not read back")
        n_r, n_p = self.counts()
        os.unlink(self.path)
        self.changes, self.base_hash = {}, ""
        return {"path": str(dest), "franchise": d.get("franchise") or {}, "ratings": n_r, "players": n_p,
                "parked": d["parked"]["time"], "reason": reason}

    # ---------------------------------------------------------------- edits
    def value(self, rec: int, code: str):
        c = self.changes.get(rec)
        if c and code in c["ratings"]:
            return c["ratings"][code]["to"]
        return None

    def set(self, player, code: str, from_value: int, to_value: int, team: str = ""):
        self._set("extra" if code in EXTRA_KEYS else "ratings", player, code, from_value, to_value, team)

    def extra(self, rec: int, key: str):
        c = self.changes.get(rec)
        v = c.get("extra", {}).get(key) if c else None
        return v["to"] if v else None

    def _set(self, part: str, player, code: str, from_value: int, to_value, team: str = ""):
        """to_value None or equal to the value it replaces = no change for that code."""
        c = self.changes.get(player.rec)
        if to_value is None or to_value == from_value:
            if c:
                c.get(part, {}).pop(code, None)
        else:
            c = self.changes.setdefault(player.rec, {**player.identity(), "pos": player.pos, "team": team,
                                                     "ratings": {}})
            prev = c.setdefault(part, {}).get(code)
            c[part][code] = {"from": prev["from"] if prev else from_value, "to": to_value}
            if c[part][code]["from"] == to_value:
                del c[part][code]
        self._drop_empty(player.rec)
        self.save()

    def _drop_empty(self, rec: int):
        c = self.changes.get(rec)
        if c is not None and _n(c) == 0:
            del self.changes[rec]

    def revert_player(self, rec: int):
        if self.changes.pop(rec, None) is not None:
            self.save()

    def clear(self):
        self.changes = {}
        self.save()

    def flat(self) -> dict:
        """{rec: {code: value, "@target": overall, "@tier": t, "@acc": a}}: what FranchiseSave.apply takes."""
        out = {}
        for rec, c in self.changes.items():
            ch = {k: v["to"] for k, v in c["ratings"].items()}
            ch.update({k: v["to"] for k, v in c.get("extra", {}).items()})
            if ch:
                out[rec] = ch
        return out

    def counts(self) -> tuple[int, int]:
        """(changes, players): every rating, growth target, potential label and confidence counts as one change."""
        return sum(_n(c) for c in self.changes.values()), len(self.changes)

    def change_list(self) -> list[dict]:
        """Readable list for manifests and the review screen."""
        out = []
        for rec, c in sorted(self.changes.items(), key=lambda kv: (kv[1]["last"], kv[1]["first"])):
            out.append({"rec": rec, "name": f"{c['first']} {c['last']}", "items": [
                {"code": k, "label": R.label(c["kind"], k), "from": v["from"], "to": v["to"]}
                for k, v in c["ratings"].items()] + [
                {"code": k, "label": EXTRA_LABELS[k], "from": v["from"], "to": v["to"]}
                for k, v in c.get("extra", {}).items()]})
        return out

    # ---------------------------------------------------------------- the save changed under the draft
    def reconcile(self, save, current_hash: str) -> list[dict]:
        """Match the draft to the current save. Players are found by record index, checked by name + birth date
        (searched by identity if the index moved). A rating whose current value is no longer its "from" value is a
        conflict: the game changed it since the edit. Without conflicts the draft is rebased onto the current
        save. Returns the conflicts (empty = ready)."""
        if not self.changes:
            self.base_hash = current_hash
            return []
        if self.base_hash == current_hash:
            return []
        conflicts, moved = [], {}
        for rec, c in list(self.changes.items()):
            ident = {k: c.get(k) for k in ("first", "last", "born", "kind")}
            p = save.by_rec.get(rec)
            if p is None or p.identity() != ident:
                hits = [q for q in save.players if q.identity() == ident]
                if len(hits) != 1:
                    conflicts.append({"rec": rec, "name": f"{c['first']} {c['last']}", "code": None,
                                      "kind": "missing"})
                    continue
                p = hits[0]
                moved[rec] = p.rec
            cur = save.get_ratings(p)
            for code, v in c["ratings"].items():
                if cur[code] != v["from"]:
                    conflicts.append({"rec": rec, "name": f"{c['first']} {c['last']}", "code": code,
                                      "label": R.label(c["kind"], code), "from": v["from"], "to": v["to"],
                                      "game": cur[code], "kind": "changed"})
            for key, v in c.get("extra", {}).items():
                now = save.extra_value(p, key)
                if now != v["from"]:
                    conflicts.append({"rec": rec, "name": f"{c['first']} {c['last']}", "code": key,
                                      "label": EXTRA_LABELS[key], "from": v["from"], "to": v["to"],
                                      "game": now, "kind": "changed"})
        if moved:
            for old, new in moved.items():
                self.changes[new] = self.changes.pop(old)
            for cf in conflicts:
                cf["rec"] = moved.get(cf["rec"], cf["rec"])
        if not conflicts:
            self.base_hash = current_hash
        self.save()
        return conflicts

    def resolve(self, conflict: dict, keep_mine: bool, save) -> None:
        """keep mine: the change stays (its "from" becomes the game's value); take the game's: drop the change."""
        rec, code = conflict["rec"], conflict.get("code")
        c = self.changes.get(rec)
        if c is None:
            return
        part = "extra" if code in EXTRA_KEYS else "ratings"
        if conflict["kind"] == "missing":
            del self.changes[rec]
        elif keep_mine and conflict["game"] != c[part][code]["to"]:
            c[part][code]["from"] = conflict["game"]
        else:
            del c[part][code]
            self._drop_empty(rec)
        self.save()

    def rebase(self, current_hash: str):
        self.base_hash = current_hash
        self.save()
