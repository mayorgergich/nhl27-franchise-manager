"""The debug log and the problem report (nhl27core/debuglog.py): nothing private on the disk, in the report or in GitHub's address. All names are made up."""
import io
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from nhl27core import debuglog as D
from tests.test_privacy import LINES, SECRET


class Logs(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root, self.log = Path(t.name) / "home of Opa", D.DebugLog()
        self.log.open(self.root, False)
        p = mock.patch.object(D, "LOG", self.log); p.start(); self.addCleanup(p.stop); self.addCleanup(lambda: self.log.switch(False))

    def clean(self, text):
        for w in SECRET:
            self.assertNotIn(w.lower(), text.lower())

    def test_off_writes_nothing(self):
        self.log.say("page", "presets")
        self.assertFalse((self.root / D.FOLDER).exists())

    def test_every_log_is_masked_on_the_disk(self):
        self.log.switch(True)
        for x in LINES:
            self.log.say("shows", x); self.log.error(x)
        for f in [*D.files(self.root), self.root / "app.log"]:
            self.clean(f.read_text(encoding="utf-8"))
            if os.name == "posix":
                self.assertEqual(f.stat().st_mode & 0o77, 0)               # only the player's own account
        self.assertNotRegex(D.files(self.root)[0].read_text(encoding="utf-8"), r"20\d\d-\d\d")

    def test_an_old_log_is_masked_once(self):
        f = self.root / "app.log"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("\n".join(LINES), encoding="utf-8"); f.chmod(0o644)
        D.DebugLog().open(self.root, False); first = f.read_text(encoding="utf-8")
        self.clean(first); self.assertTrue(first.startswith(D.MASKED))
        D.DebugLog().open(self.root, False); self.assertEqual(f.read_text(encoding="utf-8"), first)
        if os.name == "posix":
            self.assertEqual(f.stat().st_mode & 0o77, 0)

    def test_five_files_and_a_limit(self):
        for _ in range(8):
            self.log.switch(True); self.log.switch(False)
        self.assertEqual([D.number(f) for f in D.files(self.root)], [4, 5, 6, 7, 8])
        with mock.patch.object(D, "LIMIT", 2000):
            self.log.switch(True)
            for _ in range(200):
                self.log.say("page", "presets tuning")
        text = D.files(self.root)[-1].read_text(encoding="utf-8")
        self.assertLess(len(text), 2100); self.assertEqual(text.count("The log is full."), 1)
        with mock.patch.object(D, "APP_LOG", 3000):
            for _ in range(200):
                self.log.error("the download did not get through")
        self.assertLess((self.root / "app.log").stat().st_size, 3200)

    def test_a_full_disk_breaks_nothing(self):
        self.log.switch(True)
        with mock.patch.object(D, "_private_file", side_effect=OSError("full")):
            self.log.switch(False); self.log.switch(True); self.log.say("page", "x"); self.log.error("x")

    def test_errors_are_caught(self):
        keep = sys.excepthook, threading.excepthook, sys.stderr, sys.stdout
        try:
            with mock.patch.object(sys, "__stderr__", None):               # Windows without a console
                sys.stderr = sys.stdout = None
                D.catch_errors(); self.log.switch(True)
                print("the update check", file=sys.stderr)

                def bad():
                    raise ValueError("cannot read /home/sarah k/Opa.txt")
                t = threading.Thread(target=bad); t.start(); t.join()
        finally:
            sys.excepthook, threading.excepthook, sys.stderr, sys.stdout = keep
        text = (self.root / "app.log").read_text(encoding="utf-8")
        self.assertIn("ValueError: cannot read <folder>", text); self.clean(text)
        self.assertIn("the update check", D.files(self.root)[0].read_text(encoding="utf-8"))

    def test_report(self):
        music = self.root / "music"; (music / "match-logs").mkdir(parents=True)
        (self.root / "app.log").write_text("\n".join(LINES), encoding="utf-8")                          # by an older version, not masked
        (self.root / D.FOLDER).mkdir(); (self.root / D.FOLDER / "debug-1.txt").write_text("\n".join(LINES), encoding="utf-8")      # somebody wrote into it
        (self.root / D.FOLDER / "private.txt").write_text("Opa")
        (music / "engine.log").write_text("\n".join(LINES), encoding="utf-8")
        (music / "match-logs/match-2027-01-01_21-03-04.txt").write_text("NHL 27 Manager 0.18.0, match log of 2027-01-01\n21:03:04             the game is connected\n21:05:10  P1 19:58    WHISTLE\n"
                                                                       "00:00:09  P2 1:00     scorer: Sarah Smith\n" + "\n".join(LINES), encoding="utf-8")
        r = D.Report(self.root, [("System", "Windows 11"), ("Window", "Opa Smith")], music)
        self.assertEqual([(k, on) for k, _, on in r.parts], [("SYSTEM", True), ("ERRORS", True), ("DEBUG LOG", True), ("MUSIC LOG", False)])
        everything = {k for k, *_ in r.parts}
        text = r.text(everything); self.clean(text)
        self.assertIn("  2:06  P1 19:58    WHISTLE", text); self.assertNotIn("21:0", text); self.assertNotIn("2027-01-01", text)
        self.assertIn("177:05  P2", text)                                   # past midnight
        self.assertNotIn("=== MUSIC LOG", r.text({"SYSTEM"})); self.assertNotIn("=== ERRORS", r.text({"SYSTEM"}))
        path = r.save(self.root, everything)
        self.assertEqual(path.read_bytes(), text.encode())                  # the file is the text on the screen, letter for letter
        self.assertEqual(path.name, "nhl27-manager-report.txt")

    def test_githubs_form(self):
        r = D.Report(self.root, [("NHL 27 Manager", "0.18.0"), ("System", "Windows 11 (build 26100)")])
        u = urlsplit(D.issue_address(r.facts)); body = parse_qs(u.query)["body"][0]
        self.assertEqual((u.scheme, u.netloc, u.path, set(parse_qs(u.query))), ("https", "github.com", "/mayorgergich/nhl27-franchise-manager/issues/new", {"body"}))
        self.assertIn("- System: Windows 11 (build 26100)", body); self.assertLess(len(u.query), 2000)

    def test_delete(self):
        self.log.switch(True); self.log.error("x"); D.Report(self.root, [("a", "b")]).save(self.root, {"SYSTEM"})
        (self.root / "settings.json").write_text("{}")
        self.log.delete()
        self.assertEqual([f.name for f in self.root.rglob("*") if f.is_file()], ["settings.json"])
        self.log.say("page", "presets"); self.assertEqual(len(D.files(self.root)), 1)        # goes on, in a new file

    def test_no_connection(self):
        """Neither module can send anything."""
        for m in ("debuglog", "privacy"):
            code = (D.Path(D.__file__).parent / f"{m}.py").read_text(encoding="utf-8")
            for word in ("urlopen", "urllib.request", "http.client", "create_connection", "socket.socket", "requests", "subprocess"):
                self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
