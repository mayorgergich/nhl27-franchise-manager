"""Names and tips for the settings of the TUNING page.

The game names its settings for its makers ("Max Ang Close PC"). Two helps:
- BASICS: a short list of settings people look for, with our own names and tips (data/tuning_basics.tsv, easy to edit).
- spell(): the game's own label of any other setting with the abbreviations written out.
The game's name of a setting never changes: presets and the search use it."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

FILE = Path(__file__).resolve().parent / "data" / "tuning_basics.tsv"


class Basic(NamedTuple):
    group: str
    title: str
    tip: str


def read(text) -> dict[str, Basic]:
    """{name of the game: Basic}, in the order of the file."""
    out, group = {}, ""
    for number, row in enumerate(text.splitlines(), 1):
        if not row.strip() or row.startswith("#"):
            continue
        if row.startswith("="):
            group = row[1:].strip()
            continue
        parts = [x.strip() for x in row.split("\t")]
        if len(parts) != 3 or not all(parts) or not group or parts[0] in out:
            raise ValueError(f"tuning_basics.tsv, line {number}")
        out[parts[0]] = Basic(group, parts[1], parts[2])
    return out


@lru_cache(maxsize=1)
def basics() -> dict[str, Basic]:
    return read(FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------- the game's labels in plain words
PHRASES = [(re.compile(a), b) for a, b in (
    (r"\bBe AGM\b", "franchise"), (r"\bBe A Pro\b", "Be a Pro"), (r"\b(?:Coeff?|Coefficient) (?:of )?Rest(?:itution)?\b", "bounce"),
    (r"\bBetweenthe\b", "between the"), (r"\b[Pp]ro ?[Aa]m\b", "Pro-Am"), (r"\bWrist Slap\b", "wrist slap"), (r"\bPCAI\b", "computer puck carrier"),
    (r"\s*-?\s*\b(?:NHL\d\d )?[Pp]aranoia(?:[ _]?(?:NHL)?\d+)?\b(?: P\d)?\s*$", ""), (r"\bB Hv BH\b", "backhand against backhand"),
    (r"\bB Hv FH\b", "backhand against forehand"), (r"\bF Hv BH\b", "forehand against backhand"), (r"\bF Hv FH\b", "forehand against forehand"))]
WORDS = {                                                       # small letters: any spelling; capitals: only as written
    "accel": "acceleration", "acc": "acceleration", "amt": "amount", "ang": "angle", "attrib": "rating", "attribs": "ratings", "avg": "average",
    "bkwd": "backward", "chg": "change", "coef": "coefficient", "coeff": "coefficient", "cpu": "computer", "dec": "decrease", "def": "defensive",
    "deg": "degrees", "dest": "destination", "dist": "distance", "dman": "defenseman", "fric": "friction", "fwd": "forward", "fwds": "forwards",
    "horiz": "horizontal", "inc": "increase", "lat": "lateral", "max": "maximum", "min": "minimum", "mph": "mph", "mult": "multiplier",
    "num": "number of", "opp": "opponent", "oppo": "opponent", "pct": "percent", "pos": "position", "pred": "predicted", "prev": "previous",
    "prob": "probability", "rel": "relative", "secs": "seconds", "strat": "strategy", "tol": "tolerance", "vel": "velocity", "vert": "vertical",
    "BAP": "Be a Pro", "BH": "backhand", "CF": "coach feedback", "DZ": "defensive zone", "FH": "forehand", "FO": "faceoff", "LPD": "loose puck deke",
    "NRG": "energy", "NZ": "neutral zone", "OVR": "overall", "OZ": "offensive zone", "PC": "puck carrier", "PK": "penalty kill", "PP": "power play",
    "SSD": "strong-side D", "VC": "vision control", "WSD": "weak-side D"}
KEEP = {"AI", "Be", "Pro", "Pro-Am", "D", "C", "X", "Y", "Z"}
TOKEN = re.compile(r"[A-Za-z][A-Za-z']*(?:-[A-Za-z]+)*|[^A-Za-z]+")


def _word(w):
    if w in KEEP or (w.isupper() and len(w) > 1 and w not in WORDS and w.lower() not in WORDS):
        return w                                                # an abbreviation nobody can be sure of stays as it is
    return WORDS.get(w) or WORDS.get(w.lower()) or w.lower()


def spell(label) -> str:
    """"Max Poke Dist PK" -> "Maximum poke distance penalty kill"."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|_", " ", re.sub(r"\bg_?(?=[A-Z0-9])", "", str(label)))
    text = re.sub(r"(?<=[a-z]{3})(?=\d)", " ", text)
    for rx, new in PHRASES:
        text = rx.sub(new, text)
    fixed = {"Be a Pro": "\0"}                                   # stays as it is
    for a, b in fixed.items():
        text = text.replace(a, b)
    text = "".join(x if not x[0].isalpha() else _word(x) for x in TOKEN.findall(text))
    for a, b in fixed.items():
        text = text.replace(b, a)
    text = re.sub(r"\s+", " ", text).strip(" -")
    return text[:1].upper() + text[1:] if text else str(label)


def title(name, label="") -> str:
    """What a setting is called on the page."""
    b = basics().get(name)
    return b.title if b else spell(name.partition(":")[0] if not label or re.fullmatch(r"g[A-Z]\w+", label) else label)        # a name as label is often another setting's


def label(name, given) -> str:
    """The name for a value of a preset: ours for BASICS, else the one in the file."""
    b = basics().get(name)
    return b.title if b else given


def effect(name) -> str:
    """The short line under the name: what higher, lower, ON or a number does; without that, the first sentence of the tip."""
    said = re.split(r"(?<=\.)\s+(?=[A-Z0-9])", basics()[name].tip)
    return " ".join([x for x in said if " = " in x or x.startswith("Closer to")] or said[:1]).rstrip(".")


def tip(name) -> str:
    b = basics().get(name)
    return f"{b.tip}\n\nName in the game: {name}" if b else f"Name in the game: {name}"


# ---------------------------------------------------------------------- the areas
@lru_cache(maxsize=1)
def _groups() -> dict[str, str]:
    out, group = {}, ""
    for row in (FILE.parent / "tuning_groups.tsv").read_text(encoding="utf-8").splitlines():
        if row.startswith("="):
            group = row[1:].strip()
        elif row and not row.startswith("#"):
            out[row] = group
    return out


def group(name, given) -> str:
    """The group the game says, else the one in data/tuning_groups.tsv."""
    return given or _groups().get(name, "")


# coach feedback, menus, replays, online ...: little or nothing to do with how a match plays; the page shows them only when asked
SIDE = re.compile(r"CoachingFeedback|FE$|FE/|Online|HUT|PSTInit|Presentation|AR$|Replay|System|Audio|UI$|Debug|Touch|NIS|Cameras|AI_ControlHints|"
                  r"AI/(Coaching|ProfileTracker|StatOverlays|Replays|Debug|Telemetry|TrainingCamp|Mascot|PIP|Camera|Retina|AssistantCoach|"
                  r"PostWhistle|Audio|Online|ControlHints|Mode/Training)|Physics/Debug", re.I)
BY_NAME = re.compile(r"gCF_|gCF(?=[A-Z])|sys_|.*(Debug|Telemetry)", re.I)


def side(name, group) -> bool:
    """True = not about how a match plays."""
    return bool(SIDE.match(group) or BY_NAME.match(name)) and name not in basics()


SAME = {"Aoo s": "AooS", "Otffeedback": "OTF feedback", "Animation: align solver": "Animation: alignment solver", "Beapro": "Be a Pro", "PUCK": "Puck", "Pucks": "Puck", "Check": "Checking", "Checking data": "Checking", "Penalty": "Penalties",
        "Referee": "Referees", "Pickup": "Pickups", "Poke": "Poke check", "User contro": "User control", "Player": "Skater", "Predict": "Puck",
        "AI skating vision control": "Vision control", "Team strategy": "Strategy", "Arcade mode": "Arcade", "SKILLLEVEL": "Skill level", "Fator": "Gameplay",
        "Physics: aoo s": "Physics: AooS", "Physics: aoos": "Physics: AooS", "Physics: hitting": "Physics: hit", "Physics: revese hit": "Physics: reverse hit",
        "Animation: off play": "Animation: offplay", "Animation: alignement solver": "Animation: alignment solver"}         # two spellings of one area


def _small(x):
    return x if x[1:2].isupper() else x[:1].lower() + x[1:]


def area(group) -> str:
    """AI/Goalie/HugPost -> Goalie; Physics/Puck/Hops -> Physics: puck; no group -> Other"""
    a = _area(group)
    return SAME.get(a, a)


def _area(group):
    g = [x.strip() for x in group.split("/") if x.strip()]
    if not g:
        return "Other"
    if g[0] == "AI":
        return spell(g[1]) if len(g) > 1 else "AI"
    if g[0].startswith("EASHL_TUNING_"):
        return "EASHL class: " + spell(g[0][13:]).lower()
    first = {"CoachingFeedback": "Coach feedback", "FE": "Menus", "NIS": "Cutscenes"}.get(g[0]) or spell(g[0])
    return first if len(g) < 2 or g[0] not in ("Physics", "Animation", "CoachingFeedback") else f"{first}: {_small(spell(g[1]))}"


def where(group) -> str:
    """The whole path in words, for the tip."""
    return " › ".join(spell(x) for x in group.split("/") if x.strip() and x.strip() != "AI") or "Other"
