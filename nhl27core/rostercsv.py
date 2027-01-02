"""CSV export / import of a custom roster, for spreadsheets: one row per player, skaters and goalies in a file each, every
field of the game's records.

Columns, left to right: who he is (name, team, position, type, number, birth, size, contract, draft), overall and the
categories (calculated), potential and the ratings, then the game's other fields under their own names ("Bio: ...",
"Ratings: ...", "Equipment: ..."), last those with the same value for everybody. A text file beside them lists the columns.

An import writes nothing. It gives pending edits {pid: {key: value}} (the keys of rosters.Roster.build_db) and operations
(rosterbatch): a changed Team is a move, a signing or a release; a row without an ID, or with one the roster does not have,
is a new player: a copy of the most similar player with every filled cell on top. Empty cells change nothing. Spreadsheets
rewrite files: comma, semicolon or tab, UTF-8, UTF-16 or the old Windows alphabet, 88 or 88.0 are all read."""
from __future__ import annotations

import csv
import datetime
import io
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import ratings as R
from . import rosterbatch as RB
from . import rostermoves as RM
from . import rosters as RS

ID, TEAM, POS, TYPE, RIGHTS, OVERALL = "ID", "Team", "Pos", "Type", "NHL rights", "Overall (calc)"
FREE = "Free agent"
TIER_COL, CONF_COL = "Potential (1-10)", "Confidence (1-6)"
GROUPS = {"cPbu": "Bio", "yvSd": "Ratings", "yuHm": "Ratings", "ajmx": "Equipment", "lVMf": "Equipment"}
POSITIONS = ("C", "LW", "RW", "LD", "RD", "G")          # cPbu.positionprimary; cPbu.position has one D
STORED_POS = {"C": 0, "LW": 1, "RW": 2, "LD": 3, "RD": 3, "G": 4}
TYPE_OF = {"F": 9, "D": 4, "G": 1}                      # the usual type, when a row names none that fits
# field -> (column, factor, offset, words)
PLAIN = {
    "firstname": ("First", 1, 0, {}), "lastname": ("Last", 1, 0, {}), "nickname": ("Nickname", 1, 0, {}), "jersey": ("Number", 1, 0, {}),
    "positionsecondary": ("Pos 2", 1, 0, {-1: "none", **dict(enumerate(POSITIONS))}), "handedness": ("Shoots", 1, 0, {0: "L", 1: "R"}),
    "year": ("Birth year", 1, 1900, {}), "month": ("Birth month", 1, 1, {}), "day": ("Birth day", 1, 1, {}), "birthplace": ("Birthplace", 1, 0, {}),
    "height": ("Height (in)", 1, 54, {}), "weight": ("Weight (lb)", 1, 120, {}),
    "contractdollars": ("Cap hit ($)", 5000, 0, {}), "contractlength": ("Contract years", 1, 0, {}), "contractis2way": ("Two-way", 1, 0, {0: "no", 1: "yes"}),
    "yearufa": ("UFA year", 1, 1900, {}), "extensiondollars": ("Extension cap hit ($)", 5000, 0, {}), "extensionlength": ("Extension years", 1, 0, {}),
    "draftyear": ("Draft year", 1, 1900, {255: "none"}), "draftround": ("Draft round", 1, 0, {}), "draftposition": ("Draft pick", 1, 0, {}),
    "rookie": ("Rookie", 1, 0, {0: "no", 1: "yes"})}
# a new player does not take these from the player he is copied from: the field's lowest value, or the one given here
FRESH = re.compile(r"(contract(dollars|length|is|clause)|extension|retained|xfactor|nhl(career|games)|progames|cups|friendenemy|audioid|nickname|draft(round|position|team)).*")
NO_MODEL = re.compile(r"alumni|all-time|pro-am|mascot|3-on-3|women|pwhl|^$", re.I)      # legends and the like: a new player would get their age
DEAL = {"contractdollars": 170, "contractlength": 1}      # $850,000 for a year: a new franchise can release a signed player without a contract
FRESH_AT = {"draftyear": 255, "friendenemycompat0": 0}
LAST_OWN_ID = 32326                                     # the highest ordinary player number of the game's own roster


@dataclass
class Col:
    head: str
    tn: str
    code: str
    key: str                                            # of build_db
    name: str                                           # the game's name of the field
    lo: int = 0                                         # real = stored + lo
    hi: int | None = None
    mul: int = 1
    add: int = 0
    words: dict = field(default_factory=dict)
    size: int = 0                                       # text: bytes
    constant: bool = False
    bare: bool = False                                  # the key's value is the stored one

    def show(self, v):
        return v if self.size else self.words.get(v, v * self.mul + self.add)

    def parse(self, text: str):
        """The value of a cell, None when it is not one of this column."""
        if self.size:
            return text if len(text.encode()) <= self.size else None
        for v, w in self.words.items():
            if w.casefold() == text.casefold():
                return v
        n = _num(text)
        if n is None:
            return None
        v = round((n - self.add) / self.mul)
        return v if v >= (1 if self.name == "jersey" else self.lo) and (self.hi is None or v <= self.hi) else None

    def range(self) -> str:
        if self.size:
            return f"text, up to {self.size} letters"
        if self.words and len(self.words) == (self.hi or 0) - self.lo + 1 or self.name == "positionsecondary":
            return ", ".join(self.words.values())
        if self.name == "jersey":
            return f"1 to {self.hi}"
        return f"{self.lo * self.mul + self.add} to {self.hi * self.mul + self.add}" + "".join(f", or {w}" for w in self.words.values())


class Table:
    """The columns of skaters or goalies, and a player's values in them."""

    def __init__(self, r, kind: str):
        self.r, self.kind, world = r, kind, RS._world()["fields"]
        self.rt = "yvSd" if kind == "skater" else "yuHm"
        own, ratings, other = {}, {}, []
        label = {code: R.label(kind, code) for _, codes in R.CARD[kind] for code in codes}
        for tn in ("cPbu", self.rt, "ajmx" if kind == "skater" else "lVMf"):
            t = r.db.table(tn)
            for code, f in sorted(world[tn].items(), key=lambda x: x[1]["name"]):
                key, lo = f"{tn}.{code}", RS._num(f["lo"])
                if code not in t.f or RS.sheet_name(key) in ("playertype", "position", "positionprimary", "proteam"):
                    continue
                c = Col("", tn, code, key, f["name"], lo, RS._num(f["hi"]) if f["hi"] not in (None, "") else lo + (1 << t.f[code]["bits"]) - 1,
                        constant=bool(f["constant"]), size=t.f[code]["bits"] // 8 - 1 if t.f[code]["type"] == 0 else 0)
                if code in label and tn == self.rt:
                    c.head, c.key, c.bare, c.lo, c.hi = label[code], code, True, 0, 99
                    ratings[code] = c
                elif code in (RS.TIER, RS.CONF) and tn == self.rt:
                    rng = RS.TIERS if code == RS.TIER else RS.CONFS
                    c.head, c.key, c.bare, c.lo, c.hi = TIER_COL if code == RS.TIER else CONF_COL, code, True, rng[0], rng[-1]
                    own[code] = c
                elif tn == "cPbu" and f["name"] in PLAIN:
                    c.head, c.mul, c.add, c.words = PLAIN[f["name"]]
                    c.hi = min(c.hi, 99) if c.name == "jersey" else c.hi
                    own[f["name"]] = c
                elif f["name"] != "contractstatus" and not RS.locked_reason(kind, tn, code, f["name"]):
                    c.head = f"{GROUPS[tn]}: {f['name'].upper()}"
                    other.append(c)
        other.sort(key=lambda c: c.constant)
        self.front = [own[n] for n in ("firstname", "lastname") if n in own]
        self.who = [own[n] for n in PLAIN if n in own and n not in ("firstname", "lastname")]
        self.potential = [own[n] for n in (RS.TIER, RS.CONF) if n in own]
        self.ratings = [ratings[c] for c in label if c in ratings]
        self.other = other
        self.cols = [*self.front, *self.who, *self.potential, *self.ratings, *other]
        self.calc = [OVERALL] + [f"{R.label(kind, c)} (calc)" for c, _ in R.CARD[kind]] + (["Potential (calc)"] if self.potential else [])
        self.type_key = f"{self.rt}.sFgQ"
        self.pos_key, self.prim_key, self.rights_key = (f"cPbu.{c}" if (c := RS.code_of("cPbu", n)) else None for n in ("position", "positionprimary", "proteam"))
        number = [c for c in self.who if c.name == "jersey"]
        rest = [c for c in self.who if c.name != "jersey"]
        self.order = [ID, *self.front, TEAM, "League", POS, *number, TYPE, "Age", *self.calc, *self.potential, *self.ratings, RIGHTS, *rest, *other]
        self.heads = [c if isinstance(c, str) else c.head for c in self.order]

    def base(self, p, c: Col):
        row = self.r._row_in(c.tn, p.pid)
        if row is None:
            return None
        tab = self.r.db.table(c.tn)
        return tab.text(row, c.code) if c.size else tab.get(row, c.code) + (0 if c.bare else c.lo)

    def bio(self, p, key):
        return self.r.db.table("cPbu").get(self.r._row_in("cPbu", p.pid), key.split(".")[1]) if key else None

    def pos(self, p, ed) -> str:
        if self.prim_key and self.prim_key in ed:
            return POSITIONS[ed[self.prim_key]]
        if self.pos_key in ed:
            return {v: k for k, v in STORED_POS.items()}[ed[self.pos_key]] if ed[self.pos_key] != 3 else "LD"
        v = (self.bio(p, self.prim_key) or 0) - 1       # stored + 1
        return POSITIONS[v] if 0 <= v < 6 else "LD" if p.pos == "D" else p.pos

    def type(self, p, ed) -> int:
        return ed.get(self.type_key, p.ptype)

    def values(self, p, ed) -> dict:
        return {k: ed.get(k, v) for k, v in self.r.ratings(p).items()}

    def rights(self, p, ed) -> int:
        return ed[self.rights_key] if self.rights_key in ed else (self.bio(p, self.rights_key) or 0) - 1


def _num(s):
    try:
        f = float(str(s).strip().replace("$", "").replace(" ", "").replace(",", "."))
        return int(f) if f == int(f) else None
    except (ValueError, OverflowError):
        return None


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).strip().casefold()


def players(r):
    return [p for p in r.players if not p.first.startswith("SDB_CLASS")]        # the create-a-player templates are no players


class Clubs:
    """Team names <-> numbers, and where the players are."""

    def __init__(self, r, ops=()):
        world = RS._world()["teams"]
        self.r = r
        self.movable = {t["row"] for t in RM.movable_teams(r.sd.dec)}
        self.name = {int(t): w["name"] for t, w in world.items()}
        self.league = {int(t): w.get("leagueName", "") for t, w in world.items()}
        self.by = {_plain(self.name[t]): t for t in sorted(self.movable, reverse=True)}
        self.by.update({_plain(world[str(t)]["abbr"]): t for t in range(32) if t in self.movable and world[str(t)].get("abbr")})
        q, e = r.db.table("QEoV"), r.db.table("caBZ")
        entry = {e.get(i, "qEfv"): e.get(i, "qFky") for i in range(e.cur_records)}
        self.free = {entry.get(q.get(i, "TWSX")) for i in range(q.cur_records)}
        self.moves = {o["pid"]: o for o in ops if o["op"] == "move"}

    def find(self, text) -> int | None:
        t = self.by.get(_plain(text))
        return t if t is not None else next((x for x in self.by.values() if _same(self.name[x], text)), None)

    def of(self, p, pending=True):
        """(team number or None, what the Team column says)."""
        if pending and p.pid in self.moves:
            t = self.moves[p.pid]["dst"]
        else:
            t = RM.club(self.r.memberships(p))
            if t is None and p.pid not in self.free:
                return None, ""
        return t, FREE if t is None else self.name.get(t, f"Team {t}")


def _league_rank(name: str) -> tuple:
    return (("NHL", "AHL").index(name) if name in ("NHL", "AHL") else 3 if "alumni" in name.casefold() else 4 if not name else 2, name)


def export(r, prefix: Path, edits=None, ops=(), by_name: bool = False, league: str = "") -> list[tuple[Path, int]]:
    """Write <prefix>-skaters.csv, -goalies.csv and -columns.txt with the pending edits and moves applied -> [(file, players)].
    Sorted by league, team, position and overall (NHL and AHL first, free agents last), or by last name; league: only that one,
    a national team's with everybody who is on it."""
    edits, prefix, out, guide, clubs = edits or {}, Path(prefix), [], [], Clubs(r, ops)
    for kind in ("skater", "goalie"):
        t, rows = Table(r, kind), []
        for p in players(r):
            if p.kind != kind:
                continue
            ed = edits.get(p.pid, {})
            team, where = clubs.of(p)
            lg = clubs.league.get(team, "") if team is not None else FREE if where else ""
            if league and lg.casefold() != league.casefold() and not any(m["category"] == "national" and m["league"].casefold() == league.casefold() for m in r.memberships(p)):
                continue
            rat, typ, pos = t.values(p, ed), t.type(p, ed), t.pos(p, ed)
            res, age = R.compute(kind, typ, rat), r.age(p)
            ovr = res["FLFh"] if t.type_key in ed or any(k in rat for k in ed) else r.overall(p)
            val = {c.head: c.show(ed.get(c.key, t.base(p, c))) for c in t.cols}
            val.update({ID: p.pid, TEAM: where, "League": "" if lg == FREE else lg, POS: pos, TYPE: R.type_name(kind, typ), "Age": "" if age is None else age,
                        RIGHTS: clubs.name.get(t.rights(p, ed), "none"), OVERALL: ovr, **{f"{R.label(kind, c)} (calc)": res[c] for c, _ in R.CARD[kind]}})
            if t.potential:
                val["Potential (calc)"] = f"{RS.conf_label(val[CONF_COL])} {RS.tier_label(val[TIER_COL], p.group)}"
            last = (val.get("Last", p.last).casefold(), val.get("First", p.first).casefold())
            rows.append((last if by_name else ((6, "") if lg == FREE else _league_rank(lg), where.casefold(), POSITIONS.index(pos) if pos in POSITIONS else 9, -ovr, last), p.pid, val))
        rows.sort(key=lambda x: x[:2])
        path = prefix.parent / f"{prefix.name}-{kind}s.csv"
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(t.heads)
            w.writerows([v[h] for h in t.heads] for _, _, v in rows)
        out.append((path, len(rows)))
        guide += _guide(t, clubs)
    (prefix.parent / f"{prefix.name}-columns.txt").write_text("\n".join(guide) + "\n", encoding="utf-8-sig")
    return out


def _guide(t: Table, clubs: Clubs) -> list[str]:
    own = {ID: "the player's number in the game; leave it empty for a new player", TEAM: f"a club's full name, an NHL abbreviation, or {FREE}",
           "League": "for reading: it follows the team", POS: ", ".join(POSITIONS[:5] if t.kind == "skater" else POSITIONS[5:]), "Age": "for reading: it follows the birth date",
           TYPE: ", ".join(R.type_name(t.kind, x) for g in ("FD" if t.kind == "skater" else "G") for x in RS.TYPES[g]),
           RIGHTS: "an NHL club's full name, or none; with an NHL team, and for free agents, it follows the team"}
    out = [f"{t.kind.upper()}S", "=" * 8]
    for c in t.order:
        if isinstance(c, str):
            out.append(f"{c}: {own.get(c, 'for reading: calculated from the ratings')}")
        else:
            out.append(f"{c.head}: {c.range()}" + ("; a player who joins an NHL or AHL club without a contract gets 1 year at $850,000" if c.name == "contractlength" else "") + (" (the same for every player in the game's own roster)" if c.constant else ""))
    return [*out, ""]


# ------------------------------------------------------------------------------------------------- import
def _text(path: Path) -> str:
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def _same(old, new) -> bool:
    """True when `new` is `old`, or `old` after a spreadsheet lost its accents (Slafkovsky, Slafkovsk?)."""
    pattern = "".join(re.escape(c) if c.isascii() else ".{0,3}" for c in str(old).strip())
    return re.fullmatch(pattern, str(new).strip(), re.I) is not None


class Import:
    def __init__(self, r, edits=None, ops=()):
        self.r, self.old = r, edits or {}
        self.edits: dict[int, dict] = {}
        self.old_ops = list(ops)
        self.clubs = Clubs(r, ops)
        self.moves: dict[int, int | None] = {}
        self.new: list[dict] = []
        self.notes: list[str] = []
        self.todo: list[tuple] = []                       # the rows read
        self.twice: set[int] = set()
        self.rows = self.calc = 0
        self.seen: dict[int, str] = {}
        self.tables = {k: Table(r, k) for k in ("skater", "goalie")}
        self.names: dict[tuple, list] = {}
        for p in players(r):
            self.names.setdefault((p.first.casefold(), p.last.casefold(), p.kind), []).append(p)

    def read(self, path: Path) -> None:
        text = _text(path)
        head = text.split("\n", 1)[0]
        rd = csv.DictReader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=head.count))
        cols = {c.strip() for c in (rd.fieldnames or []) if c}
        if "First" not in cols or "Last" not in cols or ID not in cols:
            self.notes.append(f"{path.name}: " + ("this file comes from a franchise, not from a roster" if "Rec" in cols else "no ID, First and Last column") + ", nothing read")
            return
        goalies = len(cols & {c.head for c in self.tables["goalie"].ratings}) > len(cols & {c.head for c in self.tables["skater"].ratings})
        for row in rd:
            cells = {k.strip(): v.strip() for k, v in row.items() if k and isinstance(v, str) and v.strip()}
            if cells:
                self.todo.append((f"{path.name} line {rd.line_num}", cells, goalies))

    def run(self) -> None:
        ids = [_num(cells.get(ID)) for _, cells, _ in self.todo]
        self.twice = {x for x, n in Counter(ids).items() if n > 1}
        for x in self.todo:
            self.row(*x)

    def row(self, where, cells, goalies):
        pid = _num(cells.get(ID))
        if cells.get(ID) and pid is None:
            self.notes.append(f"{where}: {ID} {cells[ID][:20]} is not a number")
            return
        p = self.r.by_pid.get(pid)
        if p is None:
            p = self._known(cells, goalies)
        elif p.first.startswith("SDB_CLASS"):
            self.notes.append(f"{where}: {ID} {pid} is a template of the game, not a player")
            return
        elif not self._is(p, cells):
            self.notes.append(f"{where}: {ID} {pid} is {p.name}. Empty the {ID} cell to add {cells.get('First', '')} {cells.get('Last', '')} as a new player")
            return
        if p is None:
            self.create(where, cells, goalies)
        elif p.pid in self.seen:
            self.notes.append(f"{where}: {p.name} is in {self.seen[p.pid]} already")
        else:
            self.seen[p.pid] = where
            self.change(where, p, cells)

    def _birth(self, p, cells):
        """True / False: the birth date of the row is his; None: the row has none."""
        want = [_num(cells.get(f"Birth {x}")) for x in ("year", "month", "day")]
        return None if None in want else tuple(want) == tuple(self.r.born.get(p.pid, ()))

    def _is(self, p, cells):
        """The row with his ID is his: one of his names or his birth date. A full makeover counts as well, unless the ID is in the
        files twice (a copied row) or belongs to a player somebody added (another roster's file)."""
        if p.pid <= LAST_OWN_ID and p.pid not in self.twice:
            return True
        ed = self.old.get(p.pid, {})
        for c in self.tables[p.kind].front:
            new = cells.get(c.head)
            if new and (_same(self.tables[p.kind].base(p, c), new) or _same(ed.get(c.key, ""), new)):
                return True
        return p.pid not in self.twice and self._birth(p, cells) is True

    def _known(self, cells, goalies):
        """A row without an ID of this roster: a player who is here already, or None. Same name and birth date; without a date
        in the row the same name as a player somebody added (the file he was added with, imported again)."""
        kind = self._kind(cells, goalies)
        same = [p for p in self.names.get((cells.get("First", "").casefold(), cells.get("Last", "").casefold(), kind), []) if (b := self._birth(p, cells)) or b is None and p.pid > LAST_OWN_ID]
        return same[0] if len(same) == 1 and same[0].pid not in self.seen else None

    @staticmethod
    def _kind(cells, goalies):
        pos = cells.get(POS, "").upper()
        return "goalie" if pos == "G" or not pos and goalies else "skater"

    def _cells(self, where, name, t, cells, now, free) -> dict:
        """{key: value} of the cells that differ from now(column). A free agent has no contract: those cells are left out."""
        ch = {}
        for c in t.cols:
            raw = cells.get(c.head)
            if raw is None or free and c.name in RB.CONTRACT:
                continue
            cur = now(c)
            if raw == str(c.show(cur)) or c.size and _same(cur, raw):
                continue
            v = c.parse(raw)
            if v is None:
                self.notes.append(f"{where}: {name}, {c.head}: {raw[:20]} is not possible ({c.range()})")
            elif v != cur:
                ch[c.key] = v
        born = [c for c in t.who if c.name in ("year", "month", "day")]
        if any(c.key in ch for c in born) and len(born) == 3:
            got = {c.name: c.show(ch.get(c.key, now(c))) for c in born}
            try:
                datetime.date(got["year"], got["month"], got["day"])
            except ValueError:
                self.notes.append(f"{where}: {name}: {got['year']}-{got['month']}-{got['day']} is no date")
                ch = {k: v for k, v in ch.items() if k not in {c.key for c in born}}
        by = {c.name: c for c in t.cols if c.tn == "cPbu"}
        if {"contractdollars", "contractlength"} <= set(by):
            hit, years = by["contractdollars"], by["contractlength"]
            if hit.key in ch or years.key in ch:
                a, b = ch.get(hit.key, now(hit)), ch.get(years.key, now(years))
                if bool(a) != bool(b):
                    self.notes.append(f"{where}: {name}: a contract needs both {by["contractdollars"].head} and {by["contractlength"].head}")
                    ch.pop(hit.key, None), ch.pop(years.key, None)
                elif "contractismultiyear" in by and by["contractismultiyear"].key not in ch and now(by["contractismultiyear"]) != int(b >= 2):
                    ch[by["contractismultiyear"].key] = int(b >= 2)
        return ch

    @staticmethod
    def _deal(t, ch, now, joins) -> None:
        """A player who joins an NHL or AHL club without a contract gets DEAL; his old file (0 years) does not take it away again."""
        by = {c.name: c for c in t.cols if c.tn == "cPbu" and c.name in DEAL}
        if len(by) < 2:
            return
        if joins and not any(ch.get(c.key, now(c)) for c in by.values()):
            ch.update({c.key: DEAL[n] for n, c in by.items()})
        elif not joins and all(ch.get(c.key) == 0 and now(c) == DEAL[n] for n, c in by.items()):
            for c in by.values():
                del ch[c.key]

    def _pos_type(self, where, name, t, cells, pos, typ) -> dict:
        """Position and type of a row, kept together: a defender's type does not go with a forward."""
        ch, want, group = {}, cells.get(POS, pos).upper(), t.kind == "goalie"
        if want == "D":
            want = pos if pos in ("LD", "RD") else "LD"
        if want not in POSITIONS or (want == "G") != group:
            self.notes.append(f"{where}: {name}, {POS}: {cells.get(POS, '')[:20]} is not possible ({'G' if group else ', '.join(POSITIONS[:5])})")
            want = pos
        if want != pos:
            ch[t.pos_key] = STORED_POS[want]
            if t.prim_key:
                ch[t.prim_key] = POSITIONS.index(want)
        g = "G" if want == "G" else "D" if want in ("LD", "RD", "D") else "F"
        new = typ
        if cells.get(TYPE):
            n = _num(cells[TYPE])
            new = next((x for x in RS.TYPES[g] if R.type_name(t.kind, x).casefold() == cells[TYPE].casefold() or x == n), None)
            if new is None and cells[TYPE].casefold() != R.type_name(t.kind, typ).casefold():
                self.notes.append(f"{where}: {name}, {TYPE}: {cells[TYPE][:20]} is not possible ({', '.join(R.type_name(t.kind, x) for x in RS.TYPES[g])})")
        if new not in RS.TYPES[g]:
            new = typ if typ in RS.TYPES[g] else TYPE_OF[g]
            if new != typ:
                self.notes.append(f"{where}: {name} is {R.type_name(t.kind, new)} now: {R.type_name(t.kind, typ)} does not go with {want}")
        if new != typ:
            ch[t.type_key] = new
        return ch

    def _team(self, where, name, cells, now):
        """(a team was given, its number or None)."""
        raw = cells.get(TEAM, "")
        if not raw or _same(now, raw):
            return False, None
        if raw.casefold() in (FREE.casefold(), "free agents", "fa"):
            return True, None
        t = self.clubs.find(raw)
        if t is None:
            self.notes.append(f"{where}: {name}, {TEAM}: there is no club {raw[:40]}")
            return False, None
        return True, t

    def _rights(self, where, name, t, cells, now):
        raw = cells.get(RIGHTS)
        if raw is None or t.rights_key is None or _same(self.clubs.name.get(now, "none"), raw):
            return {}
        want = -1 if raw.casefold() == "none" else self.clubs.find(raw)
        if want is None or want > 31:
            self.notes.append(f"{where}: {name}, {RIGHTS}: there is no NHL club {raw[:40]}")
            return {}
        return {t.rights_key: want} if want != now else {}

    def change(self, where, p, cells):
        t, ed = self.tables[p.kind], self.old.get(p.pid, {})
        self.rows += 1
        given, dst = self._team(where, p.name, cells, self.clubs.of(p)[1])
        free = dst is None if given else self.clubs.of(p)[1] == FREE
        ch = self._cells(where, p.name, t, cells, lambda c: ed.get(c.key, t.base(p, c)), free)
        if not free:
            self._deal(t, ch, lambda c: ed.get(c.key, t.base(p, c)), given and self.clubs.of(p)[1] == FREE and RM._cls(dst) is not None)
        ch.update(self._pos_type(where, p.name, t, cells, t.pos(p, ed), t.type(p, ed)))
        if given:
            self.moves[p.pid] = dst
        if not free and (dst if given else self.clubs.of(p)[0]) not in range(32):      # with an NHL team they go with the team
            ch.update(self._rights(where, p.name, t, cells, t.rights(p, ed)))
        if not ch and OVERALL in cells:
            rat = t.values(p, ed)
            own = R.compute(p.kind, t.type(p, ed), rat)["FLFh"] if ed else self.r.overall(p)
            self.calc += _num(cells[OVERALL]) not in (None, own)
        if ch:
            self.edits[p.pid] = ch

    def create(self, where, cells, goalies):
        first, last = cells.get("First", ""), cells.get("Last", "")
        name, kind = f"{first} {last}", self._kind(cells, goalies)
        t = self.tables[kind]
        pos = {"D": "LD", "": "G" if kind == "goalie" else ""}.get(cells.get(POS, "").upper(), cells.get(POS, "").upper())
        if not first or not last or pos not in POSITIONS:
            self.notes.append(f"{where}: {name.strip() or 'a row'} not added: a new player needs First, Last and {POS}")
            return
        given, team = self._team(where, name, cells, FREE)
        if not given and cells.get(TEAM) and not _same(FREE, cells[TEAM]):
            return
        self.rows += 1
        group = "G" if pos == "G" else "D" if pos in ("LD", "RD") else "F"
        typ = next((x for x in RS.TYPES[group] if R.type_name(kind, x).casefold() == cells.get(TYPE, "").casefold() or x == _num(cells.get(TYPE))), None)
        tp = self._template(t, group, pos, typ, cells, team)
        ted = {c.key: FRESH_AT.get(c.name, c.lo) if not c.size else "" for c in t.cols if c.name in FRESH_AT or FRESH.fullmatch(c.name)}
        fields = self._cells(where, name, t, {k: v for k, v in cells.items() if k not in ("First", "Last")}, lambda c: ted.get(c.key, t.base(tp, c)), team is None)
        fields = {**{k: v for k, v in ted.items() if v != next(t.base(tp, c) for c in t.cols if c.key == k)}, **fields}
        if team is not None and RM._cls(team):
            self._deal(t, fields, lambda c: ted.get(c.key, t.base(tp, c)), True)
        fields.update(self._pos_type(where, name, t, {**cells, POS: pos}, t.pos(tp, {}), tp.ptype))
        by = {c.name: c for c in t.cols if c.tn == "cPbu"}
        if "hasportrait" in by:
            fields.pop(by["hasportrait"].key, None)       # a picture goes with the number of an old player
        if "audioid" in by and (a := fields.get(by["audioid"].key)) and not self._called(t, by["audioid"], a, last):
            fields[by["audioid"].key] = 0
        for n, v in RB.called(last).items():                # the game's recording of the name, unless the file names another one
            if n in by and not (n == "audioid" and fields.get(by[n].key)):
                fields[by[n].key] = v
        if "yearufa" in by and by["yearufa"].head not in cells and "Birth year" in cells and "year" in by:
            fields[by["yearufa"].key] = min(255, fields.get(by["year"].key, t.base(tp, by["year"])) + 27 + (fields.get(by["month"].key, t.base(tp, by["month"])) >= 6))
        fields.update(self._rights(where, name, t, cells, -1) if team is not None and team > 67 else {})
        for c in t.front:
            if c.size and len(cells[c.head].encode()) > c.size:
                self.notes.append(f"{where}: {name} not added: {c.head} has more than {c.size} letters")
                return
        rat = {k: fields.get(k, v) for k, v in self.r.ratings(tp).items()}
        self.new.append({"op": "create", "first": first, "last": last, "template": tp.pid, "team": team, "clearXf": False, "fields": fields,
                         "pos": pos, "ovr": R.compute(kind, fields.get(t.type_key, tp.ptype), rat)["FLFh"]})

    def _template(self, t, group, pos, typ, cells, team=None):
        """The player whose filled ratings (else whose overall) are the closest, of the same position and type when there is one:
        from the clubs of today and the free agents, for a PWHL club from the PWHL."""
        ps = [p for p in players(self.r) if p.kind == t.kind and p.group == group]
        pwhl = self.clubs.league.get(team) == "PWHL"
        ps = [p for p in ps for lg in [p.extra.get("leagueName") or ""] if (lg == "PWHL" if pwhl else not NO_MODEL.search(lg))] or ps
        for want in (lambda p: p.ptype == typ and t.pos(p, {}) == pos, lambda p: p.ptype == typ, lambda p: typ is None and p.ptype == TYPE_OF[group] and t.pos(p, {}) == pos):
            if some := [p for p in ps if want(p)]:
                ps = some
                break
        given = {c.key: v for c in t.ratings if (v := _num(cells.get(c.head))) is not None}
        ovr = _num(cells.get(OVERALL)) or 65

        def far(p):
            own = self.r.ratings(p)
            return sum(abs(own[k] - v) for k, v in given.items()) / max(len(given), 1) + (0 if len(given) > 9 else abs(self.r.overall(p) - ovr)), p.pid
        return min(ps, key=far)

    def _called(self, t, col, audio, last) -> bool:
        """The commentators' recording `audio` is for a player with this last name (or for nobody here)."""
        if not hasattr(self, "_audio"):
            self._audio: dict[int, set] = {}
            for p in players(self.r):
                self._audio.setdefault(self.tables[p.kind].base(p, col), set()).add(p.last.casefold())
        return last.casefold() in self._audio.get(audio, {last.casefold()})

    def result(self) -> dict:
        """{"edits", "ops": the whole new lists, "values", "moved", "created", "rows", "notes"}; checked by writing them (build)."""
        edits = {pid: dict(ed) for pid, ed in self.old.items()}
        for pid, ch in self.edits.items():
            p = self.r.by_pid[pid]
            t, ed = self.tables[p.kind], edits.setdefault(pid, {})
            ed.update(ch)
            base = {c.key: t.base(p, c) for c in t.cols if c.key in ch}
            base.update({t.type_key: p.ptype, t.rights_key: t.rights(p, {})})
            if t.pos_key in ch and t.pos(p, ed) == t.pos(p, {}):
                del ed[t.pos_key]
                ed.pop(t.prim_key, None)
            for k in [k for k in ch if k in base and ed.get(k) == base[k]]:
                del ed[k]
            if not ed:
                del edits[pid]
        names = {(o["first"].casefold(), o["last"].casefold(), self.r.by_pid[o["template"]].kind) for o in self.new}
        ops = [o for o in self.old_ops if o["op"] == "move" and o["pid"] not in self.moves
               or o["op"] in ("join", "leave") or o["op"] == "create" and (o["first"].casefold(), o["last"].casefold(), self.r.by_pid[o["template"]].kind) not in names]
        kept = len(ops)
        for pid, dst in self.moves.items():
            team, text = self.clubs.of(self.r.by_pid[pid], pending=False)
            if dst != team or not text:
                ops.append({"op": "move", "pid": pid, "dst": dst, "swap": None})
        ops[kept:kept] = self.new
        failed: list = []
        if edits or ops:
            _, done = self.r._build(edits, [dict(o) for o in ops], failed)
            pids = {o["newPid"]: o for o in done if o["op"] == "create"}
            for what, key, why in failed:
                if key is None:
                    p = self.r.by_pid.get(what.get("pid"))
                    self.notes.append(f"{p.name + ' not moved' if p else what['first'] + ' ' + what['last'] + ' not added'}: {why.replace('choose a player to swap with', 'bring one in as well')}")
                    continue
                own = pids[what] if what in pids else None
                ed, p = (own["fields"], self.r.by_pid[own["template"]]) if own else (edits[what], self.r.by_pid[what])
                t = self.tables[p.kind]
                for k in [k for k in ed if {"rights": t.rights_key, "jersey": f"cPbu.{RS.code_of('cPbu', 'jersey')}"}.get(key) == k]:
                    del ed[k]
                self.notes.append(f"{own['first'] + ' ' + own['last'] if own else p.name}: {why}")
                if not own and not ed:
                    del edits[what]
            ops = [{k: v for k, v in o.items() if k != "newPid"} for o in done]
            if failed:
                self.r._build(edits, [dict(o) for o in ops])
        bad = [w for w, key, _ in failed if key is None]
        if self.calc:
            self.notes.insert(0, f"{self.calc} changed {OVERALL} value{'s' if self.calc != 1 else ''} not taken: it is calculated from the ratings")
        return {"edits": edits, "ops": ops, "values": sum(map(len, self.edits.values())), "players": len(self.edits),
                "moved": sum(o["op"] == "move" and o["pid"] in self.moves for o in ops), "created": len(self.new) - sum(o["op"] == "create" for o in bad),
                "rows": self.rows, "notes": self.notes}


def read(r, paths, edits=None, ops=()) -> dict:
    """Edited files on top of the pending edits and operations -> Import.result()."""
    i = Import(r, edits, ops)
    for path in map(Path, paths):
        i.read(path)
    i.run()
    return i.result()


def describe(r, p, key: str, old, new) -> str:
    """One edited field for the list of pending edits."""
    tables = r.__dict__.setdefault("_csv_tables", {})
    t = tables[p.kind] = tables.get(p.kind) or Table(r, p.kind)
    if key == t.pos_key:
        return "" if t.prim_key else f"POS {RS.POS[old]} → {RS.POS[new]}"
    if key == t.prim_key:
        return f"POS {POSITIONS[old]} → {POSITIONS[new]}"
    if key == t.type_key:
        return f"TYPE {R.type_name(p.kind, old)} → {R.type_name(p.kind, new)}".upper()
    if key == t.rights_key:
        names = {int(x): w["name"] for x, w in RS._world()["teams"].items()}
        return f"NHL RIGHTS {names.get(old, 'none')} → {names.get(new, 'none')}".upper()
    c = next((c for c in t.cols if c.key == key), None)
    if c is None:
        return f"{key} {old} → {new}"
    return f"{c.head.upper()} {c.show(old)} → {c.show(new)}"
