"""A Windows kit moved out of OneDrive. Only disposable files and a fake launcher are used."""
import ast
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_setup as setup  # noqa: E402


class MovedKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = KIT / "launcher_gui.pyw"
        main = next(node for node in ast.parse(source.read_text(encoding="utf-8-sig")).body
                    if isinstance(node, ast.FunctionDef) and node.name == "main")
        cls.main = compile(ast.Module([main], []), str(source), "exec")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old = self.root / "OneDrive" / "XI Forever Offline"
        self.kit = self.root / "Games" / "XI Forever Offline"
        self.config = self.kit / "config.json"
        self.mdb = self.kit / "mariadb"
        self.cfg = dict(setup.default_layout(str(self.old)), db_name="xiforever", db_user="xi",
                        db_pass="synthetic", db_port=3307, ashita_boot="custom.ini", extra={"keep": 1},
                        ffxi_client_dir=str(self.old / "Game" / "SquareEnix" / "FINAL FANTASY XI"),
                        pol_dir=str(self.old / "Game" / "SquareEnix" / "PlayOnlineViewer"))
        for rel in ("mariadb/data/xiforever/chars.frm", "mariadb/data/xiforever/accounts.frm",
                    "mariadb/data/mysql/user.frm", "mariadb/bin/mariadbd.exe", "mariadb/bin/mariadb.exe",
                    "mariadb/bin/mariadb-dump.exe", "mariadb/bin/mariadb-admin.exe",
                    "Ashita/config/boot/custom.ini", "server/xi_map.exe", "server/sql/test.sql",
                    "server/settings/network.lua", "Game/SquareEnix/FINAL FANTASY XI/FFXiMain.dll",
                    "Game/SquareEnix/PlayOnlineViewer/pol.exe"):
            file = self.kit / rel
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"fixture")
        self.keys = self.mdb / "xiforever-db.json"
        self.keys.write_text(json.dumps(dict(xi="synthetic", port=3307, root="test")))
        self.original = json.dumps(self.cfg)
        self.config.write_text(self.original)
        self.ask = Mock(return_value=True)
        for name, value in (("IS_WINDOWS", True), ("free_port", lambda port, tries: port)):
            override = patch.object(setup, name, value)
            override.start()
            self.addCleanup(override.stop)

    def start(self, again=False):
        app, wizard, dialogs = Mock(), Mock(), Mock(askyesno=self.ask)
        space = dict(os=os, sys=SimpleNamespace(argv=["launcher"] + (["--setup-again"] if again else [])),
                     linux=None, IS_WINDOWS=True, is_admin=lambda: True, one_launcher_only=lambda: True,
                     HERE=str(self.kit), App=app, SetupWizard=wizard, messagebox=dialogs, bring_to_front=Mock(),
                     core=SimpleNamespace(load_config=lambda path: json.loads(Path(path).read_text())))
        app.return_value.theme_rebuild = False
        exec(self.main, space)
        with patch("launcher_update.cleanup_old_exes"):
            space["main"]()
        return app, wizard, dialogs

    def test_startup_uses_the_moved_world_before_setup_or_database_start(self):
        app, wizard, dialogs = self.start(again=True)
        current = json.loads(self.config.read_text())
        self.assertEqual(current["mariadb_dir"], str(self.mdb))
        self.assertEqual(wizard.call_args.kwargs["again"], current)
        self.assertEqual(current["extra"], self.cfg["extra"])
        for key in ("server_dir", "ashita_dir", "ffxi_client_dir", "pol_dir"):
            self.assertEqual(current[key], str(self.kit / Path(self.cfg[key]).relative_to(self.old)))
        self.assertEqual((self.kit / "config.json.before-move").read_text(), self.original)
        self.assertFalse(self.old.exists())
        self.assertNotIn("synthetic", str(dialogs.mock_calls))
        app.assert_called_once()
        self.start()
        self.ask.assert_called_once()

    def test_update_database_command_uses_moved_files(self):
        self.start()
        current = json.loads(self.config.read_text())
        popen = Mock()
        with patch.object(setup.socket, "socket") as sock, patch.object(setup, "IS_MAC", False):
            sock.return_value.__enter__.return_value.connect_ex.side_effect = [1, 0]
            setup.start_portable(current, popen=popen)
        self.assertEqual(popen.call_args.kwargs["cwd"], str(self.mdb))
        args = popen.call_args.args[0]
        self.assertEqual(args[0], str(self.mdb / "bin/mariadbd.exe"))
        self.assertIn(f"--datadir={self.mdb / 'data'}", args)
        self.assertIn("--port=3307", args)
        self.assertFalse(self.old.exists())

    def test_no_leaves_paths_and_files_untouched(self):
        self.ask.return_value = False
        app, wizard, _ = self.start(again=True)
        app.assert_not_called()
        wizard.assert_not_called()
        self.assertEqual(self.config.read_text(), self.original)
        self.assertFalse((self.kit / "config.json.before-move").exists())

    def test_other_install_and_external_game_paths_are_preserved(self):
        external = self.old.with_name(self.old.name + "-other")
        self.cfg.update(ffxi_client_dir=str(external / "ffxi"), pol_dir=str(external / "viewer"))
        self.config.write_text(json.dumps(self.cfg))
        self.start()
        current = json.loads(self.config.read_text())
        self.assertEqual(current["mariadb_dir"], str(self.mdb))
        for key in ("ffxi_client_dir", "pol_dir"):
            self.assertEqual(current[key], self.cfg[key])

    def blocked(self):
        app, wizard, dialogs = self.start(again=True)
        dialogs.showerror.assert_called_once()
        self.assertNotIn("synthetic", str(dialogs.mock_calls))
        self.ask.assert_not_called()
        app.assert_not_called()
        wizard.assert_not_called()
        self.assertEqual(self.config.read_text(), self.original)

    def test_missing_world_or_incomplete_programs(self):
        for file in (self.mdb / "data/xiforever/chars.frm", self.mdb / "bin/mariadbd.exe",
                     self.mdb / "bin/mariadb-dump.exe", self.keys, self.kit / "server/settings/network.lua",
                     self.kit / "Ashita/config/boot/custom.ini", self.kit / "Game/SquareEnix/PlayOnlineViewer/pol.exe"):
            with self.subTest(file=file):
                saved = file.read_bytes()
                file.unlink()
                self.blocked()
                file.write_bytes(saved)

    def test_unrelated_world_or_damaged_keys(self):
        for bad in ('{"port":3307,"xi":"other","root":"x"}', '{"port":3306,"xi":"synthetic","root":"x"}',
                    '{"port":3307,"xi":"synthetic"}', "[]", "bad"):
            self.keys.write_text(bad)
            self.blocked()

    def test_interrupted_restore_or_world_reset(self):
        for rel in ("mariadb/xitrove-restore.guard.json", "backups/xitrove-restore.journal.part",
                    "backups/world/start-over-unfinished.json"):
            note = self.kit / rel
            note.parent.mkdir(parents=True, exist_ok=True)
            note.touch()
            self.blocked()
            note.unlink()

    def test_duplicate_database_folders(self):
        (self.old / "mariadb").mkdir(parents=True)
        self.blocked()

    def test_paths_with_parent_components_are_rejected(self):
        self.cfg["server_dir"] = str(self.old / ".." / self.old.name / "server")
        self.original = json.dumps(self.cfg)
        self.config.write_text(self.original)
        self.blocked()

    def test_missing_database_in_partial_copy(self):
        self.mdb.rename(self.kit / "not-the-database")
        self.blocked()
        (self.old / "mariadb").mkdir(parents=True)
        (self.old / "config.json").write_text(self.original)
        self.blocked()

    def test_config_changes_during_confirmation(self):
        changed = json.dumps(dict(self.cfg, extra="new"))
        self.ask.side_effect = lambda *a, **kw: self.config.write_text(changed)
        app, wizard, dialogs = self.start(again=True)
        dialogs.showerror.assert_called_once()
        app.assert_not_called()
        wizard.assert_not_called()
        self.assertEqual(self.config.read_text(), changed)

    def test_write_failure_preserves_the_old_config(self):
        with patch.object(setup.os, "replace", side_effect=PermissionError("busy")):
            app, wizard, dialogs = self.start(again=True)
        dialogs.showerror.assert_called_once()
        app.assert_not_called()
        wizard.assert_not_called()
        self.assertEqual(self.config.read_text(), self.original)

    def test_existing_setup_backup_is_kept(self):
        previous = self.kit / "config.json.before-setup-again"
        previous.write_text("previous")
        self.start()
        self.assertEqual(previous.read_text(), "previous")
        setup.update_config(self.kit, {"world": "quiet"})
        self.assertEqual(json.loads(previous.read_text())["mariadb_dir"], str(self.mdb))
        self.assertEqual((self.kit / "config.json.before-move").read_text(), self.original)

    def test_running_database(self):
        with patch.object(setup, "free_port", side_effect=RuntimeError("Port in use")):
            self.blocked()

    def test_world_changes_during_confirmation(self):
        self.ask.side_effect = lambda *a, **kw: self.keys.write_text("{}")
        app, wizard, dialogs = self.start(again=True)
        dialogs.showerror.assert_called_once()
        app.assert_not_called()
        wizard.assert_not_called()
        self.assertEqual(self.config.read_text(), self.original)

    def test_other_host_and_development_configs_are_left_alone(self):
        for cfg in ({}, dict(self.cfg, db_host="external"), dict(self.cfg, mariadb_service="custom")):
            self.config.write_text(json.dumps(cfg))
            app, _, _ = self.start()
            app.assert_called_once()
            self.ask.assert_not_called()
            self.assertEqual(json.loads(self.config.read_text()), cfg)


if __name__ == "__main__":
    unittest.main()
