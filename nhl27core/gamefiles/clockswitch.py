"""Several score clocks in one file: the clock looks who plays and shows the one that belongs to that club.

Read in the files, 2027-01-01: the game makes one ScoreclockWdgt for a match, tells it everything (`CALLS`), and hands it the data of the
match again and again (`updateData`), the short names of both clubs among them. `join` puts a whole copy of the score clock's classes into the
file for every scorebug, each in a package of its own, and turns the game's ScoreclockWdgt into a switch: with the first data it makes the
copy that fits, hides its own parts, and hands everything on. Nothing else of the game knows about it. Seen in matches, 2027-01-01."""
from __future__ import annotations

import struct

from . import clockskin as C, scorebug as SB

WDGT = "ScoreclockWdgt"
CALLS = {"setType": 1, "animIn": 1, "animOut": 1, "showTimerGoal": 1, "hideTimerGoal": 0, "showStipulationMessage": 0, "hideStipulationMessage": 0,
         "hideFaceoffProbabilities": 0, "showMessage": 3, "hideMessage": 2}                  # what the game calls, and with how many values
MOST = 9                                                    # scorebugs in one file

# Pictures of online, Ultimate Team and THREES menus that the clock may use: (picture, its name in the menus, width, height).
LAYER = ((*C.FRONT, *C.SIZE), (*C.BACK, *C.SIZE), *((f"common/resort/eliminator/logos/{m}_elim_play_tiles_{x}selected", f"eliminator_{m}_resort_logo{y}", 600, 244)
                                                   for m in ("ones", "threes") for x, y in (("", ""), ("un", "_deselected"))),
         ("common/resort/logos/ones", "resort_logo_ones", 600, 224), ("common/resort/logos/threes", "resort_logo_threes", 600, 224))
WIDE = ((*C.WIDE_FRONT, *C.WIDE), (*C.WIDE_BACK, *C.WIDE), ("common/bgs/bg_searching", "online_versus_searching_background", 1920, 232),
        ("common/ultimateteam/rush/hut_rush_draft_text_stripes", "hut_rush_draft_text_stripes", 1920, 240), ("common/3on3/pausemenu/3on3pausemenuheader", "3on3_pausemenu_header", 1920, 196),
        ("common/widgets/playercard/playercardheader_hut_asset_l3", "player_card_header_hut_l3", 1920, 264))
BOX = ((C.HEX, "scoreclock_hive_texture", 16, 80), ("common/ultimateteam/backgrounds/tierbar_backing_scalable_left", "ut_tierbar_backing_scalable_left", 52, 52),
       ("common/ultimateteam/backgrounds/tierbar_backing_scalable_right", "ut_tierbar_backing_scalable_right", 52, 52),
       ("common/ultimateteam/loancards/loaneritemicon_active", "loan_timeout_icon_on", 56, 56), ("common/ultimateteam/loancards/loaneritemicon_expired", "loan_timeout_icon_off", 56, 56),
       ("common/ultimateteam/xpprogression/levelsbackground/xp_backing_small", "hut_xp_progression_level_backround_small", 48, 48), ("common/widgets/hut/prelegend/prelegendlightbeam", "hut_prelegend_light_beam", 96, 40),
       ("common/ultimateteam/objectives/objective_blank_circle", "ut_objective_blank_circle", 40, 40), ("common/ultimateteam/objectives/objective_check_mark", "ut_objective_check_mark", 40, 40))
GLOW = ((C.GLOW, "scoreclock_team_glow", 196, 40), ("common/tutorial/online/gametypeactive", "tutorial_gametypeon", 208, 52), ("common/tutorial/online/gametypeinactive", "tutorial_gametypeoff", 208, 52),
        ("common/ultimateteam/store/cardstack", "store_card_stack", 252, 32), ("common/resort/tiertags/tier_tag_gradient_gray", "tier_tag_gradient_gray", 232, 80),
        ("common/ultimateteam/backgrounds/tierbar_notification_backing", "ut_tierbar_notification_backing", 152, 32), ("common/ultimateteam/setfoldericons/timer_background", "timer_background", 148, 32))
# The clubs: (name, every short name the game has for it). Its roster and its language files do not agree on all, and neither on the league's own.
CLUBS = (("Anaheim Ducks", "ANA"), ("Boston Bruins", "BOS"), ("Buffalo Sabres", "BUF"), ("Calgary Flames", "CGY"), ("Carolina Hurricanes", "CAR"), ("Chicago Blackhawks", "CHI"),
         ("Colorado Avalanche", "COL"), ("Columbus Blue Jackets", "CBJ"), ("Dallas Stars", "DAL"), ("Detroit Red Wings", "DET"), ("Edmonton Oilers", "EDM"), ("Florida Panthers", "FLA"),
         ("Los Angeles Kings", "LAK", "LA"), ("Minnesota Wild", "MIN"), ("Montreal Canadiens", "MTL"), ("Nashville Predators", "NSH"), ("New Jersey Devils", "NJD", "NJ"),
         ("New York Islanders", "NYI"), ("New York Rangers", "NYR"), ("Ottawa Senators", "OTT"), ("Philadelphia Flyers", "PHI"), ("Pittsburgh Penguins", "PIT"), ("San Jose Sharks", "SJS", "SJ"),
         ("Seattle Kraken", "SEA"), ("St. Louis Blues", "STL"), ("Tampa Bay Lightning", "TBL", "TB"), ("Toronto Maple Leafs", "TOR"), ("Utah Mammoth", "UTA", "UT"), ("Vancouver Canucks", "VAN"),
         ("Vegas Golden Knights", "VGK", "LAS"), ("Washington Capitals", "WSH"), ("Winnipeg Jets", "WPG"))
NOTHING = ("common/ultimateteam/setfoldericons/completed_icon", "completed_icon", 40, 36)                # all clear: in place of the game's shade and logo


def _jump(op: int, over: bytes) -> bytes:
    return bytes([op]) + struct.pack("<i", len(over))[:3] + over


def _unless(what: bytes, then: bytes) -> bytes:
    return what + _jump(0x11, then)


def _if(what: bytes, then: bytes) -> bytes:
    return what + _jump(0x12, then)


def _switch(code: C.Code, clubs: dict[str, int], spots: list[tuple[int, int]]) -> None:
    n = C._num
    names = [f"{C.PLACE[:-1]}{i}" for i in range(1, len(spots) + 1)]
    for x in names:
        code.package(x)
    code.members("_bug", "_bugNow", "_bugWant", "_bugOpen")
    code.deep = 16
    out = {x: n(code.named(x, space="")) for x in ("_bug", "_bugNow", "_bugWant", "_bugOpen", "x", "visible", "isOverEntity", "updateData", "dispose", "setTypeAnimCompleteCB",
                                                 "homeTeamAcronym", "awayTeamAcronym", *CALLS)}
    get = lambda x: b"\xd0\x66" + out[x]                                                                                   # noqa: E731
    put = lambda x, v: b"\xd0" + v + b"\x61" + out[x]                                                                      # noqa: E731
    call = lambda x, *v: get("_bug") + b"".join(v) + b"\x4f" + out[x] + bytes([len(v)])                                    # noqa: E731
    give = lambda x, v: get("_bug") + v + b"\x61" + out[x]                                                                 # noqa: E731
    text = lambda s: b"\x2c" + n(code.text(s))                                                                             # noqa: E731
    arg = (b"\xd1", b"\xd2", b"\xd3")

    for x, many in CALLS.items():
        first = {"setType": code.part("_currentType")[:1] + b"\xd1\x61" + n(code.named("_currentType", "_currentType")), "animIn": put("_bugOpen", b"\x26"), "animOut": put("_bugOpen", b"\x27")}.get(x, b"")
        code.first(x, (_if(get("_bug"), first + call(x, *arg[:many]) + b"\x47") if x == "setType" else first + _if(get("_bug"), call(x, *arg[:many]) + b"\x47")))
    code.first("set isOverEntity", _if(get("_bug"), b"\xd0\xd1\x61" + n(code.named("_isOverEntity", "_isOverEntity")) + give("isOverEntity", b"\xd1") + b"\x47"))
    code.first("setTypeAnimCompleteCB", _if(get("_bug"), call("setTypeAnimCompleteCB", b"\xd1")))

    want = put("_bugWant", b"\x24\1")
    for side in ("awayTeamAcronym", "homeTeamAcronym"):     # the home club last: it decides
        for club, k in clubs.items():
            want += _if(b"\xd1\x66" + out[side] + text(club) + b"\xab", put("_bugWant", C._push(k + 1)))
    janitor, mount = n(code.known("_janitor")), n(code.known("TinMount"))
    new = _if(get("_bug"), give("visible", b"\x27") + call("dispose"))
    for k, (x, y) in enumerate(spots, 1):
        cls = n(code.named(WDGT, space=names[k - 1]))
        make = (b"\x5d" + cls + b"\x5d" + janitor + b"\x66" + janitor
                + b"\x5d" + mount + b"\xd0" + text("x") + C._push(x) + text("y") + C._push(y) + b"\x55\2\x4a" + mount + b"\2"
                + b"\xd1\x4a" + cls + b"\3")
        new += _if(get("_bugWant") + C._push(k) + b"\xab", put("_bug", make))
    new += (put("_bugNow", get("_bugWant")) + code.part("_mainMount") + C._push(-5000) + b"\x61" + out["x"]
            + call("setTypeAnimCompleteCB", code.part("_typeAnimCompleteCallback")) + give("isOverEntity", code.part("_isOverEntity")) + give("updateData", b"\xd1")
            + call("setType", code.part("_currentType")) + _if(get("_bugOpen"), call("animIn", b"\x20")) + b"\x47")
    code.first("set updateData", _if(b"\xd1\x66" + out["homeTeamAcronym"], want + _unless(get("_bugWant") + get("_bugNow") + b"\xab", new) + give("updateData", b"\xd1") + b"\x47"))


def join(own: bytes, clocks: list[bytes], clubs: dict[str, int], pictures: list[dict[str, str]] | None = None, spots: list[tuple[int, int]] | None = None) -> bytes:
    """The game's score clock `own` with `clocks` in it (each made from `own`). clubs: {short name of a club: number in `clocks`}, every
    other match shows the first; pictures: for each, {name of a picture: the name to use instead}; spots: for each, how far it lies from
    where the clock is on the screen."""
    if not 0 < len(clocks) <= MOST or any(not 0 <= k < len(clocks) for k in clubs.values()):
        raise SB.ScorebugError("too many scorebugs")
    version, body = SB.unpack(own)
    place, folder = C.PLACE.encode(), C.PLACE.replace(".", "/").encode()

    def pieces(body):
        for kind, start, a, b in SB.parts(body):
            if kind == SB.CODE and body.startswith(folder + b"/", a + 4):
                yield start, a, body.index(b"\0", a + 4) + 1, b
    mine = list(pieces(body))
    shell = next((x for x in mine if body[x[1] + 4:x[2] - 1].endswith(b"/" + WDGT.encode())), None)
    if shell is None:
        raise SB.ScorebugError("this score clock cannot be switched")
    copies = bytearray()
    for i, clock in enumerate(clocks, 1):
        other, n = {k.encode(): v.encode() for k, v in ((pictures or [{}] * len(clocks))[i - 1]).items()}, b"%d" % i
        _, its = SB.unpack(clock)
        for _, a, head, b in pieces(its):
            new = its[a:a + 4] + its[a + 4:head].replace(folder, folder[:-1] + n) + C.reworded(its[head:b], lambda w: other.get(w) or w.replace(place, place[:-1] + n))
            copies += struct.pack("<HI", SB.CODE << 6 | 63, len(new)) + new
    start, a, head, b = shell
    try:
        code = C.Code(body[head:b])
        _switch(code, clubs, spots or [(0, 0)] * len(clocks))
        piece = body[a:head] + code.done()
    except (StopIteration, KeyError, IndexError, ValueError) as e:
        raise e if isinstance(e, SB.ScorebugError) else SB.ScorebugError("this score clock cannot be switched") from e
    end = max(x[3] for x in mine)
    out = body[:start] + struct.pack("<HI", SB.CODE << 6 | 63, len(piece)) + piece + body[b:end] + bytes(copies) + body[end:]
    new = SB.pack(version, bytes(out))
    SB.check(new, own)
    return new
