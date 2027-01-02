"""Draws the jerseys of the DESIGN page: the flat picture of a whole jersey, as the game gets it, and the jersey on a player from one side.

A part of the game's editor is up to five masks (nhl27core.gamefiles.jerseykit): `Part` keeps how much of each of its colours a pixel has, and
mixes them. `flat` puts the logos on a mixed jersey, `Letters` the name and the numbers (for the page only: the game draws them itself), `Side` shows
the flat picture on the jersey's shape. A logo's place: the middle (x, y) and the width `size` as parts of the picture's side, `turn` in degrees clockwise."""
from __future__ import annotations

import math
from array import array
from itertools import groupby
from operator import itemgetter

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen, QRadialGradient

from nhl27core.gamefiles import pictures
from nhl27core.gamefiles.jerseykit import SIZE

MODE, FORM = QPainter.CompositionMode, QImage.Format
SIDE = 2048                                                 # of the flat picture on the page
VIEWS = {"front": 0, "left": -75, "back": 180, "right": 75}  # how far the player is turned
STAGE, DRAFT = 1520, 2                                      # pixels of the jersey on the player; while something moves every second one
LIGHT = 760                                                 # the light needs fewer
SMALL, TILE = 256, 5                                        # a design to choose from: its flat picture, and every how many pixels of the stage
LOGO = 1024                                                 # the largest side of a logo's picture
NAME, NUMBER = "PLAYER", "27"
ROWS = (("ABCDEFGHIJKL'M.NO", 0, 97), ("PQRSTUVWXYZ", 97, 202), ("01234", 202, 481), ("56789", 481, 737), ("0123456789", 737, 896))      # a font's picture, of 1024
LETTERS = 0.845                                             # right of it: the captain's C and A
WHERE = {"name": 180, "number_back": 180, "number_arm_left": -90, "number_arm_right": 90, "captain": 0}                    # which way up


def rgba(data, w, h) -> QImage:
    return QImage(data, w, h, 4 * w, FORM.Format_RGBA8888).copy()


def grey(data, w, h) -> QImage:
    return QImage(data, w, h, w, FORM.Format_Alpha8).copy()


def blank(w, h) -> QImage:
    im = QImage(w, h, FORM.Format_ARGB32_Premultiplied)
    im.fill(0)
    return im


def q(colour: int) -> QColor:
    return QColor(colour >> 16 & 255, colour >> 8 & 255, colour & 255)


class Part:
    """The masks of a design, a font, socks, pants or a logo."""

    def __init__(self, masks, side=0):
        """masks: [(width, height, RGBA)]; side: made this wide, 0 = as they are."""
        self.w, self.h = masks[0][:2]
        self.shares = {}                                    # zone (from 1): how much of it each pixel has
        self.solid = None                                   # the first mask's own transparency: the letters of a font
        for n, (w, h, data) in enumerate(masks):
            if side and side != w:
                im = rgba(data, w, h).convertToFormat(FORM.Format_RGBX8888).scaled(side, side * h // w, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if n == 0:
                    self.solid = grey(data[3::4], w, h).scaled(side, side * h // w, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                w, h, data = im.width(), im.height(), bytes(im.constBits())
            elif n == 0:
                self.solid = grey(data[3::4], w, h)
            self.w, self.h = w, h
            for c in range(3):
                one = data[c::4]
                if max(one) > 8:
                    self.shares[3 * n + c + 1] = grey(one, w, h)

    def mix(self, colours, under=None) -> QImage:
        """Like the game: the colours times their shares, added up. under: the colour where no share is, None = nothing there."""
        out = blank(self.w, self.h)
        p = QPainter(out)
        p.setCompositionMode(MODE.CompositionMode_Plus)
        for zone, share in self.shares.items():
            one = QImage(self.w, self.h, FORM.Format_ARGB32_Premultiplied)
            one.fill(q(colours[zone - 1] if zone <= len(colours) else 0))
            o = QPainter(one)
            o.setCompositionMode(MODE.CompositionMode_DestinationIn)
            o.drawImage(0, 0, share)
            o.end()
            p.drawImage(0, 0, one)
        if under is not None:
            p.setCompositionMode(MODE.CompositionMode_DestinationOver)
            p.fillRect(0, 0, self.w, self.h, q(under))
        p.end()
        return out

    def cut(self, colours, cover=None) -> QImage:
        """`mix` inside the letters, or inside `cover`."""
        out = self.mix(colours)
        p = QPainter(out)
        p.setCompositionMode(MODE.CompositionMode_DestinationIn)
        p.drawImage(QRect(0, 0, self.w, self.h), cover or self.solid)
        p.end()
        return out


# ---------------------------------------------------------------- logos
def read(path) -> QImage:
    """A player's own picture as a logo, without the empty rim; an empty image when it can't be read."""
    r = QImageReader(str(path))
    r.setAutoTransform(True)
    r.setDecideFormatFromContent(True)
    im = r.read()
    if im.isNull() or min(im.width(), im.height()) < 8:
        return QImage()
    im = im.convertToFormat(FORM.Format_ARGB32_Premultiplied)
    if max(im.width(), im.height()) > 2 * LOGO:
        im = im.scaled(2 * LOGO, 2 * LOGO, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    im = trim(im)
    if max(im.width(), im.height()) > LOGO:
        im = im.scaled(LOGO, LOGO, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return im


def trim(im: QImage) -> QImage:
    w, h = im.width(), im.height()
    plain = im.convertToFormat(FORM.Format_RGBA8888)         # a name for it: its pixels go with it
    a = bytes(plain.constBits())[3::4]
    rows = [y for y in range(h) if max(a[y * w:(y + 1) * w]) > 8]
    cols = [x for x in range(w) if max(a[x::w]) > 8]
    return im.copy(cols[0], rows[0], cols[-1] - cols[0] + 1, rows[-1] - rows[0] + 1) if rows and cols else QImage()


def _place(p, side, x, y, turn):
    p.save()
    p.translate(x * side, y * side)
    p.rotate(turn)


def put(im: QImage, art: QImage, logo: dict) -> None:
    """One logo onto the flat picture."""
    side, w = im.width(), logo["size"] * im.width()
    h = w * art.height() / art.width()
    if 2 * w < art.width():                                  # a picture made much smaller: softly, in one step before
        art = art.scaled(max(1, round(w * 1.5)), max(1, round(h * 1.5)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    p = QPainter(im)
    p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
    _place(p, side, logo["x"], logo["y"], logo["turn"])
    p.drawImage(QRectF(-w / 2, -h / 2, w, h), art)
    p.restore()
    p.end()


def frame(im: QImage, art: QImage, logo: dict) -> None:
    """The line around the chosen logo."""
    side, w = im.width(), logo["size"] * im.width()
    h = w * art.height() / art.width()
    p = QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _place(p, side, logo["x"], logo["y"], logo["turn"])
    for colour, style in ((QColor(0, 0, 0, 170), Qt.PenStyle.SolidLine), (QColor(255, 255, 255), Qt.PenStyle.DashLine)):
        k = side / 1024
        p.setPen(QPen(colour, 2.4 * k, style))
        p.drawRect(QRectF(-w / 2 - 4 * k, -h / 2 - 4 * k, w + 8 * k, h + 8 * k))
    p.restore()
    p.end()


def hit(logo: dict, tall: float, u: float, v: float) -> bool:
    """(u, v) lies on the logo; tall: its height as a part of its width."""
    a, dx, dy = math.radians(-logo["turn"]), u - logo["x"], v - logo["y"]
    x, y = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
    least = 0.012                                            # a small one can be grabbed too
    return abs(x) <= max(least, logo["size"] / 2) and abs(y) <= max(least, logo["size"] * tall / 2)


# ---------------------------------------------------------------- name and numbers
def _runs(alpha: bytes, w, top, bottom, right) -> list[tuple[int, int]]:
    """Where letters are in a row of a font's picture, from left to right."""
    solid, line = bytes(128) + b"\1" * 128, 0
    for y in range(top, bottom):
        line |= int.from_bytes(alpha[y * w:y * w + right].translate(solid), "little")
    on, out, start = line.to_bytes(right, "little"), [], None
    for x, v in enumerate((*on, 0)):
        if v and start is None:
            start = x
        elif not v and start is not None:
            out.append((start, x))
            start = None
    return [r for r in out if r[1] - r[0] > 5 or len(out) < 4]


class Letters:
    """The letters and digits of a font, cut out of its picture."""

    def __init__(self, part: Part):
        self.part, w = part, part.w
        im = part.solid.convertToFormat(FORM.Format_Alpha8)
        line = im.bytesPerLine()
        alpha, k = bytes(im.constBits()), w / 1024
        alpha = b"".join(alpha[y * line:y * line + w] for y in range(part.h))
        self.at = {}                                        # (row, letter): its place
        for n, (text, top, bottom) in enumerate(ROWS):
            top, bottom = round(top * k), round(bottom * k)
            runs = _runs(alpha, w, top, bottom, round(w * LETTERS) if n in (1, 2, 3) else w)
            while 0 < len(runs) < len(text):                 # two that touch
                i = max(range(len(runs)), key=lambda i: runs[i][1] - runs[i][0])
                a, b = runs[i]
                runs[i:i + 1] = [(a, (a + b) // 2), ((a + b) // 2, b)]
            for letter, (a, b) in zip(text, runs):
                self.at[n, letter] = QRect(a, top, b - a, bottom - top)
        self.at[5, "C"] = QRect(round(w * LETTERS), round(150 * k), round(w * (1 - LETTERS)), round(240 * k))

    def text(self, atlas: QImage, rows, text, gap=0.06) -> QImage:
        boxes = [next((self.at[n, c] for n in rows if (n, c) in self.at), None) for c in text]
        boxes = [b for b in boxes if b]
        if not boxes:
            return blank(8, 8)
        space = round(gap * boxes[0].height())
        out, x = blank(sum(b.width() for b in boxes) + space * (len(boxes) - 1), max(b.height() for b in boxes)), 0
        p = QPainter(out)
        for b in boxes:
            p.drawImage(QPointF(x, 0), atlas, QRectF(b))
            x += b.width() + space
        p.end()
        return out

    def put(self, im: QImage, atlas: QImage, spots: dict) -> None:
        """Name, numbers and the C where the design has them. atlas: the font in its colours."""
        side = im.width()
        for what, turn in WHERE.items():
            if what not in spots:
                continue
            x, y, wide, tall = spots[what]
            art = self.text(atlas, (0, 1), NAME) if what == "name" else self.text(atlas, (5,), "C") if what == "captain" else self.text(atlas, (2, 3) if what == "number_back" else (4,), NUMBER)
            art = trim(art)
            if art.isNull():
                continue
            k = min(tall * side * (0.92 if what != "name" else 0.8) / art.height(), wide * side * (1.5 if "number" in what else 1) / art.width())
            put(im, art, {"x": x, "y": y, "size": art.width() * k / side, "turn": turn})


# ---------------------------------------------------------------- on the player
def _wash(table, plane, w, h) -> QImage:
    """One of 256 colours for each byte. table: [(r, g, b, alpha)], not multiplied."""
    im = QImage(bytes(plane), w, h, w, FORM.Format_Indexed8)
    im.setColorTable([(a << 24) | r << 16 | g << 8 | b for r, g, b, a in table])
    return im.convertToFormat(FORM.Format_ARGB32_Premultiplied)


def relief(w, h, right, up) -> QImage:
    """Seams, stitches and weave (nhl27core.gamefiles.cloth.seams) as light and dark to lay over the flat picture. The light comes from the upper
    left of the player, so its way over the flat picture is another one on the back and on each sleeve."""
    out = blank(w, h)
    mean = [sum(p[::97]) / len(p[::97]) for p in (right, up)]
    grey8, ramp = FORM.Format_Grayscale8, bytes(range(256))

    def plane(data, middle, way):
        """128 = flat; way: 1 or -1."""
        return QImage(data.translate(bytes(max(0, min(255, round(127.5 + way * (v - middle)))) for v in ramp)), w, h, w, grey8).copy()
    x, y = ({way: plane(d, m, way) for way in (1, -1)} for d, m in zip((right, up), mean))
    table = []
    for v in range(256):
        r = max(-0.5, min(0.5, 1.4 * (v - 128) / 127.5))
        table.append((255, 255, 255, round(255 * r * 0.5)) if r > 0 else (0, 0, 0, round(-255 * r)))
    for (u0, v0, u1, v1), (wx, wy) in (((0, 0, 1, 0.43), (1, -1)), ((0, 0.43, 1, 1), (-1, 1)), ((0, 0.3, 0.32, 0.7), (1, 1)), ((0.68, 0.3, 1, 0.7), (-1, -1))):
        at = QRect(round(u0 * w), round(v0 * h), round((u1 - u0) * w), round((v1 - v0) * h))
        both = x[wx].copy(at).convertToFormat(FORM.Format_RGB32)
        p = QPainter(both)
        p.setOpacity(0.5)
        p.drawImage(0, 0, y[wy], at.x(), at.y(), at.width(), at.height())
        p.end()
        both = both.convertToFormat(grey8)
        line, n = both.bytesPerLine(), at.width()
        data = bytes(both.constBits())
        part = _wash(table, b"".join(data[i * line:i * line + n] for i in range(at.height())), n, at.height())
        p = QPainter(out)
        p.setCompositionMode(MODE.CompositionMode_Source)
        p.drawImage(at.topLeft(), part)
        p.end()
    return out


def lay(flat: QImage, over: QImage) -> None:
    p = QPainter(flat)
    p.drawImage(QRect(0, 0, flat.width(), flat.height()), over)
    p.end()


def glow(n=512) -> QImage:
    """The wall behind the jersey: a soft light in the middle."""
    im = blank(n, n)
    g = QRadialGradient(0.5 * n, 0.42 * n, 0.72 * n)
    for at, colour in ((0, "#3B475C"), (0.45, "#232B3A"), (1, "#0D1017")):
        g.setColorAt(at, QColor(colour))
    p = QPainter(im)
    p.fillRect(0, 0, n, n, g)
    p.end()
    return im


class Side:
    """The jersey from one side: which pixel of the flat picture each pixel shows, and the light on it."""

    def __init__(self, at: array, glass: QImage, size, side=SIDE):
        """at: for size x size pixels; side * side = nothing. glass: shade and shine, of any size."""
        self.size, self.at, self.glass, self.side = size, at, glass, side
        none = side * side
        self._runs, self._wanted = [], array("I")            # the stretches of pixels that show something
        for y in range(size):
            line = at[y * size:(y + 1) * size]
            if min(line) == none:
                continue
            x = 0
            for empty, cells in groupby(line, none.__eq__):
                n = len(list(cells))
                if not empty:
                    self._runs.append((4 * (y * size + x), 4 * len(self._wanted), 4 * n))
                    self._wanted.extend(line[x:x + n])
                x += n

    @staticmethod
    def washed(keep, shine, w, h) -> QImage:
        """What `cloth.View.light` gives, as one picture to lay over the jersey."""
        out = _wash([(0, 0, 0, 255 - v) for v in range(256)], keep, w, h)
        p = QPainter(out)
        p.drawImage(0, 0, _wash([(220, 240, 255, v) for v in range(256)], shine, w, h))
        p.end()
        return out

    def smaller(self, by: int, side=None) -> Side:
        """Every `by`-th pixel, for a flat picture of another size."""
        n, side = self.size // by, side or self.side
        rows = (self.at[(y * by + by // 2) * self.size + by // 2:(y * by + by // 2) * self.size + self.size:by][:n] for y in range(n))
        at = array("I")
        for row in rows:
            at.extend(row)
        if side != self.side:
            k, old, none = self.side // side, self.side, self.side ** 2
            at = array("I", (side * side if i == none else i // old // k * side + i % old // k for i in at))
        return Side(at, self.glass, n, side)

    def show(self, flat: QImage) -> QImage:
        """On nothing: the page's own background shows around it."""
        n = self.size
        if not hasattr(self, "_get"):
            self._get = itemgetter(*self._wanted)
            self._over = self.glass.scaled(n, n, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pixels = array("I")
        pixels.frombytes(flat.constBits())
        got, out = memoryview(array("I", self._get(pixels))).cast("B"), bytearray(4 * n * n)
        for to, start, many in self._runs:
            out[to:to + many] = got[start:start + many]
        im = QImage(out, n, n, 4 * n, FORM.Format_ARGB32_Premultiplied).copy()
        p = QPainter(im)
        p.setCompositionMode(MODE.CompositionMode_SourceAtop)
        p.drawImage(0, 0, self._over)
        p.end()
        return im

    def rest(self) -> None:
        """Not shown now: what makes it quick takes much memory."""
        if hasattr(self, "_get"):
            del self._get, self._over

    def place(self, x: float, y: float) -> tuple[float, float] | None:
        """(u, v) of the flat picture at (x, y) of the view, both from 0 to 1."""
        if not (0 <= x < 1 and 0 <= y < 1):
            return None
        i = self.at[int(y * self.size) * self.size + int(x * self.size)]
        return None if i == self.side ** 2 else ((i % self.side + 0.5) / self.side, (i // self.side + 0.5) / self.side)


def finished(masks, colours, logos) -> bytes:
    """The whole jersey as the game gets it. masks: whole; logos: [(picture, place)]."""
    im = Part(masks).mix(colours, colours[0])
    for art, logo in logos:
        put(im, art, logo)
    im = im.convertToFormat(FORM.Format_RGBA8888)
    return pictures.encode1(SIZE, SIZE, bytes(im.constBits()))
