"""Gameplay presets as a patch file for Faceoff's --game-patch. The game is only read, never changed.

A preset (.nhl27preset, JSON) holds only names and new numbers. The old bytes come from the player's own eboot.bin, so a
finished patch file contains bytes of the game and is not for sharing.

How: the game creates each value in its start code (default, minimum, maximum, name, constructor call; `Game.at_call` reads
23,866 of the 24,412 known ones, the rest is refused). Whole numbers and on/off values stand in the instruction
and are changed there. Decimals are loaded from read-only data shared with other values: only the address in that one load is
changed, to a place that already holds the wanted number, else to a page of new memory (NEW). A switch that is off is made
by xor r8d,r8d; mov r8b,1 has the same 3 bytes and takes its place: the constructor keeps only the low byte of r8, and r8 does
not outlive the call. A number that is 0 has no room there for another: refused. `compare` finds the same kind of change in a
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
NEW = 0x5FFFC000                                            # one page for decimals the game does not have; the Music Manager's memory starts after it
MAX_FILE = 2_000_000                                        # bytes of a preset file
LEA = re.compile(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]")       # lea reg, [rip + d]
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
        self._types = None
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

    def setting(self, name, leas):
        """The Setting with this name."""
        if len(leas) == 1:
            at, end = leas[0], leas[0] + 64
            while at < end and (x := decode(self.m, self.place(at, 16))):
                if x[1] == "call":
                    if (s := self.at_call(at)) and s.name == name:
                        return s
                    break
                at += x[0]
        raise Refused(f"{name}: " + (f"set in {len(leas)} places, expected 1" if len(leas) != 1 else
                                     "not set in the way this tool understands"))

    def at_call(self, call):
        """The Setting created by the constructor call at this address, or None when its code is not understood.

        The instructions before the call are read back to the call before it: the longest run that ends exactly here."""
        kind = self.call_type(call)
        if kind is None:
            return None
        back = min(96, call - self.code[0])
        p0 = self.place(call - back, back)
        reach, first = {back: None}, back
        for i in range(back - 1, -1, -1):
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
            i += n
        name = regs.get(RDX)
        if not name or name[0] != "address":
            return None

        def value(x):
            if not x:
                return None
            if x[0] == "load":
                return struct.unpack("<f", self.read(x[1], 4))[0]
            return None if x[0] != "number" else float(x[1]) if kind == "float" else x[1]
        try:
            text = self.text(name[1])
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
        return Setting(text, kind, default, least, most, where, call, name[1])

    def all_settings(self):
        """Every setting that can be changed: [(Setting, group, label)], in the order of the names.

        The group (rsi) often sits in a register that keeps its value over many calls, so the code is also followed forwards
        from one call to the next; where that breaks off the group is "" (never a guess)."""
        out, count, saved, last = [], {}, {}, None
        for call in self._calls():
            if last is None or not self._follow(last, call, saved):
                saved = {}
                back = self._back(call)
                self._follow(back, call, saved)
            last = call
            s = self.at_call(call)
            group, label = saved.get(RSI), saved.get(RCX)
            for r in [r for r in saved if r not in KEPT]:
                del saved[r]
            if s:
                count[s.name] = count.get(s.name, 0) + 1
                out.append((s, self._words(group), self._words(label)))
        vas = {}
        for s, _, _ in out:
            if s.where is not None:
                vas[s.text_at] = s.name
        leas = {}
        for va, _ in self._leas(vas):
            leas[va] = leas.get(va, 0) + 1
        return sorted(((s, g, nice_name(s.name) if label in ("", s.name) else label) for s, g, label in out
                       if s.where is not None and count[s.name] == 1 and leas.get(s.text_at) == 1), key=lambda x: x[0].name.lower())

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
        """The earliest place from which the code can be read in one go up to this call (at most 96 bytes before it)."""
        p, good = self.place(call, 1), {call}
        first = call
        for at in range(call - 1, max(call - 96, self.code[0]) - 1, -1):
            x = decode(self.m, p + at - call)
            if x and at + x[0] in good and x[1] != "call":
                good.add(at)
                first = at
        return first

    def _follow(self, at, end, regs):
        """Reads the code from `at` to `end`, keeping the addresses loaded into registers in `regs`. False: lost the thread."""
        if end - at > 4096:
            return False
        p = self.place(at, 1) - at
        while at < end:
            x = decode(self.m, p + at)
            if x is None:
                return False
            n, op, *v = x
            if op == "call":
                for r in [r for r in regs if r not in KEPT]:
                    del regs[r]
            elif op == "lea":
                regs[v[0]] = at + n + v[1]
            elif op == "mov" and v[1] in regs:
                regs[v[0]] = regs[v[1]]
            elif op in ("mov", "imm", "load"):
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
    (others) that set it."""
    name: str
    type: str
    default: object
    least: object
    most: object
    where: int | None
    call: int
    text_at: int


def decode(m, i):
    """(length, what, ...) of one instruction of the few kinds found before the constructor calls, else None."""
    b = m[i:i + 8]
    if len(b) < 8:
        return None
    c, rex = b[0], 0
    if c == 0xC5:                                           # the decimals: vmovss, vmovaps, vxorps
        reg, rm = b[3] >> 3 & 7 | (0 if b[1] & 0x80 else 8), b[3] & 7
        if b[2] == 0x10 and b[1] & 0x7F == 0x7A and b[3] & 0xC7 == 5:
            return (8, "load", XMM + reg, struct.unpack_from("<i", m, i + 4)[0])
        if b[3] >= 0xC0:
            if b[2] == 0x57 and (~b[1] >> 3 & 15) == rm:
                return (4, "imm", XMM + reg, 0, "zero")
            if b[2] == 0x28 or b[2] == 0x10 and b[1] & 3 == 2:
                return (4, "mov", XMM + reg, XMM + rm)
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
    leas = game.names({c["name"] for p in presets for c in p["changes"]})
    out = []
    for p in presets:
        r = {"error": "", "defaults": {}}
        try:
            if p["version"] != game.version:
                raise Refused(f"made for version {p['version']}, this game is {game.version}")
            for c in p["changes"]:
                r["defaults"][c["name"]] = _fits(game, c, leas).default
        except (Refused, struct.error) as e:
            r["error"] = str(e)
        out.append(r)
    return out


def _fits(game, change, leas) -> Setting:
    """The setting this change is for, when it can take the new value."""
    s = game.setting(change["name"], leas[change["name"]])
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
    if s.where is None and not same(s, v):
        raise Refused(f"{name}: the game sets it in a way that leaves no room for another value")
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
    leas, memory, new, sure = game.names(changes), [], {}, False
    for c in changes.values():
        s, v = _fits(game, c, leas), c["value"]
        if same(s, v):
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
    if memory and not sure:
        raise Refused("its places in the game are not unique")
    if len(new) > 4096:
        raise Refused("too many new numbers")
    memory += [{"offset": f"{at:x}", "off": "00000000", "on": number.hex()} for number, at in new.items()]
    return _file(game, [{"name": "Presets: " + " + ".join(p["name"] for p in presets), "type": "checkbox", "enabled": True,
                         "memory": memory}])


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
    start, size, code, _ = game.code
    for first, last in places:
        va = first - code + start if code <= first < code + size else None
        call = next((c for c in range(va, min(va + 96, start + size - 5)) if game.call_type(c)), None) if va is not None else None
        old, new = (game.at_call(call), tuned.at_call(call)) if call is not None else (None, None)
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
    leas, good = game.names({c["name"] for c in changes}), []
    for c in changes:
        try:
            _fits(game, c, leas)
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
