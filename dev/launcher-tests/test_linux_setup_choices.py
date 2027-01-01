"""Offline Deck wizard checks, no real installers, devices or processes."""
import ast
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_core as core
import launcher_setup as setup


class SetupChoices(unittest.TestCase):
    def test_arm64_notice_is_specific_to_linux(self):
        for linux, machine, expected in ((True, "aarch64", True), (True, "ARM64", True),
                                          (True, "x86_64", False), (False, "arm64", False)):
            with patch.object(setup, "IS_LINUX", linux), patch("platform.machine", return_value=machine):
                self.assertEqual("x86-64" in setup.linux_package_warning(), expected)

    def test_existing_deck_setup_does_not_replace_the_players_display_choices(self):
        src = KIT / "launcher_gui.pyw"
        wizard = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                      if isinstance(n, ast.ClassDef) and n.name == "SetupWizard")
        method = next(n for n in wizard.body if isinstance(n, ast.FunctionDef) and n.name == "start_install")
        thread = SimpleNamespace(Thread=lambda target, daemon: SimpleNamespace(start=target))
        for again in (None, {"existing": True}):
            with self.subTest(again=again):
                linux = Mock()
                env = dict(core=core, HERE="kit", linux=linux, threading=thread, os=os)
                exec(compile(ast.Module([method], []), str(src), "exec"), env)
                wizard = Mock(deck=True, again=again, extras={})
                wizard.setup.run_setup.return_value = {"ashita_dir": "ashita"}
                env["start_install"](wizard)
                wizard.q.put.assert_called_with(("done", None))
                linux.install_desktop_entry.assert_called_once_with("kit")
                if again:
                    linux.deck_defaults.assert_not_called()
                else:
                    linux.deck_defaults.assert_called_once_with(
                        "kit", os.path.join("ashita", "config", "boot", core.DEFAULT_BOOT))


if __name__ == "__main__":
    unittest.main()
