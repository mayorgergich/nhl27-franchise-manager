"""Arena backdrop per team: a dark arena, a spotlight haze from the top left in the team's primary colour, a faint floor glow
in the secondary colour, dust and grain. Cached in the app's cache folder as arena<version>-<primary>-<secondary>-<w>x<h>.png.

The light is smooth, so it is computed on a small grid with 16 bits per colour and scaled up; dust and grain are drawn at
full size."""
from __future__ import annotations

import os
import random
from array import array
from math import exp, hypot, sin
from pathlib import Path
from statistics import NormalDist

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRadialGradient

from nhl27core.gamedata import user_dir

CACHE = user_dir("cache")
VERSION = 2
STEP = 4                                            # one grid point per 4 x 4 pixels


def _rgb(h: str):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _cone(ox, oy, dx, dy, spread, length, aspect):
    n = hypot(dx, dy)
    dx, dy = dx / n, dy / n

    def light(u, v):
        px, py = u - ox, (v - oy) * aspect
        along = px * dx + py * dy
        if along <= 0:
            return 0.0
        across = (py * dx - px * dy) / (spread * max(along, 1e-3))
        return min(1.0, exp(-across * across) * along * exp(-along / length))
    return light


def _vignette(u, v):
    return 1 - 0.55 * min(1.0, hypot((u - 0.5) * 1.2, (v - 0.45) * 1.4)) ** 2


def render(primary: str, secondary: str, out: Path, W: int = 1920, H: int = 1080) -> Path:
    P, S = _rgb(primary), _rgb(secondary)
    key, fill = _cone(0.16, -0.12, 0.55, 1.0, 0.42, 1.1, H / W), _cone(0.86, -0.15, -0.35, 1.0, 0.30, 0.8, H / W)
    base = (0.045, 0.04, 0.05)
    k1 = [(0.55 * p + 0.45 * t) * 1.15 for p, t in zip(P, (1, 0.9, 0.8))]
    k2 = [(0.6 * s + 0.4 * t) * 0.55 * 0.45 for s, t in zip(S, (0.8, 0.85, 1))]
    k3 = [(0.5 * p + 0.5 * s) * 0.6 for p, s in zip(P, S)]
    w, h = W // STEP, H // STEP
    us = [(x + 0.5) / w for x in range(w)]
    waves = [0.6 + 0.4 * sin(u * 9 + 1.3) ** 2 for u in us]
    grid = array("H")
    for y in range(h):
        v = (y + 0.5) / h
        glow = exp(-((v - 1.02) / 0.16) ** 2)
        for u, wave in zip(us, waves):
            a, b, c, d = key(u, v), fill(u, v), glow * wave, _vignette(u, v) * 65535
            for i in (0, 1, 2):
                grid.append(min(65535, int((base[i] + a * k1[i] + b * k2[i] + c * k3[i]) * d)))
            grid.append(65535)
    raw = grid.tobytes()
    img = QImage(raw, w, h, w * 8, QImage.Format.Format_RGBA64).scaled(
        W, H, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    img = img.convertToFormat(QImage.Format.Format_RGBA64_Premultiplied)

    rnd = random.Random(7)
    p = QPainter(img)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    p.setPen(Qt.PenStyle.NoPen)
    sigma = 1.6 * W / 1920
    for _ in range(int(1400 * W * H / (1920 * 1080))):
        x, y, bright = rnd.random(), rnd.random(), rnd.uniform(0.3, 1)
        a = key(x, y) * 0.9 * bright * _vignette(x, y)
        if a < 0.004:
            continue
        spot = QRadialGradient(QPointF(x * W, y * H), 3 * sigma)
        for r in (0, 0.2, 0.4, 0.6, 0.8, 1):
            g = a * (exp(-(3 * r) ** 2 / 2) if r < 1 else 0)
            spot.setColorAt(r, QColor.fromRgbF(min(1, g), min(1, g * 0.95), min(1, g * 0.9)))
        p.setBrush(spot)
        p.drawEllipse(QPointF(x * W, y * H), 3 * sigma, 3 * sigma)
    p.end()

    img = img.convertToFormat(QImage.Format.Format_RGB32)
    noise, levels = rnd.randbytes(W * H), [round(NormalDist(0, 0.012 * 255).inv_cdf((i + 0.5) / 256)) for i in range(256)]
    for sign in (1, -1):                            # lighter grain, then darker grain on the inverted picture
        if sign < 0:
            img.invertPixels()
        tile = noise.translate(bytes(max(0, sign * x) for x in levels))
        p = QPainter(img)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.drawImage(0, 0, QImage(tile, W, H, W, QImage.Format.Format_Grayscale8))
        p.end()
    img.invertPixels()

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp.png")
    if not img.save(str(tmp), "PNG"):
        raise OSError(f"could not write {tmp}")
    os.replace(tmp, out)
    return out


def backdrop(primary: str, secondary: str, W: int = 1920, H: int = 1080) -> Path:
    p = CACHE / f"arena{VERSION}-{primary.lstrip('#').upper()}-{secondary.lstrip('#').upper()}-{W}x{H}.png"
    if not p.exists():
        render(primary, secondary, p, W, H)
    return p
