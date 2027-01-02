"""How the cloth of a jersey catches the light, for the pictures of the DESIGN page: the game's own folds, soft shadows, seams and weave,
and the jersey's shape seen from one side. The game keeps such reliefs as two numbers for each pixel: how far the surface leans to the
right and how far to the top of the picture, 128 = not at all."""
from __future__ import annotations

import math
import struct
from array import array

from . import jerseykit, pictures
from .archive import GameFilesError, decompress, zstd
from .gear import _turned

ROOT = "content/character/skater/player/jersey/"
FOLDS = {2: "common/textures/player_jersey_common_wrinkle_mid_normal", 1: "rbk/textures/common/player_jersey_rbk_common_wrinkle_mid"}
SHADOWS = {2: "adidas/textures/common/player_jersey_adidas_common_notuck_bentnormal", 1: "rbk/textures/common/player_jersey_rbk_common_notuck_bentnormal"}
RELIEF = 0x3F                                               # kind of picture: two blocks of 8 bytes for 4 x 4 pixels, one for each number
ROUGH, DARK = 1.3, 1.45                                     # how deep the folds and the shadows are
AMBIENT, KEY, FILL = 0.40, 0.86, 0.20


def _unit(x, y, z):
    m = math.sqrt(x * x + y * y + z * z)
    return x / m, y / m, z / m


SUN, SOFT, LEFT, RIGHT = _unit(-0.62, 0.55, 0.62), _unit(0.8, 0.15, 0.55), _unit(-0.9, 0.3, -0.1), _unit(0.9, 0.3, -0.1)
HALF = _unit(SUN[0], SUN[1], SUN[2] + 1)                    # where the sun is mirrored
_PICKS = [bytes(v >> s & 7 for s in (0, 3, 6, 9)) for v in range(4096)]


def relief(info: bytes, pixels: bytes) -> tuple[int, int, bytes, bytes]:
    """(width, height, leaning right, leaning up), one byte a pixel each."""
    w, h = pictures.size(info) if len(info) == 184 else (0, 0)
    if not w or info[0x0C] != RELIEF or w % 64 or h % 64 or len(pixels) < w * h:
        raise GameFilesError("a picture of the cloth has an unknown layout")
    words, picks, across, planes = struct.unpack(f"<{w * h // 8}Q", pixels[-w * h:]), _PICKS, w // 64, (bytearray(), bytearray())
    known, pad = {}, bytes(248)
    for y in range(h // 4):
        base = (y >> 4) * across * 256 + pictures._ROW[y & 15]
        places = [2 * (base + (x >> 4) * 256 + pictures._COL[x & 15]) for x in range(w // 4)]
        for second, out in enumerate(planes):
            row = []
            for p in places:
                v = words[p + second]
                two, bits = v & 0xFFFF, v >> 16
                pal = known.get(two)
                if pal is None:
                    pal = known[two] = bytes(pictures._alphas(two & 255, two >> 8)) + pad
                row.append((picks[bits & 4095] + picks[bits >> 12 & 4095] + picks[bits >> 24 & 4095] + picks[bits >> 36]).translate(pal))
            four = array("I", b"".join(row))                 # four pixels of a line each
            for n in range(4):
                out += four[n::4].tobytes()
    return w, h, bytes(planes[0]), bytes(planes[1])


def _read(files, superbundle, name) -> tuple[int, int, bytes, bytes]:
    found = [locs for n, locs in files.bundles(superbundle, name) if n == name]
    if not found:
        raise GameFilesError("the cloth of the jerseys was not found in this game folder")
    parts = [decompress(files._range(x), zstd()) for x in found[-1][1:]]
    info = next((p for p in parts if len(p) == 184 and p[0x0C] == RELIEF), b"")
    w, h = pictures.size(info) if info else (0, 0)
    pixels = next((p for p in parts if info and w * h <= len(p) < w * h * 1.5), b"")        # smaller copies may come first
    return relief(info, pixels)


def folds(files, cut):
    """The folds of a worn jersey, in the places of the jersey's picture."""
    return _read(files, "contentlaunchsb", f"{ROOT}{FOLDS[cut]}_player_jersey_brt")


def shadows(files, cut):
    """Where other parts of the jersey keep the light away, and from which side."""
    return _read(files, "contentlaunchsb", f"{ROOT}{SHADOWS[cut]}_player_jersey_brt")


def seams(files, cut, number):
    """Seams, stitches and weave of a design."""
    return _read(files, "contentsb", f"{jerseykit._folder('jersey', cut, number)}_player_team_brt")


# ---------------------------------------------------------------- seen from one side
def _spans(points, size_x, size_y):
    """The lines of a triangle: (y, first x, behind the last x)."""
    (ax, ay), (bx, by), (cx, cy) = sorted(points, key=lambda p: p[1])
    for y in range(max(0, math.ceil(ay - 0.5)), min(size_y, math.ceil(cy - 0.5))):
        py = y + 0.5
        x0 = ax + (cx - ax) * (py - ay) / (cy - ay)
        x1 = ax + (bx - ax) * (py - ay) / (by - ay) if py < by else bx + (cx - bx) * (py - by) / (cy - by) if cy > by else bx
        if x1 < x0:
            x0, x1 = x1, x0
        yield y, max(0, math.ceil(x0 - 0.501)), min(size_x, math.ceil(x1 - 0.499))


class View:
    """The jersey turned left by `turn` degrees and a little down, on a square of a given size."""

    def __init__(self, shapes, turn, tilt=4, rim=0.008):
        self.meshes = [([*_turned(p, turn, tilt)], uv, ix) for p, uv, ix in shapes]
        every = [p for points, _, ix in self.meshes for p in (points[i] for i in set(ix))]
        lo, hi = [min(p[i] for p in every) for i in (0, 1)], [max(p[i] for p in every) for i in (0, 1)]
        self.k = (1 - 2 * rim) / max(hi[0] - lo[0], hi[1] - lo[1])
        self.ox, self.oy = 0.5 - self.k * (lo[0] + hi[0]) / 2, 0.5 + self.k * (lo[1] + hi[1]) / 2

    def _triangles(self, size):
        k, ox, oy = self.k * size, self.ox * size, self.oy * size
        for n, (points, uv, ix) in enumerate(self.meshes):
            for i in range(0, len(ix) - 2, 3):
                a, b, c = ix[i:i + 3]
                A, B, C = points[a], points[b], points[c]
                P = [(ox + k * p[0], oy - k * p[1]) for p in (A, B, C)]
                (x0, y0), (x1, y1), (x2, y2) = P
                area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
                if area < 0:                                 # its front is towards us: y runs down here
                    yield n, (a, b, c), P, (A[2], B[2], C[2]), area

    def places(self, size, side) -> array:
        """For each pixel the number of the picture's pixel it shows (of side x side); side * side = nothing."""
        none = side * side
        deep, out = [-1e9] * (size * size), array("I", [none]) * (size * size)
        for n, (a, b, c), P, (za, zb, zc), area in self._triangles(size):
            (x0, y0), (x1, y1), (x2, y2) = P
            uv = self.meshes[n][1]
            (ua, va), (ub, vb), (uc, vc) = uv[a], uv[b], uv[c]
            # how the shares of the corners b and c change to the right
            bx, cx = (y2 - y0) / area, (y0 - y1) / area
            zx, ux, vx = bx * (zb - za) + cx * (zc - za), (bx * (ub - ua) + cx * (uc - ua)) * side, (bx * (vb - va) + cx * (vc - va)) * side
            for y, first, end in _spans(P, size, size):
                dx, dy = first + 0.5 - x0, y + 0.5 - y0
                fb, fc = (dx * (y2 - y0) - (x2 - x0) * dy) / area, ((x1 - x0) * dy - dx * (y1 - y0)) / area
                z = za + fb * (zb - za) + fc * (zc - za)
                u, v = (ua + fb * (ub - ua) + fc * (uc - ua)) * side, (va + fb * (vb - va) + fc * (vc - va)) * side
                for at in range(y * size + first, y * size + end):
                    if z > deep[at]:
                        deep[at] = z
                        out[at] = int(v) % side * side + int(u) % side
                    z += zx
                    u += ux
                    v += vx
        return out

    def _leans(self):
        """For each shape its points' directions: outwards, to the right and to the top of the picture."""
        out = []
        for points, uv, ix in self.meshes:
            up, right, top = {}, [[0.0, 0.0, 0.0] for _ in points], [[0.0, 0.0, 0.0] for _ in points]
            for i in range(0, len(ix) - 2, 3):
                a, b, c = ix[i:i + 3]
                A, B, C = points[a], points[b], points[c]
                p, q = [B[j] - A[j] for j in range(3)], [C[j] - A[j] for j in range(3)]
                n = p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]
                for corner in {A, B, C}:                     # points at a seam count as one
                    s = up.setdefault(corner, [0.0, 0.0, 0.0])
                    for j in range(3):
                        s[j] += n[j]
                u1, v1, u2, v2 = uv[b][0] - uv[a][0], uv[b][1] - uv[a][1], uv[c][0] - uv[a][0], uv[c][1] - uv[a][1]
                r = u1 * v2 - u2 * v1
                if abs(r) < 1e-12:
                    continue
                for corner in (a, b, c):
                    for j in range(3):
                        right[corner][j] += (p[j] * v2 - q[j] * v1) / r
                        top[corner][j] -= (q[j] * u1 - p[j] * u2) / r
            out.append(([up.get(p, (0, 0, 1)) for p in points], right, top))
        return [[[_unit(*v) if any(v) else (0.0, 0.0, 0.0) for v in row] for row in three] for three in out]

    def light(self, size, fold, shadow) -> tuple[bytearray, bytearray]:
        """(how much of its colour each pixel keeps, how much white shines on it), one byte a pixel; around the jersey it goes on a little.
        fold, shadow: of `folds` and `shadows`, both of any size."""
        fw, fh, fx, fy = fold
        sw, sh, sx, sy = shadow
        deep, keep, shine = [-1e9] * (size * size), bytearray(size * size), bytearray(size * size)
        leans, sqrt = self._leans(), math.sqrt
        (kx, ky, kz), (lx, ly, lz), (hx, hy, hz) = SUN, SOFT, HALF
        dark = [max(0.3, min(1.0, 1.05 - DARK * (i / 200) ** 1.3)) for i in range(400)]
        for n, (a, b, c), P, (za, zb, zc), area in self._triangles(size):
            (x0, y0), (x1, y1), (x2, y2) = P
            uv, (up, right, top) = self.meshes[n][1], leans[n]
            (ua, va), (ub, vb), (uc, vc), (na, nb, nc) = uv[a], uv[b], uv[c], (up[a], up[b], up[c])
            tx, ty, tz = _unit(*(right[a][j] + right[b][j] + right[c][j] + 1e-9 for j in range(3)))
            ox, oy, oz = _unit(*(top[a][j] + top[b][j] + top[c][j] + 1e-9 for j in range(3)))
            for y, first, end in _spans(P, size, size):
                for x in range(first, end):
                    dx, dy = x + 0.5 - x0, y + 0.5 - y0
                    fb, fc = (dx * (y2 - y0) - (x2 - x0) * dy) / area, ((x1 - x0) * dy - dx * (y1 - y0)) / area
                    fa, at = 1 - fb - fc, y * size + x
                    z = fa * za + fb * zb + fc * zc
                    if z <= deep[at]:
                        continue
                    deep[at] = z
                    u, v = (fa * ua + fb * ub + fc * uc) % 1, (fa * va + fb * vb + fc * vc) % 1
                    i, j = int(v * fh) * fw + int(u * fw), int(v * sh) * sw + int(u * sw)
                    r, t = (fx[i] - 127.5) * ROUGH / 127.5, (fy[i] - 127.5) * ROUGH / 127.5
                    p = fa * na[0] + fb * nb[0] + fc * nc[0] + r * tx + t * ox
                    q = fa * na[1] + fb * nb[1] + fc * nc[1] + r * ty + t * oy
                    s = fa * na[2] + fb * nb[2] + fc * nc[2] + r * tz + t * oz
                    m = sqrt(p * p + q * q + s * s) or 1.0
                    p, q, s = p / m, q / m, s / m
                    free = dark[int(sqrt((sx[j] - 127.5) ** 2 + (sy[j] - 127.5) ** 2) * 200 / 127.5)]
                    sun, soft = (p * kx + q * ky + s * kz + 0.15) / 1.15, (p * lx + q * ly + s * lz + 0.1) / 1.1
                    got = (AMBIENT * (0.75 + 0.25 * q) + (KEY * sun if sun > 0 else 0) + (FILL * soft if soft > 0 else 0)) * (0.35 + 0.65 * free)
                    edge = (1 - s) ** 3 if 0 < s < 1 else 0.0 if s >= 1 else 1.0
                    mirror = p * hx + q * hy + s * hz
                    white = (0.11 * mirror ** 10 if mirror > 0 else 0) + edge * (0.28 * max(0.0, p * RIGHT[0] + q * RIGHT[1] + s * RIGHT[2] + 0.35)
                                                                                 + 0.2 * max(0.0, p * LEFT[0] + q * LEFT[1] + s * LEFT[2] + 0.35))
                    keep[at] = min(255, int(255 * got))
                    shine[at] = min(255, int(255 * white * free))
        _wider(keep, deep, size)
        return keep, shine


def _wider(plane, deep, size, by=3) -> None:
    """The values at the jersey's edge also a few pixels outside it, so that its edge does not darken when the plane is made larger."""
    none = -1e9
    for step, lines in ((1, range(0, size * size, size)), (size, range(size))):
        for start in lines:
            cells = range(start, start + step * size, step)
            for way in (cells, cells[::-1]):
                left, value = 0, 0
                for at in way:
                    if deep[at] != none:
                        left, value = by, plane[at]
                    elif left:
                        left -= 1
                        if not plane[at]:
                            plane[at] = value
