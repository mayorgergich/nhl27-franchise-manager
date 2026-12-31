"""Arena backdrop per team: dark arena, a spotlight haze from the top left tinted by the team's primary
colour, a faint secondary-colour floor glow and dust.
Cached in the app's cache folder as arena-<primary>-<secondary>-<w>x<h>.png."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from nhl27core.gamedata import user_dir

CACHE = user_dir("cache")
VERSION = 1


def _rgb(h: str):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def render(primary: str, secondary: str, out: Path, W: int = 1920, H: int = 1080) -> Path:
    P, S = _rgb(primary), _rgb(secondary)
    rng = np.random.default_rng(7)
    y, x = np.mgrid[0:H, 0:W].astype(float)
    u, v = x / W, y / H

    def cone(ox, oy, dx, dy, spread, length):
        px, py = u - ox, (v - oy) * H / W
        n = np.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        along = px * dx + py * dy
        across = np.abs(-px * dy + py * dx)
        width = spread * np.maximum(along, 1e-3)
        c = np.exp(-(across / width) ** 2) * np.clip(along, 0, None)
        return np.clip(c * np.exp(-along / length), 0, 1)

    def dust(n, size):
        a = np.zeros((H, W))
        xs, ys = rng.integers(0, W, n), rng.integers(0, H, n)
        a[ys, xs] = rng.uniform(0.3, 1, n)
        img = Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(size))
        d = np.asarray(img, float) / 255
        return d / max(d.max(), 1e-6)

    def vignette(strength):
        r = np.hypot((u - 0.5) * 1.2, (v - 0.45) * 1.4)
        return 1 - strength * np.clip(r, 0, 1) ** 2

    base = np.array([0.045, 0.04, 0.05])
    c1 = cone(0.16, -0.12, 0.55, 1.0, 0.42, 1.1)
    c2 = cone(0.86, -0.15, -0.35, 1.0, 0.30, 0.8) * 0.45
    floor = np.exp(-((v - 1.02) / 0.16) ** 2) * (0.6 + 0.4 * np.sin(u * 9 + 1.3) ** 2)
    haze = c1[..., None] * (0.55 * P + 0.45 * np.array([1, 0.9, 0.8])) * 1.15
    haze += c2[..., None] * (0.6 * S + 0.4 * np.array([0.8, 0.85, 1])) * 0.55
    haze += floor[..., None] * (0.5 * P + 0.5 * S) * 0.6
    haze += (dust(int(1400 * W * H / (1920 * 1080)), 1.6 * W / 1920) * c1 * 1.4)[..., None] * np.array([1, 0.95, 0.9])
    rgb = np.clip((base + haze) * vignette(0.55)[..., None], 0, 1)
    grain = rng.normal(0, 0.012, (H, W, 1))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp.png")
    Image.fromarray((np.clip(rgb + grain, 0, 1) * 255).astype(np.uint8)).save(tmp)
    os.replace(tmp, out)
    return out


def backdrop(primary: str, secondary: str, W: int = 1920, H: int = 1080) -> Path:
    p = CACHE / f"arena{VERSION}-{primary.lstrip('#').upper()}-{secondary.lstrip('#').upper()}-{W}x{H}.png"
    if not p.exists():
        render(primary, secondary, p, W, H)
    return p
