"""Franchise slots (BeAGM<n>): native player records, teams, team colours, edits.

Player chunk 0xa086f262: u32 section_len, u32 count, then records (skater 964 B, goalie 896 B; goalie when the
position byte +0x1ac == 4). Each rating is one byte, kept in two current copies (edited together), plus a projected
copy (left alone). Overall is stored in 3 places, the categories once.
"""
from __future__ import annotations

import datetime
import json
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import ratings as R
from .container import SlotData, build_chunk_store, read_chunks, read_param, read_slot, write_slot
from .tdb import TDB

PLAYER_CHUNK = 0xA086F262
TDB_CHUNK = 0x423A2DAC
SKATER_BYTES, GOALIE_BYTES = 964, 896
POS = {0: "C", 1: "LW", 2: "RW", 3: "D", 4: "G"}

# ---- rating map of the player records (A1/A2 current copies, AP projected; B = skater-only, G = goalie-only)
A1 = {0x1be: "oskO", 0x1bf: "pyYq", 0x1c0: "seUB", 0x1c1: "kIjD", 0x1c3: "FLFh", 0x1c4: "oRUd", 0x1c5: "fRaZ",
      0x1c7: "bEdA"}
_LAY9 = ["oskO", "pyYq", "seUB", "kIjD", "FLFh", "oRUd", "fRaZ", None, "bEdA"]
AP = {0x1c8 + i: k for i, k in enumerate(_LAY9) if k}
A2 = {0x1e9 + i: k for i, k in enumerate(_LAY9) if k}
_B_ORDER = ["ckxF", "YqOX", "oisw", "OTvp", "iCvN", "ShqX", "KrwV", "gUBy", "ujcW", "VlLd", "YqXz",
            "zRrS", "KQBB", "DCvJ", "TUty", "POYr", "ObeE", "Hvje"]
B1 = {0x21a + i: k for i, k in enumerate(_B_ORDER)}
BP = {0x22c + i: k for i, k in enumerate(_B_ORDER)}
B2 = {0x269 + i: k for i, k in enumerate(_B_ORDER)}
SC = {0x28b: "fzEr", 0x28c: "hmtT", 0x28d: "iRWs", 0x28e: "LERV", 0x28f: "uvqy", 0x290: "iGzh"}
_G_ORDER = ["nMNR", "Nhuq", None, "DTrq", "ejux", None, "UqhP", "fdgB", "LMNx", "SiKH", "oLxj", "vcIl", "mshm", "miXH"]
G1 = {0x21a + i: k for i, k in enumerate(_G_ORDER) if k}
_G_LAY13 = ["nMNR", "Nhuq", None, "DTrq", "ejux", "UqhP", "fdgB", "LMNx", "SiKH", "oLxj", "vcIl", "mshm", "miXH"]
GP = {0x229 + i: k for i, k in enumerate(_G_LAY13) if k}
G2 = {0x250 + i: k for i, k in enumerate(_G_LAY13) if k}
GC = {0x25d: "IJhd", 0x25e: "FSSN", 0x25f: "eBkv"}           # +0x260 (zLRN) is not recalculated
CUR = {"skater": [A1, A2, B1, B2], "goalie": [A1, A2, G1, G2]}
COMP = {"skater": SC, "goalie": GC}
OVR = [0x1c3, 0x1ed, 0x212]
PROJ_OVR = 0x1cc
POT_TIER, POT_ACC = 0x1d5, 0x1d2          # potential label (tier 0-9) and its confidence (accuracy 0-5)
CEILING = 0x1cf                           # stored potential ceiling (projection.ceiling_for, players aged <= 26)
# draft keys next to rating codes in an apply() change set (projection editing)
TARGET_KEY, TIER_KEY, ACC_KEY = "@target", "@tier", "@acc"
EXTRA_KEYS = (TARGET_KEY, TIER_KEY, ACC_KEY)
TYPE_OFFSET = 0x1df
JERSEY = 0x176
PLAYER_ID = 0x8c        # u16 player id: what rgQY.TWSX and sDbJ.playerindex refer to. Equals the record position only
                        # until players retire (first offseason)

# offsets an edit of a rating may touch: every current copy of that rating
RATING_OFFSETS = {kind: {} for kind in CUR}
for _kind, _maps in CUR.items():
    for _mp in _maps:
        for _o, _k in _mp.items():
            if _k != "FLFh":
                RATING_OFFSETS[_kind].setdefault(_k, []).append(_o)
DERIVED_OFFSETS = {kind: set(OVR) | set(COMP[kind]) for kind in CUR}

# The three rating sets of a record (measured):
#   LIVE  (A1 +0x1be.., B1/G1 +0x21a..)  what overall +0x1c3/+0x212 and the categories follow
#   START (A2 +0x1e9.., B2 +0x269.., G2 +0x250..)  the season-start copy, own overall at +0x1ed
#   PROJ  (AP +0x1c8.., BP +0x22c.., GP +0x229..)  the season's projection, own overall at +0x1cc
# In-season the game sets LIVE = START + floor(f x (PROJ - START)) + a per-rating modifier.
LIVE_MAPS = {"skater": [A1, B1], "goalie": [A1, G1]}
START_MAPS = {"skater": [A2, B2], "goalie": [A2, G2]}
PROJ_MAPS = {"skater": [AP, BP], "goalie": [AP, GP]}
LIVE_OVR, START_OVR = [0x1c3, 0x212], 0x1ed


def _offsets(maps):
    return {k: o for mp in maps for o, k in mp.items() if k != "FLFh"}


LIVE_OFF = {kind: _offsets(m) for kind, m in LIVE_MAPS.items()}
START_OFF = {kind: _offsets(m) for kind, m in START_MAPS.items()}
PROJ_OFF = {kind: _offsets(m) for kind, m in PROJ_MAPS.items()}
# edit modes: "current" = live + season-start set to the value (proven in-game; refuses records whose
# live and season-start copies differ); "progression" = live set to the value, season-start and projected copies
# moved by the same amount (keeps the game's in-season progress; NOT yet tested in-game)
EDIT_MODES = ("current", "progression")


def rating_part(ch: dict) -> dict:
    """The rating codes of one player's change set (without the projection keys)."""
    return {k: v for k, v in ch.items() if not k.startswith("@")}

# sbGR team table: colour fields chosen from the data of all 32 NHL clubs. EooX holds each club's
# main colour (TOR/TBL blue, DET/WSH/CAR red, DAL green, BOS/NSH gold, MTL C4122F) and SkQw the second one
# (TOR/TBL/DET white, BOS/CAR black, DAL silver, VAN green, MTL 083A81). fBBt/kdmd hold a near copy of the main
# colour and vXRF a near copy of the second. Not yet confirmed in-game.
PRIMARY_FIELD, SECONDARY_FIELD = "EooX", "SkQw"
ALT_PRIMARY_FIELD, ALT_SECONDARY_FIELD = "fBBt", "vXRF"
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], start=1)}


@dataclass
class Team:
    row: int
    name: str
    abbr: str
    city: str
    league: str             # NHL / AHL / other
    primary: int            # 0xRRGGBB
    secondary: int
    alt_primary: int
    alt_secondary: int

    @property
    def full_name(self) -> str:
        """The name the game shows: a club made in-game (expansion) stores city "$BURNABY" + name "NHL 33" and the
        save's TeamFullName says "Burnaby NHL 33"; the built-in clubs' names already hold the city."""
        if self.city.startswith("$"):
            return f"{self.city[1:].title()} {self.name}".strip()
        return self.name

    def as_dict(self):
        return {"row": self.row, "name": self.name, "abbr": self.abbr, "city": self.city, "league": self.league,
                "primary": f"#{self.primary:06X}", "secondary": f"#{self.secondary:06X}"}


@dataclass
class Player:
    rec: int                # record index in the player chunk (the key of every edit)
    off: int
    size: int
    kind: str               # skater / goalie
    first: str
    last: str
    pos: str
    ptype: int
    born: datetime.date | None
    jersey: int
    pid: int = -1
    team_row: int | None = None
    team: str = ""
    league: str = ""        # NHL / AHL / other / "" (no club)
    extra: dict = field(default_factory=dict)

    @property
    def name(self):
        return f"{self.first} {self.last}"

    def age(self, on: datetime.date) -> int | None:
        if not self.born:
            return None
        return on.year - self.born.year - ((on.month, on.day) < (self.born.month, self.born.day))

    def type_name(self):
        return R.type_name(self.kind, self.ptype)

    def identity(self):
        return {"first": self.first, "last": self.last, "born": self.born.isoformat() if self.born else "",
                "kind": self.kind}


def parse_date(text: str) -> datetime.date | None:
    m = re.match(r"\s*([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", text or "")
    if not m or m.group(1).lower() not in MONTHS:
        return None
    try:
        return datetime.date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    except ValueError:
        return None


class FranchiseSave:
    """One franchise slot, read-only until apply() + build()."""

    def __init__(self, slot: Path, sd: SlotData | None = None):
        self.slot = Path(slot)
        self.sd = sd or read_slot(self.slot)
        self.dec = self.sd.dec
        self.chunks, _ = read_chunks(self.dec)
        self.param = read_param(self.slot)
        self.meta = self._meta()
        self.date = parse_date(self.param.get("detail", "")) or self._season_date()
        self._index()

    def _index(self):
        """Players, teams and the TDB from self.chunks."""
        self.pc = next(c for c in self.chunks if c["id"] == PLAYER_CHUNK)
        self.orig_body = self.pc["body"]
        self.body = bytearray(self.orig_body)
        self.db = TDB(next(c for c in self.chunks if c["id"] == TDB_CHUNK)["body"])
        self.teams = self._team_table()
        team_of = self._roster_map()
        self.players: list[Player] = []
        _, count = struct.unpack_from("<II", self.orig_body, 0)
        p = 8
        for i in range(count):
            b = self.orig_body
            goalie = b[p + 0x1ac] == 4
            n = GOALIE_BYTES if goalie else SKATER_BYTES
            rec = b[p:p + n]
            first = rec[0x28:0x41].split(b"\0")[0].decode("utf-8", "replace")
            last = rec[0x41:0x5a].split(b"\0")[0].decode("utf-8", "replace")
            try:
                born = datetime.date(1900 + rec[0x135], rec[0x133] + 1, rec[0x132] + 1)
            except ValueError:
                born = None
            pl = Player(i, p, n, "goalie" if goalie else "skater", first, last, POS.get(rec[0x1ac], "?"),
                        rec[TYPE_OFFSET], born, rec[JERSEY], struct.unpack_from("<H", rec, PLAYER_ID)[0])
            row = team_of.get(pl.pid)
            if row is not None and row < len(self.teams):
                t = self.teams[row]
                pl.team_row, pl.team, pl.league = row, t.name, t.league
            self.players.append(pl)
            p += n
        if p > len(self.orig_body):
            raise ValueError("player chunk shorter than its records")
        self.by_rec = {pl.rec: pl for pl in self.players}

    # ---------------------------------------------------------------- metadata and teams
    def _meta(self) -> dict:
        raw = self.sd.vfile("__SaveLoadMetaData")
        if not raw:
            return {}
        try:
            plen = struct.unpack_from("<Q", raw, 0)[0]
            return json.loads(raw[16:16 + plen].split(b"\0")[0].decode("utf-8", "replace"))
        except (ValueError, struct.error):
            return {}

    def _season_date(self):
        v = str(self.meta.get("SeasonYear", ""))
        try:
            return datetime.date(int(v[:4]), int(v[4:6]), int(v[6:8]))
        except ValueError:
            return None

    def _team_table(self) -> list[Team]:
        """sbGR rows. The NHL clubs are the first N rows, N = the GM table's rows (xLuM: 32, or 33 after an expansion,
        which the game INSERTS at row 32 with jjMx 16 and shifts every row after it). AHL = the jjMx 1 rows and the
        NHL clubs' affiliates (TxsC - 1; an expansion club's own affiliate also has jjMx 16). Everything else
        (All-Star teams, which have jjMx 0 too, juniors, Europe) is "other"."""
        s = self.db.table("sbGR")
        n = s.cur_records
        jj = [s.get(i, "jjMx") for i in range(n)] if "jjMx" in s.f else [0 if i < 32 else 1 if i < 64 else 9
                                                                          for i in range(n)]
        try:
            n_nhl = self.db.table("xLuM").cur_records
        except (KeyError, ValueError):
            n_nhl = 32
        if not all(jj[i] in (0, 16) for i in range(min(n_nhl, n))):
            n_nhl = next((i for i in range(n) if jj[i] not in (0, 16)), n)
        ahl = {i for i in range(n) if jj[i] == 1}
        if "TxsC" in s.f:
            ahl |= {s.get(i, "TxsC") - 1 for i in range(min(n_nhl, n)) if 0 < s.get(i, "TxsC") <= n}
        out = []
        for i in range(n):
            league = "NHL" if i < n_nhl else "AHL" if i in ahl else "other"
            out.append(Team(i, s.text(i, "nHXc"), s.text(i, "nnsx"), s.text(i, "DQhb"), league,
                            s.get(i, PRIMARY_FIELD), s.get(i, SECONDARY_FIELD),
                            s.get(i, ALT_PRIMARY_FIELD), s.get(i, ALT_SECONDARY_FIELD)))
        return out

    def _roster_map(self) -> dict:
        """player id (record +0x8c) -> team row (rgQY: team, player id, key = team x 40 + slot; stale rows skipped)."""
        r = self.db.table("rgQY")
        out = {}
        for i in range(r.cur_records):
            key, team = r.get(i, "XWot"), r.get(i, "BSXd")
            if key // 40 == team:
                out[r.get(i, "TWSX")] = team
        return out

    def controlled_team(self) -> Team | None:
        """The player's club: the save's TeamFullName, which for a club made in-game is city + name ("Burnaby NHL 33");
        else the one NHL club whose GM (xLuM PedH, row = club row) is the save's UserName."""
        name = self.meta.get("TeamFullName", "")
        hit = next((t for t in self.teams if t.name == name), None) or \
            next((t for t in self.teams if t.full_name.casefold() == name.casefold() and name), None)
        if hit:
            return hit
        user = self.meta.get("UserName", "").casefold()
        try:
            x = self.db.table("xLuM")
            rows = [i for i in range(x.cur_records) if user and x.text(i, "PedH").casefold() == user]
        except (KeyError, ValueError):
            rows = []
        return self.teams[rows[0]] if len(rows) == 1 and rows[0] < len(self.teams) else None

    @property
    def title(self):
        return self.param.get("title", "")

    @property
    def gm(self):
        return self.meta.get("UserName", "")

    # ---------------------------------------------------------------- ratings
    def rec_bytes(self, p: Player, original: bool = False) -> bytes:
        b = self.orig_body if original else self.body
        return bytes(b[p.off:p.off + p.size])

    def get_ratings(self, p: Player, original: bool = False) -> dict:
        rec = self.rec_bytes(p, original)
        maps = CUR[p.kind]
        return {k: rec[o] for o, k in {**maps[0], **maps[2]}.items() if k != "FLFh"}

    def stored(self, p: Player, original: bool = False) -> dict:
        rec = self.rec_bytes(p, original)
        out = {k: rec[o] for o, k in COMP[p.kind].items()}
        out["FLFh"] = rec[0x1c3]
        return out

    def projected_overall(self, p: Player) -> int:
        return self.orig_body[p.off + PROJ_OVR]

    def calc(self, p: Player, ratings: dict | None = None) -> dict:
        return R.compute(p.kind, p.ptype, ratings if ratings is not None else self.get_ratings(p))

    def check(self, p: Player, original: bool = False) -> str | None:
        """None when the record is consistent: both current copies equal, stored overall (3 places) and categories
        equal the formula. Otherwise the reason."""
        rec = self.rec_bytes(p, original)
        maps = CUR[p.kind]
        for a, b in ((maps[0], maps[1]), (maps[2], maps[3])):
            ra, rb = {k: o for o, k in a.items()}, {k: o for o, k in b.items()}
            if any(rec[ra[k]] != rec[rb[k]] for k in ra):
                return "its two current rating copies differ"
        if p.kind == "skater" and p.ptype not in R.PARAMS:
            return f"unknown player type {p.ptype}"
        res = self.calc(p, self.get_ratings(p, original))
        if any(rec[o] != res["FLFh"] for o in OVR) or any(rec[o] != res[k] for o, k in COMP[p.kind].items()):
            return "its stored overall/categories do not match the formula"
        return None

    def copy_ratings(self, p: Player, which: str, original: bool = False) -> dict:
        """'live', 'start' or 'proj' rating set of a record."""
        rec = self.rec_bytes(p, original)
        off = {"live": LIVE_OFF, "start": START_OFF, "proj": PROJ_OFF}[which][p.kind]
        return {k: rec[o] for k, o in off.items()}

    def split(self, p: Player, original: bool = False) -> bool:
        """True when the game has moved the live ratings away from the season-start copy (in-season progression)."""
        return self.copy_ratings(p, "live", original) != self.copy_ratings(p, "start", original)

    def check_progression(self, p: Player, original: bool = False) -> str | None:
        """Consistency for a record mid-season: the live copy matches its overall (+0x1c3, +0x212) and categories,
        and the season-start copy matches its own overall (+0x1ed). The two copies may differ."""
        if p.kind == "skater" and p.ptype not in R.PARAMS:
            return f"unknown player type {p.ptype}"
        rec = self.rec_bytes(p, original)
        res = self.calc(p, self.copy_ratings(p, "live", original))
        if any(rec[o] != res["FLFh"] for o in LIVE_OVR) or any(rec[o] != res[k] for o, k in COMP[p.kind].items()):
            return "its stored overall/categories do not match the formula on the live ratings"
        if rec[START_OVR] != self.calc(p, self.copy_ratings(p, "start", original))["FLFh"]:
            return "its season-start overall does not match the formula"
        return None

    def check_mode(self, p: Player, mode: str, original: bool = False) -> str | None:
        return self.check(p, original) if mode == "current" else self.check_progression(p, original)

    def apply(self, changes: dict, mode: str = "current") -> None:
        """changes: {rec: {code: value}} (value = the live rating wanted). mode "current": both current copies set to
        the value. mode "progression": live set to the value, season-start and projected copies moved by the same
        amount (clamped 0-99). Overall and categories recalculated; season-start and projected overall too.
        Then, in either mode, the projection keys: "@target" = projected overall wanted (solved over the player's
        projected copy as it is after the rating edits, projection.solve_target; refused if it can't be reached),
        "@tier" / "@acc" = potential label and confidence bytes. Those don't touch live or season-start ratings, so
        they don't need the record's current copies to agree."""
        if mode not in EDIT_MODES:
            raise ValueError(f"unknown edit mode {mode!r}")
        ratings = {rec: r for rec, r in ((rec, rating_part(ch)) for rec, ch in changes.items()) if r}
        if mode == "progression":
            self._apply_progression(ratings)
        else:
            self._apply_current(ratings)
        self._apply_projection(changes)
        for rec, ch in changes.items():
            p = self.by_rec[rec]
            how = self.ceiling_case(p, ch, mode)
            if how == "rule":
                self.body[p.off + CEILING] = self.ceiling_now(p)
            elif how == "lift":
                self.body[p.off + CEILING] = max(self.orig_body[p.off + CEILING], self.body[p.off + PROJ_OVR])

    def _apply_current(self, changes: dict) -> None:
        for rec, ch in changes.items():
            p = self.by_rec[rec]
            problem = self.check(p)
            if problem:
                raise ValueError(f"{p.name} (record {rec}): {problem}; not editing this save")
            for code, v in ch.items():
                if code not in RATING_OFFSETS[p.kind]:
                    raise ValueError(f"{p.name}: {code} is not a {p.kind} rating")
                if not (isinstance(v, int) and 0 <= v <= 99):
                    raise ValueError(f"{p.name}: {code} = {v!r} is not 0-99")
                for o in RATING_OFFSETS[p.kind][code]:
                    self.body[p.off + o] = v
            res = self.calc(p)
            for o in OVR:
                self.body[p.off + o] = res["FLFh"]
            for o, k in COMP[p.kind].items():
                self.body[p.off + o] = res[k]
            if self.check(p) is not None:
                raise AssertionError(f"{p.name}: record inconsistent after editing")

    def _apply_progression(self, changes: dict) -> None:
        for rec, ch in changes.items():
            p = self.by_rec[rec]
            problem = self.check_progression(p)
            if problem:
                raise ValueError(f"{p.name} (record {rec}): {problem}; not editing this save")
            proj_ok = self.body[p.off + PROJ_OVR] == self.calc(p, self.copy_ratings(p, "proj"))["FLFh"]
            for code, v in ch.items():
                if code not in LIVE_OFF[p.kind]:
                    raise ValueError(f"{p.name}: {code} is not a {p.kind} rating")
                if not (isinstance(v, int) and 0 <= v <= 99):
                    raise ValueError(f"{p.name}: {code} = {v!r} is not 0-99")
                lo = p.off + LIVE_OFF[p.kind][code]
                d = v - self.body[lo]
                self.body[lo] = v
                for off in (START_OFF, PROJ_OFF):
                    o = p.off + off[p.kind][code]
                    self.body[o] = max(0, min(99, self.body[o] + d))
            res = self.calc(p, self.copy_ratings(p, "live"))
            for o in LIVE_OVR:
                self.body[p.off + o] = res["FLFh"]
            for o, k in COMP[p.kind].items():
                self.body[p.off + o] = res[k]
            self.body[p.off + START_OVR] = self.calc(p, self.copy_ratings(p, "start"))["FLFh"]
            if proj_ok:
                self.body[p.off + PROJ_OVR] = self.calc(p, self.copy_ratings(p, "proj"))["FLFh"]
            if self.check_progression(p) is not None:
                raise AssertionError(f"{p.name}: record inconsistent after editing")

    def _apply_projection(self, changes: dict) -> None:
        """The projection keys of apply(): growth target first (against the body as the rating edits left it),
        then the potential label and confidence."""
        from .projection import solve_target                    # projection imports frontoffice imports us
        for rec, ch in changes.items():
            if not any(k in ch for k in EXTRA_KEYS):
                continue
            p = self.by_rec[rec]
            if TARGET_KEY in ch:
                t = ch[TARGET_KEY]
                if not (isinstance(t, int) and 0 <= t <= 99):
                    raise ValueError(f"{p.name}: growth target {t!r} is not 0-99")
                res = solve_target(p.kind, p.ptype, self.copy_ratings(p, "proj"), t)
                if not res["reached"]:
                    raise ValueError(f"{p.name}: a projected overall of {t} can't be reached "
                                     f"(closest {res['overall']}); not editing this save")
                for code, (_, new) in res["changes"].items():
                    self.body[p.off + PROJ_OFF[p.kind][code]] = new
                self.body[p.off + PROJ_OVR] = self.calc(p, self.copy_ratings(p, "proj"))["FLFh"]
            for key, off, top in ((TIER_KEY, POT_TIER, 9), (ACC_KEY, POT_ACC, 5)):
                if key in ch:
                    v = ch[key]
                    if not (isinstance(v, int) and 0 <= v <= top):
                        raise ValueError(f"{p.name}: {key[1:]} {v!r} is not 0-{top}")
                    self.body[p.off + off] = v

    def ceiling_applies(self, p: Player) -> bool:
        """The game keeps +0x1cf = projection.ceiling_for(tier, confidence, projected overall) for players aged <= 26
        (3,116/3,136 on 2027-07-07, 3,311/3,313 at the 2026 season start) and recomputes it at
        the rollover. A projection edit rewrites it for those players so the save stays consistent until then."""
        from .projection import CEILING_MAX_AGE
        age = p.age(self.date) if self.date else None
        return age is not None and age <= CEILING_MAX_AGE

    def ceiling_case(self, p: Player, ch: dict, mode: str) -> str | None:
        """How apply() treats +0x1cf for this change set: "rule" =
        a new potential label or confidence sets it by projection.ceiling_for; "lift" = a growth target or a
        keep-progress rating edit only raises it to the new projected overall when that passes it (the game keeps
        ceiling >= projected, and some ceilings sit below their band on purpose after a rollover); None = untouched
        (players 27+, or nothing that moves the projection)."""
        if not self.ceiling_applies(p):
            return None
        if TIER_KEY in ch or ACC_KEY in ch:
            return "rule"
        if TARGET_KEY in ch or (mode == "progression" and rating_part(ch)):
            return "lift"
        return None

    def ceiling_now(self, p: Player, original: bool = False) -> int:
        """The ceiling the rule gives for the record's current tier, confidence and stored projected overall."""
        from .projection import ceiling_for
        body = self.orig_body if original else self.body
        return ceiling_for(body[p.off + POT_TIER], body[p.off + POT_ACC], body[p.off + PROJ_OVR])

    def projection_preview(self, p: Player, ratings: dict, mode: str, target: int | None = None,
                           tier: int | None = None, acc: int | None = None) -> dict:
        """What apply() would leave in this player's projected copy, without writing: the rating edits' deltas
        (keep-progress mode only), then the growth target solved over that. Returns {"auto": projected overall after
        the rating edits, "overall": after the target (or auto), "ratings", "changes": {code: (now, then)} against
        the save, "reached"}."""
        from .projection import solve_target
        live, proj = self.copy_ratings(p, "live", True), self.copy_ratings(p, "proj", True)
        cur = dict(proj)
        if mode == "progression":
            for code, v in ratings.items():
                cur[code] = max(0, min(99, cur[code] + v - live[code]))
        auto = self.calc(p, cur)["FLFh"]
        reached, ovr = True, auto
        if target is not None:
            res = solve_target(p.kind, p.ptype, cur, target)
            cur.update(res["ratings"])
            reached, ovr = res["reached"], res["overall"]
        changes = {c: (proj[c], cur[c]) for c in proj if cur[c] != proj[c]}
        # the ceiling apply() would leave: rewritten only with a projection key and only for players <= 26
        from .projection import ceiling_for
        now = self.orig_body[p.off + CEILING]
        ch = dict(ratings)
        ch.update({k: v for k, v in ((TARGET_KEY, target), (TIER_KEY, tier), (ACC_KEY, acc)) if v is not None})
        how = self.ceiling_case(p, ch, mode)
        stored = self.orig_body[p.off + PROJ_OVR]
        proj_ok = stored == self.calc(p, proj)["FLFh"]
        final = ovr if target is not None else (auto if mode == "progression" and ratings and proj_ok else stored)
        if how == "rule":
            then = ceiling_for(self.extra_value(p, TIER_KEY) if tier is None else tier,
                               self.extra_value(p, ACC_KEY) if acc is None else acc, final)
        elif how == "lift":
            then = max(now, final)
        else:
            then = now
        writes = how is not None
        return {"auto": auto, "overall": ovr, "ratings": cur, "reached": reached,
                "changes": dict(sorted(changes.items(), key=lambda kv: -abs(kv[1][1] - kv[1][0]))),
                "ceiling": {"now": now, "then": then, "written": writes}}

    def extra_value(self, p: Player, key: str, original: bool = True) -> int:
        """Current value of a projection key: stored projected overall, potential tier or confidence."""
        body = self.orig_body if original else self.body
        return body[p.off + {TARGET_KEY: PROJ_OVR, TIER_KEY: POT_TIER, ACC_KEY: POT_ACC}[key]]

    def allowed_offsets(self, changes: dict, mode: str = "current") -> set:
        """Absolute player-chunk offsets an apply(changes, mode) may modify."""
        out = set()
        for rec, ch in changes.items():
            p = self.by_rec[rec]
            rat = rating_part(ch)
            for code in rat:
                out.update(p.off + o for o in RATING_OFFSETS[p.kind][code])
                if mode == "progression":
                    out.add(p.off + PROJ_OFF[p.kind][code])
            if rat:
                out.update(p.off + o for o in DERIVED_OFFSETS[p.kind])
                if mode == "progression":
                    out.add(p.off + PROJ_OVR)
            if TARGET_KEY in ch:
                out.update(p.off + o for o in PROJ_OFF[p.kind].values())
                out.add(p.off + PROJ_OVR)
            if TIER_KEY in ch:
                out.add(p.off + POT_TIER)
            if ACC_KEY in ch:
                out.add(p.off + POT_ACC)
            if self.ceiling_case(p, ch, mode):
                out.add(p.off + CEILING)
        return out

    def new_dec(self) -> bytes:
        if bytes(self.body) == self.orig_body:
            return self.dec
        return build_chunk_store(self.dec, self.chunks, {self.pc["index"]: bytes(self.body)})

    def build(self, out: Path, title: str | None = None) -> None:
        """Write the (edited) slot to `out` (new folder). title None = keep the slot's title (in-place update)."""
        write_slot(self.sd, out, self.new_dec(), title, roster=False)


def is_franchise_slot(name: str) -> bool:
    return re.fullmatch(r"BeAGM\d+", name) is not None


def is_backup_pool(name: str) -> bool:
    """BeAGM12-14: the game's own rotating backup pool. Never written by the manager."""
    m = re.fullmatch(r"BeAGM(\d+)", name)
    return bool(m) and 12 <= int(m.group(1)) <= 14


def is_writable_slot(name: str) -> bool:
    """Main franchise slots BeAGM0-11: the only ones the manager may create or update."""
    m = re.fullmatch(r"BeAGM(\d+)", name)
    return bool(m) and 0 <= int(m.group(1)) <= 11
