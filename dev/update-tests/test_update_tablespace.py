"""launcher_update: a damaged game-data table no longer blocks a server update, and an expired download link is retried
(2026-11-30, Unleashable). Run from the kit:  python dev/update-tests/test_update_tablespace.py"""
import os
import sys
import tempfile
import unittest
import urllib.error

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_update as up        # noqa: E402
import launcher_trove               # noqa: E402


def failing_dump(calls, fails, err):
    """(XITrove M3 integration) The save before an update is launcher_trove.dump_database. This stands in for it: the
    first `fails` calls fail the way it fails when mariadb-dump does ("The database could not be saved: " + what
    mariadb-dump said), later ones succeed."""
    def dump(cfg, path, **kw):
        calls.append("mariadb-dump")
        if sum(c == "mariadb-dump" for c in calls) <= fails:
            raise RuntimeError("The database could not be saved: " + err[-300:])
        return {"path": path}
    return dump

ERR = ("mariadb-dump.exe: Couldn't execute 'show create table `abilities_charges`': Got error 194 \"Tablespace is missing "
       "for a table\" from storage engine InnoDB (1030)")


class Result:
    def __init__(self, code, err=""):
        self.returncode, self.stderr, self.stdout = code, err, ""


class Tablespace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = os.path.join(self.tmp.name, "server")
        os.makedirs(os.path.join(self.server, "sql"))
        for t in ("abilities_charges", "chars"):
            open(os.path.join(self.server, "sql", t + ".sql"), "w").close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_game_table_is_named(self):
        self.assertEqual(up.broken_game_table(ERR, self.server), "abilities_charges")

    def test_player_table_is_never_dropped(self):
        self.assertIsNone(up.broken_game_table(ERR.replace("abilities_charges", "chars"), self.server))

    def test_unknown_table_or_other_error(self):
        self.assertIsNone(up.broken_game_table(ERR.replace("abilities_charges", "not_ours"), self.server))
        self.assertIsNone(up.broken_game_table("Access denied for user 'root'", self.server))

    # what Mokatu Galaxius saw: the update stopped every time on the PS2 door's table
    LOST = ("mariadb-dump.exe: Couldn't execute 'show create table `accounts_pol`': Table 'xiforever.accounts_pol' "
            "doesn't exist in engine (1932)")

    def test_a_table_the_engine_lost_is_named(self):
        self.assertEqual(up.broken_game_table(self.LOST.replace("accounts_pol", "abilities_charges"), self.server),
                         "abilities_charges")
        self.assertIsNone(up.broken_game_table(self.LOST.replace("accounts_pol", "chars"), self.server, home=True))

    def test_ps2_door_tables_only_at_home(self):
        for table in up.PS2_DOOR_TABLES:
            open(os.path.join(self.server, "sql", table + ".sql"), "w").close()
            for err in (self.LOST.replace("accounts_pol", table), ERR.replace("abilities_charges", table)):
                self.assertIsNone(up.broken_game_table(err, self.server))
                self.assertEqual(up.broken_game_table(err, self.server, home=True), table)

    def save(self):
        open(os.path.join(self.server, "sql", "accounts_pol.sql"), "w").close()
        data = os.path.join(self.tmp.name, "data")
        os.makedirs(os.path.join(data, "xidb"))
        left = os.path.join(data, "xidb", "accounts_pol.ibd")
        open(left, "w").close()
        calls, said = [], []

        def run(cmd, **kw):
            calls.append(" ".join(cmd) + " " + str(kw.get("input") or ""))
            result = Result(0)
            if "@@datadir" in calls[-1]:
                result.stdout = data + "\n"
            return result

        cfg = {"server_dir": self.server, "mariadb_dir": self.tmp.name, "db_user": "u", "db_pass": "p", "db_name": "xidb"}
        orig = launcher_trove.dump_database
        dumps = []
        launcher_trove.dump_database = failing_dump(dumps, 1, self.LOST)
        try:
            up._save_database_first(self.tmp.name, cfg, self.server, {"tag_name": "v9"}, said.append, run)
        finally:
            launcher_trove.dump_database = orig
        return calls, left, dumps

    def test_the_update_goes_on_and_the_old_file_is_kept_aside(self):
        calls, left, dumps = self.save()
        self.assertTrue(any("DROP TABLE IF EXISTS `accounts_pol`" in c for c in calls))
        self.assertEqual(len(dumps), 2)
        self.assertFalse(os.path.exists(left))
        self.assertEqual(len(os.listdir(os.path.join(self.tmp.name, "backups", "damaged-tables"))), 1)

    def test_an_always_on_world_keeps_its_ps2_tables(self):
        open(os.path.join(self.tmp.name, "world.json"), "w").close()
        with self.assertRaises(RuntimeError) as caught:
            self.save()
        self.assertIn("Could not save the database", str(caught.exception))
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "data", "xidb", "accounts_pol.ibd")))

    def test_update_drops_and_retries_the_dump(self):
        calls = []

        def run(cmd, **kw):
            text = " ".join(cmd)
            calls.append(text)
            if "mariadb-dump" in text:
                dumps = sum("mariadb-dump" in c for c in calls)
                return Result(1, ERR) if dumps == 1 else Result(0)
            return Result(0)

        cfg = {"server_dir": self.server, "mariadb_dir": self.tmp.name, "db_user": "u", "db_pass": "p", "db_name": "xidb"}
        stop = RuntimeError("stop after the save")
        orig = (up._download, up._unpack, launcher_trove.dump_database)
        up._download = lambda *a, **k: os.path.join(self.tmp.name, "x.zip")
        up._unpack = lambda *a, **k: (_ for _ in ()).throw(stop)
        launcher_trove.dump_database = failing_dump(calls, 1, ERR)
        said = []
        try:
            with self.assertRaises(RuntimeError) as caught:
                up.update_server(self.tmp.name, cfg, {"tag_name": "v9"}, None, log=said.append, run=run)
            self.assertIs(caught.exception, stop)                     # got past the save
        finally:
            up._download, up._unpack, launcher_trove.dump_database = orig
        self.assertTrue(any("DROP TABLE IF EXISTS `abilities_charges`" in c for c in calls))
        self.assertEqual(sum("mariadb-dump" in c for c in calls), 2)
        self.assertTrue(any("abilities_charges was damaged" in s for s in said))

    def test_a_player_table_still_stops_the_update(self):
        def run(cmd, **kw):
            return Result(1, ERR.replace("abilities_charges", "chars")) if "mariadb-dump" in " ".join(cmd) else Result(0)
        cfg = {"server_dir": self.server, "mariadb_dir": self.tmp.name, "db_user": "u", "db_pass": "p", "db_name": "xidb"}
        orig = (up._download, launcher_trove.dump_database)
        up._download = lambda *a, **k: os.path.join(self.tmp.name, "x.zip")
        calls = []
        launcher_trove.dump_database = failing_dump(calls, 99, ERR.replace("abilities_charges", "chars"))
        try:
            with self.assertRaises(RuntimeError) as caught:
                up.update_server(self.tmp.name, cfg, {"tag_name": "v9"}, None, log=lambda *_: None, run=run)
        finally:
            up._download, launcher_trove.dump_database = orig
        self.assertEqual(len(calls), 1)                               # (not tried again, and nothing was dropped)
        self.assertIn("Could not save the database", str(caught.exception))


class Retry(unittest.TestCase):
    def test_expired_link_is_retried(self):
        import launcher_thirdparty as tp
        tries = []

        def fake_stream(url, path, sha, **kw):
            tries.append(url)
            if len(tries) < 3:
                raise urllib.error.HTTPError(url, 410, "jwt:expired", {}, None)
            open(path, "wb").close()
            return "x"

        orig_stream, orig_sleep = tp.stream_to_file, up.time.sleep
        tp.stream_to_file, up.time.sleep = fake_stream, (lambda s: None)
        try:
            with tempfile.TemporaryDirectory() as kit:
                release = {"tag_name": "v9", "assets": [{"name": "xi-forever-offline-server-v9-win64.zip",
                                                         "browser_download_url": "https://example/x.zip"}]}
                said = []
                path = up._download(release, r"server-.*-win64\.zip$", kit, tp._get, said.append, "server")
                self.assertTrue(os.path.exists(path))
        finally:
            tp.stream_to_file, up.time.sleep = orig_stream, orig_sleep
        self.assertEqual(len(tries), 3)
        self.assertEqual(sum("trying again" in s for s in said), 2)

    def test_checksum_mismatch_is_not_retried(self):
        self.assertFalse(up._worth_retrying(RuntimeError("does not match its published checksum")))
        self.assertTrue(up._worth_retrying(urllib.error.HTTPError("u", 410, "jwt:expired", {}, None)))
        self.assertFalse(up._worth_retrying(urllib.error.HTTPError("u", 404, "Not Found", {}, None)))


if __name__ == "__main__":
    unittest.main()
