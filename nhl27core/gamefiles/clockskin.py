"""The game's own score clock with pictures of the player over and behind it, other places for its parts, and the clubs' logos.

Read in the files, 2027-01-01: the score clock has two picture layers that the game leaves empty, one behind and one in front of all its
parts. `skin` fills them: each gets a picture the game keeps for 3-on-3 (FRONT, BACK: 600 x 136), which `gamefolder.make` replaces.
Every class of the score clock is a piece of program code of its own, so a change stays inside one piece. What moves is only numbers in
the style classes; `scorebug.check` reads the result through once more."""
from __future__ import annotations

import struct

from . import scorebug as SB

SIZE = (600, 136)                                           # of both layers, in pixels of a 1920 x 1080 screen; the clock is 423 x 80
FRONT = "common/overlays/3on3/scoreclock/frame", "scoreclock_threes_frame"            # (picture, the name the game's menus know it by)
BACK = "common/overlays/3on3/scoreclock/blackbg", "scoreclock_threes_black_bg"
LOGO = "common/scoreclock/scoreclock_ea_logo"               # 64 x 64, in the box on the left
HEX = "common/scoreclock/scoreclock_hive_texture"           # 16 x 80, repeated under everything
GLOW = "common/scoreclock/scoreclock_teamcolour_glow"       # 196 x 40, in the club's colour: how solid it is, is how strong the colour is
SHADE = "common/scoreclock/scoreclockgradient"              # over the clubs' rows
LINE = "common/scoreclock/scorebug_light_teamcolour"        # under the clubs' rows; their logos take its place
PLACE = "nhl.tin.widgets.scoreclock"


def _num(v: int) -> bytes:
    out, v = bytearray(), v & 0xFFFFFFFF
    while v > 127:
        out.append(v & 127 | 128)
        v >>= 7
    return bytes(out) + bytes([v])


def _push(v: int) -> bytes:
    return b"\x24" + struct.pack("b", v) if -128 <= v < 128 else b"\x25" + _num(v)


# Instructions by what follows them: one number, two numbers, one byte, three bytes; everything else stands alone.
_ONE = {4, 5, 6, 8, 9, 0x25, 0x2C, 0x2D, 0x2E, 0x2F, 0x31, 0x40, 0x41, 0x42, 0x49, 0x53, 0x55, 0x56, 0x58, 0x59, 0x5A, 0x5D, 0x5E, 0x5F, 0x60, 0x61, 0x62, 0x63, 0x66,
        0x68, 0x6A, 0x6C, 0x6D, 0x6E, 0x6F, 0x80, 0x86, 0x92, 0x94, 0xB2, 0xC2, 0xC3, 0xF0, 0xF1, 0xF2}
_TWO = {0x32, 0x43, 0x44, 0x45, 0x46, 0x4A, 0x4C, 0x4E, 0x4F}


class Code:
    """One piece of program code with one class in it: its words, its names and the instructions of its methods."""

    def __init__(self, b: bytes):
        self.b, self.p, self.put = b, 4, []                 # put: [(from, to, new bytes)]
        num = self.num
        for _ in range(2):
            for _ in range(num() - 1):
                num()
        n = num()
        self.p += 8 * max(n - 1, 0)
        self._words_at, self.words = self.p, [b""]
        for _ in range(num() - 1):
            n = num()
            self.words.append(b[self.p:self.p + n])
            self.p += n
        self._words_end = self.p
        self.spaces = [(0, 0)] + [(self.u8(), num()) for _ in range(num() - 1)]
        for _ in range(num() - 1):
            for _ in range(num()):
                num()
        self._names_at, self.names = self.p, [(0, 0, 0)]    # (kind, space, word)
        for _ in range(num() - 1):
            k = self.u8()
            self.names.append((k, num(), num()) if k in (7, 13, 9, 14) else (k, 0, num()) if k in (15, 16, 27, 28) else (k, 0, 0))
            if k == 29:
                num(), [num() for _ in range(num())]
        self._names_end = self.p
        self._new_words, self._new_names = [], []
        for _ in range(num()):
            n = num()
            num(), [num() for _ in range(n)], num()
            flags = self.u8()
            if flags & 8:
                for _ in range(num()):
                    num(), self.u8()
            if flags & 128:
                [num() for _ in range(n)]
        for _ in range(num()):
            num(), [num() for _ in range(2 * num())]
        count, self.methods = num(), {}                     # {name: number}, "" = what makes one of it
        for _ in range(count):
            self.name = self.word(num())
            num()
            if self.u8() & 8:
                num()
            [num() for _ in range(num())]
            self.methods[""] = num()
            self._traits()
        for _ in range(count):
            num(), self._traits()
        for _ in range(num()):
            num(), self._traits()
        self.bodies = {}
        for _ in range(num()):
            m, most = num(), self.p
            num()
            after = self.p
            [num() for _ in range(3)]
            size_at = self.p
            size = num()
            self.bodies[m] = most, after, size_at, self.p, size
            self.p += size
            for _ in range(num()):
                [num() for _ in range(5)]
            self._traits()

    def u8(self):
        self.p += 1
        return self.b[self.p - 1]

    def num(self):
        v = 0
        for shift in range(0, 35, 7):
            c = self.u8()
            v |= (c & 127) << shift
            if c < 128:
                break
        return v & 0xFFFFFFFF

    def _traits(self):
        for _ in range(self.num()):
            name, k = self.num(), self.u8()
            self.num()
            v = self.num()
            if k & 15 in (0, 6):
                if self.num():
                    self.u8()
            elif k & 15 == 1:
                self.methods[self.word(name)] = v
            if k & 0x40:
                [self.num() for _ in range(self.num())]

    def word(self, name: int) -> str:
        return self.words[self.names[name][2]].decode("utf-8", "replace")

    def text(self, s: str) -> int:
        """The number of a word; a new one is added."""
        s = s.encode()
        if s in self.words[1:]:
            return self.words.index(s, 1)
        self.words.append(s)
        self._new_words.append(_num(len(s)) + s)
        return len(self.words) - 1

    def named(self, s: str, like: str = "", space: str | None = None) -> int:
        """The number of a name everyone may use: in the same space as the name `like`, or in the package `space`."""
        if space is None:
            at = next(n[1] for n in self.names if n[0] == 7 and self.words[n[2]] == like.encode())
        else:
            at = next(i for i, (k, w) in enumerate(self.spaces) if k == 0x16 and self.words[w] == space.encode())
        new = (7, at, self.text(s))
        if new not in self.names:
            self.names.append(new)
            self._new_names.append(b"\7" + _num(at) + _num(new[2]))
        return self.names.index(new)

    def steps(self, method: str) -> list[tuple[int, int, int, int]]:
        """[(start, end, instruction, its first number)] of a method."""
        _, _, _, self.p, size = self.bodies[self.methods[method]]
        end, out = self.p + size, []
        while self.p < end:
            at, op, v = self.p, self.u8(), 0
            if op in _ONE:
                v = self.num()
            elif op in _TWO:
                v = self.num()
                self.num()
            elif op in (0x24, 0x65):
                v = self.u8()
            elif 0x0C <= op <= 0x1A:
                self.p += 3
            elif op in (0x1B, 0xEF):
                raise SB.ScorebugError("this score clock cannot take pictures")
            out.append((at, self.p, op, v))
        return out

    def straight(self, method: str) -> list:
        """The same, of a method that never jumps: only there may instructions change their length."""
        out = self.steps(method)
        if any(0x0C <= s[2] <= 0x1A for s in out):
            raise SB.ScorebugError("this score clock cannot take pictures")
        return out

    def set(self, prop: str, key: str, value) -> None:
        """In a style class: one value of the list `prop`; a number, or the name of a font."""
        steps = self.straight("")
        last = next((i for i, s in enumerate(steps) if s[2] == 0x68 and self.word(s[3]) == prop), None)
        if last is None:
            raise SB.ScorebugError("this score clock cannot take pictures")
        first = max([i for i, s in enumerate(steps[:last]) if s[2] == 0x68], default=0)
        keys = [i for i in range(first, last) if steps[i][2] == 0x2C and self.words[steps[i][3]] == key.encode()]
        more = next((i for i in range(keys[0] + 2, last) if steps[i][2] in (0x2C, 0x55)), None) if keys else None
        if more is None:
            raise SB.ScorebugError("this score clock cannot take pictures")
        if isinstance(value, str):                          # the font's name is the last step of its value
            self.put.append((*steps[more - 1][:2], b"\x66" + _num(self.named(value, self.word(steps[more - 1][3])))))
        else:
            self.put.append((steps[keys[0] + 1][0], steps[more - 1][1], _push(value)))

    def add(self, prop: str, more: dict[str, int]) -> None:
        """In a style class: whole numbers the list `prop` does not have yet."""
        steps = self.straight("")
        end = next((steps[i - 1] for i, s in enumerate(steps) if s[2] == 0x68 and self.word(s[3]) == prop), None)
        if end is None or end[2] != 0x55:
            raise SB.ScorebugError("this score clock cannot take pictures")
        self.put.append((*end[:2], b"".join(b"\x2c" + _num(self.text(k)) + _push(v) for k, v in more.items()) + b"\x55" + _num(end[3] + len(more))))

    def done(self) -> bytes:
        """The piece with everything in `put` and the new words and names."""
        put = list(self.put)
        for at, end, new in ((self._words_at, self._words_end, self._new_words), (self._names_at, self._names_end, self._new_names)):
            if new:
                self.p = at
                n = self.num()
                put += [(at, self.p, _num(n + len(new))), (end, end, b"".join(new))]
        for most, after, size_at, start, size in self.bodies.values():
            mine = [x for x in self.put if start <= x[0] and x[1] <= start + size]
            if mine:
                self.p = most
                put += [(most, after, _num(self.num() + 6)), (size_at, start, _num(size + sum(len(n) - b + a for a, b, n in mine)))]
        out, at = bytearray(), 0
        for a, b, new in sorted(put, key=lambda x: x[:2]):
            if a < at:
                raise SB.ScorebugError("this score clock cannot take pictures")
            out += self.b[at:a] + new
            at = b
        return bytes(out + self.b[at:])


def _layers(code: Code, layers) -> None:
    """ScoreclockWdgtData: the two layers always name their picture."""
    steps, word = code.straight(""), lambda s: code.words[s[3]] if s[2] == 0x2C else None
    for key, alias in (("customForeground", "front"), ("customBackground", "back")):
        if not layers.get(alias):
            continue
        at = next(i for i, s in enumerate(steps) if word(s) == key.encode())
        end = next(i for i in range(at, len(steps)) if steps[i][2] == 0x46)
        util, get = code.named("TinAssetPathUtil", space="tin.utils"), code.named("getPath", space="")
        new = b"\x5d" + _num(util) + b"\x66" + _num(util) + b"\x2c" + _num(code.text({"front": FRONT, "back": BACK}[alias][1])) + b"\x46" + _num(get) + b"\1"
        code.put.append((steps[at - 2][0], steps[end][1], new))


def _places(code: Code, x: int, y: int) -> None:
    """ScoreclockWdgt: where the layers lie, and their size, which the game would take as 100 x 100."""
    steps = code.straight("_configUI")
    mounts = [i for i, s in enumerate(steps) if s[2] == 0x68 and code.word(s[3]) in ("_customBackgroundImageMount", "_customForegroundImageMount")]
    empty = [s for s in steps if s[2] == 0x55 and s[3] == 0]
    if len(mounts) != 2 or len(empty) != 2:
        raise SB.ScorebugError("this score clock cannot take pictures")
    for i in mounts:
        numbers = [s for s in steps[i - 8:i] if s[2] == 0x24]
        for s, v in zip(numbers, (x, y), strict=True):
            code.put.append((s[0], s[1], _push(v)))
    size = b"\x2c" + _num(code.text("width")) + _push(SIZE[0]) + b"\x2c" + _num(code.text("height")) + _push(SIZE[1]) + b"\x55\2"
    code.put += [(s[0], s[1], size) for s in empty]


def _logos(code: Code) -> None:
    """ScoreclockTeamSubwdgt: the line under a club's row shows the club's logo instead."""
    end = code.steps("setData")[-1]
    if end[2] != 0x47:
        raise SB.ScorebugError("this score clock cannot take pictures")
    line, away, show = code.named("_bgHighlight", "_bgHighlight"), code.named("_isAway", "_isAway"), code.named("updateImage", space="")
    one, two = (code.named(n, space="") for n in ("logoPathAway", "logoPathHome"))
    ask = b"\xd1\x66" + _num(one)                           # no logo in the data (the game's first, empty data): nothing happens
    call = lambda n: b"\xd0\x66" + _num(line) + b"\xd1\x66" + _num(n) + b"\x4f" + _num(show) + b"\1"                       # noqa: E731
    jump = lambda op, n: bytes([op]) + struct.pack("<i", n)[:3]                                                            # noqa: E731
    first, second = call(one), call(two)
    both = b"\xd0\x66" + _num(away) + jump(0x12, len(first) + 4) + first + jump(0x10, len(second)) + second
    code.put.append((end[0], end[0], ask + jump(0x12, len(both)) + both))


def skin(swf: bytes, front=False, back=False, at=(-20, -34), logos=False, styles=None) -> bytes:
    """The score clock `swf` with the layers `front` and `back` at `at` (from the clock's upper left corner), the clubs' logos in their
    rows, and `styles`: {part such as "Team": {list: {value: number or font}}}; the values under "+" are new in their list."""
    version, body = SB.unpack(swf)
    todo = {f"{k}SubwdgtStyle": v for k, v in (styles or {}).items()}
    todo = {f"Scoreclock{k}": (lambda c, v=v: [c.add(p, x) if key == "+" else c.set(p, key, x) for p, d in v.items() for key, x in d.items()]) for k, v in todo.items()}
    if front or back:
        todo["ScoreclockWdgtData"] = lambda c: _layers(c, {"front": front, "back": back})
        todo["ScoreclockWdgt"] = lambda c: _places(c, *at)
    if logos:
        todo["ScoreclockTeamSubwdgt"] = _logos
    out, last = bytearray(), 0
    for kind, start, a, b in SB.parts(body):
        if kind != SB.CODE:
            continue
        head = body.index(b"\0", a + 4) + 1
        if PLACE.encode() not in body[head:b]:
            continue
        code = Code(body[head:b])
        change = todo.pop(code.name, None)
        if change is None:
            continue
        try:
            change(code)
        except (StopIteration, KeyError, IndexError, ValueError) as e:
            raise e if isinstance(e, SB.ScorebugError) else SB.ScorebugError("this score clock cannot take pictures") from e
        piece = body[a:head] + code.done()
        out += body[last:start] + struct.pack("<HI", SB.CODE << 6 | 63, len(piece)) + piece
        last = b
    if todo:
        raise SB.ScorebugError("this score clock cannot take pictures")
    new = SB.pack(version, bytes(out + body[last:]))
    SB.check(new, swf)
    return new
