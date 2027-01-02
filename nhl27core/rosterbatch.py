"""Many roster operations at once: new players, moves, signings, releases, and the fields that live on the team sheets as
well (position, type, number, NHL rights), on ONE model of the database. One by one they cost a quarter of a second each.
Creates and moves give what rostermoves' single functions give (loaded in the game; tests compare them), plus the rights flag
(contractstatus), which the game's own rosters keep equal to "an NHL club holds the rights".

Operations: {"op": "create", "first", "last", "template", "team" (number or None = free agent), "clearXf"} and {"op": "move",
"pid", "dst" (team number, None = released to the free agents)}; moving a player who is on no club signs him. National teams:
{"op": "join", "pid", "dst", "out" (the player whose place it is, or None = a spare)} and {"op": "leave", "pid", "src"}; the club stays."""
from __future__ import annotations

from . import gamedata
from . import ratings as R
from . import rostermoves as RM

CLUBS = ("pro", "europe", "junior")
SHEET = 40                                              # rows a team has room for
SQUAD = 28                                              # players on a national team: the most on one in the game's own roster
CONTRACT = (["contractdollars", "contractlength", "contractismultiyear", "contractis2way", "extensiondollars", "extensionlength", "extensionis2way",
             "retainedsalarytrades"] + [f"contractclause{k}" for k in range(10)] + [f"contractclausemntcnumteams{k}" for k in range(10)])
XF = ("wmid", "owxo", "nlFL", "QaBX", "dlTn", "IzJi")   # the three X-Factors and their tiers


def _has(r, tn, name) -> bool:
    return name in RM.NAMES.get(tn, {}) and RM.NAMES[tn][name][0] in r.F[tn]


def _bio(m, pid, name, v=None):
    i = m.bio[pid]
    if v is None:
        return m.r.g("cPbu", i, name)
    if _has(m.r, "cPbu", name):
        m.r.setf("cPbu", i, name, v)


def _tab(m, pid):
    return ("yuHm", m.goalie[pid]) if pid in m.goalie else ("yvSd", m.skater[pid])


def rows_of(m, pid):
    return [d for d in m.u if m.pid(d) == pid]


def club_row(m, pid):
    """The sheet row a move starts from (rostermoves.club's rule), or None."""
    own = [d for d in rows_of(m, pid) if RM._category(d[m.C["team"]]) not in RM.NOT_CLUB and d[m.C["team"]] not in RM.ALLSTAR]
    prim = _bio(m, pid, "team") - 1
    return own[0] if len(own) == 1 else next((d for d in own if d[m.C["team"]] == prim), None)


def _room(m, team):
    if sum(d[m.C["team"]] == team for d in m.u) >= SHEET:
        raise RM.RosterEditError(f"{RM._tname(m, team)} is full ({SHEET} players)")


def _spare(m, row, pid):
    """The teammate who can take over this row's lines, letter and place among the dressed: None when it has none of them."""
    info, src = RM._slotinfo(m, row), row[m.C["team"]]
    if not (info["rs"] or info["flags"] or info["captain"]):
        return None
    rep = RM._best_replacement(m, src, pid) if RM._cls(src) else RM._best_scratch(m, src, pid)
    if rep is row:
        rep = None
    if rep is None and src in RM.NHL:
        rep = RM._callup(m, src, pid, lambda text: None)
    if rep is None:
        raise RM.RosterEditError(RM._no_spare(m, src, pid))
    return rep


def _off(m, row, pid):
    """Take the row off its team; the row goes back when nobody can take over."""
    k = next(i for i, d in enumerate(m.u) if d is row)
    del m.u[k]
    try:
        rep, info = _spare(m, row, pid), RM._slotinfo(m, row)
    except RM.RosterEditError:
        m.u.insert(k, row)
        raise
    if rep is not None:
        RM._merge_slots(m, rep, info)
    RM._apply_slots(m, row, {"flags": {}, "captain": 0, "rs": 0})


def _rights_follow(m, pid, dst):
    if dst in RM.NHL:
        _bio(m, pid, "proteam", dst + 1)
    elif dst in RM.AHL and _bio(m, pid, "proteam") and m.parent_of(dst) is not None:
        _bio(m, pid, "proteam", m.parent_of(dst) + 1)
    _bio(m, pid, "contractstatus", int(_bio(m, pid, "proteam") > 0))


def _move(m, pid, dst):
    row, C = club_row(m, pid), m.C
    src = row[C["team"]]
    if dst in {d[C["team"]] for d in rows_of(m, pid)}:
        raise RM.RosterEditError("already on that team")
    if not RM._movable(dst) and RM._cls(dst) is None:
        raise RM.RosterEditError(f"nobody can be moved to {RM._tname(m, dst)}")
    _room(m, dst)
    RM._free_jersey(m, dst, row[C["jersey"]], pid)
    _off(m, row, pid)
    j = row[C["jersey"]] = RM._free_jersey(m, dst, row[C["jersey"]], pid)
    row[C["team"]] = dst
    m.u.append(row)
    primary = _bio(m, pid, "team") == src + 1
    if primary or RM._cls(src) and RM._cls(dst):
        _bio(m, pid, "jersey", j)
    if primary:
        _bio(m, pid, "team", dst + 1)
    _rights_follow(m, pid, dst)


def _sheet_row(m, pid, team, entry, jersey):
    C, (tn, i) = m.C, _tab(m, pid)
    row = {f["name"]: 0 for f in m.r.T["ulGe"].fields}
    row.update({C["team"]: team, C["playerindex"]: entry, C["jersey"]: jersey, C["playerstyle"]: m.r.g(tn, i, "playerstyle")})
    m.u.append(row)


def _sign(m, pid, dst):
    """A player on no club: his free-agent row goes, he becomes a scratch of the club, which is his primary one."""
    r = m.r
    if not RM._movable(dst) and RM._cls(dst) is None:
        raise RM.RosterEditError(f"nobody can be moved to {RM._tname(m, dst)}")
    _room(m, dst)
    listed = [k for k in range(r.n("QEoV")) if m.entry.get(r.g("QEoV", k, "playerindex")) == pid]
    if listed:
        entry = r.g("QEoV", listed[0], "playerindex")
        r.put_rows("QEoV", [r.rec("QEoV", k) for k in range(r.n("QEoV")) if k not in listed])
    else:
        entry = RM._add_entry(r, pid)
        m.entry[entry] = pid
    j = RM._free_jersey(m, dst, _bio(m, pid, "jersey") or 1, pid)
    _sheet_row(m, pid, dst, entry, j)
    _bio(m, pid, "team", dst + 1)
    _bio(m, pid, "jersey", j)
    _rights_follow(m, pid, dst)


def _release(m, pid):
    """Off every club (national and alumni teams stay), onto the free-agent list; no contract, no NHL rights."""
    C = m.C
    gone = [d for d in rows_of(m, pid) if RM._cls(d[C["team"]]) or RM._category(d[C["team"]]) in CLUBS]
    if not gone:
        raise RM.RosterEditError("on no club")
    for d in sorted(gone, key=lambda d: d[C["team"]] not in RM.NHL):
        _off(m, d, pid)
    RM._add_free_agent(m.r, gone[0][C["playerindex"]])
    kept = next((d[C["team"]] for d in rows_of(m, pid)), None)
    for f in CONTRACT:
        _bio(m, pid, f, 0)
    _bio(m, pid, "team", 0 if kept is None else kept + 1)
    _bio(m, pid, "proteam", 0)
    _bio(m, pid, "contractstatus", 0)


def _sorted_in(r, tn, key, recs):
    old = [(r.g(tn, i, key), r.rec(tn, i)) for i in range(r.n(tn))]
    r.put_rows(tn, [rec for _, rec in sorted(old + recs, key=lambda x: x[0])])


def called(last: str) -> dict:
    """What the commentators say for a last name: the game's own recording of it, else no name (never that of the template)."""
    try:
        number, audio = gamedata.load("surnames.json").get(last.strip().casefold(), (1, 0))
    except (OSError, ValueError):                           # game data of an older version
        number, audio = 1, 0
    return {"surnameid": number, "audioid": audio}


def _create(buf, ops):
    """New players, each a copy of a template; sets op["newPid"]."""
    r = RM._R(buf)
    m = RM._Model(r)
    used, new, pid = RM._used_ids(r), {t: [] for t in ("cPbu", "yvSd", "ajmx", "yuHm", "lVMf")}, 0
    entries = {r.g("caBZ", i, "index") for i in range(r.n("caBZ"))}
    for op in ops:
        tp, team = op["template"], op.get("team")
        if tp not in m.bio:
            raise RM.RosterEditError(f"unknown template player id {tp}")
        if team is not None and RM._cls(team) is None and not RM._movable(team):
            raise RM.RosterEditError(f"nobody can be added to {RM._tname(m, team)}")
        pid = RM._free_id(r) if not pid else next((p for p in range(pid + 1, RM.SPECIAL_FROM) if p not in used), None)
        if pid is None:
            raise RM.RosterEditError("no free player id below 56500")
        used.add(pid)
        op["newPid"] = pid
        zero = {f: 0 for f in RM.NAMES["cPbu"] if f.startswith("contractclause")}
        new["cPbu"].append((pid, RM._edit_rec(r, "cPbu", r.rec("cPbu", m.bio[tp]), {
            "game_id": pid, "firstname": op["first"], "lastname": op["last"], "hasportrait": 0, "proteam": 0, "team": 0 if team is None else team + 1, **zero,
            **{f: v for f, v in called(op["last"]).items() if f in RM.NAMES["cPbu"]}})))
        rt, i = _tab(m, tp)
        eq = "lVMf" if rt == "yuHm" else "ajmx"
        new[eq].append((pid, RM._edit_rec(r, eq, r.rec(eq, i), {"game_id": pid})))
        kind = "goalie" if rt == "yuHm" else "skater"
        calc = R.compute(kind, r.T[rt].get(i, "sFgQ"), {c: r.T[rt].get(i, c) for c in R.inputs(kind)})
        sets = {"game_id": pid, "c_overall": calc["FLFh"], **{c: calc[c] for c in ["FLFh", *R.composites(kind)]}}
        if op.get("clearXf"):
            sets.update({f: 0 for f in XF if f in r.F[rt]})
        new[rt].append((pid, RM._edit_rec(r, rt, r.rec(rt, i), sets)))
    for tn, recs in new.items():
        if recs:
            _sorted_in(r, tn, "game_id", recs)
    tpl = r.rec("caBZ", next(i for i in range(r.n("caBZ")) if r.g("caBZ", i, "table") == 0))
    nidx = max([x for x in entries if x < RM.SPECIAL_FROM] + [0])
    rows, free = [], []
    for op in ops:
        nidx = next((x for x in range(nidx + 1, RM.SPECIAL_FROM) if x not in entries), None)
        if nidx is None:
            raise RM.RosterEditError("no free roster entry index below 56500")
        op["_entry"] = nidx
        rows.append((nidx, RM._edit_rec(r, "caBZ", tpl, {"index": nidx, "playerid": op["newPid"], "table": 0})))
        if op.get("team") is None:
            free.append((nidx, RM._edit_rec(r, "QEoV", r.rec("QEoV", r.n("QEoV") - 1), {"playerindex": nidx})))
    _sorted_in(r, "caBZ", "index", rows)
    if free:
        _sorted_in(r, "QEoV", "playerindex", free)
    m = RM._Model(r)
    for op in ops:
        pid, team, entry = op["newPid"], op.get("team"), op.pop("_entry")
        if team is None:
            continue
        _room(m, team)
        j = RM._free_jersey(m, team, _bio(m, pid, "jersey"), pid)
        _sheet_row(m, pid, team, entry, j)
        _bio(m, pid, "jersey", j)
        if team in RM.NHL:
            _bio(m, pid, "proteam", team + 1)
        elif team in RM.AHL and m.parent_of(team) is not None:
            _bio(m, pid, "proteam", m.parent_of(team) + 1)
    for op in ops:
        _bio(m, op["newPid"], "contractstatus", int(_bio(m, op["newPid"], "proteam") > 0))
    m.commit()


def _squad(m, team) -> list[dict]:
    if RM._category(team) != "national" or team not in m.r.trow or RM._world(team).get("sheet") != "full":
        raise RM.RosterEditError(f"{RM._tname(m, team)} is not a national team")
    return [d for d in m.u if d[m.C["team"]] == team]


def _member(m, pid, team):
    d = next((d for d in _squad(m, team) if m.pid(d) == pid), None)
    if d is None:
        raise RM.RosterEditError(f"{m.name(pid)} is not on {RM._tname(m, team)}")
    return d


def _gone(m, pid, row):
    """After `row` of a national team was taken away: whose main team it was gets another one, and nobody is left on nothing."""
    C, r = m.C, m.r
    listed = any(m.entry.get(r.g("QEoV", k, "playerindex")) == pid for k in range(r.n("QEoV")))
    left = rows_of(m, pid)
    if not left and not listed:
        RM._add_free_agent(r, row[C["playerindex"]])
    if _bio(m, pid, "team") == row[C["team"]] + 1:
        new = club_row(m, pid) or next(iter(left), None)
        _bio(m, pid, "team", new[C["team"]] + 1 if new else 0)


def _join(m, pid, team, out=None):
    """Onto a national team, with a roster entry and a number of its own there; the club and everything else stay."""
    C, squad = m.C, _squad(m, team)
    if any(m.pid(d) == pid for d in squad):
        raise RM.RosterEditError(f"{m.name(pid)} is on {RM._tname(m, team)} already")
    places = {"flags": {}, "captain": 0, "rs": 0}
    if out is None:
        if len(squad) >= SQUAD:
            raise RM.RosterEditError(f"{RM._tname(m, team)} is full ({SQUAD} players): choose whose place it is")
    else:
        old = _member(m, out, team)
        if RM.GROUP[m.pos(pid)] != RM.GROUP[m.pos(out)]:
            raise RM.RosterEditError(f"{m.name(out)} plays another position")
        places = RM._slotinfo(m, old)
        m.u = [d for d in m.u if d is not old]
        _gone(m, out, old)
    entry = RM._add_entry(m.r, pid)
    m.entry[entry] = pid
    _sheet_row(m, pid, team, entry, RM._free_jersey(m, team, _bio(m, pid, "jersey") or 1, pid))
    RM._apply_slots(m, m.u[-1], places)
    if not _bio(m, pid, "team"):                            # a free agent: the game's own have the national team there
        _bio(m, pid, "team", team + 1)


def _leave(m, pid, team):
    """Off a national team; a spare of the position takes the lines."""
    row = _member(m, pid, team)
    if m.pos(pid) == 4 and sum(m.pos(m.pid(d)) == 4 for d in _squad(m, team)) <= 2:
        raise RM.RosterEditError(f"{RM._tname(m, team)} needs two goalies: add another one in this place")
    try:
        _off(m, row, pid)
    except RM.RosterEditError:
        raise RM.RosterEditError(f"{RM._tname(m, team)} has no spare for {m.name(pid)}: add another player in this place") from None
    _gone(m, pid, row)


def _one(m, o):
    pid, dst = o["pid"], o.get("dst")
    if pid not in m.bio:
        raise RM.RosterEditError(f"unknown player id {pid}")
    if o["op"] == "join":
        return _join(m, pid, dst, o.get("out"))
    if o["op"] == "leave":
        return _leave(m, pid, o["src"])
    if dst is None:
        _release(m, pid)
    elif club_row(m, pid) is None:
        _sign(m, pid, dst)
    else:
        _move(m, pid, dst)


def apply(buf: bytearray, ops: list[dict], failed: list | None = None) -> list[dict]:
    """Run the operations on `buf` (checksums are the caller's) and return them in the order done. An impossible one raises
    RosterEditError; with `failed` it is tried again after the others (in a trade the newcomer comes first) and, when that
    does not help, left out and added to `failed` as (operation, reason)."""
    todo, done = list(ops), []
    while True:
        again, m, k = [], None, 0
        while k < len(todo):
            if todo[k]["op"] == "create":
                if m is not None:
                    m.commit()
                m, n, part = RM._model(buf), {}, []
                while k < len(todo) and todo[k]["op"] == "create":
                    o, t = todo[k], todo[k].get("team")
                    n.setdefault(t, sum(d[m.C["team"]] == t for d in m.u) if t is not None else 0)
                    if failed is not None and t is not None and n[t] >= SHEET:
                        again.append((o, f"{RM._tname(m, t)} is full ({SHEET} players)"))
                    else:
                        part.append(o)
                        n[t] += 1
                    k += 1
                if part:
                    _create(buf, part)
                done += part
                m = None
                continue
            m = m or RM._model(buf)
            try:
                _one(m, todo[k])
                done.append(todo[k])
            except RM.RosterEditError as e:
                if failed is None:
                    raise
                again.append((todo[k], str(e)))
            k += 1
        if m is not None:
            m.commit()
        if not again or len(again) == len(todo):
            if failed is not None:
                failed += again
            return done
        todo = [o for o, _ in again]


def identity(buf: bytearray, edits: dict[int, dict], failed: list | None = None) -> None:
    """Position, type, number and NHL rights of players: {pid: {"position", "positionprimary" (stored values), "type", "jersey",
    "rights" (NHL team number or -1)}}. Numbers can be exchanged between players. An impossible one raises RosterEditError, or
    with `failed` is left as it was and added to it as (pid, name, reason)."""
    m = RM._model(buf)
    C, r = m.C, m.r

    def no(pid, what, why):
        if failed is None:
            raise RM.RosterEditError(f"{m.name(pid)}: {why}")
        failed.append((pid, what, why))
    numbers = {}
    for pid, ed in edits.items():
        rows = rows_of(m, pid)
        if "position" in ed:
            if RM.GROUP[ed["position"]] != RM.GROUP[m.pos(pid)]:        # a forward on defence: teammates take his line places
                for d in rows:
                    try:
                        rep, info = _spare(m, d, pid), RM._slotinfo(m, d)
                    except RM.RosterEditError:
                        continue                                       # a national team without spares: he keeps his place
                    if rep is not None:
                        RM._merge_slots(m, rep, info)
                        RM._apply_slots(m, d, {"flags": {}, "captain": 0, "rs": 0})
            _bio(m, pid, "position", ed["position"])
            _bio(m, pid, "positionprimary", ed.get("positionprimary", {0: 1, 1: 2, 2: 3, 3: 4, 4: 6}[ed["position"]]))
        if "type" in ed:
            for d in rows:
                d[C["playerstyle"]] = ed["type"]
        row = club_row(m, pid)
        if "rights" in ed:
            team, want = row[C["team"]] if row else -1, ed["rights"]
            own = team if team in RM.NHL else m.parent_of(team) if team in RM.AHL else None
            if team in RM.NHL and want != own or own is not None and want not in (-1, own):
                no(pid, "rights", f"the NHL rights go with {RM._tname(m, team)}")
            else:
                _bio(m, pid, "proteam", want + 1)
                _bio(m, pid, "contractstatus", int(want >= 0))
        if "jersey" in ed:
            if row is None:
                _bio(m, pid, "jersey", ed["jersey"])
            else:
                numbers[pid] = (row, row[C["jersey"]], ed["jersey"])
    while numbers:                                                     # all at once: two players can swap numbers
        for row, _, _ in numbers.values():
            row[C["jersey"]] = 0
        bad = []
        for pid, (row, _, want) in numbers.items():
            if RM._free_jersey(m, row[C["team"]], want, pid) == want:
                row[C["jersey"]] = want
            else:
                bad.append(pid)
        for pid in bad:
            no(pid, "jersey", f"#{numbers[pid][2]} is not free at {RM._tname(m, numbers[pid][0][C['team']])}")
        if not bad:
            for pid, (row, _, want) in numbers.items():
                if _bio(m, pid, "team") == row[C["team"]] + 1 or RM._cls(row[C["team"]]):
                    _bio(m, pid, "jersey", want)
            break
        for row, old, _ in numbers.values():
            row[C["jersey"]] = old
        for pid in bad:
            del numbers[pid]
    m.commit()
