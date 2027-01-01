"""Portable V2 item unlocks, gear and stock. All data is synthetic and entirely in memory."""
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_passport as pp
import launcher_squad_backup as sb


class Cursor(sqlite3.Cursor):
    def execute(self, sql, params=()):
        return super().execute(sql.replace(" FOR UPDATE", "").replace("INSERT IGNORE", "INSERT OR IGNORE"), params)


class World(sqlite3.Connection):
    def cursor(self):
        return super().cursor(factory=Cursor)


class VisitorItems(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", factory=World)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE chars(charid INTEGER PRIMARY KEY, accid INTEGER, charname TEXT, nation INTEGER);
            CREATE TABLE char_vars(charid INTEGER, varname TEXT, value INTEGER, expiry INTEGER, PRIMARY KEY(charid,varname));
            CREATE TABLE char_inventory(charid INTEGER, location INTEGER, slot INTEGER, itemId INTEGER, quantity INTEGER,
                                        PRIMARY KEY(charid, location, slot));
            CREATE TABLE squad_mate(id INTEGER PRIMARY KEY, charid INTEGER, slot INTEGER, name TEXT, mjob INTEGER);
            CREATE TABLE squad_job(squad_id INTEGER, job INTEGER, level INTEGER);
            CREATE TABLE squad_equip(squad_id INTEGER, job INTEGER, slot INTEGER, itemid INTEGER);
            CREATE TABLE squad_unlock(charid INTEGER, itemid INTEGER, PRIMARY KEY(charid, itemid));
            CREATE TABLE coop_away(charid INTEGER PRIMARY KEY, accid INTEGER, nonce TEXT, state TEXT, generation INTEGER,
                                   squad INTEGER, updated TEXT);
            INSERT INTO chars VALUES (1, 77, 'Testhero', 0), (2, 88, 'Testguest', 0);
            INSERT INTO coop_away VALUES(1, 10, 'trip', 'away', 1, 1, '');
            CREATE TABLE accounts(id INTEGER PRIMARY KEY, login TEXT);
            INSERT INTO accounts VALUES(10, 'homeuser'), (77, 'coopaway');
            CREATE TABLE coop_guest(charid INTEGER, accid INTEGER, state TEXT);
            CREATE TABLE coop_receipts(charid INTEGER, nonce TEXT, generation INTEGER, accid INTEGER,
                                       login TEXT, host TEXT, PRIMARY KEY(charid,nonce));
            ALTER TABLE coop_away ADD host TEXT DEFAULT '{}';
            ALTER TABLE coop_away ADD since TEXT DEFAULT 'now';
            INSERT INTO squad_mate VALUES (11, 1, 1, 'Ally', 1);
            INSERT INTO squad_job VALUES (11, 1, 20);
            INSERT INTO squad_equip VALUES (11, 1, 0, 16535);
            INSERT INTO squad_unlock VALUES (1, 16535);
            INSERT INTO char_vars VALUES (1, 'SQUAD_ITEMU_4112', 1, 0), (1, 'SQUAD_AI_11', 21, 0),
                                         (1, '[SqM]11:4148', 3, 0);
            INSERT INTO char_inventory VALUES (1, 0, 1, 4151, 5);
        """)
        # Adapt schema discovery to the disposable database. No real Trove or network.
        for fn, impl in [
            ("table_columns", lambda cur, table: [row[1] for row in cur.execute(f"PRAGMA table_info({table})")]),
            ("world_identity", lambda conn: {"id": "home"}),
            ("_now", lambda: "2026-12-27 01:00:00"),
            ("ensure_tables", lambda conn: None),
            ("_trove_guard", lambda *args: None),
        ]:
            replacement = patch.object(pp, fn, impl)
            replacement.start()
            self.addCleanup(replacement.stop)
        self.cur = self.db.cursor()
        self.layout = pp.local_layout(self.cur)
        self.squad = pp.squad_layout(self.cur)

    def arrive(self):
        tables = pp._read(self.cur, self.layout, 1)
        squad = pp._read_squad(self.cur, self.squad, 1)
        ids = pp._put_squad(self.cur, self.squad, 2, squad, keep_ids=False)
        self.assertEqual(ids, {11: 12})
        pp._replace_rows(self.cur, self.layout, 2, tables, mates=ids)
        self.db.commit()

    def return_file(self, kind="return"):
        return pp.pack(pp._make(kind, pp._read(self.cur, self.layout, 2), "Testhero", {"id":"host"},
                                {"world":"home", "charid":1}, "trip", 2, pp.layout_signature(self.layout, self.squad),
                                squad=pp._read_squad(self.cur, self.squad, 2)))

    def variables(self, who):
        return dict(self.db.execute("SELECT varname,value FROM char_vars WHERE charid=?", (who,)))

    def test_delayed_or_crossed_return_cannot_replace_inventory(self):
        self.arrive()
        data = self.return_file()
        before = list(self.db.iterdump())
        for expected in ((2, "trip", 2), (1, "other", 2), (1, "trip", 1), (1, "trip", True)):
            with self.assertRaisesRegex(pp.PassportError, "different visit"):
                pp.come_home(self.db, data, expected_visit=expected)
            self.assertEqual(list(self.db.iterdump()), before)
        with self.assertRaisesRegex(pp.PassportError, "different visit"):
            pp.come_home(self.db, self.return_file("checkpoint"), expected_visit=(1, "trip", 2))
        self.assertFalse(pp.come_home(self.db, data, expected_visit=(1, "trip", 2))["already"])
        self.assertTrue(pp.come_home(self.db, data, expected_visit=(1, "trip", 2))["already"])
        self.db.execute("UPDATE coop_away SET generation=3")
        self.db.commit()
        with self.assertRaisesRegex(pp.PassportError, "already came home"):
            pp.come_home(self.db, data, expected_visit=(1, "trip", 2))

    def test_return_file_older_than_trade_checkpoint_is_refused(self):
        self.arrive()
        self.db.execute("UPDATE coop_away SET generation=3")
        self.db.commit()
        before = list(self.db.iterdump())
        with self.assertRaisesRegex(pp.PassportError, "predates"):
            pp.come_home(self.db, self.return_file())
        self.assertEqual(list(self.db.iterdump()), before)

    def test_an_older_checkpoint_cannot_roll_back_traded_inventory(self):
        self.arrive()
        checkpoint = self.return_file("checkpoint")
        self.db.execute("UPDATE coop_away SET generation=3")
        self.db.commit()
        before = list(self.db.iterdump())
        with self.assertRaisesRegex(pp.PassportError, "predates"):
            pp.take_back(self.db, 1, checkpoint)
        self.assertEqual(list(self.db.iterdump()), before)

    def test_an_old_confirmation_cannot_end_a_new_visit_or_discard_a_newer_copy(self):
        before = list(self.db.iterdump())
        for expected in (("another", 1), ("trip", 0)):
            with self.assertRaisesRegex(pp.PassportError, "changed"):
                pp.take_back(self.db, 1, expected_visit=expected)
            self.assertEqual(list(self.db.iterdump()), before)
        self.assertFalse(pp.take_back(self.db, 1, expected_visit=("trip", 1))["already"])
        self.assertEqual(self.db.execute("SELECT state FROM coop_away").fetchone(), ("home",))

    def test_orphan_equipment_or_job_never_silently_drops(self):
        self.arrive()
        before = list(self.db.iterdump())
        for table in ("squad_equip", "squad_job"):
            original = pp.unpack(self.return_file())
            block = original["squad"][table]
            block["rows"][0][block["cols"].index("squad_id")] = 9876
            with self.assertRaisesRegex(pp.PassportError, "matching mate"):
                pp.come_home(self.db, pp.pack(original))
            self.assertEqual(list(self.db.iterdump()), before)

    def test_entry_preserves_own_item_unlock_and_renumbers_only_mates(self):
        self.arrive()
        self.assertEqual(self.variables(2), {"SQUAD_ITEMU_4112":1, "SQUAD_AI_12":21, "[SqM]12:4148":3})
        self.assertEqual(self.db.execute("SELECT itemid FROM squad_equip WHERE squad_id=12").fetchall(), [(16535,)])

    def test_same_number_does_not_change_the_item_or_attach_it_to_a_squad_backup(self):
        key = "SQUAD_ITEMU_4112"
        self.assertEqual(pp._mate_var(key, {4112: 4151}), key)
        self.assertIsNone(sb._mate_match(key))
        self.assertEqual(pp._mate_var("SQUAD_LOOK_4112", {4112: 4151}), "SQUAD_LOOK_4151")

    def test_new_trade_and_gear_follow_the_owner_without_duplicating_the_stack(self):
        self.arrive()
        # The first Echo Drops unlock costs one. Also spend one of three previously issued medicines.
        self.db.executescript("""
            UPDATE char_inventory SET quantity=4 WHERE charid=2;
            INSERT INTO char_vars VALUES (2,'SQUAD_ITEMU_4151',1,0);
            UPDATE char_vars SET value=2 WHERE charid=2 AND varname='[SqM]12:4148';
            INSERT INTO squad_unlock VALUES (2,12448);
            INSERT INTO squad_equip VALUES (12,1,4,12448);
        """)
        data = self.return_file()
        self.assertFalse(pp.come_home(self.db, data)["already"])
        self.assertTrue(pp.come_home(self.db, data)["already"])
        self.assertEqual(self.variables(1), {"SQUAD_ITEMU_4112":1, "SQUAD_ITEMU_4151":1, "SQUAD_AI_11":21,
                                             "[SqM]11:4148":2})
        self.assertEqual(self.db.execute("SELECT itemId,quantity FROM char_inventory WHERE charid=1").fetchall(), [(4151,4)])
        self.assertEqual(self.db.execute("SELECT slot,itemid FROM squad_equip WHERE squad_id=11 ORDER BY slot").fetchall(),
                         [(0,16535), (4,12448)])
        self.assertEqual(self.db.execute("SELECT itemid FROM squad_unlock WHERE charid=1 ORDER BY itemid").fetchall(),
                         [(12448,), (16535,)])

    def test_older_host_omits_unlocks_without_restoring_spent_items(self):
        self.arrive()
        self.db.executescript("""
            DELETE FROM char_vars WHERE charid=2 AND varname IN ('SQUAD_ITEMU_4112','[SqM]12:4148');
            DELETE FROM squad_unlock WHERE charid=2;
            DELETE FROM char_inventory WHERE charid=2;
            DELETE FROM squad_equip WHERE squad_id=12;
            INSERT INTO squad_unlock VALUES (1,60070);
            INSERT INTO char_vars VALUES(1,'SQUAD_ITEMU_111',1,12345), (1,'SQUAD_ITEMU_112',2,0);
        """)
        pp.come_home(self.db, self.return_file("checkpoint"))
        self.assertEqual(self.variables(1), {"SQUAD_ITEMU_4112":1, "SQUAD_AI_11":21})
        self.assertEqual(self.db.execute("SELECT itemid FROM squad_unlock WHERE charid=1").fetchall(), [(16535,)])
        self.assertEqual(self.db.execute("SELECT * FROM char_inventory WHERE charid=1").fetchall(), [])
        self.assertEqual(self.db.execute("SELECT * FROM squad_equip WHERE squad_id=11").fetchall(), [])

    def test_stale_return_and_trove_rejection_leave_home_unchanged(self):
        self.arrive()
        before = self.variables(1)
        data = self.return_file()
        with patch.object(pp, "_trove_guard", side_effect=pp.TroveBlocked("blocked", "test")):
            with self.assertRaises(pp.TroveBlocked):
                pp.come_home(self.db, data)
        self.db.execute("UPDATE coop_away SET nonce='next'")
        self.db.commit()
        with self.assertRaises(pp.PassportError):
            pp.come_home(self.db, data)
        self.assertEqual(self.variables(1), before)
        self.assertEqual(self.db.execute("SELECT state FROM coop_away").fetchone(), ("away",))

    def test_permanent_home_unlock_survives_a_stale_or_temporary_return(self):
        self.arrive()
        self.db.executescript("""
            INSERT INTO char_vars VALUES (1, 'SQUAD_ITEMU_4120', 1, 0);
            UPDATE char_vars SET value=0 WHERE charid=2 AND varname='SQUAD_ITEMU_4112';
            INSERT INTO char_vars VALUES (2, 'SQUAD_ITEMU_4120', 1, 12345);
            DELETE FROM char_inventory WHERE charid=2;
        """)
        pp.come_home(self.db, self.return_file())
        got = self.db.execute("SELECT varname,value,expiry FROM char_vars WHERE charid=1 "
                              "AND varname LIKE 'SQUAD_ITEMU_%' ORDER BY varname").fetchall()
        self.assertEqual(got, [("SQUAD_ITEMU_4112", 1, 0), ("SQUAD_ITEMU_4120", 1, 0)])
        self.assertFalse(self.db.execute("SELECT 1 FROM char_inventory WHERE charid=1").fetchall())

    def test_displaced_pearl_does_not_steal_the_worn_pearls_free_slot(self):
        self.db.execute("CREATE TABLE char_equip(charid INTEGER, equipslotid INTEGER, slotid INTEGER, containerid INTEGER)")
        cols = ["location", "slot", "itemId", "quantity"]
        worn = [(["equipslotid", "slotid", "containerid"], [16, 2, 0])]
        storage = {"char_storage": {"cols": ["inventory"], "rows": [[3]]}}
        # The returning trade occupies slot 1. Slot 2 still belongs to the worn pearl.
        kept = [(cols, [0, 1, 514, 1]), (cols, [0, 2, 515, 1])]
        self.assertEqual(pp._put_back_kept(self.cur, 1, kept, worn, storage), [])
        items = self.db.execute("SELECT slot,itemId,quantity FROM char_inventory WHERE charid=1 ORDER BY slot").fetchall()
        self.assertEqual(items, [(1, 4151, 5), (2, 515, 1), (3, 514, 1)])
        self.assertEqual(self.db.execute("SELECT * FROM char_equip").fetchall(), [(1, 16, 2, 0)])

    def test_occupied_worn_link_slot_moves_equipment_to_the_same_bag(self):
        self.db.execute("CREATE TABLE char_equip(charid INTEGER, equipslotid INTEGER, slotid INTEGER, containerid INTEGER)")
        worn = [(["equipslotid", "slotid", "containerid"], [16, 1, 0])]
        kept = [(["location", "slot", "itemId", "quantity"], [0, 1, 515, 1])]
        storage = {"char_storage": {"cols": ["inventory"], "rows": [[2]]}}
        self.assertEqual(pp._put_back_kept(self.cur, 1, kept, worn, storage), [])
        self.assertEqual(self.db.execute("SELECT * FROM char_equip").fetchall(), [(1, 16, 2, 0)])
        self.assertEqual(self.db.execute("SELECT slot,itemId FROM char_inventory ORDER BY slot").fetchall(),
                         [(1, 4151), (2, 515)])

    def test_two_displaced_pearls_one_inventory_slot_keeps_the_worn_one(self):
        self.db.execute("CREATE TABLE char_equip(charid INTEGER, equipslotid INTEGER, slotid INTEGER, containerid INTEGER)")
        self.db.execute("INSERT INTO char_inventory VALUES (1, 0, 2, 4112, 1)")
        cols = ["location", "slot", "itemId", "quantity"]
        worn = [(["equipslotid", "slotid", "containerid"], [16, 2, 0])]
        storage = {"char_storage": {"cols": ["inventory", "safe"], "rows": [[3, 1]]}}
        self.assertEqual(pp._put_back_kept(self.cur, 1, [(cols, [0, 1, 514, 1]), (cols, [0, 2, 515, 1])],
                                           worn, storage), [])
        self.assertEqual(self.db.execute("SELECT * FROM char_equip").fetchall(), [(1, 16, 3, 0)])
        self.assertEqual(self.db.execute("SELECT location,slot,itemId FROM char_inventory ORDER BY location,slot").fetchall(),
                         [(0, 1, 4151), (0, 2, 4112), (0, 3, 515), (1, 1, 514)])

    def test_backup_name_collision_never_overwrites_the_first_return(self):
        import tempfile
        self.arrive()
        with tempfile.TemporaryDirectory() as folder, patch.object(pp.time, "strftime", return_value="same"):
            prior = Path(folder) / "home-Testhero-same.zip"
            prior.write_bytes(b"earlier backup")
            result = pp.come_home(self.db, self.return_file(), backup_dir=folder)
            self.assertEqual(prior.read_bytes(), b"earlier backup")
            self.assertEqual(pp.unpack(Path(result["backup"]).read_bytes())["kind"], "backup")

    def test_spare_storage_never_equips_a_pearl_over_a_gift(self):
        self.db.execute("CREATE TABLE char_equip(charid INTEGER, equipslotid INTEGER, slotid INTEGER, containerid INTEGER)")
        worn = [(["equipslotid", "slotid", "containerid"], [16, 1, 0])]
        kept = [(["location", "slot", "itemId", "quantity"], [0, 1, 515, 1])]
        storage = {"char_storage": {"cols": ["inventory", "safe"], "rows": [[1, 1]]}}
        self.assertEqual(pp._put_back_kept(self.cur, 1, kept, worn, storage), [])
        self.assertFalse(self.db.execute("SELECT * FROM char_equip").fetchall())
        self.assertEqual(self.db.execute("SELECT location,itemId FROM char_inventory ORDER BY location").fetchall(),
                         [(0, 4151), (1, 515)])

    def test_no_free_storage_preserves_the_backup_and_warns_on_return(self):
        import tempfile
        self.arrive()
        self.db.executescript("""
            INSERT INTO char_inventory VALUES (1, 0, 2, 515, 1);
            INSERT INTO char_inventory VALUES (2, 0, 2, 4112, 1);
        """)
        with tempfile.TemporaryDirectory() as folder:
            result = pp.come_home(self.db, self.return_file(), backup_dir=folder)
            backup = pp.unpack(Path(result["backup"]).read_bytes())["tables"]["char_inventory"]["rows"]
            self.assertIn([0, 2, 515, 1], backup)
            self.assertIn("backup", " ".join(result["notes"]).lower())
            self.assertEqual(self.db.execute("SELECT itemId FROM char_inventory WHERE charid=1 AND slot=2").fetchone(), (4112,))

    def test_legacy_merge_does_not_bypass_row_caps(self):
        self.arrive()
        self.db.executescript("""
            DELETE FROM char_vars WHERE charid=2 AND varname='SQUAD_ITEMU_4112';
            INSERT INTO char_vars VALUES(2,'SQUAD_ITEMU_4151',1,0);
        """)
        data = self.return_file()
        before = self.variables(1)
        with patch.object(pp, "MAX_ROWS", 3), self.assertRaises(pp.BadPassport):
            pp.come_home(self.db, data)
        self.assertEqual(self.variables(1), before)
        self.assertEqual(self.db.execute("SELECT state FROM coop_away").fetchone(), ("away",))


if __name__ == "__main__":
    unittest.main(verbosity=2)
