"""World switches and configured population, without starting the game or a provider."""
import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_core as core


class Population(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_rules_cards_preserve_the_world_after_play_and_restart(self):
        import launcher_presets
        import launcher_settings
        for world in (*core.WORLD_SWITCHES, "custom"):
            for name in launcher_presets.NAMES:
                with self.subTest(world=world, preset=name):
                    before = core.apply_world(core.RATE_DEFAULTS, world, "small")
                    if world == "custom":
                        before.update(bots=False, crowds=True, squad_chat=False, squad_chat_written=True)
                    # The GUI overlays just these keys. Its preset comparison uses apply_preset.
                    card = core.RATE_PRESETS[name]
                    self.assertTrue(set(core.WORLD_SWITCHES["quiet"]).isdisjoint(card))
                    selected = core.lock_player_rates({**before, **card})
                    self.assertEqual(core.lock_player_rates(core.apply_preset(before, name)), selected)
                    core.save_rates(self.root, selected)
                    after = core.load_rates(self.root)
                    self.assertEqual(core.world_of(after), world)
                    self.assertEqual(after["squad_chat_written"], before["squad_chat_written"])
                    self.assertEqual(core.needs_ai(after), core.needs_ai(before))
                    self.assertEqual(after["map.EXP_RATE"], card["map.EXP_RATE"])
                    self.assertEqual(launcher_settings.preset_now(core, after, launcher_presets.NAMES, True), name)

    def test_quiet_profile_round_trip_keeps_limits_inactive(self):
        for value in ("false", "OFF", " 0 ", "No", 0, False):
            with self.subTest(value=value):
                raw = dict.fromkeys(core.WORLD_SWITCHES["quiet"], value)
                raw.update(bots_online=50, crowds_per_zone=10, squad_chat_written=value)
                _, profile = core.parse_profile(json.dumps({"rates": raw}))
                self.assertEqual(core.world_of(profile), "quiet")
                self.assertFalse(profile["squad_chat_written"])
                core.save_rates(self.root, raw)
                rates = core.load_rates(self.root)
                self.assertEqual(core.world_of(rates), "quiet")
                self.assertFalse(core.needs_ai(rates))
                self.assertEqual(core.population_text(rates), "Town crowds off  ·  Bots off")
                core.write_crowds_config(self.root, rates)
                folder = self.root / "modules/custom/lua"
                bots = (folder / "bots_config.lua").read_text()
                self.assertIn("enabled = false", bots)
                self.assertIn("online = 50,", bots)
                self.assertIn("enabled = false, per_zone = 10,", (folder / "crowds_config.lua").read_text())

    def test_bad_version_keeps_explicit_settings(self):
        for version in ("unknown", {"version": 3}):
            saved = dict(defaults_version=version, bots=False, crowds=False, bots_online=50,
                         modern_stacks=False, squad_chat_written=True)
            core.save_rates(self.root, saved)
            rates = core.load_rates(self.root)
            for key in saved.keys() - {"defaults_version"}:
                self.assertEqual(rates[key], saved[key])

    def test_read_failure_keeps_original_until_next_launch_or_retry(self):
        path = Path(__file__).resolve().parents[2] / "launcher_gui.pyw"
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
        methods = [n for n in app.body if isinstance(n, ast.FunctionDef)
                   and n.name in ("load_rules", "save_rules", "save_play_choices")]
        box = Mock()
        ns = dict(core=core, HERE=self.root, messagebox=box)
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), "exec"), ns)
        # A brand new installation can still save.
        self.assertEqual(ns["load_rules"](self), core.RATE_DEFAULTS)
        box.askretrycancel.assert_not_called()
        quiet = core.apply_world(core.RATE_DEFAULTS, "quiet")
        ns["save_rules"](self, quiet)
        saved = self.root / "rates.json"
        good = saved.read_bytes()
        box.askretrycancel.return_value = False
        with patch("builtins.open", side_effect=PermissionError("locked")):
            self.saved_play_rates = ns["load_rules"](self)
        ns["save_play_choices"](self, port_window=True)
        ns["save_rules"](self, core.RATE_DEFAULTS)
        self.assertEqual(saved.read_bytes(), good)
        for broken in (b'{"bots":false,', b'[]', b'\x80'):
            saved.write_bytes(broken)
            self.saved_play_rates = ns["load_rules"](self)
            ns["save_rules"](self, core.RATE_DEFAULTS)
            ns["save_play_choices"](self, bots_head_start_done=True)
            self.assertEqual(saved.read_bytes(), broken)
        def repair(*args, **kwargs):
            saved.write_bytes(good)
            return True
        box.askretrycancel.side_effect = repair
        self.assertEqual(core.world_of(ns["load_rules"](self)), "quiet")
        ns["save_rules"](self, dict(quiet, xitrove=True))
        self.assertTrue(core.load_rates(self.root)["xitrove"])

    def test_quiet_blue_caskets_and_trove_after_interrupted_save(self):
        rates = core.apply_world(core.RATE_DEFAULTS, "quiet")
        rates.update({"main.BLUE_CASKET_ITEMS": 1, "xitrove": True})
        core.save_rates(self.root, core.lock_player_rates(rates))
        path = self.root / "rates.json"
        original = path.read_bytes()
        def interrupted(data, stream, **kw):
            stream.write('{"partial"')
            raise OSError("out of space")
        with patch.object(core.json, "dump", interrupted), self.assertRaises(OSError):
            core.save_rates(self.root, core.RATE_DEFAULTS)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [path])
        saved = core.load_rates(self.root)
        self.assertEqual(core.world_of(saved), "quiet")
        self.assertEqual(saved["main.BLUE_CASKET_ITEMS"], 1)
        self.assertIs(saved["xitrove"], True)

    def test_locked_destination_keeps_last_good_copy_and_allows_retry(self):
        core.save_rates(self.root, {"xitrove": True})
        with patch.object(core.os, "replace", side_effect=PermissionError("locked")), self.assertRaises(PermissionError):
            core.save_rates(self.root, {"xitrove": False})
        self.assertIs(core.load_rates(self.root)["xitrove"], True)
        self.assertEqual(list(self.root.iterdir()), [self.root / "rates.json"])
        core.save_rates(self.root, {"xitrove": False})
        self.assertIs(core.load_rates(self.root)["xitrove"], False)

    def test_gui_retry_and_continue_without_saving(self):
        path = Path(__file__).resolve().parents[2] / "launcher_gui.pyw"
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
        method = next(n for n in app.body if isinstance(n, ast.FunctionDef) and n.name == "save_rules")
        box = Mock()
        ns = dict(core=core, HERE=self.root, messagebox=box)
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), ns)
        box.askretrycancel.side_effect = [True, False]
        with patch.object(core, "save_rates", side_effect=[PermissionError("locked"), None, OSError("full")]) as save:
            ns["save_rules"](self, {"xitrove": True})
            self.assertEqual(save.call_count, 2)
            ns["save_rules"](self, {"xitrove": False})
            self.assertEqual(save.call_count, 3)
        self.assertEqual(box.askretrycancel.call_count, 2)
        self.assertIn("rates.json", box.askretrycancel.call_args.args[1])

    def test_limits_are_not_live_counts_and_switches_remain_independent(self):
        living = core.apply_world(dict(core.RATE_DEFAULTS), "living", "large")
        self.assertEqual(core.population_text(living), "30 per town  ·  Bot limit 500")
        self.assertEqual(core.population_text(dict(living, bots=False)), "30 per town  ·  Bots off")
        self.assertEqual(core.population_text(dict(living, crowds=False)), "Town crowds off  ·  Bot limit 500")
        self.assertEqual(core.population_text(dict(living, bots_online=0)), "30 per town  ·  Bot limit 0")

    def test_existing_migrations_and_non_world_flags_are_unchanged(self):
        core.save_rates(self.root, {"defaults_version": 3, "map.BASE_SPEED": 50, "bots": True,
                                    "bots_online": 0, "squad_chat": False, "squad_chat_written": True})
        rates = core.load_rates(self.root)
        self.assertEqual(rates["map.BASE_SPEED"], 40)
        self.assertTrue(rates["bots"])
        self.assertEqual(rates["bots_online"], 0)
        self.assertFalse(rates["squad_chat"])
        self.assertTrue(rates["squad_chat_written"])

    def test_setup_world_is_the_fallback_only_when_no_switch_was_saved(self):
        (self.root / "config.json").write_text('{"world": "quiet"}')
        self.assertEqual(core.world_of(core.load_rates(self.root, strict=True)), "quiet")
        core.save_rates(self.root, {"map.EXP_RATE": 4, "main.BLUE_CASKET_ITEMS": 1, "xitrove": True})
        rates = core.load_rates(self.root, strict=True)
        self.assertFalse(core.needs_ai(rates))
        self.assertEqual(core.world_of(rates), "quiet")
        self.assertEqual(rates["map.EXP_RATE"], 4)
        self.assertTrue(rates["xitrove"])
        self.assertEqual(rates["main.BLUE_CASKET_ITEMS"], 1)
        for world in ("living_ai", "living"):
            core.save_rates(self.root, core.apply_world(rates, world))
            self.assertEqual(core.world_of(core.load_rates(self.root)), world)
        core.save_rates(self.root, {"bots": False})
        self.assertEqual(core.world_of(core.load_rates(self.root)), "custom")

    def test_setup_again_does_not_request_the_old_worlds_ai_download(self):
        import launcher_setup as setup
        cfg = {"world": "living_ai"}
        for world in ("quiet", "living", "living_ai"):
            core.save_rates(self.root, core.apply_world(core.RATE_DEFAULTS, world))
            self.assertEqual(setup.again_choices(self.root, cfg)["world"], world)
        (self.root / "rates.json").write_text("{")
        self.assertNotEqual(setup.again_choices(self.root, cfg)["world"], "living_ai")
        self.assertEqual((self.root / "rates.json").read_text(), "{")


if __name__ == "__main__":
    unittest.main()
