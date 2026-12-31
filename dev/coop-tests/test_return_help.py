"""Exercise the co-op panel callbacks offline without initializing Tk or opening a world."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class ReturnHelp(unittest.TestCase):
    def setUp(self):
        script = Path(__file__).resolve().parents[2] / "launcher_coop_gui.py"
        source = ast.parse(script.read_text(encoding="utf8"))
        tab = next(node for node in source.body if isinstance(node, ast.ClassDef) and node.name == "CoopTab")
        names = {"show_guests", "picked_guest", "guest_controls", "return_help", "show_away_buttons", "may_close"}
        body = [node for node in tab.body if isinstance(node, ast.FunctionDef) and node.name in names]
        self.dialog = Mock()
        self.tk = Mock()
        scope = dict.fromkeys(("PANEL", "PANEL2", "BOLD", "BG", "FG", "DIM", "GOLD", "SMALL"), "")
        co = SimpleNamespace(can_take_back=lambda _: (True, "Out of reach."), same_handheld_site=lambda *_: False,
                             handheld_site=lambda _: "")
        scope.update(tk=self.tk, messagebox=self.dialog, when=lambda stamp: f"at {stamp}", co=co)
        exec(compile(ast.Module(body=body, type_ignores=[]), str(script), "exec"), scope)
        self.tab = type("Panel", (), {name: scope[name] for name in names if name in scope})()
        panel = self.tab
        panel.kit = ""
        panel.settings = {"open": True, "enabled": True}
        panel.guest_box, panel.guest_pick, panel.badge = Mock(), Mock(), Mock()
        panel.guest_box.winfo_children.return_value = []
        panel.guest_rows = [
            {"name": "Aster", "state": "left", "guest_id": "old", "online": False, "gkey": "private"},
            {"name": "Birch", "state": "active", "guest_id": "new", "online": False, "arrived": "today"},
        ]
        panel.guest_pick.get.return_value = "old"
        panel.send_btn, panel.kick_btn, panel.ban_btn = Mock(), Mock(), Mock()
        panel.host = SimpleNamespace(last_seen={"new": 7}, running=lambda: True)

    def test_selection_controls_send_home_and_moderation(self):
        self.tab.show_guests()
        buttons = [self.tab.send_btn, self.tab.kick_btn, self.tab.ban_btn]
        for button in buttons:
            button.configure.assert_called_with(state="disabled")
        self.tab.guest_pick.get.return_value = "new"
        self.tk.Radiobutton.call_args.kwargs["command"]()
        for button in buttons:
            button.configure.assert_called_with(state="normal")

    def test_row_help_uses_this_visits_latest_contact_only(self):
        self.tab.show_guests()
        command = self.tk.Button.call_args.kwargs["command"]
        command()
        message = self.dialog.showinfo.call_args.args[1]
        for phrase in ("Aster", "no requests", "COME HOME", "already playable", "Do not restore"):
            self.assertIn(phrase, message)
        for private in ("private", "at 7", "Birch"):
            self.assertNotIn(private, message)
        self.tab.host.last_seen["old"] = 42
        command()
        self.assertIn("at 42", self.dialog.showinfo.call_args.args[1])

    def test_stopped_service(self):
        self.tab.host = None
        self.tab.return_help("old")
        self.assertIn("not listening", self.dialog.showinfo.call_args.args[1])

    def test_close_distinguishes_pending_from_active_and_honors_cancel(self):
        self.dialog.askyesno.return_value = False
        self.assertFalse(self.tab.may_close())
        self.assertIn("Visitors are still here", self.dialog.askyesno.call_args.args[0])
        self.tab.guest_rows.pop()
        self.assertFalse(self.tab.may_close())
        self.assertIn("Return help", self.dialog.askyesno.call_args.args[1])
        self.dialog.askyesno.return_value = True
        self.assertTrue(self.tab.may_close())
        self.tab.guest_rows.clear()
        self.assertTrue(self.tab.may_close())
        self.assertEqual(self.dialog.askyesno.call_count, 3)

    def test_stale_button_cannot_act_on_another_trip(self):
        self.tab.show_guests()
        self.tab.guest_rows[0]["state"] = "locker"
        self.tk.Button.call_args.kwargs["command"]()
        self.dialog.showinfo.assert_not_called()

    def test_lost_contact_warns_before_using_checkpoint(self):
        tab = self.tab
        tab.away_buttons, tab.button = Mock(), Mock()
        tab.away_buttons.winfo_children.return_value = []
        tab.play_there, tab.come_home, tab.take_back, tab.load_file = Mock(), Mock(), Mock(), Mock()
        tab.picked_away = lambda: {"host": {"arrived": True, "unreachable_since": 5}}
        tab.show_away_buttons()
        text = self.tk.Label.call_args.kwargs["text"]
        self.assertIn("original host address", text)
        self.assertIn("TAKE BACK can lose progress", text)
        tab.take_back.assert_not_called()
        tab.come_home.assert_not_called()


if __name__ == "__main__":
    unittest.main()
