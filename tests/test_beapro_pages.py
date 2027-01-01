"""The Be a Pro pages without a save: names in the talks, labels of the trait nodes, answers that are only a button."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
GAME = Path(os.environ.get("NHL27FM_TEST_GAME", "/nonexistent"))


class Pages(unittest.TestCase):
    def test_names_in_a_talk(self):
        from app.beapro_page import _named
        self.assertEqual((_named("%1s, we're midway.", "Miller"), _named("I want %1s on my line.")), ("Miller, we're midway.", "I want [name] on my line."))

    def test_node_labels(self):
        from nhl27core.beapro.traits import label
        self.assertEqual([label({"name": "Magnetic - 1", "familyName": "Social", "index": 1}), label({"name": "Fury", "familyName": "Fury", "index": 3})], ["MAGNETIC 1", "FURY 3"])

    @unittest.skipUnless((GAME / "Data").is_dir(), "no game folder")
    def test_talks_of_the_game(self):
        from nhl27core.gamefiles import beapro, build
        g = build.Game(GAME)
        self.addCleanup(g.files.close)
        talks = {s["speaker"]: s["talks"] for s in beapro._conversations(g)["speakers"]}
        answers = [a for t in talks.values() for x in t for a in x["answers"]]
        self.assertTrue(all(not a["text"] for a in answers if a["label"] in beapro.MENU))
        self.assertGreater(max(len(x["line"]) for t in talks.values() for x in t), 220)           # nothing is cut off
        self.assertTrue(all(a["text"] for x in talks["Coach"][:1] for a in x["answers"] if a["tone"]))


if __name__ == "__main__":
    unittest.main()
