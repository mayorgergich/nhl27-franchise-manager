"""nhl27core.expansion: expansion draft planner (read-only): CPU protection list per club plus the CPU selection
sequence of the expansion club.

build(fs, validate=None) -> dict. fs = an open FranchiseSave or a save path; validate = the after-draft save
(path or FranchiseSave), which adds the "validation" block (actual picks against the plan).

Status: protection VERIFIED against the save's +0x155 (988/992 players, 29/31 clubs; GmLogic 0x03CFAF90 / 0x03CFB380 /
0x03CFB700 with gmbrain T6 ExpDraftEv). Selection PARTLY (ExpansionDraftLogic 0x03E5C4B0 with gmbrain T5 ExpDraftDa):
right clubs and position split, 18/31 players exact; the template +2 shift (exemption templates) = ESTIMATE.
Tables T5 / T6 are in data/expansion.json."""
from __future__ import annotations

import datetime
import json
import struct
from pathlib import Path

from . import gamedata, runtimedb, trades
from .franchise import FranchiseSave
from .growth import eff_ceiling

_D = gamedata.load("expansion.json")
T5, T6 = _D["T5"], _D["T6"]


def _s8(b):
    return b - 256 if b > 127 else b


def _born(rec):
    try:
        return datetime.date(1900 + rec[0x135], rec[0x133] + 1, rec[0x132] + 1)
    except ValueError:
        return None


def _age_on(rec, d):
    b = _born(rec)
    return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


s16 = lambda v: v - 65536 if v >= 32768 else v
SEATTLE = 31


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def cdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def interp(xs, ys, x):
    """0x038C3220 with clamp (nhl27core.trades._interp)."""
    return trades._interp(xs, [s16(v) for v in ys], x, True)


def pct_between(a, b, x):
    """0x038C14F0"""
    lo, hi = min(a, b), max(a, b)
    d = hi - lo if hi != lo else 1
    x = max(lo, min(hi, x))
    return (x - lo) * 100 // d if (x - lo) < 0x147ae15 else 100


def place(a, b, pct):
    """0x038BEDD0 (clamped)"""
    p = pct if a <= b else 100 - pct
    lo, hi = min(a, b), max(a, b)
    if not 1 <= p <= 99:
        return lo if p == 0 else hi
    w = hi - lo + 1
    v = (w * p // 100) if w < 1000000 else (w // 100) * p
    return max(lo, min(hi, v + lo))


def lookup2d(B, rp, xp, xs):
    """0x038C3720: rows B+rp (primary axis) / B+rp+1 (secondary axis) / values rows B+rp+2+k"""
    ap, asx = T6[B + rp], T6[B + rp + 1]
    xp = max(min(ap[0], ap[-1]), min(max(ap[0], ap[-1]), xp))
    xs = max(min(asx[0], asx[-1]), min(max(asx[0], asx[-1]), xs))
    i = next((k for k in range(len(ap)) if ap[k] >= xp), len(ap) - 1)
    j = 1 if i == 0 else i - 1
    lo, hi = min(ap[i], ap[j]), max(ap[i], ap[j])
    if lo == hi:
        w = 100
    else:
        q = (xp - lo) * 100 // (hi - lo)
        w = q if ap[i] >= ap[j] else 100 - q
        if ap[i] < ap[j]:
            w = 100 - q
    A = interp(asx, T6[B + rp + 2 + i], xs)
    Bv = interp(asx, T6[B + rp + 2 + j], xs)
    return int(f32(f32(f32(w * A) / 100.0) + f32(f32((100 - w) * Bv) / 100.0)))


# ---------------------------------------------------------------------------------------------- inputs
def load(fs):
    ls = trades.league_salary(fs) or {}
    ctx = dict(fs=fs, minsal=ls.get('minimum', 850000), maxsal=ls.get('playerMax', 20800000),
               floor=ls.get('floor', 76900000), cap=ls.get('cap', 104000000),
               status=runtimedb.team_status(fs), nclubs=sum(1 for t in fs.teams if t.league == 'NHL'))
    pl = []
    for p in fs.players:
        r = fs.rec_bytes(p, original=True)
        org = r[0x1af]
        if org >= ctx['nclubs']:
            continue
        st = r[0x155]
        st = st - 256 if st > 127 else st
        if st not in (0, 1, 2, 3):
            continue
        age = _age_on(r, fs.date) if _born(r) else 25
        sal = struct.unpack_from('<H', r, 0xa0)[0] * 5000
        tv = trades.player_value(fs, p)['raw']
        d = dict(pid=p.pid, rec=p.rec, name=f'{p.first} {p.last}', org=org, pos=r[0x1ac], age=age, sal=sal,
                 years=r[0x14c], tv=tv, att26=eff_ceiling(r[0x1D5], r[0x1D2], _s8(r[0x1D3])),
                 status0=st, clause=r[0x137], team=struct.unpack_from('<H', r, 0x11a)[0])
        d['nmc'] = d['clause'] in (2, 4)
        d['cls4'] = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3}[d['pos']]
        d['grp'] = 0 if d['pos'] < 3 else (1 if d['pos'] == 3 else 2)
        pl.append(d)
    pl.sort(key=lambda d: d['pid'])
    return ctx, pl


# ---------------------------------------------------------------------------------------------- protection
def keep_scores(B, ctx, payroll, p, counts):
    tp = pct_between(ctx['floor'], ctx['cap'], payroll)
    sp = pct_between(ctx['minsal'], ctx['maxsal'], p['sal'])
    i11 = lookup2d(B, 0, tp, sp)
    i12 = lookup2d(B, 10, p['tv'], p['age'])
    i13 = lookup2d(B, 20, p['years'], p['att26'])
    w1, w2 = T6[B + 34], T6[B + 39]
    c = p['cls4']
    n = counts[c]
    counts[c] += 1
    r1, r2 = T6[B + 30 + c], T6[B + 35 + c]
    d1, d2 = r1[min(n, len(r1) - 1)], r2[min(n, len(r2) - 1)]
    s1 = ((w1[2] * i13) // 100 + (w1[1] * i12) // 100 + (w1[0] * i11) // 100) * d1 // 100
    s2 = ((i13 * w2[2]) // 100 + (i12 * w2[1]) // 100 + (i11 * w2[0]) // 100) * d2 // 100
    return s1, s2, dict(team_pct=tp, sal_pct=sp, i_salary=i11, i_value_age=i12, i_years_ovr=i13, decay1=d1, decay2=d2)


def run_protect(ctx, plist, block, status, order=-1, tie=0, payroll_mode='all', depth=0):
    """0x03CFAF90 for one club. status: pid -> 0/1/2/3 (modified). Returns (final status, info)."""
    payroll = sum(p['sal'] for p in plist if p['team'] < ctx['nclubs'])
    counts_all = [0, 0, 0]
    for p in plist:
        counts_all[p['grp']] += 1
    B = block * 40
    seq = sorted(plist, key=lambda p: -p['tv']) if order < 0 else sorted(plist, key=lambda p: p['tv'])
    cnt = [0, 0, 0, 0]
    sc = {}
    for p in seq:
        s = status[p['pid']]
        if s == 0:
            continue
        if s < 3:
            sc[p['pid']] = (1500, 1500, None)
        else:
            sc[p['pid']] = keep_scores(B, ctx, payroll, p, cnt)
    live = [p for p in plist if status[p['pid']] != 0]
    sc3 = {p['pid']: 3 for p in live}
    sc4 = dict(sc3)

    def srt(k):
        return sorted(live, key=lambda p: -sc[p['pid']][k])
    # scheme A: 7F 3D 1G by score 1
    totA, nA, brokeA, okA = 0, 0, False, False
    if counts_all[1] >= 3:
        F, D, g = 7, 3, True
        for p in srt(0):
            s = sc[p['pid']][0]
            if p['grp'] == 1 or p['grp'] == 0:
                if (D if p['grp'] == 1 else F) == 0:
                    if s == 1500:
                        brokeA = True
                        break
                    continue
                if p['grp'] == 1:
                    D -= 1
                else:
                    F -= 1
            else:
                if not g:
                    continue
                g = False
            nA += 1
            totA += s
            sc3[p['pid']] = 2
        okA = nA == 11 and not brokeA
    # scheme B: 8 skaters + 1G by score 2
    totB, nB, brokeB, dboth = 0, 0, False, 0
    S, g = 8, True
    for p in srt(1):
        s = sc[p['pid']][1]
        if p['cls4'] == 3:
            if not g:
                if s == 1500:
                    brokeB = True
                    break
                continue
            g = False
        else:
            if S == 0:
                if s == 1500:
                    brokeB = True
                    break
                continue
            S -= 1
            if p['cls4'] == 2 and sc3[p['pid']] == 2:
                dboth += 1
        nB += 1
        totB += s
        sc4[p['pid']] = 2
    okB = not brokeB and totB != 0
    scheme = None
    if okA or okB:
        if not okA:
            scheme = 'B'
        else:
            avgA = f32(totA / f32(11.0 if nA == 11 else nA))
            avgB = f32(totB / nB) if nB else 0.0
            scheme = 'B' if (okB and dboth != 3 and avgB > avgA) else 'A'
        flag = sc3 if scheme == 'A' else sc4
        ret = 0
        new = {}
        for p in live:
            s0 = status[p['pid']]
            new[p['pid']] = s0
            if s0 > 1:
                new[p['pid']] = flag[p['pid']]
            if new[p['pid']] in (1, 2):
                ret += 1
        orig = {p['pid']: status[p['pid']] for p in live}
        if ret in (9, 11):
            ex = [0, 0, 0]
            for p in live:
                if new[p['pid']] == 3:
                    ex[p['grp']] += 1
            if ex[0] + ex[1] > 0 and ex[2] > 0:
                out = dict(status)
                out.update(new)
                return out, dict(scheme=scheme, scores=sc, depth=depth, totA=totA if okA else None,
                                 totB=totB if okB else None, payroll=payroll)
            b3, b4 = ex[0] + ex[1] < 1, ex[2] > 0
        else:
            b3, b4 = True, False
        st2 = dict(status)
        for p in plist:
            if status[p['pid']] == 0 and depth == 0:
                continue
            if depth == 0:
                skater = p['cls4'] != 3
                st2[p['pid']] = 3 if not (not (b3 and skater) and (skater or b4)) else orig.get(p['pid'], status[p['pid']])
            else:
                st2[p['pid']] = 3
    else:
        st2 = dict(status)
        for p in plist:
            if depth == 0 and status[p['pid']] == 0:
                continue
            st2[p['pid']] = 3
    if depth >= 6:
        return st2, dict(scheme='fail', scores=sc, depth=depth, payroll=payroll)
    if depth >= 1:
        for p in plist:
            st2[p['pid']] = 3
    return run_protect(ctx, plist, block, st2, order, tie, payroll_mode, depth + 1)


def protect_all(ctx, pl, post_run=True, **kw):
    res = {}
    for c in range(ctx['nclubs']):
        plist = [p for p in pl if p['org'] == c]
        status = {p['pid']: (3 if p['status0'] == 2 else p['status0']) for p in plist}
        if c == SEATTLE or not plist:
            res[c] = (status, None, plist)
            continue
        blk = ctx['status'].get(c, 1)
        st, info = run_protect(ctx, plist, blk, status, **kw)
        res[c] = (st, info, plist)
    return res



# ---------------------------------------------------------------------------------------------- selection
def bracket_pairs(row, x):
    x = max(min(row[0], row[-1]), min(max(row[0], row[-1]), x))
    for i in range(len(row) // 2):
        if row[2 * i] <= x <= row[2 * i + 1]:
            return i
    return 0


def window(tpl, pick, ctx):
    k = bracket_pairs(T5[22], pick)
    r = T5[25 + 17 * tpl]
    return k, place(ctx['minsal'], ctx['maxsal'], r[2 * k]), place(ctx['minsal'], ctx['maxsal'], r[2 * k + 1])


def pick_score(tpl, k, p, lo, hi):
    """0x03CFC0D0 -> (total, terms) or (-1, ..) when outside the salary window"""
    b = 25 + 17 * tpl
    sal = p['sal']
    if sal < lo or hi < sal:
        row = T5[b + 1] if sal < lo else T5[b + 2]
        v = s16(row[k])
        if v == -1:
            return -1, None
        t_sal = v
    else:
        t_sal = interp(T5[b + 3], T5[b + 4], pct_between(lo, hi, sal))
    t_age = interp(T5[b + 7], T5[b + 8], p['age'])
    t_ovr = interp(T5[b + 9], T5[b + 10], p['att26'])
    t_yrs = interp(T5[b + 11], T5[b + 12], p['years'])
    vpd = cdiv(p['tv'] * 100, p['sal'] // 1000) if p['sal'] >= 1000 else 0
    t_vpd = interp(T5[b + 5], T5[b + 6], vpd)
    return t_sal + t_age + t_ovr + t_yrs + t_vpd, dict(salary=t_sal, age=t_age, ceiling=t_ovr, years=t_yrs, value_per_dollar=t_vpd)


def choose_group(best, counts):
    m = max(max(best), 0)
    cand = [g for g in range(5) if best[g] >= 0 and best[g] == m] or [0]
    if len(cand) > 1:
        def w(g):
            r = T5[1 + g]
            return r[min(counts[g], len(r) - 1)]
        mw = max(w(g) for g in cand)
        cand = [g for g in cand if w(g) == mw]
    if len(cand) > 1:
        rat = {g: counts[g] * 100 // max(1, T5[0][2 * g + 1]) for g in cand}
        mr = min(rat.values())
        cand = [g for g in cand if rat[g] == mr]
    if len(cand) > 1:
        pr = {g: (T5[12].index(g) if g in T5[12] else 9) for g in cand}
        mp = min(pr.values())
        cand = [g for g in cand if pr[g] == mp]
    return cand[0]


def run_select(ctx, pl, final, expansion_club, picks=None, exempt=(SEATTLE,), exemption_templates=False):
    """0x03E5C4B0.  final: org -> status dict (3 = exposed).  Returns list of pick records."""
    minF, minD, minG = T5[93]
    maxF, maxD, maxG = T5[94]
    total = T5[95][0]
    picks = picks or total
    avail = []
    for p in pl:
        if p['org'] in exempt or p['org'] == expansion_club or p['org'] not in final:
            continue
        if final[p['org']][p['pid']] == 3:
            avail.append(p)
    lists = [[p for p in avail if p['pos'] == g] for g in range(5)]
    s0 = {}
    counts = [0] * 5
    out = []
    for n in range(1, picks + 1):
        nf = sum(counts[:3])
        tpl = 0 if bracket_pairs(T5[22], n) < 5 else 1
        if exemption_templates:
            tpl += 2
        k, lo, hi = window(tpl, n, ctx)
        availF, availD, availG = sum(len(lists[g]) for g in range(3)), len(lists[3]), len(lists[4])
        maxFn = maxF if availD else total - minG
        b3, b6 = minF <= nf, availF < 1
        b4, b7 = counts[3] < minD, availD > 0
        b5, b8 = counts[4] < minG, availG > 0
        best = [-1] * 5
        for g in range(5):
            typ = 2 if g == 4 else (1 if g == 3 else 0)
            if typ == 1:
                ok = ((b6 or b3) and (not b8 or not b5)) or (b7 and b4)
            elif typ == 0:
                ok = (((not b7 or not b4) and (not b8 or not b5)) or (not b6 and not b3)) and nf < maxFn
            else:
                ok = (b8 and b5) or ((b6 or b3) and (not b7 or not b4))
            if not ok or not lists[g]:
                continue
            r = T5[1 + g]
            wgt = r[min(counts[g], len(r) - 1)]
            for p in lists[g]:
                s, terms = pick_score(tpl, k, p, lo, hi)
                s0[p['pid']] = 0 if s == -1 else cdiv(s * wgt, 100)
                p['_s'] = s
                p['_terms'] = terms
            lists[g].sort(key=lambda p: -s0[p['pid']])
            best[g] = s0[lists[g][0]['pid']]
        if max(best) < 0:
            break
        g = choose_group(best, counts)
        thr = interp(T5[6], T5[7 + g], n)
        top = best[g]
        cands = []
        if top == 0:
            cands = [lists[g][0]['org']]
        else:
            for p in lists[g]:
                if cdiv(s0[p['pid']] * 100, top) < thr:
                    break
                if p['org'] not in cands:
                    cands.append(p['org'])
        sums = []
        for c in cands:
            tot = 0
            for g2 in range(5):
                f = next((p for p in lists[g2] if p['org'] == c), None)
                if f is not None:
                    tot += max(0, s0.get(f['pid'], 0))
            sums.append(tot)
        bi, bv = -1, 10000
        for i, v in enumerate(sums):
            if v < bv:
                bi, bv = i, v
        club = cands[bi] if bi >= 0 else cands[0]
        pk = next(p for p in lists[g] if p['org'] == club)
        runner = [p for p in lists[g] if p['org'] != club][:1]
        out.append(dict(n=n, template=tpl, window=[lo, hi], group=g, group_best=best, club=club, pid=pk['pid'],
                        name=pk['name'], pos=pk['pos'], score=pk['_s'], weighted=s0[pk['pid']], terms=pk['_terms'],
                        candidates=cands, club_sums=sums,
                        margin=(s0[pk['pid']] - s0[runner[0]['pid']]) if runner else None,
                        beyond_total=n > total))
        counts[g] += 1
        for g2 in range(5):
            lists[g2] = [p for p in lists[g2] if p['org'] != club]
        for p in avail:
            p.pop('_terms', None)
    return out


POS = ['C', 'LW', 'RW', 'D', 'G']
EXP_CLUB = 32


def exposure_rank(ctx, plist, status):
    """exposed players of a club ranked by their best selection score over picks 1..30 (template 2/3)"""
    out = {}
    for n in range(1, 31):
        tpl = (0 if bracket_pairs(T5[22], n) < 5 else 1) + 2
        k, lo, hi = window(tpl, n, ctx)
        for p in plist:
            if status[p['pid']] == 3:
                s, _ = pick_score(tpl, k, p, lo, hi)
                out[p['pid']] = max(out.get(p['pid'], -1), s)
    return out


def _open(x):
    return x if isinstance(x, FranchiseSave) else FranchiseSave(Path(x))


def build(fs, validate=None):
    fs = _open(fs)
    ctx, pl = load(fs)
    res = protect_all(ctx, pl)
    final = {c: v[0] for c, v in res.items()}
    seq = run_select(ctx, pl, final, EXP_CLUB, picks=31, exemption_templates=True)
    byid = {p['pid']: p for p in pl}
    clubs = []
    for c in range(ctx['nclubs']):
        st, info, plist = res[c]
        if not plist:
            continue
        rk = exposure_rank(ctx, plist, st) if c != SEATTLE else {}
        players = []
        for p in plist:
            sc = (info or {}).get('scores', {}).get(p['pid'])
            players.append(dict(
                pid=p['pid'], name=p['name'], pos=POS[p['pos']], age=p['age'], cap_hit=p['sal'], years=p['years'],
                trade_value=p['tv'], ceiling=p['att26'], nmc=p['nmc'], status_in=p['status0'], status_out=st[p['pid']],
                keep1=sc[0] if sc else None, keep2=sc[1] if sc else None, terms=sc[2] if sc else None,
                pick_score=rk.get(p['pid'])))
        players.sort(key=lambda d: (-(d['keep1'] or -1), d['pid']))
        clubs.append(dict(club=c, team_status=ctx['status'].get(c), exempt=c == SEATTLE,
                          scheme=(info or {}).get('scheme'), reruns=(info or {}).get('depth'),
                          payroll=(info or {}).get('payroll'),
                          protected=[d['pid'] for d in players if d['status_out'] in (1, 2)],
                          exposed=[d['pid'] for d in players if d['status_out'] == 3],
                          players=players))
    out = dict(slot=fs.slot.name, date=str(ctx['fs'].date), nhl_clubs=ctx['nclubs'], expansion_club=EXP_CLUB,
               rules=dict(min_fdg=T5[93], max_fdg=T5[94], total=T5[95][0]), clubs=clubs, selection=seq)
    if validate:
        fs5 = _open(validate)
        actual = {}
        for p in pl:
            r5 = fs5.rec_bytes(fs5.by_rec[p['rec']], original=True)
            if r5[0x1af] == EXP_CLUB and p['org'] != EXP_CLUB:
                actual[p['pid']] = p['org']
        cl = {c['club']: c for c in clubs}
        ranks = []
        for pid, org in sorted(actual.items(), key=lambda kv: kv[1]):
            ex = cl.get(org, {}).get('players', [])
            lst = sorted([d for d in ex if d['status_out'] == 3], key=lambda d: (-(d['pick_score'] or -1), d['pid']))
            r = next((i + 1 for i, d in enumerate(lst) if d['pid'] == pid), None)
            ranks.append(dict(club=org, name=byid[pid]['name'], pos=POS[byid[pid]['pos']], exposed=r is not None,
                              rank=r, of=len(lst)))
        seqp = {s['pid']: s['club'] for s in seq}
        out['validation'] = dict(
            actual=len(actual), in_exposed=sum(1 for r in ranks if r['exposed']),
            seq_player_exact=sum(1 for pid, o in actual.items() if seqp.get(pid) == o),
            seq_club_exact=sum(1 for s in seq if s['club'] in set(actual.values())),
            rank1=sum(1 for r in ranks if r['rank'] == 1), ranks=ranks,
            protection_match=_prot_match(pl, res))
    return out


def _prot_match(pl, res):
    tot = ok = exact = 0
    for c, (st, info, plist) in res.items():
        if c == SEATTLE or not plist:
            continue
        e = True
        for p in plist:
            if p['status0'] == 0:
                continue
            tot += 1
            if st[p['pid']] == p['status0']:
                ok += 1
            else:
                e = False
        exact += e
    return dict(players=tot, match=ok, clubs_exact=exact)
