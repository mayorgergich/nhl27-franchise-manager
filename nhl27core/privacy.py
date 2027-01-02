"""Text that may leave this computer: every word that is not one of the app's own is masked.

Looking for private things and taking them out misses the one nobody thought of. So it is the other way round: a word stays only when
it is in the app's own program (its messages, labels and names of functions, not the comments) or in what the system says about errors. Names of
people, saves, rosters, songs, folders and computers are not, and become <1>, <2> ... The same word keeps its number in one `Filter`,
so a reader still sees that the same file failed twice, but not which one. Addresses, folders and long numbers go as a whole, first.

Nothing here opens a connection or writes a file."""
from __future__ import annotations

import ast
import builtins
import errno
import functools
import os
import re
import socket
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# words of the system that say nothing about the player
MORE = """windows linux ubuntu debian fedora arch steamos cachyos mint manjaro microsoft wine proton wayland xcb x11 offscreen cocoa nvidia amd radeon intel geforce vulkan opengl direct3d
pipewire pulseaudio wasapi ffmpeg winget appimage python pyside qt qml json utf ascii codec decode encode byte position invalid start continuation surrogate character object attribute
has no none type str int float bool list dict tuple set bytes argument arguments positional keyword missing required unexpected got must be not and or is of for in at to from the a an with by
traceback most recent call last file line module during handling above exception another occurred direct cause following warning error critical fatal info
referenceerror typeerror undefined null cannot read property assign binding loop detected unable function read-only winerror errno out range index division zero unpack values expected too many
struct decoder nonetype expecting because being exited processing charmap nan infinity existing connection forcibly closed san jose washington space left device denied access disk full
timed timeout urlerror httperror sslerror gaierror jsondecodeerror unicodedecodeerror rate limit exceeded forbidden unauthorized timed refused reset certificate verify failed handshake ssl tls http https name resolution temporary failure
mp3 wav ogg flac m4a aac opus wma txt log json csv png jpg jpeg svg swf exe dll so py"""
# first names that are ordinary words too, or are in the app's texts ("St. John's"): written like a name they go
NAMES = frozenset('''adam alan albert alex alexander alice amy andre andrea andrew angel anna anne anthony april art arthur ash august austin barry beau ben bill billy blake bob brad brandon brandy
brett brian brook brooke bruce bryan calvin cam carl carol carter casey chad charles charlie chase chris christian christina christopher chuck clark claude clay cliff cody cole colin connor cooper corey
craig crystal dale dan daniel dave david dawn dean dennis derek destiny diana don donald doug drew dustin dylan earl eddie eric erik ethan eva evan eve faith felix finn ford frank fred gabriel gary gavin
gene george gerald glen grace grant greg guy hank harry heather heidi henry holly hope hunter ian iris ivan ivy jack jackson jacob jade jake james jamie jason jay jean jeff jeremy jesse jim jimmy joe joel
john johnny jon jonathan jordan jose joseph josh joshua joy juan justin karen karl keith ken kevin king kurt kyle lance larry laura lee leo leon levi liam lily linda logan louis lucas luke marc marcus maria
marie mark martin mary mason matt matthew max maya melody micah michael mike miles mitch morgan nate nathan neil nicholas nick noah oliver olivia oscar otto owen parker pat patrick paul pearl pete peter phil
philip pierce randy ray reed rex richard rich rick river rob robert robin rocky rod roger roman ron rose ross ruby russell ruth ryan sam samuel sandy sarah scott sean seth shane shawn sky sonny spencer stan
star stephen steve steven stone stuart sue summer susan tanner ted terry theo thomas tim todd tom tommy tony travis trent trevor troy tucker tyler victor vince violet wade walker walter warren wayne wes wesley
will william willow wolf woody wyatt zach zachary zoe'''.split())
# and family names; some of both are ordinary words: in small letters or all capitals, the way the app writes, those stay
SURNAMES = frozenset("""adams allen anderson bailey baker barnes bear bell bennett black brooks brown bryant butler campbell carpenter clarke collins cook cox cruz davis diaz edwards evans fisher fleming foster fox
garcia gibson gomez gonzalez gray green griffin hall hamilton harris harrison hayes henderson hernandez hill howard hughes jackson jenkins johnson jones kelly kennedy knight lewis long lopez macdonald marshall
martinez may mcdonald miller mitchell moore morris murphy murray myers nelson nguyen palmer parker perez perry peterson phillips porter powell price ramirez reynolds richardson rivera roberts robinson rodriguez
rogers russell sanchez sanders simmons simpson smith snyder stewart sullivan taylor thompson torres turner wagner wallace ward watson west white williams wilson wood woods wright young""".split())
ORDINARY = frozenset("""april art august ash bear bell bill black brown carpenter chase clay cliff cook dawn dean destiny earl faith fisher ford foster fox frank gene grace grant gray green guy hall hill holly hope hunter iris
ivy jade joy king knight lance lily long marshall mark max may melody miles mitch ned oliver pat pearl pierce porter price ray reed rich river rob rocky rod roman rose ruby sky star stone sue summer tanner violet wade ward
warren west white will wolf wood woods woody young""".split())
SAFE = re.compile(r"<(?:\d{1,4}|folder|address|mail|number|date|time|file|line too long)>|\b[Ss][Aa][Nn] [Jj][Oo][Ss][Ee]\b")      # what this module itself puts in, and the club
WORD = re.compile(r"[^\W_]+")
_MONTH = r"(?:jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec|january|february|march|april|may|june|july|august|september|october|november|december)\.?"
_REST = r"(?:(?!  |'(?:[\s:,;)]|$)|:\s)[^\r\n\"<>|])*"              # of a folder: to a closing quote, a colon and a blank, two blanks or the end of the line. Blanks and apostrophes are in names
# Every rule has to be quick on any text: no repeat inside a repeat that can match the same letters (tests/test_privacy.py takes the time).
RULES = tuple((re.compile(a), b) for a, b in (
    (r"(?i)\b(?:file|qrc):/{1,3}[^\r\n\"<>|*?]*?[\\/](\w+\.(?:qml|py))((?::\d{1,6}){1,2})(?!\d)", r"\1\2"),                                # a page of the app, in Qt's messages: only its name
    (r"(?i)\bfile:/" + _REST, "<folder>"),
    (r"(?i)\b[a-z][a-z0-9+.\-]{1,15}://[^\s\"'<>]*", "<address>"),
    (r"(?<![\w.+\-])[\w.+\-]{1,64}@[\w.\-]{1,200}", "<mail>"),
    (r"(?i)(?<![a-z0-9])[a-z]:[\\/]" + _REST, "<folder>"),                                                      # C:\...
    (r"\\\\" + _REST, "<folder>"),                                                                             # \\server\share
    (r"(?<![\w<>.])~?/(?=\S)" + _REST, "<folder>"),                                                             # /home/...
    (r"(?<!\S)[^\s\\\"<>]*\\[^\s\"<>]*", "<folder>"),                                                          # a\b
    (r"(?<![^\s'(=])[^\s/\"'<>(=]+/[^\s/\"<>]+/[^\s\"<>]*", "<folder>"),                                         # a/b/c, 01/02/1985
    (r"(?<!\d)(?:19|20)\d\d[-_.](?:0?[1-9]|1[0-2])[-_.]\d{1,2}(?!\d)(?:[T_ ]\d\d[-:]\d\d(?:[-:]\d\d)?(?:[.,]\d+)?Z?)?", "<date>"),
    (r"(?i)(?<![^\W_])" + _MONTH + r"\s{1,3}\d{1,4}(?:st|nd|rd|th)?(?!\d)", "<date>"), (r"(?i)(?<!\w)\d{1,2}\.?\s{1,3}" + _MONTH + r"(?![^\W_])", "<date>"),
    (r"(?i)(?<![\w:.])\d{1,2}:\d\d(?::\d\d)?(?:[.,]\d+)?(?:\s?[ap]m\b)?(?![\w:])", "<time>"),
    (r"(?<!\d)\d{1,3}(?:\.\d{1,3}){3}(?!\d)", "<address>"),
    (r"(?i)(?<![\w:])(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}(?![\w:])", "<address>"), (r"(?i)(?<![\w\-])(?:[0-9a-f]{2}-){5}[0-9a-f]{2}(?![\w\-])", "<address>"),       # IPv6, MAC
    (r"(?i)(?<![\w:])(?:[0-9a-f]{1,4}:){0,7}:(?:[0-9a-f]{1,4}:){0,7}[0-9a-f]{1,4}(?![\w:])", "<address>"),                                                       # fe80::1
    (r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", "<number>"),
    (r"(?i)(?<!\d)(?<!\.qml:)(?<!\.py:)(?<!0x)(?<!0x[0-9a-f])\+?\(?\d(?:[\s().\-_/:]{0,2}\d){6,}(?!\d)", "<number>"), (r"(?<![\d,])\d{1,3}(?:,\d{3}){2,}(?!\d)", "<number>"),                                          # telephone, card, account, 64-bit numbers
))
CODE = re.compile(r"(?<![\d.])(?:-10737\d{5}|3221[23]\d{5})(?![\d.])")                                         # why Windows ended a program: as 0xC0000005, which stays
CLOCK = re.compile(r"^ {0,3}\d{1,5}:\d\d  (?: ?P\d{1,3} {1,2}\d{1,3}:\d\d(?= ))?")                              # the log's own minutes since the start, and the game's clock
OWN_LINE = re.compile(r'^(\s*File )"([^"]*)"(, line \d+, in )(.*)$')                                # a line of a traceback


@functools.lru_cache(1)
def vocabulary() -> frozenset[str]:
    """Every word of the app's own program files and of the system's texts about errors, in small letters."""
    text = [MORE, " ".join(dir(builtins)), *(os.strerror(n) for n in errno.errorcode), *errno.errorcode.values()]
    for folder in ("app", "nhl27core", "music"):
        text += [f.stem for f in (ROOT / folder).rglob("*.*") if f.suffix in (".py", ".qml")]
        for f in (ROOT / folder).rglob("*.py"):
            if f.name not in ("shots.py", "privacy.py"):                                           # sample names for the picture scripts; the names above
                text += _said(f.read_text(encoding="utf-8"))
        for f in (ROOT / folder).rglob("*.qml"):
            text.append(re.sub(r"(?m)(?:^|\s)//.*$|/\*.*?\*/", " ", f.read_text(encoding="utf-8"), flags=re.S))
    return frozenset(w.lower() for w in WORD.findall("\n".join(text)) if not w.isdigit())


def _said(code: str) -> list[str]:
    """The texts and the names of functions in a program file, without comments."""
    tree, out = ast.parse(code), []
    notes = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in notes:
            out.append(n.value)
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out.append(n.name)
    return out


def personal() -> set[str]:
    """What this computer calls its user and itself. These words go even when the app knows them."""
    out = set()
    for get in (lambda: os.environ.get("USERNAME"), lambda: os.environ.get("USER"), lambda: os.environ.get("LOGNAME"), lambda: os.environ.get("COMPUTERNAME"),
                lambda: Path.home().name, lambda: os.path.basename(os.environ.get("USERPROFILE", "").rstrip("\\/")), socket.gethostname, _full_name):
        try:
            out.update(w.lower() for w in WORD.findall(unicodedata.normalize("NFC", get() or "")))
        except (OSError, KeyError, RuntimeError, ImportError):
            pass
    return {w for w in out if len(w) > 1 and not (w.isdigit() and len(w) < 4)} - {"user", "admin", "administrator", "home", "pc", "desktop", "laptop", "localhost", "root", "the", "of", "and"}


def _full_name() -> str:
    import pwd
    return pwd.getpwuid(os.getuid()).pw_gecos


class Filter:
    def __init__(self, own=(), words=None):
        """own: names the player gave to rosters and presets. Each goes as a whole: its words alone can be the app's. words: in place of `vocabulary` (tests)."""
        self.words = vocabulary() if words is None else words
        self.own = personal()
        names = {tuple(WORD.findall(unicodedata.normalize("NFC", str(x)))) for x in own}
        names = sorted((n for n in names if len(n) > 1 or n and len(n[0]) > 2 and n[0].lower() not in self.words), key=lambda n: -len("".join(n)))
        self.names = re.compile(r"(?i)(?<!\w)(?:" + "|".join(r"[\W_]{1,4}".join(map(re.escape, n)) for n in names) + r")(?!\w)") if names else None
        self.seen: dict[str, int] = {}

    def _mask(self, text: str) -> str:
        return f"<{self.seen.setdefault(text.lower(), len(self.seen) + 1)}>"

    def _word(self, m) -> str:
        w = m[0]; low = w.lower()
        if low in self.own:
            return self._mask(w)
        if low in NAMES or low in SURNAMES:
            return w if low in self.words and low in ORDINARY and w in (low, w.upper()) else self._mask(w)
        if low in self.words or len(w) == 1 and w.isascii():
            return w
        if w.isascii() and w.isdigit():
            return w if len(w) <= 5 else "<number>"                # 26100 is a version of Windows
        if re.fullmatch(r"0x[0-9a-f]{1,8}|\d{1,5}(?:px|ms|s|m|h|x\d{1,5}|k|mb|gb|th|st|nd|rd)|p\d{1,3}|v?\d{1,3}[a-z]?\d?", low):      # 0xC0000005, 1920x1080, P1
            return w
        return self._mask(w)

    def _line(self, line: str, log: bool) -> str:
        if len(line) > 4000:                                      # no message of the app is that long
            return "<line too long>"
        if m := OWN_LINE.match(line):                             # the app's own program files keep their names, others lose the folder
            name = re.split(r"[\\/]", m[2])[-1]
            return f"{m[1]}{self._words(name)}{m[3]}{self._words(m[4])}"
        line = "".join(c for c in unicodedata.normalize("NFC", line) if c == "\t" or unicodedata.category(c)[0] not in "CM")      # no signs nobody sees, no loose accents
        clock = m[0] if log and (m := CLOCK.match(line)) else ""
        line = CODE.sub(lambda m: f"0x{int(m[0]) & 0xFFFFFFFF:X}", line[len(clock):])
        for rule, put in RULES:
            line = rule.sub(put, line)
        if self.names:
            line = self.names.sub(lambda m: self._mask(" ".join(WORD.findall(m[0]))), line)
        return clock + self._words(line)

    def _words(self, text: str) -> str:
        out, at = [], 0
        for m in SAFE.finditer(text):                             # masks of an earlier pass stay
            out += [WORD.sub(self._word, text[at:m.start()]), m[0]]
            at = m.end()
        return "".join([*out, WORD.sub(self._word, text[at:])])

    def clean(self, text, log=False) -> str:
        """The text with everything masked that is not the app's own. When this fails, nothing of the text comes out.
        log: lines of the app's own logs, which begin with the minutes since the start."""
        try:
            return "\n".join(self._line(x, log) for x in str(text).replace("\r", "").replace("\0", "").split("\n"))
        except Exception as e:                                    # noqa: BLE001
            return f"(left out: {type(e).__name__})"


def system() -> str:
    """Windows 11 (build 26100), or a Linux by its name and version. Nothing that names this one computer."""
    import platform
    if sys.platform == "win32":
        v = sys.getwindowsversion()
        return f"Windows {11 if v.build >= 22000 else v.major} (build {v.build})"
    try:
        d = platform.freedesktop_os_release()
        name = " ".join(x for x in (d.get("NAME", ""), d.get("VERSION_ID", "")) if x)
    except OSError:
        name = ""
    return f"{re.sub(r'[^A-Za-z0-9 ._+/-]', '', name)[:40] or 'Linux'} (kernel {'.'.join(platform.release().split('.')[:2])})"
