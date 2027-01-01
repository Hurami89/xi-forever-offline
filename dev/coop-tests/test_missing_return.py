"""Offline. Real passport writes to a fresh in-memory fixture. No player files or network."""
import ast
import json
import zipfile
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_visitor_item_unlocks as fixture
import launcher_passport as pp
import launcher_coop as co


class MissingReturn(unittest.TestCase):
    def setUp(self):
        f = self.fx = fixture.VisitorItems()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.db = f.db
        self.host = {"guest_id": "sample", "gkey": "fixture"}
        self.db.execute("UPDATE coop_away SET host=?", (json.dumps(self.host),))
        f.arrive()
        self.data = f.return_file()
        self.visit = (1, "trip", 2)
        self.status = {"state": "left", "online": False, "generation": 2}
        self.conn = Mock(wraps=self.db)
        self.conn.close = Mock()
        self.call = self.enterContext(patch.object(co, "_guest_call"))

    def retry(self):
        co.retry_return_receipt({}, self.visit, connect=lambda: self.conn)

    def home(self):
        return pp.come_home(self.db, self.data, expected_visit=self.visit)

    def change(self, sql):
        self.db.execute(sql)
        self.db.commit()

    def test_deleted_account_keeps_trip_and_blocks_both_return_paths(self):
        self.change("DELETE FROM accounts WHERE id=10")
        before = list(self.db.iterdump())
        for op in (self.home, lambda: pp.take_back(self.db, 1)):
            with self.assertRaises(pp.PassportError):
                op()
            self.assertEqual(before, list(self.db.iterdump()))
        self.assertEqual(len(pp.away_list(self.db)), 1)
        self.assertIn("home account", pp.return_issues(self.db)[0][1])

    def test_missing_character_is_identified_without_keys_or_receipt(self):
        self.change("DELETE FROM chars WHERE charid=1")
        self.assertFalse(pp.away_list(self.db))
        issues = pp.return_issues(self.db)
        self.assertEqual(issues[0][0], "Character #1")
        self.assertIsNone(issues[0][2])
        self.assertNotIn("fixture", str(issues))
        with self.assertRaises(pp.PassportError):
            self.home()

    def test_locked_without_trip(self):
        self.change("DELETE FROM coop_away")
        self.assertIn("without a visit", pp.return_issues(self.db)[0][1])

    def test_bad_json_does_not_hide_a_second_trip(self):
        self.change("INSERT INTO coop_away VALUES(2,10,'other','away',1,1,'','[','now')")
        self.change("UPDATE chars SET accid=77 WHERE charid=2")
        self.assertEqual([r["name"] for r in pp.away_list(self.db)], ["Testhero"])
        self.assertEqual(pp.return_issues(self.db)[0][0], "Testguest")

    def test_reused_id_is_never_overwritten(self):
        self.change("UPDATE chars SET accid=10 WHERE charid=1")
        self.assertFalse(pp.home_characters(self.db))
        with self.assertRaises(pp.PassportError):
            self.home()
        self.assertIn("expected account", pp.return_issues(self.db)[0][1])

    def test_guest_collision_is_blocked(self):
        self.change("INSERT INTO coop_guest VALUES(2,10,'active')")
        with self.assertRaises(pp.PassportError):
            self.home()

    def test_stale_callback_cannot_repoint_the_next_visit(self):
        with self.assertRaises(pp.PassportError):
            pp.update_away(self.db, 1, host={"guest_id": "stale"})
        self.assertEqual(pp.away_list(self.db)[0]["host"], self.host)

    def test_local_file_never_authorizes_a_receipt(self):
        pp.come_home(self.db, self.data)
        self.assertFalse(pp.return_issues(self.db))
        with self.assertRaises(pp.PassportError):
            self.retry()
        self.call.assert_not_called()

    def test_take_back_never_authorizes_a_receipt(self):
        self.change("UPDATE coop_away SET generation=2")
        pp.take_back(self.db, 1)
        with self.assertRaises(pp.PassportError):
            self.home()
        with self.assertRaises(pp.PassportError):
            self.retry()
        self.call.assert_not_called()

    def test_confirmation_after_restart_only_sends_status_and_receipt_once(self):
        self.home()
        self.assertEqual(pp.return_issues(self.db)[0][2], self.visit)
        self.call.side_effect = [(self.status, b""), ({"ok": True}, b"")]
        with patch.object(pp, "come_home") as duplicate:
            self.retry()
            duplicate.assert_not_called()
        self.assertEqual([c.args[1] for c in self.call.call_args_list],
                         [{"op": "status"}, {"op": "confirm_home", "generation": 2}])
        self.assertFalse(pp.return_issues(self.db))
        with self.assertRaises(pp.PassportError):
            self.retry()
        self.assertEqual(self.call.call_count, 2)

    def test_ambiguous_or_new_host_state_blocks_confirmation(self):
        self.home()
        for change in ({"online": True}, {"online": None}, {"state": "active"},
                       {"generation": 3}, {"generation": 2.0}, {"generation": True}):
            self.call.reset_mock()
            self.call.return_value = (dict(self.status, **change), b"")
            with self.assertRaises(co.CoopError):
                self.retry()
            self.assertEqual(self.call.call_count, 1)
            self.assertEqual(pp.return_issues(self.db)[0][2], self.visit)

    def test_already_delivered_no_second_confirmation(self):
        self.home()
        self.call.return_value = ({"state": "locker"}, b"")
        self.retry()
        self.assertFalse(pp.return_issues(self.db))
        self.assertEqual(self.call.call_count, 1)

    def test_home_account_disappears_after_import(self):
        self.home()
        self.change("DELETE FROM accounts WHERE id=10")
        self.assertIsNone(pp.return_issues(self.db)[0][2])
        with self.assertRaises(pp.PassportError):
            self.retry()
        self.call.assert_not_called()

    def test_new_trip_during_status_blocks_confirmation(self):
        self.home()
        def switch(*args, **kwargs):
            self.change("UPDATE coop_away SET nonce='other', state='away'")
            return self.status, b""
        self.call.side_effect = switch
        with self.assertRaises(pp.PassportError):
            self.retry()
        self.assertEqual(self.call.call_count, 1)

    def depart_again(self):
        with patch.object(pp, "in_game", return_value=False):
            pp.depart(self.db, 1, {"guest_id": "second", "gkey": "different"})

    def test_lost_receipt_survives_another_trip(self):
        self.home()
        self.depart_again()
        self.assertIsNone(pp.return_issues(self.db)[0][2])
        with self.assertRaises(pp.PassportError):
            self.retry()
        self.call.assert_not_called()
        pp.take_back(self.db, 1)
        self.assertEqual(pp.return_issues(self.db)[0][2], self.visit)
        self.call.return_value = ({"state": "gone"}, b"")
        self.retry()
        self.assertEqual(self.call.call_args.args[0]["guest_id"], "sample")
        self.assertFalse(pp.return_issues(self.db))

    def test_account_id_recycled_on_new_visit(self):
        self.home()
        self.depart_again()
        pp.update_away(self.db, 1, host={"guest_id": "second", "gkey": "different"})
        self.change("UPDATE accounts SET login='other' WHERE id=10")
        with self.assertRaises(pp.PassportError):
            pp.take_back(self.db, 1)
        self.assertFalse(pp.home_characters(self.db))
        self.assertTrue(all(r[2] is None for r in pp.return_issues(self.db)))

    def test_failed_pack_does_not_lock_character(self):
        self.home()
        before = list(self.db.iterdump())
        with patch.object(pp, "pack", side_effect=ValueError("packing failed")), self.assertRaises(ValueError):
            self.depart_again()
        self.assertEqual(before, list(self.db.iterdump()))

    def test_normal_network_return_clears_marker(self):
        self.call.side_effect = [({"generation": 2}, self.data), ({"ok": True}, b"")]
        with tempfile.TemporaryDirectory() as kit, patch.object(co, "copy_user_folder"):
            co.come_home({}, kit, 1, log=Mock(), connect=lambda: self.conn)
        self.assertFalse(pp.return_issues(self.db))
        self.assertEqual(len(pp.home_characters(self.db)), 1)

    def test_network_return_keeps_both_snapshots_before_confirming(self):
        with tempfile.TemporaryDirectory() as kit:
            folder = Path(kit) / "backups" / "coop"
            def request(host, message, **kwargs):
                if message["op"] == "go_home":
                    return {"generation": 2}, self.data
                self.assertEqual(message["op"], "confirm_home")
                self.assertEqual(len(list(folder.glob("home-*.zip"))), 1)
                saved, = folder.glob("inbound-1-2-*.zip")
                with zipfile.ZipFile(saved) as z:
                    self.assertEqual(z.namelist(), ["passport.json"])
                self.assertEqual(pp.unpack(saved.read_bytes()), pp.unpack(self.data))
                return {"ok": True}, b""
            self.call.side_effect = request
            with patch.object(co, "copy_user_folder"):
                co.come_home({}, kit, 1, log=Mock(), connect=lambda: self.conn)
            self.assertEqual(self.call.call_count, 2)

    def test_failed_inbound_backup_keeps_visit_locked_without_receipt(self):
        with tempfile.TemporaryDirectory() as kit:
            self.call.return_value = ({"generation": 2}, self.data)
            with patch.object(pp.os, "fsync", side_effect=[None, OSError("disk full")]):
                with self.assertRaisesRegex(pp.PassportError, "return copy"):
                    co.come_home({}, kit, 1, log=Mock(), connect=lambda: self.conn)
            self.assertEqual(self.call.call_count, 1)
            self.assertEqual(self.db.execute("SELECT state FROM coop_away").fetchone(), ("away",))
            self.assertEqual(self.db.execute("SELECT count(*) FROM coop_receipts").fetchone(), (0,))
            self.assertEqual(len(list((Path(kit) / "backups" / "coop").glob("home-*.zip"))), 1)

    def test_missing_character_between_commit_and_confirmation_holds_receipt(self):
        with tempfile.TemporaryDirectory() as kit:
            path = Path(co.checkpoint_file(kit, 1))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"saved copy")
            self.call.return_value = ({"generation": 2}, self.data)
            def reconnect():
                if self.db.execute("SELECT state FROM coop_away").fetchone() == ("home",):
                    self.change("DELETE FROM chars WHERE charid=1")
                return self.conn
            with self.assertRaises(pp.PassportError):
                co.come_home({}, kit, 1, log=Mock(), connect=reconnect)
            self.assertEqual(self.call.call_count, 1)
            self.assertEqual(path.read_bytes(), b"saved copy")
            self.assertIsNone(pp.return_issues(self.db)[0][2])

    def test_lost_reply_then_missing_character_blocks_automatic_retry(self):
        def request(host, message, **kwargs):
            if message["op"] == "go_home":
                return {"generation": 2}, self.data
            if message["op"] == "status":
                self.change("DELETE FROM chars WHERE charid=1")
                return self.status, b""
            if self.call.call_count == 2:
                raise co.Unreachable("lost")
            self.fail("resent receipt after losing the home character")

        self.call.side_effect = request
        with tempfile.TemporaryDirectory() as kit:
            path = Path(co.checkpoint_file(kit, 1))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"saved copy")
            with self.assertRaises(pp.PassportError):
                co.come_home({}, kit, 1, log=Mock(), connect=lambda: self.conn)
            self.assertEqual(self.call.call_count, 3)
            self.assertEqual(path.read_bytes(), b"saved copy")
            self.assertEqual(self.db.execute("SELECT count(*) FROM coop_receipts").fetchone(), (1,))

    def test_lost_reply_same_home_rechecks_then_delivers(self):
        self.call.side_effect = [({"generation": 2}, self.data), co.Unreachable("lost"),
                                 (self.status, b""), ({"ok": True}, b"")]
        with tempfile.TemporaryDirectory() as kit, patch.object(co, "copy_user_folder"), \
                patch.object(pp, "pending_receipt", wraps=pp.pending_receipt) as read:
            co.come_home({}, kit, 1, log=Mock(), connect=lambda: self.conn)
        self.assertEqual([c.args[1]["op"] for c in self.call.call_args_list],
                         ["go_home", "confirm_home", "status", "confirm_home"])
        self.assertEqual([c.kwargs["delivered"] for c in read.call_args_list], [False, False, True])
        self.assertFalse(pp.return_issues(self.db))

    def test_lost_confirmation_after_commit_is_retryable(self):
        self.call.side_effect = [({"generation": 2}, self.data), co.Unreachable("lost"), co.Unreachable("offline")]
        with tempfile.TemporaryDirectory() as kit, patch.object(co, "copy_user_folder"):
            result = co.come_home({}, kit, 1, log=Mock(), connect=lambda: self.conn)
        self.assertIn("Check returns", str(result["notes"]))
        self.assertEqual(pp.return_issues(self.db)[0][2], self.visit)

    def test_cancel_and_read_only_diagnostics_do_not_send(self):
        src = (Path(pp.__file__).parent / "launcher_coop_gui.py").read_text(encoding="utf-8-sig")
        fn = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "show_return_checks")
        box, tab = Mock(), SimpleNamespace(job=Mock())
        ns = {"messagebox": box}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "dialog", "exec"), ns)
        ns["show_return_checks"](tab, [("Testhero", "Missing", None)])
        box.askyesno.assert_not_called()
        box.askyesno.return_value = False
        ns["show_return_checks"](tab, [("Testhero", "Pending", self.visit)])
        self.assertEqual(box.askyesno.call_args.kwargs["default"], "no")
        tab.job.assert_not_called()

    def test_return_remaps_mog_house_and_clears_in_progress_zoning(self):
        self.db.executescript("""
            ALTER TABLE chars ADD moghouse INTEGER DEFAULT 0;
            ALTER TABLE chars ADD pos_zone INTEGER DEFAULT 0;
            ALTER TABLE chars ADD pos_prevzone INTEGER DEFAULT 230;
            UPDATE chars SET moghouse=2 WHERE charid=2;
            CREATE TABLE char_stats(charid INTEGER PRIMARY KEY, zoning INTEGER);
            INSERT INTO char_stats VALUES(1, 0), (2, 1);
        """)
        self.fx.layout = pp.local_layout(self.fx.cur)
        self.data = self.fx.return_file()
        self.home()
        self.assertEqual(self.db.execute("SELECT moghouse,pos_zone,pos_prevzone FROM chars WHERE charid=1").fetchone(),
                         (1, 230, 230))
        self.assertEqual(self.db.execute("SELECT zoning FROM char_stats WHERE charid=1").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main()
