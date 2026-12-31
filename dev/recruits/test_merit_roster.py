"""Merit dialog regressions. No window, account or game required."""
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_recruit_merits_gui as gui


class Roster(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE squad_body (body_charid INTEGER PRIMARY KEY, owner_charid, mate_id, set_aside);
        CREATE TABLE squad_mate (id INTEGER PRIMARY KEY, charid, slot);
        INSERT INTO squad_mate VALUES (7, 4, 2), (8, 4, 1);
        INSERT INTO squad_body VALUES (100, 4, 0, 1), (101, 4, 7, 0), (102, 4, 8, 0),
                                      (103, 4, 0, 0), (104, 5, 0, 1);
        """)
        d = self.d = SimpleNamespace(
            owner_id=4, squad_tab=SimpleNamespace(conn=db, mates=[7, 8]),
            mapped_bodies=set(), shown=None, recruit_id=None, card_id=None,
            server_dir=None, show_unused=Mock(), draw=Mock(), msg=Mock(), t={"GOLD": "gold", "FG": "white"})
        d.refresh = lambda **kw: gui.MeritsDialog.refresh(d, **kw)
        d.recruit = lambda: gui.MeritsDialog.recruit(d)
        # Two sheets with the same display name, an unrelated active mate,
        # an unlinked recruit, and a row outside the owner's mappings.
        def view(*_):
            return {"complete": True, "recruits": [
                {"id": i, "name": "Same" if i in (100, 101) else "Other"} for i in range(100, 105)]}
        mock = patch.object(gui.rm, "view", side_effect=view)
        mock.start()
        self.addCleanup(mock.stop)

    def ids(self):
        self.d.refresh()
        return [r["id"] for r in self.d.data["recruits"]]

    def test_reopened_window(self):
        self.assertEqual(self.ids(), [102, 101, 103, 104])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM squad_body").fetchone()[0], 5)

    def test_no_cards_on_open(self):
        self.d.squad_tab.mates = []
        self.assertNotIn(100, self.ids())

    def test_do_not_deduplicate_by_name(self):
        self.db.execute("UPDATE squad_body SET set_aside=0 WHERE body_charid=100")
        self.assertEqual(self.ids(), [102, 101, 100, 103, 104])

    def test_moved_card(self):
        self.d.card_id = 7
        self.ids()
        self.assertEqual(self.d.recruit_id, 101)
        self.db.execute("UPDATE squad_body SET set_aside=1 WHERE body_charid=101")
        self.db.execute("UPDATE squad_body SET set_aside=0, mate_id=7 WHERE body_charid=100")
        self.assertEqual(self.ids(), [102, 100, 103, 104])
        self.assertEqual(self.d.recruit_id, 100)

    def test_stale_click_on_unlinked_recruit(self):
        self.ids()
        self.d.recruit_id = 103
        self.db.execute("UPDATE squad_body SET set_aside=1 WHERE body_charid=103")
        with patch.object(gui.rm, "wish", return_value=(None, "queued")) as wish:
            gui.MeritsDialog.change(self.d, {"id": 64}, 1)
            wish.assert_not_called()
        self.assertIsNone(self.d.recruit())

    def test_legacy_world(self):
        self.db.execute("DROP TABLE squad_body")
        self.assertEqual(self.ids(), list(range(100, 105)))


if __name__ == "__main__":
    unittest.main()
