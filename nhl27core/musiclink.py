"""The way to the music engine (music/engine.py), which runs as a program of its own. Nothing here needs Qt."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WAIT = 20                          # seconds an engine may take to start


class Problem(Exception):
    """Said to the player as it is."""


def command() -> list[str]:
    """What starts the engine. An AppImage closes its own files when its window ends, so the engine starts the whole file once more."""
    image, inside = os.environ.get("APPIMAGE"), os.environ.get("APPDIR")
    if image and inside and ROOT.is_relative_to(Path(inside).resolve()):
        return [image, "--music-engine"]
    return [sys.executable, *(["-I"] if sys.flags.isolated else []), str(ROOT / "app/main.py"), "--music-engine"]


class Link:
    def __init__(self, folder: Path, port: int | None = None):
        self.folder, self.port = Path(folder), port          # port: for the game; tests have one of their own
        self._lock = threading.Lock()
        self._conn = self._file = None
        self._token = ""

    def _open(self) -> bool:
        try:
            note = json.loads((self.folder / "engine.json").read_text(encoding="utf-8"))
            conn = socket.create_connection(("127.0.0.1", int(note["port"])), 2)
        except (OSError, ValueError, KeyError, TypeError):
            return False
        conn.settimeout(60)
        self._conn, self._file, self._token = conn, conn.makefile("rb"), str(note["token"])
        try:
            if self._say({"do": "here"}).get("ok"):
                return True
        except (OSError, ValueError):
            pass
        self._shut()                                         # the note of an engine that is gone, and the port is somebody else's now
        return False

    def _start(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        more = {"creationflags": 0x08000000 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
        with open(self.folder / "engine.log", "w", encoding="utf-8") as log:
            p = subprocess.Popen([*command(), "--folder", str(self.folder), *(["--port", str(self.port)] if self.port else [])],
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, **more)
        end = time.monotonic() + WAIT
        while time.monotonic() < end:
            if self._open():
                return
            if p.poll() not in (None, 0):
                break
            time.sleep(.1)
        raise Problem("The music part does not start")

    def _say(self, d: dict) -> dict:
        self._conn.sendall(json.dumps({**d, "token": self._token}).encode() + b"\n")
        line = self._file.readline()
        if not line:
            raise ConnectionError
        return json.loads(line)

    def ask(self, do: str, **more) -> dict:
        """One thing done by the engine, which is started when it is not there. Can take a moment: not for the window's own thread."""
        with self._lock:
            for again in (True, False):
                if self._conn is None and not self._open():
                    self._start()
                try:
                    got = self._say({"do": do, **more})
                    break
                except (OSError, ValueError) as e:
                    self._shut()
                    if not again:
                        raise Problem("The music part does not answer") from e
        if not got.get("ok"):
            raise Problem(got.get("error") or "The music part does not answer")
        return got

    def _shut(self) -> None:
        for x in (self._file, self._conn):
            try:
                if x:
                    x.close()
            except OSError:
                pass
        self._conn = self._file = None

    def close(self) -> None:
        """The window closes. The engine ends by itself, unless a game runs."""
        with self._lock:
            self._shut()
