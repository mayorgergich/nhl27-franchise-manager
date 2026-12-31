"""The week's energy and Health, and the prices of X-Factors.

Energy: starts at 6, at most 12; every Monday +6 (+5 with low Health), added and capped. Health: starts at 85, 1 to 100;
the Health activity gives +15 for one energy, 25 Health buy one energy, about +2 comes back a day. Training: +25 progress a
use, a point at 95 + 2 x level. Likeability: +6.5 a step, 1 to 3 energy a step. X-Factors: buying or upgrading costs the
full price of the new tier. The numbers are the game's own tables; what one training use costs was seen in a played
career (3 energy). The wear of games on Health is not known and not counted."""
from __future__ import annotations

from .data import load

ACTIVITIES = ["skill", "xfactor", "health", "brand", "management", "teammate"]
LABEL = {"skill": "SKILL TRAINING", "xfactor": "X-FACTOR TRAINING", "health": "HEALTH", "brand": "BRAND",
         "management": "MANAGEMENT", "teammate": "TEAMMATE"}
TIERS = ["SPECIALIST", "ALL-STAR", "ELITE"]


def rw() -> dict:
    return load("energy")


def _interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            t = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]


def threshold(level: int) -> int:
    t = rw()["training"]
    return t["perLevel"] * level + t["base"]


def training(uses: int, level: int = 1, progress: int = 0) -> dict:
    """Training after `uses`: points earned, level, progress, the use numbers that paid a point."""
    t = rw()["training"]
    a, b, got, at = progress, level, 0, []
    for u in range(1, uses + 1):
        a += t["use"]
        if a >= threshold(b):
            a -= threshold(b)
            b += 1
            got += t["reward"] + t["rewardPerLevel"] * b
            at.append(u)
    return {"points": got, "level": b, "progress": a, "threshold": threshold(b), "paidAt": at,
            "usesToNext": -(-(threshold(b) - a) // t["use"])}


def weekly_gain(health: float) -> int:
    e = rw()["energy"]
    return int(round(_interp(e["gainX"], e["gainY"], health)))


def health_penalty(health: float) -> float:
    """What low Health takes off (the game's text says: off ratings)."""
    p = rw()["penalty"]
    return round(_interp(p["x"], p["y"], health), 1)


def health_tier(health: float) -> int:
    t = rw()["tiers"]
    for i, (lo, hi) in enumerate(zip(t["lo"], t["hi"])):
        if lo <= health <= hi:
            return i
    return 6 if health > 100 else 0


def meter_step_cost(meter: float) -> int:
    """Energy per step at a likeability value (-100 to +100)."""
    m = rw()["meter"]
    for i, cost in enumerate(m["cost"]):
        if meter <= m["edges"][i + 1] / 100:
            return cost
    return m["cost"][-1]


def plan_week(alloc: dict, weeks: int = 1, energy: int | None = None, health: float | None = None,
              meters: dict | None = None, trades: int = 0, cost_per_use: int = 1) -> dict:
    """Simulate `weeks` weeks of the same plan {activity: uses}. Per week: the weekly energy, `trades` Health for energy,
    then the uses in the order skill, X-Factor, Health, meters, and seven days of recovery."""
    r = rw()
    e_cap = r["energy"]["max"]
    en = r["energy"]["start"] if energy is None else energy
    hp = float(r["energy"]["startHealth"] if health is None else health)
    m = {"brand": 0.0, "management": 0.0, "teammate": 0.0}
    m.update(meters or {})
    sk = {"level": 1, "progress": 0}
    xf = {"level": 1, "progress": 0}
    tp = xfp = 0
    log = []
    short = 0
    trade_hp, trade_en = r["energy"]["trade"]
    en = min(e_cap, en)
    for w in range(weeks):
        if w > 0:                                   # the weekly energy adds (capped), it does not reset
            en = min(e_cap, en + weekly_gain(hp))
        start_en = en
        for _ in range(trades):
            if hp - trade_hp >= 1 and en < e_cap:
                hp -= trade_hp
                en = min(e_cap, en + trade_en)
        spent = 0
        for act in ("skill", "xfactor"):
            n = alloc.get(act, 0)
            can = min(n, en // max(1, cost_per_use))
            short += n - can
            en -= can * cost_per_use
            spent += can * cost_per_use
            st = sk if act == "skill" else xf
            res = training(can, st["level"], st["progress"])
            st["level"], st["progress"] = res["level"], res["progress"]
            if act == "skill":
                tp += res["points"]
            else:
                xfp += res["points"]
        n = alloc.get("health", 0)
        can = min(n, en)
        short += n - can
        en -= can
        spent += can
        hp = min(100.0, hp + can * r["energy"]["healthGain"])
        for mt in ("brand", "management", "teammate"):
            for _ in range(alloc.get(mt, 0)):
                c = meter_step_cost(m[mt])
                if en < c:
                    short += 1
                    continue
                en -= c
                spent += c
                m[mt] = min(100.0, m[mt] + r["meter"]["step"] / 100)
        hp = min(100.0, hp + 7 * r["daily"])
        log.append({"week": w + 1, "energyStart": start_en, "spent": spent, "energyLeft": en, "health": round(hp, 1),
                    "tp": tp, "xfp": xfp})
    return {"weeks": weeks, "tp": tp, "xfp": xfp, "energyLeft": en, "health": round(hp, 1),
            "healthTier": health_tier(hp), "penalty": health_penalty(hp), "meters": {k: round(v, 1) for k, v in m.items()},
            "skill": dict(sk, threshold=threshold(sk["level"])), "xfactor": dict(xf, threshold=threshold(xf["level"])),
            "short": short, "log": log}


def xfactor_ladder() -> list[dict]:
    """Price per tier, the running total, and the training uses that earn it."""
    out, tot = [], 0
    for i, (name, c) in enumerate(zip(TIERS, load("xfactors")["cost"])):
        tot += c
        uses = 0
        while training(uses)["points"] < tot:
            uses += 1
        out.append({"tier": i + 1, "name": name, "price": c, "total": tot, "uses": uses})
    return out


def xfactor_names(goalie: bool = False) -> list[str]:
    d = load("xfactors")
    return [d["names"][str(i)] for i in d["goalieIds" if goalie else "skaterIds"] if d["names"].get(str(i))]
