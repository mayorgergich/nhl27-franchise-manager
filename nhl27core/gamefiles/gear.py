"""A skater's helmet and gloves as pictures whose colours can be changed: shapes and masks read from the player's copy of NHL 27.

The game colours gear with masks (lua/components/player_helmet.lua, player_glove.lua): the red, green and blue of a mask say how much a
pixel takes of three of the piece's colours, they are added up, and what no mask takes shows the piece's own picture. A helmet has one mask (shell,
trim, the maker's logo), a glove four. `layers` looks at a piece from one side once and keeps, for every pixel, the share of each colour,
the details and the light; the app then only mixes (app.gearview). Nothing here writes to the game.

A shape is a resource with up to six steps of detail; its points lie in a part of their own, first all positions of a section, then
all of its next property, and so on."""
from __future__ import annotations

import math
import re
import struct

from . import pictures
from .archive import GameFilesError, decompress, zstd

ROOT = "content/character/skater/player/"
# piece: (shape, details, masks, colours, turned left / tilted down in degrees)
PIECES = {"helmet": ("helmet/ccm/tacks/components/player_helmet_ccm_tacks_910_player_helmet_brt", "helmet/ccm/tacks/textures/player_helmet_ccm_tacks_910_color_player_helmet_brt",
                     ("helmet/ccm/tacks/textures/player_helmet_ccm_tacks_910_recolor1_player_helmet_brt",), 3, (35, 15)),
          "gloves": ("glove/ccm/tacks/xf/components/player_glove_ccm_tacks_xf_right_player_glove_brt", "glove/ccm/tacks/xf/textures/player_glove_ccm_tacks_xf_right_base_color_player_glove_brt",
                     tuple(f"glove/ccm/tacks/xf/textures/player_glove_ccm_tacks_xf_right_recolor{i}_player_glove_brt" for i in (1, 2, 3, 4)), 12, (50, 12))}
BASE, SECTION = 16, 0x170                                   # offsets of a shape count from byte 16; the size of a section's entry
FLOATS = {2: ("f", 4), 3: ("f", 4), 4: ("f", 4), 6: ("e", 2), 8: ("e", 2)}        # kinds of numbers: whole and half floats


def _bundle(files, name):
    found = [locs for n, locs in files.bundles("contentsb", ROOT + name) if n == ROOT + name]
    if not found:
        raise GameFilesError("the helmet and gloves were not found in this game folder")
    return found[-1]                                        # the updated game's


def _picture(files, name):
    locs, z = _bundle(files, name), zstd()
    info, data = (decompress(files._range(x), z) for x in locs[-2:])
    w, h = pictures.size(info)
    full = -(-w // (128 if info[0x0C] == pictures.BC1 else 64)) * -(-h // 64) * 4096
    got = pictures.image(info, data[-full:])                 # smaller copies of it may come first
    if got is None:
        raise GameFilesError("a picture of the equipment has an unknown layout")
    return got


def sections(res: bytes, parts: list[bytes], detail=0) -> list[tuple]:
    """[(points [(x, y, z)], places in the picture [(u, v)], corners of the triangles [number])] of a shape in the given detail. parts: the
    big parts stored with it; the one with its points is known by its size."""
    at = BASE + struct.unpack_from("<Q", res, BASE + 0x20 + 8 * detail)[0]
    count, table = struct.unpack_from("<IQ", res, at + 8)
    kind, size_index, size_points = struct.unpack_from("<III", res, at + 0x54)
    data = next((p for p in parts if 0 <= len(p) - size_index - size_points < 16), None)
    if data is None or count > 64:
        raise GameFilesError("a shape of the equipment has an unknown layout")
    out = []
    for s in range(count):
        here = BASE + table + SECTION * s
        triangles, first, start, n = struct.unpack_from("<4I", res, here + 0x20)
        p, spots = start, {}
        for e in range(16):
            use, number = res[here + 0x70 + 4 * e], res[here + 0x71 + 4 * e]
            size = struct.unpack_from("<H", res, here + 0xB0 + 2 * e)[0]
            if not use and not size:
                break
            spots.setdefault(use, (p, number, size))
            p += size * n
        if not n or not triangles or not {1, 0x21} <= set(spots) or any(spots[u][1] not in FLOATS for u in (1, 0x21)):
            continue
        rows = []
        for use, many in ((1, 3), (0x21, 2)):
            p, number, size = spots[use]
            letter, width = FLOATS[number]
            rows.append(list(struct.iter_unpack(f"<{many}{letter}{size - many * width}x", data[p:p + size * n])))
        letter, width = ("H", 2) if kind == 33 else ("I", 4)
        corners = struct.unpack_from(f"<{3 * triangles}{letter}", data, size_points + first * width)
        out.append((*rows, corners))
    return out


def shape(files, piece, detail=0) -> list[tuple]:
    locs, z = _bundle(files, PIECES[piece][0]), zstd()
    parts = [decompress(files._range(x), z) for x in locs[1:]]
    word = re.compile(rb"\0mat_(helmet|glove)\0")
    res = next((p for p in parts if word.search(p) and p[:4] != b"RIFF"), None)
    if res is None:
        raise GameFilesError("a shape of the equipment has an unknown layout")
    return sections(res, parts, detail)


def _turned(points, left, down):
    a, b = math.radians(left), math.radians(down)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    for x, y, z in points:
        x, z = x * ca + z * sa, z * ca - x * sa
        yield x, y * cb - z * sb, y * sb + z * cb


def seen(shapes, view, w, h) -> tuple[list, bytes]:
    """(the place in the picture (u, v) each pixel shows or None, the light on it) of `sections` turned left and tilted down by `view` degrees."""
    meshes = [([*_turned(p, *view)], uv, ix) for p, uv, ix in shapes]
    every = [p for points, _, ix in meshes for p in (points[i] for i in set(ix))]
    lo, hi = [min(p[i] for p in every) for i in (0, 1)], [max(p[i] for p in every) for i in (0, 1)]
    k = min((w - 8) / (hi[0] - lo[0]), (h - 8) / (hi[1] - lo[1]))
    ox, oy = w / 2 - k * (lo[0] + hi[0]) / 2, h / 2 + k * (lo[1] + hi[1]) / 2
    deep, light, where = [-1e9] * (w * h), bytearray(w * h), [None] * (w * h)
    for points, uv, ix in meshes:
        soft = {}                                            # the directions of a point's triangles, added up: points at a seam count as one
        faces = []
        for i in range(0, len(ix) - 2, 3):
            a, b, c = ix[i:i + 3]
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = points[a], points[b], points[c]
            ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
            n = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            faces.append((a, b, c, n[2]))
            for q in {points[a], points[b], points[c]}:
                s = soft.setdefault(q, [0.0, 0.0, 0.0])
                s[0] += n[0]
                s[1] += n[1]
                s[2] += n[2]
        lit = {}
        for q, (x, y, z) in soft.items():
            m = math.sqrt(x * x + y * y + z * z) or 1.0
            x, y, z = x / m, y / m, z / m
            lit[q] = 0.42 + 0.58 * max(0.0, -0.35 * x + 0.55 * y + 0.76 * z)
        for a, b, c, front in faces:
            if front <= 0:
                continue
            A, B, C = points[a], points[b], points[c]
            x0, y0, x1, y1, x2, y2 = ox + k * A[0], oy - k * A[1], ox + k * B[0], oy - k * B[1], ox + k * C[0], oy - k * C[1]
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if not area:
                continue
            la, lb, lc, (ua, va), (ub, vb), (uc, vc) = lit[A], lit[B], lit[C], uv[a], uv[b], uv[c]
            for y in range(max(0, math.ceil(min(y0, y1, y2) - 0.5)), min(h, math.floor(max(y0, y1, y2) + 0.5) + 1)):
                py = y + 0.5
                for x in range(max(0, math.ceil(min(x0, x1, x2) - 0.5)), min(w, math.floor(max(x0, x1, x2) + 0.5) + 1)):
                    px = x + 0.5
                    fb = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / area
                    fc = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / area
                    fa = 1 - fb - fc
                    if fa < -1e-6 or fb < -1e-6 or fc < -1e-6:
                        continue
                    z, at = fa * A[2] + fb * B[2] + fc * C[2], y * w + x
                    if z > deep[at]:
                        deep[at] = z
                        light[at] = min(255, int(255 * (fa * la + fb * lb + fc * lc)))
                        where[at] = fa * ua + fb * ub + fc * uc, fa * va + fb * vb + fc * vc
    return where, bytes(light)


def layers(files, piece, w=420, h=340, view=None, detail=0) -> dict:
    """{"size": (w, h), "shares": [one byte a pixel for each colour], "details": RGBA, "light": one byte a pixel, "cover": one byte a pixel}"""
    _, details, masks, colours, usual = PIECES[piece]
    where, light = seen(shape(files, piece, detail), view or usual, w, h)

    def looked_up(name):
        """RGBA of every pixel."""
        tw, th, data = _picture(files, name)
        line, out = (tw + 3) // 4 * 16, bytearray(4 * w * h)
        for i, t in enumerate(where):
            if t:
                p = int(t[1] % 1 * th) * line + 4 * int(t[0] % 1 * tw)
                out[4 * i:4 * i + 4] = data[p:p + 4]
        return bytes(out)
    shares = []
    for name in masks:
        got = looked_up(name)
        shares += [got[c::4] for c in range(3)]
    return {"size": (w, h), "shares": shares[:colours], "details": looked_up(details), "light": light, "cover": bytes(255 if t else 0 for t in where)}
