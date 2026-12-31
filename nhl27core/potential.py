"""Potential label and confidence as the game words them: one table for the franchise side (tier byte +0x1d5 0-9,
accuracy byte +0x1d2 0-5) and the roster side (growthtier AMoQ = tier + 1, growthletter feBm = accuracy + 1).

- Names: the game's own strings TXT_GROWTH_TIER_{FWD,DEF,GOA}_0-9 (data/scouting_labels.json;
  the label code 0x0698AA90). Every tier has its name; SEEN marks the ones also read off the game's screens
  (the trade list's POT column, 27 players + 3; roster editor: goalie Starter,
  Franchise / Elite from hand edits). The rest are CODE (string order), not yet seen on a player.
- Confidence: UpsideDesc row [0, 1, 1, 1, 2, 2][accuracy] -> HIGH / MED / LOW (VERIFIED on screens for 0-5).
- What the game shows (VERIFIED on 9 players aged 26+): from age 26
  the label is the band (projection.CEILING_BANDS) of NEXT season's overall, not the byte; with +0x1d1 set (27+; the
  display code: age > 26 -> EXACT) the confidence reads EXACT. Age on the game date; the overall is the projected
  copy +0x1cc (Poulin: projected 75 -> "MED Bot 6F" while his stored ceiling says Top 9 F). roster_view() applies it
  to a roster player as a new franchise would show him (projected = the roster overall for 26-29; 30+ may drop a band
  at creation). Still open: band row 0 vs row 23 (differ at 73-77 and 96+: marked unsure). The roster's Edit Players
  screen shows the stored field (Newhook, 25); for 26+ there it is not checked, so the editor shows the stored field
  and the new-franchise label beside it."""
from __future__ import annotations

from . import scouting as SCT

GROUPS = {"F": "FWD", "D": "DEF", "G": "GOA"}
SEEN = {0: "FDG", 1: "FDG", 2: "FDG", 3: "FD", 4: "FD", 5: "D", 7: "F", 8: "F"}     # tier -> groups seen on screen
CONF_ROW = [0, 1, 1, 1, 2, 2]                    # accuracy 0-5 -> UpsideDesc row
CONF_WORDS = ["High", "Med", "Low"]
EXACT = "Exact"
LABEL_FROM_OVERALL_AGE = 26
EXACT_FROM_AGE = 27


def tier_name(tier: int, group: str = "F") -> str:
    """The game's label for tier 0-9 of position group F / D / G ('Unknown' outside 0-9)."""
    return SCT.tier_label(tier, group if group in GROUPS else "F")


def tier_seen(tier: int, group: str = "F") -> bool:
    return group in SEEN.get(tier, "")


def conf_name(acc: int) -> str:
    return CONF_WORDS[CONF_ROW[acc]] if 0 <= acc < len(CONF_ROW) else SCT.labels()["unknown"]


def conf_seen(acc: int) -> bool:
    return 0 <= acc < len(CONF_ROW)


def text(tier: int, acc: int, group: str = "F") -> str:
    """'MED TOP 6 F': confidence first, as the game's screens show it."""
    return f"{conf_name(acc)} {tier_name(tier, group)}".upper()


def shown(age: int | None, exact_flag: int | None = None) -> dict:
    """Which byte the game displays: {"tier": the tier byte shows, "acc": the accuracy byte shows}. Franchise players
    pass their +0x1d1 byte; roster players (no such byte) go by age, the display code's rule (age > 26 -> EXACT)."""
    tier = age is not None and age < LABEL_FROM_OVERALL_AGE
    if exact_flag is not None:
        acc = exact_flag == 0
    else:
        acc = age is None or age < EXACT_FROM_AGE
    return {"tier": tier, "acc": acc}


# roster side: stored growthtier 1-10 / growthletter 1-6
def roster_tier_name(stored: int, group: str = "F") -> str:
    return tier_name(stored - 1, group).upper() if 1 <= stored <= 10 else f"TIER {stored}"


def roster_conf_name(stored: int) -> str:
    return conf_name(stored - 1).upper() if 1 <= stored <= 6 else f"LEVEL {stored}"


# what a NEW FRANCHISE shows for a roster player: from 26 the label is the band of NEXT season's overall (Growth_Dat row 0 =
# projection.CEILING_BANDS, the same
# numbers for F / D / G); a 26-year-old does not grow at creation, so next season = the roster overall; from 27 the
# confidence reads EXACT; from 30 the peak age is rolled at creation and past-peak players decline: the label may drop.
BAND_FLOOR = [92, 87, 81, 78, 75, 69, 65, 61, 57, 0]
MAY_DROP_AGE = 30


def band_tier(ovr: int) -> int:
    return next(t for t, lo in enumerate(BAND_FLOOR) if ovr >= lo)


def roster_view(age: int | None, ovr: int, tier: int, acc: int, group: str = "F") -> dict:
    """{"tier", "text" ('EXACT TOP 6 F'), "byBand", "exact", "mayDrop", "unsure", "seen"} for tier / acc 0-based."""
    by_band = age is not None and age >= LABEL_FROM_OVERALL_AGE
    exact = age is not None and age >= EXACT_FROM_AGE
    t = band_tier(ovr) if by_band else tier
    word = EXACT if exact else conf_name(acc)
    return {"tier": t, "text": f"{word} {tier_name(t, group)}".upper(), "byBand": by_band, "exact": exact,
            "mayDrop": age is not None and age >= MAY_DROP_AGE,
            "unsure": by_band and (73 <= ovr <= 77 or ovr >= 96),
            "seen": tier_seen(t, group) and (exact or conf_seen(acc))}
