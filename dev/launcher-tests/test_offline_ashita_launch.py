"""Exercise the launcher methods with temporary profiles, synthetic Ashita logs and fake children."""
import ast
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_core as core


class OfflineAshita(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = KIT / "launcher_gui.pyw"
        app = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                   if isinstance(n, ast.ClassDef) and n.name == "App")
        names = {"launch_ashita", "launch_ashita_linux", "explain_quick_close", "start_second", "launch_extra"}
        methods = [n for n in app.body if isinstance(n, ast.FunctionDef) and n.name in names]
        cls.code = compile(ast.Module(methods, []), str(src), "exec")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "Ashita-cli.exe").touch()
        self.ini = self.root / "config" / "boot" / core.DEFAULT_BOOT
        self.ini.parent.mkdir(parents=True)
        self.log = self.root / "logs" / "12_24_2026 20.39.40.txt"
        self.log.parent.mkdir()
        self.failure = ("20:39:40.756 | ERROR | newIDirect3D8::CreateDevice | "
                        "Device creation failed with error: 8876086A\n")
        self.said = []
        self.spawn = Mock()
        self.box = Mock()
        self.ctx = dict(HERE=folder.name, LOGS=folder.name, os=os, core=core, linux=None,
                        messagebox=SimpleNamespace(showinfo=self.box),
                        time=SimpleNamespace(time=lambda: 1000, sleep=self.fail),
                        subprocess=SimpleNamespace(Popen=self.spawn, STDOUT=None), IS_MAC=False, WINE_NAME="Proton")
        exec(self.code, self.ctx)
        self.app = SimpleNamespace(cfg={}, ashita=folder.name, graphics_tab=None, logfiles=[], say=self.said.append,
                                   check=lambda: None, apply_gamepad=lambda: None, apply_revamped=lambda: None,
                                   apply_game_lang=lambda _: None, check_pol=lambda: None, start_vanacore=lambda _: False,
                                   log_setup=lambda _: None,             # (2027-01-02) PLAY lists the add-ons since 29 Dec
                                   stop_requested=False, running=True, loader_started=lambda: False)
        self.addCleanup(lambda: [f.close() for f in self.app.logfiles])
        loader = patch.object(core, "sync_loader", return_value=False)
        loader.start()
        self.addCleanup(loader.stop)

    def profile(self, target):
        self.ini.write_text("[Ashita.Boot]\ncommand = --pass DUMMY\n  FILE = " + target +
                            " ; example\n[other]\nfile = pol.exe\n", encoding="utf-8-sig")

    def test_retail_profile_and_missing_file_stop_before_windows_cli(self):
        with self.assertRaisesRegex(RuntimeError, "missing"):
            self.ctx["launch_ashita"](self.app)
        for target in ("POL.exe", r'"D:\\My Game\\PlayOnlineViewer\\Pol.exe"', "C:/PlayOnlineViewer/polboot.exe",
                       r".\pol.exe", r"C:\PlayOnlineViewer\.\pol.exe"):
            self.profile(target)
            before = self.ini.read_bytes()
            with self.assertRaisesRegex(RuntimeError, "PlayOnline") as err:
                self.ctx["launch_ashita"](self.app)
            self.assertNotIn("DUMMY", str(err.exception))
            self.assertEqual(before, self.ini.read_bytes())
        self.spawn.assert_not_called()

    def test_incomplete_profiles_stop_before_windows_cli(self):
        for contents in ("", "[ashita.boot]\nfile = \n", "[other]\nfile = xiloader.exe\n",
                         '[ashita.boot]\nfile = "" ; example\ncommand = --pass DUMMY\n'):
            self.ini.write_text(contents, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "no boot target") as err:
                self.ctx["launch_ashita"](self.app)
            self.assertNotIn("DUMMY", str(err.exception))
        self.spawn.assert_not_called()

    def test_offline_and_custom_loaders_reach_cli_and_get_timeout_guidance(self):
        for target in (r".\\bootloader\\xiloader.exe", r".\bootloader\pol.exe", "other.exe"):
            self.profile(target)
            with self.assertRaisesRegex(RuntimeError, "close it without signing in"):
                self.ctx["launch_ashita"](self.app)
            self.assertEqual(self.spawn.call_args.args[0][-1], core.DEFAULT_BOOT)
        self.assertEqual(self.spawn.call_count, 3)

    def test_extra_window_reports_retail_profile_without_opening_it(self):
        self.profile("pol.exe")
        self.app.cfg["ashita_boot2"] = core.DEFAULT_BOOT
        self.app.ensure_second_account = lambda: None
        self.app.launch_extra = lambda *args: self.ctx["launch_extra"](self.app, *args)
        with patch.dict(sys.modules, {"launcher_second_window": None, "setup_dualbox": None}), \
             patch.object(core, "is_running", return_value=True), patch.object(core, "count_running", return_value=1):
            self.ctx["start_second"](self.app)
        self.spawn.assert_not_called()
        self.assertIn("PlayOnline", self.box.call_args.args[1])

    def test_device_error_only_from_current_log_and_last_attempt(self):
        self.log.write_text(self.failure * 12, encoding="utf-8")
        stamp = self.log.stat().st_mtime
        self.assertIn("Borderless", core.ashita_start_error(self.root, stamp))
        self.assertFalse(core.ashita_start_error(self.root, stamp + 1))
        for text in (self.failure.replace("CreateDevice", "Other"), self.failure.replace("8876086A", "8876086B"),
                     self.failure + "INFO | newIDirect3D8::CreateDevice | Device created successfully.\n"):
            self.log.write_text(text, encoding="utf-8")
            self.assertFalse(core.ashita_start_error(self.root, 1000))

    def test_retail_targets_with_ashita_notes_are_rejected(self):
        for target in ('"C:/PlayOnlineViewer/pol.exe" # retail', "pol.exe#note",
                       r".\PlayOnlineViewer\polboot.exe. ", "'pol.exe' ; note", "polboot"):
            self.profile(target)
            with self.assertRaisesRegex(RuntimeError, "PlayOnline") as err:
                core.check_offline_boot(self.root, core.DEFAULT_BOOT)
            self.assertNotIn("DUMMY", str(err.exception))
        self.profile('"C:/client #1/bootloader/pol.exe" # offline')
        core.check_offline_boot(self.root, core.DEFAULT_BOOT)

    def test_proton_checks_primary_and_extra_target_before_launch(self):
        self.ctx["linux"] = client = Mock()
        self.app.fix_shot_dir = Mock()
        self.profile("PlayOnlineViewer/pol.exe # stale")
        original = self.ini.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "PlayOnline"):
            self.ctx["launch_ashita_linux"](self.app)
        with self.assertRaisesRegex(RuntimeError, "PlayOnline"):
            self.ctx["launch_extra"](self.app, self.ini.name, "extra.log")
        client.start_game.assert_not_called()
        client.apply_boot_lang.assert_not_called()
        self.app.fix_shot_dir.assert_not_called()
        self.assertEqual(self.ini.read_bytes(), original)

    def test_proton_exit_timeout_and_quick_close_prefer_current_display_error(self):
        self.profile("xiloader.exe")

        def start(*args):
            self.log.write_text("DUMMY\n" + self.failure * 12, encoding="utf-8")
            return child

        self.ctx["linux"] = SimpleNamespace(apply_boot_lang=lambda *_: "US", game_lang=lambda _: "US",
                                            start_game=start, game_running=lambda _: False)
        self.app.explain_quick_close = lambda *a, **kw: self.ctx["explain_quick_close"](self.app, *a, **kw)
        with patch.object(core, "loader_log_since") as loader, patch.object(core, "is_running") as running:
            running.return_value = False
            for code in (1, None):
                child = SimpleNamespace(poll=lambda: code)
                self.app.cfg["game_start_seconds"] = -1 if code is None else 300
                with self.assertRaisesRegex(RuntimeError, "8876086A"):
                    self.ctx["launch_ashita_linux"](self.app)
            running.return_value = True
            self.ctx["launch_ashita_linux"](self.app)
            self.assertIn("8876086A", self.said[-1])
            self.assertNotIn("DUMMY", self.said[-1])
            loader.assert_not_called()
            self.assertNotIn("linux_sandbox", self.app.cfg)


if __name__ == "__main__":
    unittest.main()
