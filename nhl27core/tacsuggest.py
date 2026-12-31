"""Scheme fit suggestions (advice only): how the roster would fit other coach styles, the coaching-
style talk as a lottery, and the ideal option per setting per line. Built on
nhl27core.chemistry's fit model.

- Fit is a hint with no effect on the player's games (no reader in his results, lines, ice time, morale,
  growth or trades). The strategy sliders (TDB QfUJ) do NOT feed fit (CODE), so no slider change is shown as changing it.
- The coaching-style talk lands on a random id inside the chosen group's range (placement 0x038BEDD0: id = lo +
  floor(n x pct / 100), pct 0-99), so a group is a lottery: its expected roster mean, its best and worst id. The NHL
  coach cards (ids 201-232) can never be re-reached, and buy-ins (players set to the coach's style) break when the
  style changes. Which menu button maps to which range is OPEN: groups are labelled by id range (T13 categories).
- Players: the club's skaters on its line sheet (spares are left out), each at his line's
  coach entry with his buy-in entry."""
from __future__ import annotations

from . import chemistry as CH
from .franchise import FranchiseSave

GROUPS = [("BALANCED", 0, 39), ("OFFENSIVE", 40, 79), ("DEFENSIVE", 80, 119), ("PHYSICAL", 120, 159), ("TEACHER", 160, 200)]
F_NAMES = [("CARRY / DUMP", ("CARRY", "BALANCED", "DUMP")), ("CYCLE / SHOOT", ("CYCLE", "BALANCED", "SHOOT")),
           ("EFFICIENCY / ENERGY", ("EFFICIENCY", "BALANCED", "ENERGY")), ("SHOT BLOCK", ("NOT BLOCK", "BALANCED", "BLOCK")),
           ("LINE STRATEGY", ("OVERLOAD", "CRASH THE NET", "BEHIND THE NET", "2-3"))]
D_NAMES = [("HOLD / PINCH", ("HOLD LINE", "BALANCED", "PINCH")), ("CYCLE / SHOOT", ("CYCLE", "BALANCED", "SHOOT"))]
CARDS = (201, 232)


def group_of(sid: int) -> str:
    for nm, lo, hi in GROUPS:
        if lo <= sid <= hi:
            return nm
    return "COACH CARD" if CARDS[0] <= sid <= CARDS[1] else "?"


def roster(fs: FranchiseSave, club: int) -> list[dict]:
    by = {p.pid: p for p in fs.players}
    buy = CH.buyins(fs)
    lm = {m["pid"]: (unit, line) for _, unit, line, ms in CH.lines(fs, club) for m in ms}
    out = []
    for r in CH.roster_rows(fs, club):
        pid = r["playerindex"]
        if pid not in by or pid not in lm:
            continue
        rec = fs.rec_bytes(by[pid], original=True)
        if rec[0x1AC] == 4 or len(rec) < 0x2A0:
            continue
        m = CH.member(fs, by[pid], 0, buy)
        m["unit"], m["line"] = ("F" if lm[pid][0] == 0 else "D"), lm[pid][1]
        out.append(m)
    return out


def _fit(m: dict, sid: int) -> int:
    unit = m["unit"]
    n = 4 if unit == "F" else 3
    a = m["A"]
    pe = a if 0 <= a <= n - 1 else 0
    return CH.fit_detail(unit, m["adapt"], m["style"], pe, sid, min(m["line"], n - 1))[0]


def summarize(vals: list[int]) -> dict:
    return {"mean": round(sum(vals) / len(vals), 1) if vals else 0, "good": sum(1 for x in vals if x >= 91),
            "okay": sum(1 for x in vals if 51 <= x < 91), "poor": sum(1 for x in vals if x < 51)}


def _dim_val(unit, k, m, co):
    e = m["A"] if 0 <= m["A"] <= (3 if unit == "F" else 2) else 0
    if unit == "F":
        d, (a0, a4) = CH._f_entry(m["style"], e)
        if k < 4:
            po, pi = d[k]
            return CH._adj(CH.T37[32 + 16 * k + 3 * pi + po][co], m["adapt"])
        row = 183 + a4 if a0 == 3 else 96 + 3 * a4 + a0
        return CH._adj(CH.T37[row][co], m["adapt"])
    d = CH._d_entry(m["style"], e)
    po, pi = d[k]
    return CH._adj(CH.T37[16 * k + 3 * pi + po][co], m["adapt"])


def ideal(ms: list[dict]) -> dict:
    out = {}
    for unit, nl, names in (("F", 4, F_NAMES), ("D", 3, D_NAMES)):
        for line in range(nl):
            grp = [m for m in ms if m["unit"] == unit and m["line"] == line]
            if not grp:
                continue
            dims = []
            for k, (nm, opts) in enumerate(names):
                scores = [round(sum(_dim_val(unit, k, m, co) for m in grp) / len(grp), 1) for co in range(len(opts))]
                best = max(range(len(opts)), key=lambda i: scores[i])
                dims.append({"dim": nm, "scores": dict(zip(opts, scores)), "best": opts[best], "bestValue": scores[best]})
            out[f"{unit}{line + 1}"] = {"players": [m["name"] for m in grp], "dims": dims,
                                       "lineMean": round(sum(d["bestValue"] for d in dims) / len(dims), 1)}
    return out


def suggest(fs: FranchiseSave, club: int) -> dict:
    """{current, groups, top, ideal, heads, players, skaters} (names upper-case)."""
    ms = roster(fs, club)
    coach = next((c for c in CH.coaches(fs) if c["team"] == club and c["role"] == 0), None)
    cur = coach["style"] if coach else 0
    per_id = {sid: summarize([_fit(m, sid) for m in ms]) for sid in range(0, 233)}
    groups = []
    for nm, lo, hi in GROUPS:
        n = hi - lo + 1
        wts = [0] * n
        for pct in range(100):
            wts[min(n - 1, n * pct // 100)] += 1
        vals = [per_id[lo + i]["mean"] for i in range(n)]
        best = max(range(lo, hi + 1), key=lambda s: per_id[s]["mean"])
        worst = min(range(lo, hi + 1), key=lambda s: per_id[s]["mean"])
        groups.append({"group": nm, "ids": [lo, hi], "expected": round(sum(v * w for v, w in zip(vals, wts)) / 100, 1),
                       "bestId": best, "best": per_id[best]["mean"], "worstId": worst, "worst": per_id[worst]["mean"],
                       "shareGood": round(sum(per_id[s]["good"] for s in range(lo, hi + 1))
                                          / (len(vals) * max(1, len(ms))) * 100, 1)})
    ranked = sorted(range(0, 233), key=lambda s: -per_id[s]["mean"])
    heads = []
    for c in CH.coaches(fs):
        if c["role"] == 0 and c["team"] < 32 and c["team"] != club:
            heads.append({"name": c.get("name", ""), "team": c["team"], "style": c["style"],
                          "group": group_of(c["style"]), **per_id[c["style"]]})
    heads.sort(key=lambda r: -r["mean"])
    return {"coach": coach.get("name", "") if coach else "", "current": {"style": cur, "group": group_of(cur), **per_id[cur]},
            "groups": groups, "top": [{"style": s, "group": group_of(s), **per_id[s]} for s in ranked[:10]],
            "ideal": ideal(ms), "heads": heads[:10], "skaters": len(ms),
            "players": [{"name": m["name"], "unit": m["unit"], "line": m["line"] + 1, "style": m["style"],
                         "buyin": m["A"] if m["A"] >= 0 else None, "fitNow": _fit(m, cur)} for m in ms]}
