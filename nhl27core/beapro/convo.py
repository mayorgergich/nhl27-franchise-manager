"""Be a Pro conversations. Almost every talk is "pick a tone, get a fixed reward". Some answers need a trait node: the
Confident, Leader and Influential tones their first node, a few answers Importance 1-4.

Units: the likeability meters in points of the 0-100 scale, line scores on 0-10,000, everything else as the game counts
it. A size with a range is picked by the game inside that range."""
from __future__ import annotations

import functools

from .data import load

SPEAKER_NAME = {"Coach": "COACH", "GM": "GM", "Agent": "AGENT", "Media": "MEDIA", "Teammate": "TEAMMATE",
                "OneOffs": "ONE-OFFS"}
TONE_ORDER = ["HUMBLE", "SWAGGER", "LEADER", "INFLUENTIAL", "CONFIDENT"]
TONE_FEEDS = {"HUMBLE": "TEAMMATE · MANAGEMENT", "SWAGGER": "BRAND · FOLLOWERS", "LEADER": "LEGACY · TEAM BOOSTS",
              "INFLUENTIAL": "LINE SCORE · HEALTH", "CONFIDENT": "ENERGY · MONEY · TP"}
TONE_LOCK = {"CONFIDENT": [23701], "LEADER": [23401], "INFLUENTIAL": [23601]}
NODE_NAME = {23401: "LEADER L1", 23601: "INFLUENTIAL L1", 23605: "IMPORTANCE L1", 23606: "IMPORTANCE L2",
             23607: "IMPORTANCE L3", 23608: "IMPORTANCE L4", 23701: "CONFIDENCE L1"}


@functools.lru_cache(maxsize=None)
def _data():
    return load("convo")


TREE = {34: "LEADER", 36: "INFLUENTIAL", 37: "CONFIDENCE"}


def _compact(v) -> str:
    """+1,200 -> +1.2K (tone guide: line scores and followers are on big scales)."""
    if abs(v) >= 1000:
        s = f"{v / 1000:+.1f}".rstrip("0").rstrip(".")
        return s + "K"
    if isinstance(v, float) and not v.is_integer():
        return f"{v:+.2f}".rstrip("0").rstrip(".")
    return f"{int(v):+d}"


def _span(lo, hi) -> str:
    if hi is None or abs(hi) >= 15000 or lo == hi:
        return _compact(lo)
    return f"{_compact(lo)}…{_compact(hi)}"


def fmt_effect(e: dict) -> str:
    lo, hi = e["lo"], e["hi"]
    if e["name"] == "TRAIT":
        return f"UNLOCKS {TREE.get(int(lo), 'TREE ' + str(lo))} TREE"

    def n(v):
        if isinstance(v, float) and not v.is_integer():
            return f"{v:+.2f}".rstrip("0").rstrip(".")
        v = int(v)
        return f"{v:+,}"
    sentinel = abs(hi) >= 15000 and abs(lo) < 15000 and e["name"] not in ("FOLLOWERS", "ENTITLEMENT", "CASH 3 MO",
                                                                           "CASH 6 MO", "CASH 12 MO")
    if lo == hi or sentinel:
        return f"{e['name']} {n(lo)}"
    return f"{e['name']} {n(lo)}…{n(hi)}"


def tones(owned: set[int]) -> list[dict]:
    by = {t["tone"]: t for t in _data()["tones"]}
    out = []
    for t in TONE_ORDER:
        d = by.get(t, {"answers": 0, "effects": []})
        lock = TONE_LOCK.get(t, [])
        open_ = all(n in owned for n in lock)
        effs = []
        for e in d["effects"]:
            parts = []
            if e["pos"]:
                parts.append(_span(e["posLo"], e["posHi"]))
            if e["neg"]:
                parts.append(_compact(e["negLo"]))
            effs.append({"name": e["name"], "pos": e["pos"], "neg": e["neg"], "text": " / ".join(parts)})
        out.append({"tone": t, "feeds": TONE_FEEDS[t], "answers": d["answers"], "lock": [NODE_NAME[n] for n in lock],
                    "lockNodes": lock, "open": open_, "effects": effs})
    return out


SPEAKER_ORDER = ["Coach", "GM", "Agent", "Media", "Teammate", "OneOffs"]


def speakers() -> list[dict]:
    out = [{"speaker": s["speaker"], "name": SPEAKER_NAME.get(s["speaker"], s["speaker"].upper()),
            "talks": len(s["talks"])} for s in _data()["speakers"]]
    return sorted(out, key=lambda s: SPEAKER_ORDER.index(s["speaker"]) if s["speaker"] in SPEAKER_ORDER else 99)


def _speaker(sp: str) -> dict:
    return next(s for s in _data()["speakers"] if s["speaker"] == sp)


def talks(sp: str, owned: set[int]) -> list[dict]:
    out = []
    for t in _speaker(sp)["talks"]:
        tn = sorted({a["tone"] for a in t["answers"] if a["tone"]}, key=TONE_ORDER.index)
        locked = sum(1 for a in t["answers"] if any(n not in owned for n in a["lock"]))
        out.append({"block": t["block"], "line": t["line"] or "(NO TEXT)", "answers": len(t["answers"]),
                    "tones": tn, "locked": locked})
    return out


def talk(sp: str, block: int, owned: set[int]) -> dict:
    t = next(x for x in _speaker(sp)["talks"] if x["block"] == block)
    ans = []
    for a in t["answers"]:
        miss = [n for n in a["lock"] if n not in owned]
        ans.append({"label": a["label"], "tone": a["tone"], "text": a["text"],
                    "locked": bool(miss), "lockName": " · ".join(NODE_NAME.get(n, str(n)) for n in miss),
                    "when": a["when"], "effects": [fmt_effect(e) for e in a["effects"]]})
    return {"block": t["block"], "line": t["line"], "days": t["days"], "answers": ans}


def lock_counts() -> dict:
    """{node id: answers that need it} over every talk."""
    c = {}
    for s in _data()["speakers"]:
        for t in s["talks"]:
            for a in t["answers"]:
                for n in a["lock"]:
                    c[n] = c.get(n, 0) + 1
    return c
