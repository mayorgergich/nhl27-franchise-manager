"""Draft day (advice only): the CPU's draft-day board and what each prospect can become.

The CPU drafts from one league-wide list, the central-scouting (CSR) ranking on draft day (VERIFIED: the final ranks match
the real 2027 picks with rho 1.000, 224/224 picks
inside the pick's window). That ranking is fixed when the class is created: draft-day CSR = stored value + the trend
share left at 0 weeks (scouting T44, 0x038C53E0), so it is known from any save in the season (1420/1420 exact from the
season-start save). Each pick is a weighted choice inside a rank window (T31), ~80 % the best candidate.

can_become: a seeded Monte Carlo of the game's growth roll (nhl27core.growth) over ten seasons as a
drafted player; the best overall of each path, p10 / p50 / p90."""
from __future__ import annotations

import json
import random
from pathlib import Path

from . import gamedata, growth as GR
from . import scouting as SC
from .franchise import FranchiseSave, Player

T44 = gamedata.load("csr_trend.json")["t44"]
# T31 pick windows: CSR ranks [lo, hi] the CPU picks from at pick x (rows 0, 2-13; same for every need case)
WX = [1, 5, 15, 31, 60, 90, 120, 150, 180, 210, 250]
WLO = [1, 4, 11, 27, 55, 83, 113, 140, 170, 200, 240]
WHI = [1, 6, 19, 35, 65, 97, 127, 160, 190, 220, 260]
SIMS, YEARS = 100, 10


def _tdiv(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if x0 <= x <= x1:
            return y0 + _tdiv((y1 - y0) * (x - x0), (x1 - x0)) if x1 != x0 else y0
    return ys[-1]


def _bracket(row, x):
    v = T44[row]
    for i in range(0, len(v) - 1, 2):
        if min(v[i], v[i + 1]) <= x <= max(v[i], v[i + 1]):
            return i // 2
    return 0


def trend_adj(amount: int, ttype: int, weeks: int) -> int:
    """0x038C53E0: the trend share left `weeks` before the draft (T44)."""
    off = 22 if amount >= 1 else 0
    yrow = 2 + _bracket(1 + off, amount) + (ttype - 3 if amount > 0 else ttype) * 5 + off
    pts = sorted(zip(T44[off], T44[yrow]))
    pct = _interp([a for a, _ in pts], [b for _, b in pts], max(0, min(42, weeks)))
    return max(-400, min(400, _tdiv(pct * amount, 100)))


def final_ranks(fs: FranchiseSave) -> dict[int, int]:
    """player id -> his rank on the CPU's draft-day board (1 = first pick). Empty without a rookie store."""
    st = SC.rookie_store(fs)
    order = sorted(st, key=lambda pid: (-(st[pid]["value"] + trend_adj(st[pid]["trend"], st[pid]["trendType"], 0)),
                                        st[pid]["csr"]))
    return {pid: i + 1 for i, pid in enumerate(order)}


def window(pick: int) -> tuple[int, int]:
    return _interp(WX, WLO, pick), _interp(WX, WHI, pick)


def availability(rank: int | None, pick: int) -> str:
    """'there' = no earlier pick's window reaches him; 'maybe' = inside an earlier window; 'gone' = ranked above this
    pick's window (the CPU takes him first)."""
    if rank is None:
        return "there"
    if pick <= 1 or rank > window(pick - 1)[1]:
        return "there"
    return "maybe" if rank >= window(pick)[0] else "gone"


def can_become(fs: FranchiseSave, p: Player, sims: int = SIMS, years: int = YEARS) -> tuple[int, int, int] | None:
    """(p10, p50, p90) of his best overall over `years` seasons as a drafted player (the game's growth roll)."""
    if not p.born or not fs.date:
        return None
    ry = GR.next_roll_year(fs.date)
    rng = random.Random(p.pid)
    tops = []
    for _ in range(sims):
        st = GR.state_of(fs, p, ry)
        st["pool"] = False                       # drafted: the normal roll, not the undrafted-junior path
        best = st["ovr"]
        for y in range(years):
            st["season_year"] = ry + y
            new = GR.year_step(st, rng)
            st["ovr"], st["age"] = new, st["age"] + 1
            best = max(best, new)
        tops.append(best)
    tops.sort()
    q = lambda f: tops[min(len(tops) - 1, int(f * len(tops)))]       # noqa: E731
    return q(0.1), q(0.5), q(0.9)


def pick_plan(rows: list[dict], picks: list[int], max_goalies: int = 1, alts: int = 2) -> list[dict]:
    """For each of your picks (in order): the best "can become" among the players likely there; when that player
    will still be there at your next pick, the best one who won't (you get both). rows need pid, goes (draft-day
    rank or None), become (p50), becomeHi (p90), group. -> [{pick, next, target, why, alts}]."""
    used, goalies, out = set(), 0, []
    for i, pk in enumerate(picks):
        nxt = picks[i + 1] if i + 1 < len(picks) else None
        pool = [r for r in rows if r["pid"] not in used and r.get("become") is not None
                and r.get("goes") is not None and availability(r["goes"], pk) != "gone"
                and (r["group"] != "G" or goalies < max_goalies)]
        key = lambda r: (-r["become"], -r["becomeHi"], r["goes"])      # noqa: E731
        pool.sort(key=key)
        if not pool:
            out.append({"pick": pk, "next": nxt, "target": None, "why": "", "alts": []})
            continue
        best, why = pool[0], "BEST LEFT"
        if nxt is not None and availability(best["goes"], nxt) == "there":
            # he will still be there at your next pick: spend this one on the best player who won't be
            urgent = [r for r in pool if availability(r["goes"], nxt) != "there"]
            if urgent:
                best, why = urgent[0], "WON'T LAST"
        elif nxt is not None:
            why = "WON'T LAST"
        used.add(best["pid"])
        goalies += best["group"] == "G"
        out.append({"pick": pk, "next": nxt, "target": best, "why": why,
                    "alts": [r for r in pool if r["pid"] != best["pid"]][:alts]})
    return out
