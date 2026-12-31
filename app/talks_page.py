"""Talks screen backend (conversations; advice only, never writes). Three tabs:
TACTICS  nhl27core.talks: the exact tactics-talk accept odds of every player of the user's club;
PLAYERS  nhl27core.convos: one player's topics today, on-ice / style / position talks with odds and objective odds,
         clause, injury and offseason talks;
COACH    nhl27core.convos: the head coach's topics, season goal, preseason focus, coaching style, ice time, playoffs.
Registered in QML as the singleton `Talks` (module Nhl27)."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import chemistry as CH
from nhl27core import convos as CV
from nhl27core import roster as RO
from nhl27core import talks as TK

LABEL_COLOR = {"GOOD": "#3DDC5A", "OKAY": "#FFB547", "POOR": "#FF5A5A"}
HINT_COLOR = {"TALK NOW": "#FF8A3D", f"WAIT: MORALE ≤ {TK.MORALE_BAR}": "#FFB547", "WAIT: TOO EARLY": "#B9B9C0",
              "HARD": "#B9B9C0", "HARD: LEADER": "#B9B9C0", "FITS ALREADY": "#B9B9C0", "BOUGHT IN": "#3DDC5A"}
HINT_TIP = {"TALK NOW": "Opener odds are at their best now.",
            f"WAIT: MORALE ≤ {TK.MORALE_BAR}": f"Own-play morale above {TK.MORALE_BAR}: the opener is the hard roll. "
                                                f"Talk once it drops to {TK.MORALE_BAR} or less.",
            "WAIT: TOO EARLY": "Very early preseason: the opener is a 1 % roll.",
            "HARD": "The opener is a long shot for him now.",
            "HARD: LEADER": "Wears a letter (C/A): the game's opener for him is a long shot.",
            "FITS ALREADY": "Fit 91+ on his line already.",
            "BOUGHT IN": "Accepted a tactics talk: fit 100 on that line."}
OPEN_COLOR = {True: "#3DDC5A", False: "#60FFFFFF", None: "#FFB547"}
TYPE = {i: n for i, n in enumerate(CH.TYPE_NAMES)}
TYPE.update({10: "STAND-UP", 11: "HYBRID", 12: "BUTTERFLY"})


def _pct(r) -> str:
    if r is None:
        return "?"
    return f"{r[0]} %" if r[0] == r[1] else f"{r[0]}–{r[1]} %"


def _odds(r) -> str:
    """(lo, hi) from convos -> text; None / (None, None) = the reply is not modelled."""
    if r is None or r[0] is None:
        return "—"
    return f"{r[0]} %" if r[0] == r[1] else f"{r[0]}–{r[1]} %"


def _tip(free: list[str]) -> str:
    named = [f for f in free if f != "op"]
    if named:
        return "Range: " + ", ".join(named) + " not read from the save yet."
    return "Range: an operator of this tree is not decoded." if free else ""


def _line_cell(x: dict) -> dict:
    if x["offered"]:
        return {"text": _pct(x["odds"]), "on": True}
    return {"text": "–" if x["offered"] is False else "?", "on": False}


def _topics(ts: list[dict]) -> list[dict]:
    def tip(t):
        if t["open"]:
            return "Offered today"
        if t["open"] is False:
            return "Not offered today"
        return "Availability unconfirmed" if t["free"] == ["unconfirmed"] else "Depends on " + ", ".join(t["free"])
    return [{"label": t["label"], "color": OPEN_COLOR[t["open"]], "tip": tip(t)} for t in ts]


class TalksBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._rows: list[dict] = []
        self._club = ""
        self._error = ""
        self._tab = "tactics"
        self._ins: list[dict] = []
        self._sel = -1
        self._coach: dict = {}
        backend.teamsChanged.connect(self._on_save)

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        try:
            club, _ = RO.org(s)
            self._club = s.teams[club].full_name.upper() if club is not None else ""
            self._rows = TK.club_talks(s, club) if club is not None else []
            self._ins = CV.player_inputs(s, club) if club is not None else []
            self._ins.sort(key=lambda x: (x["grp"] if x["grp"] < 3 else x["grp"] + 10, -x["rec"][0x1C3]))
            if self._sel not in {x["p"].rec for x in self._ins}:
                self._sel = self._ins[0]["p"].rec if self._ins else -1
            self._coach = CV.coach_talks(CV.coach_inputs(s, club)) if club is not None else {}
            self._error = "" if club is not None else "NO CONTROLLED CLUB"
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._rows, self._ins, self._coach, self._error = [], [], {}, f"{type(e).__name__}: {e}"
        self.changed.emit()

    def _get_info(self):
        n = len(self._rows)
        return {"ready": bool(self._rows), "error": self._error, "club": self._club, "n": n, "tab": self._tab,
                "bought": sum(1 for r in self._rows if r["boughtIn"] is not None),
                "now": sum(1 for r in self._rows if r["hint"] == "TALK NOW"),
                "tip": ("Accept odds per player from the game's tactics-talk tables. Opener: own-play morale "
                        f"{TK.MORALE_BAR} or less makes it easier. Lines 2-4: the range covers the club interest the "
                        "game shows during the talk (not stored). – = not offered to him (growth tier and age gate)."),
                "fitTip": ("Fit to the head coach's system on his current line (a spare: as line 1): good 91+, "
                           "okay 51-90, poor 50 or less."),
                "moraleTip": f"Own-play morale, the talk tables' form: {TK.MORALE_BAR} or less = the easy opener.",
                "ppTip": "Power-play and penalty-kill buy-in options offered to him.",
                "playersTip": ("Topics the game offers him today and the accept odds of each answer, from the game's "
                               "conversation tables. A range = an input not read from the save yet. Objective = the "
                               "chance the change sticks after 1 or 2 months (age and adaptability). Talk cooldowns "
                               "(30 / 75 days) are not read."),
                "coachTip": ("The head coach's topics today and what each answer writes, from the game's conversation "
                             "tables. — = his reply depends on coach values not read yet."),
                "focusTip": ("Applied to every player who makes the team at the start of the regular season: one "
                             "attribute +3..+5, two more +1..+3 / +1..+2, one −3..−2. Attribute names and how long "
                             "they last are not confirmed."),
                "offTip": "Attribute names and whether the gains last are not confirmed."}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_rows(self):
        out = []
        for r in self._rows:
            word = "PAIR" if r["group"] == "D" else "LINE"
            out.append({"rec": r["rec"], "short": r["short"], "pos": r["pos"], "age": r["age"], "line": r["line"],
                        "morale": r["morale"], "moraleLow": r["morale"] <= TK.MORALE_BAR,
                        "fit": r["fit"], "label": r["label"], "labelColor": LABEL_COLOR[r["label"]],
                        "bought": f"{word} {r['boughtIn'] + 1}" if r["boughtIn"] is not None else "",
                        "opener": _pct(r["opener"]), "lines": [_line_cell(r["lines"][n]) for n in (1, 2, 3, 4)],
                        "pp": r["pp"], "pk": r["pk"], "hint": r["hint"],
                        "hintColor": HINT_COLOR.get(r["hint"], "#B9B9C0"), "hintTip": HINT_TIP.get(r["hint"], "")})
        return out

    rows = Property("QVariantList", _get_rows, notify=changed)

    # ------------------------------------------------------------------ players tab
    def _get_players(self):
        out = []
        for x in self._ins:
            p, sv = x["p"], x["sv"]
            out.append({"rec": p.rec, "short": RO.short_name(p), "pos": p.pos, "age": x["age"] or "",
                        "type": TYPE.get(sv[(267, 69)], ""), "adapt": sv[(267, 88)], "morale": sv[(267, 74)],
                        "hurt": bool(x.get("injury")), "sel": p.rec == self._sel})
        return out

    players = Property("QVariantList", _get_players, notify=changed)

    def _get_player(self):
        x = next((x for x in self._ins if x["p"].rec == self._sel), None)
        if x is None:
            return {}
        try:
            t = CV.player_talks(x)
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            return {"error": f"{type(e).__name__}: {e}"}
        p, sv = x["p"], x["sv"]

        def row(d, **extra):
            out = {"label": d["label"], "odds": _odds(d.get("odds")), "tip": _tip(d.get("free", [])),
                   "effect": d.get("effect", "")}
            out.update(extra)
            return out

        open_ = {tp["label"]: tp["open"] for tp in t["topics"]}
        clause = [row(tp) for tp in t["topics"] if tp["label"] in ("CLAUSE OPTION", "WAIVE") and tp["open"] is not False]
        return {
            "error": "", "name": p.name.upper(),
            "line": f"{p.pos} · {x['age']} · {TYPE.get(sv[(267, 69)], '')}",
            "adapt": sv[(267, 88)], "morale": sv[(267, 74)],
            "topics": _topics(t["topics"]),
            "onIceOpen": open_.get("ON-ICE PLAY") is not False,
            "onice": [row(d) for d in t["onice"]],
            "styles": [row(d, m1=_pct(d["m1"]), m2=_pct(d["m2"])) for d in t["styles"]],
            "positions": [row(d, m1=_pct(d["m1"]), m2=_pct(d["m2"])) for d in t["positions"]],
            "styleDone": CV.STYLE_DONE, "posDone": CV.POS_DONE,
            "clause": clause,
            "injury": [row(d) for d in t["injury"]] if open_.get("INJURY") is not False else [],
            "offseason": [row(d) for d in t["offseason"]] if open_.get("OFFSEASON") is not False else [],
        }

    player = Property("QVariantMap", _get_player, notify=changed)

    # ------------------------------------------------------------------ coach tab
    def _get_coach(self):
        c = self._coach
        if not c:
            return {}

        def rows(key, cur=None):
            return [{"label": d["label"], "odds": _odds(d.get("odds")), "tip": _tip(d.get("free", [])),
                     "effect": d.get("effect", ""), "current": bool(cur and d["label"] == cur),
                     "currentSure": bool(c.get("currentSure", True)),
                     "currentTip": ("" if c.get("currentSure", True) else
                                    f"Unconfirmed: one game table gives {c.get('current', '')}, the other "
                                    f"{c.get('current13', '')}; which one the talk reads is open."),
                     "maybe": d.get("open") is None} for d in c.get(key, [])]
        return {"style": (c.get("current") or "?") + ("" if c.get("currentSure", True) else "?"), "topics": _topics(c["topics"]),
                "goals": rows("goals"), "focus": rows("focus"), "styles": rows("style", c.get("current")),
                "fwd": rows("fwd"), "def": rows("def"), "playoff": rows("playoff")}

    coach = Property("QVariantMap", _get_coach, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setTab(self, tab):
        if tab in ("tactics", "players", "coach") and tab != self._tab:
            self._tab = tab
            self.changed.emit()

    @Slot(int)
    def select(self, rec):
        if rec != self._sel:
            self._sel = rec
            self.changed.emit()

    @Slot(int)
    def openPlayer(self, rec):
        if rec >= 0:
            self.b.showPlayer(rec)
