"""Custom rosters (Roster Manager; WRITES new RosterCustom slots, never overwrites one).

A custom roster slot (RosterCustom<n>) holds one TDB "DB" database (59 tables) as its main file, not the franchise
chunk store. Proven in-game: the main file must be
named after the slot; the TDB's own CRC-32/MPEG-2 checksums are recomputed; the game does not check the metadata
CRCValue on load; it recomputes a player's overall only when he is opened and saved in-game, so the writer computes
overall and the six categories itself (nhl27core.ratings, exact like the game).

- Players: cPbu (bio: PedH first, RMbQ last, aljv position, zIBw player id), yvSd skater ratings, yuHm goalie
  ratings (both keyed by zIBw; type = sFgQ); team association ulGe (team, entry) -> caBZ (entry -> player id), team
  names ttOk by its index field qEfv (0-31 NHL, 32-35 all-star divisions, 36-67 AHL, 68+ other; NOT the row position).
- Potential (VERIFIED single-field edits): tier yvSd/yuHm.AMoQ "growthtier" (stored = scouting tier + 1: 1 Franchise,
  2 Elite VERIFIED) and confidence feBm "growthletter" (1 High, 2 Medium VERIFIED). Tiers 3-10 and confidence 3-6 use the
  game's own strings TXT_GROWTH_TIER_{FWD,DEF,GOA}_n in order (names VERIFIED,
  mapping CODE; not yet seen on a player in-game).
- The active roster: Profile0's JSON "Roster": {"ActiveRosterType", "ActiveRosterSaveSlot"}; the game loads it at
  every boot. Creating a franchise asks Default or Custom; Custom copies the active custom roster.
  Read-only here.
- The default roster base: a game-made copy of the disc roster, kept in the manager's home; read-only."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import gamedata, potential as PT
from . import ratings as R
from . import rostermoves as RM
from . import tdb as T
from .container import SlotData, parse_index, read_slot, read_vfile, write_slot

TIER, CONF = "AMoQ", "feBm"
TIERS = range(1, 11)
CONFS = range(1, 7)
# labels: nhl27core.potential (the game's strings; stored tier = scouting tier + 1, stored confidence = accuracy + 1)
ROSTER_DATE = (2026, 9, 15)            # the roster's season reference date
POS = {0: "C", 1: "LW", 2: "RW", 3: "D", 4: "G"}
BASE = "default"                       # home/rosters/<BASE>/RosterCustom0
# a slot whose metadata lacks these stops the game's roster-list loop: every LATER slot disappears
META_KEYS = ("CRCValue", "FileDisplayName", "FileCreateDate")
SLOT_MAX = 11                          # RosterCustom0-10: the game lists slot 10, not slot 20 (tested)


def tier_label(tier: int, group: str) -> str:
    """The game's label for a stored growthtier 1-10 ('TOP 6 F')."""
    return PT.roster_tier_name(tier, group)


def conf_label(conf: int) -> str:
    """The game's word for a stored growthletter 1-6 ('MED')."""
    return PT.roster_conf_name(conf)


def tier_seen(tier: int, group: str) -> bool:
    return PT.tier_seen(tier - 1, group)


def conf_seen(conf: int) -> bool:
    return PT.conf_seen(conf - 1)


def _txt(s: str) -> str:
    """Table.text already decodes the game's UTF-8 bytes; decoding again turned "Müller" into "M\ufffdller"."""
    return s


# ------------------------------------------------------------------------------------------------ active roster
def active_roster(save_dir: Path) -> dict:
    """{'type': 'None' | 'Custom' | ..., 'slot': int, 'name': RosterCustom<n> or '', 'title', 'ok'} from Profile0."""
    p = Path(save_dir) / "Profile0"
    try:
        dec = read_slot(p).dec
    except (OSError, ValueError) as e:
        return {"ok": False, "type": "", "slot": -1, "name": "", "title": "", "error": str(e)}
    m = re.search(rb'"Roster"\s*:\s*\{\s*"ActiveRosterType"\s*:\s*"([^"]*)"\s*,\s*"ActiveRosterSaveSlot"\s*:\s*(-?\d+)',
                  dec[:4096])
    if not m:
        return {"ok": False, "type": "", "slot": -1, "name": "", "title": "", "error": "no Roster block in Profile0"}
    typ, n = m.group(1).decode(), int(m.group(2))
    name = f"RosterCustom{n}" if typ == "Custom" and n >= 0 else ""
    title = ""
    if name and (Path(save_dir) / name / "sce_sys/param.bin").is_file():
        from .container import read_param
        title = read_param(Path(save_dir) / name)["title"]
    return {"ok": True, "type": typ, "slot": n, "name": name, "title": title}


# ------------------------------------------------------------------------------------------------ roster slots
def base_dir(home_root: Path) -> Path:
    return Path(home_root) / "rosters" / BASE / "RosterCustom0"


def is_roster(slot: Path) -> bool:
    try:
        return read_slot(slot).dec[:2] == b"DB"
    except (OSError, ValueError):
        return False


def game_label(slot: str) -> str:
    """What the game's custom roster list shows: "Custom Roster N", N = slot number + 1, built as "%s %d" from no stored
    field (tested in-game). A custom name is not possible for RosterCustom slots
    (only online roster kinds show FileDisplayName): our names are manager-only."""
    m = re.search(r"(\d+)$", slot)
    return f"Custom Roster {int(m.group(1)) + 1}" if m else slot


def next_free(save_dir: Path) -> tuple[str, str] | None:
    """(slot, the game's label for it) of the first free RosterCustom<n>, n = 0-10."""
    for n in range(SLOT_MAX):
        if not (Path(save_dir) / f"RosterCustom{n}").exists():
            return f"RosterCustom{n}", game_label(f"RosterCustom{n}")
    return None


@dataclass
class RPlayer:
    pid: int
    kind: str                       # skater / goalie
    first: str
    last: str
    pos: str
    ptype: int
    team: str = ""
    league: str = ""
    row: int = -1                   # record in yvSd / yuHm
    extra: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        return f"{self.first} {self.last}"

    @property
    def group(self) -> str:
        return "G" if self.kind == "goalie" else "D" if self.pos == "D" else "F"


class Roster:
    """One custom roster (or the default base), decoded; edits go into a copy of the database."""

    def __init__(self, slot: Path):
        self.slot = Path(slot)
        self.sd: SlotData = read_slot(self.slot)
        if self.sd.dec[:2] != b"DB":
            raise ValueError(f"{self.slot.name} is not a custom roster")
        if not T.crcs_ok(self.sd.dec):
            raise ValueError(f"{self.slot.name}: the roster database checksums do not verify; not touching it")
        self.db = T.TDB(self.sd.dec)
        self.meta = self._meta()
        bio = self.db.table("cPbu")
        self.bio = {bio.get(i, "zIBw"): (_txt(bio.text(i, "PedH")), _txt(bio.text(i, "RMbQ")), bio.get(i, "aljv"))
                    for i in range(bio.cur_records)}
        self.born = {bio.get(i, "zIBw"): (bio.get(i, "dnFq") + 1900, bio.get(i, "pLKJ") + 1, bio.get(i, "iwsK") + 1)
                     for i in range(bio.cur_records)}          # month / day stored 0-based
        self.drafted = {bio.get(i, "zIBw"): (bio.get(i, "Ujcc"), bio.get(i, "WzKY")) for i in range(bio.cur_records)}
        teams = self._teams()
        prim = {bio.get(i, "zIBw"): bio.get(i, "BSXd") - 1 for i in range(bio.cur_records)}   # cPbu.team = index + 1
        world = _world()["teams"]
        self.players: list[RPlayer] = []
        for tname, kind in (("yvSd", "skater"), ("yuHm", "goalie")):
            t = self.db.table(tname)
            for row in range(t.cur_records):
                pid = t.get(row, "zIBw")
                first, last, pos = self.bio.get(pid, ("?", "?", None))
                league, team = teams.get(pid, ("", ""))
                w = world.get(str(prim.get(pid, -1)))
                if w and w["category"] not in ("national", "custom", "special"):   # the primary club (VERIFIED)
                    league, team = ("NHL" if w["leagueName"] == "NHL" else "AHL" if w["leagueName"] == "AHL"
                                    else "other"), w["name"]
                pl = RPlayer(pid, kind, first, last, POS.get(pos, "G" if kind == "goalie" else ""),
                             t.get(row, "sFgQ"), team, league, row)
                w = world.get(str(prim.get(pid, -1)))
                pl.extra["leagueName"] = w["leagueName"] if w and team else ("FREE AGENT" if not team else "")
                self.players.append(pl)
        self.by_pid = {p.pid: p for p in self.players}

    # reading ---------------------------------------------------------
    def _meta(self) -> dict:
        """The metadata JSON ([u64 length][u64 timestamp] + text: FileType, FileDisplayName, CRCValue, dates)."""
        raw = self.sd.vfile("__SaveLoadMetaData") or b""
        try:
            n = struct.unpack_from("<Q", raw, 0)[0]
            return json.loads(raw[16:16 + n].decode("utf-8"))
        except (ValueError, UnicodeDecodeError, struct.error):
            return {}

    def _teams(self) -> dict:
        try:
            u, c, tt = self.db.table("ulGe"), self.db.table("caBZ"), self.db.table("ttOk")
        except (KeyError, StopIteration):
            return {}
        # ulGe.team is ttOk's own index field (qEfv), NOT the row position: from row 159 on they differ (by row,
        # alumni clubs come out one off: Gretzky "NYI alumni", Roy "MIN alumni")
        names = {tt.get(i, "qEfv"): _txt(tt.text(i, "nHXc")) for i in range(tt.cur_records)}
        entry = {c.get(i, "qEfv"): c.get(i, "qFky") for i in range(c.cur_records)}
        best: dict = {}
        for i in range(u.cur_records):
            pid = entry.get(u.get(i, "TWSX"))
            team = u.get(i, "BSXd")
            if pid is None or team not in names or 32 <= team <= 35:
                continue
            league = "NHL" if team < 32 else "AHL" if team < 68 else "other"
            rank = ({"NHL": 0, "AHL": 1, "other": 2}[league], team)
            if pid not in best or rank < best[pid][0]:
                best[pid] = (rank, (league, names[team]))
        return {pid: v for pid, (_, v) in best.items()}

    def memberships(self, p: RPlayer) -> list[dict]:
        """Every team row of the player: [{team, name, league, category, primary}] (ttOk by index; a player can be on
        a club, a national team, all-star and alumni teams at once)."""
        u, c = self.db.table("ulGe"), self.db.table("caBZ")
        if not hasattr(self, "_entries"):
            self._entries = {c.get(i, "qEfv"): c.get(i, "qFky") for i in range(c.cur_records)}
            self._mem: dict[int, list[int]] = {}
            for i in range(u.cur_records):
                pid = self._entries.get(u.get(i, "TWSX"))
                if pid is not None:
                    self._mem.setdefault(pid, []).append(u.get(i, "BSXd"))
        bio = self.db.table("cPbu")
        row = self._bio_row(p.pid)
        prim = bio.get(row, "BSXd") - 1 if row is not None else -1
        world = _world()["teams"]
        out = []
        for team in self._mem.get(p.pid, []):
            w = world.get(str(team), {})
            out.append({"team": team, "name": w.get("name", f"TEAM {team}"), "league": w.get("leagueName", ""),
                        "category": w.get("category", ""), "primary": team == prim})
        out.sort(key=lambda x: (not x["primary"], x["category"] in ("national", "custom", "special"), x["team"]))
        return out

    def _bio_row(self, pid: int) -> int | None:
        if not hasattr(self, "_bio_rows"):
            bio = self.db.table("cPbu")
            self._bio_rows = {bio.get(i, "zIBw"): i for i in range(bio.cur_records)}
        return self._bio_rows.get(pid)

    def _row_in(self, tn: str, pid: int) -> int | None:
        """The player's record in table tn (cPbu / yvSd / ajmx / yuHm / lVMf), by player id."""
        cache = self.__dict__.setdefault("_rows_by", {})
        if tn not in cache:
            t = self.db.table(tn)
            m: dict[int, int] = {}
            for i in range(t.cur_records):
                m.setdefault(t.get(i, "zIBw"), i)
            cache[tn] = m
        return cache[tn].get(pid)

    def field_rows(self, p: RPlayer) -> list[dict]:
        """The player's fields in his bio, ratings and equipment records, for the field editor:
        [{table, code, name, value (real units), stored, lo, hi, type, status, constant, locked (reason or "")}]."""
        world = _world()["fields"]
        out = []
        for tn in ("cPbu", "yvSd", "ajmx") if p.kind == "skater" else ("cPbu", "yuHm", "lVMf"):
            row = self._row_in(tn, p.pid)
            if row is None:
                continue
            t = self.db.table(tn)
            for code, f in world[tn].items():
                if code not in t.f:
                    continue
                v = t.get(row, code)
                lo = _num(f["lo"])
                out.append({"table": tn, "code": code, "name": f["name"].upper(), "type": f["type"],
                            "stored": v, "value": v if isinstance(v, str) else v + lo, "lo": f["lo"], "hi": f["hi"],
                            "status": f["status"], "constant": bool(f["constant"]),
                            "locked": locked_reason(p.kind, tn, code, f["name"])})
        order = {"cPbu": 0, "yvSd": 1, "yuHm": 1, "ajmx": 2, "lVMf": 2}
        out.sort(key=lambda x: (order[x["table"]], x["name"]))
        return out

    def table(self, p: RPlayer) -> T.Table:
        return self.db.table("yvSd" if p.kind == "skater" else "yuHm")

    def ratings(self, p: RPlayer) -> dict:
        t = self.table(p)
        return {k: t.get(p.row, k) for k in R.inputs(p.kind)}

    def stored(self, p: RPlayer, codes) -> dict:
        t = self.table(p)
        return {k: t.get(p.row, k) for k in codes}

    def overall(self, p: RPlayer) -> int:
        return self.table(p).get(p.row, "FLFh")

    def draft(self, p: RPlayer) -> tuple[int, int | None]:
        """(draft round, draft year - 1900 or None for 255)."""
        rnd, yr = self.drafted.get(p.pid, (0, 255))
        return rnd, None if yr == 255 else yr

    def curve(self, p: RPlayer) -> int:
        """Growth curve 0 very early .. 4 very late (growthspeed EsZw = curve + 1; -1 = none, the game rolls one)."""
        return self.table(p).get(p.row, "EsZw") - 1

    def age(self, p: RPlayer) -> int | None:
        """Age on the roster's reference date (2026-09-15)."""
        b = self.born.get(p.pid)
        if not b or b[0] <= 1900:
            return None
        y, m, d = ROSTER_DATE
        return y - b[0] - ((m, d) < (b[1], b[2]))

    def potential(self, p: RPlayer) -> tuple[int, int] | None:
        """(tier, confidence) of a skater; goalies have neither field in yuHm (None)."""
        t = self.table(p)
        if TIER not in t.f or CONF not in t.f:
            return None
        return t.get(p.row, TIER), t.get(p.row, CONF)

    def organization(self, org: int) -> dict:
        """One NHL club's organisation as the game's roster management groups it: {"name", "abbr", "ahlName",
        "nhl": [...], "ahl": [...], "rights": [...], "contracts": players with this club's rights and a contract
        (cPbu proteam + contractdollars), "max": 50}. nhl / ahl = everyone whose primary
        club is the NHL team / its affiliate (AHL deals included); rights = his rights holders anywhere else (CHL,
        Europe, ECHL, parked, no club). Entry = {pid, pos, group, name, ovr, age, signed, years, hit, club, league},
        best first."""
        r = RM._R(bytearray(self.sd.dec))
        tm = {t["row"]: t for t in RM.teams(self.sd.dec)}
        if org not in tm or tm[org]["league"] != "NHL":
            raise ValueError(f"team {org} is not an NHL club")
        aff = tm[org]["affiliate"]
        world = _world()["teams"]
        out = {"name": tm[org]["name"], "abbr": tm[org]["abbr"],
               "ahlName": tm[aff]["name"] if aff in tm else "", "nhl": [], "ahl": [], "rights": [], "contracts": 0,
               "max": 50}
        for i in range(r.n("cPbu")):
            pid = r.g("cPbu", i, "game_id")
            p = self.by_pid.get(pid)
            team, pro = r.g("cPbu", i, "team") - 1, r.g("cPbu", i, "proteam") - 1
            dollars = r.g("cPbu", i, "contractdollars")
            if pro == org and dollars:
                out["contracts"] += 1
            if p is None or p.first.startswith("SDB_CLASS"):
                continue
            where = "nhl" if team == org else "ahl" if aff is not None and team == aff else "rights" if pro == org else None
            if where is None:
                continue
            w = world.get(str(team)) or {}
            out[where].append({"pid": pid, "pos": p.pos, "group": p.group, "name": p.name, "ovr": self.overall(p),
                               "age": self.age(p), "signed": bool(dollars), "years": r.g("cPbu", i, "contractlength"),
                               "hit": dollars * 5000, "club": w.get("name", "") if team >= 0 else "",
                               "league": w.get("leagueName", "") if team >= 0 else ""})
        order = {"F": 0, "D": 1, "G": 2}
        for k in ("nhl", "ahl", "rights"):
            out[k].sort(key=lambda e: (order.get(e["group"], 3), -e["ovr"], e["name"]))
        return out

    def title(self) -> str:
        from .container import read_param
        return read_param(self.slot)["title"]

    # writing ---------------------------------------------------------
    def build_db(self, changes: dict[int, dict], ops: list[dict] = ()) -> bytes:
        """changes: {pid: {code: value}} (rating codes, AMoQ, feBm) -> a new database: ratings set, overall and the
        categories recalculated, potential set; then `ops` in order (nhl27core.rostermoves, VERIFIED loading in-game):
        {"op": "move", "pid", "dst" (team number), "swap" (pid or None)} and {"op": "create", "first",
        "last", "template" (pid), "team" (team number or None = free agent)}; every TDB checksum recomputed. Refused
        when the moves leave a consistency problem the source roster did not have."""
        buf = bytearray(self.sd.dec)
        for pid, ch in changes.items():
            p = self.by_pid[pid]
            t = self.table(p)
            ins = set(R.inputs(p.kind))
            generic = {k: v for k, v in ch.items() if "." in k}
            ch = {k: v for k, v in ch.items() if "." not in k}
            for key, v in generic.items():
                _set_field(self, buf, p, key, v)
            bad = [k for k in ch if k not in ins and k not in (TIER, CONF)]
            if bad:
                raise ValueError(f"{p.name}: not an editable field {bad}")
            out = dict(ch)
            rat = {k: v for k, v in ch.items() if k in ins}
            for k, v in rat.items():
                if not 0 <= v <= 99:
                    raise ValueError(f"{p.name}: {k} {v} outside 0-99")
            if TIER in ch and ch[TIER] not in TIERS or CONF in ch and ch[CONF] not in CONFS:
                raise ValueError(f"{p.name}: potential outside its range")
            if rat:
                res = R.compute(p.kind, p.ptype, {**self.ratings(p), **rat})
                out["FLFh"] = res["FLFh"]
                for c in R.composites(p.kind):
                    out[c] = res[c]
            start = t.records_start + p.row * t.rec_bytes
            for k, v in out.items():
                f = t.f[k]
                T.set_bits(buf, start, t.rec_bytes, f["bit"], f["bits"], v)
        T.fix_crcs(buf)
        if ops:
            before = set(RM.check(buf))
            base = bytes(buf)
            for op in ops:
                if op["op"] == "move" and not tested_path(RM.player_team(buf, op["pid"]), op["dst"]):
                    # any other club: the all-leagues move (NOT yet tested in-game);
                    # it moves the primary club itself
                    RM.move_any(buf, op["pid"], op["dst"], swap_with=op.get("swap"))
                elif op["op"] == "move":
                    src = RM.player_team(buf, op["pid"])
                    RM.move(buf, op["pid"], op["dst"], swap_with=op.get("swap"))
                    # the all-leagues move also moves the primary club cPbu.team (index + 1) when
                    # the club he left was his primary; the NHL / AHL move does not, so set it here for both
                    _follow_primary(buf, op["pid"], src, op["dst"])
                    if op.get("swap") is not None:
                        _follow_primary(buf, op["swap"], op["dst"], src)
                elif op["op"] == "create" and op.get("team") is not None and not nhl_ahl(op["team"]):
                    op["newPid"], _ = RM.create_any(buf, op["first"], op["last"], op["template"], op["team"])
                    _zero_clauses(buf, op["newPid"])
                    if op.get("clearXf"):
                        _clear_xf(buf, op["newPid"])
                elif op["op"] == "create":
                    op["newPid"], _ = RM.create(buf, op["first"], op["last"], op["template"], team=op.get("team"))
                    _zero_clauses(buf, op["newPid"])
                    _set_primary(buf, op["newPid"], op.get("team"))     # not the template's club
                    if op.get("clearXf"):
                        _clear_xf(buf, op["newPid"])
                else:
                    raise ValueError(f"unknown roster operation {op['op']}")
            new = sorted(set(RM.check(buf)) - before) + RM.check_all(buf, base)
            if new:
                raise ValueError("the roster would not be consistent: " + "; ".join(new[:3]))
        return bytes(buf)

    def write_new(self, out: Path, title: str, changes: dict[int, dict], ops: list[dict] = ()) -> None:
        """Write a NEW slot folder `out` (RosterCustom<n>, must not exist): the edited database, the name in param.bin
        (title + subtitle: the PS save list and the manager show it) and the metadata's FileDisplayName. The game's own
        roster list shows only "Custom Roster N" (game_label)."""
        self.write_dec(out, title, self.build_db(changes, ops))

    def write_dec(self, out: Path, title: str, dec: bytes) -> None:
        """Write a NEW slot folder `out` holding the database `dec` (built from this roster: same size and tables), with
        this roster's metadata (FileDisplayName = title) and param.bin (title + subtitle)."""
        if not T.crcs_ok(dec):
            raise ValueError("checksums do not verify after the edit")
        missing = [k for k in META_KEYS if k not in self.meta]
        if missing:
            raise ValueError(f"the source roster's metadata lacks {missing}: the game would hide every later slot")
        sd = self.sd
        raw = sd.vfile("__SaveLoadMetaData")
        if raw and title:
            import datetime
            sd = _with_vfile(sd, "__SaveLoadMetaData", _display_name(raw, title, datetime.datetime.now()))
        write_slot(sd, out, dec, title, roster=True)
        if title:                                   # the subtitle repeats the title on game-made rosters
            pb = bytearray((out / "sce_sys/param.bin").read_bytes())
            pb[128:256] = title.encode().ljust(128, b"\0")
            (out / "sce_sys/param.bin").write_bytes(pb)
        if any(k not in Roster(out).meta for k in META_KEYS):
            raise ValueError("the written roster's metadata lost a required key")


def _num(x) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return 0


# fields the field editor never writes: ids and links (the move tool keeps them consistent), values the game computes
LOCKED_NAMES = {"game_id": "THE PLAYER'S ID", "team": "USE THE TEAM TAB", "proteam": "USE THE TEAM TAB",
                "jersey": "USE THE TEAM TAB (JERSEYS MUST BE FREE ON HIS TEAMS)", "overall": "CALCULATED BY THE GAME",
                "c_overall": "CALCULATED BY THE GAME"}


def locked_reason(kind: str, tn: str, code: str, name: str) -> str:
    if code == "zIBw" or name in LOCKED_NAMES:
        return LOCKED_NAMES.get(name, "THE PLAYER'S ID")
    if tn in ("yvSd", "yuHm"):
        if code == "FLFh" or code in R.composites(kind):
            return "CALCULATED FROM HIS RATINGS"
        if code == "sFgQ":
            return "PLAYER TYPE: CHANGES HOW OVERALL IS CALCULATED"
    return ""


def _set_field(r: "Roster", buf: bytearray, p: RPlayer, key: str, value) -> None:
    """One generic field edit "table.code" = value (real units for numbers, text for strings), range-checked."""
    tn, code = key.split(".", 1)
    f = _world()["fields"].get(tn, {}).get(code)
    if f is None:
        raise ValueError(f"unknown field {key}")
    if locked_reason(p.kind, tn, code, f["name"]):
        raise ValueError(f"{f['name']} is not edited here: {locked_reason(p.kind, tn, code, f['name']).lower()}")
    row = r._row_in(tn, p.pid)
    if row is None:
        raise ValueError(f"{p.name} has no {tn} record")
    t = r.db.table(tn)
    g = t.f[code]
    start = t.records_start + row * t.rec_bytes
    if g["type"] == 0:                                          # string: UTF-8 bytes, NUL padded
        raw = str(value).encode("utf-8")
        size = g["bits"] // 8
        if len(raw) >= size:
            raise ValueError(f"{f['name']}: at most {size - 1} bytes")
        pos = start + g["bit"] // 8
        buf[pos:pos + size] = raw.ljust(size, b"\0")
        return
    lo, hi = _num(f["lo"]), _num(f["hi"]) if f["hi"] not in (None, "") else None
    v = int(value)
    if v < lo or (hi is not None and v > hi):
        raise ValueError(f"{f['name']}: {v} is outside {lo}-{hi}")
    stored = v - lo
    if not 0 <= stored < (1 << g["bits"]):
        raise ValueError(f"{f['name']}: {v} does not fit")
    T.set_bits(buf, start, t.rec_bytes, g["bit"], g["bits"], stored)


def nhl_ahl(team: int | None) -> bool:
    return team is not None and (0 <= team <= 31 or 36 <= team <= 67)


def tested_path(src: int | None, dst: int | None) -> bool:
    """True when a move goes from an NHL / AHL club to an NHL / AHL club: the path tested in-game."""
    return nhl_ahl(src) and nhl_ahl(dst)


XF_FIELDS = (("wmid", "owxo"), ("nlFL", "QaBX"), ("dlTn", "IzJi"))   # (xfactorNability, xfactorNtier), N = 1-3


def xfactors(r: "Roster", p: RPlayer) -> list[tuple[int, int]]:
    """[(X-Factor id, tier)] of a player (yvSd / yuHm xfactorNability: real = stored - 1, -1 = none)."""
    t = r.table(p)
    out = []
    for ab, tier in XF_FIELDS:
        if ab in t.f and t.get(p.row, ab) > 0:
            out.append((t.get(p.row, ab) - 1, t.get(p.row, tier)))
    return out


def _clear_xf(buf: bytearray, pid: int) -> None:
    """A created player copies his template's X-Factors (seen in-game); clear all three."""
    db = T.TDB(bytes(buf))
    for tn in ("yvSd", "yuHm"):
        t = db.table(tn)
        row = next((i for i in range(t.cur_records) if t.get(i, "zIBw") == pid), None)
        if row is None:
            continue
        start = t.records_start + row * t.rec_bytes
        for ab, tier in XF_FIELDS:
            for code in (ab, tier):
                if code in t.f:
                    g = t.f[code]
                    T.set_bits(buf, start, t.rec_bytes, g["bit"], g["bits"], 0)
    T.fix_crcs(buf)


def _set_primary(buf: bytearray, pid: int, team: int | None) -> None:
    """cPbu.team (primary club, stored index + 1; 0 = none) of a created player: his team, not his template's."""
    db = T.TDB(bytes(buf))
    t = db.table("cPbu")
    row = next((i for i in range(t.cur_records) if t.get(i, "zIBw") == pid), None)
    if row is not None:
        g = t.f["BSXd"]
        T.set_bits(buf, t.records_start + row * t.rec_bytes, t.rec_bytes, g["bit"], g["bits"],
                   0 if team is None else team + 1)
        T.fix_crcs(buf)


def _follow_primary(buf: bytearray, pid: int, src: int | None, dst: int) -> None:
    if src is None:
        return
    db = T.TDB(bytes(buf))
    t = db.table("cPbu")
    row = next((i for i in range(t.cur_records) if t.get(i, "zIBw") == pid), None)
    if row is not None and t.get(row, "BSXd") - 1 == src:
        g = t.f["BSXd"]
        T.set_bits(buf, t.records_start + row * t.rec_bytes, t.rec_bytes, g["bit"], g["bits"], dst + 1)
        T.fix_crcs(buf)


def _zero_clauses(buf: bytearray, pid: int) -> None:
    """A created player copies his template's contract clauses; the game zeroes them when it saves the roster
    (contractclausemntcnumteams4), so the writer does too."""
    db = T.TDB(bytes(buf))
    t = db.table("cPbu")
    row = next((i for i in range(t.cur_records) if t.get(i, "zIBw") == pid), None)
    if row is None:
        return
    names = _world()["fields"]["cPbu"]
    start = t.records_start + row * t.rec_bytes
    for code, f in names.items():
        if f["name"].startswith("contractclause") and code in t.f and t.get(row, code):
            g = t.f[code]
            T.set_bits(buf, start, t.rec_bytes, g["bit"], g["bits"], 0)
    T.fix_crcs(buf)


_WORLD = None


def _world() -> dict:
    """data/roster_world.json."""
    global _WORLD
    if _WORLD is None:
        _WORLD = gamedata.load("roster_world.json")
    return _WORLD


def db_hash(slot: Path) -> str:
    """Content hash of a roster's database (the game's first save rewrites title and metadata, not the players)."""
    return hashlib.sha256(read_slot(slot).dec).hexdigest()[:16]


def names_file(home_root: Path) -> Path:
    return Path(home_root) / "rosters" / "names.json"


def manager_names(home_root: Path) -> dict:
    """slot -> {"name", "hash"}: the names the player gave rosters the manager wrote (the game shows only "Custom Roster
    N" and rewrites the save title on its first save, so the name lives here, keyed by slot + database hash)."""
    try:
        return json.loads(names_file(home_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember_name(home_root: Path, slot: str, name: str, h: str) -> None:
    from .store import atomic_write_json
    d = manager_names(home_root)
    d[slot] = {"name": name, "hash": h}
    names_file(home_root).parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(names_file(home_root), d)


def _display_name(raw: bytes, title: str, when=None) -> bytes:
    """The metadata file with FileDisplayName set to `title` (and, with `when`, FileCreateDate / FileModifiedDate set to
    that time, "YYYYMMDDhhmmss": the game's list showed the source roster's date), everything else byte-for-byte (the
    game's own layout: [u64 text length][u64 time, ns since the epoch, also set by `when`] + pretty-printed JSON)."""
    n, ts = struct.unpack_from("<QQ", raw, 0)
    text = raw[16:16 + n]
    new, k = re.subn(rb'("FileDisplayName"\s*:\s*)"(?:[^"\\]|\\.)*"', lambda m: m.group(1) + json.dumps(title).encode(),
                     text)
    if k != 1:
        raise ValueError("the roster metadata has no single FileDisplayName")
    if when is not None:
        ts = int(when.timestamp()) * 10**9 + when.microsecond * 1000   # the header time: ns since the epoch
        stamp = json.dumps(when.strftime("%Y%m%d%H%M%S")).encode()
        for key in (b"FileCreateDate", b"FileModifiedDate"):
            new = re.sub(rb'("' + key + rb'"\s*:\s*)"[^"]*"', lambda m: m.group(1) + stamp, new)
    json.loads(new.decode("utf-8"))                    # still valid JSON
    return struct.pack("<QQ", len(new), ts) + new + raw[16 + n:]


def _with_vfile(sd: SlotData, name: str, blob: bytes) -> SlotData:
    """A SlotData whose virtual file `name` reads as `blob` (DATA rebuilt with one extent per file)."""
    data, idx = bytearray(), []
    for e in sd.idx:
        b = blob if e["name"] == name else read_vfile(sd.data, e)
        s = len(data)
        data += b
        idx.append({**e, "total": len(b), "extents": [(s, s + len(b), 0, 0)]})
    main = next(e for e in idx if e["name"] == sd.main["name"])
    return SlotData(sd.slot, bytes(data), sd.index_raw, idx, main, sd.ts, sd.main_vfile, sd.dec)


def install_base(src: Path, home_root: Path) -> Path:
    """Copy a game-made default roster slot into the manager's home as the read-only base."""
    dst = base_dir(home_root)
    if dst.exists():
        return dst
    r = Roster(src)                                   # refuses anything that is not a verified roster
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(r.slot, dst)
    for f in dst.rglob("*"):
        if f.is_file():
            f.chmod(0o444)
    return dst
