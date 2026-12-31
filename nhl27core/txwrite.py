"""Trades and free-agent signings written into a NEW franchise slot ("Apply -> new slot").

Four test slots (a control, a same-position CPU <-> CPU trade, the same trade with two picks, a UFA signing to the
player's club) were PROVEN IN-GAME: loaded, simmed a day and re-saved with no crash; the game's re-save re-read with
68/68 CRCs, every roster sheet clean.

Recipes (VERIFIED field lists):
  TRADE (any two NHL clubs incl. yours, N-for-M, up to 5 assets a side with picks): see trade() below; the
    moved records get team, org, old org x2, the day on +0xDC/+0xDE/+0xE8/+0x11C, codes +0x177/+0x183 = 1,
    +0x17A = +0x17C = 0, +0x17F = 16 (OPEN: a roll, 16 = the median) and the jersey; picks change only sDbJ.owner; two
    ubnj head rows (type 0, what each club received) push the 500-row ring down by 2. Proven in-game: a CPU swap, a swap
    with picks, and with the player's club 1-for-1, 2-for-1 and a mixed-position swap.
  SIGNING (a plain UFA to the user's club, assigned to its AHL affiliate, no lines): contract bytes (cap / 5000, years,
    clauses zeroed then set, +0x14D 0xFF -> 0), team = affiliate, org = the club, the day on +0xDC/+0xDE/+0xE8, codes 2,
    +0x17A 0, jersey +0x176 and +0x175 (what the card reads) = the new rgQY jersey; one rgQY
    row on the affiliate (the free-list head, else appended); one ubnj type 1 head row; the FA runtime record (type 2)
    rewritten in place: cap$k-10 = askO$k-10 = cap/1000 - 10, askOy = years, nextday = 0. The game's negotiation
    records (runtime types 8 / 12 / 0) are NOT created (OPEN; the in-place rewrite was enough in-game).
Everything else is refused with a reason: captains and assistants, NTC / NMC clauses, injured players, players without
exactly one live rgQY row, a leaver whose line slots nobody can take, AHL call-ups, retention, buyouts, releases,
offseason trades, RFA / draft-rights signings, a type-2 clause.

Writes: never in place. SaveFolder.save_tx_as_new_slot copies the slot into staging, applies one transaction, builds
the next free BeAGM0-11 with the TDB and player chunks re-encoded (lz4 -9) and every TDB CRC recomputed (tdb.fix_crcs,
the indexed-table rule), every other chunk copied byte for byte, then verify_tx_written reads it back: the TDB differs
only in the recipe's rows / header bytes / CRC slots, the player chunk only in the recipe's bytes, every NHL + AHL sheet
passes the invariants, the other chunks and virtual files are identical, param.bin changes only its title.
"""
from __future__ import annotations

import datetime
import struct
from collections import Counter, defaultdict
from pathlib import Path

from . import chemistry as CH
from . import frontoffice as fo
from . import tdb as T
from .container import build_chunk_store, write_slot
from .franchise import GOALIE_BYTES, PLAYER_CHUNK, SKATER_BYTES, TDB_CHUNK, TYPE_OFFSET, FranchiseSave

EPOCH = datetime.date(1900, 1, 1)
CAP_UNIT = 5000
# player record offsets
O_ID, O_CAP, O_TEAM = 0x8C, 0xA0, 0x11A
O_CL_TYPE, O_CL_TEAMS, CL_SLOTS = 0x137, 0x141, 10
O_YEARS, O_FAMARK, O_JERSEY = 0x14C, 0x14D, 0x176
O_JERSEY_CARD = 0x175           # the jersey the player card shows (AHL sheets: rgQY jersey == +0x175 for 28/30 Laval
                                # players; setting +0x176 alone does not change the card)
O_CODE1, O_CODE2, O_LEAD, O_CNT = 0x177, 0x183, 0x17A, 0x17F
O_ORG, O_ORG_OLD1, O_ORG_OLD2 = 0x1AF, 0x1B0, 0x1B6
O_POS, O_INJ_DAYS, O_INJ_TYPE = 0x1AC, 0x162, 0x169
TRADE_COUNTER = 16
POS_NAME = {0: "C", 1: "LW", 2: "RW", 3: "D", 4: "G"}
CONTRACT_LIMIT = 50
CAP_MARGIN = 5_000_000          # offseason only (no decoded summer cap rule): a rising payroll needs this much room
FA_FIELDS = {"cap$k-10": 3217, "askO$k-10": 4917, "askOy": 6604, "status+1": 11703, "rights+1": 14407, "nextday": 18016}
FA_TYPE = 2
MAX_ASSETS = 5
# The single switch for trades that involve the player's club (lines / PP / PK, mixed positions, 2-for-1,
# the cap gap). The trade builder reads it too.
OWN_CLUB_TRADES = True                 # proven in-game
OWN_CLUB_WHY = "own-club trades: in-game proof in progress"


class Refused(Exception):
    """The transaction is not supported or not legal; nothing was written. .reasons = list of plain sentences."""

    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


class Plan:
    """What a recipe may change (the read-back allows exactly this): TDB rows and header bytes, player-record bytes,
    runtime-DB bytes; plus the moved players, the clubs touched, the summary lines and the warnings."""

    def __init__(self):
        self.rows = defaultdict(set)
        self.hdr = set()
        self.pbytes = defaultdict(set)          # player id -> record offsets
        self.rt_bytes = set()                   # absolute offsets in the player chunk (runtime DB)
        self.moved, self.clubs, self.lines, self.warnings = [], [], [], []
        self.kind = ""


class Editor:
    """A franchise save opened for one transaction: the TDB and player-chunk bodies as bytearrays plus helpers."""

    def __init__(self, fs: FranchiseSave):
        self.fs = fs
        self.tc = next(c for c in fs.chunks if c["id"] == TDB_CHUNK)
        self.pc = next(c for c in fs.chunks if c["id"] == PLAYER_CHUNK)
        if self.tc["mode"] != "lz4" or self.pc["mode"] != "lz4":
            raise Refused(["the database or player chunk is not LZ4 (unexpected save layout)"])
        self.orig_tdb, self.orig_pbody = bytes(self.tc["body"]), bytes(self.pc["body"])
        self.tbuf, self.pbuf = bytearray(self.orig_tdb), bytearray(self.orig_pbody)
        self.db = T.TDB(self.orig_tdb)
        self.T = {t.name: t for t in self.db.tables}
        self.P = {}
        for p in fs.players:
            self.P[p.pid] = (p.off, GOALIE_BYTES if p.kind == "goalie" else SKATER_BYTES, p.name)
        self._rg = None
        self.nhl = range(self.T["xLuM"].cur_records)
        self.cap = self.league_rule(31)
        self.minimum = self.league_rule(27) or 850_000
        self.player_max = self.league_rule(28)
        ct = fs.controlled_team()
        self.user = ct.row if ct is not None else None
        self.day = self._day()

    # ---- table access (LSB-first bit fields)
    def roff(self, tn, i):
        t = self.T[tn]
        return t.records_start + i * t.rec_bytes

    def _f(self, tn, fn):
        return self.T[tn].f[fn]

    def get(self, tn, i, fn):
        t, f = self.T[tn], self._f(tn, fn)
        o = self.roff(tn, i)
        v = int.from_bytes(self.tbuf[o:o + t.rec_bytes], "little")
        return (v >> f["bit"]) & ((1 << f["bits"]) - 1)

    def row(self, tn, i, buf=None):
        t = self.T[tn]
        o = self.roff(tn, i)
        v = int.from_bytes((self.tbuf if buf is None else buf)[o:o + t.rec_bytes], "little")
        return {f["name"]: (v >> f["bit"]) & ((1 << f["bits"]) - 1) for f in t.fields}

    def put_row(self, tn, i, d):
        t = self.T[tn]
        o = self.roff(tn, i)
        v = int.from_bytes(self.tbuf[o:o + t.rec_bytes], "little")
        for fn, val in d.items():
            f = self._f(tn, fn)
            if not 0 <= val < (1 << f["bits"]):
                raise ValueError(f"{tn}.{fn} = {val} does not fit {f['bits']} bits")
            mask = ((1 << f["bits"]) - 1) << f["bit"]
            v = (v & ~mask) | (val << f["bit"])
        self.tbuf[o:o + t.rec_bytes] = v.to_bytes(t.rec_bytes, "little")

    def text(self, tn, i, fn):
        f = self._f(tn, fn)
        o = self.roff(tn, i) + f["bit"] // 8
        return bytes(self.tbuf[o:o + f["bits"] // 8]).split(b"\0")[0].decode("utf-8", "replace")

    def league_rule(self, typ):
        t = self.T["WRGI"]
        for i in range(t.cur_records):
            if self.get("WRGI", i, "zXpZ") == typ and self.get("WRGI", i, "IjBZ") == 0:
                return self.get("WRGI", i, "XfbS") - 2 ** 31
        return None

    def _day(self) -> int:
        """xLuM.salarydatecalculated (the same on every club = the save's day, VERIFIED), else the save date."""
        t = self.T["xLuM"]
        days = {self.get("xLuM", i, "qZKv") for i in range(t.cur_records)}
        if len(days) == 1 and next(iter(days)):
            return next(iter(days))
        return (self.fs.date - EPOCH).days

    # ---- players
    def pget(self, pid, o, n=1):
        off = self.P[pid][0]
        return int.from_bytes(self.pbuf[off + o:off + o + n], "little")

    def pput(self, pid, o, value, n, plan: Plan):
        off = self.P[pid][0]
        self.pbuf[off + o:off + o + n] = int(value).to_bytes(n, "little")
        plan.pbytes[pid].update(range(o, o + n))

    def pname(self, pid):
        return self.P[pid][2]

    def contract(self, pid):
        return {"cap": self.pget(pid, O_CAP, 2) * CAP_UNIT, "years": self.pget(pid, O_YEARS),
                "clauses": [(self.pget(pid, O_CL_TYPE + k), self.pget(pid, O_CL_TEAMS + k)) for k in range(CL_SLOTS)]}

    def injured(self, pid):
        return self.pget(pid, O_INJ_DAYS) != 0 or self.pget(pid, O_INJ_TYPE) != 0

    # ---- clubs
    def club_name(self, c):
        return self.text("sbGR", c, "nHXc")

    def club_abbr(self, c):
        return self.text("sbGR", c, "nnsx") or self.club_name(c)

    def affiliate(self, club):
        return self.get("sbGR", club, "TxsC") - 1

    # ---- rgQY
    def rg_rows(self):
        """[(row, fields)] of the live rows (a free row has the record's last bit set)."""
        if self._rg is None:
            t = self.T["rgQY"]
            last = t.rec_bytes * 8 - 1
            out = []
            for i in range(t.cur_records):
                o = self.roff("rgQY", i)
                v = int.from_bytes(self.tbuf[o:o + t.rec_bytes], "little")
                if (v >> last) & 1:
                    continue
                out.append((i, {f["name"]: (v >> f["bit"]) & ((1 << f["bits"]) - 1) for f in t.fields}))
            self._rg = out
        return self._rg

    def flag_fields(self):
        return [f["name"] for f in self.T["rgQY"].fields if f["bits"] == 1 and f["name"] != "jZSh"]

    def sheet(self, club):
        """the club's rows whose key // 40 is the club (the game's stale duplicates skipped), by slot"""
        rows = [(i, d) for i, d in self.rg_rows() if d["BSXd"] == club and d["XWot"] // 40 == club]
        return sorted(rows, key=lambda x: x[1]["XWot"])

    def row_of(self, pid):
        return [(i, d) for i, d in self.rg_rows() if d["TWSX"] == pid and d["XWot"] // 40 == d["BSXd"]]

    def payroll(self, club):
        """NHL sheet cap hits + the affiliate's hits above the burial allowance (minimum + $375k): the
        writer's model (frontoffice.payroll adds retained salary and buyouts, which these recipes never touch)."""
        burial = self.minimum + 375_000
        aff = self.affiliate(club)
        tot = sum(self.contract(d["TWSX"])["cap"] for _, d in self.sheet(club) if d["TWSX"] in self.P)
        buried = sum(max(0, self.contract(d["TWSX"])["cap"] - burial) for _, d in self.sheet(aff)
                     if d["TWSX"] in self.P) if aff >= 0 else 0
        return tot + buried

    # ---- runtime DB (second section of the player chunk; runtimedb.records' layout with offsets)
    def rt_records(self):
        """{(type, key): [(n words, absolute byte offset, words)]}"""
        b = self.pbuf
        s0 = 4 + struct.unpack_from("<I", b, 0)[0]
        p = s0 + 8
        out = defaultdict(list)
        for n in range(2, 13):
            k = struct.unpack_from("<I", b, p)[0]
            p += 4
            for _ in range(k):
                w = struct.unpack_from(f"<{n}I", b, p)
                if w[0] != 0xFFFFFFFF:
                    out[(w[0] >> 23, w[0] & 0xFFFFF)].append((n, p, w))
                p += 4 * n
        return out

    @staticmethod
    def rt_field(w, fid):
        bit, width = divmod(fid, 100)
        v = 0
        for i in range(width):
            b = bit + i
            v = (v << 1) | ((w[b // 32] >> (31 - b % 32)) & 1)
        return v

    def rt_put(self, off, fid, value, plan: Plan):
        bit, width = divmod(fid, 100)
        if not 0 <= value < (1 << width):
            raise ValueError(f"runtime field {fid} = {value} does not fit")
        for k in range(width):
            b = bit + k
            wi, bi = divmod(b, 32)
            o = off + wi * 4
            w = struct.unpack_from("<I", self.pbuf, o)[0]
            m = 1 << (31 - bi)
            w = (w | m) if (value >> (width - 1 - k)) & 1 else (w & ~m)
            struct.pack_into("<I", self.pbuf, o, w)
            plan.rt_bytes.update(range(o, o + 4))

    # ---- output
    def new_dec(self) -> bytes:
        T.fix_crcs(self.tbuf)
        if not T.crcs_ok(bytes(self.tbuf)) or len(self.tbuf) != len(self.orig_tdb):
            raise Refused(["the database checksums did not verify after the edit (nothing written)"])
        return build_chunk_store(self.fs.dec, self.fs.chunks,
                                 {self.pc["index"]: bytes(self.pbuf), self.tc["index"]: bytes(self.tbuf)})

    def build(self, out: Path, title: str) -> None:
        write_slot(self.fs.sd, Path(out), self.new_dec(), title, roster=False)


# ---------------------------------------------------------------- sheet invariants
def check_club(ed: Editor, club) -> list[str]:
    bad = []
    rows = ed.sheet(club)
    slots = [d["XWot"] - club * 40 for _, d in rows]
    if slots != list(range(len(rows))):
        bad.append("line-sheet slots are not contiguous")
    cnt = Counter()
    for _, d in rows:
        for f in ed.flag_fields():
            cnt[f] += d[f]
    if any(v > 1 for v in cnt.values()):
        bad.append("a line slot is held twice")
    dressed = sum(d["jZSh"] for _, d in rows)
    if dressed != 20:
        bad.append(f"{dressed} dressed instead of 20")
    if any(n > 1 for n in Counter(d["tRVs"] for _, d in rows).values()):
        bad.append("two players share a jersey number")
    cap = sorted(d["lcCm"] for _, d in rows if d["lcCm"])
    if cap not in ([1, 2, 2], [2, 2, 2]):
        bad.append(f"captains {cap} instead of C + 2 A")
    ids = [d["TWSX"] for _, d in rows]
    if len(ids) != len(set(ids)):
        bad.append("a player is twice on the sheet")
    for _, d in rows:
        pid = d["TWSX"]
        if pid not in ed.P:
            bad.append(f"unknown player id {pid} on the sheet")
            continue
        if ed.pget(pid, O_TEAM, 2) != club:
            bad.append(f"{ed.pname(pid)}: record team differs from the sheet")
        if club in ed.nhl and ed.pget(pid, O_JERSEY) != d["tRVs"]:
            bad.append(f"{ed.pname(pid)}: record jersey differs from the sheet")
    return bad


def check_all(ed: Editor, clubs=None) -> dict:
    out = {}
    if clubs is None:
        clubs = sorted(set(list(ed.nhl) + [ed.affiliate(n) for n in ed.nhl]))
    for c in clubs:
        if c is None or c < 0:
            continue
        p = check_club(ed, c)
        if p:
            out[ed.club_abbr(c)] = p
    seen = Counter(d["TWSX"] for _, d in ed.rg_rows() if d["XWot"] // 40 == d["BSXd"])
    dups = [p for p, n in seen.items() if n > 1]
    if dups:
        out["league"] = [f"players on two sheets: {[ed.pname(p) for p in dups[:5] if p in ed.P]}"]
    return out


# ---------------------------------------------------------------- ubnj log
def _ubnj_push(ed: Editor, new_rows, plan: Plan):
    t = ed.T["ubnj"]
    n, k = t.cur_records, len(new_rows)
    old = [ed.row("ubnj", i) for i in range(n)]
    for i in range(n - 1, k - 1, -1):
        d = dict(old[i - k])
        d["qEfv"] = i
        ed.put_row("ubnj", i, d)
    for i, r in enumerate(new_rows):
        d = dict(r)
        d["qEfv"] = i
        ed.put_row("ubnj", i, d)
    plan.rows["ubnj"].update(range(n))


def _ubnj_row(typ, team, team2, date, data, count):
    d = list(data) + [-1] * (5 - len(data))
    return {"fMxS": typ, "BSXd": team + 1, "JYhk": team2 + 1, "cfBH": date,
            "lzGY": d[0] + 32768, "vuzV": d[1] + 32768, "NqwG": d[2] + 32768, "CDgw": d[3] + 32768,
            "snbT": d[4] + 32768, "mKiO": count + 32768}


def pick_code(year, rnd, orig):
    return -((year - 2026) * 1000 + rnd * 100 + orig)


def _pick_row(ed: Editor, year, rnd, orig):
    t = ed.T["sDbJ"]
    hits = [i for i in range(t.cur_records) if ed.get("sDbJ", i, "dnFq") == year - 1900
            and ed.get("sDbJ", i, "XpWK") == rnd and ed.get("sDbJ", i, "gcFG") == orig + 1]
    return hits[0] if len(hits) == 1 else None


def _free_jersey(want, used):
    for k in range(0, 99):
        for n in (want + k, want - k):
            if 1 <= n <= 98 and n not in used:
                return n
    raise Refused(["no free jersey number"])


def _cap_rule(ed: Editor, club, pay0: int, pay1: int, plan: Plan | None) -> str | None:
    """None = legal. In season the game's rule on its counted payroll (frontoffice.counted_payroll / cap_legal:
    refuse when the payroll rises AND counted > cap + $4,000 or payroll > cap + $3.004M). Offseason
    (no pro-rating; the summer rule is not decoded): a rising payroll needs $5M+ of room after the move."""
    if not ed.cap:
        return None
    cnt0 = fo.counted_payroll(ed.fs, club, pay0)
    if cnt0 is not None:
        cnt1 = fo.counted_payroll(ed.fs, club, pay1)
        if plan is not None:
            plan.lines.append(f"{ed.club_abbr(club)} cap screen ${cnt0['counted'] / 1e6:.3f}M -> "
                              f"${cnt1['counted'] / 1e6:.3f}M of ${ed.cap / 1e6:.1f}M")
        if pay1 > pay0 and (cnt1["counted"] > ed.cap + 4_000 or pay1 > ed.cap + 3_004_000):
            return (f"{ed.club_abbr(club)} would be over the cap (cap screen ${cnt1['counted'] / 1e6:.3f}M of "
                    f"${ed.cap / 1e6:.1f}M)")
        return None
    if pay1 > pay0 and pay1 > ed.cap - CAP_MARGIN:
        return (f"{ed.club_abbr(club)}: offseason, the game's summer cap rule isn't decoded; a move that raises the "
                f"payroll needs ${CAP_MARGIN // 1_000_000}M+ of room (${pay1 / 1e6:.2f}M of ${ed.cap / 1e6:.1f}M)")
    if plan is not None:
        plan.warnings.append(f"offseason: {ed.club_abbr(club)} payroll ${pay1 / 1e6:.2f}M of ${ed.cap / 1e6:.1f}M "
                             "(the game's summer cap number isn't decoded)")
    return None


# ---------------------------------------------------------------- trade (any club incl. yours, N-for-M)
# Proven in-game. A same-group arrival
# (C / W / D / G) inherits the leaver's rgQY row with ALL 94 line / PP / PK / 3-on-3 / shootout flags and his status;
# a flagged leaver without a partner hands his flags to the best healthy bench player of his group (a C may take wing
# slots, never the reverse), else the trade is refused; extra arrivals join as scratches (status 0, no lines); the
# departed rows go on the free list and the sheet is compacted. After the edit: the same flag set, 20 dressed, C / A
# intact, <= 23 healthy, >= 18 skaters + 2 goalies, <= 50 contracts, and the cap by the counted payroll. The game does
# not re-run the user club's lines (VERIFIED: the flags survive a simmed day). Offseason trades are refused.
GROUP = {0: "C", 1: "W", 2: "W", 3: "D", 4: "G"}
HEALTHY_MAX, SKATERS_MIN, GOALIES_MIN = 23, 18, 2
NAME = {code: name for name, code in CH.RGQY.items()}


def grp(ed, pid):
    return GROUP.get(ed.pget(pid, O_POS), "?")


def ovr(ed, pid):
    return ed.pget(pid, 0x1C3)


def flag_group(code):
    name = NAME.get(code, "")
    if name.startswith(("s", "x")) or name.startswith("three_s"):
        return None
    if name.endswith(("lw", "rw")) or name == "three_w":
        return "W"
    if name.endswith(("ld", "rd")) or name == "three_d":
        return "D"
    if "g1" in name or "g2" in name:
        return "G"
    if name.endswith("c"):
        return "C"
    return None


def row_flags(ed, d):
    return [f for f in ed.flag_fields() if d[f]]


def need_group(ed, pid, d):
    own = grp(ed, pid)
    cnt = Counter(g for g in (flag_group(f) for f in row_flags(ed, d)) if g)
    if not cnt:
        return own
    top = max(cnt.values())
    best = [g for g, n in cnt.items() if n == top]
    return own if own in best else best[0]


def alloc_row(ed, plan):
    t = ed.T["rgQY"]
    h = t.start
    free_cnt, head = struct.unpack_from("<HH", ed.tbuf, h + 0x14)
    if free_cnt:
        row = head
        nxt = struct.unpack_from("<H", ed.tbuf, ed.roff("rgQY", row))[0]
        cur = struct.unpack_from("<H", ed.tbuf, h + 0x12)[0]
        if not (row < cur and ed.tbuf[ed.roff("rgQY", row) + t.rec_bytes - 1] & 0x80):
            raise Refused(["the roster table's free list is not in the expected state"])
        struct.pack_into("<HH", ed.tbuf, h + 0x14, free_cnt - 1, nxt if free_cnt > 1 else 0xFFFF)
        plan.hdr.update(range(h + 0x14, h + 0x18))
    else:
        row = struct.unpack_from("<H", ed.tbuf, h + 0x12)[0]
        if row >= t.max_records:
            raise Refused(["the roster table is full"])
        struct.pack_into("<H", ed.tbuf, h + 0x12, row + 1)
        plan.hdr.update(range(h + 0x12, h + 0x14))
    o = ed.roff("rgQY", row)
    ed.tbuf[o:o + t.rec_bytes] = bytes(t.rec_bytes)
    return row


def free_row(ed, row, plan):
    t = ed.T["rgQY"]
    h = t.start
    free_cnt, head = struct.unpack_from("<HH", ed.tbuf, h + 0x14)
    o = ed.roff("rgQY", row)
    ed.tbuf[o:o + t.rec_bytes] = bytes(t.rec_bytes)
    struct.pack_into("<H", ed.tbuf, o, head if free_cnt else 0xFFFF)
    ed.tbuf[o + t.rec_bytes - 1] |= 0x80
    struct.pack_into("<HH", ed.tbuf, h + 0x14, free_cnt + 1, row)
    plan.hdr.update(range(h + 0x14, h + 0x18))
    plan.rows["rgQY"].add(row)


def move_record(ed, pid, dst, jersey, D, plan):
    old_org = ed.pget(pid, O_ORG)
    for o, v, n in ((O_TEAM, dst, 2), (O_ORG, dst, 1), (O_ORG_OLD1, old_org, 1), (O_ORG_OLD2, old_org, 1),
                    (0xDC, D, 2), (0xDE, D, 2), (0xE8, D, 2), (0x11C, D, 2), (O_CODE1, 1, 1), (O_CODE2, 1, 1),
                    (O_LEAD, 0, 1), (0x17C, 0, 1), (O_CNT, TRADE_COUNTER, 1), (O_JERSEY, jersey, 1),
                    (O_JERSEY_CARD, jersey, 1)):          # the card reads +0x175 (confirmed in-game)
        ed.pput(pid, o, v, n, plan)


def club_change(ed, club, leave, arrive, D, plan):
    note = []
    rows = {p: next(r for r in ed.row_of(p) if r[1]["BSXd"] == club) for p in leave}
    pairs, rest_leave, used_arr = [], [], set()
    need = {p: need_group(ed, p, rows[p][1]) for p in leave}
    for g in ("C", "W", "D", "G"):
        lv = sorted([p for p in leave if need[p] == g], key=lambda p: (-len(row_flags(ed, rows[p][1])), -ovr(ed, p)))
        ar = sorted([p for p in arrive if grp(ed, p) == g], key=lambda p: -ovr(ed, p))
        for l_, a_ in zip(lv, ar):
            pairs.append((l_, a_))
            used_arr.add(a_)
        rest_leave += lv[len(ar):]
    used_j = {d["tRVs"] for _, d in ed.sheet(club) if d["TWSX"] not in leave}

    def jersey_for(newp):
        want = ed.pget(newp, O_JERSEY)
        j = want if want and want not in used_j else _free_jersey(want or 40, used_j)
        used_j.add(j)
        return j

    def take_row(l_, a_, how):
        i, d = rows[l_]
        j = jersey_for(a_)
        ed.put_row("rgQY", i, {"TWSX": a_, "tRVs": j, "sFgQ": ed.pget(a_, TYPE_OFFSET)})
        plan.rows["rgQY"].add(i)
        move_record(ed, a_, club, j, D, plan)
        fl = row_flags(ed, d)
        if d["jZSh"] or fl:
            note.append(f"{ed.pname(a_)} takes {ed.pname(l_)}'s place{how}: "
                        + (", ".join(NAME.get(f, f) for f in fl) or "no lines"))

    for l_, a_ in pairs:
        take_row(l_, a_, "")
    ed._rg = None
    drops, taken = [], set()
    for l_ in rest_leave:
        i, d = rows[l_]
        fl = row_flags(ed, d)
        if not fl and not d["jZSh"]:
            drops.append(i)
            continue
        bench = [(bi, bd) for bi, bd in ed.sheet(club)
                 if bd["TWSX"] not in leave and bd["TWSX"] not in taken and not bd["jZSh"] and not row_flags(ed, bd)
                 and not ed.injured(bd["TWSX"]) and grp(ed, bd["TWSX"]) == need[l_] and bd["TWSX"] not in {a for _, a in pairs}]
        if not bench and need[l_] == "W":
            cross = [a for a in arrive if a not in used_arr and grp(ed, a) == "C"]
            if cross:
                a_ = max(cross, key=lambda a: ovr(ed, a))
                used_arr.add(a_)
                pairs.append((l_, a_))
                take_row(l_, a_, " (a C on wing slots)")
                continue
        if not bench:
            raise Refused([f"{ed.pname(l_)} leaves {ed.club_abbr(club)} with no arriving {need[l_]} to take his line "
                              f"slots and no healthy {need[l_]} on the bench: make it a same-position swap"])
        bi, bd = max(bench, key=lambda x: ovr(ed, x[1]["TWSX"]))
        taken.add(bd["TWSX"])
        upd = {f: d[f] for f in ed.flag_fields()}
        upd["jZSh"] = d["jZSh"]
        ed.put_row("rgQY", bi, upd)
        plan.rows["rgQY"].add(bi)
        note.append(f"{ed.pname(bd['TWSX'])} dressed from the bench into {ed.pname(l_)}'s slots: "
                    + ", ".join(NAME.get(f, f) for f in fl))
        drops.append(i)
    ed._rg = None
    scratch_in = [p for p in arrive if p not in used_arr]
    for i in drops:
        free_row(ed, i, plan)
    ed._rg = None
    sheet = ed.sheet(club)
    n = len(sheet)
    holes = [s for s in range(n) if s not in {d["XWot"] - club * 40 for _, d in sheet}]
    movers = sorted([(d["XWot"] - club * 40, i) for i, d in sheet if d["XWot"] - club * 40 >= n], reverse=True)
    for h, (s, i) in zip(holes, movers):
        ed.put_row("rgQY", i, {"XWot": club * 40 + h})
        plan.rows["rgQY"].add(i)
    ed._rg = None
    for a_ in scratch_in:
        sheet = ed.sheet(club)
        row = alloc_row(ed, plan)
        j = jersey_for(a_)
        ed.put_row("rgQY", row, {"XWot": club * 40 + len(sheet), "BSXd": club, "TWSX": a_, "jZSh": 0, "lcCm": 0,
                                 "sFgQ": ed.pget(a_, TYPE_OFFSET), "tRVs": j})
        plan.rows["rgQY"].add(row)
        ed._rg = None
        move_record(ed, a_, club, j, D, plan)
        note.append(f"{ed.pname(a_)} arrives as a scratch (no lines)")
    return note


def flagset(ed, club):
    return {f for _, d in ed.sheet(club) for f in row_flags(ed, d)}


def state(ed, club):
    sh = ed.sheet(club)
    hl = [d["TWSX"] for _, d in sh if not ed.injured(d["TWSX"])]
    held = sum(1 for p in ed.P if ed.pget(p, O_ORG) == club and ed.pget(p, O_YEARS) > 0)
    return (ed.payroll(club), len(hl), sum(1 for p in hl if grp(ed, p) != "G"), sum(1 for p in hl if grp(ed, p) == "G"),
            held)


def trade(ed: Editor, A: list[int], B: list[int], picks: list[tuple] = (), plan: Plan | None = None) -> Plan:
    plan = plan or Plan()
    plan.kind = "trade"
    for p in A + B:
        if p not in ed.P or len(ed.row_of(p)) != 1:
            raise Refused(["every player needs exactly one live roster row (rights-only players and prospects are not "
                              "supported)"])
    if not A or not B:
        raise Refused(["one player or more on each side"])
    if len(set(A + B)) != len(A + B):
        raise Refused(["a player is named twice"])
    why = []
    ca, cb = ed.row_of(A[0])[0][1]["BSXd"], ed.row_of(B[0])[0][1]["BSXd"]
    if ca == cb:
        why.append("both sides are on the same club")
    for side, club in ((A, ca), (B, cb)):
        for p in side:
            if ed.row_of(p)[0][1]["BSXd"] != club:
                why.append(f"{ed.pname(p)} is not on {ed.club_abbr(club)}")
    for c in (ca, cb):
        if c not in ed.nhl:
            why.append(f"{ed.club_abbr(c)} is not an NHL club (AHL rows are not supported)")
        elif c == ed.user and not OWN_CLUB_TRADES:
            why.append(f"{ed.club_abbr(c)} is your club: {OWN_CLUB_WHY}")
    for p in A + B:
        d = ed.row_of(p)[0][1]
        n = ed.pname(p)
        if d["lcCm"]:
            why.append(f"{n} wears a letter (C / A)")
        if not d["jZSh"] and row_flags(ed, d):
            why.append(f"{n} holds line slots while not dressed (an odd row)")
        if any(t or c for t, c in ed.contract(p)["clauses"]):
            why.append(f"{n} has a no-trade / no-move clause")
        if ed.injured(p):
            why.append(f"{n} is injured")
        if ed.pget(p, O_FAMARK) != 0:
            why.append(f"{n} is not on a normal contract")
    pre = check_all(ed, [ca, cb, ed.affiliate(ca), ed.affiliate(cb)])
    if pre:
        why.append(f"a line sheet is already broken in the save: {pre}")
    rows = []
    for year, rnd, orig, frm in picks:
        if frm not in (ca, cb):
            why.append(f"{year} round {rnd} pick: {ed.club_abbr(frm)} is not in this trade")
            continue
        r = _pick_row(ed, year, rnd, orig)
        if r is None:
            why.append(f"{year} round {rnd} pick of {ed.club_abbr(orig)} not found")
            continue
        if ed.get("sDbJ", r, "bdwU") != frm + 1:
            why.append(f"{year} round {rnd} pick of {ed.club_abbr(orig)} is not owned by {ed.club_abbr(frm)}")
        if ed.get("sDbJ", r, "TWSX") != 0:
            why.append(f"{year} round {rnd} pick of {ed.club_abbr(orig)} was already used")
        rows.append((r, year, rnd, orig, frm, cb if frm == ca else ca))
    if len(A) + sum(1 for x in rows if x[4] == ca) > MAX_ASSETS or len(B) + sum(1 for x in rows if x[4] == cb) > MAX_ASSETS:
        why.append(f"more than {MAX_ASSETS} assets a side")
    if fo.days_left(ed.fs) is None:
        why.append("offseason trades: the game's summer cap rule isn't decoded yet")
    if why:
        raise Refused(why)
    before = {c: state(ed, c) for c in (ca, cb)}
    fl0 = {c: flagset(ed, c) for c in (ca, cb)}
    D = ed.day
    notes = club_change(ed, ca, A, B, D, plan) + club_change(ed, cb, B, A, D, plan)
    for r, year, rnd, orig, frm, to in rows:
        ed.put_row("sDbJ", r, {"bdwU": to + 1})
        plan.rows["sDbJ"].add(r)
        plan.lines.append(f"{year} round {rnd} pick ({ed.club_abbr(orig)}): {ed.club_abbr(frm)} -> {ed.club_abbr(to)}")
    recv_a = B + [pick_code(y, r_, o) for _, y, r_, o, f, t in rows if t == ca]
    recv_b = A + [pick_code(y, r_, o) for _, y, r_, o, f, t in rows if t == cb]
    _ubnj_push(ed, [_ubnj_row(0, ca, cb, D, recv_a, len(recv_a)), _ubnj_row(0, cb, ca, D, recv_b, len(recv_b))], plan)
    plan.moved, plan.clubs = A + B, [ca, cb]
    plan.lines = [f"{ed.club_abbr(ca)} gives {', '.join(ed.pname(p) for p in A)}; {ed.club_abbr(cb)} gives "
                  f"{', '.join(ed.pname(p) for p in B)}"] + notes + plan.lines
    bad = []
    post = check_all(ed, [ca, cb, ed.affiliate(ca), ed.affiliate(cb)])
    if post:
        bad.append(f"the line sheets would break: {post}")
    for c in (ca, cb):
        pay0, h0, s0, g0, held0 = before[c]
        pay1, h1, s1, g1, held1 = state(ed, c)
        lost = fl0[c] - flagset(ed, c)
        if lost:
            bad.append(f"{ed.club_abbr(c)} would have empty slots: {sorted(NAME.get(f, f) for f in lost)}")
        if h1 > HEALTHY_MAX:
            bad.append(f"{ed.club_abbr(c)} would have {h1} healthy players (maximum {HEALTHY_MAX}): send one down first")
        if s1 < SKATERS_MIN or g1 < GOALIES_MIN:
            bad.append(f"{ed.club_abbr(c)} would have {s1} healthy skaters / {g1} goalies (minimum {SKATERS_MIN} / {GOALIES_MIN})")
        if held1 > CONTRACT_LIMIT and held1 > held0:
            bad.append(f"{ed.club_abbr(c)} would hold {held1} contracts (limit {CONTRACT_LIMIT})")
        r_ = _cap_rule(ed, c, pay0, pay1, plan)
        if r_:
            bad.append(r_)
    if bad:
        raise Refused(bad)
    return plan


# ---------------------------------------------------------------- signing
CLAUSE_TYPES = {1: "M-NTC", 3: "NTC", 4: "NMC"}


def sign(ed: Editor, pid: int, years: int, cap: int, clauses: list[tuple] = (), plan: Plan | None = None) -> Plan:
    """A plain UFA to the user's club, on its AHL affiliate's sheet (no lines). clauses = [(type 1/3/4, team count,
    first contract year, last contract year)]."""
    plan = plan or Plan()
    plan.kind = "sign"
    club = ed.user
    if club is None or club not in ed.nhl:
        raise Refused(["your club could not be identified in this save"])
    if pid not in ed.P:
        raise Refused(["the player is not in this save"])
    why = []
    n = ed.pname(pid)
    if ed.pget(pid, O_FAMARK) != 0xFF:
        why.append(f"{n} is not a free agent")
    if any(d["TWSX"] == pid for _, d in ed.rg_rows()):
        why.append(f"{n} is already on a line sheet")
    if ed.pget(pid, O_ORG) != 0xFF or ed.pget(pid, O_TEAM, 2) != 0xFFFF:
        why.append(f"{n} belongs to a club or a club holds his rights (RFA / draft-rights signings are not supported)")
    if not 1 <= years <= 8:
        why.append("years must be 1-8")
    if cap % CAP_UNIT or cap < ed.minimum or (ed.player_max and cap > ed.player_max):
        why.append(f"the cap hit must be a multiple of $5,000 between ${ed.minimum:,} and "
                   f"${(ed.player_max or 0):,}")
    fa = ed.rt_records().get((FA_TYPE, pid), [])
    if len(fa) != 1:
        why.append(f"{n} has no free-agent record the game reads (refused: it cannot be updated safely)")
    else:
        w = fa[0][2]
        if ed.rt_field(w, FA_FIELDS["status+1"]) or ed.rt_field(w, FA_FIELDS["rights+1"]):
            why.append(f"{n} is not a plain UFA (RFA / rights)")
    cl = []
    for typ, cnt, first, last in clauses:
        if typ not in CLAUSE_TYPES:
            why.append(f"clause type {typ} is not supported (only M-NTC, NTC, NMC)")
        if typ != 1 and cnt:
            why.append("a team count belongs to a modified NTC only")
        if not 0 <= first <= last < years:
            why.append("the clause years fall outside the contract")
        cl.append((typ, cnt, first, last))
    aff = ed.affiliate(club)
    held = sum(1 for p in ed.P if ed.pget(p, O_ORG) == club and ed.pget(p, O_YEARS) > 0)
    if held + 1 > CONTRACT_LIMIT:
        why.append(f"{ed.club_abbr(club)} would hold {held + 1} contracts (limit {CONTRACT_LIMIT})")
    pay0 = ed.payroll(club)
    pay1 = pay0 + max(0, cap - (ed.minimum + 375_000))
    bad = _cap_rule(ed, club, pay0, pay1, None)
    if bad:
        why.append(bad)
    if aff < 0:
        why.append("your club has no AHL affiliate to assign him to")
    else:
        sheet = ed.sheet(aff)
        if len(sheet) >= 40:
            why.append(f"{ed.club_abbr(aff)} has no free roster slot")
        pre = check_all(ed, [club, aff])
        if pre:
            why.append(f"a line sheet is already broken in the save: {pre}")
    if why:
        raise Refused(why)
    D = ed.day
    rgt = ed.T["rgQY"]
    used = {d["tRVs"] for _, d in sheet}
    want = ed.pget(pid, O_JERSEY)
    jersey = want if want and want not in used else _free_jersey(want or 40, used)
    for o, v, k in ((O_CAP, cap // CAP_UNIT, 2), (O_YEARS, years, 1), (O_FAMARK, 0, 1), (O_TEAM, aff, 2),
                    (O_ORG, club, 1), (0xDC, D, 2), (0xDE, D, 2), (0xE8, D, 2), (O_CODE1, 2, 1), (O_CODE2, 2, 1),
                    (O_LEAD, 0, 1), (O_JERSEY, jersey, 1), (O_JERSEY_CARD, jersey, 1)):
        ed.pput(pid, o, v, k, plan)
    for k in range(CL_SLOTS):
        ed.pput(pid, O_CL_TYPE + k, 0, 1, plan)
        ed.pput(pid, O_CL_TEAMS + k, 0, 1, plan)
    for typ, cnt, first, last in cl:
        for k in range(first, last + 1):
            ed.pput(pid, O_CL_TYPE + k, typ, 1, plan)
            ed.pput(pid, O_CL_TEAMS + k, cnt, 1, plan)
    h = rgt.start
    free_cnt, head = struct.unpack_from("<HH", ed.tbuf, h + 0x14)
    if free_cnt:
        row = head
        cur = struct.unpack_from("<H", ed.tbuf, h + 0x12)[0]
        if not (row < cur and ed.tbuf[ed.roff("rgQY", row) + rgt.rec_bytes - 1] & 0x80):
            raise Refused(["the roster table's free list is not in the expected state"])
        nxt = struct.unpack_from("<H", ed.tbuf, ed.roff("rgQY", row))[0]
        struct.pack_into("<HH", ed.tbuf, h + 0x14, free_cnt - 1, nxt if free_cnt > 1 else 0xFFFF)
        plan.hdr.update(range(h + 0x14, h + 0x18))
    else:
        row = struct.unpack_from("<H", ed.tbuf, h + 0x12)[0]
        if row >= rgt.max_records:
            raise Refused(["the roster table is full"])
        struct.pack_into("<H", ed.tbuf, h + 0x12, row + 1)
        plan.hdr.update(range(h + 0x12, h + 0x14))
    o = ed.roff("rgQY", row)
    ed.tbuf[o:o + rgt.rec_bytes] = bytes(rgt.rec_bytes)
    ed.put_row("rgQY", row, {"XWot": aff * 40 + len(sheet), "BSXd": aff, "TWSX": pid, "jZSh": 0, "lcCm": 0,
                             "sFgQ": ed.pget(pid, TYPE_OFFSET), "tRVs": jersey})
    plan.rows["rgQY"].add(row)
    ed._rg = None
    _ubnj_push(ed, [_ubnj_row(1, club, -1, D, [pid, years, 0, 0, 0], 0)], plan)
    _, off, _ = fa[0]
    for name, v in (("cap$k-10", cap // 1000 - 10), ("askO$k-10", cap // 1000 - 10), ("askOy", years), ("nextday", 0)):
        ed.rt_put(off, FA_FIELDS[name], v, plan)
    plan.moved, plan.clubs = [pid], [aff]
    plan.lines.append(f"{n} -> {ed.club_abbr(club)} ({ed.club_abbr(aff)} roster, no lines), {years} x ${cap:,}, #{jersey}"
                      + (", " + ", ".join(f"{CLAUSE_TYPES[t]} years {a + 1}-{b + 1}" for t, c, a, b in cl) if cl else ""))
    _cap_rule(ed, club, pay0, pay1, plan)
    post = check_all(ed, [club, aff])
    if post:
        raise Refused([f"the line sheets would break: {post}"])
    return plan


# ---------------------------------------------------------------- read-back
def _tdb_stray(src: Editor, new_tdb: bytes, plan: Plan) -> list:
    """database bytes that changed outside the planned rows, header bytes and CRC slots"""
    a = src.orig_tdb
    if len(a) != len(new_tdb):
        return ["database size changed"]
    crc = set()
    for o, _ in T.crc_slots(a):
        crc.update(range(o, o + 4))
    allowed = set(plan.hdr) | crc
    for tn, rows in plan.rows.items():
        t = src.T[tn]
        for r in rows:
            s = t.records_start + r * t.rec_bytes
            allowed.update(range(s, s + t.rec_bytes))
    return [i for i in range(len(a)) if a[i] != new_tdb[i] and i not in allowed][:10]


def verify_tx_written(new_slot: Path, src: Editor, plan: Plan, src_slot: Path) -> FranchiseSave:
    """Read the written slot back; raise store-level errors (ValueError) on any surprise."""
    out = FranchiseSave(new_slot)
    ned = Editor(out)
    if not T.crcs_ok(ned.orig_tdb):
        raise ValueError("the written database's checksums do not verify")
    for c0, c1 in zip(src.fs.chunks, out.chunks):
        if c0["id"] != c1["id"]:
            raise ValueError("chunk order changed")
        if c0["id"] not in (TDB_CHUNK, PLAYER_CHUNK) and c0["body"] != c1["body"]:
            raise ValueError(f"chunk {c0['id']:#x} changed")
    if len(src.fs.chunks) != len(out.chunks):
        raise ValueError("chunk count changed")
    stray = _tdb_stray(src, ned.orig_tdb, plan)
    if stray:
        raise ValueError(f"database bytes changed outside the recipe: {stray}")
    a, b = src.orig_pbody, ned.orig_pbody
    if len(a) != len(b):
        raise ValueError("the player chunk changed size")
    starts = sorted((off, pid, n) for pid, (off, n, _) in src.P.items())
    allowed = set(plan.rt_bytes)
    for off, pid, n in starts:
        allowed.update(off + o for o in plan.pbytes.get(pid, ()))
    bad = [i for i in range(len(a)) if a[i] != b[i] and i not in allowed]
    if bad:
        raise ValueError(f"{len(bad)} player-chunk bytes changed outside the recipe")
    for e in src.fs.sd.idx:
        if e is src.fs.sd.main:
            continue
        if src.fs.sd.vfile(e["name"]) != out.sd.vfile(e["name"]):
            raise ValueError(f"virtual file {e['name']} changed")
    chk = check_all(ned)
    if chk:
        raise ValueError(f"line sheets after writing: {chk}")
    for pid in plan.moved:
        rows = ned.row_of(pid)
        if len(rows) != 1:
            raise ValueError(f"{ned.pname(pid)} is on {len(rows)} sheets after writing")
    if (Path(src_slot) / "sce_sys/blocks.bin").read_bytes() != (Path(new_slot) / "sce_sys/blocks.bin").read_bytes():
        raise ValueError("blocks.bin changed")
    p0, p1 = (Path(src_slot) / "sce_sys/param.bin").read_bytes(), (Path(new_slot) / "sce_sys/param.bin").read_bytes()
    if p0[256:] != p1[256:]:
        raise ValueError("param.bin changed beyond the title")
    return out


def preflight(fs: FranchiseSave, tx: dict) -> dict:
    """Dry run on a copy in memory: {'ok', 'reasons', 'warnings', 'lines'} (nothing written)."""
    ed = Editor(fs)
    try:
        plan = run(ed, tx)
    except Refused as e:
        return {"ok": False, "reasons": e.reasons, "warnings": [], "lines": []}
    return {"ok": True, "reasons": [], "warnings": plan.warnings, "lines": plan.lines}


def run(ed: Editor, tx: dict) -> Plan:
    if tx.get("kind") == "trade":
        a, b = tx["a"], tx["b"]
        return trade(ed, a if isinstance(a, list) else [a], b if isinstance(b, list) else [b], tx.get("picks", []))
    if tx.get("kind") == "sign":
        return sign(ed, tx["pid"], tx["years"], tx["cap"], tx.get("clauses", []))
    raise Refused([f"unknown transaction {tx.get('kind')!r}"])
