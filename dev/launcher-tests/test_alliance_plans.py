"""launcher_plans: alliance plans in the launcher (2026-12-13, alliances step A6).

The launcher reads and writes the server's saved plans and makes the same share codes. alliance_plans_fixture.txt was
written by the server's own alliance_plans.lua (a share code, a share file and a data file for one plan): this test
checks that the launcher reads all three and writes them back to the letter, that a damaged data file loses only the
plans that cannot be read, and that hostile text is refused or cut to what a plan may hold. Nothing here runs any text.
    py dev\\launcher-tests\\test_alliance_plans.py
"""
import os
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_plans as lp   # noqa: E402

with open(os.path.join(os.path.dirname(__file__), "alliance_plans_fixture.txt"), "rb") as fixture:
    RAW = fixture.read().decode("latin-1").replace("\r\n", "\n")
CODE = RAW.split("CODE\n", 1)[1].split("\nFILE\n", 1)[0]
FILE = RAW.split("\nFILE\n", 1)[1].split("STORE\n", 1)[0]
STORE = RAW.split("STORE\n", 1)[1]
# (2026-12-14) the same plan as a server before the careful setting was removed wrote it (careful in the code, the file and
# the store): the fixtures above were written again by the server without it
with open(os.path.join(os.path.dirname(__file__), "alliance_plans_fixture_careful.txt"), "rb") as fixture:
    OLD_RAW = fixture.read().decode("latin-1").replace("\r\n", "\n")
OLD_CODE = OLD_RAW.split("CODE\n", 1)[1].split("\nFILE\n", 1)[0]
OLD_FILE = OLD_RAW.split("\nFILE\n", 1)[1].split("STORE\n", 1)[0]
OLD_STORE = OLD_RAW.split("STORE\n", 1)[1]
# (2026-12-15) the same plan as a server before a tactic carried calls wrote it (a tactic was its description, a text): the
# fixture above is the same plan with each tactic as {about, off, on}
with open(os.path.join(os.path.dirname(__file__), "alliance_plans_fixture_tactics_text.txt"), "rb") as fixture:
    TEXT_RAW = fixture.read().decode("latin-1").replace("\r\n", "\n")
TEXT_CODE = TEXT_RAW.split("CODE\n", 1)[1].split("\nFILE\n", 1)[0]
TEXT_FILE = TEXT_RAW.split("\nFILE\n", 1)[1].split("STORE\n", 1)[0]
TEXT_STORE = TEXT_RAW.split("STORE\n", 1)[1]
# (2026-12-15) the same plan as a server of the Squads menu 1.97-1.99 wrote it (a tactic with an off-list, no Defaults): the
# fixture above is the same plan with the plan's Defaults and a tactic's one list
with open(os.path.join(os.path.dirname(__file__), "alliance_plans_fixture_offlists.txt"), "rb") as fixture:
    OFF_RAW = fixture.read().decode("latin-1").replace("\r\n", "\n")
OFF_CODE = OFF_RAW.split("CODE\n", 1)[1].split("\nFILE\n", 1)[0]
OFF_FILE = OFF_RAW.split("\nFILE\n", 1)[1].split("STORE\n", 1)[0]


def server_with(text):
    folder = tempfile.mkdtemp(prefix="xifo-plans-")
    path = lp.data_path(folder)
    os.makedirs(os.path.dirname(path))
    if text is not None:
        with open(path, "wb") as f:
            f.write(text.encode("latin-1"))
    return folder


def data(folder):
    with open(lp.data_path(folder), "rb") as f:
        return f.read().decode("latin-1")



# (2026-12-16, F17) the fixtures were written by a server that still kept "sleep adds" as a base row; a plan the launcher fills
# in now has no such row (the game drops it at its next read): the game's text without it
GONE = ',"sleep adds"'


def without_gone(text):
    return text.replace(GONE, "")


def same_plan(test, got_code, want_code):
    """two share codes say the same plan, the expected one without the gone row"""
    got, _ = lp.parse(got_code)
    want, _ = lp.parse(want_code)
    want["defaultCalls"] = [c for c in want["defaultCalls"] if c != "sleep adds"]
    test.assertEqual(got, want)

class Text(unittest.TestCase):
    def test_value_round_trip(self):
        value = {"name": "tiamat", "list": ["a", "b"], "2hr": ["x"], "end": 1, 7: {"x": -12.5, "y": 0, "z": 300.129},
                 "text": 'He said "no"\\ and\nleft', "flag": True, "off": False}
        text = lp.value_text(value)
        self.assertNotIn("\n", text)
        back = lp.read_value(text)
        self.assertEqual(back["text"], value["text"])
        self.assertEqual(back["list"], {1: "a", 2: "b"})
        self.assertEqual(back["2hr"], {1: "x"})
        self.assertEqual((back[7]["x"], back[7]["z"]), (-12.5, 300.13))
        self.assertIs(back["flag"], True)
        self.assertIs(back["off"], False)

    def test_hostile_text_is_refused(self):
        for hostile in ("{ os.exit(1) }", "{ f = function() end }", "(function() end)()", "x = 1", "while true do end",
                        'return setmetatable({}, {})', '{ "a" .. "b" }', "{ [[text]] }", "{ a = b }", '{ "abc }', "{ 1, 2",
                        "{ 1 } { 2 }", '{ "\\x41" }', "{ nil }", "__import__('os')", "{ 1e999x }"):
            with self.assertRaises(lp.PlanError, msg=hostile):
                lp.read_value(hostile)
        with self.assertRaises(lp.PlanError):
            lp.read_value("{" * 40 + "}" * 40)
        with self.assertRaises(lp.PlanError):
            lp.read_value("{" + "1," * 7000 + "}")
        with self.assertRaises(lp.PlanError):
            lp.read_value('{ "' + "a" * 500 + '" }')
        with self.assertRaises(lp.PlanError):
            lp.read_value(" " * (lp.MAX_TEXT + 1))


class Share(unittest.TestCase):
    def test_reads_the_servers_code_and_writes_it_back(self):
        plan, left = lp.parse(CODE)
        self.assertEqual(left, [])
        self.assertEqual(plan["name"], "tiamat")
        self.assertEqual(plan["roles"]["tanks"], ["#2.1", "#1.1"])
        self.assertEqual(plan["roles"]["stunners"], ["#3.2", "#3.1", "#1.2"])
        self.assertEqual(plan["slots"][2][2], {"job": "WHM", "sub": "BLM"})
        self.assertEqual(plan["slots"][3][3], {"need": "healer"})
        self.assertEqual(plan["zones"][7]["marks"]["ledge"], {"x": -40, "y": 12.55, "z": 180})
        self.assertEqual(plan["zones"][7]["layouts"]["air"], {1: "wall", 2: "ledge", 3: "ledge"})
        self.assertEqual(plan["tactics"], {"air": {"about": 'Tiamat flies: "ranged" and magic only', "on": []},
                                           "end": {"about": "", "on": []}})
        self.assertEqual(plan["defaultCalls"], ["follow", "assist on", "sleep adds"], "a plan without Defaults gets a new plan's")
        self.assertNotIn("careful", plan)
        self.assertEqual(plan["defaults"], {0: {"follow": 3}, 2: {"engage": "first", "hold2hr": True}})
        self.assertEqual(plan["macros"], ["/p tank swap", "/p it's \\ ok"])
        self.assertEqual(plan["lineup"], {1: [], 2: [], 3: []})
        self.assertEqual(lp.encode(plan), CODE, "the launcher makes the code the game makes")

    def test_reads_the_servers_file_and_writes_it_back(self):
        plan, _ = lp.parse(FILE)
        self.assertEqual(lp.encode(plan), CODE)
        self.assertEqual(lp.file_text(plan), FILE)

    def test_an_old_code_and_file_with_careful(self):
        # (2026-12-14) careful is gone: an old code or share file is read without a word about it, and written as the game
        # writes it now
        for old, new, write in ((OLD_CODE, CODE, lp.encode), (OLD_FILE, FILE, lp.file_text)):
            plan, left = lp.parse(old)
            self.assertEqual(left, [])
            self.assertNotIn("careful", plan)
            self.assertNotIn("careful", plan["more"])
            if write is lp.encode:
                same_plan(self, write(plan), new)
            else:
                self.assertEqual(write(plan), without_gone(new))

    def test_an_old_store_with_careful(self):
        store = lp.read_store(server_with(OLD_STORE))
        self.assertTrue(all("careful" not in e["plan"] and "careful" not in e["plan"]["more"] for e in store["entries"]))
        # every saved plan as the game writes it now; the game's own "#working" line is left as it was written (the game drops
        # careful from it when it reads it)
        new, old = lp.store_text(store).split("\n"), OLD_STORE.split("\n")
        for got, want, was in zip(new, STORE.split("\n"), old):
            self.assertEqual(got, was if 'name="#working"' in got else without_gone(want))
        self.assertEqual(len(new), len(old))

    def test_a_pasted_code_may_have_spaces(self):
        plan, _ = lp.parse("  " + CODE[:50] + "\n " + CODE[50:] + "\n")
        self.assertEqual(plan["name"], "tiamat")

    def test_bad_codes(self):
        for bad in (CODE[:-9], CODE[:20] + ("B" if CODE[20] == "A" else "A") + CODE[21:], CODE[:30] + "0" + CODE[31:],
                    "AP9" + CODE[3:], "GS1" + CODE[3:], "", "A" * (lp.MAX_CODE + 5),
                    '{format="xifo-plan",version=99,plan={}}', '{format="other",version=1,plan={}}', '{format="xifo-plan",version=1,plan="x"}'):
            with self.assertRaises(lp.PlanError, msg=bad[:40]):
                lp.parse(bad)

    def test_hostile_plan_is_cut_to_size(self):
        marks = ",".join("m%d={x=%d,y=0,z=0}" % (n, n) for n in range(200))
        hostile = ('{format="xifo-plan",version=1,plan={name="../../evil",lineup={{"admin"}},roles={tanks={"oriel","#1.1","#3.6","#4.1"},'
                   '["__class__"]={"#1.1"}},slots={{{job="WHM",name="oriel",auto=true},{job="XXX"}},{},{[6]={need="tank"},[7]={need="any"}}},'
                   'zones={[7]={marks={%s,["rm -rf"]={x=1,y=1,z=1}}},[99999]={marks={a={x=1,y=1,z=1}}}},'
                   'tactics={["burn|x"]="t",ok="one\\010two"},careful={oriel=50,["#1.1"]=250,["#3.6"]=60},macros={"/p ok","%s"},'
                   'defaults={[1]={follow={1,2}}}}}') % (marks, "z" * 399)
        plan, left = lp.parse(hostile)
        self.assertIsNone(plan["name"])
        self.assertEqual(plan["lineup"], {1: [], 2: [], 3: []})
        self.assertEqual(plan["slots"][1], {1: {"job": "WHM"}, 2: {"need": "any"}})
        self.assertEqual(plan["slots"][3], {6: {"need": "tank"}})
        self.assertEqual(plan["roles"], {"tanks": ["#1.1", "#3.6"]})
        self.assertEqual(len(plan["zones"][7]["marks"]), lp.MAX_MARKS)
        self.assertNotIn(99999, plan["zones"])
        self.assertEqual(plan["tactics"], {"ok": {"about": "one two", "on": []}})
        self.assertNotIn("careful", plan)
        self.assertEqual(len(plan["macros"][1]), 120)
        self.assertEqual(plan["defaults"], {})
        self.assertTrue(left)

    def test_sharing_your_own_plan_leaves_the_people_out(self):
        store = lp.read_store(server_with(STORE))
        mine = lp.saved(store, 4, "tiamat")["plan"]
        self.assertEqual(mine["lineup"][2], ["koten", "mira"])
        self.assertEqual(mine["roles"]["tanks"], ["koten", "oriel"])
        share = lp.to_share(mine)
        text = lp.value_text(lp._share_table(share))
        for name in ("oriel", "koten", "mira", "paku", "wabu", "zed"):
            self.assertNotIn(name, text)
        # (zed is named in a role but not lined up: the game knows its jobs while it is out, the launcher does not)
        self.assertEqual(share["slots"][1][2], {"need": "any"})
        share["slots"][1][2] = {"job": "DRK", "sub": "SAM"}
        self.assertEqual(lp.encode(share), CODE, "the same code the game makes for this plan")
        self.assertEqual(mine["roles"]["tanks"], ["koten", "oriel"], "sharing does not change the plan")



# (2026-12-14, Rule Sets carried by a plan) alliance_plans_rs_fixture.txt was written by the server's alliance_plans.lua too:
# places that name a Rule Set ('auto', 'alliance', a set of the player's own), the sets a shared plan carries, rsOn
with open(os.path.join(os.path.dirname(__file__), "alliance_plans_rs_fixture.txt"), "rb") as fixture:
    RS_RAW = fixture.read().decode("latin-1").replace("\r\n", "\n")
RS_CODE = RS_RAW.split("CODE\n", 1)[1].split("\nFILE\n", 1)[0]
RS_FILE = RS_RAW.split("\nFILE\n", 1)[1].split("STORE\n", 1)[0]
RS_STORE = RS_RAW.split("STORE\n", 1)[1]


class RuleSets(unittest.TestCase):
    def test_reads_a_code_with_rule_sets_and_writes_it_back(self):
        plan, left = lp.parse(RS_CODE)
        self.assertEqual(left, [])
        self.assertEqual(plan["rulesets"], [{"job": "WHM", "name": "My WHM", "rules": ["PARTY|HPP_LT|60|f|CURE", "PARTY_FALLEN|ALWAYS||f|RAISE"]}])
        self.assertEqual(plan["slots"][1][1]["rs"], {"set": 1})
        self.assertEqual(plan["slots"][1][2]["rs"], "auto")
        self.assertEqual(plan["slots"][2][1]["rs"], "alliance")
        self.assertEqual(lp.encode(plan), RS_CODE, "the launcher makes the code the game makes")
        file_plan, _ = lp.parse(RS_FILE)
        self.assertEqual(lp.file_text(file_plan), RS_FILE)

    def test_the_store_with_references_to_the_players_sets(self):
        folder = server_with(RS_STORE)
        store = lp.read_store(folder)
        self.assertEqual(store["bad"], [])
        mine = lp.saved(store, 4, "tiamat")["plan"]
        self.assertEqual(mine["slots"][1][1]["rs"], {"num": 3, "hash": 123456789, "job": "WHM", "name": "My WHM"})
        self.assertTrue(mine["rsOn"])
        self.assertEqual(lp.store_text(store), RS_STORE, "to the letter")
        # a share made here leaves the player's own set out (the game's Rule Set store is not read here) and says so
        self.assertEqual(lp.uncarried(mine), 1)
        share = lp.to_share(mine)
        self.assertNotIn("rs", share["slots"][1][1])
        self.assertEqual(share["slots"][2][1]["rs"], "alliance")
        self.assertIsNone(share.get("rsOn"))

    def test_an_imported_plan_keeps_the_sets_it_carries(self):
        folder = server_with(STORE)
        lp.import_text(folder, 4, RS_CODE, "withsets")
        kept = lp.saved(lp.read_store(folder), 4, "withsets")["plan"]
        self.assertEqual(len(kept["rulesets"]), 1, "the game adds them to the Rule Set store at the first load")
        self.assertEqual(kept["slots"][1][1]["rs"], {"set": 1})

    def test_bad_rule_set_fields(self):
        self.assertIsNone(lp.clean_rs({"set": 2}, [{}]))
        self.assertIsNone(lp.clean_rs({"num": 3}, []))
        self.assertIsNone(lp.clean_rs("stock", []))
        self.assertEqual(lp.clean_rs({"num": 3, "hash": 5, "job": "whm"}, []), {"num": 3, "hash": 5, "job": "WHM"})
        hostile = '{format="xifo-plan",version=1,plan={rulesets={{job="XXX",rules={"a"}},{job="WHM",rules={"%s"}}},slots={{{job="WHM",rs={set=1}}}}}}' % ("z" * 301)
        plan, left = lp.parse(hostile)
        self.assertIsNone(plan["rulesets"])
        self.assertNotIn("rs", plan["slots"][1][1])
        self.assertTrue(left)


class Store(unittest.TestCase):
    def test_reads_the_servers_file_and_writes_it_back(self):
        folder = server_with(STORE)
        store = lp.read_store(folder)
        self.assertEqual([(e["owner"], e["name"], e["shared"]) for e in store["entries"]], [(4, "tiamat", False), (9, "shared", True)])
        self.assertEqual(store["bad"], [], "nothing in the server's file is unreadable, its plan in use included")
        self.assertEqual(lp.store_text(store), STORE, "to the letter")
        self.assertEqual(lp.HEADER, "\n".join(STORE.split("\n")[:3]), "the header is the server's")
        lp.write_store(folder, store)
        self.assertEqual(data(folder), STORE)
        self.assertTrue(os.path.exists(lp.data_path(folder) + ".bak"))
        self.assertFalse(os.path.exists(lp.data_path(folder) + ".tmp"))

    def test_save_delete_and_the_limit(self):
        folder = server_with(None)
        self.assertEqual(lp.read_store(folder)["entries"], [])
        plan, _ = lp.parse(CODE)
        lp.keep(folder, 4, "Tiamat", plan, now=100)
        lp.keep(folder, 4, "kirin", lp.empty_plan(), now=101)
        lp.keep(folder, 9, "tiamat", lp.empty_plan(), now=102)
        store = lp.read_store(folder)
        self.assertEqual([e["name"] for e in lp.saved(store, 4)], ["kirin", "tiamat"])
        self.assertEqual(lp.saved(store, 4, "tiamat")["saved"], 100)
        self.assertEqual(lp.encode(lp.to_share(lp.saved(store, 4, "tiamat")["plan"])), CODE)
        lp.keep(folder, 4, "kirin", None)
        self.assertIsNone(lp.saved(lp.read_store(folder), 4, "kirin"))
        self.assertIsNotNone(lp.saved(lp.read_store(folder), 9, "tiamat"))
        with self.assertRaises(lp.PlanError):
            lp.keep(folder, 4, "kirin", None)
        for bad in ("two words", "load", "", "x" * 17):
            with self.assertRaises(lp.PlanError):
                lp.keep(folder, 4, bad, lp.empty_plan())
        for n in range(lp.MAX_PLANS):
            lp.keep(folder, 5, "plan%d" % n, lp.empty_plan())
        with self.assertRaises(lp.PlanError):
            lp.keep(folder, 5, "onemore", lp.empty_plan())
        lp.keep(folder, 5, "plan3", lp.empty_plan())

    def test_the_plan_in_use_is_not_a_saved_plan(self):
        """The server keeps the plan a character has in use as an entry called #working. It is no saved plan: not listed,
        not counted, never reported as unreadable, and its line is written back as it was."""
        line = next(text for text in STORE.split("\n") if 'name="#working"' in text)
        self.assertTrue(line.endswith(","))
        folder = server_with(STORE)
        store = lp.read_store(folder)
        self.assertEqual(store["working"], [line[:-1]])
        self.assertEqual([e["name"] for e in lp.saved(store, 4)], ["tiamat"])
        self.assertIsNone(lp.saved(store, 4, lp.WORKING))
        # every write of the launcher keeps the line, to the letter
        lp.keep(folder, 4, "kirin", lp.empty_plan(), now=5)
        self.assertEqual(data(folder).count(line + "\n"), 1)
        lp.keep(folder, 4, "kirin", None)
        self.assertEqual(data(folder), STORE)
        # it does not take one of the character's places: with it, the most plans can still be saved
        for n in range(lp.MAX_PLANS - 1):
            lp.keep(folder, 4, "plan%d" % n, lp.empty_plan())
        self.assertEqual(len(lp.saved(lp.read_store(folder), 4)), lp.MAX_PLANS)
        with self.assertRaises(lp.PlanError):
            lp.keep(folder, 4, "onemore", lp.empty_plan())
        self.assertEqual(data(folder).count(line + "\n"), 1)
        # nobody can save a plan under that name, and the word of the newest command is no plan name either
        for bad in (lp.WORKING, "working#", "tactic", "default"):
            with self.assertRaises(lp.PlanError):
                lp.keep(folder, 9, bad, lp.empty_plan())
        # (code review 2026-12-15) "default" became a word of !squad plan: a plan saved under it before keeps its name
        lp.keep(folder, 9, "olddefault", lp.empty_plan())
        store = lp.read_store(folder)
        lp.saved(store, 9, "olddefault")["name"] = "default"
        lp.write_store(folder, store)
        lp.keep(folder, 9, "default", lp.empty_plan())
        self.assertIsNotNone(lp.saved(lp.read_store(folder), 9, "default"), "a plan named default is saved under its name")
        lp.keep(folder, 9, "default", None)
        self.assertIsNone(lp.saved(lp.read_store(folder), 9, "default"), "and can be deleted")
        self.assertIn("default", lp.COMMAND_WORDS)
        # an older launcher wrote the line back as a comment: it is the plan in use all the same, and a line again
        lines = STORE.split("\n")
        at = lines.index(line)
        older = lines[:at] + lines[at + 1:-2] + ["-- unreadable: " + line[:-1]] + lines[-2:]
        folder = server_with("\n".join(older))
        store = lp.read_store(folder)
        self.assertEqual((store["working"], store["bad"]), ([line[:-1]], []))
        lp.write_store(folder, store)
        self.assertEqual(data(folder), STORE)
        # the last line of a character counts (as the server reads it); another character's is kept beside it
        other = line.replace("owner=4", "owner=9")
        newer = line.replace('"oriel"', '"orielle"')
        folder = server_with("\n".join(lines[:at + 1] + [other, newer] + lines[at + 1:]))
        store = lp.read_store(folder)
        self.assertEqual(store["working"], [newer[:-1], other[:-1]])
        self.assertEqual(store["bad"], [])
        # a line of that name that is no plan is unreadable, as any other
        folder = server_with('return {\n{name="#working",owner=4},\n}\n')
        store = lp.read_store(folder)
        self.assertEqual((store["working"], len(store["bad"])), ([], 1))

    def test_a_damaged_file_loses_entries_only(self):
        lines = STORE.split("\n")
        at = next(i for i, text in enumerate(lines) if 'name="tiamat"' in text)
        lines[at] = lines[at][:40]
        folder = server_with("\n".join(lines))
        store = lp.read_store(folder)
        self.assertEqual([e["name"] for e in store["entries"]], ["shared"])
        self.assertEqual(store["bad"], [lines[at]])
        lp.keep(folder, 4, "fresh", lp.empty_plan())
        self.assertIn("-- unreadable: " + lines[at], data(folder))
        again = lp.read_store(folder)
        self.assertEqual(sorted(e["name"] for e in again["entries"]), ["fresh", "shared"])
        self.assertEqual(again["bad"], [lines[at]])
        noise = server_with("\x00\xff" * 300 + "\n{owner=4,name=\"ok\",plan={}},\n{__import__('os').system('x')},\ngarbage\n")
        store = lp.read_store(noise)
        self.assertEqual([e["name"] for e in store["entries"]], ["ok"])
        self.assertEqual(len(store["bad"]), 1)

    def test_import_and_export(self):
        folder = server_with(None)
        name, left = lp.import_text(folder, 4, CODE)
        self.assertEqual((name, left), ("tiamat", []))
        self.assertTrue(lp.saved(lp.read_store(folder), 4, "tiamat")["shared"])
        with self.assertRaises(lp.PlanError):
            lp.import_text(folder, 4, CODE)
        self.assertEqual(lp.import_text(folder, 4, FILE, "Copy2")[0], "copy2")
        with self.assertRaises(lp.PlanError):
            lp.import_text(folder, 4, "os.system('x')")
        out = os.path.join(folder, "out.plan.txt")
        lp.export_file(out, lp.saved(lp.read_store(folder), 4, "copy2")["plan"])
        with open(out, encoding="ascii") as f:
            self.assertEqual(f.read(), FILE.replace("(tiamat)", "(copy2)").replace("import tiamat", "import copy2").replace('name="tiamat"', 'name="copy2"'))


# (2026-12-15, review L1) every field of a plan, each with a value, as the server writes it. A field the launcher does not
# carry through clean() / as_table(), the plan file or a share is lost at every launcher save: the cleanse order was.
EVERY_FIELD = {
    "rowOrder": 1,
    "name": "every",
    "lineup": {1: ["oriel"], 2: ["koten", "mira"], 3: ["paku"]},
    "partyNames": {2: "north", 3: "south"},
    "slots": {1: {1: {"job": "PLD", "sub": "WAR", "name": "oriel", "auto": True, "rs": {"set": 1}}},
              2: {1: {"job": "NIN", "name": "koten", "auto": True}, 2: {"job": "WHM", "sub": "BLM", "name": "mira", "rs": "alliance"}},
              3: {1: {"job": "BLM", "name": "paku", "rs": "auto"}, 3: {"need": "healer"}}},
    "roles": {"tanks": ["koten", "oriel"], "healers": ["mira"], "stunners": ["paku", "#3.3"]},
    "zones": {7: {"marks": {"wall": {"x": 10.25, "y": -3, "z": 200.5}, "a": {"x": 1, "y": 0, "z": 2, "game": True}},
                  "routes": {"loop": ["wall", "a"]}, "layouts": {"air": {1: "wall", 2: "a"}}, "assign": {1: "a", 3: "wall"}}},
    "watchlists": {"stun": ["absolute terror", "horrid roar"]},
    "tactics": {"air": {"about": "Tiamat flies: ranged and magic only", "on": ["hold", "pt2 to ledge", "blm 2hr"]}},
    "defaultCalls": ["to marks", "assist off", "sleep adds off", "pt2 to ledge", "hold 2hr", "pt3 assist on"],
    "cleanse": ["paralyze", "silence", "doom"],
    "defaults": {0: {"follow": True}, 2: {"engage": "first", "hold2hr": False}},
    "macros": ["/p tank swap", "/p tactic air"],
    "cautions": ["doom", "petrify"],
    "rulesets": [{"job": "PLD", "name": "Tank", "rules": ["1;TARGET;ALWAYS;;ja;PROVOKE"]}],
    "rsOn": True,
    "newField": {"kept": 1},
}
# what a share leaves out on purpose: the people (line-up, names in places and roles) and what is only the owner's
NOT_SHARED = {"lineup", "rsOn", "more"}


class Tactics(unittest.TestCase):
    """(2026-12-15) a tactic carries what it calls when it turns on and off"""
    def test_an_old_tactic_text_reads_as_its_description(self):
        for old, new, write in ((TEXT_CODE, CODE, lp.encode), (TEXT_FILE, FILE, lp.file_text)):
            plan, left = lp.parse(old)
            self.assertEqual(left, [])
            self.assertEqual(plan["tactics"]["air"], {"about": 'Tiamat flies: "ranged" and magic only', "on": []})
            if write is lp.encode:
                same_plan(self, write(plan), new)
            else:
                self.assertEqual(write(plan), without_gone(new), "an old plan is written as the game writes it now")
        store = lp.read_store(server_with(TEXT_STORE))
        self.assertEqual(lp.saved(store, 4, "tiamat")["plan"]["tactics"]["end"], {"about": "", "on": []})

    def test_limits(self):
        calls = ["Hold", "pt2 to ledge", "hold", "x" * 150, "x" * 100, "pt2|hold"] + ["away %d" % n for n in range(10, 20)]
        tactic = lp.clean_tactic({"about": "a" * 90, "on": calls, "off": "not a list"})
        self.assertEqual(len(tactic["about"]), lp.TACTIC_ABOUT)
        self.assertEqual(len(tactic["on"]), lp.TACTIC_CALLS)
        self.assertEqual(tactic["on"][:4], ["hold", "pt2 to ledge", "x" * lp.TACTIC_CALL, "away 10"],
                         "lower case, each once; a call over 100 characters or with a | is left out, never cut (as the server)")
        self.assertNotIn("off", tactic)
        self.assertEqual(lp.clean_tactic(None), {"about": "", "on": []})
        self.assertEqual(lp.tactic_text({"about": "", "on": ["hold", "away 20"]}), "hold; away 20")
        self.assertEqual(lp.tactic_text({"about": "x", "on": []}), "")

    def test_an_old_off_list_is_dropped(self):
        """(2026-12-15) a tactic has one list: turning it off returns what it changed to the plan's Defaults"""
        plan, left = lp.clean({"tactics": {"fb": {"about": "x", "on": ["hold", "away 20"], "off": ["go", "away off"]}}}, True)
        self.assertEqual(left, [])
        self.assertEqual(plan["tactics"]["fb"], {"about": "x", "on": ["hold", "away 20"]})
        self.assertNotIn("off", lp.as_table(plan)["tactics"]["fb"])
        for text in (OFF_CODE, OFF_FILE):
            old, _ = lp.parse(text)
            if text is OFF_CODE:
                same_plan(self, lp.encode(old), CODE)
            else:
                self.assertEqual(lp.file_text(old), without_gone(FILE),
                                 "a plan the server of an older menu wrote (off-lists, no Defaults) is written as the game writes it now")


class Defaults(unittest.TestCase):
    """(2026-12-15) the plan's Defaults: how the alliance stands when no tactic is on; three base rows always there"""
    def test_a_new_plan(self):
        # (F17) no "sleep adds" row any more
        self.assertEqual(lp.empty_plan()["defaultCalls"], ["follow", "assist on"])
        plan, _ = lp.clean({}, True)
        self.assertEqual(plan["defaultCalls"], ["follow", "assist on"])
        self.assertEqual(lp.defaults_text(plan), "follow; assist on")

    def test_base_rows_are_put_in_and_first(self):
        plan, _ = lp.clean({"defaultCalls": ["pt2 to ledge", "Assist  Off", "hold 2hr", "to marks", "pt2 to ledge", "x|y", "z" * 101]}, True)
        self.assertEqual(plan["defaultCalls"], ["to marks", "assist off", "pt2 to ledge", "hold 2hr"],
                         "the base rows first (the first of each kind with no who; a missing one: a new plan's), the rest in order, each once")
        plan, left = lp.clean({"defaultCalls": ["layout air", "sleep adds off", "assist on", "follow", "pt3 assist off", "assist off",
                                                "stay", "pt3 assist on", "to off"]}, True)
        self.assertEqual(plan["defaultCalls"], ["layout air", "assist on", "sleep adds off", "pt3 assist off"],
                         "(code review 2026-12-15) one row per who and kind: a second base row for everyone is left out, as in the game")
        self.assertEqual(left, ["the Defaults row follow (row 1 says that for everyone: layout air)",
                                "the Defaults row assist off (row 2 says that for everyone: assist on)",
                                "the Defaults row stay (row 1 says that for everyone: layout air)",   # (stay is base row 1, plans.BASE_WORDS)
                                "the Defaults row pt3 assist on (row 4 says that for them: pt3 assist off)",
                                "the Defaults row to off (row 1 says that for them: layout air)"], "and what was left out is said")
        self.assertEqual(lp.base_kind("pt2 follow"), None)
        self.assertEqual(lp.base_kind("to off"), None)
        self.assertEqual(lp.base_kind("to wall"), 0)

    def test_at_most_thirty_rows(self):
        plan, left = lp.clean({"defaultCalls": ["m%d away %d" % (n, n) for n in range(5, 45)]}, True)
        self.assertEqual(len(plan["defaultCalls"]), lp.DEFAULT_CALLS)
        self.assertEqual(plan["defaultCalls"][:4], ["follow", "assist on", "m5 away 5", "m6 away 6"])
        self.assertEqual(len(left), 40 - (lp.DEFAULT_CALLS - 2), "(code review 2026-12-15) the rows past thirty are said")

    def test_row_key_as_the_game(self):
        """(code review 2026-12-15) alliance_calls.lua C.rowKey: one row per who and kind"""
        for text, key in (("pt2 hold magic", "pt2|hold"), ("hold", "|hold"), ("party 2 hold", "pt2|hold"), ("all hold", "|hold"),
                          ("go", "|hold"), ("koten and mira to ledge", "koten mira|place"), ("stay", "|place"), ("follow", "|place"),
                          ("layout air", "|place"), ("away 20", "|away"), ("side", "|side"), ("front", "|side"),
                          ("hold 2hr", "|hold2hr"), ("sleep adds off", "|sleep"), ("pt3 assist off", "pt3|assist"),
                          ("stop melee", "|hold"), ("healers support pt1", "healers|support"), ("mb thunder", "|mb"),
                          ("kill it", None), ("all 2hr", None), ("tactic x", None), ("tank swap", None), ("keep asleep crab", None),
                          ("hello there", None)):
            self.assertEqual(lp.row_key(text), key, text)

    def test_row_kinds_and_holds_second_review(self):
        """(second review 2026-12-15) spread / stack and bring are kinds of their own; two holds for the same who add up"""
        for text, key in (("spread", "|spread"), ("spread 6", "|spread"), ("stack", "|spread"), ("pt2 stack", "pt2|spread"),
                          ("bring to camp", "|bring")):
            self.assertEqual(lp.row_key(text), key, text)
        for text, held in (("hold", "all"), ("hold melee", "melee"), ("pt2 hold magic", "magic"), ("stop melee", "melee"),
                           ("stop casting", "magic"), ("stop dps", "all"), ("hold off", None), ("hold melee off", None), ("go", None),
                           ("hold 2hr", None)):
            self.assertEqual(lp.row_parts(text)[2], held, text)
        self.assertEqual(lp.row_parts("please party 2 hold melee")[3], "please party 2")
        self.assertEqual(lp.merge_hold("pt2 hold melee", "pt2 hold magic"), "pt2 hold")
        self.assertEqual(lp.merge_hold("hold magic", "stop melee"), "hold")
        self.assertIsNone(lp.merge_hold("pt2 hold", "pt2 hold magic"))
        self.assertIsNone(lp.merge_hold("pt2 hold melee", "pt2 hold off"))
        plan, left = lp.clean({"defaultCalls": ["follow", "assist on", "sleep adds", "pt2 hold melee", "mb ice", "pt2 hold magic",
                                                "to camp", "spread", "bring to camp"]}, True)
        self.assertEqual(plan["defaultCalls"], ["follow", "assist on", "sleep adds", "pt2 hold", "mb ice", "spread", "bring to camp"])
        self.assertEqual(left, ["the Defaults row to camp (row 1 says that for everyone: follow)"])

    def test_an_old_party_assist_becomes_a_row(self):
        plan, _ = lp.clean({"defaults": {1: {"assist": 1}, 3: {"assist": 0, "engage": "first"}}}, True)
        self.assertEqual(plan["defaultCalls"], ["follow", "assist on", "pt3 assist off"],
                         "an older plan's party with Auto-assist off: a row of the Defaults")
        self.assertEqual(plan["defaults"], {3: {"engage": "first"}})
        plan, _ = lp.clean({"defaultCalls": ["follow"], "defaults": {3: {"assist": 0}}}, True)
        self.assertEqual(plan["defaultCalls"], ["follow", "assist on"], "a plan with Defaults: its rows only")


class EveryField(unittest.TestCase):
    def test_the_sample_has_every_field(self):
        plan, left = lp.clean(EVERY_FIELD, True)
        self.assertEqual(left, [])
        for key in set(lp.empty_plan()) | set(plan):
            self.assertTrue(plan.get(key) not in (None, {}, [], {1: [], 2: [], 3: []}, {1: {}, 2: {}, 3: {}}),
                            "EVERY_FIELD gives %s no value: add one, so this test covers it" % key)

    def test_clean_and_as_table_keep_every_field(self):
        plan, _ = lp.clean(EVERY_FIELD, True)
        again, left = lp.clean(lp.as_table(plan), True)
        self.assertEqual(left, [])
        for key in set(plan) | set(again):
            self.assertEqual(again.get(key), plan.get(key), "%s is lost or changed by clean(as_table())" % key)
        self.assertEqual(again["cleanse"], ["paralyze", "silence", "doom"])
        self.assertEqual(again["zones"][7]["assign"], {1: "a", 3: "wall"})

    def test_the_plan_file_keeps_every_field(self):
        folder = server_with(None)
        plan, _ = lp.clean(EVERY_FIELD, True)
        lp.keep(folder, 4, "every", plan, now=1765600000)
        back = lp.saved(lp.read_store(folder), 4, "every")["plan"]
        for key in plan:
            self.assertEqual(back.get(key), plan.get(key), "%s is lost or changed through the plan file" % key)

    def test_a_share_keeps_every_shared_field(self):
        plan, _ = lp.clean(EVERY_FIELD, True)
        share = lp.to_share(plan)
        for text in (lp.encode(share), lp.file_text(share)):
            back, left = lp.parse(text)
            self.assertEqual(left, [])
            for key in set(plan) - NOT_SHARED - {"slots", "roles"}:
                expected = plan[key]
                if key == "zones":
                    expected = {7: dict(plan["zones"][7], marks={n: {a: m[a] for a in "xyz"} for n, m in plan["zones"][7]["marks"].items()})}
                self.assertEqual(back.get(key), expected, "%s is lost or changed in a share" % key)
            self.assertEqual(back["roles"]["tanks"], ["#2.1", "#1.1"])
            self.assertEqual(back["slots"][3][3], {"need": "healer"})
            self.assertEqual(back["slots"][1][1], {"job": "PLD", "sub": "WAR", "rs": {"set": 1}})


class RowOrder(unittest.TestCase):
    """(2026-12-16) rowOrder = 1: the Defaults rows are in the game's new read order. The launcher keeps the mark, never
    reorders, and marks only a plan it makes new."""
    NEW = ["follow", "join engage", "defend on", "sleep adds", "getup now", "rest on", "restfight off", "sleepers rest off",
           "mages rest on"]

    def test_a_new_plan_has_it(self):
        self.assertEqual(lp.empty_plan()["rowOrder"], 1)

    def test_an_old_plan_stays_without_it(self):
        plan, _ = lp.clean({"defaultCalls": ["follow", "assist on", "sleep adds", "pt2 to ledge"]}, True)
        self.assertNotIn("rowOrder", plan)
        self.assertNotIn("rowOrder", lp.as_table(plan))
        plan, _ = lp.clean({"rowOrder": 2, "defaultCalls": ["follow"]}, False)
        self.assertNotIn("rowOrder", plan, "only the value 1 is the mark")

    def test_the_rows_are_never_reordered(self):
        for keep in (True, False):
            plan, left = lp.clean({"rowOrder": 1, "defaultCalls": list(self.NEW)}, keep)
            self.assertEqual(plan["defaultCalls"], self.NEW)
            self.assertEqual(plan["rowOrder"], 1)

    def test_it_survives_a_read_write(self):
        folder = server_with(None)
        plan, _ = lp.clean({"rowOrder": 1, "defaultCalls": list(self.NEW)}, True)
        lp.keep(folder, 4, "marked", plan, now=1765600000)
        back = lp.saved(lp.read_store(folder), 4, "marked")["plan"]
        self.assertEqual(back.get("rowOrder"), 1)
        self.assertEqual(back["defaultCalls"], self.NEW)

    def test_it_survives_an_export_import(self):
        plan, _ = lp.clean({"rowOrder": 1, "defaultCalls": list(self.NEW)}, True)
        share = lp.to_share(plan)
        for text in (lp.encode(share), lp.file_text(share)):
            back, _ = lp.parse(text)
            self.assertEqual(back.get("rowOrder"), 1)
            self.assertEqual(back["defaultCalls"], self.NEW)

    def test_shown_as_the_menu_shows_them(self):
        plan, _ = lp.clean({"rowOrder": 1, "defaultCalls": list(self.NEW)}, True)
        self.assertTrue(lp.defaults_text(plan).startswith("sleepers rest off; mages rest 100; follow"))

    def test_an_old_sleep_adds_row_is_kept_for_the_game(self):
        # (F17) a plan saved with the row: read without error, left where it is (the game drops it at its next read), shown marked
        rows = ["follow", "join engage", "defend on", "sleep adds", "getup now", "rest on", "restfight off", "pt2 to ledge"]
        plan, left = lp.clean({"rowOrder": 1, "defaultCalls": list(rows)}, True)
        self.assertEqual(plan["defaultCalls"], rows)
        self.assertEqual(lp.defaults_text(plan).split("; ")[0], "pt2 to ledge")
        self.assertIn("sleep adds (removed by the game at the next load)", lp.defaults_text(plan))
        plan, left = lp.clean({"defaultCalls": ["follow", "assist on", "pt2 sleep adds off", "hold"]}, True)
        self.assertEqual(plan["defaultCalls"], ["follow", "assist on", "pt2 sleep adds off", "hold"])
        self.assertEqual(left, [])

    def test_base_rows_are_counted_not_fixed(self):
        six = ["follow", "join engage", "defend on", "getup now", "rest on", "restfight off", "pt2 to ledge", "hold"]
        plan, _ = lp.clean({"rowOrder": 1, "defaultCalls": six}, True)
        self.assertEqual(lp.defaults_text(plan), "pt2 to ledge; hold; follow; join engage; defend on; getup now; rest 100; restfight off",
                         "(F17) six base rows: counted from the list, not a fixed seven")

    def test_every_base_word_maps_to_its_row(self):
        """(final review) every word of the game's plans.BASE_WORDS maps to its row; with the server's file at hand, read from it"""
        words = dict(lp.BASE_WORDS)
        src = os.path.join(os.path.dirname(KIT), "srv-fb", "modules", "custom", "lua", "alliance_plans.lua")
        if os.path.exists(src):
            with open(src, encoding="utf-8", errors="replace") as f:
                text = f.read()
            block = text.split("plans.BASE_WORDS =", 1)[1].split("}", 1)[0]
            import re
            words = dict(re.findall(r"\['([^']+)'\] = '(\w+)'", block))
            order = re.findall(r"\bkind = '(\w+)'", text.split("plans.BASE =", 1)[1].split("plans.NOTHING_ELSE", 1)[0])
            self.assertEqual(order, lp.BASE_KINDS, "the game's base rows, in their order")
            self.assertEqual(words, lp.BASE_WORDS, "the launcher's words are the game's")
        for word, row in list(words.items()) + list(lp.OLD_WORDS.items()):
            self.assertEqual(lp.BASE_KINDS[lp.base_kind(word)], row, word)
        plan, left = lp.clean({"defaultCalls": ["follow close", "join first"]}, True)
        self.assertEqual(plan["defaultCalls"][:2], ["follow close", "join first"], "follow close is kept as written")
        self.assertEqual(left, [])
        plan, left = lp.clean({"rowOrder": 1, "defaultCalls": ["follow far", "join engage", "defend on", "getup now", "rest on", "restfight off"]}, True)
        self.assertEqual(left, [], "no false left-out row for follow far")

    def test_round_three_rows(self):
        # (2026-12-17) twelve base rows; the rows with a number take any whole one in their range
        twelve = ["follow", "join me", "engagedist 20", "tankpos ledge", "meleepos side", "rangedpos any", "spacing 0", "raisewait 3", "getup now",
                  "weakness act", "rest 100", "restfight off"]
        self.assertEqual([lp.base_kind(c) for c in twelve], list(range(12)))
        self.assertEqual([lp.base_kind(c) for c in ("meleepos withyou", "rangedpos", "spacing 21", "koten meleepos side", "position side", "stack", "side")], [None] * 7)
        plan, left = lp.clean({"rowOrder": 1, "attackWords": 1, "defaultCalls": twelve + ["koten mira meleepos ta"]}, True)
        self.assertEqual((plan["defaultCalls"], left), (twelve + ["koten mira meleepos ta"], []))
        self.assertEqual(plan["more"]["attackWords"] if "more" in plan else plan.get("attackWords"), 1, "what the game marks stays")
        self.assertEqual([lp.base_kind(c) for c in ("engagedist 4", "engagedist 61", "raisewait 1000", "pt2 engagedist 20", "away 20")], [None] * 5)
        # (2026-12-20, the owner) Wait for Raise 0 = Don't wait: a base row too
        self.assertEqual(lp.base_kind("raisewait 0"), lp.BASE_KINDS.index("raisewait"))
        eight = ["follow", "join me", "engagedist 33", "raisewait 7", "getup now", "weakness act", "rest 100", "restfight off"]
        own = ["pt%d away %d" % (n % 3 + 1, n) for n in range(3, 4)] + ["pt2 engagedist 10", "mira raisewait 30"]
        plan, left = lp.clean({"rowOrder": 1, "defaultCalls": eight + own}, True)
        self.assertEqual((plan["defaultCalls"], left), (eight + own, []))
        self.assertEqual(lp.defaults_text(plan), "; ".join(own + eight))
        # a plan from before keeps its two rows as they stand: the game joins them
        plan, left = lp.clean({"defaultCalls": ["follow", "join order", "defend off", "getup now"]}, True)
        self.assertEqual((plan["defaultCalls"], left), (["follow", "join order", "defend off", "getup now"], []))

    def test_format_marks_and_names_in_a_share(self):
        # (2026-12-17) the game's marks of a plan's format go with a shared plan, also one the launcher does not know; no name does
        raw = {"name": "fafnir", "version": 2, "rowOrder": 1, "attackWords": 1, "standWords": 2, "general": True, "joinWas": {"lost": "koten"},
               "lineup": {1: ["koten", "mira"]}, "roles": {"tanks": ["koten", "gone"]},
               "slots": {1: {1: {"job": "PLD", "name": "koten"}, 2: {"job": "RNG", "name": "mira"}}},
               "defaultCalls": ["follow", "join defend", "koten meleepos side", "koten mira spacing 4", "stranger tankpos ledge", "pt2 hold magic", "rng autoattack off", "koten tank swap"],
               "tactics": {"air": {"about": "", "on": ["mira autoattack off", "mages hold magic", "to koten"]}}, "macros": ["/p koten hold", "/p hold"]}
        plan, left = lp.clean(raw, True)
        share = lp.to_share(plan)
        back, _ = lp.parse(lp.share_code(share) if hasattr(lp, "share_code") else lp.encode(share))
        for one in (share, back):
            self.assertEqual((one["more"], one.get("rowOrder")), ({"attackWords": 1, "standWords": 2}, 1))
            self.assertEqual(one["defaultCalls"], ["follow", "join defend", "slot11 meleepos side", "slot11 slot12 spacing 4", one["defaultCalls"][4], "pt2 hold magic",
                                                   "rng autoattack off", "slot11 tank swap"])
            self.assertRegex(one["defaultCalls"][4], r"^slot\d\d tankpos ledge$")
            self.assertEqual(one["tactics"]["air"]["on"], ["slot12 autoattack off", "mages hold magic", "to koten"], "a mark keeps its name")
            self.assertEqual(one["macros"], ["/p hold"])
        self.assertEqual(lp.as_table(back).get("attackWords"), 1, "and is written with the plan that is kept")
        self.assertEqual(lp.as_table(lp.empty_plan()).get("attackWords"), 1)
        self.assertNotIn("attackWords", lp.as_table(lp.clean({"defaultCalls": ["follow"]}, False)[0]), "a plan from before stays one")

    def test_rest_rows(self):
        # sleep adds is no base row
        self.assertEqual(lp.base_kind("restfight off"), lp.RESTFIGHT_ROW)
        self.assertEqual(lp.base_kind("restfight 40"), 11)
        self.assertEqual(lp.base_kind("getup safe"), 8)
        self.assertEqual(lp.base_kind("rest off"), 10)
        self.assertEqual(lp.base_kind("join first"), 1)
        self.assertEqual(lp.base_kind("sleep adds"), None)
        self.assertEqual(lp.base_kind("restfight 5"), None)
        # (2026-12-17) Rest between fights reads alike, both up to 100; "rest on" of a plan from before is the same row
        self.assertEqual([lp.base_kind(c) for c in ("rest off", "rest 10", "rest 85", "rest 100", "rest on")], [lp.REST_ROW] * 5)
        self.assertEqual([lp.base_kind(c) for c in ("rest 9", "rest 101", "restfight 101", "mages rest 80")], [None] * 4)
        self.assertEqual(lp.base_kind("restfight 100"), lp.RESTFIGHT_ROW)
        self.assertEqual(lp.base_kind("mira restfight 40"), None)
        plan, left = lp.clean({"defaultCalls": ["follow", "assist on", "sleep adds", "restfight 30"]}, True)
        self.assertEqual(plan["defaultCalls"][-1], "restfight 30")
        self.assertEqual(left, [])


class TheFile(unittest.TestCase):
    def test_no_server_folder(self):
        """(review L2) with no server folder set, nothing is read or written in the launcher's own folder"""
        here = os.getcwd()
        empty = tempfile.mkdtemp(prefix="xifo-plans-cwd-")
        os.chdir(empty)
        try:
            for folder in ("", None, os.path.join(empty, "missing")):
                with self.assertRaises(lp.PlanError) as said:
                    lp.read_store(folder)
                self.assertIn("server folder", str(said.exception))
                with self.assertRaises(lp.PlanError):
                    lp.keep(folder, 4, "x", lp.empty_plan())
            self.assertEqual(os.listdir(empty), [])
        finally:
            os.chdir(here)

    def test_the_server_writes_meanwhile(self):
        """(review L3) the map server writes the same file: the launcher writes through a name of its own, and refuses
        to replace a file that changed after it was read"""
        folder = server_with(STORE)
        store = lp.read_store(folder)
        server_wrote = STORE.replace("}\n", "{owner=9,name=\"late\",plan={}},\n}\n", 1) if STORE.endswith("}\n") else STORE + "\n"
        with open(lp.data_path(folder), "wb") as f:
            f.write(server_wrote.encode("latin-1"))
        with open(lp.data_path(folder) + ".tmp", "wb") as f:
            f.write(b"the server's own tmp file")
        with self.assertRaises(lp.ChangedMeanwhile):
            lp.write_store(folder, store)
        self.assertEqual(data(folder), server_wrote, "the server's file is as it wrote it")
        with open(lp.data_path(folder) + ".tmp", "rb") as f:
            self.assertEqual(f.read(), b"the server's own tmp file", "the server's tmp file is not touched")
        self.assertFalse(os.path.exists(lp.data_path(folder) + ".launcher.tmp"))
        lp.write_store(folder, lp.read_store(folder))
        self.assertEqual(data(folder), lp.store_text(lp.read_store(folder)), "read again, it is written")
        fresh = server_with(None)
        early = lp.read_store(fresh)
        with open(lp.data_path(fresh), "wb") as f:
            f.write(STORE.encode("latin-1"))
        with self.assertRaises(lp.ChangedMeanwhile):
            lp.write_store(fresh, early)


class Editing(unittest.TestCase):
    def test_what_a_person_types(self):
        self.assertEqual(lp.parse_need("whm/blm"), {"job": "WHM", "sub": "BLM"})
        self.assertEqual(lp.parse_need("Any Healer"), {"need": "healer"})
        self.assertEqual(lp.parse_need("anyone"), {"need": "any"})
        self.assertIsNone(lp.parse_need(""))
        with self.assertRaises(lp.PlanError):
            lp.parse_need("wizard")
        self.assertEqual(lp.need_text({"job": "WHM", "sub": "BLM"}), "WHM/BLM")
        self.assertEqual(lp.need_text({"need": "tank"}), "any tank")
        self.assertEqual(lp.parse_names("Oriel, #2.1; pt3 2, 1.4, oriel"), ["oriel", "#2.1", "#3.2", "#1.4"])
        with self.assertRaises(lp.PlanError):
            lp.parse_names("two words")
        self.assertEqual(lp.parse_keyed("air: ranged only\n\nGround:", False, "tactic"), {"air": "ranged only", "ground": ""})
        self.assertEqual(lp.parse_keyed("stun: Absolute Terror, Horrid Roar", True, "watchlist"), {"stun": ["absolute terror", "horrid roar"]})
        with self.assertRaises(lp.PlanError):
            lp.parse_keyed("two words: x", False, "tactic")
        self.assertEqual(lp.keyed_text({"b": "x", "a": ["1", "2"]}), "a: 1, 2\nb: x")

    def test_places_follow_the_line_up(self):
        plan = lp.empty_plan()
        plan["lineup"][2] = ["koten", "mira"]
        plan["slots"][2] = {1: {"job": "NIN"}, 3: {"need": "any"}}
        plan["roles"]["tanks"] = ["#2.3", "oriel"]
        lp.sync_slots(plan)
        self.assertEqual(plan["slots"][2][3]["name"], "koten")
        self.assertEqual(plan["slots"][2][2], {"auto": True, "name": "mira"})
        self.assertEqual(plan["roles"]["tanks"], ["koten", "oriel"])
        plan["lineup"][2] = ["mira"]
        lp.sync_slots(plan)
        self.assertNotIn("name", plan["slots"][2][3])
        self.assertIn("places", lp.summary(plan))


class Window(unittest.TestCase):
    """The window is built on a hidden Tk root and driven through its own methods (skipped where Tk has no display)."""

    def test_show_edit_save(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as problem:   # no display
            self.skipTest("no Tk here: %s" % problem)
        root.withdraw()
        import launcher_plans_gui as gui
        folder = server_with(STORE)
        theme = dict(BG="#101010", PANEL="#202020", PANEL2="#303030", FG="#ffffff", DIM="#909090", GOLD="#d0b060", ACCENT="#8a2030", UI_FONT="Segoe UI")
        try:
            win = gui.open_dialog(root, theme, folder, 4, "Tester")
            self.assertEqual(win.listbox.get(0, "end"), ("tiamat",))
            self.assertEqual(win.name_box.get(), "tiamat")
            self.assertEqual(win.role_boxes["tanks"].get(), "koten, oriel")
            self.assertEqual(win.need_boxes[(2, 2)].get(), "WHM/BLM")
            self.assertEqual(win.member_labels[(2, 2)].cget("text"), "mira")
            self.assertEqual(win.need_boxes[(3, 3)].get(), "any healer")
            before = data(folder)
            win.save_changes()
            self.assertEqual(data(folder).replace("saved=%d" % lp.saved(lp.read_store(folder), 4, "tiamat")["saved"], "saved=1765600000"), before,
                             "saving a plan nobody changed writes the same plan")
            win.role_boxes["tanks"].delete(0, "end")
            win.role_boxes["tanks"].insert(0, "oriel, #3.3")
            win.need_boxes[(3, 4)].set("any tank")
            win.text_boxes["tactics"].insert("end", "\nburnphase: everything at once")
            win.name_box.delete(0, "end")
            win.name_box.insert(0, "Tiamat2")
            win.save_changes()
            store = lp.read_store(folder)
            self.assertIsNone(lp.saved(store, 4, "tiamat"), "a new name renames the plan")
            plan = lp.saved(store, 4, "tiamat2")["plan"]
            self.assertEqual(plan["roles"]["tanks"], ["oriel", "#3.3"])
            self.assertEqual(plan["slots"][3][4], {"need": "tank"})
            self.assertEqual(plan["tactics"]["burnphase"], {"about": "everything at once", "on": []})
            self.assertEqual(plan["defaultCalls"], ["follow", "assist on", "sleep adds"], "the Defaults are kept")
            self.assertEqual(plan["lineup"][2], ["koten", "mira"], "the line-up is kept")
            self.assertEqual(plan["zones"][7]["marks"]["wall"]["z"], 200.5, "and the marks")
            win.role_boxes["tanks"].insert("end", ", two words")
            win.save_changes()
            self.assertIn("not a member", win.status.cget("text"))
            win.take_in(CODE, "fromcode")
            self.assertTrue(lp.saved(lp.read_store(folder), 4, "fromcode")["shared"])
            win.take_in("os.system('x')", "bad")
            self.assertIsNone(lp.saved(lp.read_store(folder), 4, "bad"))
            win.copy_code()
            self.assertIn("clipboard", win.status.cget("text"))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
