"""Draws a score clock of the player's own: a logo, a strip with two texts, and colours -> the pictures for the game, and a preview.

A design is a plain dict (see NEW) and a picture file: the logo, or with `whole` a finished picture that takes the place of the logo's
box, the strip and the lines. `Kit` holds what is read once from the player's own game: its fonts and two
clubs' logos. Places and sizes are pixels of a 1920 x 1080 screen, from the clock's upper left corner."""
from __future__ import annotations

import re
import struct

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from nhl27core.gamefiles import clockskin as C, pictures as P
from nhl27core.gamefiles.archive import GameFiles, decompress, zstd

NEW = {"name": "MY SCOREBUG", "left": "STANLEY CUP PLAYOFFS", "right": "", "strip": "#28629E", "box": "#0E0F12", "top": True, "clubs": True, "cut": True, "whole": False, "corner": 5, "solid": 100, "team": "full", "layout": "rows", "score": "white", "frame": True}
CHOICES = {"corner": (0, 5, 14), "solid": (100, 85, 65), "team": ("full", "fade", "bar"), "layout": ("rows", "line"), "score": ("white", "gold")}
STRIPS = ("#28629E", "#14305C", "#C8102E", "#7A1C2B", "#E8590C", "#F2B705", "#1E7A46", "#0F7C86", "#5B2A86", "#3A3F4A", "#0E0F12", "#B9BEC6", "#E9EBEF")
BOXES = ("#0E0F12", "#1C1F26", "#2E323C", "#0E1E3C", "#123322", "#3A0F16", "#2A1440", "#3B2A12")
LOOK = 2                                                    # raise it when the same design is drawn differently: one in use can then be made again
AT = (-20, -34)                                             # where the picture in front of the clock begins
WIDE, TALL, STRIP = 423, 80, 31
LINE_AT = (-8, -40)                                         # the same, with everything on one line
BAR = (-8, -4, 600, 48)
HOLES = ((0, 0, 131, 40), (137, 0, 56, 40), (199, 0, 131, 40), (336, 0, 56, 40))       # the clubs' names and scores
PERIOD, CLOCK, END = (398, 0, 48, 40), (452, 0, 72, 40), (530, 0, 56, 40)               # the period, the time, the logo
BELOW = 48                                                  # what is as high as the whole clock hangs under the line
SILVER, GOLD = "#B9BEC6", 0xF6C324
ROW = {"teamAbbrProps": {"x": 54, "y": 4, "style": "FONT_HEADER_6"}, "bgHighlight": {"x": 8, "y": 1, "width": 38, "height": 38, "alpha": 1}}      # the tallest club logo fills 97 % of its picture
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


def at(d: dict) -> tuple[int, int]:
    """Where the picture in front of the clock begins."""
    return LINE_AT if d["layout"] == "line" else AT


def _seen(d: dict) -> QColor:
    c = QColor(dark(d["box"]))
    c.setAlpha(round(2.55 * d["solid"]))
    return c


def _put_logo(q: QPainter, art: QImage, x, y, wide, tall) -> None:
    """The player's logo around (x, y)."""
    if not art.isNull():
        k = min(wide / art.width(), tall / art.height())
        q.drawImage(QRectF(x - art.width() * k / 2, y - art.height() * k / 2, art.width() * k, art.height() * k), art)


def _back(q: QPainter, d: dict) -> None:
    """On one line: the boxes behind the period and the time; the clock's own one is hidden."""
    for box in (PERIOD, CLOCK):
        q.fillRect(QRectF(*box), _seen(d))


def _line(q: QPainter, d: dict, art: QImage) -> None:
    """On one line: a bar with a shine, open where the clock's parts show through."""
    r, bar = min(d["corner"], 5), QColor(colour(d["strip"], SILVER))
    wide = BAR[2] if not art.isNull() else CLOCK[0] + CLOCK[2] - 2 * BAR[0]       # no logo: the bar ends after the time
    way = _shape(*BAR[:2], wide, BAR[3], d["corner"], True, True, True, True)
    end = d["frame"] and not art.isNull()
    boxes = (*HOLES, PERIOD, CLOCK, *([END] if end else []))
    for box in boxes:
        way = way.subtracted(_shape(*box, r, True, True, True, True))
    fill = QLinearGradient(0, BAR[1], 0, BAR[1] + BAR[3])
    for to, c in ((0, bar.lighter(118)), (.12, bar.lighter(108)), (.5, bar.darker(112)), (1, bar.darker(175))):
        fill.setColorAt(to, c)
    q.fillPath(way, fill)
    q.setPen(QPen(bar.darker(190), 1))
    q.drawPath(_shape(BAR[0] + .5, BAR[1] + .5, wide - 1, BAR[3] - 1, d["corner"], True, True, True, True))
    q.setPen(Qt.PenStyle.NoPen)
    if end:
        q.fillPath(_shape(*END, r, True, True, True, True), _seen(d))
    for x, y, w, h in boxes:         # glass: a light upper half
        q.fillPath(_shape(x, y, w, h / 2, r, lt=True, rt=True), QColor(255, 255, 255, 26))
    _put_logo(q, art, 558, 20, *((52, 34) if d["frame"] else (64, 42)))


def _front(q: QPainter, d: dict, art: QImage, kit: Kit) -> None:
    """What lies in front of the clock: the logo's box, the strip and thin lines; the clock's own parts stay free."""
    if d.get("whole"):
        q.drawImage(QRectF(*at(d), *C.SIZE), art)
        return
    if d["layout"] == "line":
        _line(q, d, art)
        return
    box, strip, top = QColor(dark(d["box"])), QColor(colour(d["strip"], NEW["strip"])), bool(d["top"])
    r = d["corner"]
    left = AT[0] if not art.isNull() else 80 - r            # no logo: it begins at the clubs, with room for the corner only
    if left < 80:
        q.fillPath(_shape(left, 0, 80 - left, TALL, r, lt=not top, lb=True), _seen(d))
    lines = QColor(box).lighter(100)
    lines.setHsl(max(box.hslHue(), 0), box.hslSaturation() // 2, min(255, box.lightness() + 62))
    for line in (*([(79, 0, 1, 80)] if left == AT[0] else []), (273, 0, 1, 80), (323, 0, 1, 80), (274, 27, 49, 1), (274, 52, 49, 1)):
        q.fillRect(QRectF(*line), lines)
    q.fillRect(QRectF(80, 39.5, 193, 1), QColor(0, 0, 0, 110))                          # two clubs of the same colour stay apart
    if top:
        fill = QLinearGradient(0, -STRIP, 0, 0)
        fill.setColorAt(0, strip.lighter(108))
        fill.setColorAt(1, strip.darker(145))
        q.fillPath(_shape(left, -STRIP, WIDE - left, STRIP, r, lt=True, rt=True), fill)
        q.setPen(QColor("#14161B" if strip.lightness() > 165 else "white"))
        room, size = WIDE - left - 24 - (24 if d["left"] and d["right"] else 0), 21
        while size > 9 and sum(QFontMetricsF(kit.font("text", size)).horizontalAdvance(d[k]) for k in ("left", "right")) > room:
            size -= 1
        q.setFont(kit.font("text", size))
        m = QFontMetricsF(q.font())
        y = -STRIP / 2 + m.capHeight() / 2
        q.drawText(QPointF(left + 12, y), d["left"])
        q.drawText(QPointF(WIDE - 12 - m.horizontalAdvance(d["right"]), y), d["right"])
    _put_logo(q, art, 30, 40, 92, 70)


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


def _strength(d: dict, x: float) -> int:
    """How solid the club's colour is, `x` pixels into its row."""
    team, line = d["team"], d["layout"] == "line"
    if line and x >= 134:                                   # the score has a box of its own
        return 0
    if team == "bar":
        return 255 if x < 6 else 0
    if team == "fade":
        return round(255 - 225 * min(1, max(0, (x - 30) / (90 if line else 150))))
    return 255 if line or x < 122 else 150                          # darker under the score


def pictures(d: dict, art: QImage, kit: Kit) -> dict[str, bytes]:
    """{the game's picture: RGBA pixels}"""
    def layer(draw):
        im, q = _canvas(*C.SIZE, 4)
        q.translate(-at(d)[0], -at(d)[1])
        draw(q)
        q.end()
        im = im.scaled(*C.SIZE, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
        return bytes(im.constBits())
    out = {C.FRONT[0]: layer(lambda q: _front(q, d, art, kit)), C.HEX: _plain(16, 80, dark(d["box"]), round(2.55 * d["solid"])),
           C.GLOW: b"".join(bytes((255, 255, 255, _strength(d, x))) for x in range(196)) * 40, C.SHADE: bytes(4 * 4 * 40), C.LOGO: bytes(4 * 64 * 64)}
    if d["layout"] == "line":
        out[C.BACK[0]] = layer(lambda q: _back(q, d))
    return out


def template(d: dict, art: QImage, kit: Kit, scale=2) -> QImage:
    """The picture in front of the clock alone, twice as big: to go on with in another program, and to import again."""
    im, q = _canvas(*C.SIZE, scale)
    q.translate(-at(d)[0], -at(d)[1])
    _front(q, d, art, kit)
    q.end()
    return im


def _row(d: dict) -> dict:
    """A club's row with its logo."""
    logo, name = (14, 60) if d["layout"] == "line" else (11 if d["team"] == "bar" else 8, 54)
    return {"teamAbbrProps": {**ROW["teamAbbrProps"], "x": name}, "bgHighlight": {**ROW["bgHighlight"], "x": logo}}


def _inks(d: dict) -> dict:
    """The colours of a row's texts where the club's own could be dark on our dark boxes."""
    c, line = GOLD if d["score"] == "gold" else 0xFFFFFF, d["layout"] == "line"
    out = {"_teamScore": c} if line or d["team"] != "full" or c == GOLD else {}
    return {**out, "_teamAbbr": 0xFFFFFF} if d["team"] == "bar" else out


def clock(own: bytes, d: dict) -> bytes:
    """The game's own score clock `own`, arranged for the pictures. Its boxes lose their shine, and the last one gets the corners."""
    flat = {"bgGradientProps": {"alpha": 0}}
    team = {"Team": _row(d)} if d["clubs"] else {}
    if d["layout"] == "line":
        team = {"Team": {**team.get("Team", {}), "teamScoreProps": {"style": "FONT_HEADER_6", "y": 4}}}
        high = {"_mainShootoutMount": (0, BELOW), "_goalMount": (0, BELOW), "_mainPostGoalMount": (80, BELOW), "_logoMount": (0, BELOW)}
        return C.skin(own, front=True, back=True, at=LINE_AT, logos=bool(d["clubs"]), inks=_inks(d), boxed=False, score=(17, 13), apart=((PERIOD[2] // 2 - 2, 8), (CLOCK[0] - PERIOD[0] + CLOCK[2] // 2 - 2, 4)),      # a text begins 2 pixels inside its label
                     
                      styles={**team, "Time": {"periodLabelProps": {"style": "FONT_HEADER_7"}, "dividerProps": {"height": 0}}, "Logo": flat},
                      places={**high, "_awayTeamMount": (0, 0), "_homeTeamMount": (199, 0), "_timeMount": (PERIOD[0], 0), "_statsMount": (-3000, 0), "_gameStipulationMount": (PERIOD[0], 45)},
                      messages={"_awayMessageMount": (0, 46), "_homeMessageMount": (199, 46), "_commonMessageMount": (PERIOD[0], 45)})
    whole_side = d["whole"] or d["top"]                     # the strip lies on the upper right corner
    styles = {**team, "Time": {**TIME, **flat, "bgProps": {"+": {"rb": d["corner"], "rt": 0 if whole_side else d["corner"]}}}, "Stats": flat, "Logo": flat}
    return C.skin(own, front=True, at=AT, logos=bool(d["clubs"]), styles=styles, inks=_inks(d), boxed=bool(d["whole"]))


def preview(d: dict, art: QImage, kit: Kit, scale=1.0) -> QImage:
    """The whole clock as the game will draw it, on ice: 1222 x 312 pixels."""
    line = d["layout"] == "line"
    k = 1.97 if line else 2.6
    im, q = _canvas(1222 / k, 312 / k, k * scale)
    q.fillRect(QRectF(0, 0, 1222 / k, 312 / k), QColor("#D5D9DD"))
    q.translate(18 if line else 33.5, 59 if line else 35)
    box = _seen(d)

    def text(t, x, y, style, kind="text", centre=None, c="white"):
        size, room = SIZES[style]
        q.setFont(kit.font(kind, size, room))
        q.setPen(QColor(c))
        m = QFontMetricsF(q.font())
        x = centre - m.horizontalAdvance(t) / 2 if centre is not None else x
        q.drawText(QPointF(x + 2, y + 2 + size * kit.up[kind]), t)
    if line:
        _back(q, d)
    for (x0, y), (name, c, score, club) in zip(((0, 0), (199, 0)) if line else ((80, 0), (80, 40)), SAMPLE):
        q.save()
        q.setClipRect(QRectF(x0, y, 193, 40))
        q.fillRect(QRectF(x0, y, 193, 40), box)
        tint = QImage(bytes(b for x in range(193) for b in (*QColor(c).getRgb()[:3], _strength(d, x))), 193, 1, 4 * 193, QImage.Format.Format_RGBA8888)
        q.drawImage(QRectF(x0, y, 193, 40), tint)
        if d["clubs"] and club in kit.logos:
            b = _row(d)["bgHighlight"]
            q.drawImage(QRectF(x0 + b["x"], y + b["y"], b["width"], b["height"]), kit.logos[club])
        if d["clubs"]:
            text(name, x0 + _row(d)["teamAbbrProps"]["x"], y + 4, 6)
        else:
            text(name, x0 + 10, y + 8, 7, "wide")
        text(score, 0, y + (4 if line else 2), 6 if line else 5, "text" if line else "score", centre=x0 + (163 if line else 162), c=QColor(_inks(d).get("_teamScore", 0xFFFFFF)))
        q.restore()
    if line:
        text("2ND", 0, 8, 7, centre=PERIOD[0] + PERIOD[2] / 2 - 2)
        text("6:12", 0, 4, 6, centre=CLOCK[0] + CLOCK[2] / 2 - 2)
    else:
        q.fillPath(_shape(273, 0, 150, TALL, d["corner"], rt=not (d["top"] or d["whole"]), rb=True), box)
        text("13", 0, 5, 7, centre=296)
        text("SOG", 0, 31, 9, centre=296)
        text("19", 0, 50, 7, centre=296)
        text("2ND", 0, 10, 6, centre=371)
        text("6:12", 0, 41, 6, centre=371)
    _front(q, d, art, kit)
    q.end()
    return im
