"""Only plan the SQL import. Never connect to MariaDB or run a SQL file."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_setup as setup
import launcher_update as up


class ProtectedTables(unittest.TestCase):
    players = {"accounts_pol", "chars_pol", "conflict_entries", "conflict_instances"}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "sql").mkdir()
        for table in self.players | {"item_basic", "accounts", "world_player_data"}:
            (self.root / "sql" / (table + ".sql")).touch()

    def plan(self, existing):
        cfg = {"mariadb_dir": "unused", "db_user": "xi", "db_name": "mock", "db_pass": ""}
        with mock.patch.object(setup, "sql", return_value="\n".join(existing)), \
             mock.patch.object(setup, "import_sql") as importer:
            up.update_database(cfg, str(self.root), log=lambda _: None)
            return {Path(f).stem for f in importer.call_args.args[3]}

    def test_missing_dbtool_preserves_all_existing_player_tables(self):
        self.assertEqual(self.plan(self.players | {"accounts", "item_basic"}), {"item_basic", "world_player_data"})
        for name in self.players:
            self.assertIsNone(up.broken_game_table(f"table `{name}` Tablespace is missing", self.root))

    def test_incomplete_server_list_and_new_server_fields(self):
        (self.root / "tools").mkdir()
        (self.root / "tools" / "dbtool.py").write_text('player_data = ["world_player_data.sql"]')
        self.assertEqual(self.plan(self.players | {"accounts", "world_player_data"}), {"item_basic"})

    def test_still_creates_new_tables(self):
        self.assertEqual(self.plan({"accounts"}), self.players | {"item_basic", "world_player_data"})


if __name__ == "__main__":
    unittest.main()
