"""Trait trees, owned nodes and what a node buys.

Node id = 20000 + family x 100 + index. Buying a node adds its EXP to its attributes at once and the ratings follow, so a
node's worth is the rating change from the saved EXP. The social trees (Leader, Influential, Confidence) add no rating
EXP: they unlock answers in conversations."""
from __future__ import annotations

import functools

from . import xp
from .data import ATTRS, GOALIE_ATTRS, load

SOCIAL = {34, 36, 37}
# the answers each node unlocks
TONE_NODES = {23401: "LEADER", 23601: "INFLUENTIAL", 23605: "INFLUENTIAL", 23606: "INFLUENTIAL", 23607: "INFLUENTIAL",
              23608: "INFLUENTIAL", 23701: "CONFIDENT"}
TONE_NODE_TIP = {23401: "Leader L1: unlocks the LEADER answers",
                 23601: "Influential L1: unlocks the INFLUENTIAL answers",
                 23605: "Importance L1: the answer that keeps the pro in the NHL",
                 23606: "Importance L2: the answer that keeps the pro out of the scratch rotation",
                 23607: "Importance L3: the answer that keeps the pro off the 4th line / 3rd pair",
                 23608: "Importance L4: the answer that keeps the pro on the power play",
                 23701: "Confidence L1: unlocks the CONFIDENT answers"}


def node_id(family: int, index: int) -> int:
    return 20000 + family * 100 + index


@functools.lru_cache(maxsize=None)
def tree(goalie: bool = False) -> dict:
    """{node id: node dict + family fields}."""
    out = {}
    for f in load("traits")["goalie" if goalie else "skater"]:
        for n in f["nodes"]:
            d = dict(n)
            d.update(family=f["family"], familyName=f["name"], group=f["group"], social=f["family"] in SOCIAL)
            out[n["node"]] = d
    return out


def label(n: dict) -> str:
    """Short node label: the game's node name when it has its own (Leader - 1, Importance - 2 ...), else family + step."""
    nm = n["name"]
    if nm.strip().lower() != n["familyName"].strip().lower():
        return nm.upper().replace(" - ", " ")
    return f"{n['familyName'].upper()} {n['index']}"


def frontier(owned: set[int], goalie: bool = False) -> list[dict]:
    """Nodes the pro can buy next: not owned, every prerequisite node owned (the likeability some
    social nodes also ask for is kept as a flag)."""
    t = tree(goalie)
    return [n for nid, n in t.items() if nid not in owned and all(r in owned for r in n["requires"])]


def node_value(node: int, key: int, exp: list[int], goalie: bool = False) -> dict:
    """Per attribute the rating before and after, the exact gain, the expected gain (EXP / bracket width) and the EXP to
    the next point; totals and per TP."""
    n = tree(goalie)[node]
    names = GOALIE_ATTRS if goalie else ATTRS
    out = []
    for a in n["attrs"]:
        i = names.index(a["attr"])
        e0 = exp[i]
        e1 = min(xp.CAP, e0 + a["exp"])
        r0, r1 = xp.rating(key, i, e0), xp.rating(key, i, e1)
        lo, hi = xp.exp_range(key, i, r0)
        out.append({"attr": a["attr"], "index": i, "exp": a["exp"], "before": r0, "after": r1, "exact": r1 - r0,
                    "expected": round(a["exp"] / (hi - lo + 1), 3), "toNext": xp.exp_to_next(key, i, e0),
                    "expAfter": e1})
    tot = sum(o["expected"] for o in out)
    tp = n["tp"]
    return {"node": node, "family": n["familyName"], "tp": tp, "attrs": out, "expected": round(tot, 3),
            "exact": sum(o["exact"] for o in out), "perTp": round(tot / tp, 3) if tp else None}
