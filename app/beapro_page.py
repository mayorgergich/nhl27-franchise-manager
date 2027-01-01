"""BE A PRO: the pages of a Be a Pro save (BeAPro<n>). It only reads the saves; app/pro_edit.py writes them.

HOME is the property `home`: banner, next trait point, line and form, the week's energy, ratings about to rise. The pages
behind it have one property each: pro (who he is, his ratings with their EXP), adv (which trait node next, plans), conv
(conversation tones and talks), line (line bands, grades) and energyPlan (the week's energy and Health, X-Factor prices)."""
from __future__ import annotations

import threading
import traceback
import types
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from nhl27core import media as MD
from nhl27core import palette, store
from nhl27core import ratings as R
from nhl27core.beapro import advisor, career, convo, edit, energy, folder, guide, lines, onice, save, traits
from nhl27core.beapro.data import SHORT, load
from nhl27core.franchise import FranchiseSave

from . import backdrop

UNVERIFIED = "From the game's code and tables; not yet proven in a played game"
UNTRIED = {"D": ("NOT TRIED WITH DEFENSEMEN YET", "defenseman"), "G": ("NOT TRIED WITH GOALIES YET", "goalie")}
UNKNOWN_TYPE = ("TYPE NOT KNOWN", "This pro's player type is new to the app. The trait points and the EXP to the next rating need it.")
UNTRIED_TIP = "Read by the same rules as a forward's save, but no {}'s save has been tried yet. Compare the numbers with the game."
CURVE_NAME = {0: "FLAT", 1: "CHEAP", 2: "MID", 3: "STEEP"}
CURVE_TIP = {0: "Curve 0: about 1,000 EXP per point at every rating",
             1: "Curve 1: the cheapest from 70 up (about 760-860 EXP per point at 70-90)",
             2: "Curve 2: 330 → 1,460 EXP per point",
             3: "Curve 3: cheap early, dear above 75 (about 1,020 / 1,534 / 2,422 EXP per point at 70-80 / 80-90 / 90-99)"}
USE_COST = 3            # energy per training use: 12 energy gave exactly 1 point in a played career (4 uses a point)
WINDOW, FORM_BAR = 8, 65   # a line move is judged on the average form of 8 games at a level, against 65
FORM_TIP = ("Form score per game, 0-100, from the save. The coach judges a line move or call-up on the average of 8 games at one "
            "level: 65 to pass, 75 after a confident answer, 70 to make the team.")
LEVELS = {7: "PRESEASON", 44: "WORLD JUNIORS", 45: "WORLD JUNIORS"}
TYPES = {0: "REGULAR SEASON", 9: "PRESEASON", 6: "WORLD JUNIORS", 7: "WORLD JUNIORS"}
GOAL_NAME = {"line": ("LINE UP  ·  CALL-UP", "Judged when 8 games at this level are played, on their average form.\n65 after a modest answer (Humble, Influential), 75 after Swagger."),
             "challenge": ("PERFORMANCE CHALLENGE", "The coach's challenge: the average form of 20 games at this level, against 65."),
             "team": "The GM's preseason test. Under 70 he is sent down."}
CHECKS = {"energy": ("ENERGY", "benergy", "12 energy in training make 1 point. The bar holds 12 and gains 6 every Monday; what does not fit is lost."),
          "tp": ("TRAIT POINTS", "bskill", "A trait point works from the day it is spent."),
          "xfp": ("X-FACTOR POINTS", "benergy", "What the points in the bank can buy."),
          "health": ("HEALTH", "benergy", "Low Health takes EXP from the six physical ratings."),
          "goal": ("COACH'S GOAL", "bcareer", "Games at this level so far, of the games the goal is judged on. A long sim can pass over them.")}
TONE_COLOR = {"HUMBLE": "#5AC8FA", "SWAGGER": "#FF8A3D", "LEADER": "#FFD24A", "INFLUENTIAL": "#B48CFF",
              "CONFIDENT": "#3DDC5A"}
BUDGETS = [3, 6, 10, 20, 40]


def _fmt_int(v) -> str:
    return f"{v:,}" if isinstance(v, int) else str(v)


def _date_text(iso: str) -> str:
    import datetime
    try:
        d = datetime.date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d.strftime('%B').upper()} {d.day}, {d.year}"


def _day(iso: str) -> str:
    import datetime
    d = datetime.date.fromisoformat(iso)
    return f"{d.strftime('%b').upper()} {d.day}"


def _named(text: str, name: str = "[name]") -> str:
    """The game fills in a player's name at %1s: the pro's in what others say to him, a teammate's in an answer."""
    return text.replace("%1s", name)


def _months(a: str, b: str) -> list[dict]:
    """Month starts between two dates, thinned to at most eight, for a time axis."""
    import datetime
    x, y = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
    out, m = [], x.replace(day=1)
    while m <= y:
        if m >= x:
            out.append(m)
        m = (m + datetime.timedelta(days=32)).replace(day=1)
    keep = out[::-(-len(out) // 8) or 1]
    return [{"t": (m - x).days / max(1, (y - x).days), "text": m.strftime("%b").upper() + (f" {m.year}" if m.month == 1 or i == 0 else "")} for i, m in enumerate(keep)]


def _logo(t: dict | None) -> str:
    return MD.club_mark(types.SimpleNamespace(full_name=t["fullName"], abbr=t["abbr"], primary=t["primary"], secondary=t["secondary"])) if t else ""


def _club(t: dict | None) -> str:
    return (t or {}).get("name", "").upper().replace(" - MENS JUNIORS", " MEN'S JUNIORS")


def _stage(n: int) -> str:
    return "BEFORE PRO PLAY" if n < 0 else f"PRO SEASON {n + 1}"


def _height(inches: int) -> str:
    return f"{inches // 12}'{inches % 12}\""


class BeAProBoard(QObject):
    changed = Signal()
    loadedChanged = Signal()
    _loaded = Signal(object)
    _pastRead = Signal(str)

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self.save_dir = Path(backend.save_dir)
        self._home = Path(backend.home.root)
        self.state_path = Path(backend.home.root) / "beapro" / "state.json"
        self.loaded = False
        self._busy = False
        self._error = ""
        self._slots: list[dict] = []
        self._slot = ""
        self.edit_source = None                                  # {slot, hash, pro (edit.Pro) | None, why} for the EDIT page
        self._pro = None
        self._pal = palette.team_palette(palette.NEUTRAL["primary"], palette.NEUTRAL["secondary"])
        self._bg = ""
        self._sig = None
        self._disk_changed = False
        self._budget = 6
        self._speaker = "Coach"
        self._talk = None
        self._alloc = {"skill": 2, "xfactor": 0, "health": 0, "brand": 0, "management": 0, "teammate": 0}
        self._weeks = 4
        self._trades = 0
        self._pages = {}
        self._days = []                                          # the career's recorded days up to the open save
        self._reading = False                                    # the other saves of this career are being read
        self._loaded.connect(self._on_loaded)
        self._pastRead.connect(self._on_past)
        self.poll = QTimer(self)
        self.poll.setInterval(4000)
        self.poll.timeout.connect(self._check_disk)

    # ------------------------------------------------------------------ loading
    @Slot()
    def refresh(self):
        self.load(self._slot or None)

    @Slot(str)
    def setSlot(self, label: str):
        slot = label.split(" ")[0]
        if slot != self._slot:
            self.load(slot)

    def load(self, slot: str | None = None):
        if self._busy:
            return
        self._busy = True
        self.changed.emit()
        threading.Thread(target=self._worker, args=(slot,), daemon=True).start()

    def _worker(self, slot):
        out = {}
        try:
            slots = save.list_slots(self.save_dir)
            out["slots"] = slots
            want = slot if slot in {s["slot"] for s in slots} else (
                self._read_state().get("slot") if self._read_state().get("slot") in {s["slot"] for s in slots}
                else save.default_slot(slots))
            if not want:
                raise FileNotFoundError(f"NO BE A PRO SAVES IN  {self.save_dir}")
            out["slot"] = want
            h = store.slot_hash(self.save_dir / want)
            fs = FranchiseSave(self.save_dir / want)
            pro = save.read_pro(self.save_dir / want, fs)
            out["pro"] = pro
            out["edit"] = {"slot": want, "hash": h, "pro": None, "why": ""}
            try:
                out["edit"]["pro"] = edit.open_pro(fs)
            except (edit.EditError, KeyError) as e:              # KeyError: a player type this app does not know
                out["edit"]["why"] = str(e) if isinstance(e, edit.EditError) else "this pro's player type is not known"
            career.record(self._home, pro, self._mtime(want))
            out["days"] = career.past(self._home, pro)
            t = pro["teams"]["current"] or pro["teams"]["orgC"]
            prim = f"#{t['primary']:06X}" if t else palette.NEUTRAL["primary"]
            sec = f"#{t['secondary']:06X}" if t else palette.NEUTRAL["secondary"]
            out["pal"] = palette.team_palette(prim, sec)
            try:
                out["bg"] = str(backdrop.backdrop(prim, sec))
            except Exception:                                    # noqa: BLE001
                out["bg"] = ""
            out["sig"] = self._disk_sig(want)
        except Exception as e:                                   # noqa: BLE001
            out["error"] = str(e)
            out["trace"] = traceback.format_exc()
        self._loaded.emit(out)

    def _read_state(self) -> dict:
        import json
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _write_state(self, **kw):
        import json
        d = self._read_state()
        d.update(kw)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(self.state_path)

    @Slot(object)
    def _on_loaded(self, out):
        self._busy = False
        self._slots = out.get("slots", self._slots)
        if "error" in out:
            self._error = out["error"]
            if self._slots:                                      # an empty folder is no fault
                print(out.get("trace", ""), flush=True)
        else:
            self._error = ""
            self._slot, self._pro, self.edit_source = out["slot"], out["pro"], out["edit"]
            self._pal = out["pal"]
            self._bg = QUrl.fromLocalFile(out["bg"]).toString() if out["bg"] else ""
            self._sig = out["sig"]
            self._disk_changed = False
            self._talk = None
            self._days = out["days"]
            self._write_state(slot=self._slot)
            self._build()
            self.poll.start()
            self._read_past()
        self.loaded = True
        self.changed.emit()
        self.loadedChanged.emit()

    def _mtime(self, slot) -> float:
        return (self.save_dir / slot / "DATA").stat().st_mtime

    # ------------------------------------------------------------------ the career's other saves
    def _read_past(self):
        """Record this pro's other saves (the game's backups too) in the background; one that is recorded already is not read."""
        pro, slots = self._pro, list(self._slots)
        name = [pro["player"][k].casefold() for k in ("first", "last")]
        have = career.known(self._home, pro)

        def todo(s):
            m = s["meta"]
            y = str(m.get("SeasonYear", ""))
            day = f"{y[:4]}-{y[4:6]}-{y[6:8]}"
            return s["slot"] != pro["slot"] and [str(m.get(k, "")).casefold() for k in ("PlayerFirstName", "PlayerLastName")] == name \
                and have.get(day, -1) < s["mtime"]
        rest = [s["slot"] for s in slots if todo(s)]
        if not rest or self._reading:
            return
        self._reading = True
        self.changed.emit()

        def work():
            for slot in rest:
                try:
                    career.record(self._home, save.read_pro(self.save_dir / slot), self._mtime(slot))
                except Exception:                                # noqa: BLE001  (a save the game is writing right now)
                    traceback.print_exc()
            self._pastRead.emit(pro["slot"])
        threading.Thread(target=work, daemon=True).start()

    @Slot(str)
    def _on_past(self, slot):
        self._reading = False
        if self._pro:
            self._days = career.past(self._home, self._pro)
            self._pages.update(career=self._page_career(self._pro), sim=self._page_sim(self._pro))
        self.changed.emit()
        if self._pro and slot != self._pro["slot"]:               # another save was opened meanwhile
            self._read_past()

    def _disk_sig(self, slot):
        try:
            p = self.save_dir / slot / "DATA"
            st = p.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _check_disk(self):
        if self._slot and not self._busy:
            ch = self._disk_sig(self._slot) != self._sig
            if ch != self._disk_changed:
                self._disk_changed = ch
                self.changed.emit()

    # ------------------------------------------------------------------ page data
    def _build(self):
        p = self._pro
        self._pages = {"pro": self._page_pro(p), "adv": self._page_adv(p), "conv": self._page_conv(p),
                       "line": self._page_line(p), "energy": self._page_energy(),
                       "sim": self._page_sim(p), "career": self._page_career(p)}
        self._pages["home"] = self._page_home(p)

    def _owned(self) -> set:
        return set(self._pro["logic"]["nodes"]) if self._pro else set()

    def _page_pro(self, p) -> dict:
        key = p["archetype"]["key"] if p["archetype"] else None
        rows = []
        for r in p["ratings"]:
            if r["attr"] == 0:
                rows.append({"name": "OVERALL", "base": r["start"], "live": r["live"],
                             "proj": p["player"]["overallProj"], "exp": "", "next": "", "cost": "", "prog": -1,
                             "curve": "", "curveTip": "", "delta": r["live"] - r["start"],
                             "overall": True})
                continue
            rows.append({"name": SHORT[r["name"]], "base": r["start"], "live": r["live"], "proj": r["proj"],
                         "exp": _fmt_int(r["exp"]), "next": _fmt_int(r["toNext"]) if r.get("toNext") is not None else "MAX" if "toNext" in r else "—",
                         "cost": _fmt_int(r["pointCost"]) if r.get("pointCost") else "—",
                         "prog": r["progress"] if r["progress"] is not None else 0,
                         "curve": CURVE_NAME.get(r.get("curve"), ""), "curveTip": CURVE_TIP.get(r.get("curve"), ""),
                         "identity": r.get("curve") == 1, "delta": r["live"] - r["start"], "overall": False})
        t, pl = p["teams"], p["player"]
        cats = [{"label": R.CAT_SHORT.get(code, code), "name": R.label(pl["kind"], code).upper(), "value": pl["categories"].get(code, 0)}
                for code, _ in R.CARD[pl["kind"]]]
        lg = p["logic"]
        return {
            "name": f"{pl['first']} {pl['last']}".upper(),
            "jersey": pl["jersey"], "pos": pl["pos"], "archetype": (p["archetype"] or {}).get("name", "").upper(),
            "archetypeTip": (p["archetype"] or {}).get("summary", ""),
            "age": pl["age"], "born": pl["born"], "height": _height(pl["heightIn"]),
            "overall": pl["overall"], "overallBase": p["ratings"][0]["start"],
            "team": _club(t["current"]), "teamAbbr": (t["current"] or {}).get("abbr", ""),
            "org": [o["name"].upper() for o in self._org(p)],
            "date": _date_text(p["date"]),
            "stage": _stage(lg["stage"]),
            "line": self._line_text(p),
            "slots": lines.line_state(p)["slots"], "injured": p["injured"],
            "tp": lg["tp"], "lastOverall": lg["lastOverall"], "expGained": lg["expGained"],
            "games": len(p["games"]), "seasons": len(lg["seasons"]), "feedback": p["feedback"]["used"],
            "draft": "UNDRAFTED" if pl["draftedBy"] == 255 else f"R{pl['draftRound']} #{pl['draftPick']}",
            "nodes": self._node_tags(p), "rows": rows, "cats": cats, "key": key,
            "stored": self._stored(p),
        }

    @staticmethod
    def _node_tags(p) -> list[dict]:
        """The trait nodes he owns: by name while they are few, then one tag per tree with the names in its tip."""
        tree = traits.tree(p["player"]["kind"] == "goalie")
        own = [(tree[n], traits.TONE_NODES.get(n, "")) for n in p["logic"]["nodes"] if n in tree]
        text = [(nd, tone, f"{traits.label(nd)} · {nd['tp']} TP") for nd, tone in own]
        opens = "Opens the {} answers in conversations"
        if len(own) <= 3:
            return [t for nd, tone, label in text
                    for t in [{"label": label, "tone": False, "tip": nd.get("desc", "")}] +
                    ([{"label": tone, "tone": True, "tip": opens.format(tone)}] if tone else [])]
        out = []
        for g in dict.fromkeys(nd["group"] for nd, _, _ in text):
            mine = [t for t in text if t[0]["group"] == g]
            tones = sorted({t[1] for t in mine if t[1]})
            out.append({"label": f"{g.upper()} {len(mine)} · {sum(t[0]['tp'] for t in mine)} TP", "tone": bool(tones),
                        "tip": "\n".join([t[2] for t in mine] + [opens.format(t) for t in tones])})
        return out

    @staticmethod
    def _org(p) -> list[dict]:
        """The NHL club that holds his rights and its farm club. Before the draft the save's two club bytes are only defaults."""
        cur = (p["teams"]["current"] or {}).get("league", "")
        if p["player"]["draftedBy"] == 255 and cur not in ("NHL", "AHL"):
            return []
        return [t for t in (p["teams"]["orgC"], p["teams"]["orgB"]) if t]

    @staticmethod
    def _line_text(p) -> str:
        cur = lines.line_state(p)["current"]
        return cur["name"] if cur else "—"

    @staticmethod
    def _xfactors(p) -> list[dict]:
        d = load("xfactors")
        return [{"name": d["names"].get(str(x["id"]), "?"), "tier": x["tier"],
                 "tierName": energy.TIERS[x["tier"] - 1] if 1 <= x["tier"] <= 3 else "",
                 "tip": d["desc"].get(str(x["id"]), "")} for x in p["store"]["xfactors"]]

    def _stored(self, p) -> list[dict]:
        st = p["store"]
        out = [{"label": f"{x['name']} · {x['tierName']}", "tip": x["tip"]} for x in self._xfactors(p)]
        for k, label, unit in (("xfp", "X-FACTOR POINTS", ""), ("energy", "ENERGY", f" / {energy.rw()['energy']['max']}"), ("health", "HEALTH", " %")):
            if st[k] is not None:
                out.append({"label": f"{label} {st[k]}{unit}", "tip": ""})
        return out

    # ------------------------------------------------------------------ home
    def _page_home(self, p) -> dict:
        pl, st, t = p["player"], p["store"], p["teams"]
        club = t["current"] or t["orgC"]
        prim, sec = (f"#{club['primary']:06X}", f"#{club['secondary']:06X}") if club else (palette.NEUTRAL["primary"], palette.NEUTRAL["secondary"])
        start = p["ratings"][0]["start"]
        d = pl["overall"] - start
        rights = [{"logo": _logo(o), "abbr": o["abbr"], "name": o["name"].upper()} for o in self._org(p)]
        by = next((o["abbr"] for o in self._org(p) if o["league"] == "NHL"), "")
        facts = [["TRAIT POINTS", str(p["logic"]["tp"])], ["X-FACTOR POINTS", "—" if st["xfp"] is None else str(st["xfp"])],
                 ["LINE", self._line_text(p)],
                 ["DRAFT", "UNDRAFTED" if pl["draftedBy"] == 255 else f"R{pl['draftRound']} #{pl['draftPick']} {by}".strip()]]
        return {
            "first": pl["first"].upper(), "last": pl["last"].upper(), "jersey": pl["jersey"], "colors": palette.banner(prim, sec),
            "club": {"name": _club(club), "abbr": (club or {}).get("abbr", ""),
                     "logo": _logo(club), "badge": self._pal["badge"], "ring": self._pal["badgeRing"]},
            "bits": [x for x in (pl["pos"], (p["archetype"] or {}).get("name", "").upper(),
                                 f"AGE {pl['age']}" if pl["age"] else "", _height(pl["heightIn"])) if x],
            "ovr": pl["overall"], "start": start, "since": d, "injured": p["injured"], "facts": facts, "rights": rights,
            "xfactors": self._xfactors(p), "next": self._home_next(p), "close": self._home_close(p),
            "week": self._home_week(p), "line": self._home_line(p), "form": self._home_form(p)}

    def _home_next(self, p) -> list[dict]:
        """The three best trait nodes the pro can buy next, with what each does to its ratings' bars."""
        r = advisor.rank(p)["rating"][:3]
        prog = {x["name"]: x["progress"] or 0 for x in p["ratings"]}
        out = []
        for i, x in enumerate(r):
            bars = []
            for a in x["attrs"]:
                up = a["after"] > a["before"]
                have = prog[a["attr"]]
                bars.append({"name": SHORT[a["attr"]], "now": a["before"], "after": a["after"], "up": up, "have": have / 100,
                             "add": (100 - have if up else min(100 - have, a["expected"] * 100)) / 100,
                             "tip": f"+{a['exp']:,} EXP"})
            out.append({"label": x["label"], "group": x["group"].upper(), "tp": x["tp"], "perTp": f"{x['perTp']:.2f}", "best": i == 0,
                        "afford": x["affordable"], "bars": bars, "tip": x["desc"]})
        return out

    @staticmethod
    def _home_close(p) -> list[dict]:
        rows = [r for r in p["ratings"][1:] if r["progress"] is not None and r["live"] < 99 and r.get("toNext")]
        return [{"name": SHORT[r["name"]], "now": r["live"], "next": r["live"] + 1, "pct": r["progress"], "tip": f"{r['toNext']:,} EXP to go"}
                for r in sorted(rows, key=lambda r: (-r["progress"], r["toNext"]))]

    def _home_week(self, p) -> dict:
        import datetime
        e = energy.rw()["energy"]
        en, hp = p["store"]["energy"], p["store"]["health"]
        day = datetime.date.fromisoformat(p["date"]) if p["date"] else None
        out = {"has": en is not None and hp is not None, "energy": en or 0, "cap": e["max"], "health": hp or 0, "refill": "", "lost": 0}
        if not out["has"]:
            return out
        gain = energy.weekly_gain(hp)
        if day:
            left = 7 - day.weekday()                              # energy arrives on Mondays
            out["refill"] = f"+{gain} ON MON {_day((day + datetime.timedelta(days=left)).isoformat())}"
        out["lost"] = max(0, en + gain - e["max"])
        res = energy.plan_week(self._alloc, weeks=self._weeks, energy=en, health=hp, trades=self._trades, cost_per_use=USE_COST)
        out.update(weeks=self._weeks, tp=res["tp"], xfp=res["xfp"], penalty=energy.health_penalty(hp))
        return out

    def _home_line(self, p) -> dict:
        st = lines.line_state(p)
        nhl = [b for b in st["bands"] if not b["name"].startswith("AHL")]
        return {"name": st["current"]["name"] if st["current"] else "NO LINE", "pos": p["player"]["pos"] if st["current"] else "",
                "score": _fmt_int(st["score"]), "exact": st["exact"], "at": st["score"] / 10000,
                "next": st["next"], "below": st["below"],
                "bands": [{"name": b["name"], "lo": b["lo"] / 10000, "w": (min(b["hi"], st["nhlCut"] - 1 if b not in nhl else b["hi"]) - b["lo"] + 1) / 10000,
                           "on": b["current"]} for b in st["bands"]],
                "units": lines.units(p)}

    def _home_form(self, p) -> dict:
        """The games at the current level: the last ones as bars, the average the coach looks at."""
        run = save.level_run(p["games"])
        rows = [{"form": g["form"], "ok": g["form"] >= FORM_BAR, "in": i >= len(run) - WINDOW,
                 "tip": f"{_day(g['date'])} vs {(g['opp'] or {}).get('abbr', '?')}\n{g['form']} form  ·  {g['g']} G  {g['a']} A  "
                        f"{'+' if g['pm'] > 0 else ''}{g['pm']}  ·  {g['shots']} shots  ·  {g['toi'] // 60}:{g['toi'] % 60:02d}"}
                for i, g in enumerate(run)][-20:]
        last = [g["form"] for g in run[-WINDOW:]]
        lv = run[-1] if run else None
        lg = (lv["team"] or {}).get("league", "") if lv else ""
        return {"rows": rows, "n": len(run), "window": WINDOW, "bar": FORM_BAR, "avg": round(sum(last) / len(last)) if last else None,
                "level": LEVELS.get(lv["level"], lg if lg in ("NHL", "AHL") else "") if lv else "", "tip": FORM_TIP}

    # ------------------------------------------------------------------ career
    @staticmethod
    def _level(g: dict) -> str:
        """The kind of game: the level's name, or the club's league."""
        lg = (g["team"] or {}).get("league", "")
        return LEVELS.get(g["level"], lg if lg in ("NHL", "AHL") else "LEAGUE")

    def _goals(self, p) -> dict:
        g = guide.goals(p)
        rows = [{"name": GOAL_NAME[w["key"]][0], "tip": GOAL_NAME[w["key"]][1], "n": w["n"], "games": w["games"], "avg": w["avg"], "forms": w["forms"],
                 "bars": [dict(b, need=b["need"], good=b["status"] in ("PASSED", "ON TRACK"), bad=b["status"] in ("MISSED", "OUT OF REACH", "BEHIND"))
                          for b in w["bars"]]} for w in g["windows"]]
        pre = g["preseason"]
        if pre:
            rows.append({"name": "MAKE THE TEAM", "tip": GOAL_NAME["team"], "n": max(4, pre["games"]), "games": pre["games"], "avg": pre["avg"],
                         "forms": pre["forms"], "bars": [{"answer": "ANY", "bar": pre["bar"], "need": None, "status": pre["status"],
                                                          "good": pre["status"] in ("PASSED", "ON TRACK"), "bad": pre["status"] in ("MISSED", "BEHIND")}]})
        return {"rows": rows, "level": LEVELS.get(g["level"], "") if g["games"] else ""}

    def _page_career(self, p) -> dict:
        import datetime
        days, goalie = self._days or [career.day(p)], p["player"]["kind"] == "goalie"
        num = [datetime.date.fromisoformat(d["date"]).toordinal() for d in days]
        a, span = num[0], max(1, num[-1] - num[0])
        lo, hi = min(d["overall"] for d in days) - 1, max(d["overall"] for d in days) + 1
        step = 1 if hi - lo <= 6 else 2 if hi - lo <= 12 else 5
        lo, hi = lo - lo % step, hi + -hi % step
        pts = [{"t": (n - a) / span, "ovr": d["overall"], "date": _day(d["date"]),
                "tip": f"{_day(d['date'])}, {d['date'][:4]}  ·  {d['overall']} OVR" + (f"  ·  {d['health']}% HEALTH" if d["health"] is not None else "")}
               for n, d in zip(num, days)]
        said = [0]                                               # the points with their number written out: none too close to the next
        for i, q in enumerate(pts):
            if i and (q["ovr"] != pts[i - 1]["ovr"] or i == len(pts) - 1):
                if q["t"] - pts[said[-1]]["t"] < 0.05 and i == len(pts) - 1 and len(said) > 1:
                    said.pop()
                if q["t"] - pts[said[-1]]["t"] >= 0.05:
                    said.append(i)
        for i, q in enumerate(pts):                              # nor under the line up to the next
            nx = pts[i + 1] if i + 1 < len(pts) else None
            q["said"] = i in said and not (nx and nx["t"] - q["t"] < 0.03 and nx["ovr"] > q["ovr"])
        games = career.games(days)
        stays = sorted([(d["date"], 0, d["team"]) for d in days if d["team"]] + [(g["date"], 1, g["team"]) for g in games if g["team"]], key=lambda x: x[:2])
        clubs = []
        for date, _, t in stays:
            if not clubs or clubs[-1]["row"] != t["row"]:
                clubs.append({"row": t["row"], "t": min(1.0, max(0.0, (datetime.date.fromisoformat(date).toordinal() - a) / span)), "abbr": t["abbr"],
                              "logo": _logo(t), "name": _club(t)})
        by = {}
        for g in games:
            by.setdefault(((g["team"] or {}).get("row"), self._level(g) == "PRESEASON"), []).append(g["form"])
        rows, order = {}, {0: 1, 9: 0, 6: 2, 7: 2}
        for r in p["totals"]:                                    # the World Juniors' two rows are one line
            k = (r["year"], order.get(r["type"], 3), (r["team"] or {}).get("row", -1))
            c = rows.setdefault(k, {"team": r["team"], "year": r["year"], "type": r["type"]})
            for f, v in r.items():
                if f not in ("team", "year", "type", "tier"):
                    c[f] = c.get(f, 0) + v

        def line(r):
            f = by.get(((r["team"] or {}).get("row"), r["type"] == 9), [])
            toi = r["toi"] // max(1, r["gp"])
            cells = [r["gp"], r["w"], f"{r['ga'] * 3600 / max(1, r['toi']):.2f}", f"{(r['sa'] - r['ga']) / max(1, r['sa']):.3f}".lstrip("0")] if goalie else \
                [r["gp"], r["g"], r["a"], r["pts"], f"{r['pm']:+d}" if r["pm"] else "0", r["shots"], f"{toi // 60}:{toi % 60:02d}"]
            return {"logo": _logo(r["team"]), "abbr": (r["team"] or {}).get("abbr", ""), "club": _club(r["team"]),
                    "sub": f"{r['year']}-{(r['year'] + 1) % 100:02d}  ·  {TYPES.get(r['type'], 'PLAYOFFS')}", "cells": [str(c) for c in cells],
                    "form": str(round(sum(f) / len(f))) if f and len(f) == r["gp"] else "—"}
        years = len({g["date"][:4] for g in games}) > 1
        log = [{"date": _day(g["date"]) + (f", {g['date'][:4]}" if years else ""), "level": self._level(g), "opp": (g["opp"] or {}).get("abbr", "?"), "logo": _logo(g["opp"]),
                "tip": f"{_club(g['team'])} vs {_club(g['opp'])}", "g": g["g"], "a": g["a"], "pm": g["pm"], "shots": g["shots"],
                "toi": f"{g['toi'] // 60}:{g['toi'] % 60:02d}", "fo": f"{g['foWon']}/{g['foTaken']}" if g["foTaken"] else "—", "form": g["form"],
                "ok": g["form"] >= FORM_BAR} for g in reversed(games)]
        return {"points": pts, "lo": lo, "hi": hi, "step": step, "clubs": clubs, "months": _months(days[0]["date"], days[-1]["date"]),
                "goals": self._goals(p), "goalie": goalie, "bar": FORM_BAR, "saves": len(days), "games": log,
                "cols": ["GP", "W", "GAA", "SV%"] if goalie else ["GP", "G", "A", "P", "+/-", "S", "TOI"],
                "totals": [line(rows[k]) for k in sorted(rows, reverse=True)]}

    # ------------------------------------------------------------------ before a sim
    def _page_sim(self, p) -> dict:
        st, days = p["store"], self._days or [career.day(p)]
        out = {"has": st["energy"] is not None and st["health"] is not None and bool(p["date"])}
        if not out["has"]:
            return out
        e, h, d = st["energy"], st["health"], p["date"]
        g = guide.goals(p)
        fix = {"energy": f"TRAIN: {e // guide.TRAIN_COST} USES" if e >= guide.TRAIN_COST else "SPENT", "tp": "SPEND THEM" if p["logic"]["tp"] else "SPENT",
               "health": f"{guide.health(h)['energy']} ENERGY OR {guide.health(h)['days']} DAYS TO 100" if h < 90 else "GOOD",
               "goal": "GAME BY GAME" if g["inside"] else "NONE OPEN"}
        chk = []
        for c in guide.checklist(p, g):
            label, page, tip = CHECKS[c["key"]]
            text = fix.get(c["key"], "")
            if c["key"] == "xfp":
                text = "  ·  ".join(f"{b['name']} {b['cost']}" for b in c["buys"]) or "NOTHING TO BUY YET"
                tip += "".join(f"\n{b['name']}: {b['tier']}, {b['cost']} XFP" for b in c["buys"])
            chk.append({"label": label, "page": page, "tip": tip, "ok": c["ok"], "value": c["value"] or "—", "fix": text})
        safe = guide.safe_until(e, h, d)
        sims = [dict(guide.sim_loss(e, h, d, n), label=label) for label, n in guide.SPANS]
        games = career.games(days)
        gaps = [{"span": f"{_day(r['from'])} – {_day(r['to'])}", "came": r["came"], "points": r["points"], "rest": r["rest"]}
                for r in guide.stretches(days, games)]
        held = guide.held_back(p, days)
        hs = guide.health(h)
        out.update(energy=e, cap=guide.CAP, points=e // guide.PER_POINT, checks=chk, safe=_day(safe), safeDay="SUNDAY",
                   sims=[{"label": s["label"], "until": _day(s["until"]), "lost": s["lost"], "points": f"{s['points']:.1f}".removesuffix(".0")} for s in sims],
                   gaps=gaps[::-1], health=h, penalty=hs["penalty"],
                   held=[{"name": SHORT[r["attr"]], "live": r["live"], "full": r["full"], "held": r["held"],
                          "tip": f"{r['held']:,} EXP below his best at full Health" if r["held"] else ""} for r in held],
                   history=[{"date": _day(x["date"]), "health": x["health"]} for x in days if x["health"] is not None][-14:])
        return out

    def _page_adv(self, p) -> dict:
        r = advisor.rank(p)
        w = r["weights"]

        def row(x, i):
            attrs = []
            for a in x["attrs"]:
                badge, formula = onice.shape(a["attr"])
                attrs.append({"name": SHORT.get(a["attr"], a["attr"].upper()), "exp": f"+{a['exp']:,}",
                              "before": a["before"], "after": a["after"], "gain": a["exact"],
                              "value": f"{a['value']:.2f}", "shape": badge,
                              "shapeTip": formula, "weight": f"×{a['weight']:g}"})
            return {"rank": i + 1, "node": x["node"], "label": x["label"], "family": x["family"].upper(),
                    "group": x["group"].upper(), "tp": x["tp"], "attrs": attrs, "points": x["ratingPoints"],
                    "expected": f"{x['expected']:.2f}", "value": f"{x['value']:.2f}", "perTp": f"{x['perTp']:.2f}",
                    "affordable": x["affordable"], "tones": x["tones"], "toneTip": x["toneTip"],
                    "desc": x["desc"], "likeGate": x["likeGate"],
                    "toneColor": TONE_COLOR.get(x["tones"][0], "#B9B9C0") if x["tones"] else "",
                    "unlocks": len(x["unlocks"])}
        pl = advisor.plan(p, self._budget)
        steps = [{"label": s["label"], "tp": s["tp"], "value": f"{s['value']:.2f}",
                  "attrs": " · ".join(f"{SHORT.get(a['attr'], a['attr'].upper())} +{a['exp']:,}" for a in s["attrs"])}
                 for s in pl["steps"]]
        changed = [{"name": SHORT.get(c["attr"], c["attr"].upper()), "before": c["before"], "after": c["after"],
                    "exp": f"+{c['exp']:,}"} for c in pl["changed"]]
        wl = sorted(({"name": SHORT[a], "w": f"×{v:g}"} for a, v in w.items() if v != 1.0), key=lambda d: d["w"])
        return {"rating": [row(x, i) for i, x in enumerate(r["rating"])],
                "social": [row(x, i) for i, x in enumerate(r["social"])],
                "tp": p["logic"]["tp"], "budget": self._budget, "budgets": BUDGETS,
                "plan": {"steps": steps, "changed": changed, "spent": pl["spent"], "value": f"{pl['value']:.2f}"},
                "weights": wl, "archetype": (p["archetype"] or {}).get("name", "").upper(), "pos": p["player"]["pos"]}

    def _page_conv(self, p) -> dict:
        owned = self._owned()
        tones = []
        for t in convo.tones(owned):
            t = dict(t, color=TONE_COLOR[t["tone"]], lockText=" + ".join(t["lock"]))
            tones.append(t)
        last = p["player"]["last"].title() if p["player"]["last"].isupper() else p["player"]["last"]
        talks = [dict(t, line=_named(t["line"], last)) for t in convo.talks(self._speaker, owned)]
        if self._talk is None or self._talk not in {t["block"] for t in talks}:
            self._talk = talks[0]["block"] if talks else None
        sel = convo.talk(self._speaker, self._talk, owned) if self._talk is not None else None
        if sel:
            sel["line"] = _named(sel["line"], last)
            for a in sel["answers"]:
                a["text"] = _named(a["text"])
                a["color"] = TONE_COLOR.get(a["tone"], "#B9B9C0")
                a["when"] = {"": "", "?": "Offered only in some situations"}.get(a["when"], "Offered only to:\n" + a["when"].replace(" / ", "\n"))
        locks = [{"node": convo.NODE_NAME[n], "owned": n in owned, "answers": c}
                 for n, c in sorted(convo.lock_counts().items())]
        return {"tones": tones, "speakers": convo.speakers(), "speaker": self._speaker, "talks": talks,
                "sel": self._talk, "talk": sel, "locks": locks}

    def _page_line(self, p) -> dict:
        st = lines.line_state(p)
        span = 10000
        bands = [dict(b, w=(b["hi"] - b["lo"] + 1) / span) for b in st["bands"]]
        lg = (p["teams"]["current"] or {}).get("league", "")
        level = lg if lg in ("NHL", "AHL") else "CHL"                     # the game has three sets: NHL, AHL, junior
        rows = {"F": lines.targets(level), "D": lines.targets(level)[:3]}.get(st["kind"], [])        # a goalie has no line
        mods = [{"line": lines.NAMES[st["kind"]][i], "off": o, "def": d, "team": t} for i, (o, d, t) in enumerate(rows)]
        start = st["start"] or {}
        return {"bands": bands, "current": st["current"], "score": st["score"], "exact": st["exact"],
                "next": st["next"], "below": st["below"], "nhlCut": st["nhlCut"], "aboveCut": st["aboveCut"],
                "slots": st["slots"], "letters": lines.letters(), "mods": mods, "level": level if level != "CHL" else "JUNIOR", "goodGame": lines.GOOD_GAME_EXP,
                "starts": [{"label": "NEW PRO", "v": start.get("new")},
                           {"label": "AFTER CALL-UP", "v": start.get("up")},
                           {"label": "AFTER SEND-DOWN", "v": start.get("down")}],
                "kind": st["kind"], "games": len(p["games"]), "units": lines.units(p)}

    def _page_energy(self) -> dict:
        st = self._pro["store"] if self._pro else {}
        res = energy.plan_week(self._alloc, weeks=self._weeks, trades=self._trades, energy=st.get("energy"),
                               health=st.get("health"), cost_per_use=USE_COST)
        rw = energy.rw()
        acts = []
        for a in energy.ACTIVITIES:
            n = self._alloc.get(a, 0)
            eff = {"skill": "+25 PROGRESS / USE", "xfactor": "+25 PROGRESS / USE", "health": "+15 HEALTH / ENERGY",
                   "brand": "+6.5 / STEP", "management": "+6.5 / STEP", "teammate": "+6.5 / STEP"}[a]
            acts.append({"key": a, "label": energy.LABEL[a], "n": n, "effect": eff})
        en, mt = rw["energy"], rw["meter"]
        tiers = [{"lo": lo, "hi": hi, "penHi": energy.health_penalty(lo), "penLo": energy.health_penalty(hi)}
                 for lo, hi in zip(rw["tiers"]["lo"], rw["tiers"]["hi"])]
        meter_tiers = []
        edges = [v / 100 for v in mt["edges"]]
        for i, u in enumerate(mt["cost"]):
            meter_tiers.append({"lo": int(edges[i]), "hi": int(edges[i + 1]), "cost": u,
                                "decay": mt["decay"][i] / 100})
        tr = [{"uses": n, "points": energy.training(n)["points"]} for n in (4, 8, 12, 20, 40, 100)]
        return {"alloc": acts, "weeks": self._weeks, "trades": self._trades, "res": res,
                "perWeek": sum(self._alloc.get(a, 0) for a in ("skill", "xfactor", "health")),
                "now": {"energy": st.get("energy"), "health": st.get("health")}, "useCost": USE_COST,
                "rules": {"start": en["start"], "cap": en["max"], "health": en["startHealth"], "weekly": en["gainY"][-1],
                          "weeklyLow": en["gainY"][0], "trade": en["trade"], "daily": rw["daily"], "healthGain": en["healthGain"]},
                "healthTiers": tiers, "meterTiers": meter_tiers, "training": tr,
                "prices": energy.xfactor_prices(bool(self._pro) and self._pro["player"]["kind"] == "goalie")}

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        p = self._pro
        pal = self._pal
        d = {"ready": p is not None, "loading": self._busy, "error": self._error, "slot": self._slot,
             "slots": [f"{s['slot']}  ·  {s['title']}" + ("  ·  BACKUP" if s["backup"] or not folder.is_writable_slot(s["slot"]) else "") for s in self._slots],
             "slotLabel": next((f"{s['slot']}  ·  {s['title']}" + ("  ·  BACKUP" if s["backup"] or not folder.is_writable_slot(s["slot"]) else "")
                                for s in self._slots if s["slot"] == self._slot), self._slot),
             "accent": pal["accent"], "badge": pal["badge"], "badgeRing": pal["badgeRing"], "bg": self._bg,
             "diskChanged": self._disk_changed, "unverified": UNVERIFIED, "untried": "", "untriedTip": ""}
        if p:
            pl = p["player"]
            t = p["teams"]["current"] or {}
            tag, who = UNTRIED.get(lines.kind_of(pl["pos"]), ("", ""))
            tag, tip = (tag, UNTRIED_TIP.format(who) if tag else "") if p["archetype"] else UNKNOWN_TYPE
            d.update(untried=tag, untriedTip=tip)
            d.update(title=p["title"], name=f"{pl['first']} {pl['last']}".upper(), abbr=t.get("abbr", ""),
                     team=_club(t), date=self._pages["pro"]["date"], logo=_logo(t),
                     day=f"{_day(p['date'])}, {p['date'][:4]}" if p["date"] else "",
                     sub=" · ".join(v for v in (f"#{pl['jersey']}", pl["pos"], (p["archetype"] or {}).get("name", "").upper(), _club(t)) if v),
                     backup=p["backup"],
                     ticker=f"{pl['first']} {pl['last']}  ·  {pl['overall']} OVR  ·  "
                            f"{(p['archetype'] or {}).get('name', '').upper()}  ·  {self._line_text(p)}  ·  "
                            f"{p['logic']['tp']} TP  ·  {len(p['logic']['nodes'])} TRAIT NODE"
                            f"{'' if len(p['logic']['nodes']) == 1 else 'S'}  ·  {len(p['games'])} GAMES THIS SEASON")
        return d

    info = Property("QVariant", _get_info, notify=changed)
    home = Property("QVariant", lambda self: self._pages.get("home", {}), notify=changed)
    pro = Property("QVariant", lambda self: self._pages.get("pro", {}), notify=changed)
    adv = Property("QVariant", lambda self: self._pages.get("adv", {}), notify=changed)
    conv = Property("QVariant", lambda self: self._pages.get("conv", {}), notify=changed)
    line = Property("QVariant", lambda self: self._pages.get("line", {}), notify=changed)
    energyPlan = Property("QVariant", lambda self: self._pages.get("energy", {}), notify=changed)
    sim = Property("QVariant", lambda self: self._pages.get("sim", {}), notify=changed)
    career = Property("QVariant", lambda self: self._pages.get("career", {}), notify=changed)
    reading = Property(bool, lambda self: self._reading, notify=changed)

    # ------------------------------------------------------------------ actions
    @Slot(int)
    def setBudget(self, n: int):
        self._budget = max(1, int(n))
        if self._pro:
            self._pages["adv"] = self._page_adv(self._pro)
        self.changed.emit()

    @Slot(str)
    def setSpeaker(self, sp: str):
        self._speaker = sp
        self._talk = None
        if self._pro:
            self._pages["conv"] = self._page_conv(self._pro)
        self.changed.emit()

    @Slot(int)
    def selectTalk(self, block: int):
        self._talk = block
        if self._pro:
            self._pages["conv"] = self._page_conv(self._pro)
        self.changed.emit()

    def _replan(self):
        self._pages["energy"] = self._page_energy()
        if self._pro:                                              # HOME shows what the same plan earns
            self._pages["home"] = dict(self._pages["home"], week=self._home_week(self._pro))
        self.changed.emit()

    @Slot(str, int)
    def stepAlloc(self, key: str, delta: int):
        self._alloc[key] = max(0, min(12, self._alloc.get(key, 0) + int(delta)))
        self._replan()

    @Slot(int)
    def setWeeks(self, n: int):
        self._weeks = max(1, min(52, int(n)))
        self._replan()

    @Slot(int)
    def stepTrades(self, delta: int):
        self._trades = max(0, min(3, self._trades + int(delta)))
        self._replan()
