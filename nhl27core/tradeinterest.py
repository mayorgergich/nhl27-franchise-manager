"""Trade interest (advice only, read-only): what each club wants and gives, how a club reacts to a
package, the AI offers stored in the save, and the CPU-to-CPU "likely to move" chances.

Labels:
- VERIFIED: the ICxh block items (items 0-38 per club; slot 0 kind 0 want / 1 give-by-criteria / 2 named asset, slot 1
  player id or pick code, slots 2-11 / 33-35; stored - 32768 = value) and the ZCdB stored AI offers (kFQG proposer,
  hwpg receiver, assetpro lWFR Tbww NfrP GOnN MekS, assetrec nIUa thNr DdOk Mgeq uQlZ, 32767 = empty).
- CODE: the block-item matcher (GmLogic::DoesPlayerMatchBlockItem 0x03CF6EB0), the per-asset verdicts (0x03991D10 /
  0x0398B910), the interest percentage and rule B (tradebuilder.rule_b at the save's Trade Difficulty, setting 220).
- ESTIMATED / NAME-BASED: player values (the manager's trades model: the role grade comes from asks.worth_role), pick values
  (status default 1, current-year picks by the standings rank), the "core"
  flags near the thresholds, the 25 % offseason cut of expiring players (not applied) and every CPU-to-CPU chance
  (measured frequencies, the dice are not in the save).
Clubs are identified by sbGR ROW, never by abbreviation (NHL and AHL clubs repeat abbreviations). The AHL affiliate of
a club is sbGR TxsC - 1."""
from __future__ import annotations

import collections
import datetime
import json
import struct
from pathlib import Path

from . import gamedata, asks
from . import lottery as LT
from . import picks as PK
from . import runtimedb as RD
from . import gamesettings as GS
from . import tradebuilder as TB
from . import trades
from .franchise import FranchiseSave, Player

_D = gamedata.load("tradeinterest.json")
ROW0 = {int(k): v for k, v in _D["row0"].items()}
ROLE = {int(k): v for k, v in _D["role"].items()}

BIAS = 32768
NEED_NAME = {1: "top-6 F", 3: "top-9 F", 4: "top-12 F", 5: "F depth", 11: "top-4 D", 12: "top-6 D", 13: "D depth",
             20: "starting G", 21: "backup G", 22: "3rd G", 25: "this year's pick", 26: "later pick"}
POS = ["C", "W", "D", "G"]
GROUP = ["F", "D", "G", "any"]
CORE_W = {0: 150, 1: 150, 2: 150, 3: 130}            # outgoing "core" threshold by position class  CODE
NEVER_UNWANTED = {0: 130, 1: 130, 2: 130, 3: 100}
ALWAYS_WANT = {0: 200, 1: 200, 2: 200, 3: 300}
VNAME = {0: "FILLS A WANT", 1: "neutral", 2: "UNWANTED/CORE"}
LABEL = {1: "MONEY", 2: "NEC not even close", 3: "TMD too far off", 4: "NQE sweeten a touch", 5: "ACCEPT",
         6: "SMALL benefit (accept)", 7: "MED benefit (accept)", 8: "BIG benefit (accept)"}
E1900 = datetime.date(1900, 1, 1)


# ------------------------------------------------------------------------------------------------ context
class _Ctx:
    """Per-save lookups, cached on the FranchiseSave."""

    def __init__(self, fs: FranchiseSave, model: str = "manager"):
        self.fs = fs
        self.model = model
        t = fs.db.table("WRGI")
        first = {}
        for i in range(t.cur_records):
            ty = t.get(i, "zXpZ")
            if ty not in first:
                first[ty] = t.get(i, "XfbS") - 2 ** 31
        self.day = E1900 + datetime.timedelta(first[0]) if 0 in first else fs.date
        self.season = self.day.year if self.day.month >= 10 else self.day.year - 1      # NAME-BASED rollover
        self.n_clubs = min(32, len(fs.teams))
        sb = fs.db.table("sbGR")
        self.aff = {}                                   # sbGR row of the AHL affiliate -> club row
        for c in range(self.n_clubs):
            a = sb.get(c, "TxsC") - 1 if "TxsC" in sb.f else -1
            if 0 <= a < len(fs.teams):
                self.aff[a] = c
        self.date_code = PK.date_code(self.day)
        if model == "research":          # one order: points, then ROW, then regulation wins
            T = LT.standings(fs)
            order = sorted(T, key=lambda c: (T[c]["pts"], T[c]["row"], T[c]["rw"]), reverse=True)
            self.ranks = {c: i + 1 for i, c in enumerate(order)}
        else:                            # the manager's order (picks.ranks): points %, regulation wins, ROW, wins
            self.ranks = PK.ranks(fs)
        self.by_pid = {p.pid: p for p in fs.players}
        self.block = _block(fs)
        # drop free-list junk (unused ICxh rows are chained as a free list and can
        # read as e.g. "2055 R0 Monsters" with weight -29039)
        for _its in self.block.values():
            for _k in [k for k, it in _its.items() if not valid_item(it, self.season)]:
                del _its[_k]
        self._pv = {}

    def club_of(self, p: Player):
        """(club row, is NHL) of a player by his team ROW; (-1, False) for no club or a non-affiliate team."""
        r = p.team_row
        if r is None:
            return -1, False
        if r < self.n_clubs:
            return r, True
        return self.aff.get(r, -1), False

    def team_players(self, club: int) -> list[Player]:
        return [p for p in self.fs.players if p.team_row is not None and self.club_of(p)[0] == club]

    def pinfo(self, pid: int):
        """(value, info) of a player id; the value is the manager's trades.player_value raw."""
        if pid in self._pv:
            return self._pv[pid]
        p = self.by_pid[pid]
        fs = self.fs
        rec = fs.rec_bytes(p, original=True)
        if self.model == "research":
            raw, role = self._research_value(p, rec)
            posg = {0: 0, 1: 0, 2: 1, 3: 2}[trades.POS_GROUP.get(rec[0x1AC], 0)]
        else:
            raw = trades.player_value(fs, p)["raw"]
            _, role, posg, _ = asks.worth_role(fs, p)
        club, nhl = self.club_of(p)
        info = dict(name=p.name, ovr=rec[0x1C3], age=p.age(self.day) or 0, role=role,
                    pos=trades.POS_GROUP.get(rec[0x1AC], 0), team=club, pid=pid, group=posg, nhl=nhl, pick=False)
        self._pv[pid] = (raw, info)
        return self._pv[pid]

    def _research_value(self, p: Player, rec: bytes):
        """(raw value, role) from a role proxy: the role comes from worth = 10 x overall + 5, age = whole years at the
        save's day,
        no extension-years spread. Everything else is trades.raw_value."""
        fs = self.fs
        ls = trades.league_salary(fs)
        cap = ls["playerMax"] if ls else trades.DEFAULT_PLAYER_MAX
        pos = trades.POS_GROUP.get(rec[0x1AC], 0)
        ptype = {0: 0, 1: 0, 2: 1, 3: 2}[pos]
        ovr = rec[0x1C3]
        role = trades._role(rec, ptype, 10 * ovr + 5, trades._thresholds(fs))
        perf = 0
        if ptype != 2:
            st = trades.season_stats(fs)
            d = st["stats"].get(struct.unpack_from("<H", rec, 0x8C)[0])
            if d and d["gp"]:
                perf = trades.perf_term(role, ptype, d["gp"], 0, (d["g"] + d["a"]) * 100 // d["gp"], 0,
                                        trades._season_counter(fs, st["year"]))
        age = p.age(self.day) or 25
        salary = struct.unpack_from("<H", rec, trades.CAP_HIT)[0] * trades.CAP_UNIT
        raw = trades.raw_value(pos, ovr, age, rec[trades.TIER], rec[trades.ACCURACY], salary, rec[trades.YEARS], cap,
                               ext_years=0, perf=perf,
                               morale=trades.morale_term(trades.morale_value(rec), ovr, rec[0x1A5]),
                               xf=trades.xf_bonus(rec))
        return raw, role

    def rank(self, club: int) -> int:
        return self.ranks.get(club, 16)


def _ctx(fs: FranchiseSave, model: str = "manager") -> _Ctx:
    """Cached per save and model. model "manager" (default) = the manager's value and role models; "research" = the
    role proxy (worth 10 x overall + 5)."""
    cache = fs.__dict__.setdefault("_ti_ctx", {})
    c = cache.get(model)
    if c is None:
        c = cache[model] = _Ctx(fs, model)
    return c


def _block(fs: FranchiseSave) -> dict:
    """club -> item -> {slot: stored value} from ICxh."""
    out: dict = collections.defaultdict(lambda: collections.defaultdict(dict))
    t = fs.db.table("ICxh")
    for i in range(t.cur_records):
        team, item, slot, val = (t.get(i, c) for c in ("gXCm", "eLrB", "wYJW", "XfbS"))
        out[team][item][slot] = val
    return out


def valid_item(it: dict, season: int) -> bool:
    """A real ICxh block item: slot 0 present, weight (slot 2) >= 0, and a named pick (kind
    2, negative code) with round 1-7 and year <= season + 6. Unused rows (a free list of row pointers) fail it."""
    if 0 not in it:
        return False
    if 2 in it and it[2] - BIAS < 0:
        return False
    if it[0] - BIAS == 2 and 1 in it and it[1] - BIAS < 0:
        code = -(it[1] - BIAS)
        year, rnd = 2026 + code // 1000, (code % 1000) // 100
        if not (1 <= rnd <= 7) or year > season + 6:
            return False
    return True


def block_items(fs: FranchiseSave, club: int, model: str = "manager") -> list[dict]:
    """The club's ICxh items 0-38 (rows 39+ are not block items): idx, kind, and s<slot> = stored - 32768."""
    b = _ctx(fs, model).block
    out = []
    for k in sorted(b.get(club, {})):
        if k > 38:
            continue
        d = b[club][k]
        out.append(dict(idx=k, kind=d.get(0, BIAS) - BIAS, **{("s%d" % sl): v - BIAS for sl, v in d.items()}))
    return out


def pick_decode(code: int):
    """code = -((year-2026)*1000 + round*100 + club) -> (year, round, club)  (VERIFIED)"""
    c = -code
    return 2026 + c // 1000, (c % 1000) // 100, c % 100


def pick_code(year: int, rnd: int, club: int) -> int:
    return TB.pick_code(year, rnd, club)


def asset_value(fs: FranchiseSave, a: int, status: int = 1, model: str = "manager"):
    """(value, info) of a player id (a >= 0) or a pick code (a < 0); info['pick'] is True for picks. Pick values:
    picks.pick_value with the standings rank of the ORIGINAL club and the given team status (default 1)."""
    c = _ctx(fs, model)
    if a < 0:
        year, rnd, club = pick_decode(a)
        y = year - (c.season + 1)
        v = PK.pick_value(rnd, y, status, rank=c.rank(club), date_code=c.date_code)
        return v, dict(pick=True, code=a, year=year, round=rnd, club=club, y=y, pos=0, group=3,
                       name="%d R%d %s" % (year, rnd, fs.teams[club].name.split()[-1]))
    v, info = c.pinfo(a)
    return v, dict(info)


def matches(item: dict, info: dict) -> bool:
    """GmLogic::DoesPlayerMatchBlockItem 0x03CF6EB0 (CODE; lenient mode off)."""
    if info["pick"]:
        want = 25 if info["y"] <= 0 else 26
        if item.get("s4") != want:
            return False
        return item.get("s6", 1) <= info["round"] <= item.get("s7", 7)
    if item["kind"] != 2 and item.get("s4", -1) < 0:
        return False                  # future-pool items (codes -1) match prospect records, not modelled
    if item["kind"] == 2 and "s1" in item:
        return item["s1"] == info["pid"]
    if item.get("s4", -1) in (25, 26):
        return False
    if "s3" in item and item["s3"] not in (-1,) and item["s3"] != info["pos"]:
        return False
    if "s5" in item and item["s5"] not in (3,) and item["s5"] != info["group"]:
        return False
    code = item.get("s4", -1)
    if code >= 0:
        role = info["role"]
        if not (role == code or (code == 3 and role == 2)):
            return False
    if "s6" in item and not (item["s6"] <= info["age"] <= item.get("s7", 99)):
        return False
    return True


# ------------------------------------------------------------------------------------------------ club needs
def _describe(it: dict) -> str:
    code = it.get("s4", -1)
    bits = [NEED_NAME.get(code, "code %d" % code) if code >= 0 else "future pool"]
    if "s3" in it and it["s3"] >= 0:
        bits.append(POS[it["s3"]])
    if "s5" in it and it["s5"] != 3 and code not in (25, 26):
        bits.append("grp " + GROUP[it["s5"]])
    if "s6" in it:
        bits.append("rounds %d-%d" % (it["s6"], it["s7"]) if code in (25, 26) else "age %d-%d" % (it["s6"], it["s7"]))
    return " ".join(bits)


def club_needs(fs: FranchiseSave, club_row: int, model: str = "manager") -> dict:
    """What a club wants (ICxh kind 0, weight = slot 2), gives by criteria (kind 1), has on the block by name (kind 2,
    player or pick with trade value) and its core keepers.
    Block items VERIFIED; matcher CODE; values and the core flags
    ESTIMATED (role grade of the manager's asks model)."""
    c = _ctx(fs, model)
    items = block_items(fs, club_row, model)
    rep = dict(top=[], club=club_row, name=fs.teams[club_row].name, wants=[], gives=[], assets=[], core=[],
               date=str(c.day))
    onblock = set()
    for it in items:
        if it["kind"] == 0:
            rep["wants"].append(dict(item=it["idx"], weight=it.get("s2"), what=_describe(it)))
        elif it["kind"] == 1:
            rep["gives"].append(dict(item=it["idx"], weight=it.get("s2"), what=_describe(it)))
        elif it["kind"] == 2:
            a = it["s1"]
            v, info = asset_value(fs, a, 1, model)
            onblock.add(a)
            rep["assets"].append(dict(item=it["idx"], id=a, name=info["name"], value=v, weight=it.get("s2"),
                                      pick=info["pick"], ovr=info.get("ovr"), age=info.get("age")))
    wants = [i for i in items if i["kind"] == 0]
    gives = [i for i in items if i["kind"] == 1]
    for p in c.team_players(club_row):
        v, info = c.pinfo(p.pid)
        if not info["nhl"]:
            continue
        if p.pid not in onblock:
            rep["top"].append(dict(id=p.pid, name=info["name"], value=v, ovr=info["ovr"], age=info["age"]))
        if p.pid in onblock:
            continue
        if any(matches(g, info) for g in gives):
            continue
        fills = [w["idx"] for w in wants if matches(w, info)]
        why = []
        if v >= CORE_W[info["pos"]]:
            why.append("value %d >= %d" % (v, CORE_W[info["pos"]]))
        if fills:
            why.append("fills own want item(s) %s" % fills)
        if why:
            rep["core"].append(dict(id=p.pid, name=info["name"], value=v, ovr=info["ovr"], why="; ".join(why)))
    rep["core"].sort(key=lambda x: -x["value"])
    rep["top"] = sorted(rep["top"], key=lambda x: -x["value"])[:8]
    return rep


# ------------------------------------------------------------------------------------------------ interest
def _pct_interest(rows) -> int:
    """rows: (value, verdict). clamp(-100,100,(sum w0 - sum w2)*100/sum w); an unwanted asset with w <= 0 counts 2w"""
    tot = sum(max(v, 1) for v, _ in rows) or 1
    good = sum(v for v, k in rows if k == 0)
    bad = sum((v if v > 0 else 2 * v) for v, k in rows if k == 2)
    return max(-100, min(100, TB._cdiv((good - bad) * 100, tot)))


def _recv_verdicts(fs, assets, wants, gives, status, model):
    out = []
    infos = [(a,) + asset_value(fs, a, status, model) for a in assets]
    filled = sum(max(v, 0) for a, v, i in infos if not i["pick"] and any(matches(w, i) for w in wants))
    tot = sum(max(v, 0) for a, v, i in infos) or 1
    for a, v, info in infos:
        fills = any(matches(w, info) for w in wants)
        if info["pick"]:
            k = 0 if (fills or filled * 100 // tot >= 63) else 1
            why = "matches a pick want" if fills else (">=63% of incoming value fills wants" if k == 0
                                                       else "no pick want")
        else:
            p = info["pos"]
            if v >= ALWAYS_WANT[p]:
                k, why = 0, "value %d >= %d (always wanted)" % (v, ALWAYS_WANT[p])
            elif fills:
                k, why = 0, "fills a block want"
            elif v >= NEVER_UNWANTED[p]:
                k, why = 1, "value %d >= %d (never unwanted)" % (v, NEVER_UNWANTED[p])
            elif any(matches(g, info) for g in gives):
                k, why = 2, "matches the club's own give list"
            else:
                k, why = 1, "fills no want"
        out.append((a, info["name"], v, k, why))
    return out


def _give_verdicts(fs, assets, wants, gives, status, model):
    out = []
    for a in assets:
        v, info = asset_value(fs, a, status, model)
        onblock = any(g["kind"] == 2 and g.get("s1") == a for g in gives) or any(
            g["kind"] == 1 and matches(g, info) for g in gives)
        if onblock:
            k, why = 0, "on the club's block / give list"
        elif info["pick"]:
            k, why = 1, "pick not on the give list"
        elif v >= CORE_W[info["pos"]]:
            k, why = 2, "core player: value %d >= %d" % (v, CORE_W[info["pos"]])
        elif any(matches(w, info) for w in wants):
            k, why = 2, "keep: fills the club's own want"
        else:
            k, why = 1, "not on the block, not core"
        out.append((a, info["name"], v, k, why))
    return out


def interest(fs: FranchiseSave, club_row: int, give: list[int], get: list[int], status: int | None = None,
             model: str = "manager") -> dict:
    """How club `club_row` reacts to a package (Trade Difficulty MEDIUM only).
    give = assets the user SENDS to the club (it receives them); get = assets the club sends the user. Ids are player
    ids or pick codes. status = team status 0-3 assumed for future-pick values (default 1).
    Returns {receives, gives: [{id,name,value,verdict,verdict_name,why}], recv_interest, give_interest, value_in,
    value_out, ratio, expected, tolerance, window (lo, hi), level, code, label, wants_label}; the rule-B fields are
    None when one side is empty. Block items VERIFIED; verdicts + rule B CODE; values ESTIMATED."""
    st = 1 if status is None else status
    items = block_items(fs, club_row, model)
    wants = [i for i in items if i["kind"] == 0]
    gives = [i for i in items if i["kind"] in (1, 2)]
    rv = _recv_verdicts(fs, give, wants, [i for i in gives if i["kind"] == 1], st, model)
    gv = _give_verdicts(fs, get, wants, gives, st, model)
    ri = _pct_interest([(v, k) for _, _, v, k, _ in rv]) if rv else 0
    gi = _pct_interest([(v, k) for _, _, v, k, _ in gv]) if gv else 0

    def rows(vs):
        return [dict(id=a, name=n, value=v, verdict=k, verdict_name=VNAME[k], why=w) for a, n, v, k, w in vs]
    out = dict(club=club_row, name=fs.teams[club_row].name, date=str(_ctx(fs, model).day), receives=rows(rv),
               gives=rows(gv), recv_interest=ri, give_interest=gi, value_in=sum(v for _, _, v, _, _ in rv),
               value_out=sum(v for _, _, v, _, _ in gv), ratio=None, expected=None, tolerance=None, window=None,
               level=None, code=None, label=None, wants_label=None, status=st)
    if not rv or not gv:
        return out
    rvals, gvals = [v for _, _, v, _, _ in rv], [v for _, _, v, _, _ in gv]
    r = TB.rule_b(rvals, gvals, ri, gi, difficulty=GS.trade_difficulty(fs))
    t = TB._interp(TB.EV[0], TB.EV[1], max(gvals))
    band = TB._band(TB.MED[0], ri)
    out.update(ratio=r["ratio"], expected=r["expected"], tolerance=t, window=r["window"], level=r["level"],
               code=r["code"], label=LABEL[r["level"]], recv_band=band,
               wants_label="BAD" if band < 2 else ("NEUTRAL" if band < 5 else "OK"))
    return out


# ------------------------------------------------------------------------------------------------ stored offers
def _pid_or_pick(v: int):
    return None if v == 32767 else v - BIAS


def stored_offers(fs: FranchiseSave) -> list[dict]:
    """The AI offers stored in ZCdB (leaguetradeoffers; VERIFIED field map): proposer / receiver club
    rows, status (hmZm), time (the row's own date fields if present), and the assets each side as player ids / pick
    codes (stored - 32768, 32767 = empty). `give` = assetpro (the proposer sends), `get` = assetrec."""
    if not fs.db.has("ZCdB"):
        return []
    t = fs.db.table("ZCdB")
    names = [f["name"] for f in t.fields]
    pro, rec = ("lWFR", "Tbww", "NfrP", "GOnN", "MekS"), ("nIUa", "thNr", "DdOk", "Mgeq", "uQlZ")
    out = []
    for i in range(t.cur_records):
        row = {n: t.get(i, n) for n in names}
        if row.get("kFQG") is None:
            continue
        ga = [a for a in (_pid_or_pick(row[n]) for n in pro if n in row) if a is not None]
        gb = [a for a in (_pid_or_pick(row[n]) for n in rec if n in row) if a is not None]
        pr, rc = row["kFQG"], row.get("hwpg")
        out.append(dict(row=i, proposer=pr, receiver=rc,
                        proposer_name=fs.teams[pr].name if pr is not None and 0 <= pr < len(fs.teams) else "",
                        receiver_name=fs.teams[rc].name if rc is not None and 0 <= rc < len(fs.teams) else "",
                        give=ga, get=gb, fields={n: v for n, v in row.items() if n not in pro + rec}))
    return out


def asset_label(fs: FranchiseSave, a: int) -> str:
    """Display name of a player id or pick code."""
    if a < 0:
        y, r, c = pick_decode(a)
        return "%d R%d %s" % (y, r, fs.teams[c].name.split()[-1])
    p = _ctx(fs).by_pid.get(a)
    return p.name if p else "player %d" % a


# ------------------------------------------------------------------------------------------------ CPU-to-CPU
RATE_OFFSEASON, RATE_PRESEASON, RATE_SEASON = 0.12, 0.07, 0.0     # measured per-day rates
DEADLINE_TRADES, DEADLINE_OFFSET = 19.5, 40
CHOOSE = {0: {2: .375, 4: .625}, 1: {2: .375, 3: .625}, 2: {1: .5, 0: .5}, 3: {1: .5, 0: .5}}
P_OTHER_FILLS = 0.025


def _p_player_block(v):
    return 0.05 if v < 30 else 0.29 if v < 80 else 0.04


def _p_pick_block(v):
    return 0.04 if v < 16 else 0.09 if v < 20 else 0.33


def _schedule_span(fs):
    """First / last regular-season game as (month0, day0) from yvnq (VERIFIED)."""
    t = fs.db.table("yvnq")
    ds = []
    for i in range(t.cur_records):
        if t.get(i, "jjMx") == 0 and t.get(i, "XpWK") == 0:
            m = t.get(i, "pLKJ")
            ds.append((m if m >= 6 else m + 12, t.get(i, "iwsK")))
    ds.sort()
    return (ds[0][0] % 12, ds[0][1]), (ds[-1][0] % 12, ds[-1][1])


def cpu_move_chances(fs: FranchiseSave, user_row: int | None, model: str = "manager") -> dict:
    """CPU-to-CPU trade chances: the
    date and trading period, the expected number of CPU trades, each club's status / rank / role odds, and per asset
    the chance it moves at the deadline. EVERY number here is a CHANCE (a measured frequency from 2 deadline runs and
    14 offseason trades, ESTIMATED); the save fields (blocks, date, schedule) are exact, the dice are not in the save.
    user_row = the user's club (sbGR row), excluded from the candidates (the AI never pairs with it by itself).
    Keys: date, period, first_game, deadline, last_game, expected_cpu_trades, clubs, likely_moves (all, sorted by
    chance), expected_players_moved_at_deadline, expected_picks_moved_at_deadline, note."""
    c = _ctx(fs, model)
    day = c.day
    fm, lm = _schedule_span(fs)
    ys = day.year if day.month >= 7 else day.year - 1
    first = datetime.date(ys, fm[0] + 1, fm[1] + 1)
    last = datetime.date(ys + 1, lm[0] + 1, lm[1] + 1)
    deadline = last - datetime.timedelta(DEADLINE_OFFSET)

    def period(d):
        if d == deadline:
            return "deadline"
        if d.month in (7, 8):
            return "offseason"
        if d.month >= 9 and d < first:
            return "preseason"
        if first <= d < deadline:
            return "season"
        return "closed"

    def rate(d):
        return dict(deadline=DEADLINE_TRADES, offseason=RATE_OFFSEASON, preseason=RATE_PRESEASON,
                    season=RATE_SEASON, closed=0.0)[period(d)]

    def expected(d0, d1):
        t, d = 0.0, d0
        while d <= d1:
            t += rate(d)
            d += datetime.timedelta(1)
        return t

    dl = deadline if deadline >= day else datetime.date(deadline.year + 1, deadline.month, deadline.day)
    nxt = {"next 7 days": round(expected(day, day + datetime.timedelta(7)), 2),
           "next 30 days": round(expected(day, day + datetime.timedelta(30)), 2),
           "until the deadline day inclusive (%s)" % dl: round(expected(day, dl), 2),
           "deadline day alone": DEADLINE_TRADES}

    stored = RD.team_status(fs)
    code = c.date_code
    mode = 1 if 321 <= code <= 409 else 2 if 410 <= code <= 420 else 0       # TradingData row 42

    def phase(t, rank):
        if mode == 0:
            return 0
        lo, hi = ROW0[t][0 if mode == 1 else 2], ROW0[t][1 if mode == 1 else 3]
        lo, hi = max(1, lo * 32 // 1000), max(1, hi * 32 // 1000)
        return 2 if rank < lo else 1 if rank > hi else 0

    clubs = []
    for k in range(c.n_clubs):
        st = stored.get(k)
        rk = c.rank(k)
        roles = collections.Counter()
        if st is not None:
            for t, w in CHOOSE[st].items():
                roles[ROLE[t][phase(t, rk)]] += w
        clubs.append(dict(club=k, abbr=fs.teams[k].abbr, name=fs.teams[k].name, status=st, rank=rk,
                          role_probs={str(r): round(w, 3) for r, w in sorted(roles.items())},
                          p_role0=round(roles.get(0, 0.0), 3)))

    blk = {k: block_items(fs, k, model) for k in range(c.n_clubs)}
    cands = []
    for k in range(c.n_clubs):
        if user_row is not None and k == user_row:
            continue
        ab = fs.teams[k].abbr
        its = blk[k]
        onb = set()
        for it in its:
            if it["kind"] != 2:
                continue
            a = it["s1"]
            onb.add(a)
            v, info = asset_value(fs, a, 1, model)
            p = _p_pick_block(v) if a < 0 else _p_player_block(v)
            cands.append(dict(club=k, abbr=ab, id=a, name=info["name"], value=v, kind="pick" if a < 0 else "player",
                              how="on block (item %d, weight %s)" % (it["idx"], it.get("s2")), p=p))
        gives = [i for i in its if i["kind"] == 1]
        for pl in c.team_players(k):
            try:
                v, info = c.pinfo(pl.pid)
            except Exception:
                continue
            if not info["nhl"] or pl.pid in onb:
                continue
            if any(matches(g, info) for g in gives):
                cands.append(dict(club=k, abbr=ab, id=pl.pid, name=info["name"], value=v, kind="player",
                                  how="matches a give-by-criteria item", p=0.03))
                continue
            nfill = sum(1 for q in range(c.n_clubs) if q != k and any(
                i["kind"] == 0 and matches(i, info) for i in blk[q]))
            if nfill >= 3:
                cands.append(dict(club=k, abbr=ab, id=pl.pid, name=info["name"], value=v, kind="player",
                                  how="fills %d other clubs' wants" % nfill, p=P_OTHER_FILLS))
    cands.sort(key=lambda x: (-x["p"], -x["value"]))
    by_club = collections.defaultdict(float)
    for x in cands:
        by_club[x["club"]] += x["p"]
    for cl in clubs:
        cl["expected_assets_moved_if_deadline"] = round(by_club[cl["club"]], 2)
    return dict(date=str(day), period=period(day), first_game=str(first), deadline=str(deadline),
                last_game=str(last), expected_cpu_trades=nxt, clubs=clubs,
                note="rates are measured frequencies, not exact; the dice are not in the save",
                likely_moves=cands,
                expected_players_moved_at_deadline=round(sum(x["p"] for x in cands if x["kind"] == "player"), 1),
                expected_picks_moved_at_deadline=round(sum(x["p"] for x in cands if x["kind"] == "pick"), 1))
