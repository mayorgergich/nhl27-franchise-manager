"""A player's own photo as a portrait like the game's: 512 x 340, the head near the top, see-through around the player.

`read` opens any picture, `cut` takes a plain backdrop away (the player is not changed), `auto` finds the size and the place that fit the
game's portraits, `draw` makes the portrait. Everything works on QImages; no other library is needed."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter

SIZE = (512, 340)
TALL = 560                                    # a photo is worked on at this height
NEAR, FAR = 16.0, 44.0                        # colour distance to the backdrop: as good as it, surely not it
HEAD, CLOSE, TOP = 165, 192, 22               # the game's portraits: width of a head, of one whose photo ends at the shoulders, where it begins
BUST = 320                                    # the least a portrait shows of the photo's height, so that it reaches the lower edge
SOFT = 16                                     # a photo that ends at the shoulders fades out there


def read(path) -> QImage:
    """The photo, upright and no taller than needed; an empty image when it can't be read."""
    r = QImageReader(str(path))
    r.setAutoTransform(True)
    r.setDecideFormatFromContent(True)
    im = r.read()
    if im.isNull() or min(im.width(), im.height()) < 60:
        return QImage()
    if im.height() > TALL:
        im = im.scaledToHeight(TALL, Qt.TransformationMode.SmoothTransformation)
    if im.width() > 2 * TALL:
        im = im.scaledToWidth(2 * TALL, Qt.TransformationMode.SmoothTransformation)
    return im.convertToFormat(QImage.Format.Format_RGBA8888)


def clear(im: QImage) -> bool:
    """The photo is cut out already: a good part of it is see-through."""
    a = bytes(im.constBits())[3::4]
    return sum(v < 128 for v in a[::7]) > len(a) // 7 * 0.05


def _solve(m, v):
    """The linear equations m x = v (Gauss)."""
    n, a = len(v), [[*row, x] for row, x in zip(m, v)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(a[k][i]))
        if abs(a[p][i]) < 1e-9:
            return None
        a[i], a[p] = a[p], a[i]
        for k in range(n):
            if k != i and a[k][i]:
                q = a[k][i] / a[i][i]
                a[k] = [x - q * y for x, y in zip(a[k], a[i])]
    return [a[i][n] / a[i][i] for i in range(n)]


def _backdrop(px, w, h):
    """The backdrop as a smooth colour field [6 numbers for each colour], fitted to the top and the upper sides; None = not a plain one."""
    step, side = max(1, h // 120), max(3, w // 12)
    spots = [(x, y) for y in range(0, h // 2, step) for x in (*range(0, side, step), *range(w - side, w, step))] + [(x, y) for y in range(0, max(2, h // 60)) for x in range(0, w, step)]
    rows = []
    for x, y in spots:
        u, v, i = x / w - 0.5, y / h - 0.5, 4 * (y * w + x)
        rows.append(((1.0, u, v, u * u, v * v, u * v), (px[i], px[i + 1], px[i + 2])))
    use, field = rows, None
    for _ in range(5):
        m = [[sum(t[i] * t[k] for t, _ in use) for k in range(6)] for i in range(6)]
        for i in range(6):
            m[i][i] += 1e-6 * len(use)
        field = [_solve(m, [sum(t[i] * c[n] for t, c in use) for i in range(6)]) for n in range(3)]
        if None in field:
            return None
        far = [(sum((sum(a * b for a, b in zip(f, t)) - c[n]) ** 2 for n, f in enumerate(field)) ** 0.5, t, c) for t, c in rows]
        use = [(t, c) for d, t, c in far if d < NEAR]
        if len(use) < len(rows) * 0.55:                     # hair or a hat may reach the edge; a street does not fit a smooth field
            if _ == 4:
                return None
            far.sort(key=lambda z: z[0])
            use = [(t, c) for _d, t, c in far[:int(len(rows) * 0.6)]]
    return field


def cut(im: QImage) -> QImage:
    """The photo without its backdrop; an empty image when the backdrop is not plain."""
    w, h = im.width(), im.height()
    px = bytearray(im.constBits())
    field = _backdrop(px, w, h)
    if field is None:
        return QImage()
    alpha, colours = bytearray(w * h), []
    (r0, r1, r2, r3, r4, r5), (g0, g1, g2, g3, g4, g5), (b0, b1, b2, b3, b4, b5) = field
    near2, far2, span, i = NEAR * NEAR, FAR * FAR, 255 / (FAR - NEAR), 0
    for y in range(h):
        v = y / h - 0.5
        ra, ga, ba = r0 + r2 * v + r4 * v * v, g0 + g2 * v + g4 * v * v, b0 + b2 * v + b4 * v * v
        rb, gb, bb = r1 + r5 * v, g1 + g5 * v, b1 + b5 * v
        colours.append((ra, rb, ga, gb, ba, bb))
        for x in range(w):
            u = x / w - 0.5
            d = (px[4 * i] - ra - u * (rb + r3 * u)) ** 2 + (px[4 * i + 1] - ga - u * (gb + g3 * u)) ** 2 + (px[4 * i + 2] - ba - u * (bb + b3 * u)) ** 2
            alpha[i] = 0 if d <= near2 else 255 if d >= far2 else int((d ** 0.5 - NEAR) * span)
            i += 1
    out, todo = bytearray(w * h), deque()
    seeds = list(range(w))                                  # what hangs together with the upper edge is backdrop, and the sides down to the shoulders
    for x in (0, w - 1):
        solid = 0
        for y in range(h):
            solid = solid + 1 if alpha[y * w + x] >= 153 else 0
            if solid > 3:
                break
            seeds.append(y * w + x)
    for i in seeds:
        if alpha[i] < 153 and not out[i]:
            out[i] = 1
            todo.append(i)
    rim = []
    while todo:
        i = todo.popleft()
        x = i % w
        for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1), (i - w, i >= w), (i + w, i < w * (h - 1))):
            if ok and not out[j]:
                if alpha[j] < 153:
                    out[j] = 1
                    todo.append(j)
                else:
                    out[j] = 2                              # the edge of the player
                    rim.append(j)
    for i in rim:                                           # and one pixel further in
        x = i % w
        for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1), (i - w, i >= w), (i + w, i < w * (h - 1))):
            if ok and not out[j]:
                out[j] = 2
    for i in range(w * h):
        if not out[i]:
            continue
        a, k = alpha[i], 4 * i
        px[k + 3] = a
        if 0 < a < 255:                                     # the backdrop's share of the colour goes too
            y, x = divmod(i, w)
            ra, rb, ga, gb, ba, bb = colours[y]
            u, q = x / w - 0.5, max(a, 13) / 255
            for n, back in enumerate((ra + u * (rb + r3 * u), ga + u * (gb + g3 * u), ba + u * (bb + b3 * u))):
                px[k + n] = min(255, max(0, round((px[k + n] - (1 - q) * back) / q)))
    return QImage(bytes(px), w, h, 4 * w, QImage.Format.Format_RGBA8888).copy()


def soften(im: QImage) -> QImage:
    """The sides where the photo cuts the player off fade out."""
    w, h, px = im.width(), im.height(), bytearray(im.constBits())
    for y in range(h):
        for left in (True, False):
            edge = 4 * (y * w + (0 if left else w - 1)) + 3
            if px[edge] > 8:
                for n in range(min(SOFT, w)):
                    k = edge + (4 * n if left else -4 * n)
                    px[k] = px[k] * (n + 1) // (SOFT + 1)
    return QImage(bytes(px), w, h, 4 * w, QImage.Format.Format_RGBA8888).copy()


def auto(im: QImage) -> tuple[float, float, float]:
    """(size, x, y): how big the photo is drawn and where its top left corner goes, so that the head sits like in the game's portraits."""
    w, h = im.width(), im.height()
    a = bytes(im.constBits())[3::4]
    spans = []
    for y in range(h):
        row = a[y * w:(y + 1) * w]
        on = [x for x in range(0, w, 2) if row[x] > 128]
        spans.append((on[0], on[-1]) if len(on) > 4 else None)
    first = next((y for y, s in enumerate(spans) if s), None)
    if first is None or all(s and s[1] - s[0] > 0.95 * w for s in spans[first:first + h // 8]):           # a photo with its background
        size = SIZE[1] / h
        return size, (SIZE[0] - w * size) / 2, 0.0
    head, middle = 0, w / 2
    for s in spans[first:]:                                 # down to the neck
        if s is None:
            break
        wide = s[1] - s[0]
        if wide > head:
            head, middle = wide, (s[0] + s[1]) / 2
        elif wide < 0.8 * head and head > w * 0.1:
            break
    else:
        head = 0
    whole = BUST / (h - first)
    ends = sum(a[y * w] > 128 or a[y * w + w - 1] > 128 or a[y * w + SOFT] > 128 and a[y * w + w - 1 - SOFT] > 128 for y in range(h * 3 // 4, h)) > h // 10
    size = max((CLOSE if ends else HEAD) / head, whole) if head else whole
    return limits(im, size, SIZE[0] / 2 - middle * size, TOP - first * size)


def limits(im: QImage, size, x, y) -> tuple[float, float, float]:
    """The same, kept so that something of the photo stays in the picture and it reaches the lower edge where it can."""
    w, h = im.width(), im.height()
    size = min(max(size, 120 / h), 2400 / h)
    x = min(max(x, 60 - w * size), SIZE[0] - 60)
    y = min(max(y, SIZE[1] - h * size), SIZE[1] - 60) if h * size >= SIZE[1] else SIZE[1] - h * size
    return size, x, y


def draw(im: QImage, size, x, y, big=1) -> QImage:
    """The portrait, `big` times as large for the page."""
    out = QImage(SIZE[0] * big, SIZE[1] * big, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(0)
    w, h = max(1, round(im.width() * size * big)), max(1, round(im.height() * size * big))
    small = im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied).scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    q = QPainter(out)
    q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    q.drawImage(QRectF(x * big, y * big, w, h), small)
    q.end()
    return out


def pixels(portrait: QImage) -> bytes:
    """What the game gets: 512 x 340 RGBA."""
    im = portrait.convertToFormat(QImage.Format.Format_RGBA8888)
    return bytes(im.constBits())
