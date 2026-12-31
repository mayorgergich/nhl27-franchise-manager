"""Line chemistry optimizer (advice only, never writes): the full combinations of a club's lines, D
pairs and PP / PK units that give the most chemistry, on the game's own chemistry model (nhl27core.chemistry; CODE,
not yet checked against the game screen). Chemistry is a fit hint for the user's own club (no in-game effect found
for it); for a CPU club the game adds the boost in simulated games.

Modes (who may move where; the objective is the sum of the units' chemistry):
  SLOTS  the same players on each line / pair / unit, only their slots change (C / LW / RW, LD / RD, PP / PK slots);
  TIERS  forwards stay in their tier (the six best by overall on lines 1-2, the next six on lines 3-4), D in theirs
         (the four best on pairs 1-2), PP units are rebuilt from the ten current PP players, PK units from the current
         PK forwards and D; any arrangement inside a tier. Exhaustive, so the best possible;
  OPEN   any healthy skater of the club's NHL roster in any even-strength slot (scratches included), PP / PK as TIERS;
         a swap search from the TIERS answer (best found, not proven best).
Even-strength forwards: 4 lines x C / LW / RW, D: 3 pairs x LD / RD. PP: 2 units x C, LW, RW, LD, RD (any skater in any
slot, position fit scores it). PK: 3 units x C, LW (forwards) + LD, RD (D)."""
from __future__ import annotations

import itertools

from . import chemistry as CH
from . import roster as RO
from .franchise import FranchiseSave

MODES = ("slots", "tiers", "open")
F_SLOTS, D_SLOTS = (0, 1, 2), (3, 4)
PP_SLOTS, PK_SLOTS = (0, 1, 2, 3, 4), (0, 1, 3, 4)
SLOT_FIELD = {0: "c", 1: "lw", 2: "rw", 3: "ld", 4: "rd"}


def _healthy_skaters(fs: FranchiseSave, club: int) -> list:
    out = []
    for p in fs.players:
        if p.team_row != club or RO.group(p) == "G" or not RO.healthy(RO.injury(fs, p)):
            continue
        out.append(p)
    return out


class _Ctx:
    def __init__(self, fs: FranchiseSave, club: int):
        self.fs, self.club = fs, club
        self.csid = CH.coach_style(fs, club)
        self.buy = CH.buyins(fs)
        self.by = {p.pid: p for p in fs.players}
        self._m, self._ev, self._st = {}, {}, {}

    def m(self, pid: int, slot: int) -> dict:
        k = (pid, slot)
        if k not in self._m:
            self._m[k] = CH.member(self.fs, self.by[pid], slot, self.buy)
        return self._m[k]

    def ev(self, unit: int, line: int, pids: tuple) -> int:
        """chemistry of one even-strength line: pids in slot order (C, LW, RW / LD, RD)"""
        k = (unit, line, pids)
        if k not in self._ev:
            slots = F_SLOTS if unit == 0 else D_SLOTS
            self._ev[k] = CH.unit_chem([self.m(p, s) for p, s in zip(pids, slots)], unit, line, self.csid)[0]
        return self._ev[k]

    def st(self, kind: str, u: int, pids: tuple) -> int:
        k = (kind, u, pids)
        if k not in self._st:
            slots = PP_SLOTS if kind == "pp" else PK_SLOTS
            self._st[k] = CH.st_unit_chem([self.m(p, s) for p, s in zip(pids, slots)], kind, u, self.csid,
                                          len(slots))[0]
        return self._st[k]

    def best_order(self, unit: int, line: int, members: tuple) -> tuple[int, tuple]:
        best = (-2, members)
        for perm in itertools.permutations(members):
            v = self.ev(unit, line, perm)
            if v > best[0]:
                best = (v, perm)
        return best

    def best_st_order(self, kind: str, u: int, members: tuple, fixed_split: bool = False) -> tuple[int, tuple]:
        """PP: any order of 5; PK: forwards (first two) at C / LW, D (last two) at LD / RD."""
        best = (-2, members)
        if kind == "pk" and fixed_split:
            for f in itertools.permutations(members[:2]):
                for d in itertools.permutations(members[2:]):
                    v = self.st("pk", u, f + d)
                    if v > best[0]:
                        best = (v, f + d)
            return best
        for perm in itertools.permutations(members):
            v = self.st(kind, u, perm)
            if v > best[0]:
                best = (v, perm)
        return best


def _ovr(ctx, pid):
    return ctx.fs.rec_bytes(ctx.by[pid], original=True)[0x1C3]


def _split_lines(ctx, pids: list[int], n: int, unit: int, line0: int) -> tuple[int, list[tuple]]:
    """Best partition of n * size players into the lines line0 .. line0 + n - 1, each in its best order."""
    return _split_rec(ctx, list(pids), list(range(line0, line0 + n)), unit, 3 if unit == 0 else 2)


def _split_rec(ctx, pids, idxs, unit, size):
    if len(idxs) == 1:
        v, o = ctx.best_order(unit, idxs[0], tuple(pids))
        return v, [o]
    first, rest = pids[0], pids[1:]
    best = (-10 ** 9, [])
    for mates in itertools.combinations(rest, size - 1):
        grp = (first,) + mates
        others = [p for p in rest if p not in mates]
        for k, li in enumerate(idxs):
            v1, o1 = ctx.best_order(unit, li, grp)
            v2, os_ = _split_rec(ctx, others, idxs[:k] + idxs[k + 1:], unit, size)
            if v1 + v2 > best[0]:
                best = (v1 + v2, os_[:k] + [o1] + os_[k:])
    return best


def current(fs: FranchiseSave, club: int) -> dict:
    """The lines as the game has them: {'ev': {label: pids in slot order}, 'st': {label: pids}}."""
    ev = {lab: tuple(m["pid"] for m in ms) for lab, _, _, ms in CH.lines(fs, club)}
    st = {lab: tuple(m["pid"] for m in ms) for lab, _, _, _, ms in CH.units(fs, club)}
    return {"ev": ev, "st": st}


def _score(ctx, ev: dict, st: dict) -> dict:
    out = {}
    for lab, pids in ev.items():
        unit, line = (0, int(lab[1]) - 1) if lab[0] == "F" else (1, int(lab[1]) - 1)
        full = len(pids) == (3 if unit == 0 else 2)
        out[lab] = ctx.ev(unit, line, tuple(pids)) if full else -1
    for lab, pids in st.items():
        kind, u = lab[:2].lower(), int(lab[2]) - 1
        full = len(pids) == (5 if kind == "pp" else 4)
        out[lab] = ctx.st(kind, u, tuple(pids)) if full else -1
    return out


def _ev_tiers(ctx, cur_ev: dict, mode: str) -> dict:
    F = [p for lab in ("F1", "F2", "F3", "F4") for p in cur_ev.get(lab, ())]
    D = [p for lab in ("D1", "D2", "D3") for p in cur_ev.get(lab, ())]
    out = dict(cur_ev)
    if mode == "slots" or len(F) != 12 or len(D) != 6:
        for lab, pids in cur_ev.items():
            unit, line = (0 if lab[0] == "F" else 1), int(lab[1]) - 1
            if len(pids) == (3 if unit == 0 else 2):
                out[lab] = ctx.best_order(unit, line, tuple(pids))[1]
        return out
    F = sorted(F, key=lambda p: -_ovr(ctx, p))
    D = sorted(D, key=lambda p: -_ovr(ctx, p))
    for grp, labs, unit, l0 in ((F[:6], ("F1", "F2"), 0, 0), (F[6:], ("F3", "F4"), 0, 2),
                                (D[:4], ("D1", "D2"), 1, 0), (D[4:], ("D3",), 1, 2)):
        _, lines = _split_lines(ctx, grp, len(labs), unit, l0)
        for lab, o in zip(labs, lines):
            out[lab] = o
    return out


def _ev_open(ctx, start: dict, pool_f: list[int], pool_d: list[int]) -> dict:
    """Swap search over every even-strength slot plus the healthy scratches (first improvement, until none)."""
    labs_f, labs_d = ("F1", "F2", "F3", "F4"), ("D1", "D2", "D3")
    for labs, pool, unit, size in ((labs_f, pool_f, 0, 3), (labs_d, pool_d, 1, 2)):
        slots = [list(start[lab]) for lab in labs]
        if any(len(s) != size for s in slots):
            continue
        bench = [p for p in pool if all(p not in s for s in slots)]

        def val(i):
            return ctx.ev(unit, i, tuple(slots[i]))
        improved = True
        while improved:
            improved = False
            pos = [(i, k) for i in range(len(slots)) for k in range(size)]
            for a in range(len(pos)):
                for b in range(a + 1, len(pos)):
                    (i, k), (j, l) = pos[a], pos[b]
                    before = val(i) + (val(j) if j != i else 0)
                    slots[i][k], slots[j][l] = slots[j][l], slots[i][k]
                    after = val(i) + (val(j) if j != i else 0)
                    if after > before:
                        improved = True
                    else:
                        slots[i][k], slots[j][l] = slots[j][l], slots[i][k]
                for bi in range(len(bench)):
                    i, k = pos[a]
                    before = val(i)
                    slots[i][k], bench[bi] = bench[bi], slots[i][k]
                    if val(i) > before:
                        improved = True
                    else:
                        slots[i][k], bench[bi] = bench[bi], slots[i][k]
        for lab, s in zip(labs, slots):
            start[lab] = tuple(s)
    return start


def _pp(ctx, cur_st: dict, mode: str) -> dict:
    a, b = cur_st.get("PP1", ()), cur_st.get("PP2", ())
    if len(a) != 5 or len(b) != 5:
        return {}
    if mode == "slots":
        return {"PP1": ctx.best_st_order("pp", 0, tuple(a))[1], "PP2": ctx.best_st_order("pp", 1, tuple(b))[1]}
    pool = list(a) + list(b)
    best = (-1, None)
    first, rest = pool[0], pool[1:]
    for mates in itertools.combinations(rest, 4):
        g1 = (first,) + mates
        g2 = tuple(p for p in rest if p not in mates)
        for u1, u2 in ((g1, g2), (g2, g1)):
            v1, o1 = ctx.best_st_order("pp", 0, u1)
            v2, o2 = ctx.best_st_order("pp", 1, u2)
            if v1 + v2 > best[0]:
                best = (v1 + v2, {"PP1": o1, "PP2": o2})
    return best[1]


def _pk(ctx, cur_st: dict, mode: str) -> dict:
    labs = [lab for lab in ("PK1", "PK2", "PK3") if len(cur_st.get(lab, ())) == 4]
    if not labs:
        return {}
    if mode == "slots" or len(labs) != 3:
        return {lab: ctx.best_st_order("pk", int(lab[2]) - 1, tuple(cur_st[lab]), True)[1] for lab in labs}
    F = [p for lab in labs for p in cur_st[lab][:2]]
    D = [p for lab in labs for p in cur_st[lab][2:]]
    if len(set(F)) != 6 or len(set(D)) != 6:                 # a player on two PK units: keep their slots only
        return {lab: ctx.best_st_order("pk", int(lab[2]) - 1, tuple(cur_st[lab]), True)[1] for lab in labs}

    def pairs(xs):
        if not xs:
            yield []
            return
        f, rest = xs[0], xs[1:]
        for k, o in enumerate(rest):
            for tail in pairs(rest[:k] + rest[k + 1:]):
                yield [(f, o)] + tail
    best = (-1, None)
    for fp in pairs(F):
        for dp in pairs(D):
            for perm in itertools.permutations(range(3)):
                tot, units = 0, {}
                for u in range(3):
                    v, o = ctx.best_st_order("pk", u, fp[u] + dp[perm[u]], True)
                    tot += v
                    units[f"PK{u + 1}"] = o
                if tot > best[0]:
                    best = (tot, units)
    return best[1]


def optimize(fs: FranchiseSave, club: int, mode: str = "tiers") -> dict:
    """{'mode', 'current': {ev, st}, 'best': {ev, st}, 'chem': {label: (before, after)}, 'gain', 'moves': [...]}"""
    ctx = _Ctx(fs, club)
    cur = current(fs, club)
    ev = _ev_tiers(ctx, dict(cur["ev"]), mode)
    if mode == "open":
        sk = _healthy_skaters(fs, club)
        pf = [p.pid for p in sk if p.pid in ctx.by and fs.rec_bytes(p, original=True)[0x1AC] < 3]
        pd = [p.pid for p in sk if p.pid in ctx.by and fs.rec_bytes(p, original=True)[0x1AC] == 3]
        ev = _ev_open(ctx, ev, pf, pd)
    st = dict(cur["st"])
    st.update(_pp(ctx, cur["st"], mode))
    st.update(_pk(ctx, cur["st"], mode))
    before, after = _score(ctx, cur["ev"], cur["st"]), _score(ctx, ev, st)
    chem = {lab: (before[lab], after.get(lab, before[lab])) for lab in before}
    gain = sum(a - b for b, a in chem.values() if a >= 0 and b >= 0)
    return {"mode": mode, "current": cur, "best": {"ev": ev, "st": st}, "chem": chem, "gain": gain,
            "moves": moves(cur, {"ev": ev, "st": st})}


def moves(cur: dict, best: dict) -> list[dict]:
    """Every player whose slot changes: {pid, unit 'ev' / 'st', from (label, slot) or None, to (label, slot)}."""
    out = []
    for part, slots_of in (("ev", lambda lab: F_SLOTS if lab[0] == "F" else D_SLOTS),
                           ("st", lambda lab: PP_SLOTS if lab.startswith("PP") else PK_SLOTS)):
        where_now = {}
        for lab, pids in cur[part].items():
            for p, s in zip(pids, slots_of(lab)):
                where_now.setdefault(p, (lab, s))
        for lab, pids in best[part].items():
            for p, s in zip(pids, slots_of(lab)):
                if where_now.get(p) != (lab, s) and not (part == "st" and (lab, s) in
                                                         [w for q, w in where_now.items() if q == p]):
                    out.append({"pid": p, "part": part, "from": where_now.get(p), "to": (lab, s)})
    return out


def field_map(lines: dict) -> dict:
    """{rgQY line field: pid} for a lines dict (ev + st), the shape lines_page renders (l1c, pp_1lw, pk4_2ld ...)."""
    out = {}
    for lab, pids in lines["ev"].items():
        slots = F_SLOTS if lab[0] == "F" else D_SLOTS
        for p, s in zip(pids, slots):
            out[f"l{lab[1]}{SLOT_FIELD[s]}"] = p
    for lab, pids in lines["st"].items():
        if lab.startswith("PP"):
            for p, s in zip(pids, PP_SLOTS):
                out[f"pp_{lab[2]}{SLOT_FIELD[s]}"] = p
        else:
            for p, s in zip(pids, PK_SLOTS):
                out[f"pk4_{lab[2]}{SLOT_FIELD[s]}"] = p
    return out
