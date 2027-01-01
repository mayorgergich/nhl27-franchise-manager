"""An edited score clock (tin_nhl.swf) for NHL 27, without changing the installed game: a second game folder beside it that is made
of links, with real copies of only the one or two archives the score clock needs.

Why that is enough (read in the files, 2027-01-01): the score clock and the list that says where it lies are in the updated game's
archives, not packed, and no checksum covers them. A file of the same size is written where the old one lies. `fit` makes a smaller one
as long as the old; a bigger one goes into the space of a picture that only the makers' test pages use, and the list points there.
The same kind of folder was played with on 2026-12-30 with changed franchise rules. A changed score clock has NOT been seen in the game
yet: other tools' files have crashed while a match loads, so `check` refuses every file whose code cannot be read."""
from __future__ import annotations

import io
import json
import os
import shutil
import struct
import zipfile
import zlib
from pathlib import Path

from . import packed
from .archive import GameFiles, GameFilesError

COLLECTOR = "globals/chunkfilecollectoruicommon_nhluidata"
NAME = "nhl/ui/lib/external/tin_nhl.swf"
CLASS = b"ScoreclockWdgt"                                   # in every score clock the game can use
MARK = "nhl27-manager-folder.json"                          # only a folder with this file in it is ever replaced or removed
BLOCK = 0x40000                                             # an archive keeps its parts in pieces of this size, each behind 8 bytes
MOST = 8 << 20
CODE, META, END = 82, 77, 0


class ScorebugError(ValueError):
    """Said to the player as it is."""


# ---------------------------------------------------------------- the file itself
def unpack(swf: bytes) -> tuple[int, bytes]:
    """(version, content) of a score clock file."""
    if len(swf) < 21 or swf[:3] not in (b"CWS", b"FWS"):
        raise ScorebugError("this is not a score clock file (.swf)")
    size = struct.unpack_from("<I", swf, 4)[0]
    if not 21 <= size <= MOST:
        raise ScorebugError("the score clock file is damaged")
    if swf[:3] == b"FWS":
        body = swf[8:size]
    else:
        d = zlib.decompressobj()
        try:
            body = d.decompress(swf[8:], MOST)
        except zlib.error:
            raise ScorebugError("the score clock file is damaged") from None
        if not d.eof:
            raise ScorebugError("the score clock file is cut off")
    if len(body) != size - 8:
        raise ScorebugError("the score clock file is damaged: its length is wrong")
    return swf[3], body


def parts(body: bytes) -> list[tuple[int, int, int, int]]:
    """[(kind, start, start of the content, end)] of the pieces a file is made of."""
    p, out = (5 + 4 * (body[0] >> 3) + 7) // 8 + 4, []
    while p + 2 <= len(body):
        start, (h,) = p, struct.unpack_from("<H", body, p)
        kind, size, p = h >> 6, h & 63, p + 2
        if size == 63:
            if p + 4 > len(body):
                break
            size, p = struct.unpack_from("<I", body, p)[0], p + 4
        if p + size > len(body):
            break
        out.append((kind, start, p, p + size))
        p += size
        if kind == END:
            if p != len(body):
                break
            return out
    raise ScorebugError("the score clock file is damaged")


class _Code:
    """Reads one piece of program code from its first to its last byte; anything odd is an error."""

    def __init__(self, b):
        self.b, self.p = b, 0

    def u8(self):
        self.p += 1
        return self.b[self.p - 1]

    def num(self):
        v = 0
        for shift in range(0, 35, 7):
            c = self.u8()
            v |= (c & 127) << shift
            if c < 128:
                return v & 0xFFFFFFFF
        raise ValueError

    def skip(self, n):
        self.p += n
        if self.p > len(self.b):
            raise ValueError

    def below(self, most):
        v = self.num()
        if v >= most:
            raise ValueError
        return v

    def pool(self, one):
        n = self.num()
        if n > len(self.b):
            raise ValueError
        for _ in range(n - 1):
            one()
        return max(n, 1)

    def read(self) -> None:
        num, below = self.num, self.below
        if struct.unpack_from("<HH", self.b) != (16, 46):
            raise ValueError
        self.skip(4)
        ints, uints, decimals = self.pool(num), self.pool(num), self.pool(lambda: self.skip(8))
        texts = self.pool(lambda: self.skip(num()))
        spaces = self.pool(lambda: (self.u8(), below(texts)))
        sets = self.pool(lambda: [below(spaces) for _ in range(num())])

        def name():
            k = self.u8()
            if k in (7, 13):
                below(spaces), below(texts)
            elif k in (15, 16):
                below(texts)
            elif k in (9, 14):
                below(texts), below(sets)
            elif k in (27, 28):
                below(sets)
            elif k == 29:
                num(), [num() for _ in range(num())]
            elif k not in (17, 18):
                raise ValueError
        names = self.pool(name)

        def value():
            v, k = num(), None
            if v:
                k = self.u8()
                if v >= {3: ints, 4: uints, 6: decimals, 1: texts}.get(k, 1 << 32):
                    raise ValueError
        methods = num()
        for _ in range(methods):
            n = num()
            below(names), [below(names) for _ in range(n)], below(texts)
            flags = self.u8()
            if flags & 8:
                for _ in range(num()):
                    num(), self.u8()
            if flags & 128:
                [below(texts) for _ in range(n)]
        notes = num()
        for _ in range(notes):
            below(texts), [below(texts) for _ in range(2 * num())]

        def traits():
            for _ in range(num()):
                below(names)
                k = self.u8()
                num()
                if k & 15 in (0, 6):
                    below(names), value()
                elif k & 15 in (1, 2, 3, 5):
                    below(methods)
                elif k & 15 == 4:
                    num()
                else:
                    raise ValueError
                if k & 0x40:
                    [below(notes) for _ in range(num())]
        classes = num()
        for _ in range(classes):
            below(names), below(names)
            if self.u8() & 8:
                below(spaces)
            [below(names) for _ in range(num())], below(methods), traits()
        for _ in range(classes):
            below(methods), traits()
        for _ in range(num()):
            below(methods), traits()
        for _ in range(num()):
            below(methods), [num() for _ in range(4)], self.skip(num())
            for _ in range(num()):
                [num() for _ in range(5)]
            traits()
        if self.p != len(self.b):
            raise ValueError


def check(swf: bytes, original: bytes | None = None) -> dict:
    """Refuses a file the game cannot use -> {"version", "code": pieces of program code, "changed": how many differ from the original}."""
    version, body = unpack(swf)
    code = []
    for kind, _, a, b in parts(body):
        if kind != CODE:
            continue
        end = body.find(b"\0", a + 4, b)
        piece = body[end + 1:b] if end >= 0 else b""
        try:
            _Code(piece).read()
        except (ValueError, IndexError, struct.error, RecursionError):
            raise ScorebugError(f"the code of this score clock is damaged (part {len(code) + 1}): it would crash the game") from None
        code.append(piece)
    if CLASS not in body or not code:
        raise ScorebugError("this file is not NHL 27's score clock")
    changed = len(code)
    if original is not None:
        was, its = unpack(original)
        if version != was:
            raise ScorebugError("this score clock was made for another game")
        own = {its[its.find(b"\0", a + 4) + 1:b] for kind, _, a, b in parts(its) if kind == CODE}
        changed = sum(p not in own for p in code)
        if len(code) < len(own):
            raise ScorebugError("parts of the score clock are missing in this file")
    return {"version": version, "code": len(code), "changed": changed}


def _filler(n: int) -> bytes | None:
    """n bytes that unpack to nothing, between two parts of a packed file; None for 1 to 4 and 8."""
    first = {0: b"", 1: _empty(1), 2: _empty(2), 3: _empty(1) + _empty(2), 4: _empty(3)}[n % 5]
    return None if len(first) > n else first + _empty(0) * ((n - len(first)) // 5)


def _empty(short: int) -> bytes:
    """`short` empty blocks of ten bits, then one that ends on a byte: 5, 6, 7 and 9 bytes for 0 to 3."""
    return sum(2 << 10 * i for i in range(short)).to_bytes((10 * short + 10) // 8, "little") + b"\0\0\xff\xff"


def pack(version: int, body: bytes, size: int | None = None) -> bytes:
    """The packed file; with `size` exactly that long, or a ScorebugError when it does not fit."""
    head = b"CWS" + bytes([version]) + struct.pack("<I", len(body) + 8)
    for level, memory in ((9, 8), (9, 9), (8, 8)):
        c = zlib.compressobj(level, zlib.DEFLATED, 15, memory)
        data = c.compress(body)
        if size is None:
            return head + data + c.flush()
        data += c.flush(zlib.Z_FULL_FLUSH)
        fill = _filler(size - len(head) - len(data) - 6) if size - len(head) - len(data) >= 6 else None
        if fill is not None:
            return head + data + fill + b"\x03\0" + struct.pack(">I", zlib.adler32(body))
    raise ScorebugError("the score clock is too big for its place")


def smaller(body: bytes) -> bytes:
    """The same content without the note about who made it, and with its pictures packed as tightly as can be."""
    out, last = bytearray(), 0
    for kind, start, a, b in parts(body):
        out += body[last:start]
        last = b
        if kind == META:
            continue
        if kind == 36:                                      # a picture: number, format, width, height (and colours), packed pixels
            at = a + 7 + (body[a + 2] == 3)
            pixels = zlib.decompress(body[at:b])
            tries = [body[at:b]]
            for memory in (8, 9):
                for way in (zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED, zlib.Z_RLE):
                    c = zlib.compressobj(9, zlib.DEFLATED, 15, memory, way)
                    tries.append(c.compress(pixels) + c.flush())
            piece = body[a:at] + min(tries, key=len)
            out += struct.pack("<HI", 36 << 6 | 63, len(piece)) + piece
        else:
            out += body[start:b]
    return bytes(out)


def fit(swf: bytes, size: int) -> bytes | None:
    """The same score clock exactly `size` bytes long, or None when it needs more room."""
    version, body = unpack(swf)
    for content in (lambda: body, lambda: smaller(body)):
        try:
            return pack(version, content(), size)
        except (ScorebugError, zlib.error):
            continue
    return None


def load(path) -> bytes:
    """The score clock in a file the player chose: a .swf, or a mod pack of HMS (.nhl27mod) that holds one."""
    path = Path(path)
    if path.stat().st_size > 1 << 30:
        raise ScorebugError("this file is too big")
    with open(path, "rb") as f:
        head = f.read(4)
        f.seek(0)
        if head[:2] != b"PK":
            return f.read(MOST + 1)[:MOST]
        try:
            with zipfile.ZipFile(io.BytesIO(f.read())) as z:
                items = json.loads(z.read("manifest.json")).get("Items") or []
                hits = [x["File"] for x in items if str(x.get("Kind")).lower() == "legacy" and str(x.get("Name")).lower() == NAME]
                if not hits:
                    raise ScorebugError("there is no score clock in this mod pack")
                if z.getinfo(hits[0]).file_size > MOST:
                    raise ScorebugError("the score clock file is damaged")
                return z.read(hits[0])
        except (zipfile.BadZipFile, KeyError, ValueError, AttributeError, TypeError) as e:
            if isinstance(e, ScorebugError):
                raise
            raise ScorebugError("this mod pack can't be read") from None


# ---------------------------------------------------------------- where it goes
def _pieces(g: GameFiles, guid, start, data) -> list[tuple[str, int, bytes]]:
    """[(archive, offset in it, bytes)]: what to write for `data` at `start` of a part of the archives. Only a part that is not packed."""
    loc = g._chunks[guid][1]
    raw, out, at, put = g._range(loc), [], 0, 0
    while at < len(raw):
        size, codec, high, low = struct.unpack_from(">IBBH", raw, at)
        size &= 0xFFFFFF
        if codec & 0x7F or size != (high & 15) << 16 | low or not size:
            raise ScorebugError("the score clock lies in a packed part of this version of the game: not supported")
        a, b = max(start, put), min(start + len(data), put + size)
        if a < b:
            out.append((g.archive(loc), loc[3] + at + 8 + a - put, data[a - start:b - start]))
        at, put = at + 8 + size, put + size
    if start + len(data) > put:
        raise ScorebugError("the score clock does not fit into the game's files")
    return out


def _free(g: GameFiles, guid, size) -> tuple[int, int]:
    """(start, size) of the smallest test picture in the same part of the archives that has the room and shares it with no other file."""
    same = [(n, s, k) for n, (c, s, k) in g._files.items() if c == guid]
    best = None
    for n, s, k in same:
        if "/debug/" in n and n.endswith(".png") and k >= size and (best is None or k < best[1]) \
                and not any(m != n and a < s + k and s < a + b for m, a, b in same):
            best = s, k
    if best is None:
        raise ScorebugError("the score clock is too big: there is no room for it in the game's files")
    return best


def plan(g: GameFiles, swf: bytes) -> tuple[list[tuple[str, int, bytes]], bytes]:
    """(what to write: [(archive, offset, bytes)], the file as the game will read it)."""
    if NAME not in g._files:
        raise ScorebugError("the score clock was not found in this game folder")
    guid, start, size = g._files[NAME]
    same = fit(swf, size)
    if same is not None:
        return _pieces(g, guid, start, same), same
    version, body = unpack(swf)
    data = pack(version, body)
    place, _ = _free(g, guid, len(data))
    entry = struct.pack("<4I", place // BLOCK * (BLOCK + 8), ((place + len(data) - 1) // BLOCK + 1) * (BLOCK + 8), place, len(data))
    at = g._entry[NAME] + 8
    old = struct.unpack_from("<4I", g._chunk(g._list), at)
    if old != (start // BLOCK * (BLOCK + 8), ((start + size - 1) // BLOCK + 1) * (BLOCK + 8), start, size):
        raise ScorebugError("this version of the game lists its files in another way: not supported")
    return _pieces(g, guid, place, data) + _pieces(g, g._list, at, entry), data


# ---------------------------------------------------------------- the second folder
def _own(folder: Path) -> bool:
    return folder.is_dir() and not folder.is_symlink() and (folder / MARK).is_file()


def remove(folder) -> None:
    """Takes a folder made here away; the installed game is only linked to and stays."""
    folder = Path(folder)
    if not os.path.lexists(folder):
        return
    if not _own(folder):
        raise ScorebugError(f"{folder.name} was not made by this app: not touched")
    shutil.rmtree(folder)


def _link(src: Path, dst: Path) -> None:
    if os.name == "nt":
        try:
            os.link(src, dst)                               # needs no special rights, but the same drive
        except OSError as e:
            raise ScorebugError("the folder must be on the same drive as the game") from e
    else:
        os.symlink(src, dst)


def _copy(root: Path, name: str, dst: Path) -> None:
    src = root / name
    if src.is_file():
        try:
            import fcntl
            with open(src, "rb") as a, open(dst, "xb") as b:
                fcntl.ioctl(b.fileno(), 0x40049409, a.fileno())        # shares the space where the drive can do that
            return
        except (ImportError, OSError):
            dst.unlink(missing_ok=True)
    with packed.open_file(src) as a, open(dst, "xb") as b:              # also out of a packed game
        while piece := a.read(1 << 22):
            b.write(piece)


def signature(root) -> list:
    st = os.stat(Path(root) / "eboot.bin")
    return [str(Path(root).resolve()), st.st_size, st.st_mtime_ns]


def state(folder) -> dict | None:
    """What `make` wrote down: {"game", "name", "changed", ...}; None when there is no such folder, "old" when the game changed since."""
    try:
        d = json.loads((Path(folder) / MARK).read_text(encoding="utf-8"))
        return {**d, "old": d["game"] != signature(d["game"][0])}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def original(root) -> bytes:
    with GameFiles(root, COLLECTOR) as g:
        if NAME not in g._files:
            raise ScorebugError("the score clock was not found in this game folder")
        return g.read(NAME)


def make(root, folder, swf: bytes, name: str = "") -> dict:
    """The second game folder with the score clock `swf` in it, in place of one made before. The game must not be running from it."""
    root, folder = Path(root).resolve(), Path(os.path.abspath(folder))
    if folder == root or root in folder.parents or folder in root.parents:
        raise ScorebugError("the folder must lie beside the game, not inside it")
    if os.path.lexists(folder) and not _own(folder):
        raise ScorebugError(f"{folder.name} is there already and was not made by this app")
    with GameFiles(root, COLLECTOR) as g:
        about = check(swf, g.read(NAME) if NAME in g._files else None)
        writes, want = plan(g, swf)
    new = folder.with_name(folder.name + ".new")
    remove(new)
    new.mkdir(parents=True)
    info = {"game": signature(root), "name": name, **about, "files": sorted({a for a, _, _ in writes})}
    (new / MARK).write_text(json.dumps(info), encoding="utf-8")
    try:
        for d, _, files in os.walk(root):
            rel = Path(d).relative_to(root)
            (new / rel).mkdir(exist_ok=True)
            for f in files:
                if (rel / f).as_posix() not in info["files"]:
                    _link(Path(d) / f, new / rel / f)
        for a in info["files"]:
            (new / a).parent.mkdir(parents=True, exist_ok=True)
            _copy(root, a, new / a)
            os.chmod(new / a, 0o644)
        for a, offset, data in writes:
            target = new / a
            if target.is_symlink() or target.stat().st_nlink != 1:
                raise ScorebugError("the copy is still tied to the installed game: nothing was written")
            with open(target, "r+b") as f:
                f.seek(offset)
                f.write(data)
        with GameFiles(new, COLLECTOR) as g:
            if g.read(NAME) != want or unpack(want)[1] not in (unpack(swf)[1], smaller(unpack(swf)[1])):
                raise ScorebugError("reading the score clock back gave something else")
        remove(folder)
        new.rename(folder)
    except BaseException:
        remove(new)
        raise
    return info
