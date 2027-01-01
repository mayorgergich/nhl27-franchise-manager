"""The game's own club logos, player faces and jerseys, read from the player's copy of NHL 27 when a page needs one.

`catalog(files)` notes once where every picture is stored (pictures.json in the game data); `read(root, catalog, kind, id)`
returns one of them as RGBA pixels. A picture is a small texture description plus its pixels, stored as 4x4 blocks (BC3).
"""
from __future__ import annotations

import re
import struct
import zlib
from pathlib import Path

from . import packed
from .archive import GameFilesError, decompress, zstd

KINDS = {"logo": ("contentlaunchsb", "ui/textures/common/teamlogos/large/t"),          # 512 x 512
         "mark": ("contentlaunchsb", "ui/textures/common/teamlogos/small/t"),          # the same logos, 128 x 128
         "face": ("ui", "ui/textures/common/playerportraits/p"),
         "jersey": ("ui", "ui/textures/common/teamjerseys/jersey_"),                   # 320 x 380
         "jerseyxl": ("ui", "ui/textures/common/teamjerseysxl/jersey_")}               # 512 x 512, not every jersey has one
JERSEY = re.compile(r"(\d+)_(\d+)_0_(\d+)_ui_textures_common_brt$")                   # cut, club, 0, variant
PARTS = 6                                   # a picture's own bundle: list, three descriptions, the texture, its pixels
BC1, BC3 = 0x36, (0x3C, 0x3D)
CLEAR = bytes(16)


def _number(kind, rest) -> str:
    """What a picture is filed under: its number, or a jersey's address (cut_club_variant); "" = another kind of picture."""
    if kind.startswith("jersey"):
        m = JERSEY.match(rest)
        return "_".join(m.groups()) if m else ""
    number = rest.split("_", 1)[0]
    return number if number.isdigit() else ""


def catalog(files) -> dict:
    """{"archives": [...], "logo": {id: [archive, offset, size, archive, offset, size]}, "mark": {...}, ...}"""
    archives, out = {}, {}
    for kind, (superbundle, start) in KINDS.items():
        found = out[kind] = {}
        for name, locs in files.bundles(superbundle, start):
            number = _number(kind, name[len(start):])
            if number and len(locs) == PARTS:         # later layers (the game's update) replace earlier ones
                found[number] = [v for at in locs[-2:] for v in (archives.setdefault(files.archive(at), len(archives)), *at[3:])]
    if not all(out.values()):
        raise GameFilesError("the logos, faces and jerseys were not found in this game folder")
    return {"archives": list(archives), **out}


def read(root, cat, kind, number) -> tuple[int, int, bytes] | None:
    """(width, height, RGBA bytes with whole blocks per line), or None when the game has no such picture."""
    at = cat[kind].get(str(number))
    if at is None:
        return None
    parts = []
    for archive, offset, size in (at[:3], at[3:]):
        with packed.open_file(Path(root) / cat["archives"][archive]) as f:
            f.seek(offset)
            parts.append(decompress(f.read(size), zstd()))
    return image(*parts)


def image(info: bytes, pixels: bytes) -> tuple[int, int, bytes] | None:
    """A picture from its description and its stored pixels; None for a kind of picture the app does not know."""
    if len(info) < 0x3C or info[0x0C] != BC1 and info[0x0C] not in BC3:
        return None
    w, h = struct.unpack_from("<HH", info, 0x16)
    wide = 128 if info[0x0C] == BC1 else 64                 # pixels across a square of 4096 bytes; it is 64 high
    across, down = (w + wide - 1) // wide, (h + 63) // 64
    if not w or not h or len(pixels) < across * down * 4096:
        return None
    return w, h, (_decode1 if wide == 128 else _decode)(pixels, (w + 3) // 4, (h + 3) // 4, across)


def png(w: int, h: int, pixels: bytes) -> bytes:
    """A PNG file of what `image` gives."""
    line, rows = (w + 3) // 4 * 16, bytearray()
    for y in range(h):
        rows += b"\0" + pixels[y * line:y * line + 4 * w]

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">2I5B", w, h, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(bytes(rows), 6)) + part(b"IEND", b"")


# Blocks are stored in squares of 16 x 16 (row by row); inside a square the position mixes the bits of the row and the column.
_ROW = [(i & 3) | (i >> 2 & 1) << 4 | (i >> 3 & 1) << 6 for i in range(16)]
_COL = [(i & 3) << 2 | (i >> 2 & 1) << 5 | (i >> 3 & 1) << 7 for i in range(16)]
_FOUR = [bytes(4 * (b >> s & 3) + c for s in (0, 2, 4, 6) for c in range(4)) for b in range(256)]


def _palette(two):
    """The four colours of a block as 4 x RGBA (opaque), from its two 5-6-5 colours."""
    a, b = two & 0xFFFF, two >> 16 & 0xFFFF
    r, g, l = a >> 8 & 0xF8, a >> 3 & 0xFC, a << 3 & 0xF8
    R, G, L = b >> 8 & 0xF8, b >> 3 & 0xFC, b << 3 & 0xF8
    r, g, l, R, G, L = r | r >> 5, g | g >> 6, l | l >> 5, R | R >> 5, G | G >> 6, L | L >> 5
    return bytes((r, g, l, 255, R, G, L, 255, (2 * r + R) // 3, (2 * g + G) // 3, (2 * l + L) // 3, 255,
                  (r + 2 * R) // 3, (g + 2 * G) // 3, (l + 2 * L) // 3, 255))


def _alphas(a, b):
    if a > b:
        return [a, b, *((a * (7 - i) + b * i) // 7 for i in range(1, 7))]
    return [a, b, *((a * (5 - i) + b * i) // 5 for i in range(1, 5)), 0, 255]


def _decode(data, bw, bh, across) -> bytes:
    words = struct.unpack_from(f"<{len(data) // 8}Q", data)
    pad, four, out = bytes(240), _FOUR, []
    for y in range(bh):
        base = (y >> 4) * across * 256 + _ROW[y & 15]
        lines = ([], [], [], [])
        l0, l1, l2, l3 = (x.append for x in lines)
        for x in range(bw):
            i = 2 * (base + (x >> 4) * 256 + _COL[x & 15])
            alpha, colour = words[i], words[i + 1]
            if not alpha:                                           # nothing to see here
                l0(CLEAR), l1(CLEAR), l2(CLEAR), l3(CLEAR)
                continue
            pal = _palette(colour) + pad
            rows = [four[colour >> s & 255].translate(pal) for s in (32, 40, 48, 56)]
            if alpha & 0xFF != 0xFF or alpha >> 16:                 # not solid: put the block's own transparency in
                a, bits = _alphas(alpha & 255, alpha >> 8 & 255), alpha >> 16
                for n, row in enumerate(rows):
                    row = bytearray(row)
                    b = bits >> 12 * n
                    row[3], row[7], row[11], row[15] = a[b & 7], a[b >> 3 & 7], a[b >> 6 & 7], a[b >> 9 & 7]
                    rows[n] = row
            l0(rows[0]), l1(rows[1]), l2(rows[2]), l3(rows[3])
        for line in lines:
            out += line
    return b"".join(out)


# The same for pictures without soft edges: half the size, so a square is 32 blocks wide.
_ROW1 = [(i & 3) << 1 | (i >> 2 & 1) << 5 | (i >> 3 & 1) << 7 for i in range(16)]
_COL1 = [(i & 1) | (i >> 1 & 3) << 3 | (i >> 3 & 1) << 6 | (i >> 4 & 1) << 8 for i in range(32)]


def _decode1(data, bw, bh, across) -> bytes:
    words = struct.unpack_from(f"<{len(data) // 8}Q", data)
    pad, four, out = bytes(240), _FOUR, []
    for y in range(bh):
        base = (y >> 4) * across * 512 + _ROW1[y & 15]
        lines = ([], [], [], [])
        for x in range(bw):
            colour = words[base + (x >> 5) * 512 + _COL1[x & 31]]
            pal = _palette(colour)
            if colour & 0xFFFF <= colour >> 16 & 0xFFFF:            # three colours, and nothing
                pal = pal[:8] + bytes((pal[i] + pal[i + 4]) // 2 for i in range(4)) + bytes(4)
            pal += pad
            for line, s in zip(lines, (32, 40, 48, 56)):
                line.append(four[colour >> s & 255].translate(pal))
        for line in lines:
            out += line
    return b"".join(out)
