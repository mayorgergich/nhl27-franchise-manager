"""A club's stored strategy (advice only): playbook, per-line strategy and sliders, team options,
read from TDB QfUJ (leagueteamstrategies, row = club index) and labelled from
strategy.json (the app's own list, joined with the game's playbook tables on the player's PC). Shows what the AI does with each setting, never a win-chance or fit change: the sliders
do not feed tactics fit (CODE), and no option has a measured effect on results. Untested in a played game.
Only the sliders the game reads are shown (forward bias2 / bias6 and defence bias3-6 have no reader); the D settings
follow the confirmed order (bias1 = Hold line / Pinch, bias2 = Cycle / Shoot, the game's enum names)."""
from __future__ import annotations

import json
from pathlib import Path

from . import gamedata
from .franchise import FranchiseSave

_D = gamedata.load("strategy.json")
CAT_LABEL = dict(_D["categories"]) if isinstance(_D["categories"], list) else dict(_D["categories"].items())
F_SLIDERS = [("carry_dump", "forward{n}_bias1"), ("cycle_shoot", "forward{n}_bias3"), ("energy", "forward{n}_bias4"),
             ("shot_block", "forward{n}_bias5")]
D_SLIDERS = [("hold_pinch", "defense{n}_bias1"), ("d_cycle_shoot", "defense{n}_bias2")]
TEAM_FIELDS = [("oz_forecheck", "oz_forecheck"), ("nz_forecheck", "nz_forecheck"), ("def_pressure", "dpressure"),
               ("off_pressure", "opressure"), ("dzone", "defense"), ("breakout", "breakout_control"),
               ("breakout_style", "breakout_quick"), ("pp_form", "pp_1_strat"), ("pk_form", "pk4_1_strat"),
               ("faceoff", "faceoff")]
PK4_SVG = {0: "PK-wedge_112", 1: "PK-diamond", 2: "PK-passive_box", 3: "PK-large_box"}
PP5_SVG = {0: "PP-pp_131", 1: "PP-pp_umbrella", 2: "PP-pp_shooting", 3: "PP-pp_overload"}


def _row(fs: FranchiseSave, club: int) -> dict:
    t = fs.db.table("QfUJ")
    if club >= t.cur_records:
        return {}
    return {name: t.get(club, code) for name, code in _D["qfuj"].items() if code in t.f}


def _decode(field: str, v: int) -> int:
    return 3 - v if field in _D["reversed"] else v


def _f(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def slider_effect(key: str, v: int) -> str:
    if v == 5:
        return "NEUTRAL"
    e = {k: t.get(str(v)) for k, t in _D["sliders"][key]["effect"].items()}
    if key == "carry_dump":
        return f"SKATE ×{_f(e['skate_bias'])} · DUMP ×{_f(e['dump_bias'])}"
    if key in ("cycle_shoot", "d_cycle_shoot"):
        s = f"PASS ×{_f(e['pass_bias'])} · SHOT ×{_f(e['shoot_bias'])}"
        return s + (f" · ONE-TIMERS ×{_f(e['one_timer_factor'])}" if key == "d_cycle_shoot" else "")
    if key == "energy":
        return f"EFFORT {e['effort_shift']:+.2f} · HUSTLE {_f(e['hustle_factor'])}" + (" · NO GLIDE" if e.get("glide_flag_cleared") else "")
    if key == "shot_block":
        return f"BLOCK CONE {_f(e['block_cone_deg'])}°"
    if key == "hold_pinch":
        return f"GAP ×{_f(e['gap_factor'])} · STEP-UP {_f(e['boards_high_pinch_ft'])} FT"
    return ""


def _option(cat: str, value: int, pick: int = 0):
    for k, e in _D["entries"].items():
        if e["category"] == cat and len(e["values"]) > pick and e["values"][pick] == value:
            return k, e
    return None, None


def _svg(cat: str, value: int) -> str:
    if cat in ("oz_forecheck", "nz_forecheck"):
        pre = ("OZ-" if cat == "oz_forecheck" else "NZ-") + f"{value}-"
        return next((f for s, f in _D["svg"].items() if s.startswith(pre)), "")
    if cat == "pk_form":
        return _D["svg"].get(PK4_SVG.get(value, ""), "")
    if cat == "pp_form":
        return _D["svg"].get(PP5_SVG.get(value, ""), "")
    return ""


def club_strategy(fs: FranchiseSave, club: int) -> dict:
    r = _row(fs, club)
    if not r:
        return {"error": "no strategy row for this club"}
    book = next((b for b in _D["playbooks"] if b["id"] == r.get("playbookid")), None)
    menu = book["menu"] if book else {}

    def in_menu(cat, key):
        return key in (menu.get(cat) or []) if menu.get(cat) else True

    lines = []
    for n in range(1, 5):
        v = r.get(f"offense{n}")
        k, e = _option("line_strategy", v) if v is not None else (None, None)
        lines.append({"line": f"F{n}", "strategy": e["label"].upper() if e else "?", "strategyTip": e["tip"] if e else "",
                      "outside": bool(k and not in_menu("line_strategy", k)),
                      "sliders": [{"key": key, "label": f"{_D['sliders'][key]['left']} / {_D['sliders'][key]['right']}".upper(),
                                   "v": r.get(f.format(n=n), 5), "effect": slider_effect(key, r.get(f.format(n=n), 5))}
                                  for key, f in F_SLIDERS]})
    for n in range(1, 4):
        lines.append({"line": f"D{n}", "strategy": "", "strategyTip": "", "outside": False,
                      "sliders": [{"key": key, "label": f"{_D['sliders'][key]['left']} / {_D['sliders'][key]['right']}".upper(),
                                   "v": r.get(f.format(n=n), 5), "effect": slider_effect(key, r.get(f.format(n=n), 5))}
                                  for key, f in D_SLIDERS]})
    team = []
    for cat, field in TEAM_FIELDS:
        if field not in r:
            continue
        val = _decode(field, r[field])
        stored, _ = _option(cat, val)
        opts = []
        for k, e in _D["entries"].items():
            if e["category"] != cat or not e["values"] or e.get("kind") not in ("option", ""):
                continue
            if cat == "pk_form" and not k.startswith("pk."):
                continue                                         # pk3.* = the 3-man shapes (pk3_{u}_strat)
            opts.append({"key": k, "label": e["label"].upper(), "tip": e["tip"], "on": k == stored,
                         "menu": in_menu(cat, k)})
        team.append({"cat": cat, "label": CAT_LABEL.get(cat, cat).upper(), "options": opts,
                     "outside": bool(stored and not in_menu(cat, stored)), "svg": _svg(cat, val)})
    return {"error": "", "playbook": (book["name"] if book else f"PLAYBOOK {r.get('playbookid')}").upper(),
            "style": (book or {}).get("style", "").upper(), "lines": lines, "team": team}
