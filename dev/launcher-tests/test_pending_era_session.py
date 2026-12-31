"""Only a session of its own mode may apply a name-only entry of the waiting list."""
import ast
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import launcher_hardcore as hc


class PendingEra(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.server = self.root / "server"
        self.lua = self.server / "modules/custom/lua/hardcore_pending.lua"
        self.lua.parent.mkdir(parents=True)
        self.enterContext(patch.object(hc, "_SESSION", list(hc._SESSION)))
        hc.add_pending(self.root, None, "Aster", hc.ERA)
        hc.add_pending(self.root, None, "Bran", hc.ERA, plus=True)
        hc.add_pending(self.root, None, "Flint", 4, charid=42, rsquad=True)
        hc.add_pending(self.root, None, "Holly", 2)
        hc.add_pending(self.root, None, "Oldrand", 4)          # a Randomized entry without its character's id
        self.original = (self.root / "hardcore.json").read_bytes()

    def write(self, mode, hub=False):
        self.assertEqual([], hc.write_server_files(self.root, self.server, is_open=hub, session=mode))
        return self.lua.read_text(encoding="utf8")

    def test_normal_card_reusing_an_era_name(self):
        tree = ast.parse((KIT / "launcher_charcards_gui.py").read_text(encoding="utf-8-sig"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "begin_normal")
        scope = {}
        exec(compile(ast.Module([fn], type_ignores=[]), "launcher_charcards_gui.py", "exec"), scope)
        app = SimpleNamespace(running=False, hardcore_mode=hc.ERA, autologin_slot=1, say=lambda text: None)
        app.start = lambda: self.write(app.hardcore_mode)
        scope["begin_normal"](SimpleNamespace(app=app, choice={}, close=lambda: None))
        self.assertEqual(app.hardcore_mode, 0)
        self.assertNotIn("Aster", self.lua.read_text(encoding="utf8"))
        self.assertNotIn("Bran", self.lua.read_text(encoding="utf8"))
        self.assertEqual((self.root / "hardcore.json").read_bytes(), self.original)

    def test_matching_era_session_keeps_both_kinds(self):
        self.write(0)
        text = self.write(hc.ERA)
        self.assertIn("name = 'Aster', mode = 6 }", text)
        self.assertIn("name = 'Bran', mode = 6, plus = 1", text)

    def test_a_normal_session_takes_no_name_only_entry(self):
        for hub in (False, True):
            text = self.write(0, hub=hub)
            self.assertIn("name = 'Flint', mode = 4, rsquad = 1, charid = 42", text)      # known by its id: always
            for name in ("Aster", "Bran", "Holly", "Oldrand"):
                self.assertNotIn(name, text)

    def test_each_mode_gets_its_own_entries_only(self):
        steel, era, fate = self.write(2), self.write(hc.ERA), self.write(4)
        self.assertIn("name = 'Holly', mode = 2", steel)
        self.assertNotIn("Aster", steel)
        self.assertNotIn("Holly", era)
        self.assertIn("Oldrand", fate)
        self.assertNotIn("Holly", self.write(1))

    def test_an_always_on_world_without_a_play_takes_the_whole_list(self):
        hc._SESSION[:] = [None, False]
        text = self.write(None, hub=True)
        for name in ("Aster", "Bran", "Flint", "Holly", "Oldrand"):
            self.assertIn(name, text)
        self.assertNotIn("Holly", self.write(None))            # closed and no PLAY yet: as Normal

    def test_forgetting_a_name_reaches_the_running_server(self):
        self.assertIn("Holly", self.write(2))
        hc.forget_pending(self.root, ["holly"], self.server)
        self.assertNotIn("Holly", self.lua.read_text(encoding="utf8"))
        self.assertIn("session = 2", (self.lua.parent / "hardcore_world.lua").read_text(encoding="utf8"))

    def test_an_entry_that_can_no_longer_apply_is_dropped(self):
        class Cursor:
            """Aster is Era already, Holly has a level 5 job, Bran still waits; the others have no character."""
            ids = {"Aster": 1, "Holly": 2, "Bran": 3, "Flint": 42}

            def execute(self, sql, params=()):
                if "FROM chars" in sql:
                    self.rows = [(self.ids[params[0]],)] if params[0] in self.ids else []
                elif "char_vars" in sql:
                    self.rows = [(6,)] if params[0] == 1 else []
                elif sql.startswith("SHOW COLUMNS"):
                    self.rows = [("charid",), ("war",), ("mnk",)]
                else:
                    self.rows = [(1, 5 if params[0] == 2 else 1)]

            def fetchall(self):
                return self.rows

            def close(self):
                pass
        conn = SimpleNamespace(cursor=Cursor, rollback=lambda: None)
        self.assertEqual({"Aster", "Holly", "Oldrand"}, set(hc.prune_pending(self.root, conn)))
        self.assertEqual({"Bran", "Flint"}, {e["name"] for e in hc.settings(self.root)["pending"]})

    def test_menu_refresh_cannot_restore_a_hidden_era_reservation(self):
        self.write(3)
        self.assertNotIn("Bran", self.write(None))
        hc.add_pending(self.root, self.server, "Poppy", 3)
        self.assertIn("Poppy", self.lua.read_text(encoding="utf8"))
        self.assertNotIn("Aster", self.lua.read_text(encoding="utf8"))

    def test_era_request_during_normal_play_is_saved_for_the_restart(self):
        self.write(0)
        hc.add_pending(self.root, self.server, "Juniper", hc.ERA, plus=True)
        self.assertNotIn("Juniper", self.lua.read_text(encoding="utf8"))
        self.assertIn("name = 'Juniper', mode = 6, plus = 1", self.write(hc.ERA))

    def test_open_world_follows_its_play_too(self):
        self.assertNotIn("Aster", self.write(0, hub=True))
        self.assertIn("Aster", self.write(hc.ERA, hub=True))
        hc.add_pending(self.root, self.server, "Poppy", hc.ERA)
        self.assertIn("Poppy", self.lua.read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
