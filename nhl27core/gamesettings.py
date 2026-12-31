"""The franchise settings a save (or the running game) holds, for the header strip and the "unproven at this setting"
markers (data/settings_strip.json; a value is proven only where every rule reading it is).

Values: the settings chunk 0x5858B61E (fog.settings), except
the 42 settings the game reads from the TDB's league options table WRGI (tier IjBZ 0, option zXpZ, value XfbS - 0x80000000;
e.g. trade difficulty = option 146, CPU trades = option 86): there WRGI is what the game uses, and a chunk value that
differs is flagged (an offline settings edit must change both). Every studied save is Medium, so most rules are proven
only there: an item whose value is not in its "proven" list is flagged, on the strip and on the pages in its "pages";
other audited settings at an unproven value show as one "+N UNPROVEN" item."""
from __future__ import annotations

import json
from pathlib import Path

from . import gamedata, fog

DATA = gamedata.load("settings_strip.json")
ITEMS = DATA["items"]
TRADE_LEVELS = {0: "easy", 1: "medium", 2: "hard"}


WRGI = {int(k): v for k, v in DATA.get("wrgi", {}).items()}


def chunk_values(fs) -> dict:
    try:
        return fog.settings(fs)
    except Exception:                                   # noqa: BLE001 (a save without the chunk: no strip)
        return {}


def wrgi_values(fs) -> dict:
    """{setting id: value} from the league options table WRGI (tier 0 rows), for the settings the game reads there."""
    try:
        t = fs.db.table("WRGI")
    except (KeyError, ValueError, AttributeError):
        return {}
    by_opt = {}
    for i in range(t.cur_records):
        try:
            if t.get(i, "IjBZ") == 0:
                by_opt[t.get(i, "zXpZ")] = (t.get(i, "XfbS") - 0x80000000)
        except (KeyError, ValueError):
            return {}
    return {sid: by_opt[opt] for sid, opt in WRGI.items() if opt in by_opt}


def mismatches(fs) -> list[tuple[int, int, int]]:
    """[(setting id, settings chunk value, WRGI value)] where the two disagree."""
    c, w = chunk_values(fs), wrgi_values(fs)
    return [(k, c[k], w[k]) for k in sorted(w) if k in c and c[k] != w[k]]


def values(fs) -> dict:
    """What the game uses: WRGI where it holds the setting, else the settings chunk."""
    return {**chunk_values(fs), **wrgi_values(fs)}


def _value_text(it, v, short=True):
    if v is None:
        return "?"
    table = it["short_values"] if short else it["labels"]
    return table.get(str(v), str(v))


def strip(fs) -> list[dict]:
    """[{id, short, text, tip, value, unproven}] in strip order. Injury occurrence (80 / 150) folds into INJURIES."""
    v = values(fs)
    out = []
    by = {it["id"]: it for it in ITEMS}
    for it in ITEMS:
        if it["id"] in (80, 150):
            continue
        val = v.get(it["id"])
        text = f"{it['short']} {_value_text(it, val)}"
        unproven = val is not None and it["proven"] is not None and val not in it["proven"]
        tips = [f"{it['display'].upper()}: {_value_text(it, val, False).upper()}"]
        if it["id"] == 14 and val == 1:
            rates = [(by[k], v.get(k)) for k in (80, 150)]
            text += " " + "/".join(str(r) if r is not None else "?" for _, r in rates)
            for sub, r in rates:
                tips.append(f"{sub['display'].upper()} ({'YOU' if sub['id'] == 80 else 'CPU'}): {r}")
                if r is not None and sub["proven"] is not None and r not in sub["proven"]:
                    unproven = True
        part = it.get("partial")
        if unproven and part and val in part["proven"]:
            tips.append(f"{part['what']}: PROVEN AT " + " / ".join(_value_text(it, p, False).upper() for p in part["proven"]))
            tips.append(f"{part['rest']}: PROVEN AT " + proven_text(it))
        elif unproven:
            tips.append("UNPROVEN AT THIS SETTING · PROVEN AT " + proven_text(it))
        out.append({"id": it["id"], "short": it["short"], "text": text, "tip": "\n".join(tips), "value": val,
                    "unproven": unproven})
    lines = []
    for it in DATA.get("audited", []):
        val = v.get(it["id"])
        if val is not None and it["proven"] is not None and val not in it["proven"]:
            lines.append(f"{it['display'].upper()}: {it['labels'].get(str(val), str(val)).upper()} · PROVEN AT "
                         + " / ".join(it["labels"].get(str(p), str(p)).upper() for p in it["proven"]))
    if lines:
        out.append({"id": -1, "short": "OTHER", "text": f"+{len(lines)} UNPROVEN", "tip": "\n".join(lines), "value": None,
                    "unproven": True})
    mm = mismatches(fs)
    if mm:
        names = {it["id"]: it["display"] for it in ITEMS}
        names.update({it["id"]: it["display"] for it in DATA.get("audited", [])})
        out.append({"id": -2, "short": "WRGI", "text": "SETTINGS ≠ LEAGUE OPTIONS", "value": None, "unproven": True,
                    "tip": "\n".join(f"{names.get(k, k)}: SETTINGS {a} · LEAGUE OPTIONS {b} (THE GAME USES {b})".upper()
                                     for k, a, b in mm)})
    return out


def proven_text(it) -> str:
    return " / ".join(_value_text(it, p, False).upper() for p in it["proven"] or [])


def page_flags(fs) -> dict:
    """{page: [tip line]} for every page whose numbers rest on a setting the save holds at an unproven value."""
    v = values(fs)
    out: dict[str, list[str]] = {}
    for it in ITEMS:
        val = v.get(it["id"])
        if val is None or it["proven"] is None or val in it["proven"]:
            continue
        part = it.get("partial")
        if part and val in part["proven"]:
            line = (f"{it['display'].upper()} {_value_text(it, val, False).upper()} · {part['rest']} PROVEN AT "
                    f"{proven_text(it)} ({part['what']} PROVEN)")
        else:
            line = f"{it['display'].upper()} {_value_text(it, val, False).upper()} · PROVEN AT {proven_text(it)}"
        for pg in it["pages"]:
            out.setdefault(pg, []).append(line)
    return out


def trade_difficulty(fs) -> str:
    """easy / medium / hard (setting 220; medium when the save doesn't say)."""
    return TRADE_LEVELS.get(values(fs).get(220, 1), "medium")
