"""(2026-12-23) START WORLD and the most recent character's card beside PLAY: which character the card shows, the world
that waits without the game and takes it in, and the button's pictures in every look. No window, no database, no server.
    python dev/launcher-tests/test_start_world.py"""
import ast
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_charcards as cc  # noqa: E402
import launcher_core as core


def char(charid, slot, playtime, **more):
    return dict({"charid": charid, "slot": slot, "name": f"Char{charid}", "playtime": playtime, "race": 1, "face": 0, "mjob": 1,
                 "mlvl": 10, "sjob": 0, "slvl": 0, "nation": 0, "zone": 230, "hc": 0}, **more)


class Recent(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.kit = folder.name

    def test_nobody_yet(self):
        self.assertIsNone(cc.recent(self.kit, "me"))

    def test_most_hours_until_one_was_played(self):
        cc.save_cache(self.kit, "me", [char(1, 0, 50), char(2, 1, 900)])
        self.assertEqual(cc.recent(self.kit, "me")["charid"], 2)
        cc.save_recent(self.kit, "me", 1)
        self.assertEqual(cc.recent(self.kit, "ME")["charid"], 1)
        self.assertIsNone(cc.recent(self.kit, "other"))

    def test_deleted_or_fallen_is_never_shown(self):
        cc.save_cache(self.kit, "me", [char(1, 0, 50), char(2, 1, 900, perma=True, dead=1)])
        cc.save_recent(self.kit, "me", 2)
        self.assertEqual(cc.recent(self.kit, "me")["charid"], 1)
        cc.save_recent(self.kit, "me", 77)
        self.assertEqual(cc.recent(self.kit, "me")["charid"], 1)

    def test_play_time_tells_who_was_played(self):
        before = [char(1, 0, 50), char(2, 1, 900)]
        self.assertEqual(cc.just_played(before, [char(1, 0, 650), char(2, 1, 910)]), 1)
        self.assertIsNone(cc.just_played(before, before))
        self.assertIsNone(cc.just_played([], [char(3, 0, 5)]))

    def test_the_card_in_every_look(self):
        for look in cc.METALS:
            for hc in (0, 1, 2, 3, 4, 6):
                im = cc.render_recent(char(1, 0, 5, name="Longestnamehere", hc=hc, zone_name="The Boyahda Tree of Everything"), hc == 2, look)
                self.assertEqual((im.size, im.mode), (cc.RECENT_CARD, "RGBA"), look)


class Pictures(unittest.TestCase):
    def test_every_look_has_the_button(self):
        from PIL import Image
        press = os.path.join(KIT, "assets", "press")
        folders = [os.path.join(KIT, "assets", "ui")] + [os.path.join(press, n) for n in os.listdir(press) if n.endswith("-ui")]
        self.assertGreater(len(folders), 8)
        for folder in folders:
            for ending in ("", "_hover", "_off"):
                with Image.open(os.path.join(folder, "start_world" + ending + ".png")) as im:
                    self.assertEqual(im.size, (270, 72), folder)


def app_methods(*names):
    """The named methods of launcher_gui's App, taken out of the file (it needs Tk and Windows to be imported)."""
    with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
    found = [n for n in app.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(found) == len(names)

    class Cancelled(Exception):
        pass
    space = {"time": types.SimpleNamespace(sleep=lambda s: time.sleep(0.005)), "Cancelled": Cancelled, "IS_MAC": False}
    exec(compile(ast.Module(body=found, type_ignores=[]), "launcher_gui.pyw", "exec"), space)
    return space, Cancelled


class WaitingWorld(unittest.TestCase):
    def setUp(self):
        space, self.cancelled = app_methods("run_world_only", "enter_world")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        space.update(core=core, LOGS=folder.name)
        gui = types.ModuleType("launcher_charcards_gui")
        self.set_up, self.refreshed = [], []
        gui.before_start = lambda app: self.set_up.append(app.autologin_slot)
        gui.refresh_after_game = lambda app: self.refreshed.append(True)
        before = sys.modules.get("launcher_charcards_gui")
        sys.modules["launcher_charcards_gui"] = gui
        self.addCleanup(lambda: sys.modules.__setitem__("launcher_charcards_gui", before) if before else sys.modules.pop("launcher_charcards_gui"))
        test = self

        class App:
            procs = {}
            cfg, running, world_waiting, world_game, stopping = {"game_user": "me"}, True, False, False, False
            said, games, fail = [], 0, False
            q = types.SimpleNamespace(put=lambda item: None)
            say = lambda self, text: self.said.append(text)
            run_world_only, enter_world = space["run_world_only"], space["enter_world"]

            def check(self):
                if self.stopping:
                    raise test.cancelled()

            def start_game(self):
                test.assertFalse(self.world_waiting)
                self.games += 1
                if self.fail:
                    raise RuntimeError("no loader")
        self.app = App()
        self.app.said = []

    def run_world(self):
        def work():
            try:
                self.app.run_world_only()
            except self.cancelled:
                pass
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.until(lambda: self.app.world_waiting)
        return thread

    def until(self, what):
        end = time.time() + 3
        while not what():
            self.assertLess(time.time(), end, "waited too long")
            time.sleep(0.005)

    def test_in_and_out_and_in_again_then_stop(self):
        thread = self.run_world()
        for n in (1, 2):
            self.assertTrue(self.app.enter_world(3, "Hurami"))
            self.until(lambda: self.app.games == n and self.app.world_waiting)
        self.assertEqual((self.set_up, len(self.refreshed)), ([3, 3], 2))
        self.app.stopping = True
        thread.join(2)
        self.assertFalse(thread.is_alive() or self.app.world_waiting or self.app.world_only)
        self.assertFalse(self.app.enter_world(3))

    def test_a_game_that_does_not_start_leaves_the_world_up(self):
        self.run_world()
        self.app.fail = True
        self.app.enter_world()
        self.until(lambda: self.app.games == 1 and self.app.world_waiting)
        self.assertIn("still up", self.app.said[-1])
        self.app.stopping = True

    def test_an_exited_server_no_longer_leaves_a_world_waiting_for_play(self):
        self.app.procs = {"xi_map": types.SimpleNamespace(poll=lambda: 2)}
        with self.assertRaisesRegex(RuntimeError, "xi_map stopped unexpectedly"):
            self.app.run_world_only()
        self.assertFalse(self.app.world_waiting or self.app.world_only)
        self.assertFalse(self.app.games)


if __name__ == "__main__":
    unittest.main()
