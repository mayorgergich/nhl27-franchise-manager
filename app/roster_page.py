"""Roster screen backend (injuries and roster alerts; advice only, never writes).

RosterBoard follows the main Backend like the other boards: on every slot load it reads the user's club and its AHL
affiliate (nhl27core.roster): what stands now (short-handed groups and the game's call-up, the 23-man limit, the cap,
injuries, hot / cold skaters, final-year contracts), the injury list (the club or league-wide), the NHL roster in the
game's send-down order with waiver status and claim risk, and the affiliate's call-up order. What changed since the
last snapshot (new injuries, returns, moves, form, morale drops) comes from the snapshot worker (Backend.changesReady).
Registered in QML as the singleton `Roster` (module Nhl27)."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import roster as RO

GROUP_WORD = {"F": "FORWARDS", "D": "DEFENSE", "G": "GOALIES"}
KIND_COLOR = {"short": "#FF5A5A", "roster": "#FFB547", "cap": "#FFB547", "wantsout": "#FF5A5A", "demand": "#FFB547",
              "injury": "#FF5A5A", "return": "#3DDC5A",
              "move": "#B9B9C0", "morale": "#FFB547", "hot": "#FF8A3D", "cold": "#5AB8FF", "contract": "#C9A0FF"}


def _alert_row(a: dict) -> dict:
    row = {k: a[k] for k in ("kind", "tag", "rec", "name", "short", "text", "new")}
    row["color"] = KIND_COLOR.get(a["kind"], "#B9B9C0")
    return row


class RosterBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._data: dict = {}
        self._scope = "org"               # injuries: org (your club + affiliate) | league
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load
        backend.changesReady.connect(self.changed)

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
                self._data = {"club": club, "aff": aff, "alerts": RO.alerts(s),
                              "injOrg": RO.injuries(s, {club, aff} - {None}), "injAll": RO.injuries(s),
                              "downs": RO.send_downs(s, club), "ups": RO.callups(s, aff)}
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._data = {"error": f"{type(e).__name__}: {e}"}
        self.changed.emit()

    def _changes(self) -> dict:
        return getattr(self.b, "_roster_changes", None) or {"state": "loading"}

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        d = self._data
        if not d or "error" in d:
            return {"ready": False, "error": d.get("error", "")}
        s = self._save
        ch = self._changes()
        t, a = s.teams[d["club"]], (s.teams[d["aff"]] if d["aff"] is not None else None)
        downs = d["downs"]
        hurt = sum(1 for x in downs if x["injury"] and not x["injury"]["dayToDay"])
        counts = {g: sum(1 for x in downs if x["group"] == g) for g in "FDG"}
        return {
            "ready": True, "club": t.full_name.upper(), "abbr": t.abbr, "aff": a.full_name.upper() if a else "",
            "affAbbr": a.abbr if a else "", "date": RO.date_text(RO.today(s)), "scope": self._scope,
            "changes": ch.get("state", "loading"), "since": ch.get("since", ""), "changesError": ch.get("text", ""),
            "newCount": len(ch.get("rows") or []) if ch.get("state") == "ok" else 0,
            "nhl": len(downs), "max": RO.NHL_MAX, "over": max(0, len(downs) - RO.NHL_MAX), "hurt": hurt,
            "counts": f"{counts['F']} F · {counts['D']} D · {counts['G']} G" + (f" · {hurt} OUT INJURED" if hurt else ""),
            "injOrg": len(d["injOrg"]), "injAll": len(d["injAll"]),
        }

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_alerts(self):
        d = self._data
        if not d or "error" in d:
            return []
        ch = self._changes()
        new = ch.get("rows") or [] if ch.get("state") == "ok" else []
        dup = {(a["rec"], a["kind"]) for a in new if a["rec"] >= 0}
        merged = list(new) + [a for a in d["alerts"] if (a["rec"], a["kind"]) not in dup]
        return [_alert_row(a) for a in sorted(merged, key=lambda a: a["order"])]

    alerts = Property("QVariantList", _get_alerts, notify=changed)

    def _get_injuries(self):
        d = self._data
        if not d or "error" in d:
            return []
        mine = {d["club"], d["aff"]}
        return [{"rec": x["rec"], "name": x["name"], "short": x["short"], "pos": x["pos"], "abbr": x["abbr"],
                 "mine": x["teamRow"] in mine, "ahl": x["league"] == "AHL", "what": x["injury"], "sev": x["severity"], "sevText": x["sevText"], "days": x["daysLeft"], "dtd": x["dayToDay"],
                 "eval": x["evaluating"], "back": RO.date_text(x["back"]), "length": x["length"]}
                for x in (d["injOrg"] if self._scope == "org" else d["injAll"])]

    injuries = Property("QVariantList", _get_injuries, notify=changed)

    def _get_downs(self):
        d = self._data
        if not d or "error" in d:
            return []
        out = []
        for x in d["downs"]:
            w, c, i = x["waiver"], x["claim"], x["injury"]
            wt = "REQUIRED" if w["required"] else "EXEMPT"
            detail = ""
            if w["why"] == "EXEMPT" and w["from"]:
                detail = "NEEDS WAIVERS FROM " + RO.season_text(w["from"])
                if w["next"]:
                    detail += f" (FROM {RO.season_text(w['next'])} AFTER HIS NEXT NHL GAME)"
            elif not w["required"]:
                detail = w["why"]
            out.append({"rec": x["rec"], "name": x["name"], "short": x["short"], "pos": x["pos"], "group": x["group"],
                        "ovr": x["ovr"], "age": x["age"] if x["age"] is not None else "", "keep": x["keep"],
                        "waiver": wt, "required": w["required"], "detail": detail,
                        "claim": ("" if not c else ("CLAIMED" if c["likely"] else "CLEARS")),
                        "claimed": bool(c and c["likely"]), "value": c["value"] if c else 0,
                        "hurt": bool(i and not i["dayToDay"]), "dtd": bool(i and i["dayToDay"]), "next": x["next"]})
        return out

    downs = Property("QVariantList", _get_downs, notify=changed)

    def _get_ups(self):
        d = self._data
        if not d or "error" in d:
            return []
        return [{"group": g, "word": GROUP_WORD[g], "rows": [{k: r[k] for k in ("rec", "short", "pos", "ovr", "age")}
                                                              for r in d["ups"][g][:3]]} for g in "FDG"]

    ups = Property("QVariantList", _get_ups, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setScope(self, scope):
        if scope in ("org", "league") and scope != self._scope:
            self._scope = scope
            self.changed.emit()

    @Slot(int)
    def openPlayer(self, rec):
        if rec >= 0:
            self.b.showPlayer(rec)
