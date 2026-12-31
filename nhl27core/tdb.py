"""EA 'DB' (TDB) database inside NHL 27 saves.

  header (24 B): 'DB' u16 0x0800 | u32 0 | u32 db_size | u32 0 | u32 table_count | u32 crc
  table index: table_count x {char name[4] (stored reversed), u32 offset} | u32 crc
  table: 36-byte header (u32 flags, rec_bytes, rec_bits-1, 0; u16 max, cur; u32; u8 fields, indexes; u16; u32;
         u32 crc), field defs {u32 type, bit, char name[4], bits}, max x record (LSB-first bit-packed),
         index defs, u32 crc over field defs + records (+ index defs)
  CRC-32/MPEG-2 everywhere: header crc = crc(hdr[0:20]), index crc, table header crc = crc(table hdr[0:32]).
"""
from __future__ import annotations

import struct

from .container import crc_mpeg2


def _name4(b: bytes) -> str:
    return b[::-1].decode("latin-1")


class Table:
    def __init__(self, db: "TDB", name: str, off: int):
        d = db.data
        self.db, self.name, self.offset = db, name, off
        t = db.base + off
        self.start = t
        (self.flags, self.rec_bytes, self.rec_bits_m1, _, self.max_records, self.cur_records, _,
         self.field_count, self.index_count, _, _, self.crc) = struct.unpack_from("<IIIIHHIBBHII", d, t)
        self.fields = []
        p = t + 36
        for _ in range(self.field_count):
            ft, bo, fn, bits = struct.unpack_from("<II4sI", d, p)
            self.fields.append({"type": ft, "bit": bo, "name": _name4(fn), "bits": bits})
            p += 16
        self.f = {x["name"]: x for x in self.fields}
        self.fields_end = p
        self.records_start = p
        self.records_end = p + self.max_records * self.rec_bytes
        # index defs follow the records: per index 4-byte name, u8 key count, 3 bytes, 8 bytes per key field;
        # the data CRC sits right after them (= records_end when index_count == 0). Franchise saves index rgQY (2),
        # PjQY, kPYO (1) and kxPF (2); roster files index nothing (checked on 70/70 franchise saves).
        q = self.records_end
        self.index_defs = []
        for _ in range(self.index_count):
            kc = d[q + 4]
            self.index_defs.append(bytes(d[q:q + 8 + 8 * kc]))
            q += 8 + 8 * kc
        self.data_crc_off = q

    def record_bytes(self, i: int) -> bytes:
        s = self.records_start + i * self.rec_bytes
        return self.db.data[s:s + self.rec_bytes]

    def get(self, i: int, f):
        if isinstance(f, str):
            f = self.f[f]
        rec = self.record_bytes(i)
        if f["type"] == 0:
            raw = rec[f["bit"] // 8:(f["bit"] + f["bits"]) // 8]
            return raw.split(b"\0")[0].decode("latin-1")
        v = (int.from_bytes(rec, "little") >> f["bit"]) & ((1 << f["bits"]) - 1)
        if f["type"] == 2 and v & (1 << (f["bits"] - 1)):
            v -= 1 << f["bits"]
        return v

    def text(self, i: int, f) -> str:
        """String field decoded as UTF-8 (the game stores UTF-8 bytes)."""
        return self.get(i, f).encode("latin-1").decode("utf-8", "replace")


class TDB:
    def __init__(self, data: bytes):
        self.data = data
        magic, self.version, _, self.size, _, self.table_count, self.crc = struct.unpack_from("<2sHIIIII", data, 0)
        if magic != b"DB":
            raise ValueError("not a TDB database")
        self.index = []
        p = 24
        for _ in range(self.table_count):
            self.index.append((_name4(data[p:p + 4]), struct.unpack_from("<I", data, p + 4)[0]))
            p += 8
        self.index_end = p
        self.base = p + 4
        self.tables = [Table(self, nm, off) for nm, off in self.index]
        self._by_name = {t.name: t for t in self.tables}

    def table(self, name: str) -> Table:
        return self._by_name[name]

    def has(self, name: str) -> bool:
        return name in self._by_name


def crc_slots(dec: bytes):
    """[(offset, expected crc)] for every CRC in the database."""
    db = TDB(dec)
    out = [(20, crc_mpeg2(dec[0:20])), (db.index_end, crc_mpeg2(dec[24:db.index_end]))]
    for t in db.tables:
        out.append((t.start + 32, crc_mpeg2(dec[t.start:t.start + 32])))
        out.append((t.data_crc_off, crc_mpeg2(dec[t.fields_end - 16 * t.field_count:t.data_crc_off])))
    return out


def crcs_ok(dec: bytes) -> bool:
    return all(struct.unpack_from("<I", dec, o)[0] == v for o, v in crc_slots(dec))


def fix_crcs(buf: bytearray) -> None:
    for o, v in crc_slots(bytes(buf)):
        struct.pack_into("<I", buf, o, v)


def set_bits(buf: bytearray, start: int, nbytes: int, bit: int, n: int, value: int) -> None:
    v = int.from_bytes(buf[start:start + nbytes], "little")
    mask = ((1 << n) - 1) << bit
    v = (v & ~mask) | ((value << bit) & mask)
    buf[start:start + nbytes] = v.to_bytes(nbytes, "little")
