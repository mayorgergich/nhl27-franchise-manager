"""Folders, the running-game check, packing and folder swaps: no game and no save needed. python -m unittest"""
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nhl27core import container as C, emulator as E, gamedata, places, store  # noqa: E402


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()

    def make(self, *names, text=""):
        for n in names:
            p = self.d / n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")


class Places(Tmp):
    def setUp(self):
        super().setUp()
        self.make("Faceoff/Faceoff.exe", "Faceoff/builds/rc18/kyty_emulator.exe", "Faceoff/_SaveData/PPSA34063/BeAGM0/DATA",
                  "Faceoff/_SaveData/PPSA00001/other/DATA", "Games/NHL/Data/layout.toc", "Games/NHL/Patch/layout.toc")
        self.make("Faceoff/game_path.txt", text=str(self.d / "Games/NHL") + "\r\n")
        self.saves = self.d / "Faceoff/_SaveData/PPSA34063"

    def test_any_folder_of_the_setup_leads_to_the_saves(self):
        for sub in ("Faceoff", "Faceoff/_SaveData", "Faceoff/_SaveData/PPSA34063", "Faceoff/_SaveData/PPSA34063/BeAGM0",
                    "Faceoff/builds/rc18"):
            self.assertEqual(places.saves_in(self.d / sub), self.saves, sub)
        self.assertIsNone(places.saves_in(self.d / "Games"))

    def test_game(self):
        for sub in ("Games/NHL", "Games/NHL/Data", "Games", "Faceoff", "Faceoff/_SaveData"):
            self.assertEqual(places.game_in(self.d / sub), self.d / "Games/NHL", sub)
        self.assertIsNone(places.game_in(self.d / "Faceoff/builds/rc18/none"))

    def test_guess(self):
        with mock.patch.object(places, "_bases", lambda: [self.d]):
            self.assertEqual(places.guess(), (self.saves, self.d / "Games/NHL"))


class Running(Tmp):
    def lock(self, *emus):
        return E.lock_state(self.d / "Faceoff/_SaveData/PPSA34063", list(emus))

    def emu(self, exe, cwd=None, sure=True):
        exe, cwd = exe and Path(exe), cwd and Path(cwd)
        return E.Emulator(7, exe, cwd, E._roots(exe, cwd), sure)

    def test_faceoff_build_folder_owns_the_shared_saves(self):
        st = self.lock(self.emu(self.d / "Faceoff/builds/rc18/kyty_emulator.exe", sure=False))
        self.assertTrue(st.blocked and st.owner)

    def test_working_folder(self):
        self.assertTrue(self.lock(self.emu("/opt/emu/kyty_emulator", self.d / "Faceoff")).blocked)

    def test_another_emulator_with_its_own_saves(self):
        (self.d / "Other/_SaveData").mkdir(parents=True)
        st = self.lock(self.emu(self.d / "Other/kyty_emulator.exe", sure=False))
        self.assertFalse(st.blocked)
        self.assertEqual(len(st.others), 1)

    def test_unknown_counts_as_running(self):
        self.assertTrue(self.lock(self.emu(self.d / "Elsewhere/kyty_emulator.exe", sure=False)).blocked)
        self.assertTrue(self.lock(self.emu(None)).blocked)
        self.assertFalse(self.lock().blocked)

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_windows_process_list(self):
        with mock.patch.object(E, "NAME", Path(sys.executable).stem.lower()):
            found = E._windows()
        self.assertIn(os.getpid(), [e.pid for e in found])
        self.assertTrue(all(e.exe is None or e.exe.is_file() for e in found))


class Packing(unittest.TestCase):
    def test_every_encoder_gives_the_same_bytes(self):
        rnd = random.Random(27)
        words = [bytes(rnd.randbytes(rnd.randint(2, 12))) for _ in range(300)]
        for data in (b"", b"a", bytes(200_000), rnd.randbytes(150_000), b"".join(rnd.choices(words, k=60_000))):
            out = {f.__name__: f(data) for f in (C._lz4_module, C._lz4_library, C._lz4_command)}
            out = {k: v for k, v in out.items() if v is not None}
            self.assertTrue(out, "no LZ4 found")
            self.assertEqual(len(set(out.values())), 1, sorted(out))
            frame = C.lz4_compress(data)
            self.assertEqual((frame[4], frame[5]), (0x64, 0x40))
            self.assertEqual(C.lz4_frame_decompress(frame)[0], data)

    def test_checksums(self):
        self.assertEqual(C.crc_mpeg2(b"123456789"), 0x0376E6E7)
        self.assertEqual(C.xxh32(b""), 0x02CC5D05)


class Swaps(Tmp):
    """A save is replaced as a whole or not at all."""

    def setUp(self):
        super().setUp()
        self.make("saves/_SaveData/PPSA34063/BeAGM0/DATA", text="old")
        self.make("saves/_SaveData/PPSA34063/BeAGM0/sce_sys/param.bin", text="p")
        self.live = self.d / "saves/_SaveData/PPSA34063/BeAGM0"
        self.folder = store.SaveFolder(store.Home(self.d / "home"), self.live.parent, lock=lambda: E.LockState(False, None, [], []))
        self.stage = self.folder.staging("test")
        self.new = self.stage / "new/BeAGM0"
        self.new.parent.mkdir()
        store.write_tree({"DATA": b"new", "sce_sys/param.bin": b"p"}, self.new)
        self.old_hash, self.new_hash = store.slot_hash(self.live), store.slot_hash(self.new)

    def swap(self):
        self.folder._swap(self.stage, "BeAGM0", self.new, self.old_hash, self.new_hash, {})

    def state(self):
        return json.loads((self.stage / "journal.json").read_text(encoding="utf-8"))["state"]

    def test_names_have_forward_slashes(self):
        self.assertEqual(sorted(store.read_tree(self.live)), ["DATA", "sce_sys/param.bin"])

    def test_swap(self):
        self.swap()
        self.assertEqual((self.live / "DATA").read_bytes(), b"new")
        self.assertEqual((self.stage / "old/BeAGM0/DATA").read_bytes(), b"old")
        self.assertEqual(self.state(), "done")

    def test_the_old_save_comes_back_when_the_new_one_cannot_move_in(self):
        real = os.rename

        def rename(a, b):
            if Path(a) == self.new:
                raise PermissionError("in use")
            return real(a, b)
        with mock.patch.object(store.os, "rename", rename), self.assertRaises(store.SafetyError):
            self.swap()
        self.assertEqual(store.slot_hash(self.live), self.old_hash)
        self.assertEqual(self.state(), "rolled-back")

    def test_a_crash_between_the_two_moves_is_repaired_at_the_next_start(self):
        real, n = store.move, []

        def move(a, b):
            n.append(a)
            if len(n) == 2:
                raise KeyboardInterrupt
            return real(a, b)
        with mock.patch.object(store, "move", move), self.assertRaises(KeyboardInterrupt):
            self.swap()
        self.assertFalse(self.live.exists())
        self.assertEqual(len(self.folder.recover()), 1)
        self.assertEqual(store.slot_hash(self.live), self.new_hash)

    def test_running_game_blocks(self):
        self.folder._lock = lambda: E.LockState(True, E.Emulator(1, None, None), [], [])
        with self.assertRaises(store.SafetyError):
            self.swap()
        self.assertEqual(store.slot_hash(self.live), self.old_hash)

    def test_another_drive(self):
        """The app's folder on another drive: the new save is prepared next to _SaveData instead."""
        real, own = os.stat, self.folder.home.sub("staging")

        def stat(p, *a, **k):
            st = real(p, *a, **k)
            return mock.Mock(wraps=st, st_dev=st.st_dev + 1, st_mode=st.st_mode) if Path(p) == own else st
        with mock.patch.object(store.os, "stat", stat):
            self.assertEqual(self.folder.staging_dir(), self.d / "saves" / store.STAGING_NAME)


class GameData(Tmp):
    def test_shipped_files_hold_no_game_text(self):
        """Texts of the game are references ("@loc:ID@"), filled in from the player's own copy."""
        text = (gamedata.SHIPPED / "strategy.json").read_text(encoding="utf-8")
        self.assertGreater(text.count("@loc:"), 100)

    def test_ready_needs_every_file_of_this_version(self):
        from nhl27core.gamefiles import build as B
        with mock.patch.dict(os.environ, {"NHL27FM_GAMEDATA": str(self.d)}):
            self.assertFalse(gamedata.ready())
            for n in B.BUILDERS:
                self.make(n, text="{}")
            self.make("built.json", text=json.dumps({"format": B.FORMAT, "signature": []}))
            self.assertTrue(gamedata.ready())
            self.make("game/Data/layout.toc", text="x")
            self.assertFalse(gamedata.ready(self.d / "game"))            # the game was updated since
            self.assertTrue(gamedata.ready(self.d / "not plugged in"))


    def test_the_start_program_loads_nothing_of_the_game(self):
        """It runs before the player's game has been read: anything loaded then would keep its placeholders."""
        code = "import sys, app.main; from nhl27core import gamedata as g; print(sorted(g.unresolved), 'nhl27core.ratings' in sys.modules)"
        out = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); {code}"], capture_output=True, text=True,
                             env={**os.environ, "NHL27FM_GAMEDATA": str(self.d)})
        self.assertEqual(out.stdout.strip(), "[] False", out.stderr)


class Fonts(unittest.TestCase):
    def test_every_symbol_on_the_pages_is_in_a_shipped_font(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QGuiApplication, QRawFont
        app = QGuiApplication.instance() or QGuiApplication([])          # noqa: F841 (fonts need it)
        fonts = [QRawFont(str(f), 20) for f in (ROOT / "app/fonts").glob("*.ttf")]
        self.assertTrue(fonts and all(f.isValid() for f in fonts))
        for p in sorted((ROOT / "app").rglob("*.qml")):
            missing = {c for c in p.read_text(encoding="utf-8") if ord(c) > 126 and not any(f.supportsCharacter(ord(c)) for f in fonts)}
            self.assertEqual(missing, set(), p.name)


class Tables(unittest.TestCase):
    def test_tuning_table(self):
        """One table with two rows of 16-bit numbers, written by hand."""
        from nhl27core.gamefiles.tables import read_brk, s16
        head = bytes([3, 0, 0]) + struct.pack("<h", 1)
        name = struct.pack("<II", 1, 0)                                 # 16-bit, no name
        body = bytes([5]) + name + struct.pack("<I", 2 | 3 << 8) + struct.pack("<2H", 0, 2) + struct.pack("<3H", 7, 65535, 9)
        t, = read_brk(bytes([3, 0, 1]) + head[3:] + body)
        self.assertEqual((t.index, t.rows, [s16(r[0]) for r in t.cells], t.spans()), (5, 2, [[7, -1], [9]], [[7, 65535], [9]]))


@unittest.skipUnless(os.environ.get("NHL27FM_TEST_GAME"), "set NHL27FM_TEST_GAME to the game folder")
class RealGame(Tmp):
    def test_build(self):
        from nhl27core.gamefiles.build import BUILDERS, LOC, build
        build(os.environ["NHL27FM_TEST_GAME"], self.d)
        for n in BUILDERS:
            self.assertNotIn(LOC, (self.d / n).read_text(encoding="utf-8"), n)


if __name__ == "__main__":
    unittest.main()
