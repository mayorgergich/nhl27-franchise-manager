"""Is NHL 27 running, and does it use this save folder?

The emulator keeps its saves in `_SaveData`, either in its working folder or in the folder it is installed in; Faceoff
keeps several emulator builds in `builds/<name>/` that share the `_SaveData` next to Faceoff.exe. A process therefore owns
a save folder when a `_SaveData` in its working folder, its program folder, or up to two folders above that contains it.
When that can't be worked out, the process counts as the owner: better a refused write than a broken save.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROC = Path("/proc")
NAME = "kyty_emulator"


@dataclass
class Emulator:
    pid: int
    exe: Path | None
    cwd: Path | None
    save_roots: list = field(default_factory=list)
    sure: bool = True                   # False: its working folder is not known (Windows, Wine)

    def label(self) -> str:
        where = self.cwd or (self.exe.parent if self.exe else None)
        return f"pid {self.pid} in {where}" if where else f"pid {self.pid}"


@dataclass
class LockState:
    blocked: bool                       # True: no writes into this save folder now
    owner: Emulator | None              # the emulator that owns the folder
    others: list                        # emulators running with their own save folders
    unknown: list                       # emulators whose folders couldn't be read (they block)

    @property
    def text(self) -> str:
        if self.owner:
            return f"NHL 27 is running on this save folder ({self.owner.label()})"
        if self.unknown:
            return "an emulator is running and its save folder can't be determined"
        if self.others:
            return "NHL 27 is closed here (another emulator runs with its own saves: " + \
                ", ".join(e.label() for e in self.others) + ")"
        return "NHL 27 is closed"


def _readlink(p: Path) -> Path | None:
    try:
        return Path(os.readlink(p))
    except OSError:
        return None


def _roots(exe: Path | None, cwd: Path | None) -> list[Path]:
    bases = ([cwd] if cwd else []) + ([exe.parent, *list(exe.parent.parents)[:2]] if exe else [])
    return [(b / "_SaveData").resolve(strict=False) for b in dict.fromkeys(bases)]


def _linux(proc: Path) -> list[Emulator]:
    out = []
    try:
        entries = list(proc.iterdir())
    except OSError:
        return out
    for d in entries:
        if not d.name.isdigit():
            continue
        try:
            comm = (d / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if not comm.startswith(NAME):
            continue
        exe, cwd = _readlink(d / "exe"), _readlink(d / "cwd")
        wine = comm != NAME                                    # "kyty_emulator.e": the Windows build under Wine
        if exe is not None:
            exe = None if wine else Path(str(exe).removesuffix(" (deleted)"))
        out.append(Emulator(int(d.name), exe, cwd, _roots(exe, cwd), sure=not wine))
    return out


def _windows() -> list[Emulator]:
    import ctypes
    from ctypes import wintypes as w

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("th32ProcessID", w.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", w.DWORD), ("cntThreads", w.DWORD), ("th32ParentProcessID", w.DWORD),
                    ("pcPriClassBase", w.LONG), ("dwFlags", w.DWORD), ("szExeFile", w.WCHAR * 260)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = k.OpenProcess.restype = w.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    snap = k.CreateToolhelp32Snapshot(0x2, 0)                   # every process
    if snap in (None, w.HANDLE(-1).value):
        return [Emulator(0, None, None, sure=False)]            # can't tell: counts as running
    out = []
    try:
        e = Entry(dwSize=ctypes.sizeof(Entry))
        more = k.Process32FirstW(snap, ctypes.byref(e))
        while more:
            if e.szExeFile.lower() == NAME + ".exe":
                exe, h = None, k.OpenProcess(0x1000, False, e.th32ProcessID)      # QUERY_LIMITED_INFORMATION
                if h:
                    buf, size = ctypes.create_unicode_buffer(32768), w.DWORD(32768)
                    if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                        exe = Path(buf.value)
                    k.CloseHandle(h)
                out.append(Emulator(e.th32ProcessID, exe, None, _roots(exe, None), sure=False))
            more = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return out


def find_emulators(proc: Path = PROC) -> list[Emulator]:
    return _windows() if sys.platform == "win32" else _linux(proc)


def lock_state(save_dir: Path, emulators: list[Emulator] | None = None) -> LockState:
    save_dir = Path(save_dir).resolve(strict=False)
    emus = find_emulators() if emulators is None else emulators
    owner, others, unknown = None, [], []
    for e in emus:
        if any(save_dir.is_relative_to(r) for r in e.save_roots):
            owner = owner or e
        elif (e.sure and e.cwd is not None and e.exe is not None) or any(r.is_dir() for r in e.save_roots):
            others.append(e)                                    # it uses saves of its own
        else:
            unknown.append(e)
    return LockState(bool(owner or unknown), owner, others, unknown)
