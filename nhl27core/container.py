"""NHL 27 (PPSA34063) save container: INDEX/DATA virtual files, LZ4 frames, the inner chunk store.

Layout:
  INDEX  entries {char name[32]; u64 extent_count; u64 total; extent_count x {u64 start, end, junk0, junk1}}
  DATA   the virtual files; each = u64 payload_len + u64 timestamp (ns) + payload
  main slot file payload = 0x01 + LZ4 frame + u32 decoded size -> chunk store
  chunk store = chunk data | count x {u32 id, start, stored_size, raw_size} | u16 count
  stored chunk = 0x01 + LZ4 frame (raw_size != 0), 0x00 + raw bytes (flag0) or raw bytes (raw_size == 0)
"""
from __future__ import annotations

import ctypes
import ctypes.util
import struct
import shutil
import subprocess
import zlib
from dataclasses import dataclass
from pathlib import Path

LZ4_MAGIC = 0x184D2204
LZ4_MAGIC_BYTES = b"\x04\x22\x4d\x18"

# ---------------------------------------------------------------- xxh32
_P1, _P2, _P3, _P4, _P5 = 2654435761, 2246822519, 3266489917, 668265263, 374761393
_M32 = 0xFFFFFFFF


def _rotl(x, r):
    return ((x << r) | (x >> (32 - r))) & _M32


def xxh32(data: bytes, seed: int = 0) -> int:
    n = len(data)
    i = 0
    if n >= 16:
        v1 = (seed + _P1 + _P2) & _M32
        v2 = (seed + _P2) & _M32
        v3 = seed & _M32
        v4 = (seed - _P1) & _M32
        lim = n - 16
        unpack = struct.unpack_from
        while i <= lim:
            a, b, c, d = unpack("<4I", data, i)
            v1 = (_rotl((v1 + a * _P2) & _M32, 13) * _P1) & _M32
            v2 = (_rotl((v2 + b * _P2) & _M32, 13) * _P1) & _M32
            v3 = (_rotl((v3 + c * _P2) & _M32, 13) * _P1) & _M32
            v4 = (_rotl((v4 + d * _P2) & _M32, 13) * _P1) & _M32
            i += 16
        h = (_rotl(v1, 1) + _rotl(v2, 7) + _rotl(v3, 12) + _rotl(v4, 18)) & _M32
    else:
        h = (seed + _P5) & _M32
    h = (h + n) & _M32
    while i + 4 <= n:
        (k,) = struct.unpack_from("<I", data, i)
        h = (_rotl((h + k * _P3) & _M32, 17) * _P4) & _M32
        i += 4
    while i < n:
        h = (_rotl((h + data[i] * _P5) & _M32, 11) * _P1) & _M32
        i += 1
    h ^= h >> 15
    h = (h * _P2) & _M32
    h ^= h >> 13
    h = (h * _P3) & _M32
    h ^= h >> 16
    return h


# ---------------------------------------------------------------- LZ4 (decoder in Python, encoder = lz4 CLI)
def _lz4_block_decompress(src: bytes, out: bytearray) -> None:
    i, n = 0, len(src)
    while i < n:
        token = src[i]
        i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out += src[i:i + lit]
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        ml = token & 15
        if ml == 15:
            while True:
                b = src[i]
                i += 1
                ml += b
                if b != 255:
                    break
        ml += 4
        start = len(out) - off
        if off <= 0 or start < 0:
            raise ValueError("bad lz4 offset")
        if off >= ml:
            out += out[start:start + ml]
        else:
            for k in range(ml):
                out.append(out[start + k])


def lz4_frame_decompress(buf: bytes, pos: int = 0, verify: bool = True, first: int | None = None):
    """Returns (data, end_pos). Raises ValueError on a bad frame or checksum. first = only that many bytes, unchecked."""
    (magic,) = struct.unpack_from("<I", buf, pos)
    if magic != LZ4_MAGIC:
        raise ValueError(f"no lz4 frame at {pos:#x}")
    p = pos + 4
    flg = buf[p]
    p += 2
    block_cksum = (flg >> 4) & 1
    content_cksum = (flg >> 2) & 1
    desc_start = pos + 4
    if (flg >> 3) & 1:
        p += 8
    if flg & 1:
        p += 4
    hc = buf[p]
    p += 1
    if verify and hc != (xxh32(bytes(buf[desc_start:p - 1])) >> 8) & 0xFF:
        raise ValueError("lz4 header checksum mismatch")
    out = bytearray()
    while True:
        (bsz,) = struct.unpack_from("<I", buf, p)
        p += 4
        if bsz == 0:
            break
        raw = bsz & 0x80000000
        bsz &= 0x7FFFFFFF
        block = buf[p:p + bsz]
        p += bsz
        if block_cksum:
            p += 4
        if raw:
            out += block
        else:
            _lz4_block_decompress(block, out)
        if first is not None and len(out) >= first:
            return bytes(out[:first]), p
    if content_cksum:
        (cks,) = struct.unpack_from("<I", buf, p)
        p += 4
        if verify and xxh32(bytes(out)) != cks:
            raise ValueError("lz4 content checksum mismatch")
    return bytes(out), p


def _lz4_module(data: bytes) -> bytes | None:
    try:
        import lz4.frame as F
    except ImportError:
        return None
    return F.compress(data, compression_level=9, block_size=F.BLOCKSIZE_MAX64KB, block_linked=False,
                      content_checksum=True, store_size=False)


class _Prefs(ctypes.Structure):          # LZ4F_preferences_t
    _fields_ = [("blockSizeID", ctypes.c_int), ("blockMode", ctypes.c_int), ("contentChecksum", ctypes.c_int),
                ("frameType", ctypes.c_int), ("contentSize", ctypes.c_ulonglong), ("dictID", ctypes.c_uint),
                ("blockChecksum", ctypes.c_int), ("compressionLevel", ctypes.c_int), ("autoFlush", ctypes.c_uint),
                ("favorDecSpeed", ctypes.c_uint), ("reserved", ctypes.c_uint * 3)]


def _lz4_library(data: bytes) -> bytes | None:
    name = ctypes.util.find_library("lz4")
    if not name:
        return None
    lib = ctypes.CDLL(name)
    lib.LZ4F_compressFrameBound.restype = lib.LZ4F_compressFrame.restype = ctypes.c_size_t
    lib.LZ4F_compressFrameBound.argtypes = [ctypes.c_size_t, ctypes.POINTER(_Prefs)]
    lib.LZ4F_compressFrame.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(_Prefs)]
    prefs = _Prefs(blockSizeID=4, blockMode=1, contentChecksum=1, compressionLevel=9)      # 64 KB, independent
    size = lib.LZ4F_compressFrameBound(len(data), ctypes.byref(prefs))
    out = ctypes.create_string_buffer(size)
    n = lib.LZ4F_compressFrame(out, size, bytes(data), len(data), ctypes.byref(prefs))
    if lib.LZ4F_isError(ctypes.c_size_t(n)):
        raise RuntimeError("LZ4 could not pack the save")
    return out.raw[:n]


def _lz4_command(data: bytes) -> bytes | None:
    if not shutil.which("lz4"):
        return None
    return subprocess.run(["lz4", "-9", "-B4", "-c", "-q", "-z", "-"], input=data, capture_output=True, check=True).stdout


def lz4_compress(data: bytes) -> bytes:
    """LZ4 frame like the game's: lz4 -9, 64 KB independent blocks, content checksum (FLG 0x64, BD 0x40).
    The game loads what this writes; every encoder below is the same LZ4 library and gives the same bytes."""
    for encode in (_lz4_module, _lz4_library, _lz4_command):
        frame = encode(data)
        if frame is not None:
            break
    else:
        raise RuntimeError("LZ4 was not found: install the Python package lz4")
    if not (frame[:4] == LZ4_MAGIC_BYTES and frame[4] == 0x64 and frame[5] == 0x40):
        raise RuntimeError(f"unexpected lz4 frame header {frame[:7].hex()}")
    return frame


# ---------------------------------------------------------------- CRC-32/MPEG-2 (TDB checksums)
_REV8 = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))


def crc_mpeg2(data: bytes) -> int:
    v = zlib.crc32(bytes(data).translate(_REV8), 0) ^ 0xFFFFFFFF
    return int(f"{v:032b}"[::-1], 2)


# ---------------------------------------------------------------- INDEX / DATA
def parse_index(raw: bytes):
    entries = []
    p = 0
    while p + 48 <= len(raw):
        name = raw[p:p + 32].split(b"\0")[0].decode("ascii", "replace")
        count, total = struct.unpack_from("<QQ", raw, p + 32)
        p += 48
        extents = []
        for _ in range(count):
            extents.append(struct.unpack_from("<QQQQ", raw, p))
            p += 32
        entries.append({"name": name, "total": total, "extents": extents})
    return entries


def read_vfile(data: bytes, entry) -> bytes:
    return b"".join(data[s:e] for s, e, _, _ in entry["extents"])


def read_chunks(dec: bytes, verify: bool = True):
    """Chunk store -> list of dicts {index, id, start, stored, raw, body, mode}."""
    (count,) = struct.unpack_from("<H", dec, len(dec) - 2)
    dir_start = len(dec) - 2 - 16 * count
    chunks = []
    for k in range(count):
        cid, start, ssz, rsz = struct.unpack_from("<4I", dec, dir_start + 16 * k)
        blob = dec[start:start + ssz]
        if rsz and blob[0] == 1 and blob[1:5] == LZ4_MAGIC_BYTES:
            body, end = lz4_frame_decompress(blob, 1, verify)
            if end != len(blob) or len(body) != rsz:
                raise ValueError(f"chunk {k} {cid:#x}: frame size mismatch")
            mode = "lz4"
        elif rsz and blob[0] == 0:
            body, mode = blob[1:], "flag0"
            if len(body) != rsz:
                raise ValueError(f"chunk {k} {cid:#x}: size mismatch")
        elif rsz == 0:
            body, mode = blob, "raw"
        else:
            raise ValueError(f"chunk {k} {cid:#x}: unexpected stored header {blob[:8].hex()}")
        chunks.append({"index": k, "id": cid, "start": start, "stored": ssz, "raw": rsz, "body": body,
                       "mode": mode})
    return chunks, dir_start


def build_chunk_store(dec: bytes, chunks, replaced: dict) -> bytes:
    """Re-assemble a chunk store. `replaced` maps chunk index -> new body (stored like the old one);
    every other chunk's stored bytes are copied verbatim. With nothing replaced the result equals `dec`
    whenever the original layout follows the game's rules (raw chunks 4-byte aligned)."""
    store, dirent = bytearray(), []
    for c in chunks:
        if c["mode"] == "raw":          # the game starts uncompressed chunks on a 4-byte boundary
            store += b"\0" * (-len(store) % 4)
        start = len(store)
        if c["index"] in replaced:
            body = replaced[c["index"]]
            stored = {"lz4": lambda: b"\x01" + lz4_compress(body), "flag0": lambda: b"\0" + body, "raw": lambda: body}[c["mode"]]()
        else:
            stored = dec[c["start"]:c["start"] + c["stored"]]
        store += stored
        dirent.append(struct.pack("<4I", c["id"], start, len(stored),
                                  len(replaced[c["index"]]) if c["index"] in replaced and c["mode"] != "raw" else c["raw"]))
    store += b"\0" * (-len(store) % 4)          # the directory too (Be a Pro saves end on a compressed chunk)
    store += b"".join(dirent) + struct.pack("<H", len(chunks))
    return bytes(store)


@dataclass
class SlotData:
    """A slot folder decoded down to the main file's payload."""
    slot: Path
    data: bytes             # DATA
    index_raw: bytes        # INDEX
    idx: list               # parsed INDEX
    main: dict              # INDEX entry of the main file (named after the slot)
    ts: int                 # main file timestamp (ns)
    main_vfile: bytes       # the main virtual file as stored
    dec: bytes              # decoded main payload (chunk store or TDB)

    def vfile(self, name: str) -> bytes | None:
        e = next((e for e in self.idx if e["name"] == name), None)
        return read_vfile(self.data, e) if e else None


def read_slot(slot: Path) -> SlotData:
    slot = Path(slot)
    data = (slot / "DATA").read_bytes()
    index_raw = (slot / "INDEX").read_bytes()
    idx = parse_index(index_raw)
    mains = [e for e in idx if not e["name"].startswith("__")]
    if len(mains) != 1:
        raise ValueError(f"{slot}: expected one main file, found {[e['name'] for e in mains]}")
    main = mains[0]
    if main["name"] != slot.name:
        raise ValueError(f"{slot}: main file {main['name']!r} is not named after the slot")
    for e in idx:
        if any(end > len(data) or start > end for start, end, _, _ in e["extents"]):
            raise ValueError(f"{slot}: INDEX entry {e['name']} points outside DATA")
        if sum(end - start for start, end, _, _ in e["extents"]) != e["total"]:
            raise ValueError(f"{slot}: INDEX entry {e['name']} size mismatch")
    vf = read_vfile(data, main)
    plen, ts = struct.unpack_from("<QQ", vf, 0)
    payload = vf[16:16 + plen]
    if payload[:1] != b"\x01":
        raise ValueError(f"{slot}: main payload flag {payload[:1].hex()}")
    dec, end = lz4_frame_decompress(payload, 1)
    if struct.unpack_from("<I", payload, end)[0] != len(dec):
        raise ValueError(f"{slot}: decoded size trailer mismatch")
    return SlotData(slot, data, index_raw, idx, main, ts, vf, dec)


def peek(slot: Path, n: int = 2) -> bytes:
    """The first bytes of a slot's decoded main file, without decoding all of it."""
    slot = Path(slot)
    entry = next((e for e in parse_index((slot / "INDEX").read_bytes()) if e["name"] == slot.name), None)
    payload = read_vfile((slot / "DATA").read_bytes(), entry)[16:] if entry else b""
    return lz4_frame_decompress(payload, 1, first=n)[0] if payload[:1] == b"\x01" else payload[:n]


def read_param(slot: Path) -> dict:
    """sce_sys/param.bin: title [0:128], subtitle [128:256], detail [256:1280] (franchise: the in-game date)."""
    b = (Path(slot) / "sce_sys" / "param.bin").read_bytes()

    def s(a, z):
        return b[a:z].split(b"\0")[0].decode("utf-8", "replace")
    return {"title": s(0, 128), "subtitle": s(128, 256), "detail": s(256, 1280)}


def slot_quota(slot: Path) -> int:
    """Bytes allowed for DATA (sce_sys/blocks.bin u32 count x 32 KiB)."""
    return struct.unpack_from("<I", (Path(slot) / "sce_sys" / "blocks.bin").read_bytes(), 0)[0] * 32768


def write_slot(src: SlotData, out: Path, dec_new: bytes, title: str | None, roster: bool) -> None:
    """Write a slot folder `out` (must not exist): the main file (named after `out`) re-encoded from dec_new,
    every other virtual file copied, one extent each (a layout proven in-game).
    title None keeps param.bin as it is (in-place update); otherwise the title is set like the game does."""
    out = Path(out)
    if dec_new == src.dec and out.name == src.slot.name:
        main_blob = src.main_vfile                              # unchanged: keep the game's own bytes
    else:
        payload = b"\x01" + lz4_compress(dec_new) + struct.pack("<I", len(dec_new))
        main_blob = struct.pack("<QQ", len(payload), src.ts) + payload
    new_data, index = bytearray(), bytearray()
    for e in src.idx:
        if e is src.main:
            name, blob = out.name, main_blob
        else:
            name, blob = e["name"], read_vfile(src.data, e)
        s = len(new_data)
        new_data += blob
        index += name.encode().ljust(32, b"\0") + struct.pack("<QQ", 1, len(blob))
        index += struct.pack("<QQQQ", s, s + len(blob), 0, 0)
    quota = slot_quota(src.slot)
    if len(new_data) >= quota:
        raise ValueError(f"the new DATA ({len(new_data):,} B) does not fit the slot quota ({quota:,} B)")
    out.mkdir(parents=False)
    (out / "DATA").write_bytes(new_data)
    (out / "INDEX").write_bytes(index)
    (out / "NAME").write_bytes(out.name.encode())
    (out / "sce_sys").mkdir()
    (out / "sce_sys" / "blocks.bin").write_bytes((src.slot / "sce_sys" / "blocks.bin").read_bytes())
    param = bytearray((src.slot / "sce_sys" / "param.bin").read_bytes())
    if title is not None:
        old_title = bytes(param[:128]).split(b"\0")[0]
        if len(title.encode()) >= 128:
            raise ValueError("title too long")
        param[0:128] = title.encode().ljust(128, b"\0")
        if roster and bytes(param[128:256]).split(b"\0")[0] == old_title:   # rosters repeat the title
            param[128:256] = title.encode().ljust(128, b"\0")
    (out / "sce_sys" / "param.bin").write_bytes(param)
