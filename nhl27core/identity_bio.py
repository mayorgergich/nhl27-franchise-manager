"""Offline writer for player BIO edits: birth date, jersey number, names, hometown (+ region).

plan_edits() computes the byte changes, refusals and notes, and bio_plan_json() gives them as JSON.
Statuses: offsets and layouts VERIFIED on test saves; derived rules (UFA year, FA age cache, surname id, hand defaults)
VERIFIED or
NAME-BASED as tagged per change; in-game acceptance OPEN (identity_edit.PROVEN).

Edit values per player (key = player id or "First Last"):
  {"born": "YYYY-MM-DD"} | {"jersey": n} | {"first": s, "last": s} | {"hometown": "TEXT", "region": code}
(born, jersey, names and hometown may be combined in one player's edit; they are applied in that order.)
Used through nhl27core.identity_edit (plan / plan_json / apply / build).
"""
from __future__ import annotations

import bisect  # noqa: F401
import collections
import datetime
import json
import struct
import unicodedata

from .franchise import GOALIE_BYTES
from .txwrite import Editor

PLAYER_ID, TDB_ID, STAFF_ID = 0xA086F262, 0x423A2DAC, 0x1B9A22BB
EPOCH = datetime.date(1900, 1, 1)
# ---- record offsets
O_HOME, L_HOME = 0x000, 40            # hometown char[40]
O_FIRST, L_FIRST = 0x028, 25          # first name char[25]
O_LAST, L_LAST = 0x041, 25            # last name char[25]
O_NICK = 0x05A                        # nickname char[25]
O_SURID = 0x090                       # u16 surname id (NAME-BASED: commentary audio)
O_DAY, O_MON, O_REGION, O_YEAR = 0x132, 0x133, 0x134, 0x135
O_DRAFT_PICK, O_DRAFT_RND, O_DRAFT_CLUB, O_DRAFT_YEAR = 0xA4, 0x152, 0x153, 0x154
O_J_CARD, O_J_NHL = 0x175, 0x176
O_UFA, O_PEAK = 0x1BB, 0x1D1
FA_AGE = 9106                         # PSO type 2 field "age-13": bit 91, width 6 (bits counted from the MSB of each u32)
MAX_NAME_BYTES = 24                   # 25-byte buffer, always NUL terminated
JERSEY_MIN, JERSEY_MAX = 1, 98
# age windows seen on the real saves (Apr 2027, Jul 2027): rostered skaters 17-42, rostered goalies 18-41, others 15-42 / 16-41
AGE_WINDOW = {("skater", True): (17, 42), ("goalie", True): (18, 41), ("skater", False): (15, 42), ("goalie", False): (16, 41)}


def hx(b): return bytes(b).hex()


def region_of(v): return v


class Plan:
    def __init__(self):
        self.edits = []        # per edit: dict(no, key, pid, who, spec, status OK/REFUSED, reasons, changes, notes)
        self.cur = None

    def begin(self, no, key, pid, who, spec):
        self.cur = dict(no=no, key=key, pid=pid, who=who, spec=spec, status="OK", reasons=[], changes=[], notes=[])
        self.edits.append(self.cur)
        return self.cur

    def refuse(self, why): self.cur["status"] = "REFUSED"; self.cur["reasons"].append(why)
    def note(self, t): self.cur["notes"].append(t)
    def ok(self): return all(e["status"] == "OK" for e in self.edits)


class _Sv:
    """The recipes' view of the manager's txwrite.Editor (one mutable copy of the player chunk and TDB)."""

    def __init__(self, ed: Editor):
        self.ed = ed
        self.pbuf, self.tbuf = ed.pbuf, ed.tbuf
        self.chunks = ed.fs.chunks
        self.T, self.db = ed.T, ed.db
        self.F = {n: t.f for n, t in ed.T.items()}
        self.day = ed.day
        self.P = {pid: (off, n, "goalie" if n == GOALIE_BYTES else "skater", name) for pid, (off, n, name) in ed.P.items()}
        self.byname = collections.defaultdict(list)
        for pid, (_, _, _, name) in self.P.items():
            self.byname[name].append(pid)

    def prec(self, pid):
        off, n = self.P[pid][0], self.P[pid][1]
        return self.pbuf[off:off + n]

    def pget(self, pid, o, n=1):
        off = self.P[pid][0]
        return int.from_bytes(self.pbuf[off + o:off + o + n], "little")

    def pname(self, pid):
        return self.P[pid][3]

    def get(self, tn, i, fn):
        return self.ed.get(tn, i, fn)

    def put(self, tn, i, fn, value):
        self.ed.put_row(tn, i, {fn: value})

    def roff(self, tn, i):
        return self.ed.roff(tn, i)

    def rg_dirty(self):
        self.ed._rg = None

    def sheet(self, club):
        return self.ed.sheet(club)

    def row_of(self, pid):
        return self.ed.row_of(pid)

    def club_abbr(self, c):
        return self.ed.club_abbr(c)


def _pso_records(sv):
    """{(type, key): [(n words, record index (unused), absolute offset, words)]} of the runtime DB in the player chunk."""
    ed = sv.ed
    ed.pbuf = sv.pbuf
    return {k: [(n, None, p, w) for n, p, w in lst] for k, lst in ed.rt_records().items()}

class Ctx:
    """One slot opened with everything the recipes need, plus lazily built indexes. Mutating (planned bytes go into sv.pbuf / sv.tbuf)."""

    def __init__(self, ed):
        self.sv = _Sv(ed)
        self.today = EPOCH + datetime.timedelta(days=self.sv.day)
        self._pso = None
        self._rookie = None
        self._stamp = None
        self._surid = None
        self._ialy = None
        self.orig_p = bytes(self.sv.pbuf)          # pristine player chunk (indexes must not see planned edits)
        self.rec_starts = sorted(off for off, n, k, nm in self.sv.P.values())
        self.rec_pid = {off: pid for pid, (off, n, k, nm) in self.sv.P.items()}

    # ---- player helpers
    def born_of(self, pid):
        sv = self.sv
        return datetime.date(1900 + sv.pget(pid, O_YEAR), sv.pget(pid, O_MON) + 1, sv.pget(pid, O_DAY) + 1)

    def age_on(self, born, day):
        return day.year - born.year - ((day.month, day.day) < (born.month, born.day))

    def kind(self, pid): return self.sv.P[pid][2]

    def sheet_rows(self, pid): return self.sv.row_of(pid)

    def lookup(self, key):
        sv = self.sv
        k = str(key).strip()
        if k.isdigit() and int(k) in sv.P: return int(k)
        ids = sv.byname.get(k, [])
        if len(ids) == 1: return ids[0]
        if not ids: raise KeyError(f"{key!r}: no such player")
        raise KeyError(f"{key!r}: {len(ids)} players with that name, use the player id: {ids}")

    # ---- runtime DB (PSO) type 2 records
    def pso(self):
        if self._pso is None:
            self._pso = _pso_records(self.sv)
        return self._pso

    def stamp_date(self):
        """date the cached FA ages (PSO type 2 'age-13') were computed on: best-fitting date over all type 2 records (VERIFIED 2,325 / 2,326
        on Jul 7 and Sep 13 2027 -> 2027-07-01; 1,307 / 1,307 on Apr 12 2027 -> 2026-09-16). Returns (first date, last date, matches, n)."""
        if self._stamp is None:
            pairs = []
            for (t, key), lst in self.pso().items():
                if t != 2 or key not in self.sv.P: continue
                for n, i, off, w in lst:
                    pairs.append((self.born_of(key), Editor.rt_field(w, FA_AGE) + 13))
            best, ds = -1, []
            d = self.today - datetime.timedelta(days=430)
            while d <= self.today:
                m = sum(1 for b, a in pairs if self.age_on(b, d) == a)
                if m > best: best, ds = m, [d]
                elif m == best: ds.append(d)
                d += datetime.timedelta(days=1)
            self._stamp = (ds[0], ds[-1], best, len(pairs))
        return self._stamp

    # ---- rookie store (draft-eligible pool in the staffing chunk): set of player ids
    def rookie_pids(self):
        if self._rookie is None:
            b = bytes(next(c["body"] for c in self.sv.chunks if c["id"] == STAFF_ID))
            P = self.sv.P
            best = (0, 0)
            for ph in range(30):
                k, run, n = ph, None, 0
                while k + 30 <= len(b):
                    pid = b[k + 0xC] | b[k + 0xD] << 8
                    if pid in P and pid > 0 and 0 < b[k + 0x18] <= 99 and b[k + 0x1B] <= 3:
                        if run is None: run, n = k, 0
                        n += 1
                        if n > best[0]: best = (n, run)
                    else: run = None
                    k += 30
            n, st = best
            self._rookie = {b[st + 30 * i + 0xC] | b[st + 30 * i + 0xD] << 8 for i in range(n)}
        return self._rookie

    def surname_ids(self):
        if self._surid is None:
            m = collections.defaultdict(collections.Counter)
            for pid, (off, n, k, nm) in self.sv.P.items():
                last = self.orig_p[off + O_LAST:off + O_LAST + L_LAST].split(b"\0")[0].decode("utf-8", "replace")
                v = struct.unpack_from("<H", self.orig_p, off + O_SURID)[0]
                if v: m[last][v] += 1
            self._surid = m
        return self._surid

    def history_copies(self, pid):
        """name copies the recipe does NOT touch: IALy rows (qFky = id + 1), staffing-chunk report records, xxMJ (retired players have no record)."""
        sv = self.sv
        out = {}
        t, f = sv.T["IALy"], sv.F["IALy"]
        out["IALy award rows (names + jersey + id)"] = sum(1 for i in range(t.cur_records) if sv.get("IALy", i, "qFky") == pid + 1)
        first = bytes(sv.prec(pid)[O_FIRST:O_FIRST + L_FIRST]).split(b"\0")[0]
        last = bytes(sv.prec(pid)[O_LAST:O_LAST + L_LAST]).split(b"\0")[0]
        pat = first.ljust(40, b"\0") + last.ljust(42, b"\0") + struct.pack("<I", pid)
        st = bytes(next(c["body"] for c in sv.chunks if c["id"] == STAFF_ID))
        out["staffing-chunk report records (first[40] last[42] id)"] = st.count(pat)
        return out


# ------------------------------------------------------------------------------------------------- helpers writing planned bytes
def put_player(ctx, plan, pid, off, new: bytes, field, status, why=""):
    sv = ctx.sv
    base = sv.P[pid][0]
    old = bytes(sv.pbuf[base + off:base + off + len(new)])
    if old == new: return
    sv.pbuf[base + off:base + off + len(new)] = new
    plan.cur["changes"].append(dict(area="player record", where=f"chunk 0xa086f262 +{base + off:#x} (record +{off:#x})", field=field,
                                    old=hx(old), new=hx(new), status=status, why=why))


def put_rgqy(ctx, plan, row, field, value, status):
    sv = ctx.sv
    old = sv.get("rgQY", row, field)
    if old == value: return
    f = sv.F["rgQY"][field]
    o = sv.roff("rgQY", row)
    sv.put("rgQY", row, field, value)
    sv.rg_dirty()
    plan.cur["changes"].append(dict(area="database", where=f"table rgQY row {row} (db body +{o:#x}, bits {f['bit']}..{f['bit'] + f['bits'] - 1} of the {sv.T['rgQY'].rec_bytes}-byte record)",
                                    field=field, old=str(old), new=str(value), status=status, why=""))


def put_pso_age(ctx, plan, pid, newage):
    sv = ctx.sv
    for n, i, off, w in ctx.pso().get((2, pid), []):
        old = Editor.rt_field(w, FA_AGE)
        new = newage - 13
        if old == new: continue
        before = bytes(sv.pbuf[off:off + 4 * n])
        bit, width = divmod(FA_AGE, 100)
        for k in range(width):
            b = bit + k
            wi, bi = divmod(b, 32)
            o = off + wi * 4
            wv = struct.unpack_from("<I", sv.pbuf, o)[0]
            m = 1 << (31 - bi)
            wv = (wv | m) if (new >> (width - 1 - k)) & 1 else (wv & ~m)
            struct.pack_into("<I", sv.pbuf, o, wv)
        plan.cur["changes"].append(dict(area="runtime DB (PSO)", where=f"chunk 0xa086f262 +{off:#x} (type 2 FREE_AGENT_STORAGE record, {n} words)",
                                        field="age-13 (bit 91, 6 bits)", old=f"{old} (age {old + 13})", new=f"{new} (age {newage})",
                                        status="VERIFIED relation (age on the stamp date); writer effect NAME-BASED", why=""))
        ctx._pso = None


# ------------------------------------------------------------------------------------------------- recipes
def recipe_born(ctx, plan, pid, val):
    sv = ctx.sv
    try:
        nb = datetime.date.fromisoformat(str(val))
    except ValueError:
        return plan.refuse(f"{val!r} is not a calendar date YYYY-MM-DD")
    if not 1900 <= nb.year <= 2100: return plan.refuse(f"year {nb.year} out of range")
    ob = ctx.born_of(pid)
    if nb == ob: return plan.note("already that date: no change")
    kind = ctx.kind(pid)
    rows = ctx.sheet_rows(pid)
    lo, hi = AGE_WINDOW[(kind, bool(rows))]
    age = ctx.age_on(nb, ctx.today)
    if not lo <= age <= hi:
        return plan.refuse(f"age {age} on {ctx.today} is outside the {lo}-{hi} the real saves show for a {'rostered ' if rows else 'club-less '}{kind}")
    dy = sv.pget(pid, O_DRAFT_YEAR)
    pick, rnd, dclub = sv.pget(pid, O_DRAFT_PICK, 2), sv.pget(pid, O_DRAFT_RND), sv.pget(pid, O_DRAFT_CLUB)
    first_elig = lambda b: b.year + 18 + ((b.month, b.day) > (9, 15))        # 18 on Sep 15 of the draft year (VERIFIED 4,243 of 4,527 drafted exactly here)
    e_old, e_new = first_elig(ob), first_elig(nb)
    undrafted_pool = dy != 255 and pick == 0 and rnd == 0 and dclub == 0xFF
    if dy != 255:
        if undrafted_pool and not rows and dy + 1900 >= ctx.today.year and e_new != e_old:
            return plan.refuse(f"he sits in the {dy + 1900} draft class (undrafted, no club); the new date moves his first eligible year {e_old} -> {e_new}, i.e. another class "
                               f"(+0x154, the central-scouting rookie store and the pick ownership would have to move with it): edit only within the same class")
        if dy + 1900 < e_new:
            return plan.refuse(f"he was drafted/eligible in {dy + 1900} but would only be 18 on Sep 15 {e_new}: the draft history +0x154 contradicts the new birth date")
        if dy + 1900 - e_new > 4:
            return plan.refuse(f"draft year {dy + 1900} would be {dy + 1900 - e_new} years after his first eligible year {e_new} (real saves: 0-4)")
        if pid in ctx.rookie_pids():
            plan.note("he is in the central-scouting rookie store (staffing chunk, 30-byte records): its base value used his age at class creation and is not rewritten (stale CSR)")
    # ---- the bytes
    put_player(ctx, plan, pid, O_DAY, bytes([nb.day - 1]), "birth day - 1 (+0x132)", "VERIFIED")
    put_player(ctx, plan, pid, O_MON, bytes([nb.month - 1]), "birth month - 1 (+0x133)", "VERIFIED")
    put_player(ctx, plan, pid, O_YEAR, bytes([nb.year - 1900]), "birth year - 1900 (+0x135)", "VERIFIED")
    # ---- UFA-eligibility year +0x1BB (stored, never recomputed over a season / rollover in the saves)
    ufa = sv.pget(pid, O_UFA)
    b_old = ob.year - 1900 + 27 + (ob.month >= 7)
    b_new = nb.year - 1900 + 27 + (nb.month >= 7)
    if ufa == b_old:
        new_ufa, why = b_new, "+0x1BB was on the age-27 rule (birth year + 27, +1 if born Jul-Dec; 89 % of skaters): re-derived"
    elif ufa == ob.year - 1900 + 26:
        new_ufa, why = nb.year - 1900 + 26, "+0x1BB was on the draft-pool rule (birth year + 26): re-derived"
    else:
        new_ufa, why = ufa + (nb.year - ob.year), "+0x1BB was neither base rule (7-year / ELC based): kept at the same offset from the birth year"
    if not 0 <= new_ufa <= 255: return plan.refuse("UFA year would leave the byte range")
    put_player(ctx, plan, pid, O_UFA, bytes([new_ufa]), "UFA-eligibility year - 1900 (+0x1BB)", "VERIFIED rule (3,733 / 4,181); writer effect NAME-BASED", why)
    # ---- cached age in the free-agent runtime record
    if (2, pid) in ctx.pso():
        s0, s1, m, n = ctx.stamp_date()
        a0, a1 = ctx.age_on(nb, s0), ctx.age_on(nb, s1)
        if a0 != a1:
            return plan.refuse(f"his FA record's cached age is stamped on a date between {s0} and {s1}; the new birthday falls inside that range")
        put_pso_age(ctx, plan, pid, a0)
    # ---- advisories
    if age >= 38: plan.note(f"age {age}: the game's retirement chance (by age and overall) applies from the next June roll")
    if (ctx.age_on(ob, ctx.today) >= 27) != (age >= 27):
        plan.note("crosses the age-27 line: the growth builder (growing vs peak state, peak age +0x1D1 rolled at 27) reads the new age at the next rollover; +0x1D1, ceiling and tier are not rewritten")
    if sv.pget(pid, O_PEAK) and age <= 25: plan.note("+0x1D1 (peak age) is non-zero but a player of this age never has one in the saves; harmless, left as is")
    plan.note("not changed on purpose: +0x154 draft year / +0xA4 pick / +0x128 first pro year / +0x12C waiver-eligible year (history: the game takes min(recomputed, stored)); +0x134 region; contract fields")


def recipe_jersey(ctx, plan, pid, val):
    sv = ctx.sv
    if isinstance(val, bool) or not isinstance(val, int): return plan.refuse(f"jersey must be an integer, got {val!r}")
    if val == 0: return plan.refuse("0 means no number; it never appears on a roster row (0 of 23,526 rows)")
    if val == 99: return plan.refuse("99 never appears on any club sheet (0 of 23,526 rows in 14 saves; the league-retired number) and the game's own free number search stops at 98")
    if not JERSEY_MIN <= val <= JERSEY_MAX: return plan.refuse(f"jersey must be {JERSEY_MIN}-{JERSEY_MAX}")
    rows = ctx.sheet_rows(pid)
    if len(rows) > 1: return plan.refuse(f"{len(rows)} live rgQY rows for this player (broken sheet), not editing")
    if rows:
        i, d = rows[0]
        club = d["BSXd"]
        clash = [(j, e) for j, e in sv.sheet(club) if e["tRVs"] == val and e["TWSX"] != pid]
        if clash:
            other = sv.pname(clash[0][1]["TWSX"]) if clash[0][1]["TWSX"] in sv.P else f"player {clash[0][1]['TWSX']}"
            return plan.refuse(f"#{val} is already worn on the {sv.club_abbr(club)} sheet by {other}: change his number first (uniqueness is per sheet)")
        put_rgqy(ctx, plan, i, "tRVs", val, "VERIFIED (signing writes it; unique per sheet in 23,526 rows)")
        put_player(ctx, plan, pid, O_J_NHL, bytes([val]), "NHL jersey (+0x176)", "VERIFIED (signing proof)")
        put_player(ctx, plan, pid, O_J_CARD, bytes([val]), "card jersey (+0x175)", "VERIFIED in-game (card #39 after a signing)")
    else:
        put_player(ctx, plan, pid, O_J_CARD, bytes([val]), "card jersey (+0x175)", "VERIFIED in-game for signings; no sheet to clash with")
        if sv.pget(pid, O_J_NHL): plan.note(f"no roster row (free agent / prospect / junior): +0x176 = {sv.pget(pid, O_J_NHL)} (last NHL number) left as is; "
                                           f"a later signing by the writer takes +0x176 as the wanted number")
        plan.note("no roster row: there is no sheet to keep the number unique; the signing writer picks the nearest free number when it is taken")
    if not plan.cur["changes"]: plan.note(f"already #{val} in every place: no change")
    for k, v in ctx.history_copies(pid).items():
        if "IALy" in k and v: plan.note(f"history, left as is: {v} {k} (stored jersey = number + 1)")


def clean_name(s, label, plan, allow_empty=False):
    if not isinstance(s, str): plan.refuse(f"{label} must be text"); return None
    s = unicodedata.normalize("NFC", s)
    if s != s.strip() or "  " in s: plan.refuse(f"{label}: leading / trailing / double spaces"); return None
    if (not s and not allow_empty): plan.refuse(f"{label} is empty"); return None
    if any(ord(c) < 32 or ord(c) == 127 for c in s): plan.refuse(f"{label}: control characters"); return None
    try: b = s.encode("utf-8")
    except UnicodeEncodeError: plan.refuse(f"{label}: not UTF-8 encodable"); return None
    if len(b) > MAX_NAME_BYTES: plan.refuse(f"{label}: {len(b)} UTF-8 bytes, the buffer holds {MAX_NAME_BYTES} (25 with the NUL; longest in the saves 22)"); return None
    return b


def recipe_names(ctx, plan, pid, first, last):
    sv = ctx.sv
    rec = sv.prec(pid)
    ofirst = bytes(rec[O_FIRST:O_FIRST + L_FIRST]).split(b"\0")[0]
    olast = bytes(rec[O_LAST:O_LAST + L_LAST]).split(b"\0")[0]
    nf = clean_name(first, "first name", plan) if first is not None else ofirst
    nl = clean_name(last, "last name", plan) if last is not None else olast
    if plan.cur["status"] != "OK": return
    if nf == ofirst and nl == olast: return plan.note("same name: no change")
    born = ctx.born_of(pid)
    dup = [q for q in sv.byname.get(f"{nf.decode()} {nl.decode()}", []) if q != pid and ctx.born_of(q) == born]
    if dup: return plan.refuse(f"another player ({sv.pname(dup[0])}, id {dup[0]}) already has this name and birth date: the manager's matching by name + birth date would break")
    if nf != ofirst: put_player(ctx, plan, pid, O_FIRST, nf.ljust(L_FIRST, b"\0"), "first name char[25]", "VERIFIED layout (UTF-8, NUL padded: 4,634 / 4,634)")
    if nl != olast:
        put_player(ctx, plan, pid, O_LAST, nl.ljust(L_LAST, b"\0"), "last name char[25]", "VERIFIED layout")
        ids = ctx.surname_ids().get(nl.decode())
        if ids and olast == nl: ids = None
        oid = struct.unpack_from("<H", rec, O_SURID)[0]
        if ids:
            nid = ids.most_common(1)[0][0]
            if len(ids) > 1: plan.note(f"surname exists with {len(ids)} ids {dict(ids)}: took the most common")
        else:
            nid = 0
        put_player(ctx, plan, pid, O_SURID, struct.pack("<H", nid), "surname id u16 (+0x090)", "NAME-BASED (one id per surname in 3,766 / 3,768 surnames; 0 = no id)",
                   "id of the same surname elsewhere in the save, else 0 (no recorded surname, as for generated juniors)")
    nick = bytes(rec[O_NICK:O_NICK + 25]).split(b"\0")[0]
    if nick: plan.note(f"nickname {nick.decode('utf-8', 'replace')!r} (+0x05A) is a separate field and is not changed")
    for k, v in ctx.history_copies(pid).items():
        if v: plan.note(f"history, left as is: {v} x {k}")


def recipe_hometown(ctx, plan, pid, text, region):
    sv = ctx.sv
    if text is not None:
        if not isinstance(text, str) or not text: return plan.refuse("hometown must be non-empty text")
        t = unicodedata.normalize("NFC", text).upper()
        b = t.encode("utf-8")
        if len(b) > 39: return plan.refuse(f"hometown is {len(b)} UTF-8 bytes; the field holds 39 + NUL (longest in the saves 27)")
        if any(ord(c) < 32 for c in t): return plan.refuse("control characters")
        put_player(ctx, plan, pid, O_HOME, b.ljust(L_HOME, b"\0"), "hometown char[40] (upper case)", "VERIFIED layout; game effect NAME-BASED")
    if region is not None:
        if isinstance(region, bool) or not isinstance(region, int) or not 0 <= region <= 127: return plan.refuse("region must be 0-127 (Canada 0-13, US 15-64, else a country code; 127 = unknown)")
        put_player(ctx, plan, pid, O_REGION, bytes([region]), "birthplace region code (+0x134)", "VERIFIED mapping (81 codes seen); game effect NAME-BASED")
    plan.note("nationality +0x16A (0 Canada, 14 USA, else a country code) is a separate field and is not changed")


RECIPES = {"born", "jersey", "first", "last", "hometown", "region"}


def plan_edits(ctx, edits):
    plan = Plan()
    for no, (key, spec) in enumerate(edits.items(), 1):
        try:
            pid = ctx.lookup(key)
        except KeyError as e:
            plan.begin(no, key, None, str(key), spec); plan.refuse(str(e.args[0])); continue
        plan.begin(no, key, pid, ctx.sv.pname(pid), spec)
        bad = set(spec) - RECIPES
        if bad: plan.refuse(f"unknown edit keys {sorted(bad)}"); continue
        n0 = len(plan.cur["changes"])
        buf_p, buf_t = bytes(ctx.sv.pbuf), bytes(ctx.sv.tbuf)       # an edit is all or nothing
        if "born" in spec: recipe_born(ctx, plan, pid, spec["born"])
        if "jersey" in spec and plan.cur["status"] == "OK": recipe_jersey(ctx, plan, pid, spec["jersey"])
        if ("first" in spec or "last" in spec) and plan.cur["status"] == "OK": recipe_names(ctx, plan, pid, spec.get("first"), spec.get("last"))
        if ("hometown" in spec or "region" in spec) and plan.cur["status"] == "OK": recipe_hometown(ctx, plan, pid, spec.get("hometown"), spec.get("region"))
        if plan.cur["status"] != "OK":
            ctx.sv.pbuf[:], ctx.sv.tbuf[:] = buf_p, buf_t
            ctx.sv.rg_dirty(); ctx._pso = None
            plan.cur["changes"] = []
    return plan


def print_plan(ctx, plan, out):
    for e in plan.edits:
        print(f"[{e['no']}] {e['who']} (id {e['pid']}) {json.dumps(e['spec'], ensure_ascii=False)}: {e['status']}", file=out)
        for r in e["reasons"]: print(f"      refused: {r}", file=out)
        for c in e["changes"]:
            print(f"      {c['area']:16} {c['where']}  {c['field']}: {c['old']} -> {c['new']}   [{c['status']}]", file=out)
            if c["why"]: print(f"      {'':16} ({c['why']})", file=out)
        for n in e["notes"]: print(f"      note: {n}", file=out)
    if any(c["area"] == "database" for e in plan.edits for c in e["changes"]):
        print("      + the database chunk needs every TDB CRC recomputed after an rgQY change; "
              "player-chunk edits need none", file=out)



# ------------------------------------------------------------------------------------------------- public API
BIO_KEYS = RECIPES


class BioPlan:
    def __init__(self, plan, ctx, path):
        self.plan, self.ctx, self.path = plan, ctx, path

    @property
    def edits(self):
        return self.plan.edits

    def ok(self):
        return self.plan.ok()

    @property
    def refusals(self):
        return [(e["pid"], e["status"], r) for e in self.plan.edits for r in e["reasons"]]


def make_editor(fs):
    """A txwrite.Editor on the CURRENT state of the open FranchiseSave (earlier apply() calls included)."""
    ed = Editor(fs)
    ed.pbuf = bytearray(fs.body)
    tc = next(c for c in fs.chunks if c["id"] == TDB_ID)
    ed.tbuf = bytearray(tc["body"])
    return ed


def plan_bio(fs, edits) -> BioPlan:
    ctx = Ctx(make_editor(fs))
    return BioPlan(plan_edits(ctx, edits), ctx, fs.slot)


def bio_plan_json(bp: BioPlan) -> str:
    """The plan as JSON text, without the trailing newline."""
    return f"slot {bp.path}  league date {bp.ctx.today}\n" + json.dumps(bp.plan.edits, indent=1, ensure_ascii=False, default=str)


def bio_report(bp: BioPlan) -> str:
    import io
    out = io.StringIO()
    print_plan(bp.ctx, bp.plan, out)
    return out.getvalue().rstrip("\n")
