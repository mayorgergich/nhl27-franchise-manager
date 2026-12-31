"""Prospect ratings model: estimates a new prospect's ratings, overall and potential.

    ProspectModel(params_path=None).rate(info) -> {"ratings": {yvSd/yuHm stored code: int}, "overall", "tier", "conf",
        "source", "franchise_tier", "franchise_accuracy", "franchise_curve", "franchise_ceiling", "type", "type_name",
        "kind", "overall_p10", "overall_p90"}
    ProspectModel.name == "prospect model"
    cw_info(record) -> the flat cw dict the model reads, built from a raw player record.

Params: nhl27core/data/prospect_model.json (integer micro-units).
Pure stdlib, integer arithmetic.

Accuracy: against the game's own prospects the overall is off by about 2.6 on average (4.3 for the naive baseline).
Limits: EA hand-rates prospects, so the spread is about 3.5 around the estimate; show the p10-p90 band
(overall_p10 / overall_p90) next to the number. The goalie tier is no better than the band default. Only about 60 % of
real draft picks exist in the game, so lower-profile picks that are missing from the training data may come out
slightly high.

Input: info = {"age", "round", "pick", "pos", "cw"}; the model reads info["cw"] (a FLAT dict, see cw_info):
  position      "C" | "LW" | "RW" | "D" | "G" (case-insensitive); "W" = wing, side taken from hand; "F" = C.
                Anything else (e.g. "LW, C", "LD", "Left Wing") raises ValueError("position must be ...");
                cw_info reduces a listed position string ("LW, C" -> "LW", "LD"/"RD" -> "D").
  birthDate     "YYYY-MM-DD" (required; if missing it is synthesised from info["age"]).
  hand          first letter decides: "L"/"Left" -> L, "R"/"Right" -> R, anything else -> L (also read from cw["shoots"]).
  draft         {"year", "round", "overallPick"}; no overallPick (or < 1) = undrafted.
  leagueStatus  "NHL", "AHL", "OHL", ... (case-insensitive; unknown -> OTHER).
  height        heightIn or height: > 100 = centimetres, else inches.
  weight        weightLb or weight (< 130 = kilograms, else pounds), or weightKg (always kg).
info age/round/pick/pos are fallbacks only (used when cw lacks birthDate / draft / position).
cw_info flattens a raw player record, which is nested, into the flat shape.
"""
import json
from pathlib import Path
from . import gamedata


# ------------------------------------------------------------------------------------------ small integer helpers


def _rnd(micro):
    """round half up (toward +inf on .5) of a micro-unit integer to whole units"""
    return (micro + 500000) // 1000000


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _parse_date(s):
    y, m, d = s.split("-")
    return int(y), int(m), int(d)


def age_months(birth, ref):
    """whole months between two (y, m, d) dates (day-of-month borrow)"""
    return (ref[0] - birth[0]) * 12 + (ref[1] - birth[1]) - (1 if ref[2] < birth[2] else 0)


def lnpick_milli(pick, params):
    t = params["lnpick_milli"]
    return t[_clamp(pick, 1, len(t) - 1)]


# ------------------------------------------------------------------------------------------ input normalisation


def normalize(prospect, params):
    """-> dict of cleaned integer features. Raises ValueError on unusable input."""
    pos = str(prospect.get("position", "")).upper().strip()
    hand = str(prospect.get("hand") or "L").upper()[:1]
    if hand not in ("L", "R"):
        hand = "L"
    if pos == "W":
        pos = "LW" if hand == "L" else "RW"
    if pos == "F":
        pos = "C"
    if pos not in ("C", "LW", "RW", "D", "G"):
        raise ValueError("position must be C, LW, RW, D or G")
    try:
        birth = _parse_date(prospect["birthDate"])
    except Exception:
        raise ValueError("birthDate must be YYYY-MM-DD")
    ref = _parse_date(params["ref_date"])
    am = age_months(birth, ref)
    dflt = params["defaults"][pos]
    h = prospect.get("heightIn")
    w = prospect.get("weightLb")
    h = dflt["heightIn"] if h is None else int(h)
    w = dflt["weightLb"] if w is None else int(w)
    draft = prospect.get("draft")
    pick = None
    if draft and draft.get("overallPick"):
        pick = int(draft["overallPick"])
        if pick < 1:
            pick = None
    league = str(prospect.get("leagueStatus") or "").strip().upper()
    cat = params["league_map"].get(league, params["league_map"].get("_default", "OTHER"))
    return {"pos": pos, "hand": hand, "age_m": am, "height": h, "weight": w, "pick": pick, "cat": cat,
            "undrafted": 1 if pick is None else 0}


def _pick_eff(f, params):
    return f["pick"] if f["pick"] is not None else params["undrafted_pick"]


# ------------------------------------------------------------------------------------------ overall / potential


def _linear(spec, f, params):
    """micro-point prediction of a linear spec: const + lp*ln(pick)_milli + age*months + dummies"""
    lp = lnpick_milli(_pick_eff(f, params), params)
    am = min(f["age_m"], spec["age_cap_m"])
    v = spec["const"] + spec["lp"] * lp + spec["age"] * am
    d = spec["dummies"]
    for key in spec["dummy_order"]:
        k, _, name = key.partition(":")
        on = (k == "cat" and f["cat"] == name) or (k == "pos" and f["posgrp"] == name) or (k == "undrafted" and f["undrafted"] == 1)
        if on:
            v += d[key]
    return v


def _posgrp(pos):
    return "D" if pos == "D" else "W" if pos in ("LW", "RW") else "C"


def target_overall(f, params, kind):
    spec = params[kind]["overall"]
    ov = _clamp(_rnd(_linear(spec, f, params)), spec["min"], spec["max"])
    lo, hi = spec["spread"].get(f["cat"], spec["spread"]["_default"])
    return ov, _clamp(ov + lo, 0, 99), _clamp(ov + hi, 0, 99)


def predict_type(f, params):
    """skater type (playerstyle) by integer softmax scores; goalies are always Hybrid (1)"""
    if f["pos"] == "G":
        return params["goalie"]["type"]
    grp = "D" if f["pos"] == "D" else "F"
    spec = params["skater"]["type"][grp]
    lp = lnpick_milli(_pick_eff(f, params), params)
    best, bt = None, None
    for t in spec["types"]:                    # ascending ids: strict > keeps the lowest id on ties
        c = spec["coef"][str(t)]
        s = c["const"] + c["height"] * f["height"] + c["weight"] * f["weight"] + c["lp"] * lp
        if grp == "F":
            s += c["isC"] * (1 if f["pos"] == "C" else 0) + c["isLW"] * (1 if f["pos"] == "LW" else 0)
        if best is None or s > best:
            best, bt = s, t
    return bt


def predict_potential(f, params, kind, overall):
    spec = params[kind]["tier"]
    lp = lnpick_milli(_pick_eff(f, params), params)
    am = min(f["age_m"], spec["age_cap_m"])
    v = spec["const"] + spec["lp"] * lp + spec["age"] * (am - spec["age_ref_m"]) + spec["undrafted"] * f["undrafted"]
    if kind == "skater":
        v += spec["D"] * (1 if f["pos"] == "D" else 0)
    tier = _clamp(_rnd(v), spec["min"], spec["max"])
    letter = params[kind]["letter_by_tier"][str(tier)]
    curve = params[kind]["curve"]
    # franchise-save equivalents
    ftier, facc = tier - 1, letter - 1
    lo_hi = params["bands"][str(min(ftier, 9))]
    pct = params["acc_pct"][min(facc, 5)]
    if 1 <= pct <= 99:
        band = _clamp(lo_hi[0] + (lo_hi[1] - lo_hi[0] + 1) * pct // 100, lo_hi[0], lo_hi[1])
    else:
        band = lo_hi[0] if pct < 1 else lo_hi[1]
    ceiling = max(band, overall)                 # new prospect: projected overall = current overall
    return {"growthtier": tier, "growthletter": letter, "growthspeed": curve,
            "growthage": params["fixed"]["growthage"], "growthmod": params["fixed"]["growthmod"],
            "c_potential": params["fixed"]["c_potential"],
            "franchise": {"tier_1D5": ftier, "accuracy_1D2": facc, "curve_1D4": curve - 1,
                          "peak_age_1D1": 0, "ceiling_modifier_1D3": 0, "ceiling_1CF": ceiling}}


# ------------------------------------------------------------------------------------------ the game's overall formula


def _raw(weights, div, r):
    s = 0
    for name, pct in weights:
        s += r[name] * pct
    return min(1000, max(0, (s - 3600) * 10 // div))


def game_overall(kind, ptype, r, params):
    """the game's skater / goalie overall on integer ratings keyed by XML name.
    returns (overall, {composite: stored value})"""
    F = params["formula"]["goalie"] if kind == "goalie" else params["formula"]["skater"][str(ptype)]
    raws = {}
    for comp, (weights, div) in F["composites"].items():
        raws[comp] = _raw(weights, div, r)
    ov = min(99, sum(raws[c] * F["overall"][c] for c in raws) // 1000)
    return ov, {c: min(99, v // 10) for c, v in raws.items()}


# ------------------------------------------------------------------------------------------ ratings from the type shape


def _base_ratings(kind, ptype, tmilli, f, params):
    """micro ratings of the shape at overall `tmilli` (milli-points) and the prospect's age"""
    sh = params[kind]["shape"][str(ptype)]
    am = min(f["age_m"], params[kind]["shape_age_cap_m"]) - params[kind]["shape_age_ref_m"]
    out = {}
    for name in params[kind]["rating_order"]:
        c = sh[name]
        out[name] = c["a"] + (c["b"] * (tmilli - 60000)) // 1000 + c["c"] * am
    return out


def _round_clamp(kind, base, params):
    lo, hi = params[kind]["rating_min"], params[kind]["rating_max"]
    return {n: _clamp(_rnd(v), lo[n], hi[n]) for n, v in base.items()}


def solve_ratings(kind, ptype, target, f, params):
    """integer ratings with the type's shape whose game overall == target.
    Search: shift the effective overall of the shape by d = 0, +0.1, -0.1, +0.2, -0.2 ... (up to +-8.0 points); the
    first d whose rounded, clamped ratings give overall == target wins (smallest |d|, positive first). Fallback if
    nothing in range hits: greedy +-1 steps on the ratings (order = rating_order) toward the target."""
    tm = target * 1000
    best = None
    for k in range(0, 161):
        for d in ((0,) if k == 0 else (100 * k, -100 * k)):
            r = _round_clamp(kind, _base_ratings(kind, ptype, tm + d, f, params), params)
            ov, _ = game_overall(kind, ptype, r, params)
            if ov == target:
                return r, ov, d
            if best is None or abs(ov - target) < best[0]:
                best = (abs(ov - target), r, ov, d)
    _, r, ov, d = best
    r = dict(r)
    lo, hi = params[kind]["rating_min"], params[kind]["rating_max"]
    for _ in range(400):
        if ov == target:
            break
        step = 1 if ov < target else -1
        moved = False
        for n in params[kind]["rating_order"]:
            v = r[n] + step
            if lo[n] <= v <= hi[n]:
                r[n] = v
                ov2, _ = game_overall(kind, ptype, r, params)
                if abs(ov2 - target) <= abs(ov - target):
                    ov, moved = ov2, True
                    break
                r[n] -= step
        if not moved:
            break
    return r, ov, d


# ------------------------------------------------------------------------------------------ optional stats hook (default OFF)


def stats_delta(f, stats, params):
    """APPROX hook: overall shift in points from points-per-game vs what a pick of this slot 'should' produce.
    NHLe(82) = points/gp * 82 * league factor. Returns an int in [-max, +max]. 0 when no stats or hook disabled."""
    h = params["stats_hook"]
    if not stats or not h["enabled"]:
        return 0
    gp = int(stats.get("gp", 0))
    if gp < h["min_gp"]:
        return 0
    fac = h["league_factor_milli"].get(str(stats.get("league", "")).upper(), h["league_factor_milli"]["_default"])
    nhle_milli = int(stats.get("points", 0)) * 82 * fac // gp              # NHLe points over 82 games, x1000
    pe = _pick_eff(f, params)
    exp = h["expected_nhle"][-1][1]
    for upto, val in h["expected_nhle"]:
        if pe <= upto:
            exp = val
            break
    diff = nhle_milli - exp * 1000
    d = (diff * h["gain_micro_per_nhle_milli"]) // 1000000
    return _clamp(d, -h["max_points"], h["max_points"])


# ------------------------------------------------------------------------------------------ the function


def predict(prospect, params, use_stats=False):
    """Full prediction. Returns a dict:
      kind 'skater'|'goalie', type (id) + type_name,
      target_overall (model value before the exact solve), overall (the game's formula on the returned ratings),
      overall_exact (overall == target), overall_p10/overall_p90 (80 % spread from training residuals),
      ratings {xml name: int} (all inputs of the game's overall), composites {name: int},
      growthtier / growthletter / growthspeed / growthage / growthmod / c_potential (roster DB codes),
      franchise {tier_1D5, accuracy_1D2, curve_1D4, peak_age_1D1, ceiling_modifier_1D3, ceiling_1CF},
      age_months, inputs {normalised features}.
    """
    f = normalize(prospect, params)
    f["posgrp"] = _posgrp(f["pos"])
    kind = "goalie" if f["pos"] == "G" else "skater"
    target, p10, p90 = target_overall(f, params, kind)
    adj = stats_delta(f, prospect.get("stats"), params) if use_stats else 0
    if adj:
        omin, omax = params[kind]["overall"]["min"], params[kind]["overall"]["max"]
        target = _clamp(target + adj, omin, omax)
        p10, p90 = _clamp(p10 + adj, 0, 99), _clamp(p90 + adj, 0, 99)
    ptype = predict_type(f, params)
    ratings, ov, shift = solve_ratings(kind, ptype, target, f, params)
    ov, comps = game_overall(kind, ptype, ratings, params)
    pot = predict_potential(f, params, kind, ov)
    tnames = params[kind]["type_names"]
    out = {"kind": kind, "type": ptype, "type_name": tnames[str(ptype)], "target_overall": target, "overall": ov,
           "overall_exact": ov == target, "overall_p10": p10, "overall_p90": p90, "stats_adjustment": adj,
           "ratings": ratings, "composites": comps, "age_months": f["age_m"], "inputs": f}
    out.update(pot)
    return out


# ------------------------------------------------------------------------------------------ the adapter

DEFAULT_PARAMS = gamedata.path("prospect_model.json")


def _num(v):
    try:
        return float(v)
    except Exception:
        return None


def cw_info(record):
    """Raw player record (personalInfo.birthDate, physicalAttributes.hand/height.metric/weight.metric,
    acquisition {method, year, round, overallPick}, position, leagueStatus) -> the flat cw dict ProspectModel reads.
    Draft is only set when acquisition.method is "Draft". Position keeps the first listed ("LW, C" -> "LW"; LD/RD -> D)."""
    r = record or {}
    pi = r.get("personalInfo") or {}
    pa = r.get("physicalAttributes") or {}
    acq = r.get("acquisition") or {}
    pos = str(r.get("position") or "").split(",")[0].strip().upper()
    pos = {"LD": "D", "RD": "D"}.get(pos, pos)
    cw = {"name": r.get("name"), "position": pos or None, "hand": pa.get("hand"), "leagueStatus": r.get("leagueStatus"),
          "birthDate": (pi.get("birthDate") or "")[:10] or None}
    cm = (pa.get("height") or {}).get("metric")
    if isinstance(cm, (int, float)) and cm:
        cw["height"] = cm
    kg = (pa.get("weight") or {}).get("metric")
    if isinstance(kg, (int, float)) and kg:
        cw["weightKg"] = kg
    if str(acq.get("method") or "").lower() == "draft" and acq.get("overallPick"):
        cw["draft"] = {"year": acq.get("year"), "round": acq.get("round"), "overallPick": acq.get("overallPick")}
    return {k: v for k, v in cw.items() if v is not None}


class ProspectModel:
    name = "prospect model"

    def __init__(self, params_path=None, params=None, use_stats=False):
        if params is None:
            params = json.loads(Path(params_path or DEFAULT_PARAMS).read_text(encoding="utf-8"))
        self.params = params
        self.use_stats = use_stats

    def _prospect(self, info):
        cw = dict(info.get("cw") or {})
        p = {"name": cw.get("name"), "position": cw.get("position") or info.get("pos"), "hand": cw.get("hand") or cw.get("shoots"),
             "leagueStatus": cw.get("leagueStatus"), "stats": cw.get("stats")}
        bd = cw.get("birthDate")
        if not bd and info.get("age") is not None:                  # synthesise: age years before the reference date
            y, m, d = self.params["ref_date"].split("-")
            bd = "%04d-%s-%s" % (int(y) - int(info["age"]), m, d)
        p["birthDate"] = bd
        h = _num(cw.get("heightIn", cw.get("height")))
        if h is not None:
            p["heightIn"] = int(round(h / 2.54)) if h > 100 else int(round(h))            # cm or inches
        w = _num(cw.get("weightLb", cw.get("weight")))
        if cw.get("weightKg") is not None:
            w = _num(cw["weightKg"]) * 2.20462
        elif w is not None and w < 130:
            w = w * 2.20462                                                                   # looks like kg
        if w is not None:
            p["weightLb"] = int(round(w))
        dr = cw.get("draft") or {}
        rd, pk = dr.get("round", info.get("round")), dr.get("overallPick", info.get("pick"))
        p["draft"] = {"year": dr.get("year"), "round": rd, "overallPick": pk} if pk else None
        return p

    def rate(self, info):
        o = predict(self._prospect(info), self.params, use_stats=self.use_stats)
        codes = self.params["codes"][o["kind"]]
        vals = dict(o["ratings"])
        vals.update(o["composites"])
        vals.update({"skill_overall": o["overall"], "c_overall": o["overall"], "playerstyle": o["type"],
                     "growthtier": o["growthtier"], "growthletter": o["growthletter"], "growthspeed": o["growthspeed"],
                     "growthage": o["growthage"], "growthmod": o["growthmod"], "c_potential": o["c_potential"]})
        f = o["franchise"]
        return {"ratings": {codes[n]: int(v) for n, v in vals.items() if n in codes}, "overall": o["overall"],
                "tier": o["growthtier"], "conf": o["growthletter"],
                "source": "prospect-model v%d: tier=growthtier (AMoQ, stored = franchise tier + 1), conf=growthletter (feBm, stored = accuracy + 1); overall exact under the game formula"
                          % self.params["version"],
                "type": o["type"], "type_name": o["type_name"], "kind": o["kind"], "overall_p10": o["overall_p10"], "overall_p90": o["overall_p90"],
                "franchise_tier": f["tier_1D5"], "franchise_accuracy": f["accuracy_1D2"], "franchise_curve": f["curve_1D4"],
                "franchise_ceiling": f["ceiling_1CF"]}
