"""Tactics fit to YOUR head coach's system for every skater (advice only; built on
chemistry.fit_detail).

Forwards are compared with the coach on five settings (carry / dump, cycle / shoot, efficiency / energy, shot block,
line strategy), defence on two (cycle / shoot, hold / pinch): 100 a match, 51 one step apart, 10 opposite, softened by
adaptability (save +0x19E); fit = the average. Labels 91+ GOOD, 51-90 OKAY, 50 or less POOR (CODE). VERIFIED indirectly:
the CPU lines rebuild 576/576 only with fit. Fit is never stored in the save.
- Your own players on the club's line sheet: their current line (a spare: as line 1), with an accepted tactics talk's
  buy-in entry, exactly as the TALKS page.
- Everyone else: the line of your system he fits best (the screen's entry rule for a player not on your sheet
  is still unknown), with the fit at every line.
Goalies have no fit. Line strategy 0-3 = Overload / Crash the net / Behind the net / 2-3."""
from __future__ import annotations

from functools import lru_cache

from . import chemistry as CH
from .franchise import FranchiseSave, Player

GOOD, OKAY = 91, 51
F_DIMS = [("CARRY / DUMP", ("CARRY", "BALANCED", "DUMP")), ("CYCLE / SHOOT", ("CYCLE", "BALANCED", "SHOOT")),
          ("EFFICIENCY / ENERGY", ("EFFICIENCY", "BALANCED", "ENERGY")), ("SHOT BLOCK", ("NOT BLOCK", "BALANCED", "BLOCK")),
          ("LINE STRATEGY", ("OVERLOAD", "CRASH THE NET", "BEHIND THE NET", "2-3"))]
# line strategy 0-3 = the strategy menu's offence line style (QfUJ offenseN = strategyoptions StrategyId 5; the coach
# template entry equals it on 64/64 clubs)
# D settings in save / template order: bias1 = Hold line / Pinch, bias2 = Cycle / Shoot (the game's enum names
# GAMETEAM_DEFENSEn_BIAS1_HOLD_LINE_PINCH / _BIAS2_CYCLE_SHOOT)
D_DIMS = [("HOLD / PINCH", ("HOLD LINE", "BALANCED", "PINCH")), ("CYCLE / SHOOT", ("CYCLE", "BALANCED", "SHOOT"))]
ADJUST = {1: "×0.90", 2: "×0.93", 3: "×0.96", 4: "×0.96", 5: "", 6: "+5 FLOOR", 7: "+5 FLOOR", 8: "+10 FLOOR",
          9: "+15 FLOOR", 10: "+15 FLOOR"}


def label(v: int) -> str:
    return "GOOD" if v >= GOOD else "OKAY" if v >= OKAY else "POOR"


def _rel(a, b) -> str:
    d = abs(a - b)
    return "MATCH" if d == 0 else "ONE APART" if d == 1 else "OPPOSITE" if d == 2 else "DIFFERENT"


@lru_cache(maxsize=200_000)
def _fit(unit, adapt, psid, pe, csid, ce):
    return CH.fit_detail(unit, adapt, psid, pe, csid, ce)


class Context:
    """Your club's coach style, line sheet and buy-ins (cached on the save by context())."""

    def __init__(self, fs: FranchiseSave, club: int):
        self.club = club
        self.csid = CH.coach_style(fs, club)
        self.coach = next((c for c in CH.coaches(fs) if c["team"] == club and c["role"] == 0), None)
        self.buy = CH.buyins(fs)
        self.lines = {m["pid"]: ("F" if unit == 0 else "D", line)
                      for _, unit, line, ms in CH.lines(fs, club) for m in ms}
        self.rows = {r["playerindex"] for r in CH.roster_rows(fs, club)}


def context(fs: FranchiseSave, club: int) -> Context:
    c = getattr(fs, "_tacfit_ctx", None)
    if c is None or c.club != club:
        c = fs._tacfit_ctx = Context(fs, club)
    return c


def _short(unit: str, idx: int) -> str:
    return ("L" if unit == "F" else "P") + str(idx + 1)


def player_fit(fs: FranchiseSave, p: Player, club: int, detail: bool = False) -> dict | None:
    """{fit, label, unit, line, short ('L2' / 'P1'), own, buyin, adapt, adjust, byLine, best, bestFit[, dims]} or None
    for a goalie. Your own players: their current line (a spare: line 1). Everyone else: the line of your system he
    fits best (ties go to the higher line)."""
    rec = fs.rec_bytes(p, original=True)
    if rec[0x1AC] == 4 or len(rec) < 0x2A0:
        return None
    ctx = context(fs, club)
    m = CH.member(fs, p, 0, ctx.buy)
    own = p.pid in ctx.rows
    unit = "D" if rec[0x1AC] == 3 else "F"
    n = 4 if unit == "F" else 3
    pe = 0
    if own:
        a = m["A"]
        pe = a if 0 <= a <= n - 1 else 0
    by_line = [_fit(unit, m["adapt"], m["style"], pe, ctx.csid, e)[0] for e in range(n)]
    best = max(range(n), key=lambda e: (by_line[e], -e))
    if own:
        unit_l, line = ctx.lines.get(p.pid, (unit, 0))
        where = f"{unit_l}{line + 1}" if p.pid in ctx.lines else "AS LINE 1"
        idx = min(line, n - 1)
    else:
        idx, where = best, f"AS LINE {best + 1}"
    v, parts, po, co = _fit(unit, m["adapt"], m["style"], pe, ctx.csid, idx)
    out = {"fit": v, "label": label(v), "unit": unit, "line": where, "short": _short(unit, idx), "own": own,
           "buyin": own and ctx.buy.get(p.pid) is not None, "adapt": m["adapt"], "adjust": ADJUST[m["adapt"]],
           "byLine": by_line, "best": best, "bestFit": by_line[best]}
    if detail:
        dims = F_DIMS if unit == "F" else D_DIMS
        out["dims"] = [{"dim": n_, "player": opts[po[k]], "coach": opts[co[k]], "match": _rel(po[k], co[k]),
                        "value": parts[k], "label": label(parts[k])} for k, (n_, opts) in enumerate(dims)]
    return out


HIDDEN_TIP = "Style not scouted: fit unknown in the game view."


def view(fs: FranchiseSave, p: Player, club: int, hidden: bool = False) -> dict:
    """A list cell: {label (GOOD / OKAY / POOR, '' = none), value (-1 = none), text ('L2 82' / '?' / ''), tip}.
    hidden = the game view does not know his style (fog of war / unscouted prospect)."""
    if club is None or club >= 32:
        return {"label": "", "value": -1, "text": "", "tip": ""}
    f = player_fit(fs, p, club)
    if f is None:
        return {"label": "", "value": -1, "text": "", "tip": ""}
    if hidden:
        return {"label": "", "value": -1, "text": "?", "tip": HIDDEN_TIP}
    lines = " · ".join(f"{_short(f['unit'], e)} {v}" for e, v in enumerate(f["byLine"]))
    where = (f"on {f['short']}" if f["own"] and f["line"] != "AS LINE 1" else f"best as {f['short']}")
    return {"label": f["label"], "value": f["fit"], "text": f"{f['short']} {f['fit']}",
            "tip": f"A hint, no effect on your games. Fit {f['fit']} {f['label'].lower()}, {where}. By line: {lines}."}


def all_fits(fs: FranchiseSave, club: int) -> dict[int, dict]:
    """rec -> player_fit (no detail) for every skater in the save."""
    out = {}
    for p in fs.players:
        f = player_fit(fs, p, club)
        if f is not None:
            out[p.rec] = f
    return out


def badge(fs: FranchiseSave, p: Player, club: int) -> dict:
    """{value, label, tip} for a card's fit icon: the tooltip names the line entry and every setting; {} for a goalie."""
    d = player_fit(fs, p, club, detail=True)
    if d is None:
        return {}
    lines = " · ".join(f"{_short(d['unit'], e)} {v}" for e, v in enumerate(d["byLine"]))
    where = f"on {d['short']}" if d["own"] and d["line"] != "AS LINE 1" else f"best as {d['short']}"
    head = (f"A hint, no effect on your games. Fit to your head coach's system, {where}"
            + (" (bought in)" if d["buyin"] else "") + f". By line: {lines}"
            + (f", adaptability {d['adapt']} {d['adjust']}" if d["adjust"] else ""))
    return {"value": d["fit"], "label": d["label"], "short": d["short"],
            "tip": head + "\n" + "\n".join(f"{x['dim']}: {x['player']} vs {x['coach']} = {x['value']}" for x in d["dims"])}
