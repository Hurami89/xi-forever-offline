"""Start GM game with the world already running (2026-12-24, Dragus: "it doesnt do anything when I click Start GM game
... Started my character, now I cant start GM again"). The button's own code (App.start_gm in launcher_gui.pyw) is taken
out of the file as it stands and run with stand-ins for the window.
Run python -B dev/launcher-tests/test_start_gm_world_running.py."""
import ast
import os
import sys
import tempfile
import textwrap
import types
import unittest

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def start_gm_of(path):
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ClassDef) and node.name == "App":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "start_gm":
                    return textwrap.dedent(ast.get_source_segment(source, item))
    raise AssertionError("App.start_gm not found")


class StartGm(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.makedirs(os.path.join(folder.name, "config", "boot"))
        with open(os.path.join(folder.name, "config", "boot", "xiforever_gm.ini"), "w") as handle:
            handle.write("[ashita.boot]")
        self.running_programs = set()
        self.boxes = []
        core = types.SimpleNamespace(is_running=lambda name: name in self.running_programs,
                                     load_config=lambda path: {})
        scope = {"core": core, "os": os, "HERE": folder.name,
                 "messagebox": types.SimpleNamespace(showinfo=lambda *a, **k: self.boxes.append(a))}
        exec(start_gm_of(os.path.join(KIT, "launcher_gui.pyw")), scope)
        self.start_gm = scope["start_gm"]
        app = types.SimpleNamespace(cfg={"ashita_boot_gm": "xiforever_gm.ini"}, ashita=folder.name, running=True,
                                    launch_boot=None, said=[], extra=[], started=[], tabs=[])
        app.gm_graphics = lambda boot: None
        app.fix_shot_dir = lambda boot: None
        app.launch_extra = lambda boot, log: app.extra.append((boot, log))
        app.say = app.said.append
        app.select_tab = app.tabs.append
        app.start = lambda: app.started.append(app.launch_boot)
        self.app = app

    def press(self):
        self.start_gm(self.app)
        return self.app

    def test_beside_the_game_in_ashita_as_before(self):
        self.running_programs = {"xiloader"}
        app = self.press()
        self.assertEqual(app.extra, [("xiforever_gm.ini", "ashita-gm.log")])
        self.assertEqual(app.said, ["Starting the GM game next to your other window..."])
        self.assertEqual(app.started, [])

    def test_beside_the_game_in_vana_client(self):
        self.running_programs = {"vana-client"}
        app = self.press()
        self.assertEqual(app.extra, [("xiforever_gm.ini", "ashita-gm.log")])
        self.assertEqual(app.said, ["Starting the GM game next to your other window..."])

    def test_into_a_world_left_waiting_by_start_world(self):
        self.app.world_waiting = True
        app = self.press()
        self.assertEqual(app.extra, [("xiforever_gm.ini", "ashita-gm.log")])
        self.assertEqual(app.said, ["Starting the GM game in your waiting world..."])
        self.assertEqual(app.started, [])

    def test_a_world_that_is_still_starting_says_so(self):
        for waiting in (False, None):
            with self.subTest(world_waiting=waiting):
                self.app.said.clear()
                if waiting is None:
                    self.app.__dict__.pop("world_waiting", None)       # (a launcher from before START WORLD)
                else:
                    self.app.world_waiting = waiting
                app = self.press()
                self.assertEqual(app.extra, [])
                self.assertEqual(app.started, [])
                self.assertEqual(app.said, ["Your world is still starting. Press Start GM game again when your game is open."])

    def test_with_the_world_off_it_starts_everything_as_before(self):
        self.app.running = False
        self.running_programs = {"xiloader", "vana-client"}          # (someone else's game: not this launcher's world)
        app = self.press()
        self.assertEqual(app.extra, [])
        self.assertEqual(app.started, ["xiforever_gm.ini"])
        self.assertEqual(app.tabs, [0])
        self.assertEqual(app.said, [])

    def test_not_set_up_is_still_said_in_a_box(self):
        self.app.cfg = {}
        app = self.press()
        self.assertEqual(len(self.boxes), 1)
        self.assertIn("not set up yet", self.boxes[0][1])
        self.assertEqual((app.extra, app.started, app.said), ([], [], []))


if __name__ == "__main__":
    unittest.main()
