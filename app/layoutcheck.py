"""Layout check for the shot runner: walks the visible Qt Quick items of the window and reports
  - OUTSIDE: text (or a button, rating box, badge, drop-down) reaching past the edge of its card (the nearest Panel,
    or the stage). A card's own clipping doesn't hide this: cut-off text is a problem too.
  - UNDER: page text or a button reaching into another card.
  - OVERLAP: text drawn over other text or over a button / rating box / badge in the same card.

Text boxes are the glyph area (cap height to descent of each line), so lines that only touch through their line
spacing don't count. Text hidden by a clipping list or scroll area inside a card is cut to what is shown.
Modal layers (apply dialog, restore confirm, loading, toasts, drop-down lists) are checked on their own and never
counted as covering the page under them.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QRectF
from PySide6.QtGui import QFontMetricsF
from PySide6.QtQml import QQmlEngine, QQmlExpression

TOL = 1.5          # px on the stage
PANEL_TYPES = ("Panel_QMLTYPE", "Card_QMLTYPE")
BOX_TYPES = ("Chip_QMLTYPE", "TopBtn_QMLTYPE", "RatingBox_QMLTYPE", "Badge_QMLTYPE", "Drop_QMLTYPE")
OVERLAY_TYPES = ("ApplyDialog_QMLTYPE", "QQuickPopupItem", "QQuickOverlay")


def _cls(item) -> str:
    return item.metaObject().className()


def _is_text(item) -> bool:
    return item.inherits("QQuickText")


def _walk(item, clip, opacity, panel, overlay, out):
    if not item.isVisible():
        return
    op = opacity * item.opacity()
    if op < 0.05:
        return
    cls = _cls(item)
    is_panel = cls.startswith(PANEL_TYPES) or cls.startswith("QQuickPopupItem")
    if is_panel:
        panel = item
    if cls.startswith(OVERLAY_TYPES) or item.objectName() == "overlay":
        overlay = True
    out.append((item, cls, clip, panel, overlay))
    if item.clip() and not is_panel:            # a card's own edge is checked, not used to hide what it cuts
        scene = item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))
        clip = scene if clip is None else clip.intersected(scene)
        if clip.isEmpty():
            return
    for c in item.childItems():
        _walk(c, clip, op, panel, overlay, out)


def _align(item) -> int:
    """Horizontal alignment flags; PySide can't convert QQuickText's enum, QML can."""
    ctx = QQmlEngine.contextForObject(item)
    if ctx is None:
        return 1
    v = QQmlExpression(ctx, item, "horizontalAlignment").evaluate()
    if isinstance(v, tuple):
        v = v[0]
    try:
        return int(v)
    except (TypeError, ValueError):
        return 1


def _text_box(item) -> QRectF | None:
    text = item.property("text")
    if not text or not str(text).strip():
        return None
    cw, ch = item.property("contentWidth") or 0, item.property("contentHeight") or 0
    if cw <= 0 or ch <= 0:
        return None
    w = item.width()
    ha = _align(item)
    x = (w - cw) if ha & 2 else ((w - cw) / 2 if ha & 4 else 0)        # AlignRight 2, AlignHCenter 4
    fm = QFontMetricsF(item.property("font"))
    lines = max(1, int(item.property("lineCount") or 1))
    line_h = ch / lines
    base = item.property("baselineOffset") or fm.ascent()              # includes the vertical alignment
    top = base - fm.capHeight()
    bottom = base + (lines - 1) * line_h + fm.descent() * 0.6
    return item.mapRectToScene(QRectF(x, top, cw, max(1.0, bottom - top)))


def _label(item) -> str:
    t = item.property("text") if _is_text(item) else None
    if t is None:
        t = _cls(item).split("_QMLTYPE")[0]
        if t == "Chip":
            kids = [c for c in item.childItems() if _is_text(c)]
            t = "button " + (kids[0].property("text") if kids else "")
    t = " ".join(str(t).split())
    return t[:46] + ("…" if len(t) > 46 else "")


def _ancestor(a, b) -> bool:
    p = b.parentItem()
    while p is not None:
        if p is a:
            return True
        p = p.parentItem()
    return False


def check(win, stage_k: float, origin, stage_size=(1920, 1080)) -> list[str]:
    """Problems in stage units. stage_k/origin map window px back to the stage."""
    items = []
    _walk(win.contentItem(), None, 1.0, None, False, items)
    ox, oy = origin

    def st(r: QRectF) -> QRectF:
        return QRectF((r.x() - ox) / stage_k, (r.y() - oy) / stage_k, r.width() / stage_k, r.height() / stage_k)

    def rect_of(item) -> QRectF:
        return st(item.mapRectToScene(QRectF(0, 0, item.width(), item.height())))

    stage = QRectF(0, 0, *stage_size)
    texts, boxes, panels = [], [], []
    for item, cls, clip, panel, overlay in items:
        if cls.startswith(PANEL_TYPES) and not overlay:
            panels.append(item)
        if _is_text(item):
            r = _text_box(item)
        elif cls.startswith(BOX_TYPES):
            r = item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))
        else:
            continue
        if r is None:
            continue
        if clip is not None:
            r = r.intersected(clip)
            if r.isEmpty() or r.width() < 2 or r.height() < 2:
                continue
        (texts if _is_text(item) else boxes).append((item, st(r), panel, overlay))

    probs = []
    for item, r, panel, overlay in texts + boxes:
        area = rect_of(panel) if panel is not None else stage
        if (r.left() < area.left() - TOL or r.top() < area.top() - TOL or r.right() > area.right() + TOL
                or r.bottom() > area.bottom() + TOL):
            probs.append(f"OUTSIDE {'card' if panel is not None else 'window'}: '{_label(item)}' at "
                         f"{r.x():.0f},{r.y():.0f} {r.width():.0f}x{r.height():.0f} (card {area.x():.0f},"
                         f"{area.y():.0f} {area.width():.0f}x{area.height():.0f})")
        if overlay:
            continue
        for q in panels:
            if q is panel or _ancestor(item, q):
                continue
            ov = r.intersected(rect_of(q))
            if ov.width() > TOL and ov.height() > TOL:
                first = next((_label(t) for t, _, p, _ in texts if p is q), "?")
                probs.append(f"UNDER another card: '{_label(item)}' reaches into the card of '{first}' at "
                             f"{ov.x():.0f},{ov.y():.0f} {ov.width():.0f}x{ov.height():.0f}")
    for i, (a, ra, pa, oa) in enumerate(texts):
        for b, rb, pb, ob in texts[i + 1:] + boxes:
            if pa is not pb or oa != ob or _ancestor(b, a) or _ancestor(a, b):
                continue
            ov = ra.intersected(rb)
            if ov.width() > TOL and ov.height() > TOL:
                probs.append(f"OVERLAP: '{_label(a)}' and '{_label(b)}' at {ov.x():.0f},{ov.y():.0f} "
                             f"{ov.width():.0f}x{ov.height():.0f}")
    if os.environ.get("NHL27FM_LAYOUT_DEBUG"):
        probs.append(f"DEBUG texts={len(texts)} boxes={len(boxes)} panels={len(panels)}")
    probs += [f"PLACEHOLDER: '{_label(t)}'" for t, *_ in texts if "@loc:" in _label(t).lower()]
    return probs
