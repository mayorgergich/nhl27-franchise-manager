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
WIDE = (1920, 96)                                           # the same for a bar over the whole screen: pictures of two online menus
WIDE_FRONT = "common/bgs/bg_searchbar", "online_versus_search_bar_background"
WIDE_BACK = "common/threes/campaign/threes_selector_bar_bg", "threes_circuit_selector_bg"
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
        self.b, self.p, self.put, self.deep = b, 4, [], 6    # put: [(from, to, new bytes)]; deep: how much more room new code needs for its values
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
        self._words_end = self._spaces_at = self.p
        self.spaces = [(0, 0)] + [(self.u8(), num()) for _ in range(num() - 1)]
        self._spaces_end = self.p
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
        self._new_words, self._new_names, self._new_spaces = [], [], []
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
            self._members = self.p
            self._traits()
            self._members_end = self.p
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
            elif k & 15 == 3:                               # what runs when a value is set from outside
                self.methods["set " + self.word(name)] = v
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

    def known(self, s: str) -> int:
        """The number of a name the piece uses already, whatever its kind."""
        return next(i for i, n in enumerate(self.names) if n[0] in (7, 9) and self.words[n[2]] == s.encode())

    def package(self, name: str) -> None:
        """A package the piece did not know: after this, `named` finds names in it."""
        self.spaces.append((0x16, self.text(name)))
        self._new_spaces.append(b"\x16" + _num(self.spaces[-1][1]))

    def members(self, *names: str) -> None:
        """New values the class keeps, each of any kind and empty at first."""
        self.p = self._members
        n = self.num()
        self.put += [(self._members, self.p, _num(n + len(names))), (self._members_end, self._members_end, b"".join(_num(self.named(x, space="")) + b"\0\0\0\0" for x in names))]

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

    def last(self, method: str, code: bytes) -> None:
        """`code` at the end of a method."""
        _, _, _, start, size = self.bodies[self.methods[method]]
        if self.b[start + size - 1] != 0x47:
            raise SB.ScorebugError("this score clock cannot take pictures")
        self.put.append((start + size - 1,) * 2 + (code,))

    def first(self, method: str, code: bytes) -> None:
        """`code` at the beginning of a method."""
        _, _, _, start, _ = self.bodies[self.methods[method]]
        if self.b[start:start + 2] != b"\xd0\x30":
            raise SB.ScorebugError("this score clock cannot take pictures")
        self.put.append((start + 2,) * 2 + (code,))

    def part(self, name: str) -> bytes:
        """Puts a part of the class at hand."""
        return b"\xd0\x66" + _num(self.named(name, name))

    def value(self, method: str, style: str, v: int) -> None:
        """In a method: a number in place of a value of the style class. The code keeps its length, so its jumps stay right."""
        steps, n = self.steps(method), 0
        for a, b, c in zip(steps, steps[1:], steps[2:]):
            if a[2] == 0xD0 and b[2] == c[2] == 0x66 and self.word(b[3]) == "_ss" and self.word(c[3]) == style:
                new = _push(v)
                self.put.append((a[0], c[1], new + b"\2" * (c[1] - a[0] - len(new))))
                n += 1
        if not n:
            raise SB.ScorebugError("this score clock cannot take pictures")

    def done(self) -> bytes:
        """The piece with everything in `put` and the new words and names."""
        put = list(self.put)
        for at, end, new in ((self._words_at, self._words_end, self._new_words), (self._spaces_at, self._spaces_end, self._new_spaces), (self._names_at, self._names_end, self._new_names)):
            if new:
                self.p = at
                n = self.num()
                put += [(at, self.p, _num(n + len(new))), (end, end, b"".join(new))]
        for most, after, size_at, start, size in self.bodies.values():
            mine = [x for x in self.put if start <= x[0] and x[1] <= start + size]
            if mine:
                self.p = most
                put += [(most, after, _num(self.num() + self.deep)), (size_at, start, _num(size + sum(len(n) - b + a for a, b, n in mine)))]
        out, at = bytearray(), 0
        for a, b, new in sorted(put, key=lambda x: x[:2]):
            if a < at:
                raise SB.ScorebugError("this score clock cannot take pictures")
            out += self.b[at:a] + new
            at = b
        return bytes(out + self.b[at:])


def reworded(piece: bytes, change) -> bytes:
    """A piece of program code with other words: `change` gets each and gives the one to take."""
    code = Code(piece)
    words = [change(w) for w in code.words[1:]]
    return piece[:code._words_at] + _num(len(words) + 1) + b"".join(_num(len(w)) + w for w in words) + piece[code._words_end:]


def _layers(code: Code, layers) -> None:
    """ScoreclockWdgtData: the two layers always name their picture."""
    steps, word = code.straight(""), lambda s: code.words[s[3]] if s[2] == 0x2C else None
    for key, alias in (("customForeground", "front"), ("customBackground", "back")):
        if not layers.get(alias):
            continue
        at = next(i for i, s in enumerate(steps) if word(s) == key.encode())
        end = next(i for i in range(at, len(steps)) if steps[i][2] == 0x46)
        util, get = code.named("TinAssetPathUtil", space="tin.utils"), code.named("getPath", space="")
        new = b"\x5d" + _num(util) + b"\x66" + _num(util) + b"\x2c" + _num(code.text(layers[alias][1])) + b"\x46" + _num(get) + b"\1"
        code.put.append((steps[at - 2][0], steps[end][1], new))


def _places(code: Code, x: int, y: int, wide: int, tall: int) -> None:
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
    size = b"\x2c" + _num(code.text("width")) + _push(wide) + b"\x2c" + _num(code.text("height")) + _push(tall) + b"\x55\2"
    code.put += [(s[0], s[1], size) for s in empty]


def _aside(code: Code, x: int) -> None:
    """ScoreclockWdgt: the panel of a faceoff (two players) comes over the clock, which stays below it. The layers would lie over the
    panel: it goes on top, and the clock with its layers is away while the panel is there."""
    left, add = _num(code.named("x", space="")), _num(code.named("addChild", space=""))

    def put(away):
        return b"".join(code.part(n) + _push(-3000 if away else v) + b"\x61" + left for n, v in (("_customBackgroundImageMount", x), ("_customForegroundImageMount", x), ("_mainTimerMount", 0)))
    code.last("_configUI", code.part("_mainMount") + code.part("_faceoffMount") + b"\x46" + add + b"\1\x29")
    code.first("_animInFaceoff", put(True))
    for method in ("_animOutFaceoff", "hideFaceoffProbabilities", "_animInTimer"):
        code.first(method, put(False))


def _move(code: Code, places: dict[str, tuple[int, int]]) -> None:
    """Where the parts named in `places` hang: each is made with a list of values, or with none."""
    steps = code.straight("_configUI")
    for name, (x, y) in places.items():
        at = next(i for i, s in enumerate(steps) if s[2] in (0x61, 0x68) and code.word(s[3]) == name)
        make = max(i for i in range(at) if steps[i][2] == 0x4A)
        many, lst = code.b[steps[make][1] - 1], steps[make - 1]
        if many == 1:                                       # no list yet
            new = b"".join(b"\x2c" + _num(code.text(k)) + _push(v) for k, v in (("x", x), ("y", y))) + b"\x55\2\x4a" + _num(steps[make][3]) + b"\2"
            code.put.append((*steps[make][:2], new))
            continue
        if many != 2 or lst[2] != 0x55:
            raise SB.ScorebugError("this score clock cannot take pictures")
        first, missing = max(i for i in range(make) if steps[i][2] in (0x66, 0x60, 0x68)), b""
        more = 0
        for k, v in (("x", x), ("y", y)):
            key = next((i for i in range(first, make) if steps[i][2] == 0x2C and code.words[steps[i][3]] == k.encode()), None)
            if key is None:
                missing, more = missing + b"\x2c" + _num(code.text(k)) + _push(v), more + 1
            else:
                end = next(i for i in range(key + 1, make) if steps[i][2] in (0x2C, 0x55))
                code.put.append((steps[key + 1][0], steps[end][0], _push(v)))
        if more:
            code.put.append((*lst[:2], missing + b"\x55" + _num(lst[3] + more)))


def _logos(code: Code) -> None:
    """ScoreclockTeamSubwdgt: the line under a club's row shows the club's logo instead."""
    line, away, show = code.part("_bgHighlight"), code.part("_isAway"), code.named("updateImage", space="")
    one, two = (code.named(n, space="") for n in ("logoPathAway", "logoPathHome"))
    ask = b"\xd1\x66" + _num(one)                           # no logo in the data (the game's first, empty data): nothing happens
    call = lambda n: line + b"\xd1\x66" + _num(n) + b"\x4f" + _num(show) + b"\1"                                         # noqa: E731
    jump = lambda op, n: bytes([op]) + struct.pack("<i", n)[:3]                                                            # noqa: E731
    first, second = call(one), call(two)
    both = away + jump(0x12, len(first) + 4) + first + jump(0x10, len(second)) + second
    code.last("setData", ask + jump(0x12, len(both)) + both)


def _inks(code: Code, inks: dict[str, int], like="setData", unless="") -> None:
    """These texts of a part in a colour of ours; the game takes the club's, which may be dark, or white. `like`: a method that sets a
    value in the same way; unless: a switch of the part that keeps the game's colours."""
    util = next(s for s in code.steps(like) if s[2] == 0x46 and code.word(s[3]) == "set")
    out = b""
    for name, c in inks.items():
        number = _push(c >> 16) + b"\x24\x10\xa5" + _push(c >> 8 & 255) + b"\x24\x08\xa5\xa9" + _push(c & 255) + b"\xa9"
        t = _num(code.named("TinDisplayUtil", "TinDisplayUtil"))
        out += b"\x5d" + t + b"\x66" + t + code.part(name) + b"\x2c" + _num(code.text("color")) + number + b"\x55\1\x46" + _num(util[3]) + b"\2\x29"
    if unless:
        out = code.part(unless) + b"\x11" + struct.pack("<i", len(out))[:3] + out                # true: past all of it
    code.last("setData", out)


def _unboxed(code: Code) -> None:
    """ScoreclockLogoSubwdgt: no box of its own behind the league's logo; behind a club's logo it stays."""
    seen = _num(code.named("visible", "visible"))
    code.last("setType", code.part("_bgMount") + b"\xd1\x61" + seen + code.part("_bgTextureMount") + b"\x27\x61" + seen)


TIMER = ("_timerMinutesLabel", "_timerSecondsLabel", "_lastMinuteTimerSecondsLabel", "_lastMinuteTimerDecimalLabel", "_lastMinuteTimerTenthSecondsLabel")
COLONS = ("_timerColonLabel", "_lastMinuteTimerColonLabel")


def _apart(code: Code, period: tuple[int, int], time: tuple[int, int]) -> None:
    """ScoreclockTimeSubwdgt: the period and the time side by side, each (its middle, its height), without a box. The card of a goal's
    scorer uses the same style class, so that one stays as it is."""
    code.value("setData", "TEXT_PADDING", 2 * period[0])
    code.value("_timerLabelsStabilizer", "TEXT_PADDING", 2 * time[0])
    y, seen = _num(code.named("y", "x")), _num(code.named("visible", "visible"))
    out = b"".join(code.part(n) + _push(v) + b"\x61" + y for n, v in (("_periodLabel", period[1]), *((n, time[1]) for n in TIMER), *((n, time[1] - 3) for n in COLONS)))
    code.last("setData", out + b"".join(code.part(n) + b"\x27\x61" + seen for n in ("_bgMount", "_bgTextureMount", "_divider")))


def _beside(code: Code, away: int, name: int, home: int) -> None:
    """ScoreclockStatsSubwdgt: the two clubs' shots on both sides of their name, each moved that far from the middle, without a box."""
    x, seen = _num(code.named("x", space="")), _num(code.named("visible", space=""))
    code.last("_centerText", b"".join(code.part(n) + b"\x2a\x66" + x + _push(v) + b"\xa0\x61" + x for n, v in (("_awayStat", away), ("_statName", name), ("_homeStat", home))))
    code.last("_configUI", b"".join(code.part(n) + b"\x27\x61" + seen for n in ("_bgMount", "_bgGradientMount", "_bgTextureMount")))


def skin(swf: bytes, front=False, back=False, at=(-20, -34), logos=False, styles=None, inks=None, boxed=True, places=None, messages=None, apart=None, score=None, wide=False, beside=None, aside=True, dark=None) -> bytes:
    """The score clock `swf` with the layers `front` and `back` at `at` (from the clock's upper left corner), the clubs' logos in their
    rows, and `styles`: {part such as "Team": {list: {value: number or font}}}; the values under "+" are new in their list.
    inks: {text of a club's row: 0xRRGGBB}; boxed=False: no box behind the league's logo; places, messages: {part: (x, y)} of the clock
    and of its messages; apart: (period, time), see `_apart`; score: (room right of a
    score with two digits, and how much more right of one digit); beside: see `_beside`; wide: the layers are WIDE; aside=False: the clock stays
    while a faceoff's panel is there, which then needs a place of its own; dark: the colour of the period, the time and the shots, but not
    of the time on the card of a goal."""
    version, body = SB.unpack(swf)
    todo = {}

    def plan(name, *changes):
        todo.setdefault(name, []).extend(changes)
    for k, v in (styles or {}).items():
        plan(f"Scoreclock{k}SubwdgtStyle", *(lambda c, p=p, x=x, key=key: c.add(p, x) if key == "+" else c.set(p, key, x) for p, d in v.items() for key, x in d.items()))
    if front or back:
        plan("ScoreclockWdgtData", lambda c: _layers(c, {"front": front and (WIDE_FRONT if wide else FRONT), "back": back and (WIDE_BACK if wide else BACK)}))
        plan("ScoreclockWdgt", lambda c: _places(c, *at, *(WIDE if wide else SIZE)), *([lambda c: _aside(c, at[0])] if aside else []))
    if logos:
        plan("ScoreclockTeamSubwdgt", _logos)
    if inks:
        plan("ScoreclockTeamSubwdgt", lambda c: _inks(c, inks))
    if score:
        plan("ScoreclockTeamSubwdgt", lambda c: (c.value("setData", "TEXT_PADDING", score[0]), c.value("setData", "SINGLE_DIGIT_TEXT_OFFSET", score[1])))
    if dark is not None:
        plan("ScoreclockTimeSubwdgt", lambda c: _inks(c, dict.fromkeys(("_periodLabel", *TIMER, *COLONS), dark), "animIn", "_isPostGoal"))
        plan("ScoreclockStatsSubwdgt", lambda c: _inks(c, dict.fromkeys(("_awayStat", "_homeStat", "_statName"), dark), "animIn"))
    if not boxed:
        plan("ScoreclockLogoSubwdgt", _unboxed)
    if places:
        plan("ScoreclockWdgt", lambda c: _move(c, places))
    if messages:
        plan("ScoreclockMessageSubwdgt", lambda c: _move(c, messages))
    if beside:
        plan("ScoreclockStatsSubwdgt", lambda c: _beside(c, *beside))
    if apart:
        plan("ScoreclockTimeSubwdgt", lambda c: _apart(c, *apart))
    out, last = bytearray(), 0
    for kind, start, a, b in SB.parts(body):
        if kind != SB.CODE:
            continue
        head = body.index(b"\0", a + 4) + 1
        if PLACE.encode() not in body[head:b]:
            continue
        code = Code(body[head:b])
        changes = todo.pop(code.name, None)
        if changes is None:
            continue
        try:
            for change in changes:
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
