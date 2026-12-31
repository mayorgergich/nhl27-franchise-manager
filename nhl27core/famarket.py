"""Free agency part 2 (advice only, never writes): who is bidding on a free agent, which clubs may bid
next and where he is likely to sign; and whether your own players will re-sign or extend.

Parts:
- KERNEL: port of the game's contract-decision kernel 0x03CB5220 + template loader
  0x03CB66D0. Terms score A (factors 0-4: intangibles, two-way, clause, years, cash; template row 16 weights) and
  interest B (factors 5-12: chemistry, prestige, taxes, roster quality, team status, market, local fans, national
  fans; row 17), B' = B + mood. Accept (VERIFIED on 4 saves): if B' < A then A >= 86 and B' >= f(A) (50 at A 86 ->
  36 at A 100), else B' >= 50 and A >= g(B') (86 at B' 50 -> 77 at B' 100). Score = clamp(A + B', 0, 200), halved on a
  refusal. B' VERIFIED (41/45 and 178/204 exact, the rest within 1); A ESTIMATED (clause / two-way / intangibles of
  the player are not all in the save; it differs between clubs only through the cash term, so ranking clubs works).
- MARKET: Stored (exact): the FA record (runtime type 2: the ask, the
  rights club's ask, template, next decision day), the open offers (type 8, kind 0) and the club records (type 9).
  Estimated: who offers next (cap room, an ICxh want within one grade, the CPU window = calendar code 74-95, about
  Jun 30 - Sep 18) and the destination ranking (best A + B' among the clubs that make an acceptable offer before his
  decision day). Validated only on 6 multi-offer players (5 hits): shown as "likely", not as a trusted percentage.
- RE-SIGN: own players in the last contract year (save +0x14C == 1, rights club +0x1AF == the club) and unsigned RFAs
  whose rights the club holds. Patience P = save +0x158 (VERIFIED byte; 0 not rolled yet, 1 not interested, 2
  lowballed out, 3-6 = P - 2 money/years refusals left), review bars and the interest roll (CODE + VERIFIED
  transitions 793/793). The extension ask = save +0xA8 x
  $5,000 (CODE, the game's stored ask), its length +0x156 (NAME-BASED). The evaluation uses the re-sign templates
  (T14), or the free-agency ones (T15) while P is 1 or 2 (CODE). A low offer never lowers his interest; a money or
  years refusal of an extension costs one patience point (CODE).
"""
from __future__ import annotations

import collections
import datetime
import json
import struct
from pathlib import Path

from . import gamedata, asks as AK
from . import frontoffice as fo
from . import runtimedb as RT
from . import tradeinterest as TI
from .franchise import FranchiseSave, Player

_T = gamedata.load("fa_kernel.json")["t"]
EPOCH = datetime.date(1900, 1, 1)
FACTORS = ["INTANGIBLES", "TWO-WAY", "CLAUSE", "YEARS", "CASH", "CHEMISTRY", "PRESTIGE", "TAXES", "ROSTER QUALITY",
           "TEAM STATUS", "MARKET", "LOCAL FANS", "NATIONAL FANS"]        # text switch 0x037CBAB0 (exact)
FILL_P = 0.88          # median CPU offer / ask in a July 2027 save
CPU_WINDOW = (74, 95)  # calendar code x of the CPU offer gate G2 (0x03D01200), about Jun 30 - Sep 18
STEP = 25_000          # offer search step for the lowest acceptable offer

# runtime record types and field ids (bit x 100 + width)
FA_REC, OFFER_REC, CLUB_REC, NEG_REC = 2, 8, 9, 12
OFFER = (("pid", 1220), ("club", 3206), ("kind", 3803), ("k$-10", 4317), ("yrs-1", 6003), ("clause", 6310),
         ("resp+1", 8907), ("acc", 9601), ("score", 9708), ("f105", 10503), ("A", 10807), ("B'", 11507),
         ("d129", 12916))
FA = (("pid", 1220), ("askO$k-10", 4917), ("askOy", 6604), ("age-13", 9106), ("ovr-36", 9706), ("role+1", 12005),
      ("moodin126", 12608), ("rights+1", 14407), ("nextday", 18016), ("askR$k-10", 24817), ("askRy", 26504))
NEG = (("pid", 1220), ("mood+60", 3208), ("club", 4006), ("initial", 6207), ("current", 6907), ("latest", 7907))
CLUBF = (("status", 3802), ("lfans", 4002), ("a224", 4407), ("market", 5102), ("nfans", 4202), ("a230", 7010),
         ("a234", 6307), ("a238", 5310), ("id", 1220))


def row(t: int, r: int) -> list[int]:
    return _T[str(t)][r]


# ------------------------------------------------------------------------------------------------ the kernel
def _pair_at(a, b, pct):
    lo, hi = min(a, b), max(a, b)
    if pct <= 0:
        return lo
    if pct >= 100:
        return hi
    return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))


def _interp(xs, ys, x):
    """0x038C3220; xs ascending or descending"""
    asc = xs[-1] >= xs[0]
    if (x <= xs[0]) if asc else (x >= xs[0]):
        return ys[0]
    for i in range(len(xs) - 1):
        x0, x1 = xs[i], xs[i + 1]
        if x1 != x0 and min(x0, x1) <= x <= max(x0, x1):
            pct = (x - x0) * 100 // (x1 - x0)
            if ys[i + 1] < ys[i]:
                pct = 100 - pct
            return _pair_at(ys[i], ys[i + 1], pct)
    return ys[-1]


def _sat_range(t, p, raw):
    return _interp(row(t, 20), row(t, 21 + p), raw)


def _tdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


class Template:
    """0x03CB66D0: one contract-eval template (37 per table; T14 re-sign, T15 free agency)."""

    def __init__(self, tpl: int, table: int = 14):
        def r(k):
            return row(table, 21 * tpl + k)
        self.tpl, self.table = tpl, table
        self.p = [max(-1, min(4, v)) for v in r(2)[:13]]
        c = r(7)
        self.cashband = [max(100, min(1500, c[0])), max(100, min(1500, c[1]))]
        self.r5 = [max(20, min(99, v)) for v in r(8)[:2]]
        self.r6 = [max(0, min(999, v)) for v in r(9)[:2]]
        self.r7 = [max(0, min(1000, v)) for v in r(10)[:2]]
        self.r8 = [max(30, min(99, v)) for v in r(11)[:2]]
        self.pref_status = max(0, min(3, r(12)[0]))
        self.pref_market = max(0, min(2, r(13)[0]))
        self.pref_lfans = max(0, min(3, r(14)[0]))
        self.pref_nfans = max(0, min(3, r(15)[0]))
        self.wA, self.wB = r(16)[:13], r(17)[:13]
        self.cat = r(18)[0]
        self.bar_B = max(0, min(100, row(55, 2 * self.cat)[4]))          # +0x84 (86)
        self.bar_A = max(0, min(100, row(55, 2 * self.cat + 1)[4]))      # +0x88 (50)


def evaluate(tp: Template, club: dict, offer: int, ask: int, years: int, asked_years: int, mood: int = 0,
             clause_raw=None, twoway_offered: int = 0, intang: int = 100, tw_pref: int = 0) -> dict:
    """Kernel result: {A, B, Bp, acc, score, sat (per factor, None = not used), barA, barB}"""
    p = tp.p
    sat: list = [None] * 13
    wA = wB = sA = sB = 0
    for i in range(13):
        if p[i] == -1:
            continue
        pi = p[i]
        if i == 0:
            v = intang
        elif i == 1:
            v = row(27, 20 + pi + 5 * tw_pref)[1 if twoway_offered else 0]
        elif i == 2:
            if clause_raw is None:
                continue
            v = _sat_range(26, pi, clause_raw)
        elif i == 3:
            rr = row(16, 15 + pi + 5 * asked_years)
            v = rr[max(0, min(len(rr) - 1, years - 1))]
        elif i == 4:
            x = ask // 1000
            lo, hi = tp.cashband[0] * x, tp.cashband[1] * x
            if offer < lo or offer > hi:
                edge = lo if offer < lo else hi
                raw = _tdiv(offer, edge // 1000) - 1000
            else:
                raw = 0
            v = _sat_range(17, pi, raw)
        elif i in (5, 6, 7, 8):
            val, rng, t, mul = {5: (club["a224"], tp.r5, 18, 1), 6: (club["a238"], tp.r6, 19, 1),
                                7: (club["a230"], tp.r7, 20, 10), 8: (club["a234"], tp.r8, 21, 1)}[i]
            lo, hi = rng[0] * mul, rng[1] * mul
            raw = val - lo if val < lo else (val - hi if val > hi else 0)
            v = _sat_range(t, pi, raw)
        elif i == 9:
            v = row(22, 20 + pi + 5 * tp.pref_status)[club["status"]]
        elif i == 10:
            v = row(23, 20 + pi + 5 * tp.pref_market)[club["market"]]
        elif i == 11:
            v = row(24, 20 + pi + 5 * tp.pref_lfans)[club["lfans"]]
        else:
            v = row(25, 20 + pi + 5 * tp.pref_nfans)[club["nfans"]]
        sat[i] = v
        wA += tp.wA[i]
        wB += tp.wB[i]
        sA += tp.wA[i] * v // 100
        sB += tp.wB[i] * v // 100
    A = sA * 100 // wA if wA else 0
    B = sB * 100 // wB if wB else 0
    Bp = mood + B
    barA, barB = bars(tp, A, Bp)
    acc = A >= barA and Bp >= barB
    score = max(0, min(200, A + Bp))
    return {"A": A, "B": B, "Bp": Bp, "acc": acc, "score": score if acc else score >> 1, "sat": sat,
            "barA": barA, "barB": barB}


def bars(tp: Template, A: int, Bp: int) -> tuple[int, int]:
    """(bar for A, bar for B') at the kernel end: the stronger score lowers the bar of the weaker one."""
    xs, ys = row(55, 2 * tp.cat), row(55, 2 * tp.cat + 1)
    if Bp < A:
        return tp.bar_B, _interp(xs, ys, A)
    return _interp(ys, xs, Bp), tp.bar_A


def accept_rule(A: int, Bp: int, cat: int = 0) -> bool:
    """The accept test on stored scores."""
    xs, ys = row(55, 2 * cat), row(55, 2 * cat + 1)
    if Bp < A:
        return A >= 86 and Bp >= _interp(xs, ys, A)
    return Bp >= 50 and A >= _interp(ys, xs, Bp)


def club_fit(tp: Template, club: dict) -> list[dict]:
    """The interest factors (5-12) he weighs: name, weight, satisfaction 0-100."""
    e = evaluate(tp, club, 0, 1_000_000, 1, 1)
    return [{"factor": FACTORS[i], "weight": tp.wB[i], "sat": e["sat"][i]}
            for i in range(5, 13) if e["sat"][i] is not None and tp.wB[i] > 0]


# ------------------------------------------------------------------------------------------------ save data
def _s8(b: int) -> int:
    return b - 256 if b > 127 else b


def _dec(w, layout) -> dict:
    return {n: RT.field(w, f) for n, f in layout}


def day(code: int) -> datetime.date | None:
    return EPOCH + datetime.timedelta(days=code) if code else None


def _wants(fs: FranchiseSave) -> dict:
    """club -> its ICxh want items (kind 0, with a role code), heaviest first (junk rows of the free
    list dropped by tradeinterest.valid_item)."""
    season = AK.league(fs)["year"]
    out = {}
    for tm, d in TI._block(fs).items():
        L = []
        for k, v in d.items():
            if v.get(0) == TI.BIAS and 4 in v and TI.valid_item(v, season):
                L.append({"item": k, "code": v[4] - TI.BIAS, "w": v.get(2, TI.BIAS) - TI.BIAS,
                          "amin": (v[6] - TI.BIAS) if 6 in v else None, "amax": (v[7] - TI.BIAS) if 7 in v else None})
        out[tm] = sorted(L, key=lambda x: -x["w"])
    return out


def want_hits(role: int, age: int, wants: list[dict], lenient: bool = False) -> list[dict]:
    """A want for his role (code 3 also takes role 2; lenient: one grade below too)."""
    hit = []
    for x in wants:
        c = x["code"]
        ok = role == c or (c == 3 and role == 2) or (lenient and c not in (0, 10, 19) and role == c - 1)
        if ok and (x["amin"] is None or x["amin"] <= age <= x["amax"]):
            hit.append(x)
    return hit


class Market:
    """The runtime FA data of one save (cached on it by market())."""

    def __init__(self, fs: FranchiseSave):
        self.fs = fs
        lg = AK.league(fs)
        self.date, self.year = lg["date"], lg["year"]
        self.today = (self.date - EPOCH).days
        self.x = AK.cal_x(self.date)
        by = collections.defaultdict(list)
        for w in RT.records(fs):
            by[RT.header(w[0])[0]].append(w)
        self.clubs = {}
        for w in by[CLUB_REC]:
            d = _dec(w, CLUBF)
            self.clubs[d["id"]] = d
        self.fa = {}
        for w in by[FA_REC]:
            r = _dec(w, FA)
            self.fa[r["pid"]] = r
        self.offers = collections.defaultdict(list)
        self.other_offers = collections.defaultdict(list)       # kinds 1-4 (qualifying offers, re-sign offers)
        for w in by[OFFER_REC]:
            r = _dec(w, OFFER)
            (self.offers if r["kind"] == 0 else self.other_offers)[r["pid"]].append(r)
        self.negs = {}
        for w in by[NEG_REC]:
            r = _dec(w, NEG)
            self.negs[r["pid"]] = r
        self._wants = None
        self._room = None

    @property
    def wants(self) -> dict:
        if self._wants is None:
            self._wants = _wants(self.fs)
        return self._wants

    def room(self, c: int) -> int:
        if self._room is None:
            mn = fo.league_minimum(self.fs)
            self._room = {}
            for k in range(32):
                sp = fo.payroll(self.fs, k, mn)["space"]
                self._room[k] = 10 ** 9 if sp is None else max(0, sp)
        return self._room.get(c, 0)

    def window_open(self) -> bool:
        return CPU_WINDOW[0] <= self.x <= CPU_WINDOW[1]


def market(fs: FranchiseSave) -> Market:
    m = getattr(fs, "_fa_market", None)
    if m is None:
        m = fs._fa_market = Market(fs)
    return m


def _ask(f: dict, rights_side: bool) -> tuple[int, int]:
    if rights_side and f["askR$k-10"]:
        return (f["askR$k-10"] + 10) * 1000, f["askRy"]
    return ((f["askO$k-10"] + 10) * 1000 if f["askO$k-10"] else 0), f["askOy"]


# ------------------------------------------------------------------------------------------------ free agents
def analyse(fs: FranchiseSave, p: Player, user_club: int | None = None) -> dict | None:
    """The ask, the open offers (stored A / B' / score once judged, else computed), predicted CPU
    suitors (ESTIMATE), the destination ranking (ESTIMATE) and the next decision day. None without an FA record."""
    mk = market(fs)
    f = mk.fa.get(p.pid)
    if f is None:
        return None
    tpl = f["moodin126"] - 1
    rights = f["rights+1"] - 1
    ask_o, ay_o = _ask(f, False)
    ask_r = (f["askR$k-10"] + 10) * 1000 if f["askR$k-10"] else 0
    age, role = f["age-13"] + 13, f["role+1"] - 1
    out = {"pid": p.pid, "age": age, "ovr": f["ovr-36"] + 36, "role": role, "template": tpl,
           "rightsClub": rights if 0 <= rights < 32 else None,
           "ask": (ask_o, ay_o), "askRights": (ask_r, f["askRy"]) if ask_r else None,
           "nextDecision": day(f["nextday"]), "offers": [], "suitors": [], "destination": [], "noOfferYet": None,
           "window": mk.window_open()}
    ok_tpl = 0 <= tpl <= 36
    tp = Template(tpl, 14) if ok_tpl else None
    held = {}
    for r in mk.offers.get(p.pid, []):
        c = r["club"]
        ask, ay = _ask(f, c == rights)
        off, yrs = (r["k$-10"] + 10) * 1000, r["yrs-1"] + 1
        o = {"club": c, "dollars": off, "years": yrs, "pctOfAsk": round(100 * off / ask, 1) if ask else None,
             "accepted": bool(r["acc"]), "judged": r["A"] > 0 or r["B'"] > 0, "signed": day(r["d129"]) if r["acc"] else None,
             "Acalc": None, "Bpcalc": None}
        if tp is not None and c in mk.clubs and ask:
            e = evaluate(tp, mk.clubs[c], off, ask, yrs, ay)
            o["Acalc"], o["Bpcalc"], o["acc_calc"] = e["A"], e["Bp"], e["acc"]
        if o["judged"]:
            o["A"], o["Bp"], o["score"] = r["A"], r["B'"], r["score"]
        else:
            o["A"], o["Bp"] = o["Acalc"], o["Bpcalc"]
            o["score"] = (o["Acalc"] + o["Bpcalc"]) if o["Acalc"] is not None else None
        out["offers"].append(o)
        held[c] = o
    if any(o["accepted"] for o in out["offers"]) or not (ok_tpl and ask_o):
        out["destination"] = [{"club": o["club"], "pct": 100.0, "score": o["score"]} for o in out["offers"] if o["accepted"]]
        return out
    in_window = mk.window_open()
    dec = f["nextday"]
    D = max(1, dec - mk.today) if dec else 14
    cand = []
    for c in range(32):
        if c == user_club or c not in mk.clubs:
            continue
        ask, _ = _ask(f, c == rights)
        if mk.room(c) < ask:
            continue
        hit = want_hits(role, age, mk.wants.get(c, []), True)
        cand.append((c, bool(hit), max((h["w"] for h in hit), default=0)))
    visits = D * (1.0 if mk.x >= 106 else 11 / 32)
    nel = max(1, len(cand))
    table = []
    for c, hit, w in cand:
        if c in held:
            continue
        pr = 0.0
        if in_window and hit:
            q = min(1.0, 6 / max(6, nel)) * 0.35
            pr = 1 - (1 - q) ** visits
        if pr > 0.005:
            ask, _ = _ask(f, c == rights)
            e = evaluate(tp, mk.clubs[c], int(ask * FILL_P / 5000) * 5000, ask, ay_o, ay_o)
            table.append({"club": c, "wantW": w, "pOffer": round(pr, 3), "A": e["A"], "Bp": e["Bp"],
                          "score": e["A"] + e["Bp"], "acc": e["acc"]})
    out["suitors"] = sorted(table, key=lambda t: -t["pOffer"])[:8]
    pool = []
    for c, o in held.items():
        if o["Acalc"] is None:
            continue
        ask, ay = _ask(f, c == rights)
        e = evaluate(tp, mk.clubs[c], o["dollars"], ask, o["years"], ay)
        pool.append((c, 0.95, e["acc"], o["A"] + o["Bp"] if o["A"] is not None else e["A"] + e["Bp"]))
    for t in table:
        pool.append((t["club"], t["pOffer"], t["acc"], t["score"]))
    pool.sort(key=lambda t: -t[3])
    left, res = 1.0, []
    for c, pr, acc, sc in pool:
        pw = pr * (1.0 if acc else 0.0) * left
        if pw > 0.004:
            res.append({"club": c, "pct": round(100 * pw, 1), "score": sc})
        left *= (1 - pr * (1.0 if acc else 0.0))
    out["destination"] = res[:5]
    out["noOfferYet"] = round(100 * left, 1)
    return out


def likely_word(pct: float) -> str:
    """Destination odds as words (the ranking is validated on 6 players only)."""
    return "LIKELY" if pct >= 60 else "POSSIBLE" if pct >= 20 else "LONG SHOT"


# ------------------------------------------------------------------------------------------------ patience
def _E77(r: int) -> list[int]:
    return row(77, r)


def _idx(v, hi):
    return 0 if v < 1 else min(v, hi) - 1


def patience_bars(rec: bytes, role: int, year: int) -> tuple[int, int]:
    """0x038F4650: (loses interest at morale <= lo, regains it at morale >= hi)."""
    p3, t = _idx(rec[0x1BB] + 1900 - year, 5), _idx(rec[0x1A2], 10)
    lo = _E77(41)[role] + _E77(43)[t] + _E77(45)[p3]
    hi = _E77(42)[role] + _E77(44)[t] + _E77(46)[p3]
    return lo, hi


def not_interested_chance(rec: bytes, role: int, year: int, fit: int) -> float:
    """0x038F4240: the chance the roll gives P = 1 ("not interested"), with his club fit B for the rights club."""
    p3 = max(1, min(5, rec[0x1BB] + 1900 - year))
    s = (_E77(p3 - 1)[role] + AK.interp(_E77(6), _E77(7), rec[0x18B], True) + _E77(5)[max(1, min(10, rec[0x1A2])) - 1]
         + AK.interp(_E77(47), _E77(48), fit, True))
    return 1 - max(0, min(100, s)) / 100


def patience_points(role: int) -> dict[int, int]:
    """T77 row 16 + role: the chance (%) of 3, 4, 5, 6 once he is interested."""
    w = _E77(16 + role)
    return {3 + i: w[i] for i in range(4)}


# ------------------------------------------------------------------------------------------------ re-sign
def _lowest(tp: Template, club: dict, ask: int, years: int, mood: int, floor: int) -> int | None:
    """The lowest offer (STEP grid, at his years) the kernel accepts; None if even 150 % of the ask fails."""
    hi = max(floor, ask * 3 // 2)
    v = max(floor, ask // 2 // STEP * STEP)
    while v <= hi:
        if evaluate(tp, club, v, ask, years, years, mood)["acc"]:
            return v
        v += STEP
    return None


def resign(fs: FranchiseSave, club: int) -> list[dict]:
    """Every player whose next deal is the club's call: under contract in his last year (rights club = the club) or
    an unsigned RFA whose rights the club holds. Per player: the ask, patience, club fit B' and whether he takes
    his ask, the lowest offer he takes (A ESTIMATED), the factors behind his interest."""
    mk = market(fs)
    lg = AK.league(fs)
    rec_club = mk.clubs.get(club)
    mn = lg["min"]
    out = []
    for p in fs.players:
        rec = fs.rec_bytes(p, original=True)
        if _s8(rec[0x1AF]) != club:
            continue
        f = mk.fa.get(p.pid)
        signed = p.team_row is not None
        if signed:
            if rec[0x14C] != 1 or rec[0x157] != 0:      # +0x157 = years of an extension already signed
                continue
        elif not (f and f["rights+1"] - 1 == club and fo.rights_kind(fs, p) == "RFA"):
            continue
        _, role, _, ovr = AK.worth_role(fs, p)
        P = rec[0x158] if signed else 0
        if signed:
            xa8 = struct.unpack_from("<H", rec, 0xA8)[0] * 5000
            if xa8:
                ask, years, src = xa8, rec[0x156] if 1 <= rec[0x156] <= 8 else AK.ask(fs, p)["years"], "stored"
            else:
                a = AK.ask(fs, p)
                ask, years, src = a["aav"], a["years"], "computed"
        else:
            ask, years = _ask(f, True)
            src = "stored"
        tpl = rec[0x14B] if signed else f["moodin126"] - 1
        neg = mk.negs.get(p.pid)
        mood = neg["mood+60"] - 60 if neg else 0
        row_ = {"rec": p.rec, "pid": p.pid, "signed": signed, "ovr": ovr, "role": role, "P": P,
                "ask": ask, "years": years, "askSource": src, "mood": mood, "template": tpl if 0 <= tpl <= 36 else None,
                "morale": rec[0x18B], "demand": 100 <= rec[0x191] <= 199, "ufa": rec[0x1BB] + 1900 - lg["year"] <= 1,
                "mayExtendJul1": rec[0x16D] != 0, "nextReview": day(struct.unpack_from("<H", rec, 0xAA)[0]) if signed else None,
                "nextDecision": day(f["nextday"]) if f and not signed else None}
        lo, hi = patience_bars(rec, role, lg["year"])
        row_.update(loseBar=lo, gainBar=hi)
        if row_["template"] is None or rec_club is None or not ask:
            row_.update(B=None, Bp=None, A=None, acc=None, lowest=None, fit=[], table=None, notInterested=None)
            out.append(row_)
            continue
        table = 15 if P in (1, 2) else 14
        tp = Template(tpl, table)
        e = evaluate(tp, rec_club, ask, ask, years, years, mood)
        low = _lowest(tp, rec_club, ask, years, mood, mn)
        row_.update(table=table, B=e["B"], Bp=e["Bp"], A=e["A"], acc=e["acc"], barA=e["barA"], barB=e["barB"],
                    lowest=low, fit=club_fit(tp, rec_club),
                    notInterested=(not_interested_chance(rec, role, lg["year"], e["B"]) if P == 0 and signed else None),
                    points=patience_points(role))
        out.append(row_)
    return out
