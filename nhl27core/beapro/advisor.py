"""Which trait node to buy next for this build.

For every node the pro can buy now: the EXP it adds, the exact rating change from his saved EXP, what those points do on
the ice (onice), weighted by the coach's weights for his archetype and position, and that value per trait point. Social
nodes add no rating EXP and are listed apart. plan() spends a budget on the best value per point, looking one node ahead
so that a cheap root that opens a rich node is not skipped."""
from __future__ import annotations

from . import onice, traits, xp

VALUE_UNIT = 100.0          # on-ice value in "% of a mechanic's range" points


def node_row(n: dict, key: int, exp: list[int], w: dict, tp_balance: int) -> dict:
    goalie = key >= 10
    v = traits.node_value(n["node"], key, exp, goalie)
    attrs, val = [], 0.0
    for a in v["attrs"]:
        i = a["index"]
        # on-ice value of the EXP step, measured between the fractional ratings before and after (a node that stays
        # inside one bracket still moves the pro toward the next point)
        r0, r1 = xp.frac_rating(key, i, exp[i]), xp.frac_rating(key, i, a["expAfter"])
        g = onice.gain(a["attr"], r0, r1) * w.get(a["attr"], 1.0) * VALUE_UNIT
        val += g
        attrs.append(dict(a, value=round(g, 2), weight=w.get(a["attr"], 1.0), fracBefore=round(r0, 2),
                          fracAfter=round(r1, 2)))
    tones = [traits.TONE_NODES[n["node"]]] if n["node"] in traits.TONE_NODES else []
    return {"node": n["node"], "label": traits.label(n), "family": n["familyName"], "group": n["group"],
            "tp": n["tp"], "attrs": attrs, "ratingPoints": v["exact"], "expected": v["expected"],
            "value": round(val, 2), "perTp": round(val / n["tp"], 2) if n["tp"] else 0.0,
            "affordable": n["tp"] <= tp_balance, "social": n["social"], "tones": tones,
            "toneTip": traits.TONE_NODE_TIP.get(n["node"], ""), "desc": n.get("desc", ""),
            "likeGate": n.get("likeGate", False), "depth": n["depth"],
            "unlocks": [c["node"] for c in traits.tree(goalie).values() if n["node"] in c["requires"]]}


def rank(pro: dict) -> dict:
    """{'rating': [...best value per TP first], 'social': [...], 'weights': {...}} for the pro read by save.read_pro."""
    if not pro["archetype"]:
        return {"rating": [], "social": [], "weights": {}}
    key = pro["archetype"]["key"]
    exp = [r["exp"] for r in pro["ratings"]]
    owned = set(pro["logic"]["nodes"])
    w = onice.weights(pro["archetype"]["name"], pro["player"]["pos"])
    tp = pro["logic"]["tp"]
    rows = [node_row(n, key, exp, w, tp) for n in traits.frontier(owned, key >= 10)]
    rating = sorted((r for r in rows if not r["social"]), key=lambda r: (-r["perTp"], r["tp"], r["node"]))
    social = sorted((r for r in rows if r["social"]), key=lambda r: (not r["tones"], r["tp"], r["node"]))
    return {"rating": rating, "social": social, "weights": w}


def plan(pro: dict, budget: int) -> dict:
    """Greedy TP plan: repeatedly buy the frontier node (or node + one child it opens) with the best value per TP
    that fits the budget. Returns the steps with the rating changes, and the final ratings per attribute."""
    if not pro["archetype"]:
        return {"budget": budget, "spent": 0, "steps": [], "changed": [], "value": 0.0}
    key = pro["archetype"]["key"]
    exp = [r["exp"] for r in pro["ratings"]]
    owned = set(pro["logic"]["nodes"])
    w = onice.weights(pro["archetype"]["name"], pro["player"]["pos"])
    left = budget
    steps = []
    t = traits.tree(key >= 10)
    while left > 0:
        best = None
        for n in traits.frontier(owned, key >= 10):
            if n["social"] or n["tp"] > left:
                continue
            a = node_row(n, key, exp, w, left)
            opts = [([a], a["value"], n["tp"])]
            exp2 = list(exp)
            for x in a["attrs"]:
                exp2[x["index"]] = x["expAfter"]
            for cid in a["unlocks"]:
                c = t[cid]
                if c["social"] or n["tp"] + c["tp"] > left or not all(r in owned | {n["node"]} for r in c["requires"]):
                    continue
                b = node_row(c, key, exp2, w, left)
                opts.append(([a, b], a["value"] + b["value"], n["tp"] + c["tp"]))
            for seq, val, cost in opts:
                score = val / cost
                if best is None or score > best[0] + 1e-9:
                    best = (score, seq)
        if best is None or best[0] <= 0:
            break
        for r in best[1]:
            for x in r["attrs"]:
                exp[x["index"]] = x["expAfter"]
            owned.add(r["node"])
            left -= r["tp"]
            steps.append(r)
    changed = []
    for r in pro["ratings"][1:]:
        r0, r1 = xp.rating(key, r["attr"], r["exp"]), xp.rating(key, r["attr"], exp[r["attr"]])
        if r1 != r0:
            changed.append({"attr": r["name"], "before": r0, "after": r1, "exp": exp[r["attr"]] - r["exp"]})
    return {"budget": budget, "spent": budget - left, "steps": steps, "changed": changed,
            "value": round(sum(s["value"] for s in steps), 2)}
