"""The debug log, and the problem report made from it. Nothing here opens a connection: a report is a text file, and the player sends it.

DEBUG LOG is off until the player switches it on ("debug_log" in settings.json). Then each start of the app writes one file in
<home>/debug: the pages that were open, the messages that were shown, and errors. Every line goes through nhl27core.privacy before
it is on the disk, and the time is counted from the start of the app: neither a name nor an hour of the day is in there.
Errors are also kept in <home>/app.log, with the switch off too, and masked the same way.

`Report.parts` are the texts the player sees before anything is saved; `Report.text` is the file, letter for letter."""
from __future__ import annotations

import os
import re
import sys
import threading
import time
import traceback
from pathlib import Path
from urllib.parse import urlencode

from . import privacy, updates

FOLDER, REPORTS = "debug", "reports"
KEEP, LIMIT = 5, 1_000_000                       # files; letters in one of them
APP_LOG = 500_000                                # then its older half goes
MASKED = "Every word that is not the app's own is masked.\n"            # the first line of app.log
NAME = re.compile(r"debug-\d{1,6}\.txt")
TAIL = {"ERRORS": 20_000, "DEBUG LOG": 60_000, "MUSIC LOG": 60_000}      # letters of each in a report: the newest
ISSUES = f"https://github.com/{updates.REPO}/issues/new"


def _private_file(path: Path, mode="a"):
    """Only the player's own account can read it (Linux; on Windows the folder is the account's own anyway)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | (os.O_APPEND if mode == "a" else os.O_TRUNC), 0o600)
    if os.name == "posix":
        os.fchmod(fd, 0o600)                     # also one that was there before
    return os.fdopen(fd, mode, encoding="utf-8", newline="\n")


def _private_folder(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        path.chmod(0o700)
    return path


class DebugLog:
    def __init__(self):
        self.root, self.on, self._file, self._size, self._f = None, False, None, 0, None
        self._lock, self._start, self._in = threading.RLock(), time.monotonic(), threading.local()

    def open(self, root: Path, on: bool):
        self.root = Path(root)
        self._old_lines()
        self.switch(on)

    def _old_lines(self):
        """app.log of a version that did not mask: cleaned once."""
        try:
            path = self.root / "app.log"
            if path.is_file() and os.name == "posix":
                path.chmod(0o600)
            if path.is_file() and not _read(path, whole=True).startswith(MASKED):
                text = _read(path, 100_000)
                text = self.filter().clean(text if path.stat().st_size <= 100_000 else text.split("\n", 1)[-1])      # no half line: the start of a folder would be missing
                with _private_file(path, "w") as f:
                    f.write(MASKED + text.rstrip("\n") + "\n")
        except Exception:                        # noqa: BLE001
            pass

    def filter(self) -> privacy.Filter:
        if self._f is None:
            self._f = privacy.Filter()
        return self._f

    def switch(self, on: bool):
        with self._lock:
            if on == self.on:
                return
            self.on = on
            if self._file:
                self._file.close()
            self._file, self._size = None, 0
            if on:
                self.say("start", head())

    def say(self, kind: str, text="", raw=False):
        """One thing that happened. Never raises: a log must not break the app."""
        if not self.on or getattr(self._in, "busy", False):
            return
        self._in.busy = True
        try:
            with self._lock:
                if not self._file:
                    self._file = self._new()
                t = int(time.monotonic() - self._start)
                lines = self.filter().clean(text).split("\n")
                out = f"{t // 60:3}:{t % 60:02}  {kind:8} " + "\n                 ".join(lines) + "\n"
                if self._size <= LIMIT:
                    self._size += len(out)
                    self._file.write(out if self._size <= LIMIT else "The log is full.\n")
                    self._file.flush()
        except Exception:                        # noqa: BLE001  a full disk, a folder that is gone
            pass
        finally:
            self._in.busy = False

    def _new(self):
        d = _private_folder(self.root / FOLDER)
        have = files(self.root)
        for old in have[:max(0, len(have) - KEEP + 1)]:
            old.unlink(missing_ok=True)
        return _private_file(d / f"debug-{number(have[-1]) + 1 if have else 1}.txt", "w")

    def error(self, text: str):
        """Into app.log, always, and into the debug log."""
        try:
            with self._lock:
                path = self.root / "app.log"
                if path.is_file() and path.stat().st_size > APP_LOG:
                    keep = path.read_text(encoding="utf-8", errors="replace")[-APP_LOG // 2:].split("\n", 1)[-1]
                    with _private_file(path, "w") as f:
                        f.write(MASKED + keep)
                path.parent.mkdir(parents=True, exist_ok=True)
                new = not path.is_file()
                with _private_file(path) as f:
                    f.write(MASKED if new else "")
                    f.write(self.filter().clean(text.rstrip("\n")) + "\n")
        except Exception:                        # noqa: BLE001
            pass
        self.say("error", text.rstrip("\n"))

    def delete(self):
        """Every log and every saved report."""
        with self._lock:
            if self._file:
                self._file.close()
            self._file, self._size = None, 0
            for f in [*files(self.root), self.root / "app.log", *(self.root / REPORTS).glob("nhl27-manager-report*.txt")]:
                f.unlink(missing_ok=True)


LOG = DebugLog()


def number(path: Path) -> int:
    return int(path.stem.split("-")[1])


def files(root: Path) -> list[Path]:
    d = Path(root) / FOLDER
    return sorted((f for f in d.iterdir() if NAME.fullmatch(f.name)), key=number) if d.is_dir() else []


class Tee:
    """stderr or stdout: what the program prints goes there as before, and whole lines into the debug log. Without a console (Windows) there is no `old`."""
    encoding, errors = "utf-8", "replace"

    def __init__(self, old, kind):
        self.old, self.kind, self._rest = old, kind, ""

    def write(self, text):
        if self.old:
            self.old.write(text)
        if LOG.on and not getattr(LOG._in, "busy", False):
            *lines, self._rest = (self._rest + text).split("\n")
            self._rest = self._rest[-4000:]
            if lines := [x for x in lines if x.strip()]:
                LOG.say(self.kind, "\n".join(lines))
        return len(text)

    def flush(self):
        if self.old:
            self.old.flush()

    def isatty(self):
        return False

    def reconfigure(self, **how):
        if hasattr(self.old, "reconfigure"):
            self.old.reconfigure(**how)

    def fileno(self):
        if self.old:
            return self.old.fileno()
        raise OSError("no console")


def catch_errors():
    """Errors that no part of the app expected: until now they went to a console that nobody has on Windows."""
    def crash(kind, e, tb, where=""):
        if issubclass(kind, KeyboardInterrupt):
            return sys.__excepthook__(kind, e, tb)
        text = "".join(traceback.format_exception(kind, e, tb))
        if sys.__stderr__:
            sys.__stderr__.write(text)
        LOG.error(where + text)
    sys.excepthook = crash
    threading.excepthook = lambda a: crash(a.exc_type, a.exc_value, a.exc_traceback, "in a thread\n") if a.exc_type is not SystemExit else None
    sys.stderr, sys.stdout = Tee(sys.stderr, "says"), Tee(sys.stdout, "says")


def package() -> str:
    from . import selfupdate
    return {"windows": "Windows download", "linux": "AppImage"}.get(selfupdate.kind(), "program files")


def head() -> str:
    return f"NHL 27 Manager {_version()}, {package()}, {privacy.system()}"


def _version() -> str:
    from .store import APP_VERSION               # not at the top: the start program has no game data yet, and store reads some
    return APP_VERSION


# ---------------------------------------------------------------------- the report
def _tail(text: str, size: int) -> str:
    return text if len(text) <= size else "(older lines left out)\n" + text[-size:].split("\n", 1)[-1]


def _read(path: Path, size=2_000_000, whole=False) -> str:
    """The end of a file; whole: its first letters."""
    try:
        with open(path, "rb") as f:
            if whole:
                return f.read(200).decode("utf-8", "replace")
            f.seek(max(0, os.fstat(f.fileno()).st_size - size))
            return f.read(size).decode("utf-8", "replace")
    except OSError:
        return ""


class Report:
    """parts: [(key, title, text, chosen)]. Everything is masked here once more. A number means the same word within one part only."""

    def __init__(self, root: Path, facts: list[tuple[str, str]], music: Path | None = None, own=()):
        f = privacy.Filter(own)
        self.facts = [(f.clean(k), f.clean(v)) for k, v in facts]
        debug = files(root)
        found = [("SYSTEM", "\n".join(f"{k}: {v}" for k, v in self.facts), True), ("ERRORS", f.clean(_tail(_read(Path(root) / "app.log").removeprefix(MASKED), TAIL["ERRORS"])), True),
                 ("DEBUG LOG", f.clean(_tail(_read(debug[-1]), TAIL["DEBUG LOG"]), log=True) if debug else "", True), ("MUSIC LOG", self._music(f, music), False)]
        self.parts = [(k, text.strip("\n"), on) for k, text, on in found if text.strip()]

    @staticmethod
    def _music(f, folder) -> str:
        """The newest match log and what the music engine said. No hour of the day: minutes since the first line."""
        if not folder:
            return ""
        logs = sorted((Path(folder) / "match-logs").glob("match-*.txt"))
        out, first = [], None
        for line in _tail(_read(logs[-1]), TAIL["MUSIC LOG"]).split("\n") if logs else ():
            if m := re.match(r"(\d\d):(\d\d):(\d\d)\s+(.*)$", line):
                t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
                first = t if first is None else first
                t = (t - first) % 86400
                line = f"{t // 60:3}:{t % 60:02}  {m[4]}"
            out.append(re.sub(r"(match log) of \d{4}-\d\d-\d\d", r"\1", line))
        engine = _tail(_read(Path(folder) / "engine.log"), 10_000)
        return f.clean("\n".join(out), log=True) + (f.clean("\n\nMUSIC ENGINE\n" + engine) if engine.strip() else "")

    def text(self, chosen) -> str:
        return "\n\n".join(["NHL 27 Manager: problem report\nEvery word that is not the app's own is masked: <1>, <2> ...", *(f"=== {k} ===\n{text}" for k, text, _ in self.parts if k in chosen)]) + "\n"

    def save(self, root: Path, chosen) -> Path:
        path = Path(root) / REPORTS / "nhl27-manager-report.txt"
        _private_folder(path.parent)
        with _private_file(path, "w") as f:
            f.write(self.text(chosen))
        return path


def issue_address(facts: list[tuple[str, str]]) -> str:
    """GitHub's form for a new issue with the versions filled in. Only these few lines are in the address, never a log: GitHub and the browser's history see it before the player presses Submit."""
    body = "\n".join(["**What happened?**", "", "", "**What did you do before, step by step?**", "", "", "**What did you expect?**", "", "", "**Report file**", "Drag `nhl27-manager-report.txt` in here.",
                      "Everybody can read this issue: no names, passwords or Faceoff ID files, please.", "", "**Versions**", *(f"- {k}: {v}" for k, v in facts)])
    return ISSUES + "?" + urlencode({"body": body})
