"""The words of the game, in its language files (loc/eng_us.db): which texts name a team, and other words for them.

A language file holds two tables of (text id, text), each followed by the texts themselves, squeezed with a code table of its own.
An entry only says where its text begins. The new words go where the patch notes of NHL 16 still lie, which no menu shows, and the
entry is pointed there: a new name may be longer than the old one, and the file keeps its size. The last four bytes of a table are the checksum of everything
from its list of fields on: with a wrong one the game crashes as it starts (2027-01-01)."""
from __future__ import annotations

import re
import struct

from ..container import crc_mpeg2
from ..tdb import TDB
from .archive import GameFiles

EMPTY = 0xFFFFFFFF                                          # where an entry without a text points
ROOM = re.compile(r"TXT_NHL16_PATCH_(3_)?NOTES(_GAMEPLAY)?")
# what an entry says about a team -> the ids it goes by; {} is the number of the team or its short name
IDS = {"name": ("NHLTeamName_{}",), "abbr": ("NHLTeamName_Abbr3_{}", "X_XLA_TEAM_{}"), "city": ("NHLCityName_{}", "CITYLINE1_{}", "TEAMLINE1_{}"),
       "nickname": ("NICKLINE2_{}", "TEAMLINE2_{}", "TXT_NICKNAME_{}", "TXT_NICKNAME_ALT_{}")}


class TextsError(ValueError):
    """Words that can't be put in; the message is for the player."""


class _Part:
    """One table of a language file."""

    def __init__(self, data, t):
        self.data, self.t, self.base = data, t, t.records_end
        self.entries = [struct.unpack_from("<II", t.record_bytes(i), 0) for i in range(t.cur_records)]
        self.nodes = [data[self.base + 4 * i:self.base + 4 * i + 4] for i in range(min(map(min, self.entries)) // 4)]
        self.codes, todo = {}, [(0, "")]
        while todo:
            node, bits = todo.pop()
            for side in (0, 1):
                after, byte = self.nodes[node][2 * side:2 * side + 2]
                if after:
                    todo.append((after, bits + str(side)))
                else:
                    self.codes[byte] = bits + str(side)
        self.ids = {self.text(key, 1)[0].lower(): i for i, (key, _) in enumerate(self.entries)}

    def text(self, at, head) -> tuple[str, int]:
        """(text, the bytes it takes)"""
        p = self.base + at
        want = int.from_bytes(self.data[p:p + head], "big")
        p, buf, bit, node = p + head, bytearray(), 0, 0
        while len(buf) < want:
            side = 2 * (self.data[p + (bit >> 3)] >> 7 - (bit & 7) & 1)
            bit += 1
            if self.nodes[node][side]:
                node = self.nodes[node][side]
            else:
                buf.append(self.nodes[node][side + 1])
                node = 0
        return buf.decode("utf-8", "replace"), head + (bit + 7) // 8

    def squeeze(self, text: str) -> bytes:
        raw = text.encode("utf-8")
        bad = "".join(c for c in text if any(b not in self.codes for b in c.encode("utf-8")) or ord(c) < 32)
        if bad:
            raise TextsError(f"the game's font table has no {bad}")
        bits = "".join(self.codes[b] for b in raw)
        bits += "0" * (-len(bits) % 8)
        return len(raw).to_bytes(2, "big") + int(bits or "0", 2).to_bytes(len(bits) // 8, "big")


def change(data: bytes, words: dict[str, str]) -> list[tuple[int, bytes]]:
    """[(place in the language file, bytes)] that give the ids of `words` their new texts. Every id must be there."""
    tables = TDB(data).tables
    ends = {t.start: min([x.start for x in tables if x.start > t.start], default=len(data)) for t in tables}
    parts, out, left = [_Part(data, t) for t in tables if t.cur_records], [], {k.lower(): v for k, v in words.items()}
    for p in parts:
        mine = {k: left.pop(k) for k in list(left) if k in p.ids}
        if not mine:
            continue
        first, end, room, before = p.t.fields_end - 16 * p.t.field_count, ends[p.t.start] - 4, [], len(out)
        if struct.unpack_from("<I", data, end)[0] != crc_mpeg2(data[first:end]):
            raise TextsError("this version of the game keeps its texts in another way: not supported")
        for k, i in p.ids.items():
            if ROOM.fullmatch(k.upper()):
                at = p.entries[i][1]
                room.append([at, at + p.text(at, 2)[1]])                    # its own entry stays, without a text
                out.append((p.t.records_start + i * p.t.rec_bytes + 4, struct.pack("<I", EMPTY)))
        placed = {}
        for k, text in mine.items():
            if text not in placed:
                b = p.squeeze(text)
                spot = next((r for r in room if r[1] - r[0] >= len(b)), None)
                if spot is None:
                    raise TextsError("too many new names: there is no room for them in the game's files")
                placed[text] = spot[0]
                out.append((p.base + spot[0], b))
                spot[0] += len(b)
            out.append((p.t.records_start + p.ids[k] * p.t.rec_bytes + 4, struct.pack("<I", placed[text])))
        out.append((end, struct.pack("<I", crc_mpeg2(apply(data, out[before:])[first:end]))))
    if left:
        raise TextsError("this version of the game has no text " + ", ".join(sorted(left)))
    return out


def apply(data: bytes, writes) -> bytes:
    out = bytearray(data)
    for at, b in writes:
        out[at:at + len(b)] = b
    return bytes(out)


def team(texts: dict[str, str], number: int, short: str, new: dict[str, str]) -> dict[str, str]:
    """{text id: new text} for a team: `new` is {"name", "abbr", "city", "nickname"} or some of them. `short` is its artabbr. An id with
    the short name is only taken when it says the same as the one with the number: clubs of other leagues share short names."""
    have, out = {k.lower(): v for k, v in texts.items()}, {}
    for what, text in new.items():
        now = {have[i.format(number).lower()] for i in IDS[what] if i.format(number).lower() in have}
        for i in IDS[what]:
            for by in (number, short):
                k = i.format(by).lower()
                if k in have and (by == number or have[k] in now):
                    out[k] = text
    return out


def plan(g: GameFiles, words: dict[str, str], language="eng_us") -> tuple[list[tuple[str, int, bytes]], str, bytes]:
    """(what to write: [(archive, offset, bytes)], the file, as the game will read it)."""
    from .scorebug import _pieces
    name = g.find(f"loc/{language}.db")
    guid, start, _ = g._files[name]
    data = g.read(name)
    writes = change(data, words)
    return [x for at, b in writes for x in _pieces(g, guid, start + at, b)], name, apply(data, writes)
