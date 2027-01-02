"""The game's own club logos, player faces and jerseys, read from the player's copy of NHL 27 when a page needs one.

`catalog(files)` notes once where every picture is stored (pictures.json in the game data); `read(root, catalog, kind, id)`
returns one of them as RGBA pixels. A picture is a small texture description plus its pixels, stored as 4x4 blocks (BC3).
"""
from __future__ import annotations

import hashlib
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
BC1_COLOUR = 0x37                          # the same blocks, marked as a picture for the eye and not as numbers
CLEAR = bytes(16)
LIST = re.compile(r"_(ui_textures_common|arena_graphics_textures|ui_realm_textures_player_portraits)_brt")      # most pictures are listed twice, for the menus and for matches, faces once more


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


def sparse(info: bytes, pixels: bytes, step: int, box=None) -> tuple[int, int, bytes]:
    """A small copy of a picture, quickly: the first pixel of every step-th block. box: only these blocks (left, top, right, bottom)."""
    w, h = size(info)
    one = info[0x0C] in (BC1, BC1_COLOUR)
    x0, y0, x1, y1 = box or (0, 0, w // 4, h // 4)
    known, out = {}, []
    if one:
        across, words, rows, cols, per, wide = (w + 127) // 128, struct.unpack(f"<{len(pixels) // 8}Q", pixels), _ROW1, _COL1, 512, 32
    else:
        across, words, rows, cols, per, wide = (w + 63) // 64, struct.unpack(f"<{len(pixels) // 8}Q", pixels), _ROW, _COL, 256, 16
    for y in range(y0, y1, step):
        base = (y >> 4) * across * per + rows[y & 15]
        for x in range(x0, x1, step):
            at = base + (x // wide) * per + cols[x % wide]
            block = words[at] if one else words[2 * at + 1]
            key = block & 0x3FFFFFFFF                               # its two colours and which one the first pixel has
            if not one:
                key |= (words[2 * at] & 0x7FFFF) << 34
            if key not in known:
                pal, i = _palette(block), block >> 32 & 3
                if one and block & 0xFFFF <= block >> 16 & 0xFFFF and i > 1:
                    got = bytes((pal[c] + pal[c + 4]) // 2 for c in range(4)) if i == 2 else bytes(4)
                else:
                    got = bytes(pal[4 * i:4 * i + 4])
                known[key] = got if one else got[:3] + bytes([_first(words[2 * at])])
            out.append(known[key])
    return -(-(x1 - x0) // step), -(-(y1 - y0) // step), b"".join(out)


def _first(block: int) -> int:
    """How solid the first pixel of a BC3 block is."""
    a, b, i = block & 255, block >> 8 & 255, block >> 16 & 7
    if i < 2:
        return b if i else a
    if a > b:
        return ((8 - i) * a + (i - 1) * b) // 7
    return ((6 - i) * a + (i - 1) * b) // 5 if i < 6 else 255 * (i == 7)


# ---------------------------------------------------------------- the other way: pixels into the game's blocks
def _line(pixels) -> bytes:
    """Sixteen RGBA pixels as one block."""
    a = [p[3] for p in pixels]
    hi, lo = max(a), min(a)
    bits = 0
    if hi != lo:
        steps = _alphas(hi, lo)
        for i, v in enumerate(a):
            bits |= min(range(8), key=lambda k: abs(steps[k] - v)) << 3 * i
    seen = [p for p in pixels if p[3]] or [(0, 0, 0, 0)]    # the colour of what can't be seen does not count
    mean = [sum(p[c] for p in seen) / len(seen) for c in range(3)]
    far = max(seen, key=lambda p: sum((p[c] - mean[c]) ** 2 for c in range(3)))
    way = [far[c] - mean[c] for c in range(3)]
    for _ in range(3):                                      # the direction in which the colours spread most
        new = [0.0, 0.0, 0.0]
        for p in seen:
            d = sum((p[c] - mean[c]) * way[c] for c in range(3))
            for c in range(3):
                new[c] += d * (p[c] - mean[c])
        size = max(map(abs, new))
        if not size:
            break
        way = [v / size for v in new]
    along = sorted(seen, key=lambda p: sum(p[c] * way[c] for c in range(3)))
    two = 0
    for p, shift in ((along[-1], 0), (along[0], 16)):
        two |= (round(p[0] * 31 / 255) << 11 | round(p[1] * 63 / 255) << 5 | round(p[2] * 31 / 255)) << shift
    pal = _palette(two)
    for i, p in enumerate(pixels):
        if p[3]:
            two |= min(range(4), key=lambda k: sum((pal[4 * k + c] - p[c]) ** 2 for c in range(3))) << 32 + 2 * i
    return struct.pack("<QQ", hi | lo << 8 | bits << 16, two)


def encode(w: int, h: int, rgba: bytes) -> bytes:
    """RGBA pixels (w x h, no gaps) as the game stores a picture with soft edges: what `image` reads back."""
    bw, bh, across = (w + 3) // 4, (h + 3) // 4, (w + 63) // 64
    if len(rgba) != 4 * w * h:
        raise ValueError("the picture has another size")
    out, known = bytearray(across * ((h + 63) // 64) * 4096), {}
    at = lambda x, y: tuple(rgba[4 * (y * w + x):4 * (y * w + x) + 4])                                                     # noqa: E731
    for y in range(bh):
        base = (y >> 4) * across * 256 + _ROW[y & 15]
        for x in range(bw):
            pixels = tuple(at(min(4 * x + i, w - 1), min(4 * y + j, h - 1)) for j in range(4) for i in range(4))
            if pixels not in known:
                known[pixels] = _line(pixels)
            i = 16 * (base + (x >> 4) * 256 + _COL[x & 15])
            out[i:i + 16] = known[pixels]
    return bytes(out)


def encode1(w: int, h: int, rgba: bytes) -> bytes:
    """The same for a picture without transparency (BC1), whose sides are multiples of 128 and 64."""
    if len(rgba) != 4 * w * h or w % 128 or h % 64:
        raise ValueError("the picture has another size")
    across, line = w // 128, 4 * w
    out, known = [0] * (len(rgba) // 64), {}
    for y in range(h // 4):
        base, at = (y >> 4) * across * 512 + _ROW1[y & 15], 4 * y * line
        four = [rgba[at + i * line:at + (i + 1) * line] for i in range(4)]
        a, b, c, d = four
        for x in range(w // 4):
            p = 16 * x
            key = a[p:p + 16] + b[p:p + 16] + c[p:p + 16] + d[p:p + 16]
            block = known.get(key)
            if block is None:
                block = struct.unpack("<QQ", _line([(*key[i:i + 3], 255) for i in range(0, 64, 4)]))[1]
                hi, lo = block & 0xFFFF, block >> 16 & 0xFFFF
                if hi < lo:                                         # the other way round would mean: with a see-through colour
                    block = lo | hi << 16 | (block >> 32 ^ 0x55555555) << 32
                elif hi == lo:
                    block &= 0xFFFFFFFF
                known[key] = block
            out[base + (x >> 5) * 512 + _COL1[x & 31]] = block
    return struct.pack(f"<{len(out)}Q", *out)


def unpacked(old: bytes, data: bytes) -> bytes:
    """`data` in the place of stored pixels `old`: pieces that are not packed, each behind eight bytes."""
    new, p = bytearray(old), 0
    while p < len(old):
        n, codec, high, low = struct.unpack_from(">IBBH", old, p)
        n &= 0xFFFFFF
        if codec & 0x7F or n != (high & 15) << 16 | low or not n or len(data) < n:
            raise GameFilesError("the game keeps this picture in a way the app cannot write")
        new[p + 8:p + 8 + n], data, p = data[:n], data[n:], p + 8 + n
    if data or len(new) != len(old):
        raise GameFilesError("the game keeps this picture in a way the app cannot write")
    return bytes(new)


def size(info: bytes) -> tuple[int, int]:
    return struct.unpack_from("<HH", info, 0x16)


def plan(g, name: str, rgba: bytes) -> tuple[list[tuple[str, int, bytes]], list[tuple]]:
    """What to write so that the picture `name` ("common/scoreclock/...") shows `rgba`, which must have its size: the pixels, and in every
    list that names them their new checksum. -> ([(archive, offset, bytes)], [(location, what it must hold then)])"""
    full, writes, want = "ui/textures/" + name, {}, []
    for superbundle in ("contentlaunchsb", "ui"):
        for bundle, locs in g.bundles(superbundle, full + "_"):
            if len(locs) != PARTS or not LIST.fullmatch(bundle[len(full):]):
                continue
            info = decompress(g._range(locs[-2]), zstd())
            if info[0x0C] not in BC3 or image(info, decompress(g._range(locs[-1]), zstd())) is None:
                raise GameFilesError("the game keeps this picture in a way the app cannot write")
            old = g._range(locs[-1])
            new = unpacked(old, encode(*size(info), rgba))
            manifest = g._range(locs[0])
            at = manifest.find(hashlib.sha1(old).digest())
            if at < 0:
                raise GameFilesError("the game lists this picture in a way the app does not know")
            writes[g.archive(locs[-1]), locs[-1][3]] = new
            writes[g.archive(locs[0]), locs[0][3] + at] = hashlib.sha1(new).digest()
            want.append((locs[-1], new))
    if not want:
        raise GameFilesError(f"the picture {name} was not found in this game folder")
    return [(a, o, b) for (a, o), b in writes.items()], want
