"""Decoders for the data files: tuning tables (.brk), text (.db with Huffman strings), field names (meta XML)."""
from __future__ import annotations

import struct
import xml.etree.ElementTree as ET

from ..tdb import TDB


def _word(w):
    out = []
    for sh in (26, 20, 14, 8, 2):
        c = (w >> sh) & 0x3F
        out.append("\0" if c == 0 else "_" if c == 0x3F else chr(0x40 + c) if c <= 26 else
                   chr(0x61 + c - 27) if c <= 52 else chr(0x30 + c - 53))
    return "".join(out)


def _name(words):
    return "".join(map(_word, words)).split("\0")[0].rstrip("_")


class Table:
    """One tuning table: `cells[row][column]` = list of numbers as stored, `s16(row)` = column 0 read as signed."""
    __slots__ = ("index", "name", "columns", "rows", "offsets", "data", "width", "signed")

    def __init__(self, **k):
        for a in self.__slots__:
            setattr(self, a, k[a])

    @property
    def cells(self):
        n = max(1, len(self.columns))
        starts = sorted(set(self.offsets))
        after = dict(zip(starts, starts[1:] + [len(self.data)]))
        seg = [self.data[o:after[o]] for o in self.offsets]
        return [seg[r * n:r * n + n] for r in range(self.rows)]

    def spans(self):
        """Rows cut at the next offset (an empty row stays empty)."""
        o = self.offsets + [len(self.data)]
        return [self.data[o[r]:o[r + 1]] for r in range(self.rows)]


def s16(row):
    return [v - 65536 if v > 32767 else v for v in row]


def read_brk(b: bytes) -> list[Table]:
    if b[0] != 3:
        raise ValueError(f"unknown table file version {b[0]}")
    kind, count, p = b[2], struct.unpack_from("<h", b, 3)[0], 5
    out = []
    for _ in range(count):
        cols = []
        if kind in (1, 2):
            index = b[p]
            p += 1
            if kind == 2:
                p += 1
                if b[p - 1] == 2:
                    n = struct.unpack_from("<H", b, p)[0]
                    p += 2
                    cols = [_name(struct.unpack_from("<3I", b, p + 12 * i)) for i in range(n)]
                    p += 12 * n
            words = list(struct.unpack_from("<II", b, p))
            p += 8
            if words[1] & 1:
                words += struct.unpack_from("<I", b, p)
                p += 4
            dims = struct.unpack_from("<I", b, p)[0]
            p += 4
            name, rows = _name(words), dims & 0xFF
            nvals = (dims >> 8) & (0x1FFF if name == "SkaterTraitVals" else 0xFFF)
            width = 2 if words[0] & 1 else 4 if len(words) == 3 and words[2] & 1 else 1
            signed, ncol = bool(words[0] & 2), max(1, len(cols))
        else:
            index, sub, v = struct.unpack_from("<HBH", b, p)
            q = p + 5
            if sub < 3:
                rows, ninfo = v >> 3, v & 7
            else:
                rows, ninfo, q = v, b[q], q + 1
            tw, nvals = struct.unpack_from("<HH", b, q)
            q += 4 + 4 * ninfo
            ncol, signed, width = max(1, tw >> 4), bool(tw & 1), {2: 2, 4: 4}.get((tw >> 1) & 7, 1)
            if tw > 0x1F:
                cols = [_name(struct.unpack_from("<4I", b, q + 16 * i)) for i in range(ncol)]
                q += 16 * ncol
            name, p = f"k3_{index}", q
        n = rows * ncol
        offs = list(struct.unpack_from(f"<{n}H", b, p))
        p += 2 * n
        code = {1: "b", 2: "h", 4: "i"}[width]
        data = list(struct.unpack_from(f"<{nvals}{code if signed else code.upper()}", b, p))
        p += width * nvals
        out.append(Table(index=index, name=name, columns=cols, rows=rows, offsets=offs, data=data, width=width,
                         signed=signed))
    return out


def read_strings(data: bytes) -> dict[str, str]:
    """{text id: text} of a language database."""
    out = {}
    for t in TDB(data).tables:
        base = t.records_end
        recs = [struct.unpack_from("<II", t.record_bytes(i), 0) for i in range(t.cur_records)]
        if not recs:
            continue
        nodes = [data[base + 4 * i:base + 4 * i + 4] for i in range(min(map(min, recs)) // 4)]

        def text(off, prefix):
            p = base + off
            want = int.from_bytes(data[p:p + prefix], "big")
            p += prefix
            buf, bit, node = bytearray(), 0, 0
            while len(buf) < want:
                side = 2 * ((data[p + (bit >> 3)] >> (7 - (bit & 7))) & 1)
                bit += 1
                if nodes[node][side]:
                    node = nodes[node][side]
                else:
                    buf.append(nodes[node][side + 1])
                    node = 0
            return buf.decode("utf-8", "replace")

        for key, value in recs:
            out[text(key, 1)] = text(value, 2)
    return out


def read_meta(xml: bytes) -> list[tuple]:
    """(table code, field code, table name, field name, lowest value) for every field; codes as the saves store them."""
    out = []
    for t in ET.fromstring(xml).iter("table"):
        for f in t.iter("field"):
            out.append((t.get("shortname")[::-1], f.get("shortname")[::-1], t.get("name"), f.get("name"),
                        int(f.get("rangelow") or 0)))
    return out
