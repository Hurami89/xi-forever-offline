"""(2026-12-19) _require_restored_world_in_use - "is the database in use the world this restore built?", asked before
the folder of before is removed - excuses a missing table only when it is the server's game data that an update
dropped (v0.5.2's migrations dropped spell_list, mob_skills, abilities, job_points and more): it has a file in the
server's sql folder and is not a player table, or a tools/migrations file drops it. Every other table of the restored
world stays required: the player tables, XITrove's, and the tables of XIFO's own modules (squad_mate, ...).

No database: the database's answers are stood in for. Run: python test_trove_world_in_use.py"""
import json
import os
import shutil
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_trove as trove  # noqa: E402

RESTORE_ID = "20261219-140200-0123abcd"
GAME_DATA = ["spell_list", "mob_skills", "abilities", "item_basic"]        # (sql files of the server)
DROPPED = ["job_points", "job_point_gifts"]                                 # (no sql file any more: a migration drops them)
MODULES = ["squad_mate", "squad_job", "squad_unlock", "account_vars", "audit_gil", "guild_shop_state"]
PLAYER = ["accounts", "chars", "char_inventory", "char_vars"]


class WorldInUse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.mariadb = os.path.join(self.tmp, "mariadb")
        self.data = os.path.join(self.mariadb, "data")
        os.makedirs(self.data)
        self.server = os.path.join(self.tmp, "server")
        for folder in ("tools", "sql", os.path.join("tools", "migrations")):
            os.makedirs(os.path.join(self.server, folder), exist_ok=True)
        with open(os.path.join(self.server, "tools", "dbtool.py"), "w", encoding="utf-8") as handle:
            handle.write("player_data = [\n" + "".join(f'    "{n}.sql",\n' for n in PLAYER) + "]\n")
        for name in GAME_DATA + PLAYER:
            open(os.path.join(self.server, "sql", name + ".sql"), "w").close()
        with open(os.path.join(self.server, "tools", "migrations", "090_drop_job_points.py"), "w", encoding="utf-8") as handle:
            handle.write('def migrate(cur, db):\n    for table in ("job_points", "job_point_gifts"):\n'
                         '        cur.execute("DROP TABLE IF EXISTS `{}`;".format(table))\n')
        world = sorted(set(trove.ITEM_TABLES) | set(PLAYER) | set(trove.TABLES) | {trove.ADMIN_TABLE} | set(GAME_DATA)
                       | set(DROPPED) | set(MODULES))
        with open(os.path.join(self.data, trove.MARKER), "w", encoding="utf-8") as handle:
            json.dump({"id": RESTORE_ID, "new_epoch": [5, 6], "xitrove": "complete", "tables": world}, handle)
        self.cfg = {"mariadb_dir": self.mariadb, "db_name": "xiforever", "db_port": 3307, "server_dir": self.server}
        self.world = set(world)
        self.have = set(world)
        saved = {n: getattr(trove, n) for n in ("_port_open", "cli_runner", "_broken_tables", "epoch")}
        self.addCleanup(lambda: [setattr(trove, n, v) for n, v in saved.items()])
        trove._port_open = lambda port: True
        trove._broken_tables = lambda q, schema: []
        trove.epoch = lambda q: [5, 6]

        def runner(*a, **k):
            def q(sql, params=()):
                if "@@datadir" in sql:
                    return [(self.data,)]
                if "information_schema.tables" in sql:
                    return [(n,) for n in sorted(self.have)]
                return []
            return q
        trove.cli_runner = runner

    def check(self):
        trove._require_restored_world_in_use(self.cfg, RESTORE_ID, run=None)

    def test_the_whole_world_is_there(self):
        self.check()

    def test_game_data_an_update_dropped_is_excused(self):
        self.have -= set(GAME_DATA) | set(DROPPED)
        self.check()

    def test_a_module_player_or_xitrove_table_missing_is_still_refused(self):
        for gone in MODULES + PLAYER + ["warehouse_item", trove.ADMIN_TABLE]:
            self.have = self.world - {gone}
            with self.assertRaises(trove.TroveRefusal, msg=gone) as refused:
                self.check()
            self.assertIn("tables the restored world had are missing (" + gone, str(refused.exception))

    def test_without_the_server_folder_nothing_is_excused(self):
        self.cfg["server_dir"] = ""
        self.have.discard("spell_list")
        with self.assertRaises(trove.TroveRefusal):
            self.check()


if __name__ == "__main__":
    unittest.main()
