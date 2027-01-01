"""The files players double-click: the Windows .exe and what the Linux AppImage needs."""
import importlib.util
import os
import runpy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LLVM = all(shutil.which(t) for t in ("clang", "lld-link", "llvm-dlltool", "llvm-rc"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StartFiles(unittest.TestCase):
    @unittest.skipUnless(LLVM, "needs LLVM")
    def test_exe(self):
        b = load("build_windows", ROOT / "tools/build_windows.py")
        with tempfile.TemporaryDirectory() as tmp:
            made = []
            for d in "ab":
                p = Path(tmp) / d / f"{b.NAME}.exe"
                p.parent.mkdir()
                b.launcher(p, "1.2.3")
                made.append(p.read_bytes())
        self.assertEqual(made[0], made[1])                                 # the same sources, the same file
        self.assertEqual(sorted(b.imports(made[0])), ["kernel32.dll", "user32.dll"])
        self.assertIn("1.2.3".encode("utf-16-le"), made[0])

    def test_same_qt_on_both_systems(self):
        w, x = load("build_windows", ROOT / "tools/build_windows.py"), load("build_linux", ROOT / "tools/build_linux.py")
        self.assertEqual(w.QML, x.QML)
        self.assertLessEqual(set(w.QT_MODULES), set(x.QT_MODULES))
        for project in w.WHEELS:
            self.assertEqual(w.WHEELS[project][0], x.WHEELS[project][0], project)

    def test_restart(self):
        main = load("fm_main", ROOT / "app/main.py")
        clean = {k: v for k, v in os.environ.items() if k not in ("APPIMAGE", "APPDIR")}
        with mock.patch.dict(os.environ, clean, clear=True):
            self.assertEqual(main._again()[0], sys.executable)
            os.environ.update(APPIMAGE="/x/App.AppImage", APPDIR=str(ROOT))
            self.assertEqual(main._again(), ["/x/App.AppImage"])           # our own AppImage
            os.environ["APPDIR"] = "/somewhere/else"
            self.assertEqual(main._again()[0], sys.executable)             # started from another program's AppImage


@unittest.skipIf(sys.platform == "win32", "Linux")
class X11Libraries(unittest.TestCase):
    """tools/linux/sitecustomize.py: which copy of the small X11 libraries the AppImage takes."""

    def loaded(self, system):
        with tempfile.TemporaryDirectory() as tmp:
            x11, place = Path(tmp).resolve() / "x11", Path(tmp).resolve() / "a/b/c/d"
            x11.mkdir()
            place.mkdir(parents=True)
            (x11 / "order.txt").write_text("libxcb-xkb.so.1 libxkbcommon.so.0 libxkbcommon-x11.so.0")
            shutil.copy(ROOT / "tools/linux/sitecustomize.py", place)
            got = []

            def cdll(source, mode=0):
                if "/" not in source and source not in system:
                    raise OSError(source)
                got.append(("own " if "/" in source else "system ") + Path(source).name)
            with mock.patch("ctypes.CDLL", cdll):
                runpy.run_path(str(place / "sitecustomize.py"))
            return got

    def test_keyboard_libraries_come_as_a_pair(self):
        xkb, x11 = "libxkbcommon.so.0", "libxkbcommon-x11.so.0"
        self.assertEqual(self.loaded({"libxcb-xkb.so.1", xkb, x11}), ["system libxcb-xkb.so.1", "system " + x11])
        for system in (set(), {xkb}):                      # {xkb}: the mix of both crashed (seen 2026-12-31)
            self.assertEqual(self.loaded(system), ["own libxcb-xkb.so.1", "own " + xkb, "own " + x11])


if __name__ == "__main__":
    unittest.main()
