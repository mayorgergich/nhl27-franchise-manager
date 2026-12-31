#!/usr/bin/env python3
"""Builds the Windows zip: the app, a private copy of Python, and the parts of Qt the app uses. Runs on any system.

  python tools/build_windows.py            -> dist/NHL27-Franchise-Manager-<version>-windows.zip

The downloads are pinned with their SHA-256 and kept in dist/downloads.
"""
import hashlib
import json
import re
import shutil
import struct
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
NAME = "NHL 27 Franchise Manager"
PYTHON = ("python-3.14.10-embed-amd64.zip", "https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip",
          "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159")
WHEELS = {   # project: (version, file, sha256)
    "PySide6-Essentials": ("6.12.1", "pyside6_essentials-6.12.1-cp310-abi3-win_amd64.whl",
                           "b5b31abbf2d5c64e8b756d81b198744ef62b0a3c47f0e33ca87523fdd369a9ea"),
    "shiboken6": ("6.12.1", "shiboken6-6.12.1-cp310-abi3-win_amd64.whl",
                  "2f1946526681a6b18c5cb9bc3dd40c30d1eb1e074d5ae092ab05ecdd9b50b8ff"),
    "lz4": ("4.4.5", "lz4-4.4.5-cp314-cp314-win_amd64.whl",
            "92159782a4502858a21e0079d77cdcaade23e8a5d252ddf46b0652604300d7be"),
}
# Qt: the Python modules the app imports, the QML modules its pages import, and the plugins behind them. The DLLs follow
# from what these files link to.
QT_MODULES = ("QtCore", "QtGui", "QtNetwork", "QtQml", "QtQuick", "QtQuickControls2", "QtTest", "QtOpenGL", "QtWidgets")
QML = ("QtCore", "QtQml", "QtQml/Models", "QtQml/WorkerScript", "QtQuick", "QtQuick/Controls", "QtQuick/Controls/Basic",
       "QtQuick/Controls/Basic/impl", "QtQuick/Controls/impl", "QtQuick/Dialogs", "QtQuick/Dialogs/quickimpl", "QtQuick/Layouts",
       "QtQuick/Shapes", "QtQuick/Templates", "QtQuick/Window", "Qt/labs/folderlistmodel")
PLUGINS = ("platforms/qwindows.dll", "platforms/qoffscreen.dll", "imageformats/qsvg.dll", "imageformats/qjpeg.dll",
           "imageformats/qico.dll", "iconengines/qsvgicon.dll", "styles/qmodernwindowsstyle.dll")
START = '@echo off\r\nstart "" "%~dp0runtime\\pythonw.exe" "%~dp0app\\main.py" %*\r\n'


def fetch(name, url, sha):
    path = DIST / "downloads" / name
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        if url is None:
            project, version = next((p, v) for p, (v, f, _s) in WHEELS.items() if f == name)
            with urllib.request.urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=60) as r:
                url = next(u["url"] for u in json.load(r)["urls"] if u["filename"] == name)
        print("downloading", name)
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        sys.exit(f"{path} has the wrong checksum: delete it and try again")
    return zipfile.ZipFile(path)


def imports(b: bytes) -> list[str]:
    """The DLL names a Windows program or library links to (normal and delayed)."""
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    if b[pe:pe + 4] != b"PE\0\0":
        return []
    sections, opt = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    dirs = pe + 24 + (112 if struct.unpack_from("<H", b, pe + 24)[0] == 0x20B else 96)
    table = [struct.unpack_from("<IIII", b, pe + 24 + opt + 40 * i + 8) for i in range(sections)]

    def at(rva):
        for size, va, raw, ptr in table:
            if va <= rva < va + max(size, raw):
                return rva - va + ptr
        return None
    out = []
    for index, step, field in ((1, 20, 12), (13, 32, 4)):
        p = at(struct.unpack_from("<I", b, dirs + 8 * index)[0]) if struct.unpack_from("<I", b, dirs + 8 * index)[0] else None
        while p is not None:
            rva = struct.unpack_from("<I", b, p + field)[0]
            if not rva:
                break
            o = at(rva)
            out.append(b[o:b.index(b"\0", o)].decode("ascii"))
            p += step
    return out


def qt_files(z: zipfile.ZipFile) -> set[str]:
    names = set(z.namelist())
    want = {f"PySide6/{m}.pyd" for m in QT_MODULES} | {f"PySide6/plugins/{p}" for p in PLUGINS}
    want |= {n for n in names if re.fullmatch(r"PySide6/[^/]+\.py", n) or n in ("PySide6/PySide6_Essentials.json",)}
    for m in QML:
        want |= {n for n in names if n.rpartition("/")[0] == f"PySide6/qml/{m}" and not n.endswith(".qmltypes")}
        if m.startswith(("QtQuick/Controls/Basic", "QtQuick/Dialogs/quickimpl")):
            want |= {n for n in names if n.startswith(f"PySide6/qml/{m}/") and not n.endswith(".qmltypes")
                     and not re.search(r"/\+(?!Basic)", n)}
    missing = want - names
    if missing:
        sys.exit(f"not in the Qt package: {sorted(missing)}")
    dlls = {n.rpartition("/")[2].lower(): n for n in names if n.count("/") == 1 and n.endswith(".dll")}
    todo = [n for n in want if n.endswith((".dll", ".pyd"))]
    while todo:
        for d in imports(z.read(todo.pop())):
            n = dlls.get(d.lower())
            if n and n not in want:
                want.add(n)
                todo.append(n)
    return want


def main():
    version = re.search(r'APP_VERSION = "([^"]+)"', (ROOT / "nhl27core/store.py").read_text(encoding="utf-8"))[1]
    out = DIST / "windows" / NAME
    shutil.rmtree(out.parent, ignore_errors=True)
    runtime, site, lic = out / "runtime", out / "runtime/site-packages", out / "licenses"
    fetch(*PYTHON).extractall(runtime)
    pth = next(runtime.glob("python3*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\nsite-packages\n", encoding="ascii")
    lic.mkdir()
    shutil.move(runtime / "LICENSE.txt", lic / "Python.txt")
    for project, (_version, file, sha) in WHEELS.items():
        z = fetch(file, None, sha)
        keep = qt_files(z) if project.startswith("PySide6") else \
            {n for n in z.namelist() if not re.search(r"/tests?/|\.(pyi|lib|a|h|c)$|^bin/", n)}
        for n in sorted(keep):
            if ".dist-info/" not in n and not n.endswith("/"):
                z.extract(n, site)
        texts = [n for n in z.namelist() if re.search(r"\.dist-info/(licenses/|LICEN[CS]E|METADATA$)", n)
                 and not n.endswith(("/", "Qt-Commercial.txt"))]
        for n in texts:
            p = lic / project / n.split(".dist-info/", 1)[1].replace("licenses/", "")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(n))
    for f in sorted((ROOT / "tools/licenses").iterdir()):
        shutil.copy(f, lic / f.name)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    for d in ("app", "nhl27core"):
        shutil.copytree(ROOT / d, out / d, ignore=skip)
    shutil.copy(ROOT / "LICENSE", out / "LICENSE")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")                      # its pictures are only on the project's page
    (out / "README.md").write_text(re.sub(r"<!-- pictures -->.*?<!-- /pictures -->\n\n", "", readme, flags=re.S), encoding="utf-8")
    (out / f"{NAME}.cmd").write_bytes(START.encode("ascii"))
    target = DIST / f"NHL27-Franchise-Manager-{version}-windows.zip"
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out.parent).as_posix())
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"{target}  {target.stat().st_size / 1e6:.1f} MB, {size / 1e6:.0f} MB unpacked, "
          f"sha256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
