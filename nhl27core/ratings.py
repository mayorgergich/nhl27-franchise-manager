"""Overall and category ratings recomputed exactly like NHL 27.

Skaters: six categories (composites), raw = clamp((sum(weight% x rating) - 3600) * 10 // div, 0, 1000) in tenths,
weights per player type, div 60 (58 for the type's signature category); stored category = min(99, raw // 10);
overall = min(99, sum(type weight% x raw) // 1000). Exact for types 1, 2, 4-10; type 3 (Enforcer D) approximate.
Goalies: three categories with div 60; overall = min(99, (60 saves + 20 athletic + 20 mental) // 1000).
"""
from __future__ import annotations

import json
from pathlib import Path
from . import gamedata

PARAMS = {int(k): v for k, v in gamedata.load("skater_ovr_params.json").items()}
GOALIE = gamedata.load("goalie_ovr_params.json")
LABELS = gamedata.load("rating_labels.json")

COMPOSITES = ["iGzh", "uvqy", "iRWs", "LERV", "hmtT", "fzEr"]
G_COMPOSITES = ["eBkv", "IJhd", "FSSN"]
TYPE_NAMES = {1: "Defensive D", 2: "Offensive D", 3: "Enforcer D", 4: "Two-Way D", 5: "Grinder",
              6: "Playmaker", 7: "Sniper", 8: "Power Forward", 9: "Two-Way Forward", 10: "Enforcer"}
GOALIE_TYPES = {0: "Stand-up", 1: "Hybrid", 2: "Butterfly"}
INPUTS = sorted({k for p in PARAMS.values() for w, _ in p["composites"].values() for k in w})
G_INPUTS = sorted({k for w, _ in GOALIE["composites"].values() for k in w})

# player-card order: (category, [ratings]) like the in-game card
SKATER_CARD = [("iRWs", ["iCvN", "ujcW", "oRUd", "YqXz"]), ("LERV", ["ShqX", "VlLd", "fRaZ"]),
               ("uvqy", ["KQBB", "DCvJ", "ObeE", "Hvje"]), ("fzEr", ["OTvp", "KrwV", "zRrS", "TUty"]),
               ("iGzh", ["ckxF", "pyYq", "YqOX", "kIjD", "bEdA"]), ("hmtT", ["oskO", "oisw", "seUB", "gUBy", "POYr"])]
GOALIE_CARD = [("eBkv", ["fdgB", "Nhuq", "nMNR", "DTrq", "ejux", "vcIl", "mshm"]),
               ("FSSN", ["oRUd", "fRaZ", "UqhP", "LMNx", "SiKH", "oLxj"]),
               ("IJhd", ["oskO", "pyYq", "seUB", "kIjD", "bEdA", "miXH"])]
CARD = {"skater": SKATER_CARD, "goalie": GOALIE_CARD}
CAT_SHORT = {"iRWs": "PSK", "LERV": "SEN", "uvqy": "SHT", "fzEr": "DEF", "iGzh": "SKT", "hmtT": "PHY",
             "eBkv": "REF", "FSSN": "PCK", "IJhd": "ATH"}
assert sorted(c for _, cs in SKATER_CARD for c in cs) == INPUTS
assert sorted(c for _, cs in GOALIE_CARD for c in cs) == G_INPUTS


def label(kind: str, code: str) -> str:
    if code == "FLFh":
        return "Overall"
    if code in LABELS["composites"]:
        return LABELS["composites"][code]
    return LABELS[kind][code]


def inputs(kind: str):
    return INPUTS if kind == "skater" else G_INPUTS


def composites(kind: str):
    return COMPOSITES if kind == "skater" else G_COMPOSITES


def _raw(weights, div, attrs):
    s = sum(attrs[k] * pct for k, pct in weights.items())
    return min(1000, max(0, (s - 3600) * 10 // div))


def compute(kind: str, ptype: int, attrs: dict) -> dict:
    """{'FLFh': overall, <category code>: stored value, 'raw': {category: tenths}}."""
    if kind == "skater":
        p = PARAMS[ptype]
        raw = {c: _raw(*p["composites"][c], attrs) for c in COMPOSITES}
        ovr = min(99, sum(raw[c] * p["overall"][c] for c in COMPOSITES) // 1000)
    else:
        raw = {c: _raw(*GOALIE["composites"][c], attrs) for c in G_COMPOSITES}
        ovr = min(99, sum(raw[c] * GOALIE["overall"][c] for c in G_COMPOSITES) // 1000)
    return {"FLFh": ovr, **{c: min(99, raw[c] // 10) for c in raw}, "raw": raw}


def type_name(kind: str, ptype: int) -> str:
    if kind == "goalie":
        return GOALIE_TYPES.get(ptype, f"type {ptype}")
    return TYPE_NAMES.get(ptype, f"type {ptype}")


def type_exact(kind: str, ptype: int) -> bool:
    return kind == "goalie" or bool(PARAMS.get(ptype, {}).get("verified", False))


def levers(kind: str, ptype: int, attrs: dict, top: int = 4):
    """The ratings that raise the overall most per +1, for this player's type and current values:
    sum over categories of (overall weight x rating weight x 10 / div / 1000). Ratings at 99 and categories
    already at the 1000 cap give nothing. Returns [(code, gain)] best first."""
    if kind == "skater":
        p = PARAMS[ptype]
        comps = {c: p["composites"][c] for c in COMPOSITES}
        wts = p["overall"]
    else:
        comps = {c: GOALIE["composites"][c] for c in G_COMPOSITES}
        wts = GOALIE["overall"]
    raw = compute(kind, ptype, attrs)["raw"]
    gain = {}
    for c, (w, div) in comps.items():
        if raw[c] >= 1000:
            continue
        for k, pct in w.items():
            if attrs.get(k, 0) >= 99:
                continue
            gain[k] = gain.get(k, 0.0) + wts[c] * pct * 10 / div / 1000
    return sorted(gain.items(), key=lambda kv: -kv[1])[:top]
