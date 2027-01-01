"""Start GM game with the world already running (2026-12-24, Dragus: "it doesnt do anything when I click Start GM game
... Started my character, now I cant start GM again"). The button's own code (App.start_gm in launcher_gui.pyw) is taken
out of the file as it stands and run with stand-ins for the window.
Run python -B dev/launcher-tests/test_start_gm_world_running.py."""
import ast
from functools import lru_cache
import os
import sys
import tempfile
import textwrap
import types
import unittest
from unittest.mock import Mock, patch

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_core


@lru_cache(None)
def start_gm_of(path, method="start_gm"):
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ClassDef) and node.name == "App":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method:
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
        self.feedback = []
        core = types.SimpleNamespace(is_running=lambda name: name in self.running_programs,
                                     load_config=lambda path: {})
        scope = {"core": core, "os": os, "HERE": folder.name,
                 "messagebox": types.SimpleNamespace(showinfo=lambda *a, **k: self.boxes.append(a))}
        exec(start_gm_of(os.path.join(KIT, "launcher_gui.pyw")), scope)
        exec(start_gm_of(os.path.join(KIT, "launcher_gui.pyw"), "gm_feedback"), scope)
        self.start_gm = scope["start_gm"]
        app = types.SimpleNamespace(cfg={"ashita_boot_gm": "xiforever_gm.ini"}, ashita=folder.name, running=True,
                                    launch_boot=None, stop_requested=False, world_confirmed=True, said=[], extra=[], started=[], tabs=[],
                                    updates_tab=types.SimpleNamespace(write=self.feedback.append))
        app.gm_feedback = types.MethodType(scope["gm_feedback"], app)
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

    def test_failed_start_is_visible_without_switching_tabs(self):
        self.running_programs = {"xiloader"}

        def fail(boot, log):
            raise OSError("unavailable")

        self.app.launch_extra = fail
        app = self.press()
        self.assertEqual(len(self.boxes), 1)
        self.assertIn("GM", self.boxes[0][1])
        self.assertIn("unavailable", app.said[0])
        self.assertEqual(self.feedback, app.said)
        self.assertNotIn("Starting the GM game", " ".join(app.said))
        self.assertFalse(app.started)

    def test_beside_the_game_in_ashita_as_before(self):
        self.running_programs = {"xiloader"}
        app = self.press()
        self.assertEqual(app.extra, [("xiforever_gm.ini", "ashita-gm.log")])
        self.assertEqual(app.said, ["Starting the GM game next to your other window..."])
        self.assertEqual(self.feedback, app.said)
        self.assertEqual(app.started, [])

    def test_loading_does_not_erase_the_main_cards_login(self):
        cards = Mock()
        with patch.dict(sys.modules, {"launcher_charcards_gui": cards}):
            self.app.world_confirmed = False
            self.running_programs = {"xiloader"}     # a different game is already open
            self.press()
            self.assertIn("local world", self.feedback[-1])
            self.app.world_confirmed = True
            self.running_programs.clear()
            self.press()
            self.assertIn("still starting", self.feedback[-1])
            cards.before_gm.assert_not_called()
            self.assertFalse(self.app.extra)

    def test_beside_the_game_in_vana_client(self):
        self.running_programs = {"vana-client"}
        app = self.press()
        self.assertEqual(app.extra, [("xiforever_gm.ini", "ashita-gm.log")])
        self.assertEqual(app.said, ["Starting the GM game next to your other window..."])

    def test_waiting_world_has_a_card_queued_for_the_next_worker_tick(self):
        import launcher_charcards as cards
        from pathlib import Path
        app = self.app
        script = Path(app.ashita, "scripts", "xiforever.txt")
        script.parent.mkdir()
        script.write_text("/load addons\n/addon load Port\n")
        app.scripts = types.SimpleNamespace(path=str(script))
        cards.set_autologin(script, 3)
        pending = script.read_bytes()
        app.world_waiting = app.world_game = True
        self.press()
        self.assertEqual(script.read_bytes(), pending)
        self.assertEqual(app.extra, [])
        self.assertIn("starting", self.feedback[-1])
        app.world_waiting = app.world_game = False
        self.running_programs = {"xiloader"}
        self.press()
        self.assertEqual(script.read_text(), "/load addons\n/addon load Port\n")
        self.assertEqual(len(app.extra), 1)

    def test_stop_in_progress_does_not_open_a_new_gm_client(self):
        self.app.stop_requested = True
        self.running_programs = {"vana-client"}
        self.press()
        self.assertEqual(self.app.extra, [])
        self.assertIn("stopping", self.feedback[-1])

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
                self.assertEqual(self.feedback[-1], app.said[-1])

    def test_with_the_world_off_it_starts_everything_as_before(self):
        self.app.running = False
        self.running_programs = {"xiloader", "vana-client"}          # (someone else's game: not this launcher's world)
        app = self.press()
        self.assertEqual(app.extra, [])
        self.assertEqual(app.started, ["xiforever_gm.ini"])
        self.assertEqual(app.tabs, [0])
        self.assertEqual(app.said, [])

    def test_only_the_gm_process_reports_an_early_failure(self):
        app = self.app
        for code, proton, stop, log, wanted in (
                (None, False, False, "ashita-gm.log", False),
                (0, False, False, "ashita-gm.log", False),
                (5, False, False, "ashita-gm.log", True),
                (9, True, False, "ashita-gm.log", True),
                (9, True, True, "ashita-gm.log", False),
                (5, False, False, "ashita2.log", False)):
            callbacks = []
            process = types.SimpleNamespace(poll=lambda: code)
            linux = types.SimpleNamespace(start_game=lambda *args: process, game_lang=lambda _: "US",
                                          apply_boot_lang=lambda *args: None) if proton else None
            app.after = lambda ms, fn: callbacks.append(fn)
            app.apply_game_lang = lambda boot: None
            app.apply_revamped = lambda: None
            app.logfiles = []
            app.said.clear()
            self.feedback.clear()
            app.stop_requested = stop
            scope = {"linux": linux, "LOGS": app.ashita, "HERE": app.ashita, "os": os,
                     "core": types.SimpleNamespace(NO_WINDOW=0, check_offline_boot=lambda *_: None,
                                                   ashita_attach_error=launcher_core.ashita_attach_error),
                     "subprocess": types.SimpleNamespace(Popen=lambda *args, **kw: process, STDOUT=None)}
            exec(start_gm_of(os.path.join(KIT, "launcher_gui.pyw"), "launch_extra"), scope)
            scope["launch_extra"](app, "gm.ini", log)
            for _ in range(15):
                if callbacks:
                    callbacks.pop(0)()
            app.logfiles[0].close()
            self.assertFalse(callbacks)
            self.assertEqual(bool(app.said), wanted)
            self.assertEqual(self.feedback, app.said)
            if wanted:
                self.assertIn("ashita-gm.log", app.said[0])
                self.assertIn(f"code {code}", app.said[0])

    def test_zero_exit_with_explicit_attach_failure_uses_only_the_current_gm_log(self):
        app = self.app
        callbacks = []
        app.after = lambda ms, fn: callbacks.append(fn)
        app.apply_game_lang = lambda boot: None
        app.apply_revamped = lambda: None
        app.logfiles = []
        def start(*args, stdout, **kwargs):
            stdout.write(b"[E] Injection failed --pass private\n")
            stdout.flush()
            return types.SimpleNamespace(poll=lambda: 0)
        scope = dict(linux=None, LOGS=app.ashita, os=os, core=launcher_core,
                     subprocess=types.SimpleNamespace(Popen=start, STDOUT=None))
        exec(start_gm_of(os.path.join(KIT, "launcher_gui.pyw"), "launch_extra"), scope)
        with patch.object(launcher_core, "check_offline_boot"):
            for _ in range(2):
                scope["launch_extra"](app, "gm.ini", "ashita-gm.log")
                self.addCleanup(app.logfiles[-1].close)
        for callback in callbacks:
            callback()
        self.assertEqual(len(self.feedback), 1)
        self.assertIn("ashita-gm.log", self.feedback[0])
        self.assertIn("could not attach", self.feedback[0])
        self.assertNotIn("private", self.feedback[0])

    def test_cancelled_or_failed_gm_preflight_leaves_next_play_on_the_main_profile(self):
        self.app.running = False
        self.app.autologin_slot = 4
        self.press()
        self.assertIsNone(self.app.launch_boot)
        self.assertIsNone(self.app.autologin_slot)

        def fail():
            raise RuntimeError("preflight")

        self.app.start = fail
        with self.assertRaisesRegex(RuntimeError, "preflight"):
            self.press()
        self.assertIsNone(self.app.launch_boot)

    def test_gm_boot_survives_until_worker_stops_before_client_launch(self):
        self.app.running = False
        self.app.start = lambda: setattr(self.app, "running", True)
        self.press()
        self.assertEqual(self.app.launch_boot, "xiforever_gm.ini")
        scope = {"Cancelled": KeyboardInterrupt}
        exec(start_gm_of(os.path.join(KIT, "launcher_gui.pyw"), "worker"), scope)
        self.app.launch = lambda: (_ for _ in ()).throw(KeyboardInterrupt())
        self.app.cleanup = lambda: None
        self.app.q = types.SimpleNamespace(put=lambda _: None)
        scope["worker"](self.app)
        self.assertIsNone(self.app.launch_boot)
        self.assertFalse(self.app.running)

    def test_not_set_up_is_still_said_in_a_box(self):
        self.app.cfg = {}
        app = self.press()
        self.assertEqual(len(self.boxes), 1)
        self.assertIn("not set up yet", self.boxes[0][1])
        self.assertEqual((app.extra, app.started, app.said), ([], [], []))

    def test_directory_is_not_a_gm_profile(self):
        self.app.cfg["ashita_boot_gm"] = "."
        self.running_programs = {"xiloader"}
        self.press()
        self.assertIn("not set up yet", self.boxes[0][1])
        self.assertFalse(self.app.extra)


if __name__ == "__main__":
    unittest.main()
