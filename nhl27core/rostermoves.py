"""Roster editing on a custom roster's decoded TDB: move a player to another team, create a player.

All operations take a MUTABLE bytearray of the decoded database (Roster.sd.dec copied into a bytearray) and keep its size
fixed: tables have a fixed capacity and only the u16 `cur_records` in the table header changes.  Every operation ends
with the TDB checksums recomputed, so the buffer is always loadable; `finish(buf)` is there for callers that edit the
buffer further themselves.  `check(buf)` is pure (it never touches the buffer, and does not verify checksums:
use `tdb.crcs_ok`).

Field names are the game's XML names (nhl_game-meta.xml); their stored 4-letter codes are read from the
player's own game (rostermoves.json, nhl27core.gamefiles.rosters).
Team rows are the ttOk rows: 0-31 NHL, 32-35 all-star divisions,
36-67 AHL, 68+ other leagues.

Known quirk of the game's default roster: check() reports exactly one problem on it,
    'team 60: Alex Young cPbu.proteam 26 != 5'
(see KNOWN_DEFAULT_QUIRKS / `check(buf, allow_default_quirks=True)`).
"""
from __future__ import annotations

import json
import struct
from collections import Counter, defaultdict
from pathlib import Path

from . import gamedata, ratings as R
from . import tdb as T

_D = gamedata.load("rostermoves.json")
NAMES: dict[str, dict[str, list]] = _D["tables"]             # table -> {xml name: [stored code, bits]}
SID_TABLES: dict[str, str] = _D["sids"]                      # tables holding a player id -> its game_id code

NHL = range(0, 32)
AHL = range(36, 68)
POS = {0: "C", 1: "LW", 2: "RW", 3: "D", 4: "G"}
POS_CODE = {v: k for k, v in POS.items()}
GROUP = {0: "F", 1: "F", 2: "F", 3: "D", 4: "G"}
KNOWN_DEFAULT_QUIRKS = ("team 60: Alex Young cPbu.proteam 26 != 5",)


class RosterEditError(ValueError):
    """The requested move/create cannot be done (message says why)."""


def _cls(t):
    return "NHL" if t in NHL else "AHL" if t in AHL else None


# --------------------------------------------------------------------------------------------- database wrapper
class _R:
    """Read/write access to the live buffer by XML field name."""

    def __init__(self, buf: bytearray):
        self.buf = buf
        self.reload()

    def reload(self):
        self.db = T.TDB(self.buf)                       # reads the live buffer; no copy
        self.T = {t.name: t for t in self.db.tables}
        self.F = {n: {f["name"]: f for f in t.fields} for n, t in self.T.items()}
        # ttOk row position != its "index" field from row 159 on; team numbers (ulGe.team, proteam-1) are INDEXES
        self.trow = {self.g("ttOk", i, "index"): i for i in range(self.T["ttOk"].cur_records)}

    def code(self, tn, fn):
        names = NAMES.get(tn, {})
        if fn in names:
            return names[fn][0]
        if fn in self.F[tn]:                            # already a stored code
            return fn
        for grp in R.LABELS.values():                   # in-game label ("Passing") -> code
            if isinstance(grp, dict):
                for c, name in grp.items():
                    if name.lower() == fn.lower() and c in self.F[tn]:
                        return c
        raise RosterEditError(f"{tn}: unknown field {fn!r}")

    def g(self, tn, i, fn):
        return self.T[tn].get(i, self.F[tn][self.code(tn, fn)])

    def gs(self, tn, i, fn):
        return self.g(tn, i, fn).encode("latin-1").decode("utf-8", "replace")

    def setf(self, tn, i, fn, v):
        t = self.T[tn]
        f = self.F[tn][self.code(tn, fn)]
        if not 0 <= v < (1 << f["bits"]):
            raise RosterEditError(f"{tn}.{fn}: {v} does not fit {f['bits']} bits")
        T.set_bits(self.buf, t.records_start + i * t.rec_bytes, t.rec_bytes, f["bit"], f["bits"], v)

    def n(self, tn):
        return self.T[tn].cur_records

    def rec(self, tn, i):
        t = self.T[tn]
        s = t.records_start + i * t.rec_bytes
        return bytes(self.buf[s:s + t.rec_bytes])

    def rows(self, tn):
        return [self.rec(tn, i) for i in range(self.n(tn))]

    def put_rows(self, tn, recs):
        """Replace the live rows of a table (capacity-checked; the unused tail is kept)."""
        t = self.T[tn]
        if len(recs) > t.max_records:
            raise RosterEditError(f"{tn}: {len(recs)} rows exceed the capacity {t.max_records}")
        s = t.records_start
        self.buf[s:s + len(recs) * t.rec_bytes] = b"".join(recs)
        struct.pack_into("<H", self.buf, t.start + 18, len(recs))
        self.reload()


def finish(buf: bytearray) -> None:
    """Recompute every TDB checksum in place."""
    T.fix_crcs(buf)


def _unpack(t, rec: bytes):
    v = int.from_bytes(rec, "little")
    return {f["name"]: (v >> f["bit"]) & ((1 << f["bits"]) - 1) for f in t.fields}


def _pack(t, d):
    v = 0
    for f in t.fields:
        v |= (d.get(f["name"], 0) & ((1 << f["bits"]) - 1)) << f["bit"]
    return v.to_bytes(t.rec_bytes, "little")


# --------------------------------------------------------------------------------------------- team/roster model
class _Model:
    def __init__(self, r: _R):
        self.r = r
        t = r.T["ulGe"]
        self.u = [_unpack(t, r.rec("ulGe", i)) for i in range(r.n("ulGe"))]
        self.C = {n: r.code("ulGe", n) for n in ("team", "key", "playerindex", "jersey", "captain", "playerstyle",
                                                  "rosterstatus")}
        self.flags = [f["name"] for f in t.fields if f["bits"] == 1 and f["name"] != self.C["rosterstatus"]]
        self.entry = {r.g("caBZ", i, "index"): r.g("caBZ", i, "playerid") for i in range(r.n("caBZ"))}
        self.bio = {r.g("cPbu", i, "game_id"): i for i in range(r.n("cPbu"))}
        self.goalie = {r.g("yuHm", i, "game_id"): i for i in range(r.n("yuHm"))}
        self.skater = {r.g("yvSd", i, "game_id"): i for i in range(r.n("yvSd"))}
        self.xname = {v[0]: k for k, v in NAMES["ulGe"].items()}      # stored code -> xml name

    def pid(self, row):
        return self.entry[row[self.C["playerindex"]]]

    def name(self, pid):
        i = self.bio[pid]
        return f'{self.r.gs("cPbu", i, "firstname")} {self.r.gs("cPbu", i, "lastname")}'

    def find(self, name):
        return [p for p in self.bio if self.name(p) == name]

    def pos(self, pid):
        return self.r.g("cPbu", self.bio[pid], "position")

    def ovr(self, pid):
        if pid in self.skater:
            return self.r.g("yvSd", self.skater[pid], "skill_overall")
        return self.r.g("yuHm", self.goalie[pid], "skill_overall")

    def team_name(self, t):
        return self.r.gs("ttOk", self.r.trow[t], "cityname")

    def team_by_abbr(self, ab):
        r = self.r
        for i in range(r.n("ttOk")):
            if r.g("ttOk", i, "index") < 68 and (r.gs("ttOk", i, "artabbr") == ab or r.gs("ttOk", i, "cityname") == ab):
                return r.g("ttOk", i, "index")
        raise RosterEditError(f"team {ab!r} not found")

    def ahl_of(self, nhl):
        return self.r.g("ttOk", self.r.trow[nhl], "ahlaffiliate") - 1

    def parent_of(self, ahl):
        for n in NHL:
            if self.ahl_of(n) == ahl:
                return n
        return None

    def retired(self, team):
        r = self.r
        return {r.g("LScw", i, "jerseynumber") for i in range(r.n("LScw")) if r.g("LScw", i, "team") == team}

    def commit(self):
        """Renumber keys (team*40 + slot, entries ascending inside a team), sort, write ulGe back."""
        K, Tm, P = self.C["key"], self.C["team"], self.C["playerindex"]
        by = defaultdict(list)
        for d in self.u:
            by[d[Tm]].append(d)
        out = []
        for t in sorted(by):
            rows = sorted(by[t], key=lambda d: d[P])
            if len(rows) > 40:
                raise RosterEditError(f"team {t}: {len(rows)} rows (max 40 slots)")
            for s, d in enumerate(rows):
                d[K] = t * 40 + s
            out += rows
        self.u = out
        tt = self.r.T["ulGe"]
        self.r.put_rows("ulGe", [_pack(tt, d) for d in out])


def _model(buf: bytearray) -> _Model:
    return _Model(_R(buf))


# --------------------------------------------------------------------------------------------- check
def check(buf, allow_default_quirks: bool = False) -> list[str]:
    """The consistency check: [] = OK.  Pure (does not modify buf, does not verify checksums).
    allow_default_quirks=True drops KNOWN_DEFAULT_QUIRKS (the default roster's one inherent finding)."""
    m = _model(buf if isinstance(buf, bytearray) else bytearray(buf))
    r, C = m.r, m.C
    bad = []
    for tn in ("cPbu", "yvSd", "ajmx", "yuHm", "lVMf"):
        ids = [r.g(tn, i, "game_id") for i in range(r.n(tn))]
        if ids != sorted(set(ids)):
            bad.append(f"{tn}: ids not unique/sorted")
    sk = {r.g("yvSd", i, "game_id") for i in range(r.n("yvSd"))}
    if sk != {r.g("ajmx", i, "game_id") for i in range(r.n("ajmx"))}:
        bad.append("yvSd/ajmx id sets differ")
    gl = {r.g("yuHm", i, "game_id") for i in range(r.n("yuHm"))}
    if gl != {r.g("lVMf", i, "game_id") for i in range(r.n("lVMf"))}:
        bad.append("yuHm/lVMf id sets differ")
    if sk | gl != set(m.bio) or sk & gl:
        bad.append("bio ids != skaters + goalies")
    ek = [r.g("caBZ", i, "index") for i in range(r.n("caBZ"))]
    if ek != sorted(set(ek)):
        bad.append("caBZ index not unique/sorted")
    for k, p in m.entry.items():
        if p not in m.bio:
            bad.append(f"caBZ entry {k} -> unknown player {p}")
    keys = [d[C["key"]] for d in m.u]
    if keys != sorted(set(keys)):
        bad.append("ulGe keys not unique/sorted")
    seen = set()
    by = defaultdict(list)
    for d in m.u:
        if d[C["playerindex"]] in seen:
            bad.append(f"ulGe: entry {d[C['playerindex']]} used twice")
        seen.add(d[C["playerindex"]])
        if d[C["playerindex"]] not in m.entry:
            bad.append(f"ulGe: entry {d[C['playerindex']]} not in caBZ")
        by[d[C["team"]]].append(d)
    for t, rows in by.items():
        if [d[C["key"]] for d in rows] != [t * 40 + s for s in range(len(rows))]:
            bad.append(f"team {t}: keys not team*40+slot contiguous")
        if [d[C["playerindex"]] for d in rows] != sorted(d[C["playerindex"]] for d in rows):
            bad.append(f"team {t}: entries not ascending")
    for t in list(NHL) + list(AHL):
        rows = by.get(t, [])
        cnt = Counter()
        for d in rows:
            for f in m.flags:
                cnt[f] += d[f]
        miss = [m.xname[f] for f in m.flags if cnt[f] != 1]
        if miss:
            bad.append(f"team {t} {m.team_name(t)}: slot flags not exactly once: "
                       f"{miss[:6]}{'...' if len(miss) > 6 else ''}")
        rs = sum(d[C["rosterstatus"]] for d in rows)
        if rs != 20:
            bad.append(f"team {t}: rosterstatus count {rs} != 20")
        j = Counter(d[C["jersey"]] for d in rows)
        dup = [n for n, c in j.items() if c > 1]
        if dup:
            bad.append(f"team {t} {m.team_name(t)}: duplicate jersey {dup}")
        g = sum(1 for d in rows if m.pos(m.pid(d)) == 4)
        if g < 2:
            bad.append(f"team {t}: only {g} goalies")
        cap = sorted(d[C["captain"]] for d in rows if d[C["captain"]])
        if cap not in ([1, 2, 2], [2, 2, 2]):
            bad.append(f"team {t}: captain set {cap}")
        for d in rows:
            p = m.pid(d)
            i = m.bio[p]
            if r.g("cPbu", i, "jersey") != d[C["jersey"]]:
                bad.append(f"team {t}: {m.name(p)} cPbu.jersey != ulGe.jersey")
            want = (t + 1) if t in NHL else (m.parent_of(t) + 1 if m.parent_of(t) is not None else None)
            if want is not None and t in AHL and r.g("cPbu", i, "proteam") == 0:
                pass                                   # AHL-contract player (242 in the default roster)
            elif want is not None and r.g("cPbu", i, "proteam") != want:
                bad.append(f"team {t}: {m.name(p)} cPbu.proteam {r.g('cPbu', i, 'proteam')} != {want}")
    if allow_default_quirks:
        bad = [b for b in bad if b not in KNOWN_DEFAULT_QUIRKS]
    return bad


# --------------------------------------------------------------------------------------------- UI helpers
def teams(buf, leagues=("NHL", "AHL")) -> list[dict]:
    """[{'row', 'name' (nickname, e.g. 'Anaheim Ducks'), 'city', 'abbr', 'league' ('NHL'/'ASG'/'AHL'/'other'),
    'affiliate' (NHL: its AHL team row, AHL: None), 'parent' (AHL: its NHL team row, else None)}] in row order."""
    r = _R(buf if isinstance(buf, bytearray) else bytearray(buf))
    aff = {}
    for n in NHL:
        a = r.g("ttOk", r.trow[n], "ahlaffiliate") - 1
        if a in AHL:
            aff[n] = a
    parent = {a: n for n, a in aff.items()}
    out = []
    for i in range(r.n("ttOk")):
        row = r.g("ttOk", i, "index")
        lg = "NHL" if row in NHL else "ASG" if 32 <= row <= 35 else "AHL" if row in AHL else "other"
        if lg not in leagues:
            continue
        out.append({"row": row, "name": r.gs("ttOk", i, "nickname"), "city": r.gs("ttOk", i, "cityname"),
                    "abbr": r.gs("ttOk", i, "artabbr"), "league": lg, "affiliate": aff.get(row),
                    "parent": parent.get(row)})
    return out


def find_players(buf, name: str) -> list[int]:
    """Player ids whose 'First Last' equals `name`."""
    return _model(bytearray(buf) if not isinstance(buf, bytearray) else buf).find(name)


def player_name(buf, pid: int) -> str:
    return _model(buf if isinstance(buf, bytearray) else bytearray(buf)).name(pid)


def player_team(buf, pid: int) -> int | None:
    """The NHL/AHL team row a player is on (None when on neither, e.g. a free agent)."""
    m = _model(buf if isinstance(buf, bytearray) else bytearray(buf))
    rows = [d[m.C["team"]] for d in m.u
            if m.entry.get(d[m.C["playerindex"]]) == pid and _cls(d[m.C["team"]]) is not None]
    return rows[0] if len(rows) == 1 else None


def free_jerseys(buf, team: int, pid: int | None = None) -> list[int]:
    """Jersey numbers 1-98 neither worn on `team` (apart from player `pid`) nor retired there."""
    m = _model(buf if isinstance(buf, bytearray) else bytearray(buf))
    C = m.C
    used = {d[C["jersey"]] for d in m.u if d[C["team"]] == team and m.entry[d[C["playerindex"]]] != pid}
    ret = m.retired(team)
    return [n for n in range(1, 99) if n not in used and n not in ret]


# --------------------------------------------------------------------------------------------- move
def _find_row(m, pid):
    C = m.C
    pick = [d for d in m.u if m.entry[d[C["playerindex"]]] == pid and _cls(d[C["team"]]) is not None]
    if len(pick) != 1:
        raise RosterEditError(f"{m.name(pid)}: {len(pick)} NHL/AHL roster rows (need exactly 1)")
    return pick[0]


def _free_jersey(m, team, want, skip_pid=None):
    C = m.C
    used = {d[C["jersey"]] for d in m.u if d[C["team"]] == team and m.entry[d[C["playerindex"]]] != skip_pid}
    ret = m.retired(team)
    if want not in used and want not in ret:
        return want
    for k in range(1, 99):
        for n in (want + k, want - k):
            if 1 <= n <= 98 and n not in used and n not in ret:
                return n
    raise RosterEditError("no free jersey")


def _slotinfo(m, d):
    C = m.C
    return {"flags": {f: d[f] for f in m.flags if d[f]}, "captain": d[C["captain"]], "rs": d[C["rosterstatus"]]}


def _apply_slots(m, d, info):
    C = m.C
    for f in m.flags:
        d[f] = 0
    for f in info["flags"]:
        d[f] = 1
    d[C["captain"]] = info["captain"]
    d[C["rosterstatus"]] = info["rs"]


def _holds_flags(m, d):
    return any(d[f] for f in m.flags)


def _merge_slots(m, d, info):
    """A scratch on the SAME team inherits the leaver's slots: the UNION of his own flags and the leaver's (overwriting
    left e.g. a 3-on-3 flag held by nobody); captain / rosterstatus only when
    the leaver had them set. When he already wears a letter (he inherited one from an earlier leaver), he keeps the
    stronger one (C over A) and the other goes to the best teammate without a letter (dressed first, then overall), so
    the club keeps C + 2 A / 3 A (so that two leavers cannot leave [A, A])."""
    C = m.C
    for f in info["flags"]:
        d[f] = 1
    if info["captain"]:
        have = d[C["captain"]]
        if not have:
            d[C["captain"]] = info["captain"]
        else:
            d[C["captain"]] = min(have, info["captain"])
            other = max(have, info["captain"])
            team = d[C["team"]]
            cand = [q for q in m.u if q[C["team"]] == team and q is not d and not q[C["captain"]]]
            if cand:
                best = max(cand, key=lambda q: (q[C["rosterstatus"]], m.ovr(m.pid(q)), -m.pid(q)))
                best[C["captain"]] = other
    if info["rs"]:
        d[C["rosterstatus"]] = info["rs"]


def _best(m, cand, leaving_pid):
    lp = m.pos(leaving_pid)
    cand.sort(key=lambda d: (m.pos(m.entry[d[m.C["playerindex"]]]) != lp, -m.ovr(m.entry[d[m.C["playerindex"]]])))
    return cand[0]


def _best_replacement(m, team, leaving_pid):
    C = m.C
    want = GROUP[m.pos(leaving_pid)]
    cand = [d for d in m.u if d[C["team"]] == team and not d[C["rosterstatus"]]
            and GROUP[m.pos(m.entry[d[C["playerindex"]]])] == want]
    if not cand:
        return None
    lp = m.pos(leaving_pid)                                     # scratches holding no flags first
    cand.sort(key=lambda d: (_holds_flags(m, d), m.pos(m.entry[d[C["playerindex"]]]) != lp,
                             -m.ovr(m.entry[d[C["playerindex"]]])))
    return cand[0]


def _callup(m, nhl, leaving_pid, log):
    """No scratch of the right position group on the NHL team: bring up the best AHL scratch of the affiliate."""
    C = m.C
    ahl = m.ahl_of(nhl)
    want = GROUP[m.pos(leaving_pid)]
    cand = [d for d in m.u if d[C["team"]] == ahl and not d[C["rosterstatus"]] and not _holds_flags(m, d)
            and GROUP[m.pos(m.entry[d[C["playerindex"]]])] == want]
    if not cand:
        return None
    d = _best(m, cand, leaving_pid)
    p = m.entry[d[C["playerindex"]]]
    d[C["team"]] = nhl
    j = _free_jersey(m, nhl, d[C["jersey"]], p)
    d[C["jersey"]] = j
    m.r.setf("cPbu", m.bio[p], "jersey", j)
    if m.r.g("cPbu", m.bio[p], "proteam") != 0:
        m.r.setf("cPbu", m.bio[p], "proteam", nhl + 1)
    log(f"  no scratch {want} on team {nhl}: {m.name(p)} called up from the affiliate (team {ahl}), jersey {j}")
    return d


def move(buf: bytearray, pid: int, dst_team: int, swap_with: int | None = None,
         takes_slots_of: int | None = None) -> list[str]:
    """Move player `pid` to NHL/AHL team row `dst_team`; edits `buf` in place, checksums fixed; returns log lines.
    Raises RosterEditError (buf untouched) when the move is impossible.
    - the line/PP/PK slots, captaincy and active status of the leaving player go to the best scratch of the same
      position group on his old team (same exact position first, then highest overall), or, when the old NHL team has
      none, to the best AHL scratch of its affiliate (called up); with `swap_with` (player on the destination team,
      same league class) he goes the other way and inherits the leaver's slots instead;
    - `takes_slots_of`: the newcomer takes that destination player's slots (he becomes a scratch);
    - jersey kept when free and not retired on the new team, else the nearest free one; cPbu.jersey follows; cPbu.proteam
      (NHL team row + 1) follows an NHL move (an AHL move sets the parent's, unless the player has no NHL rights)."""
    log: list[str] = []
    work = bytearray(buf)                                       # all-or-nothing
    m = _model(work)
    r, C = m.r, m.C
    if pid not in m.bio:
        raise RosterEditError(f"unknown player id {pid}")
    if _cls(dst_team) is None:
        raise RosterEditError(f"team {dst_team} is not an NHL/AHL team")
    row = _find_row(m, pid)
    src = row[C["team"]]
    if src == dst_team:
        raise RosterEditError("already on that team")
    dst = dst_team
    info = _slotinfo(m, row)
    m.u.remove(row)
    log.append(f"{m.name(pid)} (id {pid}): team {src} -> team {dst} {m.team_name(dst)}")
    if swap_with is not None:
        q = _find_row(m, swap_with)
        if q[C["team"]] != dst:
            raise RosterEditError(f"{m.name(swap_with)} is not on {m.team_name(dst)}")
        if _cls(src) != _cls(dst):
            raise RosterEditError("a swap needs two NHL clubs or two AHL clubs")
        qinfo = _slotinfo(m, q)
        if GROUP[m.pos(pid)] != GROUP[m.pos(swap_with)] and (info["rs"] or qinfo["rs"]):
            raise RosterEditError("swap partners are different position groups; slots can't be exchanged")
        q[C["team"]] = src
        _apply_slots(m, q, info)
        qj = _free_jersey(m, src, q[C["jersey"]], swap_with)
        q[C["jersey"]] = qj
        r.setf("cPbu", m.bio[swap_with], "jersey", qj)
        if src in NHL:
            r.setf("cPbu", m.bio[swap_with], "proteam", src + 1)
        elif r.g("cPbu", m.bio[swap_with], "proteam") != 0 and m.parent_of(src) is not None:
            r.setf("cPbu", m.bio[swap_with], "proteam", m.parent_of(src) + 1)
        newinfo = qinfo
        log.append(f"  {m.name(swap_with)} -> team {src}, takes {m.name(pid)}'s slots "
                   f"({len(info['flags'])} flags), jersey {qj}")
    else:
        newinfo = {"flags": {}, "captain": 0, "rs": 0}
        if takes_slots_of is not None:
            q = _find_row(m, takes_slots_of)
            if q[C["team"]] != dst:
                raise RosterEditError(f"{m.name(takes_slots_of)} is not on the destination team")
            newinfo = _slotinfo(m, q)
            _apply_slots(m, q, {"flags": {}, "captain": 0, "rs": 0})
            log.append(f"  {m.name(takes_slots_of)} becomes a scratch on team {dst}; "
                       f"{m.name(pid)} takes their slots")
        if info["rs"] or info["flags"] or info["captain"]:
            rep = _best_replacement(m, src, pid)
            if rep is None and _cls(src) == "NHL":
                rep = _callup(m, src, pid, log.append)
            if rep is None:
                raise RosterEditError(_no_spare(m, src, pid))
            _merge_slots(m, rep, info)
            log.append(f"  {m.name(m.entry[rep[C['playerindex']]])} inherits {m.name(pid)}'s "
                       f"{len(info['flags'])} slot flags on team {src}")
    row[C["team"]] = dst
    _apply_slots(m, row, newinfo)
    j = _free_jersey(m, dst, row[C["jersey"]], pid)
    if j != row[C["jersey"]]:
        log.append(f"  jersey {row[C['jersey']]} taken/retired on team {dst}: now {j}")
    row[C["jersey"]] = j
    m.u.append(row)
    i = m.bio[pid]
    r.setf("cPbu", i, "jersey", j)
    if dst in NHL:
        r.setf("cPbu", i, "proteam", dst + 1)
    elif r.g("cPbu", i, "proteam") != 0 and m.parent_of(dst) is not None:
        r.setf("cPbu", i, "proteam", m.parent_of(dst) + 1)
    m.commit()
    finish(work)
    buf[:] = work
    return log


# --------------------------------------------------------------------------------------------- create
def _used_ids(r):
    s = set()
    for tn, c in SID_TABLES.items():
        t = r.T[tn]
        f = r.F[tn][c]
        s |= {t.get(i, f) for i in range(t.cur_records)}
    s |= {r.g("caBZ", i, "playerid") for i in range(r.n("caBZ"))}
    s |= {r.g("sayM", i, "playerid") for i in range(r.n("sayM"))}
    return s


# Numbering (the game looks players up by these numbers; wrong ones crash it): ordinary
# player ids run up to 32326 and roster entries (caBZ.index = ulGe / QEoV playerindex) up to 12268; from 56500 on both
# are the game's special / custom ranges (56500-56817 special entries, 57000-59999 custom players, 60000-61999 special,
# 65535 = "none"). New players and entries continue the ORDINARY runs, never 56500 or higher.
SPECIAL_FROM = 56500


def _free_id(r, want=None):
    u = _used_ids(r)
    if want is not None:
        if want in u or not 0 < want < SPECIAL_FROM:
            raise RosterEditError(f"id {want} is used or in the game's special range")
        return want
    start = max([p for p in u if p < SPECIAL_FROM] + [0]) + 1      # continue after the highest ordinary id
    for p in list(range(start, SPECIAL_FROM)) + list(range(SPECIAL_FROM - 1, 0, -1)):
        if p not in u:
            return p
    raise RosterEditError("no free player id below 56500")


def _add_entry(r, pid) -> int:
    """A new ordinary roster entry (caBZ, table 0) for player `pid`: the next index after the highest ordinary one
    (never 56500 or higher), the row inserted in index order (before the special rows). Returns the index."""
    used = {r.g("caBZ", i, "index") for i in range(r.n("caBZ"))}
    start = max([x for x in used if x < SPECIAL_FROM] + [0]) + 1
    nidx = next((x for x in list(range(start, SPECIAL_FROM)) + list(range(SPECIAL_FROM - 1, -1, -1))
                 if x not in used), None)
    if nidx is None:
        raise RosterEditError("no free roster entry index below 56500")
    tpl = next(i for i in range(r.n("caBZ")) if r.g("caBZ", i, "table") == 0)
    rec = _edit_rec(r, "caBZ", r.rec("caBZ", tpl), {"index": nidx, "playerid": pid, "table": 0})
    rows = r.rows("caBZ")
    rows.insert(next((i for i in range(len(rows)) if r.g("caBZ", i, "index") > nidx), len(rows)), rec)
    r.put_rows("caBZ", rows)
    return nidx


def _add_free_agent(r, nidx) -> None:
    """A QEoV (free-agent list) row for roster entry `nidx`, the list kept ascending and unique."""
    rows = [(r.g("QEoV", k, "playerindex"), r.rec("QEoV", k)) for k in range(r.n("QEoV"))]
    if any(x == nidx for x, _ in rows):
        raise RosterEditError(f"roster entry {nidx} is already on the free-agent list")
    rows.append((nidx, _edit_rec(r, "QEoV", r.rec("QEoV", r.n("QEoV") - 1), {"playerindex": nidx})))
    r.put_rows("QEoV", [rec for _, rec in sorted(rows, key=lambda x: x[0])])


def _insert_sorted(r, tn, pid, rec_bytes):
    recs = r.rows(tn)
    ids = [r.g(tn, i, "game_id") for i in range(len(recs))]
    k = next((i for i, v in enumerate(ids) if v > pid), len(ids))
    recs.insert(k, rec_bytes)
    r.put_rows(tn, recs)
    return k


def _edit_rec(r, tn, rec_bytes, sets):
    t = r.T[tn]
    rec = bytearray(rec_bytes)
    for fn, v in sets.items():
        f = r.F[tn][r.code(tn, fn)]
        if f["type"] == 0:
            raw = v.encode("utf-8")
            n = f["bits"] // 8
            if len(raw) >= n:
                raise RosterEditError(f"{fn}: {len(raw)} bytes, at most {n - 1}")
            rec[f["bit"] // 8:f["bit"] // 8 + n] = raw.ljust(n, b"\0")
        else:
            if not 0 <= v < (1 << f["bits"]):
                raise RosterEditError(f"{fn}: {v} does not fit {f['bits']} bits")
            T.set_bits(rec, 0, t.rec_bytes, f["bit"], f["bits"], v)
    return bytes(rec)


def create(buf: bytearray, first: str, last: str, template_pid: int, team=None, pos: str | None = None,
           jersey: int | None = None, sets: dict | None = None, bio_extra: dict | None = None,
           want_id: int | None = None) -> tuple[int, list[str]]:
    """Create a player by copying template player `template_pid` (bio, equipment, ratings rows, new unique id continuing
    the ordinary run from 32327, rows inserted in id order; roster entry from 12269, see _add_entry); edits `buf` in place, checksums fixed;
    returns (new_pid, log lines).  Raises RosterEditError (buf untouched) when impossible.
    team: None = free agent (caBZ entry + QEoV row); a team row (NHL/AHL) or abbreviation/city = a scratch on that
          team (caBZ entry + ulGe row, jersey kept if free); "none" = bio + ratings only (not in any list).
    pos: 'C'/'LW'/'RW'/'D'/'G' (bio position only); jersey: wanted number; sets: {rating field (XML name, stored code
    or in-game label): value}; bio_extra: {cPbu field: value} (e.g. birthplace, nickname).
    Overall, the six categories (skater) or three (goalie) are recomputed and c_overall is set equal to the overall."""
    log: list[str] = []
    work = bytearray(buf)
    r = _R(work)
    m = _Model(r)
    if template_pid not in m.bio:
        raise RosterEditError(f"unknown template player id {template_pid}")
    tp = template_pid
    goalie = tp in m.goalie
    pid = _free_id(r, want_id)
    bi = m.bio[tp]
    bio_sets = {"game_id": pid, "firstname": first, "lastname": last, "hasportrait": 0}
    from .rosterbatch import called
    bio_sets.update({f: v for f, v in called(last).items() if f in NAMES["cPbu"]})
    bio_sets.update(bio_extra or {})
    if pos is not None:
        bio_sets["position"] = POS_CODE[pos]
    if jersey is not None:
        bio_sets["jersey"] = jersey
    bio_sets["proteam"] = 0
    bio_rec = _edit_rec(r, "cPbu", r.rec("cPbu", bi), bio_sets)
    tabs = ("lVMf", "yuHm") if goalie else ("ajmx", "yvSd")
    ti = (m.goalie if goalie else m.skater)[tp]
    eq_rec = _edit_rec(r, tabs[0], r.rec(tabs[0], ti), {"game_id": pid})
    rt_rec = _edit_rec(r, tabs[1], r.rec(tabs[1], ti), {"game_id": pid, **(sets or {})})
    kind = "goalie" if goalie else "skater"
    rt_t = r.T[tabs[1]].f
    rec = bytearray(rt_rec)
    val = {c: (int.from_bytes(rec, "little") >> f["bit"]) & ((1 << f["bits"]) - 1) for c, f in rt_t.items()}
    res = R.compute(kind, val["sFgQ"], {k: val[k] for k in R.inputs(kind)})
    for k in ["FLFh"] + R.composites(kind):
        f = rt_t[k]
        T.set_bits(rec, 0, len(rec), f["bit"], f["bits"], res[k])
    f = rt_t[r.code(tabs[1], "c_overall")]
    T.set_bits(rec, 0, len(rec), f["bit"], f["bits"], res["FLFh"])
    rt_rec = bytes(rec)
    _insert_sorted(r, "cPbu", pid, bio_rec)
    _insert_sorted(r, tabs[0], pid, eq_rec)
    _insert_sorted(r, tabs[1], pid, rt_rec)
    log.append(f"created id {pid} {first} {last} ({kind}) from template {m.name(tp)}; overall {res['FLFh']}")
    finish(work)
    r.reload()
    if team == "none":
        buf[:] = work
        return pid, log
    nidx = _add_entry(r, pid)
    if team is None or team == "FA":
        _add_free_agent(r, nidx)
        log.append(f"  entry {nidx} added to the free-agent list")
        finish(work)
        buf[:] = work
        return pid, log
    m = _Model(r)
    C = m.C
    dst = team if isinstance(team, int) else m.team_by_abbr(team)
    if _cls(dst) is None:
        raise RosterEditError("only NHL/AHL teams are supported")
    j = _free_jersey(m, dst, jersey if jersey is not None else r.g("cPbu", m.bio[pid], "jersey"), pid)
    r.setf("cPbu", m.bio[pid], "jersey", j)
    if dst in NHL:
        r.setf("cPbu", m.bio[pid], "proteam", dst + 1)
    elif m.parent_of(dst) is not None:
        r.setf("cPbu", m.bio[pid], "proteam", m.parent_of(dst) + 1)
    rt = r.T[tabs[1]]
    prow = next(i for i in range(rt.cur_records) if r.g(tabs[1], i, "game_id") == pid)
    row = {f["name"]: 0 for f in r.T["ulGe"].fields}
    row.update({C["team"]: dst, C["playerindex"]: nidx, C["jersey"]: j,
                C["playerstyle"]: r.g(tabs[1], prow, "playerstyle")})
    m.u.append(row)
    m.commit()
    log.append(f"  placed on team {dst} {m.team_name(dst)} as a scratch, jersey {j}, entry {nidx}")
    finish(work)
    buf[:] = work
    return pid, log


# ===================================================================================== any-league moves
# Team data: roster_world.json of the game data (ttOk index -> name / category / line sheet).
_WORLD = gamedata.load("roster_world.json")["teams"]
MOVABLE_CATEGORIES = ("pro", "europe", "junior", "alumni")
ALLSTAR = range(32, 36)
NOT_CLUB = ("national", "custom", "special")        # memberships a plain move never picks as "the club row"


def _world(t) -> dict:
    return _WORLD.get(str(t), {})


def _category(t) -> str:
    return _world(t).get("category") or "special"


def _tname(m, t) -> str:
    w = _world(t)
    if w.get("name"):
        return w["name"]
    return m.team_name(t) if t in m.r.trow else f"team {t}"


def _movable(t) -> bool:
    w = _world(t)
    return bool(w) and t not in ALLSTAR and w.get("category") in MOVABLE_CATEGORIES and w.get("sheet") == "full"


def _no_spare(m, team, pid) -> str:
    who = {"F": "forward", "D": "defender", "G": "goalie"}[GROUP[m.pos(pid)]]
    return f"{_tname(m, team)} has no spare {who} for {m.name(pid)}'s place: choose a player to swap with"


def club(rows: list[dict]) -> int | None:
    """The club of a player's `memberships` a move starts from: the only one, or the primary one of several (alumni, the
    second league entry of some European clubs). None for free agents and players on a national team only."""
    own = [x for x in rows if x["category"] not in NOT_CLUB and x["team"] not in ALLSTAR]
    return own[0]["team"] if len(own) == 1 else next((x["team"] for x in own if x["primary"]), None)


def memberships(buf, pid: int) -> list[dict]:
    """Every team row of the player: [{'team' (ttOk index), 'name', 'league', 'category', 'primary' (cPbu.team - 1 ==
    team), 'jersey', 'dressed' (rosterstatus)}] in ulGe order."""
    m = _model(buf if isinstance(buf, bytearray) else bytearray(buf))
    if pid not in m.bio:
        raise RosterEditError(f"unknown player id {pid}")
    C, r = m.C, m.r
    prim = r.g("cPbu", m.bio[pid], "team") - 1
    out = []
    for d in m.u:
        if m.pid(d) != pid:
            continue
        t = d[C["team"]]
        out.append({"team": t, "name": _tname(m, t), "league": _world(t).get("leagueName", ""),
                    "category": _category(t), "primary": prim == t, "jersey": d[C["jersey"]],
                    "dressed": d[C["rosterstatus"]]})
    return out


def movable_teams(buf) -> list[dict]:
    """Destination teams a move_any/create_any may use: categories pro / europe / junior / alumni with a full line
    sheet, without the 4 NHL all-star teams.  Fields as teams() (row, name = nickname, city, abbr, league, affiliate,
    parent) plus 'category', 'leagueName' and 'fullName' (the roster_world name, unique per team)."""
    out = []
    for t in teams(buf, ("NHL", "AHL", "ASG", "other")):
        if _movable(t["row"]):
            w = _world(t["row"])
            out.append({**t, "category": w["category"], "leagueName": w.get("leagueName", ""),
                        "fullName": w["name"]})
    return out


def national_teams(buf) -> list[dict]:
    """The national teams the game offers (Belarus and Russia are switched off in it). Fields as `movable_teams`; no moves go there."""
    r = _R(buf if isinstance(buf, bytearray) else bytearray(buf))
    on = {r.g("ttOk", i, "index") for i in range(r.n("ttOk")) if r.g("ttOk", i, "active")}
    return [{**t, "category": "national", "leagueName": w.get("leagueName", ""), "fullName": w["name"]}
            for t in teams(r.buf, ("other",)) if t["row"] in on and (w := _world(t["row"])).get("category") == "national"]


def _find_row_any(m, pid, src=None):
    C = m.C
    rows = [d for d in m.u if m.pid(d) == pid]
    if src is not None:
        pick = [d for d in rows if d[C["team"]] == src]
    else:
        pick = [d for d in rows if _category(d[C["team"]]) not in NOT_CLUB and d[C["team"]] not in ALLSTAR]
    if len(pick) != 1:
        raise RosterEditError(f"{m.name(pid)} is not on {_tname(m, src)}" if src is not None else
                              f"{m.name(pid)} is on {len(pick)} clubs: one is needed")
    return pick[0]


def _best_scratch(m, team, leaving_pid):
    C = m.C
    want, lp = GROUP[m.pos(leaving_pid)], m.pos(leaving_pid)
    cand = [d for d in m.u if d[C["team"]] == team and not d[C["rosterstatus"]] and GROUP[m.pos(m.pid(d))] == want]
    cand.sort(key=lambda d: (_holds_flags(m, d), m.pos(m.pid(d)) != lp, -m.ovr(m.pid(d))))   # flag-free first
    return cand[0] if cand else None


def _set_team_fields(m, pid, src, dst, jersey):
    """cPbu.team (primary club, index + 1) and cPbu.jersey follow only when src was the primary; cPbu.proteam only for
    NHL destinations (and the AHL-affiliate rule)."""
    r, i = m.r, m.bio[pid]
    if r.g("cPbu", i, "team") == src + 1:
        r.setf("cPbu", i, "team", dst + 1)
        r.setf("cPbu", i, "jersey", jersey)
    if dst in NHL:
        r.setf("cPbu", i, "proteam", dst + 1)
    elif dst in AHL and r.g("cPbu", i, "proteam") != 0 and m.parent_of(dst) is not None:
        r.setf("cPbu", i, "proteam", m.parent_of(dst) + 1)


def move_any(buf: bytearray, pid: int, dst_team: int, src_team: int | None = None,
             swap_with: int | None = None) -> list[str]:
    """Move player `pid` to ANY movable team (see movable_teams) by ttOk index; edits `buf` in place, checksums fixed,
    returns log lines; raises RosterEditError (buf untouched) when impossible.
    src_team: which membership to move (default: his single club row; national / custom / special rows are never
    picked and stay as they are).  His slots, captaincy and active status go to the best scratch of the same position
    group on the SAME team (AHL call-up only for NHL teams), or with `swap_with` (a player on the destination team)
    he goes the other way and inherits them.  cPbu.team + cPbu.jersey follow only if src was his primary club."""
    log: list[str] = []
    work = bytearray(buf)
    m = _model(work)
    r, C = m.r, m.C
    if pid not in m.bio:
        raise RosterEditError(f"unknown player id {pid}")
    if dst_team not in r.trow:
        raise RosterEditError(f"no team with index {dst_team}")
    if not _movable(dst_team):
        raise RosterEditError(f"team {dst_team} {_tname(m, dst_team)} ({_category(dst_team)}) is not a valid "
                              f"destination (only pro / europe / junior / alumni teams with a full line sheet)")
    if src_team is not None and src_team not in r.trow:
        raise RosterEditError(f"no team with index {src_team}")
    row = _find_row_any(m, pid, src_team)
    src = row[C["team"]]
    if src == dst_team:
        raise RosterEditError("already on that team")
    dst = dst_team
    info = _slotinfo(m, row)
    m.u.remove(row)
    log.append(f"{m.name(pid)} (id {pid}): team {src} {_tname(m, src)} -> team {dst} {_tname(m, dst)}")
    if swap_with is not None:
        if swap_with not in m.bio:
            raise RosterEditError(f"unknown player id {swap_with}")
        q = _find_row_any(m, swap_with, dst)
        qinfo = _slotinfo(m, q)
        if GROUP[m.pos(pid)] != GROUP[m.pos(swap_with)] and (info["rs"] or qinfo["rs"]):
            raise RosterEditError("swap partners are different position groups; slots can't be exchanged")
        q[C["team"]] = src
        _apply_slots(m, q, info)
        qj = _free_jersey(m, src, q[C["jersey"]], swap_with)
        q[C["jersey"]] = qj
        _set_team_fields(m, swap_with, dst, src, qj)
        newinfo = qinfo
        log.append(f"  {m.name(swap_with)} -> team {src}, takes {m.name(pid)}'s slots "
                   f"({len(info['flags'])} flags), jersey {qj}")
    else:
        newinfo = {"flags": {}, "captain": 0, "rs": 0}
        if info["rs"] or info["flags"] or info["captain"]:
            rep = _best_scratch(m, src, pid)
            if rep is None and src in NHL:
                rep = _callup(m, src, pid, log.append)
            if rep is None:
                raise RosterEditError(_no_spare(m, src, pid))
            _merge_slots(m, rep, info)
            log.append(f"  {m.name(m.pid(rep))} inherits {m.name(pid)}'s {len(info['flags'])} slot flags "
                       f"(+rosterstatus {info['rs']}, captain {info['captain']}) on team {src}")
    row[C["team"]] = dst
    _apply_slots(m, row, newinfo)
    j = _free_jersey(m, dst, row[C["jersey"]], pid)
    if j != row[C["jersey"]]:
        log.append(f"  jersey {row[C['jersey']]} taken/retired on team {dst}: now {j}")
    row[C["jersey"]] = j
    m.u.append(row)
    _set_team_fields(m, pid, src, dst, j)
    m.commit()
    finish(work)
    buf[:] = work
    return log


def create_any(buf: bytearray, first: str, last: str, template_pid: int, team: int | None,
               pos: str | None = None, jersey: int | None = None, sets: dict | None = None
               ) -> tuple[int, list[str]]:
    """Create a player (copy of `template_pid`, like create) and put him on ANY movable team by ttOk index as a
    scratch; team None = free agent (exactly like create).  cPbu.team = team + 1 and cPbu.jersey = the ulGe jersey,
    cPbu.proteam stays 0 (NHL destination: team + 1).  Returns (new_pid, log); buf untouched on error."""
    if team is None:
        return create(buf, first, last, template_pid, None, pos, jersey, sets)
    work = bytearray(buf)
    r0 = _R(work)
    if team not in r0.trow:
        raise RosterEditError(f"no team with index {team}")
    if not _movable(team):
        raise RosterEditError(f"team {team} {_tname(_Model(r0), team)} ({_category(team)}) is not a valid "
                              f"destination (only pro / europe / junior / alumni teams with a full line sheet)")
    pid, log = create(work, first, last, template_pid, "none", pos, jersey, sets)
    r = _R(work)
    nidx = _add_entry(r, pid)
    m = _Model(r)
    C = m.C
    i = m.bio[pid]
    j = _free_jersey(m, team, jersey if jersey is not None else r.g("cPbu", i, "jersey"), pid)
    r.setf("cPbu", i, "jersey", j)
    r.setf("cPbu", i, "team", team + 1)
    if team in NHL:
        r.setf("cPbu", i, "proteam", team + 1)
    tab = "yvSd" if pid in m.skater else "yuHm"
    ri = next(k for k in range(r.n(tab)) if r.g(tab, k, "game_id") == pid)
    row = {f["name"]: 0 for f in r.T["ulGe"].fields}
    row.update({C["team"]: team, C["playerindex"]: nidx, C["jersey"]: j, C["playerstyle"]: r.g(tab, ri, "playerstyle")})
    m.u.append(row)
    m.commit()
    log.append(f"  placed on team {team} {_tname(m, team)} as a scratch, jersey {j}, entry {nidx}")
    finish(work)
    buf[:] = work
    return pid, log


def _team_problems(m) -> dict:
    C = m.C
    by = defaultdict(list)
    for d in m.u:
        by[d[C["team"]]].append(d)
    out = {}
    for t, rows in by.items():
        cnt = Counter()
        for d in rows:
            for f in m.flags:
                cnt[f] += d[f]
        p = []
        nf = sum(1 for f in m.flags if cnt[f] != 1)
        if nf:
            p.append(f"{nf} flags not held once")
        p.append(f"dressed {sum(d[C['rosterstatus']] for d in rows)}")
        if len(rows) > 40:
            p.append("over 40 rows")
        if [d[C["key"]] for d in rows] != [t * 40 + s for s in range(len(rows))]:
            p.append("keys")
        if any(c > 1 for c in Counter(d[C["jersey"]] for d in rows).values()):
            p.append("dup jersey")
        if sum(1 for d in rows if m.pos(m.pid(d)) == 4) < 2:
            p.append("<2 goalies")
        p.append(f"captains {sorted(d[C['captain']] for d in rows if d[C['captain']])}")
        out[t] = p
    return out


def check_all(buf, base_buf) -> list[str]:
    """Per-team invariants (flags held once, dressed count, 40-row cap, contiguous keys, unique jerseys, 2+ goalies,
    captain set) on EVERY team, returning only entries that are NEW compared with base_buf (a team's pre-existing
    quirks are ignored; a changed dressed count / captain set is reported).  [] = nothing broke."""
    now = _team_problems(_model(buf if isinstance(buf, bytearray) else bytearray(buf)))
    mb = _model(base_buf if isinstance(base_buf, bytearray) else bytearray(base_buf))
    base = _team_problems(mb)
    m = _model(buf if isinstance(buf, bytearray) else bytearray(buf))
    out = []
    for t in sorted(now):
        for p in now[t]:
            if p in base.get(t, []):
                continue
            if t not in base and (p.startswith("dressed") or p.startswith("captains")):
                continue
            out.append(f"team {t} {_tname(m, t)}: {p}" + ("" if t in base else " (team had no rows before)"))
    for t in sorted(set(base) - set(now)):
        out.append(f"team {t} {_tname(mb, t)}: all rows gone")
    out += [f"new {what} {n} is in the game's special range (it would crash)" for what, a, b in
            (("player id", m.bio, mb.bio), ("roster entry", m.entry, mb.entry)) for n in sorted(set(a) - set(b)) if n >= SPECIAL_FROM]
    return out
