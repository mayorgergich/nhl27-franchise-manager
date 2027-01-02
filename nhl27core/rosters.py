"""Custom rosters (Roster Manager; WRITES RosterCustom slots: new ones, or over the one that is open after a backup).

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
- The default roster is built from the player's own game (nhl27core.gamefiles.rosters: the same database, byte for byte, as
  a game-made save of it) and opened read-only like a custom one.
- Downloaded rosters (Faceoff's online roster = RosterDownload0) hold an encrypted block instead of a database: listed,
  never opened. A downloaded roster that is not encrypted opens like the default roster.
- `save_new`, `save_over` and `undo_over` are the only ways into the save folder."""
from __future__ import annotations

import copy
import datetime
import hashlib
import json
import re
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import gamedata, potential as PT
from . import ratings as R
from . import rosterbatch as RB
from . import rostermoves as RM
from . import tdb as T
from .container import SlotData, peek, read_param, read_slot, read_vfile, write_slot

TIER, CONF = "AMoQ", "feBm"
TIERS = range(1, 11)
CONFS = range(1, 7)
# labels: nhl27core.potential (the game's strings; stored tier = scouting tier + 1, stored confidence = accuracy + 1)
ROSTER_DATE = (2026, 9, 15)            # the roster's season reference date
POS = {0: "C", 1: "LW", 2: "RW", 3: "D", 4: "G"}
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
    """{'type': 'None' | 'Custom' | 'Download' | 'UGCDownload' | 'Online', 'slot': int, 'name': the slot folder or '', 'title', 'ok'}
    from Profile0."""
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
    kind = {"Custom": "RosterCustom", "Download": "RosterDownload", "UGCDownload": "UGCRosterDownload", "Online": "RosterOnline"}.get(typ)
    name = f"{kind}{n}" if kind and n >= 0 else ""
    title = ""
    if name and (Path(save_dir) / name / "sce_sys/param.bin").is_file():
        title = read_param(Path(save_dir) / name)["title"]
    return {"ok": True, "type": typ, "slot": n, "name": name, "title": title}


# ------------------------------------------------------------------------------------------------ roster slots
def has_default() -> bool:
    return (gamedata.default_roster() / "DATA").is_file()


def opens(slot: Path) -> bool:
    """A roster database, and not an encrypted download."""
    try:
        return peek(slot) == b"DB"
    except (OSError, ValueError, IndexError, struct.error):
        return False


def game_label(slot: str) -> str:
    """What the game's custom roster list shows: "Custom Roster N", N = slot number + 1, built as "%s %d" from no stored
    field (tested in-game). A custom name is not possible for RosterCustom slots
    (only online roster kinds show FileDisplayName): our names are manager-only."""
    m = re.fullmatch(r"RosterCustom(\d+)", slot)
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
        self._load(self.sd.dec)

    def _load(self, dec: bytes) -> None:
        self.db = T.TDB(dec)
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

    def teams_of(self, p: RPlayer) -> set[int]:
        """The numbers of all teams the player is on."""
        if not hasattr(self, "_mem"):
            u, c = self.db.table("ulGe"), self.db.table("caBZ")
            self._entries = {c.get(i, "qEfv"): c.get(i, "qFky") for i in range(c.cur_records)}
            self._mem: dict[int, list[int]] = {}
            for i in range(u.cur_records):
                pid = self._entries.get(u.get(i, "TWSX"))
                if pid is not None:
                    self._mem.setdefault(pid, []).append(u.get(i, "BSXd"))
        return set(self._mem.get(p.pid, []))

    def memberships(self, p: RPlayer) -> list[dict]:
        """Every team row of the player: [{team, name, league, category, primary}] (ttOk by index; a player can be on
        a club, a national team, all-star and alumni teams at once)."""
        self.teams_of(p)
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
                            "stored": v, "value": t.text(row, code) if isinstance(v, str) else v + lo, "lo": f["lo"], "hi": f["hi"],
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
        return read_param(self.slot)["title"]

    # writing ---------------------------------------------------------
    def build_db(self, changes: dict[int, dict], ops: list[dict] = ()) -> bytes:
        """changes: {pid: {code: value}} (rating codes, AMoQ, feBm) -> a new database: ratings set, overall and the
        categories recalculated, potential set; then `ops` in order (nhl27core.rostermoves, VERIFIED loading in-game):
        {"op": "move", "pid", "dst" (team number), "swap" (pid or None)} and {"op": "create", "first",
        "last", "template" (pid), "team" (team number or None = free agent)}; national teams: "join" and "leave"
        (rosterbatch); every TDB checksum recomputed. Refused
        when the moves leave a consistency problem the source roster did not have."""
        return self._build(changes, ops)[0]

    def _build(self, changes, ops=(), failed: list | None = None) -> tuple[bytes, list[dict]]:
        """(the new database, the operations in the order done). failed: leave impossible operations and sheet fields out and
        add them here, as (operation, None, reason) and (player id, key, reason)."""
        buf, ops = bytearray(self.sd.dec), list(ops)
        sheet = self._write_fields(buf, changes)
        T.fix_crcs(buf)
        if ops or sheet:
            before, base, done, k, lost = set(RM.check(buf)), bytes(buf), [], 0, []
            while k < len(ops):
                if ops[k].get("swap") is not None:
                    self._swap(buf, ops[k])
                    done.append(ops[k])
                    k += 1
                    continue
                n = next((i for i in range(k, len(ops)) if ops[i].get("swap") is not None), len(ops))
                done += RB.apply(buf, ops[k:n], None if failed is None else lost)
                k = n
            new = {o["newPid"]: o["fields"] for o in done if o.get("fields")}
            if new:                                       # created players get their own values on top of the template's
                T.fix_crcs(buf)
                v = copy.copy(self)
                v.__dict__ = {k: x for k, x in self.__dict__.items() if not k.startswith("_")}
                v._load(bytes(buf))
                sheet.update(v._write_fields(buf, new))
            bad = None if failed is None else []
            RB.identity(buf, sheet, bad)
            T.fix_crcs(buf)
            if failed is not None:
                failed += [(o, None, why) for o, why in lost] + [(pid, what, why) for pid, what, why in bad]
            ops = done
            wrong = sorted(set(RM.check(buf)) - before) + RM.check_all(buf, base)
            if wrong:
                raise ValueError("the roster would not be consistent: " + "; ".join(wrong[:3]))
        return bytes(buf), ops

    def _write_fields(self, buf: bytearray, changes: dict[int, dict]) -> dict[int, dict]:
        """Write the values that live in the player's own records -> what the team sheets need as well (rosterbatch.identity)."""
        sheet: dict[int, dict] = {}
        for pid, ch in changes.items():
            p = self.by_pid[pid]
            t = self.table(p)
            ins = set(R.inputs(p.kind))
            special = {SHEET_KEYS[name]: _stored(k, v) for k, v in ch.items() if (name := sheet_name(k))}
            if "rights" in special:
                special["rights"] -= 1                    # stored: team number + 1
            ptype = special.get("type", p.ptype)
            if special:
                self._check_sheet(p, special, ptype)
                sheet[pid] = special
            generic = {k: v for k, v in ch.items() if "." in k and not sheet_name(k)}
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
            if rat or "type" in special:
                res = R.compute(p.kind, ptype, {**self.ratings(p), **rat})
                out["FLFh"] = res["FLFh"]
                for c in R.composites(p.kind):
                    out[c] = res[c]
            if "type" in special:
                out["sFgQ"] = ptype
            start = t.records_start + p.row * t.rec_bytes
            for k, v in out.items():
                f = t.f[k]
                T.set_bits(buf, start, t.rec_bytes, f["bit"], f["bits"], v)
        return sheet

    def _check_sheet(self, p: RPlayer, special: dict, ptype: int) -> None:
        pos = special.get("position")
        if pos is None and "positionprimary" in special or pos is not None and (pos not in POS or (pos == 4) != (p.kind == "goalie")):
            raise ValueError(f"{p.name}: no such position")
        group = p.group if pos is None else "G" if pos == 4 else "D" if pos == 3 else "F"
        if ("type" in special or pos is not None) and ptype not in TYPES[group]:
            raise ValueError(f"{p.name}: the type does not go with the position")
        if not 1 <= special.get("jersey", 1) <= 99:
            raise ValueError(f"{p.name}: jersey number outside 1-99")
        if not -1 <= special.get("rights", -1) < 32:
            raise ValueError(f"{p.name}: no such NHL club")

    def _swap(self, buf: bytearray, op: dict) -> None:
        if not tested_path(RM.player_team(buf, op["pid"]), op["dst"]):
            # any other club: the all-leagues move; it moves the primary club itself
            rows = RM.memberships(buf, op["pid"])
            if op["dst"] in {x["team"] for x in rows}:
                raise ValueError(f"{self.by_pid[op['pid']].name} is on that team already")
            RM.move_any(buf, op["pid"], op["dst"], src_team=RM.club(rows), swap_with=op["swap"])
            return
        src = RM.player_team(buf, op["pid"])
        RM.move(buf, op["pid"], op["dst"], swap_with=op["swap"])
        # the all-leagues move also moves the primary club cPbu.team (index + 1) when the club he left was his primary;
        # the NHL / AHL move does not, so set it here for both
        _follow_primary(buf, op["pid"], src, op["dst"])
        _follow_primary(buf, op["swap"], op["dst"], src)

    def _shell(self) -> SlotData:
        """The slot whose wrapping a new custom roster gets: its own; the default roster's when this one is a download (the
        game gives every kind of slot its own version number) or lacks a key the game's roster list needs."""
        if self.slot.name.startswith("RosterCustom") and all(k in self.meta for k in META_KEYS):
            return self.sd
        if not has_default():
            raise ValueError("this roster can't be saved without the game's default roster, and that could not be read")
        return read_slot(gamedata.default_roster())

    def write_new(self, out: Path, title: str, changes: dict[int, dict], ops: list[dict] = (), when=None,
                  jerseys=((), ()), cells=None, menus=None, built=((), ()), logos=None) -> None:
        """Write a NEW slot folder `out` (RosterCustom<n>, must not exist): the edited database, the name in param.bin
        (title + subtitle: the PS save list and the manager show it) and the metadata's FileDisplayName. The game's own
        roster list shows only "Custom Roster N" (game_label). when: the date it gets (default: now); jerseys, cells, menus, built, logos: see save_new."""
        from . import jerseybuild, jerseylogos, jerseyunlock, rostertables
        dec = self.build_db(changes, ops)
        if any(jerseys):
            dec = jerseyunlock.apply(dec, *jerseys)
        if any(built):
            dec = jerseybuild.apply(dec, *built)
        for team, order in (menus or {}).items():
            dec = rostertables.arrange(dec, team, order)
        if logos:
            dec = jerseylogos.apply(dec, logos)
        self.write_dec(out, title, rostertables.cells(dec, cells) if cells else dec, when)

    def write_dec(self, out: Path, title: str, dec: bytes, when=None) -> None:
        """Write a NEW slot folder `out` holding the database `dec` (built from this roster: same size and tables), with
        the metadata of `_shell` (FileDisplayName = title) and param.bin (title + subtitle)."""
        if not T.crcs_ok(dec):
            raise ValueError("checksums do not verify after the edit")
        sd = self._shell()
        raw = sd.vfile("__SaveLoadMetaData")
        if raw and title:
            sd = _with_vfile(sd, "__SaveLoadMetaData", _display_name(raw, title, when or datetime.datetime.now()))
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
                "jersey": "SET BY A MOVE (THE NUMBER MUST BE FREE ON THE TEAM)", "overall": "CALCULATED BY THE GAME",
                "c_overall": "CALCULATED BY THE GAME"}


# fields that are on the team sheets as well, or follow from something else: written by rosterbatch.identity
SHEET_KEYS = {"position": "position", "positionprimary": "positionprimary", "jersey": "jersey", "proteam": "rights", "playertype": "type"}
TYPES = {"F": range(5, 11), "D": range(1, 5), "G": range(0, 3)}


def code_of(tn: str, name: str) -> str | None:
    """The stored code of a field by its name."""
    return next((c for c, f in _world()["fields"].get(tn, {}).items() if f["name"] == name), None)


def sheet_name(key: str) -> str:
    """"position" ... of SHEET_KEYS for an edit key "table.code", else ""."""
    tn, _, code = key.partition(".")
    if code == "sFgQ":
        return "playertype"
    f = _world()["fields"].get(tn, {}).get(code) if tn == "cPbu" else None
    return f["name"] if f and f["name"] in SHEET_KEYS else ""


def _stored(key: str, value: int) -> int:
    tn, code = key.split(".", 1)
    return int(value) - _num((_world()["fields"].get(tn, {}).get(code) or {}).get("lo"))


def locked_reason(kind: str, tn: str, code: str, name: str) -> str:
    if code == "zIBw" or name in LOCKED_NAMES:
        return LOCKED_NAMES.get(name, "THE PLAYER'S ID")
    if tn in ("yvSd", "yuHm"):
        if code == "FLFh" or code in R.composites(kind):
            return "CALCULATED FROM THE RATINGS"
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


_WORLD = None


def _world() -> dict:
    """roster_world.json of the game data: teams (name, league, category), leagues, player fields."""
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


def _name_entry(home_root: Path, slot: str, h: str) -> dict | None:
    """What manager_names knows of `slot`, while it holds the database `h`."""
    e = manager_names(home_root).get(slot)
    return e if e and e.get("hash") == h else None


def remember_name(home_root: Path, slot: str, name: str, h: str, before: dict | None = None) -> None:
    """before: {"path": the backup of the roster this one replaced, "entry": what was known of that one} (save_over)."""
    _set_entry(home_root, slot, {"name": name, "hash": h, **({"before": before} if before else {})})


def _set_entry(home_root: Path, slot: str, entry: dict | None) -> None:
    from .store import atomic_write_json
    d = manager_names(home_root)
    d.pop(slot, None)
    if entry:
        d[slot] = entry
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


def save_new(r: Roster, folder, home, name: str, changes: dict[int, dict], ops: list[dict] = (), jerseys=((), ()),
             cells=None, menus=None, built=((), ()), logos=None) -> dict:
    """Write roster `r` with its edits as a NEW custom roster: the next free RosterCustom<n>, never an existing one. Prepared
    in the app's own folder, read back and checked edit by edit, moved into the save folder in one step, checked again.
    Refused while the game that owns the save folder runs (looked at before the work and once more before the move).
    jerseys: (lines to add to jersey menus, lines to take out), see nhl27core.jerseyunlock. cells: {(table, row, field): value} of teams
    and arenas, menus: {team: its jerseys in their new order, after `jerseys` and `built`}, see nhl27core.rostertables.
    built: (jerseys made of the game's parts to add or replace, lines of such to take out), see nhl27core.jerseybuild.
    logos: {(team, jersey): its logo in the scorebug}, see nhl27core.jerseylogos.
    folder / home: store.SaveFolder, store.Home. Returns {"slot", "title", "players"}."""
    from . import store
    _can_save(folder, changes, ops, jerseys, cells, menus, built, logos)
    ops = [dict(o) for o in ops]                                       # writing notes the new players' ids in them
    free = next_free(folder.dir)
    if free is None:
        raise ValueError("no free custom roster slot (RosterCustom0-10 are all used)")
    slot, default_name = free
    title = _title(name or default_name)
    stage = folder.staging("roster")
    try:
        new = _prepared(stage, slot, r, title, changes, ops, jerseys, cells, menus, built, logos)
        content = db_hash(new)
        _closed(folder, "Nothing was written into the save folder")
        live = folder.dir / slot
        if live.exists():
            raise store.SafetyError(f"{slot} appeared meanwhile; nothing written")
        store.move(new, live)
    finally:
        shutil.rmtree(stage, ignore_errors=True)          # empty now, or a refused roster
    if db_hash(live) != content:
        raise store.SafetyError(f"{slot} was written, but reading it back gave something else: delete it in the game")
    remember_name(home.root, slot, title, content)
    return _saved(home, "roster-written", r, slot, title, changes, ops, jerseys, cells, menus, built, logos)


def save_over(r: Roster, folder, home, name: str, changes: dict[int, dict], ops: list[dict] = (), jerseys=((), ()),
              cells=None, menus=None, built=((), ()), logos=None) -> dict:
    """Write custom roster `r` with its edits over itself. Like save_new, and: the roster in the save folder must still be the one
    that was opened; it is copied to the app's backups first and the copy checked; the two change places with a journal
    (store.SaveFolder.recover finishes or takes back a swap that was cut off). name "": it keeps its name. undo_over puts it back."""
    from . import store
    _can_save(folder, changes, ops, jerseys, cells, menus, built, logos)
    ops = [dict(o) for o in ops]                                       # writing notes the new players' ids in them
    slot = r.slot.name
    live = folder.dir / slot
    if not re.fullmatch(store.CUSTOM_ROSTER, slot) or r.slot.resolve() != live.resolve():
        raise ValueError("only a custom roster of this save folder can be saved over")
    if not live.is_dir():
        raise store.SafetyError(f"{game_label(slot)} is gone from the save folder")
    content = store.read_tree(live)
    was = store.tree_hash(content)[0]
    if db_hash(live) != _hash(r.sd.dec):
        raise store.SaveChanged(f"{game_label(slot)} changed since it was opened; open it again")
    entry = _name_entry(home.root, slot, _hash(r.sd.dec))
    title = _title(name or (entry or {}).get("name") or read_param(live)["title"] or game_label(slot))
    stage = folder.staging("roster-over")
    try:
        new = _prepared(stage / "new", slot, r, title, changes, ops, jerseys, cells, menus, built, logos)
        now = db_hash(new)
        _closed(folder, "Nothing was written into the save folder")
        backup = home.make_copy("backups", live, "before-save-over", content=content)
        folder.swap_roster(stage, slot, new, was, {"op": "roster-over", "slot": slot, "backup": backup["path"]})
    finally:
        folder.drop_stage(stage)
    remember_name(home.root, slot, title, now, before={"path": backup["path"], "entry": entry})
    return _saved(home, "roster-written-over", r, slot, title, changes, ops, jerseys, cells, menus, built, logos)


def before_over(home_root: Path, slot: str) -> str:
    """The backup undo_over would put back into `slot`, "" when there is none. Only right while the slot still holds what
    save_over wrote (the caller compares the hash)."""
    path = (manager_names(home_root).get(slot, {}).get("before") or {}).get("path", "")
    return path if path and (Path(path) / "manifest.json").is_file() else ""


def undo_over(folder, home, slot: str) -> dict:
    """Put back the roster that the last save_over replaced, from its checked backup. The roster it takes the place of is backed
    up as well. Refused when the slot no longer holds what save_over wrote. Returns {"slot", "title"}."""
    from . import store
    _closed(folder, "Quit the game first")
    path, live = before_over(home.root, slot), folder.dir / slot
    if not path:
        raise ValueError("there is no roster to put back")
    mine = manager_names(home.root)[slot]
    man = {**json.loads((Path(path) / "manifest.json").read_text(encoding="utf-8")), "path": path}
    if man["slot"] != slot or man["save_dir"] != str(folder.dir.resolve()):
        raise store.SafetyError("that backup belongs to another roster")
    content = store.read_tree(live)
    if db_hash(live) != mine["hash"]:
        raise store.SaveChanged(f"{game_label(slot)} changed since it was saved over; nothing was put back")
    home.verify_copy(man)
    stage = folder.staging("roster-undo")
    try:
        (stage / "new").mkdir()
        new = stage / "new" / slot
        store.write_tree(store.read_tree(Path(path) / slot), new)
        store.verify_tree(new, man["files"])
        now = _hash(Roster(new).sd.dec)                                 # opens: not damaged
        backup = home.make_copy("backups", live, "before-undo", content=content)
        folder.swap_roster(stage, slot, new, store.tree_hash(content)[0], {"op": "roster-undo", "slot": slot, "backup": backup["path"]})
    finally:
        folder.drop_stage(stage)
    entry = mine["before"].get("entry")
    _set_entry(home.root, slot, entry if entry and entry.get("hash") == now else None)
    title = entry["name"] if entry else man.get("title") or game_label(slot)
    home.log({"event": "roster-put-back", "slot": slot, "title": title, "from": path, "backup": backup["path"]})
    return {"slot": slot, "title": title}


def _hash(dec: bytes) -> str:
    return hashlib.sha256(dec).hexdigest()[:16]


def _title(name: str) -> str:
    return name.encode()[:127].decode(errors="ignore")                 # the room param.bin has for it


def _closed(folder, what: str) -> None:
    from . import store
    st = folder.lock()
    if st.blocked:
        raise store.SafetyError(f"{st.text}. {what}")


def _can_save(folder, changes, ops, jerseys, cells, menus, built, logos) -> None:
    if not changes and not ops and not any(jerseys) and not cells and not menus and not any(built) and not logos:
        raise ValueError("nothing to save")
    _closed(folder, "Quit the game first")


def _prepared(where: Path, slot: str, r: Roster, title: str, changes, ops, jerseys, cells, menus, built, logos) -> Path:
    """The edited roster as a slot folder `where`/`slot`, read back and checked edit by edit."""
    from . import jerseybuild, jerseylogos, jerseyunlock, rostertables
    where.mkdir(exist_ok=True)
    new = where / slot
    r.write_new(new, title, changes, ops, jerseys=jerseys, cells=cells, menus=menus, built=built, logos=logos)
    written = Roster(new)
    _verify(written, changes, ops)
    add, out = {*jerseys[0], *((j["team"], jerseybuild.address(j)) for j in built[0])}, {*jerseys[1], *built[1]}
    if add | out and set(jerseyunlock.lines(written.sd.dec)) != set(jerseyunlock.lines(r.sd.dec)) - out | add:
        raise ValueError("verification failed: the jersey menus are not as chosen")
    if any(built) and (bad := jerseybuild.wrong(written.sd.dec, *built)):
        raise ValueError(f"verification failed: jersey {', '.join(bad[:3])}")
    if cells and (bad := rostertables.wrong(written.sd.dec, cells)):
        raise ValueError(f"verification failed: {', '.join(bad[:3])}")
    if any([x["key"] for x in rostertables.menu(written.sd.dec, team)] != list(order) for team, order in (menus or {}).items()):
        raise ValueError("verification failed: a jersey menu is not in the chosen order")
    if logos and (bad := jerseylogos.wrong(written.sd.dec, logos)):
        raise ValueError(f"verification failed: the logo of jersey {', '.join(bad[:3])}")
    return new


def _saved(home, event: str, r: Roster, slot: str, title: str, changes, ops, jerseys, cells, menus, built, logos) -> dict:
    players = len(set(changes) | {o.get("newPid", o.get("pid")) for o in ops})
    home.log({"event": event, "slot": slot, "title": title, "from": r.slot.name, "players": len(changes),
              "fields": sum(len(v) for v in changes.values()), "moves": sum(o["op"] == "move" for o in ops),
              "created": sum(o["op"] == "create" for o in ops), "squads": sum(o["op"] in ("join", "leave") for o in ops), "jerseys": len(jerseys[0]), "jerseysOut": len(jerseys[1]),
              "cells": len(cells or ()), "menus": len(menus or ()),
              "built": len(built[0]), "builtOut": len(built[1]), "logos": len(logos or ())})
    return {"slot": slot, "title": title, "players": players}


def _verify(r: Roster, changes: dict[int, dict], ops: list[dict]) -> None:
    """Every edit and every move is in the roster just written."""
    for pid, ch in [*changes.items(), *((o["newPid"], o["fields"]) for o in ops if o.get("fields"))]:
        p = r.by_pid[pid]
        got = {**r.ratings(p), **dict(zip((TIER, CONF), r.potential(p) or (None, None)))}
        if any("." in k for k in ch):
            got.update({f"{f['table']}.{f['code']}": f["value"] for f in r.field_rows(p)})
        if any(got.get(k) != v for k, v in ch.items()):
            raise ValueError(f"verification failed for {p.name}")
    want, squads = {}, {}                                 # player -> the team the last move put them on (None: no team)
    for o in ops:
        if o["op"] in ("join", "leave"):
            squads[o["pid"], o["dst"] if o["op"] == "join" else o["src"]] = o["op"] == "join"
            if o.get("out") is not None:
                squads[o["out"], o["dst"]] = False
            continue
        want[o.get("newPid", o.get("pid"))] = o["dst"] if o["op"] == "move" else o.get("team")
        if o.get("swap") is not None:
            want.pop(o["swap"], None)
    for pid, team in want.items():
        p = r.by_pid.get(pid)
        if p is None or team is not None and team not in {m["team"] for m in r.memberships(p)}:
            raise ValueError(f"verification failed: {p.name if p else pid} is not where the edit put them")
    for (pid, team), on in squads.items():
        if (team in {m["team"] for m in r.memberships(r.by_pid[pid])}) != on:
            raise ValueError(f"verification failed: {r.by_pid[pid].name} is not where the edit put them")
