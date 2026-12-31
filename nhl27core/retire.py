"""nhl27core.retire: retirement chance per player for the coming end-of-season retirement (read-only).

predict(fs, team=None, date=None, all_players=False) -> dict. chances(fs, date=None) -> {record index: entry} gives the app every
player's entry (the same dict as a players row of predict(all_players=True), plus "may_retire").
fs = a nhl27core.franchise.FranchiseSave or a slot path. The game tables are in data/retire.json.

The league task 45 (HUMb type 45, two days before the draft) rolls every player with a club and contract status 0, and
every unsigned free agent (status 255). Per player: base = interp(age -> row 2+band) [+ unsigned: row8[band] x
interp(age -> row7) / 100]; if base != 0 the player is nominated when d100 < base + group adjustment. band = rating
pair (36-55 / 56-65 / 66-75 / 76-79 / 80-99) of the value (overall for ages 29+, blended with the ceiling below that).
Chance % = base + group adjustment (league crowding: about -17 F, -13 D, -25 G), clamped 0..100.

Statuses:
  VERIFIED   the base table, the unsigned bonus and the group adjustment (214 retirees vs 211.1 expected over two
             seasons, z 0.28).
  ESTIMATE   the rating and the age at the roll: the late-May review changes ratings and birthdays move ages before
             the roll, so the printed chance is a snapshot; each entry therefore also gives the chance with the
             overall -2 / +2 ("chance_ovr_minus2_plus2").
  NOT REPRODUCED  the per-group quota cap (read in code, but more goalies retired than it allows): treated as
             non-binding.
A player "may retire" when his chance is >= 1 % (MAY_RETIRE_PCT)."""
from __future__ import annotations

import datetime
import json
from pathlib import Path

from . import gamedata
from .franchise import FranchiseSave

_D = gamedata.load("retire.json")
RT, GD0, GD15 = _D["RT"], _D["GD0"], _D["GD15"]
TEAMS = 32
MAY_RETIRE_PCT = 1
BANDS = ["36-55", "56-65", "66-75", "76-79", "80-99"]
TIER, CONF, MOD = 0x1D5, 0x1D2, 0x1D3


# ---------------------------------------------------------------- game arithmetic
def _s8(b):
    return b - 256 if b > 127 else b


def _lerp(y0, y1, p):
    lo, hi = min(y0, y1), max(y0, y1)
    if p <= 0:
        return lo
    if p >= 100:
        return hi
    return max(lo, min(hi, lo + (hi - lo + 1) * p // 100))


def _interp(xr, yr, x):
    """piecewise-linear lookup of x on row xr -> row yr, ends clamped (FUN_038C3220)."""
    for k in range(len(xr) - 1):
        x0, x1 = xr[k], xr[k + 1]
        lo, hi = min(x0, x1), max(x0, x1)
        if lo <= x <= hi and x0 != x1:
            y0, y1 = (yr[k], yr[k + 1]) if x0 <= x1 else (yr[k + 1], yr[k])
            pct = (x - lo) * 100 // (hi - lo)
            return _lerp(y0, y1, pct if y0 <= y1 else 100 - pct)
    if x >= max(xr[0], xr[-1]):
        return yr[-1] if xr[-1] >= xr[0] else yr[0]
    return yr[0] if xr[-1] >= xr[0] else yr[-1]


def _band(tier, conf):
    """ceiling inside the tier band, placed by confidence (FUN_038BE590)."""
    if tier in (-1, 255) or conf in (-1, 255):
        return 50
    tier, conf = min(tier, 9), min(conf, 5)
    hi, lo = GD0[2 * tier], GD0[2 * tier + 1]
    raw = GD15[conf]
    pct = max(0, min(100, raw))
    if 1 <= pct <= 99:
        return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))
    return lo if raw < 1 else hi


def _eff_ceiling(tier, conf, mod):
    if tier in (-1, 255) or conf in (-1, 255):
        return 50
    return max(0, min(99, _band(tier, conf) + mod))


def _pairband(row, v):
    v = max(min(row), min(max(row), v))
    for k in range(len(row) // 2):
        if min(row[2 * k], row[2 * k + 1]) <= v <= max(row[2 * k], row[2 * k + 1]):
            return k
    return 0


def _age_on(r, d):
    try:
        b = datetime.date(1900 + r[0x135], r[0x133] + 1, r[0x132] + 1)
    except ValueError:
        b = None
    return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


# ---------------------------------------------------------------- the roll
def _group(r):
    p = r[0x1AC]
    return 0 if p < 3 else (1 if p == 3 else 2)


def _pid(r):
    return int.from_bytes(r[0x8C:0x8E], "little")


def _class(r):
    """'team' (club, status 0), 'fa' (status 255) or None (not rolled)."""
    if r[0x14D] == 255:
        return "fa"
    if r[0x14D] == 0 and r[0x1AF] != 0xFF:
        return "team"
    return None


def _base(r, age, cls):
    w = _interp(RT[1], RT[9], age)
    a = _eff_ceiling(r[TIER], r[CONF], _s8(r[MOD]))
    v = ((100 - w) * r[0x1C3]) // 100 + (a * w) // 100
    b = _pairband(RT[0], v)
    ch = _interp(RT[1], RT[2 + b], age)
    if cls == "fa" and ch:
        ch = _interp(RT[1], RT[7], age) * RT[8][b] // 100 + ch
    return ch, b, v


def _league_adj(recs):
    cnt = [0, 0, 0]
    for r in recs:
        if _class(r) or (r[0x14D] != 255 and r[0x1AF] != 0xFF):
            cnt[_group(r)] += 1
    adj = []
    for g in range(3):
        ratio = cnt[g] * 100 // (RT[32][g] * TEAMS)
        adj.append(_interp(RT[27], RT[28 + g], ratio))
    return cnt, adj


def _table(recs, date):
    cnt, adj = _league_adj(recs)
    out = []
    for r in recs:
        cls = _class(r)
        if not cls:
            continue
        age = _age_on(r, date)
        ch, b, _v = _base(r, age, cls)
        out.append(dict(id=_pid(r), cls=cls, base=ch, band=b, adj=adj[_group(r)]))
    return out, cnt, adj


# ---------------------------------------------------------------- the report
def _save(fs):
    return fs if isinstance(fs, FranchiseSave) else FranchiseSave(Path(fs))


def _day(d):
    if d is None or isinstance(d, datetime.date):
        return d
    return datetime.date(*map(int, str(d).split("-")))


def _calendar(db, date):
    """(today, roll date): today = latest xLuM qZKv day; roll = the nearest HUMb type-45 date on or after today."""
    t = db.table("xLuM")
    f = next(x for x in t.fields if x["name"] == "qZKv")
    today = datetime.date(1900, 1, 1) + datetime.timedelta(days=max(t.get(i, f) for i in range(t.cur_records)))
    h = db.table("HUMb")
    hf = {x["name"]: x for x in h.fields}
    roll = None
    for i in range(h.cur_records):
        if h.get(i, hf["zXpZ"]) == 45:
            d = datetime.date(1900, 1, 1) + datetime.timedelta(days=h.get(i, hf["ZhHv"]))
            if d >= today and (roll is None or d < roll):
                roll = d
    if date:
        roll = date
    if roll is None:     # calendar not in the save yet: 22 June of the next season end
        roll = datetime.date(today.year + (0 if (today.month, today.day) <= (6, 22) else 1), 6, 22)
    return today, roll


def _rows(fs, team, date):
    """(slot, today, roll, counts, adjustment, [(record index, row)]) with rows sorted."""
    fs = _save(fs)
    db = fs.db
    today, roll = _calendar(db, _day(date))
    sb = db.table("sbGR")
    nf = next(x for x in sb.fields if x["name"] == "nnsx")
    abbr = [sb.get(i, nf) for i in range(min(32, sb.cur_records))]
    want = None
    if team:
        q = str(team).upper()
        want = int(q) if q.isdigit() else abbr.index(q)
    recs = [fs.rec_bytes(p) for p in fs.players]
    tab, cnt, adj = _table(recs, roll)
    rolled = {t["id"]: t for t in tab}
    rows = []
    for p, r in zip(fs.players, recs):
        i = _pid(r)
        club = r[0x1AF]
        if want is not None and club != want:
            continue
        age = _age_on(r, roll)
        st = r[0x14D]
        rec = dict(id=i, name=f"{p.first} {p.last}", pos=("G" if r[0x1AC] == 4 else "D" if r[0x1AC] == 3 else "F"),
                   team=abbr[club] if club < len(abbr) else None, age=age, overall=r[0x1C3], status=st)
        tt = rolled.get(i)
        if tt is None:
            rec["chance"] = None
            rec["why"] = ("contract status 1 (unsigned prospect / draft pick): not in the team or free-agent lists"
                          if st == 1 else "not on a team list and not an unsigned free agent (status %d)" % st)
        else:
            c = max(0, min(100, tt["base"] + tt["adj"])) if tt["base"] else 0
            rec["chance"] = c
            rec["class"] = "unsigned" if tt["cls"] == "fa" else "under contract"
            rec["band"] = BANDS[tt["band"]]
            if tt["base"] == 0:
                rec["why"] = "rating band %s and age %d give a base chance of 0 (the roll is skipped)" % (rec["band"], age)
            else:
                lohi = []
                for dv in (-2, 2):
                    rr = bytearray(r)
                    rr[0x1C3] = max(0, min(99, r[0x1C3] + dv))
                    b2, _, _ = _base(rr, age, tt["cls"])
                    lohi.append(max(0, min(100, b2 + tt["adj"])) if b2 else 0)
                rec["chance_ovr_minus2_plus2"] = lohi
                if tt["cls"] == "team":
                    rec["tip"] = "re-signing / keeping him under contract keeps this chance; if he goes unsigned it rises"
        rows.append((p.rec, rec))
    rows.sort(key=lambda x: (-(x[1]["chance"] or 0), x[1]["name"]))
    return str(fs.slot), today, roll, cnt, adj, rows


def predict(fs, team=None, date=None, all_players=False) -> dict:
    """The report: slot, today, roll_date, counts (players per group F/D/G), group_adjustment, players
    (those with a chance above 0, or everybody with all_players). team = club abbreviation or row number; date =
    roll date (datetime.date or 'YYYY-MM-DD'; default the HUMb type-45 date of the coming offseason)."""
    slot, today, roll, cnt, adj, rows = _rows(fs, team, date)
    rows = [r for _, r in rows]
    return dict(slot=slot, today=str(today), roll_date=str(roll), counts=cnt, group_adjustment=adj,
                players=rows if all_players else [x for x in rows if x["chance"]])


def chances(fs, date=None) -> dict:
    """Every player of the save by record index (FranchiseSave.players[].rec): the predict() players row, plus
    "may_retire" (chance >= MAY_RETIRE_PCT). Not-rolled players have chance None and a "why"."""
    out = {}
    for rec, row in _rows(fs, None, date)[5]:
        e = dict(row)
        e["may_retire"] = bool(e["chance"] is not None and e["chance"] >= MAY_RETIRE_PCT)
        out[rec] = e
    return out
