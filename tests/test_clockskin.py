"""Pictures in the score clock: made-up pictures, and with NHL27FM_TEST_GAME set to a game folder also that game's own clock (only
read). python -m unittest"""
import os
import random
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhl27core.gamefiles import clockskin as C, pictures as P, scorebug as S        # noqa: E402
from nhl27core.gamefiles.archive import GameFiles                                   # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME")


def info(w, h):
    b = bytearray(0xB0)
    b[0x0C] = 0x3C
    struct.pack_into("<HH", b, 0x16, w, h)
    return bytes(b)


class Blocks(unittest.TestCase):
    def read(self, w, h, rgba):
        W, H, got = P.image(info(w, h), P.encode(w, h, rgba))
        line = (w + 3) // 4 * 16
        self.assertEqual((W, H), (w, h))
        return b"".join(got[y * line:y * line + 4 * w] for y in range(h))

    def test_flat(self):
        for w, h in ((64, 64), (600, 136), (16, 80), (4, 40), (196, 40)):
            self.assertEqual(self.read(w, h, bytes((255, 0, 0, 255)) * w * h), bytes((255, 0, 0, 255)) * w * h)
            self.assertEqual(self.read(w, h, bytes(4) * w * h), bytes(4) * w * h)

    def test_soft(self):
        w, h = 200, 72                                      # a ramp of colour, and one of transparency
        rgba = b"".join(bytes((x, 255 - x, y, 55 + x)) for y in range(h) for x in range(w))
        got = self.read(w, h, rgba)
        self.assertLess(max(abs(a - b) for a, b in zip(rgba, got)), 9)

    def test_places(self):
        w, h = 264, 132                                     # every block a colour of its own: none lands in another's place
        r = random.Random(5)
        own = [(r.randrange(32) * 255 // 31, r.randrange(64) * 255 // 63, r.randrange(32) * 255 // 31, 255) for _ in range(w * h // 16)]
        rgba = b"".join(bytes(own[y // 4 * (w // 4) + x // 4]) for y in range(h) for x in range(w))
        self.assertLess(max(abs(a - b) for a, b in zip(rgba, self.read(w, h, rgba))), 2)

    def test_size(self):
        self.assertRaises(ValueError, P.encode, 8, 8, bytes(4))


@unittest.skipUnless(GAME, "needs a game folder")
class Clock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.swf = S.original(GAME)

    def codes(self, swf):
        _, body = S.unpack(swf)
        heads = [(body.index(b"\0", a + 4) + 1, b) for k, _, a, b in S.parts(body) if k == S.CODE]
        return [C.Code(body[a:b]) for a, b in heads if C.PLACE.encode() in body[a:b]]

    def test_unchanged(self):
        codes = self.codes(self.swf)
        self.assertGreater(len(codes), 40)
        for c in codes:
            self.assertEqual(c.done(), c.b)

    def test_skin(self):
        styles = {"Team": {"teamAbbrProps": {"x": 300, "style": "FONT_HEADER_6"}}, "Time": {"periodLabelProps": {"y": -3}, "bgGradientProps": {"alpha": 0}, "bgProps": {"+": {"rb": 9, "rt": 0}}}}
        new = C.skin(self.swf, front=True, back=True, logos=True, styles=styles)
        self.assertEqual(S.check(new, self.swf)["changed"], 5)
        self.assertIsNotNone(S.fit(new, len(self.swf)))                                # lies where the old one lay
        code = {c.name: c for c in self.codes(new)}
        said = {c.words[s[3]] for c in [code["ScoreclockWdgtData"]] for s in c.steps("") if s[2] == 0x2C}
        self.assertLessEqual({C.FRONT[1].encode(), C.BACK[1].encode()}, said)
        steps = code["ScoreclockTeamSubwdgt"].steps("setData")                         # every jump ends at the start of an instruction
        b, starts = code["ScoreclockTeamSubwdgt"].b, {s[0] for s in steps}
        for at, end, op, _ in steps:
            if 0x0C <= op <= 0x1A:
                self.assertIn(end + int.from_bytes(b[at + 1:at + 4], "little", signed=True), starts)
        numbers = [s[3] for s in code["ScoreclockTeamSubwdgtStyle"].steps("") if s[2] == 0x25]
        self.assertIn(300, numbers)
        time = code["ScoreclockTimeSubwdgtStyle"]
        steps = time.steps("")
        end = next(i for i, s in enumerate(steps) if s[2] == 0x68 and time.word(s[3]) == "bgProps")
        self.assertEqual((steps[end - 1][3], [s[3] for s in steps[end - 4:end - 1] if s[2] == 0x24], time.words[steps[end - 5][3]]), (7, [9, 0], b"rb"))

    def test_line(self):
        """Everything on one line: where the parts hang, the texts' colours, and every jump still ends at an instruction."""
        new = C.skin(self.swf, front=True, back=True, logos=True, inks={"_teamScore": 0xF6C324}, boxed=False, apart=((24, 8), (90, 4)), score=(17, 13),
                     places={"_homeTeamMount": (199, 0), "_mainPostGoalMount": (80, 48), "_logoMount": (0, 48)}, messages={"_homeMessageMount": (199, 46)})
        S.check(new, self.swf)
        self.assertIsNotNone(S.fit(new, len(self.swf)))
        code = {c.name: c for c in self.codes(new)}

        def hangs(c, name):
            steps = c.steps("_configUI")
            at = next(i for i, s in enumerate(steps) if s[2] in (0x61, 0x68) and c.word(s[3]) == name)
            self.assertEqual((c.b[steps[at - 1][1] - 1], steps[at - 2][2]), (2, 0x55))
            return [s[3] for s in steps[at - 2 - 2 * steps[at - 2][3]:at - 2] if s[2] in (0x24, 0x25)]
        clock = code["ScoreclockWdgt"]
        sets = lambda m: [s[3] - (1 << 32 if s[3] >> 31 else 0) for s in clock.steps(m)[2:14] if s[2] in (0x24, 0x25)]                # noqa: E731
        self.assertEqual([sets(m)[:3] for m in ("_animInFaceoff", "_animOutFaceoff", "_animInTimer")], [[-3000] * 3, [236, 236, 0], [236, 236, 0]])   # away while a faceoff's panel is there
        self.assertEqual([hangs(clock, n) for n in ("_homeTeamMount", "_mainPostGoalMount", "_logoMount", "_awayTeamMount")], [[199, 0], [80, 48], [0, 48], [80, 0]])
        self.assertEqual(hangs(code["ScoreclockMessageSubwdgt"], "_homeMessageMount"), [199, 46])
        for name, method in (("ScoreclockTeamSubwdgt", "setData"), ("ScoreclockTimeSubwdgt", "setData")):
            c = code[name]
            steps = c.steps(method)
            for at, end, op, _ in steps:
                if 0x0C <= op <= 0x1A:
                    self.assertIn(end + int.from_bytes(c.b[at + 1:at + 4], "little", signed=True), {s[0] for s in steps})
        self.assertRaises(S.ScorebugError, C.skin, self.swf, places={"_nobody": (0, 0)})

    def test_wide(self):
        """A bar over the whole screen: other pictures, as wide as the screen, and the clock stays beside a faceoff's panel."""
        new = C.skin(self.swf, front=True, back=True, at=(0, -50), wide=True, aside=False, beside=(-9, 20, 49))
        self.assertIsNotNone(S.fit(new, len(self.swf)))
        code = {c.name: c for c in self.codes(new)}
        said = {c.words[s[3]] for c in [code["ScoreclockWdgtData"]] for s in c.steps("") if s[2] == 0x2C}
        self.assertLessEqual({C.WIDE_FRONT[1].encode(), C.WIDE_BACK[1].encode()}, said)
        own = {c.name: c for c in self.codes(self.swf)}["ScoreclockWdgt"]
        clock = code["ScoreclockWdgt"]
        self.assertEqual(len(clock.steps("_animInFaceoff")), len(own.steps("_animInFaceoff")))
        self.assertEqual(sum(s[2] == 0x25 and s[3] == 1920 for s in clock.steps("_configUI")), 2)

    def test_dark(self):
        """Dark texts for light boxes: on the clock, not on the card of a goal; the jump past them ends right behind the last one."""
        new = C.skin(self.swf, front=True, back=True, wide=True, beside=(-9, 20, 49), dark=0x14161B, apart=((24, 8), (90, 4)))
        self.assertIsNotNone(S.fit(new, len(self.swf)))
        code = {c.name: c for c in self.codes(new)}
        for name, parts in (("ScoreclockTimeSubwdgt", 1 + len(C.TIMER + C.COLONS)), ("ScoreclockStatsSubwdgt", 3)):
            c = code[name]
            steps = c.steps("setData")
            self.assertEqual(sum(s[2] == 0x2C and c.words[s[3]] == b"color" for s in steps), parts)
            jumps = [end + int.from_bytes(c.b[at + 1:at + 4], "little", signed=True) for at, end, op, _ in steps if 0x0C <= op <= 0x1A]
            self.assertLessEqual(set(jumps), {s[0] for s in steps})
            last = max(i for i, s in enumerate(steps) if s[2] == 0x2C and c.words[s[3]] == b"color")
            behind = next(s[1] for s in steps[last:] if s[2] == 0x29)                     # the last one's result dropped
            self.assertEqual(behind in jumps, name == "ScoreclockTimeSubwdgt")

    def test_refused(self):
        for styles in ({"Team": {"nothing": {"x": 1}}}, {"Team": {"bgGlow": {"nothing": 1}}}, {"Nobody": {}}):
            self.assertRaises(S.ScorebugError, C.skin, self.swf, styles=styles)

    def test_pictures(self):
        with GameFiles(GAME) as g:
            for name in (C.FRONT[0], C.BACK[0], C.WIDE_FRONT[0], C.WIDE_BACK[0], C.LOGO, C.HEX, C.GLOW, C.SHADE, C.LINE):
                locs = [x for n, x in g.bundles("ui", "ui/textures/" + name + "_")][-1]
                w, h = P.size(P.decompress(g._range(locs[-2]), P.zstd()))
                writes, want = P.plan(g, name, bytes(4 * w * h))
                self.assertEqual(len(writes) - len({x[0] for x in want}), len(want), name)
                if name in (C.FRONT[0], C.BACK[0]):
                    self.assertEqual((w, h), C.SIZE)
                if name in (C.WIDE_FRONT[0], C.WIDE_BACK[0]):
                    self.assertEqual((w, h), C.WIDE)


if __name__ == "__main__":
    unittest.main()
