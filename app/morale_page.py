"""Morale & chemistry screen backend (advice only, never writes).

MoraleBoard follows the main Backend like the other boards: on every slot load it reads the user's club and its AHL
affiliate (nhl27core.morale): team morale and its league rank, every player's four morale parts, what his morale does
to his ratings, his trade-demand state, what one game does to his mood, his morale-log rows and the friend links the
log names; and the club's current lines with their chemistry (nhl27core.chemistry, a fit hint: no in-game effect was
found for the user's own club). Registered in QML as the singleton `Morale` (module
Nhl27)."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import chemistry as CH
from nhl27core import morale as MO
from nhl27core import roster as RO

BAND_COLOR = {"HAPPY": "#3DDC5A", "OK": "#EDEDED", "UNHAPPY": "#FFB547", "ANGRY": "#FF5A5A"}
DEMAND_COLOR = {"wantsout": "#FF5A5A", "risk": "#FF5A5A", "close": "#FFB547", "eligible": "#B9B9C0", "no": "#B9B9C0"}
DEMAND_TAG = {"wantsout": "WANTS OUT", "risk": "AT RISK", "close": "CLOSE", "eligible": "", "no": ""}


def _signed(v: int) -> str:
    return f"+{v}" if v > 0 else str(v)


def chem_color(c: int) -> str:
    return "#3DDC5A" if c >= 70 else "#EDEDED" if c >= 50 else "#FFB547" if c >= 30 else "#FF5A5A"


class MoraleBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._data: dict = {}
        self._scope = "club"              # club | aff
        self._side = "levers"             # levers (line chemistry moved to the Lines page) | lines
        self._sel = -1
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        self._build()

    def _build(self):
        s = self._save
        try:
            club, aff = RO.org(s)
            if club is None:
                self._data = {"error": "NO CONTROLLED CLUB IN THIS SAVE"}
            else:
                rows = {"club": MO.club(s, {club}), "aff": MO.club(s, {aff}) if aff is not None else []}
                try:
                    chem = CH.club_lines(s, club)
                    chem_err = ""
                except Exception as e:                       # noqa: BLE001 (shown on the page)
                    chem, chem_err = [], f"{type(e).__name__}: {e}"
                self._data = {"club": club, "aff": aff, "rows": rows, "chem": chem, "chemError": chem_err,
                              "tm": MO.team_morale(s), "rank": MO.league_rank(s, club)}
                cur = rows[self._scope] or rows["club"]
                if self._sel not in {d["rec"] for d in rows["club"] + rows["aff"]}:
                    self._sel = cur[0]["rec"] if cur else -1
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._data = {"error": f"{type(e).__name__}: {e}"}
        self.changed.emit()

    def _rows(self) -> list[dict]:
        d = self._data
        return d.get("rows", {}).get(self._scope, []) if d and "error" not in d else []

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        d = self._data
        if not d or "error" in d:
            return {"ready": False, "error": d.get("error", "")}
        s = self._save
        t = s.teams[d["club"]]
        a = s.teams[d["aff"]] if d["aff"] is not None else None
        rows = self._rows()
        sm = MO.summary(rows)
        row = d["club"] if self._scope == "club" else d["aff"]
        tmv = d["tm"].get(row, 0) if row is not None else 0
        rank, n = d["rank"]
        return {
            "ready": True, "club": t.full_name.upper(), "abbr": t.abbr, "aff": a.full_name.upper() if a else "",
            "affAbbr": a.abbr if a else "", "date": RO.date_text(RO.today(s)), "scope": self._scope, "side": self._side,
            "teamMorale": tmv, "band": MO.band(tmv), "bandColor": BAND_COLOR[MO.band(tmv)],
            "rank": f"{rank} OF {n} IN THE NHL" if self._scope == "club" and rank else "",
            "n": sm["n"], "bands": [{"word": w, "n": sm["bands"][w], "color": BAND_COLOR[w]} for _, w in MO.BANDS],
            "wantsOut": sm["wantsOut"], "atRisk": sm["atRisk"], "losing": sm["losing"],
            "parts": [{"name": p["name"], "weight": p["weight"], "mean": p["mean"]} for p in sm["parts"]],
            "chemError": d.get("chemError", ""), "effect": CH.EFFECT,
        }

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_players(self):
        out = []
        for d in self._rows():
            st = d["demand"]["state"]
            out.append({"rec": d["rec"], "short": d["short"], "pos": d["pos"], "ovr": d["ovr"], "morale": d["morale"],
                        "color": BAND_COLOR[d["band"]], "parts": [p["value"] for p in d["parts"]],
                        "effect": _signed(d["effect"]) if d["effect"] else "", "flag": DEMAND_TAG[st],
                        "flagColor": DEMAND_COLOR[st], "sel": d["rec"] == self._sel})
        return out

    players = Property("QVariantList", _get_players, notify=changed)

    def _get_sel(self):
        d = self._data
        if not d or "error" in d:
            return {}
        x = next((r for r in d["rows"]["club"] + d["rows"]["aff"] if r["rec"] == self._sel), None)
        if x is None:
            return {}
        s = self._save
        st = x["demand"]["state"]
        g = x["games"]
        eff = x["effect"]
        if eff < 0:
            eff_text = f"{eff} OVERALL"
        elif eff > 0:
            eff_text = f"+{eff} OVERALL"
        else:
            eff_text = "NO CHANGE"
        return {
            "rec": x["rec"], "name": x["name"], "line": f"{x['pos']} · {x['ovr']} OVR · {x['personality']}",
            "morale": x["morale"], "band": x["band"], "color": BAND_COLOR[x["band"]],
            "parts": [{"name": p["name"], "value": p["value"], "weight": p["weight"], "points": p["points"]}
                      for p in x["parts"]],
            "effect": eff, "effectText": eff_text,
            "demand": x["demand"]["text"], "demandColor": DEMAND_COLOR[st] if st not in ("eligible", "no") else "#C9C9D0",
            "games": f"A WIN {_signed(g['win'])} · A LOSS {_signed(g['loss'])} · AN OT/SO LOSS {_signed(g['otl'])}"
                     f"  ·  PLAYOFFS: WIN {_signed(g['poWin'])}, LOSS {_signed(g['poLoss'])}",
            "drive": f"\"DRIVE TO WIN\" {x['drive']} OF 10" + (" · SWINGS HARDER" if x["drive"] >= 8 else ""),
            "log": [{"date": e["date"], "text": e["text"] + (f" ({e['friend']})" if e["friend"] else ""),
                     "part": e["part"], "delta": _signed(e["delta"]), "down": e["delta"] < 0}
                    for e in MO.log_rows(s, x["pid"])],
            "logNote": "NO LOG ROWS",
            "friends": [f"{f['short']} ({f['team']})" if f["team"] else f["short"] for f in MO.friends(s, x["pid"])],
        }

    sel = Property("QVariantMap", _get_sel, notify=changed)

    def _get_lines(self):
        d = self._data
        if not d or "error" in d:
            return []
        out = []
        for u in d["chem"]:
            ms = u["members"]
            w = CH.weakest(ms) if u["chem"] >= 0 and u["chem"] < 99 else None
            out.append({"line": u["line"], "chem": max(0, u["chem"]), "full": u["chem"] >= 0,
                        "color": chem_color(u["chem"]) if u["chem"] >= 0 else "#80FFFFFF",
                        "boost": (_signed(u["boost"]) if u["boost"] else "0") if u["boost"] is not None else "",
                        "who": "  ·  ".join(RO.short_name(self._player(m["rec"])) for m in ms) or "EMPTY",
                        "weak": (f"WEAKEST: {RO.short_name(self._player(w['rec']))}, {CH.part_words(w)}" if w else
                                 ("A SLOT IS EMPTY" if u["chem"] < 0 else "MAXED OUT"))})
        return out

    lines = Property("QVariantList", _get_lines, notify=changed)

    def _player(self, rec):
        return self._save.players[rec]

    def _get_levers(self):
        return [{"what": a, "text": b} for a, b in MO.LEVERS]

    levers = Property("QVariantList", _get_levers, constant=True)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setScope(self, scope):
        if scope in ("club", "aff") and scope != self._scope:
            self._scope = scope
            rows = self._rows()
            if rows and self._sel not in {d["rec"] for d in rows}:
                self._sel = rows[0]["rec"]
            self.changed.emit()

    @Slot(str)
    def setSide(self, side):
        if side in ("lines", "levers") and side != self._side:
            self._side = side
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
