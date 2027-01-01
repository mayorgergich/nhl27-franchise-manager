"""The app replaces itself: made-up versions in a temporary folder, nothing goes online. python -m unittest"""
import hashlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nhl27core import selfupdate as SU, updates as U                   # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="Mes apps é ")
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        for n in ("PATIENCE",):
            p = mock.patch.object(SU, n, 1)
            p.start()
            self.addCleanup(p.stop)


class Download(Base):
    def get(self, data, size=None, sha=None, **kw):
        SU.download(io.BytesIO(data), self.d / "new", size or len(data), sha or hashlib.sha256(data).hexdigest(), **kw)

    def test_whole(self):
        seen, data = [], os.urandom(700_000)
        self.get(data, progress=seen.append)
        self.assertEqual(((self.d / "new").read_bytes(), seen[-1]), (data, 700_000))

    def test_refused(self):
        for kw in ({"sha": "0" * 64}, {"size": 99}, {"size": 101}):
            with self.assertRaises(SU.UpdateError):
                self.get(b"x" * 100, **kw)
        with self.assertRaises(SU.Stopped):
            self.get(b"x" * 100, stopped=lambda: True)
        with mock.patch.object(SU.shutil, "disk_usage", lambda p: mock.Mock(free=1000)), self.assertRaises(SU.UpdateError):
            self.get(b"x" * 100)
        self.assertEqual(list(self.d.iterdir()), [])


class Package(unittest.TestCase):
    def test_what_github_lists(self):
        good = {"name": "a.zip", "size": 5, "digest": "sha256:" + "a" * 64}
        rel = [{"tag_name": "v1.2.3", "assets": [{"name": "b.zip", "size": 1, "digest": "sha256:" + "b" * 64}, good]}]
        with mock.patch.object(U, "fetch", lambda: rel):
            self.assertEqual(U.package("1.2.3", "a.zip"), (5, "a" * 64))
            for bad in ({"digest": None}, {"digest": "md5:1"}, {"size": "5"}, {"size": 9 ** 12}, {"name": "c.zip"}):
                rel[0]["assets"][1] = {**good, **bad}
                with self.assertRaises(LookupError):
                    U.package("1.2.3", "a.zip")


class Unpack(Base):
    def zip(self, *names):
        with zipfile.ZipFile(self.d / "z", "w") as z:
            for n in names:
                z.writestr(n, n)
        SU.unpack(self.d / "z", self.d / "new")

    def test_without_the_outer_folder(self):
        self.zip("NHL 27 Manager/app/main.py", "NHL 27 Manager/LICENSE")
        self.assertEqual((self.d / "new/app/main.py").read_text(), "NHL 27 Manager/app/main.py")

    def test_nothing_outside(self):
        for n in ("NHL 27 Manager/../../x", "other/x", "NHL 27 Manager//x", "NHL 27 Manager/C:/x"):
            with self.assertRaises(SU.UpdateError):
                self.zip(n)
        self.assertFalse((self.d.parent / "x").exists())


class SwapWindows(Base):
    """The helper's part, with files instead of programs."""
    def setUp(self):
        super().setUp()
        for v, at in (("old", self.d), ("new", self.d / "update/new")):
            for n in ("runtime/python.exe", "app/main.py", "LICENSE", SU.EXE, f"{v}-only/x"):
                (at / n).parent.mkdir(parents=True, exist_ok=True)
                (at / n).write_text(v)
        (self.d / "ffmpeg.exe").write_text("the player's")

    def now(self):
        return {(self.d / n).read_text() for n in ("runtime/python.exe", "app/main.py", "LICENSE", SU.EXE)}

    def test_swap(self):
        def start():
            os.rename(self.d / "update/old", self.d / "update/gone")        # what settle() does
            return mock.Mock(poll=lambda: None)
        self.assertTrue(SU.swap_windows(self.d, [], start))
        self.assertEqual((self.now(), (self.d / "ffmpeg.exe").read_text()), ({"new"}, "the player's"))

    def test_back_when_it_ends_at_once(self):
        seen = []

        def start():
            seen.append(self.now())
            return mock.Mock(poll=lambda: 3)
        self.assertFalse(SU.swap_windows(self.d, [], start))
        self.assertEqual((seen, self.now()), ([{"new"}, {"old"}], {"old"}))
        self.assertIn("does not start", (self.d / "update/failed.txt").read_text())

    def test_back_when_a_file_is_in_use(self):
        """Also when Windows refuses only a later one."""
        for name in ("runtime", "app", SU.EXE):
            real = os.rename

            def rename(a, b):
                if Path(a) == self.d / name:
                    raise PermissionError(13, "in use")
                real(a, b)
            with self.subTest(name), mock.patch.object(SU.os, "rename", rename):
                self.assertFalse(SU.swap_windows(self.d, [], lambda: mock.Mock(poll=lambda: 0)))
            self.assertEqual(self.now(), {"old"})
            self.assertEqual((self.d / "update/new/runtime/python.exe").read_text(), "new")


@unittest.skipIf(sys.platform == "win32", "the AppImage")
class SwapLinux(Base):
    def setUp(self):
        super().setUp()
        self.f = self.d / "Manager.AppImage"
        self.f.write_text("old")
        p = mock.patch.object(SU, "image", lambda: self.f)
        p.start()
        self.addCleanup(p.stop)

    def new(self, text):
        n = SU.target("linux")
        n.write_text("#!/bin/sh\n" + text)
        n.chmod(0o755)

    def test_swap(self):
        self.new('rm "$(dirname "$0")/.Manager.AppImage.old"; sleep 3\n')
        self.assertTrue(SU.swap_linux(["--mode", "rosters"]))
        self.assertIn("sleep", self.f.read_text())

    def test_back(self):
        self.new("exit 3\n")
        self.assertFalse(SU.swap_linux([]))
        self.assertEqual((self.f.read_text(), len(list(self.d.iterdir()))), ("old", 1))

    def test_try(self):
        self.new('printf "\\201\\377\\n"; printf "\\201" >&2; echo "NHL 27 Manager 1.2.3"\n')      # letters that are none
        SU.prepare("linux", "1.2.3", SU.target("linux"))
        with mock.patch("sys.stderr"), self.assertRaises(SU.UpdateError):
            SU.prepare("linux", "1.2.4", SU.target("linux"))

    def test_settle(self):
        for n in ("old", "new", "new.part"):
            SU._beside(self.f, n).write_text("x")
        self.assertEqual((SU.settle(), [p.name for p in self.d.iterdir()]), ("", ["Manager.AppImage"]))


class Source(unittest.TestCase):
    def test_a_copy_from_the_source_opens_the_page(self):
        self.assertEqual(SU.kind(), "")


if __name__ == "__main__":
    unittest.main()
