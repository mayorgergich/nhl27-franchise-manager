"""Free agents screen backend (advice only: reads the loaded save, never writes).

The unrestricted free-agent pool and the RFAs other clubs hold (offer-sheet targets), with what each would add to
the controlled club (nhl27core.freeagency), the club's cap room and roster gaps, and the selected player's growth
range (nhl27core.growth). From nhl27core.famarket: the open bids on each free agent, his decision
day and the likely destination; RE-SIGN = the club's own expiring players and RFAs with patience, club fit and the
lowest offer each one takes. Registered in QML as the singleton `FreeAgents` (module Nhl27). Follows the manager-wide
GAME VIEW / TRUE VALUES setting (app/viewmode.py): with fog of war on, the game view lists what your pro scouts report.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import asks as AK
from nhl27core import famarket as FM
from nhl27core import fog as FOG
from nhl27core import freeagency as FA
from nhl27core import growth as GR
from nhl27core import tacfit as TF

from app.contracts import money

def _n(v, low=-99):
    return v if v is not None else low


SORTS = {"ovr": (lambda r: r["ovr"], True), "next": (lambda r: _n(r["next"]), True), "age": (lambda r: r["age"] or 99, False),
         "up": (lambda r: _n(r["upgrade"]), True), "tv": (lambda r: _n(r["tv"]), True),
         "name": (lambda r: r["name"], False), "hit": (lambda r: r["lastHit"], True),
         "ask": (lambda r: (r["ask"], r["askYears"]), True),
         "bids": (lambda r: r.get("bids", 0), True), "decides": (lambda r: r.get("decides") or EPOCH_END, False),
         "interest": (lambda r: _n(r.get("fitScore")), True), "low": (lambda r: r.get("lowPct") or 999, False),
         "fit": (lambda r: r["fitv"]["value"] if r.get("fitv") else -1, True),
         "morale": (lambda r: r.get("morale", 0), True), "pat": (lambda r: r.get("patKey", 0), True)}
SORTS_FOR = {"ufa": {"ovr", "next", "age", "up", "tv", "name", "hit", "ask", "bids", "decides", "fit"},
             "resign": {"ovr", "age", "name", "ask", "interest", "fit", "low", "morale", "pat"}}
FIT_FILTERS = ["ALL", "GOOD", "OKAY", "POOR"]
SORTS_FOR["rfa"] = SORTS_FOR["ufa"]
GREEN, AMBER, RED, GREY = "#3DDC5A", "#FFB547", "#FF5A5A", "#B9B9C0"
EPOCH_END = __import__("datetime").date(9999, 1, 1)
WINDOW_TIP = "Computer clubs bid only from about Jun 30 to Sep 18 (the game's calendar code 74-95)."
ESTIMATE_TIP = ("Terms score A is an estimate (a player's clause, two-way and intangible values are not all in the save); "
                "interest B' is exact.")


def _short(d) -> str:
    return f"{d:%b} {d.day}".upper() if d else "–"


def _patience(r: dict) -> dict:
    """The patience byte as a chip: text, colour, tooltip, sort key."""
    P = r["P"]
    if not r["signed"]:
        return {"text": "RFA", "color": GREY, "tip": "Unsigned RFA: no extension patience; he answers on his decision day.",
                "key": 0}
    if P == 0:
        when = "JUL 1" if r["mayExtendJul1"] else "JAN 1"
        return {"text": "OPENS " + when, "color": GREY, "key": 1,
                "tip": f"Interest is rolled on {when.title()}."}
    if P == 1:
        return {"text": "NOT INTERESTED", "color": AMBER, "key": 2,
                "tip": f"Reconsiders at morale {r['gainBar']}+ on a review (now {r['morale']}). An acceptable offer still signs."}
    if P == 2:
        return {"text": "LOWBALLED OUT", "color": RED, "key": 2,
                "tip": "No extension talk this contract. An acceptable offer still signs."}
    left = P - 2
    warn = r["demand"] or r["morale"] <= r["loseBar"]
    return {"text": f"{left} REFUSAL{'S' if left != 1 else ''} LEFT", "color": RED if warn else GREEN, "key": 10 + left,
            "tip": (f"Each money / years refusal of an extension costs one. Loses interest at morale ≤ {r['loseBar']} "
                    f"(now {r['morale']})" + (" or a trade demand (he has one)." if r["demand"] else "."))}


def _verdict(r: dict) -> dict:
    low, ask = r.get("lowest"), r.get("ask")
    if r.get("Bp") is None:
        return {"text": "?", "color": GREY, "pct": None}
    if low is None:
        return {"text": "NO OFFER", "color": RED, "pct": None}
    pct = round(100 * low / ask) if ask else None
    return {"text": f"{money(low)} · {pct} %", "color": GREEN if r.get("acc") else AMBER, "pct": pct}


class FreeAgentBoard(QObject):
    changed = Signal()
    selChanged = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._mine = None
        self._mode = "ufa"            # ufa | rfa
        self._group = "ALL"
        self._sort, self._desc = "ovr", True
        self._sel = -1
        self._pool, self._rfa, self._needs = [], [], {}
        self._resign: list[dict] = []
        self._fit = "ALL"                 # tactics-fit filter
        self._game = None                                     # (pool, rfa, unscouted) as the game shows them, lazily
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load
        if getattr(backend, "view", None) is not None:
            backend.view.changed.connect(self._on_view)

    def _on_view(self):
        self.changed.emit()
        self.selChanged.emit()

    def _fogged(self) -> bool:
        v = getattr(self.b, "view", None)
        return bool(v is not None and v.fogged)

    def _src(self):
        """(pool, rfa) for the current view."""
        if not self._fogged() or self._save is None:
            return self._pool, self._rfa
        if self._game is None:
            try:
                self._game = (self._enrich(FA.pool(self._save, self._mine, game=True), game=True),
                              self._enrich(FA.offer_sheet_targets(self._save, self._mine, game=True), game=True),
                              FA.unscouted(self._save))
            except Exception:                                 # noqa: BLE001
                self._game = (self._pool, self._rfa, 0)
        return self._game[0], self._game[1]

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        t = s.controlled_team()
        self._mine = t.row if t else 0
        try:
            self._needs = FA.needs(s, self._mine)
            self._pool = self._enrich(FA.pool(s, self._mine))
            self._rfa = self._enrich(FA.offer_sheet_targets(s, self._mine))
        except Exception:                                     # noqa: BLE001 (never block a load over this page)
            self._needs, self._pool, self._rfa = {}, [], []
        try:
            self._resign = self._resign_rows(s)
        except Exception:                                     # noqa: BLE001
            self._resign = []
        self._game = None
        self._sel = -1
        self.changed.emit()
        self.selChanged.emit()

    def _enrich(self, rows: list[dict], game: bool = False) -> list[dict]:
        """Add the market view (open bids, decision day, likely destination) and the tactics fit (the best line
        of your system; '?' in the game view while his style is not scouted) to each pool / RFA row."""
        s = self._save
        for r in rows:
            p = s.by_rec[r["rec"]]
            hidden = bool(game and (FOG.game_view(s, p).get("style") or {}).get("tag") == 3)
            r["fitv"] = TF.view(s, p, self._mine, hidden)
            m = FM.analyse(s, p, self._mine)
            r["mk"] = m
            r["bids"] = sum(1 for o in m["offers"] if not o["accepted"]) if m else 0
            r["decides"] = m["nextDecision"] if m else None
        return rows

    def _resign_rows(self, s) -> list[dict]:
        out = []
        for r in FM.resign(s, self._mine):
            p = s.by_rec[r["rec"]]
            v = _verdict(r)
            pt = _patience(r)
            out.append({**r, "fitv": TF.view(s, p, self._mine), "name": p.name, "pos": p.pos, "group": FA.group(p), "age": p.age(s.date),
                        "askYears": r["years"], "fitScore": r["Bp"], "lowPct": v["pct"], "patKey": pt["key"]})
        return out

    def _list(self):
        if self._mode == "resign":
            rows = self._resign
            if self._group != "ALL":
                rows = [r for r in rows if r["group"] == self._group]
            if self._fit != "ALL":
                rows = [r for r in rows if r["fitv"]["label"] == self._fit]
            fn, _ = SORTS.get(self._sort, SORTS["ovr"])
            return sorted(sorted(rows, key=lambda r: r["name"]), key=fn, reverse=self._desc)
        pool, rfa = self._src()
        rows = pool if self._mode == "ufa" else rfa
        if self._group != "ALL":
            rows = [r for r in rows if r["group"] == self._group]
        if self._fit != "ALL":
            rows = [r for r in rows if r.get("fitv", {}).get("label") == self._fit]
        fn, _ = SORTS.get(self._sort, SORTS["ovr"])
        return sorted(sorted(rows, key=lambda r: r["name"]), key=fn, reverse=self._desc)

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        nd = self._needs
        if not nd:
            return {"ready": False}
        groups = [{"g": g, "label": {"F": "FORWARDS", "D": "DEFENCE", "G": "GOALIES"}[g], "count": v["count"],
                   "weakest": (f"{v['weakestName'].upper()} {v['weakest']}" if v["weakest"] is not None else "–")}
                  for g, v in nd["groups"].items()]
        pool, rfa = self._src()
        game = self._fogged()
        mk = FM.market(self._save) if self._save is not None else None
        return {"ready": True, "mode": self._mode, "group": self._group, "sort": self._sort, "desc": self._desc,
                "ufa": len(pool), "rfa": len(rfa), "resign": len(self._resign), "count": len(self._list()), "game": game,
                "window": bool(mk and mk.window_open()), "windowTip": WINDOW_TIP, "estimateTip": ESTIMATE_TIP,
                "fit": self._fit, "fitOptions": FIT_FILTERS,
                "unscouted": (self._game[2] if game and self._game else 0),
                "spaceNow": money(nd["spaceNow"]), "spaceNext": money(nd["spaceNext"]),
                "spaceNeg": (nd["spaceNow"] or 0) < 0, "groups": groups, "nhl": nd["nhl"],
                "contracts": nd["contracts"], "minimum": money(nd["minimum"])}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_rows(self):
        s = self._save
        out = []
        if self._mode == "resign":
            for r in self._list():
                pt, v = _patience(r), _verdict(r)
                fit_ok = r["Bp"] is not None and r.get("barB") is not None and r["Bp"] >= r["barB"]
                out.append({"rec": r["rec"], "name": r["name"].upper(), "pos": r["pos"], "age": r["age"] or 0,
                            "ovr": r["ovr"], "status": "UFA" if r["ufa"] else "RFA",
                            "pat": pt["text"], "patColor": pt["color"], "patTip": pt["tip"],
                            "morale": r["morale"],
                            "moraleWarn": bool(r["signed"] and r["P"] >= 3 and r["morale"] <= r["loseBar"]),
                            "fit": r["Bp"] if r["Bp"] is not None else "?", "fitColor": GREEN if fit_ok else RED,
                            "ask": f"{money(r['ask'])} × {r['years']}", "low": v["text"], "lowColor": v["color"],
                            "fitLabel": r["fitv"]["label"], "fitText": r["fitv"]["text"] or "–", "fitTip": r["fitv"]["tip"]})
            return out
        for r in self._list():
            nxt = r["next"]
            out.append({"rec": r["rec"], "name": r["name"].upper(), "pos": r["pos"], "age": r["age"] or 0,
                        "ovr": r["ovr"] if r["ovr"] >= 0 else "?", "ovrMark": r["ovrMark"],
                        "next": nxt if nxt is not None else "–", "dNext": (nxt - r["ovr"]) if nxt is not None else 0,
                        "up": r["upgrade"] if r["upgrade"] is not None else 0, "upKnown": r["upgrade"] is not None,
                        "tv": (f"{r['tv']} %{r['tvMark']}" if r["tv"] is not None else "?"),
                        "pot": r["potential"].upper(), "hit": money(r["lastHit"]),
                        "ask": f"{money(r['ask'])} × {r['askYears']}",
                        "bids": r.get("bids") or "–", "decides": _short(r.get("decides")),
                        "fitLabel": r.get("fitv", {}).get("label", ""), "fitText": r.get("fitv", {}).get("text") or "–",
                        "fitTip": r.get("fitv", {}).get("tip", ""),
                        "club": (s.teams[r["rightsClub"]].abbr if r["rightsClub"] is not None and s else "")})
        return out

    rows = Property("QVariantList", _get_rows, notify=changed)

    def _get_card(self):
        s = self._save
        if s is not None and self._mode == "resign":
            r = next((x for x in self._resign if x["rec"] == self._sel), None)
            return self._resign_card(s, r) if r else {"empty": True}
        pool, rfa = self._src()
        r = next((x for x in (pool + rfa) if x["rec"] == self._sel), None)
        if s is None or r is None:
            return {"empty": True}
        p = s.by_rec[r["rec"]]
        gname = {"F": "forward", "D": "defenceman", "G": "goalie"}[r["group"]]
        weak = self._needs["groups"][r["group"]]
        up = r["upgrade"]
        if r.get("fogged"):              # game view: the growth range would show the hidden potential
            growth = "GROWTH: TRUE VALUES ONLY (CTRL+G)"
        else:
            out = GR.outlook(s, p, 3, 400)
            growth = ("NEXT SEASONS " + " → ".join([str(out[0]["p50"])] + [
                f"{o['p10']}-{o['p90']}" if o["p10"] != o["p90"] else str(o["p50"]) for o in out[1:]]) + " (10-90 %)"
                      if len(out) > 1 else "")
        return {"empty": False, "name": r["name"].upper(), "pos": r["pos"], "age": r["age"],
                "ovr": (f"{r['ovr']}{r['ovrMark']}" if r["ovr"] >= 0 else "?"),
                "next": r["next"] if r["next"] is not None else "–",
                "tv": (f"{r['tv']} %{r['tvMark']}" if r["tv"] is not None else "?"), "pot": r["potential"].upper(),
                "game": bool(r.get("fogged")),
                "upgrade": (f"{'+' if up > 0 else ''}{up} over your weakest {gname}, {weak['weakestName']} ({weak['weakest']})"
                            if up is not None else "").upper(),
                "growth": growth, "mode": self._mode, "fit": self._fit_badge(s, p, r), "rec": r["rec"],
                # Sign -> new slot (txwrite): plain UFAs only (RFA / draft rights are refused by the writer anyway)
                "canSign": self._mode == "ufa" and r.get("rightsClub") is None,
                "signYears": max(1, min(8, (r.get("mk") or {}).get("ask", (0, r["askYears"]))[1] or r["askYears"])),
                "signCap": self._sign_cap(r),
                **self._ask_text(s, p, r), **self._market_card(s, r.get("mk"))}

    @staticmethod
    def _sign_cap(r) -> int:
        """the stored ask when the FA record has one, else the computed ask; on the $5,000 grid the writer needs"""
        ask = (r.get("mk") or {}).get("ask", (0, 0))[0] or r["ask"]
        return max(5000, int(ask) // 5000 * 5000)

    def _fit_badge(self, s, p, r) -> dict:
        if (r.get("fitv") or {}).get("text") == "?":
            return {"hidden": True, "tip": TF.HIDDEN_TIP}
        try:
            return TF.badge(s, p, self._mine) if self._mine is not None and self._mine < 32 else {}
        except Exception:                                     # noqa: BLE001
            return {}

    def _market_card(self, s, mk) -> dict:
        """The open bids (stored scores once judged, else computed ~), the decision day and the likely destination."""
        if not mk:
            return {"mkReady": False}
        abbr = lambda c: s.teams[c].abbr if c is not None and c < len(s.teams) else str(c)      # noqa: E731
        rows, best = [], None
        for o in mk["offers"]:
            if o["accepted"]:
                ok = True
            elif o["judged"]:
                ok = False                                       # judged and not taken = refused (score halved)
            else:
                ok = bool(o.get("acc_calc"))
            o["_ok"] = ok
            if ok and not o["accepted"] and o["score"] is not None and (best is None or o["score"] > best["score"]):
                best = o
        for o in sorted(mk["offers"], key=lambda o: -(o["score"] or 0)):
            state, color = (("SIGNED", GREEN) if o["accepted"] else ("LEADS", GREEN) if o is best
                            else ("IN RANGE", AMBER) if o["_ok"] else ("REFUSES", RED))
            rows.append({"club": abbr(o["club"]), "money": f"{money(o['dollars'])} × {o['years']}",
                         "pct": f"{round(o['pctOfAsk'])} %" if o["pctOfAsk"] is not None else "–",
                         "a": "–" if o["A"] is None else f"{o['A']}{'' if o['judged'] else '~'}",
                         "b": "–" if o["Bp"] is None else str(o["Bp"]),
                         "score": "–" if o["score"] is None else str(o["score"]), "state": state, "color": color})
        dest = [{"text": f"{abbr(d['club'])} · {FM.likely_word(d['pct'])}",
                 "color": GREEN if d["pct"] >= 60 else AMBER if d["pct"] >= 20 else GREY,
                 "tip": f"Estimate: about {round(d['pct'])} % (best terms + club fit among the clubs likely to bid)."}
                for d in mk["destination"] if not any(o["accepted"] for o in mk["offers"])][:4]
        none = mk.get("noOfferYet") if mk.get("window") else None
        return {"mkReady": True, "decides": "DECIDES " + _short(mk["nextDecision"]), "bids": rows[:4],
                "bidsMore": max(0, len(rows) - 4), "dest": dest,
                "noBid": (f"NO BID BY HIS DAY · {FM.likely_word(none)}" if none is not None and none >= 20 else "")}

    def _resign_card(self, s, r) -> dict:
        p = s.by_rec[r["rec"]]
        pt, v = _patience(r), _verdict(r)
        ask, years = r["ask"], r["years"]
        if r["Bp"] is None:
            verdict = {"text": "NO CONTRACT PROFILE", "color": GREY}
        elif r["lowest"] is None:
            verdict = {"text": "NO OFFER UP TO 150 % OF HIS ASK", "color": RED}
        elif r["acc"]:
            verdict = {"text": "SIGNS AT HIS ASK", "color": GREEN}
        else:
            verdict = {"text": f"NEEDS {v['pct']} % OF HIS ASK", "color": AMBER}
        bars = []
        if r["Bp"] is not None:
            bars = [{"label": "TERMS AT HIS ASK", "v": f"~{r['A']}", "bar": r["barA"], "ok": r["A"] >= r["barA"],
                     "tip": ESTIMATE_TIP},
                    {"label": "INTEREST (CLUB FIT" + (f" {r['mood']:+d} MOOD" if r["mood"] else "") + ")",
                     "v": str(r["Bp"]), "bar": r["barB"], "ok": r["Bp"] >= r["barB"],
                     "tip": "He signs when both scores clear their bars; a strong score lowers the other's bar."}]
        fit = [{"factor": f["factor"], "w": f"{f['weight']} %", "sat": f["sat"],
                "color": GREEN if f["sat"] >= 75 else AMBER if f["sat"] >= 40 else RED}
               for f in sorted(r["fit"], key=lambda f: -f["weight"])]
        roll = ""
        if r["signed"] and r["P"] == 0 and r["notInterested"] is not None:
            pts = r["points"]
            roll = (f"{'JUL 1' if r['mayExtendJul1'] else 'JAN 1'} ROLL: {round(100 * r['notInterested'])} % NOT INTERESTED"
                    f" · PATIENCE 3/4/5/6: {pts[3]}/{pts[4]}/{pts[5]}/{pts[6]} %")
        when = (f"NEXT REVIEW {_short(r['nextReview'])}" if r["signed"] and r["nextReview"]
                else f"DECIDES {_short(r['nextDecision'])}" if r["nextDecision"] else "")
        return {"empty": False, "mode": "resign", "name": p.name.upper(), "pos": p.pos, "age": r["age"],
                "line": " · ".join(x for x in (p.pos, f"AGE {r['age']}" if r["age"] else "", "UFA" if r["ufa"] else "RFA",
                                               AK.ROLE_NAMES[r["role"]].upper()) if x),
                "ovr": r["ovr"], "morale": r["morale"], "clubFit": r["Bp"] if r["Bp"] is not None else "?",
                "askHead": f"ASKS {money(ask)} × {years}",
                "askTag": "GAME'S ASK" if r["askSource"] == "stored" else "ESTIMATE",
                "askTip": ("The extension ask the game stored for him (length name-based)." if r["askSource"] == "stored"
                           else "The manager's port of the game's ask (no stored extension ask yet)."),
                "pat": pt["text"], "patColor": pt["color"], "patTip": pt["tip"], "when": when,
                "verdict": verdict["text"], "verdictColor": verdict["color"],
                "lowest": f"LOWEST {money(r['lowest'])} × {years}" if r["lowest"] else "",
                "bars": bars, "fitRows": fit, "roll": roll}

    def _ask_text(self, s, p, r) -> dict:
        """The game's contract ask (nhl27core.asks) for the card: headline, details, later dates, offer sheet."""
        a = r["askInfo"]
        lo, hi, med = AK.CPU_OFFER
        if a["path"] == "ELC":
            head = f"ENTRY-LEVEL DEAL: ABOUT {money(a['aav'])} × {a['years']}"
            detail = "UP TO 3 YEARS · ROOKIE MAXIMUM"
            later = ""
        else:
            yrs = f"{a['years']} YEAR{'S' if a['years'] != 1 else ''}"
            head = f"ASKS ABOUT {money(a['aav'])} × {yrs}"
            bits = [f"{a['calPct']} % OF FULL PRICE", f"CPU OFFERS {lo}-{hi} % (MEDIAN {med} %)"]
            if a["proveIt"]:
                bits.append(f"PROVE-IT DEAL: HIS SCORING IS {a['perf']} % OF HIS ROLE'S")
            elif a["perf"] != 100:
                bits.append(f"SCORING {a['perf']} % OF HIS ROLE'S")
            if a["oneYear"]:
                bits.append("LATE SUMMER: MULTI-YEAR ASKS ARE NOW 1 YEAR")
            detail = " · ".join(bits) + f" · ROLE {a['roleName'].upper()}"
            lat = FA.later_asks(s, p)
            later = ("LATER: " + " · ".join(f"{f'{x["date"]:%b} {x["date"].day}'.upper()} {money(x['aav'])} × {x['years']}"
                                             for x in lat)) if lat else ""
        sheet = ""
        if r["rightsClub"] is not None:
            tiers = AK.sheet_tiers(s)
            club = s.teams[r["rightsClub"]].full_name.upper()
            if tiers:
                cost = AK.sheet_cost(s, a["aav"], a["years"])
                sheet = f"RFA · {club} CAN MATCH · OFFER SHEET COSTS {cost}."
            else:
                sheet = f"RFA · {club} CAN MATCH OR TAKE PICKS."
        return {"askHead": head, "askDetail": detail, "askLater": later,
                "contract": (sheet + " " if sheet else "") + f"LAST CONTRACT {money(r['lastHit'])}",
                "askTip": "About: the game re-asks on his decision days (every 10-30 days)."}

    card = Property("QVariantMap", _get_card, notify=selChanged)

    # ------------------------------------------------------------------ actions
    @Slot(str)
    def setMode(self, mode):
        if mode in ("ufa", "rfa", "resign") and mode != self._mode:
            if self._sort not in SORTS_FOR[mode]:
                self._sort, self._desc = "ovr", True
            self._mode = mode
            self._sel = -1
            self.changed.emit()
            self.selChanged.emit()

    @Slot(str)
    def setFit(self, f):
        if f in FIT_FILTERS and f != self._fit:
            self._fit = f
            self.changed.emit()

    @Slot(str)
    def setGroup(self, g):
        self._group = g
        self.changed.emit()

    @Slot(str)
    def sortBy(self, key):
        if key not in SORTS_FOR[self._mode]:
            return
        if key == self._sort:
            self._desc = not self._desc
        else:
            self._sort, self._desc = key, SORTS[key][1]
        self.changed.emit()

    @Slot(int)
    def select(self, rec):
        if rec != self._sel:
            self._sel = rec
            self.selChanged.emit()

    @Slot(int)
    def openPlayer(self, rec):
        self.b.showPlayer(rec)
