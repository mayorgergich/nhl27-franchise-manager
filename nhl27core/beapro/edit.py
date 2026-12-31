"""Edits of the pro in a BeAPro slot: ratings (through their EXP), points, energy, X-Factors and trait nodes.

Never position, build, handedness, archetype or the ratings he started with: only what develops in a career. Works on the decoded
chunks in memory; folder.py does the writing (backup, build next to it, read back, swap).

An edit is a plain dict, every part optional:
  {"ratings": {attr index 1..25: rating}, "points": {"tp" | "xfp" | "energy": n}, "xfactors": [[id, tier], ...] (all he should
   own), "nodes": [trait nodes to add, their EXP included, no trait points taken]}"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from .. import ratings as R
from ..container import build_chunk_store, write_slot
from ..franchise import COMP, LIVE_MAPS, FranchiseSave
from . import traits, xp
from .data import ATTRS, CODES, NO_XFACTOR, SHORT, needs
from .save import KEYS, LOGIC, STATE, TYPE_KEY, _pro

PLAYERS = 0xA086F262
SKATER, TYPE = 964, 0x1DF
EXP, GAINED, TOTAL, LASTOVR, SNAP, PROG = 0x17A8, 0x18EC, 0x1960, 0x1978, 0x182C, 0x1846
TP, NODES = 0x197C, 0x1980
OVR = (0x1C3, 0x212)
XF_IDS, XF_TIERS = 0x2E8, 0x2F4                                  # three slots each in a skater's record
CAP = 55_000
LIMITS = {"tp": 99, "xfp": 99, "energy": 12}
PHYSICAL = (1, 3, 9, 10, 21, 23)                                 # their EXP goes up and down with Health


class EditError(ValueError):
    """An edit that cannot be made; nothing was changed."""


def split(state: bytes) -> tuple[list[bytes], bytes]:
    """The points store: u32 length of the block section, nine blocks (u32 length + content), then the season totals."""
    end, at, parts = 4 + struct.unpack_from("<I", state)[0], 4, []
    while at < end:
        n = struct.unpack_from("<I", state, at)[0]
        parts.append(state[at + 4:at + 4 + n])
        at += 4 + n
    if at != end or len(parts) != 9:
        raise EditError("unknown layout of the points store")
    return parts, state[end:]


@dataclass
class Pro:
    """The parts of a slot an edit reads and writes."""
    logic: bytearray
    players: bytearray
    state: bytes
    off: int
    key: int

    @property
    def rec(self) -> bytes:
        return bytes(self.players[self.off:self.off + SKATER])

    def exp(self, a: int) -> int:
        return struct.unpack_from("<I", self.logic, EXP + 4 * a)[0]

    def store(self) -> dict[int, int]:
        b = split(self.state)[0][0]
        return dict(struct.unpack_from("<Ii", b, 8 + 8 * i) for i in range(struct.unpack_from("<Q", b)[0]))

    def equipped(self) -> list[tuple[int, int]]:
        """(id, tier) in his three slots; one whose tier asks for more than his ratings is owned, but in no slot"""
        ids, tiers = (struct.unpack_from("<3i", self.rec, o) for o in (XF_IDS, XF_TIERS))
        return [x for x in zip(ids, tiers) if x[0] >= 0]

    def xfactors(self) -> list[tuple[int, int, int, int]]:
        """(new flag, active, id, tier) of each owned one"""
        b = split(self.state)[0][1]
        return [tuple(b[8 + 4 * i:12 + 4 * i]) for i in range(struct.unpack_from("<Q", b)[0])]


def _live() -> dict[str, int]:
    return {c: o for m in LIVE_MAPS["skater"] for o, c in m.items()}


def open_pro(fs: FranchiseSave) -> Pro:
    ch = {c["id"]: c["body"] for c in fs.chunks}
    if any(c not in ch for c in (LOGIC, STATE, PLAYERS)):
        raise EditError("not a Be a Pro save this app knows")
    p = _pro(fs, struct.unpack_from("<I", ch[LOGIC])[0])
    if p.kind == "goalie":
        raise EditError("goalies cannot be edited yet")
    logic, players = bytearray(ch[LOGIC]), bytearray(ch[PLAYERS])
    pro = Pro(logic, players, ch[STATE], p.off, TYPE_KEY["skater"][players[p.off + TYPE]])
    bad = problems(pro)
    if bad:
        raise EditError(bad[0])
    return pro


def problems(pro: Pro) -> list[str]:
    """The save's own rules, true for all 25 ratings of every known save: rating = curve(EXP), overall = formula(ratings), every
    equipped X-Factor is owned. A save that breaks one is not edited: something in it is unknown."""
    rec, live, out = pro.rec, _live(), []
    for a in range(1, 26):
        if rec[live[CODES[a]]] != xp.rating(pro.key, a, pro.exp(a)):
            out.append(f"{ATTRS[a]} does not match its EXP")
    got = R.compute("skater", rec[TYPE], {c: rec[o] for c, o in live.items()})
    if any(rec[o] != got["FLFh"] for o in OVR) or any(rec[o] != got[c] for o, c in COMP["skater"].items()):
        out.append("the overall does not match the ratings")
    if not set(pro.equipped()) <= {(x[2], x[3]) for x in pro.xfactors()}:
        out.append("an equipped X-Factor is not owned")
    return out


# ---------------------------------------------------------------- the single edits
def _set_exp(pro: Pro, targets: dict[int, int]) -> None:
    lg, live = pro.logic, _live()
    for a, e in targets.items():
        d = e - pro.exp(a)
        struct.pack_into("<I", lg, EXP + 4 * a, e)
        struct.pack_into("<i", lg, GAINED + 4 * a, struct.unpack_from("<i", lg, GAINED + 4 * a)[0] + d)
        struct.pack_into("<i", lg, TOTAL, struct.unpack_from("<i", lg, TOTAL)[0] + d)
        r = xp.rating(pro.key, a, e)
        pro.players[pro.off + live[CODES[a]]] = lg[SNAP + a] = r
        lg[PROG + a] = xp.progress(pro.key, a, e)
    rec = pro.rec
    got = R.compute("skater", rec[TYPE], {c: rec[o] for c, o in live.items()})
    for o in OVR:
        pro.players[pro.off + o] = got["FLFh"]
    for o, c in COMP["skater"].items():
        pro.players[pro.off + o] = got[c]
    lg[SNAP] = got["FLFh"]
    lg[LASTOVR] = max(lg[LASTOVR], got["FLFh"])


def top_rating(key: int, a: int) -> int:
    return xp.rating(key, a, CAP)


def exp_for(key: int, a: int, rating: int) -> int:
    """The least EXP that gives this rating."""
    return max(0, xp.exp_range(key, a, rating)[0])


def _set_ratings(pro: Pro, want: dict) -> None:
    health, targets = pro.store().get(KEYS["health"]), {}
    for a, r in want.items():
        a = int(a)
        if not 1 <= a <= 25 or not isinstance(r, int):
            raise EditError(f"no such rating: {a}")
        lo, hi = xp.rating(pro.key, a, 0), top_rating(pro.key, a)
        if not lo <= r <= hi:
            raise EditError(f"{SHORT[ATTRS[a]]}: {lo} to {hi} for this archetype")
        if r == xp.rating(pro.key, a, pro.exp(a)):
            continue
        if a in PHYSICAL and health != 100:
            raise EditError(f"{SHORT[ATTRS[a]]} can only be edited at 100% Health")
        targets[a] = exp_for(pro.key, a, r)
    if targets:
        _set_exp(pro, targets)


def _add_nodes(pro: Pro, nodes) -> None:
    tree, exp = traits.tree(False), {}
    for n in dict.fromkeys(nodes):
        if n not in tree:
            raise EditError(f"no trait node {n}")
        bit = ((n - 20001) // 100) * 20 + (n - 20001) % 100
        if pro.logic[NODES + bit // 8] >> (bit % 8) & 1:
            raise EditError(f"{traits.label(tree[n])} is owned already")
        pro.logic[NODES + bit // 8] |= 1 << (bit % 8)
        for a, e in node_exp(tree[n]).items():
            exp[a] = exp.get(a, 0) + e
    if exp:
        _set_exp(pro, {a: min(CAP, pro.exp(a) + e) for a, e in exp.items()})


def node_exp(nd: dict) -> dict[int, int]:
    return {ATTRS.index(a["attr"]): a["exp"] for a in nd["attrs"]}


def _state_with(state: bytes, index: int, block: bytes) -> bytes:
    """The chunk with block `index` exchanged, both lengths put right."""
    parts, tail = split(state)
    parts[index] = block
    new = b"".join(struct.pack("<I", len(b)) + b for b in parts)
    return struct.pack("<I", len(new)) + new + tail


def _set_points(pro: Pro, want: dict) -> None:
    for k, n in want.items():
        if k not in LIMITS or not isinstance(n, int) or not 0 <= n <= LIMITS[k]:
            raise EditError(f"{k}: 0 to {LIMITS.get(k, 0)}")
        if k == "tp":
            struct.pack_into("<H", pro.logic, TP, n)
            continue
        b = bytearray(split(pro.state)[0][0])
        at = next((8 + 8 * i for i in range(struct.unpack_from("<Q", b)[0]) if struct.unpack_from("<I", b, 8 + 8 * i)[0] == KEYS[k]), None)
        if at is None:
            raise EditError(f"this save has no {k} yet")
        struct.pack_into("<i", b, at + 4, n)
        pro.state = _state_with(pro.state, 0, bytes(b))


def _set_xfactors(pro: Pro, want) -> None:
    """All he should own; the first three his ratings allow go into the slots, as the game itself keeps them."""
    order = [(int(i), int(t)) for i, t in want]
    want = sorted(order)
    if len({i for i, _ in want}) != len(want):
        raise EditError("the same X-Factor twice")
    for i, t in want:
        if i not in range(26) or i in NO_XFACTOR or t not in (1, 2, 3):
            raise EditError(f"no such X-Factor: {i}, tier {t}")
    had = {x[2]: x for x in pro.xfactors()}
    rows = [had[i] if i in had and had[i][3] == t else (int(i not in had or t > had[i][3]), 1, i, t) for i, t in want]
    pro.state = _state_with(pro.state, 1, struct.pack("<Q", len(rows)) + b"".join(bytes(r) for r in rows))
    live = _live()
    use = sorted([(i, t) for i, t in order if all(pro.rec[live[CODES[ATTRS.index(a)]]] >= n for a, n in needs(i, t))][:3])
    ids, tiers = [i for i, _ in use], [t for _, t in use]
    gap = 3 - len(use)
    struct.pack_into("<3i", pro.players, pro.off + XF_IDS, *ids, *[-1] * gap)
    struct.pack_into("<3i", pro.players, pro.off + XF_TIERS, *tiers, *[0] * gap)


def change(pro: Pro, edit: dict) -> Pro:
    """All parts of an edit on `pro`: nodes first (they add EXP), then the ratings asked for."""
    unknown = set(edit) - {"ratings", "points", "xfactors", "nodes"}
    if unknown:
        raise EditError(f"unknown edit: {', '.join(sorted(unknown))}")
    _add_nodes(pro, edit.get("nodes") or ())
    _set_ratings(pro, edit.get("ratings") or {})
    _set_points(pro, edit.get("points") or {})
    if edit.get("xfactors") is not None:
        _set_xfactors(pro, edit["xfactors"])
    bad = problems(pro)
    if bad:
        raise EditError(bad[0])
    return pro


# ---------------------------------------------------------------- slots
def may_change(before: Pro) -> dict[int, set[int]]:
    """{chunk: the bytes an edit may touch}; the points store is compared block by block instead"""
    lg = [*range(EXP, EXP + 104), *range(GAINED, GAINED + 104), *range(TOTAL, TOTAL + 4), LASTOVR, *range(SNAP, SNAP + 26),
          *range(PROG, PROG + 26), TP, TP + 1, *range(NODES, NODES + 0xFC)]
    rec = [*_live().values(), *OVR, *COMP["skater"], *range(XF_IDS, XF_IDS + 12), *range(XF_TIERS, XF_TIERS + 12)]
    return {LOGIC: set(lg), PLAYERS: {before.off + o for o in rec}}


def build(src: Path, out: Path, edit: dict) -> None:
    """A slot folder `out` (must not exist, same name as src: an update keeps its title) with the edit made, then read back."""
    fs = FranchiseSave(src)
    pro = change(open_pro(fs), edit)
    new = {LOGIC: bytes(pro.logic), PLAYERS: bytes(pro.players), STATE: pro.state}
    swapped = {c["index"]: new[c["id"]] for c in fs.chunks if c["id"] in new and new[c["id"]] != c["body"]}
    dec = build_chunk_store(fs.sd.dec, fs.chunks, swapped) if swapped else fs.sd.dec
    write_slot(fs.sd, out, dec, title=None, roster=False)
    verify(src, out, edit)


def verify(src: Path, out: Path, edit: dict) -> None:
    """Read the written slot again: the edit is in it, and nothing else moved."""
    fa, fb = FranchiseSave(src), FranchiseSave(out)
    a, b = fa.sd, fb.sd
    if [c["id"] for c in fa.chunks] != [c["id"] for c in fb.chunks]:
        raise EditError("the save's parts changed their order")
    before, after, want = open_pro(fa), open_pro(fb), change(open_pro(fa), edit)
    if (want.logic, want.players, want.state) != (after.logic, after.players, after.state):
        raise EditError("the written save does not hold the edit")
    allowed = may_change(before)
    for x, y in zip(fa.chunks, fb.chunks):
        if x["body"] == y["body"]:
            continue
        if x["id"] == STATE:
            (p, tp), (q, tq) = split(x["body"]), split(y["body"])
            if p[2:] != q[2:] or tp != tq:
                raise EditError("another part of the points store changed")
        elif x["id"] not in allowed or len(x["body"]) != len(y["body"]) or \
                any(m != n and i not in allowed[x["id"]] for i, (m, n) in enumerate(zip(x["body"], y["body"]))):
            raise EditError(f"part {x['id']:#x} changed outside the edit")
    for e in a.idx:
        if e is not a.main and a.vfile(e["name"]) != b.vfile(e["name"]):
            raise EditError(f"file {e['name']} changed")
    for f in ("sce_sys/param.bin", "sce_sys/blocks.bin"):
        if (Path(src) / f).read_bytes() != (Path(out) / f).read_bytes():
            raise EditError(f"{f} changed")
