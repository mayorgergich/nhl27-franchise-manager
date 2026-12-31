"""nhl27core.league: league watch data for a franchise slot (read-only): standings (divisions / conferences, playoff line),
player season stats + leaders, the ubnj transaction log, league-wide injuries.

build(fs, section=None): fs = a FranchiseSave or a slot path; section None = all four sections, else one of
standings | stats | transactions | injuries.

Every scalar carries {"v": value, "s": status}: V = VERIFIED (reproduces save data / the game's own result), C = CODE (read in
the decompile or a game table), E = ESTIMATE (heuristic / our rule), N = NAME-BASED (name or shape only).  Tables are
{"columns": [...], "status": {column: s}, "rows": [[...]]} so the tags stay per column.  Output is deterministic: fixed key
order, integers where possible, rounded percentages, explicit tie-breaks, club / player ids last.

Known gaps: blocks / hits / giveaways / takeaways (blk_like ...) are NAME-BASED; goalie regulation
losses are E; ranks are E; head-to-head is not modelled; ubnj types 9-14 and 18 are NAME-BASED; goalie SO / regulation-win
splits are off by 1 on 2-5 clubs; goalie GA / SA run 4-7 under the team totals; no AHL / junior stat lines.

Helpers reused from the manager (identical for these inputs): awards.rows (TDB rows with meta names), awards._parse (season
stats chunk records), data/injury.json (detailed type -> type, MaxDaysForPlayable).  The injury decoder is ported privately.
"""
from __future__ import annotations

import collections
import datetime
import json
import struct
from fractions import Fraction
from pathlib import Path

from . import gamedata
from .awards import _parse, rows as tdb_rows
from .franchise import FranchiseSave

_INJ = gamedata.load("injury.json")

EPOCH = datetime.date(1900, 1, 1)
SETTINGS_CHUNK = 0x5858b61e
POS = {0: 'C', 1: 'LW', 2: 'RW', 3: 'D', 4: 'G'}
SECTIONS = ('standings', 'stats', 'transactions', 'injuries')

# detailed injury type id (+0x169) -> name and body area by generic type index
INJ_NAMES = {
    1: 'Abs', 2: 'Ribs', 3: 'Back', 4: 'Shoulder (L)', 5: 'Shoulder (R)', 6: 'Neck', 7: 'Concussion',
    8: 'Nose', 9: 'Jaw', 10: 'Flu', 11: 'Foot (L)', 12: 'Foot (R)', 13: 'Ankle (L)', 14: 'Ankle (R)',
    15: 'Knee (L)', 16: 'Knee (R)', 17: 'Leg (L)', 18: 'Leg (R)', 19: 'Groin', 20: 'Hip (L)', 21: 'Hip (R)',
    22: 'Arm (L)', 23: 'Arm (R)', 24: 'Wrist (L)', 25: 'Wrist (R)', 26: 'Elbow (L)', 27: 'Elbow (R)',
    28: 'Hand (L)', 29: 'Hand (R)',
    30: 'Groin', 31: 'Hip', 32: 'Collarbone', 33: 'Back', 34: 'Concussion', 35: 'Shoulder', 36: 'Knee',
    37: 'Ankle', 38: 'Toe', 39: 'Foot', 40: 'Hamstring', 41: 'Finger', 42: 'Wrist', 43: 'Thumb', 44: 'Hand'}
INJ_SEVERITY = {1: 'minor', 2: 'moderate', 3: 'serious', 4: 'severe'}      # manager labels for 1-4 (not game text)
_AREA_TEXT = {'torso': 'torso', 'arm': 'arms', 'leg': 'legs'}


def _area_of(ti):
    if ti <= 9: return 'torso'
    if ti <= 15: return 'leg'
    if ti <= 19: return 'arm'
    if ti <= 25: return 'torso'
    if ti <= 30: return 'leg'
    return 'arm'


def _game_day(db):
    try:
        t = db.table('xLuM')
        f = next(f for f in t.fields if f['name'] == 'qZKv')
        return max(t.get(i, f) for i in range(t.cur_records))
    except Exception:
        return None


def _decode_injury(rec, game_day=None):
    """The fields of the injury record that the injuries section reads (None = not injured)."""
    det = rec[0x169]
    if not det:
        return None
    m = _INJ['detailedToType']
    ti = m[det - 1] if 1 <= det <= len(m) else None
    t = _INJ['types'].get(str(ti)) if ti else None
    r2 = t['playable'] if t else 0
    sev = rec[0x168]
    left = rec[0x162]
    d_inj = struct.unpack_from('<H', rec, 0xd2)[0]
    d_ret = struct.unpack_from('<H', rec, 0xd4)[0]
    area = _area_of(ti) if ti else '?'
    return dict(type_id=det, name=INJ_NAMES.get(det, '?'), area_text=_AREA_TEXT.get(area, '?'), severity=sev,
                severity_text=INJ_SEVERITY.get(sev, '?'), length_days=rec[0x166], days_left=left,
                injury_date=(EPOCH + datetime.timedelta(days=d_inj)) if d_inj else None,
                return_date=(EPOCH + datetime.timedelta(days=d_ret)) if d_ret else None,
                playable=left <= r2, evaluation_days_left=rec[0x163])


# ---- group names.  The ids come from the save (sbGR divisiongroup KMGC / conferencegroup uTwO)
# (NHL: "Pacific teams 8, Central 9, Atlantic 10, Metropolitan 11; Western 6, Eastern 7", verified by membership) and the loc strings
# AtlanticDivision / CentralDivision / PacificDivision / NHLDivisionD / WesternConference / EasternConference.  AHL names by membership
# (Atlantic = CLT HFD HER LV PRO SPR WBS, North = BEL HAM CLE LAV ROC SYR TOR UTC ...): NAME-BASED.
DIV_NAMES = {8: ('Pacific', 'V'), 9: ('Central', 'V'), 10: ('Atlantic', 'V'), 11: ('Metropolitan', 'V'),
             15: ('Atlantic', 'N'), 16: ('North', 'N'), 17: ('Central', 'N'), 18: ('Pacific', 'N')}
CONF_NAMES = {6: ('Western', 'V'), 7: ('Eastern', 'V'), 13: ('Western', 'N'), 14: ('Eastern', 'N')}

# ---- game rules for the standings format.  setting.csv ids 453-472 hold values that do NOT describe the 32-club league (dead leftovers of
# a custom league: 2 divisions, 1 conference, 2 qualifiers, goal differential x4).  The game's DEFAULTS context
# (66) = the NHL format below (contextsetting.csv): 4 divisions, 2 conferences, DIVISIONAL playoffs, 16 qualifiers, tie-breakers
# regulation wins / regulation + OT wins / total wins / goal differential.  Choice list 102 = tie-breaker values, 103 = playoff types.
TB_NAMES = {0: 'regulation wins', 1: 'regulation and OT wins', 2: 'total wins', 3: 'goal differential', 4: 'most goals for',
            5: 'fewest goals against'}
PLAYOFF_TYPES = {0: 'league', 1: 'league reseed', 2: 'conference', 3: 'conference reseed', 4: 'divisional'}
DEFAULT_FORMAT = dict(divisions=4, conferences=2, playoff_type=4, qualifiers=16, tiebreakers=[0, 1, 2, 3])
PER_DIVISION = 3        # divisional format: top 3 of each division, the rest of the field are wild cards (NHL; VERIFIED 16/16)

# ---- transaction types (ubnj).  (name, status, evidence).
TX_TYPES = collections.OrderedDict([
    (0, ('trade', 'V', 'two rows per trade (team = receiver, team2 = giver, d1..d5 = what the team received: player id or pick code, d6 = count); 40 real pairs')),
    (1, ('signing', 'V', 'FA / UFA signing: team = signing club, team2 = -1, d1 player, d2 = years; = record +0x14C 166/166')),
    (2, ('re-sign (expired deal)', 'V', 'd2 = years; sets contract code 6')),
    (3, ('extension / AHL re-sign', 'V', 'd2 = years; contract code 8')),
    (4, ('placed on waivers', 'V', 'team = team2, d2 = -1; always just before a type-7 send-down of the same player')),
    (5, ('waiver claim', 'V', 'team = claiming club, team2 = old club, d2 = -1')),
    (6, ('call-up', 'V', 'team = NHL club, team2 = its AHL affiliate, the player is now on the NHL club')),
    (7, ('send-down', 'V', 'team = NHL club, team2 = affiliate, the player is now in the AHL')),
    (8, ('injury under 5 days', 'V', 'd2 = 1-4 days; CPU rows gated by role')),
    (9, ('series / club event (no player)', 'N', 'd1 = -1, d2 / d3 / d5 raw; playoff-series result rows; fields not decoded')),
    (10, ('club event (no player)', 'N', 'one row per save in the re-sign phase, d1 = -1; meaning open')),
    (11, ('club event (no player)', 'N', 'one row per save in the re-sign phase, d1 = -1; meaning open')),
    (12, ('CPU extension', 'N', 'same record pattern as type 3 (team = team2, d2 = 0..)')),
    (13, ('offer sheet / rights row', 'N', 'two rows; also the expansion-club rows; d2 / d3 / d4 raw')),
    (14, ('pick-only trade-shaped row (expansion)', 'N', 'team 0 / team2 32, d1..d4 = pick codes, d6 = 4: expansion club rows')),
    (16, ('injury', 'V', 'd2 = days out after the evaluation; team = organisation; logged 1-3 days after the injury date')),
    (18, ('user-club row (meaning open)', 'N', 'one user-club row per save; d2 / d3 / d4 raw')),
    (19, ('empty slot', 'V', 'date 0, team -1, d1 -1: never-used ring slot (all 500 rows at season start)')),
])


def V(v, s):
    return {'v': v, 's': s}


def day(n):
    return str(EPOCH + datetime.timedelta(days=n)) if n else None


def table(cols, status, rows):
    return collections.OrderedDict([('columns', cols), ('status', collections.OrderedDict((c, status[c]) for c in cols)),
                                    ('rows', rows)])


# --------------------------------------------------------------------------------------------------------------------------------
class Ctx:
    """Everything the sections share, loaded once: save, TDB, players, roster rows, clubs, schedule, results, team stats."""

    def __init__(self, fs):
        self.fs = fs
        self.slot = str(fs.slot)
        self.save = fs
        self.db = fs.db
        self.P = {}
        for p in fs.players:         # last record of a player id wins
            self.P[p.pid] = dict(name=p.name, pos=fs.orig_body[p.off + 0x1ac], rec=bytes(fs.orig_body[p.off:p.off + p.size]))
        self.R = tdb_rows(self.db, 'rgQY')
        self.club_of = {}
        for r in self.R:
            self.club_of.setdefault(r['playerindex'], r['team'])
        self.sbgr = tdb_rows(self.db, 'sbGR')
        self.sch = tdb_rows(self.db, 'yvnq')
        self.gs = {r['index']: r for r in tdb_rows(self.db, 'kPYO')}
        self.pj = tdb_rows(self.db, 'PjQY')
        self.n_nhl = self.db.table('xLuM').cur_records
        self.game_day = _game_day(self.db)
        b = next(c for c in fs.chunks if c['id'] == SETTINGS_CHUNK)['body']
        self.settings = {}
        for o in range(0, len(b) - 7, 8):
            i, v = struct.unpack_from('<Ii', b, o)
            self.settings[i] = v
        # club sets per league from the regular-season schedule (league 0 = NHL, 1 = AHL)
        self.league_clubs = {0: set(), 1: set()}
        for g in self.sch:
            if g['round'] == 0 and g['league'] in self.league_clubs:
                self.league_clubs[g['league']].update((g['home'], g['away']))

    def club(self, i):
        return self.sbgr[i] if i is not None and 0 <= i < len(self.sbgr) else None

    def abbr(self, i):
        c = self.club(i)
        return c['abbrname'] if c else None

    def name_of(self, pid):
        p = self.P.get(pid)
        return p['name'] if p else None


def effective_format(ctx):
    """The format the standings use.  Stored settings count only when they match the league's real structure (sbGR groups);
    otherwise they are dead leftovers and the game's DEFAULTS (NHL) apply.  Returns (format dict, in_force flag, stored dict)."""
    S = ctx.settings
    stored = collections.OrderedDict([('divisions', S.get(453)), ('conferences', S.get(454)), ('playoff_type', S.get(465)),
                                      ('qualifiers', S.get(466)), ('tiebreakers', [S.get(i) for i in (467, 468, 469, 470)]),
                                      ('wild_card_qualification', S.get(471)), ('wild_card_round', S.get(520))])
    nhl = sorted(ctx.league_clubs[0])
    ndiv = len({ctx.sbgr[i]['divisiongroup'] for i in nhl})
    nconf = len({ctx.sbgr[i]['conferencegroup'] for i in nhl})
    in_force = stored['divisions'] == ndiv and stored['conferences'] == nconf
    fmt = collections.OrderedDict(stored if in_force else DEFAULT_FORMAT)
    fmt = collections.OrderedDict((k, fmt[k]) for k in ('divisions', 'conferences', 'playoff_type', 'qualifiers', 'tiebreakers'))
    return fmt, in_force, stored, ndiv, nconf


# ---------------------------------------------------------------- standings
def team_records(ctx, league):
    """Regular-season record per club from yvnq + kPYO (same game filter as nhl27core.lottery),
    with the shootout goal removed from gf / ga (the stored score includes the shootout winner's extra goal)."""
    T = {}

    def t(x):
        return T.setdefault(x, dict(gp=0, w=0, l=0, otl=0, rw=0, otw=0, sow=0, gf=0, ga=0, gf_raw=0, ga_raw=0))
    for g in ctx.sch:
        if g['league'] != league or g['round'] != 0:
            continue
        s = ctx.gs.get(g['index'])
        if s is None:
            continue
        hs, as_ = s['scorehome'], s['scoreaway']
        if g['status'] == 0 and hs == 0 and as_ == 0:
            continue
        if hs == as_:
            continue
        h, a = g['home'], g['away']
        so, ot = s['shootout'], s['otgame']
        win, lose = (h, a) if hs > as_ else (a, h)
        wf, lf = (hs, as_) if hs > as_ else (as_, hs)
        W, L = t(win), t(lose)
        for r, f, ag in ((W, wf, lf), (L, lf, wf)):
            r['gp'] += 1
            r['gf_raw'] += f
            r['ga_raw'] += ag
        adj = 1 if so else 0
        W['gf'] += wf - adj
        W['ga'] += lf
        L['gf'] += lf
        L['ga'] += wf - adj
        W['w'] += 1
        if so:
            W['sow'] += 1
            L['otl'] += 1
        elif ot:
            W['otw'] += 1
            L['otl'] += 1
        else:
            W['rw'] += 1
            L['l'] += 1
    return T


def tb_key(rec, tbs, idx):
    """sort key (ascending = better): points, then the setting's tie-breakers in order, then goals for, then club index (our fallback)."""
    k = [-rec['pts']]
    for tb in tbs:
        if tb == 0: k.append(-rec['rw'])
        elif tb == 1: k.append(-rec['row'])
        elif tb == 2: k.append(-rec['w'])
        elif tb == 3: k.append(-rec['diff'])
        elif tb == 4: k.append(-rec['gf'])
        elif tb == 5: k.append(rec['ga'])
    k.append(-rec['gf'])
    k.append(idx)
    return tuple(k)


def game_playoff_field(ctx):
    """The game's own first-round matchups (yvnq league 0, round 4 = playoff round 1) once the regular season is over:
    list of (home, away) of the first game of each series, or None.  VERIFIED against the computed field."""
    games = [g for g in ctx.sch if g['league'] == 0 and g['round'] == 4]
    if not games:
        return None
    return sorted({tuple(sorted((g['home'], g['away']))) for g in games})


def league_standings(ctx, league):
    T = team_records(ctx, league)
    clubs = sorted(ctx.league_clubs[league])
    for c in clubs:
        T.setdefault(c, dict(gp=0, w=0, l=0, otl=0, rw=0, otw=0, sow=0, gf=0, ga=0, gf_raw=0, ga_raw=0))
    for c, r in T.items():
        r['pts'] = 2 * r['w'] + r['otl']
        r['row'] = r['rw'] + r['otw']
        r['diff'] = r['gf'] - r['ga']
    return T, clubs


def build_standings(ctx):
    fmt, in_force, stored, ndiv, nconf = effective_format(ctx)
    tbs = fmt['tiebreakers']
    out = collections.OrderedDict()
    # --- structure
    out['format'] = collections.OrderedDict([
        ('divisions', V(ndiv, 'V')), ('conferences', V(nconf, 'V')),
        ('playoff_type', V(PLAYOFF_TYPES.get(fmt['playoff_type'], '?'), 'C')), ('qualifiers', V(fmt['qualifiers'], 'C')),
        ('per_division', V(PER_DIVISION, 'V')),
        ('tiebreakers', V([TB_NAMES.get(x, '?') for x in tbs] + ['most goals for', 'club index'], 'E')),
        ('settings_in_force', V(in_force, 'V')),
        ('stored_settings', V(stored, 'V')),
        ('note', V('settings 453-472 hold a custom-league leftover (2 divisions, 1 conference, 2 qualifiers, goal differential x4) that does '
                   'not describe this 32-club league; when they differ from the sbGR structure the game DEFAULTS (NHL) are used; the '
                   'first four tie-breakers are those defaults (CODE); the order after them (goals for, club index) is ours', 'E'))])
    # --- NHL
    T, clubs = league_standings(ctx, 0)
    nhl = clubs
    div_of = {c: ctx.sbgr[c]['divisiongroup'] for c in nhl}
    conf_of = {c: ctx.sbgr[c]['conferencegroup'] for c in nhl}
    order = sorted(nhl, key=lambda c: tb_key(T[c], tbs, c))
    rank_league = {c: i + 1 for i, c in enumerate(order)}
    conferences = sorted(set(conf_of.values()))
    divisions = sorted(set(div_of.values()))
    rank_conf, rank_div = {}, {}
    for cf in conferences:
        for i, c in enumerate([c for c in order if conf_of[c] == cf]):
            rank_conf[c] = i + 1
    for dv in divisions:
        for i, c in enumerate([c for c in order if div_of[c] == dv]):
            rank_div[c] = i + 1
    # --- playoff line
    line = None
    slot_of = {}
    reason = None
    ptype, nq = fmt['playoff_type'], fmt['qualifiers']
    if ptype == 4 and nconf > 0 and ndiv % nconf == 0 and (nq - PER_DIVISION * ndiv) >= 0 and (nq - PER_DIVISION * ndiv) % nconf == 0:
        wc_per_conf = (nq - PER_DIVISION * ndiv) // nconf
        for cf in conferences:
            members = [c for c in order if conf_of[c] == cf]
            top = []
            for dv in sorted({div_of[c] for c in members}):
                for i, c in enumerate([c for c in members if div_of[c] == dv][:PER_DIVISION]):
                    slot_of[c] = 'D%d' % (i + 1)
                    top.append(c)
            rest = [c for c in members if c not in slot_of]
            for i, c in enumerate(rest[:wc_per_conf]):
                slot_of[c] = 'WC%d' % (i + 1)
        line = 'divisional: top %d of each division + %d wild cards per conference' % (PER_DIVISION, wc_per_conf)
    elif ptype in (0, 1):
        for i, c in enumerate(order[:nq]):
            slot_of[c] = 'Q%d' % (i + 1)
        line = 'league: top %d' % nq
    elif ptype in (2, 3) and nconf > 0 and nq % nconf == 0:
        for cf in conferences:
            for i, c in enumerate([c for c in order if conf_of[c] == cf][:nq // nconf]):
                slot_of[c] = 'Q%d' % (i + 1)
        line = 'conference: top %d of each conference' % (nq // nconf)
    else:
        reason = 'playoff format not representable'
    if not any(T[c]['gp'] for c in nhl):     # no regular-season game yet: no line to draw
        slot_of = {}
    out['playoff_line'] = V(line, 'V' if (line and line.startswith('divisional') and nq == 16 and ndiv == 4 and nconf == 2) else 'E') \
        if line else V(None, 'E')
    if reason:
        out['playoff_line_note'] = V(reason, 'E')
    gfield = game_playoff_field(ctx)
    out['game_playoff_field'] = V([[ctx.abbr(h), ctx.abbr(a)] for h, a in gfield] if gfield else None, 'V')
    ncol = ['club', 'abbr', 'name', 'division', 'conference', 'gp', 'w', 'l', 'otl', 'pts', 'pct', 'rw', 'row', 'otw', 'sow', 'gf', 'ga',
            'diff', 'rank_league', 'rank_conference', 'rank_division', 'playoff']
    nst = dict(club='V', abbr='V', name='V', division='V', conference='V', gp='V', w='V', l='V', otl='V', pts='V', pct='V', rw='V',
               row='V', otw='V', sow='V', gf='V', ga='V', diff='V', rank_league='E', rank_conference='E', rank_division='E', playoff='E')
    rows = []
    for c in order:
        r = T[c]
        sb = ctx.sbgr[c]
        pct = round(r['pts'] / (2 * r['gp']), 3) if r['gp'] else None
        rows.append([c, sb['abbrname'], sb['nickname'], div_of[c], conf_of[c], r['gp'], r['w'], r['l'], r['otl'], r['pts'], pct, r['rw'],
                     r['row'], r['otw'], r['sow'], r['gf'], r['ga'], r['diff'], rank_league[c], rank_conf[c], rank_div[c],
                     slot_of.get(c)])
    out['groups'] = collections.OrderedDict([
        ('divisions', V([[d, DIV_NAMES.get(d, ('Division %d' % d, 'N'))[0]] for d in divisions], 'V')),
        ('conferences', V([[d, CONF_NAMES.get(d, ('Conference %d' % d, 'N'))[0]] for d in conferences], 'V')),
        ('names_status', V('ids from the save (sbGR KMGC / uTwO); NHL names from the tdb dictionary + loc strings (V); AHL names by membership (N)', 'V'))])
    out['nhl'] = table(ncol, nst, rows)
    # cut line: points gap to the last wild card, per conference (the first club out and the last club in)
    cut = []
    for cf in conferences:
        members = [c for c in order if conf_of[c] == cf]
        ins = [c for c in members if c in slot_of]
        outs = [c for c in members if c not in slot_of]
        if ins and outs and line:
            last_in = ins[-1] if not any(slot_of[c].startswith('WC') for c in ins) else [c for c in ins if slot_of[c].startswith('WC')][-1]
            cut.append([conf_of[last_in] and CONF_NAMES.get(cf, ('Conference %d' % cf, 'N'))[0], ctx.abbr(last_in), T[last_in]['pts'],
                        ctx.abbr(outs[0]), T[outs[0]]['pts']])
    out['cut_line'] = V(cut, 'E')
    # --- AHL (jjMx = 1): same record rules, no playoff line (AHL format settings 497-505 and the qualifier count are not decoded)
    if ctx.league_clubs[1]:
        A, aclubs = league_standings(ctx, 1)
        adiv = {c: ctx.sbgr[c]['divisiongroup'] for c in aclubs}
        aconf = {c: ctx.sbgr[c]['conferencegroup'] for c in aclubs}
        aorder = sorted(aclubs, key=lambda c: tb_key(A[c], tbs, c))
        arc, ard = {}, {}
        for cf in sorted(set(aconf.values())):
            for i, c in enumerate([c for c in aorder if aconf[c] == cf]):
                arc[c] = i + 1
        for dv in sorted(set(adiv.values())):
            for i, c in enumerate([c for c in aorder if adiv[c] == dv]):
                ard[c] = i + 1
        acols = ['club', 'abbr', 'name', 'division', 'conference', 'gp', 'w', 'l', 'otl', 'pts', 'pct', 'rw', 'row', 'otw', 'sow', 'gf',
                 'ga', 'diff', 'rank_league', 'rank_conference', 'rank_division']
        arows = []
        for i, c in enumerate(aorder):
            r = A[c]
            sb = ctx.sbgr[c]
            arows.append([c, sb['abbrname'], sb['nickname'], adiv[c], aconf[c], r['gp'], r['w'], r['l'], r['otl'], r['pts'],
                          round(r['pts'] / (2 * r['gp']), 3) if r['gp'] else None, r['rw'], r['row'], r['otw'], r['sow'], r['gf'],
                          r['ga'], r['diff'], i + 1, arc[c], ard[c]])
        out['ahl'] = collections.OrderedDict([
            ('groups', collections.OrderedDict([
                ('divisions', V([[d, DIV_NAMES.get(d, ('Division %d' % d, 'N'))[0]] for d in sorted(set(adiv.values()))], 'N')),
                ('conferences', V([[d, CONF_NAMES.get(d, ('Conference %d' % d, 'N'))[0]] for d in sorted(set(aconf.values()))], 'N'))])),
            ('playoff_line', V(None, 'E')),
            ('table', table(acols, {c: nst.get(c, 'V') for c in acols}, arows))])
    else:
        out['ahl'] = V(None, 'V')
    return out


# ---------------------------------------------------------------- stats
SK_COLS = ['pid', 'name', 'pos', 'club', 'clubs', 'gp', 'g', 'a', 'p', 'pm', 'pim', 'sog', 'sh_pct', 'toi', 'toi_gp', 'fo', 'fow',
           'fo_pct', 'blk_like', 'hit_like', 'give_like', 'take_like']
SK_ST = dict(pid='V', name='V', pos='V', club='V', clubs='V', gp='V', g='V', a='V', p='V', pm='V', pim='V', sog='V', sh_pct='V', toi='V',
             toi_gp='V', fo='V', fow='V', fo_pct='V', blk_like='N', hit_like='N', give_like='N', take_like='N')
GK_COLS = ['pid', 'name', 'club', 'clubs', 'gp', 'w', 'l', 'otl', 'sol', 'so', 'ga', 'sa', 'sv_pct', 'gaa', 'toi', 'pim', 'rw', 'otw', 'sow']
GK_ST = dict(pid='V', name='V', club='V', clubs='V', gp='V', w='V', l='E', otl='V', sol='V', so='V', ga='V', sa='V', sv_pct='V', gaa='V',
             toi='V', pim='V', rw='V', otw='V', sow='V')


def _sum_clubs(recs):
    """sum the numeric fields of one player's NHL-club records; club = record with the most GP (ties: the later record)."""
    rs = [r for r in recs if r['club'] < 32]
    if not rs:
        return None
    d = dict(rs[0])
    for r in rs[1:]:
        for k, v in r.items():
            if k not in ('pid', 'club', 'year', 'type'):
                d[k] += v
    best = rs[0]
    for r in rs[1:]:
        if r.get('gp', 0) >= best.get('gp', 0):
            best = r
    d['club'] = best['club']
    d['clubs'] = [r['club'] for r in rs]
    return d


def _player_pool(sk, gk, ctx, types, year):
    """(skaters, goalies) dicts pid -> summed NHL record, for the stat types in `types` of the season `year`."""
    S, G = {}, {}
    for src, out in ((sk, S), (gk, G)):
        for pid in sorted({k[0] for k in src}):
            recs = []
            for t in types:
                recs += src.get((pid, year, t), [])
            d = _sum_clubs(recs) if recs else None
            if d and d['gp'] > 0 and pid in ctx.P:
                out[pid] = d
    return S, G


def skater_row(ctx, pid, d):
    p = ctx.P[pid]
    gp = d['gp']
    p_ = d['g'] + d['a']
    return [pid, p['name'], POS.get(p['pos'], '?'), d['club'], d['clubs'], gp, d['g'], d['a'], p_, d['pm'], d['pim'], d['sog'],
            round(100 * d['g'] / d['sog'], 1) if d['sog'] else None, d['toi'], d['toi'] // gp if gp else None, d['fo'], d['fow'],
            round(100 * d['fow'] / d['fo'], 1) if d['fo'] else None, d['x0e'], d['x14'], d['x18'], d['x26']]


def goalie_row(ctx, pid, d):
    p = ctx.P[pid]
    w = d['w1'] + d['w2'] + d['w3']
    sv = round((d['sa'] - d['ga']) / d['sa'], 3) if d['sa'] else None
    gaa = round(d['ga'] * 3600 / d['toi'], 2) if d['toi'] else None
    return [pid, p['name'], d['club'], d['clubs'], d['gp'], w, d['g2a'], d['g14'], d['g1e'], d['g2b'], d['ga'], d['sa'], sv, gaa,
            d['toi'], d['pim'], d['w3'], d['w1'], d['w2']]


def _leaders(ctx, rows, cols, keys, n=10):
    """top-n list for each key (column, direction, tie-break columns).  Deterministic: exact keys (Fractions), pid last."""
    ix = {c: i for i, c in enumerate(cols)}
    out = collections.OrderedDict()
    for name, (col, desc, ties, pool) in keys.items():
        src = pool(rows) if pool else rows
        def k(r):
            v = r[ix[col]]
            kk = [-v if desc else v]
            for tc, td in ties:
                kk.append(-r[ix[tc]] if td else r[ix[tc]])
            kk.append(r[ix['pid']])
            return tuple(kk)
        top = sorted(src, key=k)[:n]
        out[name] = [[i + 1, r[ix['pid']], r[ix['name']], ctx.abbr(r[ix['club']]), r[ix[col]]] for i, r in enumerate(top)]
    return out


def _stat_block(ctx, sk, gk, types, year, label):
    S, G = _player_pool(sk, gk, ctx, types, year)
    if not S and not G:
        return V(None, 'V')
    for d in G.values():     # goalie byte +0x2B is the shutout counter (the club sums reproduce PjQY shutouts 32/32)
        pass
    srows = [skater_row(ctx, pid, S[pid]) for pid in sorted(S)]
    grows = [goalie_row(ctx, pid, G[pid]) for pid in sorted(G)]
    gp_med = sorted(r['gp'] for r in team_records(ctx, 0).values() if r['gp'])
    gp_med = gp_med[len(gp_med) // 2] if gp_med else 0
    min_gp = -(-gp_med * 25 // 100) if label == 'regular' else 1      # 25 % of the club games (ceil); 1 in the playoffs
    gcols = GK_COLS
    sleaders = _leaders(ctx, srows, SK_COLS, collections.OrderedDict([
        ('points', ('p', True, [('g', True), ('gp', False)], None)),
        ('goals', ('g', True, [('p', True), ('gp', False)], None)),
        ('assists', ('a', True, [('p', True), ('gp', False)], None)),
        ('plus_minus', ('pm', True, [('p', True), ('gp', False)], None)),
        ('pim', ('pim', True, [('gp', False)], None))]))
    gl = collections.OrderedDict([
        ('gaa', ('gaa', False, [('gp', True)], lambda rs: [r for r in rs if r[4] >= min_gp and r[13] is not None])),
        ('sv_pct', ('sv_pct', True, [('gp', True)], lambda rs: [r for r in rs if r[4] >= min_gp and r[12] is not None])),
        ('wins', ('w', True, [('gp', False)], None)),
        ('shutouts', ('so', True, [('gp', False)], None))])
    gleaders = _leaders(ctx, grows, GK_COLS, gl)
    # GAA / SV% ranking by the exact fraction (the rounded column is only for display): redo those two lists exactly
    gi = {c: i for i, c in enumerate(GK_COLS)}
    el = [r for r in grows if r[gi['gp']] >= min_gp]
    G_ = {r[0]: G[r[0]] for r in el}
    top = sorted([r for r in el if G_[r[0]]['toi']], key=lambda r: (Fraction(G_[r[0]]['ga'] * 3600, G_[r[0]]['toi']), -r[gi['gp']], r[0]))[:10]
    gleaders['gaa'] = [[i + 1, r[0], r[gi['name']], ctx.abbr(r[gi['club']]), r[gi['gaa']]] for i, r in enumerate(top)]
    top = sorted([r for r in el if G_[r[0]]['sa']], key=lambda r: (-Fraction(G_[r[0]]['sa'] - G_[r[0]]['ga'], G_[r[0]]['sa']), -r[gi['gp']], r[0]))[:10]
    gleaders['sv_pct'] = [[i + 1, r[0], r[gi['name']], ctx.abbr(r[gi['club']]), r[gi['sv_pct']]] for i, r in enumerate(top)]
    lstat = collections.OrderedDict([('rank', 'V'), ('pid', 'V'), ('name', 'V'), ('club', 'V'), ('value', 'V')])
    blk = collections.OrderedDict([
        ('minimum_gp_goalie_leaders', V(min_gp, 'E')),
        ('skaters', table(SK_COLS, SK_ST, srows)),
        ('goalies', table(gcols, GK_ST, grows)),
        ('skater_leaders', collections.OrderedDict((k, table(list(lstat), lstat, v)) for k, v in sleaders.items())),
        ('goalie_leaders', collections.OrderedDict((k, table(list(lstat), lstat, v)) for k, v in gleaders.items()))])
    return blk


def build_stats(ctx):
    sk, gk = _parse(ctx.fs)
    out = collections.OrderedDict()
    years = sorted({k[1] for k in sk} | {k[1] for k in gk})
    out['season_year'] = V(max(years) if years else None, 'V')
    if not years:
        out['note'] = V('no season stats in this save yet (pre-season)', 'V')
        out['regular'] = V(None, 'V')
        out['playoffs'] = V(None, 'V')
        out['column_notes'] = V({}, 'V')
        return out
    year = max(years)
    out['regular'] = _stat_block(ctx, sk, gk, (0,), year, 'regular')
    out['playoffs'] = _stat_block(ctx, sk, gk, (4, 5, 6, 7), year, 'playoffs')
    out['column_notes'] = V(collections.OrderedDict([
        ('clubs', 'club ids of the NHL-club records summed into the line (traded players have two); club = the record with the most GP'),
        ('pm', 'plus/minus; Hart / Norris reproduce with it'),
        ('toi', 'time on ice in seconds (sum); toi_gp = floor(toi / gp)'),
        ('blk_like / hit_like / give_like / take_like', 'record +0x0E / +0x14 / +0x18 / +0x26: counters used by Selke / Masterton; names are guesses'),
        ('goalie w', 'wins = regulation (+0x2E) + OT (+0x16) + shootout (+0x22); rw / otw / sow are the parts (club sums = PjQY 31/32)'),
        ('goalie l', 'regulation losses, record byte +0x2A: club sums never fall below the team record and run 0-5 above it (E)'),
        ('goalie otl / sol', 'OT losses +0x14 and shootout losses +0x1E; club sums = PjQY otl / sol (V)'),
        ('goalie so', 'shutouts, record byte +0x2B; club sums = PjQY shutouts 32/32 (V)'),
        ('sv_pct / gaa', '(sa - ga) / sa to 3 decimals, ga x 3600 / toi to 2; leaders rank by the exact fraction'),
        ('playoffs', 'sum of stat types 4-7 = playoff rounds 1-4; null until a playoff game has been played'),
        ('ahl', 'AHL / junior club records (club >= 32) are not listed')]), 'V')
    return out


# ---------------------------------------------------------------- transactions
def pick_text(code):
    v = -code
    return dict(year=2026 + v // 1000, round=(v % 1000) // 100, club=v % 100)


def build_transactions(ctx):
    T = tdb_rows(ctx.db, 'ubnj')
    out = collections.OrderedDict()
    cnt = collections.Counter(t['transaction'] for t in T)
    out['rows'] = V(len(T), 'V')
    out['empty_rows'] = V(sum(1 for t in T if t['transaction'] == 19 and t['date'] == 0), 'V')
    out['types'] = table(['type', 'name', 'status', 'rows_here', 'evidence'],
                         dict(type='V', name='V', status='V', rows_here='V', evidence='V'),
                         [[k, TX_TYPES[k][0], TX_TYPES[k][1], cnt.get(k, 0), TX_TYPES[k][2]] for k in TX_TYPES] +
                         [[k, 'unknown type (raw rows)', 'N', cnt[k], 'not identified'] for k in sorted(cnt) if k not in TX_TYPES])
    cols = ['row', 'date', 'type', 'name', 'team', 'team2', 'pid', 'player', 'detail', 'raw']
    st = dict(row='V', date='V', type='V', name='V', team='V', team2='V', pid='V', player='V', detail='V', raw='V')
    rows = []
    for t in T:
        k = t['transaction']
        ds = [t['data1'], t['data2'], t['data3'], t['data4'], t['data5'], t['data6']]
        name = TX_TYPES[k][0] if k in TX_TYPES else 'unknown type'
        pid = None
        detail = None
        if k == 0:
            items = []
            for v in ds[:5]:
                if v == -1:
                    continue
                if v < -1:
                    items.append(dict(pick=pick_text(v)))
                else:
                    items.append(dict(pid=v, player=ctx.name_of(v)))
            detail = dict(received=items, count=ds[5])
        elif k in (1, 2, 3, 12):
            pid = ds[0]
            detail = dict(years=ds[1])
        elif k in (4, 5, 6, 7):
            pid = ds[0]
        elif k in (8, 16):
            pid = ds[0]
            detail = dict(days=ds[1])
        elif k == 13:
            pid = ds[0]
        elif k in (18,) or k not in TX_TYPES:
            detail = None
        if k in (1, 2, 3, 12, 13, 8, 16) and pid is None:
            pid = ds[0]
        if k == 19 and t['date'] == 0:
            pid = None
        rows.append([t['index'], day(t['date']), k, name, t['team'] if t['team'] >= 0 else None, t['team2'] if t['team2'] >= 0 else None,
                     pid, ctx.name_of(pid) if pid is not None and pid >= 0 else None, detail, ds])
    out['log'] = table(cols, st, rows)
    # trades paired (two adjacent type-0 rows, same date, teams swapped)
    trades = []
    i = 0
    while i < len(T):
        t = T[i]
        if t['transaction'] == 0:
            u = T[i + 1] if i + 1 < len(T) else None
            if u and u['transaction'] == 0 and u['date'] == t['date'] and u['team'] == t['team2'] and u['team2'] == t['team']:
                trades.append((t, u))
                i += 2
                continue
        i += 1

    def assets(t):
        a = []
        for v in (t['data1'], t['data2'], t['data3'], t['data4'], t['data5']):
            if v == -1:
                continue
            a.append(pick_text(v) if v < -1 else dict(pid=v, player=ctx.name_of(v)))
        return a
    out['trades'] = V([collections.OrderedDict([('date', day(t['date'])), ('row', t['index']),
                                                 ('a', collections.OrderedDict([('club', t['team']), ('abbr', ctx.abbr(t['team'])), ('received', assets(t))])),
                                                 ('b', collections.OrderedDict([('club', u['team']), ('abbr', ctx.abbr(u['team'])), ('received', assets(u))]))])
                       for t, u in trades], 'V')
    return out


# ---------------------------------------------------------------- injuries
INJ_COLS = ['pid', 'name', 'pos', 'club', 'org', 'type_id', 'type', 'area', 'severity', 'severity_text', 'length_days', 'days_left',
            'eval_days_left', 'injury_date', 'return_date', 'day_to_day', 'logged']
INJ_ST = dict(pid='V', name='V', pos='V', club='V', org='V', type_id='V', type='C', area='C', severity='V', severity_text='E',
              length_days='V', days_left='V', eval_days_left='V', injury_date='V', return_date='V', day_to_day='C', logged='V')


def injured_players(ctx):
    """[(pid, decoded dict)] for every player record with an injury type (+0x169)."""
    out = []
    for pid in sorted(ctx.P):
        d = _decode_injury(ctx.P[pid]['rec'], ctx.game_day)
        if d:
            out.append((pid, d))
    return out


def build_injuries(ctx):
    ubnj = tdb_rows(ctx.db, 'ubnj')
    logged = collections.defaultdict(list)
    for t in ubnj:
        if t['transaction'] in (8, 16):
            logged[t['data1']].append(t)
    inj = injured_players(ctx)
    out = collections.OrderedDict()
    out['game_date'] = V(day(ctx.game_day), 'V')
    out['count'] = V(len(inj), 'V')
    by = collections.OrderedDict()
    for pid, d in inj:
        rec = ctx.P[pid]['rec']
        club = ctx.club_of.get(pid)
        org = rec[0x1af] if rec[0x1af] != 255 else None
        d1 = struct.unpack_from('<H', rec, 0xd2)[0]
        rows_in_window = [x for x in logged.get(pid, []) if d1 <= x['date'] <= d1 + 4]
        row = [pid, ctx.P[pid]['name'], POS.get(ctx.P[pid]['pos'], '?'), club, org, d['type_id'], d['name'], d['area_text'],
               d['severity'], d['severity_text'], d['length_days'], d['days_left'], d['evaluation_days_left'],
               str(d['injury_date']) if d['injury_date'] else None, str(d['return_date']) if d['return_date'] else None,
               bool(d['playable']), [x['index'] for x in rows_in_window]]
        by.setdefault(club, []).append(row)
    keys = sorted(by, key=lambda c: (c is None, c if c is not None else 0))
    clubs = []
    for c in keys:
        rows = sorted(by[c], key=lambda r: (-r[11], r[0]))
        clubs.append(collections.OrderedDict([('club', c), ('abbr', ctx.abbr(c) if c is not None else None),
                                              ('count', len(rows)), ('players', table(INJ_COLS, INJ_ST, rows))]))
    out['by_club'] = clubs
    out['column_notes'] = V(collections.OrderedDict([
        ('club', 'roster club (rgQY) now: 0-31 NHL, 32-63 AHL, null = no roster row (free agent)'),
        ('org', 'organisation club, record +0x1AF (the NHL club for an AHL player); ubnj injury rows carry this club'),
        ('days_left / length_days / eval_days_left', 'record +0x162 / +0x166 / +0x163 (days left counts down, trainer evaluation days)'),
        ('injury_date / return_date', 'record +0xD2 / +0xD4, days since 1900-01-01'),
        ('severity', '+0x168 (1-4; the labels minor / moderate / serious / severe are the manager\'s, E)'),
        ('type', 'name of the detailed type id +0x169 (InjuryDetails 0x04FF3410, CODE); torso / legs / arms from the type tables'),
        ('day_to_day', 'days left <= the type\'s playable limit (still playable)'),
        ('logged', 'ubnj type 8 / 16 row indexes for this injury (date within 4 days of the injury date); the CPU log is gated by role, so a missing row proves nothing')]), 'V')
    return out


# ---------------------------------------------------------------- main
def build(fs, section=None):
    """League watch data of one franchise slot (FranchiseSave or a slot path); section None = everything, else one of SECTIONS."""
    if section is not None and section not in SECTIONS:
        raise ValueError('section must be one of ' + ', '.join(SECTIONS))
    if not isinstance(fs, FranchiseSave):
        fs = FranchiseSave(Path(fs))
    sections = SECTIONS if section is None else (section,)
    ctx = Ctx(fs)
    out = collections.OrderedDict()
    out['save'] = V(Path(fs.slot).name, 'V')
    out['game_date'] = V(day(ctx.game_day), 'V')
    out['clubs'] = V(ctx.n_nhl, 'V')
    if 'standings' in sections:
        out['standings'] = build_standings(ctx)
    if 'stats' in sections:
        out['stats'] = build_stats(ctx)
    if 'transactions' in sections:
        out['transactions'] = build_transactions(ctx)
    if 'injuries' in sections:
        out['injuries'] = build_injuries(ctx)
    return out
