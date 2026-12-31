"""Player and coach conversations (Conversations, step 2; advice only, never writes): which topics the game offers
today, the accept odds of each option and what a yes does, from the game's conversation kernel trees
(data/convo_data.json).

The trees are evaluated exactly (talkodds.walk semantics). An input that is not decoded yet
is left free: both branches are followed, so a result is exact when every input it
touched is known and a min-max range otherwise ("free" lists the inputs that made it a range).

Inputs: talkodds.player_stats plus: S267.56 on an NHL club, 59/60/61
injured / cannot play / days left, 66 overall +0x1C3, 69 style class (+0x1DF), 70 position group +0x1AC, 80
personality +0x1A5, 166-171 aptitude tiers (category bytes through enhancedkernel T84), 172 / 227 secondary / primary
position, 225 his organisation is the user's (+0x1AF), S222.19/24/33 defensive awareness / faceoffs / speed, S262/362.184
-186 clause fields; coach S275.247 style category (coachingkernel T9), S275.254/255/258 Offense / Defense / Teaching
levels (T0 r75). Lock gates (f3[1]) are not gates and are not applied. Objective trees: the 30 / 60-day timer counts as
elapsed. Still unmapped (ranges): contract-engine S362.80/173/180/215/216, S267.165/178, S228.513/515, coach S275.237,
S326 / S327, S267.162."""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

from . import gamedata, chemistry as CH
from . import frontoffice as FO
from . import roster as RO
from . import talkodds as TO
from .franchise import FranchiseSave

_D = gamedata.load("convo_data.json")


def _g(spk, role):
    return {int(k): v for k, v in _D[spk][role].items()}


P_REPLY, P_GATE, P_PROMISE = _g("Players", "reply"), _g("Players", "gate"), _g("Players", "promise")
C_REPLY, C_GATE, C_PROMISE = _g("Coach", "reply"), _g("Coach", "gate"), _g("Coach", "promise")
P_NODES = {int(k): v for k, v in _D["Players"]["nodes"].items()}
C_NODES = {int(k): v for k, v in _D["Coach"]["nodes"].items()}
OPS = TO.OPS
T84 = _D["t84"]
XP_LEVELS = [x - 65536 if x > 32767 else x for x in _D["coach_xp_levels"]]
T9 = _D["coach_t9"]
T13 = _D["coach_t13"]          # the other style-category table (staff XP, CPU scheme); which one the
                               # talk input S275.247 uses is open (St. Louis 216: T9 Physical, T13 Balanced)
SK_TIER = {1: 0x28F, 2: 0x28D, 3: 0x28E, 4: 0x290, 5: 0x28C, 6: 0x28B}    # aptitude category byte per k
GK_TIER = {1: 0x25F, 2: 0x25E, 3: 0x25D}
STAT_K = {166: 2, 167: 4, 168: 1, 169: 5, 170: 6, 171: 3}
ATTR_OFF = {19: 0x21D, 24: 0x220, 33: 0x1C7}                              # S222.x -> skater rating byte
T13_SCHEME = [0, 2, 1, 3, 4]                         # coachingkernel T13: id range 0-39, 40-79, ... -> scheme
COACH_STYLE = {0: "BALANCED", 1: "DEFENSIVE", 2: "OFFENSIVE", 3: "PHYSICAL", 4: "TEACHER"}


def _objectives() -> dict[str, dict[int, int]]:
    out: dict[str, dict[int, int]] = {}
    for g, desc in _D["Players"]["promises"].items():
        m = re.match(r"(\d)-Month Objective: (?:Become an? )?(.+)$", desc or "")
        if m:
            out.setdefault(m.group(2), {})[int(m.group(1))] = int(g)
    return out


OBJECTIVES = _objectives()
STYLE_GOAL = {("F", "Two-Way"): "Two-Way Forward", ("F", "Sniper"): "Sniper", ("F", "Playmaker"): "Playmaker",
              ("F", "Power Forward"): "Power Forward", ("F", "Grinder"): "Grinder",
              ("D", "Two-Way"): "Two-Way Defenseman", ("D", "Offensive"): "Offensive Defenseman",
              ("D", "Defensive"): "Defensive Defenseman", ("G", "Hybrid"): "Hybrid Goalie",
              ("G", "Butterfly"): "Butterfly Goalie"}
POS_NAMES = ["C", "LW", "RW", "LD", "RD", "G"]
TYPE_LABEL = {0: "GRINDER", 1: "PLAYMAKER", 2: "SNIPER", 3: "POWER FORWARD", 4: "TWO-WAY", 6: "DEFENSIVE",
              7: "OFFENSIVE", 9: "TWO-WAY", 10: "STAND-UP", 11: "HYBRID", 12: "BUTTERFLY"}   # S267.69 -> style label


# ---------------------------------------------------------------------- tree evaluation with free inputs
class _Free(Exception):
    def __init__(self, key):
        super().__init__(key)
        self.key = key


def _walk(G: dict, grp: int, vals: dict, elapsed: bool, limit: int = 80) -> tuple:
    """One path through tree `grp` (talkodds.walk semantics); raises _Free(key) at the first input it lacks. An
    operator the decoder does not know makes that test itself free (key ("op", grp, node))."""
    rows = G.get(grp, [])
    node = 0
    for _ in range(limit):
        rs = [r for r in rows if r[0] == node]
        if not rs:
            return ("end", node)
        _, kind, i, op1, op2, v1, v2, comb, cf, ct, af, at, chance = rs[0]
        if (kind, i) == (102, 1):
            return ("roll", chance, at, af)
        opk = ("op", grp, node)
        if opk in vals:
            ok = vals[opk]
        elif op1 not in OPS or (op2 != -1 and comb not in (-1, 6, 8)) or (comb == 6 and op2 not in OPS):
            raise _Free(opk)
        else:
            v = vals.get((kind, i))
            if v is None:
                raise _Free((kind, i))
            ok = OPS[op1](v, v1)
            if comb == 6 and op2 != -1:
                ok = ok and OPS[op2](v, v2)
            elif comb == 8 and op2 != -1 and ok:      # "days since that answer / promise >= v2"
                ok = elapsed
        code, arg = (ct, at) if ok else (cf, af)
        if code in (1, 2):
            node = arg
        elif code == 21:
            return ("say", arg)
        elif code in (5, 7):
            return ("gate", code, arg)
        else:
            return ("code", code, arg)
    return ("loop",)


def _cands(G: dict, grp: int, key: tuple) -> list:
    """Values of a free input that reach every region its tests distinguish (thresholds -1 / = / +1)."""
    ts = set()
    for r in G.get(grp, []):
        if (r[1], r[2]) == key:
            ts.add(r[5])
            if r[7] == 6 and r[4] != -1:
                ts.add(r[6])
    return sorted({t + d for t in ts if isinstance(t, int) for d in (-1, 0, 1)})


def _key_name(k) -> str:
    return "op" if k[0] == "op" else f"S{k[0]}.{k[1]}"


def explore(G: dict, grp: int, vals: dict, elapsed: bool = True, _free=frozenset(), _budget=None) -> list[tuple]:
    """Every consistent outcome of tree `grp`: [(outcome, frozenset(free input names))]. Free inputs take every
    value class their tests distinguish, so impossible fall-through paths never appear."""
    budget = _budget if _budget is not None else [3000]
    try:
        return [(_walk(G, grp, vals, elapsed), _free)]
    except _Free as e:
        k = e.key
        name = _key_name(k)
        if budget[0] <= 0:
            return [(("unknown",), _free | {name})]
        out = []
        for c in ([True, False] if k[0] == "op" else _cands(G, grp, k)):
            budget[0] -= 1
            v = dict(vals)
            v[k] = c
            out += explore(G, grp, v, elapsed, _free | {name}, budget)
        return out


def odds(G: dict, grp: int | None, vals: dict, elapsed: bool = True) -> dict:
    """{lo, hi, free, roll}: the accept chance range of a reply / promise tree. No tree (group 0) = accepted (100);
    a straight answer counts as 100 / 0 when it is a line the tree's rolls use for yes / no; lo = hi = None when no
    path can be read as a yes or a no (the reply is not modelled)."""
    if grp is None or grp <= 0 or grp not in G:
        return {"lo": 100, "hi": 100, "free": [], "roll": False}
    outs = explore(G, grp, vals, elapsed)
    rolls = [o for o, _ in outs if o[0] == "roll"]
    yes, no = {o[2] for o in rolls}, {o[3] for o in rolls}
    vs = []
    for o, _ in outs:
        if o[0] == "roll":
            vs.append(o[1])
        elif o[0] == "say" and o[1] in yes - no:
            vs.append(100)
        elif o[0] == "say" and o[1] in no - yes:
            vs.append(0)
    free = sorted(set().union(*(f for _, f in outs))) if outs else []
    if not vs:
        return {"lo": None, "hi": None, "free": free, "roll": False}
    return {"lo": min(vs), "hi": max(vs), "free": free, "roll": bool(rolls)}


def gate(G: dict, grp: int | None, vals: dict) -> dict:
    """{open: True | False | None, free}: an offer gate (no group = always offered)."""
    if grp is None or grp < 0 or grp not in G:
        return {"open": True, "free": []}
    outs = explore(G, grp, vals)
    res = {o[1] == 7 for o, _ in outs if o[0] == "gate"}
    free = sorted(set().union(*(f for _, f in outs))) if outs else []
    return {"open": res.pop() if len(res) == 1 else None, "free": free}


# ---------------------------------------------------------------------- effects
_EFX = {(222, 152): "TEAMMATES", (222, 153): "OWN PLAY", (222, 154): "MGMT", (222, 155): "STYLE",
        (222, 205): "INJURY DAYS", (222, 214): "POSITION", (222, 195): "2ND POSITION", (222, 194): "POS GROUP",
        (222, 117): "ADAPTABILITY", (222, 74): "RELATIONSHIP", (217, 198): "COACH MGMT",
        (217, 193): "INFLUENCE XP", (217, 200): "SCHEME", (217, 201): "F DEPLOYMENT", (217, 202): "D DEPLOYMENT",
        (217, 210): "5V5 OFFENSE", (217, 211): "5V5 DEFENSE", (217, 212): "POWER PLAY", (217, 213): "PENALTY KILL"}


def _size(s: str | None) -> str:
    if not s:
        return ""
    m = re.match(r"between (-?\d+) and (-?\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return f"{a:+d}..{b:+d}"
    m = re.match(r"(-?\d+)", s)
    return f"{int(m.group(1)):+d}" if m else ""


def effects_text(o: dict) -> str:
    parts = []
    for e in o.get("effects", []):
        k = (e["kind"], e["id"])
        if k in _EFX:
            parts.append(f"{_EFX[k]} {_size(e.get('size'))}".strip())
        elif e["kind"] == 222 and 224 <= e["id"] <= 233:
            parts.append("BUY-IN")
    return " · ".join(dict.fromkeys(parts))


# the follow-up results the options lead to (CODE)
STYLE_DONE = "STYLE · OWN PLAY +5..+10 · MGMT +5..+10"
POS_DONE = "POSITION · OWN PLAY +5..+10 · MGMT +5..+10"
FOCUS = {  # label -> (writes, status)
    "Conditioning": ("+3..+5 · +1..+3 · +1..+2 · −3..−2", "attr"),
    "Strength Training": ("+3..+5 · +1..+3 · +1..+2 · −3..−2", "attr"),
    "Skill Training": ("+3..+5 · +1..+3 · +1..+2 · −3..−2", "attr"),
    "5v5 Focused": ("+3..+5 · +1..+2 · +1..+2 · −3..−2", "attr"),
    "Powerplay": ("+3..+5 · +1..+3 · +1..+2 · −3..−2", "attr"),
    "Penalty Kill": ("+3..+5 · +1..+3 · +1..+2 · −3..−2", "attr"),
    "Video Sessions": ("+1..+2 ×2 · −3..−2 ×2", "attr"),
    "Youth Movement": ("+1..+2 ×2 · −3..−2 ×2", "attr"),
    "Team Bonding": ("TEAMMATES +5..+10 · MGMT +5..+10", "morale"),
    "Goalie Focused": ("G: +0..+1 ×4 · −2..−1 ×2", "attr"),
}


OFFSEASON = {  # area -> result set writes (CODE-partial: attribute ids not named, persistence open)
    "REFLEXES": "7 ATTR +0..+2", "PUCK CONTROL": "6 ATTR +0..+2", "ATHLETICISM": "6 ATTR +0..+2",
    "ADAPTABILITY": "ADAPTABILITY +1..+2", "SKATING": "4 ATTR +0..+2", "SHOOTING": "4 ATTR +0..+2",
    "SHOOT MORE": "SHOT/PASS BIAS −2..0", "PASS MORE": "SHOT/PASS BIAS +0..+2", "SKILL TRAINING": "4 ATTR +0..+2",
    "AWARENESS": "2 ATTR +0..+2", "PHYSICALITY": "4 ATTR +0..+2", "DEFENSIVE": "4 ATTR +0..+2",
    "DEFENSE": "2 ATTR +0..+2", "TWO-WAY": "ATTR +0..+2", "FACEOFF%": "FACEOFFS +0..+2",
}


def _pct(d: dict) -> tuple[int, int]:
    return d["lo"], d["hi"]


# ---------------------------------------------------------------------- players
def _s8(b: int) -> int:
    return b - 256 if b > 127 else b


def tier(v: int, row: int) -> int:
    """0x03E24E50: index of the (lo, hi) pair of enhancedkernel T84 row `row` that holds v."""
    r = T84[row]
    for i in range(len(r) // 2):
        lo, hi = r[2 * i], r[2 * i + 1]
        if lo <= v <= hi or (lo >= hi and hi <= v <= lo):
            return i
    return 0


def style_class(grp: int, ty: int) -> int:
    """S267.69: the type byte +0x1DF in the style gates' numbering (0x0397C4C0)."""
    if grp == 4:
        return 10 + (ty if ty - 1 < 2 else 0)
    if grp == 3:
        return 6 + ((ty - 1) if ty - 2 < 3 else 0)
    return (ty - 5) if 6 <= ty <= 10 else 0


def player_inputs(fs: FranchiseSave, club_row: int, phase: int | None = None) -> list[dict]:
    """talkodds.player_stats plus the inputs of the other talks (module docstring)."""
    out = []
    for x in TO.player_stats(fs, club_row, phase):
        p, r, sv = x["p"], x["rec"], x["sv"]
        grp = r[0x1AC]
        club = struct.unpack_from("<h", r, 0x11A)[0]
        inj = RO.injury(fs, p)
        sv[(267, 56)] = int(0 <= club < 32)
        sv[(267, 59)] = int(r[0x169] != 0)
        sv[(267, 60)] = int(bool(r[0x169]) and not (inj or {}).get("dayToDay", False))
        sv[(267, 61)] = r[0x162] if r[0x169] else 0
        sv[(267, 66)] = _s8(r[0x1C3])
        sv[(267, 69)] = style_class(grp, r[0x1DF])
        sv[(267, 70)] = grp
        sv[(267, 80)] = r[0x1A5]
        sv[(267, 172)] = r[0x1AE] if r[0x1AE] != 255 else -1
        sv[(267, 227)] = r[0x1AD]
        sv[(267, 88)] = r[0x19E]
        sv[(267, 87)] = struct.unpack_from("<h", r, 0x118)[0]
        for sid, k in STAT_K.items():
            if grp == 4:
                byte, row = (r[GK_TIER[k]] if k in GK_TIER else 0), (k + 7 if k < 4 else 7)
            else:
                byte, row = r[SK_TIER[k]], k
            sv[(267, sid)] = tier(byte, row)
        sv[(267, 225)] = int(_s8(r[0x1AF]) == club_row)
        if grp != 4:
            for k, off in ATTR_OFF.items():
                sv[(222, k)] = _s8(r[off])
        for kd in (262, 362):
            sv[(kd, 184)] = r[0x137]
        sv[(362, 185)], sv[(362, 186)] = r[0x138], r[0x141]
        sv[(275, 0)] = sv[(227, 0)]
        x["injury"] = inj
        out.append(x)
    return out


def _opts(node: int) -> list[dict]:
    return [o for o in P_NODES.get(node, []) if o["chance_used_pct"] > 0]


def _objective(goal: str, sv: dict) -> dict:
    g = OBJECTIVES.get(goal, {})
    res = {}
    for months, grp in g.items():
        v = dict(sv)
        v[(416, 0)] = grp
        res[months] = _pct(odds(P_PROMISE, grp, v))
    return res


def player_talks(x: dict) -> dict:
    """Everything the player-talk screen shows for one player (x from player_inputs)."""
    sv = x["sv"]
    grp = "F" if x["grp"] < 3 else "D" if x["grp"] == 3 else "G"
    topics = []
    seen = set()
    for o in _opts(26):
        if o["label"] in ("End Conversation",) or o["label"] in seen:
            continue
        gt = gate(P_GATE, o["offer_gate_group"], sv)
        if o["label"] == "Injury" and gt["open"] is False and sv.get((267, 223)) == 1:
            # g327 n2 blocks when S267.223 ("on the user's club") == 1; what that code5 does is open:
            # if it is the only block, show the talk as unconfirmed
            if gate(P_GATE, o["offer_gate_group"], {**sv, (267, 223): 0})["open"]:
                gt = {"open": None, "free": ["unconfirmed"]}
        if gt["open"] is False and any(t["label"] == o["label"] for t in topics):
            continue
        seen.add(o["label"])
        topics.append({"label": o["label"].upper(), "open": gt["open"], "free": gt["free"],
                       "odds": _pct(odds(P_REPLY, o["reply_group"], sv)), "effect": effects_text(o)})
    onice = []
    for o in _opts(2):
        if o["label"] == "New Topic":
            continue
        gt = gate(P_GATE, o["offer_gate_group"], sv)
        if gt["open"] is False:
            continue
        od = odds(P_REPLY, o["reply_group"], sv)
        onice.append({"label": o["label"].upper(), "open": gt["open"], "odds": _pct(od), "free": od["free"]})
    styles = []
    for o in _opts(22):
        if o["label"] in ("New Topic",):
            continue
        gt = gate(P_GATE, o["offer_gate_group"], sv)
        if gt["open"] is False:
            continue
        label = "Stand-Up" if (grp == "G" and o["label"] == "Play Style") else o["label"]
        od = odds(P_REPLY, o["reply_group"], sv)
        obj = _objective(STYLE_GOAL.get((grp, label), ""), sv)
        styles.append({"label": label.upper(), "odds": _pct(od), "free": od["free"], "m1": obj.get(1),
                       "m2": obj.get(2), "effect": STYLE_DONE})
    positions = []
    if grp != "G":
        for o in _opts(260):
            if o["label"] == "New Topic":
                continue
            gt = gate(P_GATE, o["offer_gate_group"], sv)
            if gt["open"] is False:
                continue
            od = odds(P_REPLY, o["reply_group"], sv)
            if o["label"] == "Change Position":
                label, goal = f"MOVE OUT OF {POS_NAMES[min(sv[(267, 70)], 5)]}", "Natural Position - C"
            else:
                short = {"Left Wing": "LW", "Right Wing": "RW", "Center": "C", "Left Defense": "LD",
                         "Right Defense": "RD"}[o["label"]]
                label, goal = f"ADD {short}", f"Secondary Position - {short}"
            obj = _objective(goal, sv)
            positions.append({"label": label, "odds": _pct(od), "free": od["free"], "m1": obj.get(1),
                              "m2": obj.get(2), "effect": POS_DONE})
    injury: list[dict] = []
    if x.get("injury"):                                  # nodes 90-93 = the same three answers in four contexts: merged
        for node in (90, 91, 92, 93):
            for o in _opts(node):
                od, ef = odds(P_REPLY, o["reply_group"], sv), effects_text(o)
                cur = next((i for i in injury if i["label"] == o["label"].upper()), None)
                if cur is None:
                    injury.append({"label": o["label"].upper(), "odds": _pct(od), "free": od["free"], "effect": ef})
                    continue
                lo = [v for v in (cur["odds"][0], od["lo"]) if v is not None]
                hi = [v for v in (cur["odds"][1], od["hi"]) if v is not None]
                cur["odds"] = (min(lo) if lo else None, max(hi) if hi else None)
                cur["free"] = sorted(set(cur["free"]) | set(od["free"]))
                if len(ef) > len(cur["effect"]):
                    cur["effect"] = ef
    offseason = []
    for node in (282, 283, 284):
        for o in _opts(node):
            if o["label"] == "New Topic" or (node == 282 and o["label"] in ("Offensive", "Defensive")):
                continue                                 # 282's Offensive / Defensive open the 283 / 284 menus
            gt = gate(P_GATE, o["offer_gate_group"], sv)
            if gt["open"] is False or o["label"].upper() in {i["label"] for i in offseason}:
                continue
            offseason.append({"label": o["label"].upper(), "effect": OFFSEASON.get(o["label"].upper(), "")})
    return {"group": grp, "topics": topics, "onice": onice, "styles": styles, "positions": positions,
            "injury": injury, "offseason": offseason}


# ---------------------------------------------------------------------- coach
def _xp_level(xp: int) -> int:
    row = XP_LEVELS
    for k in range(len(row) // 2):
        if row[2 * k] <= xp <= row[2 * k + 1]:
            return k + 1
    return 1 if xp < row[0] else len(row) // 2


def _category(style: int, table=None) -> int:
    r0, r1 = table or T9
    for k in range(len(r0) // 2):
        if r0[2 * k] <= style <= r0[2 * k + 1]:
            return r1[k]
    return r1[0]


def coach_inputs(fs: FranchiseSave, club_row: int, phase: int | None = None) -> dict:
    """The head coach (coach id // 8 = club, slot 0-3, role 0) and the coach-tree inputs."""
    ph = phase or TO.estimate_phase(fs)
    ctx0 = TO.s227_0(ph)
    sv = {(275, 0): ctx0, (227, 0): ctx0, (189, 0): -1, (418, 0): -1}
    cs = [c for c in CH.coaches(fs) if c["id"] // 8 == club_row and c["id"] % 8 < 4]
    hc = next((c for c in cs if c["role"] == 0), cs[0] if cs else None)
    cat = cat13 = None
    if hc:
        cat, cat13 = _category(hc["style"]), _category(hc["style"], T13)
        lv = [_xp_level(x) for x in hc["xp"]]
        sv[(275, 247)], sv[(275, 254)], sv[(275, 255)], sv[(275, 258)] = cat, lv[0], lv[1], lv[4]
    return {"sv": sv, "phase": ph, "style": COACH_STYLE.get(cat, ""), "coach": hc,
            "style13": COACH_STYLE.get(cat13, ""), "styleSure": cat == cat13}


def eval_option(spk: str, node: int, index: int, vals: dict) -> dict:
    """{open, odds (lo, hi) | (None, None), free} of one option."""
    nodes, G_gate, G_reply = (P_NODES, P_GATE, P_REPLY) if spk == "Players" else (C_NODES, C_GATE, C_REPLY)
    o = next(o for o in nodes[node] if o["index"] == index)
    gt = gate(G_gate, o["offer_gate_group"], vals)
    od = odds(G_reply, o["reply_group"], vals)
    return {"open": gt["open"], "odds": (od["lo"], od["hi"]), "free": sorted(set(gt["free"]) | set(od["free"]))}


def _c_opts(node: int) -> list[dict]:
    return [o for o in C_NODES.get(node, []) if o["chance_used_pct"] > 0]


def coach_talks(ci: dict) -> dict:
    sv = ci["sv"]
    ci = {**ci, "style": ci.get("style") or ""}
    topics = []
    for node in (38, 40):
        for o in _c_opts(node):
            if o["label"] in ("Continue", "End Conversation", "New Topic", "Youth Movement", "Game Plan"):
                continue
            gt = gate(C_GATE, o["offer_gate_group"], sv)
            if any(t["label"] == o["label"].upper() for t in topics):
                t = next(t for t in topics if t["label"] == o["label"].upper())
                if gt["open"] is True or (gt["open"] is None and t["open"] is False):
                    t["open"], t["free"] = gt["open"], gt["free"]
                continue
            topics.append({"label": o["label"].upper(), "open": gt["open"], "free": gt["free"]})

    def rows(node, effect_of=None, keep=""):
        out = []
        for o in _c_opts(node):
            if o["label"] in ("New Topic", "Continue", "End Conversation"):
                continue
            gt = gate(C_GATE, o["offer_gate_group"], sv)
            if any(r["label"] == o["label"].upper() for r in out):
                continue
            if gt["open"] is False:
                if o["label"].upper() == keep:            # his current style: not offered, shown as CURRENT
                    out.append({"label": keep, "open": False, "odds": (None, None), "free": [], "effect": ""})
                continue
            od = odds(C_REPLY, o["reply_group"], sv)
            out.append({"label": o["label"].upper(), "open": gt["open"], "odds": _pct(od), "free": od["free"],
                        "effect": effect_of(o) if effect_of else effects_text(o)})
        return out

    focus = rows(8, lambda o: FOCUS.get(o["label"], ("", ""))[0])
    style = rows(43, lambda o: "SCHEME → " + o["label"].upper(), keep=ci["style"])
    fwd, dee = rows(44), rows(45)
    playoff = rows(80)
    goals = []
    for node in (1, 2, 3, 4):
        for r in rows(node):
            if r["label"] not in {g["label"] for g in goals} and r["label"] not in ("WEAKNESSES", "ROSTER",
                                                                                   "OVER PROMISE", "5V5 OFFENSE",
                                                                                   "5V5 DEFENSE"):
                goals.append(r)
    return {"topics": topics, "focus": focus, "style": style, "fwd": fwd, "def": dee, "playoff": playoff,
            "goals": goals, "current": ci["style"], "currentSure": ci.get("styleSure", True),
            "current13": ci.get("style13", "")}
