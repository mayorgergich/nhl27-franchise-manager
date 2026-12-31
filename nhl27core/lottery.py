"""Draft lottery and draft order (advice only).

Port of the game's rules (reproduces a whole 2027 first round). VERIFIED:
- every draft lottery is fixed when the franchise is created: the seed = draft year + league rule 0x9C, saved in
  WRGI (type 156, tier 0); reloading cannot change it;
- NHL 2022+ odds per 1000 (185 / 135 / 115 / 95 / 85 / 75 / 65 / 60 / 50 / 35 / 30 / 25 / 20 / 15 / 5 / 5; a 17th
  club weight 1), 2 draws, a club jumps at most 10 places, only round 1 changes; a club that appears twice among the
  last 8 winners (BDjM, 4 drafts) cannot win;
- draft order: non-playoff clubs worst first, ties by regulation wins, then regulation + OT wins; traded picks follow
  sDbJ.owner; an expansion club is placed 3rd in the pre-lottery order.
The standings are rebuilt from the schedule (yvnq) and game results (kPYO). The projection "if the season ended
today" ranks by points percentage and treats the 16 best clubs as the playoff clubs (the game's divisional playoff
picture is not modelled), so it is a projection until the season is over.
"""
from __future__ import annotations

from .franchise import FranchiseSave

ODDS = [185, 135, 115, 95, 85, 75, 65, 60, 50, 35, 30, 25, 20, 15, 5, 5]   # rodata 0x0DFCE6E0, per 1000
PLAYOFF_CLUBS = 16


class LCG:
    """The game's seeded random stream (0x03939360; seed 0 -> 0xAAAAAAAA)."""

    def __init__(self, seed: int):
        seed &= 0xFFFFFFFF
        self.s = 0xAAAAAAAA if seed == 0 else seed

    def roll(self, n: int) -> int:
        if n & (n - 1) == 0:
            v = self.s * 0x41C64E6D + 0x3039
            self.s = v & 0xFFFFFFFF
            return (n * ((v >> 16) & 0xFFFFFFFF)) >> 32
        while True:
            v = self.s * 0x41C64E6D + 0x3039
            self.s = v & 0xFFFFFFFF
            x = (v >> 16) & 0xFFFFFFFF
            r = x % n
            if ((r - n) & 0xFFFFFFFF) >= x:
                return r


def lottery(order: list, year: int, seed: int = 0, prev_winners=()) -> tuple[list, list]:
    """order: the lottery clubs worst first. Returns (the new first-round order of those slots,
    [(draw, index drawn 0-based, club)]). prev_winners: club ids in the 8 BDjM slots."""
    n = len(order)
    if n <= 1:
        return list(order), []
    rng = LCG(year + seed)
    seen, barred = set(), set()
    if year >= 2022:
        for t in prev_winners:
            (barred if t in seen else seen).add(t)
    items = [[i, ODDS[i] if i < 16 else 1] for i, t in enumerate(order) if t not in barred]
    draws, total = [], sum(w for _, w in items)
    for _ in range(2):
        if total <= 0:
            break
        r = rng.roll(total)
        pick = items[-1][0]
        for it in items:
            if r < it[1]:
                pick = it[0]
                break
            r -= it[1]
        draws.append(pick)
        for it in items:
            if it[0] == pick:
                total -= it[1]
                it[1] = 0
        if not any(it[1] > 0 for it in items):
            break
    tmp, out, res = list(order), [None] * n, []
    for k, d in enumerate(draws):
        team = tmp[d]
        tgt = k if (year < 2022 or d < 11) else d - 10
        tgt += out[tgt] is not None
        out[tgt] = team
        tmp[d] = None
        res.append((k + 1, d, team))
    j = 0
    for t in tmp:
        if t is None:
            continue
        while out[j] is not None:
            j += 1
        out[j] = t
    return out, res


# ---------------------------------------------------------------------------------------------- save inputs
def seed(fs: FranchiseSave) -> int:
    """League rule 0x9C rolled at franchise creation (WRGI type 156, tier 0; real = stored - 2^31)."""
    t = fs.db.table("WRGI")
    for i in range(t.cur_records):
        if t.get(i, "zXpZ") == 156 and t.get(i, "IjBZ") == 0:
            return t.get(i, "XfbS") - 2 ** 31
    return 0


def prev_winners(fs: FranchiseSave) -> list[int]:
    """Club ids of the last lottery winners (BDjM, valid rows; real = stored - 32768)."""
    try:
        t = fs.db.table("BDjM")
    except KeyError:
        return []
    return [t.get(i, "XfbS") - 32768 for i in range(t.cur_records) if t.get(i, "fwOw") == 1]


def nhl_clubs(fs: FranchiseSave) -> int:
    return fs.db.table("xLuM").cur_records


def standings(fs: FranchiseSave) -> dict[int, dict]:
    """Regular-season records per NHL club from the schedule (yvnq) and game results (kPYO)."""
    sch, gs = fs.db.table("yvnq"), fs.db.table("kPYO")
    res = {gs.get(i, "qEfv"): i for i in range(gs.cur_records)}
    n = nhl_clubs(fs)
    T = {c: dict(gp=0, w=0, pts=0, rw=0, row=0, gf=0, ga=0) for c in range(n)}
    for i in range(sch.cur_records):
        if sch.get(i, "jjMx") != 0 or sch.get(i, "XpWK") != 0:
            continue
        gi = res.get(sch.get(i, "qEfv"))
        if gi is None:
            continue
        hs, as_ = gs.get(gi, "OTmz"), gs.get(gi, "PFHk")
        if sch.get(i, "fdgg") == 0 and hs == 0 and as_ == 0:
            continue
        h, a = sch.get(i, "qkhY"), sch.get(i, "rOMv")
        if h not in T or a not in T or hs == as_:
            continue
        so, ot = gs.get(gi, "EgBC"), gs.get(gi, "UcZh")
        for me, mf, ma in ((h, hs, as_), (a, as_, hs)):
            T[me]["gp"] += 1
            T[me]["gf"] += mf
            T[me]["ga"] += ma
        win, lose = (h, a) if hs > as_ else (a, h)
        T[win]["w"] += 1
        T[win]["pts"] += 2
        if so or ot:
            T[lose]["pts"] += 1
        if not so:
            T[win]["row"] += 1
            if not ot:
                T[win]["rw"] += 1
    return T


def pre_lottery_order(fs: FranchiseSave) -> list[int]:
    """The lottery clubs worst first if the season ended today: by points percentage, then regulation wins, then
    regulation + OT wins; the best 16 are taken as the playoff clubs."""
    T = standings(fs)

    def key(c):
        r = T[c]
        return (r["pts"] / max(1, 2 * r["gp"]), r["rw"], r["row"], r["w"])
    order = sorted(T, key=key)
    return order[:max(0, len(order) - PLAYOFF_CLUBS)]


def outlook(fs: FranchiseSave, first_year: int, years: int = 3) -> list[dict]:
    """Per draft year the pre-lottery positions (1 = worst club) that win the two draws, assuming no club is barred;
    the lottery size is the club count minus 16."""
    s = seed(fs)
    n = max(0, nhl_clubs(fs) - PLAYOFF_CLUBS)
    out = []
    for y in range(first_year, first_year + years):
        _, draws = lottery(list(range(n)), y, s)
        out.append({"year": y, "winners": [d + 1 for _, d, _ in draws]})
    return out


def projected_first_round(fs: FranchiseSave, year: int) -> dict:
    """The next draft's lottery result if the season ended today: {'pre': clubs worst first, 'after': the first
    lottery picks after the draws, 'draws': [(draw, pre-lottery position, club)]}. Barred clubs (two of the last
    8 winners) are respected."""
    pre = pre_lottery_order(fs)
    after, draws = lottery(pre, year, seed(fs), prev_winners(fs))
    return {"pre": pre, "after": after, "draws": [(k, d + 1, t) for k, d, t in draws]}


def projected_order(fs: FranchiseSave, year: int) -> dict:
    """The next draft's order if the season ended today, as original club ids: 'round1' (after the lottery) and
    'later' (rounds 2-7 keep the pre-lottery order); the playoff clubs follow by points percentage (the game orders
    them by playoff round; not modelled). Also 'draws' [(draw, pre-lottery position, club)] and 'standings'."""
    T = standings(fs)

    def key(c):
        r = T[c]
        return (r["pts"] / max(1, 2 * r["gp"]), r["rw"], r["row"], r["w"])
    order = sorted(T, key=key)
    n = max(0, len(order) - PLAYOFF_CLUBS)
    pre, playoff = order[:n], order[n:]
    after, draws = lottery(pre, year, seed(fs), prev_winners(fs))
    return {"round1": after + playoff, "later": pre + playoff, "draws": [(k, d + 1, t) for k, d, t in draws],
            "pre": pre, "standings": T, "games": sum(r["gp"] for r in T.values()) // 2}
