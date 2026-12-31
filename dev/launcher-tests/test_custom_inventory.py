"""Synthetic DATs and in-memory tables only. Run with python dev/launcher-tests/test_custom_inventory.py."""
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_setup as setup
import launcher_hd as hd
import launcher_client as client
import install_crystalboy_items as items


class CustomInventory(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE item_basic (itemid INTEGER PRIMARY KEY)")
        self.db.execute("CREATE TABLE item_equipment (itemId INTEGER PRIMARY KEY)")
        self.db.execute("CREATE TABLE item_weapon (itemId INTEGER PRIMARY KEY)")
        self.weapons = tuple(range(23030, 23034))
        for table in ("item_equipment", "item_weapon"):
            self.db.executemany(f"INSERT INTO {table} VALUES (?)", [(n,) for n in self.weapons])
        self.wearables = (23867, 23868, 23869, 23875, 25723, 25725)
        self.db.executemany("INSERT INTO item_equipment VALUES (?)", [(n,) for n in (*self.wearables, *range(23876, 23891))])
        self.db.execute("CREATE TABLE char_inventory (itemId INTEGER, location INTEGER, slot INTEGER)")
        self.ids = tuple(it["id"] for it in items.ITEMS) + (
            23030, 23031, 23032, 23033, 23867, 23868, 23869, 23875, *range(23876, 23891), 25723, 25725,
        )
        self.calls = []

    def run_sql(self, cmd, **kw):
        self.assertIn("test_world", cmd)
        query = cmd[cmd.index("-e") + 1]
        self.assertTrue(query.startswith("SELECT "))
        self.calls.append(query)
        result = "".join(str(row[0]) + "\n" for row in self.db.execute(query))
        return SimpleNamespace(returncode=0, stdout=result)

    def check_inventory(self, pending=None, run=None):
        trove = SimpleNamespace(restore_pending=lambda: pending)
        cfg = dict(mariadb_dir="unused", db_pass="", db_name="test_world")
        with patch.dict(sys.modules, launcher_trove=trove):
            return setup.custom_inventory_problem(cfg, run=run or self.run_sql, log=lambda *_: None)

    def test_missing_definitions_only_block_when_owned(self):
        self.db.execute("INSERT INTO char_inventory VALUES (9999, 5, 24)")
        self.assertIsNone(self.check_inventory())
        self.db.executemany("INSERT INTO char_inventory VALUES (?, 5, ?)", [(n, i) for i, n in enumerate(self.ids)])
        before = self.db.total_changes
        problem = self.check_inventory()
        self.assertIn("Repair", problem)
        for item in self.ids:
            self.assertIn(str(item), problem)
        self.assertNotIn("9999", problem)
        self.assertEqual(self.db.total_changes, before)

    def test_repaired_world_and_no_inventory_scan_when_complete(self):
        self.db.execute("INSERT INTO char_inventory VALUES (8110, 5, 24)")
        self.assertIn("8110", self.check_inventory())
        self.db.executemany("INSERT INTO item_basic VALUES (?)", [(n,) for n in self.ids])
        self.calls.clear()
        self.assertIsNone(self.check_inventory())
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("char_inventory", self.calls[0])

    def test_storage_only_missing_spire_or_other_custom_item(self):
        # The original nine definitions can all be present while one newer
        # or legacy item still occupies a saved slot the map cannot see.
        for item in self.ids:
            with self.subTest(item=item):
                self.db.execute("DELETE FROM item_basic")
                self.db.execute("DELETE FROM char_inventory")
                self.db.executemany("INSERT INTO item_basic VALUES (?)", [(n,) for n in self.ids if n != item])
                self.assertIsNone(self.check_inventory())
                self.db.execute("INSERT INTO char_inventory VALUES (?, 2, 26)", (item,))
                before = self.db.total_changes
                self.assertIn(str(item), self.check_inventory() or "")
                self.assertEqual(before, self.db.total_changes)
                self.db.execute("INSERT INTO item_basic VALUES (?)", (item,))
                self.assertIsNone(self.check_inventory())
                self.assertEqual(self.db.execute("SELECT * FROM char_inventory").fetchall(), [(item, 2, 26)])

    def test_pankration_switched_off_gets_its_ring_definitions_back(self):
        # updates leave a switched off module's SQL out: an owned ring blocked PLAY, and Repair could not bring it back
        rings = list(range(23876, 23891))
        self.db.executemany("INSERT INTO item_basic VALUES (?)", [(n,) for n in self.ids if n not in rings])
        self.db.execute("INSERT INTO char_inventory VALUES (23880, 0, 3)")
        with tempfile.TemporaryDirectory() as server:
            folder = Path(server) / "modules/pankration/sql"
            folder.mkdir(parents=True)
            sourced = []

            def run(cmd, **kw):
                query = cmd[cmd.index("-e") + 1]
                if not query.startswith("SOURCE "):
                    return self.run_sql(cmd, **kw)
                self.assertIn("test_world", cmd)
                sourced.append(query)
                if fails:
                    return SimpleNamespace(returncode=1, stderr="locked")
                first, last = (23887, 23891) if "exp_rings" in query else (23876, 23887)
                self.db.executemany("REPLACE INTO item_basic VALUES (?)", [(n,) for n in range(first, last)])
                self.db.executemany("REPLACE INTO item_equipment VALUES (?)", [(n,) for n in range(first, last)])
                return SimpleNamespace(returncode=0, stdout="")

            cfg = dict(mariadb_dir="unused", db_pass="", db_name="test_world", server_dir=server)
            check = lambda: setup.custom_inventory_problem(cfg, run=run, log=lambda *_: None)
            with patch.dict(sys.modules, launcher_trove=SimpleNamespace(restore_pending=lambda: None)):
                fails = False
                self.assertIn("23880", check())                 # an older server without the module's files
                self.assertEqual(sourced, [])
                for name in ("pankration_rings.sql", "pankration_exp_rings.sql"):
                    (folder / name).write_text("--")
                fails = True
                self.assertIn("23880", check())                 # still stops when the data cannot be put back
                fails = False
                sourced.clear()
                self.assertIsNone(check())
                self.assertEqual(len(sourced), 2)
                self.assertIsNone(check())                      # and is not read in again
                self.assertEqual(len(sourced), 2)
                self.db.execute("DELETE FROM item_equipment WHERE itemId = 23880")
                self.assertIsNone(check())
                self.assertEqual(len(sourced), 4)
                self.assertEqual(self.db.execute("SELECT count(*) FROM item_equipment WHERE itemId BETWEEN 23876 AND 23890").fetchone(), (15,))
        self.assertEqual(self.db.execute("SELECT * FROM char_inventory").fetchall(), [(23880, 0, 3)])

    def test_equipment_only_gap_is_detected_even_with_all_basic_names_present(self):
        self.db.executemany("INSERT INTO item_basic VALUES (?)", [(n,) for n in self.ids])
        self.db.execute("DELETE FROM item_equipment")
        self.assertIsNone(self.check_inventory())
        for n in range(23876, 23891):
            self.db.execute("INSERT INTO char_inventory VALUES (?, 0, 5)", (n,))
            before = self.db.total_changes
            self.assertIn(str(n), self.check_inventory())
            self.assertEqual(self.db.total_changes, before)
            self.db.execute("DELETE FROM char_inventory")

    def test_two_worn_custom_items_can_be_missing_even_with_all_basic_rows(self):
        self.db.executemany("INSERT INTO item_basic VALUES (?)", [(n,) for n in self.ids])
        for i in range(0, len(self.wearables), 2):
            first, second = self.wearables[i:i+2]
            self.db.execute("DELETE FROM char_inventory")
            self.db.execute("DELETE FROM item_equipment WHERE itemId IN (?, ?)", (first, second))
            self.assertIsNone(self.check_inventory())
            self.db.executemany("INSERT INTO char_inventory VALUES (?, 0, ?)", [(first, 1), (second, 2)])
            before = self.db.total_changes
            with patch.object(setup, "restore_pankration_rings") as restore:
                problem = self.check_inventory()
                restore.assert_not_called()
            self.assertIn(str(first), problem)
            self.assertIn(str(second), problem)
            self.assertEqual(self.db.total_changes, before)
            self.db.executemany("INSERT INTO item_equipment VALUES (?)", [(first,), (second,)])
            self.assertIsNone(self.check_inventory())

    def test_two_custom_weapons_with_missing_subrows_are_detected_without_changing_inventory(self):
        self.db.executemany("INSERT INTO item_basic VALUES (?)", [(n,) for n in self.ids])
        for table in ("item_equipment", "item_weapon"):
            for first, second in (self.weapons[:2], self.weapons[2:]):
                with self.subTest(table=table, first=first, second=second):
                    self.db.execute("DELETE FROM char_inventory")
                    self.db.execute(f"DELETE FROM {table} WHERE itemId IN (?, ?)", (first, second))
                    self.assertIsNone(self.check_inventory())
                    self.db.executemany("INSERT INTO char_inventory VALUES (?, ?, ?)", [(first, 0, 1), (second, 5, 2)])
                    before = self.db.total_changes
                    with patch.object(setup, "restore_pankration_rings") as repair:
                        problem = self.check_inventory()
                    repair.assert_not_called()
                    self.assertEqual(self.db.total_changes, before)
                    for n in (first, second):
                        self.assertIn(str(n), problem)
                    self.db.executemany(f"INSERT INTO {table} VALUES (?)", [(first,), (second,)])
                    self.assertIsNone(self.check_inventory())

    def test_weapon_gaps_never_flag_other_inventory(self):
        self.db.executemany("INSERT INTO item_basic VALUES (?)", [(n,) for n in self.ids])
        self.db.execute("DELETE FROM item_weapon")
        self.db.executemany("INSERT INTO char_inventory VALUES (?, 0, ?)", [(23867, 1), (8110, 2), (9999, 3)])
        self.assertIsNone(self.check_inventory())
        self.assertIn("char_inventory", self.calls[-1])

    def test_restore_pending_and_unavailable_database(self):
        self.assertIsNone(self.check_inventory(pending={}))
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.check_inventory(run=lambda *a, **kw: SimpleNamespace(returncode=1, stderr="offline")))


class ItemNames(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.kit = Path(tmp.name)
        self.game = self.kit / "game"
        self.ashita = self.kit / "ashita"
        self.pack = Path(hd.dats_dir(self.ashita)) / "EraDATs"
        self.backup = self.kit / "backups/hd-hidden/EraDATs" / items.DAT_REL

    def make(self, root, placeholder=None, item_id=8110):
        size = 128
        data = bytearray(size * 4096)
        for it in items.ITEMS:
            name = placeholder if placeholder and it["id"] == item_id else it["name"]
            offset = (it["id"] - items.FIRST_ID) * size
            record = bytearray(size)
            struct.pack_into("<III", record, 0x1C, 1, 12, 0)
            record[68:68 + len(name)] = name.encode("ascii")
            data[offset:offset + size] = items.rot_enc(record)
        path = root / items.DAT_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def check_names(self):
        return client.hide_blank_recollections(str(self.kit), str(self.game), str(self.ashita), log=lambda *_: None)

    def test_move_only_conflicting_table_and_preserve_prior_backup(self):
        canonical = self.make(self.game)
        pack = self.make(self.pack, ".")
        other = pack.with_name("108.DAT")
        other.write_bytes(b"unrelated")
        old = pack.read_bytes()
        good = canonical.read_bytes()
        self.backup.parent.mkdir(parents=True)
        self.backup.write_bytes(b"prior")
        self.assertTrue(self.check_names())
        self.assertFalse(pack.exists())
        self.assertEqual(self.backup.read_bytes(), b"prior")
        self.assertEqual(Path(str(self.backup) + ".1").read_bytes(), old)
        self.assertEqual(other.read_bytes(), b"unrelated")
        self.assertEqual(canonical.read_bytes(), good)
        self.assertFalse(self.check_names())

    def test_keep_valid_malformed_and_custom_packs(self):
        self.make(self.game)
        for name in (None, "Custom name"):
            pack = self.make(self.pack, name)
            self.assertFalse(self.check_names())
            self.assertTrue(pack.exists())
        pack.write_bytes(b"bad")
        self.assertFalse(self.check_names())
        self.assertTrue(pack.exists())

    def test_only_spire_label_is_a_dot(self):
        game = self.make(self.game)
        original = game.read_bytes()
        pack = self.make(self.pack, ".", item_id=8113)
        before = pack.read_bytes()
        self.assertTrue(self.check_names())
        self.assertFalse(pack.exists())
        self.assertEqual(self.backup.read_bytes(), before)
        self.assertEqual(game.read_bytes(), original)
        self.assertFalse(self.check_names())

    def test_only_courier_label_is_a_dot(self):
        """(2026-12-29) A pack made before Pom Pop hides the Courier Recollection's name."""
        self.make(self.game)
        pack = self.make(self.pack, ".", item_id=8114)
        self.assertTrue(self.check_names())
        self.assertFalse(pack.exists())

    def test_rally_recollection_upgrade(self):
        self.make(self.game)
        pack = self.make(self.pack, ".", item_id=8115)
        self.assertTrue(self.check_names())
        self.assertFalse(pack.exists())
        self.make(self.game, ".", item_id=8115)
        pack = self.make(self.pack, ".", item_id=8115)
        self.assertFalse(self.check_names())
        self.assertTrue(pack.exists())

    def test_blitz_recollection_upgrade(self):
        self.make(self.game)
        pack = self.make(self.pack, ".", item_id=8116)
        self.assertTrue(self.check_names())
        self.assertFalse(pack.exists())
        self.make(self.game, ".", item_id=8116)
        pack = self.make(self.pack, ".", item_id=8116)
        self.assertFalse(self.check_names())
        self.assertTrue(pack.exists())

    def test_keep_pack_if_base_spire_label_is_missing(self):
        self.make(self.game, ".", item_id=8113)
        pack = self.make(self.pack, ".")
        self.assertFalse(self.check_names())
        self.assertTrue(pack.exists())

    def test_keep_pack_with_intentional_spire_override_and_an_older_dot(self):
        self.make(self.game)
        pack = self.make(self.pack, "Custom Spire", item_id=8113)
        before = bytearray(pack.read_bytes())
        other = self.make(self.kit / "old", ".").read_bytes()
        start = (8110 - items.FIRST_ID) * 128
        before[start:start + 128] = other[start:start + 128]
        pack.write_bytes(before)
        self.assertFalse(self.check_names())
        self.assertEqual(pack.read_bytes(), before)

    def test_preserve_other_custom_item_names_in_the_same_table(self):
        self.make(self.game)
        for item in range(8100, 8110):
            with self.subTest(item=item):
                pack = self.make(self.pack, "Edited name", item_id=item)
                data = bytearray(pack.read_bytes())
                old = self.make(self.kit / "old", ".", item_id=8113).read_bytes()
                start = (8113 - items.FIRST_ID) * 128
                data[start:start + 128] = old[start:start + 128]
                pack.write_bytes(data)
                self.assertFalse(self.check_names())
                self.assertEqual(pack.read_bytes(), data)

    def test_older_blank_slots_alone_do_not_trigger_a_whole_table_move(self):
        self.make(self.game)
        pack = self.make(self.pack, ".", item_id=8101)
        self.assertFalse(self.check_names())
        self.assertTrue(pack.exists())

    def test_keep_pack_when_base_labels_unavailable(self):
        pack = self.make(self.pack, ".")
        self.assertFalse(self.check_names())
        self.make(self.game, ".")
        self.assertFalse(self.check_names())
        self.assertTrue(pack.exists())


if __name__ == "__main__":
    unittest.main()
