"""The logo the scorebug shows with a jersey: a field of the jersey's line in a roster (stockteamjerseys, scoreclocklogo).

-1, as in every roster of the game, is the club's own logo. Played on 2027-01-01: with a number in it the scorebug shows that logo while
the jersey is worn. The game's list of made-up teams names the older logo that goes with an older jersey: `fitting` reads it."""
from __future__ import annotations

import re

from . import jerseyunlock as JU, rostertables as RT
from . import tdb as T

FIELD, CLUB = "scoreclocklogo", -1
FILES = "gamemodes/debug/scratch/team/"
WANTED = (b"JerseyFit", b"JerseyArt", b"JerseyVariant", b"ScoreClockLogo", b"Art")


def fitting(files) -> dict[str, int]:
    """{address: logo} of every jersey for which the game names another logo than the club's. files: the game's (GameFiles)."""
    out = {}
    for name in files.names():
        if name.startswith(FILES) and name.endswith(".team"):
            text = files.read(name)
            found = [re.search(rb'"%s":\s*(-?\d+)' % k, text) for k in WANTED]
            if all(found):
                *jersey, logo, club = (int(m[1]) for m in found)
                if logo > 0 and logo != club and min(jersey) >= 0:
                    out["_".join(map(str, jersey))] = logo
    return out


def there(dec) -> dict[tuple[int, str], int]:
    """{(team row, address): logo} of every line of every jersey menu."""
    t, c, low = JU._table(dec), JU._codes(), RT.lowest(JU.TABLE)
    if FIELD not in c:
        return {}
    return {line: RT.read(t, c, i, FIELD, low) for i, line in enumerate(JU._keys(t, c))}


def apply(dec: bytes, logos: dict[tuple[int, str], int]) -> bytes:
    """The roster with other logos for the lines {(team row, address): logo}; CLUB = the club's own."""
    buf, t, c, low, left = bytearray(dec), JU._table(dec), JU._codes(), RT.lowest(JU.TABLE), set(logos)
    for i, line in enumerate(JU._keys(t, c)):
        if line in logos:
            RT._write(buf, t, i, t.f[c[FIELD]], logos[line] - low.get(FIELD, 0), FIELD)
            left.discard(line)
    if left:
        raise ValueError("a jersey that gets a logo is not in this roster")
    T.fix_crcs(buf)
    return bytes(buf)


def wrong(dec: bytes, logos: dict[tuple[int, str], int]) -> list[str]:
    """The jerseys whose logo does not read back as chosen."""
    now = there(dec)
    return [line[1] for line, n in logos.items() if now.get(line) != n]
