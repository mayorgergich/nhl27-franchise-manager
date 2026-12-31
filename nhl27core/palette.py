"""Team palette for the Arena look: primary/secondary from the save's team table (sbGR), an accent colour lifted
until it reads on the dark panels (WCAG contrast >= 5:1, a margin over 4.5:1 because the panels are translucent), and a built-in fallback table (data/teams.json,
generated from the game's own team table) for when a save can't be read."""
from __future__ import annotations

import colorsys
import json
from pathlib import Path
from . import gamedata

PANEL = (0x14, 0x12, 0x16)          # panel colour #141216 (drawn at ~70 % over a near-black backdrop)
NEUTRAL = {"primary": "#3A3A42", "secondary": "#1A1A1E"}


def hex_to_rgb(h) -> tuple:
    if isinstance(h, int):
        return (h >> 16) & 255, (h >> 8) & 255, h & 255
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02X}" for c in rgb)


def luminance(rgb) -> float:
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def saturation(rgb) -> float:
    return colorsys.rgb_to_hls(*(c / 255 for c in rgb))[2]


def lift(rgb, target: float = 5.0, on=PANEL) -> tuple:
    """Raise HLS lightness (keeping hue, nudging saturation up) until the contrast against `on` >= target."""
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    s = max(s, 0.55) if s > 0.15 else s
    for _ in range(100):
        cur = tuple(c * 255 for c in colorsys.hls_to_rgb(h, l, s))
        if contrast(cur, on) >= target:
            return cur
        l = min(1.0, l + 0.01)
    return tuple(c * 255 for c in colorsys.hls_to_rgb(h, l, s))


def team_palette(primary, secondary) -> dict:
    """{'primary', 'secondary', 'accent', 'badge', 'badgeRing'} as #RRGGBB strings.
    The accent comes from the primary unless that is grey/black/white; then from the secondary."""
    p, s = hex_to_rgb(primary), hex_to_rgb(secondary)
    src = p
    if saturation(p) < 0.2 and saturation(s) >= 0.2:
        src = s
    accent = lift(src)
    # badge: the more colourful of the two as fill, the other as ring
    fill, ring = (p, s) if saturation(p) >= 0.2 or saturation(s) < 0.2 else (s, p)
    return {"primary": rgb_to_hex(p), "secondary": rgb_to_hex(s), "accent": rgb_to_hex(accent),
            "badge": rgb_to_hex(fill), "badgeRing": rgb_to_hex(ring),
            "accentContrast": round(contrast(accent, PANEL), 2)}


def fallback_teams() -> list[dict]:
    try:
        return gamedata.load("teams.json")
    except (OSError, ValueError):
        return []


def fallback_for(name: str) -> dict | None:
    return next((t for t in fallback_teams() if t["name"] == name), None)


def _under(rgb, target: float) -> tuple:
    """Lower HLS lightness until white text on it reaches the contrast target."""
    h, l, sat = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    cur = tuple(rgb)
    while contrast(cur, (255, 255, 255)) < target and l > 0.02:
        l -= 0.01
        cur = tuple(c * 255 for c in colorsys.hls_to_rgb(h, l, sat))
    return cur


def banner(primary, secondary) -> dict:
    """{'main', 'dark', 'side'} for a full-width team banner that carries white text: the club's strongest colour, a
    darker shade of it, and its second colour (a dark neutral when the two are too close to tell apart)."""
    p, s = hex_to_rgb(primary), hex_to_rgb(secondary)
    if (saturation(p) < 0.2 or luminance(p) > 0.75) and saturation(s) >= 0.2 and luminance(s) < 0.75:
        p, s = s, p
    main, side = _under(p, 5.0), _under(s, 6.5)
    if luminance(side) < 0.004:                               # a black second colour: keep an edge on the dark page
        side = (0x1C, 0x20, 0x29)
    if contrast(main, side) < 1.25 and sum(abs(a - b) for a, b in zip(main, side)) < 70:
        side = (0x1C, 0x20, 0x29)
    return {"main": rgb_to_hex(main), "dark": rgb_to_hex(tuple(c * 0.52 for c in main)), "side": rgb_to_hex(side)}


def _apart(a, b) -> int:
    return sum(abs(x - y) for x, y in zip(hex_to_rgb(a), hex_to_rgb(b)))


def versus(us: dict, them: dict) -> dict:
    """The opponent's banner colours next to ours: two clubs in the same colour (two reds) are told apart by the
    opponent's second colour."""
    if not us or not them or _apart(us["main"], them["main"]) >= 110 or _apart(us["main"], them["side"]) < 110:
        return them
    side = hex_to_rgb(them["side"])
    if max(side) < 90:                                        # a very dark second colour still has to show as a bar
        k = 90 / max(1, max(side))
        side = tuple(min(255, c * k) for c in side)
    return {"main": rgb_to_hex(side), "dark": rgb_to_hex(tuple(c * 0.52 for c in side)), "side": them["main"]}
