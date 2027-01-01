"""The Be a Pro tables and texts, read from the player's own game (see build.py): rating curves, archetypes, trait trees,
X-Factors, line bands, energy and Health, and every conversation with its answers and what they change.

Tables are addressed by number, as the game stores them: `beaprokernel` 60-67 hold the trait trees, 0-12 the archetypes,
32-45 the line scores, 14-24 energy, Health and the meters; `enhancedkernel` 112 and 114 the curves; `xfactorskernel`
11 to 13 the X-Factors; `conversationkernel` 0-170 the conversations, 19 tables a speaker.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from ..beapro.data import ATTRS, GOALIE_ATTRS, NO_XFACTOR
from .tables import s16

FILES = {}


def file(name):
    def add(fn):
        FILES[name] = fn
        return fn
    return add


def _recs(rows, n):
    return [rows[i:i + n] for i in range(0, len(rows) - n + 1, n)]


# ------------------------------------------------------------------------------------------------ ratings, archetypes, traits
GROUPS = {0: "Shooting", 1: "Skill", 2: "Senses", 3: "Skating", 4: "Physical", 5: "Defense", 6: "Reflexes", 7: "Puck control",
          8: "Athletic", 9: "Social"}
ARCHETYPES = [("Sniper", 2), ("Playmaker", 1), ("Power Forward", 3), ("Two-Way Forward", 4), ("Grinder", 0),
              ("Enforcer Forward", 5), ("Defensive Defenseman", 6), ("Offensive Defenseman", 7), ("Enforcer Defenseman", 8),
              ("Two-Way Defenseman", 9), ("Standup", 10), ("Hybrid", 11), ("Butterfly", 12)]      # name, curve key
GATE = 18001                                            # "this meter must be high enough": not a node


@file("beapro_xp.json")
def _xp(g):
    t112, t114 = g.raw("enhancedkernel", 112), g.raw("enhancedkernel", 114)
    return {"curves": [[[r[2 * j], r[2 * j + 1]] for j in range(64)] for r in t114],
            "curveOf": [t112[9 * k + 8] for k in range(13)]}


@file("beapro_archetypes.json")
def _archetypes(g):
    out = []
    for i, (name, key) in enumerate(ARCHETYPES):
        r = g.raw("beaprokernel", i)[3]
        names = ATTRS if key < 10 else GOALIE_ATTRS
        out.append({"index": i, "name": name, "key": key, "summary": g.loc.get(f"TXT_BAP_ARCHETYPE_{i}_SUMMARY", ""),
                    "start": {n: [r[2 * a], r[2 * a + 1]] for a, n in enumerate(names)}})
    return out


def _trees(g, nodes, mods, costs, exps, names):
    """Families of trait nodes. A cost or EXP of -1 / -2 is a key into a price list, read by the node's column."""
    def lists(ti):
        r = g.rows("beaprokernel", ti)
        return {r[0][0]: r[1], r[2][0]: r[3]}
    costs, exps = lists(costs), lists(exps)
    pick = lambda row, col: row[min(col, len(row)) - 1]                                             # noqa: E731
    adds = defaultdict(list)
    for node, attr, exp, _flag in _recs(g.rows("beaprokernel", mods), 4):
        adds[node[0]].append((attr[0], exp[0]))
    fams = {}
    for r in _recs(g.rows("beaprokernel", nodes), 13):
        fam, index, node, column, cost = r[0][0], r[1][0], r[2][0], r[6][0], r[7][0]
        text = lambda kind, i: g.loc.get(f"TXT_BAP_TRAIT_{kind}{fam}_{i}", "")                      # noqa: E731,B023
        f = fams.setdefault(fam, {"family": fam, "name": text("", 1).strip(), "group": GROUPS.get(r[8][1], ""), "nodes": []})
        f["nodes"].append({
            "node": node, "index": index, "depth": r[5][0], "tp": pick(costs[cost], column) if cost in costs else cost,
            "requires": [x for x in r[9] if x not in (-1, GATE)], "likeGate": GATE in r[9],
            "name": (text("", index) or f["name"]).strip(), "desc": text("DESC_", index),
            "attrs": [{"attr": names[a], "exp": pick(exps[e], column) if e in exps else e} for a, e in adds[node]]})
    for f in fams.values():
        f["name"] = f["name"].title() if f["name"].isupper() else f["name"]
    return list(fams.values())


@file("beapro_traits.json")
def _traits(g):
    return {"skater": _trees(g, 60, 62, 64, 66, ATTRS), "goalie": _trees(g, 61, 63, 65, 67, GOALIE_ATTRS)}


@file("beapro_xfactors.json")
def _xfactors(g):
    """Tables 11 (skaters) and 12 (goalies): id, id, the requirement of each tier, its price. Table 13 holds the requirements in
    groups of six rows: number, n, used, (107, rating), least value, flag."""
    lists = {t: _recs(g.rows("xfactorskernel", t), 4) for t in (11, 12)}
    asks = defaultdict(list)
    for no, _, used, what, least, _ in _recs(g.rows("xfactorskernel", 13), 6):
        if used[0] and what[0] == 107 and what[1]:               # a rating: they are counted from 13, one number is left out
            asks[no[0]].append([ATTRS[what[1] - (13 if what[1] <= 28 else 12)], least[0]])
    needs = {str(r[0][0]): {"2": asks[r[2][1]], "3": asks[r[2][2]]} for r in lists[11]
             if r[0][0] not in NO_XFACTOR and asks.get(r[2][1]) and asks.get(r[2][2])}
    return {"costs": {str(r[0][0]): r[3] for t in lists for r in lists[t]}, "needs": needs,
            "skaterIds": [r[0][0] for r in lists[11]], "goalieIds": [r[0][0] for r in lists[12]],
            "names": {str(i): g.loc.get(f"TXT_XFACTOR_{i}", "") for i in range(31)},
            "desc": {str(i): g.loc.get(f"TXT_XFACTOR_DESC_{i}", "") for i in range(31)}}


# ------------------------------------------------------------------------------------------------ line scores, energy, Health
@file("beapro_lines.json")
def _lines(g):
    t = g.rows("beaprokernel", 32)
    band = lambda r: [[r[i + 1], r[i]] for i in range(0, len(r), 2)]                                # noqa: E731
    start = []
    for i in range(13):
        r = g.rows("beaprokernel", 33 + i)
        start.append({"new": r[0][0], "new2": r[2][0], "down": r[47][0], "up": r[56][0]})
    return {"bands": {"F": band(t[0]), "D": band(t[1]), "G": band(t[2])}, "units": band(t[3]), "start": start}


@file("beapro_energy.json")
def _energy(g):
    r14, r19, r20, r22, r24 = (g.rows("beaprokernel", t) for t in (14, 19, 20, 22, 24))
    return {"energy": {"max": r19[0][0], "start": r19[1][1], "startHealth": r19[1][0], "gainX": r19[3], "gainY": r19[4],
                       "healthGain": r19[2][1], "trade": r19[8]},
            "tiers": {"lo": r22[3], "hi": r22[4]}, "daily": r20[10][0],
            "penalty": {"x": r20[4], "y": r20[5], "y45": r20[8]},
            "meter": {"edges": r14[2], "cost": r24[9], "step": r24[33][0], "decay": r24[21]},
            "training": {"use": r24[26][0], "base": r24[25][1], "perLevel": r24[25][0], "reward": r24[25][2],
                         "rewardPerLevel": r24[24][2]}}


# ------------------------------------------------------------------------------------------------ conversations
SPEAKERS = {"Teammate": (19, ("TEAMMATE",)), "Agent": (38, ("AGENT",)), "Media": (57, ("MEDIA",)), "Coach": (76, ("COACH",)),
            "OneOffs": (114, ("ONEOFFS",)), "GM": (133, ("GENMGR", "GENGMR", "GENMRG"))}         # first table, text ids
TONES = {"Humble": "HUMBLE", "Swagger": "SWAGGER", "Confident": "CONFIDENT", "Influential": "INFLUENTIAL", "LEADER": "LEADER"}
TONE_ORDER = ("HUMBLE", "SWAGGER", "LEADER", "INFLUENTIAL", "CONFIDENT")
METERS = {0: "LINE SCORE", 1: "PP LINE SCORE", 2: "PK LINE SCORE", 3: "EA LINE SCORE", 4: "TEAMMATE", 5: "MANAGEMENT", 6: "BRAND",
          7: "LEGACY", 8: "DRAFT STOCK", 9: "FOLLOWERS", 10: "ENTITLEMENT", 11: "MONEY", 12: "TP", 13: "XFP", 14: "SALARY PERK"}
SHORT = {"ALTERNATE CAPTAINCY": "ALT. CAPTAINCY", "CASH OVER 3 MONTHS": "CASH 3 MO", "CASH OVER 6 MONTHS": "CASH 6 MO",
         "CASH OVER 12 MONTHS": "CASH 12 MO"}
MEMORY = {187, 188, 215}                                # what the game only remembers: no change to the pro
ATTR_KINDS = {109, 110, 395, 396, 461, 462}
NO_LIMIT = {15021, 20000, 30001, 50000}                 # as the second number: not a limit
OWNS_NODE, POSITION, SCORES = (134, 0), (4, 103), {(2, 37): "LINE", (2, 39): "LINE", (2, 40): "LINE", (2, 42): "UNIT"}
EQ, GE, GT, LE, LT, NE = 0, 1, 2, 3, 4, 5
MENU = {"CONTINUE", "GOODBYE", "PREFERENCE", "BACK", "END CONVERSATION", "STORYLINE", "1 YEAR", "2 YEARS", "3 YEARS", "4 YEARS"}     # only a button: the text in the table is a filler


def _cells(table):
    """Every row of a one-column table: a number, or a list when the row holds more or fewer than one."""
    out = []
    for c in table.cells:
        v = [x - (1 << 32) if x >= 1 << 31 else -1 if table.width == 2 and x == 0xFFFF else x for x in c[0]]
        out.append(v[0] if len(v) == 1 else v)
    return out


def _pair(v):
    return v if isinstance(v, list) else [v, None]


def _paths(tree, limit=60):
    """Every way through a decision tree: [([(row, held), ...], (code, argument)), ...]."""
    nodes, out = {r[1]: r for r in tree}, []

    def go(n, seen, conds):
        if len(out) >= limit:
            return
        r = nodes.get(n)
        if r is None or n in seen:
            out.append((conds, (None, n)))
            return
        to = r[7] if isinstance(r[7], list) else [r[7], r[7]]
        for held, code, arg in ((True, r[6][3], to[1]), (False, r[6][1], to[0])):
            step = conds + [(r, held)]
            if code in (1, 2) and arg in nodes:
                go(arg, seen | {n}, step)
            else:
                out.append((step, (code, arg)))
    if nodes:
        go(0 if 0 in nodes else min(nodes), frozenset(), [])
    return out


def _tests(r):
    """[(comparison, number), ...] of one condition; None when its two halves are not simply "and"."""
    lo, hi = _pair(r[4])
    joined = r[5][1] if isinstance(r[5], list) else -1
    first = [(EQ if r[3][1] == -1 else r[3][1], lo)]
    if joined == -1 or r[3][3] == -1:
        return first
    return first + [(r[3][3], hi)] if joined == 6 else None


def _span(tests, lo, hi):
    for op, v in tests:
        if op == EQ:
            lo, hi = max(lo, v), min(hi, v)
        elif op in (GE, GT):
            lo = max(lo, v + (op == GT))
        elif op in (LE, LT):
            hi = min(hi, v - (op == LT))
        else:
            return None
    return (lo, hi) if lo <= hi else None


def _words(conds):
    """A condition list in plain words, or None when one of them has no plain meaning."""
    out = []
    for r, held in conds:
        what, tests = tuple(r[2]), _tests(r)
        if not held or tests is None:
            return None
        if what == POSITION:
            s = {(0, 2): "FORWARDS", (3, 4): "DEFENSE", (5, 5): "GOALIES"}.get(_span(tests, 0, 5))
        elif what in SCORES:
            s = _span(tests, 0, 10000)
            s = s and f"{SCORES[what]} SCORE {s[0]:,}–{s[1]:,}"
        else:
            s = None
        if not s:
            return None
        out.append(s)
    return " · ".join(out)


def _gate(tree):
    """(nodes the pro must own, when the answer is offered in plain words, "?" = depends on the situation)."""
    paths = _paths(tree)
    opened = [c for c, (code, _a) in paths if code == 7]
    need = [r[4][0] if isinstance(r[4], list) else r[4] for c in opened for r, _held in c
            if tuple(r[2]) == OWNS_NODE and r[3][1] in (0, -1)]
    if need:
        return need, ""
    said = [_words(c) for c in opened]
    whole = opened and all(said) and all(code in (5, 7) for _c, (code, _a) in paths)
    return [], " / ".join(dict.fromkeys(said)) if whole else "?"


def _effect(r, desc):
    (kind, i), (lo, hi) = r[2], _pair(r[3])
    meter = kind in (64, 467) and METERS.get(i)
    if kind in MEMORY:
        return None
    if kind in ATTR_KINDS:
        name = "ATTRIBUTE BONUS"
    elif kind in (64, 112, 467):
        name = meter or desc.get(i, "").upper()
    else:
        name = "POTENTIAL GRADE" if kind == 113 else ""
    if not name or (lo is None and hi is None):
        return None                                     # no text in the game either
    ranged = hi not in NO_LIMIT and hi is not None and (_pair(r[4])[0] == 1 or (_pair(r[4])[0] == 0 and (r[5] or 0) >= 0))
    lo, hi = int(lo), int(hi) if ranged else int(lo)
    if kind == 467 and i in (4, 5, 6, 7):               # the four meters are stored x 100
        return {"name": name, "lo": lo / 100, "hi": hi / 100, "unit": "pts"}
    return {"name": SHORT.get(name, name), "lo": lo, "hi": hi, "unit": ""}


def _speaker(g, base, texts, lines, desc):
    t = g.tables("conversationkernel")
    get = lambda role, n: _recs(_cells(t[base + role]), n)                                          # noqa: E731
    nodes, gates, results = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in get(5, 10):
        nodes[r[0]].append(r)
    for r in get(7, 9):
        gates[r[0]].append(r)
    for r in get(12, 6):
        results[r[0]].append(r)
    first = lambda v: v[0] if isinstance(v, list) else v                                            # noqa: E731

    def answer(node, r):
        label = g.loc.get(f"TXT_CONVO_TACT_{r[4][1] if isinstance(r[4], list) else r[4]}", "").strip()
        gate, effects = first(r[3]), []
        need, when = _gate(gates[gate]) if gate is not None and gate >= 0 else ([], "")
        for e in results.get(first(r[8]), []):
            x = _effect(e, desc)
            if x and x not in effects:
                effects.append(x)
        said = next((s for s in (g.loc.get(f"TXT_CONVERSATION_ANSWER_{i}", "") for i in (r[9] if isinstance(r[9], list) else [r[9]])) if s), "")
        return {"node": node, "label": label.upper(), "tone": TONES.get(label, ""), "lock": need, "when": when,
                "text": "" if texts == ("TEAMMATE",) or label.upper() in MENU else said.strip(), "effects": effects}

    talks = []
    for b in get(0, 12):
        block, count, root = b[0], b[2], b[7]
        after = (b[8] if isinstance(b[8], list) else [b[8]])[:count]
        use = sorted({n for n in after if n is not None} | ({root} - {None, -1} if not isinstance(root, list) else set()))
        answers = [answer(n, r) for n in use for r in nodes.get(n, [])]
        line = next((s for s in (lines(texts, block + i) for i in range(count)) if s), "")
        if answers:
            talks.append({"block": block, "line": line, "days": b[9], "answers": answers})
    return talks


def _tones(talks):
    """What each tone usually gives: the middle sizes over every answer with that tone."""
    count, seen = Counter(), defaultdict(lambda: defaultdict(list))
    for a in (a for t in talks for a in t["answers"] if a["tone"]):
        count[a["tone"]] += 1
        for e in a["effects"]:
            seen[a["tone"]][e["name"]].append((e["lo"], e["hi"]))
    mid = lambda v: sorted(v)[len(v) // 2] if v else None                                           # noqa: E731
    out = []
    for tone in TONE_ORDER:
        top = []
        for name, v in seen[tone].items():
            up = [(a, b) for a, b in v if a >= 0 and b > 0 and not (a == 0 and abs(b) >= 15000)]
            down = [(a, b) for a, b in v if a < 0]
            if name == "TRAIT" or not (up or down):     # a trait is a family number, not an amount
                continue
            most = lambda s: mid([b if abs(b) < 15000 else a for a, b in s])                        # noqa: E731
            top.append({"name": name, "pos": len(up), "neg": len(down), "posLo": mid([a for a, _ in up]), "posHi": most(up),
                        "negLo": mid([a for a, _ in down]), "negHi": most(down)})
        top.sort(key=lambda e: -(e["pos"] + e["neg"]))
        out.append({"tone": tone, "answers": count[tone], "effects": top[:8]})
    return out


@file("beapro_convo.json")
def _conversations(g):
    said, desc = {}, {}
    for k, v in g.loc.items():
        if m := re.fullmatch(r"TXT_(BAPR|BAP)_([A-Z_]+?)_BODY_(\d+)_(\d+)", k):
            key = (m[1], m[2], int(m[3]))
            if key not in said or int(m[4]) < said[key][0]:
                said[key] = (int(m[4]), v.strip())
        elif m := re.fullmatch(r"TXT_CONVO_IMPACT_DESC_(\d+)", k):
            desc[int(m[1])] = v.strip().rstrip(":")

    def lines(texts, i):                                # the newer wording of a line wins
        return next((said[f, t, i][1] for f in ("BAPR", "BAP") for t in texts if (f, t, i) in said), "")
    speakers = [{"speaker": s, "talks": _speaker(g, base, texts, lines, desc)} for s, (base, texts) in SPEAKERS.items()]
    out = {"speakers": speakers, "tones": _tones([t for s in speakers for t in s["talks"]])}
    for a in (a for s in speakers for t in s["talks"] for a in t["answers"]):
        a["effects"] = a["effects"][:8]                 # the page shows no more; the tones count them all
    return out
