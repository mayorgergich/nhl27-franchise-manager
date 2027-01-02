"""The parts of the game's jersey editor for the DESIGN page, read from the player's copy of the game and kept in <home>/kit/ in a form
that is quick to open: small pictures for choosing, whole ones for the jersey being worked on. Everything here runs off the main thread."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import zlib
from array import array
from pathlib import Path

from PySide6.QtGui import QImage

from app import jerseyart as A
from nhl27core.gamefiles import cloth, gamefolder as GF, jerseykit as K
from nhl27core.gamefiles.archive import GameFiles

LOOK = 2                                                    # raised when something is kept in another way
TILE = {"jersey": (2, None), "sock": (4, None), "pant": (8, None), "font": (1, (0, 50, 216, 120))}        # step and blocks of the small pictures
BANDS = (("NAME", 0, 200), ("NUMBER", 200, 737), ("ARMS", 737, 896), ("HELMET", 896, 1024))


def _zones(masks) -> list[str]:
    """What each colour of a font is for, from a small copy of its whole picture: its band with most of it."""
    out = []
    for w, h, data in masks:
        solid = masks[0][2][3::4]
        for c in range(3):
            one, best = data[c::4], ("", 0)
            for name, top, bottom in BANDS:
                a, b = top * h // 1024 * w, bottom * h // 1024 * w
                much = sum(v for v, s in zip(one[a:b], solid[a:b]) if s > 127)
                best = max(best, (name, much), key=lambda x: x[1])
            out.append(best[0])
    return out


class Parts:
    def __init__(self, home: Path):
        self.home = home
        self.dir = None

    def open(self, game) -> None:
        """The folder for this game; those of a game before its update go."""
        mark = hashlib.sha1(json.dumps([LOOK, *GF.signature(game)]).encode()).hexdigest()[:12]
        self.game, self.dir = game, self.home / mark
        self.home.mkdir(parents=True, exist_ok=True)
        for p in self.home.iterdir():
            if p.is_dir() and len(p.name) == 12 and p.name != mark:
                shutil.rmtree(p, ignore_errors=True)
        (self.dir / "logos").mkdir(parents=True, exist_ok=True)
        for p in self.dir.glob("side_*"):                    # kept by the page before it drew cloth
            p.unlink(missing_ok=True)

    def _keep(self, name, data: bytes) -> None:
        new = self.dir / f"{name}.{os.getpid()}.tmp"
        new.write_bytes(data)
        os.replace(new, self.dir / name)

    def _masks(self, name, make) -> list[tuple[int, int, bytes]]:
        """Kept masks, or made now."""
        f = self.dir / f"{name}.masks"
        try:
            head, _, data = f.read_bytes().partition(b"\n")
            sizes, data, out = json.loads(head), zlib.decompress(data), []
            for w, h in sizes:
                out.append((w, h, data[:4 * w * h]))
                data = data[4 * w * h:]
            if out and len(out[-1][2]) == 4 * out[-1][0] * out[-1][1] and not data:
                return out
        except (OSError, ValueError, zlib.error):
            pass
        out = make()
        self._keep(f.name, json.dumps([x[:2] for x in out]).encode() + b"\n" + zlib.compress(b"".join(x[2] for x in out), 1))
        return out

    # ------------------------------------------------------------ what there is
    def options(self) -> dict:
        """The lists of `jerseykit.options`, the logos only those with a picture."""
        f = self.dir / "options.json"
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        with GameFiles(self.game) as g:
            o = K.options(g)
            there = K.logos(g)
        o["logos"] = [x for x in o["logos"] if x["id"] in there]
        self._keep(f.name, json.dumps(o).encode())
        return o

    def _small(self, g, kind, cut, number) -> A.Part:
        step, box = TILE[kind]
        return A.Part(self._masks(f"small_{kind}_{cut}_{number}", lambda: K.masks(g, kind, cut, number, step, box)))

    def fill(self, o: dict, tell) -> None:
        """Makes the small pictures that are not there yet, a minute of work; `tell` after each. Leaves time for the page between them."""
        todo = [("jersey", x["cut"], x["id"]) for x in sorted(o["designs"], key=lambda x: -x["cut"])] + [(k, 1, x["id"]) for k, key in (("font", "fonts"), ("sock", "socks"), ("pant", "pants")) for x in o[key]]
        todo = [x for x in todo if not (self.dir / f"small_{x[0]}_{x[1]}_{x[2]}.masks").is_file()]
        logos = [x["id"] for x in o["logos"] if not (self.dir / "logos" / f"{x['id']}.png").is_file()]
        if not todo and not logos:
            return
        with GameFiles(self.game) as g:
            places = K.logos(g)
            many = len(logos) // max(1, len(todo)) + 1
            for n in range(max(len(todo), -(-len(logos) // many))):           # some of both in turn: every tab fills at once
                for x in todo[n:n + 1]:
                    self._small(g, *x)
                for number in logos[n * many:(n + 1) * many]:
                    got = K.logo(g, places[number])
                    if got:
                        to = self.dir / "logos" / f"{number}.png"
                        A.rgba(got[2], *got[:2]).save(str(to) + ".tmp", "PNG")
                        os.replace(str(to) + ".tmp", to)
                tell()
                time.sleep(0.01)

    def names(self, font) -> list[str]:
        """What each colour of a font is for."""
        with GameFiles(self.game) as g:
            return _zones(K.masks(g, "font", 1, font, 4))

    def small(self, kind, cut, number) -> A.Part | None:
        f = self.dir / f"small_{kind}_{cut}_{number}.masks"
        return A.Part(self._masks(f.stem, list)) if f.is_file() else None

    # ------------------------------------------------------------ whole parts
    def part(self, kind, cut, number) -> A.Part:
        def make():
            with GameFiles(self.game) as g:
                got = K.masks(g, kind, cut, number)
            return [self._smaller(x, A.SIDE) for x in got]
        return A.Part(self._masks(f"{kind}_{cut}_{number}_{A.SIDE}", make))

    @staticmethod
    def _smaller(mask, side):
        w, h, data = mask
        if w <= side:
            return mask
        colours = A.rgba(data, w, h).convertToFormat(QImage.Format.Format_RGBX8888).scaled(side, side * h // w, A.Qt.AspectRatioMode.IgnoreAspectRatio, A.Qt.TransformationMode.SmoothTransformation)
        return side, side * h // w, bytes(colours.constBits())

    def spots(self, cut, design) -> dict:
        with GameFiles(self.game) as g:
            return K.spots(g, cut, design)

    def side(self, cut, view) -> A.Side:
        f, n, m = self.dir / f"view_{cut}_{view}", 4 * A.STAGE ** 2, A.LIGHT ** 2
        try:
            data = zlib.decompress(f.read_bytes())
        except (OSError, zlib.error):
            data = b""
        if len(data) != n + 2 * m:
            with GameFiles(self.game) as g:
                shape = cloth.View(K.mesh(g, cut), A.VIEWS[view])
                light = shape.light(A.LIGHT, cloth.folds(g, cut), cloth.shadows(g, cut))
            data = shape.places(A.STAGE, A.SIDE).tobytes() + bytes(light[0]) + bytes(light[1])
            self._keep(f.name, zlib.compress(data, 1))
        return A.Side(array("I", data[:n]), A.Side.washed(data[n:n + m], data[n + m:], A.LIGHT, A.LIGHT), A.STAGE)

    def tile(self, cut) -> A.Side:
        """The front for the designs to choose from."""
        return self.side(cut, "front").smaller(A.TILE, A.SMALL)

    def seams(self, cut, design) -> QImage:
        """What a design's seams and weave do to the light, to lay over its flat picture."""
        f = self.dir / f"seams_{cut}_{design}.png"
        im = QImage(str(f))
        if im.width() != A.SIDE:
            with GameFiles(self.game) as g:
                im = A.relief(*cloth.seams(g, cut, design))
            if im.width() != A.SIDE:
                im = im.scaled(A.SIDE, A.SIDE, A.Qt.AspectRatioMode.IgnoreAspectRatio, A.Qt.TransformationMode.SmoothTransformation)
            im.save(f"{f}.{os.getpid()}.tmp", "PNG", 90)
            os.replace(f"{f}.{os.getpid()}.tmp", f)
        return im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

    def logo(self, one: dict) -> tuple[A.Part, QImage] | QImage:
        """(its masks, its cut-out) of a logo whose colours can be chosen, else its picture. one: as `options` names it."""
        def make():
            with GameFiles(self.game) as g:
                got = None if one["fixed"] else K.logo_masks(g, one["name"])
                if got:
                    return [self._smaller(x, 512) for x in (*got[0], got[1])]
                places = K.logos(g, True) or K.logos(g)
                got = K.logo(g, places[one["id"]])
            return [got]
        masks = self._masks(f"logo_{one['id']}", make)
        if len(masks) == 1:
            return A.trim(A.rgba(masks[0][2], *masks[0][:2]).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))
        w, h, cut = masks[-1]
        return A.Part(masks[:-1]), A.grey(cut[0::4], w, h)

    # ------------------------------------------------------------ for the game
    def finished(self, cut, design, colours, logos, mark: str) -> bytes:
        """The jersey as the game gets it, kept by `mark`: what it is made of."""
        f = self.dir / f"done_{mark}"
        try:
            data = zlib.decompress(f.read_bytes())
            if len(data) == K.SIZE * K.SIZE // 2:
                return data
        except (OSError, zlib.error):
            pass
        with GameFiles(self.game) as g:
            masks = K.masks(g, "jersey", cut, design)
        data = A.finished(masks, colours, logos)
        self._keep(f.name, zlib.compress(data, 1))
        return data

    def only(self, marks) -> None:
        """Finished jerseys that are not used any more go."""
        for p in self.dir.glob("done_*"):
            if p.name[5:] not in marks:
                p.unlink(missing_ok=True)
