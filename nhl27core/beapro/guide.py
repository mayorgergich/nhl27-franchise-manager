"""What to know before simulating: the coach's goals on the form score, the energy a sim throws away, what low Health holds
back, and a short checklist.

Goals: a coach's or GM's goal is judged when the pro's games at his level reach N, on the average form of those games:
  8 games   a line up, the call-up: 65 after a modest answer, 75 after Swagger      20 games  the coach's Performance Challenge: 65
  preseason Make the Team: 70 (a form-based season value; the mean of the preseason's forms is used here)
Energy (seen in two played careers: 12 energy = exactly 1 TP or XFP): +6 every Monday (+5 at very low Health), cap 12."""
from __future__ import annotations

import datetime
import math

from . import energy as EN
from . import traits, xp
from .career import PHYSICAL, level_run
from .data import load, needs

PER_POINT = 12
TRAIN_COST = 3                                                  # energy per training use
CAP = 12
GOALS = [{"key": "line", "games": 8, "bars": [("MODEST", 65), ("SWAGGER", 75)]},
         {"key": "challenge", "games": 20, "bars": [("ANY", 65)]}]
MAKE_TEAM = 70
PRESEASON, JUNIORS = (7,), (44, 45)                              # level byte of the game log
SPANS = [("1 WEEK", 7), ("2 WEEKS", 14), ("1 MONTH", 30), ("3 MONTHS", 91), ("5 MONTHS", 151)]


def _d(iso: str) -> datetime.date:
    return datetime.date.fromisoformat(iso)


def mondays(a: str, b: str) -> int:
    """The energy days after `a`, up to and with `b`."""
    x, y = _d(a), _d(b)
    return max(0, (y.toordinal() - 1) // 7 - (x.toordinal() - 1) // 7)       # day 1 of the calendar is a Monday


# ------------------------------------------------------------------ goals
def level_games(pro: dict) -> list[dict]:
    """The games at the pro's level now. After a move to another league (called up, sent down, back from the World Juniors)
    the count starts again, though the log still ends with the games before it."""
    run = level_run(pro["games"])
    now, last = pro["teams"]["current"] or {}, (run[-1]["team"] or {}) if run else {}
    return [] if run and now.get("row") != last.get("row") and now.get("league") != last.get("league") else run


def _state(forms: list[int], n: int, bar: int) -> dict:
    """One bar over a window of n games: where it stands and the average the games left must reach."""
    k, s = len(forms), sum(forms)
    if k == n:
        return {"bar": bar, "need": None, "status": "PASSED" if s >= bar * n else "MISSED"}
    need = math.ceil((bar * n - s) / (n - k))
    return {"bar": bar, "need": max(0, need), "status": "OPEN" if not k else "OUT OF REACH" if need > 100 else
            "ON TRACK" if s >= bar * k else "BEHIND"}


def goals(pro: dict) -> dict:
    """{'windows': [...], 'preseason': None or the Make the Team test, 'inside': a window is under way}"""
    run = level_games(pro)
    lvl = run[-1]["level"] if run else None
    pre = [g["form"] for g in pro["games"] if g["level"] in PRESEASON]
    out = {"windows": [], "preseason": None, "inside": False, "games": len(run), "level": lvl}
    if pre:
        avg = sum(pre) / len(pre)
        live = lvl in PRESEASON
        out["preseason"] = {"games": len(pre), "avg": round(avg), "bar": MAKE_TEAM, "forms": pre, "live": live,
                            "status": ("ON TRACK" if avg >= MAKE_TEAM else "BEHIND") if live else "PASSED" if avg >= MAKE_TEAM else "MISSED"}
        out["inside"] = live
    if lvl in PRESEASON + JUNIORS:                              # neither has 8 games
        return out
    for w in GOALS:
        forms = [g["form"] for g in run[:w["games"]]]
        out["windows"].append({"key": w["key"], "n": w["games"], "games": len(forms), "forms": forms,
                               "avg": round(sum(forms) / len(forms)) if forms else None,
                               "bars": [dict(_state(forms, w["games"], b), answer=a) for a, b in w["bars"]]})
        out["inside"] |= 0 < len(forms) < w["games"]
    return out


# ------------------------------------------------------------------ energy
def sim_loss(energy: int, health: float, date: str, days: int) -> dict:
    """The energy that finds no room when `days` are simulated from `date` with nothing spent."""
    end = (_d(date) + datetime.timedelta(days=days)).isoformat()
    gain, e, lost = EN.weekly_gain(health), energy, 0
    for _ in range(mondays(date, end)):
        lost += max(0, e + gain - CAP)
        e = min(CAP, e + gain)
    return {"until": end, "lost": lost, "points": lost / PER_POINT, "energy": e}


def safe_until(energy: int, health: float, date: str) -> str:
    """The last day a sim can run to without losing energy: the Sunday before the Monday that overflows."""
    gain, day = EN.weekly_gain(health), _d(date)
    monday = day + datetime.timedelta(days=7 - day.weekday())
    while energy + gain <= CAP:
        energy += gain
        monday += datetime.timedelta(days=7)
    return (monday - datetime.timedelta(days=1)).isoformat()


def _xfp_spent(a: list, b: list) -> int:
    costs, old = load("xfactors")["costs"], {i: t for i, t in a}
    return sum(sum(costs[str(i)][old.get(i, 0):t]) for i, t in b)


def stretches(days: list[dict], games: list[dict]) -> list[dict]:
    """Between two saves with no game of his in between: the energy that came in and what became of it. 12 energy per TP or
    XFP earned; the rest was lost at the cap, or went to Health and
    likeability, which the save does not say."""
    t, played, out = {**traits.tree(), **traits.tree(True)}, {g["date"] for g in games}, []
    rows = [x for x in days if x["energy"] is not None]
    for a, b in zip(rows, rows[1:]):
        if any(a["date"] < d <= b["date"] for d in played):
            continue
        came = mondays(a["date"], b["date"]) * EN.weekly_gain(a["health"] or 100)
        if not came:
            continue
        points = b["tp"] - a["tp"] + sum(t[n]["tp"] for n in b["nodes"] if n not in a["nodes"] and n in t) + \
            (b["xfp"] or 0) - (a["xfp"] or 0) + _xfp_spent(a["xfactors"], b["xfactors"])
        rest = max(0, came - (b["energy"] - a["energy"]) - PER_POINT * max(0, points))
        out.append({"from": a["date"], "to": b["date"], "came": came, "points": points, "rest": rest})
    return out


# ------------------------------------------------------------------ Health
def held_back(pro: dict, days: list[dict]) -> list[dict]:
    """The six physical ratings now against their best at full Health in an earlier save: what low Health holds back at least
    (a pattern of a played career, not read from the game's code)."""
    k = (pro["archetype"] or {}).get("key")
    full = [x["physical"] for x in days if (x["health"] or 0) >= 99]
    now = {r["name"]: r for r in pro["ratings"]}
    out = []
    for a in PHYSICAL:
        if a not in now:
            continue
        r = now[a]
        best = max((x[a] for x in full if a in x), default=None)
        out.append({"attr": a, "live": r["live"], "held": max(0, best - r["exp"]) if best is not None else None,
                    "full": max(r["live"], xp.rating(k, r["attr"], best)) if best is not None and k is not None else None})
    return out


def health(h: float) -> dict:
    return {"health": h, "penalty": EN.health_penalty(h), "energy": math.ceil(max(0, 100 - h) / 15), "days": math.ceil(max(0, 100 - h) / 2)}


# ------------------------------------------------------------------ before a sim
def xfactor_buys(pro: dict) -> list[dict]:
    """The cheapest thing each X-Factor slot can take: a new one, or the next tier while his ratings allow it."""
    d = load("xfactors")
    names = EN.TIERS
    own = pro["store"]["xfactors"]
    have = {x["id"] for x in own}
    new = min((x["costs"][0] for x in EN.xfactor_prices(pro["player"]["kind"] == "goalie") if x["id"] not in have), default=0)
    live = {r["name"]: r["live"] for r in pro["ratings"]}
    out = [{"name": "NEW X-FACTOR", "tier": names[0], "cost": new}] if len(own) < 3 else []
    return out + [{"name": d["names"].get(str(x["id"]), "?").upper(), "tier": names[x["tier"]], "cost": d["costs"][str(x["id"])][x["tier"]]}
                  for x in own if 1 <= x["tier"] < 3 and all(live.get(a, 99) >= n for a, n in needs(x["id"], x["tier"] + 1))]


def checklist(pro: dict, g: dict) -> list[dict]:
    st, tp = pro["store"], pro["logic"]["tp"]
    e, h, xfp = st["energy"], st["health"], st["xfp"]
    buys = [b for b in xfactor_buys(pro) if xfp is not None and b["cost"] <= xfp]
    w = next((w for w in g["windows"] if 0 < w["games"] < w["n"]), None)
    return [{"key": "energy", "ok": e is not None and e < TRAIN_COST, "value": None if e is None else f"{e} / {CAP}"},
            {"key": "tp", "ok": tp == 0, "value": str(tp)},
            {"key": "xfp", "ok": not buys, "value": None if xfp is None else str(xfp), "buys": buys},
            {"key": "health", "ok": h is not None and h >= 90, "value": None if h is None else f"{h}%"},
            {"key": "goal", "ok": not g["inside"], "value": f"{w['games']} / {w['n']}" if w else
             f"{g['preseason']['games']}" if g["preseason"] and g["preseason"]["live"] else ""}]
