"""Fog of war: what the game SHOWS for each player (the global GAME VIEW / TRUE VALUES mode).

Rules (VERIFIED in real franchise play: stored blur sits inside its tag's band 99.8-100 % of the time, about
61 % of other clubs' values are blurred, the user's club is exact):
- fog is on when franchise setting 390 = 1 (settings chunk 0x5858B61E, (u32 id, i32 value) pairs); a field is fogged
  when its show setting is 0: 391 overall, 392 ratings + stars, 393 potential, 394 role, 395 style;
- a fogged field shows the stored value of the club's pro scouting report (staffing chunk 0x1B9A22BB, block 5.20:
  three u64 counts, then 24-byte high-level, 180-byte complete and 264-byte team reports) with its tag: 4 EXACT,
  0 MIN, 1 MED, 2 MAX, 3 UNKNOWN (shown as unknown); no report = unknown;
- high-level report: +4 player id, +0x0C trade worth (i16) with tag +0x17, +0x0E overall / +0x0F tag, +0x10 style /
  +0x11, +0x12 confidence and +0x13 tier / +0x14, +0x15 role / +0x16; complete report: ratings at +52.. with tags
  at +78.., stars at +134.. with tags at +140.., player id at +160.
Pure reads; cached on the save object.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from . import gamedata, scouting as RS
from .franchise import A1, B1, G1, FranchiseSave, Player

SETTINGS_CHUNK = 0x5858B61E
STAFF_CHUNK = 0x1B9A22BB
FOG, SHOW = 390, {"overall": 391, "ratings": 392, "potential": 393, "role": 394, "style": 395}
SIZES = (24, 180, 264)
TAG_WORD = {4: "EXACT", 0: "MIN", 1: "MED", 2: "MAX", 3: "UNKNOWN"}
MARK = {4: "", 0: "±", 1: "±±", 2: "±±±", 3: "?"}      # the game's doubt as the manager marks it
_D = gamedata.load("fog.json")
_IDS = set(_D["settingIds"])
SK_ORDER, GK_ORDER = _D["skOrder"], _D["gkOrder"]


def settings(fs: FranchiseSave) -> dict[int, int]:
    """The franchise settings (id -> value): the longest run of (id, value) pairs with increasing known ids."""
    cached = getattr(fs, "_fog_settings", None)
    if cached is not None:
        return cached
    ch = next((c for c in fs.chunks if c["id"] == SETTINGS_CHUNK), None)
    out: dict[int, int] = {}
    if ch is not None:
        b = bytes(ch["body"])
        best = (0, 0)
        for ph in (0, 4):
            k, st, n, prev = ph, None, 0, -1
            while k + 8 <= len(b):
                i = struct.unpack_from("<I", b, k)[0]
                if i in _IDS and i > prev:
                    if st is None:
                        st, n = k, 0
                    n += 1
                    prev = i
                    if n > best[0]:
                        best = (n, st)
                else:
                    st, prev = None, -1
                k += 8
        n, st = best
        out = {struct.unpack_from("<I", b, st + 8 * j)[0]: struct.unpack_from("<i", b, st + 8 * j + 4)[0]
               for j in range(n)}
    fs._fog_settings = out
    return out


# card category code -> its star grade in the complete report (skaters: Shooting, Puck Skills, Senses, Skating,
# Physical, Defense; goalies: Reflexes, Puck Control, Athletics)
CAT_STAR = {"uvqy": 0, "iRWs": 1, "LERV": 2, "iGzh": 3, "hmtT": 4, "fzEr": 5, "eBkv": 0, "FSSN": 1, "IJhd": 2}


def star_text(grade: int) -> str:
    """A category grade 1-10 as stars (grade / 2): 7 -> '3½'. Whether the game draws half stars is
    not verified."""
    return f"{grade // 2 or ''}{'½' if grade % 2 else ''}" or "0"


def own_org(fs: FranchiseSave) -> set[int]:
    """The user's club and its AHL affiliate (TDB sbGR TxsC): the game shows them with true values."""
    t = fs.controlled_team()
    if t is None:
        return set()
    out = {t.row}
    try:
        sb = fs.db.table("sbGR")
        if "TxsC" in sb.f:
            aff = sb.get(t.row, "TxsC") - 1
            if aff >= 0:
                out.add(aff)
    except KeyError:
        pass
    return out


def status(fs: FranchiseSave) -> dict:
    """{'on': fog of war on, 'show': {field: shown true}} (a field is shown true when fog is off or exempted)."""
    s = settings(fs)
    on = s.get(FOG, 0) == 1
    return {"on": on, "show": {k: (not on) or s.get(i, 0) == 1 for k, i in SHOW.items()}}


def _reports(fs: FranchiseSave) -> tuple[dict, dict]:
    """(high-level reports by player id, complete reports by player id) of the club's pro scouting."""
    cached = getattr(fs, "_fog_reports", None)
    if cached is not None:
        return cached
    hl, cp = {}, {}
    ch = next((c for c in fs.chunks if c["id"] == STAFF_CHUNK), None)
    if ch is not None:
        b = bytes(ch["body"])
        for lo, n in RS._blocks(b).values():           # leaf blocks in walk order; the first that fits the counts
            if n < 24:
                continue
            c = struct.unpack_from("<3Q", b, lo)
            if max(c) > 100000 or 24 + sum(x * s for x, s in zip(c, SIZES)) != n:
                continue
            p = lo + 24
            for i in range(c[0]):
                r = b[p + 24 * i:p + 24 * (i + 1)]
                hl[struct.unpack_from("<H", r, 4)[0]] = r
            p += 24 * c[0]
            for i in range(c[1]):
                r = b[p + 180 * i:p + 180 * (i + 1)]
                cp[struct.unpack_from("<H", r, 160)[0]] = r
            break
    fs._fog_reports = (hl, cp)
    return hl, cp


def _cell(shown: bool, true, stored, tag, unknown=-1) -> dict:
    if shown:
        return {"v": true, "tag": 4}
    if stored is None or tag == 3:
        return {"v": unknown, "tag": 3}
    return {"v": stored, "tag": tag}


_OFF = {k: o for o, k in {**A1, **B1}.items()}
_GOFF = {k: o for o, k in {**A1, **G1}.items()}


def game_view(fs: FranchiseSave, p: Player, live_ovr: int | None = None) -> dict:
    """What the game shows for the player: {'fogged', 'overall', 'tier', 'conf', 'style', 'role', 'worth',
    'ratings': {code: cell}, 'stars': [cell] (6 skater / 3 goalie category grades)}, each cell {'v', 'tag'} (tag 4 = exact). Without fog every cell is the
    true value with tag 4. live_ovr overrides the true overall (pending edits)."""
    st = status(fs)
    r = fs.rec_bytes(p, original=True)
    true_ovr = r[0x1C3] if live_ovr is None else live_ovr
    if not st["on"]:
        return {"fogged": False, "overall": {"v": true_ovr, "tag": 4}, "tier": {"v": r[0x1D5], "tag": 4},
                "conf": {"v": r[0x1D2], "tag": 4}}
    hl, cp = _reports(fs)
    h, c = hl.get(p.pid), cp.get(p.pid)
    sh = st["show"]
    out = {"fogged": True,
           "overall": _cell(sh["overall"], true_ovr, h and h[0x0E], h and h[0x0F]),
           "tier": _cell(sh["potential"], r[0x1D5], h and h[0x13], h and h[0x14]),
           "conf": _cell(sh["potential"], r[0x1D2], h and h[0x12], h and h[0x14]),
           "style": _cell(sh["style"], None, h and h[0x10], h and h[0x11]),
           "role": _cell(sh["role"], None, h and h[0x15], h and h[0x16])}
    if h is not None and not sh["overall"]:
        out["worth"] = {"v": struct.unpack_from("<h", h, 0x0C)[0], "tag": h[0x17]}
    order, off = (GK_ORDER, _GOFF) if p.kind == "goalie" else (SK_ORDER, _OFF)
    out["ratings"] = {k: _cell(sh["ratings"], r[off[k]] if k in off else None, c and c[52 + i], c and c[78 + i], 0)
                      for i, k in enumerate(order)}
    # category grades 1-10 (stars = grade / 2): skaters 0 Shooting, 1 Puck Skills, 2 Senses, 3 Skating, 4 Physical,
    # 5 Defense; goalies 0 Reflexes, 1 Puck Control, 2 Athletics
    out["stars"] = [_cell(sh["ratings"], None, c and c[134 + j], c and c[140 + j], 0)
                    for j in range(3 if p.kind == "goalie" else 6)]
    return out
