"""PLAY from a player Rates tab, using Tcl variables without a Tk window, game, network or database."""
import ast
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_core as core
import launcher_widgets


class Widget:
    def __init__(self, *args, **kwargs):
        self.value = ""

    def get(self):
        return self.value

    def set(self, value):
        self.value = value

    def __getattr__(self, name):
        return lambda *args, **kw: None


class PlaySavedRules(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        interp = tk.Tcl()
        widgets = SimpleNamespace(**{kind: Widget for kind in (
            "Frame", "Button", "Checkbutton", "Label", "Canvas", "Combobox", "Scrollbar", "Spinbox")})
        widgets.StringVar = lambda **kw: tk.StringVar(interp, **kw)
        widgets.BooleanVar = lambda **kw: tk.BooleanVar(interp, **kw)
        src = KIT / "launcher_gui.pyw"
        classes = {c.name: c for c in ast.parse(src.read_text(encoding="utf-8-sig")).body
                   if isinstance(c, ast.ClassDef)}
        methods = [m for m in classes["App"].body if isinstance(m, ast.FunctionDef)
                   and m.name in ("start", "load_rules", "save_rules", "save_play_choices", "xitrove_gate")]
        tp = SimpleNamespace(chat_model=lambda _: "", SUGGESTED_MODELS=[], load_manifest=lambda _: [])
        env = dict(core=core, tk=widgets, ttk=widgets, tp=tp, HERE=self.root, os=os, IS_WINDOWS=False,
                   LOGS=self.root, messagebox=Mock(), threading=Mock(), UI_FONT="", BG="", FG="", PANEL="", GOLD="", DIM="")
        exec(compile(ast.Module(body=[classes["RatesTab"], *methods], type_ignores=[]), str(src), "exec"), env)
        self.tab = env["RatesTab"]
        self.app = type("App", (), {m.name: env[m.name] for m in methods})()
        self.app.__dict__.update(running=False, visit=None, coop_tab=None, cfg={}, game_too_old=lambda: False,
                                 say=Mock(), graphics_tab=None, pad_tab=None, ashita=None, play_btn=Mock(), stop_btn=Mock(),
                                 progress=Mock(), refresh_stage=Mock(), worker=Mock())

    def test_quiet_chests_and_trove_through_play_and_next_start(self):
        app = self.app
        tab = app.rates_tab = self.tab(None, app.load_rules(), player=True)
        tab.world_box.set(tab.world_names["quiet"])
        tab.fill_world()
        tab.preset.set("Era Classic")
        tab.fill_preset()
        tab.vars["map.EXP_RATE"].set("3")
        tab.vars["main.TREASURE_WAIT_MULTIPLIER"].set("0.25")
        for var in (tab.vars["main.BLUE_CASKET_ITEMS"], tab.vars["main.CASKET_SHOW_CODE"], tab.xitrove):
            switch = SimpleNamespace(variable=var, enabled=True, textual=isinstance(var, tk.StringVar),
                                     command=None, on=lambda: launcher_widgets.is_on(var.get()))
            launcher_widgets.Switch.toggle(switch)
        self.assertEqual(core.world_of(tab.collect()), "quiet")
        defaults = self.root / "settings/default"
        defaults.mkdir(parents=True)
        (defaults / "main.lua").write_text("BLUE_CASKET_ITEMS = 0,\nCASKET_SHOW_CODE = 0,\n"
                                           "TREASURE_WAIT_MULTIPLIER = 1.000,\nXITROVE_ENABLED = false,\n"
                                           "XITROVE_CAPACITY = 1000,\nXITROVE_SQUAD_BAGS = false,\n")
        (defaults / "map.lua").write_text("EXP_RATE = 1.000,\n")
        helpers = dict(launcher_gamefiles=SimpleNamespace(update_pending=lambda _: False),
                       launcher_hardcore_gui=SimpleNamespace(before_play=lambda app, rates: rates),
                       launcher_dlss5=SimpleNamespace(session_rates=lambda _, rates: (rates, {})),
                       launcher_charcards_gui=Mock(), launcher_trove=Mock(), launcher_percent=Mock())
        for allowed in (False, True):
            helpers["launcher_trove"].start_gate.return_value = dict(start=True, xitrove_ok=allowed)
            app.running = False
            with patch.dict(sys.modules, helpers):
                app.start()
                app.xitrove_gate(app.cfg)
            app.worker.assert_not_called()
            self.assertFalse(core.needs_ai(app.rates))
            with patch.object(core, "optional_item_jobs", return_value=None):
                core.apply_rates(self.root, dict(app.rates, xitrove_ok=app.xitrove_ok))
            main = (defaults.parent / "main.lua").read_text()
            for setting in ("BLUE_CASKET_ITEMS = 1,", "CASKET_SHOW_CODE = 1,", "TREASURE_WAIT_MULTIPLIER = 0.25,",
                            "XITROVE_ENABLED = " + str(allowed).lower() + ","):
                self.assertIn(setting, main)
            self.assertIn("EXP_RATE = 3", (defaults.parent / "map.lua").read_text())
            lua = self.root / "modules/custom/lua"
            self.assertIn("enabled = false", (lua / "bots_config.lua").read_text())
            self.assertIn("chat_ai = false", (lua / "crowds_config.lua").read_text())
            app.save_play_choices(port_window=True, bots_head_start_done=True)
            app.rates_tab = self.tab(None, app.load_rules(), player=True)
            after = app.rates_tab.collect()
            self.assertEqual(core.world_of(after), "quiet")
            self.assertTrue(after["xitrove"])
            self.assertTrue(after["port_window"])
            self.assertEqual(after["main.BLUE_CASKET_ITEMS"], 1)

    def test_custom_world_without_chat_does_not_request_an_ai_model(self):
        rates = dict(core.apply_world(core.RATE_DEFAULTS, "quiet"), crowds=True, crowds_chat_ai=True)
        self.assertFalse(core.needs_ai(rates))
        self.assertTrue(core.needs_ai(dict(rates, bots=True)))
        self.assertTrue(core.needs_ai(dict(rates, crowds_chat=True)))


if __name__ == "__main__":
    unittest.main()
