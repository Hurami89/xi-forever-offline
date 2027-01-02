"""Exercise PLAY's one-time bot switch with actual Lua output and an in-memory database."""
import ast
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_core as core


class BotHeadStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse((KIT / "launcher_gui.pyw").read_text(encoding="utf-8-sig"))
        app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
        cls.methods = {n.name: n for n in app.body if isinstance(n, ast.FunctionDef)}
        cls.request, = [n for n in cls.methods["launch"].body if isinstance(n, ast.If)
                        and "bots_head_start" in ast.unparse(n.test)]
        cls.sync = {}
        for method in ("launch", "cleanup"):
            block, = [n for n in ast.walk(cls.methods[method]) if isinstance(n, ast.If)
                      and any(isinstance(s, ast.Expr) and ast.unparse(s).startswith("self.check_bot_head_start(")
                              for s in n.body)]
            cls.sync[method] = compile(ast.Module([block], []), "launcher_gui.pyw", "exec")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("CREATE TABLE server_variables(name TEXT PRIMARY KEY, value INTEGER);"
                              "CREATE TABLE char_vars(varname TEXT, value INTEGER);")
        env = dict(HERE=self.root, core=core)
        methods = [n for name, n in self.methods.items() if name in ("save_play_choices", "check_bot_head_start")]
        exec(compile(ast.Module(methods, []), "launcher_gui.pyw", "exec"), env)
        self.app = type("App", (), {n.name: env[n.name] for n in methods})()
        self.app.say = Mock()
        self.choose()

    def choose(self, requested=True, done=False, **options):
        self.app.rates = dict(core.RATE_DEFAULTS, bots_head_start=requested, bots_head_start_done=done, **options)
        self.app.rates_tab = SimpleNamespace(head_start_done=done, bots_head_start=SimpleNamespace(get=lambda: requested))
        core.save_rates(self.root, self.app.rates)

    def launch(self):
        exec(self.sync["launch"], {"self": self.app, "conn": self.db})
        core.write_crowds_config(self.root, self.app.rates)
        exec(compile(ast.Module([self.request], []), "launcher_gui.pyw", "exec"), {"self": self.app})
        return (self.root / "modules/custom/lua/bots_config.lua").read_text()

    def assert_flags(self, requested, done):
        for rates in [self.app.rates, core.load_rates(self.root)]:
            self.assertEqual((rates["bots_head_start"], rates["bots_head_start_done"]), (requested, done))
        self.assertEqual(self.app.rates_tab.head_start_done, done)

    def test_failed_start_before_first_login_keeps_request_for_retry(self):
        self.assertIn("head_start = true", self.launch())
        self.assert_flags(True, False)
        self.assertIn("head_start = true", self.launch())
        self.assert_flags(True, False)

    def test_waiting_for_bots_or_growth_preserves_selection(self):
        for options in [dict(bots=False), dict(bots_roster=0), dict(bots_online=0), dict(bots_growth="off")]:
            with self.subTest(options=options):
                self.choose(**options)
                self.assertIn("head_start = true", self.launch())
                self.assert_flags(True, False)
                self.assertIn("wait", self.app.say.call_args[0][0])

    def test_armed_once_even_with_growth_off_and_later_restart(self):
        self.choose(bots_growth="off")
        self.launch()
        core.save_rates(self.root, {"map.EXP_RATE": 3}, merge=True)
        self.db.execute("INSERT INTO server_variables VALUES('[Bots]HeadStartArmed', 1)")
        self.app.procs = {"xi_map": Mock()}
        exec(self.sync["cleanup"], {"self": self.app, "conn_sb": self.db})
        self.assert_flags(False, True)
        self.assertEqual(core.load_rates(self.root)["map.EXP_RATE"], 3)
        self.app.rates["bots_growth"] = "realistic"
        self.assertIn("head_start = false", self.launch())
        self.assert_flags(False, True)

    def test_recover_missing_launcher_receipt_after_force_quit(self):
        self.db.execute("INSERT INTO server_variables VALUES('[Bots]HeadStartArmed', 1)")
        self.assertIn("head_start = false", self.launch())
        self.assert_flags(False, True)

    def test_earlier_failed_play_offers_switch_without_turning_it_on(self):
        self.choose(False, True)
        for _ in range(2):
            self.assertIn("head_start = false", self.launch())
            self.assert_flags(False, False)

    def test_previous_world_or_bot_evidence_keeps_switch_hidden(self):
        self.choose(False, True)
        for name in ["[Bots]HeadStartArmed", "[Bots]HeadStartAll", "[Bots]HeadStart"]:
            self.db.execute("INSERT INTO server_variables VALUES(?, 1)", (name,))
            self.assertIn("head_start = false", self.launch())
            self.assert_flags(False, True)
            self.db.execute("DELETE FROM server_variables")
        self.db.execute("INSERT INTO char_vars VALUES('[Bot]HeadStart', 1)")
        self.assertIn("head_start = false", self.launch())
        self.assert_flags(False, True)

    def test_database_or_settings_errors_never_reopen_or_consume(self):
        self.db.execute("DROP TABLE char_vars")
        self.choose(False, True)
        self.launch()
        self.assert_flags(False, True)
        self.choose()
        self.db.execute("INSERT INTO server_variables VALUES('[Bots]HeadStartArmed', 1)")
        with patch.object(core, "save_rates", side_effect=OSError("read only")):
            self.launch()
        self.assert_flags(True, False)
        self.db.execute("DROP TABLE server_variables")
        self.launch()
        self.assert_flags(True, False)

    def test_cancelled_rules_save_is_respected(self):
        self.app.rules_save_failed = True
        self.db.execute("INSERT INTO server_variables VALUES('[Bots]HeadStartArmed', 1)")
        self.launch()
        self.assert_flags(True, False)

    def test_unrequested_head_start_skips_database(self):
        self.choose(False, False)
        conn = Mock()
        self.app.check_bot_head_start(conn)
        conn.cursor.assert_not_called()
        self.assert_flags(False, False)

    def test_visiting_or_stopping_before_map_never_spends_a_request(self):
        self.app.pending_visit = object()
        self.app.procs = {"xi_connect": Mock()}
        self.db.execute("INSERT INTO server_variables VALUES('[Bots]HeadStartArmed', 1)")
        exec(self.sync["launch"], {"self": self.app, "conn": self.db})
        exec(self.sync["cleanup"], {"self": self.app, "conn_sb": self.db})
        self.assert_flags(True, False)


if __name__ == "__main__":
    unittest.main()
