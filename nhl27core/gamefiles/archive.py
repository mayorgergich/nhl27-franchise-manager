"""Read-only access to the data files inside an NHL 27 (PS5 format) game folder.

The game folder holds `Data/` and, for the updated game, `Patch/`; each has a `layout.toc` and archives under `Ps5/`.
EA's older data files (tuning tables, databases, text) sit in archive chunks that one manifest lists; `GameFiles` opens
that manifest and returns any of them by name. Nothing here writes to the game folder.
"""
from __future__ import annotations

import functools
import struct
import sys
import uuid
import zlib
from array import array
from pathlib import Path

from . import packed

SIGNED_MAGIC = b"\x00\xd1\xce\x01"
SIGNED_HEADER = 0x22C
BUNDLE_MAGIC = 0x9D798ED6
COLLECTOR = "globals/chunkfilecollector"
LAYERS = ((0, "Data"), (1, "Patch"))


class GameFilesError(Exception):
    """The folder is not a game folder this app can read; the text is for the player."""


@functools.cache
def zstd():
    try:
        from compression import zstd as z                 # Python 3.14
        return z.decompress
    except ImportError:
        import zstandard                                # older Python
        return lambda b: zstandard.ZstdDecompressor().decompressobj().decompress(b)


# ------------------------------------------------------------------------------------------------ binary "Db" objects
def _varint(b, p):
    out = shift = 0
    while True:
        c = b[p]
        p += 1
        out |= (c & 0x7F) << shift
        if not c & 0x80:
            return out, p
        shift += 7


def _db_value(b, p, t):
    if t in (1, 2):
        size, p = _varint(b, p)
        end = p + size
        out = [] if t == 1 else {}
        while p < end and b[p]:
            name, val, p = _db_entry(b, p)
            if t == 1:
                out.append(val)
            else:
                out[name] = val
        return out, end
    if t == 0x06:
        return bool(b[p]), p + 1
    if t in (0x07, 0x13):
        n, p = _varint(b, p)
        raw = bytes(b[p:p + n])
        return (raw.rstrip(b"\x00").decode("utf-8", "replace") if t == 7 else raw), p + n
    if t in (0x08, 0x09, 0x0B, 0x0C):
        fmt = {0x08: "<i", 0x09: "<q", 0x0B: "<f", 0x0C: "<d"}[t]
        return struct.unpack_from(fmt, b, p)[0], p + struct.calcsize(fmt)
    if t == 0x0F:
        return uuid.UUID(bytes_le=bytes(b[p:p + 16])), p + 16
    if t == 0x10:
        return bytes(b[p:p + 20]), p + 20
    raise ValueError(f"unknown Db type 0x{t:02x}")


def _db_entry(b, p):
    tag = b[p]
    p += 1
    name = None
    if not tag & 0x80:
        end = b.index(b"\x00", p)
        name, p = b[p:end].decode("utf-8", "replace"), end + 1
    val, p = _db_value(b, p, tag & 0x1F)
    return name, val, p


def _signed(path: Path) -> bytes:
    with packed.open_file(path) as f:
        b = f.read()
    return b[SIGNED_HEADER:] if b[:4] == SIGNED_MAGIC else b


# ------------------------------------------------------------------------------------------------ archives
def decompress(data: bytes, zstd) -> bytes:
    out, p = [], 0
    while p + 8 <= len(data):
        _size, codec, hi, size = struct.unpack_from(">IBBH", data, p)
        size |= (hi & 0x0F) << 16
        p += 8
        part = data[p:p + size]
        p += size
        codec &= 0x7F
        if codec == 0x00:
            out.append(part)
        elif codec == 0x02:
            out.append(zlib.decompress(part))
        elif codec == 0x0F:
            out.append(zstd(part))
        else:
            raise GameFilesError(f"this game file uses a compression the app does not know (0x{codec:02x})")
    return b"".join(out)


def _bundle_locations(toc: bytes, offset: int):
    h = struct.unpack_from(">9I", toc, offset)
    flags = toc[offset + h[2]:offset + h[2] + h[3]]
    p, cur, out = offset + h[4], None, []
    for f in flags:
        if f & 0x80 or cur is None:
            cur = struct.unpack_from(">HIH", toc, p)
            p += 8
        out.append((*cur, *struct.unpack_from(">II", toc, p)))
        p += 8
    return out


def _ebx_names(manifest: bytes):
    b = manifest[4:]
    magic, total, n_ebx, _res, _chunks, strings = struct.unpack_from("<6I", b, 0)
    if magic != BUNDLE_MAGIC:
        raise GameFilesError("an archive of the game has an unknown layout")
    p = 32 + 20 * total
    for i in range(n_ebx):
        o = strings + struct.unpack_from("<I", b, p + 8 * i)[0]
        yield i + 1, b[o:b.index(b"\x00", o)].decode("utf-8", "replace")


class _Names:
    """The names of an archive's bundles; they are packed with a code of their own (short codes for common letters)."""

    def __init__(self, toc, h):
        self.packed = bool(h[11] & 4)
        if not self.packed:
            self.raw = toc[h[8]:]
            return
        words = array("I", toc[h[8]:h[8] + 4 * h[12]])
        if sys.byteorder == "little":
            words.byteswap()
        self.bits = words.tobytes() + bytes(8)
        self.tree = struct.unpack_from(f">{h[13]}i", toc, h[14])
        self.codes, todo = {}, [(len(self.tree) // 2 - 1, 0, 0)]
        while todo:
            node, code, size = todo.pop()
            if node < 0:
                self.codes[chr(-1 - node)] = (code, size)
            else:
                todo += [(self.tree[2 * node + b], code | b << size, size + 1) for b in (0, 1)]

    def starting(self, offsets, start):
        """[(index, name)] of the names that begin with `start`; only those are unpacked."""
        if not self.packed:
            names = ((i, self.raw[o:self.raw.index(b"\x00", o)].decode("latin-1")) for i, o in enumerate(offsets))
            return [(i, n) for i, n in names if n.startswith(start)]
        want = size = 0
        for c in start:
            if c not in self.codes:
                return []
            code, n = self.codes[c]
            want, size = want | code << size, size + n
        bits, mask, wide, grab = self.bits, (1 << size) - 1, size // 8 + 2, int.from_bytes
        return [(i, self._unpack(o)) for i, o in enumerate(offsets)
                if grab(bits[o >> 3:(o >> 3) + wide], "little") >> (o & 7) & mask == want]

    def _unpack(self, bit):
        out, root = [], len(self.tree) // 2 - 1
        while True:
            node = root
            while node >= 0:
                node = self.tree[2 * node + (self.bits[bit >> 3] >> (bit & 7) & 1)]
                bit += 1
            if node == -1:
                return "".join(out)
            out.append(chr(-1 - node))


class GameFiles:
    """`GameFiles(folder).read("gamemodes/...")`: the files of the updated game (Patch wins over Data)."""

    def __init__(self, root, collector=COLLECTOR):
        """collector: the list of data files to open; the game keeps one for its tables and others for its menus."""
        self.root, wanted = Path(root), collector
        self._handles, self._cache, self._zstd = {}, {}, zstd()
        self._folders, supers = {}, []
        for layer, name in LAYERS:
            f = self.root / name / "layout.toc"
            if not packed.is_file(f):
                continue
            lay = _db_entry(_signed(f), 0)[1]
            for c in lay["installManifest"]["installChunks"]:
                self._folders[c["persistentIndex"] & 0xFFFFFFFF] = c["name"]
            supers += [(layer, s["name"], self.root / name / (s["name"] + ".toc")) for s in lay["superBundles"]]
        if not supers:
            raise GameFilesError("this folder has no Data/layout.toc: choose the folder that holds the game's Data folder")
        self._supers = supers
        chunks, collector = {}, None
        for layer, name, path in supers:
            if not packed.is_file(path):
                continue
            b = _signed(path)
            h = struct.unpack_from(">15I", b, 0)
            if h[0] != 0x3C:
                raise GameFilesError(f"{path.name} has an unknown layout")
            for i in range(h[5]):
                at = h[4] + 20 * i
                guid, ix = b[at:at + 16][::-1], struct.unpack_from(">I", b, at + 16)[0]
                if guid not in chunks or layer >= chunks[guid][0]:
                    chunks[guid] = (layer, struct.unpack_from(">HIHII", b, h[6] + (ix & 0xFFFFFF) * 4))
            if name.endswith("/globals"):
                for i in range(h[2]):
                    locs = _bundle_locations(b, struct.unpack_from(">IIQ", b, h[1] + 16 * i)[2])
                    for ei, ebx in _ebx_names(self._range(locs[0])):
                        if ebx == wanted and (collector is None or layer >= collector[0]):
                            collector = (layer, locs[ei])
        if collector is None:
            raise GameFilesError("the list of data files was not found in this game folder")
        self._chunks = chunks
        ebx = decompress(self._range(collector[1]), self._zstd)
        self._list = ebx[0x60:0x70]
        d = self._chunk(self._list)
        n = struct.unpack_from("<I", d, 0x0C)[0]
        files = struct.unpack_from("<Q", d, 0x10)[0]
        guids, strings, names = struct.unpack_from("<QQQ", d, 0x30)
        self._files, self._entry = {}, {}
        for i, o in enumerate(struct.unpack_from(f"<{n}I", d, names)):
            e = struct.unpack_from("<7I", d, files + 28 * i)
            name = d[strings + o:d.index(b"\x00", strings + o)].decode("utf-8", "replace")
            self._entry[name] = files + 28 * i
            self._files[name] = (d[guids + 16 * e[6]:guids + 16 * e[6] + 16], e[4], e[5])

    def _bundle_list(self, superbundle, start):
        """(archive list, its header, bundle index, name) of the bundles whose name begins with `start`, the updated game's last."""
        for _layer, name, path in self._supers:
            if name.rsplit("/", 1)[-1] != superbundle or not packed.is_file(path):
                continue
            b = _signed(path)
            h = struct.unpack_from(">15I", b, 0)
            entries = struct.unpack_from(f">{4 * h[2]}I", b, h[1])
            for i, n in _Names(b, h).starting(entries[::4], name.split("/")[0].lower() + "/" + start):
                yield b, h, i, n.split("/", 1)[1]

    def bundles(self, superbundle, start):
        """(name, locations of its parts) of every bundle whose name begins with `start`, the updated game's last."""
        for b, h, i, name in self._bundle_list(superbundle, start):
            yield name, _bundle_locations(b, struct.unpack_from(">Q", b, h[1] + 16 * i + 8)[0])

    def names_of(self, superbundle, start):
        """Only the names of those bundles."""
        for _b, _h, _i, name in self._bundle_list(superbundle, start):
            yield name

    def ebx(self, superbundle, ending) -> bytes:
        """The first asset of the superbundle whose name ends with `ending`; the updated game's wins."""
        for _layer, name, path in reversed(self._supers):
            if name.rsplit("/", 1)[-1] != superbundle or not packed.is_file(path):
                continue
            b = _signed(path)
            h = struct.unpack_from(">15I", b, 0)
            for i in range(h[2]):
                locs = _bundle_locations(b, struct.unpack_from(">IIQ", b, h[1] + 16 * i)[2])
                for at, asset in _ebx_names(self._range(locs[0])):
                    if asset.endswith(ending):
                        return decompress(self._range(locs[at]), self._zstd)
        raise GameFilesError(f"{ending.strip('/')} was not found in this game folder")

    def archive(self, loc) -> str:
        """The archive a location is in, as a path inside the game folder."""
        return f"{LAYERS[loc[0]][1]}/Ps5/{self._folders[loc[1] & 0xFFFFFFFF]}/cas_{loc[2]:02d}.cas"

    def _range(self, loc):
        offset, size = loc[3:]
        path = self.root / self.archive(loc)
        f = self._handles.get(path)
        if f is None:
            f = self._handles[path] = packed.open_file(path)
        f.seek(offset)
        return f.read(size)

    def _chunk(self, guid):
        if guid not in self._cache:
            if guid not in self._chunks:
                raise GameFilesError("a part of the game's data files is missing")
            if len(self._cache) > 8:
                self._cache.clear()
            self._cache[guid] = decompress(self._range(self._chunks[guid][1]), self._zstd)
        return self._cache[guid]

    def names(self) -> list[str]:
        return list(self._files)

    def find(self, ending: str) -> str:
        hits = [n for n in self._files if n.endswith(ending)]
        if not hits:
            raise GameFilesError(f"the game file {ending} was not found")
        return min(hits, key=len)

    def read(self, name: str) -> bytes:
        guid, start, size = self._files[name]
        return self._chunk(guid)[start:start + size]

    def close(self):
        for f in self._handles.values():
            f.close()
        self._handles.clear()
        self._cache.clear()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
