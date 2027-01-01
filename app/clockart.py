"""Draws a score clock of the player's own: a logo, a strip with two texts, and colours -> the pictures for the game, and a preview.

A design is a plain dict (see NEW) and a picture file: the logo, or with `whole` a finished picture that takes the place of the logo's
box, the strip and the lines. `Kit` holds what is read once from the player's own game: its fonts and two
clubs' logos. Places and sizes are pixels of a 1920 x 1080 screen, from the clock's upper left corner."""
from __future__ import annotations

import re
import struct

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath

from nhl27core.gamefiles import clockskin as C, pictures as P
from nhl27core.gamefiles.archive import GameFiles, decompress, zstd

NEW = {"name": "MY SCOREBUG", "left": "STANLEY CUP PLAYOFFS", "right": "", "strip": "#28629E", "box": "#0E0F12", "top": True, "clubs": True, "cut": True, "whole": False, "corner": 5, "solid": 100, "team": "full"}
CHOICES = {"corner": (0, 5, 14), "solid": (100, 85, 65), "team": ("full", "fade", "bar")}
STRIPS = ("#28629E", "#14305C", "#C8102E", "#7A1C2B", "#E8590C", "#F2B705", "#1E7A46", "#0F7C86", "#5B2A86", "#3A3F4A", "#0E0F12", "#E9EBEF")
BOXES = ("#0E0F12", "#1C1F26", "#2E323C", "#0E1E3C", "#123322", "#3A0F16", "#2A1440", "#3B2A12")
AT = (-20, -34)                                             # where the picture in front of the clock begins
WIDE, TALL, STRIP = 423, 80, 31
ROW = {"teamAbbrProps": {"x": 58, "y": 4, "style": "FONT_HEADER_6"}, "bgHighlight": {"x": 2, "y": -6, "width": 52, "height": 52, "alpha": 1}}
TIME = {"periodLabelProps": {"y": 10, "style": "FONT_HEADER_6"},
        **{k: {"y": 41} for k in ("timerMinutesLabelProps", "timerSecondsLabelProps", "lastMinuteTimerSecondsLabelProps", "lastMinuteTimerDecimalLabelProps", "lastMinuteTimerTenthSecondsLabelProps")},
        **{k: {"y": 38} for k in ("timerColonLabelProps", "lastMinuteTimerColonLabelProps")}}
FONTS = {"text": "druk-text-medium.ttf", "wide": "druk-wide-medium.ttf", "score": "druk-wide-heavy.ttf"}
SIZES = {5: (35, .9), 6: (29, .8), 7: (23, .7), 9: (16, .6)}                            # the game's text styles: pixels, room between letters
SAMPLE = (("TOR", "#00205B", "2", "27"), ("MTL", "#AF1E2D", "1", "15"))                 # the preview's clubs


def colour(text, old="#000000") -> str:
    """#RRGGBB from what was typed; `old` when it is no colour."""
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(text).strip())
    return "#" + m[1].upper() if m else old


def dark(text) -> str:
    """The boxes' colour: the game writes on them in white, so a light one is made darker."""
    c = QColor(colour(text))
    return c.name().upper() if c.lightness() <= 90 else QColor.fromHsl(max(c.hslHue(), 0), c.hslSaturation(), 90).name().upper()


def _ascent(ttf: bytes) -> float:
    """How far a font's first line lies above its letters' feet, in parts of its size, as the game counts it."""
    at = {ttf[12 + 16 * i:16 + 16 * i]: struct.unpack_from(">I", ttf, 20 + 16 * i)[0] for i in range(struct.unpack_from(">H", ttf, 4)[0])}
    return struct.unpack_from(">h", ttf, at[b"hhea"] + 4)[0] / struct.unpack_from(">H", ttf, at[b"head"] + 18)[0]


class Kit:
    """Fonts and logos of the game, read in any thread; `ready()` once in the window's, before the first drawing."""

    def __init__(self, root):
        with GameFiles(root, "globals/chunkfilecollectoruicommon_fonts") as g:
            self._data = {k: g.read(g.find("/" + v)) for k, v in FONTS.items()}
        self.logos, self.families, self.up = {}, {}, {k: _ascent(v) for k, v in self._data.items()}
        with GameFiles(root) as g:
            for _, _, _, club in SAMPLE:
                for superbundle in ("contentlaunchsb", "ui"):
                    for _, locs in g.bundles(superbundle, f"ui/textures/common/teamlogos/medium/t{club}_"):
                        got = P.image(*(decompress(g._range(x), zstd()) for x in locs[-2:])) if len(locs) == P.PARTS else None
                        if got:
                            w, h, px = got
                            self.logos[club] = QImage(px, w, h, (w + 3) // 4 * 16, QImage.Format.Format_RGBA8888).copy()

    def ready(self):
        for k, data in self._data.items():
            names = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFontFromData(data))
            self.families[k] = names[0] if names else "Barlow Condensed"
        self._data = {}
        return self

    def font(self, kind, size, room=0.0) -> QFont:
        f = QFont(self.families.get(kind, "Barlow Condensed"))
        if kind == "score":
            f.setWeight(QFont.Weight.Black)
        elif f.family() != "Barlow Condensed":
            f.setWeight(QFont.Weight.Medium)
        f.setPixelSize(size)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, room)
        return f


def logo(path, cut=True) -> QImage:
    """The player's logo without empty edges; with `cut` a plain background around it goes too. An empty image when it can't be read."""
    im = QImage(str(path))
    if im.isNull():
        return im
    if max(im.width(), im.height()) > 600:
        im = im.scaled(600, 600, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    im = im.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = im.width(), im.height()
    px = bytearray(im.constBits())
    if cut and all(px[4 * i + 3] > 250 for i in (0, w - 1, w * (h - 1), w * h - 1)):
        r, g, b = px[0], px[1], px[2]
        like = lambda i: abs(px[4 * i] - r) + abs(px[4 * i + 1] - g) + abs(px[4 * i + 2] - b) < 90                          # noqa: E731
        todo = [i for i in (*range(w), *range(w * (h - 1), w * h), *range(0, w * h, w), *range(w - 1, w * h, w)) if like(i)]
        seen = bytearray(w * h)
        for i in todo:
            seen[i] = 1
        while todo:
            i = todo.pop()
            px[4 * i + 3] = 0
            x = i % w
            for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1), (i - w, i >= w), (i + w, i < w * (h - 1))):
                if ok and not seen[j] and like(j):
                    seen[j] = 1
                    todo.append(j)
                elif ok and not seen[j]:                    # the edge: as solid as it differs from the background
                    far = abs(px[4 * j] - r) + abs(px[4 * j + 1] - g) + abs(px[4 * j + 2] - b)
                    px[4 * j + 3] = min(255, far * 255 // 420)
    alpha = px[3::4]
    rows = [y for y in range(h) if max(alpha[y * w:(y + 1) * w]) > 8]
    if not rows:
        return QImage()
    cols = [x for x in range(w) if max(alpha[x::w]) > 8]
    out = QImage(bytes(px), w, h, 4 * w, QImage.Format.Format_RGBA8888)
    return out.copy(cols[0], rows[0], cols[-1] - cols[0] + 1, rows[-1] - rows[0] + 1)


def whole(path) -> QImage:
    """A finished picture, as big as the layer or a whole number of times bigger."""
    im = QImage(str(path))
    w, h = C.SIZE
    if im.isNull():
        raise ValueError("this picture can't be read")
    if im.width() % w or im.height() % h or im.width() // w != im.height() // h:
        raise ValueError(f"a finished scorebug is {w} x {h} (or {2 * w} x {2 * h}), this picture is {im.width()} x {im.height()}")
    if not im.hasAlphaChannel():
        raise ValueError("the picture has no transparent part: it would cover the score")
    return im.convertToFormat(QImage.Format.Format_RGBA8888)


def _shape(x, y, w, h, r, lt=False, rt=False, rb=False, lb=False) -> QPainterPath:
    """A box with round corners where asked."""
    p, d = QPainterPath(), 2 * r
    p.moveTo(x + (r if lt else 0), y)
    for at, cx, cy, corner, start in ((rt, x + w, y, (x + w - d, y), 90), (rb, x + w, y + h, (x + w - d, y + h - d), 0), (lb, x, y + h, (x, y + h - d), 270), (lt, x, y, (x, y), 180)):
        p.arcTo(QRectF(*corner, d, d), start, -90) if at and r else p.lineTo(cx, cy)
    p.closeSubpath()
    return p


def _front(q: QPainter, d: dict, art: QImage, kit: Kit) -> None:
    """What lies in front of the clock: the logo's box, the strip and thin lines; the clock's own parts stay free."""
    if d.get("whole"):
        q.drawImage(QRectF(*AT, *C.SIZE), art)
        return
    box, strip, top = QColor(dark(d["box"])), QColor(colour(d["strip"], NEW["strip"])), bool(d["top"])
    r = d["corner"]
    see = QColor(box)
    see.setAlpha(round(2.55 * d["solid"]))
    q.fillPath(_shape(AT[0], 0, 80 - AT[0], TALL, r, lt=not top, lb=True), see)
    lines = QColor(box).lighter(100)
    lines.setHsl(max(box.hslHue(), 0), box.hslSaturation() // 2, min(255, box.lightness() + 62))
    for line in ((79, 0, 1, 80), (273, 0, 1, 80), (323, 0, 1, 80), (274, 27, 49, 1), (274, 52, 49, 1)):
        q.fillRect(QRectF(*line), lines)
    if top:
        fill = QLinearGradient(0, -STRIP, 0, 0)
        fill.setColorAt(0, strip.lighter(108))
        fill.setColorAt(1, strip.darker(145))
        q.fillPath(_shape(AT[0], -STRIP, WIDE - AT[0], STRIP, r, lt=True, rt=True), fill)
        q.setPen(QColor("#14161B" if strip.lightness() > 165 else "white"))
        room, size = WIDE - AT[0] - 24 - (24 if d["left"] and d["right"] else 0), 21
        while size > 9 and sum(QFontMetricsF(kit.font("text", size)).horizontalAdvance(d[k]) for k in ("left", "right")) > room:
            size -= 1
        q.setFont(kit.font("text", size))
        m = QFontMetricsF(q.font())
        y = -STRIP / 2 + m.capHeight() / 2
        q.drawText(QPointF(AT[0] + 12, y), d["left"])
        q.drawText(QPointF(WIDE - 12 - m.horizontalAdvance(d["right"]), y), d["right"])
    if not art.isNull():
        k = min(92 / art.width(), 70 / art.height())
        w, h = art.width() * k, art.height() * k
        q.drawImage(QRectF(30 - w / 2, 40 - h / 2, w, h), art)


def _canvas(w, h, scale):
    im = QImage(round(w * scale), round(h * scale), QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    q = QPainter(im)
    q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
    q.scale(scale, scale)
    return im, q


def _plain(w, h, c, solid=255) -> bytes:
    c = QColor(c)
    return bytes((c.red(), c.green(), c.blue(), solid)) * (w * h)


def _strength(team: str, x: float) -> int:
    """How solid the club's colour is, `x` pixels into its row."""
    if team == "bar":
        return 255 if x < 6 else 0
    if team == "fade":
        return round(255 - 225 * min(1, max(0, (x - 30) / 150)))
    return 255 if x < 122 else 150                          # darker under the score


def pictures(d: dict, art: QImage, kit: Kit) -> dict[str, bytes]:
    """{the game's picture: RGBA pixels}"""
    im, q = _canvas(*C.SIZE, 4)
    q.translate(-AT[0], -AT[1])
    _front(q, d, art, kit)
    q.end()
    im = im.scaled(*C.SIZE, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
    return {C.FRONT[0]: bytes(im.constBits()), C.HEX: _plain(16, 80, dark(d["box"]), round(2.55 * d["solid"])),
            C.GLOW: b"".join(bytes((255, 255, 255, _strength(d["team"], x))) for x in range(196)) * 40, C.SHADE: bytes(4 * 4 * 40), C.LOGO: bytes(4 * 64 * 64)}


def template(d: dict, art: QImage, kit: Kit, scale=2) -> QImage:
    """The picture in front of the clock alone, twice as big: to go on with in another program, and to import again."""
    im, q = _canvas(*C.SIZE, scale)
    q.translate(-AT[0], -AT[1])
    _front(q, d, art, kit)
    q.end()
    return im


def _row(d: dict) -> dict:
    return {**ROW, "bgHighlight": {**ROW["bgHighlight"], "x": 7 if d["team"] == "bar" else 2}}


def clock(own: bytes, d: dict) -> bytes:
    """The game's own score clock `own`, arranged for the pictures. Its boxes lose their shine, and the last one gets the corners."""
    flat = {"bgGradientProps": {"alpha": 0}}
    whole_side = d["whole"] or d["top"]                     # the strip lies on the upper right corner
    styles = {"Time": {**TIME, **flat, "bgProps": {"+": {"rb": d["corner"], "rt": 0 if whole_side else d["corner"]}}},
              "Stats": flat, "Logo": {**flat, "bgProps": {"+": {"alpha": 0}}}}
    if d["clubs"]:
        styles["Team"] = _row(d)
    return C.skin(own, front=True, at=AT, logos=bool(d["clubs"]), styles=styles)


def preview(d: dict, art: QImage, kit: Kit, scale=2.6) -> QImage:
    """The whole clock as the game will draw it, on ice."""
    im, q = _canvas(470, 120, scale)
    q.fillRect(0, 0, 470, 120, QColor("#D5D9DD"))
    q.translate(33.5 - (AT[0] + 20), 35)
    box = QColor(dark(d["box"]))
    box.setAlpha(round(2.55 * d["solid"]))

    def text(t, x, y, style, kind="text", centre=None, c="white"):
        size, room = SIZES[style]
        q.setFont(kit.font(kind, size, room))
        q.setPen(QColor(c))
        m = QFontMetricsF(q.font())
        x = centre - m.horizontalAdvance(t) / 2 if centre is not None else x
        q.drawText(QPointF(x + 2, y + 2 + size * kit.up[kind]), t)
        return m.horizontalAdvance(t)
    for y, (name, c, score, club) in zip((0, 40), SAMPLE):
        q.save()
        q.setClipRect(QRectF(80, y, 193, 40))
        q.fillRect(QRectF(80, y, 193, 40), box)
        for x in range(193):
            side = QColor(c)
            side.setAlpha(_strength(d["team"], x))
            q.fillRect(QRectF(80 + x, y, 1, 40), side)
        if d["clubs"] and club in kit.logos:
            q.drawImage(QRectF(80 + _row(d)["bgHighlight"]["x"], y - 6, 52, 52), kit.logos[club])
        if d["clubs"]:
            text(name, 138, y + 4, 6)
        else:
            text(name, 90, y + 8, 7, "wide")
        size, room = SIZES[5]
        w = QFontMetricsF(kit.font("score", size, room)).horizontalAdvance(score)
        text(score, 80 + 193 - w / 2 - 31, y + 2, 5, "score")
        q.restore()
    q.fillPath(_shape(273, 0, 150, TALL, d["corner"], rt=not (d["top"] or d["whole"]), rb=True), box)
    text("13", 0, 5, 7, centre=296)
    text("SOG", 0, 31, 9, centre=296)
    text("19", 0, 50, 7, centre=296)
    text("2ND", 0, 10, 6, centre=371)
    text("6:12", 0, 41, 6, centre=371)
    _front(q, d, art, kit)
    q.end()
    return im
