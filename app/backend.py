"""Python side of the manager window: loads a franchise slot, keeps the pending changes, recalculates overall and
categories live, and runs every save-folder operation through nhl27core.store (in a worker thread)."""
from __future__ import annotations

import datetime
import json
import os
import re
import threading
import time
import traceback
import unicodedata
from pathlib import Path

from PySide6.QtCore import (QAbstractListModel, QByteArray, QCoreApplication, QModelIndex,
                            QObject, QStandardPaths, QTimer, QUrl,
                            Property, Qt, Signal, Slot)
from PySide6.QtGui import QDesktopServices

from nhl27core import csvio, emulator, history, palette, projection as PJ, ratings as R, smart as SM, store
from nhl27core import media as MD  # noqa: E402  (logos and faces)
from nhl27core import retire as RT  # noqa: E402  (may retire)
from nhl27core import identity_edit as IE  # noqa: E402  (identity edits, proven in-game)
from nhl27core import fog as FOG, frontoffice as FO, gamesettings as GS, inseason as IS, roster as RO, tacfit as TF
from nhl27core import trades as T
from nhl27core import txwrite as TX
from nhl27core.drafts import Draft, draft_path, parked_drafts
from nhl27core.franchise import FranchiseSave, is_backup_pool, is_writable_slot
from nhl27core.identity import identity_of, same_people

from . import backdrop

CATS = {"skater": [c for c, _ in R.SKATER_CARD], "goalie": [c for c, _ in R.GOALIE_CARD]}
POS_FILTERS = ["SKATERS", "FORWARDS", "C", "LW", "RW", "D", "GOALIES"]
AGE_FILTERS = ["ALL", "23 OR UNDER", "24 TO 29", "30 AND OVER", "33 AND OVER"]
OVR_FILTERS = ["ALL", "90+", "85+", "80+", "75+", "70+", "UNDER 70"]
FIT_FILTERS = ["ALL", "GOOD", "OKAY", "POOR"]       # tactics fit to your coach (nhl27core.tacfit)
LEAGUE_FILTERS = ["ALL", "NHL", "AHL", "NO CLUB"]
PRESETS = ["overview", "ratings", "contract", "development", "watch", "retire"]   # column sets of the Players list
WATCH_ORDER = {"BREAKOUT": 3, "": 2, "STALLED": 1, "SLIDE": 0}       # breakout watch flags, best first
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUNE", "JULY", "AUG", "SEPT", "OCT", "NOV", "DEC"]


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def short_time(ts: float | str) -> str:
    if isinstance(ts, str):
        try:
            d = datetime.datetime.fromisoformat(ts)
        except ValueError:
            return ts
    else:
        d = datetime.datetime.fromtimestamp(ts)
    return f"{MONTHS[d.month - 1]} {d.day}  {d:%H:%M}"


def game_date(d: datetime.date | None) -> str:
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}" if d else ""


def abbr_of(team) -> str:
    return team.abbr if team else ""


def franchise_label(f: dict) -> str:
    """'MONTREAL CANADIENS · NAME · JUNE 24, 2027' from {team, gm, date}."""
    try:
        d = game_date(datetime.date.fromisoformat(f.get("date", "")))
    except ValueError:
        d = ""
    return " · ".join(x for x in ((f.get("team") or "").upper(), (f.get("gm") or "").upper(), d) if x)


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 'S'}"


# ==================================================================== list model
class PlayerModel(QAbstractListModel):
    KEYS = ["rec", "name", "pos", "type", "age", "ovr", "dOvr", "tv", "dTv", "form", "cats", "dCats", "pending", "team", "abbr",
            "league", "kind", "jersey", "teamColor", "locked", "rights", "capText", "yrs", "clause", "proj", "ceil", "tierText",
            "accText", "gv", "ovrShown", "tvShown", "catsShown", "tierShown", "accShown",     # gv..: GAME VIEW
            "fit", "fitLabel", "fitText", "fitHidden",                                        # tactics fit
            "fc", "fcGain", "fcFlag",                                                         # breakout watch
            "retire", "retireText"]                                                           # may retire

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self.recs: list[int] = []
        self._roles = {Qt.UserRole + 1 + i: k for i, k in enumerate(self.KEYS)}
        self._row_of: dict[int, int] = {}

    def roleNames(self):
        return {r: QByteArray(k.encode()) for r, k in self._roles.items()}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.recs)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.recs):
            return None
        key = self._roles.get(role)
        return self.b.rows[self.recs[index.row()]].get(key) if key else None

    def reset(self, recs):
        self.beginResetModel()
        self.recs = list(recs)
        self._row_of = {r: i for i, r in enumerate(self.recs)}
        self.endResetModel()

    def changed(self, rec):
        i = self._row_of.get(rec)
        if i is not None:
            ix = self.index(i, 0)
            self.dataChanged.emit(ix, ix)

    @Slot(int, result=int)
    def rowOf(self, rec):
        return self._row_of.get(rec, -1)

    @Slot(int, result=int)
    def recAt(self, row):
        return self.recs[row] if 0 <= row < len(self.recs) else -1


# ==================================================================== backend
class Backend(QObject):
    headerChanged = Signal()
    loadingChanged = Signal()
    statusChanged = Signal()
    filtersChanged = Signal()
    cardLayoutChanged = Signal()
    cardValuesChanged = Signal()
    dashboardChanged = Signal()
    reviewChanged = Signal()
    savesChanged = Signal()
    teamsChanged = Signal()
    applyChanged = Signal()
    txChanged = Signal()                # trades / signings written to a new slot (txwrite)
    toast = Signal(str, str)                # text, kind (info / ok / warn / error)
    navigate = Signal(str)
    _loaded = Signal(object)
    _refreshReady = Signal()
    _worked = Signal(object)
    _moversReady = Signal(object)
    pickerChanged = Signal()
    changesReady = Signal()             # roster alerts: what changed since the last snapshot
    _pickerReady = Signal(object)

    def __init__(self, save_dir: Path, home: store.Home, slot: str | None = None, picker: bool = False):
        super().__init__()
        self.home = home
        self.save_dir = Path(save_dir)
        self.folder = store.SaveFolder(home, self.save_dir, menu_ok=self._menu_ok)
        self._menu_confirmed = False            # APPLY TO SAVE: the player says NHL 27 sits at its main menu (per apply)
        self._watch = None                      # after an apply while NHL 27 runs: wait for the load
        self.want_slot = slot
        self.use_picker = picker                # start with the franchise picker (no slot opens until one is picked)
        self._picker: dict = {"state": "idle"}
        self._picker_gen = 0
        self.save: FranchiseSave | None = None
        self.slot = ""
        self.base_hash = ""
        self.draft: Draft | None = None
        self.franchise: dict = {}               # Home.franchise_now of the open slot: which franchise it holds
        self._parked: list[dict] = []           # drafts of this slot parked because they belong to another franchise
        self.conflicts: list[dict] = []
        self.rows: dict[int, dict] = {}
        self.view = None                        # app/viewmode.ViewMode, set by ViewMode itself
        self._rows_view = None                  # (save, fogged) the rows' GAME VIEW fields were built for
        self.problem: dict[int, str | None] = {}
        self.base_r: dict[int, dict] = {}
        self.base_c: dict[int, dict] = {}
        self.eff_c: dict[int, dict] = {}
        self._smart = None                                   # nhl27core.smart context of the loaded save
        self._fits: dict = {}                                # rec -> tactics fit to the controlled club's coach
        self._base_tv: dict[int, int] = {}                  # the save's own trade value per player (bar %)
        self.model = PlayerModel(self)
        self._loading = True
        self._loading_text = "READING THE SAVE FOLDER"
        self._error = ""
        self._busy = ""
        self._lock = emulator.LockState(False, None, [], [])
        self._disk_sig = None
        self._disk_changed = False
        self._team = None
        self._pal = palette.team_palette("#3A3A42", "#1A1A1E")
        self._bg = ""
        self._filters = {"search": "", "league": "NHL", "team": "", "pos": "SKATERS", "type": "ALL",
                         "age": "ALL", "ovr": "ALL", "fit": "ALL", "edited": False, "smart": "ALL", "sort": "ovr",
                         "desc": True}
        preset = home.settings().get("players_preset", "overview")
        self._filters["preset"] = preset if preset in PRESETS else "overview"
        self._sel = -1
        self._card_layout: dict = {}
        self._card_values: dict = {}
        self._dash: dict = {}
        self._movers: dict = {"state": "loading"}
        self._roster_changes: dict = {"state": "loading"}
        self._history: dict = {}
        self._saves_sel = ""
        self._teams_league = "NHL"
        self._team_sel = -1
        self._apply: dict = {"state": "idle"}
        self._tx: dict = {"state": "idle"}           # trade / signing -> new slot dialog (txwrite)
        self._txs: dict | None = None
        # default "progression" (keep progress): the game recomputes live ratings from the season-start and
        # projected copies as it sims, so an edit only lasts when those move with it (README, Save safety)
        self.mode = home.settings().get("edit_mode", "progression")
        if self.mode not in ("current", "progression"):
            self.mode = "progression"
        self._notices: list[str] = []
        self._loaded.connect(self._on_loaded)
        self._refreshReady.connect(self._do_refresh)
        self._worked.connect(self._on_worked)
        self._moversReady.connect(self._on_movers)
        self._pickerReady.connect(self._on_picker)
        self.poll = QTimer(self)
        self.poll.setInterval(2000)
        self.poll.timeout.connect(self._poll)

    # ------------------------------------------------------------------ start / load
    def start(self):
        self._poll(initial=True)
        self.poll.start()
        try:
            msgs = self.folder.recover()
        except Exception as e:                                   # noqa: BLE001
            msgs = [f"recovery check failed: {e}"]
        self._notices = msgs
        for m in msgs:
            self.toast.emit(m, "warn")
        try:
            self.folder.note_missing_slots()                     # a name that comes back = a new franchise
        except Exception:                                        # noqa: BLE001
            pass
        if self.use_picker and not self.want_slot:
            self.showPicker()                                    # the player picks; nothing is read or copied before
            return
        slots = store.list_slots(self.save_dir)
        franchises = [s for s in slots if s["group"] in ("franchise", "backup-pool")]
        want = self.want_slot or self.home.settings().get("last_slot")
        if want not in {s["slot"] for s in franchises}:
            mains = [s for s in franchises if s["group"] == "franchise"] or franchises
            want = max(mains, key=lambda s: s["mtime"])["slot"] if mains else None
        if not want:
            self._set_loading(False, "")
            self._error = f"no franchise saves in {self.save_dir}"
            self.headerChanged.emit()
            self.savesChanged.emit()
            self.navigate.emit("saves")
            return
        self.load_slot(want)

    def _set_loading(self, on, text=""):
        self._loading, self._loading_text = on, text
        self.loadingChanged.emit()

    def load_slot(self, slot: str, snapshot: bool = True, then=None):
        self._set_loading(True, f"LOADING {slot}")
        t = threading.Thread(target=self._load_worker, args=(slot, snapshot, then), daemon=True)
        t.start()

    def _load_worker(self, slot, snapshot, then):
        out = {"slot": slot, "then": then}
        try:
            slot_dir = self.save_dir / slot
            content = store.read_tree(slot_dir)
            out["hash"] = store.tree_hash(content)[0]
            out["franchise"] = self.home.franchise_now(slot_dir, content=content, h=out["hash"])
            if snapshot:
                out["snapshot"] = self.home.make_copy("snapshots", slot_dir, "open", content=content,
                                                      skip_if_same=True, franchise=out["franchise"])
            out["save"] = FranchiseSave(slot_dir)
            t = out["save"].controlled_team()
            fb = None if t else palette.fallback_for(out["save"].meta.get("TeamFullName", ""))
            prim = f"#{t.primary:06X}" if t else (fb or palette.NEUTRAL)["primary"]
            sec = f"#{t.secondary:06X}" if t else (fb or palette.NEUTRAL)["secondary"]
            out["bg"] = str(backdrop.backdrop(prim, sec))
            out["pal"] = palette.team_palette(prim, sec)
        except Exception as e:                                   # noqa: BLE001
            out["error"] = f"{slot}: {e}"
            out["trace"] = traceback.format_exc()
        self._loaded.emit(out)

    @Slot(object)
    def _on_loaded(self, out):
        if "error" in out:
            self._set_loading(False)
            self._error = out["error"]
            self.toast.emit(f"could not read {out['error']}", "error")
            self.headerChanged.emit()
            self.savesChanged.emit()
            return
        self._error = ""
        s: FranchiseSave = out["save"]
        same_slot = out["slot"] == self.slot
        self.save, self.slot, self.base_hash = s, out["slot"], out["hash"]
        self._team = s.controlled_team()
        self._pal, self._bg = out["pal"], QUrl.fromLocalFile(out["bg"]).toString()
        self._disk_sig = self._sig()
        self._disk_changed = False
        self.home.save_settings(last_slot=self.slot)
        fr = self.franchise = out["franchise"]
        self.draft = Draft(self.home, self.save_dir, self.slot)
        claimed = self.draft.claim(fr, fr.get("previous"))
        self._parked = parked_drafts(self.home, self.save_dir, self.slot)
        if not self.draft.base_hash:
            self.draft.base_hash = self.base_hash
        self.conflicts = self.draft.reconcile(s, self.base_hash)
        self._rebuild(s, same_slot)
        self._movers = {"state": "loading"}
        self._roster_changes = {"state": "loading"}
        self.changesReady.emit()
        threading.Thread(target=self._movers_worker, args=(s, self.slot, fr["id"]), daemon=True).start()
        self._set_loading(False)
        for sig in (self.headerChanged, self.statusChanged, self.filtersChanged, self.dashboardChanged,
                    self.reviewChanged, self.savesChanged, self.teamsChanged):
            sig.emit()
        self._load_toasts(out, fr, claimed)

    def _rebuild(self, s, same_slot):
        """Everything the pages derive from the shown save (on a slot load)."""
        self.problem = {p.rec: s.check_mode(p, self.mode) for p in s.players}
        self.base_r = {p.rec: s.get_ratings(p) for p in s.players}
        self.base_c = {p.rec: s.calc(p, self.base_r[p.rec]) for p in s.players}
        try:                                            # breakout watch: the in-season growth forecast, ESTIMATE
            fc = IS.forecast(s, all_players=True, min_gain=0)
            self._fc = {x["id"]: x for x in fc["players"]}
            self._fc_target = fc.get("target", "")
        except Exception:                               # noqa: BLE001 (never block a load over a forecast)
            self._fc, self._fc_target = {}, ""
        try:                                            # "may retire": the June roll's chance per player
            self._ret = RT.chances(s)
        except Exception:                               # noqa: BLE001 (never block a load over a forecast)
            self._ret = {}
        self.rows = {}
        self._base_tv = {}
        try:
            self._smart = SM.context(s)                 # smart search: league-wide parts
        except Exception:                               # noqa: BLE001 (never block a load over a search helper)
            self._smart = None
        try:                                            # tactics fit to your head coach
            ct = s.controlled_team()
            self._fits = TF.all_fits(s, ct.row) if ct is not None and ct.row < 32 else {}
        except Exception:                               # noqa: BLE001
            self._fits = {}
        for p in s.players:
            self._recalc(p.rec)
        self._rows_view = self._view_sig()
        if not same_slot:
            self._filters["team"] = self._team.name if self._team else ""
            self._filters["league"] = self._team.league if self._team else "ALL"
            self._team_sel = -1
        elif self._filters["team"] and self._filters["team"] not in {t.name for t in s.teams}:
            self._filters["team"] = ""
        keep = same_slot and self._sel in self.rows
        self._apply_filters(keep_sel=keep)
        if keep:
            self._select(self._sel)
        self._dash = {}

    def _load_toasts(self, out, fr, claimed):
        if self.conflicts:
            self.toast.emit(f"the game saved since your edits: {len(self.conflicts)} change(s) to check", "warn")
        if fr["change"] == "restored" and fr.get("previous"):
            self.toast.emit(f"{self.slot} holds {franchise_label(fr['identity'])} again (a restored copy): "
                            f"its own history is back", "info")
        if claimed["parked"]:
            pk = claimed["parked"]
            self.toast.emit(f"{pk['ratings']} pending change(s) made for {franchise_label(pk['franchise'])} were "
                            f"parked, not applied: that franchise is not in {self.slot} any more", "warn")
        if claimed["restored"]:
            self.toast.emit(f"{claimed['restored']['ratings']} pending change(s) parked earlier for this franchise "
                            f"are back", "info")
        snap = out.get("snapshot")
        if snap:
            self.toast.emit(f"snapshot taken: {self.slot} at {short_time(snap['time'])}", "info")
        if out.get("then"):
            out["then"]()

    # ------------------------------------------------------------------ recalculation
    def effective(self, rec) -> dict:
        r = dict(self.base_r[rec])
        if self.draft:
            for k, v in self.draft.changes.get(rec, {}).get("ratings", {}).items():
                r[k] = v["to"]
        return r

    def _recalc(self, rec):
        s = self.save
        p = s.by_rec[rec]
        eff = self.effective(rec)
        c = R.compute(p.kind, p.ptype, eff) if (p.kind == "goalie" or p.ptype in R.PARAMS) else self.base_c[rec]
        self.eff_c[rec] = c
        b = self.base_c[rec]
        tv, base_tv = self._trade_value(p, c["FLFh"]), self._base_tv.get(rec)
        if base_tv is None:
            base_tv = self._base_tv[rec] = self._trade_value(p, None, stored=True)
        cats = CATS[p.kind]
        t = s.teams[p.team_row] if p.team_row is not None else None
        # unsigned players whose rights a club holds (RFA or unsigned draft pick) have no roster row: shown on that
        # club with a rights tag, never counted in its roster strength (frontoffice.rights_club)
        rc = FO.rights_club(s, p) if t is None else None
        rt = s.teams[rc] if rc is not None and rc < len(s.teams) else None
        shown = t or rt
        self.rows[rec] = {
            "rec": rec, "name": p.name.upper(), "first": p.first, "last": p.last, "pos": p.pos,
            "type": p.type_name().upper(), "age": p.age(s.date) if s.date else None, "ovr": c["FLFh"],
            "dOvr": c["FLFh"] - b["FLFh"], "tv": tv, "dTv": tv - base_tv,
            "form": SM.form(self._smart, p) if self._smart else "",
            "fit": self._fits[rec]["fit"] if rec in self._fits else -1,
            "fitLabel": self._fits[rec]["label"] if rec in self._fits else "",
            "fitText": f"{self._fits[rec]['short']} {self._fits[rec]['fit']}" if rec in self._fits else "",
            **self._contract_dev(p),
            "smart": SM.matches(s, self._smart, p, c["FLFh"], tv) if self._smart else [],
            "cats": [c[k] for k in cats], "dCats": [c[k] - b[k] for k in cats],
            "pending": bool(self.draft and rec in self.draft.changes), "team": p.team, "abbr": abbr_of(shown),
            "league": p.league, "kind": p.kind, "jersey": p.jersey,
            "rights": FO.rights_kind(s, p) if rt else "", "rightsTeam": rt.name if rt else "",
            "rightsLeague": rt.league if rt else "",
            "teamColor": f"#{shown.primary:06X}" if shown else "#3A3A42", "fold": fold(p.name),
            "locked": self.problem.get(rec) is not None}
        self.rows[rec].update(self._seen(p, self.rows[rec]))

    # ------------------------------------------------------------------ GAME VIEW
    def _view_sig(self):
        return (id(self.save), bool(self.view is not None and self.view.fogged))

    def _seen(self, p, r) -> dict:
        """The list fields as the game shows them: GAME VIEW with fog of war on, other clubs' players carry the club's
        pro scouting reports (nhl27core.fog via app/viewmode.py), categories as the reports' star grades. gv False =
        the true values (TRUE VALUES, fog off, or the user's own club). The *S keys sort and filter."""
        g = self.view.player(self.save, p, r["ovr"]) if self.view is not None else None
        if g is None:
            return {"gv": False, "fitHidden": False, "ovrShown": "", "tvShown": "", "catsShown": [], "tierShown": "", "accShown": "",
                    "ovrS": r["ovr"], "tvS": r["tv"], "catsS": r["cats"], "tierS": r["tier"], "accS": r["acc"]}
        o, w, t, c = g["overall"], g.get("worth"), g["tier"], g["conf"]
        stars = g.get("stars", [])
        cats, cats_s = [], []
        for code in CATS[p.kind]:
            j = FOG.CAT_STAR.get(code)
            cell = stars[j] if j is not None and j < len(stars) else None
            known = cell is not None and cell["tag"] != 3
            cats.append(FOG.star_text(cell["v"]) + FOG.MARK[cell["tag"]] if known else "?")
            cats_s.append(cell["v"] if known else -1)
        tv = T.bar_percent(w["v"]) if w and w["tag"] != 3 else None
        tier_known = t["tag"] != 3
        return {"gv": True, "fitHidden": (g.get("style") or {}).get("tag") == 3,      # style not scouted
                "ovrShown": f"{o['v']}{FOG.MARK[o['tag']]}" if o["tag"] != 3 else "?",
                "tvShown": f"{tv}{FOG.MARK[w['tag']]}" if tv is not None else "?",
                "catsShown": cats,
                "tierShown": FO.tier_text(t["v"], FO.group(p)).upper() + FOG.MARK[t["tag"]] if tier_known else "?",
                "accShown": FO.acc_text(c["v"]).upper() if tier_known else "?",
                "ovrS": o["v"] if o["tag"] != 3 else -1, "tvS": tv if tv is not None else -1, "catsS": cats_s,
                "tierS": t["v"] if tier_known else 99, "accS": c["v"] if tier_known else 99}

    def _on_view_changed(self):
        """GAME VIEW <-> TRUE VALUES or a new save's fog settings: refresh the shown fields, list, card and rosters."""
        if not self.save or self._view_sig() == self._rows_view:
            return
        for p in self.save.players:
            r = self.rows.get(p.rec)
            if r is not None:
                r.update(self._seen(p, r))
        self._rows_view = self._view_sig()
        self._dash = {}
        self._apply_filters()
        self._build_card_layout()
        self._build_card_values()
        self.headerChanged.emit()
        self.teamsChanged.emit()

    def _contract_dev(self, p) -> dict:
        """Contract + development columns of the Players list: cap hit / years / clause (frontoffice.contract) and the
        projection, ceiling, potential label and confidence, with the pending growth target and label edits."""
        s, rec = self.save, p.rec
        try:
            ct = FO.contract(s, p)
        except Exception:                                   # noqa: BLE001 (never break the list over a column)
            ct = {"capHit": 0, "years": 0, "clauses": []}
        unsigned = p.team_row is None and FO.rights_club(s, p) is not None
        cap = ct["capHit"] if ct["years"] and not unsigned else 0
        clause = next((c["name"].rstrip("?") for c in ct["clauses"] if c["year"] == 0), "")
        ext = (lambda k: self.draft.extra(rec, k)) if self.draft else (lambda k: None)
        tier = ext("@tier") if ext("@tier") is not None else s.extra_value(p, "@tier")
        acc = ext("@acc") if ext("@acc") is not None else s.extra_value(p, "@acc")
        proj = ext("@target") if ext("@target") is not None else s.projected_overall(p)
        f = getattr(self, "_fc", {}).get(p.pid)
        flag = (f or {}).get("flag", "")
        rt = getattr(self, "_ret", {}).get(rec) or {}
        ch = rt.get("chance")
        rng = rt.get("chance_ovr_minus2_plus2") or []
        return {"retire": ch if ch is not None else -1,
                "retireText": "–" if ch is None else (f"{ch} %" if not rng or min(rng) == max(rng) else
                                                       f"{ch} %  ({min(rng)}-{max(rng)})"),
                "fc": f["pred"] if f else -1, "fcGain": f["gain"] if f else 0,
                "fcFlag": "STALLED" if flag.startswith("STALLED") else flag,
                "cap": cap, "capText": "UNSIGNED" if unsigned else
                (f"${cap / 1e6:.2f}M" if cap >= 1_000_000 else f"${cap // 1000}K") if cap else "–",
                "yrs": 0 if unsigned else ct["years"], "clause": "" if unsigned else clause, "proj": proj, "ceil": s.orig_body[p.off + 0x1cf],
                "tier": tier, "tierText": FO.tier_text(tier, FO.group(p)).upper(), "acc": acc,
                "accText": FO.acc_text(acc).upper()}

    def _form_text(self, p) -> str:
        """HOT / COLD with the streak for the card (TDB kxPF point streaks; nhl27core.smart)."""
        f = SM.form(self._smart, p) if self._smart else ""
        if not f:
            return ""
        n = abs(self._smart["streaks"][p.pid]["points"])
        return f"HOT: {n}-GAME POINT STREAK" if f == "HOT" else f"COLD: {n} GAMES WITHOUT A POINT"

    def _trade_value(self, p, live_ovr, stored=False) -> int:
        """The game's trade value (bar %; nhl27core.trades) with the pending overall and potential
        label edits; stored=True gives the save's own value. 0 when it cannot be computed."""
        try:
            if stored:
                return T.player_value(self.save, p)["percent"]
            tier = self.draft.extra(p.rec, "@tier") if self.draft else None
            acc = self.draft.extra(p.rec, "@acc") if self.draft else None
            return T.player_value(self.save, p, rating=live_ovr, tier=tier, acc=acc)["percent"]
        except Exception:                                   # noqa: BLE001 (never break the list over a value)
            return 0

    # ------------------------------------------------------------------ header / status properties
    def _get_header(self):
        s = self.save
        t = self._team
        lock = self._lock
        n_r, n_p = self.draft.counts() if self.draft else (0, 0)
        state = "running" if lock.blocked else "closed"
        menu = self._menu_state()
        return {
            "ready": s is not None, "slot": self.slot, "title": (s.title if s else "").upper(),
            "team": (t.full_name if t else (s.meta.get("TeamFullName", "") if s else "")).upper(),
            "abbr": abbr_of(t) or "NHL", "logo": MD.club_mark(t), "date": game_date(s.date) if s else "",
            "gm": (s.gm if s else "").upper(),
            "primary": self._pal["primary"], "secondary": self._pal["secondary"], "accent": self._pal["accent"],
            "badge": self._pal["badge"], "badgeRing": self._pal["badgeRing"], "bg": self._bg,
            "pendingRatings": n_r, "pendingPlayers": n_p, "game": state, "gameText": lock.text,
            "others": [e.label() for e in lock.others], "conflicts": len(self.conflicts),
            "diskChanged": self._disk_changed, "error": self._error, "busy": self._busy,
            "readOnly": bool(s) and is_backup_pool(self.slot), "saveDir": str(self.save_dir),
            "canApply": bool(s) and n_r > 0 and not self.conflicts and not self._busy,
            "menu": menu,
            "ticker": self._ticker()}

    header = Property("QVariantMap", _get_header, notify=headerChanged)

    def _get_settings_strip(self):
        """The shown save's franchise settings (header strip) and the pages whose numbers rest on a value not yet
        proven (nhl27core.gamesettings; cached per shown save)."""
        s = self.save
        if s is None:
            return {"items": [], "flags": {}}
        if getattr(self, "_gs_for", None) is not s:
            try:
                self._gs = {"items": GS.strip(s), "flags": GS.page_flags(s)}
            except Exception:                            # noqa: BLE001 (a save without the settings chunk)
                self._gs = {"items": [], "flags": {}}
            self._gs_for = s
        return self._gs

    settingsStrip = Property("QVariantMap", _get_settings_strip, notify=headerChanged)

    def _get_loading(self):
        return {"on": self._loading, "text": self._loading_text}

    loading = Property("QVariantMap", _get_loading, notify=loadingChanged)

    def _get_model(self):
        return self.model

    players = Property(QObject, _get_model, constant=True)

    def _ticker(self):
        if not self.save:
            return ""
        nhl = sorted((r for r in self.rows.values() if r["league"] == "NHL"), key=lambda r: -r["ovrS"])[:12]
        return "      ".join(f"{i + 1}) {r['first'][:1]}. {r['last'].upper()} - {r['ovrShown'] if r['gv'] else r['ovr']}"
                             for i, r in enumerate(nhl))

    # ------------------------------------------------------------------ game state polling
    def _sig(self):
        if not self.slot:
            return None
        d = self.save_dir / self.slot
        sig = []
        for f in ("DATA", "INDEX", "sce_sys/param.bin"):
            try:
                st = os.stat(d / f)
                sig.append((f, st.st_size, st.st_mtime_ns))
            except OSError:
                sig.append((f, None, None))
        return tuple(sig)

    def _poll(self, initial=False):
        was = self._lock.blocked
        try:
            self._lock = self.folder.lock()
        except Exception:                                        # noqa: BLE001
            self._lock = emulator.LockState(True, None, [], [])
        changed = self._lock.blocked != was or initial
        self._check_watch()
        if self._apply.get("state") == "choose" and self._lock.blocked:
            self.applyChanged.emit()                 # the dialog shows whether the save folder is quiet yet
        if self.save and not self._busy and not self._loading:
            sig = self._sig()
            if sig != self._disk_sig:
                self._disk_sig = sig
                try:
                    h = store.slot_hash(self.save_dir / self.slot)
                except Exception:                                # noqa: BLE001
                    h = None
                if h and h != self.base_hash:
                    self._disk_changed = True
                    changed = True
            if self._disk_changed and not self._lock.blocked:
                self.toast.emit("the game saved this franchise; reloading it", "info")
                self.load_slot(self.slot, snapshot=False)
                return
        if changed:
            self.headerChanged.emit()
            self.reviewChanged.emit()

    # ------------------------------------------------------------------ APPLY TO SAVE while NHL 27 runs
    def _menu_ok(self) -> bool:
        """store.SaveFolder.guard, right before a write while NHL 27 runs (worker thread): the player
        confirmed "I'm at the main menu" for this apply and the save folder has been quiet for 5 s."""
        return self._menu_confirmed and self.folder.folder_quiet()

    def _menu_state(self) -> str:
        """'' = NHL 27 closed; else 'confirm' / 'busy' (folder not quiet yet) / 'ok' while NHL 27 runs."""
        if not self._lock.blocked:
            return ""
        if not self._menu_confirmed:
            return "confirm"
        return "ok" if self.folder.folder_quiet() else "busy"

    @Slot(bool)
    def confirmMainMenu(self, on):
        self._menu_confirmed = bool(on)
        self.applyChanged.emit()
        self.reviewChanged.emit()

    def _list_name(self, slot: str) -> str:
        """How the game's load list names a slot: 'Franchise Mode <n+1>' (our title is ignored)."""
        m = re.fullmatch(r"BeAGM(\d+)", slot or "")
        return f"FRANCHISE MODE {int(m.group(1)) + 1}" if m else (slot or "").upper()

    def _profile_sig(self):
        sig = []
        for f in ("DATA", "INDEX", "sce_sys/param.bin"):
            try:
                st = os.stat(self.save_dir / "Profile0" / f)
                sig.append((f, st.st_size, st.st_mtime_ns))
            except OSError:
                sig.append((f, None, None))
        return tuple(sig)

    def _check_watch(self):
        """After an apply while NHL 27 runs, the next event should be the player's LOAD (Profile0 written). The
        edited slot rewritten first = the franchise was still open and saved over the edit."""
        w = self._watch
        if not w:
            return
        if time.time() - w["t"] > 4 * 3600:
            self._watch = None
            return
        sig = self._slot_sig(w["slot"])
        h = None
        if sig != w["sig"]:
            try:
                h = store.slot_hash(self.save_dir / w["slot"])
            except Exception:                                    # noqa: BLE001
                h = None
            w["sig"] = sig
        ev = store.apply_watch(w, self._profile_sig(), h)
        if ev == "overwritten":
            self.toast.emit(f"edit overwritten in {self._list_name(w['slot'])}: exit to the main menu and apply again",
                            "error")
            self._watch = None
        elif ev == "loaded":
            self._watch = None

    def _slot_sig(self, slot):
        sig = []
        for f in ("DATA", "INDEX", "sce_sys/param.bin"):
            try:
                st = os.stat(self.save_dir / slot / f)
                sig.append((f, st.st_size, st.st_mtime_ns))
            except OSError:
                sig.append((f, None, None))
        return tuple(sig)

    # ------------------------------------------------------------------ refresh
    @Slot()
    def refresh(self):
        """Pull the latest save of the open franchise,
        also while the game runs: reading is safe, applying stays blocked. Waits until the game's write has settled
        (the slot's files unchanged for 2 s), then reloads; the page, the selection and
        the pending edits stay, and edits the new save conflicts with are flagged as on any reload."""
        if not self.slot or self._busy or self._loading:
            return
        self._set_loading(True, f"REFRESHING {self.slot}")

        def settle():
            last = self._sig()
            for _ in range(15):
                time.sleep(2)
                now = self._sig()
                if now == last:
                    break
                last = now
            self._refreshReady.emit()
        threading.Thread(target=settle, daemon=True).start()

    @Slot()
    def _do_refresh(self):
        self._loading = False                        # load_slot sets it again
        self.load_slot(self.slot, snapshot=False)

    @Slot()
    def refreshPicker(self):
        """REFRESH on the franchise picker: list the save folder again (a franchise saved since the picker opened)."""
        if not self._busy and not self._loading:
            self.showPicker()

    # ------------------------------------------------------------------ filters + list
    def _get_filters(self):
        s = self.save
        f = dict(self._filters)
        lg = f["league"]
        teams = []
        if s:
            teams = sorted(t.name for t in s.teams if t.league in (("NHL", "AHL") if lg in ("ALL", "NO CLUB") else (lg,)))
        goalies = f["pos"] == "GOALIES"
        f["options"] = {"league": LEAGUE_FILTERS, "team": ["ALL"] + teams, "pos": POS_FILTERS,
                        "type": ["ALL"] + (list(R.GOALIE_TYPES.values()) if goalies else list(R.TYPE_NAMES.values())),
                        "age": AGE_FILTERS, "ovr": OVR_FILTERS, "fit": FIT_FILTERS,
                        "smart": ["ALL"] + [lab for _, lab, _, _ in SM.PRESETS]}
        key = f.get("smart", "ALL")
        pre = next((x for x in SM.PRESETS if x[0] == key), None)
        f["smartLabel"] = pre[1] if pre else "ALL"
        f["smartInfo"] = (pre[1] + ": " + pre[3] + (" Uses hidden values." if pre[2] else "")).upper() if pre else ""
        f["cats"] = [R.CAT_SHORT[c] for c in CATS["goalie" if goalies else "skater"]]
        f["count"] = len(self.model.recs)
        f["teamLabel"] = (next((t.abbr for t in s.teams if t.name == f["team"]), f["team"]) if s and f["team"]
                          else "ALL")
        f["selected"] = self._sel
        return f

    filters = Property("QVariantMap", _get_filters, notify=filtersChanged)

    @Slot(str, "QVariant")
    def setFilter(self, key, value):
        if key == "preset":                             # which columns the list shows: no re-filtering
            if value in PRESETS and value != self._filters.get("preset"):
                self._filters["preset"] = value
                self.home.save_settings(players_preset=value)
                self.filtersChanged.emit()
            return
        if key == "team" and value == "ALL":
            value = ""
        if key == "type" and value not in (["ALL"] + list(R.GOALIE_TYPES.values()) + list(R.TYPE_NAMES.values())):
            value = "ALL"
        if key == "smart":                              # a smart search looks across the whole league
            value = SM.BY_LABEL.get(value, "ALL")
            if value != "ALL":
                self._filters["team"], self._filters["league"] = "", "ALL"
        self._filters[key] = value
        if key == "pos":
            self._filters["type"] = "ALL"
            if self._filters["sort"].startswith("cat"):
                self._filters["sort"] = "ovr"
        if key == "league" and value in ("NHL", "AHL") and self.save:
            t = next((t for t in self.save.teams if t.name == self._filters["team"]), None)
            if t and t.league != value:
                self._filters["team"] = ""
        self._apply_filters()

    @Slot()
    def clearFilters(self):
        self._filters.update({"search": "", "league": "ALL", "team": "", "type": "ALL", "age": "ALL", "ovr": "ALL",
                              "fit": "ALL", "edited": False, "smart": "ALL"})
        self._apply_filters()

    @Slot(str)
    def sortBy(self, key):
        if self._filters["sort"] == key:
            self._filters["desc"] = not self._filters["desc"]
        else:
            self._filters["sort"], self._filters["desc"] = key, key not in ("name", "pos", "type", "team")
        self._apply_filters()

    def _match(self, r) -> bool:
        f = self._filters
        pos = f["pos"]
        if pos == "GOALIES":
            if r["kind"] != "goalie":
                return False
        elif r["kind"] != "skater":
            return False
        elif pos == "FORWARDS" and r["pos"] not in ("C", "LW", "RW"):
            return False
        elif pos in ("C", "LW", "RW", "D") and r["pos"] != pos:
            return False
        if f["edited"] and not r["pending"]:
            return False
        if f.get("smart", "ALL") != "ALL" and f["smart"] not in r["smart"]:
            return False
        q = f["search"].strip()
        if q:
            if fold(q) not in r["fold"]:
                return False
        else:
            lg = f["league"]
            league, team = r["league"] or r["rightsLeague"], r["team"] or r["rightsTeam"]   # rights: on their club
            if lg == "NO CLUB" and league:
                return False
            if lg in ("NHL", "AHL") and league != lg:
                return False
            if f["team"] and team != f["team"]:
                return False
        if f["type"] != "ALL" and r["type"] != f["type"].upper():
            return False
        a = r["age"] or 0
        age = f["age"]
        if (age == "23 OR UNDER" and a > 23) or (age == "24 TO 29" and not 24 <= a <= 29) or \
                (age == "30 AND OVER" and a < 30) or (age == "33 AND OVER" and a < 33):
            return False
        o = f["ovr"]
        if o.endswith("+") and r["ovrS"] < int(o[:-1]):            # the shown overall (GAME VIEW)
            return False
        if o == "UNDER 70" and r["ovrS"] >= 70:
            return False
        if f.get("fit", "ALL") != "ALL" and (r["fitHidden"] or r["fitLabel"] != f["fit"]):
            return False
        return True

    def _sort_key(self):
        k = self._filters["sort"]
        if k.startswith("cat"):
            i = int(k[3:])
            return lambda r: (r["catsS"][i] if i < len(r["catsS"]) else 0, r["ovrS"])
        # the *S keys = the shown values (GAME VIEW; unknown lowest); hidden projections sort as unknown there
        hid = lambda r, k: -1 if r["gv"] else r[k]  # noqa: E731
        return {"name": lambda r: (r["last"].lower(), r["first"].lower()), "pos": lambda r: (r["pos"], -r["ovrS"]),
                "type": lambda r: (r["type"], -r["ovrS"]), "age": lambda r: (r["age"] or 0, r["ovrS"]),
                "team": lambda r: (r["abbr"], -r["ovrS"]), "ovr": lambda r: (r["ovrS"], -(r["age"] or 0)),
                "tv": lambda r: (r["tvS"], r["ovrS"]), "cap": lambda r: (r["cap"], r["ovrS"]),
                "yrs": lambda r: (r["yrs"], r["cap"]), "clause": lambda r: (r["clause"], r["cap"]),
                "fit": lambda r: (-1 if r["fitHidden"] else r["fit"], r["ovrS"]),
                "proj": lambda r: (hid(r, "proj"), r["ovrS"]), "ceil": lambda r: (hid(r, "ceil"), hid(r, "proj")),
                "tier": lambda r: (-r["tierS"], hid(r, "ceil")), "acc": lambda r: (-r["accS"], hid(r, "ceil")),
                "fc": lambda r: (-999 if r["gv"] else r["fcGain"], hid(r, "fc")),
                "watch": lambda r: (0 if r["gv"] else WATCH_ORDER.get(r["fcFlag"], 0), r["fcGain"]),
                "retire": lambda r: (-1 if r["gv"] else r["retire"], r["age"] or 0)}.get(
            k, lambda r: r["ovrS"])

    def _apply_filters(self, keep_sel=True):
        if not self.save:
            return
        rows = [r for r in self.rows.values() if self._match(r)]
        rows.sort(key=self._sort_key(), reverse=self._filters["desc"])
        self.model.reset([r["rec"] for r in rows])
        if not keep_sel or self._sel not in self.model._row_of:
            self._select(self.model.recs[0] if self.model.recs else -1)
        self.filtersChanged.emit()

    # ------------------------------------------------------------------ player card
    @Slot(int)
    def selectPlayer(self, rec):
        self._select(rec)

    def _select(self, rec):
        self._sel = rec
        self._build_card_layout()
        self._build_card_values()
        self.filtersChanged.emit()

    def _show(self, rec, page):
        if rec not in self.rows:
            return
        r = self.rows[rec]
        self._filters.update({"search": "", "type": "ALL", "age": "ALL", "ovr": "ALL", "edited": False,
                              "league": r["league"] or r["rightsLeague"] or "NO CLUB", "team": r["team"] or r["rightsTeam"],
                              "pos": "GOALIES" if r["kind"] == "goalie" else "SKATERS"})
        self._sel = rec
        self._apply_filters()
        self._select(rec)
        self.navigate.emit(page)

    @Slot(int)
    def showPlayer(self, rec):
        """A player's own page, from any screen; the Players list behind it shows his team and position group."""
        self._show(rec, "player")

    @Slot(int)
    def editPlayer(self, rec):
        """The Players list with his card open."""
        self._show(rec, "players")

    def _build_card_layout(self):
        rec = self._sel
        if rec not in self.rows:
            self._card_layout = {"rec": -1}
            self.cardLayoutChanged.emit()
            return
        p = self.save.by_rec[rec]
        r = self.rows[rec]
        bits = [f"#{p.jersey}" if p.jersey else None, p.pos, p.type_name().upper(),
                f"AGE {r['age']}" if r["age"] is not None else None,
                (r["abbr"] or "NO CLUB") if p.team else
                (f"{r['abbr']} · {r['rights']} RIGHTS" if r["rights"] else "NO CLUB"), self._form_text(p),
                f"MAY RETIRE {r['retire']} %" if r.get("retire", -1) >= 1 and not r.get("gv") else None]
        blocks = []
        for code, items in R.CARD[p.kind]:
            blocks.append({"code": code, "name": R.label(p.kind, code).upper(), "items": [
                {"code": k, "label": R.label(p.kind, k).replace("Accuracy", "Acc.").replace("Power", "Pow.").upper()}
                for k in items]})
        self._card_layout = {"rec": rec, "name": p.name.upper(), "sub": "  |  ".join(b for b in bits if b),
                             "face": MD.face_url(self.save, p),
                             "kind": p.kind, "blocks": blocks, "exact": R.type_exact(p.kind, p.ptype),
                             "team": p.team, "teamColor": r["teamColor"],
                             "projected": self.save.projected_overall(p),
                             "split": self.save.split(p, original=True),
                             "startOvr": self.save.orig_body[p.off + 0x1ed],
                             "consistent": self.problem.get(rec) is None,
                             "lockText": self._lock_text(rec), "fit": self._fit_card(p)}
        self.cardLayoutChanged.emit()

    def _fit_card(self, p) -> dict:
        """The card's fit badge: number, label and the per-setting breakdown as the tooltip."""
        if p.rec not in self._fits:
            return {}
        if self.rows.get(p.rec, {}).get("fitHidden"):
            return {"hidden": True, "tip": TF.HIDDEN_TIP}
        try:
            return TF.badge(self.save, p, self.save.controlled_team().row)
        except Exception:                               # noqa: BLE001
            return {}

    def _lock_text(self, rec):
        why = self.problem.get(rec)
        if not why:
            return ""
        if "copies differ" in why:
            return "IN-SEASON PROGRESSION: EDIT HIM IN 'KEEP PROGRESS' MODE (REVIEW CHANGES)"
        return "NOT EDITABLE: " + why.upper()

    def _build_card_values(self):
        rec = self._sel
        if rec not in self.rows:
            self._card_values = {}
            self.cardValuesChanged.emit()
            return
        p = self.save.by_rec[rec]
        eff, base = self.effective(rec), self.base_r[rec]
        c, b = self.eff_c[rec], self.base_c[rec]
        vals = {k: {"value": eff[k], "orig": base[k], "d": eff[k] - base[k]} for k in eff}
        for k in CATS[p.kind]:
            vals[k] = {"value": c[k], "orig": b[k], "d": c[k] - b[k], "raw": c["raw"][k]}
        lev = R.levers(p.kind, p.ptype, eff) if R.type_exact(p.kind, p.ptype) or p.ptype in R.PARAMS else []
        self._card_values = {"rec": rec, "ovr": c["FLFh"], "old": b["FLFh"], "d": c["FLFh"] - b["FLFh"],
                             "v": vals, "pending": self.rows[rec]["pending"],
                             "levers": [{"label": R.label(p.kind, k).upper(), "gain": f"+{g:.2f}"} for k, g in lev],
                             "history": self._history_of(p),
                             "growth": self._growth(p, c["FLFh"]), "potential": self._potential(p),
                             "tv": self.rows[rec]["tv"], "dTv": self.rows[rec]["dTv"], "gv": self._card_seen(p, c)}
        self.cardValuesChanged.emit()

    def _card_seen(self, p, c) -> dict:
        """GAME VIEW of the card: each rating, category (star grade), overall, trade value and potential as the
        club's scouts report them; {} = true values. The rating boxes then show these, read-only."""
        r = self.rows[p.rec]
        g = self.view.player(self.save, p, c["FLFh"]) if r["gv"] and self.view is not None else None
        if g is None:
            return {}
        cells = {k: {"text": "?" if cell["tag"] == 3 else str(cell["v"]), "mark": "" if cell["tag"] == 3 else FOG.MARK[cell["tag"]]}
                 for k, cell in g.get("ratings", {}).items()}
        for i, k in enumerate(CATS[p.kind]):
            grade = r["catsS"][i]
            cells[k] = {"text": r["catsShown"][i], "mark": "", "bar": max(0, grade) * 99 // 10}
        w = g.get("worth")
        return {"ovr": r["ovrShown"], "v": cells,
                "tv": f"{T.bar_percent(w['v'])} %{FOG.MARK[w['tag']]}" if w and w["tag"] != 3 else "?",
                "pot": f"{r['tierShown']} · {r['accShown']}" if r["tierShown"] != "?" else "UNKNOWN"}

    # projection editing: the growth target follows the rating edits (keep-progress mode) unless
    # the player sets one; the solver (nhl27core.projection) spreads a set target over the player's ratings
    def _growth(self, p, live_ovr):
        if p.kind == "skater" and p.ptype not in R.PARAMS:
            return {"available": False}
        s, rec = self.save, p.rec
        rat = {k: v["to"] for k, v in self.draft.changes.get(rec, {}).get("ratings", {}).items()} if self.draft else {}
        target = self.draft.extra(rec, "@target") if self.draft else None
        tier = self.draft.extra(rec, "@tier") if self.draft else None
        acc = self.draft.extra(rec, "@acc") if self.draft else None
        pv = s.projection_preview(p, rat, self.mode, target, tier, acc)
        eff = target if target is not None else pv["auto"]
        return {"available": True, "stored": s.projected_overall(p), "auto": pv["auto"], "target": eff,
                "explicit": target is not None, "reached": pv["reached"], "closest": pv["overall"],
                "live": live_ovr, "plus": eff - live_ovr, "moved": len(pv["changes"]), "ceiling": pv["ceiling"],
                "rises": [{"label": R.label(p.kind, k).replace("Accuracy", "Acc.").replace("Power", "Pow.").upper(),
                           "from": a, "to": b2} for k, (a, b2) in list(pv["changes"].items())[:5]]}

    @staticmethod
    def _pot_group(p):
        return "G" if p.kind == "goalie" else ("D" if p.pos == "D" else "F")

    @staticmethod
    def _pot_text(o):
        return f"{o['value']} · {o['label'].upper()}"

    def _potential(self, p):
        opts = PJ.potential_options(self._pot_group(p))
        # the game shows these bytes only for developing players (checked on 30 players): from 26 the
        # label follows his overall, with +0x1d1 set the confidence reads EXACT; the bytes are still written
        vis = PJ.label_visibility(self.rows[p.rec]["age"], self.save.orig_body[p.off + 0x1d1])
        out = {"note": vis["note"].upper()}
        for field, key in (("tier", "@tier"), ("accuracy", "@acc")):
            stored = self.save.extra_value(p, key)
            v = self.draft.extra(p.rec, key) if self.draft else None
            v = stored if v is None else v
            o = next((o for o in opts[field] if o["value"] == v), {"value": v, "label": f"? {v}", "verified": False})
            out[field] = {"value": v, "stored": stored, "text": self._pot_text(o), "verified": o["verified"],
                          "options": [self._pot_text(x) for x in opts[field]],
                          "shown": vis["tier" if field == "tier" else "acc"]}
        return out

    @Slot(int)
    def setTarget(self, value):
        self._set_extra(self._sel, "@target", value)

    @Slot(int)
    def bumpTarget(self, delta):
        g = (self._card_values or {}).get("growth") or {}
        if g.get("available"):
            self._set_extra(self._sel, "@target", g["target"] + delta)

    @Slot()
    def clearTarget(self):
        self._set_extra(self._sel, "@target", None)

    @Slot(str, str)
    def setPotential(self, field, text):
        try:
            v = int(str(text).split("·")[0].strip())
        except ValueError:
            return
        self._set_extra(self._sel, "@tier" if field == "tier" else "@acc", v)

    def _set_extra(self, rec, key, value):
        """Growth target / potential label / confidence into the draft. A target equal to what the rating edits
        give anyway is dropped, so later rating edits keep moving it."""
        if rec not in self.rows or self.draft is None:
            return
        p = self.save.by_rec[rec]
        if key == "@target" and value is not None:
            value = max(0, min(99, int(value)))
            g = self._growth(p, self.eff_c[rec]["FLFh"])
            if not g.get("available"):
                return
            if value == g["auto"]:
                value = None
        self.draft.set(p, key, self.save.extra_value(p, key), value, team=p.team)
        if not self.draft.base_hash:
            self.draft.rebase(self.base_hash)
        self._after_edit(rec)

    def _history_of(self, p):
        return self._history.get(self._ident(p)) or []

    cardLayout = Property("QVariantMap", lambda self: self._card_layout, notify=cardLayoutChanged)
    cardValues = Property("QVariantMap", lambda self: self._card_values, notify=cardValuesChanged)

    @Slot(str, int)
    def setRating(self, code, value):
        self._set_rating(self._sel, code, value)

    @Slot(str, int)
    def bumpRating(self, code, delta):
        if self._sel in self.rows:
            self._set_rating(self._sel, code, self.effective(self._sel)[code] + delta)

    @Slot(str)
    def revertRating(self, code):
        if self._sel in self.rows:
            self._set_rating(self._sel, code, self.base_r[self._sel][code])

    def _set_rating(self, rec, code, value, quiet=False):
        if rec not in self.rows or self.draft is None:
            return
        value = max(0, min(99, int(value)))
        p = self.save.by_rec[rec]
        if self.problem.get(rec) and value != self.base_r[rec].get(code):
            self.toast.emit(f"{p.name}: not editable yet ({self.problem[rec]})", "warn")
            self._build_card_values()
            return
        if code not in self.base_r[rec]:
            return
        self.draft.set(p, code, self.base_r[rec][code], value, team=p.team)
        if not self.draft.base_hash:
            self.draft.rebase(self.base_hash)
        self._after_edit(rec, quiet)

    def _after_edit(self, rec, quiet=False):
        self._recalc(rec)
        if quiet:
            return
        self.model.changed(rec)
        if rec == self._sel:
            self._build_card_values()
        self._dash = {}
        for sig in (self.headerChanged, self.reviewChanged, self.dashboardChanged, self.teamsChanged):
            sig.emit()

    @Slot(int)
    def revertPlayer(self, rec):
        if self.draft and rec in self.draft.changes:
            self.draft.revert_player(rec)
            self._after_edit(rec)

    @Slot(int, str)
    def revertChange(self, rec, code):
        if rec in self.rows:
            if code.startswith("@"):
                self._set_extra(rec, code, None)
            else:
                self._set_rating(rec, code, self.base_r[rec][code])

    @Slot()
    def revertAll(self):
        if not self.draft:
            return
        recs = list(self.draft.changes)
        self.draft.clear()
        for rec in recs:
            self._after_edit(rec, quiet=True)
            self.model.changed(rec)
        self._build_card_values()
        self._dash = {}
        for sig in (self.headerChanged, self.reviewChanged, self.dashboardChanged, self.teamsChanged):
            sig.emit()
        self.toast.emit("all pending changes reverted", "info")

    # ------------------------------------------------------------------ teams + dashboard
    def _strength(self, league="NHL"):
        s = self.save
        groups = {}
        for r in self.rows.values():
            if r["league"] != league:
                continue
            g = "G" if r["kind"] == "goalie" else "D" if r["pos"] == "D" else "F"
            groups.setdefault(r["team"], {"F": [], "D": [], "G": []})[g].append(r["ovr"])
        out = []
        for t in s.teams:
            if t.league != league:
                continue
            d = groups.get(t.name, {"F": [], "D": [], "G": []})
            f = sorted(d["F"], reverse=True)[:12]
            dd = sorted(d["D"], reverse=True)[:6]
            g = max(d["G"]) if d["G"] else 0
            fa, da = (sum(f) / len(f) if f else 0), (sum(dd) / len(dd) if dd else 0)
            pal = palette.team_palette(t.primary, t.secondary)
            out.append({"row": t.row, "team": t.full_name, "abbr": t.abbr, "F": round(fa, 1), "D": round(da, 1), "G": g,
                        "score": round(0.5 * fa + 0.3 * da + 0.2 * g, 1), "badge": pal["badge"],
                        "ring": pal["badgeRing"], "logo": MD.club_mark(t), "players": sum(len(v) for v in d.values()),
                        "mine": bool(self._team and t.row == self._team.row)})
        out.sort(key=lambda x: -x["score"])
        for k in ("F", "D", "G"):
            for i, x in enumerate(sorted(out, key=lambda x: -x[k])):
                x["r" + k] = i + 1
        for i, x in enumerate(out):
            x["rank"] = i + 1
        return out

    def _get_dashboard(self):
        if not self.save:
            return {}
        if self._dash:
            return self._dash
        s = self.save
        strength = self._strength("NHL")
        mine = next((x for x in strength if x["mine"]), None)
        my = [r for r in self.rows.values() if self._team and r["team"] == self._team.name]
        ages = [r["age"] for r in my if r["age"] is not None]
        proj = []
        for r in my:
            p = s.by_rec[r["rec"]]
            cur, pr = self.base_c[r["rec"]]["FLFh"], s.projected_overall(p)
            if pr != cur:
                proj.append({"name": f"{r['first'][:1]}. {r['last']}".upper(), "pos": r["pos"], "age": r["age"],
                             "cur": cur, "proj": pr, "d": pr - cur})
        watch = []                                       # breakout watch: your org's season-end forecast
        org_rows = {self._team.row} if self._team else set()
        try:
            club, aff = RO.org(s)
            org_rows = {x for x in (club, aff) if x is not None}
        except Exception:                                # noqa: BLE001
            pass
        for p in s.players:
            f = getattr(self, "_fc", {}).get(p.pid)
            if p.team_row in org_rows and f and (f["gain"] or f["flag"]):
                watch.append({"name": f"{p.first[:1]}. {p.last}".upper(), "pos": p.pos, "age": f["age"],
                              "cur": f["live"], "proj": f["pred"], "d": f["gain"],
                              "flag": "STALLED" if f["flag"].startswith("STALLED") else f["flag"],
                              "aff": p.team_row != (self._team.row if self._team else None)})
        watch.sort(key=lambda x: (-x["d"], x["name"]))
        risers = sorted([x for x in proj if x["d"] > 0], key=lambda x: -x["d"])        # the card shows what fits
        fallers = sorted([x for x in proj if x["d"] < 0], key=lambda x: x["d"])
        backups = self.home.copies("backups", self.slot, self.save_dir, franchise=self.franchise.get("id"))
        n_r, n_p = self.draft.counts() if self.draft else (0, 0)
        try:
            ftime = short_time((self.save_dir / self.slot / "DATA").stat().st_mtime)
        except OSError:
            ftime = "?"
        last = self._last_result()
        self._dash = {
            "strength": strength, "mine": mine or {}, "top": strength[:10], "risers": risers, "fallers": fallers,
            "watch": watch, "watchTarget": getattr(self, "_fc_target", ""),
            "roster": {"count": len(my), "avg": round(sum(ages) / len(ages), 1) if ages else 0,
                       "u23": sum(a <= 23 for a in ages), "o30": sum(a >= 30 for a in ages)},
            "save": {"pending": f"{n_r} PENDING CHANGE{'S' if n_r != 1 else ''} · {n_p} PLAYER{'S' if n_p != 1 else ''}",
                     "backup": f"LAST BACKUP: {short_time(backups[0]['time'])}" if backups else "LAST BACKUP: NONE YET",
                     "file": f"IN-GAME DATE {game_date(s.date)} · FILE {ftime}", "last": last,
                     "locked": sum(1 for v in self.problem.values() if v)},
            "movers": self._movers}
        return self._dash

    dashboard = Property("QVariantMap", _get_dashboard, notify=dashboardChanged)

    def _last_result(self):
        try:
            lines = (self.home.root / "history.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError:
            return ""
        import json
        since = self.franchise.get("since", "")
        for line in reversed(lines):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if since and e.get("time", "") < since:              # before this franchise was in the slot
                break
            if e.get("op") in ("update", "new-slot", "restore") and (e.get("slot") == self.slot or
                                                                    e.get("source") == self.slot):
                what = {"update": "UPDATED IN PLACE", "new-slot": f"SAVED AS {e.get('title', '').upper()}",
                        "restore": "RESTORED FROM A BACKUP"}[e["op"]]
                return f"LAST: {what} · {short_time(e['time'])}"
        return ""

    @staticmethod
    def _ident(p):
        return history.player_key(p)

    def _movers_worker(self, cur: FranchiseSave, slot, fid):
        """Overall changes since the newest snapshot of THIS franchise that differs from the current save
        (league-wide), plus a per-player overall history over its snapshots. Snapshots of another franchise that
        used the same slot name are never compared."""
        try:
            snaps = self.home.copies("snapshots", slot, self.save_dir, franchise=fid)
            res = history.movers(cur, snaps, slot, store.slot_hash(self.save_dir / slot),
                                 self._team.name if self._team else None,
                                 extra=lambda prev: RO.changes(cur, prev))       # roster alerts
            if res["state"] == "ok":
                res["since"] = short_time(res["since"])
            for h in res["history"].values():
                for x in h:
                    x["when"] = short_time(x.pop("time"))
        except Exception as e:                                   # noqa: BLE001
            res = {"state": "error", "text": str(e), "rows": [], "history": {}}
        self._moversReady.emit((slot, fid, res))

    @Slot(object)
    def _on_movers(self, payload):
        slot, fid, res = payload
        if slot != self.slot or fid != self.franchise.get("id"):
            return
        self._history = res.pop("history", {})
        ch = res.pop("extra", None)
        if res.get("state") == "ok" and isinstance(ch, list):
            self._roster_changes = {"state": "ok", "rows": ch, "since": res.get("since", "")}
        elif isinstance(ch, dict) and "error" in ch:
            self._roster_changes = {"state": "error", "text": ch["error"]}
        else:
            self._roster_changes = {"state": res.get("state", "none"), "text": res.get("text", "")}
        self.changesReady.emit()
        self._movers = res
        self._dash = {}
        self.dashboardChanged.emit()
        if self._sel in self.rows:
            self._build_card_values()

    # teams page --------------------------------------------------------
    def _get_teams(self):
        if not self.save:
            return {}
        lst = self._strength(self._teams_league)
        sel = self._team_sel
        if sel not in {x["row"] for x in lst}:
            sel = self._team.row if self._team and any(x["row"] == self._team.row for x in lst) else (
                lst[0]["row"] if lst else -1)
        roster = {"C": [], "LW": [], "RW": [], "D": [], "G": [], "RIGHTS": []}
        tname = self.save.teams[sel].name if sel >= 0 else ""
        for r in self.rows.values():
            k = r["pos"] if r["team"] == tname else "RIGHTS" if r["rightsTeam"] == tname and tname else None
            if k in roster:
                gv = r["gv"]                                   # GAME VIEW: the scouts' numbers
                roster[k].append({"rec": r["rec"], "name": r["name"], "ovr": r["ovrShown"] if gv else r["ovr"],
                                  "ovrS": r["ovrS"], "dOvr": 0 if gv else r["dOvr"], "tv": r["tvShown"] if gv else r["tv"],
                                  "age": r["age"], "type": r["type"], "pending": r["pending"],
                                  "capText": r["capText"] if k != "RIGHTS" else f"{r['rights']} RIGHTS",
                                  "yrs": r["yrs"]})
        for v in roster.values():
            v.sort(key=lambda x: -x["ovrS"])
        t = next((x for x in lst if x["row"] == sel), {})
        return {"league": self._teams_league, "list": lst, "sel": sel, "team": t,
                "groups": [{"name": n, "players": roster[k]} for n, k in
                           (("CENTRES", "C"), ("LEFT WINGS", "LW"), ("RIGHT WINGS", "RW"), ("DEFENSE", "D"),
                            ("GOALIES", "G"), ("RIGHTS · UNSIGNED", "RIGHTS")) if k != "RIGHTS" or roster[k]]}

    teams = Property("QVariantMap", _get_teams, notify=teamsChanged)

    @Slot(str)
    def setTeamsLeague(self, lg):
        self._teams_league = lg
        self._team_sel = -1
        self.teamsChanged.emit()

    @Slot(int)
    def selectTeam(self, row):
        self._team_sel = row
        self.teamsChanged.emit()

    @Slot(int)
    def showTeamPlayers(self, row):
        t = self.save.teams[row]
        self._filters.update({"search": "", "league": t.league, "team": t.name, "type": "ALL", "age": "ALL",
                              "ovr": "ALL", "edited": False, "pos": "SKATERS"})
        self._apply_filters(keep_sel=False)
        self.navigate.emit("players")

    # ------------------------------------------------------------------ review + apply
    def _extra_items(self, p, extra):
        opts = PJ.potential_options(self._pot_group(p))
        name = {f: {o["value"]: self._pot_text(o) for o in opts[f]} for f in opts}
        out = []
        for k, v in extra.items():
            if k == "@target":
                out.append({"code": k, "label": "GROWTH TARGET", "from": v["from"], "to": v["to"],
                            "d": v["to"] - v["from"]})
            else:
                f = "tier" if k == "@tier" else "accuracy"
                out.append({"code": k, "label": "POTENTIAL" if k == "@tier" else "CONFIDENCE",
                            "from": name[f].get(v["from"], v["from"]), "to": name[f].get(v["to"], v["to"]), "d": 0})
        return out

    def _get_review(self):
        if not self.save or not self.draft:
            return {}
        groups = []
        bad = []
        for rec, c in sorted(self.draft.changes.items(), key=lambda kv: -self.rows[kv[0]]["ovr"]
                             if kv[0] in self.rows else 0):
            if rec not in self.rows:
                continue
            r, p = self.rows[rec], self.save.by_rec[rec]
            if c["ratings"] and self.save.check_mode(p, self.mode):
                bad.append(r["name"])
            groups.append({"rec": rec, "name": r["name"], "pos": r["pos"], "type": r["type"], "abbr": r["abbr"],
                           "ovr": self.base_c[rec]["FLFh"], "new": r["ovr"], "items": [
                               {"code": k, "label": R.label(p.kind, k).upper(), "from": v["from"], "to": v["to"],
                                "d": v["to"] - v["from"]} for k, v in c["ratings"].items()]
                           + self._extra_items(p, c.get("extra", {}))})
        n_r, n_p = self.draft.counts()
        try:
            size = (self.save_dir / self.slot / "DATA").stat().st_size
            from nhl27core.container import slot_quota
            quota = slot_quota(self.save_dir / self.slot)
        except (OSError, ValueError):
            size, quota = 0, 0
        lock = self._lock
        menu = self._menu_state()
        checks = [
            {"ok": menu in ("", "ok"),
             "text": "NHL 27 IS CLOSED" if not lock.blocked else "NHL 27 IS RUNNING · APPLY AT ITS MAIN MENU",
             "detail": "" if not lock.blocked else "exit without saving (or save & exit), then confirm in the apply dialog"},
            {"ok": not self.conflicts, "text": "SAVE UNCHANGED SINCE YOUR EDITS" if not self.conflicts
             else f"THE GAME SAVED SINCE YOUR EDITS · {len(self.conflicts)} TO CHECK", "detail": ""},
            {"ok": not bad, "text": f"ALL {n_p} EDITED PLAYER RECORD{'S' if n_p != 1 else ''} CONSISTENT" if not bad
             else f"{len(bad)} RECORD(S) INCONSISTENT: {', '.join(bad[:3])}", "detail": ""},
            {"ok": quota == 0 or size < quota, "text": f"FITS THE SLOT ({size / 1e6:.1f} OF {quota / 1e6:.1f} MB)",
             "detail": "checked again on the rebuilt file"},
            {"ok": True, "text": "A VERIFIED BACKUP IS MADE BEFORE AN UPDATE", "detail": ""}]
        if self.mode == "current":
            checks.append({"ok": False, "text": "THESE EDITS FADE BACK AS THE GAME SIMS",
                           "detail": "edit mode 'this season only' leaves the projection as it was, and the game pulls "
                                     "live ratings back to it; 'keep progress' makes them last"})
        n_split = sum(1 for rec in self.draft.changes if rec in self.rows and self.save.split(self.save.by_rec[rec], True))
        parked = [{"text": f"{x['ratings']} CHANGE{'S' if x['ratings'] != 1 else ''} FOR "
                           f"{x['players']} PLAYER{'S' if x['players'] != 1 else ''} · "
                           f"{franchise_label(x['franchise']) or 'AN EARLIER FRANCHISE'}",
                   "when": short_time(x["parked"]) if x["parked"] else ""} for x in self._parked]
        return {"groups": groups, "ratings": n_r, "players": n_p, "conflicts": self.conflicts, "checks": checks,
                "mode": self.mode, "splitPlayers": n_split, "parked": parked,
                "parkedDir": str(self.home.sub("drafts") / "parked"),
                "lockedCount": sum(1 for v in self.problem.values() if v),
                "canApply": n_r > 0 and not self.conflicts and not bad and not self._busy}

    review = Property("QVariantMap", _get_review, notify=reviewChanged)

    @Slot(int, bool)
    def resolveConflict(self, i, keep_mine):
        if 0 <= i < len(self.conflicts):
            self.draft.resolve(self.conflicts[i], keep_mine, self.save)
            self._after_conflicts()

    @Slot(bool)
    def resolveAll(self, keep_mine):
        for c in list(self.conflicts):
            self.draft.resolve(c, keep_mine, self.save)
        self._after_conflicts()

    def _after_conflicts(self):
        self.conflicts = self.draft.reconcile(self.save, self.base_hash)
        if not self.conflicts:
            self.draft.rebase(self.base_hash)
        for rec in list(self.rows):
            if rec in self.draft.changes or self.rows[rec]["pending"]:
                self._recalc(rec)
                self.model.changed(rec)
        self._build_card_values()
        for sig in (self.headerChanged, self.reviewChanged, self.dashboardChanged):
            sig.emit()

    @Slot(str)
    def setEditMode(self, mode):
        if mode not in ("current", "progression") or mode == self.mode or not self.save:
            return
        self.mode = mode
        self.home.save_settings(edit_mode=mode)
        s = self.save
        self.problem = {p.rec: s.check_mode(p, mode) for p in s.players}
        for rec in self.rows:
            self.rows[rec]["locked"] = self.problem.get(rec) is not None
        self.model.reset(self.model.recs)
        self._build_card_layout()
        self._build_card_values()
        self._dash = {}
        for sig in (self.headerChanged, self.reviewChanged, self.dashboardChanged, self.applyChanged,
                    self.filtersChanged):
            sig.emit()
        self.toast.emit("edit mode: keep progress (edits last)" if mode == "progression"
                        else "edit mode: this season only (the game pulls these edits back as it sims)",
                        "info" if mode == "progression" else "warn")

    def _get_apply(self):
        info = dict(self._apply)
        if self.save:
            nxt = self.folder.next_free_slot()
            n_r, n_p = self.draft.counts() if self.draft else (0, 0)
            info.update({"ratings": n_r, "players": n_p, "slot": self.slot, "title": self.save.title.upper(),
                         "inPlaceOk": is_writable_slot(self.slot),
                         "inPlaceWhy": "" if is_writable_slot(self.slot) else "THE GAME'S OWN BACKUP POOL IS NEVER WRITTEN",
                         "newSlot": nxt[0] if nxt else "", "newTitle": nxt[1].upper() if nxt else "",
                         "free": self.folder.free_slots(), "default": "newslot",
                         "running": self._lock.blocked, "confirmed": self._menu_confirmed,
                         "quiet": (not self._lock.blocked) or self.folder.folder_quiet(),
                         "listCur": self._list_name(self.slot),
                         "listNew": self._list_name(nxt[0]) if nxt else "",
                         "mode": self.mode})
        return info

    applyInfo = Property("QVariantMap", _get_apply, notify=applyChanged)

    # ------------------------------------------------------------------ trades / signings -> a new slot (txwrite)
    TX_CAVEATS = {
        "sign": ["SIM ONE DAY BEFORE USING THE GAME'S FREE-AGENT SCREENS: HE STILL SHOWS THERE UNTIL THEN",
                 "HIS MORALE MAY SHOW TERRIBLE (NOT WRITTEN)"],
        "trade": ["CPU CLUBS' LINES ARE RE-BUILT BY THE GAME; YOUR LINES KEEP THESE SLOTS (THE GAME DOESN'T RE-RUN THEM)"],
        "identity": [],
        "all": ["THE GAME ADDS ITS USUAL BACKUP ENTRIES WHEN IT LOADS AND SAVES"]}

    def _tx_listed(self, slot: str) -> str:
        """How the game lists a slot: 'FRANCHISE MODE n : <user name>'."""
        try:
            n = int(slot.replace("BeAGM", "")) + 1
        except ValueError:
            return slot
        user = (self.save.meta.get("UserName") or "").upper() if self.save else ""
        return f"FRANCHISE MODE {n}" + (f" : {user}" if user else "")

    # ------------------------------------------------------------------ identity edits
    ID_TP = ("type", "position")
    ID_BIO = ("jersey", "born", "first", "last", "hometown")
    LINE_POS = {0: "C", 1: "LW", 2: "RW", 3: "LD", 4: "RD", 5: "G"}

    def _identity_now(self, p) -> dict:
        rec = self.save.rec_bytes(p, original=True)
        lp = rec[0x1AD] - 256 if rec[0x1AD] > 127 else rec[0x1AD]
        group = "G" if p.kind == "goalie" else ("D" if p.pos == "D" else "F")
        town = bytes(rec[0:40]).split(b"\0", 1)[0].decode("utf-8", "replace")
        return {"rec": p.rec, "pid": p.pid, "name": p.name.upper(), "first": p.first, "last": p.last, "kind": p.kind,
                "group": group, "jersey": p.jersey or 0, "position": self.LINE_POS.get(lp, p.pos), "type": rec[0x1DF],
                "born": f"{rec[0x135] + 1900:04d}-{rec[0x133] + 1:02d}-{rec[0x132] + 1:02d}", "hometown": town}

    @Slot(int, result="QVariantMap")
    def identityOf(self, rec):
        """The selected player's identity fields for the editor (current values + the type choices per group)."""
        p = self.save.by_rec.get(rec) if self.save else None
        if p is None:
            return {}
        out = self._identity_now(p)
        tn = {int(k): v for k, v in IE.TYPE_NAMES.items()}
        out["types"] = {"F": [[t, tn.get(t, str(t)).upper()] for t in range(5, 11)],
                        "D": [[t, tn.get(t, str(t)).upper()] for t in range(1, 5)],
                        "G": [[t, IE.G_TYPE_NAMES.get(t, str(t)).upper()] for t in (1, 2)]}
        out["positions"] = [] if p.kind == "goalie" else ["C", "LW", "RW", "LD", "RD"]
        return out

    @Slot("QVariantMap")
    def txIdentity(self, spec):
        """Open the 'identity edits -> new slot' dialog for one player: spec {rec, edit: {changed fields}}."""
        if self.save is None or self._busy:
            return
        rec = int(spec.get("rec", -1))
        p = self.save.by_rec.get(rec)
        edit = dict(spec.get("edit") or {})
        for k in ("type", "jersey"):
            if k in edit:
                edit[k] = int(edit[k])
        self._txs = {"kind": "identity", "rec": rec, "edit": edit, "name": p.name.upper() if p else ""}
        self._tx_preflight()

    def _identity_lines(self, p, edit, tp_plan) -> tuple[list, list]:
        now = self._identity_now(p)
        lines, warns = [], []
        tn = lambda t: (IE.G_TYPE_NAMES if p.kind == "goalie" else IE.TYPE_NAMES).get(t, str(t)).upper()  # noqa: E731
        if "jersey" in edit:
            lines.append(f"JERSEY #{now['jersey']} → #{edit['jersey']}")
        if "position" in edit:
            lines.append(f"POSITION {now['position']} → {edit['position']}")
            if now["group"] != "G" and (edit["position"] in ("LD", "RD")) != (now["group"] == "D"):
                warns.append("PLACE HIM ON A " + ("D PAIR" if edit["position"] in ("LD", "RD") else "FORWARD LINE")
                             + " IN EDIT LINES")
        if "type" in edit:
            ov = (getattr(tp_plan, "overalls", {}) or {}).get(p.pid) or {}
            o0, o1 = ov.get("live_before"), ov.get("live_after")
            lines.append(f"TYPE {tn(now['type'])} → {tn(edit['type'])}"
                         + (f" · OVERALL {o0} → {o1}" if o0 is not None and o1 is not None else ""))
            if FOG.status(self.save)["on"]:
                warns.append("FOG OF WAR IS ON: THE CARD SHOWS YOUR SCOUTS' REPORT UNTIL THEY REFRESH IT")
        if "born" in edit:
            a0, a1 = p.age(self.save.date), None
            try:
                y, m, d = (int(x) for x in edit["born"].split("-"))
                dt = self.save.date
                a1 = dt.year - y - ((dt.month, dt.day) < (m, d))
            except (ValueError, AttributeError):
                pass
            lines.append(f"BORN {now['born']} → {edit['born']}" + (f" · AGE {a0} → {a1}" if a1 is not None else ""))
            if a0 is not None and a1 is not None and (a0 < 27) != (a1 < 27):
                warns.append("TURNS 27: UFA AT CONTRACT EXPIRY · POTENTIAL SHOWS EXACT" if a1 >= 27
                             else "UNDER 27 AGAIN: RFA AT CONTRACT EXPIRY")
        if "first" in edit or "last" in edit:
            lines.append(f"NAME {p.name.upper()} → {edit.get('first', p.first).upper()} {edit.get('last', p.last).upper()}")
        if "hometown" in edit:
            lines.append(f"HOMETOWN {now['hometown'] or '–'} → {edit['hometown'].upper()}")
            warns.append("THE GAME'S SCREENS DON'T SHOW A HOMETOWN")
        return lines, warns

    def _tx_spec(self) -> dict | None:
        sp = getattr(self, "_txs", None)
        if not sp or self.save is None:
            return None
        by = self.save.by_rec
        if sp["kind"] == "identity":
            p = by.get(sp["rec"])
            if p is None or not sp["edit"]:
                return None
            tp = {k: v for k, v in sp["edit"].items() if k in self.ID_TP}
            bio = {k: v for k, v in sp["edit"].items() if k in self.ID_BIO}
            if "hometown" in bio:
                bio["hometown"] = str(bio["hometown"]).upper()
            return {"kind": "identity", "pid": p.pid,
                    "edits": [{str(p.pid): tp} if tp else {}, {str(p.pid): bio} if bio else {}]}
        if sp["kind"] == "sign":
            p = by.get(sp["rec"])
            return {"kind": "sign", "pid": p.pid, "years": sp["years"], "cap": sp["cap"]} if p else None
        A = [by[r].pid for r in sp.get("recsA", []) if r in by]
        B = [by[r].pid for r in sp.get("recsB", []) if r in by]
        return {"kind": "trade", "a": A, "b": B, "picks": [tuple(x) for x in sp.get("picks", [])]} if A and B else None

    def _identity_preflight(self, tx) -> dict:
        p = self.save.by_rec[self._txs["rec"]]
        reasons, warnings, tp_plan = [], [], None
        for i, ed in enumerate(tx["edits"]):
            if not ed:
                continue
            for key in next(iter(ed.values())):
                gate = {"born": "birth", "first": "name", "last": "name"}.get(key, key)
                if not IE.PROVEN.get(gate, False):
                    reasons.append(f"{key}: not proven in the game yet")
            try:
                pl = IE.plan(self.save, ed)
            except (IE.MixedEdits, ValueError) as e:
                reasons.append(str(e))
                continue
            reasons += [str(text) for _, _, text in pl.refusals]
            if i == 0:
                tp_plan = pl
                warnings += [w for w in pl.warnings]
        lines, warns = self._identity_lines(p, self._txs["edit"], tp_plan)
        return {"reasons": reasons, "lines": lines, "warnings": warns + warnings}

    def _tx_preflight(self):
        tx = self._tx_spec()
        sp = self._txs
        if tx is None:
            self._tx = {"state": "refused", "kind": sp.get("kind", ""),
                        "reasons": list(sp.get("extra", [])) or (["nothing changed"] if sp.get("kind") == "identity"
                                                                  else ["pick one player on each side"])}
            self.txChanged.emit()
            return
        r = TX.preflight(self.save, tx) if tx["kind"] != "identity" else self._identity_preflight(tx)
        lock = self.folder.lock()
        reasons = list(sp.get("extra", [])) + list(r["reasons"])
        if lock.blocked:
            reasons.insert(0, f"{lock.text}: quit the game first")
        nxt = self.folder.next_free_slot()
        if not nxt:
            reasons.append("no free franchise slot (BeAGM0-11 are all used)")
        n_r, _ = self.draft.counts() if self.draft else (0, 0)
        self._tx = {"state": "confirm" if not reasons else "refused", "kind": tx["kind"], "reasons": reasons,
                    "lines": [x.upper() for x in r["lines"]], "warnings": [x.upper() for x in r["warnings"]],
                    "caveats": self.TX_CAVEATS.get(tx["kind"], []) + self.TX_CAVEATS["all"],
                    "target": nxt[0] if nxt else "", "listed": self._tx_listed(nxt[0]) if nxt else "",
                    "source": self.slot, "pending": n_r,
                    "years": sp.get("years", 0), "cap": sp.get("cap", 0), "name": sp.get("name", ""),
                    "minimum": TX.Editor(self.save).minimum if tx["kind"] == "sign" else 0}
        if tx["kind"] == "identity":
            self._tx["caveats"] = self.TX_CAVEATS["all"]
        self.txChanged.emit()

    def _get_tx(self):
        return dict(getattr(self, "_tx", None) or {"state": "idle"})

    txInfo = Property("QVariantMap", _get_tx, notify=txChanged)

    @Slot(int, int, int)
    def txSign(self, rec, years, cap):
        """Open the 'sign -> new slot' dialog for a free agent with these terms (preflight only, nothing written)."""
        if self.save is None or self._busy:
            return
        p = self.save.by_rec.get(rec)
        self._txs = {"kind": "sign", "rec": rec, "years": max(1, min(8, years)), "cap": cap,
                     "name": p.name.upper() if p else ""}
        self._tx_preflight()

    @Slot(int, int)
    def txTerms(self, years, cap):
        sp = getattr(self, "_txs", None)
        if sp and sp["kind"] == "sign" and self._tx.get("state") in ("confirm", "refused"):
            sp["years"], sp["cap"] = max(1, min(8, years)), max(0, cap)
            self._tx_preflight()

    @Slot("QVariantMap")
    def txTrade(self, spec):
        """Open the 'trade -> new slot' dialog: {recsA, recsB, picks: [[year, round, orig club, from club], ...]}."""
        if self.save is None or self._busy:
            return
        self._txs = {"kind": "trade", "recsA": [int(x) for x in spec.get("recsA", [])],
                     "recsB": [int(x) for x in spec.get("recsB", [])],
                     "picks": [list(map(int, x)) for x in spec.get("picks", [])], "name": spec.get("name", ""),
                     "extra": [str(x) for x in spec.get("extra", [])]}
        self._tx_preflight()

    @Slot()
    def txConfirm(self):
        if self._tx.get("state") != "confirm" or self._busy:
            return
        tx = self._tx_spec()
        self._busy = "WRITING"
        self._tx = dict(self._tx, state="working")
        self.txChanged.emit()
        self.headerChanged.emit()
        slot, base = self.slot, self.base_hash

        def work():
            try:
                if tx["kind"] == "identity":
                    res = self.folder.save_identity_as_new_slot(slot, tx["edits"], base)
                else:
                    res = self.folder.save_tx_as_new_slot(slot, tx, base)
                self._worked.emit({"kind": "tx", "ok": True, "res": res})
            except TX.Refused as e:
                self._worked.emit({"kind": "tx", "ok": False, "text": "; ".join(e.reasons)})
            except IE.Refused as e:
                self._worked.emit({"kind": "tx", "ok": False, "text": "; ".join(str(r[2]) for r in e.refusals)})
            except store.SaveChanged as e:
                self._worked.emit({"kind": "tx", "ok": False, "text": str(e)})
            except Exception as e:                               # noqa: BLE001
                self._worked.emit({"kind": "tx", "ok": False, "text": str(e), "trace": traceback.format_exc()})
        threading.Thread(target=work, daemon=True).start()

    @Slot()
    def txClose(self):
        if self._tx.get("state") != "working":
            self._tx = {"state": "idle"}
            self.txChanged.emit()

    @Slot()
    def txOpen(self):
        """Open the slot just written (your current slot stays as it was)."""
        slot = self._tx.get("written")
        if slot and not self._busy:
            self._tx = {"state": "idle"}
            self.txChanged.emit()
            self.load_slot(slot, snapshot=True, then=lambda: self.navigate.emit("dashboard"))

    @Slot()
    def prepareApply(self):
        self._apply = {"state": "choose"}
        self.applyChanged.emit()

    @Slot()
    def closeApply(self):
        if self._apply.get("state") != "working":
            self._apply = {"state": "idle"}
            self._menu_confirmed = False
            self.applyChanged.emit()

    @Slot(str)
    def applyChanges(self, target):
        hdr = self._get_header()
        if not hdr["canApply"] or self._busy:
            self.toast.emit("nothing to apply, or the game is running", "warn")
            return
        if target == "inplace" and not is_writable_slot(self.slot):
            self.toast.emit("this slot is the game's backup pool; save as a new slot instead", "warn")
            return
        if self._lock.blocked and not self._menu_confirmed:
            self.toast.emit("NHL 27 is running: confirm you're at its main menu first", "warn")
            return
        self._apply_running = self._lock.blocked
        self._busy = "APPLYING"
        self._apply = {"state": "working", "target": target, "step": "BACKING UP · BUILDING · VERIFYING"}
        self.applyChanged.emit()
        self.headerChanged.emit()
        changes, change_list, base = self.draft.flat(), self.draft.change_list(), self.draft.base_hash
        slot, mode = self.slot, self.mode
        threading.Thread(target=self._apply_worker, args=(target, slot, changes, change_list, base, mode),
                         daemon=True).start()

    def _apply_worker(self, target, slot, changes, change_list, base, mode):
        try:
            if target == "inplace":
                res = self.folder.update_in_place(slot, changes, change_list, base, mode=mode)
            else:
                res = self.folder.save_as_new_slot(slot, changes, change_list, base, mode=mode)
            self._worked.emit({"kind": "apply", "ok": True, "res": res})
        except store.SaveChanged as e:
            self._worked.emit({"kind": "apply", "ok": False, "changed": True, "text": str(e)})
        except Exception as e:                                   # noqa: BLE001
            self._worked.emit({"kind": "apply", "ok": False, "text": str(e), "trace": traceback.format_exc()})

    @Slot(object)
    def _on_worked(self, out):
        self._busy = ""
        kind = out["kind"]
        if kind == "apply":
            if out["ok"]:
                res = out["res"]
                self.draft.clear()
                lines = []
                kp = " (KEEP-PROGRESS MODE)" if res.get("mode") == "progression" else ""
                if res["op"] == "update":
                    lines = [f"{self.slot} UPDATED AND VERIFIED" + kp, "BACKUP: " + Path(res["backup"]).name,
                             f"LOAD {self._list_name(self.slot)} NOW"]
                    nxt_slot = self.slot
                else:
                    lines = [f"WROTE {res['slot']} AND VERIFIED" + kp,
                             f"IN THE GAME'S LIST: {self._list_name(res['slot'])} · SAME DATE AND TIME AS "
                             f"{self._list_name(self.slot)}", f"{self._list_name(self.slot)} IS UNCHANGED",
                             f"LOAD {self._list_name(res['slot'])} NOW"]
                    nxt_slot = res["slot"]
                if getattr(self, "_apply_running", False):         # watch for the load (or an overwrite)
                    self._watch = {"slot": nxt_slot, "hash": res["hash"], "sig": self._slot_sig(nxt_slot),
                                   "profile": self._profile_sig(), "t": time.time()}
                self._menu_confirmed = False
                self._apply = {"state": "done", "lines": lines}
                self.applyChanged.emit()
                self.load_slot(nxt_slot, snapshot=True, then=lambda: self.navigate.emit("dashboard"))
            else:
                self._apply = {"state": "failed", "lines": [out["text"]], "changed": out.get("changed", False)}
                self._menu_confirmed = False
                self.applyChanged.emit()
                if out.get("changed"):
                    self.load_slot(self.slot, snapshot=False, then=lambda: self.navigate.emit("review"))
        elif kind == "tx":
            if out["ok"]:
                res = out["res"]
                self._tx = dict(self._tx, state="done", written=res["slot"],
                                lines=[f"WROTE {res['slot']} AND VERIFIED", f"IN-GAME: LOAD {self._tx_listed(res['slot'])}",
                                       f"{self.slot} IS UNCHANGED"] + [x.upper() for x in res.get("lines", [])])
            else:
                self._tx = dict(self._tx, state="failed", lines=[out["text"].upper()])
            self.txChanged.emit()
        elif kind in ("restore", "backup"):
            if out["ok"]:
                self.toast.emit(out["text"], "ok")
                if kind == "restore" and out.get("slot") == self.slot:
                    self.load_slot(self.slot, snapshot=False)
            else:
                self.toast.emit(out["text"], "error")
            self._saves_sel = out.get("slot", self._saves_sel)
            self.savesChanged.emit()
        elif kind == "csv":
            self.toast.emit(out["text"], "ok" if out["ok"] else "error")
        self.headerChanged.emit()
        self.reviewChanged.emit()
        self.dashboardChanged.emit()

    # ------------------------------------------------------------------ franchise picker (the first screen)
    def _picker_entry(self, s: dict) -> dict:
        """One slot of list_slots for the picker: identity + colours now (cheap), history later (worker)."""
        try:
            ident = identity_of(self.save_dir / s["slot"])
        except (OSError, ValueError):
            ident = {"team": "", "gm": "", "date": ""}
        fb = palette.fallback_for(ident["team"]) or {}
        pal = palette.team_palette(fb.get("primary", palette.NEUTRAL["primary"]),
                                   fb.get("secondary", palette.NEUTRAL["secondary"]))
        try:
            date = game_date(datetime.date.fromisoformat(ident["date"]))
        except ValueError:
            date = s.get("detail", "").upper()
        return {"slot": s["slot"], "group": s["group"], "title": (s.get("title") or s["slot"]).upper(),
                "team": (ident["team"] or "UNKNOWN TEAM").upper(), "teamName": ident["team"],
                "gm": ident["gm"].upper(), "abbr": fb.get("abbr", ""), "fill": pal["badge"], "ring": pal["badgeRing"],
                "accent": pal["accent"], "date": date, "dateIso": ident["date"], "mtime": s.get("mtime", 0),
                "time": short_time(s["mtime"]) if s.get("mtime") else "", "open": s["slot"] == self.slot and
                self.save is not None, "state": "loading", "history": "", "flag": "", "flagShort": "", "flagKind": "",
                "detail": "", "pending": ""}

    def _build_picker(self, entries: list[dict], pool: list[dict], sel: str | None = None,
                      pool_open: bool = False) -> dict:
        """Group main slots by team + GM (the newest in-game date leads, older checkpoints under it), the game's
        backup pool apart. sel: the slot to preselect (switching: the open one); None = launch: the newest save of
        the team + GM opened last (the newest save, not the last one opened)."""
        groups: list[dict] = []
        for e in entries:
            g = next((g for g in groups if same_people({"team": g["teamName"], "gm": g["gm"]},
                                                        {"team": e["teamName"], "gm": e["gm"]})), None)
            if g is None:
                g = {"teamName": e["teamName"], "team": e["team"], "gm": e["gm"], "items": []}
                groups.append(g)
            g["items"].append(e)
        for g in groups:
            g["items"].sort(key=lambda e: (e["dateIso"], e["mtime"]), reverse=True)
            g["lead"], g["older"] = g["items"][0], g["items"][1:]
            g["newest"] = max(e["mtime"] for e in g["items"])
            g["count"] = len(g["items"])
        every = entries + pool
        if sel not in {e["slot"] for e in every}:
            last = self.home.settings().get("last_slot")
            mine = next((g for g in groups if any(e["slot"] == last for e in g["items"])), None)
            if mine is not None:
                sel = mine["lead"]["slot"]                       # the newest save of the last franchise's team + GM
            elif last in {e["slot"] for e in pool}:
                sel = last                                       # a game backup was opened last
            elif groups:
                sel = max(groups, key=lambda g: g["newest"])["lead"]["slot"]
            else:
                sel = pool[0]["slot"] if pool else ""
        groups.sort(key=lambda g: (all(e["slot"] != sel for e in g["items"]), -g["newest"]))
        for g in groups:
            del g["items"]
        pool = sorted(pool, key=lambda e: e["slot"])
        order = [e["slot"] for g in groups for e in [g["lead"], *g["older"]]] + \
                ([e["slot"] for e in pool] if pool_open or any(e["slot"] == sel for e in pool) else [])
        pending = ""
        if self.save is not None and self.draft and self.draft.changes:
            n_r, n_p = self.draft.counts()
            pending = (f"YOUR {plural(n_r, 'PENDING CHANGE')} FOR {self.save.title.upper()} ({self.slot}) STAY "
                       f"SAVED AS A DRAFT")
        return {"state": "loading", "groups": groups, "pool": pool, "poolOpen": pool_open or any(
                    e["slot"] == sel for e in pool), "sel": sel, "order": order, "pending": pending,
                "current": self.slot if self.save is not None else "",
                "currentTitle": self.save.title.upper() if self.save is not None else "",
                "folder": str(self.save_dir), "count": len(entries)}

    def _slot_history(self, slot: str) -> dict:
        """History state of a slot for the picker (read only: nothing is recorded or copied)."""
        slot_dir = self.save_dir / slot
        content = store.read_tree(slot_dir)
        h = store.tree_hash(content)[0]
        fr = self.home.franchise_now(slot_dir, content=content, h=h, record=False)
        allc = self.home.all_copies(slot, self.save_dir)
        known = fr["change"] != "new"
        mine = [m for m in allc if known and m["franchise"]["id"] == fr["id"]]
        n_s = sum(m["kind"] == "snapshots" for m in mine)
        n_b = sum(m["kind"] == "backups" for m in mine)
        out = {"state": fr["change"], "flag": "", "flagShort": "", "flagKind": "", "detail": "", "pending": ""}
        ed = self.home.edited_at(slot, h)                # the game's list keeps the source's date and time
        out["edited"] = short_time(ed) if ed else ""
        try:
            d = json.loads(draft_path(self.home, self.save_dir, slot).read_text(encoding="utf-8"))
            if d.get("save_dir") != str(self.save_dir.resolve()):
                d = {}
        except (OSError, ValueError):
            d = {}
        n_r = sum(len(c.get("ratings", {})) for c in d.get("changes", {}).values())
        owner = (d.get("franchise") or {}).get("id") or ((fr.get("previous") or {}).get("id") if n_r else None)
        if n_r and known and owner in (None, fr["id"]):
            out["pending"] = plural(n_r, "PENDING EDIT")
        elif n_r:
            out["pending"] = f"{plural(n_r, 'PENDING EDIT')} OF AN EARLIER FRANCHISE: PARKED WHEN OPENED"
        back = [x for x in parked_drafts(self.home, self.save_dir, slot) if known and x["franchise"].get("id") == fr["id"]]
        if back and not (n_r and owner == fr["id"]):
            out["pending"] = (out["pending"] + " · " if out["pending"] else "") + \
                f"{plural(back[0]['ratings'], 'PARKED EDIT')} COME BACK WHEN OPENED"
        parts = [plural(n_s, "SNAPSHOT") if n_s else "", plural(n_b, "BACKUP") if n_b else ""]
        out["history"] = " · ".join(x for x in parts if x) or "NO HISTORY YET"
        # a slot that held another franchise before is not flagged (a deleted save was meant to
        # go); its history is still kept apart silently (identity.py, parked drafts)
        if fr["change"] == "restored":
            out["flag"], out["flagShort"], out["flagKind"] = "RESTORED COPY", "RESTORED", "info"
            out["detail"] = f"{slot} HOLDS {franchise_label(fr['identity'])} AGAIN: ITS OWN HISTORY COMES BACK."
        return out

    def _picker_worker(self, gen: int, slots: list[str]):
        res = {}
        for slot in slots:
            try:
                res[slot] = self._slot_history(slot)
            except Exception as e:                               # noqa: BLE001
                res[slot] = {"state": "error", "history": f"COULD NOT READ: {str(e).upper()}", "flag": "",
                             "flagShort": "", "flagKind": "", "detail": "", "pending": ""}
        self._pickerReady.emit((gen, res))

    @Slot(object)
    def _on_picker(self, payload):
        gen, res = payload
        if gen != self._picker_gen:
            return
        for e in [x for g in self._picker.get("groups", []) for x in [g["lead"], *g["older"]]] + \
                self._picker.get("pool", []):
            e.update(res.get(e["slot"], {}))
        self._picker["state"] = "ready"
        self.pickerChanged.emit()

    @Slot()
    def showPicker(self):
        """The franchise picker: every franchise slot with its team, GM, in-game date and history state."""
        slots = store.list_slots(self.save_dir)
        entries = [self._picker_entry(s) for s in slots if s["group"] == "franchise"]
        pool = [self._picker_entry(s) for s in slots if s["group"] == "backup-pool"]
        self._picker_gen += 1
        # preselect the open franchise (switch), else the last one opened (launch); the pool starts collapsed
        self._picker = self._build_picker(entries, pool, self.slot if self.save is not None else None, False)
        self._picker["open"] = True
        if self._loading and self.save is None:                 # launch: no slot is being read
            self._set_loading(False)
        if not entries and not pool:
            self._picker["state"] = "ready"
            self._picker["error"] = f"NO FRANCHISE SAVES IN {self.save_dir}".upper()
        else:
            threading.Thread(target=self._picker_worker, args=(self._picker_gen, [e["slot"] for e in entries + pool]),
                             daemon=True).start()
        self.pickerChanged.emit()
        self.navigate.emit("picker")

    picker = Property("QVariantMap", lambda self: self._picker, notify=pickerChanged)

    @Slot(str)
    def selectPick(self, slot):
        self._picker["sel"] = slot
        self.pickerChanged.emit()

    @Slot(int)
    def movePick(self, delta):
        order = self._picker.get("order", [])
        if not order:
            return
        i = order.index(self._picker["sel"]) if self._picker.get("sel") in order else -1
        self.selectPick(order[max(0, min(len(order) - 1, i + delta))])

    @Slot()
    def togglePickerPool(self):
        p = self._picker
        p["poolOpen"] = not p.get("poolOpen")
        pool = [e["slot"] for e in p.get("pool", [])]
        p["order"] = [x for x in p.get("order", []) if x not in pool] + (pool if p["poolOpen"] else [])
        if not p["poolOpen"] and p.get("sel") in pool:
            p["sel"] = p["order"][0] if p["order"] else ""
        self.pickerChanged.emit()

    @Slot(str)
    def pickFranchise(self, slot):
        """Open the picked franchise (the snapshot and history start only now)."""
        if not slot:
            return
        self._picker["open"] = False
        self.pickerChanged.emit()
        if slot == self.slot and self.save is not None:
            self.navigate.emit("dashboard")
            return
        if self.draft and self.draft.changes and self.save is not None:
            self.toast.emit(f"your {self.draft.counts()[0]} pending change(s) for {self.slot} stay saved as a draft",
                            "info")
        self.load_slot(slot, snapshot=True, then=lambda: self.navigate.emit("dashboard"))

    @Slot(result=bool)
    def closePicker(self):
        """Back to the open franchise (False when none is open: the picker stays)."""
        if self.save is None:
            return False
        self._picker["open"] = False
        self.pickerChanged.emit()
        return True

    # ------------------------------------------------------------------ saves & backups
    def _get_saves(self):
        slots = store.list_slots(self.save_dir)
        sel = self._saves_sel or self.slot or (slots[0]["slot"] if slots else "")
        groups = []
        for g, title in (("franchise", "YOUR FRANCHISES"), ("backup-pool", "GAME'S OWN BACKUP POOL · NEVER WRITTEN BY THE MANAGER"),
                         ("roster", "CUSTOM ROSTERS")):
            items = [{"slot": s["slot"], "title": s["title"].upper(), "sub": s["subtitle"].upper(),
                      "detail": s["detail"].upper(), "time": short_time(s["mtime"]) if s["mtime"] else "",
                      "open": s["slot"] == self.slot, "group": g} for s in slots if s["group"] == g]
            if items:
                groups.append({"title": title, "items": items})
        # which franchise the slot holds now (not recorded here: only opening a slot or copying it records)
        cur_hash, cur_fr = "", None
        try:
            if sel and (self.save_dir / sel).is_dir():
                content = store.read_tree(self.save_dir / sel)
                cur_hash = store.tree_hash(content)[0]
                cur_fr = self.home.franchise_now(self.save_dir / sel, content=content, h=cur_hash, record=False)
        except Exception:                                        # noqa: BLE001
            cur_hash, cur_fr = "", None
        cur_id = cur_fr["id"] if cur_fr and cur_fr["change"] != "new" else None   # a provisional id owns no copies
        by_fr: dict[str, dict] = {}                              # franchise id -> {"who", "dates", "items"}
        for m in (self.home.all_copies(sel, self.save_dir) if sel else []):
            what = {"before-apply": "BEFORE APPLY", "before-restore": "BEFORE RESTORE", "manual": "BACKUP",
                    "open": "SNAPSHOT"}.get(m.get("reason"), m.get("reason", "").upper())
            if m.get("reason") == "before-apply":
                names = [c["name"].split(" ")[-1].upper() for c in m.get("changes", [])]
                n = sum(len(c.get("items", [])) for c in m.get("changes", []))
                sub = (", ".join(names[:3]) + (" +" + str(len(names) - 3) if len(names) > 3 else "")
                       + f" · {n} RATING{'S' if n != 1 else ''}") if names else ""
            elif m.get("reason") == "manual":
                sub = (m.get("label") or "").upper()
            else:
                sub = ""
            fr = m["franchise"]
            g = by_fr.setdefault(fr["id"], {"who": franchise_label({**fr, "date": ""}), "dates": set(), "items": []})
            if fr.get("date"):
                g["dates"].add(fr["date"])
            g["items"].append({"path": m["path"], "time": short_time(m["time"]), "what": what, "sub": sub,
                               "detail": (m.get("detail") or "").upper(), "kind": m["kind"],
                               "same": bool(cur_hash) and m.get("hash") == cur_hash, "earlier": fr["id"] != cur_id,
                               "who": g["who"]})
        # all_copies is newest first: the slot's franchise now first, then earlier ones by their newest copy
        order = sorted(by_fr, key=lambda f: f != cur_id)
        headers = len(by_fr) > 1 or (bool(by_fr) and cur_fr is not None and cur_id is None)
        copies = []
        for fid in order:
            g = by_fr[fid]
            if headers:
                ds = sorted(g["dates"])
                span = ""
                if ds:
                    a, z = (game_date(datetime.date.fromisoformat(x)) for x in (ds[0], ds[-1]))
                    span = a if a == z else f"{a} → {z}"
                n = len(g["items"])
                copies.append({"header": True, "path": "#" + fid, "earlier": fid != cur_id,
                               "title": ("THIS FRANCHISE" if fid == cur_id else "EARLIER FRANCHISE IN THIS SLOT")
                               + " · " + (g["who"] or "UNKNOWN"),
                               "sub": " · ".join(x for x in (f"IN-GAME {span}" if span else "",
                                                             f"{n} COP{'Y' if n == 1 else 'IES'}",
                                                             "" if fid == cur_id else "STILL RESTORABLE") if x)})
            copies.extend(g["items"])
        n_copies = sum(1 for c in copies if not c.get("header"))
        size = sum(f.stat().st_size for f in (self.home.root / "backups").rglob("*") if f.is_file()) + \
            sum(f.stat().st_size for f in (self.home.root / "snapshots").rglob("*") if f.is_file())
        s = next((x for x in slots if x["slot"] == sel), None)
        return {"groups": groups, "sel": sel, "selTitle": (s["title"] if s else sel).upper(),
                "selGroup": s["group"] if s else "", "copies": copies, "notices": self._notices,
                "writable": is_writable_slot(sel), "folder": str(self.save_dir), "home": str(self.home.root),
                "now": franchise_label(cur_fr["identity"]) if cur_fr else "",
                "usage": f"{n_copies} COP{'Y' if n_copies == 1 else 'IES'} · {size / 1e6:.1f} MB IN TOTAL", "error": self._error,
                "game": "running" if self._lock.blocked else "closed"}

    saves = Property("QVariantMap", _get_saves, notify=savesChanged)

    @Slot(str)
    def selectSaveSlot(self, slot):
        self._saves_sel = slot
        self.savesChanged.emit()

    @Slot(str)
    def openSlot(self, slot):
        if self.draft and self.draft.changes and slot != self.slot:
            self.toast.emit(f"your {self.draft.counts()[0]} pending change(s) for {self.slot} are kept", "info")
        self.load_slot(slot, snapshot=True, then=lambda: self.navigate.emit("dashboard"))

    @Slot(str, str)
    def backupNow(self, slot, label):
        def work():
            try:
                m = self.folder.backup_now(slot, label)
                self._worked.emit({"kind": "backup", "ok": True, "slot": slot,
                                   "text": f"backed up {slot} ({Path(m['path']).name}), verified"})
            except Exception as e:                               # noqa: BLE001
                self._worked.emit({"kind": "backup", "ok": False, "slot": slot, "text": f"backup failed: {e}"})
        threading.Thread(target=work, daemon=True).start()

    @Slot(str, str)
    def restoreCopy(self, slot, path):
        man = next((m for k in ("backups", "snapshots") for m in self.home.copies(k, slot, self.save_dir)
                    if m["path"] == path), None)
        if not man:
            self.toast.emit("that copy is gone", "error")
            return
        if self.draft and self.draft.changes and slot == self.slot:
            self.toast.emit("pending changes stay pending; they are checked against the restored save", "info")
        self._busy = "RESTORING"
        self.headerChanged.emit()

        def work():
            try:
                res = self.folder.restore(slot, man)
                self._worked.emit({"kind": "restore", "ok": True, "slot": slot,
                                   "text": f"restored {slot} from {Path(path).name}; the previous state is in "
                                           f"{Path(res['backup']).name if res['backup'] else 'no backup (slot was empty)'}"})
            except Exception as e:                               # noqa: BLE001
                self._worked.emit({"kind": "restore", "ok": False, "slot": slot, "text": f"restore refused: {e}"})
        threading.Thread(target=work, daemon=True).start()

    @Slot()
    def chooseFolders(self):
        QCoreApplication.exit(64)                    # app/main.py: FOLDERS

    @Slot(str)
    def openFolder(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # ------------------------------------------------------------------ CSV
    def csv_dir(self, create: bool = False) -> Path:
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home() / "Documents")
        new, old = Path(docs) / "NHL 27 Manager", Path(docs) / "NHL 27 Franchise Manager"
        d = Path(os.environ.get("NHL27FM_CSV_DIR") or (old if old.is_dir() and not new.is_dir() else new))    # old: the name until 0.7.0
        if create:
            d.mkdir(parents=True, exist_ok=True)
        return d

    @Slot()
    def exportCsv(self):
        if not self.save:
            return
        prefix = self.csv_dir(create=True) / f"{self.slot}-{datetime.datetime.now():%Y%m%d-%H%M}"
        try:
            files = csvio.export(self.save, prefix, values=lambda p: self.effective(p.rec))
            self.toast.emit(f"exported {sum(n for _, n in files)} players to {prefix.parent} "
                            f"({', '.join(p.name for p, _ in files)}), pending changes included", "ok")
        except Exception as e:                                   # noqa: BLE001
            self.toast.emit(f"export failed: {e}", "error")

    @Slot("QVariantList")
    def importCsv(self, urls):
        if not self.save:
            return
        paths = [QUrl(u).toLocalFile() if str(u).startswith("file:") else str(u) for u in urls]
        try:
            changes, notes = csvio.read_changes(self.save, paths, values=lambda p: self.effective(p.rec))
        except Exception as e:                                   # noqa: BLE001
            self.toast.emit(f"import failed: {e}", "error")
            return
        self.add_rating_changes([(p.rec, code, v) for p, code, v in changes])
        msg = f"CSV: {len(changes)} rating change(s) added to pending changes"
        if notes:
            msg += f"; {len(notes)} note(s): " + "; ".join(notes[:3])
        self.toast.emit(msg, "ok" if changes else "info")

    def add_rating_changes(self, changes, source: str = "") -> int:
        """Many rating edits at once (CSV import, league rules): [(rec, code, value)] into the pending changes as
        ordinary edits, then one refresh. Returns how many were taken."""
        n = 0
        for rec, code, v in changes:
            if rec in self.rows:
                self._set_rating(rec, code, v, quiet=True)
                n += 1
        for rec in {rec for rec, _, _ in changes}:
            if rec in self.rows:
                self.model.changed(rec)
        self._build_card_values()
        self._dash = {}
        for sig in (self.headerChanged, self.reviewChanged, self.dashboardChanged, self.teamsChanged):
            sig.emit()
        return n

    @Slot(result=str)
    def csvFolder(self):
        return str(self.csv_dir())

    @Slot(result=str)
    def csvFolderUrl(self):
        return QUrl.fromLocalFile(str(self.csv_dir())).toString()
