"""PLAY and hosted world startup with private temporary files and a simulated clock."""
import ast
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_core as core
import launcher_world as world


class PlayMaintenance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = KIT / "launcher_gui.pyw"
        app = next(node for node in ast.parse(src.read_text(encoding="utf-8-sig")).body
                   if isinstance(node, ast.ClassDef) and node.name == "App")
        cls.methods = {node.name: node for node in app.body if isinstance(node, ast.FunctionDef)}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.gui = dict(HERE=self.root, core=core, messagebox=Mock())
        self.gui["messagebox"].askretrycancel.return_value = False
        self.app = SimpleNamespace(say=Mock(), rates={"port_window": True}, saved_play_rates=core.RATE_DEFAULTS.copy())
        self.log = self.root / "xi_map.log"
        self.host = SimpleNamespace(cfg={"map_max_wait_seconds": 125}, logs=self.root, stopping=Mock(),
                                    clock=lambda: self.host.sleep.call_count, sleep=Mock(), check_servers=Mock())
        self.host.stopping.is_set.return_value = False

    def run_block(self, text, **kwargs):
        stmt, = [node for node in ast.walk(self.methods["launch"]) if isinstance(node, ast.Try)
                 and any(isinstance(call, ast.Call) and ast.unparse(call.func) == text for call in ast.walk(node))]
        self.gui.update(self=self.app, **kwargs)
        exec(compile(ast.Module([stmt], []), "launcher_gui.pyw", "exec"), self.gui)

    def test_background_port_migration_preserves_the_newer_world_and_its_settings(self):
        exec(compile(ast.Module([self.methods["save_play_choices"]], []), "launcher_gui.pyw", "exec"), self.gui)
        latest = core.apply_world(core.RATE_DEFAULTS, "quiet")
        latest.update({"main.BLUE_CASKET_ITEMS": 1, "map.EXP_RATE": 3, "xitrove": True, "future_rule": 7})
        core.save_rates(self.root, latest)
        self.gui["save_play_choices"](self.app, port_window=True)
        self.gui["save_play_choices"](self.app, bots_head_start=False, bots_head_start_done=True)
        current = json.loads((self.root / "rates.json").read_text())
        self.assertEqual(core.world_of(current), "quiet")
        self.assertTrue(current["port_window"] and current["bots_head_start_done"])
        for key in ("main.BLUE_CASKET_ITEMS", "map.EXP_RATE", "xitrove", "future_rule"):
            self.assertEqual(current.get(key), latest[key])

    def test_failed_play_save_cannot_be_retried_without_permission_by_a_worker(self):
        methods = [self.methods[name] for name in ("save_rules", "save_play_choices")]
        exec(compile(ast.Module(methods, []), "launcher_gui.pyw", "exec"), self.gui)
        core.save_rates(self.root, core.apply_world(core.RATE_DEFAULTS, "quiet"))
        path = self.root / "rates.json"
        before = path.read_bytes()
        with patch.object(core, "save_rates", side_effect=PermissionError("locked")):
            self.gui["save_rules"](self.app, self.app.saved_play_rates)
        self.gui["save_play_choices"](self.app, bots_head_start_done=True)
        self.assertEqual(path.read_bytes(), before)

    def test_a_partial_file_during_launch_is_not_replaced(self):
        exec(compile(ast.Module([self.methods["save_play_choices"]], []), "launcher_gui.pyw", "exec"), self.gui)
        path = self.root / "rates.json"
        for data in ('{"unfinished":', '[]', 'null'):
            path.write_text(data)
            with self.assertRaises(OSError):
                self.gui["save_play_choices"](self.app, port_window=True)
            self.assertEqual(path.read_text(), data)

    def test_failed_bot_write_does_not_start_with_old_living_settings(self):
        config = self.root / "modules/custom/lua/bots_config.lua"
        self.app.rates = core.apply_world(core.RATE_DEFAULTS, "quiet")
        with patch.object(core, "optional_item_jobs", return_value=None):
            core.apply_rates(self.root, core.apply_world(core.RATE_DEFAULTS, "living_ai"))
            self.assertIn("enabled = true", config.read_text())
            original = open

            def locked(path, mode="r", *args, **kwargs):
                if Path(path) == config and "w" in mode:
                    raise PermissionError("bots_config.lua is busy")
                return original(path, mode, *args, **kwargs)

            with patch("builtins.open", side_effect=locked), self.assertRaisesRegex(RuntimeError, "bots_config.lua"):
                self.run_block("core.apply_rates", cfg={"server_dir": self.root}, hosting=False)
            self.run_block("core.apply_rates", cfg={"server_dir": self.root}, hosting=False)
            self.assertIn("enabled = false", config.read_text())

    def test_interrupted_publish_keeps_previous_scrolls_and_perks_readable(self):
        base = self.root / "modules/custom/lua"
        core.write_crowds_config(self.root, dict(core.RATE_DEFAULTS, spell_scrolls=True))
        self.assertIn("spell_scrolls = true", (base / "squad_config.lua").read_text())
        replace = core.os.replace
        for name in ("squad_config.lua", "perks_config.lua"):
            path = base / name
            before = path.read_bytes()
            def fail_one(src, dst):
                if Path(dst) == path:
                    self.assertEqual(path.read_bytes(), before)
                    raise PermissionError("busy")
                replace(src, dst)
            with self.subTest(name=name), patch.object(core.os, "replace", side_effect=fail_one):
                with self.assertRaisesRegex(PermissionError, "busy"):
                    core.write_crowds_config(self.root, dict(core.RATE_DEFAULTS, spell_scrolls=False))
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(list(base.glob("*.tmp")))
        core.write_crowds_config(self.root, dict(core.RATE_DEFAULTS, spell_scrolls=False))
        self.assertIn("spell_scrolls = false", (base / "squad_config.lua").read_text())

    def test_unchanged_quiet_file_after_a_locked_main_lua_and_retry(self):
        defaults = self.root / "settings/default"
        defaults.mkdir(parents=True)
        (defaults / "main.lua").write_text("BLUE_CASKET_ITEMS = 0,\nXITROVE_ENABLED = false,\n")
        target = defaults.parent / "main.lua"
        with patch.object(core, "optional_item_jobs", return_value=None):
            core.apply_rates(self.root, core.apply_world(core.RATE_DEFAULTS, "living_ai"))
            latest = core.apply_world(core.RATE_DEFAULTS, "quiet")
            latest.update({"main.BLUE_CASKET_ITEMS": 1, "xitrove": True})
            core.save_rates(self.root, latest)
            path = self.root / "rates.json"
            saved = path.read_bytes()
            self.app.rates = core.load_rates(self.root, strict=True)
            self.app.xitrove_ok = True
            original = open

            def locked(name, mode="r", *args, **kwargs):
                if Path(name) == target and "w" in mode:
                    raise PermissionError("main.lua is busy")
                return original(name, mode, *args, **kwargs)

            with patch("builtins.open", side_effect=locked), self.assertRaisesRegex(RuntimeError, "main.lua"):
                self.run_block("core.apply_rates", cfg={"server_dir": self.root}, hosting=False)
            self.assertIn("XITROVE_ENABLED = false", target.read_text())
            self.run_block("core.apply_rates", cfg={"server_dir": self.root}, hosting=False)
            self.assertIn("BLUE_CASKET_ITEMS = 1", target.read_text())
            self.assertIn("XITROVE_ENABLED = true", target.read_text())
            self.assertIn("enabled = false", (self.root / "modules/custom/lua/bots_config.lua").read_text())
            self.assertEqual(path.read_bytes(), saved)

    def test_host_cannot_continue_with_the_previous_sessions_main_settings(self):
        self.host.cfg["server_dir"] = self.root
        self.host.cloud_chat, self.host.say = Mock(return_value=False), Mock()
        self.host.rates, self.host.hosting = {}, False
        with patch.object(core, "apply_rates", side_effect=PermissionError("main.lua is busy")), \
                self.assertRaisesRegex(world.WorldError, "main.lua"):
            world.World.apply_rates(self.host)

    def test_empty_or_stalled_map_is_not_advertised(self):
        for text in ("", "loading..."):
            self.host.sleep.reset_mock()
            self.log.write_text(text)
            with self.assertRaisesRegex(world.WorldError, "xi_map"):
                world.World.wait_for_map(self.host)
            self.assertEqual(self.host.sleep.call_count, 125)

    def test_slow_map_becomes_ready_at_the_deadline(self):
        self.log.write_text("loading...")
        def advance(_):
            if self.host.clock() == 122:
                self.log.write_bytes(b"map-server is ready to wor")
            if self.host.clock() == 125:
                with self.log.open("ab") as fp:
                    fp.write(b"k")
        self.host.sleep.side_effect = advance
        self.assertEqual(world.World.wait_for_map(self.host), 125)

    def test_process_exit_during_the_ready_check(self):
        self.log.write_text("map server is ready to work")
        self.host.check_servers.side_effect = [None, world.WorldError("xi_map exited")]
        with self.assertRaisesRegex(world.WorldError, "exited"):
            world.World.wait_for_map(self.host)

    def test_stopping_never_opens_the_world(self):
        self.host.stopping.is_set.side_effect = [False, True]
        with self.assertRaisesRegex(world.WorldError, "Stopped"):
            world.World.wait_for_map(self.host)

    def test_default_profile_and_old_profile_load_port_on_play(self):
        import launcher_port
        ashita = self.root / "ashita"
        boots = ashita / "config/boot"
        boots.mkdir(parents=True)
        (ashita / "scripts").mkdir()
        script = ashita / "scripts/xiforever.txt"
        for module in launcher_port._REQUIRED:
            path = ashita / "addons/Port" / module
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("-- test")
        for boot in (None, "phoenixsolo.ini", "custom.ini"):
            with self.subTest(boot=boot):
                script.write_text("/load addons\n")
                (boots / (boot or core.DEFAULT_BOOT)).write_text("[ashita.boot]\nscript = xiforever.txt\n")
                cfg = {"ashita_dir": str(ashita)}
                if boot:
                    cfg["ashita_boot"] = boot
                self.run_block("launcher_port.sync", cfg=cfg)
                self.run_block("launcher_port.sync", cfg=cfg)
                self.assertEqual(script.read_text().splitlines(), ["/load addons", "/addon load Port"])


if __name__ == "__main__":
    unittest.main()
