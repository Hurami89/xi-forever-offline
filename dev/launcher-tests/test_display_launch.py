"""Offline regression tests for window mode and resolution at PLAY, including a waiting world."""
import ast
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_core as core
import launcher_second_window as second
import launcher_vanacore as vc
from test_vanacore import BOOT, Base, write


class Profiles(Base):
    def prepared(self, reg, saved):
        write(os.path.join(self.ashita, "config", "boot", "xiforever.ini"), BOOT + reg)
        settings = os.path.join(self.vc, "vanacore.ini")
        write(settings, saved)
        with patch.object(vc, "join_folders", return_value=(0, [])):
            messages = vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        return vc.read_sections(settings), " ".join(messages)

    def test_vanacore_applies_maximized_modes_and_forgets_old_drag_size(self):
        for mode in ("3", "0"):
            with self.subTest(mode=mode):
                ini, _ = self.prepared("0034 = " + mode + " ; mode\n0037=1920 ; menu\n0038=1080\n",
                                       "[ffxi]\nmode=windowed\nresolution.game=1920x1080\n"
                                       "[window]\nlastsize=800x600\nresizable=1\ntopmost=1\n")
                self.assertEqual(ini["ffxi"]["mode"], mode)
                self.assertEqual(ini["ffxi"]["resolution.game"], "1920x1080")
                self.assertEqual(ini["ffxi"]["resolution.ui"], "1920x1080")
                self.assertEqual(ini["window"], {"resizable": "1", "topmost": "1"})

    def test_vanacore_respects_manual_overrides(self):
        ini, messages = self.prepared("0034 = 3\n", "[ffxi]\nregistry.override=1\n"
                                      "[ffxi.registry]\n0034=1\n0001=1024\n0002=768\n0042=own\n"
                                      "[window]\nlastsize=800x600\n")
        self.assertEqual(ini["ffxi"]["registry.override"], "1")
        self.assertEqual(ini["ffxi.registry"], {"0034": "1", "0001": "1024", "0002": "768", "0042": "own"})
        self.assertEqual(ini["window"]["lastsize"], "800x600")
        self.assertIn("registry.override", messages)

    def test_vanacore_keeps_dragged_window_until_resolution_changes(self):
        for old in ("1920x1080", "1280x720"):
            ini, _ = self.prepared("0034 = 1\n", f"[ffxi]\nmode=3\nresolution.game={old}\n[window]\nlastsize=800x600\n")
            self.assertEqual(ini["ffxi"]["mode"], "1")
            self.assertEqual("lastsize" in ini["window"], old == "1920x1080")

    def test_vanacore_no_explicit_mode_leaves_own_mode_alone(self):
        ini, _ = self.prepared("0034 = -1\n", "[ffxi]\nmode=windowed\n[window]\nlastsize=800x600\n")
        self.assertEqual(ini["ffxi"]["mode"], "windowed")
        self.assertEqual(ini["window"]["lastsize"], "800x600")


class Display(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.ini = os.path.join(self.root, core.DEFAULT_BOOT)
        self.current = core.clean_graphics({"window_mode": 3, "screen_w": 1920, "screen_h": 1080})
        write(self.ini, "[ffxi.registry]\n0001 = 800\n0002 = 600\n0034 = 1\n")

    def test_old_dock_section_cannot_override_the_undocked_screen(self):
        old = ("[ffxi.registry]\n0001=3840\n[plugin]\n0001=7\n"
               " [FFXI.REGISTRY]\n0001=3840 ; dock\n0002=2160\n0034=3\n")
        auto = dict(self.current, window_mode=0, screen_w="", screen_h="", menu_w="", menu_h="")
        now = core.display_graphics(auto, (1280, 800))
        for dual in (False, True):
            Path(self.ini).write_text(old)
            if dual:
                second.write(self.ini, now, core)
            else:
                core.apply_graphics(self.ini, now)
            text = Path(self.ini).read_text()
            self.assertIn("0001=1280 ; dock\n0002=800\n0034=0", text)
            self.assertIn("[plugin]\n0001=7", text)
            self.assertNotIn("3840", text)
            self.assertNotIn("2160", text)
            self.assertEqual(core.read_boot_graphics(self.ini)["screen_h"], 800)

    def test_old_and_repeated_keys_cannot_undo_a_selection(self):
        for dual in (False, True):
            with self.subTest(dual=dual):
                old = (b"[ffxi.registry]\r\n0001 = 800\r\n0002 = 600\r\n0034 = 1\r\n"
                       b"0001=1280  ; old\r\n0002=720\r\n0034=1\r\n[other]\r\n0034=1\r\n")
                Path(self.ini).write_bytes(old)
                if dual:
                    self.assertTrue(second.write(self.ini, self.current, core))
                    self.assertFalse(second.write(self.ini, self.current, core))
                else:
                    core.apply_graphics(self.ini, self.current)
                self.assertEqual(Path(self.ini + ".before-graphics").read_bytes(), old)
                data = Path(self.ini).read_bytes()
                self.assertIn(b"0001=1920  ; old\r\n0002=1080\r\n0034=3\r\n", data)
                self.assertTrue(data.endswith(b"[other]\r\n0034=1\r\n"))
                self.assertEqual(core.read_boot_graphics(self.ini)["window_mode"], 3)

    def method(self, name):
        src = KIT / "launcher_gui.pyw"
        app = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                   if isinstance(n, ast.ClassDef) and n.name == "App")
        method = next(n for n in app.body if isinstance(n, ast.FunctionDef) and n.name == name)
        ctx = {"core": core, "HERE": self.root, "IS_MAC": False}
        exec(compile(ast.Module([method], []), str(src), "exec"), ctx)
        return ctx[name]

    def test_waiting_world_refreshes_display_and_preserves_auto(self):
        auto = dict(self.current, screen_w="", screen_h="", menu_w="", menu_h="")
        page = SimpleNamespace(collect=lambda at_play: self.current if at_play else None, choices=lambda: auto)
        obj = SimpleNamespace(running=True, world_waiting=True, world_game=False, graphics_tab=page,
                              graphics=core.read_boot_graphics(self.ini), say=self.fail)
        with patch.dict(sys.modules, {"launcher_charcards_gui": SimpleNamespace(before_start=lambda _: None)}):
            self.assertTrue(self.method("enter_world")(obj))
        self.assertTrue(obj.world_game)
        self.assertEqual(obj.graphics, self.current)
        self.assertEqual(core.load_graphics(self.root), auto)

    def test_close_keeps_graphics_without_play(self):
        close = self.method("on_close")
        close.__globals__["ERASING"] = SimpleNamespace(is_set=lambda: False)
        close.__globals__["restoring"] = lambda: False
        close.__globals__["messagebox"] = SimpleNamespace(askyesno=lambda *_: False)
        closed = []
        page = SimpleNamespace(collect_draw=lambda: {"world": 1, "entity": 2})
        obj = SimpleNamespace(running=False, cfg={}, graphics_tab=page, stop_companions=lambda: None,
                              rates_tab=SimpleNamespace(collect=lambda: {}), save_rules=lambda _: None,
                              cleanup=lambda: None, destroy=lambda: closed.append(True))
        windowed = dict(self.current, window_mode=1)
        auto = dict(self.current, screen_w="", screen_h="", menu_w="", menu_h="")
        before = Path(self.ini).read_bytes()
        with patch.dict(sys.modules, {"launcher_vanasync": SimpleNamespace(stop=lambda _: None)}), \
             patch.object(core, "device_id", return_value="test-pc"), patch.object(core, "save_draw") as draw:
            core.save_graphics(self.root, self.current)
            for choice in (windowed, auto):
                page.choices = lambda: choice
                close(obj)
                self.assertEqual(core.load_graphics(self.root, self.ini), choice)
            self.assertEqual(Path(self.ini).read_bytes(), before)
            self.assertEqual(draw.call_count, 2)
            obj.running = True
            page.choices = lambda: windowed
            close(obj)  # quit declined
            self.assertEqual(core.load_graphics(self.root, self.ini), auto)
            self.assertEqual(len(closed), 2)
            obj.running = False
            with patch.object(core, "save_graphics", side_effect=OSError("read only")):
                close(obj)
            self.assertEqual(draw.call_count, 3)
            self.assertEqual(len(closed), 3)

    def test_vana_client_receives_main_graphics_without_overwriting_gm_or_visit(self):
        play = self.method("play_vana")
        for alt in ("gm.ini", "visit.ini", None):
            obj = SimpleNamespace(launch_boot=alt, graphics_tab=True, graphics=self.current, boot_ini=self.ini,
                                  check=lambda: None, say=lambda text: None)
            seen = []
            client = SimpleNamespace(use=lambda *_: True, play=lambda *a, **k: seen.append(core.read_boot_graphics(self.ini)) or True)
            with patch.dict(sys.modules, {"launcher_vana": client}):
                self.assertTrue(play(obj, {}, alt or core.DEFAULT_BOOT))
            self.assertEqual(seen[0]["window_mode"], 1 if alt else 3)


if __name__ == "__main__":
    unittest.main()
