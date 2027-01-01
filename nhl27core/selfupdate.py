"""Puts a newer version in the place of this one: download, compare, try, swap, start.

Only on the player's click. The file has to match the size and SHA-256 that GitHub lists for it, and the new version has to start
once (--check-start) before anything of the old one is touched. The old version is kept until the new one runs; if that
ends at once, the old one comes back.
  Linux    the AppImage is one file: it is replaced under its own name, so shortcuts stay.
  Windows  a running program's files can't be replaced. A copy of Python in update\\helper does it after the app has closed: this
           file is also that helper (python selfupdate.py --swap). Files of the player in the app's folder stay where they are.
Only Python's own library is used here."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXE = "NHL 27 Manager.exe"
FILES = {"linux": "NHL27-Manager-{}-linux-x86_64.AppImage", "windows": "NHL27-Manager-{}-windows.zip"}
FIRST = "runtime"                                            # swapped first: Windows refuses it while anything of the app still runs
PATIENCE = 90                                                # seconds
QUIET = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


class UpdateError(Exception):
    """Its text is shown to the player."""


class Stopped(Exception):
    pass


# ------------------------------------------------------------------ what is replaced
def image() -> Path | None:
    """The AppImage this program runs from."""
    file, inside = os.environ.get("APPIMAGE"), os.environ.get("APPDIR")
    if file and inside and ROOT.is_relative_to(Path(inside).resolve()) and Path(file).is_file():
        return Path(file).resolve()
    return None


def kind() -> str:
    """"linux" or "windows" when this copy can replace itself, else "" (run from the source, or a folder that can't be written)."""
    if sys.platform == "win32":
        if not (ROOT / EXE).is_file() or Path(sys.executable).resolve().parent != ROOT / FIRST:
            return ""
        try:
            (ROOT / "update").mkdir(exist_ok=True)
            probe = ROOT / "update/probe"
            probe.write_bytes(b"")
            probe.unlink()
            return "windows"
        except OSError:
            return ""
    f = image()
    return "linux" if f and os.access(f.parent, os.W_OK) and os.access(f, os.W_OK) else ""


def _beside(file: Path, what: str) -> Path:
    return file.with_name(f".{file.name}.{what}")


# ------------------------------------------------------------------ the download
def download(opened, target: Path, size: int, sha256: str, progress=lambda done: None, stopped=lambda: False) -> None:
    """`opened`: the answer of the server. `target` appears only when it is whole and right."""
    if shutil.disk_usage(target.parent).free < size * 4 + 50_000_000:
        raise UpdateError("not enough space on the drive")
    part, done, h = target.with_name(target.name + ".part"), 0, hashlib.sha256()
    try:
        with open(part, "wb") as out:
            while block := opened.read(1 << 18):
                if stopped():
                    raise Stopped
                done += len(block)
                if done > size:
                    break
                out.write(block)
                h.update(block)
                progress(done)
            out.flush()
            os.fsync(out.fileno())
        if done != size or h.hexdigest() != sha256:
            raise UpdateError("the download is damaged")
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)


# ------------------------------------------------------------------ unpack and try
def _try(command, version: str) -> None:
    """The new version has to start here, without a window, and to name itself."""
    try:
        r = subprocess.run([*map(str, command), "--check-start"], capture_output=True, text=True, errors="replace", timeout=180, stdin=subprocess.DEVNULL, **QUIET)
    except (OSError, subprocess.SubprocessError) as e:
        raise UpdateError("the new version does not start here") from e
    if r.returncode or f"NHL 27 Manager {version}" not in r.stdout.splitlines():
        print(f"update: {r.returncode} {r.stdout[-500:]} {r.stderr[-2000:]}", file=sys.stderr)
        raise UpdateError("the new version does not start here")


def _long(p: Path) -> str:
    return "\\\\?\\" + str(p) if os.name == "nt" and not str(p).startswith("\\\\") else str(p)      # also past 260 letters


def unpack(file: Path, folder: Path) -> None:
    """The zip without its outer folder."""
    with zipfile.ZipFile(file) as z:
        for i in z.infolist():
            top, _, rest = i.filename.partition("/")
            parts = rest.split("/")
            if i.is_dir() or not rest:
                continue
            if top != EXE[:-4] or any(x in ("", ".", "..") or "\\" in x or ":" in x for x in parts):
                raise UpdateError("the download is damaged")
            to = Path(_long(folder)).joinpath(*parts)
            to.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(to, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)


def prepare(what: str, version: str, fetched: Path) -> None:
    """From the finished download to a new version that has been tried and only needs the swap."""
    if what == "linux":
        fetched.chmod(image().stat().st_mode | 0o700)
        return _try([fetched], version)
    new = ROOT / "update/new"
    shutil.rmtree(_long(new), ignore_errors=True)
    unpack(fetched, new)
    fetched.unlink()
    if not (new / EXE).is_file() or not (new / "app/main.py").is_file():
        raise UpdateError("the download is damaged")
    _try([new / FIRST / "python.exe", new / "app/main.py"], version)


def target(what: str) -> Path:
    """Where the download goes: on the same drive, so that the swap is only a change of names."""
    return _beside(image(), "new") if what == "linux" else ROOT / "update/new.zip"


def clean(what: str) -> None:
    """After a stop or a failure: nothing of the new version stays."""
    if what == "linux":
        _beside(image(), "new").unlink(missing_ok=True)
    elif what == "windows":
        shutil.rmtree(_long(ROOT / "update"), ignore_errors=True)


# ------------------------------------------------------------------ swap and start
def swap_linux(args: list[str]) -> bool:
    """True: the new version runs and this one can close. False: it ended at once, and the old file is back."""
    file = image()
    new, old = _beside(file, "new"), _beside(file, "old")
    old.unlink(missing_ok=True)
    try:
        os.link(file, old)
    except OSError:                                          # a drive without links
        shutil.copy2(file, old)
    os.replace(new, file)
    env = {k: v for k, v in os.environ.items() if k not in ("APPIMAGE", "APPDIR", "ARGV0", "OWD")}
    try:
        p = subprocess.Popen([str(file), *args], start_new_session=True, stdin=subprocess.DEVNULL, env=env)
        if _runs(p, old):
            return True
    except OSError as e:
        print(f"update: {e}", file=sys.stderr)
    os.replace(old, file)
    return False


def _runs(p, old: Path) -> bool:
    """The new version takes the old one away when it has started (settle)."""
    end = time.monotonic() + PATIENCE
    while time.monotonic() < end:
        if not old.exists():
            return True
        if p.poll() is not None:
            return not old.exists()
        time.sleep(0.1)
    return True                                              # slow, but there


def hand_over(args: list[str]) -> None:
    """Windows: starts the helper, which waits until this program has closed."""
    up, runtime = ROOT / "update", ROOT / FIRST
    helper = up / "helper"
    shutil.rmtree(helper, ignore_errors=True)
    helper.mkdir(parents=True)
    for f in runtime.iterdir():
        if f.is_file():
            shutil.copy2(f, helper / f.name)
    shutil.copy2(__file__, helper / "selfupdate.py")
    (up / "swap.json").write_text(json.dumps({"root": str(ROOT), "args": args}), encoding="utf-8")
    hand_over.pipe = subprocess.Popen([str(helper / "pythonw.exe"), str(helper / "selfupdate.py"), "--swap", str(up / "swap.json")],
                                      stdin=subprocess.PIPE, cwd=str(helper), **QUIET).stdin      # it closes with this program


def _move(pairs, patience: float) -> list:
    """Renames all of them or, when one stays refused, none."""
    done, end = [], time.monotonic() + patience
    for a, b in pairs:
        while True:
            try:
                os.rename(a, b)
                done.append((a, b))
                break
            except OSError as e:
                if time.monotonic() < end:
                    time.sleep(0.25)
                    continue
                for x, y in reversed(done):
                    os.rename(y, x)
                raise UpdateError(f"files of the app are in use ({e.strerror})") from e
    return done


def swap_windows(root: Path, args: list[str], start=None) -> bool:
    """The helper's work. The new names take the place of the old ones; everything else in the folder stays."""
    up = root / "update"
    new, old = up / "new", up / "old"
    start = start or (lambda: subprocess.Popen([str(root / FIRST / "pythonw.exe"), str(root / "app/main.py"), *args], cwd=str(root)))
    shutil.rmtree(_long(old), ignore_errors=True)
    old.mkdir()
    names = sorted((p.name for p in new.iterdir()), key=lambda n: (n != FIRST, n == EXE, n))
    pairs = []
    for n in names:
        pairs += [(root / n, old / n)] if (root / n).exists() else []
        pairs += [(new / n, root / n)]
    why = ""
    try:
        done = _move(pairs, PATIENCE)
        try:
            if _runs(start(), old):
                return True
        except OSError as e:
            print(e, file=sys.stderr)
        why = "the new version does not start here"
        _move([(b, a) for a, b in reversed(done)], PATIENCE)
    except UpdateError as e:
        why = str(e)
    shutil.rmtree(old, ignore_errors=True)
    (up / "failed.txt").write_text(why, encoding="utf-8")
    start()
    return False


def settle() -> str:
    """At every start: the version before this one goes away. Returns why an update did not work, when the old version is back."""
    if sys.platform != "win32":
        f = image()
        if f:
            for what in ("old", "new", "new.part"):          # new: fetched, but the app was closed before the swap
                try:
                    _beside(f, what).unlink(missing_ok=True)
                except OSError:
                    pass
        return ""
    up, why = ROOT / "update", ""
    if not up.is_dir() or not (ROOT / EXE).is_file():
        return ""
    try:
        why = (up / "failed.txt").read_text(encoding="utf-8")
    except OSError:
        pass
    try:
        if (up / "old").is_dir():
            os.rename(up / "old", up / "gone")               # the sign the helper waits for
    except OSError:
        pass
    shutil.rmtree(_long(up), ignore_errors=True)             # the helper itself may still run: it goes at the next start
    return why


if __name__ == "__main__" and sys.argv[1:2] == ["--swap"]:
    try:
        os.read(0, 1)                                        # ends when the app has closed
    except OSError:
        pass
    job = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    swap_windows(Path(job["root"]), job["args"])
