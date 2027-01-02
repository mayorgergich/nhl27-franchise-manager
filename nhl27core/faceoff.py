"""Starting NHL 27 in Faceoff with a patch file (gamepatch.py). Nothing here needs Qt or the game's data.

Windows: Faceoff's app and its script add the options of builds/<build>/cfg<title>.json ("extra_args") to those of cfgGlobal.json.
`arm` puts --game-patch there, Faceoff's own PLAY starts the game, and `disarm` takes it out as soon as the game runs: the
emulator of a Faceoff before 0.73 refuses to start when the option is there twice, and Faceoff's online play uses it too. What was
there before is kept in a note, so that it is put back even after a crash.
Own music alone stays in there while the app is open (KEPT, a file of its own), so that a game started in Faceoff has it too.
Online play together with own music needs a Faceoff that takes several patch files (`takes_several`).
Linux: Faceoff's start script takes no options, so the game is started from here the way that script does it."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .settings import atomic_write_json

WINDOWS = sys.platform == "win32"
PATCH = "nhl27-manager-mods.json"
KEPT = "nhl27-manager-music.json"                           # own music alone, for games that are started in Faceoff while the app is open
OURS = (PATCH, KEPT)
MUSIC = "nhl27-music.json"                                  # the patch file of the NHL 27 Music Manager, which looks after its own option
ONLINE_ID = "crosscrease-identity.json"                      # made by Faceoff for online play; only looked for, never opened
OPTION = re.compile(r'\s*--game-patch(?:\s+|=)("[^"]*"|\S+)')
SEVERAL = b"Can be given more than once"                     # in the help text of an emulator that takes several patch files
APPLIED = "Successfully applied cheat: "


class Problem(Exception):
    """Said to the player as it is."""


def is_faceoff(folder: Path) -> bool:
    if WINDOWS:
        return (folder / "Faceoff.exe").is_file() and (folder / "builds").is_dir()
    return (folder / "kyty_emulator").is_file() and (folder / "nhl27.env").is_file()


def find(folder) -> Path | None:
    """Faceoff's folder: this one, one in it, or one above it (people also pick `builds`, `app`, `_SaveData` or the save folder)."""
    p = Path(folder)
    return next((d for d in (p, p / "app", *list(p.parents)[:3]) if is_faceoff(d)), None)


def game_folder(faceoff: Path | None, known: Path | None) -> Path | None:
    """The game that will be started: on Windows the one Faceoff remembers, elsewhere the one this app reads."""
    named = None
    if faceoff:
        try:
            named = Path((faceoff / "game_path.txt").read_text(encoding="utf-8-sig").splitlines()[0].strip())
            named = named.parent if named.name.lower() == "eboot.bin" else named
        except (OSError, ValueError, IndexError):
            pass
    for d in ((named, known) if WINDOWS else (known, named)):
        if d and (Path(d) / "eboot.bin").is_file():
            return Path(d)
    return None


# ---------------------------------------------------------------------- Windows: the option in Faceoff's settings
def build_folder(faceoff: Path) -> Path | None:
    """The build Faceoff uses: the one it picked, else the newest."""
    def good(d):
        return (d / "kyty_emulator.exe").is_file()
    try:
        picked = json.loads((faceoff / "faceoff.json").read_text(encoding="utf-8-sig")).get("build")
    except (OSError, ValueError, AttributeError):
        picked = None
    if isinstance(picked, str) and picked and good(faceoff / "builds" / picked):
        return faceoff / "builds" / picked
    builds = [d for d in (faceoff / "builds").iterdir() if good(d)]
    return max(builds, key=lambda d: (int("0" + re.sub(r"\D", "", d.name)), d.name), default=None)


def _settings(path: Path) -> dict | None:
    """One settings file of Faceoff; None = it is not there."""
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Problem("Faceoff's settings cannot be read") from e
    if not isinstance(d, dict) or not isinstance(d.get("emu", {}), dict) or not isinstance(d.get("emu", {}).get("extra_args") or "", str):
        raise Problem("Faceoff's settings cannot be read")
    return d


def _options(d: dict | None) -> str:
    return (d or {}).get("emu", {}).get("extra_args") or ""


def _write(path: Path, d: dict) -> None:
    """Only ASCII: Windows PowerShell reads a file without a mark in the code page of the PC."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(d, indent=2), encoding="ascii", newline="\n")
        os.replace(tmp, path)
    except OSError as e:
        raise Problem("Faceoff's settings cannot be changed") from e


def online_id(faceoff: Path) -> bool:
    """Is there an online ID? Windows: in this Faceoff, whose app then goes online by itself when it can. Linux: the one of
    Faceoff's online.py, which comes with its package since 0.73; without that script there is no online play."""
    if WINDOWS:
        return (faceoff / ONLINE_ID).is_file()
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return (faceoff / "online.py").is_file() and Path(os.environ.get("FACEOFF_IDENTITY") or base / "faceoff" / ONLINE_ID).is_file()


def no_online_play(faceoff: Path) -> bool:
    """Linux: a Faceoff without the script for online play (before 0.73); an online ID does not help there."""
    return not WINDOWS and not (faceoff / "online.py").is_file()


_several: dict[tuple, bool] = {}


def takes_several(faceoff: Path) -> bool:
    """Does the emulator take more than one patch file (Faceoff 0.73)? Then own music and online play go together."""
    try:
        folder = build_folder(faceoff) if WINDOWS else faceoff
        if folder is None:
            return False
        exe = folder / ("kyty_emulator.exe" if WINDOWS else "kyty_emulator")
        st = exe.stat()
        key = (str(exe), st.st_mtime_ns, st.st_size)
        if key not in _several:
            _several[key] = SEVERAL in exe.read_bytes()
        return _several[key]
    except OSError:
        return False


def trust_files(faceoff: Path) -> list[Path]:
    """The patch files for online play that come with the builds of this Faceoff."""
    return sorted((*faceoff.glob("builds/*/assets/crosscrease/*trust*.json"), *faceoff.glob("assets/crosscrease/*trust*.json")))


def named_patch(options: str) -> Path | None:
    m = OPTION.search(" " + options)
    return Path(m[1].strip('"')) if m else None


def other_patch(faceoff: Path, title: str) -> Path | None:
    """A patch file of somebody else that Faceoff loads for this game now."""
    build = build_folder(faceoff)
    if build is None:
        raise Problem("Faceoff has no build yet: open it once")
    if named_patch(_options(_settings(build / "cfgGlobal.json"))):
        raise Problem("Faceoff already loads another patch file for every game")
    p = named_patch(_options(_settings(build / f"cfg{title}.json")))
    return p if p and p.name not in OURS else None


def armed(faceoff: Path, title: str, patch: Path) -> bool:
    """Would a game started in Faceoff now load this patch file of ours?"""
    build = build_folder(faceoff)
    return bool(build) and patch.is_file() and named_patch(_options(_settings(build / f"cfg{title}.json"))) == patch


def arm(faceoff: Path, title: str, patch: Path, note: Path) -> None:
    """Our patch file into the settings of the build that Faceoff uses. `note` remembers what was there."""
    disarm(note)
    other_patch(faceoff, title)
    build = build_folder(faceoff)
    path = build / f"cfg{title}.json"
    d = _settings(path)
    before = _options(d)
    old = named_patch(before)
    if old and old.name in OURS:                            # left over, and its note is gone: not something to put back
        before = OPTION.sub("", " " + before).strip()
    atomic_write_json(note, {"path": str(path), "there": d is not None, "before": before})
    if d is None:
        d = {"emu": {"env": {}}}
        base = _settings(build / "cfgGlobal.json") or {}
        if "version" in base:
            d["version"] = base["version"]
    emu = d.setdefault("emu", {})
    emu.setdefault("env", {})
    emu["extra_args"] = f'{OPTION.sub("", " " + before)} --game-patch "{patch.as_posix()}"'.strip()
    _write(path, d)


def disarm(note: Path) -> None:
    """Faceoff's settings as they were before `arm`. Does nothing when there is no note or somebody else changed the option since."""
    try:
        n = json.loads(note.read_text(encoding="utf-8"))
        path, before, there = Path(n["path"]), n["before"], n["there"]
    except (OSError, ValueError, KeyError, TypeError):
        return
    d = _settings(path)
    now = _options(d)
    p = named_patch(now)
    if d is not None and p and p.name in OURS:
        old = named_patch(before)
        rest = OPTION.sub("", " " + now).strip()
        if old and old.name != MUSIC and old.is_file():     # the Music Manager puts its own option back while it is open
            rest = f'{rest} --game-patch "{old.as_posix()}"'.strip()
        emu = d["emu"]
        emu["extra_args"] = rest
        if not rest:
            del emu["extra_args"]
        if not there and set(d) <= {"version", "emu"} and emu == {"env": {}}:
            path.unlink(missing_ok=True)
        else:
            _write(path, d)
    note.unlink(missing_ok=True)


def sweep(faceoff: Path) -> None:
    """Our option out of every build of this Faceoff, for when the note is gone or Faceoff took the settings to another build."""
    for path in faceoff.glob("builds/*/cfg*.json"):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            if not any(name in text for name in OURS):
                continue
        except OSError:
            continue
        d = _settings(path)
        now = _options(d)
        p = named_patch(now)
        if d is None or not p or p.name not in OURS:
            continue
        d["emu"]["extra_args"] = OPTION.sub("", " " + now).strip()
        if not d["emu"]["extra_args"]:
            del d["emu"]["extra_args"]
        _write(path, d)


# ---------------------------------------------------------------------- Linux
def script_settings(faceoff: Path) -> tuple[dict, str, str]:
    """(variables, width, height) as Faceoff's start script reads them."""
    env, size = {}, "1920x1080"
    for name in ("nhl27.env", "my.env"):
        try:
            lines = (faceoff / name).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if m := re.match(r"SCREEN=(\d+x\d+)", line):
                size = m[1]
            elif re.match(r"[A-Z]\w*=", line):
                key, _, value = line.partition("=")
                env[key] = value
    return env, *size.split("x")


def listening(port: int) -> bool:
    """Is a program on this computer waiting on this port? Read from the system's list, so that nobody is disturbed."""
    want = f":{port:04X}"
    try:
        with open("/proc/net/tcp", encoding="ascii") as fh:
            return any(len(f := line.split()) > 3 and f[1].endswith(want) and f[3] == "0A" for line in fh)
    except OSError:
        return False


def music_settings() -> Path:
    """The settings of the NHL 27 Music Manager."""
    base = os.environ.get("APPDATA") if WINDOWS else os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base or Path.home()) / "nhl27-music-manager/config.json"


def music_patch(faceoff: Path | None, title: str) -> Path | None:
    """The Music Manager's patch file while it is open; None = it is not in use."""
    if faceoff is None:
        return None
    if WINDOWS:
        try:
            p = other_patch(faceoff, title)
        except (Problem, OSError):
            return None
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nhl27-music-manager"
        port = 27127
        for f in base.glob("*.json"):
            try:
                port = int(json.loads(f.read_text(encoding="utf-8"))["port"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
        p = base / MUSIC if listening(port) else None
    return p if p and p.name == MUSIC and p.is_file() else None


# ---------------------------------------------------------------------- start
def _sign_in(faceoff: Path, game: Path) -> tuple[str, list[str]]:
    """Linux: (the file for one online start, the emulator's options), made by Faceoff's own online.py. The file holds the key of
    the online ID: nothing of it is read here, and it is deleted when the game ends."""
    trust = next(iter(faceoff.glob("assets/crosscrease/*trust*.json")), None)
    if trust is None:
        raise Problem("this Faceoff has no online play")
    handle, out = tempfile.mkstemp(prefix="faceoff-online-", dir=os.environ.get("XDG_RUNTIME_DIR") or None)
    os.close(handle)
    try:
        r = subprocess.run([sys.executable, "-I", str(faceoff / "online.py"), "start", out, str(game), str(trust)], cwd=faceoff,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        name = r.stdout.strip()
        if r.returncode or not name:
            said = (r.stderr.strip().splitlines() or ["Faceoff could not sign in"])[-1]
            raise Problem(f"Online play: {said}")
    except (OSError, subprocess.SubprocessError) as e:
        Path(out).unlink(missing_ok=True)
        raise Problem("Online play: Faceoff could not sign in") from e
    except Problem:
        Path(out).unlink(missing_ok=True)
        raise
    return out, ["--network-connected", "--user-name", name, "--game-patch", str(trust)]


UNTIL_THE_END = """f=$1; shift; trap 'rm -f "$f"' EXIT; trap : INT TERM HUP; "$@\""""        # runs the game, then deletes the file


def start(faceoff: Path, game: Path, patch: Path | None, online: bool = False) -> subprocess.Popen:
    """Windows: opens Faceoff, whose PLAY starts the game, online or not. Linux: starts the game. Goes on when this app is closed."""
    secret = ""
    try:
        if WINDOWS:
            return subprocess.Popen([str(faceoff / "Faceoff.exe")], cwd=faceoff, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        more, width, height = script_settings(faceoff)
        log = faceoff / "play_log.txt"
        if log.is_file():
            os.replace(log, faceoff / "play_log_previous.txt")
        command = [str(faceoff / "kyty_emulator"), "--game", str(game), "--screen-width", width, "--screen-height", height]
        more.pop("CROSSCREASE_ONLINE_CONFIG", None)
        env = {k: v for k, v in os.environ.items() if k != "CROSSCREASE_ONLINE_CONFIG"} | more
        if online:
            secret, options = _sign_in(faceoff, game)
            env["CROSSCREASE_ONLINE_CONFIG"] = secret
            command = ["/bin/sh", "-c", UNTIL_THE_END, "sh", secret, *command, *options]
        with open(log, "wb") as out, open(faceoff / "play_log_errors.txt", "wb") as err:
            return subprocess.Popen(command + (["--game-patch", str(patch)] if patch else []), cwd=faceoff, env=env,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
    except OSError as e:
        if secret:
            Path(secret).unlink(missing_ok=True)
        raise Problem(f"Faceoff does not start: {e.strerror or e}") from e


def loaded(faceoff: Path, began: float) -> list[str] | None:
    """The patches Faceoff says it applied in the game started after `began`; None = it has said nothing yet."""
    log = faceoff / "play_log.txt"
    try:
        if log.stat().st_mtime < began - 1:
            return None
        with open(log, "rb") as fh:
            text = fh.read(8 << 20).decode("utf-8", "replace")
    except OSError:
        return None
    out = [line.split(APPLIED, 1)[1].strip() for line in text.splitlines() if APPLIED in line]
    return out or ([] if "Game cheat: waiting" in text or "Game cheat error" in text else None)
