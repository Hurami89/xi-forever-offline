"""Only synthetic characters. Do not contact a host or release its copy."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_visitor_item_unlocks as fixture
import launcher_coop as co
import launcher_passport as pp


class Preservation(unittest.TestCase):
    def setUp(self):
        fx = self.fx = fixture.VisitorItems()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        fx.arrive()
        self.db = fx.db
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.kit = Path(folder.name)
        self.archive = self.kit / "backups" / "coop" / "locked.zip"
        self.archive.parent.mkdir(parents=True)
        self.dest = self.kit / "copy.zip"
        self.data = fx.return_file()
        self.archive.write_bytes(self.data)
        self.db.executescript("""
            CREATE TABLE coop_meta(k TEXT, v TEXT);
            INSERT INTO coop_meta VALUES('world_id','host');
            ALTER TABLE coop_guest ADD guest_id TEXT;
            ALTER TABLE coop_guest ADD name TEXT;
            ALTER TABLE coop_guest ADD nonce TEXT;
            ALTER TABLE coop_guest ADD generation INTEGER;
            ALTER TABLE coop_guest ADD home_world TEXT;
            ALTER TABLE coop_guest ADD home_charid INTEGER;
            ALTER TABLE coop_guest ADD final_file TEXT;
        """)
        self.db.execute("INSERT INTO coop_guest VALUES(2,88,'left','old','Testhero','trip',2,'home',1,?)",
                        (str(self.archive),))
        self.db.commit()

    def copy(self, path=None):
        before = list(self.db.iterdump())
        try:
            return pp.copy_locked_return(self.db, "old", self.kit, path or self.dest)
        finally:
            self.assertEqual(before, list(self.db.iterdump()))

    def test_preserve_while_missing_and_return_on_an_intact_copy_only(self):
        self.db.execute("DELETE FROM chars WHERE charid=1")
        self.db.commit()
        self.assertEqual(pp.home_characters(self.db), [])
        self.assertEqual(pp.away_list(self.db), [])
        self.assertIn("missing", pp.return_issues(self.db)[0][1])
        self.assertEqual(self.copy(), "Testhero")
        self.assertEqual(self.dest.read_bytes(), self.archive.read_bytes())
        with self.assertRaises(pp.PassportError):
            pp.come_home(self.db, self.data)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM coop_receipts").fetchone(), (0,))
        self.assertEqual(self.db.execute("SELECT state FROM coop_guest").fetchone(), ("left",))

    def test_find_orphaned_files_even_if_both_rows_are_missing(self):
        self.db.execute("UPDATE coop_meta SET v='home'")
        self.db.execute("UPDATE coop_away SET host=?", (json.dumps({"guest_id": "old", "gkey": "mock"}),))
        self.db.commit()
        for folder, kind in (("checkpoints", "checkpoint"), ("outgoing", "visit")):
            path = self.kit / "coop" / folder / "1.zip"
            path.parent.mkdir(parents=True)
            path.write_bytes(self.fx.return_file(kind))
        self.assertEqual(pp.return_issues(self.db, self.kit), [])
        self.db.execute("DELETE FROM coop_away")
        self.db.execute("DELETE FROM chars WHERE charid=1")
        self.db.commit()
        before = list(self.db.iterdump())
        saved = pp.return_issues(self.db, self.kit)
        self.assertEqual([a for a, _, _ in saved], ["Testhero", "Testhero"])
        self.assertTrue(all("No matching trip" in note and key is None for _, note, key in saved))
        self.assertNotIn("'trip'", repr(saved))
        self.assertEqual(before, list(self.db.iterdump()))
        path.write_bytes(b"bad zip")
        self.db.execute("UPDATE coop_meta SET v='different'")
        self.db.commit()
        saved = pp.return_issues(self.db, self.kit)
        self.assertIn("Cannot match", saved[0][1])
        self.assertIn("this world", saved[1][1])

    def test_cannot_overwrite_existing_file_or_original(self):
        self.dest.write_bytes(b"protected")
        for path in (self.dest, self.archive):
            with self.assertRaises(pp.PassportError):
                self.copy(path)
        self.assertEqual(self.dest.read_bytes(), b"protected")
        self.assertEqual(self.archive.read_bytes(), self.data)

    def test_reject_misfiled_stale_or_unreadable(self):
        for changes in ({"kind": "checkpoint"}, {"nonce": "other"}, {"generation": 3},
                        {"world": {"id": "other"}}, {"name": "Someone"},
                        {"home": {"world": "home", "charid": 2}}, {"home": {"world": "home", "charid": True}},
                        {"home": {"world": "other", "charid": 1}}, {"tables": {}}):
            with self.subTest(changes=changes):
                self.archive.write_bytes(pp.pack(dict(pp.unpack(self.data), **changes)))
                with self.assertRaises(pp.PassportError):
                    self.copy()
        self.archive.write_bytes(b"truncated")
        with self.assertRaises(pp.PassportError):
            self.copy()
        self.archive.unlink()
        with self.assertRaises(pp.PassportError):
            self.copy()
        self.assertFalse(self.dest.exists())

    def test_reject_wrong_directory_or_changed_state(self):
        sibling = self.kit / "elsewhere.zip"
        sibling.write_bytes(self.data)
        for state, path in (("left", sibling), ("gone", self.archive), ("active", self.archive),
                            ("locker", self.archive)):
            self.db.execute("UPDATE coop_guest SET state=?, final_file=?", (state, str(path)))
            self.db.commit()
            with self.assertRaises(pp.PassportError):
                self.copy()
        self.assertFalse(self.dest.exists())

    def test_home_checks_sending_world_and_name_before_overwriting(self):
        self.db.execute("UPDATE coop_away SET host=?", (json.dumps({"world": {"id": "host"}}),))
        self.db.commit()
        before = list(self.db.iterdump())
        for change in ({"world": {"id": "other"}}, {"name": "Someone"}):
            with self.assertRaises(pp.PassportError):
                pp.come_home(self.db, pp.pack(dict(pp.unpack(self.data), **change)))
            self.assertEqual(before, list(self.db.iterdump()))
        self.assertFalse(pp.come_home(self.db, self.data)["already"])
        self.assertEqual(pp.home_characters(self.db), [(1, "Testhero")])
        self.assertTrue(pp.come_home(self.db, self.data)["already"])

    def test_locked_open_world_policy_and_no_checkpoint_as_final_file(self):
        self.db.execute("UPDATE coop_away SET host=?", (json.dumps({"open": True}),))
        self.db.commit()
        before = list(self.db.iterdump())
        with patch.object(pp, "inspect_passport", side_effect=pp.BadPassport("refused")) as check:
            with self.assertRaises(pp.BadPassport):
                pp.come_home(self.db, self.data)
            check.assert_called_once()
        with patch.object(pp, "OPEN_PASSPORT_BYTES", 20):
            with self.assertRaises(pp.PassportError):
                pp.come_home(self.db, self.data)
        self.dest.write_bytes(self.fx.return_file("checkpoint"))
        with self.assertRaisesRegex(pp.PassportError, "final return"):
            co.load_return_file({}, self.kit, self.dest, connect=lambda: self.fail("should not connect"))
        self.assertEqual(before, list(self.db.iterdump()))


if __name__ == "__main__":
    unittest.main()
