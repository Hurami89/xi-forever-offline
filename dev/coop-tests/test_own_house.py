"""A character that arrives inside a Mog House is in its own (2026-12-17, Yurial: a co-op guest's Moogle did nothing
until she left her Mog House and came back). chars.moghouse carried the id the character had in the world it left;
here the guest gets another id (the host's own character is usually 1), so the server saw it as a visitor in the
host's house. Every place that writes a passport's chars row goes through launcher_passport._own_house.
python dev/coop-tests/test_own_house.py"""
import os
import re
import sys
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_passport as lp  # noqa: E402

COLS = ["charname", "pos_zone", "pos_prevzone", "moghouse", "nation"]


class OwnHouse(unittest.TestCase):
    def test_in_a_mog_house_it_is_the_characters_own_here(self):
        self.assertEqual(lp._own_house(COLS, ["Wife", 0, 234, 1, 1], 7), ["Wife", 234, 234, 7, 1])

    def test_house_map_matches_lobby_without_moving_other_characters(self):
        for zone, previous, house in ((234, 235, 42), (0, 230, 0), (0, 0, 42), (0, None, 42)):
            with self.subTest(zone=zone, previous=previous, house=house):
                self.assertEqual(lp._own_house(COLS, ["Hero", zone, previous, house, 0], 9),
                                 ["Hero", zone, previous, 9 if house else 0, 0])

    def test_outside_a_mog_house_nothing_changes(self):
        self.assertEqual(lp._own_house(COLS, ["Wife", 234, 234, 0, 1], 7), ["Wife", 234, 234, 0, 1])
        self.assertEqual(lp._own_house(COLS, ["Wife", 234, 234, None, 1], 7), ["Wife", 234, 234, None, 1])

    def test_an_older_world_without_the_column(self):
        self.assertEqual(lp._own_house(["charname", "nation"], ["Wife", 1], 7), ["Wife", 1])

    def test_every_write_of_a_passports_chars_row_uses_it(self):
        with open(os.path.join(KIT, "launcher_passport.py"), encoding="utf-8") as handle:
            source = handle.read()
        reads = len(re.findall(r'\["chars"\]\["rows"\]\[0\]', source))
        guarded = len(re.findall(r'_own_house\(cols, \[_dec\(v\) for v in (?:passport\["tables"\]|tables)\["chars"\]\["rows"\]\[0\]\]', source))
        self.assertEqual(guarded, 4)
        self.assertLessEqual(reads - guarded, 2, "a new place reads a passport's chars row: does it write it too?")


if __name__ == "__main__":
    unittest.main()
