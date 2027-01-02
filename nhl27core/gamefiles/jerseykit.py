"""The game's create-a-team jerseys: what there is to choose from, the pictures they are mixed from, and a finished jersey picture in
the place of one of them.

A jersey with club picture number 1000 is built by the game while it runs (lua/components/uniform.lua): a cut, a design, letters, socks and pants, each
with colours from the roster. A design is up to five masks; the red, green and blue of a mask say how much a pixel takes of three of the 15 colours.
A mask marked as an ordinary colour picture, with pure red, green and blue as its three colours, comes out as it is: so a whole finished jersey
fits into the first mask of a design (`plan`). The same has been played with a logo on 2027-01-01.
Nothing here writes to the game; `gamefolder.make` puts what `plan` gives into a second folder."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import struct

from . import gear, jerseys, pictures
from .archive import GameFilesError, decompress, zstd

ART = 1000                                                  # the club picture number of a jersey that is built
SIZE = 2048                                                 # of a jersey picture
CUTS = {1: "rbk", 2: "adidas"}                              # number in the roster: folder
ROOT = "content/character/skater/league/custom/"
LISTS = {"designs": "uniformjerseystyles", "fonts": "uniformfontstyles", "socks": "uniformsockstyles", "pants": "uniformpantsstyles", "logos": "logos"}
MESH = "content/character/skater/player/jersey/preview/components/player_jersey_{}_static_player_jersey_brt"
PURE = (0xFF0000, 0x00FF00, 0x0000FF) + 12 * (0,)          # the colours with which a finished picture comes out as it is
SPOT = re.compile(rb'<hotspot enable="([\d.]+)" id="\d+" name="(\w+)" sx="([\d.]+)" sy="([\d.]+)" tx="([\d.]+)" ty="([\d.]+)"')


def _rows(files, name) -> list[dict]:
    raw = files.read(files.find(f"creation_zone_csv/{name}.csv"))
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    return list(csv.DictReader(io.StringIO(text)))


def options(files) -> dict:
    """{"designs": [{"cut", "id", "zones", "tie"}], "fonts", "socks", "pants": [{"id", "zones"}], "logos": [{"id", "name", "zones", "fixed"}]}.
    name: the game's own file name of the logo; fixed: a finished picture, its colours can't be changed."""
    try:
        out = {"designs": [{"cut": int(r["style"]), "id": int(r["renderassetid"]), "zones": int(r["numberofzones"]), "tie": r["hastie"] == "1"}
                           for r in _rows(files, LISTS["designs"]) if int(r["style"]) in CUTS]}
        for kind in ("fonts", "socks", "pants"):
            out[kind] = [{"id": int(r["renderassetid"]), "zones": int(r["numberofzones"])} for r in _rows(files, LISTS[kind])]
        names = jerseys.folder_names(files.ebx("globals", "customlogo_name_mapping"))
        out["logos"] = [{"id": n, "name": names[n], "zones": int(r["numberofzones"]), "fixed": r["isfixtexture"] == "1"}
                        for r in _rows(files, LISTS["logos"]) if (n := int(r["renderid"])) in names]
    except (KeyError, ValueError, StopIteration) as e:
        raise GameFilesError("the lists of the jersey editor have an unknown layout") from e
    if not all(out.values()):
        raise GameFilesError("the parts of the jersey editor were not found in this game folder")
    return out


def _bundle(files, superbundle, name) -> list[bytes] | None:
    found = [locs for n, locs in files.bundles(superbundle, name) if n == name]
    return [decompress(files._range(x), zstd()) for x in found[-1][1:]] if found else None


def _picture(files, name) -> tuple[bytes, bytes] | None:
    """(description, pixels) of the one picture of a bundle; smaller copies come first in its pixels."""
    parts = _bundle(files, "contentsb", name)
    if parts is None:
        return None
    info, data = next(d for d in parts if len(d) == 184), max(parts, key=len)
    w, h = pictures.size(info)
    return info, data[-(w * h // 2 if info[0x0C] == pictures.BC1 else w * h):]


def _folder(kind, cut, number) -> str:
    """kind: jersey, font, sock, pant; only jerseys have more than one cut."""
    cut = CUTS[cut] if kind == "jersey" else "rbk"
    return f"{ROOT}{kind}/{cut}/custom_{number}/{kind}_{cut}_custom_{number}"


def masks(files, kind, cut, number, step=0, box=None) -> list[tuple[int, int, bytes]]:
    """The masks of a part, [(width, height, RGBA)]. step: 0 = whole; else only the first pixel of every step-th block (of those in `box`)."""
    out = []
    for i in range(1, 6):
        got = _picture(files, f"{_folder(kind, cut, number)}_recolor{i}_player_team_brt")
        if got is None:
            break
        im = pictures.sparse(*got, step, box) if step else pictures.image(*got)
        if im is None:
            raise GameFilesError("a picture of the jersey editor has an unknown layout")
        out.append(im)
    if not out:
        raise GameFilesError(f"{kind} {number} was not found in this game folder")
    return out


def spots(files, cut, number) -> dict[str, tuple[float, float, float, float]]:
    """{"name", "number_back", "number_arm_left", "captain" ...: (middle x, middle y, width, height)} in the jersey's picture, from 0 to 1."""
    c = CUTS[cut]
    parts = _bundle(files, "contentsb", f"{ROOT}jersey/{c}/custom_{number}/hotspots_{c}_custom_{number}_player_team_brt") or []
    return {m[2].decode(): (float(m[5]), 1 - float(m[6]), float(m[3]), float(m[4])) for d in parts for m in SPOT.finditer(d) if float(m[1])}


def mesh(files, cut) -> list[tuple]:
    """The jersey on a player, as `gear.sections` gives it."""
    parts = _bundle(files, "contentlaunchsb", MESH.format(CUTS[cut])) or []
    for d in parts:
        if b"mat_jersey" in d and d[:4] != b"RIFF":
            return gear.sections(d, parts, 0)
    raise GameFilesError("the shape of the jersey was not found in this game folder")


def logos(files, large=False) -> dict[int, list]:
    """{number: where its picture is} of every logo as the game's own editor shows it, for `logo`."""
    out = {}
    for n, locs in files.bundles("ui", f"ui/textures/common/creationzone{'_xl' if large else ''}/logos/"):
        number, _, rest = n.rsplit("/", 1)[-1].partition("_")
        if number.isdigit() and rest == "ui_textures_common_brt" and len(locs) == pictures.PARTS:
            out[int(number)] = locs
    return out


def logo(files, locs) -> tuple[int, int, bytes] | None:
    """(width, height, RGBA), 512 or 164 pixels: in greys unless it is a fixed one."""
    return pictures.image(*(decompress(files._range(x), zstd()) for x in locs[-2:]))


def logo_masks(files, name) -> tuple[list[tuple], tuple] | None:
    """(masks, cut-out) of a logo whose colours can be changed, by the game's file name of it; None when it has none."""
    found = [(n, locs) for n, locs in files.bundles("contentsb", "content/common/logo/") if n.endswith(f"/logo_{name}_common_logo_brt")]
    if not found:
        return None
    full, locs = found[-1]
    got = _logo_parts(files, full, locs)
    made = {k: pictures.image(b"".join((info[:0x0C], bytes([pictures.BC1]), info[0x0D:])), data) for k, (info, data) in got.items()}
    layers = [made[f"recolor{i}"] for i in range(1, 6) if f"recolor{i}" in made]
    return (layers, made["alpha"]) if layers and "alpha" in made else None


def _hash(text) -> bytes:
    h = 5381
    for c in text.lower().encode():
        h = h * 33 & 0xFFFFFFFF ^ c
    return struct.pack("<I", h)


def _logo_parts(files, full, locs) -> dict[str, tuple[bytes, bytes]]:
    """{"recolor1", "color", "alpha" ...: (description, pixels)}. The pixels lie in the order in which the bundle's list names the pictures, not in
    that of their descriptions; pictures that several logos share have another name and are left out."""
    head, parts = files._range(locs[0]), [decompress(files._range(x), zstd()) for x in locs[1:]]
    start, words = full.removesuffix("_common_logo_brt"), ("color", "alpha", *(f"recolor{i}" for i in range(1, 6)))
    about, pixels = [], [d for d in parts if len(d) >= 1 << 19]
    for n, d in enumerate(x for x in parts if len(x) == 184):
        about.append((head.find(d[40:56]), next((w for w in words if _hash(f"{start}_{w}") in d), f"other{n}"), d))
    if len(about) != len(pixels) or any(at < 0 for at, *_ in about):
        return {}
    return {word: (d, px) for (_, word, d), px in zip(sorted(about, key=lambda x: x[0]), pixels)}


# ---------------------------------------------------------------- a finished picture into the game
def plan(files, cut, number, data: bytes) -> tuple[list[tuple[str, int, bytes]], list[tuple]]:
    """What to write so that design `number` of a cut shows the picture `data` (`pictures.encode1`, SIZE x SIZE) with the colours PURE: its first mask, marked as a colour picture,
    and in every list that names the two their new checksums. Like `pictures.plan`."""
    name, writes, want = f"{_folder('jersey', cut, number)}_recolor1_player_team_brt", {}, []
    if len(data) != SIZE * SIZE // 2:
        raise ValueError("the picture has another size")
    for n, locs in files.bundles("contentsb", name):
        if n != name:
            continue
        old = [files._range(x) for x in locs]
        small = [i for i in range(1, len(old)) if len(old[i]) < 400 and len(decompress(old[i], zstd())) == 184]
        big = [i for i in range(1, len(old)) if len(old[i]) >= len(data)]
        if len(small) != 1 or len(big) != 1:
            raise GameFilesError("the game keeps this jersey in a way the app cannot write")
        info, pixels = old[small[0]], old[big[0]]
        if info[4] & 0x7F or pictures.size(info[8:]) != (SIZE, SIZE) or info[8 + 0x0C] not in (pictures.BC1, pictures.BC1_COLOUR):
            raise GameFilesError("the game keeps this jersey in a way the app cannot write")
        new = {small[0]: info[:8 + 0x0C] + bytes([pictures.BC1_COLOUR]) + info[8 + 0x0D:], big[0]: pictures.unpacked(pixels, data)}
        for i, piece in new.items():
            if piece == old[i]:
                continue
            sha = hashlib.sha1(old[i]).digest()
            if old[0].count(sha) != 1:
                raise GameFilesError("the game lists this jersey in a way the app does not know")
            writes[files.archive(locs[i]), locs[i][3]] = piece
            writes[files.archive(locs[0]), locs[0][3] + old[0].find(sha)] = hashlib.sha1(piece).digest()
            want.append((locs[i], piece))
    if not want:
        raise GameFilesError("the jersey design was not found in this game folder")
    return [(a, o, b) for (a, o), b in writes.items()], want
