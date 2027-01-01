"""Builds the app's tables and texts from the player's own copy of NHL 27.

The app ships no texts and no tables copied from the game. `build(game_folder, out_folder)` reads them once and writes the JSON
files the other modules load (nhl27core.gamedata). Files in nhl27core/data are the app's own; a text there that starts
with "@loc:" is the id of a text of the game and is replaced by the game's words here.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import struct
import time
from collections import defaultdict
from pathlib import Path

from . import beapro, packed, rosters
from .archive import GameFiles, GameFilesError
from .tables import read_brk, read_meta, read_strings, s16

FORMAT = 9                                  # raise it when a builder changes: the app then reads the game again
SHIPPED = Path(__file__).resolve().parents[1] / "data"
LOC = "@loc:"
BUILDERS = {}
ROSTER = f"default_roster/{rosters.NAME}"      # the default roster as a slot folder (nhl27core.gamefiles.rosters)


def builder(name):
    def add(fn):
        BUILDERS[name] = fn
        return fn
    return add


class Game:
    """The decoded game files the builders use, each read once."""

    def __init__(self, folder):
        self.files = GameFiles(folder)
        self._k, self._loc, self._meta = {}, None, None

    def tables(self, kernel):
        if kernel not in self._k:
            self._k[kernel] = read_brk(self.files.read(self.files.find(f"/{kernel}.brk")))
        return self._k[kernel]

    def table(self, kernel, index):
        return next(t for t in self.tables(kernel) if t.index == index)

    def named(self, kernel, name):
        return [c[0] for c in next(t for t in self.tables(kernel) if t.name == name).cells]

    def raw(self, kernel, index):
        return [c[0] for c in self.table(kernel, index).cells]

    def rows(self, kernel, index):
        return [s16(r) for r in self.raw(kernel, index)]

    @property
    def loc(self):
        if self._loc is None:
            self._loc = read_strings(self.files.read(self.files.find("loc/eng_us.db")))
        return self._loc

    @property
    def meta(self):
        if self._meta is None:
            self._meta = read_meta(self.files.read(self.files.find("nhl_game-meta.xml")))
        return self._meta

    def code(self, table, field):
        return next(f for t, f, _tn, fn, _lo in self.meta if t == table and fn == field)


# ------------------------------------------------------------------------------------------------ logos and faces
@builder("pictures.json")
def _pictures(g):
    from .. import media, tdb
    from . import pictures
    out = pictures.catalog(g.files)
    teams = tdb.TDB(g.files.read(g.files.find("t3db/nhl_game.db"))).table("ttOk")
    clubs = out["clubs"] = {}
    for i in range(teams.cur_records):
        name, art = teams.text(i, "nHXc"), teams.get(i, "rnOl")
        if str(art) in out["logo"]:
            clubs.setdefault(media.norm(name), art)
    return out


@builder("jerseys.json")
def _jerseys(g):
    from .. import media, tdb
    from . import jerseys
    db = tdb.TDB(g.files.read(g.files.find("t3db/nhl_game.db")))
    return jerseys.catalog(g.files, g.meta, g.loc, db, media.norm)


@builder("surnames.json")
def _surnames(g):
    """{last name: [its number, number of its recording or 0]}: what the commentators can say. Number 1 stands for every other name."""
    from .. import tdb
    meta = {name: code for table, code, title, name, _low in g.meta if title == "playernames"}
    table = next(table for table, _c, title, _n, _l in g.meta if title == "playernames")
    t, out = tdb.TDB(g.files.read(g.files.find("t3db/nhl_game.db"))).table(table), {}
    for i in range(t.cur_records):
        if t.get(i, meta["isfirstname"]):
            continue
        name, new = t.text(i, t.f[meta["name"]]).casefold(), [t.get(i, meta["surnameid"]), t.get(i, meta["audioid"])]
        old = out.get(name)
        if name and (old is None or (bool(new[1]), new[0] > 1) > (bool(old[1]), old[0] > 1)):
            out[name] = new
    return out


# ------------------------------------------------------------------------------------------------ contracts, free agency
@builder("contract_ask.json")
def _ask(g):
    e77 = g.rows("enhancedkernel", 77)
    return {"e74": g.rows("enhancedkernel", 74), "e77": {str(r): e77[r] for r in (8, 9)},
            "e79": g.rows("enhancedkernel", 79)[:5], "e60_1": g.rows("enhancedkernel", 60)[1],
            "l46": g.rows("legacybrkfeatureskernel", 46)[:2], "l73": g.rows("legacybrkfeatureskernel", 73),
            "sheetBase": [0, 1575970, 2387833, 4775667, 7163499, 9551333, 11939167]}


@builder("fa_kernel.json")
def _fa(g):
    return {"t": {str(t): [s16(r) for r in g.table("enhancedkernel", t).spans()]
                  for t in (14, 15, *range(16, 28), 55, 77)}}


# ------------------------------------------------------------------------------------------------ lines, chemistry, staff
@builder("autolines.json")
def _autolines(g):
    want = {"coachingkernel": (7, 13, 20, 37, 73, 74, 75, 76, 77, 78, 79), "enhancedkernel": (60, 66, 75, 79, 83),
            "legacybrkfeatureskernel": (14, 15, 18), "xfactorskernel": (2, 3)}
    return {k: {str(i): g.table(k, i).spans() for i in idx} for k, idx in want.items()}


@builder("chemistry.json")
def _chemistry(g):
    out = {f"T{i}": g.table("coachingkernel", i).spans() for i in (6, 7, 20, 37, 82, 83, 84)}
    out["XF0"] = [s16(r) for r in g.table("xfactorskernel", 0).spans()]
    out["rgQY"] = {fn: f for t, f, _tn, fn, _lo in g.meta if t == "rgQY"}
    return out


@builder("staff.json")
def _staff(g):
    want = {0: [75], 9: [0, 1], 13: [0, 1], 15: range(17), 19: range(11), 21: range(26), 25: range(121), 70: range(23, 30)}
    out = {}
    for t, rows in want.items():
        raw = g.raw("coachingkernel", t)
        out[str(t)] = {str(r): raw[r] for r in rows}
    return {"tables": out}


# ------------------------------------------------------------------------------------------------ growth, health, morale
@builder("growth_tables.json")
def _growth(g):
    return {"GD": g.named("progression", "Growth_Dat"), "DV": g.named("progression", "DeclineVal")}


@builder("inseason.json")
def _inseason(g):
    e79 = g.rows("enhancedkernel", 79)
    return {"T9": g.rows("progression", 9)[:77], "T79": {str(r): e79[r] for r in (0, 3, 4)},
            "T60_1": g.rows("enhancedkernel", 60)[1]}


@builder("retire.json")
def _retire(g):
    gd = g.named("progression", "Growth_Dat")
    return {"RT": g.named("progression", "Retirement"), "GD0": gd[0], "GD15": gd[15]}


@builder("injury.json")
def _injury(g):
    types = {}
    for ti in (109, 111):
        rows = g.table("enhancedkernel", ti).spans()
        for k in range(0, len(rows), 15):
            head, days, playable = rows[k:k + 3]
            types[str(head[0])] = {"days": [[days[2 * i], days[2 * i + 1]] for i in range(4)], "playable": playable[0]}
    detailed = [1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 10, 10, 11, 11, 12, 12, 13, 13, 14, 15, 15, 16, 16, 17, 17, 18, 18, 19, 19,
                *range(20, 35)]
    return {"detailedToType": detailed, "types": types}


@builder("morale.json")
def _morale(g):
    t25 = [s16(r) for r in g.table("moralekernel", 25).spans()]
    t38 = [s16(r) for r in g.table("playermorale", 38).spans()]

    def event(e):
        return {"base": t38[3 * e], "chance": t38[3 * e + 1][0], "mult": t38[3 * e + 2]}
    return {"t25": {"morale": t25[0], "change": t25[1], "ovr": t25[7], "neg": t25[8], "pos": t25[9]},
            "games": {"win": event(14), "loss": event(15), "otl": event(16),
                      "poWin": event(4), "poLoss": event(5), "poOtl": event(6)}}


# ------------------------------------------------------------------------------------------------ trades, picks, draft
@builder("trade_value_t74.json")
def _t74(g):
    return {"rows": g.rows("legacybrkfeatureskernel", 74)}


@builder("trade_value_extra.json")
def _trade_extra(g):
    xf = {}
    for table, size, bonus in ((0, 14, 12), (1, 5, 3)):
        c = g.raw("xfactorskernel", table)
        for k in range(len(c) // size):
            xf[c[size * k][0]] = c[size * k + bonus][0]
    return {"t73": g.rows("legacybrkfeatureskernel", 73)[:205], "t19": g.rows("moralekernel", 19)[:12],
            "xf": {str(k): v for k, v in sorted(xf.items())}}


@builder("trade_rule_b.json")
def _trade_rule(g):
    return {"medium": g.rows("gmbrain", 3), "eval": g.rows("gmbrain", 4), "easy": g.rows("gmbrain", 1),
            "hard": g.rows("gmbrain", 2)}


@builder("tradeinterest.json")
def _tradeinterest(g):
    t = [g.raw("gmbrain", 14 + i) for i in range(6)]
    return {"row0": {str(i): t[i][0] for i in range(6)}, "role": {str(i): [t[i][r][0] for r in (19, 20, 21)] for i in range(6)}}


@builder("pick_value.json")
def _pick_value(g):
    td = g.rows("gmbrain", 21)
    return {"t97": g.rows("enhancedkernel", 97)[:14], "t90": g.rows("enhancedkernel", 90),
            "td": {str(r): td[r] for r in (46, 47, 48, 49)}}


@builder("csr_trend.json")
def _csr(g):
    return {"t44": g.rows("scoutingkernel", 44)}


@builder("expansion.json")
def _expansion(g):
    return {"T5": g.raw("gmbrain", 5), "T6": g.raw("gmbrain", 6)}


# ------------------------------------------------------------------------------------------------ owner, scouting, settings
@builder("owner.json")
def _owner(g):
    want = {27, 28, 30, 36, 41, 42, 44, 59, 39, 58, 9, 48, 85, 25, 68, 13, 43, 10, 73, 83, 49, 1, 2, 4, 3}
    tables = {}
    for t in g.tables("franchisemode"):
        if t.index in want:
            starts = sorted(set(t.offsets))
            end = dict(zip(starts, starts[1:] + [len(t.data)]))
            fix = s16 if not t.signed and t.width == 2 else list
            tables[str(t.index)] = {"name": t.name, "rows": t.rows, "columns": t.columns,
                                    "cells": [fix(t.data[o:end[o]]) for o in t.offsets]}
    names = (("sbGR", "arenaid"), ("sbGR", "avgattendance"), ("PSFv", "arenaname"), ("PSFv", "maxattendance"), ("PSFv", "index"))
    return {"tables": tables, "tdb": {f"{t}.{n}": g.code(t, n) for t, n in names}}


@builder("scouting_labels.json")
def _scouting(g):
    loc = g.loc

    def group(prefix):
        return {k[len(prefix):]: v for k, v in sorted(loc.items()) if k.startswith(prefix)}
    return {**json.loads((SHIPPED / "scouting_codes.json").read_text(encoding="utf-8")),
            "style": [loc[f"TXT_ARCHETYPE_WIDGET_{i}"] for i in range(13)],
            "tier": {p: [loc[f"TXT_GROWTH_TIER_{p}_{t}"] for t in range(10)] for p in ("FWD", "DEF", "GOA")},
            "unknown": loc["TXT_GROWTH_TIER_INVALID"],
            "variance": {str(v): loc.get(f"TXT_VARIANCE_{n}", n.title())
                         for v, n in ((4, "EXACT"), (0, "MIN"), (1, "MED"), (2, "MAX"), (3, "UNKNOWN"))},
            "trait": group("TXT_TRAIT_ANALYSIS_"), "likeness": group("TXT_PLAYS_LIKENESS_"),
            "gem": loc["TXT_GEM"], "bust": loc["TXT_Bust"],
            "t47": g.raw("scoutingkernel", 47)[:9], "t33r13": g.raw("scoutingkernel", 33)[13]}


@builder("fog.json")
def _fog(g):
    text = g.files.read(g.files.find("setting_csv/setting.csv")).decode("utf-8-sig")
    return {"settingIds": sorted(int(r["id"]) for r in csv.DictReader(io.StringIO(text))),
            **json.loads((SHIPPED / "fog_order.json").read_text(encoding="utf-8"))}


@builder("field_names.json")
def _fields(g):
    out = defaultdict(dict)
    for t, f, _tn, fn, lo in g.meta:
        out[t][f] = [fn, lo]
    return out


# ------------------------------------------------------------------------------------------------ conversations
def _records(table):
    c = table.cells
    groups = defaultdict(list)
    for k in range(table.rows // 9):
        r = [[x - (1 << 32) if x >= 1 << 31 else -1 if table.width == 2 and x == 0xFFFF else x for x in c[k * 9 + j][0]]
             for j in range(9)]
        r = [v[0] if len(v) == 1 else v for v in r]
        groups[r[0]].append(r)
    return groups


def _chance(r):
    op, v = r[3][1], (r[4][0] if isinstance(r[4], list) else r[4])
    return max(0, min(100, 100 - v if op in (1, 2) else 1 if op in (0, -1) else 99 if op == 5 else v))


def _compact(r):
    kind, i = r[2]
    v1, v2 = r[4] if isinstance(r[4], list) else (r[4], None)
    af, at = r[7] if isinstance(r[7], list) else (r[7], r[7])
    return [r[1], kind, i, r[3][1], r[3][3], v1, v2, r[5][1] if isinstance(r[5], list) else -1, r[6][1], r[6][3], af, at,
            _chance(r) if (kind, i) == (102, 1) else None]


@builder("convo_data.json")
def _convos(g):
    out = resolve(json.loads((SHIPPED / "convo_map.json").read_text(encoding="utf-8")), g.loc)
    for who, tables in {"Players": {"promise": 362, "reply": 365, "gate": 366},
                        "Coach": {"promise": 305, "reply": 308, "gate": 309}}.items():
        for role, ti in tables.items():
            out[who][role] = {str(k): [_compact(r) for r in rs]
                              for k, rs in sorted(_records(g.tables("conversationkernel")[ti]).items())}
    t9, t13 = g.raw("coachingkernel", 9), g.raw("coachingkernel", 13)
    return {**out, "t84": g.raw("enhancedkernel", 84)[:11], "coach_xp_levels": g.raw("coachingkernel", 0)[75],
            "coach_t9": t9[:2], "coach_t13": t13[:2]}


@builder("talk_trees.json")
def _talks(g):
    out = resolve(json.loads((SHIPPED / "talk_options.json").read_text(encoding="utf-8")), g.loc)
    for name, ti, key in (("T365", 365, "reply"), ("T366", 366, "gate3")):
        rec = _records(g.tables("conversationkernel")[ti])
        want = {o[key] for o in out["options"] if o[key] not in (None, -1, 0)}
        out[name] = {str(k): [_compact(r) for r in rec.get(k, [])] for k in sorted(want)}
    return out


# ------------------------------------------------------------------------------------------------ the app's own files with game words
def resolve(x, loc):
    if isinstance(x, dict):
        return {k: resolve(v, loc) for k, v in x.items()}
    if isinstance(x, list):
        return [resolve(v, loc) for v in x]
    if isinstance(x, str) and LOC in x:
        return re.sub(LOC + r"([^@]+)@", lambda m: loc.get(m[1], m[1]).strip(), x)
    return x


@builder("strategy.json")
def _strategy(g):
    """The app's own list of tactics, with what the game's tables say: the playbooks, what each one offers, the save's field codes."""
    def rows(name):
        return list(csv.DictReader(io.StringIO(g.files.read(g.files.find(name)).decode("utf-8-sig"))))
    out = resolve(json.loads((SHIPPED / "strategy.json").read_text(encoding="utf-8")), g.loc)
    offers = {(int(r["StrategyId"]), int(r["OptionValue"])): r for r in rows("strategyoptions.csv")}
    out["playbooks"] = []
    for book in rows("strategyplaybook.csv"):
        n, menu = int(book["PlaybookId"]), defaultdict(list)
        for key, e in out["entries"].items():
            if e["kind"] != "option" or any(offers.get(at, {}).get(f"Playbook{n}") == "1" for at in zip(e["ids"], e["values"])):
                menu[e["category"]].append(key)
        out["playbooks"].append({"id": n, "name": g.loc.get(book["PlaybookName"], book["PlaybookName"]).strip(),
                                 "style": g.loc.get(book["PlaybookShortDescription"], "").strip(), "menu": menu})
    out["qfuj"] = {name: code for table, code, _table_name, name, _low in g.meta if table == "QfUJ"}
    return out


for _name in ("settings_strip.json", "rating_labels.json"):
    BUILDERS[_name] = (lambda n: lambda g: resolve(json.loads((SHIPPED / n).read_text(encoding="utf-8")), g.loc))(_name)
BUILDERS.update(beapro.FILES)
BUILDERS.update(rosters.FILES)


def signature(game_folder) -> list:
    """Changes when the game is updated; [] when the folder can't be reached."""
    out = []
    for name in ("Data", "Patch"):
        try:
            size, changed = packed.stamp(Path(game_folder) / name / "layout.toc")
            out.append([name, size, changed // 10**9])
        except OSError:
            pass
    return out


def _patient(step):
    """Windows refuses to replace or remove a file another program reads just then (a second start of the app, a virus scanner)."""
    for _ in range(50):
        try:
            return step()
        except PermissionError:
            time.sleep(0.2)
    return step()


def build(game_folder, out_folder, progress=None) -> dict:
    """Write every file into out_folder (created; the marker `built.json` goes last). Returns the marker. The files are worked out
    first and then written in one go under names of this process, so two starts at the same time do not disturb each other."""
    out = Path(out_folder)
    out.mkdir(parents=True, exist_ok=True)
    marker, files, now = out / "built.json", {}, signature(game_folder)
    g = Game(game_folder)
    try:
        for i, (name, fn) in enumerate(BUILDERS.items()):
            if progress:
                progress(i, len(BUILDERS) + 1, name)
            try:
                data = fn(g)
            except (KeyError, IndexError, StopIteration, ValueError, AssertionError) as e:
                raise GameFilesError(f"this version of the game stores its tables differently ({name}: {type(e).__name__})") from e
            files[name] = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        if progress:
            progress(len(BUILDERS), len(BUILDERS) + 1, ROSTER)
        try:
            slot = rosters.default_slot(g, max((when for _name, _size, when in now), default=0))
        except (GameFilesError, LookupError, ValueError, RuntimeError, struct.error):
            slot = {}                                                       # everything else works without it; the Rosters page says so
        files.update({f"{ROSTER}/{name}": content for name, content in slot.items()})
    finally:
        g.files.close()
    info = {"format": FORMAT, "files": sorted(BUILDERS), "game": str(game_folder), "signature": now, "roster": bool(slot)}
    _patient(lambda: marker.unlink(missing_ok=True))
    if not slot:
        shutil.rmtree(out / ROSTER, ignore_errors=True)                     # of the game before its update
    for name, content in [*files.items(), (marker.name, json.dumps(info).encode())]:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        tmp = out / f"{name}.{os.getpid()}.tmp"
        tmp.write_bytes(content)
        _patient(lambda: tmp.replace(out / name))
    if progress:
        progress(1, 1, "")
    return info
