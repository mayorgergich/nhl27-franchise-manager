"""What may leave the computer in a problem report (nhl27core/privacy.py). All names here are made up."""
import unittest

from nhl27core import privacy as P

SECRET = ("Jürgen", "Müller", "Opa", "sarah", "Hochzeit", "wedding", "Smith", "Kevin", "Shaughnessy", "ghp_ab12", "9f86d0", "192.168", "555-0199", "山田", "太郎", "Bob", "x.co.uk", "aa:bb", "Uncle", "Mark", "John", "76561198", "Johnson", "1985", "12345678", "24691356", "4111", "0199", "22:14", "19-03", "10:14", "Jan ", "fe80", "dd-ee", "Lied")
LINES = [r"[qt warning] file:///C:/Users/Jürgen Müller/AppData/Local/NHL 27 Manager/app/qml/MusicPage.qml:53: TypeError: Cannot read property 'title' of undefined",
         "file:///home/sarah k/Opa/x.wav", r"[WinError 3] Das System kann den Pfad nicht finden: 'D:\\Spiele von Opa\\NHL 27\\Data'",
         "[Errno 13] Permission denied: '/home/sarah/Musik/Mom & Dad wedding.mp3'", "file not found, left out: /run/media/sarah k/USB Stick/x y.wav", r"NOT SAVED: \\NAS-SMITH\games\Smith could not be written",
         "scorer: Kevin O'Shaughnessy", "scorer: John Mark", "song [3] Hot Song, Whistles, 30 s  ->  YOURS: Sarahs Hochzeit.mp3", "mail a.b-c@x.co.uk or +1 (604) 555-0199, ip 192.168.1.20, mac aa:bb:cc:dd:ee:ff",
         "token=ghp_ab12CD34ef56 key 9f86d081884c7d659a2feaa0c55ad015", "山田太郎 のセーブ", "~/Music/Opa/a.mp3", "Roster 'Uncle Bob's league' SAVED", "C:/a Opa/c Smith.txt, next", "account 76561198012345678",
         "fe80::1ff:fe23:4567:890a", "SARAH\u200b\u202eSMITH", "relative Opa/Lieder/Hochzeit.mp3", "\\\\?\\C:\\Users\\Opa\\x", "nhl27://open/Opa/Smith", r"C:\Users\Opa" + "\r\n" + "Smith",
         "cannot open '/Dauerwerbesendung-Aufnahmen-2026.mp3'", "not found: ~/Hochzeitslied_von_Oma.mp3", "STEAM_0:1:12345678", "[U:1:24691356]", "userdata\\24691356\\config", "v76561198012345678a", "604/555/0199", "604_555_0199",
         "555-0199", "card 4111_1111_1111_1111", "01/02/1985 born 19850212", "192.168.1.20_x", "ip192.168.1.20", "snapshot taken: BeAGM8 at Jan 1, 22:14", "2027-01-01 22:14:03", "2027-01-01T22:14:03Z",
         "Fri Jan  1 22:14:03 2027", "at 10:14 PM", "match-2027-01-01_19-03-22.txt", "scorer: Mark Johnson", "Roster 'JOHN' SAVED", "JOHNSON", "..\\john\\music\\team.mp3", "a/home/john/team", "/home/john/it's John's home/team song.mp3",
         "fe80::1", "aa-bb-cc-dd-ee-ff", "Mu\u0308ller"]


class Masks(unittest.TestCase):
    def setUp(self):
        self.f = P.Filter()

    def test_nothing_private_stays(self):
        out = [self.f.clean(x) for x in LINES]
        for line, got in zip(LINES, out):
            for word in SECRET:
                self.assertNotIn(word.lower(), got.lower(), line)
            self.assertEqual(self.f.clean(got), got)                       # a second pass changes nothing

    def test_what_helps_stays(self):
        for x, want in {"PermissionError: [Errno 13] Permission denied": None, "exit code 0xC0000005 at 1920x1080": None, "the download did not get through": None, "exit code -1073741819": "exit code 0xC0000005", "NOT SAVED: C:\\Users\\Opa\\x.json: No space left on device": "NOT SAVED: <folder>: No space left on device",
                        "'/home/opa/x.json' could not be written: disk full": "'<folder>' could not be written: disk full", "MATCH: Washington Capitals at San Jose Sharks": None,
                        "qrc:/qt/qml/QtQuick/Controls/MusicPage.qml:1234:567: Unable to assign": "MusicPage.qml:1234:567: Unable to assign", "error: the file could not be written": None, "Windows 11 (build 26100)": None,
                        "[qt warning] file:///C:/Users/Opa Smith/app/qml/MusicPage.qml:53: TypeError": "[qt warning] MusicPage.qml:53: TypeError",
                        '  File "C:\\Users\\Opa\\NHL 27 Manager\\nhl27core\\faceoff.py", line 62, in build_folder': "  File faceoff.py, line 62, in build_folder"}.items():
            self.assertEqual(self.f.clean(x).replace('"', ""), want or x)

    def test_same_word_same_number(self):
        a, b, c = (self.f.clean(x) for x in ("left out: wedding.mp3", "left out: hochzeit.mp3", "left out: wedding.mp3"))
        self.assertEqual(a, c); self.assertNotEqual(a, b); self.assertTrue(a.endswith(".mp3"))

    def test_words_of_this_computer(self):
        f = P.Filter(own=["Game Roster", "x"])                             # every word is known to the app, the whole is the player's name for it
        self.assertEqual(f.clean("GAME ROSTER saved, roster game"), "<1> saved, roster game")
        self.assertEqual(f.clean("game_roster Game  Roster /home/x/Game Roster/game"), "<1> <1> <folder>")
        self.assertEqual(P.Filter(own=["error"]).clean("error in file"), "error in file")
        self.assertFalse(P.personal() & {"pc", "user", ""})

    def test_clock_of_the_log(self):
        for x in ("  2:06  P1 19:58    WHISTLE", "103:22  page     presets"):
            self.assertEqual(self.f.clean(x, log=True), x)
        self.assertEqual(self.f.clean("22:14  the game is connected"), "<time>  the game is connected")

    def test_fails_closed(self):
        f = P.Filter(words=None); f._word = None
        self.assertEqual(f.clean("sarah"), "(left out: TypeError)")
        self.assertEqual(P.Filter().clean("sarah " * 1000), "<line too long>")

    def test_quick_on_any_text(self):
        import time
        for x in ("x /" + "a" * 3900, "/" * 3900, "a/" * 1950, "a\\\\" * 1300, "1" * 3900, "1 " * 1950, "1:" * 1950, ":" * 3900, "a:" * 1950, "a.b@" * 975, "file:/" * 650, "c:/ " * 975, "- " * 1950, "ab-" * 1300, "/a b" * 975,
                  "20" * 1950, "jan 1 " * 650, "' /" * 1300, "<1" * 1950, "é" * 3900, "a_" * 1950):
            t = time.perf_counter(); self.f.clean(x)
            self.assertLess(time.perf_counter() - t, .5, x[:12])

    def test_system_names_no_computer(self):
        import platform
        self.assertNotIn(platform.node().lower(), P.system().lower())


if __name__ == "__main__":
    unittest.main()
