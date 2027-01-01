"""Trade builder screen backend (advice only: reads the loaded save, never writes).

Pick a partner club, click players and draft picks on both sides, keep salary on players you send, buy out your own
players in the same move; the result is the CPU's likely answer (decoded rule B, MEDIUM) for two needs scenarios, both
clubs' cap this season and the next two, and every rule the deal breaks (nhl27core.tradebuilder.scenario). Registered in QML as the singleton
`Trade` (module Nhl27). GAME VIEW with fog of war on (app/viewmode.py): overall and trade value as the club's pro
scouts report them (the report's stored trade worth, nhl27core.fog); the CPU's answer still uses the true values.
"""
from __future__ import annotations

import re

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import captools as CT
from nhl27core import fog as FOG
from nhl27core import frontoffice as fo
from nhl27core import media as MD
from nhl27core import offers as OF
from nhl27core import smart
from nhl27core import tacfit as TF
from nhl27core import txwrite as TX
from nhl27core import tradebuilder as TB
from nhl27core import tradeinterest as TI
from nhl27core import trades

from app.contracts import money


class TradeBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._needs: dict = {}          # (left club, partner) -> what the partner wants and gives
        self._memo: dict = {}           # what the page shows, worked out once per change
        self._save = None
        self._mine = None
        self._partner = None
        self._give: list[int] = []      # recs we send
        self._get: list[int] = []       # recs we ask for
        self._rows: dict = {}
        self._block: dict = {}
        self._mode = "build"            # build | offers (AI offers the club received)
        self._side_mode = {"mine": "nhl", "partner": "nhl"}     # nhl | farm | rights | picks | buyout (mine only)
        self._give_picks: list[int] = []      # pick codes we send
        self._get_picks: list[int] = []       # pick codes we ask for
        self._retain: dict[int, int] = {}     # rec -> % of the cap hit we keep on a player we send
        self._buyouts: list[int] = []         # our players bought out in the same move
        self._picks: dict = {}                # club -> owned picks (tradebuilder.owned_picks), cached per save
        self._buy_rows = None
        self._offers: list = []
        self._offer = 0
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load
        if getattr(backend, "view", None) is not None:
            backend.view.changed.connect(self._on_view)

    def _touch(self):
        """Something changed: forget what was worked out, then tell the page (in this order, or it shows the old values)."""
        self._memo.clear()
        self.changed.emit()

    def _on_view(self):
        self._rows = {}
        self._touch()

    def _fogged(self) -> bool:
        v = getattr(self.b, "view", None)
        return bool(v is not None and v.fogged)

    def _seen(self, p, true_v=None):
        """(overall text, value text, raw value or None) as the current view shows the player."""
        s = self._save
        if self._fogged():
            g = self.b.view.player(s, p)
            if g is not None:
                o, w = g["overall"], g.get("worth")
                ot = "?" if o["tag"] == 3 else f"{o['v']}{FOG.MARK[o['tag']]}"
                if w and w["tag"] != 3:
                    return ot, f"{trades.bar_percent(w['v'])} %{FOG.MARK[w['tag']]}", w["v"]
                return ot, "?", None
        v = true_v or trades.player_value(s, p)
        return str(fo.byte(s, p, 0x1C3)), f"{v['percent']} %", v["raw"]

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        t = s.controlled_team()
        self._own = t.row if t else 0          # the player's club (fit, offers)
        self._mine = self._own                 # the LEFT club of the builder (default: the player's; any club)
        self._block = smart.block_players(s)
        others = [i for i, _ in self._clubs() if i != self._mine]
        self._partner = others[0] if others else None
        self._give, self._get = [], []
        self._rows = {}
        self._reset_extras()
        self._side_mode = {"mine": "nhl", "partner": "nhl"}
        self._picks, self._buy_rows, self._needs = {}, None, {}
        try:
            self._offers = [o for o in OF.read_offers(s) if o["to"] == self._own]
        except Exception:                                     # noqa: BLE001 (never block a load over offers)
            self._offers = []
        self._offer = 0
        self._touch()

    def _clubs(self):
        s = self._save
        n = s.db.table("xLuM").cur_records if s else 0
        return [(i, s.teams[i]) for i in range(min(n, len(s.teams)))] if s else []

    def _org(self, club):
        """The club's NHL roster and AHL affiliate, best trade value first (cached per club)."""
        if club in self._rows:
            return self._rows[club]
        s = self._save
        sb = s.db.table("sbGR")
        aff = sb.get(club, "TxsC") - 1 if "TxsC" in sb.f else -1
        out = []
        for p in s.players:
            rights = fo.rights_club(s, p) == club          # unsigned RFA / draft pick whose rights the club holds
            if p.team_row not in (club, aff) and not rights:
                continue
            c = fo.contract(s, p)
            v = trades.player_value(s, p)
            ot, tt, sr = self._seen(p, v)
            fv = self._fit(p, club)
            out.append({"rec": p.rec, "name": p.name.upper(), "pos": p.pos, "age": p.age(s.date) or 0,
                        "fitLabel": fv["label"], "fitTip": fv["tip"], "fitText": fv["text"],
                        "face": MD.face_url(s, p), "ovr": ot, "ovrN": fo.byte(s, p, 0x1C3), "tv": tt, "raw": sr if sr is not None else -10 ** 6,
                        "hit": "UNSIGNED" if rights else money(c["capHit"]),
                        "rights": (fo.rights_kind(s, p) + " RIGHTS") if rights else "",
                        "years": 0 if rights else c["years"],
                        "league": "RIGHTS" if rights else ("NHL" if p.team_row == club else "AHL"),
                        "block": self._block.get(p.pid) == club})
        out.sort(key=lambda r: (-r["raw"], -r["ovrN"]))
        self._rows[club] = out
        return out

    def _fit(self, p, club) -> dict:
        """His tactics fit to YOUR coach (best line), for the partner's players; '?' in the game view while
        his style is not scouted. Your own players: nothing (their fit is on the Players and TALKS pages)."""
        own = getattr(self, "_own", self._mine)
        if club == own or own is None:
            return {"label": "", "tip": "", "text": ""}
        hidden = False
        if self._fogged():
            g = self.b.view.player(self._save, p)
            hidden = bool(g is not None and (g.get("style") or {}).get("tag") == 3)
        try:
            return TF.view(self._save, p, own, hidden)
        except Exception:                                     # noqa: BLE001
            return {"label": "", "tip": "", "text": ""}

    def _reset_extras(self):
        self._give_picks, self._get_picks, self._retain, self._buyouts = [], [], {}, []

    def _club_picks(self, club):
        if club not in self._picks:
            try:
                self._picks[club] = TB.owned_picks(self._save, club)
            except Exception:                                 # noqa: BLE001 (a club without pick data lists none)
                self._picks[club] = []
        return self._picks[club]

    def _pick_by_code(self, club, code):
        return next((x for x in self._club_picks(club) if x["code"] == code), None)

    @staticmethod
    def _pick_label(x):
        return f"{x['year']} · ROUND {x['round']}"

    def _pick_rows(self, club, picked):
        out = []
        for x in self._club_picks(club):
            out.append({"rec": x["code"], "kind": "pick", "name": self._pick_label(x),
                        "pos": (x["status"].upper() if x["ahead"] else f"RANK {x['rank']}"), "age": "", "ovr": "",
                        "tv": f"{trades.bar_percent(x['value'])} %", "hit": x["origAbbr"],
                        "years": "", "league": "NHL", "block": x["block"], "rights": "", "sel": x["code"] in picked})
        return out

    def _buyout_rows(self):
        """Our signed players with what buying each out would cost (captools.buyout), best saving first."""
        s = self._save
        if self._buy_rows is None:
            rows = []
            for r in self._org(self._mine):
                p = s.by_rec.get(r["rec"])
                if p is None or r["league"] == "RIGHTS":
                    continue
                b = CT.buyout(s, p, self._mine)
                if not b.get("possible"):
                    continue
                rows.append(dict(r, kind="buyout", tv=money(b["saving"]),
                                 hit=f"{money(b['payment'])} × {2 * b['years']}", years=b["years"],
                                 block=False, rights="", sortkey=b["saving"]))
            rows.sort(key=lambda x: -x["sortkey"])
            self._buy_rows = rows
        return [dict(r, sel=r["rec"] in self._buyouts) for r in self._buy_rows]

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        if self._save is None or self._partner is None:
            return {"ready": False}
        clubs = self._clubs()
        name = {i: t.full_name.upper() for i, t in clubs}
        left_own = self._mine == self._own
        return {"ready": True, "mine": name.get(self._mine, ""), "partner": name.get(self._partner, ""),
                "clubs": [name[i] for i, _ in clubs if i != self._mine], "mode": self._mode,
                "mineLogo": MD.club_mark(self._save.teams[self._mine]), "partnerLogo": MD.club_mark(self._save.teams[self._partner]),
                "leftClubs": [name[i] for i, _ in clubs], "leftOwn": left_own,
                "mineAbbr": self._save.teams[self._mine].abbr, "partnerAbbr": self._save.teams[self._partner].abbr,
                "offerCount": len(self._offers), "mineMode": self._side_mode["mine"],
                "partnerMode": self._side_mode["partner"],
                "mineItems": len(self._give) + len(self._give_picks), "partnerItems": len(self._get) + len(self._get_picks),
                "buyouts": len(self._buyouts)}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _side(self, club, picked):
        return [dict(r, sel=r["rec"] in picked) for r in self._org(club)] if self._save and club is not None else []

    @staticmethod
    def _group(rows, mode):
        """The list's group: the NHL roster, the farm team or the unsigned players."""
        want = {"nhl": "NHL", "farm": "AHL", "rights": "RIGHTS"}[mode]
        return [r for r in rows if r["league"] == want]

    def _get_table(self):
        return self._once("table", self._work_table)

    def _work_table(self):
        """The two offers as cards, with each side's value and cap hit, and the partner's verdict."""
        s = self._save
        if s is None or self._partner is None:
            return {}
        res = self._get_result()
        why = {(x["side"], x["name"]): x for x in (res.get("interest") or {}).get("rows", [])}

        def side(club, recs, codes, label):
            rows = {x["rec"]: x for x in self._org(club)}
            cards, value, hit = [], 0, 0.0
            for rec in recs:
                x, c = rows[rec], fo.contract(s, s.by_rec[rec])
                unsigned = x["league"] == "RIGHTS"
                value += max(0, x["raw"])
                hit += 0 if unsigned else c["capHit"]
                w = why.get((label, x["name"]), {})
                cards.append({"rec": rec, "pick": False, "face": x["face"], "name": x["name"],
                              "line": f"{x['pos']}  ·  {x['age']}  ·  {x['hit']}" + ("" if unsigned else f" × {x['years']}"),
                              "ovr": x["ovr"], "tv": x["tv"], "farm": x["league"] == "AHL", "good": bool(w.get("good")), "tag": w.get("verdict", ""),
                              "retain": self._retain.get(rec, 0), "canRetain": not unsigned and c["capHit"] > 0})
            for code in codes:
                x = self._pick_by_code(club, code)
                if x:
                    value += x["value"]
                    orig = next(t for _, t in self._clubs() if t.abbr == x["origAbbr"])
                    cards.append({"rec": code, "pick": True, "face": "", "logo": MD.club_mark(orig), "name": self._pick_label(x), "line": orig.full_name.upper(),
                                  "ovr": "", "tv": f"{trades.bar_percent(x['value'])} %", "farm": False, "good": False, "tag": "", "retain": 0, "canRetain": False})
            return {"cards": cards, "value": value, "hit": money(round(hit)) if hit else "$0", "room": TB.MAX_ITEMS - len(cards)}
        it = res.get("interest") or {}
        words = {1: "THEY WANT MONEY", 2: "NOT EVEN CLOSE", 3: "TOO FAR OFF", 4: "SWEETEN IT A LITTLE"}
        level = it.get("levelN")
        return {"mine": side(self._mine, self._give, self._give_picks, "THEY GET"),
                "partner": side(self._partner, self._get, self._get_picks, "THEY GIVE"),
                "verdict": "" if level is None else words.get(level, "THEY ACCEPT"), "accept": level is not None and level >= 5,
                "almost": level == 4, "near": bool(it.get("near"))}

    table = Property("QVariantMap", _get_table, notify=changed)

    def _get_mine_rows(self):
        m = self._side_mode["mine"]
        if self._save is None:
            return []
        if m == "picks":
            return self._pick_rows(self._mine, self._give_picks)
        if m == "buyout":
            return self._buyout_rows()
        return self._group(self._side(self._mine, self._give), m)

    def _get_partner_rows(self):
        if self._save is None or self._partner is None:
            return []
        if self._side_mode["partner"] == "picks":
            return self._pick_rows(self._partner, self._get_picks)
        return self._group(self._side(self._partner, self._get), self._side_mode["partner"])

    mineRows = Property("QVariantList", _get_mine_rows, notify=changed)
    partnerRows = Property("QVariantList", _get_partner_rows, notify=changed)

    def _once(self, key, work):
        if key not in self._memo:
            self._memo[key] = work()
        return self._memo[key]

    def _get_result(self):
        return self._once("result", self._work_result)

    def _work_result(self):
        s = self._save
        if s is None or not (self._give or self._get or self._give_picks or self._get_picks or self._buyouts):
            return {"empty": True}
        give = [s.by_rec[r] for r in self._give]
        get = [s.by_rec[r] for r in self._get]
        gp = [x for x in (self._pick_by_code(self._mine, c) for c in self._give_picks) if x]
        tp = [x for x in (self._pick_by_code(self._partner, c) for c in self._get_picks) if x]
        bo = [s.by_rec[r] for r in self._buyouts if r in s.by_rec]
        e = TB.scenario(s, self._mine, self._partner, give, get, gp, tp, self._retain, bo)
        seen = {p.rec: self._seen(p, e["values"][p.rec]) for p in give + get}
        fog = self._fogged()

        def pick_text(x):
            return (f"{self._pick_label(x)} ({x['origAbbr']}) · "
                    f"{trades.bar_percent(x['value'])} %")

        send = [{"rec": p.rec, "text": f"{p.name.upper()} ({seen[p.rec][1]})", "retain": self._retain.get(p.rec, 0),
                 "canRetain": p.team_row is not None and fo.contract(s, p)["capHit"] > 0} for p in give]
        get_txt = [f"{p.name.upper()} ({seen[p.rec][1]})" for p in get] + [pick_text(x) for x in tp]
        sent_v = sum(seen[p.rec][2] or 0 for p in give) + sum(x["value"] for x in gp)
        got_v = sum(seen[p.rec][2] or 0 for p in get) + sum(x["value"] for x in tp)
        out = {"empty": False, "send": send, "sendPicks": [pick_text(x) for x in gp],
               "get": " · ".join(get_txt) or "NOTHING",
               "buyouts": [f"BUY OUT {b['name']}: {money(b['payment'])} A SEASON FOR {b['years']} SEASONS · SAVES "
                           f"{money(b['saving'])} THIS SEASON" for b in e["buyouts"]],
               "values": ((f"SENT {sent_v} · ASKED {got_v} (SCOUTED)") if fog else
                          (f"SENT {e['sendRaw']} · ASKED {e['getRaw']}"
                           + (f" · {e['sendRaw'] * 100 // max(1, e['getRaw'])} %" if e["getRaw"] else ""))),
               "block": ("" if not (get or tp) else "ALL ON THEIR BLOCK" if e["onBlock"]
                         else "YOU ASK FOR A KEEPER: THEY WANT +15 % MORE")}
        if e["answers"]:
            a, n = e["answers"]["fill"], e["answers"]["neutral"]
            out["answers"] = [{"label": "IF YOUR SIDE FILLS THEIR WANTS", "text": a["text"].upper(), "ok": a["accepts"]},
                              {"label": "IF IT DOESN'T", "text": n["text"].upper(), "ok": n["accepts"]}]
        else:
            out["answers"] = []
            out["hint"] = "ADD PLAYERS OR PICKS ON BOTH SIDES TO SEE THEIR ANSWER"
        clubs = e["clubs"]
        mine, theirs = clubs["mine"], clubs["partner"]
        out["capHead"] = [f"{x['season']}-{(x['season'] + 1) % 100:02d}" + (f" · CAP {money(x['cap'])}" if x["cap"] else "")
                          for x in mine["seasons"]]
        out["capRows"] = [{"label": who, "cells": [{"text": f"{money(x['before'])} → {money(x['after'])}",
                                                    "over": x["cap"] is not None and x["after"] > x["cap"],
                                                    "up": x["after"] > x["before"]} for x in c["seasons"]]}
                          for who, c in (("YOU" if self._mine == self._own else mine["abbr"], mine), (theirs["abbr"], theirs))]
        out["capNote"] = ("COUNTED " + money(mine["counted"])
                          + (f" (INCL. {money(mine['fill'])} ROSTER FILL)" if mine["fill"] else ""))
        out["interest"] = self._interest(give, get, gp, tp)
        out["problems"] = [{"text": ("ILLEGAL: " if x["level"] == "illegal" else "CHECK: ") + x["text"],
                            "illegal": x["level"] == "illegal"} for x in e["problems"]]
        out["legal"] = e["legal"]
        return out

    result = Property("QVariantMap", _get_result, notify=changed)

    # ------------------------------------------------------------------ their interest
    def _interest(self, give, get, gp, tp) -> dict:
        """How the partner scores each piece and the whole package (nhl27core.tradeinterest: the game's code for the
        verdicts, interest % and rule-B level; player values are the manager's estimate)."""
        if not (give or gp) or not (get or tp):
            return {}
        try:
            r = TI.interest(self._save, self._partner, [p.pid for p in give] + [x["code"] for x in gp],
                            [p.pid for p in get] + [x["code"] for x in tp])
        except Exception as e:                               # noqa: BLE001 (shown, never blocks the builder)
            return {"error": f"{type(e).__name__}: {e}"}
        if r.get("level") is None:
            return {}
        lo, hi = r["window"]
        near = lo <= r["ratio"] <= hi + 100 and r["level"] not in (0, 8)
        rows = ([{"side": "THEY GET", "name": x["name"].upper(), "value": f"VALUE {x['value']}",
                  "verdict": x["verdict_name"].upper(), "why": x["why"].upper(), "good": x["verdict"] == 0}
                 for x in r["receives"]]
                + [{"side": "THEY GIVE", "name": x["name"].upper(), "value": f"VALUE {x['value']}",
                    "verdict": x["verdict_name"].upper(), "why": x["why"].upper(), "good": x["verdict"] == 0}
                   for x in r["gives"]])
        return {"line": (f"TAKING YOUR SIDE +{r['recv_interest']} % · GIVING THEIRS +{r['give_interest']} % · "
                         f"RATIO {r['ratio']} %"),
                "level": f"LEVEL {r['level']}: {r['label'].upper()}", "ok": r["level"] >= 5, "levelN": r["level"], "near": near,
                "window": (f"CHECK {r['expected']} ± {r['tolerance']}" + (" · NEAR A LEVEL EDGE" if near else "")),
                "rows": rows}

    def _get_needs(self):
        key = (self._mine, self._partner)
        if key not in self._needs:                            # slow to work out, and the same until the clubs change
            self._needs[key] = self._work_needs()
        return self._needs[key]

    def _work_needs(self):
        """The partner's trading block as the game stores it (ICxh, VERIFIED): wants, gives, the named assets with
        their CPU-to-CPU chance to move (in-sample chances, not predictions) and the players it keeps."""
        s = self._save
        if s is None or self._partner is None:
            return {}
        try:
            n = TI.club_needs(s, self._partner)
            mv = {(x["club"], x["id"]): x["p"] for x in TI.cpu_move_chances(s, self._mine)["likely_moves"]}
        except Exception as e:                               # noqa: BLE001
            return {"error": f"{type(e).__name__}: {e}"}
        assets = []
        for a in n["assets"]:
            pc = mv.get((self._partner, a["id"]))
            assets.append({"name": a["name"].upper(), "value": a["value"], "pick": a["pick"],
                           "move": f"{round(pc * 100)} %" if pc else ""})
        def plain(what):                                     # "top-4 D grp D age 17-30" -> "TOP-4 D AGE 17-30"
            return re.sub(r"\s+grp\s+\S+", "", what).upper()
        return {"wants": [plain(w["what"]) for w in n["wants"][:6]],
                "gives": [plain(g["what"]) for g in n["gives"][:6]],
                "assets": assets[:10],
                "core": ", ".join(c["name"].upper() for c in n["core"][:6])}

    needs = Property("QVariantMap", _get_needs, notify=changed)

    # ------------------------------------------------------------------ offers received
    def _asset_text(self, a, values=None):
        if a["kind"] == "pick":
            return a["text"]
        if a["kind"] != "player":
            return f"PLAYER #{a['pid']}"
        p = a["player"]
        c = fo.contract(self._save, p)
        tv = f", VALUE {self._seen(p, values[p.rec])[1]}" if values else ""
        return (f"{p.name.upper()} ({p.pos}, {p.age(self._save.date)}, {money(c['capHit'])} × {c['years']}"
                + (", " + "/".join(sorted({x['name'] for x in c['clauses']})) if c["clauses"] else "") + tv + ")")

    def _get_offer_list(self):
        s = self._save
        if s is None:
            return []
        return [{"i": i, "sel": i == self._offer, "from": s.teams[o["from"]].full_name.upper(),
                 "give": " · ".join(self._asset_text(a) for a in o["theyGive"]) or "NOTHING",
                 "ask": " · ".join(self._asset_text(a) for a in o["theyAsk"]) or "NOTHING",
                 "status": "WAITING FOR YOUR ANSWER" if o["status"] == 0 else f"STATUS {o['status']}"}
                for i, o in enumerate(self._offers)]

    offerList = Property("QVariantList", _get_offer_list, notify=changed)

    def _get_offer(self):
        s = self._save
        if s is None or not self._offers:
            return {"empty": True}
        o = self._offers[min(self._offer, len(self._offers) - 1)]
        a = OF.advise(s, o)
        c, t = a["capMine"], a["capTheirs"]
        picks = ""
        if a["picksIn"] or a["picksOut"]:
            fmt = lambda x: (f"{x['text']} ≈ {x['est']['value']}"  # noqa: E731
                             + (f" ({x['est']['low']}-{x['est']['high']})" if x["est"]["low"] != x["est"]["high"] else ""))
            picks = ("PICKS: YOU GET " + (", ".join(fmt(x) for x in a["picksIn"]) or "NONE") + "; YOU GIVE "
                     + (", ".join(fmt(x) for x in a["picksOut"]) or "NONE")
                     + ". PICK VALUES ARE THE GAME'S RULE; THE ORIGINAL CLUB'S STATUS IS ESTIMATED FROM ITS STANDINGS "
                     "(THE RANGE COVERS ALL FOUR).")
        get_t, give_t, note = a["getTotal"], a["giveTotal"], "(PLAYERS + PICKS)"
        if self._fogged():                    # players as the scouts see them; picks are public
            pv = lambda side: sum(self._seen(x["player"], a["values"][x["player"].rec])[2] or 0  # noqa: E731
                                  for x in side if x["kind"] == "player")
            get_t = pv(o["theyGive"]) + sum(x["est"]["value"] for x in a["picksIn"])
            give_t = pv(o["theyAsk"]) + sum(x["est"]["value"] for x in a["picksOut"])
            note = "(PLAYERS AS YOUR SCOUTS SEE THEM + PICKS)"
        diff = get_t - give_t
        return {"empty": False, "from": s.teams[o["from"]].full_name.upper(),
                "get": [self._asset_text(x, a["values"]) for x in o["theyGive"]],
                "give": [self._asset_text(x, a["values"]) for x in o["theyAsk"]],
                "values": (f"VALUE YOU GET {get_t} · YOU GIVE {give_t} {note} · "
                           + (f"YOU COME OUT {diff} AHEAD" if diff > 0 else f"YOU GIVE {-diff} MORE" if diff < 0
                              else "EVEN")),
                "picks": picks,
                "capMine": {"line": (f"YOU: {money(c['before'])} → {money(c['after'])}"
                                     + (f" + {money(c['fill'])} ROSTER FILL" if c["fill"] else "")
                                     + f" OF {money(c['cap'])}"), "ok": c["ok"]},
                "capTheirs": {"line": f"THEM: {money(t['before'])} → {money(t['after'])} OF {money(t['cap'])}",
                              "ok": t["ok"]}}

    offer = Property("QVariantMap", _get_offer, notify=changed)

    @Slot(str)
    def setMode(self, mode):
        if mode in ("build", "offers") and mode != self._mode:
            self._mode = mode
            self._touch()

    @Slot(int)
    def selectOffer(self, i):
        if 0 <= i < len(self._offers):
            self._offer = i
            self._touch()

    @Slot()
    def openOfferInBuilder(self):
        """Load the selected offer into the builder (to try a counter): partner = the proposer."""
        if not self._offers:
            return
        o = self._offers[min(self._offer, len(self._offers) - 1)]
        self._mine, self._partner = self._own, o["from"]          # the left side may show another club
        self._buy_rows, self._side_mode = None, {"mine": "nhl", "partner": "nhl"}
        self._reset_extras()
        self._give = [a["player"].rec for a in o["theyAsk"] if a["kind"] == "player"][:5]
        self._get = [a["player"].rec for a in o["theyGive"] if a["kind"] == "player"][:5]
        self._give_picks = [a["code"] for a in o["theyAsk"] if a["kind"] == "pick"
                            and self._pick_by_code(self._mine, a["code"])][:5 - len(self._give)]
        self._get_picks = [a["code"] for a in o["theyGive"] if a["kind"] == "pick"
                           and self._pick_by_code(self._partner, a["code"])][:5 - len(self._get)]
        self._mode = "build"
        self._touch()

    # ------------------------------------------------------------------ actions
    @Slot(str)
    def setPartner(self, name):
        for i, t in self._clubs():
            if t.full_name.upper() == name.upper() and i != self._mine:
                self._partner, self._get, self._get_picks = i, [], []
                self._touch()
                return

    def _spec(self) -> dict:
        """The trade for the backend's dialog and for the check."""
        picks = []
        for club, codes in ((self._mine, self._give_picks), (self._partner, self._get_picks)):
            for c in codes:
                x = self._pick_by_code(club, c)
                if x:
                    picks.append([x["year"], x["round"], x["orig"], club])
        return {"recsA": list(self._give), "recsB": list(self._get), "picks": picks}

    def _stops(self) -> list[str]:
        """Why this trade cannot be written into a save: the same check as before writing, run on every change."""
        return self._once("stops", self._work_stops)

    def _work_stops(self):
        s = self._save
        if fo.days_left(s) is None:
            return ["OFFSEASON TRADES"]
        if not (self._give or self._get or self._give_picks or self._get_picks or self._buyouts):
            return []
        out = []
        for club, recs in ((self._mine, self._give), (self._partner, self._get)):
            rows = {x["rec"]: x for x in self._org(club)}
            out += [f"{rows[r]['name']} {'IS ON THE FARM TEAM' if rows[r]['league'] == 'AHL' else 'IS UNSIGNED'}" for r in recs if rows[r]["league"] != "NHL"]
        if not self._give or not self._get:
            out.append("A PLAYER ON EACH SIDE IS NEEDED")
        if self._retain:
            out.append("KEPT SALARY")
        if self._buyouts:
            out.append("BUYOUTS")
        if not out:
            sp, by = self._spec(), s.by_rec
            got = TX.preflight(s, {"kind": "trade", "a": [by[r].pid for r in sp["recsA"]], "b": [by[r].pid for r in sp["recsB"]], "picks": [tuple(x) for x in sp["picks"]]})
            out = [str(x).upper() for x in got["reasons"]]
        return out

    stops = Property("QStringList", _stops, notify=changed)

    @Slot(str)
    def setLeft(self, name):
        """The builder's left club (default the player's): any NHL club, e.g. for a CPU <-> CPU trade to apply."""
        for i, t in self._clubs():
            if t.full_name.upper() == name.upper() and i != self._mine:
                self._mine = i
                self._give, self._get = [], []
                self._reset_extras()
                self._side_mode = {"mine": "nhl", "partner": "nhl"}
                self._buy_rows = None
                if self._partner == i:
                    others = [k for k, _ in self._clubs() if k != i]
                    self._partner = others[0] if others else None
                self._touch()
                return

    @Slot()
    def applyNewSlot(self):
        """Hand the current trade to the backend's 'trade -> new slot' dialog (txwrite checks and writes it)."""
        if self._save is None or self._partner is None:
            return
        if not self._stops():
            self.b.txTrade(self._spec())

    @Slot(int)
    def toggle(self, rec):
        s = self._save
        if s is None or rec not in s.by_rec:
            return
        mine = any(r["rec"] == rec for r in self._org(self._mine))
        side = self._give if mine else self._get
        picks = self._give_picks if mine else self._get_picks
        if rec in side:
            side.remove(rec)
            self._retain.pop(rec, None)
        elif len(side) + len(picks) < TB.MAX_ITEMS:  # the game's trade screen takes five items a side
            side.append(rec)
            if rec in self._buyouts:                 # a player is traded or bought out, not both
                self._buyouts.remove(rec)
        self._touch()

    @Slot(int, bool)
    def click(self, rec, partner):
        """A click in one of the two lists, by that list's mode."""
        mode = self._side_mode["partner" if partner else "mine"]
        if mode == "picks":
            self.togglePick(rec, partner)
        elif mode == "buyout" and not partner:
            self.toggleBuyout(rec)
        else:
            self.toggle(rec)

    @Slot(int, bool)
    def togglePick(self, code, partner):
        picks = self._get_picks if partner else self._give_picks
        players = self._get if partner else self._give
        if code in picks:
            picks.remove(code)
        elif len(picks) + len(players) < TB.MAX_ITEMS and self._pick_by_code(self._partner if partner else self._mine, code):
            picks.append(code)
        self._touch()

    @Slot(int)
    def toggleBuyout(self, rec):
        if rec in self._buyouts:
            self._buyouts.remove(rec)
        elif len(self._buyouts) < 3:
            self._buyouts.append(rec)
            if rec in self._give:
                self._give.remove(rec)
                self._retain.pop(rec, None)
        self._touch()

    @Slot(int, int)
    def setRetain(self, rec, pct):
        if rec in self._give:
            if pct > 0:
                self._retain[rec] = min(CT.RETAIN_MAX_PCT, int(pct))
            else:
                self._retain.pop(rec, None)
            self._touch()

    @Slot(str, str)
    def setSideMode(self, side, mode):
        if side in self._side_mode and mode in ("nhl", "farm", "rights", "picks", "buyout") and not (side == "partner" and mode == "buyout"):
            self._side_mode[side] = mode
            self._touch()

    @Slot()
    def clear(self):
        self._give, self._get = [], []
        self._reset_extras()
        self._touch()

    @Slot(int)
    def openPlayer(self, rec):
        self.b.showPlayer(rec)
