"""Draft board screen backend (advice only: reads the loaded save, never writes).

DraftBoard follows the main Backend: every time a slot is loaded it rebuilds the board in a worker thread
(nhl27core.frontoffice.board, ~2 s). Registered in QML as the singleton `Draft` (module Nhl27).
"""
from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import draftday as DD
from nhl27core import fog as FOG
from nhl27core import tacfit as TF
from nhl27core import frontoffice as fo
from nhl27core import growth as GR
from nhl27core import projection as PJ
from nhl27core import scouting as SCT

VAR_MARK = {4: "", 0: "±", 1: "±±", 2: "±±±", 3: "?"}   # the game's doubt: exact, small, medium, large, not scouted
BLOOM = {0: "very early", 1: "early", 2: "mid", 3: "late", 4: "very late"}   # hidden curve +0x1d4
CAT_NAMES = {"PSK": "Puck skills", "SEN": "Senses", "SHT": "Shooting", "DEF": "Defense", "SKT": "Skating",
             "PHY": "Physical", "REF": "Reflexes", "PCK": "Puck control", "ATH": "Athletic"}
SORTS = {   # key -> (row value, descending first)
    "board": (lambda r: r["boardRank"], False),
    "pick": (lambda r: r["drafted"]["pick"] if r["drafted"] else 999, False),
    "name": (lambda r: (r["last"], r["first"]), False),
    "age": (lambda r: r["draftAge"], False),
    "ht": (lambda r: r["heightIn"], True),
    "ovr": (lambda r: r["overall"], True),
    "ceil": (lambda r: r["ceiling"], True),
    "fcst": (lambda r: r["forecast"], True),
    "pot": (lambda r: (r["tier"], r["acc"]), False),
    "peak": (lambda r: r["peak"] if r["peak"] is not None else -1, True),
    "curve": (lambda r: r["curve"] if r["curve"] is not None else -99, True),
    "csr": (lambda r: r["csr"] if r["csr"] is not None else 9999, False),
    "true": (lambda r: r["trueRank"] if r["trueRank"] is not None else 9999, False),
    "gap": (lambda r: r["rankGap"] if r["rankGap"] is not None else -9999, True),
    "ai": (lambda r: r["aiRank"], False),
    # as-in-game view: the club's own scouting reports (unscouted players last)
    "scout": (lambda r: (r["report"] or {}).get("scoutRank") or 9999, False),
    "spot": (lambda r: ((r["report"] or {}).get("potTier", 99) if (r["report"] or {}).get("potTier", -1) >= 0 else 99,
                        (r["report"] or {}).get("potAcc", 9)), False),
    "eta": (lambda r: (r["report"] or {}).get("eta", 9), False),
    "gem": (lambda r: (r["report"] or {}).get("gemBust", -2), True),
    "reports": (lambda r: (r["report"] or {}).get("reports", 0), True),
    "style": (lambda r: (r["report"] or {}).get("style", 99) if (r["report"] or {}).get("styleVar", 3) != 3 else 99, False),
    "times": (lambda r: (r["report"] or {}).get("times", 0), True),
    "last": (lambda r: ((r["report"] or {}).get("last") or fo.datetime.date.min).toordinal(), True),
    "avail": (lambda r: r["available"], True),
    "fit": (lambda r: (r.get("fitv") or {}).get("value", -1), True),     # (game view: _refilter hides unscouted)
    # the draft-day table (nhl27core.draftday): can become, where the CPU takes him, steal, your first pick he's at
    "become": (lambda r: (-(r["become"] if r.get("become") is not None else -1), -(r.get("becomeHi") or -1)), False),
    "goes": (lambda r: r["goes"] if r.get("goes") is not None else 9999, False),
    "steal": (lambda r: -(r["steal"] if r.get("steal") is not None else -9999), False),
    "mine": (lambda r: (r.get("mineIdx", 99), -(r.get("become") or -1)), False),
}
FOCUS = ("all", "steals", "next")          # ALL · STEALS (goes after round 1, 32+ picks later than his talent) · AT MY NEXT PICK


class DraftBoard(QObject):
    changed = Signal()
    cardChanged = Signal()
    _ready = Signal(object)

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._model = None
        self._ai = None
        self._board: dict = {}
        self._state = "none"
        self._year = None
        self._my_pick = None
        self._group = "ALL"
        self._first_only = False
        self._side = "plan"            # right panel: plan (YOUR PICKS) | card | lottery
        self._focus = "all"             # draft-day table filter: FOCUS
        self._plan: list = []
        self._fog_on = False
        # "game" = as the game shows it (the club's scouting), "unlocked" = the truth; follows the manager-wide View
        self._view = "game" if getattr(backend, "view", None) is None or backend.view.game else "unlocked"
        self._sort = "csr"
        self._desc = False
        self._sel = -1
        self._rows: list = []
        self._gen = 0
        self._ready.connect(self._on_ready)
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load
        if getattr(backend, "view", None) is not None:
            backend.view.changed.connect(self._on_view)

    def _on_view(self):
        v = "game" if self.b.view.game else "unlocked"
        if v != self._view:
            self._view = v
            self._sort, self._desc = ("pick" if self._board.get("done") else self._default_sort()), False
            self._refilter()

    # ------------------------------------------------------------------ compute
    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save, self._model, self._year, self._my_pick, self._sel = s, None, None, None, -1
        self._compute()

    def _compute(self):
        s, year, pick = self._save, self._year, self._my_pick
        if s is None:
            return
        self._gen += 1
        gen = self._gen
        self._state = "loading"
        self.changed.emit()

        def work():
            try:
                if self._ai is None:
                    self._ai = fo.AiModel()
                model = self._model or fo.DevModel(s)
                bd = fo.board(s, year, my_pick=pick, model=model, ai=self._ai)
                out = {"gen": gen, "save": s, "model": model, "board": bd, "plan": self._draft_day(s, bd)}
            except Exception as e:                       # noqa: BLE001 (shown in the page)
                out = {"gen": gen, "save": s, "error": f"{type(e).__name__}: {e}"}
            self._ready.emit(out)
        threading.Thread(target=work, daemon=True).start()

    @Slot(object)
    def _on_ready(self, out):
        if out["gen"] != self._gen or out["save"] is not self._save:
            return
        if "error" in out:
            self._state, self._board = "error", {"error": out["error"]}
            self.changed.emit()
            return
        self._model = out["model"]
        self._board = out["board"]
        self._plan = out.get("plan") or []
        try:
            self._fog_on = bool(FOG.status(self._save)["on"])
        except Exception:                                # noqa: BLE001
            self._fog_on = False
        self._add_fit(self._board.get("rows", []))
        self._year, self._my_pick = self._board["year"], self._board["myPick"]
        if self._board["done"] and self._sort in ("board", "avail"):
            self._sort, self._desc = "pick", False
        elif not self._board["done"] and self._sort == "pick":
            self._sort, self._desc = self._default_sort(), False
        if self._view == "game" and self._sort == "csr" and not self._has_csr():
            self._sort, self._desc = "scout", False
        dd_keys = ("become", "goes", "steal", "mine")
        if self._dday() and self._sort not in dd_keys + ("name", "age", "pot", "fit", "ovr"):
            self._sort, self._desc = "become", False
        elif not self._dday() and self._sort in dd_keys:
            self._sort, self._desc = self._default_sort(), False
        if not self._plan and self._side == "plan":
            self._side = "card"
        self._state = "ready"
        self._refilter()

    @staticmethod
    def _draft_day(s, b) -> list:
        """Upcoming draft with the class's central-scouting list: each player's draft-day rank (where the CPU takes
        him), what he can become, his steal value and your first pick he's likely there at; the YOUR PICKS plan."""
        if b.get("done") or b.get("csrYear") != b.get("year"):
            return []
        ranks = DD.final_ranks(s)
        if not ranks:
            return []
        picks = [p["pick"] for p in b["picks"]]
        rows = [r for r in b["rows"] if r["pid"] in ranks]
        for r in rows:
            r["goes"] = ranks[r["pid"]]
            p = s.by_rec.get(r["rec"])
            cb = DD.can_become(s, p) if p is not None else None
            r["becomeLo"], r["become"], r["becomeHi"] = cb if cb else (None, None, None)
        order = sorted((r for r in rows if r["become"] is not None), key=lambda r: (-r["become"], -r["becomeHi"], r["goes"]))
        for i, r in enumerate(order):
            r["talentRank"] = i + 1
            r["steal"] = r["goes"] - r["talentRank"]
        for r in rows:
            r["onList"] = True
            r["mineIdx"], r["mineState"] = 99, "gone"
            for k, pk in enumerate(picks):
                a = DD.availability(r["goes"], pk)
                if a == "there" or (a == "maybe" and r["mineState"] == "gone"):
                    r["mineIdx"], r["mineState"] = k, a
                    if a == "there":
                        break
            r["minePick"] = picks[r["mineIdx"]] if r["mineIdx"] < len(picks) else None
        return DD.pick_plan(rows, picks)

    def _dday(self) -> bool:
        """The draft-day table: an upcoming draft with the CPU's list, in TRUE VALUES or a save without fog of war
        (the game then shows true potential)."""
        return bool(self._plan) and (self._view == "unlocked" or not self._fog_on)

    def _refilter(self):
        rows = self._board.get("rows", [])
        if self._dday():
            rows = [r for r in rows if r.get("onList")]
            if self._focus == "steals":
                rows = [r for r in rows if (r.get("steal") or 0) >= 32 and r["goes"] > 32]
            elif self._focus == "next":
                rows = [r for r in rows if r.get("mineIdx") == 0]
        if self._group != "ALL":
            rows = [r for r in rows if r["group"] == self._group]
        if self._first_only:
            rows = [r for r in rows if r["firstYear"]]
        fn, _ = SORTS.get(self._sort, SORTS["board"])
        if self._sort == "fit":
            fn = lambda r: self._fit_cell(r)["value"]                        # noqa: E731
        if self._view == "game" and not self._dday():        # ties by name: the hidden board order must not leak into the in-game view
            rows = sorted(rows, key=SORTS["name"][0])
        rows = sorted(rows, key=fn, reverse=self._desc)
        self._rows = rows
        if rows and self._sel not in {r["rec"] for r in rows}:
            self._sel = rows[0]["rec"]
        self.changed.emit()
        self.cardChanged.emit()

    def _add_fit(self, rows):
        """Each prospect's tactics fit to your coach (nhl27core.tacfit; prospects carry a style id +0x118 and
        adaptability +0x19E), at the line of your system he fits best."""
        s = self._save
        ct = s.controlled_team() if s else None
        club = ct.row if ct is not None and ct.row < 32 else None
        for r in rows:
            p = s.by_rec.get(r["rec"]) if s else None
            try:
                r["fitv"] = TF.view(s, p, club) if p is not None else TF.view(s, None, None)
            except Exception:                            # noqa: BLE001
                r["fitv"] = {"label": "", "value": -1, "text": "", "tip": ""}

    def _fit_cell(self, r) -> dict:
        """The game view shows a fit only once his style is scouted (report style with a known variance)."""
        f = r.get("fitv") or {"label": "", "value": -1, "text": "", "tip": ""}
        rp = r.get("report") or {}
        if self._view == "game" and f["label"] and not ("style" in rp and rp.get("styleVar") != 3):
            return {"label": "", "value": -1, "text": "?", "tip": TF.HIDDEN_TIP}
        return f

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        b = self._board
        if self._state != "ready":
            return {"state": self._state, "error": b.get("error", "")}
        nxt = next((x["year"] for x in b["years"] if not x["done"]), None)
        done = [d for d in b["years"] if d["done"]][-3:]                     # the three latest finished drafts
        years = [{"year": d["year"], "done": d["done"], "label": f"{d['year']} · {'DONE' if d['done'] else 'NEXT'}"}
                 for d in done + [d for d in b["years"] if d["year"] == nxt]]
        picks = [{"text": f"R{p['round']} #{p['pick']}" + (f" ({p['from']})" if p["from"] else ""), "final": p["final"]}
                 for p in b["picks"]]
        acc = ", ".join(f"{fo.acc_text(a)} {v:+.1f}" for a, v in sorted(b["accShift"].items()))
        return {"state": "ready", "year": b["year"], "done": b["done"], "years": years, "myPick": b["myPick"],
                "picks": picks, "picksFinal": all(p["final"] for p in b["picks"]) if b["picks"] else True,
                "note": b["note"], "complete": b["complete"], "count": len(self._rows), "total": len(b["rows"]),
                "firstYear": b["firstYear"], "group": self._group, "firstOnly": self._first_only,
                "sort": self._sort, "desc": self._desc, "aiRho": b["aiRho"], "accShift": acc,
                "csrYear": b.get("csrYear"), "view": self._view, "side": self._side,
                "lottery": self._lottery_view(b), "dday": self._dday(), "focus": self._focus,
                "plan": self._plan_view(),
                "scouted": sum(1 for r in b["rows"] if r["report"])}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_rows(self):
        out = []
        for r in self._rows:
            d = r["drafted"]
            out.append({"rec": r["rec"], "rank": r["boardRank"], "name": r["name"], "pos": r["pos"],
                        "age": f"{r['draftAge']:.1f}", "ht": r["height"], "ovr": r["overall"], "ceil": r["ceiling"],
                        "fcst": r["forecast"], "pot": r["potential"], "potOk": r["tierVerified"] and r["accVerified"],
                        "peak": "–" if r["peak"] is None else f"{r['peak']:.1f}",
                        "curve": r["curve"] or 0, "hasCurve": r["curve"] is not None, "ai": r["aiPick"] or 0, "aiRank": r["aiRank"], "avail": r["availText"],
                        "pick": d["pick"] if d else 0, "team": d["team"] if d else "", "first": r["firstYear"],
                        "hasCsr": r["csr"] is not None, "csr": r["csr"] or 0, "csrMove": r["csrMove"] or 0,
                        "trueRank": r["trueRank"] or 0, "gap": r["rankGap"] or 0, **self._game_cells(r),
                        "fitLabel": self._fit_cell(r)["label"], "fitTip": self._fit_cell(r)["tip"], **self._dday_cells(r)})
        return out

    @staticmethod
    def _dday_cells(r) -> dict:
        b = r.get("become")
        return {"become": b if b is not None else -1,
                "becomeRange": f"{r['becomeLo']}–{r['becomeHi']}" if b is not None and r["becomeLo"] != r["becomeHi"] else "",
                "goes": r.get("goes") or 0, "steal": r.get("steal") if r.get("steal") is not None else 0,
                "isSteal": (r.get("steal") or 0) >= 32 and (r.get("goes") or 0) > 32,
                "mine": f"#{r['minePick']}" if r.get("minePick") else "GONE", "mineState": r.get("mineState", "gone")}

    def _plan_view(self) -> list:
        def who(r):
            return {"rec": r["rec"], "name": r["name"].upper(), "pos": r["pos"], "become": r["become"],
                    "range": f"{r['becomeLo']}–{r['becomeHi']}", "goes": r["goes"], "pot": r["potential"].upper(),
                    "maybe": False}
        out = []
        for i, e in enumerate(self._plan):
            pk = next((p for p in self._board.get("picks", []) if p["pick"] == e["pick"]), {})
            t = e["target"]
            out.append({"label": f"R{pk.get('round', '?')} #{e['pick']}" + (f" ({pk['from']})" if pk.get("from") else ""),
                        "why": e["why"], "next": e["next"] or 0,
                        "target": dict(who(t), maybe=DD.availability(t["goes"], e["pick"]) == "maybe") if t else None,
                        "alts": [who(a) for a in e["alts"]]})
        return out

    rows = Property("QVariantList", _get_rows, notify=changed)

    def _get_card(self):
        r = next((x for x in self._rows if x["rec"] == self._sel), None)
        if r is None:
            return {}
        b, m = self._board, self._model
        g = {"F": "forwards", "D": "defencemen", "G": "goalies"}[r["group"]]
        shift = b["accShift"].get(r["acc"], 0.0)
        peak_text = ("No prime-age players with this label in the league." if r["peak"] is None else
                     f"Median overall at 25-31 of the {r['peakN']} {g} labelled {fo.tier_text(r['tier'], r['group'])} "
                     f"(middle half {r['peakLow']}-{r['peakHigh']})"
                     + (f", {shift:+.1f} for accuracy {fo.acc_text(r['acc'])}." if abs(shift) >= 0.05 else "."))
        one = {"forwards": "forward", "defencemen": "defenceman", "goalies": "goalie"}[g]
        curve_text = ("Too few players with this label at his age." if r["curve"] is None else
                      f"His {r['overall']} vs {r['curveBase']:.0f}, the median {fo.tier_text(r['tier'], r['group'])} {one} "
                      f"aged {r['age']} in your league.")
        if b["done"]:
            ai_text = ""
        elif r.get("goes"):
            ai_text = (f"The CPU takes him around #{r['goes']} (draft-day central scouting)"
                       + (f"; likely there at your #{r['minePick']}." if r.get("minePick") and r.get("mineState") == "there"
                          else f"; maybe there at your #{r['minePick']}." if r.get("minePick") else "; gone before your picks."))
        else:
            ai_text = (f"About the AI's #{r['aiRank']} choice"
                       + (f"; similar 2027 prospects went ~#{r['aiPick']}." if r["aiPick"] else
                          "; similar 2027 prospects mostly went undrafted.")
                       + f" At your #{b['myPick']}: {r['availText']} ({round(r['available'] * 100)}\u00a0% still there).")
        d = r["drafted"]
        return {"rec": r["rec"], "name": r["name"].upper(), "pos": r["pos"], "type": r["type"], "born": r["born"],
                "age": r["age"], "draftAge": f"{r['draftAge']:.1f}", "height": r["height"],
                "firstYear": r["firstYear"], "ovr": r["overall"], "proj": r["projected"], "fcst": r["forecast"],
                "ceil": r["ceiling"], "ceilGap": r["ceiling"] - r["overall"], "ceilNote": self._ceil_note(r),
                "pot": r["potential"], "potOk": r["tierVerified"] and r["accVerified"],
                "peak": "–" if r["peak"] is None else f"{r['peak']:.1f}",
                "peakRange": "" if r["peak"] is None else f"{r['peakLow']}-{r['peakHigh']}",
                "curve": r["curve"], "peakText": peak_text, "curveText": curve_text, "aiText": ai_text,
                "csrText": self._csr_text(r, b), "view": self._view, **self._dday_cells(r),
                "hasCsr": r["csr"] is not None, "csr": r["csr"] or 0, "csrMove": r["csrMove"] or 0,
                "trueRank": r["trueRank"] or 0, "gap": r["rankGap"] or 0,
                "trueSub": (f"CSR #{r['csr']}" if r["csr"] is not None else
                            "NO LIST YET" if b.get("csrYear") else ""),
                "growText": self._grow_text(r), "reportLines": self._report_lines(r), **self._game_cells(r),
                "skills": self._skill_cells(r), "group": r["group"],
                "avail": r["availText"], "done": b["done"],
                "drafted": (f"#{d['pick']} · ROUND {d['round']} · {d['teamName'].upper()}" if d else ""),
                "cats": [{"code": k, "name": CAT_NAMES.get(k, k), "v": v} for k, v in r["categories"].items()],
                "fitLabel": self._fit_cell(r)["label"], "fitText": self._fit_cell(r)["text"],
                "fitTip": self._fit_cell(r)["tip"]}

    card = Property("QVariantMap", _get_card, notify=cardChanged)

    def _lottery_view(self, b) -> dict:
        """The LOTTERY panel: the fixed lottery outlook and, before the draft, the first round if the season ended
        today (nhl27core.lottery)."""
        L = b.get("lottery") or {}
        if not L:
            return {}
        out = {"outlook": [{"year": o["year"], "text": "PRE-LOTTERY " + " AND ".join(f"#{w}" for w in o["winners"])
                            + " WIN THE TWO DRAWS"} for o in L.get("outlook", [])],
               "clubs": L.get("lotteryClubs", 16)}
        if L.get("after"):
            d = self._save.date if self._save else None
            off = d is not None and 6 <= d.month <= 9
            out["basis"] = ("BEFORE THE NEW SEASON: LAST SEASON'S FINAL STANDINGS" if off else
                            f"IF THE SEASON ENDED TODAY · {L.get('games', 0)} GP")
            out["rows"] = [{"pick": x["pick"], "club": x["club"], "mine": x["mine"],
                            "note": f"WON THE LOTTERY FROM #{x['moved']}" if x["moved"] and x["moved"] > x["pick"]
                            else (f"DROPPED FROM #{x['moved']}" if x["moved"] else "")} for x in L["after"]]
            mine = [p for p in b["picks"] if p["round"] == 1 and p.get("projected")]
            out["mine"] = (f"YOUR FIRST-ROUND PICK: #{mine[0]['pick']} (PROJECTED)" if mine else
                           "YOU HAVE NO FIRST-ROUND PICK IN THIS DRAFT" if not any(p["round"] == 1 for p in b["picks"])
                           else "")
        return out

    @staticmethod
    def _game_cells(r) -> dict:
        """The as-in-game values of one row: what the club's scouts reported, with the game's doubt marks."""
        rp = r["report"] or {}
        mark = lambda v: VAR_MARK.get(v, "")  # noqa: E731
        tier, acc = rp.get("potTier", -1), rp.get("potAcc", -1)
        if "potTier" not in rp:
            spot = "NOT SCOUTED" if not rp else "REPORT PENDING"
        elif tier < 0 or rp.get("potVar") == 3:
            spot = SCT.labels()["unknown"]
        else:                                  # the game's own label text (TXT_GROWTH_TIER_*), HIGH / MED / LOW
            spot = SCT.tier_label(tier, r["group"]) + (f" · {fo.acc_text(acc)}" if 0 <= acc <= 5 else "")
        gb = rp.get("gemBust", 0)
        last = rp.get("last")
        return {"scouted": bool(rp), "scoutRank": rp.get("scoutRank") or 0, "rankMark": mark(rp.get("rankVar")),
                "spot": spot.upper(), "spotScouted": "potTier" in rp and tier >= 0, "spotMark": mark(rp.get("potVar")),
                "eta": rp.get("eta", -1) if "eta" in rp else -1, "etaMark": mark(rp.get("etaVar")),
                "etaText": SCT.ETA_TEXT.get(rp.get("eta"), "") if "eta" in rp else "",
                "etaShort": SCT.ETA_SHORT.get(rp.get("eta"), "") if "eta" in rp else "",
                "gem": "GEM" if gb > 0 else "BUST" if gb < 0 else "", "gemMark": mark(rp.get("gemBustVar")) if gb else "",
                "reports": rp.get("reports", 0), "last": last.strftime("%b %d").upper() if last else "",
                "style": (SCT.style_text(rp["style"]).upper() if "style" in rp and rp.get("styleVar") != 3 else ""),
                "styleMark": mark(rp.get("styleVar")), "times": rp.get("times", 0),
                "spotWord": SCT.variance_text(rp.get("potVar")).upper() if "potVar" in rp else "",
                "etaWord": SCT.variance_text(rp.get("etaVar")).upper() if "etaVar" in rp else "",
                "gemWord": SCT.variance_text(rp.get("gemBustVar")).upper() if gb else "",
                "rankWord": SCT.variance_text(rp.get("rankVar")).upper() if "rankVar" in rp else ""}

    def _grow_text(self, r) -> str:
        """Unlocked: the hidden growth facts and the game's growth roll as a range (nhl27core.growth;
        next season = the projected copy, exact; later seasons p10-p90)."""
        if r["tier"] > 9 or r["acc"] > 5:
            return ""
        lo, hi = PJ.CEILING_BANDS[r["tier"]]
        band = PJ.ceiling_band(r["tier"], r["acc"])
        mod = r["ceilMod"]
        grow = f"Grows to {band + mod} at most (band {lo}-{hi}" + (f", modifier {mod}" if mod else "") + ")"
        bloom = BLOOM.get(r["curveType"], f"curve {r['curveType']}")
        nxt = f"next season {r['projected']}" if r["forecast"] else "no next-season target yet"
        p = self._save.by_rec.get(r["rec"]) if self._save else None
        out = GR.outlook(self._save, p, 3, 400) if p is not None else []
        if out and len(out) > 1:
            nxt = "next seasons " + " → ".join(
                [str(out[0]["p50"])] + [f"{o['p10']}-{o['p90']}" if o["p10"] != o["p90"] else str(o["p50"]) for o in out[1:]]) \
                + " (10-90 %)"
        eta = r["trueEta"]
        return (f"{grow}; {bloom} bloomer; {nxt}; NHL ETA {SCT.ETA_TEXT[eta].lower()} (overall {SCT.ETA_OVERALL[eta]} now).")

    @staticmethod
    def _report_lines(r) -> list:
        """Game view: the club's reports in the game's words (the game's labels)."""
        rp = r["report"]
        if not rp:
            return [["REPORT", "Not scouted by your club yet. Assign a scout in the game to see his reports here."]]
        who = rp.get("scoutName") or (f"scout #{rp['scout']}" if rp.get("scout") else "")
        lines = [["FILED", f"{rp['reports']} of 5 reports, scouted {rp.get('times', 0)} time"
                  + ("s" if rp.get("times", 0) != 1 else "")
                  + (f", last {rp['last'].strftime('%b %d %Y')}" if rp.get("last") else "")
                  + (f" by {who}" if who else "") + "."]]
        if "style" in rp:
            lines.append(["STYLE", f"{SCT.style_text(rp['style'])} ({SCT.variance_text(rp['styleVar'])})."
                          if rp["styleVar"] != 3 else "Unknown."])
        if "compVar" in rp:
            name = SCT.likeness(rp["comparison"])
            lines.append(["COMPARE", f"Plays like {name} ({SCT.variance_text(rp['compVar'])})."
                          if name and rp["compVar"] != 3 else "No NHL comparison found."])
        if "trait" in rp:
            t = SCT.trait_text(rp["trait"])
            lines.append(["CHARACTER", f"{t} ({SCT.variance_text(rp['traitVar'])})" if t and rp["traitVar"] != 3
                          else "Unknown."])
        return lines

    def _skill_cells(self, r) -> list:
        """Game view: the scouted skill grades 1-10 with their doubt (true values show the categories instead)."""
        rp = r["report"] or {}
        if self._view != "game" or "skills" not in rp:
            return []
        return [{"name": n, "v": g, "mark": VAR_MARK.get(v, ""), "word": SCT.variance_text(v)}
                for n, g, v in zip(SCT.labels()["skillNames"], rp["skills"], rp["skillVars"])]

    @staticmethod
    def _csr_text(r, b) -> str:
        """Central scouting rank, its last movement and the game's hidden true rank (nhl27core.scouting)."""
        if r["csr"] is None:
            if b.get("csrYear") and b["csrYear"] != b["year"]:
                return f"No {b['year']} list yet: the {b['csrYear']} list stays until the rollover."
            return ""
        mv = r["csrMove"]
        move = f" ({'▲' if mv > 0 else '▼'}{abs(mv)} at the last update)" if mv else ""
        gap = r["rankGap"]
        n = f"{abs(gap)} place{'s' if abs(gap) != 1 else ''}"
        verdict = ("exactly his true worth." if gap == 0 else
                   f"rated {n} below his true worth (the Gem direction)." if gap > 0 else
                   f"rated {n} above his true worth (the Bust direction).")
        return f"True rank #{r['trueRank']}; central scouting #{r['csr']}{move}: {verdict}"

    @staticmethod
    def _ceil_note(r) -> str:
        """Where the stored ceiling comes from (the game's rule)."""
        if r["age"] is not None and r["age"] > PJ.CEILING_MAX_AGE:
            return "= his overall (27+)"
        if r["tier"] > 9 or r["acc"] > 5:
            return ""
        lo, hi = PJ.CEILING_BANDS[r["tier"]]
        band = PJ.ceiling_band(r["tier"], r["acc"])
        if r["ceiling"] == band:
            return f"band {lo}-{hi}, {fo.acc_text(r['acc']).upper()} places it at {PJ.CEILING_PCT[r['acc']]} %"
        if r["ceiling"] == r["projected"] and r["projected"] > band:
            return "raised to his projected overall"
        if r["ceiling"] < band:
            return f"below his band {lo}-{hi}: lowered at a rollover"
        return f"band {lo}-{hi}"

    # ------------------------------------------------------------------ actions
    @Slot(int)
    def setYear(self, year):
        if year != self._year:
            self._year, self._my_pick, self._sel = year, None, -1
            self._compute()

    @Slot(int)
    def bumpPick(self, delta):
        if self._state != "ready" or self._board.get("done"):
            return
        pick = max(1, min(self._board.get("draftSize", 224), (self._my_pick or 1) + delta))
        if pick == self._my_pick:
            return
        self._my_pick = pick
        self._board["myPick"] = pick
        for r in self._board["rows"]:
            r["available"] = round(self._ai.available(r["aiScore"], pick), 2)
            r["availText"] = fo.avail_text(r["available"])
        self._refilter()

    @Slot(str)
    def setSide(self, side):
        """Right panel: the prospect card or the LOTTERY outlook."""
        if side in ("plan", "card", "lottery") and side != self._side:
            self._side = side
            self.changed.emit()

    @Slot()
    def toggleView(self):
        """GAME VIEW (the club's scouting, central scouting order) <-> TRUE VALUES (everything decoded, the board order):
        the manager-wide setting (app/viewmode.py)."""
        if getattr(self.b, "view", None) is not None:
            self.b.view.toggle()                              # -> _on_view
            return
        self._view = "unlocked" if self._view == "game" else "game"
        self._sort, self._desc = ("pick" if self._board.get("done") else self._default_sort()), False
        self._refilter()

    def _has_csr(self) -> bool:
        return any(r["csr"] is not None for r in self._board.get("rows", []))

    def _default_sort(self) -> str:
        if self._dday():
            return "become"
        if self._view == "unlocked":
            return "board"
        return "csr" if self._has_csr() else "scout"

    @Slot(str)
    def setFocus(self, f):
        if f in FOCUS and f != self._focus:
            self._focus = f
            self._refilter()

    @Slot(str)
    def setGroup(self, g):
        self._group = g
        self._refilter()

    @Slot()
    def toggleFirstYear(self):
        self._first_only = not self._first_only
        self._refilter()

    @Slot(str)
    def sortBy(self, key):
        if key not in SORTS:
            return
        if key == self._sort:
            self._desc = not self._desc
        else:
            self._sort, self._desc = key, SORTS[key][1]
        self._refilter()

    @Slot(int)
    def select(self, rec):
        if self._side == "plan":
            self._side = "card"
            self.changed.emit()
        if rec != self._sel:
            self._sel = rec
            self.cardChanged.emit()

    @Slot(int)
    def openPlayer(self, rec):
        self.b.showPlayer(rec)
