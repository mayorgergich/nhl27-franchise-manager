"""Central scouting (draft board): the game's rookie store, read-only.

The save keeps one 30-byte record per draft-eligible prospect in the staffing chunk 0x1B9A22BB (VERIFIED layout,
CODE):
  +0x02 i16  central scouting value (CSR value = base value + trend adjustment)
  +0x04 u16  central scouting rank (1 = best), what the game shows
  +0x06 i16  trend amount
  +0x08 u16  TRUE RANK: the rank by base value, the game's own hidden ranking (an input to Gem/Bust)
  +0x0A i16  base value
  +0x0C u16  player id (player record +0x8C)
  +0x0E u16  previous central scouting rank; the game's movement is +0x04 - +0x0E (0x03A78FC0)
  +0x17 u8   trend type, +0x18 u8 overall at creation, +0x1B u8 position class (C 0, W 1, D 2, G 3)
The CPU clubs draft by the final central scouting rank (rho 1.000).
The array sits inside a length-prefixed tree; we find it as the longest run of 30-byte records whose player id is a real
player and whose
overall / position-class bytes are plausible.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from . import gamedata
from .franchise import A1, B1, FranchiseSave, Player

ROOKIE_CHUNK = 0x1B9A22BB
REC = 30


def _array(body: bytes, pids: set[int]) -> tuple[int, int]:
    """(start, count) of the rookie record array in the chunk body."""
    def ok(k: int) -> bool:
        pid = struct.unpack_from("<H", body, k + 0xC)[0]
        return pid > 0 and pid in pids and 0 < body[k + 0x18] <= 99 and body[k + 0x1B] <= 3
    best = (0, 0)
    for phase in range(REC):
        k, start, n = phase, None, 0
        while k + REC <= len(body):
            if ok(k):
                if start is None:
                    start, n = k, 0
                n += 1
                if n > best[1]:
                    best = (start, n)
            else:
                start = None
            k += REC
    return best


def rookie_store(fs: FranchiseSave) -> dict[int, dict]:
    """player id -> {csr, prev, move, true, gap, value, base, trend, trendType}. Empty when the save has no store.
    move = prev - csr (positive = climbed); gap = csr - true (positive = central scouting ranks him below his true
    rank, the Gem direction). Cached on the save object."""
    cached = getattr(fs, "_rookie_store", None)
    if cached is not None:
        return cached
    out: dict[int, dict] = {}
    ch = next((c for c in fs.chunks if c["id"] == ROOKIE_CHUNK), None)
    if ch is not None:
        body = bytes(ch["body"])
        start, n = _array(body, {p.pid for p in fs.players})
        if n >= 20:                                  # a real store has hundreds; a short run is noise
            for i in range(n):
                k = start + REC * i
                value, csr, trend, true, base, pid, prev = struct.unpack_from("<hHhHhHH", body, k + 2)
                out[pid] = {"csr": csr, "prev": prev, "move": prev - csr if prev else 0, "true": true,
                            "gap": csr - true, "value": value, "base": base, "trend": trend,
                            "trendType": body[k + 0x17]}
    fs._rookie_store = out
    return out


# ---------------------------------------------------------------------------------------------- scouting reports
# The user club's amateur scouting reports (VERIFIED parse): a leaf block
# of the same chunk, [u32 length][5 x u64 counts][records], counts = discovery, strength/weakness, skill assessment,
# character fit, style/potential with 20 / 36 / 24 / 16 / 32-byte records. Only the user club keeps reports (the CPU
# drafts from the central scouting list). Variance codes: 4 exact, 0 small, 1 medium, 2 large doubt, 3 not scouted.
REPORT_SIZES = (20, 36, 24, 16, 32)
REPORT_TYPES = ("discovery", "strengths", "skills", "character", "potential")
VARIANCE = {4: "exact", 0: "small doubt", 1: "medium doubt", 2: "large doubt", 3: "not scouted"}
EPOCH_1900 = 693596                                   # date(1900, 1, 1).toordinal()


def _date(days: int):
    import datetime
    return datetime.date.fromordinal(EPOCH_1900 + days) if days else None


def _report_block(body: bytes) -> tuple[int, tuple] | None:
    """(start of the records, the five counts) of the report block, found by its own size check."""
    n_body = len(body)
    for k in range(0, n_body - 44):
        n = int.from_bytes(body[k:k + 4], "little")
        if n < 40 or k + 4 + n > n_body:
            continue
        counts = struct.unpack_from("<5Q", body, k + 4)
        if max(counts) > 20000:
            continue
        if 40 + sum(c * s for c, s in zip(counts, REPORT_SIZES)) == n:
            return k + 44, counts
    return None


def scout_reports(fs: FranchiseSave) -> dict[int, dict]:
    """player id -> what the user club's scouts reported (as the game shows it). Cached on the save object.
    Keys: reports (how many of the 5 report types are filed), scout, first, last (dates), and when filed:
    scoutRank/rankVar, style/styleVar, gemBust (-1 bust, 0 none, +1 gem)/gemBustVar from the first look;
    potTier (-1 unknown, 0-9)/potAcc (-1, 0-5)/potVar, eta (0 soonest .. 5)/etaVar, comparison/compVar
    (3 = no comparison found) from the potential report."""
    cached = getattr(fs, "_scout_reports", None)
    if cached is not None:
        return cached
    out: dict[int, dict] = {}
    ch = next((c for c in fs.chunks if c["id"] == ROOKIE_CHUNK), None)
    found = _report_block(bytes(ch["body"])) if ch is not None else None
    if found:
        body = bytes(ch["body"])
        p, counts = found
        recs = {}
        for name, cnt, size in zip(REPORT_TYPES, counts, REPORT_SIZES):
            recs[name] = [body[p + i * size:p + (i + 1) * size] for i in range(cnt)]
            p += cnt * size
        u16 = lambda r, o: struct.unpack_from("<H", r, o)[0]  # noqa: E731
        pid_at = {"discovery": 0xC, "strengths": 0x20, "skills": 0x14, "character": 0x8, "potential": 0x14}
        for name, rows in recs.items():
            for r in rows:
                d = out.setdefault(u16(r, pid_at[name]), {"reports": 0, "types": []})
                d["reports"] += 1
                d["types"].append(name)
        for r in recs["discovery"]:
            out[u16(r, 0xC)].update(scout=struct.unpack_from("<I", r, 0)[0], first=_date(u16(r, 6)),
                                    last=_date(u16(r, 8)), scoutRank=u16(r, 0xA), style=r[0xE], styleVar=r[0xF],
                                    rankVar=r[0x10], gemBust=struct.unpack_from("<b", r, 0x11)[0],
                                    gemBustVar=r[0x12])
        for r in recs["skills"]:
            d = out[u16(r, 0x14)]
            if r[0x16]:                                   # skaters: 6 grades 1-10 + their variances (VERIFIED order)
                d.update(skills=list(r[0:6]), skillVars=list(r[6:12]))
        for r in recs["character"]:
            out[u16(r, 0x8)].update(trait=r[0xC], traitVar=r[0xD])
        for r in recs["potential"]:
            d = out[u16(r, 0x14)]
            d.update(potAcc=struct.unpack_from("<b", r, 0x16)[0], potTier=struct.unpack_from("<b", r, 0x17)[0],
                     potVar=r[0x18], eta=r[0x19], etaVar=r[0x1A], comparison=r[0x1B], compVar=r[0x1C])
            last = _date(u16(r, 0x12))
            if last and (d.get("last") is None or last > d["last"]):
                d["last"] = last
        blocks = _blocks(body)
        visits = _visits(body, blocks.get("5.18"))
        names = _scout_names(body, blocks.get("5.23"))
        for pid, d in out.items():
            d["times"] = visits.get(pid, 0)
            d["scoutName"] = names.get(d.get("scout"), "")
    fs._scout_reports = out
    return out


def _blocks(body: bytes) -> dict[str, tuple[int, int]]:
    """Leaf blocks of the staffing chunk's [u32 length][payload] tree, by path ("5.18"), depth 3."""
    def split(lo, hi):
        parts, p = [], lo
        while p < hi:
            if p + 4 > hi:
                return None
            n = struct.unpack_from("<I", body, p)[0]
            if n == 0 or p + 4 + n > hi:
                return None
            parts.append((p, n))
            p += 4 + n
        return parts if p == hi else None

    out: dict[str, tuple[int, int]] = {}

    def walk(lo, hi, depth, path):
        parts = split(lo, hi) if depth < 3 else None
        if parts is None:
            out[".".join(map(str, path))] = (lo, hi - lo)
            return
        for i, (p, n) in enumerate(parts):
            walk(p + 4, p + 4 + n, depth + 1, path + [i])
    walk(0, len(body), 0, [])
    return out


def _visits(body: bytes, blk) -> dict[int, int]:
    """Times scouted per player: block 5.18, one 12-byte row per (scout, player) with a visit count (VERIFIED
    structure, 135/139 reported prospects have rows); key 0x3FFFFFFF rows are skipped."""
    out: dict[int, int] = {}
    if not blk:
        return out
    lo, n = blk
    cnt = struct.unpack_from("<I", body, lo)[0]
    if 8 + 12 * cnt > n:
        return out
    for i in range(cnt):
        a, pid, c = struct.unpack_from("<IIB", body, lo + 8 + 12 * i)
        if a != 0x3FFFFFFF:
            out[pid & 0xFFFF] = out.get(pid & 0xFFFF, 0) + c
    return out


def _scout_names(body: bytes, blk) -> dict[int, str]:
    """The club's scouts: block 5.23, 120-byte rows, first and last name at the start, scout id u32 at +96."""
    out: dict[int, str] = {}
    if not blk:
        return out
    lo, n = blk
    cnt = struct.unpack_from("<I", body, lo)[0]
    if 8 + 120 * cnt > n:
        return out
    for i in range(cnt):
        r = body[lo + 8 + 120 * i:lo + 8 + 120 * (i + 1)]
        parts = [x.decode("latin-1") for x in r[0:62].split(b"\0") if x]
        out[struct.unpack_from("<I", r, 96)[0]] = " ".join(parts[:2])
    return out


# ---------------------------------------------------------------------------------------------- labels
_LABELS = None


def labels() -> dict:
    """Game text for the reports (data/scouting_labels.json)."""
    global _LABELS
    if _LABELS is None:
        _LABELS = gamedata.load("scouting_labels.json")
    return _LABELS


def variance_text(v) -> str:
    """The game's sureness words: 4 Accurate, 0 Fairly Accurate, 1 Semi-accurate, 2 Not Accurate, 3 Unknown."""
    return labels()["variance"].get(str(v), "Unknown") if v is not None else "Unknown"


def style_text(i) -> str:
    st = labels()["style"]
    return st[i] if i is not None and 0 <= i < len(st) else labels()["unknown"]


def tier_label(tier, group: str) -> str:
    """The game's potential label (TXT_GROWTH_TIER_<FWD|DEF|GOA>_<tier>), 'Unknown' outside 0-9."""
    g = {"F": "FWD", "D": "DEF", "G": "GOA"}.get(group, "FWD")
    return labels()["tier"][g][tier] if tier is not None and 0 <= tier <= 9 else labels()["unknown"]


def likeness(i) -> str:
    return labels()["likeness"].get(str(i), "") if i else ""


def trait_text(i) -> str:
    return labels()["trait"].get(str(i), "") if i is not None else ""


def _bracket(pairs, x):
    for i in range(0, len(pairs) - 1, 2):
        a, b = sorted((pairs[i], pairs[i + 1]))
        if a <= x <= b:
            return i // 2
    return None


_OFF = {k: o for o, k in {**A1, **B1}.items()}


def true_grades(fs: FranchiseSave, p: Player) -> list[int] | None:
    """A skater's true skill grades 1-10 (Shooting, Puck Skills, Senses, Skating, Physical, Defense):
    1 + the T47 bracket of the floor mean of the category's current ratings (VERIFIED: exact at variance 4, 98/98)."""
    if p.kind != "skater":
        return None
    rec = fs.rec_bytes(p, original=True)
    L = labels()
    out = []
    for c, keys in enumerate(L["skillCats"]):
        g = _bracket(L["t47"][c], sum(rec[_OFF[k]] for k in keys) // len(keys))
        out.append(None if g is None else min(g, 9) + 1)
    return out


ETA_OVERALL = {0: "76+", 1: "72-75", 2: "67-71", 3: "62-66", 4: "58-61", 5: "57 or less"}   # T33 r13 brackets
# the game's words for NHL ETA 0-5 (TXT_NHL_ENTRY_SUMMARY_*) and a short form
ETA_TEXT = {0: "NHL READY", 1: "1 YEAR", 2: "2 YEARS", 3: "3 YEARS", 4: "4 YEARS", 5: "5+ YEARS"}
ETA_SHORT = {0: "READY", 1: "1 YR", 2: "2 YRS", 3: "3 YRS", 4: "4 YRS", 5: "5+ YRS"}


def eta_bracket(overall: int) -> int:
    """The game's NHL-prediction bracket for an overall (T33 r13): the unlocked NHL ETA."""
    for b, lo in ((0, 76), (1, 72), (2, 67), (3, 62), (4, 58)):
        if overall >= lo:
            return b
    return 5
