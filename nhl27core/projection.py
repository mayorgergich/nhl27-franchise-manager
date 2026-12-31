"""Projection editing: solve a player's growth target from a target overall, and the potential
label/confidence choices. Pure functions: nothing here reads or writes a save; the card, drafts, apply and verify
call them.

The growth target is never set by hand per edit. Rating edits carry it automatically
(keep-progress mode); or the player sets a target overall / "+N this season" and solve_target() spreads it over the
player's ratings. Background: the game moves the live ratings
toward the projected copy (Demidov 88 -> 92 by July 7 after his target was raised to 93).
"""
from __future__ import annotations

from . import ratings as R
from . import potential as PT


def _score(kind: str, ptype: int, attrs: dict) -> int:
    """The overall before the final // 1000 (sum of category raw tenths x overall weight): moves with every step
    a rating takes, even when the rounded overall does not."""
    if kind == "skater":
        p = R.PARAMS[ptype]
        raw = {c: R._raw(*p["composites"][c], attrs) for c in R.COMPOSITES}
        return sum(raw[c] * p["overall"][c] for c in R.COMPOSITES)
    raw = {c: R._raw(*R.GOALIE["composites"][c], attrs) for c in R.G_COMPOSITES}
    return sum(raw[c] * R.GOALIE["overall"][c] for c in R.G_COMPOSITES)


def overall(kind: str, ptype: int, attrs: dict) -> int:
    return R.compute(kind, ptype, attrs)["FLFh"]


def inputs(kind: str) -> list[str]:
    return list(R.INPUTS if kind == "skater" else R.G_INPUTS)


def solve_target(kind: str, ptype: int, start: dict, target: int, max_steps: int = 3000) -> dict:
    """Per-rating values whose overall is exactly `target`, starting from `start` (the player's current projected
    ratings). Raises (or lowers) the ratings that move the overall most for this player's type, spread with
    diminishing returns: each step goes to the rating with the largest gain / (1 + steps it already took), so the
    biggest levers lead without one rating being pushed to 99. Ratings stay within 0-99; ratings that do not count
    for his type are never touched.
    Returns {"ratings", "changes": {code: (old, new)}, "overall", "reached"}; reached False when the target is
    outside what the formula allows (then "overall" is the closest value it got to).
    Deterministic (the manager's verifier re-solves to check written bytes): ratings are tried in the fixed
    ratings.INPUTS / G_INPUTS order and ties go to the first; no randomness, no dict-order dependence on `start`."""
    cur = {k: start[k] for k in inputs(kind)}
    ovr = overall(kind, ptype, cur)
    target = int(target)
    sign = 1 if target > ovr else -1
    steps: dict = {}
    blocked: set = set()                      # ratings whose next step would jump past the target
    n = 0
    while ovr != target and n < max_steps:
        base = _score(kind, ptype, cur)
        best, best_v = None, 0.0
        for k in cur:
            if k in blocked or not (0 <= cur[k] + sign <= 99):
                continue
            cur[k] += sign
            gain = (_score(kind, ptype, cur) - base) * sign
            cur[k] -= sign
            if gain <= 0:
                continue
            v = gain / (1 + steps.get(k, 0))
            if v > best_v:
                best, best_v = k, v
        if best is None:
            break
        cur[best] += sign
        new = overall(kind, ptype, cur)
        if (new - target) * sign > 0:         # overshot (one step moved the overall by 2): undo, try another
            cur[best] -= sign
            blocked.add(best)
            continue
        if new != ovr:
            blocked.clear()
        ovr = new
        steps[best] = steps.get(best, 0) + 1
        n += 1
    changes = {k: (start[k], cur[k]) for k in cur if cur[k] != start[k]}
    return {"ratings": cur, "changes": dict(sorted(changes.items(), key=lambda kv: -abs(kv[1][1] - kv[1][0]))),
            "overall": ovr, "reached": ovr == target}


def plus_this_season(live_overall: int, n: int) -> int:
    """'+N this season' as a target overall: the live overall + N, within 0-99."""
    return max(0, min(99, live_overall + n))


def potential_options(group: str) -> dict:
    """Dropdown choices for the potential label (tier 0-9) and confidence (accuracy 0-5) of a position group F/D/G;
    every one carries the game's own label (nhl27core.potential); "verified" = also seen on the game's screens."""
    tiers = [{"value": t, "label": PT.tier_name(t, group), "verified": PT.tier_seen(t, group)} for t in range(10)]
    accs = [{"value": a, "label": PT.conf_name(a), "verified": PT.conf_seen(a)} for a in range(6)]
    return {"tier": tiers, "accuracy": accs}


LABEL_FROM_OVERALL_AGE = 26      # from this age the game's label follows the current overall, not the tier byte
EXACT_FLAG = 0x1D1               # non-zero (27+): the game shows "Exact" confidence whatever the accuracy byte


def label_visibility(age: int | None, exact_flag: int) -> dict:
    """Whether an edit of the potential label / confidence bytes shows in the game for this player (observed on 30
    players): age <= 25 -> label from the tier byte; 26+ -> label from his current overall (the byte
    still stored, not shown); +0x1d1 != 0 -> confidence "Exact" (the byte not shown)."""
    tier_shown = age is not None and age < LABEL_FROM_OVERALL_AGE
    acc_shown = exact_flag == 0
    notes = []
    if not tier_shown:
        notes.append("the game shows a label from his overall at 26+")
    if not acc_shown:
        notes.append("the game shows EXACT confidence for him")
    return {"tier": tier_shown, "acc": acc_shown, "note": "; ".join(notes)}


# ---- stored potential ceiling (+0x1cf), the game's rule (progression Growth_Dat row 0 and the
# accessor 0x038BE590):
#   ceiling = max(band(tier, confidence), projected overall)   for players aged <= 26
#   band = low + (high - low + 1) x pct // 100, clamped to the band; pct by confidence byte = [100, 80, 40, 30, 10, 0]
# Fits 3,107/3,119 unedited players <= 26 on 2027-07-07 and 3,293/3,295 at the 2026 season start (the variant with
# the live overall fits fewer: 3,071). At the season rollover the game recomputes it from the labels (edited
# players moved to their new labels' bands) and also lowers some young players' ceilings by 1-3
# (578 of ~3,100 in 2027) while keeping the label: then it can sit below the band until the next change.
CEILING_OFFSET = 0x1CF
CEILING_BANDS = [(92, 95), (87, 91), (81, 86), (78, 80), (75, 77), (69, 74), (65, 68), (61, 64), (57, 60), (36, 56)]
CEILING_PCT = [100, 80, 40, 30, 10, 0]
CEILING_MAX_AGE = 26             # from 27 the game sets the ceiling to the current overall


def ceiling_band(tier: int, acc: int) -> int:
    lo, hi = CEILING_BANDS[tier]
    return max(lo, min(hi, lo + (hi - lo + 1) * CEILING_PCT[acc] // 100))


def ceiling_for(tier: int, acc: int, projected_overall: int) -> int:
    """The ceiling the game would store for a player aged <= 26 with these labels and projected overall."""
    return max(ceiling_band(tier, acc), projected_overall)
