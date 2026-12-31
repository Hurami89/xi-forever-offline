"""(2026-12-29, Discord: "Restore a backup" after a full reinstall) A backup of ANOTHER installation put into a new one.

REAL here: a launcher installation of the test run's own (worldtest.py) with a real MariaDB, the launcher's own
restore_backup_file, and launcher_update.update_database with a small server folder of the test's (one game-data file, one
migration). The backup is the pristine one (a world with characters and Trove items); the world in use is made a new
installation's: another world id, no characters, nothing in the Trove.
NOT tested here: the launcher's window (dev/launcher-tests/test_restore_button.py), a whole server release's SQL.
Run: python test_trove_other_world.py"""
import json, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worldtest as wt
from worldtest import tt, trove, WORLD, ACC, CHAR, CHAR2
import launcher_setup
import launcher_update as lu

KIT = None
NAMES = (launcher_setup.DB_NAME, launcher_setup.DB_USER)
MIGRATION = '''def migration_name(): return "a new column"
def check_preconditions(cur): pass
def needs_to_run(cur):
    cur.execute("SHOW COLUMNS FROM chars LIKE 'added_later'")
    return not cur.fetchone()
def migrate(cur, db): cur.execute("ALTER TABLE chars ADD COLUMN added_later INT NOT NULL DEFAULT 7")
'''


# what the server's forever_beta_shirt.sql does at every update: a marker for each character, a new shirt by mail
SHIRT = """INSERT IGNORE INTO char_vars (charid, varname, value) SELECT charid, '[FBShirt]Reissue', 2 FROM char_vars WHERE varname = '[FBShirt]Given';
INSERT INTO delivery_box (charid, box, itemid, quantity, senderid, sender) SELECT charid, 1, 25725, 1, charid, 'Forever Offline' FROM char_vars WHERE varname = '[FBShirt]Given';
DELETE FROM char_vars WHERE varname LIKE 'SQUAD\\_LS\\_%' AND value IN (25723);
"""


def setUpModule():
    global KIT
    try:
        KIT = wt.Kit()
    except Exception as e:
        raise unittest.SkipTest(f"no MariaDB package to test with ({e})")
    KIT.build_pristine()
    launcher_setup.DB_NAME, launcher_setup.DB_USER = WORLD, wt.USER       # (the update always writes to the kit's own names)
    os.makedirs(os.path.join(KIT.server, "sql"), exist_ok=True)
    os.makedirs(os.path.join(KIT.server, "tools", "migrations"), exist_ok=True)
    with open(os.path.join(KIT.server, "sql", "test_game_data.sql"), "w") as handle:
        handle.write("DROP TABLE IF EXISTS test_game_data;\nCREATE TABLE test_game_data (v INT) ENGINE=InnoDB;\nINSERT INTO test_game_data VALUES (510);\n")
    with open(os.path.join(KIT.server, "sql", "test_shirt.sql"), "w") as handle:
        handle.write(SHIRT)
    with open(os.path.join(KIT.server, "tools", "migrations", "900_added_later.py"), "w") as handle:
        handle.write(MIGRATION)


def tearDownModule():
    launcher_setup.DB_NAME, launcher_setup.DB_USER = NAMES
    if KIT is not None:
        KIT.close()


class OtherWorld(unittest.TestCase):
    def setUp(self):
        KIT.fresh()
        self.kit, self.lines = KIT.kit, []
        self.cfg = dict(KIT.cfg, game_user="worldplayer")
        self.version(None)
        self.addCleanup(setattr, trove, "servers_running", trove.servers_running)
        trove.servers_running = lambda: False
        self.old_world = trove.world_id(self.q)
        self.items = self.q("SELECT * FROM warehouse_item ORDER BY id")
        self.bags = self.q("SELECT * FROM char_inventory ORDER BY charid, location, slot")
        KIT.root_sql("DELETE FROM chars;\n" + "".join(f"DELETE FROM {t};\n" for t in trove.TABLES)
                     + "DELETE FROM char_inventory;\nUPDATE coop_meta SET v = 'the-new-installation' WHERE k = 'world_id';\n"
                     "UPDATE accounts SET password = 'of-the-new-one' WHERE login = 'worldplayer';\n", database=WORLD)

    def q(self, sql, params=()):
        return trove.cli_runner(KIT.cfg, database=WORLD, root=True)(sql, params)

    def version(self, text):
        path = os.path.join(KIT.server, "VERSION.txt")
        if text:
            with open(path, "w") as handle:
                handle.write(text + "\n")
        elif os.path.exists(path):
            os.remove(path)

    def restore(self, path=None, **k):
        return trove.restore_backup_file(self.cfg, path or KIT.pristine, self.kit, k.pop("backup_first", True), log=self.lines.append, **k)

    def refused(self, path=None, **k):
        """Refused, and nothing changed: every table, no journal, no folder beside the database."""
        before = KIT.checksums()
        with self.assertRaises(trove.TroveRefusal) as caught:
            self.restore(path, **k)
        self.assertEqual(KIT.checksums(), before)
        self.assertIsNone(trove.restore_pending(self.kit))
        self.assertEqual(launcher_setup.restore_folders(KIT.mariadb), [])
        self.assertIn("Nothing was changed", str(caught.exception)) if caught.exception.code != trove.OTHER_WORLD else None
        return caught.exception

    def test_1_asked_first_then_restored_and_the_way_back(self):
        asked = self.refused()
        self.assertEqual(asked.code, trove.OTHER_WORLD)
        self.assertIn("from another installation", str(asked))
        self.assertEqual([n for n in os.listdir(os.path.join(self.kit, "backups")) if n.endswith(".sql")], [])       # (asked before anything is done)
        done = self.restore(other_world=True, backup_first=False)
        self.assertTrue(os.path.isfile(done["saved"]), "the world of now is saved whatever the box says")
        self.assertEqual(trove.world_id(self.q), self.old_world)
        self.assertEqual(self.q("SELECT * FROM warehouse_item ORDER BY id"), self.items)
        self.assertEqual(self.q("SELECT * FROM char_inventory ORDER BY charid, location, slot"), self.bags)
        # brought to the installed version, and this installation's login works in it
        self.assertEqual(self.q("SELECT v FROM test_game_data"), [("510",)])
        self.assertEqual(self.q("SELECT DISTINCT added_later FROM chars"), [("7",)])
        self.assertEqual(self.q("SELECT password FROM accounts WHERE login = 'worldplayer'"), [("of-the-new-one",)])
        self.assertEqual(KIT.broken(), [])
        # the way back: that backup and no other of that world, although this world has Trove items now
        manifest = trove.read_manifest(done["saved"])
        self.assertFalse(trove._is_other_world(self.q, manifest, self.kit, self.cfg))
        self.assertTrue(trove._is_other_world(self.q, dict(manifest, sha256="0" * 64), self.kit, self.cfg))
        os.remove(os.path.join(self.kit, "backups", trove.RESTORE_LOG))           # (review) also without the log: the marker says it
        self.assertFalse(trove._is_other_world(self.q, manifest, self.kit, self.cfg))
        self.restore(done["saved"])
        self.assertEqual((trove.world_id(self.q), self.q("SELECT COUNT(*) FROM chars")), ("the-new-installation", [("0",)]))

    def test_2_a_world_where_trove_was_used(self):
        KIT.root_sql("INSERT INTO warehouse_account (accid, owner_login, owner_created) VALUES (1, 'x', NOW());\n", database=WORLD)
        for agreed in (False, True):
            said = self.refused(other_world=agreed)
            self.assertEqual(said.code, "backup")
            self.assertIn("Trove items or history", str(said))

    def test_3_versions(self):
        self.version("v0.5.11")
        newer = os.path.join(self.kit, "backups", "db-newer.sql")
        trove.dump_database(KIT.cfg, newer, kit=self.kit, running=False)
        self.assertEqual(trove.read_manifest(newer)["versions"], {"server": "v0.5.11"})
        KIT.root_sql("UPDATE coop_meta SET v = 'yet-another' WHERE k = 'world_id';\n", database=WORLD)
        self.version("v0.5.10")
        self.assertIn("Update first", str(self.refused(newer, other_world=True)))
        self.version("v0.5.11")
        self.assertEqual(self.refused(newer).code, trove.OTHER_WORLD)

    def other_backup(self, sql):
        """The old world with these changes, as a backup; the new installation is in use again after it."""
        KIT.fresh()
        KIT.root_sql(sql, database=WORLD)
        path = os.path.join(KIT.tmp, "db-old.sql")
        trove.dump_database(KIT.cfg, path, kit=self.kit, running=False)
        KIT.root_sql("DELETE FROM chars;\n" + "".join(f"DELETE FROM {t};\n" for t in trove.TABLES)
                     + "DELETE FROM char_vars;\nDELETE FROM delivery_box;\nDELETE FROM accounts WHERE login IN ('player2', 'gm1');\n"
                     "UPDATE coop_meta SET v = 'the-new-installation' WHERE k = 'world_id';\n", database=WORLD)
        return path

    def test_4_another_login_and_the_other_windows(self):
        copy = ("INSERT INTO accounts (id, login, password, timecreate, timelastmodify, status, priv) VALUES "
                "({}, '{}', '{}', NOW(), NOW(), 1, 1);\n")
        path = self.other_backup(copy.format(1900, "player2", "old2") + copy.format(1901, "gm1", "old-gm"))
        KIT.root_sql(copy.format(1500, "player2", "new2") + copy.format(1501, "gm1", "new-gm")
                     + "UPDATE accounts SET login = 'somebody', password = 'new1' WHERE login = 'worldplayer';\n", database=WORLD)
        self.cfg.update(game_user="somebody")              # (review) the other two set up just now: not in the window's cfg yet
        tt.set_switch(self.kit, False)
        self.addCleanup(tt.set_switch, self.kit, True)
        notes = " ".join(self.restore(path, other_world=True)["out"]["notes"])
        self.assertIn("login of this installation", notes)
        self.assertIn("switch Trove on", notes)
        self.assertEqual(self.q("SELECT id, login, password FROM accounts WHERE login IN ('somebody', 'worldplayer', 'player2', 'gm1') ORDER BY id"),
                         sorted([(str(ACC), "somebody", "new1"), ("1900", "player2", "new2"), ("1901", "gm1", "new-gm")], key=lambda r: int(r[0])))
        # the trove is still its owner's
        self.assertEqual(self.q("SELECT COUNT(*) FROM warehouse_account w JOIN accounts a ON a.id = w.accid AND a.login = w.owner_login "
                                "AND a.timecreate <=> w.owner_created"), self.q("SELECT COUNT(*) FROM warehouse_account"))

    def test_10_an_update_that_does_not_go_through(self):
        # (review) the client ends with 0 after an error in a SOURCEd file: that is no update
        path = os.path.join(KIT.server, "sql", "test_game_data.sql")
        with open(path) as handle:
            good = handle.read()
        self.addCleanup(lambda: open(path, "w").write(good))
        with open(path, "w") as handle:
            handle.write("INSERT INTO nonsense VALUES (1);\n" + good)
        said = self.refused(other_world=True)
        self.assertEqual(said.code, "failed")
        self.assertIn("did not go through", str(said))
        for server in (os.path.join(KIT.tmp, "no-server"), os.path.join(KIT.tmp, "empty-server")):
            if "empty" in server:
                os.makedirs(os.path.join(server, "sql"))
            self.cfg["server_dir"] = server
            self.assertIn("SQL files were not found", str(self.refused(other_world=True)))

        self.cfg["server_dir"] = KIT.server
        # a migration that only prints its error, as most of the server's do
        path2 = os.path.join(KIT.server, "tools", "migrations", "900_added_later.py")
        self.addCleanup(lambda: open(path2, "w").write(MIGRATION))
        with open(path, "w") as handle:
            handle.write(good)
        with open(path2, "w") as handle:
            handle.write(MIGRATION[:MIGRATION.index("def migrate")] + "def migrate(cur, db): print('it failed')\n")
        KIT.root_sql("ALTER TABLE chars ADD COLUMN added_later INT NOT NULL DEFAULT 7;\n", database=WORLD)     # (the installed version has it)
        self.assertIn("900_added_later", str(self.refused(other_world=True)))

    def test_12_a_second_backup_from_before_the_reinstall(self):
        # (review) after the first one the world id is the same: no question, but it is updated and the login works all the same
        self.restore(other_world=True)
        self.assertTrue(trove._from_before_reinstall(self.kit, self.cfg, trove.read_manifest(KIT.pristine)))
        KIT.root_sql("DROP TABLE test_game_data;\n", database=WORLD)
        between = os.path.join(self.kit, "backups", "db-between.sql")
        trove.dump_database(self.cfg, between, kit=self.kit, running=False)
        self.restore()
        self.assertFalse(trove._from_before_reinstall(self.kit, self.cfg, trove.read_manifest(between)), "made here, between the two")
        self.assertEqual(self.q("SELECT v FROM test_game_data"), [("510",)])
        self.assertEqual(self.q("SELECT DISTINCT added_later FROM chars"), [("7",)])
        self.assertEqual(self.q("SELECT password FROM accounts WHERE login = 'worldplayer'"), [("of-the-new-one",)])
        # a backup made here since then is an ordinary one
        own = os.path.join(self.kit, "backups", "db-own.sql")
        trove.dump_database(self.cfg, own, kit=self.kit, running=False)
        self.assertFalse(trove._from_before_reinstall(self.kit, self.cfg, trove.read_manifest(own)))

    def test_11_a_login_without_characters(self):
        path = self.other_backup("INSERT INTO accounts (id, login, password, timecreate, timelastmodify, status, priv) VALUES (1900, 'empty', 'x', NOW(), NOW(), 1, 1);\n")
        self.cfg["game_user"] = "empty"
        said = self.refused(path, other_world=True)
        self.assertEqual(said.code, "login")
        self.assertIn("no characters for it", str(said))
        self.assertIn("worldplayer", str(said))

    def test_9_a_second_window_set_up_after_the_restore(self):
        import setup_dualbox as sd
        KIT.root_sql("INSERT INTO accounts (id, login, password, timecreate, timelastmodify, status, priv) VALUES (1900, 'player2', 'old', NOW(), NOW(), 1, 1);\n", database=WORLD)
        hasher, password = (lambda new, old=None: "hash of " + new), lambda: self.q("SELECT id, password FROM accounts WHERE login = 'player2'")
        for made, want in ((False, "old"), (True, "hash of new")):
            conn = KIT.connect()
            sd.ensure_account(conn, "worldplayer", "player2", "new", hasher, new_login_made=made)
            conn.close()
            self.assertEqual(password(), [("1900", want)])

    def test_7_two_players_in_the_backup_is_not_guessed(self):
        path = self.other_backup("INSERT INTO accounts (id, login, password, timecreate, timelastmodify, status, priv) VALUES "
                                 f"(1900, 'secondone', 'x', NOW(), NOW(), 1, 1);\nUPDATE chars SET accid = 1900 WHERE charid = {CHAR2};\n")
        self.cfg["game_user"] = "somebody"
        said = self.refused(path, other_world=True)
        self.assertEqual(said.code, "login")
        self.assertIn("worldplayer", str(said))
        self.assertIn("secondone", str(said))

    def test_8_what_the_update_itself_adds_is_no_loss(self):
        # (review) the server's update marks a character that has the Forever Beta Shirt, and mails a new one
        path = self.other_backup(f"INSERT INTO char_vars (charid, varname, value) VALUES ({CHAR}, '[FBShirt]Given', 1), ({CHAR}, 'SQUAD_LS_1', 25723);\n"
                                 f"INSERT INTO delivery_box (charid, box, itemid, quantity, senderid, sender) VALUES ({CHAR}, 1, 4112, 3, {CHAR}, 'A friend');\n")
        self.restore(path, other_world=True)
        self.assertEqual(self.q("SELECT itemid, quantity, sender FROM delivery_box ORDER BY itemid"), [("4112", "3", "A friend"), ("25725", "1", "Forever Offline")])
        # ...but a mail that goes is one
        KIT.fresh()
        real = lu.update_database
        self.addCleanup(setattr, lu, "update_database", real)
        for loss in ("DELETE FROM delivery_box WHERE itemid = 4112", "UPDATE delivery_box SET quantity = 2 WHERE itemid = 4112",
                     "DELETE FROM char_vars WHERE varname = '[WH]gen'"):
            KIT.root_sql("".join(f"DELETE FROM {t};\n" for t in trove.TABLES) + "UPDATE coop_meta SET v = 'new' WHERE k = 'world_id';\n", database=WORLD)
            lu.update_database = lambda cfg, server, log=print, run=None: trove.run_sql(cfg, loss + ";\n", database=WORLD, root=True)
            self.assertEqual(self.refused(path, other_world=True).code, "failed")

    def test_5_an_update_that_goes_wrong(self):
        real = lu.update_database
        self.addCleanup(setattr, lu, "update_database", real)

        def failing(*a, **k):
            raise RuntimeError("ERROR 1064: a broken file")

        def doing(statement):
            return lambda cfg, server, log=print, run=None: trove.run_sql(cfg, statement + ";\n", database=WORLD, root=True)
        for update in (failing, doing("DELETE FROM char_inventory LIMIT 1"), doing("UPDATE char_inventory SET quantity = quantity + 1 LIMIT 1"),
                       doing("DELETE FROM warehouse_item LIMIT 1"), doing("DELETE FROM char_spells LIMIT 1"), doing(f"DELETE FROM chars WHERE charid = {CHAR}")):
            lu.update_database = update
            self.assertEqual(self.refused(other_world=True).code, "failed")

    def test_6_never_without_the_players_yes(self):
        with self.assertRaises(trove.TroveRefusal) as caught:
            trove.restore_world(self.cfg, KIT.pristine, kit=self.kit, confirm=lambda info: True, running=False, log=self.lines.append)
        self.assertIn("not a backup of this world", str(caught.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
