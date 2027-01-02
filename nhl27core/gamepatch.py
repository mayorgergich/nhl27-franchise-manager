"""Gameplay presets as a patch file for Faceoff's --game-patch. The game is only read, never changed.

A preset (.nhl27preset, JSON) holds only names and new numbers. The old bytes come from the player's own eboot.bin, so a
finished patch file contains bytes of the game and is not for sharing.

How: the game creates each value in its start code (default, minimum, maximum, name, constructor call; `Game.at_call`). Whole numbers and on/off values stand in the instruction
and are changed there. Decimals are loaded from read-only data shared with other values: only the address in that one load is
changed, to a place that already holds the wanted number, else to a page of new memory (NEW). A switch that is off is made
by xor r8d,r8d; mov r8b,1 has the same 3 bytes and takes its place: the constructor keeps only the low byte of r8, and r8 does
not outlive the call. Where a number has no room of its own (most that are 0, and those set together with their minimum or
maximum), the call goes through a few bytes of new code (`_step`) that put the wanted number in and go on to the constructor.
A name the game uses twice is one setting when both are alike, else the second is name:2. `compare` finds the same kind of change in a
copy of the game that was tuned with another tool. Faceoff loads one patch file per start, so `join` puts the
presets and another mod's part (the Music Manager's) into one. Played with on 2026-12-31: puck presets, also together
with the music, and new decimals. tests/test_gamepatch.py"""
from __future__ import annotations

import json
import os
import re
import struct
from pathlib import Path
from typing import NamedTuple

from nhl27core import tuningtext

BUILT_IN = Path(__file__).resolve().parent / "data" / "presets"
RCX, RDX, RSI, R8, R9, XMM = 1, 2, 6, 8, 9, 16                              # register numbers used by decode: 0-15 whole, 16-31 decimal
NEW = 0x5FFFC000                                            # one page for decimals the game does not have and for our steps; the Music Manager's memory starts after it
PAGE = 0x4000
BACK = 256                                                  # bytes of code read before a call
MAX_FILE = 2_000_000                                        # bytes of a preset file
LEA = re.compile(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]")       # lea reg, [rip + d]
SECOND = re.compile(r"g[A-Z]\w+", re.ASCII)                 # a label that is one of the game's names
CALL = re.compile(rb"\xe8")
KEPT = {3, 5, 12, 13, 14, 15}                                # registers that keep their value over a call
OFF, ON = b"\x45\x31\xc0", b"\x41\xb0\x01"                 # xor r8d,r8d and mov r8b,1: a switch that is off, and the same one on
KNOWN = {"gPuckCoefRest": "float", "gPuckRolledBackMinFramesForRollbackShot": "int", "gCFEnableEASHLInstruction": "bool"}


class Refused(Exception):
    """A preset or patch part that must not be used; the text says why."""


class Game:
    def __init__(self, root, like=None):
        """`like`: the version is that of this other Game when the folder does not say it (a lone eboot.bin)."""
        try:
            with open(os.path.join(root, "sce_sys", "param.json"), encoding="utf-8-sig") as f:
                d = json.load(f)
            self.title, self.version = str(d["titleId"]), str(d["contentVersion"])
        except FileNotFoundError:
            if like is None:
                raise
            self.title, self.version = like.title, like.version
        with open(os.path.join(root, "eboot.bin"), "rb") as f:
            self.m = m = f.read()
        self._types = self._found = None
        self._how = {}                                       # {constructor call: what `at_call` needs to know from the code before}
        if m[:4] == b"\x7fELF":                              # on its own, not in a container
            phoff, = struct.unpack_from("<Q", m, 32)
            heads = [struct.unpack_from("<IIQQQQ", m, phoff + 56 * i) for i in range(struct.unpack_from("<H", m, 56)[0])]
            self.segments = [(va, size, place, rights) for kind, rights, place, va, _, size in heads if kind == 1 and size]
            self.code = next(s for s in self.segments if s[3] & 1)
            return
        if m[:4] not in (b"\x54\x14\xf5\xee", b"\x4f\x15\x3d\x1d"):     # two kinds of container with the same layout
            raise Refused("eboot.bin is not a decrypted PS5 program")
        count, = struct.unpack_from("<H", m, 0x18)
        elf = 0x20 + 32 * count
        if m[elf:elf + 4] != b"\x7fELF":
            raise Refused("eboot.bin cannot be read")
        phoff, = struct.unpack_from("<Q", m, elf + 32)
        self.segments = []                                  # (address, size, place in the file, flags)
        for i in range(count):
            flags, place, stored, size = struct.unpack_from("<4Q", m, 0x20 + 32 * i)
            if not flags & 0x800:                           # not the contents of a program segment
                continue
            kind, rights, _, va, _, filesz = struct.unpack_from("<IIQQQQ", m, elf + phoff + 56 * (flags >> 20 & 0xFFF))
            if kind == 1:
                if stored != size or size != filesz:
                    raise Refused("eboot.bin is compressed")
                self.segments.append((va, filesz, place, rights))
        self.code = next(s for s in self.segments if s[3] & 1)

    def place(self, va, size):
        for start, length, place, _ in self.segments:
            if start <= va and va + size <= start + length:
                return place + va - start
        raise Refused("address outside the program")

    def read(self, va, size):
        p = self.place(va, size)
        return self.m[p:p + size]

    def find_all(self, data, segment):
        start, size, place, _ = segment
        i = self.m.find(data, place, place + size)
        while i >= 0:
            yield start + i - place
            i = self.m.find(data, i + 1, place + size)

    def names(self, wanted):
        """{name: addresses in the code that point at it with lea reg,[rip+d]}"""
        texts = {}
        for name in wanted:
            for s in self.segments:
                if not s[3] & 3:                            # read-only data
                    for va in self.find_all(b"\0" + name.encode("ascii") + b"\0", s):
                        texts[va + 1] = name
        out = {name: [] for name in wanted}
        for va, lea in self._leas(texts):
            out[texts[va]].append(lea)
        return out

    def _leas(self, wanted):
        """(address, place) of every lea reg,[rip+d] in the code that points at one of these addresses."""
        start, size, place, _ = self.code
        number, m, off = struct.Struct("<i").unpack_from, self.m, start - place
        for x in LEA.finditer(m, place, place + size - 4):
            i = x.start()
            va = number(m, i + 3)[0] + i + 7 + off
            if va in wanted:
                yield va, i + off

    def types(self):
        """{address of a constructor: "float" | "int" | "bool"}, found with one value known to be of each type."""
        if self._types is None:
            self._types = {}
            leas = self.names(KNOWN)
            for name, kind in KNOWN.items():
                for lea in leas[name]:
                    at = lea
                    while (x := decode(self.m, self.place(at, 16))) and x[1] != "call":
                        at += x[0]
                    if x:
                        self._types[at + 5 + x[2]] = kind
            if sorted(self._types.values()) != sorted(KNOWN.values()):
                raise Refused("this version of the game is not known")
        return self._types

    def call_type(self, at):
        """The type of value the instruction at this address creates, or None."""
        try:
            p = self.place(at, 5)
        except Refused:
            return None
        return self.types().get(at + 5 + struct.unpack_from("<i", self.m, p + 1)[0]) if self.m[p] == 0xE8 else None

    def setting(self, name):
        """The Setting with this name."""
        found = self.catalogue()
        for x in alike([p[0] for p in found.get(plain(self.others().get(name, name)), [])]):
            if x.name == self.others().get(name, name):
                return x
        raise Refused(f"{name}: not set in the way this tool understands")

    def at_call(self, call, name=None, start=None):
        """The Setting created by the constructor call at this address, or None when its code is not understood.

        The instructions before the call are read back to the call before it: the longest run that ends exactly here.
        `name`: its address, for when it was put in its register before that. `start`: where the code is known to begin."""
        kind = self.call_type(call)
        if kind is None:
            return None
        back = min(BACK, call - self.code[0]) if start is None else call - start
        p0 = self.place(call - back, back or 1)
        reach, first = {back: None}, back
        if start is not None:
            first = 0
            while first < back:
                reach[first] = x = decode(self.m, p0 + first)
                first += x[0]
            first = 0
        for i in range(back - 1, -1, -1) if start is None else ():
            x = decode(self.m, p0 + i)
            if x and i + x[0] in reach:
                if x[1] == "call":
                    continue
                reach[i], first = x, i
        regs, stack, i = {}, [], first
        while i < back:
            n, op, *v = reach[i]
            at = call - back + i
            if op == "lea":
                regs[v[0]] = ("address", at + n + v[1], None)
            elif op == "load":
                regs[v[0]] = ("load", at + n + v[1], at)
            elif op == "shared":                            # an instruction that `make` leaves alone
                regs[v[0]] = ("load", at + n + v[1], None)
            elif op == "imm":
                if len(v) == 2:
                    regs[v[0]] = ("number", v[1], at + n - 4)
                elif v[2] == "byte" and kind != "bool":
                    regs[v[0]] = None                       # the rest of the register is not known
                else:
                    regs[v[0]] = ("number", v[1], at if kind == "bool" and self.read(at, 3) in (OFF, ON) else None)
            elif op == "mov":
                regs[v[0]] = regs.get(v[1])
            elif op == "push":
                stack.append(v[0])
            elif op == "top":                               # written to the place the last push would use
                stack = [v[0]]
            elif op == "lost":                              # from a place that is not followed
                regs[v[0]] = None
            i += n
        x = regs.get(RDX)
        name = x[1] if x and x[0] == "address" else name
        if not name:
            return None

        def value(x):
            if not x:
                return None
            if x[0] == "load":
                return struct.unpack("<f", self.read(x[1], 4))[0]
            return None if x[0] != "number" else float(x[1]) if kind == "float" else x[1]
        try:
            text = self.text(name)
            first, low, high = (regs.get(r) for r in ((XMM, XMM + 1, XMM + 2) if kind == "float" else (R8, R9, None)))
            default, least, most = value(first), value(low), value(high) if kind == "float" else stack[-1] if stack else None
        except Refused:
            return None
        if default is None:
            return None
        if kind == "bool":
            default, least, most = bool(default), None, None
        where = first[2]                                    # a number that is 0 has no place of its own to change
        if where is not None and [r for r in regs.values() if r].count(first) > 1:
            where = None                                    # the same instruction sets the minimum or maximum too
        return Setting(text, kind, default, least, most, where, call)

    def catalogue(self):
        """{the game's name: [(Setting, group, label) of every place that uses it]}, read once.

        The group (rsi) often sits in a register that keeps its value over many calls, the name (rdx) sometimes, so the code is
        also followed forwards from one call to the next; where that breaks off the group is "" (never a guess)."""
        if self._found is None:
            found, saved, last = {}, {}, None
            for call in self._calls():
                if last is None or not self._follow(last, call, saved):
                    saved = {}
                    back = self._back(call)
                    self._follow(back, call, saved)
                    start = None
                else:
                    start = saved.pop("start")
                saved.pop("start", None)
                last = call
                how = self._how[call] = (saved.get(RDX), start)
                s = self.at_call(call, *how)
                group, label = saved.get(RSI), saved.get(RCX)
                for r in [r for r in saved if r not in KEPT]:
                    del saved[r]
                if s:
                    found.setdefault(s.name, []).append((s, self._words(group), self._words(label)))
            self._found = found
        return self._found

    def others(self):
        """{second name: name}: some settings carry another one of the game's names as their label, and other tools list them by it."""
        found, out = self.catalogue(), {}
        for name, places in found.items():
            for _, _, label in places:
                if label not in found and SECOND.fullmatch(label):
                    out.setdefault(label, set()).add(name)
        return {label: min(names) for label, names in out.items() if len(names) == 1}

    def all_settings(self):
        """Every setting that can be changed: [(Setting, group, label)], in the order of the names."""
        out = []
        for name, places in self.catalogue().items():
            words = {s.call: (g, nice_name(name) if label in ("", name) else label) for s, g, label in places}
            out += [(s, *words[s.call]) for s in alike([p[0] for p in places])]
        return sorted(out, key=lambda x: x[0].name.lower())

    def _words(self, va):
        try:
            t = self.text(va) if va else ""
        except (Refused, ValueError):
            return ""
        return t if len(t) < 120 and t.isprintable() else ""

    def _calls(self):
        """The places of all constructor calls, in order."""
        start, size, place, _ = self.code
        types, number, m, off = self.types(), struct.Struct("<i").unpack_from, self.m, start - place
        return [x.start() + off for x in CALL.finditer(m, place, place + size - 4) if number(m, x.start() + 1)[0] + x.start() + 5 + off in types]

    def _back(self, call):
        """The earliest place from which the code can be read in one go up to this call (at most BACK bytes before it)."""
        p, good = self.place(call, 1), {call}
        first = call
        for at in range(call - 1, max(call - BACK, self.code[0]) - 1, -1):
            x = decode(self.m, p + at - call)
            if x and at + x[0] in good and x[1] != "call":
                good.add(at)
                first = at
        return first

    def _follow(self, at, end, regs):
        """Reads the code from `at` to `end`, keeping the addresses loaded into registers in `regs`, and where it goes on after
        the last call before `end` as "start". False: lost the thread."""
        if end - at > 4096:
            return False
        p, regs["start"] = self.place(at, 1) - at, at
        while at < end:
            x = decode(self.m, p + at)
            if x is None:
                return False
            n, op, *v = x
            if op == "call":
                for r in [r for r in regs if r not in KEPT]:
                    del regs[r]
                regs["start"] = at + n
            elif op == "lea":
                regs[v[0]] = at + n + v[1]
            elif op == "mov" and v[1] in regs:
                regs[v[0]] = regs[v[1]]
            elif op in ("mov", "imm", "load", "shared", "lost"):
                regs.pop(v[0], None)
            at += n
        return at == end

    def text(self, va):
        p = self.place(va, 1)
        return self.m[p:self.m.index(b"\0", p)].decode("latin1")

    def constant(self, value):
        """A 4-byte aligned place in the read-only data that already holds this number; None = there is none."""
        for s in self.segments:
            if not s[3] & 3:
                for va in self.find_all(struct.pack("<f", value), s):
                    if va % 4 == 0:
                        return va
        return None


class Setting(NamedTuple):
    """One value of the game's start code. `where` = the instruction (decimals, switches that are off) or the 4 bytes
    (others) that set it, None = it has no place of its own. `twin` = the same value once more."""
    name: str
    type: str
    default: object
    least: object
    most: object
    where: int | None
    call: int
    twin: Setting | None = None


def plain(name) -> str:
    """The game's own name of a setting: without the :2 of a name that it uses twice."""
    return name.partition(":")[0]


def alike(places) -> list[Setting]:
    """The settings out of all places that use one name, in the order of the code."""
    if len(places) == 2 and places[0][:5] == places[1][:5]:
        return [places[0]._replace(twin=places[1])]
    return [s if n == 1 else s._replace(name=f"{s.name}:{n}") for n, s in enumerate(places, 1)]


def _reach(modrm, sib) -> int:
    """Bytes of an address after its modrm byte."""
    mod, rm = modrm >> 6, modrm & 7
    return (rm == 4) + (4 if mod == 2 or mod == 0 and (rm == 5 or rm == 4 and sib & 7 == 5) else mod)


def decode(m, i):
    """(length, what, ...) of one instruction of the few kinds found before the constructor calls, else None."""
    b = m[i:i + 8]
    if len(b) < 8:
        return None
    c, rex = b[0], 0
    if c == 0xC5:                                           # the decimals: vmovss, vmovaps, vxorps
        reg, rm = b[3] >> 3 & 7 | (0 if b[1] & 0x80 else 8), b[3] & 7
        if b[2] in (0x11, 0x29) and b[3] < 0xC0:            # to memory: clears something else
            return (4 + _reach(b[3], b[4]), "skip")
        if b[2] == 0x10 and b[1] & 0x7F == 0x78 and b[3] & 0xC7 == 5:       # vmovups reg, [rip+d]: four numbers at once
            return (8, "shared", XMM + reg, struct.unpack_from("<i", m, i + 4)[0])
        if b[2] == 0x10 and b[1] & 0x7F == 0x7A and b[3] & 0xC7 == 5:
            return (8, "load", XMM + reg, struct.unpack_from("<i", m, i + 4)[0])
        if b[2] in (0x10, 0x28) and b[3] < 0xC0:            # from elsewhere
            return (4 + _reach(b[3], b[4]), "lost", XMM + reg)
        if b[3] >= 0xC0:
            if b[2] in (0x57, 0xEF) and (~b[1] >> 3 & 15) == rm:
                return (4, "imm", XMM + reg, 0, "zero")
            if b[2] == 0x28 or b[2] == 0x10 and b[1] & 3 == 2:
                return (4, "mov", XMM + reg, XMM + rm)
        return None
    if c == 0xC4:                                           # vbroadcastss reg, [rip+d]
        if b[1] & 0x7F == 0x62 and b[2] in (0x79, 0x7D) and b[3] == 0x18 and b[4] & 0xC7 == 5:
            return (9, "shared", XMM + (b[4] >> 3 & 7 | (0 if b[1] & 0x80 else 8)), struct.unpack_from("<i", m, i + 5)[0])
        return None
    if 0x40 <= c <= 0x4F:
        rex, c = c, b[1]
    n = 1 if rex else 0
    if c == 0xE8 and not rex:
        return (5, "call", struct.unpack_from("<i", m, i + 1)[0])
    if 0xB8 <= c <= 0xBF and not rex & 8:
        return (5 + n, "imm", c & 7 | (rex & 1) << 3, struct.unpack_from("<i", m, i + 1 + n)[0])
    if rex == 0x41 and c == 0xB0:                           # mov r8b, number: how `make` switches something on
        return (3, "imm", R8, b[2], "byte")
    if c == 0x6A:
        return (2 + n, "push", struct.unpack_from("<b", m, i + 1 + n)[0])
    if c == 0x68:
        return (5 + n, "push", struct.unpack_from("<i", m, i + 1 + n)[0])
    modrm = b[1 + n]
    reg, rm = modrm >> 3 & 7 | (rex & 4) << 1, modrm & 7 | (rex & 1) << 3
    if c == 0x8D and rex & 8 and modrm & 0xC7 == 5:
        return (7, "lea", reg, struct.unpack_from("<i", m, i + 3)[0])
    if rex & 8 and 0xB8 <= c <= 0xBF:                       # mov reg, a long number
        return (10, "lost", c & 7 | (rex & 1) << 3)
    if c in (0x88, 0x89, 0x8B) and modrm < 0xC0:            # mov [..], reg; mov reg, [..]
        size = 2 + n + _reach(modrm, b[2 + n])
        return (size, "lost", reg) if c == 0x8B else (size, "skip")
    if c in (0xC6, 0xC7) and modrm == 5:                    # mov [rip+d], number
        return ((10 if c == 0xC7 else 7) + n, "skip")
    if c == 0xC7 and modrm == 0x04 and b[2 + n] == 0x24:    # mov [rsp], number
        return (7 + n, "top", struct.unpack_from("<i", m, i + 3 + n)[0])
    if c == 0xC7 and modrm == 0x44 and b[2 + n] == 0x24:    # mov [rsp+d], number
        return (8 + n, "skip")
    if modrm >= 0xC0:
        if c in (0x31, 0x33) and reg == rm:
            return (2 + n, "imm", reg, 0, "zero")
        if c == 0x89:
            return (2 + n, "mov", rm, reg)
        if c == 0x8B:
            return (2 + n, "mov", reg, rm)
        if c == 0x83 and modrm == 0xC4:
            return (3 + n, "skip")
    return None


def line(x, most=80) -> str:
    """Text out of a preset file as one plain line: these files come from other people, so no control characters, no
    markup the window could act on, and no endless text."""
    x = "".join(c if c.isprintable() else " " for c in str(x)[:most * 4]).replace("<", "\u2039").replace(">", "\u203a")
    return " ".join(x.split())[:most]


def load_preset(path) -> dict:
    """One preset file, checked: {name, author, mod_version, description, tested, game, version, changes: [{name, label, value}]}."""
    path = Path(path)
    file = line(path.name)
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise Refused(f"{file}: too large for a preset file")
        d = json.loads(raw.decode("utf-8-sig"))
        if d["format"] != 1:
            raise Refused(f"{file}: unknown preset format")
        changes = []
        for c in d["changes"]:
            if c["kind"] != "gameplay":
                raise Refused(f"{file}: only gameplay values are supported so far")
            v, name = c["value"], c["name"]
            if not isinstance(name, str) or not re.fullmatch(r"[\w .:/+-]{1,160}", name, re.ASCII):
                raise Refused(f"{file}: a value has no proper name")
            if not isinstance(v, (bool, int, float)) or v != v or abs(v) > 3e38:
                raise Refused(f"{file}: {name} is not a number")
            changes.append({"name": name, "label": line(c.get("label") or name, 160), "value": v})
        if not changes or len({c["name"] for c in changes}) != len(changes):
            raise Refused(f"{file}: no values, or one value twice")
        return {"name": line(d["name"], 60) or "?", "author": line(d.get("author") or "", 40), "mod_version": line(d.get("mod_version") or "", 20),
                "description": line(d.get("description") or "", 400), "tested": d.get("tested") is True,
                "game": line(d["game"], 20), "version": line(d["game_version"], 20), "changes": changes}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        raise Refused(f"{file}: not a preset file") from e


def preset_file(p) -> dict:
    """What a preset (as load_preset gives it) looks like in its file."""
    return {"format": 1, "name": p["name"], "author": p.get("author", ""), "mod_version": p.get("mod_version", ""),
            "description": p.get("description", ""), "tested": bool(p.get("tested")), "game": p["game"], "game_version": p["version"],
            "changes": [{"kind": "gameplay", "name": c["name"], "value": c["value"], "label": c["label"]} for c in p["changes"]]}


def conflicts(presets) -> list[tuple[str, str, str]]:
    """(label, preset, other preset) for every value that two presets set to different numbers."""
    out, seen = [], {}
    for p in presets:
        for c in p["changes"]:
            first = seen.setdefault(c["name"], (c["value"], p["name"]))
            if first[0] != c["value"]:
                out.append((tuningtext.label(c["name"], c["label"]), first[1], p["name"]))
    return out


def check(game: Game, presets) -> list[dict]:
    """Per preset {"error": why it can't be used or "", "defaults": {name: the game's own value}}."""
    out = []
    for p in presets:
        r = {"error": "", "defaults": {}}
        try:
            if p["version"] != game.version:
                raise Refused(f"made for version {p['version']}, this game is {game.version}")
            for c in p["changes"]:
                r["defaults"][c["name"]] = _fits(game, c).default
        except (Refused, struct.error) as e:
            r["error"] = str(e)
        out.append(r)
    return out


def _fits(game, change) -> Setting:
    """The setting this change is for, when it can take the new value."""
    s = game.setting(change["name"])
    takes(s, change["value"])
    return s


def takes(s: Setting, v):
    """Refuses a value this setting can't have."""
    name = s.name
    if isinstance(v, bool) != (s.type == "bool") or s.type == "int" and v != int(v):
        raise Refused(f"{name}: needs " + {"bool": "on or off", "int": "a whole number", "float": "a number"}[s.type])
    if s.type != "bool":
        low, high = (float("-inf") if s.least is None else s.least), (float("inf") if s.most is None else s.most)
        if not low - 1e-6 * abs(low) <= v <= high + 1e-6 * abs(high):
            raise Refused(f"{name}: {v:g} is outside {low:g} to {high:g}")
    if s.type == "int" and not -1 << 31 <= v < 1 << 31:
        raise Refused(f"{name}: {v:g} is too large")


def same(setting, v):
    return struct.pack("<f", setting.default) == struct.pack("<f", v) if setting.type == "float" else setting.default == v


def make(game: Game, presets) -> dict:
    """The patch of all these presets together, as one entry."""
    for p, r in zip(presets, check(game, presets)):
        if r["error"]:
            raise Refused(f"{p['name']}: {r['error']}")
    if clash := conflicts(presets):
        raise Refused("{1} and {2} set {0} differently".format(*clash[0]))
    changes = {c["name"]: c for p in presets for c in p["changes"]}
    memory, new, steps, sure = [], {}, {}, False
    todo, seen = [], {}
    for c in changes.values():
        s, v = _fits(game, c), c["value"]
        if s.name in seen:                                  # once by its other name
            if seen[s.name] != v:
                raise Refused(f"{c['name']} and {s.name} are the same setting with two values")
            continue
        seen[s.name] = v
        if not same(s, v):
            todo += [(x, v) for x in (s, s.twin) if x]
    for s, v in todo:
        if s.where is None:                                 # the call goes to a step of ours first
            old = game.read(s.call, 5)
            steps.setdefault((s.call + 5 + struct.unpack_from("<i", old, 1)[0], _step(s.type, v)), []).append((s.call, old))
            sure = sure or game.m.count(old) == 1
            continue
        if s.type == "float":
            number = struct.pack("<f", v)
            at = game.constant(v)
            if at is None:
                at = new.setdefault(number, NEW + 4 * len(new))
            place, what = s.where + 4, struct.pack("<i", at - s.where - 8)
        elif s.type == "bool" and not s.default:
            place, what = s.where, ON
        else:
            place, what = s.where, struct.pack("<i", int(v))
        # Faceoff takes the first place where all old bytes of the file fit, so at least one entry must occur only once in
        # the program: when the instruction alone does not, the entry runs to the end of the call, whose distance differs
        old = game.read(s.where, 8) if s.type == "float" else game.read(s.where, s.call + 5 - s.where)
        if not sure:
            sure = game.m.count(old) == 1
            if not sure and s.type == "float":
                old = game.read(s.where, s.call + 5 - s.where)
                sure = game.m.count(old) == 1
        i = place - s.where
        memory.append({"offset": f"{s.where:x}", "off": old.hex(), "on": (old[:i] + what + old[i + len(what):]).hex()})
    first = NEW + (4 * len(new) + 15 & -16)
    for n, ((constructor, code), calls) in enumerate(steps.items()):
        at = first + 16 * n
        code += b"\xe9" + struct.pack("<i", constructor - at - len(code) - 5)
        memory += [{"offset": f"{call:x}", "off": old.hex(), "on": (b"\xe8" + struct.pack("<i", at - call - 5)).hex()} for call, old in calls]
        memory.append({"offset": f"{at:x}", "off": "00" * 16, "on": code.ljust(16, b"\xcc").hex()})
    if memory and not sure:
        raise Refused("its places in the game are not unique")
    if first + 16 * len(steps) > NEW + PAGE:
        raise Refused("too many new numbers")
    memory += [{"offset": f"{at:x}", "off": "00000000", "on": number.hex()} for number, at in new.items()]
    return _file(game, [{"name": "Presets: " + " + ".join(p["name"] for p in presets), "type": "checkbox", "enabled": True,
                         "memory": memory}])


def _step(kind, v) -> bytes:
    """Code that puts this value where the constructor expects it: mov eax,v; vmovd xmm0,eax or mov r8d,v."""
    return b"\xb8" + struct.pack("<f", v) + b"\xc5\xf9\x6e\xc0" if kind == "float" else b"\x41\xb8" + struct.pack("<i", int(v))


def nice_name(name) -> str:
    """gPuckAngularDampingIce -> Puck Angular Damping Ice"""
    name = re.sub(r"^g(?=[A-Z0-9])", "", name).replace("_", " ")
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name).strip()


def compare(game: Game, path) -> dict:
    """What another tool tuned in a copy of this game (its folder or its eboot.bin; only read):
    {"changes": [{name, label, was, value}], "refused": [why a changed value can't be taken], "other": other changed places}."""
    path = Path(path)
    folder = path if path.is_dir() else path.parent
    if path.is_file() and path.name.lower() != "eboot.bin":
        raise Refused("choose the eboot.bin of the tuned copy")
    tuned = Game(folder, like=game)
    if (tuned.title, tuned.version) != (game.title, game.version) or len(tuned.m) != len(game.m):
        raise Refused("the tuned copy is another version of the game")
    places, step = [], 1 << 16                              # [first, last] changed byte in the file, close ones together
    for i in range(0, len(game.m), step):
        a, b = game.m[i:i + step], tuned.m[i:i + step]
        if a != b:
            for k in (k for k in range(len(a)) if a[k] != b[k]):
                if places and i + k - places[-1][1] <= 2:
                    places[-1][1] = i + k
                else:
                    places.append([i + k, i + k])
            if len(places) > 100_000:
                raise Refused("the tuned copy is too different from the game")
    changes, refused, left, targets, seen = [], [], [], [], set()
    game.catalogue()
    start, size, code, _ = game.code
    for first, last in places:
        va = first - code + start if code <= first < code + size else None
        call = next((c for c in range(va, min(va + 96, start + size - 5)) if game.call_type(c)), None) if va is not None else None
        old, new = [g.at_call(call, *game._how.get(call, ())) for g in (game, tuned)] if call is not None else (None, None)
        if not old or not new or old.name != new.name or old.where is None or not old.where <= va < old.where + 8:
            left.append((first, last))
            continue
        if old.type == "float" and new.where is not None:
            at = new.where + 8 + struct.unpack("<i", tuned.read(new.where + 4, 4))[0]
            targets.append(tuned.place(at, 4))              # a number the other tool put somewhere in the program
        if old.name in seen or same(old, new.default):
            continue
        seen.add(old.name)
        v = new.default if old.type != "float" else float(f"{new.default:.7g}")
        changes.append({"name": old.name, "label": tuningtext.title(old.name, nice_name(old.name)), "was": old.default, "value": v})
    good = []
    for c in changes:
        try:
            _fits(game, c)
            good.append(c)
        except Refused as e:
            refused.append(str(e))
    other = [p for p in left if not any(t <= p[0] and p[1] < t + 4 for t in targets)]
    return {"changes": good, "refused": refused, "other": len(other), "game": game.title, "version": game.version}


def save_preset(folder, name, found, description="", **about) -> Path:
    """A new preset file from {game, version, changes}; never replaces one. about: author, mod_version, tested."""
    name = line(name, 60)
    if not name or not found["changes"]:
        raise Refused("a preset needs a name and a value")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stem = file_stem(name)
    path = next(p for n in range(1, 10_000) if not (p := folder / (stem + (f"-{n}" if n > 1 else "") + ".nhl27preset")).exists())
    with open(path, "x", encoding="utf-8") as fh:
        json.dump(preset_file({**about, "name": name, "description": description, **{k: found[k] for k in ("game", "version", "changes")}}), fh, indent=2)
        fh.write("\n")
    return path


def file_stem(name) -> str:
    stem = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "preset"
    return stem + "-preset" if re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", stem) else stem      # names Windows keeps for itself


def keep_offline(game: Game, made: dict, online) -> int:
    """Adds the places that Faceoff's online play changes (`online` = its patch files) to a patch of presets, unchanged: the
    same bytes go in that are there. Alone, this does nothing. A Faceoff that takes several patch files refuses two that
    change the same place, so presets and online play never run together. Returns the number of places."""
    places = {}
    for path in online:
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if (d["id"], d["version"], d["process"]) != (game.title, game.version, "eboot.bin"):
                continue                                    # this one cannot be used with this game
            for e in (e for mod in d["mods"] for e in mod["memory"]):
                at = int(e["offset"], 16)
                old = game.read(at, len(bytes.fromhex(e["off"])))
                if any(old):                                # Faceoff takes zeros for new memory
                    places[at] = max(old, places.get(at, b""), key=len)
        except (OSError, KeyError, TypeError, ValueError, AttributeError, Refused):
            continue
    made["mods"][0]["memory"] += [{"offset": f"{at:x}", "off": old.hex(), "on": old.hex()} for at, old in sorted(places.items())]
    return len(places)


def only_offline(game: Game, online) -> dict:
    """A patch that changes nothing and only holds the places of online play: for a game folder with changed files."""
    made = _file(game, [{"name": "Offline only: changed game folder", "enabled": True, "memory": []}])
    if not keep_offline(game, made, online):
        raise Refused("This Faceoff cannot be kept offline: choose your normal game folder in Faceoff")
    return made


def _file(game, mods):
    return {"id": game.title, "version": game.version, "process": "eboot.bin", "mods": mods}


def join(game: Game, parts) -> dict:
    """One patch file out of several. Refuses a part for another game or version, one that does not fit the game's bytes,
    and two that change the same place: Faceoff would otherwise start the game with no patch at all."""
    mods, spans, names = [], [], set()
    for d in parts:
        try:
            if (d["id"], d["version"], d["process"]) != (game.title, game.version, "eboot.bin"):
                raise Refused(f"a part is for {d['id']} {d['version']}, this game is {game.title} {game.version}")
            for mod in d["mods"]:
                name = mod["name"]
                if name in names:
                    raise Refused(f"{name} is there twice")
                names.add(name)
                if not mod.get("enabled", True):
                    continue
                for e in mod["memory"]:
                    at, old, new = int(e["offset"], 16), bytes.fromhex(e["off"]), bytes.fromhex(e["on"])
                    if len(old) != len(new) or not old:
                        raise Refused(f"{name} is damaged at {at:x}")
                    try:
                        there = game.read(at, len(old))
                    except Refused:                         # not a stored part of the program: new, empty memory
                        there = bytes(len(old))
                    if there != old:
                        raise Refused(f"{name} does not fit this game")
                    spans.append((at, at + len(old), name))
                mods.append(mod)
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise Refused("a patch part is damaged") from e
    spans.sort()
    for a, b in zip(spans, spans[1:]):
        if b[0] < a[1]:
            raise Refused(f"{a[2]} and {b[2]} change the same place")
    if not mods:
        raise Refused("nothing to join")
    return _file(game, mods)
