"""Offline writer for player TYPE (+0x1DF) and POSITION (+0x1AC/+0x1AD/+0x1AE) edits of a franchise slot.

Computes the bytes to change, refusals and warnings:
  type      +0x1DF, rgQY.sFgQ (playerstyle) on every live sheet row of the player, and for skaters the values derived from the
            type formula: six categories, live overall (+0x1C3, +0x212), season-start overall (+0x1ED), projected overall
            (+0x1CC, only when it matched the old type's formula), ceiling (+0x1CF, age <= 26, lift only)
  position  +0x1AC, +0x1AD (LD/RD), secondary +0x1AE (swap with the primary, same family only); F <-> D needs a type of the new
            group in the same edit and a player who is neither dressed nor on a line slot
  refused   WRONG-GROUP, NEEDS-TYPE, BAD-TYPE, UNPROVEN-GOALIE-TYPE-0, GOALIE-POSITION, BAD-POSITION, BAD-EDIT, ROOKIE-STORE,
            PRECONDITION (record not consistent for its stored type), DRESSED-GROUP-MOVE, DUPLICATE, UNKNOWN-PLAYER

Statuses: type values per group, copies (rgQY, derived overalls) VERIFIED on 247 slots; loader clamps CODE; secondary swap and
the default hand for F -> D NAME-BASED; in-game acceptance OPEN (see PROVEN).

Bio edits (birth date, jersey, names, hometown; see identity_bio.py) go through the same
functions: an edit dict holding any of born / jersey / first / last / hometown / region is planned by identity_bio and returns
a BioPlan. One call is either type/position edits or bio edits, never both (a mix is not verified): MixedEdits.

plan(fs, edits, by_rec=False) -> Plan        what would change (never writes)
plan_json(fs, edits, by_rec=False) -> str    the plan as JSON text
apply(fs, edits, by_rec=False) -> Plan       plan, raise Refused on any refusal, then write the bytes into the open FranchiseSave
                                            (player chunk body + TDB rgQY with every TDB CRC recomputed); write the slot with
                                            build(fs, out_dir)
fs is a FranchiseSave or a slot folder path. PROVEN is the in-game proof gate for the UI; apply() itself always works.
"""
from __future__ import annotations

import datetime
import json
import re
import struct
from pathlib import Path

from . import identity_bio as BIO
from . import ratings as R
from . import tdb as T
from .container import build_chunk_store, write_slot
from .franchise import (A1, A2, AP, B1, B2, BP, G1, G2, GC, GP, PLAYER_CHUNK, SC, TDB_CHUNK, FranchiseSave)
from .txwrite import NAME as _FLAGNAME, flag_group as _slot_group_name

# in-game proof: the app offers an edit only when its flag is True
# Proven in-game (test copies through the main-menu round trip): jersey,
# type (fog-off card look included), position within F / D and F <-> D (manual D-pair placement not exercised:
# it can't corrupt the save), birth date, names: PASS; hometown: write-safe, shown on no reachable screen.
PROVEN = {"type": True, "position": True, "birth": True, "jersey": True, "name": True, "hometown": True}

STAFF_CHUNK = 0x1B9A22BB
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], start=1)}
POS = {0: "C", 1: "LW", 2: "RW", 3: "D", 4: "G"}
POS_NAME = POS
LINEPOS_NAME = {0: "C", 1: "LW", 2: "RW", 3: "LD", 4: "RD", 5: "G", -1: "none"}
POS_TO_CODES = {"C": (0, 0), "LW": (1, 1), "RW": (2, 2), "LD": (3, 3), "RD": (3, 4)}   # name -> (+0x1AC, +0x1AD)
FAMILY = {0: "F", 1: "F", 2: "F", 3: "D", 4: "D"}
F_TYPES, D_TYPES = (5, 6, 7, 8, 9, 10), (1, 2, 3, 4)
O_TYPE, O_POS, O_LINEPOS, O_SECPOS = 0x1DF, 0x1AC, 0x1AD, 0x1AE
LIVE_OVR, START_OVR, PROJ_OVR = (0x1C3, 0x212), 0x1ED, 0x1CC
SC_OFF = {k: o for o, k in SC.items()}
CEILING, CEILING_MAX_AGE = 0x1CF, 26
TYPE_NAMES = R.TYPE_NAMES
G_TYPE_NAMES = {int(k): v for k, v in R.GOALIE["types"].items()}


class MixedEdits(ValueError):
    """One call mixed type/position keys with bio keys; a mix is not verified."""


def _kind(edits, by_rec=False):
    """'bio' or 'typepos' for an edits dict; MixedEdits when both key families appear."""
    bio = any(isinstance(e, dict) and set(e) & BIO.BIO_KEYS for e in edits.values()) \
        or any(not str(k).strip().isdigit() for k in edits)             # a "First Last" key only exists in bio edits
    tp = any(isinstance(e, dict) and set(e) & {"type", "position"} for e in edits.values())
    if bio and tp:
        raise MixedEdits("one edit call cannot mix type/position keys with bio keys (born, jersey, first, last, hometown, "
                         "region): make two calls")
    if bio and by_rec:
        raise ValueError("bio edits are keyed by player id or 'First Last', not by record index")
    return "bio" if bio else "typepos"


class Refused(Exception):
    """apply() on a plan with refusals; .refusals = [(pid, code, text)]."""

    def __init__(self, refusals):
        self.refusals = refusals
        super().__init__("; ".join(f"[{c}] {t}" for _, c, t in refusals))


# ---------------------------------------------------------------------------------------------- slot view
def _rating_sets(kind):
    if kind == "skater":
        return {"live": {**{k: o for o, k in A1.items()}, **{k: o for o, k in B1.items()}},
                "start": {**{k: o for o, k in A2.items()}, **{k: o for o, k in B2.items()}},
                "proj": {**{k: o for o, k in AP.items()}, **{k: o for o, k in BP.items()}}}
    return {"live": {**{k: o for o, k in A1.items()}, **{k: o for o, k in G1.items()}},
            "start": {**{k: o for o, k in A2.items()}, **{k: o for o, k in G2.items()}},
            "proj": {**{k: o for o, k in AP.items()}, **{k: o for o, k in GP.items()}}}


_SETS = {k: _rating_sets(k) for k in ("skater", "goalie")}
_GC_OFF = {o: c for o, c in GC.items() if c != "zLRN"}


def _copy_ratings(rec, kind, which):
    return {k: rec[o] for k, o in _SETS[kind][which].items() if k != "FLFh"}


def _calc(kind, ptype, attrs):
    return R.compute(kind, ptype, attrs)


def _save_date(slot_path):
    """The in-game date of a slot (sce_sys/param.bin detail), or None."""
    try:
        detail = (Path(slot_path) / "sce_sys" / "param.bin").read_bytes()[256:1280].split(b"\0")[0].decode("utf-8", "replace")
    except OSError:
        return None
    m = re.match(r"\s*([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", detail)
    if not m or m.group(1).lower() not in MONTHS:
        return None
    try:
        return datetime.date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    except ValueError:
        return None


def _born(rec):
    try:
        return datetime.date(1900 + rec[0x135], rec[0x133] + 1, rec[0x132] + 1)
    except ValueError:
        return None


def type_index(pos, t):
    """0x03979A70 (CODE): the in-memory type index 0-12 the game derives from position and type at load."""
    if pos == 4:
        return 10 + (t if t in (1, 2) else 0)
    if pos == 3:
        return 6 + (t - 1 if 2 <= t <= 4 else 0)
    return t - 5 if 6 <= t <= 10 else 0


def _rookie_records(body, pids):
    """[(chunk offset, 30-byte record)] of the rookie store (the longest run of 30-byte records whose +0xC is a player
    id and +0x18 an overall)."""
    best = (0, 0)
    for ph in range(30):
        k, rs, n = ph, None, 0
        while k + 30 <= len(body):
            pid = struct.unpack_from("<H", body, k + 0xC)[0]
            if pid in pids and pid > 0 and 0 < body[k + 0x18] <= 99 and body[k + 0x1B] <= 3:
                if rs is None:
                    rs, n = k, 0
                n += 1
                if n > best[0]:
                    best = (n, rs)
            else:
                rs = None
            k += 30
    n, st = best
    return [(st + 30 * i, bytes(body[st + 30 * i: st + 30 * (i + 1)])) for i in range(n)]


class _View:
    """What the recipe reads of an open FranchiseSave: the current player chunk body and TDB (apply() keeps them current)."""

    def __init__(self, fs: FranchiseSave):
        self.fs = fs
        self.path = fs.slot
        self.chunks = fs.chunks
        self.body = bytes(fs.body)
        self.tdbchunk = next(c for c in fs.chunks if c["id"] == TDB_CHUNK)
        self.db = T.TDB(bytes(self.tdbchunk["body"]))
        self.players = [dict(idx=p.rec, off=p.off, n=p.size, kind=p.kind, pid=p.pid, first=p.first, last=p.last)
                        for p in fs.players]
        self.by_pid = {p["pid"]: p for p in self.players}
        self._rg = None
        self._date = None
        self._rookies = None

    def rec(self, p):
        return self.body[p["off"]:p["off"] + p["n"]]

    def rg_rows(self):
        """[(row, {field: value})] live rgQY rows (free rows have the record's last bit set)."""
        if self._rg is None:
            t = self.db.table("rgQY")
            last = t.rec_bytes * 8 - 1
            out = []
            for i in range(t.cur_records):
                v = int.from_bytes(t.record_bytes(i), "little")
                if (v >> last) & 1:
                    continue
                out.append((i, {f["name"]: (v >> f["bit"]) & ((1 << f["bits"]) - 1) for f in t.fields}))
            self._rg = out
        return self._rg

    def rg_of(self, pid):
        return [(i, d) for i, d in self.rg_rows() if d["TWSX"] == pid and d["XWot"] // 40 == d["BSXd"]]

    def date(self):
        if self._date is None:
            self._date = _save_date(self.path) or False
        return self._date or None

    def rookies(self):
        if self._rookies is None:
            ch = next((c for c in self.chunks if c["id"] == STAFF_CHUNK), None)
            self._rookies = set()
            if ch is not None:
                self._rookies = {struct.unpack_from("<H", r, 0xC)[0]
                                 for _, r in _rookie_records(bytes(ch["body"]), set(self.by_pid))}
        return self._rookies


class Plan:
    def __init__(self, slot):
        self.slot = slot
        self.record = {}        # (pid, rec_off) -> (old, new, why)
        self.tdb = {}           # (row, field) -> (old, new, why)
        self.refusals = []      # (pid or None, code, text)
        self.warnings = []
        self.overalls = {}      # pid -> dict
        self.notes = []

    def ok(self):
        return not self.refusals

    def put(self, pid, off, new, why):
        key = (pid, off)
        old = self.record[key][0] if key in self.record else self.slot.rec(self.slot.by_pid[pid])[off]
        if old == new and key not in self.record:
            return
        self.record[key] = (old, new, why)

    def refuse(self, pid, code, text):
        self.refusals.append((pid, code, text))


# ---------------------------------------------------------------------------------------------- helpers
def _flag_fields(slot):
    return [f["name"] for f in slot.db.table("rgQY").fields if f["bits"] == 1 and f["name"] != "jZSh"]


def _fld(t, name):
    return next(f for f in t.fields if f["name"] == name)


def _sheet_state(slot, pid):
    ff = _flag_fields(slot)
    return [{"row": i, "club": d["BSXd"], "slot": d["XWot"] % 40, "dressed": d["jZSh"], "captain": d["lcCm"],
             "flags": [f for f in ff if d[f]], "style": d["sFgQ"]} for i, d in slot.rg_of(pid)]


def _formula(kind, t, rec, which):
    return _calc(kind, t, _copy_ratings(rec, kind, which))


def _precondition(p, rec):
    """The editor's own rule: the record is consistent for its stored type. Returns the reason it is not, or None."""
    k, t = p["kind"], rec[O_TYPE]
    if k == "skater" and t not in R.PARAMS:
        return f"unknown type {t}"
    live = _formula(k, t, rec, "live")
    comp = SC if k == "skater" else _GC_OFF
    if any(rec[o] != live["FLFh"] for o in LIVE_OVR) or any(rec[o] != live[c] for o, c in comp.items()):
        return "its stored live overall/categories do not match the formula for its stored type"
    if rec[START_OVR] != _formula(k, t, rec, "start")["FLFh"]:
        return "its season-start overall does not match the formula for its stored type"
    return None


def pos_name_of(rec):
    """'C' 'LW' 'RW' 'LD' 'RD' 'G' from +0x1AC / +0x1AD."""
    pos, lp = rec[O_POS], struct.unpack_from("b", rec, O_LINEPOS)[0]
    if pos == 3:
        return "LD" if lp == 3 else "RD" if lp == 4 else "D?"
    return POS_NAME.get(pos, "?")


def _tn(k, t):
    return (G_TYPE_NAMES if k == "goalie" else TYPE_NAMES).get(t, "?")


def _group_of(pos):
    return {0: "C", 1: "W", 2: "W", 3: "D", 4: "G"}[pos]


def _slot_group(code):
    """Group (C/W/D/G or None) of a slot flag from its field code (txwrite.flag_group rule)."""
    return _slot_group_name(code)


# ---------------------------------------------------------------------------------------------- the recipe
def _view(fs):
    if not isinstance(fs, FranchiseSave):
        fs = FranchiseSave(Path(fs))
    return fs, _View(fs)


def plan(fs, edits, by_rec=False):
    """fs: FranchiseSave or slot path. edits: {pid: {"type": t, "position": name}} (a Plan) or bio edits (a BioPlan).
    Never writes."""
    if _kind(edits, by_rec) == "bio":
        return BIO.plan_bio(fs if isinstance(fs, FranchiseSave) else FranchiseSave(Path(fs)), edits)
    fs, slot = _view(fs)
    pl = Plan(slot)
    ids = set()
    for key, ed in edits.items():
        key = int(key)
        if by_rec:
            if not 0 <= key < len(slot.players):
                pl.refuse(None, "UNKNOWN-PLAYER", f"record index {key} does not exist")
                continue
            pid = slot.players[key]["pid"]
        else:
            pid = key
        if pid not in slot.by_pid:
            pl.refuse(pid, "UNKNOWN-PLAYER", f"player id {pid} does not exist")
            continue
        if pid in ids:
            pl.refuse(pid, "DUPLICATE", "two edits for one player; merge them into one {type, position} edit")
            continue
        ids.add(pid)
        unknown = set(ed) - {"type", "position"}
        if unknown:
            pl.refuse(pid, "BAD-EDIT", f"unknown keys {sorted(unknown)}")
            continue
        _plan_one(slot, pl, pid, ed)
    return pl


def _plan_one(slot, pl, pid, ed):
    p = slot.by_pid[pid]
    rec = slot.rec(p)
    k = p["kind"]
    who = f'{p["first"]} {p["last"]} (id {pid})'
    old_t, old_pos = rec[O_TYPE], rec[O_POS]
    old_lp, old_sp = struct.unpack_from("b", rec, O_LINEPOS)[0], struct.unpack_from("b", rec, O_SECPOS)[0]

    # ---- target position
    new_pos, new_lp, new_sp = old_pos, old_lp, old_sp
    if "position" in ed:
        name = str(ed["position"]).upper()
        if k == "goalie" or name == "G":
            pl.refuse(pid, "GOALIE-POSITION", f"{who}: a skater never becomes a goalie and a goalie never a skater (the "
                      "record layout differs: 964 vs 896 bytes); position edits are for skaters only")
            return
        if name == "D":                              # no hand given: keep the hand of a defenceman, else use the shot hand
            if old_pos == 3:
                name = "LD" if old_lp == 3 else "RD"
            else:
                name = "RD" if rec[0x15E] == 1 else "LD"
        if name not in POS_TO_CODES:
            pl.refuse(pid, "BAD-POSITION", f"{who}: position {ed['position']!r} is not one of C LW RW LD RD D")
            return
        new_pos, new_lp = POS_TO_CODES[name]
    new_t = ed.get("type", old_t)
    if "type" in ed and not (isinstance(new_t, int) and not isinstance(new_t, bool)):
        pl.refuse(pid, "BAD-TYPE", f"{who}: type {new_t!r} is not an integer")
        return

    # ---- type validity (per the position the player will have)
    if k == "goalie":
        if new_t not in (0, 1, 2):
            pl.refuse(pid, "WRONG-GROUP", f"{who}: goalie types are 0 Stand-up, 1 Hybrid, 2 Butterfly")
            return
        if new_t == 0 and old_t != 0:
            pl.refuse(pid, "UNPROVEN-GOALIE-TYPE-0", f"{who}: goalie type 0 (Stand-up) is valid in the game data but "
                      "no franchise save holds one (types 1 and 2 only, 247 slots); refused until an in-game proof")
            return
    else:
        group_move = (old_pos == 3) != (new_pos == 3)
        if group_move and "type" not in ed:
            pl.refuse(pid, "NEEDS-TYPE", f"{who}: a move between forwards and defence needs a type of the new group in "
                      "the same edit")
            return
        grp = F_TYPES if new_pos in (0, 1, 2) else D_TYPES
        if new_t not in grp:
            pl.refuse(pid, "WRONG-GROUP" if new_t in F_TYPES + D_TYPES else "BAD-TYPE",
                      f"{who}: type {new_t} does not belong to a {POS_NAME[new_pos] if new_pos != 3 else 'D'} "
                      f"(valid: {', '.join(f'{t} {TYPE_NAMES[t]}' for t in grp)}); a forward type on a D (or the reverse) "
                      "is clamped to type index 0/6 by the game loader (CODE 0x03979A70)")
            return
    if new_t == old_t and new_pos == old_pos and new_lp == old_lp:
        pl.notes.append(f"{who}: nothing to change")
        return

    # ---- who may not be touched
    if pid in slot.rookies():
        pl.refuse(pid, "ROOKIE-STORE", f"{who}: draft-eligible prospect; the staffing chunk rookie store keeps a copy of his "
                  "position (+0x14), position class (+0x1B) and type index (+0x19) that the game's value / ranking reads; "
                  "refused until after the draft (recipe: write those three bytes too, unproven)")
        return
    reason = _precondition(p, rec)
    if reason:
        pl.refuse(pid, "PRECONDITION", f"{who}: {reason}; the editor does not edit such records")
        return
    rows = _sheet_state(slot, pid)
    held = [(r, f) for r in rows for f in r["flags"]]
    dressed = any(r["dressed"] for r in rows) or bool(held)
    group_change = k == "skater" and (old_pos == 3) != (new_pos == 3)
    if group_change and dressed:
        pl.refuse(pid, "DRESSED-GROUP-MOVE", f"{who}: he is dressed or holds line slots "
                  f"({', '.join(sorted({f for _, f in held})) or 'rosterstatus 1'}); a move between forwards and "
                  "defence would leave him on slots of the wrong group (the game puts a D on a wing slot only as an "
                  "emergency cover: 2 of 1,300 dressed rows). Move him off the lines first (a scratch has no flags)")
        return

    # ---- byte changes: position
    if new_pos != old_pos:
        pl.put(pid, O_POS, new_pos, f"position {POS_NAME[old_pos]} -> {POS_NAME[new_pos]}")
    if new_lp != old_lp:
        pl.put(pid, O_LINEPOS, new_lp & 0xFF, f"line position {LINEPOS_NAME[old_lp]} -> {LINEPOS_NAME[new_lp]}")
    if "position" in ed and k == "skater":
        fam = FAMILY[new_lp]
        if old_sp == new_lp:                          # the old secondary is the new primary: swap
            new_sp = old_lp
        elif old_sp != -1 and FAMILY.get(old_sp) != fam:
            new_sp = -1
        if FAMILY.get(new_sp) not in (None, fam):
            new_sp = -1
        if new_sp != old_sp:
            pl.put(pid, O_SECPOS, new_sp & 0xFF, f"secondary position {LINEPOS_NAME.get(old_sp, old_sp)} -> "
                   f"{LINEPOS_NAME.get(new_sp, new_sp)} (never equal to the primary, same family)")
        if held and not group_change:
            wrong = [f"{f}" for _, f in held if _slot_group(f) not in (None, _group_of(new_pos))]
            pl.warnings.append(f"{who}: dressed on {len(held)} slots ({', '.join(sorted({f for _, f in held})[:6])}...); "
                               "slots keep their flags (the game itself keeps cross-position slots: C on wing slots "
                               "117 of 1,300 rows). Line chemistry 'position fit' changes; the CPU line builder may re-slot him later"
                               + (f". Slots of another group: {sorted(set(wrong))}" if wrong else ""))
    # ---- byte changes: type, then everything derived from it
    if new_t != old_t:
        pl.put(pid, O_TYPE, new_t, f"type {old_t} {_tn(k, old_t)} -> {new_t} {_tn(k, new_t)}")
        for r in rows:
            if r["style"] != new_t:
                pl.tdb[(r["row"], "sFgQ")] = (r["style"], new_t, f"rgQY.playerstyle (club {r['club']} slot {r['slot']}) "
                                              "= record type")
        live_rows = {r["row"] for r in rows}
        for key, d in [(i, d) for i, d in slot.rg_rows() if d["TWSX"] == pid and i not in live_rows]:
            pl.warnings.append(f"{who}: stale rgQY row {key} (another club's sheet, key/team mismatch) keeps playerstyle "
                               f"{d['sFgQ']}; left alone like the trade writer")
    if k == "skater" and new_t != old_t:
        _recompute(slot, pl, pid, p, rec, who, new_t)
    elif k == "goalie" and new_t != old_t:
        pl.overalls[pid] = {"note": "goalie overall and composites do not depend on the type: nothing to recompute"}
    _staff_warning(slot, pl, pid, who, old_pos, old_t, new_pos, new_t)
    _count_warning(slot, pl, pid, who, rows, old_pos, new_pos)


def _recompute(slot, pl, pid, p, rec, who, new_t):
    """Live composites + overalls, season-start overall, projected overall, ceiling, for the new type."""
    old_t = rec[O_TYPE]
    live, start, proj = (_formula("skater", new_t, rec, w) for w in ("live", "start", "proj"))
    o_proj_ok = rec[PROJ_OVR] == _formula("skater", old_t, rec, "proj")["FLFh"]
    info = {"live_before": rec[0x1C3], "live_after": live["FLFh"], "start_before": rec[START_OVR],
            "start_after": start["FLFh"], "proj_before": rec[PROJ_OVR],
            "proj_after": proj["FLFh"] if o_proj_ok else rec[PROJ_OVR], "proj_was_consistent": o_proj_ok,
            "composites": {}}
    why = f"live overall for type {new_t}"
    for o in LIVE_OVR:
        pl.put(pid, o, live["FLFh"], why)
    for c, o in SC_OFF.items():
        info["composites"][c] = (rec[o], live[c])
        pl.put(pid, o, live[c], f"live category {c} for type {new_t}")
    pl.put(pid, START_OVR, start["FLFh"], f"season-start overall for type {new_t}")
    if o_proj_ok:
        pl.put(pid, PROJ_OVR, proj["FLFh"], f"projected overall for type {new_t}")
    else:
        pl.warnings.append(f"{who}: his stored projected overall (+0x1CC) did not equal the formula for his old type "
                           "(74 of 123k type-6 and 158 of 357k type-9 records in the saves); left untouched like the editor")
    # ceiling (+0x1CF): the editor's 'lift' rule for players aged <= 26 (never lowered); 27+ untouched
    d = slot.date()
    b = _born(rec)
    age = (d - b).days // 365 if d and b else None
    info["age"] = age
    if age is not None and age <= CEILING_MAX_AGE and o_proj_ok:
        new_c = max(rec[CEILING], proj["FLFh"])
        if new_c != rec[CEILING]:
            pl.put(pid, CEILING, new_c, "ceiling lifted to the new projected overall (age <= 26; never lowered)")
    elif age is None:
        pl.warnings.append(f"{who}: save date or birth date unreadable; ceiling (+0x1CF) not considered")
    pl.overalls[pid] = info


def _staff_warning(slot, pl, pid, who, old_pos, old_t, new_pos, new_t):
    if (old_pos, old_t) == (new_pos, new_t) or old_pos == 4:
        return
    if type_index(old_pos, old_t) == type_index(new_pos, new_t) and old_pos == new_pos:
        return
    try:
        from . import fog
        hl, _ = fog._reports(slot.fs)
        r = hl.get(pid)
    except Exception:  # noqa
        return
    if r is not None and r[0x10] != type_index(new_pos, new_t):
        pl.warnings.append(f"{who}: the club's pro scouting high-level report keeps the shown style {r[0x10]} (tag "
                           f"{r[0x11]}; new type index {type_index(new_pos, new_t)}). The game shows it only when franchise "
                           "setting 395 (style) is fogged; same staleness the proven rating edits already have")


def _count_warning(slot, pl, pid, who, rows, old_pos, new_pos):
    if old_pos == new_pos or not rows:
        return
    club = rows[0]["club"]
    cnt = {"C": 0, "W": 0, "D": 0}
    for i, d in slot.rg_rows():
        if d["BSXd"] == club and d["XWot"] // 40 == club and d["jZSh"]:
            q = slot.by_pid.get(d["TWSX"])
            if q and q["kind"] == "skater":
                cnt[_group_of(slot.rec(q)[O_POS])] += 1
    after = dict(cnt)
    after[_group_of(old_pos)] -= 1
    after[_group_of(new_pos)] += 1
    if rows[0]["dressed"] and after != cnt:
        pl.warnings.append(f"{who}: dressed skaters of club {club} by group C/W/D {cnt} -> {after} (a full sheet is 4 C, 8 W, 6 D)")


# ---------------------------------------------------------------------------------------------- output
def report_json(pl) -> str:
    slot = pl.slot
    return json.dumps({
        "record": [{"pid": pid, "rec_off": off, "chunk_off": slot.by_pid[pid]["off"] + off, "old": o, "new": n, "why": w}
                   for (pid, off), (o, n, w) in sorted(pl.record.items())],
        "tdb": [{"row": r, "field": f, "old": o, "new": n, "why": w} for (r, f), (o, n, w) in sorted(pl.tdb.items())],
        "overalls": {str(k): v for k, v in pl.overalls.items()},
        "refusals": [{"pid": a, "code": b, "reason": c} for a, b, c in pl.refusals],
        "warnings": pl.warnings, "notes": pl.notes}, indent=1, default=str)


def plan_json(fs, edits, by_rec=False) -> str:
    """The plan as JSON text (without the trailing newline)."""
    pl = plan(fs, edits, by_rec)
    return BIO.bio_plan_json(pl) if isinstance(pl, BIO.BioPlan) else report_json(pl)


def report(pl) -> str:
    """Human-readable plan."""
    if isinstance(pl, BIO.BioPlan):
        return BIO.bio_report(pl)
    slot = pl.slot
    out = []
    for pid in sorted({k[0] for k in pl.record}):
        p = slot.by_pid[pid]
        out.append(f'{p["first"]} {p["last"]} (id {pid}, record {p["idx"]}):')
        for (q, off), (o, n, w) in sorted(pl.record.items()):
            if q == pid:
                out.append(f"  player chunk +0x{p['off'] + off:06x} (record +0x{off:03x})  {o:3d} -> {n:3d}   {w}")
        if pid in pl.overalls:
            i = pl.overalls[pid]
            if "live_after" in i:
                out.append(f"  overall live {i['live_before']} -> {i['live_after']}   season-start {i['start_before']} -> "
                           f"{i['start_after']}   projected {i['proj_before']} -> {i['proj_after']}"
                           + ("" if i["proj_was_consistent"] else " (projected overall was already off-formula: untouched)")
                           + f"   age {i.get('age')}")
                out.append("  categories " + "  ".join(f"{c} {a}->{b}" for c, (a, b) in i["composites"].items()))
            else:
                out.append("  " + i["note"])
    for (r, f), (o, n, w) in sorted(pl.tdb.items()):
        t = slot.db.table("rgQY")
        fd = _fld(t, f)
        byte = t.records_start + r * t.rec_bytes + fd["bit"] // 8
        out.append(f"TDB rgQY row {r} field {f} (bits {fd['bit']}..{fd['bit'] + fd['bits'] - 1}, TDB byte 0x{byte:x}) "
                   f"{o} -> {n}   {w}")
    if pl.tdb:
        out.append("TDB CRC words are recomputed (tdb.fix_crcs)")
    for n in pl.notes:
        out.append(f"note: {n}")
    for w in pl.warnings:
        out.append(f"warning: {w}")
    for pid, code, text in pl.refusals:
        out.append(f"REFUSED [{code}] {text}")
    out.append("PLAN OK" if pl.ok() else "PLAN REFUSED")
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------- writing
def apply(fs: FranchiseSave, edits, by_rec=False) -> Plan:
    """Plan, raise Refused on any refusal, then write the planned bytes into the open FranchiseSave: the player chunk body
    (fs.body) and the TDB chunk (rgQY sFgQ, all TDB CRCs recomputed). Write the slot with build(fs, out)."""
    pl = plan(fs, edits, by_rec)
    if pl.refusals:
        raise Refused(pl.refusals)
    if isinstance(pl, BIO.BioPlan):
        ed = pl.ctx.sv.ed
        fs.body[:] = ed.pbuf
        _install_tdb(fs, bytes(ed.tbuf))
        return pl
    slot = pl.slot
    for (pid, off), (_, new, _) in pl.record.items():
        fs.body[slot.by_pid[pid]["off"] + off] = new
    if pl.tdb:
        if getattr(fs, "_orig_tdb_body", None) is None:
            fs._orig_tdb_body = bytes(slot.tdbchunk["body"])
        tbuf = bytearray(slot.tdbchunk["body"])
        t = slot.db.table("rgQY")
        for (row, field), (_, new, _) in pl.tdb.items():
            f = _fld(t, field)
            T.set_bits(tbuf, t.records_start + row * t.rec_bytes, t.rec_bytes, f["bit"], f["bits"], new)
        T.fix_crcs(tbuf)
        if not T.crcs_ok(bytes(tbuf)) or len(tbuf) != len(slot.tdbchunk["body"]):
            raise ValueError("the database checksums did not verify after the edit (nothing written)")
        slot.tdbchunk["body"] = bytes(tbuf)          # the chunk dict is fs.chunks' own entry
        fs.db = T.TDB(bytes(tbuf))
    return pl


def _install_tdb(fs, tbuf_bytes):
    """Make `tbuf_bytes` (a TDB body edited in rgQY) the save's TDB chunk, every CRC recomputed."""
    tc = next(c for c in fs.chunks if c["id"] == TDB_CHUNK)
    if bytes(tc["body"]) == tbuf_bytes:
        return
    if getattr(fs, "_orig_tdb_body", None) is None:
        fs._orig_tdb_body = bytes(tc["body"])
    tbuf = bytearray(tbuf_bytes)
    T.fix_crcs(tbuf)
    if not T.crcs_ok(bytes(tbuf)) or len(tbuf) != len(tc["body"]):
        raise ValueError("the database checksums did not verify after the edit (nothing written)")
    tc["body"] = bytes(tbuf)
    fs.db = T.TDB(bytes(tbuf))


def new_dec(fs: FranchiseSave) -> bytes:
    """The chunk store of the (edited) save: player chunk from fs.body, TDB chunk from fs.chunks."""
    tc = next(c for c in fs.chunks if c["id"] == TDB_CHUNK)
    replaced = {}
    if bytes(fs.body) != fs.orig_body:
        replaced[fs.pc["index"]] = bytes(fs.body)
    if getattr(fs, "_orig_tdb_body", None) is not None and bytes(tc["body"]) != fs._orig_tdb_body:
        replaced[tc["index"]] = bytes(tc["body"])
    return build_chunk_store(fs.dec, fs.chunks, replaced) if replaced else fs.dec


def build(fs: FranchiseSave, out, title: str | None = None) -> None:
    """Write the edited save as a new slot folder `out` (must not exist). title None keeps the slot's param.bin title."""
    write_slot(fs.sd, Path(out), new_dec(fs), title, roster=False)
