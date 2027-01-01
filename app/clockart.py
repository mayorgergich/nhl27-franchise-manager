"""Draws a score clock of the player's own: a logo, a strip with two texts, and colours -> the pictures for the game, and a preview.

A design is a plain dict (see NEW) and a picture file: the logo, or with `whole` a finished picture that takes the place of the logo's
box, the strip and the lines. `Kit` holds what is read once from the player's own game: its fonts and two
clubs' logos. Places and sizes are pixels of a 1920 x 1080 screen, from the clock's upper left corner."""
from __future__ import annotations

import re
import struct

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath, QPen

from nhl27core.gamefiles import clockskin as C, pictures as P
from nhl27core.gamefiles.archive import GameFiles, decompress, zstd

LATER = {"place": "top", "early": False, "shots": False, "joined": False, "light": False}        # came later: a design without them is drawn as before
NEW = {"name": "MY SCOREBUG", "left": "STANLEY CUP PLAYOFFS", "right": "", "strip": "#28629E", "box": "#0E0F12", "top": True, "clubs": True, "cut": True, "whole": False, "corner": 5, "solid": 100, "team": "full", "layout": "rows", "score": "white", "frame": True, **LATER}
CHOICES = {"corner": (0, 5, 14), "solid": (100, 85, 65), "team": ("full", "fade", "bar"), "layout": ("rows", "line"), "score": ("white", "gold"), "place": ("top", "bottom", "full")}
STRIPS = ("#28629E", "#14305C", "#C8102E", "#7A1C2B", "#E8590C", "#F2B705", "#1E7A46", "#0F7C86", "#5B2A86", "#3A3F4A", "#0E0F12", "#B9BEC6", "#E9EBEF")
BOXES = ("#0E0F12", "#1C1F26", "#2E323C", "#0E1E3C", "#123322", "#3A0F16", "#2A1440", "#3B2A12")
LOOK = 2                                                    # raise it when the same design is drawn differently: one in use can then be made again
AT = (-20, -34)                                             # where the picture in front of the clock begins
WIDE, TALL, STRIP = 423, 80, 31
LINE_AT = (-8, -40)                                         # the same, with everything on one line
BAR = (-8, -4, 600, 48)
LIGHT, INK = "#E9EBEF", 0x14161B                            # light boxes and what is written on them
FULL_AT, FULL_BAR = (0, -50), (0, -6, 1920, 52)             # a bar over the whole lower edge of the screen: always on one line
OFF = (2, 2, 0, 0)                                          # nowhere on the screen: a bar that long would fade all the time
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


def tidy(d: dict) -> dict:
    """A design from elsewhere with only what the page could have made; what is missing or odd is as in a new one."""
    out = dict(NEW)
    for k, old in NEW.items():
        v = d.get(k, old)
        if k in CHOICES:
            out[k] = next((x for x in CHOICES[k] if type(x) is type(v) and x == v), old)
        elif isinstance(old, bool):
            out[k] = v if isinstance(v, bool) else old
        elif k in ("strip", "box"):
            out[k] = dark(colour(v, old)) if k == "box" else colour(v, old)
        else:
            out[k] = words(v) if isinstance(v, str) else old
    out["name"] = out["name"].strip() or NEW["name"]
    if out["place"] == "full":
        out["layout"] = "line"
    if out["whole"]:
        out["shots"] = False
    return out


def words(text) -> str:
    """A name or a text as the page keeps it."""
    return re.sub(r"\s+", " ", "".join(c for c in str(text) if c.isprintable() or c.isspace()))[:60].upper()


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


def raw(path) -> QImage:
    """The player's logo as it is, at most 600 pixels wide and high. An empty image when it can't be read."""
    read = QImageReader(str(path))
    if bytes(read.format()) in (b"svg", b"svgz") and not read.size().isEmpty():        # drawn, not a picture: as large as it is of use
        read.setScaledSize(read.size().scaled(600, 600, Qt.AspectRatioMode.KeepAspectRatio))
    im = read.read()
    if im.isNull():
        return im
    if max(im.width(), im.height()) > 600:
        im = im.scaled(600, 600, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return im.convertToFormat(QImage.Format.Format_RGBA8888)


def logo(path, cut=True) -> QImage:
    """The same without empty edges; with `cut` a plain background around it goes too."""
    im = raw(path)
    if im.isNull():
        return im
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
    """A finished picture, as big as the layer or a whole number of times bigger; one for the long bar is WIDE."""
    im = QImage(str(path))
    return finished(im, im.width() * C.WIDE[1] == im.height() * C.WIDE[0])


def finished(im: QImage, long: bool) -> QImage:
    w, h = C.WIDE if long else C.SIZE
    if im.isNull():
        raise ValueError("this picture can't be read")
    if im.width() % w or im.height() % h or im.width() // w != im.height() // h:
        raise ValueError(f"a finished scorebug is {w} x {h} (or {2 * w} x {2 * h}), over the whole screen {C.WIDE[0]} x {C.WIDE[1]}, this picture is {im.width()} x {im.height()}")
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


def full(d: dict) -> bool:
    return d["place"] == "full"


def at(d: dict) -> tuple[int, int]:
    """Where the picture in front of the clock begins."""
    return FULL_AT if full(d) else LINE_AT if d["layout"] == "line" else AT


def wide(d: dict) -> bool:
    """Whether it needs the wide layers."""
    return full(d) or d["layout"] == "line" and d["shots"]


def size(d: dict) -> tuple[int, int]:
    return C.WIDE if wide(d) else C.SIZE


def spots(d: dict, logo=True) -> dict:
    """On one line: where everything is. {"clubs": (x, x), "holes": [boxes], "shots": box or None, "period", "time", "end": the logo's, "bar"}"""
    x = 650 if full(d) else 62 if d["early"] and logo else 0
    clubs = (x, x + 199)
    holes = [(a + b, 0, w, 40) for a in clubs for b, w in (((0, 193),) if d["joined"] else ((0, 131), (137, 56)))]
    shots = (x + 398, 0, 90, 40) if wide(d) else None
    p = x + (494 if shots else 398)
    period, time, end = (p, 0, 48, 40), (p + 54, 0, 72, 40), (p + 132, 0, 56, 40)
    stop = end[0] + end[2] + 6 if logo and not d["early"] else time[0] + time[2] + 8
    if full(d):
        end = (16, 0, 108, 40)
    elif d["early"]:
        end = (0, 0, 56, 40)
    return {"clubs": clubs, "holes": holes, "shots": shots, "period": period, "time": time, "end": end, "bar": FULL_BAR if full(d) else (BAR[0], BAR[1], stop - BAR[0], BAR[3])}


def _rows(d: dict) -> tuple[int, int, int]:
    """On two rows: where the clubs, the shots and the time begin."""
    return (180, 373, 80) if d["early"] else (80, 273, 323)


def place(d: dict) -> tuple | None:
    """Where on the screen the clock goes and where it fades (`scorebug.move`); None: where the game has it. Everything that hangs
    below the clock, the faceoff's panel above all, must still be on the screen. At the bottom it stands right of the panel with the
    players of the line, which the game shows in the corner (to x 249, y 810 to 993)."""
    if full(d):
        return (0, 1034), OFF
    if d["place"] == "bottom":
        return ((290, 900), (.1536, .8148, .3, .1)) if d["layout"] == "line" else ((290, 930), (.1536, .83, .3, .1))
    return None


def _seen(d: dict, light=False) -> QColor:
    c = QColor(LIGHT if light else dark(d["box"]))
    c.setAlpha(round(2.55 * d["solid"]))
    return c


def _put_logo(q: QPainter, art: QImage, x, y, wide, tall) -> None:
    """The player's logo around (x, y)."""
    if not art.isNull():
        k = min(wide / art.width(), tall / art.height())
        q.drawImage(QRectF(x - art.width() * k / 2, y - art.height() * k / 2, art.width() * k, art.height() * k), art)


def _back(q: QPainter, d: dict, logo=True) -> None:
    """On one line: the boxes behind the shots, the period and the time; the clock's own ones are hidden."""
    s = spots(d, logo)
    for box in (s["shots"], s["period"], s["time"]):
        if box:
            q.fillRect(QRectF(*box), _seen(d, d["light"]))


def _shine(bar: QColor, y, h) -> QLinearGradient:
    fill = QLinearGradient(0, y, 0, y + h)
    for to, c in ((0, bar.lighter(118)), (.12, bar.lighter(108)), (.5, bar.darker(112)), (1, bar.darker(175))):
        fill.setColorAt(to, c)
    return fill


def _long(q: QPainter, d: dict, art: QImage, kit: Kit) -> None:
    """Over the whole screen: the logo and a text on the left, the clock in the middle, a text on the right."""
    r, bar, (x, y, w, h) = min(d["corner"], 5), QColor(colour(d["strip"], SILVER)), FULL_BAR
    end = d["frame"] and not art.isNull()
    s = spots(d)
    boxes, logo = [*s["holes"], s["shots"], s["period"], s["time"]], s["end"]
    way = _shape(x, y, w, h, 0)
    for box in boxes:
        way = way.subtracted(_shape(*box, r, True, True, True, True))
    q.fillPath(way, _shine(bar, y, h))
    q.fillRect(QRectF(x, y, w, 1), bar.darker(190))
    if end:
        q.fillPath(_shape(*logo, r, True, True, True, True), _seen(d, d["light"]))
        boxes.append(logo)
    for a, b, wide, tall in boxes:
        q.fillPath(_shape(a, b, wide, tall / 2, r, lt=True, rt=True), QColor(255, 255, 255, 26))
    _put_logo(q, art, logo[0] + logo[2] / 2, 20, *((96, 34) if d["frame"] else (108, 44)))
    first = 28 if art.isNull() else logo[0] + logo[2] + 20
    q.setPen(QColor("#14161B" if bar.lightness() > 130 else "white"))
    for text, a, z, right in ((d["left"], first, s["clubs"][0] - 30, False), (d["right"], s["time"][0] + s["time"][2] + 30, 1892, True)):
        px = 27
        while px > 12 and QFontMetricsF(kit.font("text", px, .7)).horizontalAdvance(text) > z - a:
            px -= 1
        q.setFont(kit.font("text", px, .7))
        m = QFontMetricsF(q.font())
        q.drawText(QPointF(z - m.horizontalAdvance(text) if right else a, 20 + m.capHeight() / 2), text)


def _line(q: QPainter, d: dict, art: QImage) -> None:
    """On one line: a bar with a shine, open where the clock's parts show through."""
    r, bar = min(d["corner"], 5), QColor(colour(d["strip"], SILVER))
    s = spots(d, not art.isNull())                          # no logo: the bar ends after the time
    long, last = s["bar"][2], s["end"]
    way = _shape(*s["bar"], d["corner"], True, True, True, True)
    end = d["frame"] and not art.isNull()
    boxes = (*s["holes"], *([s["shots"]] if s["shots"] else []), s["period"], s["time"], *([last] if end else []))
    for box in boxes:
        way = way.subtracted(_shape(*box, r, True, True, True, True))
    q.fillPath(way, _shine(bar, BAR[1], BAR[3]))
    q.setPen(QPen(bar.darker(190), 1))
    q.drawPath(_shape(BAR[0] + .5, BAR[1] + .5, long - 1, BAR[3] - 1, d["corner"], True, True, True, True))
    q.setPen(Qt.PenStyle.NoPen)
    if end:
        q.fillPath(_shape(*last, r, True, True, True, True), _seen(d, d["light"]))
    for x, y, w, h in boxes:         # glass: a light upper half
        q.fillPath(_shape(x, y, w, h / 2, r, lt=True, rt=True), QColor(255, 255, 255, 26))
    out = 0 if d["frame"] else -2 if d["early"] else 1       # without a box it is wider, but only away from the clubs or the time
    _put_logo(q, art, last[0] + last[2] / 2 + out, 20, *((52, 34) if d["frame"] else (60, 42)))


def _front(q: QPainter, d: dict, art: QImage, kit: Kit) -> None:
    """What lies in front of the clock: the logo's box, the strip and thin lines; the clock's own parts stay free."""
    if d.get("whole"):
        q.drawImage(QRectF(*at(d), *size(d)), art)
        return
    if full(d):
        _long(q, d, art, kit)
        return
    if d["layout"] == "line":
        _line(q, d, art)
        return
    box, strip, top = QColor(dark(d["box"])), QColor(colour(d["strip"], NEW["strip"])), bool(d["top"])
    r = d["corner"]
    left = AT[0] if not art.isNull() else 80 - r            # no logo: it begins at the clubs, with room for the corner only
    if left < 80:
        q.fillPath(_shape(left, 0, 80 - left, TALL, r, lt=not top, lb=True), _seen(d, d["light"] and left == AT[0]))
    lines = QColor(box).lighter(100)
    lines.setHsl(max(box.hslHue(), 0), box.hslSaturation() // 2, min(255, box.lightness() + 62))
    club, shots, time = _rows(d)
    for line in (*([(79, 0, 1, 80)] if left == AT[0] else []), (club - 1 if d["early"] else time, 0, 1, 80), (shots, 0, 1, 80), (shots + 1, 27, 49, 1), (shots + 1, 52, 49, 1)):
        q.fillRect(QRectF(*line), lines)
    q.fillRect(QRectF(club, 39.5, 193, 1), QColor(0, 0, 0, 110))                          # two clubs of the same colour stay apart
    if top:
        fill = QLinearGradient(0, -STRIP, 0, 0)
        fill.setColorAt(0, strip.lighter(108))
        fill.setColorAt(1, strip.darker(145))
        q.fillPath(_shape(left, -STRIP, WIDE - left, STRIP, r, lt=True, rt=True), fill)
        q.setPen(QColor("#14161B" if strip.lightness() > 165 else "white"))
        room, px = WIDE - left - 24 - (24 if d["left"] and d["right"] else 0), 21
        while px > 9 and sum(QFontMetricsF(kit.font("text", px)).horizontalAdvance(d[k]) for k in ("left", "right")) > room:
            px -= 1
        q.setFont(kit.font("text", px))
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
    if line and x >= 134 and not d["joined"]:                                   # the score has a box of its own
        return 0
    if team == "bar":
        return 255 if x < 6 else 0
    if team == "fade":
        return round(255 - 225 * min(1, max(0, (x - 30) / (90 if line else 150))))
    return 255 if line or x < 122 else 150                          # darker under the score


def pictures(d: dict, art: QImage, kit: Kit) -> dict[str, bytes]:
    """{the game's picture: RGBA pixels}"""
    def layer(draw):
        im, q = _canvas(*size(d), 2 if wide(d) else 4)
        q.translate(-at(d)[0], -at(d)[1])
        draw(q)
        q.end()
        im = im.scaled(*size(d), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
        return bytes(im.constBits())
    one, two = (C.WIDE_FRONT, C.WIDE_BACK) if wide(d) else (C.FRONT, C.BACK)
    out = {one[0]: layer(lambda q: _front(q, d, art, kit)), C.HEX: _plain(16, 80, dark(d["box"]), round(2.55 * d["solid"])),
           C.GLOW: b"".join(bytes((255, 255, 255, _strength(d, x))) for x in range(196)) * 40, C.SHADE: bytes(4 * 4 * 40), C.LOGO: bytes(4 * 64 * 64)}
    if d["layout"] == "line":
        out[two[0]] = layer(lambda q: _back(q, d, not art.isNull()))
    return out


def template(d: dict, art: QImage, kit: Kit, scale=2) -> QImage:
    """The picture in front of the clock alone, twice as big: to go on with in another program, and to import again."""
    im, q = _canvas(*size(d), scale)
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
    own = d["joined"] and d["team"] == "full" and c != GOLD          # on the club's colour: the game's own choice
    out = {"_teamScore": c} if line and not own or d["team"] != "full" or c == GOLD else {}
    return {**out, "_teamAbbr": 0xFFFFFF} if d["team"] == "bar" else out


def clock(own: bytes, d: dict, logo=True) -> bytes:
    """The game's own score clock `own`, arranged for the pictures; logo: whether there is one. Its boxes lose their shine, and the last one gets the corners."""
    flat = {"bgGradientProps": {"alpha": 0}}
    team = {"Team": _row(d)} if d["clubs"] else {}
    if d["layout"] == "line":
        team = {"Team": {**team.get("Team", {}), "teamScoreProps": {"style": "FONT_HEADER_6", "y": 4}}}
        styles = {**team, "Time": {"periodLabelProps": {"style": "FONT_HEADER_7"}, "dividerProps": {"height": 0}}, "Logo": flat}
        s, far = spots(d, logo), full(d)
        (away, home), period, time = s["clubs"], s["period"], s["time"]
        x, y, high = (748, -40, -92) if far else (0, 45, BELOW)        # what hangs below the clock comes above the bar over the whole screen
        if s["shots"]:
            styles["Stats"] = {"statNameProps": {"y": 11}, "awayStatProps": {"y": 8}, "homeStatProps": {"y": 8}}
        return C.skin(own, front=True, back=True, at=at(d), logos=bool(d["clubs"]), inks=_inks(d), boxed=False, score=(17, 13), styles=styles, wide=wide(d), aside=not far,
                      apart=((period[2] // 2 - 2, 8), (time[0] - period[0] + time[2] // 2 - 2, 4)),                       # a text begins 2 pixels inside its label
                      beside=(-9, 20, 49) if s["shots"] else None, dark=INK if d["light"] else None,
                      places={"_mainShootoutMount": (x, -130 if far else BELOW), "_goalMount": (x, high), "_mainPostGoalMount": (x + 80, high), "_logoMount": (x, high), **({"_faceoffMount": (604, -142)} if far else {}),
                              "_awayTeamMount": (away, 0), "_homeTeamMount": (home, 0), "_timeMount": (period[0], 0), "_statsMount": (s["shots"][0] if s["shots"] else -3000, 0), "_gameStipulationMount": (period[0], y)},
                      messages={"_awayMessageMount": (away, -48 if far else 46), "_homeMessageMount": (home, -48 if far else 46), "_commonMessageMount": (period[0], y)})
    whole_side = d["whole"] or d["top"]                     # the strip lies on the upper right corner
    end = {"bgProps": {"+": {"rb": d["corner"], "rt": 0 if whole_side else d["corner"]}}}                         # the last box has the corners
    early, (club, shots, time) = d["early"], _rows(d)
    styles = {**team, "Time": {**TIME, **flat, **({} if early else end)}, "Stats": {**flat, **(end if early else {})}, "Logo": flat}
    places = {"_awayTeamMount": (club, 0), "_homeTeamMount": (club, 40), "_statsMount": (shots, 0), "_timeMount": (time, 0)} if early else None
    return C.skin(own, front=True, at=AT, logos=bool(d["clubs"]), styles=styles, inks=_inks(d), boxed=bool(d["whole"]), places=places)


def _look(q: QPainter, d: dict, art: QImage, kit: Kit) -> None:
    """The whole clock as the game will draw it."""
    line, box, logo, ink = d["layout"] == "line", _seen(d), not art.isNull(), QColor(INK) if d["light"] else "white"
    s, (club, shot, when) = spots(d, logo), _rows(d)
    clubs = [(x, 0) for x in s["clubs"]] if line else ((club, 0), (club, 40))

    def text(t, x, y, style, kind="text", centre=None, c="white"):
        px, room = SIZES[style]
        q.setFont(kit.font(kind, px, room))
        q.setPen(QColor(c))
        m = QFontMetricsF(q.font())
        x = centre - m.horizontalAdvance(t) / 2 if centre is not None else x
        q.drawText(QPointF(x + 2, y + 2 + px * kit.up[kind]), t)
    if line:
        _back(q, d, logo)
    for (x0, y), (name, c, score, club) in zip(clubs, SAMPLE):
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
        shots, period, time = s["shots"], s["period"], s["time"]
        if shots:
            for t, x, y, style in (("27", 14, 8, 7), ("SOG", 43, 11, 9), ("15", 72, 8, 7)):
                text(t, 0, y, style, centre=shots[0] + x, c=ink)
        text("2ND", 0, 8, 7, centre=period[0] + period[2] / 2 - 2, c=ink)
        text("6:12", 0, 4, 6, centre=time[0] + time[2] / 2 - 2, c=ink)
    else:
        last = shot if d["early"] else min(shot, when)       # from there to the end is one box
        if d["early"]:
            q.fillRect(QRectF(when, 0, 100, TALL), box)
        q.fillPath(_shape(last, 0, WIDE - last, TALL, d["corner"], rt=not (d["top"] or d["whole"]), rb=True), box)
        text("13", 0, 5, 7, centre=shot + 23)
        text("SOG", 0, 31, 9, centre=shot + 23)
        text("19", 0, 50, 7, centre=shot + 23)
        text("2ND", 0, 10, 6, centre=when + 48)
        text("6:12", 0, 41, 6, centre=when + 48)
    _front(q, d, art, kit)


def preview(d: dict, art: QImage, kit: Kit, scale=1.0) -> QImage:
    """The clock on ice: 1222 x 312 pixels. The long bar is there twice: as wide as the screen, and above that its middle."""
    wide, tall, line, ice = 1222, 312, d["layout"] == "line", QColor("#D5D9DD")
    im, q = _canvas(wide, tall, scale)
    q.fillRect(QRectF(0, 0, wide, tall), ice)
    if full(d):
        x, y, w, h = FULL_BAR
        bar, p = _canvas(w, h, 2)                           # first as it is, so that no edge lies between two pixels
        p.fillRect(QRectF(0, 0, w, h), ice)
        p.translate(-x, -y)
        _look(p, d, art, kit)
        p.end()
        low = h * wide / w
        q.drawImage(QRectF(0, tall - low, wide, low), bar.scaled(round(wide * scale), round(low * scale), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
        q.drawImage(QRectF(34, 90, 1154, h * 1154 / 644), bar, QRectF(2 * 638, 0, 2 * 644, 2 * h))
    else:
        k = min(1.97, 1186 / spots(d, not art.isNull())["bar"][2]) if line else 2.6
        q.scale(k, k)
        q.translate(18 if line else 33.5, 59 if line else 35)
        _look(q, d, art, kit)
    q.end()
    return im
