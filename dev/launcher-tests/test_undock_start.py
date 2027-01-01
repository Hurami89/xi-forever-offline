"""Simulate a display change between PLAY and the client launch after the world becomes ready."""
import ast
import os
import tempfile
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

kit = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(kit))
import launcher_core as core


class LaunchDisplay(unittest.TestCase):
    def setUp(self):
        src = kit / "launcher_gui.pyw"
        app = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                   if isinstance(n, ast.ClassDef) and n.name == "App")
        methods = [n for n in app.body if isinstance(n, ast.FunctionDef) and n.name in ("start_game", "launch_visit")]
        context = {"core": core, "os": os}
        exec(compile(ast.Module(methods, []), str(src), "exec"), context)
        self.visit = context["launch_visit"]
        self.start = context["start_game"]
        choices = core.graphics_choices(dict(window_mode=0, screen_w="", screen_h="", menu_w="", menu_h=""))
        self.app = SimpleNamespace(cfg={}, play_vana=Mock(return_value=False), native_client=False, ashita=True,
                                   launch_ashita=Mock(), graphics=core.display_graphics(choices, (3840, 2160)),
                                   play_display_choices=choices)

    def test_undock_during_world_load(self):
        with patch.object(core, "IS_LINUX", True), patch.object(core, "borderless_size", return_value=(1280, 800)) as size:
            self.start(self.app)
        size.assert_called_once_with((3840, 2160), fullscreen=True)
        self.assertEqual([self.app.graphics[k] for k in ("screen_w", "screen_h", "menu_w", "menu_h")], [1280, 800]*2)
        self.assertEqual(self.app.play_display_choices["screen_w"], "")
        self.app.launch_ashita.assert_called_once()

    def test_deck_dock_cycle_reaches_the_vana_profile_and_keeps_auto(self):
        src = kit / "launcher_gui.pyw"
        app = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                   if isinstance(n, ast.ClassDef) and n.name == "App")
        method = next(n for n in app.body if isinstance(n, ast.FunctionDef) and n.name == "play_vana")
        self.app.boot_ini = self.profile(core.DEFAULT_BOOT)
        self.app.graphics_tab = True
        self.app.check = Mock()
        context = dict(core=core, HERE=self.app.ashita)
        exec(compile(ast.Module([method], []), str(src), "exec"), context)
        self.app.play_vana = lambda cfg, boot: context["play_vana"](self.app, cfg, boot)
        seen = []

        def play(*args, boot):
            self.assertEqual(boot, core.DEFAULT_BOOT)
            values = core.read_boot_graphics(self.app.boot_ini)
            seen.append([values[k] for k in ("screen_w", "screen_h", "menu_w", "menu_h")])
            return True

        client = SimpleNamespace(use=lambda *a: True, play=play)
        with patch.dict(sys.modules, {"launcher_vana": client}), patch.object(core, "IS_LINUX", True), \
                patch.object(core, "device_id", return_value="mock Deck"), patch.object(core.subprocess, "run") as run:
            for size in ("3840x2160", "1280x800", "1920x1080", "1280x800"):
                run.return_value.stdout = "DP disconnected\neDP connected primary " + size + "+0+0 (normal)\n"
                self.start(self.app)
                core.save_graphics(self.app.ashita, self.app.play_display_choices)
                self.app.play_display_choices = core.load_graphics(self.app.ashita, self.app.boot_ini)
                self.assertEqual(self.app.play_display_choices["screen_w"], "")
        self.assertEqual(seen, [[3840, 2160]*2, [1280, 800]*2, [1920, 1080]*2, [1280, 800]*2])
        self.app.launch_ashita.assert_not_called()

    def profile(self, name):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app.ashita = temp.name
        self.app.say = Mock()
        path = Path(temp.name, "config", "boot", name)
        path.parent.mkdir(parents=True)
        path.write_text("[ffxi.registry]\n0001=3840\n0002=2160\n0034=0\n")
        return str(path)

    def test_gm_undock_before_world_ready(self):
        self.app.launch_boot = self.app.cfg["ashita_boot_gm"] = "gm.ini"
        path = self.profile("gm.ini")
        with patch.object(core, "IS_LINUX", True), patch.object(core, "borderless_size", return_value=(1280, 800)):
            self.start(self.app)
        self.assertEqual(core.read_boot_graphics(path)["screen_w"], 1280)

    def test_gm_custom_window_is_independent(self):
        self.app.launch_boot = self.app.cfg["ashita_boot_gm"] = "gm.ini"
        self.app.cfg["gm_graphics"] = {"own": True}
        path = self.profile("gm.ini")
        before = Path(path).read_bytes()
        with patch.object(core, "IS_LINUX", True), patch.object(core, "borderless_size", return_value=(1280, 800)):
            self.start(self.app)
        self.assertEqual(Path(path).read_bytes(), before)

    def test_visit_copies_current_display_before_login(self):
        self.app.boot_ini = self.profile(core.DEFAULT_BOOT)
        self.app.graphics_tab = True
        self.app.apply_gamepad = Mock()
        observed = []

        def make_profile(*args):
            observed.append(core.read_boot_graphics(self.app.boot_ini)["screen_w"])
            return "away.ini"

        coop = SimpleNamespace(write_visit_boot=make_profile)
        with patch.dict(sys.modules, {"launcher_coop": coop}), patch.object(core, "IS_LINUX", True), \
                patch.object(core, "borderless_size", return_value=(1280, 800)):
            self.visit(self.app, {"host": {}, "name": "Visitor"})
        self.assertEqual(observed, [1280])
        self.assertIsNone(self.app.launch_boot)
        self.app.launch_ashita.assert_called_once()

    def test_explicit_dimensions_are_never_replaced(self):
        self.app.play_display_choices = self.app.graphics.copy()
        with patch.object(core, "IS_LINUX", True), patch.object(core, "borderless_size") as size:
            self.start(self.app)
        size.assert_not_called()
        self.assertEqual(self.app.graphics["screen_w"], 3840)

    def test_borderless_with_independent_menu(self):
        self.app.play_display_choices.update(window_mode=3, menu_w=1024, menu_h=768)
        with patch.object(core, "IS_LINUX", True), patch.object(core, "borderless_size", return_value=(1280, 800)) as size:
            self.start(self.app)
        size.assert_called_once_with((3840, 2160), fullscreen=False)
        self.assertEqual(self.app.graphics["menu_w"], 1024)


if __name__ == "__main__":
    unittest.main()
