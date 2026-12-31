"""Offline return checks. All guest requests and stored characters are stand-ins."""
import ast
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_coop as co
import launcher_passport as pp


class ReturnTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kit = temp.name
        self.host = {"guest_id": "fixture", "arrived": True}
        self.row = {"charid": 12, "name": "Aster", "host": self.host}
        self.enterContext(patch.object(co, "_away_row", return_value=self.row))
        self.enterContext(patch.object(co, "copy_user_folder"))
        self.transfer = self.enterContext(patch.object(pp, "come_home", return_value={
            "name": "Aster", "already": False, "notes": []}))
        self.request = self.enterContext(patch.object(co, "_guest_call"))
        self.connect = Mock()
        self.log = Mock()
        self.final = ({"generation": 7}, b"return")
        self.pending = ({"state": "left", "generation": 7, "online": False}, b"")
        self.done = ({"ok": True}, b"")

    def home(self, responses):
        self.request.side_effect = responses
        return co.come_home({}, self.kit, 12, log=self.log, connect=self.connect)

    def ops(self):
        return [c.args[1]["op"] for c in self.request.call_args_list]

    def retry_export(self, original, online=False):
        self.path = Path(self.kit) / "guest-Aster-fixture-7.zip"
        self.path.write_bytes(original)
        db = Mock()
        row = (12, 14, "left", "visit", 7, "home", 31, "Aster", "{}", str(self.path))
        with patch.object(pp, "world_identity", return_value={"id": "host"}), patch.object(pp, "_one", return_value=row), \
                patch.object(pp, "is_online", return_value=online), patch.object(pp, "local_layout", return_value={}), \
                patch.object(pp, "squad_layout", return_value={}), patch.object(pp, "_read", return_value={}), \
                patch.object(pp, "_read_squad", return_value={}):
            data, generation = pp.export_guest(db, "fixture", final=True, save_dir=self.kit)
        self.assertEqual(self.path.read_bytes(), original)
        self.db = db
        return data, generation

    def saved(self, **changes):
        return pp.pack(dict(pp._make("return", {}, "Aster", {"id": "host"}, {"world": "home", "charid": 31},
                                     "visit", 7, "test"), **changes))

    def test_intact_final_is_returned_byte_for_byte(self):
        original = self.saved()
        self.assertEqual(self.retry_export(original), (original, 7))
        self.db.commit.assert_not_called()

    def test_broken_or_wrong_final_rebuilds_without_overwriting_original(self):
        for original in (b"PK", self.saved(kind="checkpoint"), self.saved(nonce="old"), self.saved(generation=5),
                         self.saved(home={"world": "home", "charid": 99}), self.saved(world={"id": "old"})):
            with self.subTest(length=len(original)):
                data, generation = self.retry_export(original)
                recovered = pp.unpack(data)
                self.assertEqual((generation, recovered["generation"], recovered["nonce"]), (8, 8, "visit"))
                self.assertIn(data, [path.read_bytes() for path in self.path.parent.glob("guest-Aster-fixture-8*.zip")])
                self.db.commit.assert_called_once()

    def test_rebuild_never_truncates_an_existing_generation_or_part(self):
        old = Path(self.kit) / "guest-Aster-fixture-8.zip"
        part = Path(self.kit) / "guest-Aster-fixture-8-1.zip.part"
        old.write_bytes(b"earlier")
        part.write_bytes(b"other")
        data, _ = self.retry_export(b"bad")
        self.assertEqual((old.read_bytes(), part.read_bytes()), (b"earlier", b"other"))
        self.assertEqual((old.parent / "guest-Aster-fixture-8-2.zip").read_bytes(), data)

    def test_unusable_final_never_rebuilds_an_online_character(self):
        with self.assertRaisesRegex(pp.PassportError, "still in the game"):
            self.retry_export(b"bad", online=True)
        self.assertEqual(self.path.read_bytes(), b"bad")
        self.assertFalse((self.path.parent / "guest-Aster-fixture-8.zip").exists())

    def test_locked_final_is_left_intact_and_a_new_generation_can_be_sent(self):
        original = self.saved()
        read = open

        def locked(path, mode="r", *args, **kwargs):
            if mode == "rb" and str(path).endswith("guest-Aster-fixture-7.zip"):
                raise PermissionError("locked")
            return read(path, mode, *args, **kwargs)

        with patch("builtins.open", side_effect=locked):
            data, generation = self.retry_export(original)
        self.assertEqual((generation, pp.unpack(data)["generation"]), (8, 8))
        self.assertEqual(self.path.read_bytes(), original)

    def test_duplicate_guest_request_cannot_reopen_a_reserved_place(self):
        db = Mock()
        row = (12, 14, "locker", "visit", 7, "home", 31, "Aster", "{}", "")
        with patch.object(pp, "world_identity", return_value={"id": "host"}), patch.object(pp, "_one", return_value=row):
            for final in (True, False):
                with self.assertRaisesRegex(pp.PassportError, "reserved place"):
                    pp.export_guest(db, "fixture", final=final, save_dir=self.kit)
        db.cursor.return_value.execute.assert_not_called()
        db.commit.assert_not_called()
        self.assertFalse(list(Path(self.kit).iterdir()))

    def test_a_failed_take_back_keeps_the_visit_and_checkpoint(self):
        self.row.update(nonce="visit", generation=7)
        self.host.update(checkpoint_at=10, checkpoint_gen=7)
        path = Path(co.checkpoint_file(self.kit, 12))
        checkpoint = self.saved(kind="checkpoint", home={"world": "home", "charid": 12})
        path.write_bytes(checkpoint)
        with patch.object(pp, "take_back", side_effect=[pp.PassportError("unmatched mate"), {"name": "Aster"}]) as take:
            with self.assertRaises(co.CoopError):
                co.take_back({}, self.kit, 12, connect=self.connect, log=self.log)
            take.assert_called_once()
        self.assertEqual(path.read_bytes(), checkpoint)
        self.log.assert_not_called()

    def test_missing_and_empty_promised_checkpoints_do_not_unlock_the_old_character(self):
        self.row.update(nonce="visit", generation=7)
        self.host.update(checkpoint_at=10, checkpoint_gen=7, gone=True)
        path = Path(co.checkpoint_file(self.kit, 12))
        with patch.object(pp, "take_back", return_value={"name": "Aster"}) as take:
            for payload in (None, b"", b"PK"):
                if payload is not None:
                    path.write_bytes(payload)
                with self.assertRaises(co.CheckpointUnavailable):
                    co.take_back({}, self.kit, 12, connect=self.connect, log=self.log)
            take.assert_not_called()
            result = co.take_back({}, self.kit, 12, connect=self.connect, log=self.log,
                                  before_visit=True, expected_visit=("visit", 7))
            self.assertFalse(result["from_checkpoint"])
            self.assertEqual(take.call_args.kwargs["expected_visit"], ("visit", 7))
            self.assertIsNone(take.call_args.kwargs["checkpoint"])
            self.assertEqual([p.read_bytes() for p in (Path(self.kit) / "backups" / "coop").glob("checkpoint-*.zip")],
                             [b"PK"])

    def test_no_checkpoint_was_ever_promised(self):
        self.row.update(nonce="visit", generation=1)
        with patch.object(pp, "take_back", return_value={"name": "Aster"}) as take:
            result = co.take_back({}, self.kit, 12, connect=self.connect, log=self.log)
            self.assertFalse(result["from_checkpoint"])
            self.assertIsNone(take.call_args.kwargs["checkpoint"])

    def test_open_visit_never_relaxes_validation_or_falls_back_on_a_trove_refusal(self):
        self.row.update(nonce="visit", generation=7)
        self.host.update(checkpoint_at=10, checkpoint_gen=7, open=True)
        path = Path(co.checkpoint_file(self.kit, 12))
        data = self.saved(kind="checkpoint", home={"world": "home", "charid": 12})
        path.write_bytes(data)
        with patch.object(pp, "take_back", side_effect=pp.TroveBlocked("stale")) as take:
            with self.assertRaises(pp.TroveBlocked):
                co.take_back({}, self.kit, 12, connect=self.connect, log=self.log)
            take.assert_called_once()
            self.assertIs(take.call_args.kwargs["strict"], True)
        self.assertEqual(path.read_bytes(), data)

    def test_pre_visit_choice_is_separate_defaults_to_no_and_uses_the_selected_visit(self):
        self.row.update(nonce="visit", generation=7)
        self.host.update(checkpoint_at=10, checkpoint_gen=7, gone=True)
        script = KIT / "launcher_coop_gui.py"
        fn = next(n for n in ast.walk(ast.parse(script.read_text(encoding="utf8")))
                  if isinstance(n, ast.FunctionDef) and n.name == "take_back")
        for accepted in (False, True):
            tab, dialog = Mock(), Mock()
            tab.picked_away.return_value = self.row
            tab.job.side_effect = lambda job, callback, *_: callback(job())
            dialog.askyesno.side_effect = [True, accepted]
            scope = {"co": co, "messagebox": dialog, "when": str}
            exec(compile(ast.Module(body=[fn], type_ignores=[]), str(script), "exec"), scope)
            with patch.object(co, "take_back", side_effect=[co.CheckpointUnavailable("unreadable"), {"name": "Aster"}]) as take:
                scope["take_back"](tab)
                self.assertEqual(dialog.askyesno.call_args.kwargs["default"], "no")
                self.assertEqual(take.call_count, 2 if accepted else 1)
                self.assertEqual(take.call_args.kwargs["expected_visit"], ("visit", 7))
                self.assertEqual(take.call_args.kwargs["before_visit"], accepted)
                self.assertEqual(tab.welcome_home.call_count, int(accepted))
                self.assertEqual(tab.refresh.call_count, int(not accepted))

    def test_misdirected_checkpoint_never_replaces_the_good_one(self):
        self.row.update(nonce="visit", generation=6)
        self.host.update(checkpoint_at=10, checkpoint_gen=6)
        path = Path(co.checkpoint_file(self.kit, 12))
        path.write_bytes(b"previous")
        status = ({"state": "active", "online": True}, b"")
        good = dict(kind="checkpoint", home={"world": "home", "charid": 12})
        with patch.object(co, "_save_host") as save:
            for invalid in (b"PK", self.saved(**dict(good, nonce="other")), self.saved(**dict(good, generation=5)),
                            self.saved(kind="checkpoint"), self.saved(**dict(good, kind="return"))):
                self.request.side_effect = [status, ({"generation": 7}, invalid)]
                co.keep_visit({}, self.kit, self.row, now=1500, log=self.log, connect=self.connect)
                self.assertEqual(path.read_bytes(), b"previous")
                self.assertEqual(self.host["checkpoint_gen"], 6)
            data = self.saved(**good)
            self.request.side_effect = [status, ({"generation": 7}, data)]
            self.assertEqual(co.keep_visit({}, self.kit, self.row, now=1500, log=self.log, connect=self.connect), "checkpoint")
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(save.call_args.kwargs["generation"], 7)

    def test_automatic_home_preserves_warnings_and_requests_the_right_visit(self):
        self.row["nonce"] = "trip"
        self.request.side_effect = [self.pending, self.final, self.done]
        self.transfer.return_value["notes"] = ["Keep the pre-return backup."]
        with patch.object(co, "_save_host"):
            self.assertEqual(co.keep_visit({}, self.kit, self.row, connect=self.connect, log=self.log), "home")
        self.assertEqual(self.transfer.call_args.kwargs["expected_visit"], (12, "trip", 7))
        script = KIT / "launcher_coop_gui.py"
        fn = next(n for n in ast.walk(ast.parse(script.read_text(encoding="utf8")))
                  if isinstance(n, ast.FunctionDef) and n.name == "kept")
        scope = {"co": co}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(script), "exec"), scope)
        tab = Mock(kit=self.kit)
        scope["kept"](tab, ([(self.row, "home")], [], []))
        tab.welcome_home.assert_called_once_with(self.transfer.return_value)
        self.assertEqual(tab.welcome_home.call_args.args[0]["notes"], ["Keep the pre-return backup."])

    def test_success_stays_one_roundtrip_each_way(self):
        self.assertEqual(self.home([self.final, self.done])["notes"], [])
        self.assertEqual(self.ops(), ["go_home", "confirm_home"])

    def test_lost_confirmation_retries_only_the_receipt(self):
        result = self.home([self.final, co.Unreachable("offline"), self.pending, self.done])
        self.assertEqual(result["notes"], [])
        self.assertEqual(self.ops(), ["go_home", "confirm_home", "status", "confirm_home"])
        self.assertEqual(self.request.call_args.args[1]["generation"], 7)
        self.assertTrue(all(c.args[0] is self.host for c in self.request.call_args_list))
        self.transfer.assert_called_once()

    def test_busy_response_is_transient(self):
        result = self.home([self.final, co.Refused("busy", "busy"), self.pending, self.done])
        self.assertEqual(result["notes"], [])
        self.assertEqual(self.ops().count("confirm_home"), 2)

    def test_lost_reply_after_success_does_not_resend(self):
        result = self.home([self.final, co.Unreachable("offline"), ({"state":"gone"}, b"")])
        self.assertEqual(result["notes"], [])
        self.assertEqual(self.ops(), ["go_home", "confirm_home", "status"])

    def test_no_receipt_for_changed_active_or_ambiguous_status(self):
        for status in ({"state": "active", "generation": 7, "online": False},
                       {"state": "left", "generation": 8, "online": False},
                       {"state": "left", "generation": 7, "online": True},
                       {"state": "left", "generation": 7},
                       {"state": "left", "online": False}):
            with self.subTest(status=status):
                self.request.reset_mock()
                result = self.home([self.final, co.Unreachable("offline"), (status, b"")])
                self.assertTrue(result["notes"])
                self.assertEqual(self.ops(), ["go_home", "confirm_home", "status"])

    def test_no_retry_for_missing_or_invalid_generation(self):
        for generation in (None, 0, -1, True, "7"):
            with self.subTest(generation=generation):
                self.request.reset_mock()
                result = self.home([({"generation": generation}, b"return"), co.Unreachable("offline")])
                self.assertTrue(result["notes"])
                self.assertEqual(self.ops(), ["go_home", "confirm_home"])

    def test_recheck_unavailable_does_not_repeat_import(self):
        result = self.home([self.final, co.Unreachable("offline"), co.Unreachable("offline")])
        self.assertTrue(result["notes"])
        self.assertEqual(self.ops(), ["go_home", "confirm_home", "status"])
        self.transfer.assert_called_once()

    def test_no_retry_for_explicit_refusal(self):
        result = self.home([self.final, co.Refused("refused", "active")])
        self.assertTrue(result["notes"])
        self.assertEqual(self.ops(), ["go_home", "confirm_home"])

    def test_retry_is_bounded_and_reports_the_remaining_problem(self):
        result = self.home([self.final, co.Unreachable("offline"), self.pending, co.Unreachable("offline")])
        self.assertTrue(result["notes"])
        self.assertEqual(self.ops(), ["go_home", "confirm_home", "status", "confirm_home"])
        self.transfer.assert_called_once()

    def test_already_home_does_not_trigger_a_recovery_attempt(self):
        self.transfer.return_value["already"] = True
        self.home([self.final, co.Unreachable("offline")])
        self.assertEqual(self.ops(), ["go_home", "confirm_home"])

    def test_failed_import_does_not_acknowledge(self):
        self.transfer.side_effect = pp.PassportError("different visit")
        with self.assertRaises(pp.PassportError):
            self.home([self.final])
        self.assertEqual(self.ops(), ["go_home"])

    def test_active_online_guest_still_cannot_force_a_return(self):
        guest = {"state": "active", "online": True, "name": "Aster"}
        reply, data = co.Host._go_home(Mock(), guest, True)
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["code"], "online")
        self.assertEqual(data, b"")

    def confirm_locked(self, state, current, requested, online=False, kept=0):
        import threading
        self.db = Mock()
        service = SimpleNamespace(lock=threading.RLock(), connect=lambda: self.db, log=self.log)
        guest = {"state": "left", "generation": 7, "guest_id": "fixture", "name": "Aster"}
        row = (12, 14, state, "Aster", "fixture", kept, current)
        with patch.object(pp, "_one", return_value=row) as one, patch.object(pp, "is_online", return_value=online), \
                patch.object(pp, "_delete_character") as remove:
            self.read_row = one
            self.remove = remove
            return co.Host._confirm(service, guest, requested)

    def test_host_guards_receipt_while_holding_the_row_lock(self):
        for state, current, requested, online in (("left", 8, 7, False), ("active", 7, 7, False),
                                                  ("left", 7, 7, True), ("left", 7, "7", False)):
            with self.subTest(state=state, current=current, requested=requested, online=online):
                with self.assertRaises(pp.PassportError):
                    self.confirm_locked(state, current, requested, online)
                query = self.read_row.call_args.args[1]
                self.assertIn("generation", query)
                self.assertIn("FOR UPDATE", query)
                self.remove.assert_not_called()
                self.db.cursor.return_value.execute.assert_not_called()
                self.db.commit.assert_not_called()
                self.db.rollback.assert_called_once()

    def test_host_handles_a_matching_receipt_once(self):
        self.assertTrue(self.confirm_locked("left", 7, 7)["ok"])
        self.remove.assert_called_once()
        self.db.commit.assert_called_once()
        self.assertTrue(self.confirm_locked("gone", 7, 7)["ok"])
        self.remove.assert_not_called()
        self.db.commit.assert_not_called()

    def test_open_world_preserves_the_locker_and_legacy_receipt_checks_the_visit(self):
        self.assertTrue(self.confirm_locked("left", 7, 7, kept=1)["ok"])
        self.remove.assert_not_called()
        self.db.commit.assert_called_once()
        self.assertIn("locker", self.db.cursor.return_value.execute.call_args.args[0])
        with self.assertRaises(pp.PassportError):
            self.confirm_locked("left", 8, None)
        self.remove.assert_not_called()
        self.db.commit.assert_not_called()

    def test_one_failed_return_does_not_block_the_next_character(self):
        script = KIT / "launcher_coop_gui.py"
        fn = next(n for n in ast.walk(ast.parse(script.read_text(encoding="utf8")))
                  if isinstance(n, ast.FunctionDef) and n.name == "keep_all")
        scope = {"co": co, "pp": pp}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(script), "exec"), scope)
        other = {"charid": 21, "name": "Birch", "host": {"arrived": True}}
        tab = SimpleNamespace(cfg={}, kit=self.kit, log=self.log, connect=self.connect)
        with patch.object(co, "keep_visit", side_effect=[pp.PassportError("private data"), "home"]), \
                patch.object(pp, "away_list", return_value=[self.row]), patch.object(pp, "home_characters", return_value=[]):
            events, away, _ = scope["keep_all"](tab, [self.row, other])
        self.assertIn((other, "home"), events)
        self.assertEqual(away, [self.row])
        self.log.assert_called_once()
        self.assertNotIn("private data", self.log.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
