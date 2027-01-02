"""launcher_gamepad: the controller values the launcher writes into the Ashita boot file (2026-11-22)."""
import os
import shutil
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_gamepad as g   # noqa: E402

# retail's "Alternate Setup E" (27 classic slots), then the five slots today's game added, left at "nothing"
RETAIL_SETUP_E = "8,9,13,12,10,0,1,3,2,15,-1,-1,14,-33,-33,32,32,-36,-36,35,35,6,7,5,4,11,-1" + ",-1" * 5
# the launcher's own start: Setup E with RB on Target Nearby NPC (slot 28) and Back on Map (slot 31)
OURS = "8,9,13,12,10,0,1,3,2,-1,-1,-1,14,-33,-33,32,32,-36,-36,35,35,6,7,5,4,-1,-1,-1,11,-1,-1,15"
# ...and told to be retail's again: screenshot back on RB, hide windows on Back, nothing on the new ones
AS_RETAIL = {"25": 11, "9": 15, "28": -1, "31": -1}
# Frost's own registry value (2026-11-22): Target Nearby NPC on RB (11), nothing on Take Screenshot
FROST = "8,9,13,12,10,0,1,3,2,15,-1,-1,14,-33,-33,32,32,-36,-36,35,35,6,7,5,4,-1,-1,-1,11,-1,-1,-1"
BOOT = """[ashita.boot]
command   = .\\bootloader\\xiloader.exe --server 127.0.0.1

[ashita.input]
gamepad.allowbackground         = 0
gamepad.disableenumeration      = 0
keyboard.windowskeyenabled      = 0

[ffxi.registry]
0001 = 1920
padguid000 = -1
padmode000 = -1
padsin000 = -1

[ashita.misc]
addons = 1
"""


class Values(unittest.TestCase):
    def test_xbox_is_retail_setup_e(self):
        v = g.clean({"managed": True})
        self.assertEqual(g.pad_buttons(v), OURS)
        self.assertEqual(g.pad_buttons(g.clean({"managed": True, "buttons": AS_RETAIL})), RETAIL_SETUP_E)
        self.assertEqual(g.pad_mode(v), "1,1,0,0,0,1")

    def test_confirm_on_right_swaps_only_confirm_and_cancel(self):
        a = g.pad_buttons(g.clean({"managed": True})).split(",")
        b = g.pad_buttons(g.clean({"managed": True, "confirm_right": True})).split(",")
        self.assertEqual((b[5], b[7]), (a[7], a[5]))
        self.assertEqual([x for i, x in enumerate(a) if i not in (5, 7)], [x for i, x in enumerate(b) if i not in (5, 7)])

    def test_playstation_direct_and_through_steam(self):
        own = g.clean({"managed": True, "type": "ps5"})
        self.assertFalse(g.uses_xinput(own))
        self.assertTrue(g.pad_mode(own).endswith(",0"))
        self.assertEqual(g.pad_buttons(own).split(",")[7], "1")          # Cross confirms
        steam = g.clean({"managed": True, "type": "ps5", "steam_input": True})
        self.assertEqual(g.pad_buttons(steam), OURS)

    def test_invert_camera_flips_only_the_camera_up_down(self):
        a = g.pad_buttons(g.clean({"managed": True})).split(",")
        b = g.pad_buttons(g.clean({"managed": True, "invert_camera": True})).split(",")
        self.assertEqual(b[17:19], ["36", "36"])
        self.assertEqual(a[:17] + a[19:], b[:17] + b[19:])

    def test_own_button_choice_and_bad_ones_dropped(self):
        v = g.clean({"managed": True, "buttons": {"25": 13, "13": 3, "6": 999, "x": 1}})
        self.assertEqual(v["buttons"], {25: 13})                           # stick slot, unknown button, junk: dropped
        self.assertEqual(g.pad_buttons(v).split(",")[25], "13")

    def test_off_and_junk(self):
        self.assertEqual(g.pad_mode(g.clean({"managed": True, "enabled": False})), "0,0,0,0,0,0")
        v = g.clean({"type": "gamecube", "vibration": "yes", "buttons": None})
        self.assertEqual(v["type"], "xbox")
        self.assertEqual(len(g.pad_buttons(v).split(",")), g.SLOTS)

    def test_target_nearest_npc_on_rb_is_frosts_registry_value(self):
        # Frost keeps hide windows on Back and has no map button: two choices away from the launcher's start
        v = g.clean({"managed": True, "buttons": {"9": 15, str(g.MAP): -1}})
        self.assertEqual(g.pad_buttons(v), FROST)
        self.assertEqual(g.SLOTS, 32)
        self.assertEqual((g.SHUTDOWN, g.TARGET_NPC, g.COMBINATION, g.JUMP, g.MAP), (27, 28, 29, 30, 31))
        names = dict(g.ACTIONS)
        self.assertEqual((names[28], names[30], names[31]), ("Target the nearest NPC", "Jump (/jump)", "Map (/map)"))
        self.assertNotIn(g.COMBINATION, names)                      # not offered: always nothing
        self.assertEqual(g.pad_buttons(g.clean({"managed": True})).split(",")[g.COMBINATION], "-1")
        start = g.default_buttons(g.clean({}))
        self.assertEqual((start[g.TARGET_NPC], start[g.MAP], start[g.JUMP], start[g.SHUTDOWN]), (11, 15, g.NONE, g.NONE))
        ps = g.default_buttons(g.clean({"type": "ps5"}))
        self.assertEqual((ps[g.TARGET_NPC], ps[g.MAP], ps[g.JUMP]), (5, 8, 13))    # R1, Create, touchpad
        self.assertEqual(len(set(b for b in start.values() if b != g.NONE)), 12)   # every button used once


class PlayStationInput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import ast
        from pathlib import Path
        src = Path(KIT) / "launcher_gui.pyw"
        tab = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                   if isinstance(n, ast.ClassDef) and n.name == "ControllerTab")
        methods = [n for n in tab.body if getattr(n, "name", "") in {"steam_changed", "button_changed", "reset_buttons"}]
        cls.ctx = {"gp": g}
        exec(compile(ast.Module(methods, []), str(src), "exec"), cls.ctx)

    def tab(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        page = SimpleNamespace(chosen={7: 2, 8: 9, 25: 13, 9: 12, 6: -1}, steam=Mock(), layout_changed=Mock())
        page.collect = lambda: g.clean({"type": "ps5", "steam_input": page.steam.get(), "buttons": page.chosen})
        return page

    def toggle(self, page, steam):
        page.steam.get.return_value = steam
        self.ctx["steam_changed"](page)
        return page.collect()["buttons"]

    def test_all_shared_buttons_stay_on_the_same_physical_controls(self):
        direct = {i: g.DINPUT[key] for i, key in enumerate(g.BUTTON_KEYS)}
        mapped = g.playstation_layout_buttons(direct, True)
        self.assertEqual(mapped, {i: g.XINPUT[key] for i, key in enumerate(g.BUTTON_KEYS)})
        self.assertEqual(g.playstation_layout_buttons(mapped, False), direct)

    def test_crystal_steam_toggle_preserves_custom_button_assignments(self):
        import ast
        from pathlib import Path
        from unittest.mock import Mock

        # Exercise the visible OPTIONS switch, which has its own callback wiring.
        src = Path(KIT) / "launcher_crystal_options.py"
        options = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                       if isinstance(n, ast.ClassDef) and n.name == "CrystalOptionsPage")
        part = next(n for n in options.body if getattr(n, "name", "") == "part_controller")
        ctx = {"enabled": lambda widget: True}
        exec(compile(ast.Module([part], []), str(src), "exec"), ctx)
        menu = Mock(L={"sheet_w": 600})
        pad = menu.app.pad_tab
        pad.managed.get.return_value = True
        pad.boxes = {slot: Mock() for slot, _ in g.ACTIONS}
        pad.action_vars = {slot: Mock() for slot, _ in g.ACTIONS}
        for box in pad.boxes.values():
            box.cget.return_value = ()
        pad.chosen = {7: 2, 8: 9, 25: 13, 9: 12}
        pad.steam_changed = lambda: self.ctx["steam_changed"](pad)
        ctx["part_controller"](menu, 600)
        switch, = [c.kwargs["command"] for c in menu.r_toggle.call_args_list if c.args[1] is pad.steam]
        pad.steam.get.return_value = True
        switch()
        self.assertEqual(pad.chosen, {7: 0, 8: 14, 25: -1, 9: -1})
        pad.steam.get.return_value = False
        switch()
        self.assertEqual(pad.chosen, {7: 2, 8: 9, 25: 13, 9: 12})

    def test_direct_ps_and_touchpad_are_unbound_and_restored_when_toggling_back(self):
        page = self.tab()
        original = dict(page.chosen)
        self.assertEqual(self.toggle(page, True), {7: 0, 8: 14, 25: -1, 9: -1, 6: -1})
        self.assertEqual(self.toggle(page, False), original)

    def test_manual_steam_binding_wins_over_old_direct_only_setting(self):
        from unittest.mock import Mock
        page = self.tab()
        self.toggle(page, True)
        page.names = {11: "R1"}
        page.action_vars = {25: Mock()}
        page.action_vars[25].get.return_value = "R1"
        self.ctx["button_changed"](page, 25)
        self.assertEqual(self.toggle(page, False)[25], g.DINPUT["r1"])

    def test_saved_steam_mode_restores_direct_only_buttons_after_restart(self):
        page = self.tab()
        self.toggle(page, True)
        with tempfile.TemporaryDirectory() as kit:
            g.save(kit, dict(page.collect(), direct_only=page.direct_only))
            saved = g.load(kit)
        next_page = self.tab()
        next_page.chosen = saved["buttons"]
        next_page.direct_only = saved["direct_only"]
        self.assertEqual(self.toggle(next_page, False), self.tab().chosen)

    def test_reset_forgets_unavailable_assignments(self):
        page = self.tab()
        self.toggle(page, True)
        self.ctx["reset_buttons"](page)
        self.assertEqual(self.toggle(page, False), {})


class BootFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ini = os.path.join(self.dir, "xiforever.ini")
        with open(self.ini, "w", encoding="utf-8", newline="") as f:
            f.write(BOOT.replace("\n", "\r\n"))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def read(self):
        with open(self.ini, "r", encoding="utf-8", newline="") as f:
            return f.read()

    def test_unmanaged_never_touches_the_file(self):
        changed, _ = g.apply(self.ini, {})
        self.assertFalse(changed)
        self.assertFalse(os.path.exists(self.ini + ".before-gamepad"))

    def test_managed_writes_only_its_keys(self):
        changed, saved = g.apply(self.ini, {"managed": True, "background": True})
        self.assertTrue(changed and saved["applied"])
        text = self.read()
        self.assertIn("\r\n", text)
        self.assertIn(f"padsin000 = {OURS}", text)
        self.assertIn("padmode000 = 1,1,0,0,1,1", text)
        self.assertIn("gamepad.allowbackground         = 1", text)
        before, after = BOOT.splitlines(), text.splitlines()
        self.assertEqual(len(before), len(after))
        diff = [b for b, a in zip(before, after) if b != a]
        self.assertEqual(sorted(l.split("=")[0].strip() for l in diff), ["gamepad.allowbackground", "padmode000", "padsin000"])
        self.assertTrue(os.path.exists(self.ini + ".before-gamepad"))

    def test_switching_off_gives_the_game_its_own_back(self):
        _, saved = g.apply(self.ini, {"managed": True})
        saved["managed"] = False
        changed, saved = g.apply(self.ini, saved)
        self.assertTrue(changed)
        self.assertFalse(saved["applied"])
        self.assertEqual(self.read().replace("\r\n", "\n"), BOOT)
        self.assertFalse(g.apply(self.ini, saved)[0])                    # and after that it is left alone

    def test_missing_keys_and_section_are_added(self):
        with open(self.ini, "w", encoding="utf-8") as f:
            f.write("[ffxi.registry]\n0001 = 1920\n\n[ashita.misc]\naddons = 1\n")
        g.apply(self.ini, {"managed": True})
        text = self.read()
        self.assertEqual(g.read_boot(self.ini), ("1,1,0,0,0,1", OURS))
        self.assertLess(text.index("padsin000"), text.index("[ashita.misc]"))
        self.assertIn("[ashita.input]", text)

    def test_json_round_trip(self):
        g.save(self.dir, {"managed": True, "type": "ps4", "buttons": {25: 13}})
        self.assertEqual(g.load(self.dir)["buttons"], {25: 13})
        self.assertEqual(g.load(os.path.join(self.dir, "nothing"))["managed"], False)


if __name__ == "__main__":
    unittest.main()
