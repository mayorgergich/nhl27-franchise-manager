"""Several of the player's scorebugs for one game folder, each with the clubs it belongs to: the clock that switches, and its pictures."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from app import clockart as CA
from nhl27core.gamefiles import clockskin as C, clockswitch as W
from nhl27core.gamefiles.scorebug import ScorebugError

HERE = (40, 36)                                             # where the game has its clock


def _sized(rgba: bytes, w: int, h: int, to: tuple[int, int]) -> bytes:
    if (w, h) == to:
        return rgba
    im = QImage(rgba, w, h, 4 * w, QImage.Format.Format_RGBA8888).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    im = im.scaled(*to, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
    return bytes(im.constBits())


def build(own: bytes, bugs: list[tuple[dict, QImage] | bytes], clubs: dict[str, int], kit, shorts: dict[str, str] | None = None) -> tuple[bytes, dict[str, bytes], tuple | None]:
    """(the clock, its pictures, where it goes as `gamefolder.make` takes them). bugs: [(design, logo)], the first for every match without
    a club of `clubs` ({the club's short name in `CLUBS`: number in `bugs`}); the first may also be a finished clock, the game's own or an
    imported one. shorts: {such a short name: the one the player gave the club}."""
    base = bugs[0] if isinstance(bugs[0], bytes) else None
    kinds = W.LAYER, W.WIDE, W.BOX if base is None else W.BOX[1:], W.GLOW if base is None else W.GLOW[1:]       # a finished clock needs the game's
    free, used, names = {id(x): list(k) for x, k in zip((W.LAYER, W.WIDE, W.BOX, W.GLOW), kinds)}, {}, []
    # the game also hands its own logo over by name (seen in a match, 2027-01-01): our clocks do not listen, and the picture is emptied too
    pictures = {W.NOTHING[0]: bytes(4 * W.NOTHING[2] * W.NOTHING[3]), **({} if base else {C.LOGO: bytes(4 * 64 * 64)})}

    def take(kind, rgba, w, h):
        """The menus' name of a picture that shows this; the same picture serves every scorebug that needs it."""
        key = id(kind), rgba
        if key not in used:
            if not free[id(kind)]:
                raise ScorebugError("too many different scorebugs for one game folder")
            picture, name, *to = free[id(kind)].pop(0)
            pictures[picture], used[key] = _sized(rgba, w, h, tuple(to)), name
        return used[key]
    for bug in bugs:
        if bug is base:
            names.append({})
            continue
        d, art = bug
        its, size = CA.pictures(d, art, kit), C.WIDE if CA.wide(d) else C.SIZE
        mine = {"customLogo": "customLog0", "scoreclock_gradient": W.NOTHING[1], "scoreclock_nhl27_logo": W.NOTHING[1], W.BOX[0][1]: take(W.BOX, its[C.HEX], 16, 80), W.GLOW[0][1]: take(W.GLOW, its[C.GLOW], 196, 40)}
        for picture, name in (C.WIDE_FRONT, C.WIDE_BACK) if CA.wide(d) else (C.FRONT, C.BACK):
            if picture in its:
                mine[name] = take(W.WIDE if CA.wide(d) else W.LAYER, its[picture], *size)
        names.append(mine)
    places = [(HERE, None) if bug is base else CA.place(bug[0]) or (HERE, None) for bug in bugs]
    (x, y), fade = places[0]
    spots = [(a - x, b - y) for (a, b), _ in places]
    place = None if all(p == (HERE, None) for p in places) else ((x, y), fade if all(p == places[0] for p in places) else CA.OFF)
    every = {short: clubs[c[1]] for c in W.CLUBS if c[1] in clubs for short in (*c[1:], *([shorts[c[1]]] if c[1] in (shorts or {}) else []))}
    return W.join(base or own, [bug if bug is base else CA.clock(own, bug[0], not bug[1].isNull()) for bug in bugs], every, names, spots), pictures, place
