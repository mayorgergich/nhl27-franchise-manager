"""Trade builder (advice only): how the CPU club would answer a proposal, and whether the trade is
cap-legal for both clubs.

The answer is the game's decoded accept rule B (GmLogic 0x03CF99D0 + 0x03CF9D40, Trade Difficulty MEDIUM;
data/trade_rule_b.json). With the trade
screen's values it reproduces all 7 answers of a test grid. Two inputs are approximations here:
- asset values come from nhl27core.trades (35 of 36 measured points; with them the grid's 7 answers reproduce);
- the needs interest is not modelled: the answer is given for "your players fill their wants" (+100) and for
  "they don't" (0). The give side is +100 when every player the CPU gives is on its trading block, else -100 (a
  player it wants to keep).
Cap check (CODE; fits the grid's three cases): counted payroll = payroll after the trade
(incl. retained salary and buyouts) + in the offseason the rookie maximum for every NHL roster spot below 22;
refused when that is over the cap by more than $4,000, or the raw payroll by more than $3.004M.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import gamedata, captools as CT
from . import gamesettings as GS
from . import frontoffice as fo
from . import picks as PK
from . import smart
from . import trades
from .franchise import FranchiseSave, Player

_D = gamedata.load("trade_rule_b.json")
MED, EV = _D["medium"], _D["eval"]
TABLES = {k: _D[k] for k in ("easy", "medium", "hard") if k in _D}     # by trade difficulty (setting 220)
LEVELS = {1: ("MONEY", "Wants money back"), 2: ("NEC", "Not even close"), 3: ("TMD", "Too far off"),
          4: ("NQE", "Sweeten it a touch"), 5: ("ACCEPT", "Accepts"), 6: ("SMALL", "Accepts: a small win for them"),
          7: ("MED", "Accepts: a good deal for them"), 8: ("BIG", "Accepts: a big win for them")}
CAP_SLACK, RAW_SLACK, ROSTER_FILL = 4_000, 3_004_000, 22


def _pair_at(a, b, pct):
    lo, hi = min(a, b), max(a, b)
    if pct <= 0:
        return lo
    if pct >= 100:
        return hi
    return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))


def _interp(xs, ys, x):                      # 0x038C3220
    if x <= xs[0]:
        return ys[0]
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if x0 <= x <= x1 and x1 != x0:
            pct = (x - x0) * 100 // (x1 - x0)
            if y1 < y0:
                pct = 100 - pct
            return _pair_at(y0, y1, pct)
    return ys[-1]


def _band(v, x):                             # 0x038C3130, clamped
    x = max(min(v), min(max(v), x))
    for i in range(0, len(v) - 1, 2):
        if v[i] <= x <= v[i + 1]:
            return i // 2
    return len(v) // 2 - 1


def _cdiv(a, b):                             # C integer division
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _expected(recv_int, give_int, best_recv, best_give, prospect=False, table=None):
    t = table or MED
    br = _band(t[0], give_int)
    e = _interp(t[1], t[2 + br], recv_int)
    if give_int < 0:
        r = 24 if prospect else 17
        b3 = _band(EV[r], best_give)
        x = best_recv if best_give == 0 else _cdiv(best_recv * 100, best_give)
        m = _interp(EV[r + 1], EV[r + 2 + b3], x)
        if m > 100:
            k = _interp(EV[31], EV[32], give_int)
            e = _cdiv(k * _cdiv((m - 100) * e, 100), 100) + e
    return e


def rule_b(recv: list[int], give: list[int], recv_int: int, give_int: int, extra: int = 0,
           difficulty: str = "medium") -> dict:
    """The CPU's answer level (1-8) to receiving `recv` for giving `give` (raw trade values), at the save's trade
    difficulty (gamesettings.trade_difficulty; Easy / Hard PROVEN in-game)."""
    r2, r3 = sum(recv), max(recv) if recv else 0
    g0, gd = max(1, sum(give)), max(give) if give else 0
    ratio = _cdiv(r2 * 100, extra + g0)
    e = _expected(recv_int, give_int, r3, gd, table=TABLES.get(difficulty, MED))
    t = _interp(EV[0], EV[1], gd)
    lo, hi = e - t, e + t
    if ratio < lo:
        if extra > 0 and lo <= _cdiv(r2 * 100, g0):
            lv = 1
        else:
            b = _band(EV[2], _cdiv(ratio * 100, lo))
            lv = 2 if b == 0 else (3 if b == 1 else 4)
    elif ratio <= hi:
        lv = 5
    else:
        lv = 6 + _band(EV[3], _cdiv((ratio - hi) * 100, hi))
    return {"level": lv, "code": LEVELS[lv][0], "text": LEVELS[lv][1], "ratio": ratio, "expected": e,
            "window": (lo, hi), "accepts": lv >= 5}


def _signed(p: Player) -> bool:
    return p.team_row is not None            # rights players (unsigned RFAs / draft picks) carry no cap hit


def _charge(fs: FranchiseSave, p: Player, club: int, burial: int) -> int:
    if not _signed(p):
        return 0
    hit = fo.contract(fs, p)["capHit"]
    return hit if p.team_row == club else max(0, hit - burial)


def cap_check(fs: FranchiseSave, club: int, out: list[Player], inc: list[Player]) -> dict:
    """The club's cap after the trade: incoming signed players join the NHL roster; rights players (unsigned) carry
    no cap hit and take no roster spot until they sign."""
    pay = fo.payroll(fs, club)
    ls = fo.league_salary(fs) or {}
    nhl = sum(1 for p in fs.players if p.team_row == club)
    after = pay["total"] - sum(_charge(fs, p, club, pay["burial"]) for p in out) + \
        sum(fo.contract(fs, p)["capHit"] for p in inc if _signed(p))
    roster = nhl - sum(1 for p in out if p.team_row == club) + sum(1 for p in inc if _signed(p))
    offseason = fs.date is not None and 7 <= fs.date.month <= 9
    fill = ls.get("rookieMax", 0) * max(0, ROSTER_FILL - roster) if offseason else 0
    counted = after + fill
    cap = pay["cap"]
    ok = cap is None or (counted <= cap + CAP_SLACK and after <= cap + RAW_SLACK)
    cnt = fo.counted_payroll(fs, club)
    if cnt is not None and cap is not None:          # in season: the game's cap-screen number and rule
        dplayers = after - pay["total"]
        counted = cnt["counted"] + round(dplayers * cnt["days"] / fo.SEASON_DAYS)
        pa = cnt["players"] + dplayers
        ok = not (pa > cnt["players"] and (counted > cap + CAP_SLACK or pa > cap + RAW_SLACK))
        fill = 0
    return {"before": pay["total"], "after": after, "fill": fill, "counted": counted, "cap": cap,
            "roster": roster, "offseason": offseason, "ok": ok,
            "space": (cap - counted) if cap is not None else None}


def evaluate(fs: FranchiseSave, mine: int, partner: int, give: list[Player], get: list[Player]) -> dict:
    """Our proposal to `partner`: we send `give`, we ask for `get`."""
    val = {p.rec: trades.player_value(fs, p) for p in give + get}
    recv = [val[p.rec]["raw"] for p in give]          # what the CPU receives
    gives = [val[p.rec]["raw"] for p in get]          # what the CPU gives
    block = smart.block_players(fs)
    on_block = bool(get) and all(block.get(p.pid) == partner for p in get)
    give_int = 100 if on_block else -100
    answers = {}
    if give and get:
        dif = GS.trade_difficulty(fs)
        answers = {"fill": rule_b(recv, gives, 100, give_int, difficulty=dif),
                   "neutral": rule_b(recv, gives, 0, give_int, difficulty=dif)}
    return {"values": {r: v for r, v in val.items()}, "sendRaw": sum(recv), "getRaw": sum(gives),
            "onBlock": on_block, "answers": answers,
            "capMine": cap_check(fs, mine, give, get), "capPartner": cap_check(fs, partner, get, give)}


# ---------------------------------------------------------------------------------------------- the full scenario
# The full scenario: draft picks on both sides, both clubs' cap this season and the next ones,
# salary kept on players we send and buyouts of our own players inside the same scenario. Rules: picks, cap (the check
# above), retention + buyouts (nhl27core.captools), roster minimums (CODE).
ROSTER_MIN = {"contracts": 24, "skaters": 20, "goalies": 3}       # the AI's hard rules; counts not checked vs the game
MAX_ITEMS = 5                                                     # the game's trade screen: five items a side


def next_draft(fs: FranchiseSave) -> int:
    return next((d["year"] for d in fo.draft_years(fs) if not d["done"]), fs.date.year if fs.date else 2027)


def pick_code(year: int, rnd: int, orig: int) -> int:
    """The game's pick id: -((year - 2026) x 1000 + round x 100 + original club) (VERIFIED)."""
    return -((year - 2026) * 1000 + rnd * 100 + orig)


def block_picks(fs: FranchiseSave) -> dict[int, int]:
    """pick code -> club row for the picks on clubs' trading blocks (ICxh kind 2 items with a negative id)."""
    out = {}
    try:
        t = fs.db.table("ICxh")
    except KeyError:
        return out
    items: dict = {}
    for i in range(t.cur_records):
        team, item, slot, val = (t.get(i, c) for c in ("gXCm", "eLrB", "wYJW", "XfbS"))
        items.setdefault((team, item), {})[slot] = val - 32768
    for (team, _), d in items.items():
        if d.get(0) == 2 and d.get(1, 0) < 0:
            out[d[1]] = team
    return out


def owned_picks(fs: FranchiseSave, club: int, drafts: int = 3) -> list[dict]:
    """The picks the club owns in the next `drafts` drafts, with the game's value (picks.pick_estimate)."""
    nxt = next_draft(fs)
    rank_map = PK.ranks(fs)
    block = block_picks(fs)
    out = []
    for year in range(nxt, nxt + drafts):
        for pk in fo.team_picks(fs, club, year):
            orig = pk.get("orig", club)
            est = PK.pick_estimate(fs, year, pk["round"], orig, nxt, rank_map)
            code = pick_code(year, pk["round"], orig)
            out.append({"code": code, "year": year, "round": pk["round"], "orig": orig,
                        "origAbbr": fs.teams[orig].abbr if 0 <= orig < len(fs.teams) else "", "own": orig == club,
                        "value": est["value"], "low": est["low"], "high": est["high"], "status": est["status"],
                        "basis": est["basis"], "rank": est["rank"], "ahead": est["ahead"],
                        "block": block.get(code) == club})
    out.sort(key=lambda x: (x["year"], x["round"], -x["value"]))
    return out


def _org(fs: FranchiseSave, club: int) -> set[int]:
    sb = fs.db.table("sbGR")
    aff = sb.get(club, "TxsC") - 1 if "TxsC" in sb.f else -1
    return {club, aff} - {-1}


def _charge_k(fs, p: Player, club: int, burial: int, k: int) -> int:
    """What the player costs this club's cap k seasons from now (0 when his contract has ended or he is unsigned)."""
    if not _signed(p):
        return 0
    c = fo.contract(fs, p)
    if c["years"] <= k:
        return 0
    return c["capHit"] if p.team_row == club else max(0, c["capHit"] - burial)


def scenario(fs: FranchiseSave, mine: int, partner: int, give: list[Player], get: list[Player],
             give_picks: list[dict] | None = None, get_picks: list[dict] | None = None,
             retain: dict[int, int] | None = None, buyouts: list[Player] | None = None, seasons: int = 3) -> dict:
    """The whole proposal: we send `give` + `give_picks` (keeping retain[rec] % of a player's cap hit), ask for `get` +
    `get_picks`, and buy out `buyouts` (our own players) in the same move. Returns the CPU's answer (rule B, two needs
    scenarios), per club and season the cap before / after, and every rule the scenario breaks."""
    give_picks, get_picks = list(give_picks or []), list(get_picks or [])
    retain = {r: max(0, int(v)) for r, v in (retain or {}).items() if v}
    buyouts = list(buyouts or [])
    val = {p.rec: trades.player_value(fs, p) for p in give + get}
    recv = [val[p.rec]["raw"] for p in give] + [x["value"] for x in give_picks]      # what the CPU receives
    gives = [val[p.rec]["raw"] for p in get] + [x["value"] for x in get_picks]       # what the CPU gives
    block = smart.block_players(fs)
    asked = [block.get(p.pid) == partner for p in get] + [x.get("block", False) for x in get_picks]
    on_block = bool(asked) and all(asked)
    give_int = 100 if on_block else -100
    answers = {}
    if recv and gives:
        dif = GS.trade_difficulty(fs)
        answers = {"fill": rule_b(recv, gives, 100, give_int, difficulty=dif),
                   "neutral": rule_b(recv, gives, 0, give_int, difficulty=dif)}

    caps = fo.cap_projection(fs, seasons)
    problems: list[dict] = []          # {club: 'mine' | 'partner', 'level': 'illegal' | 'check', 'text'}
    clubs = {}
    for side, club, out_p, in_p in (("mine", mine, give, get), ("partner", partner, get, give)):
        sheet = fo.cap_sheet(fs, club, seasons)
        burial = sheet["payroll"]["burial"]
        rows = []
        bo = buyouts if side == "mine" else []
        for k in range(seasons):
            before = sheet["seasons"][k]["committed"] if k < len(sheet["seasons"]) else None
            if before is None:
                continue
            after = before - sum(_charge_k(fs, p, club, burial, k) for p in out_p + bo)
            for p in in_p:
                hit = fo.contract(fs, p)["capHit"] if _signed(p) and fo.contract(fs, p)["years"] > k else 0
                kept = hit * retain.get(p.rec, 0) // 100 if side == "partner" else 0
                after += hit - kept                       # they pay what we did not keep
            if side == "mine":
                for p in out_p:
                    c = fo.contract(fs, p)
                    if p.rec in retain and _signed(p) and c["years"] > k:
                        after += c["capHit"] * retain[p.rec] // 100
                for p in bo:
                    b = CT.buyout(fs, p, club)
                    if b.get("possible") and k < 2 * b["years"]:
                        after += b["payment"]
            cap = caps[k]["cap"] if k < len(caps) else None
            rows.append({"season": caps[k]["season"] if k < len(caps) else None, "cap": cap, "before": before,
                         "after": after, "spaceBefore": None if cap is None else cap - before,
                         "spaceAfter": None if cap is None else cap - after})
        # this season: the game's cap check (counted payroll incl. the offseason roster fill)
        out_now = out_p + bo
        chk = cap_check(fs, club, out_now, in_p)
        delta = rows[0]["after"] - rows[0]["before"] if rows else 0
        after_now = chk["before"] + delta
        counted = after_now + chk["fill"]
        cap_now = chk["cap"]
        ok_now = cap_now is None or (counted <= cap_now + CAP_SLACK and after_now <= cap_now + RAW_SLACK)
        cnt = sheet.get("counted")
        if cnt is not None and cap_now is not None and rows:    # in season: the game's cap-screen number and rule
            dplayers = -sum(_charge_k(fs, p, club, burial, 0) for p in out_now)
            for p in in_p:
                hit = fo.contract(fs, p)["capHit"] if _signed(p) and fo.contract(fs, p)["years"] > 0 else 0
                dplayers += hit - (hit * retain.get(p.rec, 0) // 100 if side == "partner" else 0)
            ddead = delta - dplayers                         # salary kept + buyout payments: counted in full
            counted = cnt["counted"] + round(dplayers * cnt["days"] / fo.SEASON_DAYS) + ddead
            pa = cnt["players"] + dplayers
            ok_now = not (pa > cnt["players"] and (counted > cap_now + CAP_SLACK or pa > cap_now + RAW_SLACK))
        name = fs.teams[club].abbr if club < len(fs.teams) else str(club)
        if not ok_now:
            problems.append({"club": side, "level": "illegal",
                             "text": f"{name} WOULD BE OVER THIS SEASON'S CAP ({_m(counted)} COUNTED OF {_m(cap_now)}"
                                     + (f", INCL. {_m(chk['fill'])} TO FILL THE ROSTER TO 22" if chk["fill"] else "") + ")"})
        if len(rows) > 1 and rows[1]["cap"] is not None and rows[1]["after"] > rows[1]["cap"] \
                and rows[1]["after"] > rows[1]["before"]:
            problems.append({"club": side, "level": "illegal",
                             "text": f"{name} WOULD BE OVER NEXT SEASON'S CAP ({_m(rows[1]['after'])} OF "
                                     f"{_m(rows[1]['cap'])} ALREADY COMMITTED)"})
        # roster minimums (CODE; the game's own counts are not reproduced, so only a drop this trade causes is shown)
        org = _org(fs, club)
        members = [p for p in fs.players if p.team_row in org]
        gone = {p.rec for p in out_now}
        after_m = [p for p in members if p.rec not in gone] + [p for p in in_p if _signed(p)]
        for key, fn in (("contracts", lambda ps: len(ps)), ("skaters", lambda ps: sum(1 for p in ps if p.kind == "skater")),
                        ("goalies", lambda ps: sum(1 for p in ps if p.kind == "goalie"))):
            b, a = fn(members), fn(after_m)
            if a < ROSTER_MIN[key] and a < b:
                problems.append({"club": side, "level": "check",
                                 "text": f"{name} WOULD HAVE {a} {key.upper()} IN THE ORGANIZATION; THE GAME WANTS "
                                         f"{ROSTER_MIN[key]}+ (ITS COUNT MAY DIFFER)"})
        clubs[side] = {"club": club, "abbr": name, "seasons": rows, "counted": counted, "fill": chk["fill"],
                       "capNow": cap_now, "okNow": ok_now, "roster": chk["roster"]}

    # retained salary on players we send (captools.retention), counted together
    kept_total = 0
    for p in give:
        pct = retain.get(p.rec, 0)
        if not pct:
            continue
        r = CT.retention(fs, p, pct, mine)
        kept_total += r["kept"]
        for why in r["refusals"]:
            problems.append({"club": "mine", "level": "illegal", "text": f"KEEPING {pct} % OF {p.name.upper()}: {why.upper()}"})
    n_ret = sum(1 for p in give if retain.get(p.rec))
    if n_ret:
        used = CT._dead(fs, mine, "nretained")
        if used + n_ret > CT.RETAIN_MAX_CONTRACTS and n_ret > 1:
            problems.append({"club": "mine", "level": "illegal",
                             "text": f"{used + n_ret} RETAINED CONTRACTS THIS SEASON (THE GAME ALLOWS {CT.RETAIN_MAX_CONTRACTS})"})
        if caps and n_ret > 1 and CT._dead(fs, mine, "retained") + kept_total >= caps[0]["cap"] * CT.RETAIN_MAX_TOTAL_PCT // 100:
            problems.append({"club": "mine", "level": "illegal", "text": "SALARY KEPT THIS SEASON WOULD REACH 15 % OF THE CAP"})
    # buyouts (captools.buyout): the 10 %-of-the-cap limit over all of them (the over-cap test is the one above)
    bo_rows = []
    charge_now = 0
    for p in buyouts:
        b = CT.buyout(fs, p, mine)
        if not b.get("possible"):
            problems.append({"club": "mine", "level": "illegal", "text": f"BUYOUT OF {p.name.upper()}: {b['why'].upper()}"})
            continue
        charge_now += b["payment"]
        bo_rows.append({"rec": p.rec, "name": p.name.upper(), "payment": b["payment"], "years": 2 * b["years"],
                        "fraction": b["fraction"], "saving": b["saving"],
                        "seasons": [{"season": x["season"], "charge": x["charge"], "saving": x["saving"]} for x in b["seasons"]]})
    if buyouts and caps and CT._dead(fs, mine, "cba") + charge_now > caps[0]["cap"] // 100 * CT.BUYOUT_LIMIT_PCT:
        problems.append({"club": "mine", "level": "illegal", "text": "THIS SEASON'S BUYOUT CHARGES WOULD PASS 10 % OF THE CAP"})
    if len(give) + len(give_picks) > MAX_ITEMS or len(get) + len(get_picks) > MAX_ITEMS:
        problems.append({"club": "mine", "level": "illegal", "text": f"THE GAME TAKES {MAX_ITEMS} ITEMS A SIDE"})
    return {"values": val, "sendRaw": sum(recv), "getRaw": sum(gives), "onBlock": on_block, "answers": answers,
            "clubs": clubs, "problems": problems, "legal": not any(x["level"] == "illegal" for x in problems),
            "buyouts": bo_rows, "keptTotal": kept_total}


def _m(v) -> str:
    if v is None:
        return "–"
    return f"${v / 1e6:.3f}M" if abs(v) >= 1_000_000 else f"${v // 1000}K"
