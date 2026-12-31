"""The game's runtime DB ("PersistentStorageObj": free agents, contract offers, negotiations, organization details ...),
stored as the SECOND section of the player chunk 0xA086F262. Read-only
(Deserialize 0x0686D540):
[u32 section len][u32 L] then for n = 2..12 u32 words per record: [u32 count][count records x n u32], then a trailer.
Record word 0 = key (bits 0-19) | sub (bits 20-22) | type (bits 23-31); an empty slot is 0xFFFFFFFF. A field id is
bitpos x 100 + width, bits counted from the MSB of each u32 (0x06879FF0).

team_status(): record type 9 ORGANIZATION_DETAILS, key = club 0-31, field 3802 (bits 38-39) = the team status the game
last wrote (0x03AA1660): 0 rebuild, 1 hopeful, 2 contend, 3 champ. VERIFIED location (reproduced for 382 of 384
regular-season club statuses); read by pick values, FA offer scoring, morale and job score.
In the offseason (Jun-Sep) it can be stale until games start."""
from __future__ import annotations

import struct

from .franchise import FranchiseSave

ORGANIZATION_DETAILS = 9
STATUS_FIELD = 3802
STATUS = ("rebuild", "hopeful", "contend", "champ")


def records(fs: FranchiseSave) -> list[tuple[int, ...]]:
    """Every non-empty record (as u32 words) of the runtime DB, cached on the save."""
    cached = getattr(fs, "_rtdb", None)
    if cached is not None:
        return cached
    b = bytes(fs.orig_body)
    s = b[4 + struct.unpack_from("<I", b, 0)[0]:]
    out = []
    p = 8
    for n in range(2, 13):
        k = struct.unpack_from("<I", s, p)[0]
        p += 4
        for _ in range(k):
            w = struct.unpack_from(f"<{n}I", s, p)
            p += 4 * n
            if w[0] != 0xFFFFFFFF:
                out.append(w)
    fs._rtdb = out
    return out


def header(w0: int) -> tuple[int, int, int]:
    """(type, sub, key)"""
    return w0 >> 23, (w0 >> 20) & 7, w0 & 0xFFFFF


def field(w, fid: int) -> int:
    bit, width = divmod(fid, 100)
    v = 0
    for i in range(width):
        b = bit + i
        v = (v << 1) | ((w[b // 32] >> (31 - b % 32)) & 1)
    return v


def team_status(fs: FranchiseSave) -> dict[int, int]:
    """club row -> stored team status 0-3 (empty when the save has no such records)."""
    cached = getattr(fs, "_team_status", None)
    if cached is not None:
        return cached
    out = {}
    try:
        for w in records(fs):
            t, _, key = header(w[0])
            if t == ORGANIZATION_DETAILS:
                out[key] = field(w, STATUS_FIELD)
    except (struct.error, IndexError):
        out = {}
    fs._team_status = out
    return out
