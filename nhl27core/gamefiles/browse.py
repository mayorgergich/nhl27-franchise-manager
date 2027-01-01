"""Looks through the player's own copy of NHL 27: its menu pictures, sounds, videos and tables. Nothing is written into the game.

A `Browser` is used from one thread. Each list is made when it is asked for the first time (a few seconds)."""
from __future__ import annotations

import csv
import io
import re
import struct

from .. import tdb
from . import pictures
from .archive import GameFiles, GameFilesError, _ebx_names, decompress, zstd
from .tables import read_meta

SUFFIX = re.compile(r"_(?:(?:ui_textures|arena_graphics|ui_realm|dashers_graphics)\w*?_?brt|arenagraphics)$")     # the package a picture is stored in; the same one lies in several
MOVIES = (("movies", ""), ("ui", "nhl/data/common/movie"))
SOUNDS = (("contentlaunchsb", "sound/"), ("contentsb", "sound/"), ("game", ""))
ATRAC9, OPUS, OPUS_SINGLE = 13, 14, 15
MAIN = "nhl_game.db"


def natural(item) -> list:
    """Sorts t2 before t10."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"([0-9]+)", item[0]) if x]


class Browser:
    def __init__(self, root):
        self.files = GameFiles(root)
        self._pictures = self._sounds = self._videos = self._tables = None
        self._dbs = {}

    def close(self):
        self.files.close()

    def _get(self, loc):
        return decompress(self.files._range(loc), zstd())

    def _parts(self, ebx) -> list[bytes]:
        """The numbers of the stored parts an asset names."""
        known, out = self.files._chunks, []
        for i in range(0, len(ebx) - 15, 4):
            g = ebx[i:i + 16]
            if g in known and g not in out:
                out.append(g)
        return out

    # ------------------------------------------------------------ pictures
    def pictures(self) -> dict[str, tuple]:
        """{name: where it is}, such as "common/teamlogos/large/t27"."""
        if self._pictures is None:
            start, out = "ui/textures/", {}
            for superbundle in ("contentlaunchsb", "ui"):
                for name, locs in self.files.bundles(superbundle, start):
                    if len(locs) == pictures.PARTS:
                        out[SUFFIX.sub("", name[len(start):])] = tuple(locs[-2:])
            self._pictures = dict(sorted(out.items(), key=natural))
        return self._pictures

    def picture(self, name) -> tuple[int, int, bytes] | None:
        return pictures.image(*map(self._get, self.pictures()[name]))

    # ------------------------------------------------------------ videos
    def videos(self) -> dict[str, bytes]:
        """{name: number of the stored part with the video}"""
        if self._videos is None:
            out = {}
            for superbundle, start in MOVIES:
                for _, locs in self.files.bundles(superbundle, start):
                    for i, name in _ebx_names(self.files._range(locs[0])):
                        if "/movie/" not in name or name.endswith(("_brt", "_blueprint")):
                            continue
                        found = self._parts(self._get(locs[i]))
                        if found:                            # the small ones are subtitles
                            out[name.split("/movie/", 1)[1]] = max(found, key=lambda g: self.files._chunks[g][1][4])
            self._videos = dict(sorted(out.items(), key=natural))
        return self._videos

    def video(self, name) -> tuple[str, bytes]:
        """(ending of the file, the file): .webm, or .vp6 for the few in EA's own format, which FFmpeg reads."""
        data = self._get(self.files._chunks[self.videos()[name]][1])
        if data[:4] == b"\x1a\x45\xdf\xa3":
            return ".webm" if b"webm" in data[:64] else ".mkv", data
        if data[:4] == b"MVhd":
            out, p = bytearray(), 0
            while p + 8 <= len(data):                        # without the track that only says where it is see-through
                size = max(8, int.from_bytes(data[p + 4:p + 8], "little"))
                out += b"" if data[p:p + 2] == b"AL" else data[p:p + size]
                p += size
            return ".vp6", bytes(out)
        raise GameFilesError("this video has an unknown format")

    # ------------------------------------------------------------ sounds
    def sounds(self) -> dict[str, tuple]:
        """{name: where its description is}"""
        if self._sounds is None:
            out = {}
            for superbundle, start in SOUNDS:
                for _, locs in self.files.bundles(superbundle, start):
                    for i, name in _ebx_names(self.files._range(locs[0])):
                        if name.startswith("sound/") and not name.endswith(("_brt", "_blueprint")):
                            out[name[6:]] = locs[i]
            keep = {}
            for name, loc in out.items():
                if name.endswith("_wave") or name.startswith("speech/") and self._parts(self._get(loc)):
                    keep[name] = loc
            self._sounds = dict(sorted(keep.items(), key=natural))
        return self._sounds

    def takes(self, name) -> list[dict]:
        """The sounds of one entry, such as the ways a line of the commentary is said: [{"part", "at", "size", "channels", "seconds"}]."""
        out = []
        for g in self._parts(self._get(self.sounds()[name])):
            out += [{"part": g, **s} for s in streams(self.files._chunk(g))]
        return out

    def sound(self, take) -> tuple[str, bytes]:
        """(ending, file) of one take, for FFmpeg."""
        return wrap(self.files._chunk(take["part"])[take["at"]:take["at"] + take["size"]])

    # ------------------------------------------------------------ tables
    def tables(self) -> dict[str, dict]:
        """{"nhl_game/bio" or "csv/name": {"rows", "columns"}}: the game's databases and its lists."""
        if self._tables is None:
            names, out = self.files.names(), {}
            meta = {}
            for t, f, table, field, low in read_meta(self.files.read(self.files.find("nhl_game-meta.xml"))):
                meta.setdefault(t, (table, {}))[1][f] = field, low
            self._meta = meta
            for path in sorted((n for n in names if n.endswith(".db") and not n.startswith("loc/")), key=lambda n: (not n.endswith(MAIN), n)):
                raw = self.files.read(path)
                if raw[:2] != b"DB":
                    continue
                short = path.rsplit("/", 1)[-1][:-3]
                db = self._dbs[short] = tdb.TDB(raw)
                for t in sorted(db.tables, key=lambda t: meta.get(t.name, (t.name,))[0]):
                    out[f"{short}/{meta.get(t.name, (t.name,))[0]}"] = {"db": short, "code": t.name, "rows": t.cur_records, "columns": len(t.f)}
            for path in sorted(n for n in names if n.endswith(".csv")):
                out[f"csv/{path[:-4]}"] = {"csv": path}
            self._tables = out
        return self._tables

    def table(self, name) -> tuple[list[str], list[list]]:
        """(heads, rows) of a table."""
        t = self.tables()[name]
        if "csv" in t:
            rows = list(csv.reader(io.StringIO(self.files.read(t["csv"]).decode("utf-8-sig", "replace"))))
            wide = max(map(len, rows), default=0)
            rows = [r + [""] * (wide - len(r)) for r in rows]
            return (rows[0], rows[1:]) if rows else ([], [])
        data, names = self._dbs[t["db"]].table(t["code"]), self._meta.get(t["code"], ("", {}))[1]
        fields = sorted(data.f.values(), key=lambda f: f["bit"])
        codes = {id(f): c for c, f in data.f.items()}
        known = [names.get(codes[id(f)], (codes[id(f)], 0)) for f in fields]                 # a stored 0 is the field's lowest value, often -1
        return ([name for name, _ in known],
                [[data.text(i, f) if f["type"] == 0 else data.get(i, f) + low for f, (_, low) in zip(fields, known)] for i in range(data.cur_records)])


def to_csv(heads, rows) -> bytes:
    """For a spreadsheet program: UTF-8 with a mark, so that it reads the accents."""
    f = io.StringIO(newline="")
    w = csv.writer(f)
    w.writerow(heads)
    w.writerows(rows)
    return b"\xef\xbb\xbf" + f.getvalue().encode("utf-8")


# ---------------------------------------------------------------- the game's sound format
def streams(data) -> list[dict]:
    """The sounds that lie one behind the other: each has a head (H), blocks (D) and an end (E)."""
    out, p = [], 0
    while p + 12 <= len(data):
        head = int.from_bytes(data[p + 1:p + 4], "big")
        rate, n = struct.unpack_from(">HI", data, p + 6)
        if data[p] != 0x48 or not 12 <= head < 4096 or rate not in (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000):
            p += 4
            continue
        at = p
        p += head
        while p + 8 <= len(data) and data[p] == 0x44:
            p += max(8, int.from_bytes(data[p + 1:p + 4], "big"))
        if p + 4 <= len(data) and data[p] == 0x45:
            p += max(4, int.from_bytes(data[p + 1:p + 4], "big"))
        p = min(len(data), p)
        out.append({"at": at, "size": p - at, "codec": data[at + 4] & 15, "channels": (data[at + 5] >> 2) + 1, "rate": rate, "seconds": (n & 0xFFFFFFF) / rate})
    return out


def wrap(s: bytes) -> tuple[str, bytes]:
    """One sound in a file FFmpeg can read; of a sound with several layers the first."""
    codec, ch, (rate, n) = s[4] & 15, (s[5] >> 2) + 1, struct.unpack_from(">HI", s, 6)
    n, p, blocks = n & 0xFFFFFFF, int.from_bytes(s[1:4], "big"), []
    while p + 8 <= len(s) and s[p] == 0x44:
        size = max(8, int.from_bytes(s[p + 1:p + 4], "big"))
        blocks.append((int.from_bytes(s[p + 4:p + 8], "big"), s[p + 8:p + size]))
        p += size
    if not blocks:
        raise GameFilesError("this sound is empty")
    if codec in (OPUS, OPUS_SINGLE) and ch <= 255:
        return ".ogg", _ogg(blocks, ch, 0 if codec == OPUS_SINGLE else ch // 2, n)
    if codec == ATRAC9:
        return ".wav", _atrac9(blocks, ch, n)
    raise GameFilesError("this sound has a format the app does not know")


RATES = [11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000, 44100, 48000, 64000, 88200, 96000, 128000, 176400, 192000]
FRAME = [6, 6, 7, 7, 7, 8, 8, 8, 6, 6, 7, 7, 7, 8, 8, 8]
LAYERS = [1, 2, 2, 6, 8, 4]


def _atrac9(blocks, channels, n) -> bytes:
    layers, got, first = [], 0, blocks[0][1]                # its first block: 0, then four bytes for each layer
    if first[:2] != b"\0\xfe":
        raise GameFilesError("this sound has a format the app does not know")
    p = 1
    while got < channels:
        v = int.from_bytes(first[p:p + 4], "big")
        frame, per = (v >> 5 & 2047) + 1, 1 << (v >> 3 & 3)
        layers.append((first[p:p + 4], RATES[v >> 20 & 15], LAYERS[v >> 17 & 7], frame * per, per << FRAME[v >> 20 & 15]))
        got, p = got + layers[-1][2], p + 4
    step, (raw, rate, ch, size, samples), data = 1 + sum(x[3] for x in layers), layers[0], bytearray()
    for i, (_, d) in enumerate(blocks):
        q = p if i == 0 else 0
        while q + step <= len(d):
            data += d[q + 1:q + 1 + size]
            q += step
    fmt = struct.pack("<HHIIHHHHI", 0xFFFE, ch, rate, rate * size // samples, size, 0, 34, samples, 3 if ch == 2 else 4)
    fmt += bytes.fromhex("d242e147ba368d4d88fc61654f8c836c") + struct.pack("<I", 1) + raw + bytes(4)
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"fact" + struct.pack("<4I", 12, n, 0, 0) + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


_CRC = []
for _i in range(256):
    _v = _i << 24
    for _ in range(8):
        _v = (_v << 1 ^ (0x04C11DB7 if _v & 0x80000000 else 0)) & 0xFFFFFFFF
    _CRC.append(_v)


def _page(number, kind, position, packets) -> bytes:
    sizes = b"".join(b"\xff" * (len(x) // 255) + bytes([len(x) % 255]) for x in packets)
    out = bytearray(struct.pack("<4sBBqIIIB", b"OggS", 0, kind, position, 1, number, 0, len(sizes)) + sizes + b"".join(packets))
    crc = 0
    for x in out:
        crc = (crc << 8 & 0xFFFFFFFF) ^ _CRC[crc >> 24 ^ x]
    struct.pack_into("<I", out, 22, crc)
    return bytes(out)


def _length(packet) -> int:
    """Samples in a packet, at 48000 a second."""
    kind, c = packet[0] >> 3, packet[0] & 3
    one = (480, 960, 1920, 2880)[kind & 3] if kind < 12 else (480, 960)[kind & 1] if kind < 16 else 120 << (kind & 3)
    return one * (1 if c == 0 else 2 if c < 3 else packet[1] & 63)


def _ogg(blocks, ch, coupled, n) -> bytes:
    lead = max(0, _length(blocks[0][1]) - blocks[0][0])     # the first samples are only there for the decoder
    plain = ch == 1 or ch == 2 and coupled
    head = b"OpusHead" + struct.pack("<BBHIhB", 1, ch, lead, 48000, 0, 0 if plain else 255)
    if not plain:
        head += bytes([ch - coupled, coupled, *range(ch)])
    out, at = [_page(0, 2, 0, [head]), _page(1, 0, 0, [b"OpusTags" + struct.pack("<I4sI", 4, b"game", 0)])], 0
    for i, (_, packet) in enumerate(blocks):
        at += _length(packet)
        last = i == len(blocks) - 1
        out.append(_page(i + 2, 4 if last else 0, min(at, n + lead) if last else at, [packet]))
    return b"".join(out)
