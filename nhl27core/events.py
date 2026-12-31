"""Event windows: the league events the manager opens a card for when the save's date is near.

The dates are the game's own tasks in the save (HUMb, via nhl27core.schedule.milestones; VERIFIED calendar):
TRADE DEADLINE (task 20), NHL ENTRY DRAFT (23), FREE AGENCY OPENS (5). A card shows from LEAD days before the date
until AFTER days past it. Nothing here reads anything but the save."""
from __future__ import annotations

import datetime

from nhl27core import schedule as SC

# milestone name -> key, days before, days after, page
EVENTS = {"TRADE DEADLINE": ("deadline", 21, 0, "trades"),
          "NHL ENTRY DRAFT": ("draft", 14, 0, "draft"),
          "FREE AGENCY OPENS": ("freeagency", 14, 14, "freeagents")}
TITLES = {"deadline": "TRADE DEADLINE", "draft": "NHL ENTRY DRAFT", "freeagency": "FREE AGENCY"}


def events(fs, club: int) -> list[dict]:
    """Every event of the save's season with its window: [{key, title, date, start, end, page, status}] by date."""
    cal = SC.build(fs, club)
    out = []
    for m in cal["milestones"]:
        ev = EVENTS.get(m["name"])
        if ev is None:
            continue
        key, before, after, page = ev
        end = (m["end"] or m["date"]) + datetime.timedelta(days=after)
        out.append({"key": key, "title": TITLES[key], "date": m["date"], "start": m["date"] - datetime.timedelta(days=before),
                    "end": end, "page": page, "status": m["status"]})
    out.sort(key=lambda e: e["date"])
    return out


def active(fs, club: int, today: datetime.date | None = None) -> dict | None:
    """The event whose window holds the save's date (the nearest one if two overlap), with days to go (0 = today,
    negative = days since)."""
    today = today or SC.build(fs, club)["today"]
    hits = [e for e in events(fs, club) if e["start"] <= today <= e["end"]]
    if not hits:
        return None
    e = min(hits, key=lambda e: abs((e["date"] - today).days))
    return {**e, "days": (e["date"] - today).days}


def find(fs, club: int, key: str) -> dict | None:
    """One event by key (the season's), whatever the date (for the shot scripts and the calendar links)."""
    today = SC.build(fs, club)["today"]
    e = next((e for e in events(fs, club) if e["key"] == key), None)
    return {**e, "days": (e["date"] - today).days} if e else None
