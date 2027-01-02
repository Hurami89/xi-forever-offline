"""(2026-12-03, the user) Cipher looks for squad mates, the launcher's side: launcher_cipher.py and the Cipher row of the
Squad tab's Look & jobs page.

The list is the server's (modules/custom/lua/squad_ciphers.lua, one look per line). These check that the launcher reads
every line of the real file, that a mate is only offered looks of its own race that the squad has unlocked (a Cipher
given to the squad, or a story bit), that a Randomized mate counts as the race Fate rolled, and that the choice is
saved the way the server reads it (a 0 is written, the row is never deleted).
SQLite in memory stands in for the world database. Nothing is written outside it.
Run from the kit:  python dev/squad-tests/test_cipher_launcher.py [<server folder>]
(the server folder: config.json's server_dir when not given; without one the checks on the real list are skipped)"""
import ast
import json
import os
import sqlite3
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_cipher as cipher        # noqa: E402
import launcher_squad as sq             # noqa: E402


def server_dir():
    for arg in sys.argv[1:]:
        if os.path.isdir(arg):
            return arg
    try:
        with open(os.path.join(KIT, "config.json"), encoding="utf-8") as f:
            return json.load(f).get("server_dir", "")
    except (OSError, ValueError):
        return ""


SERVER = server_dir()
REAL = os.path.isfile(cipher.lua_file(SERVER))

SAMPLE = """C.LOOKS =
{
    -- a comment line
    { key = 'lion', name = 'Lion', model = 3011, race = 2, item = 10113, bit = -1, how = 'defeat Simurgh in Rolanberry Fields (15%)' },
    { key = 'selhteus', name = 'Selh\\'teus', model = 3094, race = 1, item = 10173, bit = -1, how = 'finish the Promathia mission Dawn' },
    { key = 'cid', name = 'Cid', model = 3041, race = 1, item = 10138, bit = -1, how = 'finish the quest Cid\\'s Secret' },
    { key = 'ayame', name = 'Ayame', model = 3004, race = 2, item = 0, bit = 4, how = 'reach rank 5 in a nation' },
    { key = 'naji', name = 'Naji', model = 3001, race = 1, item = 0, bit = 1, how = 'reach rank 3 in a nation' },
    { key = 'zeid', name = 'Zeid', model = 3010, race = 8, item = 10112, bit = -1, how = 'finish the quest Blade of Darkness' },
}
C.BATTLEFIELDS = { [1] = { 'rahal', 15 } }
"""


def sample_server():
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "modules", "custom", "lua"))
    with open(cipher.lua_file(root), "w", encoding="utf-8") as f:
        f.write(SAMPLE)
    return root


def world():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE char_vars (charid INTEGER, varname TEXT, value INTEGER, PRIMARY KEY (charid, varname))")
    db.execute("CREATE TABLE squad_unlock (charid INTEGER, itemid INTEGER, PRIMARY KEY (charid, itemid))")
    return db


def var(db, charid, name):
    return db.execute("SELECT value FROM char_vars WHERE charid = ? AND varname = ?", (charid, name)).fetchall()


ELSA = {"id": 8, "name": "Elsa", "race": 2}      # Hume F
BOB = {"id": 9, "name": "Bob", "race": 0}        # no race chosen: a Hume male
GREGOR = {"id": 7, "name": "Gregor", "race": 8}  # Galka


class ReadsTheServersList(unittest.TestCase):
    def test_sample_lines(self):
        looks = cipher.read_looks(sample_server())
        self.assertEqual([look["name"] for look in looks], ["Ayame", "Cid", "Lion", "Naji", "Selh'teus", "Zeid"])   # by name
        by = {look["key"]: look for look in looks}
        self.assertEqual(by["lion"], {"key": "lion", "name": "Lion", "model": 3011, "race": 2, "item": 10113, "bit": -1,
                                      "how": "defeat Simurgh in Rolanberry Fields (15%)"})
        self.assertEqual(by["cid"]["how"], "finish the quest Cid's Secret")       # the Lua escape is taken out
        self.assertEqual((by["ayame"]["item"], by["ayame"]["bit"]), (0, 4))

    def test_no_file_no_looks(self):
        self.assertEqual(cipher.read_looks(tempfile.mkdtemp()), [])
        self.assertEqual(cipher.read_looks(""), [])

    @unittest.skipUnless(REAL, "no server folder with squad_ciphers.lua")
    def test_every_line_of_the_real_file(self):
        with open(cipher.lua_file(SERVER), encoding="utf-8") as f:
            text = f.read()
        lines = [line for line in text.splitlines() if line.lstrip().startswith("{ key = ")]
        looks = cipher.read_looks(SERVER)
        self.assertEqual(len(looks), len(lines))                        # no line is left out by the launcher's pattern
        self.assertEqual(len(looks), 48)
        self.assertEqual(len({look["model"] for look in looks}), 48)
        self.assertEqual(sum(1 for look in looks if look["item"]), 29)
        story_bits = sorted(look["bit"] for look in looks if not look["item"])
        self.assertEqual(story_bits, list(range(19)))                   # every story look has its own bit
        for look in looks:
            self.assertTrue(cipher.ITEM_FIRST <= look["item"] <= cipher.ITEM_LAST or look["item"] == 0, look)
        self.assertIn(f"C.ITEM_FIRST     = {cipher.ITEM_FIRST}", text)
        self.assertIn(f"C.ITEM_LAST      = {cipher.ITEM_LAST}", text)
        self.assertIn(f"C.VAR_STORY      = '{cipher.STORY_VAR}'", text)
        self.assertIn("C.VAR_MATE       = 'SQUAD_CIPHER_'", text)
        self.assertEqual(cipher.mate_var(12), "SQUAD_CIPHER_12")
        by = {look["key"]: look for look in looks}
        self.assertEqual(by["selhteus"]["name"], "Selh'teus")
        self.assertEqual((by["zeid"]["race"], by["lion"]["race"], by["shantotto"]["race"]), (8, 2, 6))


class AnyRace(unittest.TestCase):
    """(2026-12-04, Jaymz; Hurami: drop the race rule) any mate can wear any unlocked look."""
    def setUp(self):
        self.db = world()
        self.looks = cipher.read_looks(sample_server())

    def test_the_rule_is_dropped(self):
        self.assertTrue(cipher.ANY_RACE)
        self.db.execute("INSERT INTO squad_unlock VALUES (1, 10113)")       # Cipher: Lion (a Hume F look)
        info = cipher.choices(self.db, 1, BOB, self.looks)                 # Bob, a Hume male
        self.assertEqual([look["name"] for look in info["wearable"]], ["Lion"])
        self.assertEqual(cipher.set_look(self.db, 1, BOB, 3011, self.looks), 3011)
        self.assertEqual(cipher.choices(self.db, 1, BOB, self.looks)["current"]["name"], "Lion")
        with self.assertRaises(ValueError):                                 # a locked one is still refused
            cipher.set_look(self.db, 1, BOB, 3010, self.looks)
        text = cipher.locked_text(cipher.choices(self.db, 1, BOB, self.looks))
        self.assertIn("Looks still to find:", text)
        self.assertIn("!squad give", text)                                  # (2027-01-01) V2: a Cipher cannot be traded to a mate
        self.assertNotIn("trading", text)


class WhatAMateCanWear(unittest.TestCase):
    """The one-race rule as it was (ANY_RACE off); AnyRace below checks the rule since 2026-12-04."""
    def setUp(self):
        self.db = world()
        self.looks = cipher.read_looks(sample_server())
        self.was = cipher.ANY_RACE
        cipher.ANY_RACE = False

    def tearDown(self):
        cipher.ANY_RACE = self.was

    def test_nothing_unlocked(self):
        info = cipher.choices(self.db, 1, ELSA, self.looks)
        self.assertEqual((info["race"], info["current"], info["wearable"]), (2, None, []))
        self.assertEqual([look["name"] for look in info["locked"]], ["Ayame", "Lion"])     # only her race's

    def test_a_cipher_given_to_the_squad_and_a_story_bit(self):
        self.db.execute("INSERT INTO squad_unlock VALUES (1, 10113)")       # Cipher: Lion
        self.db.execute("INSERT INTO squad_unlock VALUES (1, 13000)")       # a piece of gear: not a look
        self.db.execute("INSERT INTO squad_unlock VALUES (2, 10138)")       # another character's squad
        self.db.execute("INSERT INTO char_vars VALUES (1, ?, ?)", (cipher.STORY_VAR, 1 << 4))   # Ayame
        self.assertEqual(cipher.unlocked_models(self.db, 1, self.looks), {3011, 3004})
        info = cipher.choices(self.db, 1, ELSA, self.looks)
        self.assertEqual([look["name"] for look in info["wearable"]], ["Ayame", "Lion"])
        self.assertEqual(info["locked"], [])
        info = cipher.choices(self.db, 1, BOB, self.looks)                 # a Hume male: none of his are unlocked
        self.assertEqual((info["race"], info["wearable"]), (1, []))
        self.assertEqual([look["name"] for look in info["locked"]], ["Cid", "Naji", "Selh'teus"])
        self.assertEqual(cipher.unlocked_models(self.db, 2, self.looks), {3041})

    def test_a_randomized_mate_is_the_race_fate_rolled(self):
        self.db.execute("INSERT INTO char_vars VALUES (1, '[HC]Mode', 4)")
        self.db.execute("INSERT INTO char_vars VALUES (1, '[HC]RSLook9', ?)", (8 * 1000 + 3 * 10 + 1,))    # Galka
        self.db.execute("INSERT INTO squad_unlock VALUES (1, 10112)")       # Cipher: Zeid
        info = cipher.choices(self.db, 1, BOB, self.looks)
        self.assertEqual((info["race"], [look["name"] for look in info["wearable"]]), (8, ["Zeid"]))

    def test_saving_a_look(self):
        self.db.execute("INSERT INTO squad_unlock VALUES (1, 10113)")
        self.assertEqual(cipher.set_look(self.db, 1, ELSA, 3011, self.looks), 3011)
        self.assertEqual(var(self.db, 1, "SQUAD_CIPHER_8"), [(3011,)])
        self.assertEqual(cipher.choices(self.db, 1, ELSA, self.looks)["current"]["name"], "Lion")
        # off: a 0 is written, the row stays (the server's fresh read only renews rows that exist)
        self.assertEqual(cipher.set_look(self.db, 1, ELSA, 0, self.looks), 0)
        self.assertEqual(var(self.db, 1, "SQUAD_CIPHER_8"), [(0,)])
        self.assertIsNone(cipher.choices(self.db, 1, ELSA, self.looks)["current"])

    def test_a_look_that_does_not_fit_or_is_locked_is_refused(self):
        self.db.execute("INSERT INTO squad_unlock VALUES (1, 10112)")       # Zeid, a Galka's
        with self.assertRaises(ValueError):
            cipher.set_look(self.db, 1, ELSA, 3010, self.looks)             # not her race
        with self.assertRaises(ValueError):
            cipher.set_look(self.db, 1, ELSA, 3011, self.looks)             # her race, not unlocked
        self.assertEqual(var(self.db, 1, "SQUAD_CIPHER_8"), [])
        cipher.set_look(self.db, 1, GREGOR, 3010, self.looks)
        self.assertEqual(var(self.db, 1, "SQUAD_CIPHER_7"), [(3010,)])

    def test_a_saved_look_that_no_longer_fits_is_not_shown_as_worn(self):
        self.db.execute("INSERT INTO char_vars VALUES (1, 'SQUAD_CIPHER_8', 3010)")        # Zeid on a Hume F: the server draws none
        self.db.execute("INSERT INTO squad_unlock VALUES (1, 10112)")
        self.assertIsNone(cipher.choices(self.db, 1, ELSA, self.looks)["current"])

    def test_what_is_left_to_find(self):
        text = cipher.locked_text(cipher.choices(self.db, 1, ELSA, self.looks))
        self.assertIn("Looks a Hume F mate can still find:", text)
        self.assertIn("Lion: defeat Simurgh in Rolanberry Fields (15%).", text)
        self.assertIn("Ayame: reach rank 5 in a nation.", text)
        self.assertNotIn("Zeid", text)


class TheLookPage(unittest.TestCase):
    """The Squad tab's part, read from the source (the window itself needs a screen)."""

    def setUp(self):
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
            self.src = f.read()
        self.tree = ast.parse(self.src)

    def method(self, name):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ClassDef) and node.name == "SquadTab":
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name == name:
                        return ast.get_source_segment(self.src, item)
        return None

    def test_the_row_and_its_three_methods(self):
        self.assertIn("import launcher_cipher as cipher", self.src)
        build = self.method("build_look_page")
        self.assertIn('self.row(page, "Cipher look")', build)
        self.assertIn("if self.cipher_looks:", build)                   # a server without the file: no row
        for name in ("show_cipher", "apply_cipher", "show_cipher_locked"):
            self.assertIsNotNone(self.method(name), name)

    def test_selecting_a_mate_fills_it_and_cannot_break_the_page(self):
        self.assertIn("self.show_cipher()", self.method("on_select"))
        show = self.method("show_cipher")
        self.assertIn("if not self.cipher_looks or not self.mate:", show)
        self.assertIn("except Exception", show)

    def test_the_kit_ships_the_file(self):
        with open(os.path.join(KIT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("\n!/launcher_cipher.py\n", f.read())


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
