"""Start the world over, made safe (2026-12-20, Discord "Server Crashing after World Reset": the launcher was closed while
the new world's tables were loading; the database stayed half made, the next PLAY ended in "Table 'xiforever.zone_settings'
doesn't exist", and none of the start-over's lines were in launcher.log).
  - a load that fails puts the world before back by itself (the kit's copy, or XITrove's restore of its backup);
  - a note in backups\\world says while the database is empty that a start-over is under way, and where the old world is;
  - PLAY stops a world without its game tables with what happened and the steps to get the old world back;
  - the launcher does not close while the world is being started over, and every line of it goes to launcher.log;
  - XITrove's history check works on such a half-made database (no server_variables), so it can be started over again."""
import gzip
import os
import sys
import tempfile
import unittest

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, HERE)
import launcher_world_keep as wk  # noqa: E402
import launcher_trove             # noqa: E402


class Result:
    def __init__(self, code=0, err="", out=""):
        self.returncode, self.stderr, self.stdout = code, err, out


def text_of(cmd):
    return " ".join(map(str, cmd))


class StartOver(unittest.TestCase):
    def setUp(self):
        self.kit = tempfile.mkdtemp()
        self.server = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.server, "sql"))
        for n in ("accounts.sql", "chars.sql", "zone_settings.sql", "triggers.sql"):
            open(os.path.join(self.server, "sql", n), "w").write("-- x")
        self.mdb = tempfile.mkdtemp()
        open(os.path.join(self.mdb, "xiforever-db.json"), "w").write('{"root": "R", "xi": "P"}')
        self.cfg = {"mariadb_dir": self.mdb, "db_port": 3307, "db_name": "xiforever", "db_user": "xi", "db_pass": "P"}
        self.calls, self.said, self.fail = [], [], set()
        self.mark_at_drop = None
        self.patch(launcher_trove, "require_no_history", lambda *a, **k: None)   # a world that never used XITrove

    def patch(self, module, name, value):
        old = getattr(module, name)
        setattr(module, name, value)
        self.addCleanup(setattr, module, name, old)

    def run_stub(self, cmd, **kw):
        self.calls.append(cmd)
        text = text_of(cmd)
        for part in cmd:
            if str(part).startswith("--result-file="):
                open(part.split("=", 1)[1], "w").write("REPLACE INTO accounts VALUES (1);\n-- Dump completed on now\n")
        if "DROP DATABASE" in text and self.mark_at_drop is None:
            self.mark_at_drop = wk.unfinished_start_over(self.kit)
        for word in self.fail:
            if word in text:
                return Result(1, f"ERROR 2013 (HY000): Lost connection to server during query ({word})")
        return Result()

    def backup(self, cfg, kit, kind, log, run):
        """A whole copy, as backup_now makes one (check_backup reads it before it is put back)."""
        os.makedirs(wk.backup_folder(kit), exist_ok=True)
        path = os.path.join(wk.backup_folder(kit), "db-before-erase-20261220-234900.sql.gz")
        with gzip.open(path, "wb") as out:
            out.write(b"CREATE TABLE `chars` (x int);\n-- Dump completed on 2026-12-20\n")
        return path

    def erase(self):
        return wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.run_stub, backup=self.backup)

    # ----- the kit's own copy (a world that never used XITrove) -----
    def test_note_while_empty_and_gone_when_done(self):
        copy = self.erase()
        self.assertIsNotNone(self.mark_at_drop, "the note is written before the database is emptied")
        self.assertEqual(self.mark_at_drop["copy"], os.path.abspath(copy))
        self.assertFalse(self.mark_at_drop["xitrove"])
        self.assertIsNone(wk.unfinished_start_over(self.kit), "and removed when the new world is complete")

    def test_failed_load_puts_the_old_world_back(self):
        self.fail = {"zone_settings.sql"}
        with self.assertRaises(wk.KeepError) as caught:
            self.erase()
        said = str(caught.exception)
        self.assertIn("Starting over stopped part way", said)
        self.assertIn("Your old world was put back as it was", said)
        texts = [text_of(c) for c in self.calls]
        failed = max(i for i, t in enumerate(texts) if "zone_settings.sql" in t)
        after = texts[failed + 1:]
        self.assertTrue(any("DROP DATABASE IF EXISTS `xiforever`" in t for t in after), "emptied again for the copy")
        self.assertTrue(any("SOURCE" in t and "restore-" in t for t in after), "the copy loaded")
        self.assertIsNone(wk.unfinished_start_over(self.kit), "nothing is left unfinished")
        self.assertTrue(any("Putting your old world back" in line for line in self.said))

    def test_failed_load_and_failed_put_back_say_how(self):
        self.fail = {"zone_settings.sql", "restore-"}
        with self.assertRaises(wk.KeepError) as caught:
            self.erase()
        said = str(caught.exception)
        self.assertIn("could not be put back by itself", said)
        self.assertIn("db-before-erase-20261220-234900.sql.gz", said)
        self.assertIn("launcher_world.py restore", said)
        mark = wk.unfinished_start_over(self.kit)
        self.assertTrue(mark and mark["copy"].endswith("db-before-erase-20261220-234900.sql.gz"), "the note stays for PLAY")

    def earlier_note(self, **more):
        """A note left by a start-over the launcher's closing cut short, with the logins it saved."""
        os.makedirs(wk.backup_folder(self.kit), exist_ok=True)
        earlier = os.path.join(wk.backup_folder(self.kit), "erase-accounts-20261220-235000-1234.sql")
        with open(earlier, "w") as handle:
            handle.write("REPLACE INTO accounts VALUES (1000);\n-- Dump completed on then\n")
        note = {"started": "2026-12-20 23:50:00", "copy": os.path.join(self.kit, "backups", "db-before-erase-20261220-234936.sql"),
                "xitrove": True, "accounts": [earlier], "token": 7, **more}
        wk._write_json(wk.start_over_mark(self.kit), note)
        return note, earlier

    def test_logins_of_a_start_over_that_was_cut_short(self):
        note, earlier = self.earlier_note()
        stray = os.path.join(wk.backup_folder(self.kit), "erase-accounts-20261219-010101-99.sql")   # (an older launcher's)
        open(stray, "w").close()
        self.erase()
        texts = [text_of(c) for c in self.calls]
        loads = [i for i, t in enumerate(texts) if "SOURCE" in t and "erase-accounts-" in t]
        self.assertEqual(len(loads), 2)
        self.assertIn(earlier.replace(os.sep, "/"), texts[loads[0]], "the earlier logins first")
        self.assertNotIn("1234", texts[loads[1]], "this world's own logins last: they win")
        self.assertFalse(os.path.exists(earlier), "the file goes when the new world is complete")
        self.assertFalse(os.path.exists(stray), "and the ones nobody names")
        self.assertIsNone(wk.unfinished_start_over(self.kit))

    def test_rerun_keeps_naming_the_real_old_world(self):
        note, earlier = self.earlier_note()
        self.erase()
        self.assertEqual(self.mark_at_drop["copy"], note["copy"], "the old world, not this run's copy of a half-made one")
        self.assertTrue(self.mark_at_drop["xitrove"])
        self.assertEqual(self.mark_at_drop["started"], note["started"])
        self.assertTrue(self.mark_at_drop["this_copy"].endswith("db-before-erase-20261220-234900.sql.gz"))

    def test_rerun_that_fails_puts_back_the_half_made_world_and_its_note(self):
        note, earlier = self.earlier_note()
        self.fail = {"zone_settings.sql"}
        with self.assertRaises(wk.KeepError) as caught:
            self.erase()
        self.assertIn("db-before-erase-20261220-234936.sql", str(caught.exception))
        self.assertIn("still half made", str(caught.exception))
        self.assertEqual(wk.unfinished_start_over(self.kit), note, "the note of the earlier start-over again")
        self.assertTrue(os.path.isfile(earlier))
        self.assertFalse([n for n in os.listdir(wk.backup_folder(self.kit)) if n.startswith("erase-accounts-") and "1234" not in n])

    def no_accounts_table(self):
        real = self.run_stub

        def run(cmd, **kw):
            if any(str(p).startswith("--result-file=") for p in cmd):
                self.calls.append(cmd)
                return Result(2, "Table 'xiforever.accounts' doesn't exist")
            return real(cmd, **kw)
        return run

    def test_no_logins_saved_means_nothing_erased(self):
        with self.assertRaises(wk.KeepError) as caught:
            wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.no_accounts_table(), backup=self.backup)
        self.assertIn("Your logins could not be saved, so nothing was erased", str(caught.exception))
        self.assertFalse([c for c in self.calls if "DROP DATABASE" in text_of(c)])

    def test_rerun_without_an_accounts_table_takes_the_saved_logins(self):
        # (cut short before accounts.sql: this world has no logins to save, the note's file has them)
        note, earlier = self.earlier_note()
        wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.no_accounts_table(), backup=self.backup)
        loads = [text_of(c) for c in self.calls if "SOURCE" in text_of(c) and "erase-accounts-" in text_of(c)]
        self.assertEqual(len(loads), 1)
        self.assertIn(earlier.replace(os.sep, "/"), loads[0])
        self.assertEqual(self.mark_at_drop["accounts"], [os.path.abspath(earlier)])
        self.assertIsNone(wk.unfinished_start_over(self.kit))

    def test_any_failure_puts_back(self):
        import subprocess
        real = self.run_stub

        def run(cmd, **kw):
            if "chars.sql" in text_of(cmd):
                raise subprocess.TimeoutExpired(cmd, 600)
            return real(cmd, **kw)
        with self.assertRaises(wk.KeepError) as caught:
            wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=run, backup=self.backup)
        self.assertIn("Your old world was put back as it was", str(caught.exception))

    def test_proof_written_last(self):
        self.erase()
        texts = [text_of(c) for c in self.calls]
        self.assertIn(wk.WORLD_DONE, texts[-1])
        self.assertIn(str(self.mark_at_drop["token"]), texts[-1])

    def test_logins_kept_while_the_note_names_them(self):
        self.fail = {"zone_settings.sql", "restore-"}
        with self.assertRaises(wk.KeepError):
            self.erase()
        mark = wk.unfinished_start_over(self.kit)
        self.assertTrue(all(os.path.isfile(p) for p in mark["accounts"]), "the next start-over can still put the logins back")

    # ----- a world with XITrove history: XITrove's own backup and restore -----
    def test_xitrove_failed_load_uses_xitroves_restore(self):
        dump = os.path.join(self.kit, "backups", "db-before-erase-20261220-234900.sql")
        record = {"dump": dump, "file": os.path.basename(dump), "sha256": "s", "world_id": "w", "made": "m",
                  "old_epoch": None, "history": ["1 stored stack(s)"]}
        restored, begun = [], []

        def begin(cfg, rec, run=None, first=None):
            begun.append(first)
            self.mark_at_drop = wk.unfinished_start_over(self.kit)
        self.patch(launcher_trove, "require_no_history", lambda *a, **k: ["1 stored stack(s)"])
        self.patch(launcher_trove, "start_over_backup", lambda *a, **k: record)
        self.patch(launcher_trove, "start_over_begun", begin)
        self.patch(launcher_trove, "start_over_done", lambda *a, **k: None)
        self.patch(launcher_trove, "restore_backup_file",
                   lambda cfg, path, kit=None, backup_first=True, log=print, run=None: restored.append((path, backup_first)) or {})
        self.fail = {"chars.sql"}
        with self.assertRaises(wk.KeepError) as caught:
            wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.run_stub)
        self.assertEqual(restored, [(dump, False)], "XITrove's restore of its own backup, no second backup first")
        self.assertIn("Your old world was put back as it was", str(caught.exception))
        self.assertTrue(self.mark_at_drop["xitrove"])
        self.assertIsNone(wk.unfinished_start_over(self.kit))
        # (the record goes in with the same call that empties the database: never an empty world without it)
        self.assertEqual(len(begun), 1)
        self.assertIn("DROP DATABASE IF EXISTS `xiforever`; CREATE DATABASE `xiforever` CHARACTER SET utf8mb4", begun[0])
        self.assertFalse([c for c in self.calls if "DROP DATABASE" in text_of(c)], "no separate emptying")

    def test_xitrove_put_back_refused_names_the_restore_button(self):
        dump = os.path.join(self.kit, "backups", "db-before-erase-20261220-234900.sql")
        record = {"dump": dump, "file": os.path.basename(dump), "sha256": "s", "world_id": "w", "made": "m",
                  "old_epoch": None, "history": ["1 stored stack(s)"]}

        def refuse(*a, **k):
            raise launcher_trove.TroveRefusal("running", "A game server is running.")
        self.patch(launcher_trove, "require_no_history", lambda *a, **k: ["1 stored stack(s)"])
        self.patch(launcher_trove, "start_over_backup", lambda *a, **k: record)
        self.patch(launcher_trove, "start_over_begun", lambda *a, **k: None)
        self.patch(launcher_trove, "start_over_done", lambda *a, **k: None)
        self.patch(launcher_trove, "restore_backup_file", refuse)
        self.fail = {"chars.sql"}
        with self.assertRaises(wk.KeepError) as caught:
            wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.run_stub)
        said = str(caught.exception)
        self.assertIn("Restore a backup", said)
        self.assertIn("db-before-erase-20261220-234900.sql", said)
        self.assertNotIn("python launcher_trove.py", said)
        self.assertTrue(wk.unfinished_start_over(self.kit))

    def xitrove_world(self):
        dump = os.path.join(self.kit, "backups", "db-before-erase-20261220-235500.sql")
        record = {"dump": dump, "file": os.path.basename(dump), "sha256": "s", "world_id": "w", "made": "m",
                  "old_epoch": None, "history": ["1 character token(s)"]}
        self.patch(launcher_trove, "require_no_history", lambda *a, **k: ["1 character token(s)"])
        self.patch(launcher_trove, "start_over_backup", lambda *a, **k: record)
        self.patch(launcher_trove, "start_over_begun", lambda *a, **k: None)
        self.patch(launcher_trove, "start_over_done", lambda *a, **k: None)
        self.fail = {"chars.sql"}
        return dump

    def test_xitrove_double_failure_on_a_rerun_names_this_backup_first(self):
        note, earlier = self.earlier_note()
        dump = self.xitrove_world()

        def refuse(*a, **k):
            raise launcher_trove.TroveRefusal("running", "A game server is running.")
        self.patch(launcher_trove, "restore_backup_file", refuse)
        self.patch(wk, "_record_missing", lambda *a: False)
        with self.assertRaises(wk.KeepError) as caught:
            wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.run_stub)
        said = str(caught.exception)
        self.assertLess(said.index("db-before-erase-20261220-235500.sql"), said.index("db-before-erase-20261220-234936.sql"),
                        "the backup XITrove's restore takes now first, the real old world after")
        self.assertIn("First put back", said)

    def test_xitrove_record_missing_falls_back_to_the_kits_load(self):
        # (the database was emptied, the record never went in: XITrove's restore refuses this backup)
        dump = self.xitrove_world()

        def refuse(*a, **k):
            raise launcher_trove.TroveRefusal("foreign", "That backup is not a backup of this world. Nothing was changed.")
        self.patch(launcher_trove, "restore_backup_file", refuse)
        self.patch(wk, "_record_missing", lambda *a: True)
        checked = []
        self.patch(launcher_trove, "read_manifest", lambda path: checked.append(path) or {})
        with self.assertRaises(wk.KeepError) as caught:
            wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.run_stub)
        self.assertIn("Your old world was put back as it was", str(caught.exception))
        self.assertEqual(checked, [dump], "the file is checked against its manifest first")
        texts = [text_of(c) for c in self.calls]
        failed = max(i for i, t in enumerate(texts) if "chars.sql" in t)
        after = texts[failed + 1:]
        self.assertTrue(any("DROP DATABASE IF EXISTS `xiforever`" in t for t in after))
        self.assertTrue(any("SOURCE " + dump.replace(os.sep, "/") in t for t in after))
        self.assertIsNone(wk.unfinished_start_over(self.kit))

    def test_xitrove_refusal_for_another_reason_never_loads_in_place(self):
        self.xitrove_world()

        def refuse(*a, **k):
            raise launcher_trove.TroveRefusal("running", "A game server is running.")
        self.patch(launcher_trove, "restore_backup_file", refuse)
        self.patch(wk, "_record_missing", lambda *a: False)
        with self.assertRaises(wk.KeepError):
            wk.erase_world(self.cfg, self.kit, self.server, log=self.said.append, run=self.run_stub)
        texts = [text_of(c) for c in self.calls]
        failed = max(i for i, t in enumerate(texts) if "chars.sql" in t)
        self.assertFalse([t for t in texts[failed + 1:] if "DROP DATABASE" in t])


class Begun(unittest.TestCase):
    def test_record_in_the_same_call_as_the_drop(self):
        sent = []
        cfg = {"mariadb_dir": tempfile.mkdtemp(), "db_port": 3307, "db_name": "xiforever", "db_user": "xi", "db_pass": "P"}
        with open(os.path.join(cfg["mariadb_dir"], "xiforever-db.json"), "w") as handle:
            handle.write('{"root": "R", "xi": "P"}')

        def run(cmd, **kw):
            sent.append((cmd, (kw.get("input") or b"").decode("utf-8")))
            return Result()
        record = {"dump": "d.sql", "file": "d.sql", "sha256": "s", "world_id": "w", "made": "m", "old_epoch": None, "history": []}
        launcher_trove.start_over_begun(cfg, record, run=run, first="DROP DATABASE IF EXISTS `xiforever`; CREATE DATABASE `xiforever`;")
        self.assertEqual(len(sent), 1)
        text = sent[0][1]
        self.assertLess(text.index("DROP DATABASE"), text.index("USE `xiforever`"))
        self.assertLess(text.index("USE `xiforever`"), text.index("INSERT INTO warehouse_admin"))
        self.assertIn("'start-over'", text)


class PlayCheck(unittest.TestCase):
    """unfinished_world: what PLAY says about a database without its game tables."""

    def setUp(self):
        self.kit = tempfile.mkdtemp()
        self.cfg = {"mariadb_dir": "m", "db_port": 3307, "db_name": "xiforever", "db_user": "xi", "db_pass": "P"}

    def tables(self, *names, proof=None):
        def run(cmd, **kw):
            text = text_of(cmd)
            if "server_variables" in text:
                return Result(0, "", f"{proof}\n" if proof is not None else "")
            return Result(0, "", "\n".join(names) + "\n")
        return run

    def test_whole_world_without_a_note_says_nothing(self):
        self.assertIsNone(wk.unfinished_world(self.cfg, self.kit, run=self.tables("accounts", "chars", "zone_settings")))

    def test_note_goes_only_with_the_proof(self):
        saved = os.path.join(wk.backup_folder(self.kit), "erase-accounts-20261220-235000-1.sql")
        wk._write_json(wk.start_over_mark(self.kit), {"started": "x", "copy": "c.sql", "xitrove": True, "accounts": [saved], "token": 42})
        open(saved, "w").close()
        whole = ("accounts", "chars", "zone_settings")
        # cut short after zone_settings: every table PLAY knows is there, the rest (modules, logins, proof) is not
        text = wk.unfinished_world(self.cfg, self.kit, run=self.tables(*whole))
        self.assertIn("were not all loaded", text)
        self.assertIn("c.sql", text)
        self.assertTrue(wk.unfinished_start_over(self.kit))
        self.assertTrue(wk.unfinished_world(self.cfg, self.kit, run=self.tables(*whole, proof=41)), "another start-over's proof")
        self.assertIsNone(wk.unfinished_world(self.cfg, self.kit, run=self.tables(*whole, proof=42)))
        self.assertIsNone(wk.unfinished_start_over(self.kit))
        self.assertFalse(os.path.exists(saved), "the logins it kept go with it")

    def test_newest_copy_counts_suffixes(self):
        os.makedirs(os.path.join(self.kit, "backups"))
        for name in ("db-before-erase-20261220-234936.sql", "db-before-erase-20261220-234936-2.sql",
                     "db-before-erase-20261220-234936-10.sql", "db-before-erase-20261219-235959-3.sql"):
            open(os.path.join(self.kit, "backups", name), "w").close()
        self.assertEqual(os.path.basename(wk._newest_erase_copy(self.kit)), "db-before-erase-20261220-234936-10.sql")

    def test_cut_short_start_over_with_xitrove(self):
        copy = os.path.join(self.kit, "backups", "db-before-erase-20261220-234900.sql")
        wk._write_json(wk.start_over_mark(self.kit), {"started": "2026-12-20 23:50:01", "copy": copy, "xitrove": True})
        text = wk.unfinished_world(self.cfg, self.kit, run=self.tables("accounts", "auction_house", "warehouse_admin"))
        self.assertIn("missing: zone_settings, chars", text)
        self.assertIn("did not finish", text)
        self.assertIn("2026-12-20 23:50:01", text)
        self.assertIn("SYSTEM > Characters > Whole database > Restore a backup...", text)
        self.assertIn("db-before-erase-20261220-234900.sql", text)

    def test_no_note_names_the_newest_copy(self):
        # (a launcher of before this fix began the start-over: no note, but XITrove's copy is in backups)
        os.makedirs(os.path.join(self.kit, "backups", "world"))
        for name in ("db-before-erase-20261219-065000.sql", "db-before-erase-20261220-234900.sql",
                     "db-before-erase-20261220-234900.sql.manifest.json", "db-manual-20261221-000000.sql"):
            open(os.path.join(self.kit, "backups", name), "w").close()
        text = wk.unfinished_world(self.cfg, self.kit, run=self.tables("accounts", "auction_house"))
        self.assertIn("db-before-erase-20261220-234900.sql.", text)
        self.assertIn("Restore a backup", text)
        self.assertNotIn("did not finish", text)

    def test_unknown_when_the_database_cannot_be_asked(self):
        self.assertIsNone(wk.unfinished_world(self.cfg, self.kit, run=lambda cmd, **kw: Result(1, "Can't connect")))


class HistoryOnHalfMadeWorld(unittest.TestCase):
    def test_no_server_variables_is_no_epoch(self):
        asked = []

        def q(sql, params=()):
            asked.append(sql)
            if "information_schema.tables" in sql:
                return [("warehouse_admin",)] if params == ("warehouse_admin",) else []
            if "warehouse_admin" in sql and "COUNT" in sql:
                return [(1,)]
            raise AssertionError("not asked of a half-made world: " + sql)
        self.assertEqual(launcher_trove.world_history(q), ["1 audit record(s)"])
        self.assertFalse([s for s in asked if "FROM server_variables" in s])


class Helpers(unittest.TestCase):
    """The setup's database step and the character pages' script, on a world a start-over cut short."""

    @staticmethod
    def read(name):
        with open(os.path.join(HERE, name), encoding="utf-8") as handle:
            return handle.read()

    def test_setup_again_stops_on_a_half_made_world(self):
        text = self.read("launcher_setup.py")
        step = text[text.index('log("5/9 Database and tables'):text.index('log("6/9 Your game account')]
        self.assertIn('"SHOW TABLES"', step)
        self.assertIn("if not tables and not note:", step, "everything is imported only into a new, empty database")
        between = step[step.index("elif lacking or note:"):step.index("else:", step.index("elif lacking or note:"))]
        self.assertNotIn("import_sql", between, "nothing is loaded into a half-made world (XITrove's way back stays)")
        self.assertIn("raise RuntimeError(", between, "and setup stops before it adds the account (step 6)")
        self.assertIn("_how_to_put_back", between)
        self.assertIn("a setup or a reset did not finish", between, "without a note, no start-over is blamed")

    def test_character_pages_never_crash_the_exe(self):
        import launcher_armory
        calls = []

        def broken(cfg):
            calls.append(cfg)
            raise type("ProgrammingError", (Exception,), {})("Table 'xiforever.chars' doesn't exist")
        kit = tempfile.mkdtemp()
        with open(os.path.join(kit, "config.json"), "w") as handle:
            handle.write("{}")
        old_here, old_sync, old_load = launcher_armory.HERE, launcher_armory.sync, launcher_armory.load
        launcher_armory.HERE, launcher_armory.sync, launcher_armory.load = kit, broken, lambda *a: {"sync": True}
        try:
            self.assertEqual(launcher_armory._main(["launcher_armory.py", "sync"]), 1)
        finally:
            launcher_armory.HERE, launcher_armory.sync, launcher_armory.load = old_here, old_sync, old_load
        self.assertEqual(len(calls), 1)
        self.assertIn("traceback.format_exc()", self.read("launcher_armory.py"))


class Window(unittest.TestCase):
    """The launcher window's part (read from the source: no window in these tests)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "launcher_gui.pyw"), encoding="utf-8") as handle:
            cls.gui = handle.read()

    def body(self, name):
        start = self.gui.index(f"    def {name}(self")
        end = self.gui.index("\n    def ", start + 10)
        return self.gui[start:end]

    def test_no_closing_while_starting_over(self):
        close = self.body("on_close")
        self.assertLess(close.index("ERASING.is_set()"), close.index("self.running and not"))
        self.assertLess(close.index("ERASING.is_set()"), close.index("stop_portable"))
        self.assertNotIn("theme_rebuild", close[:close.index("ERASING.is_set()") + 40], "no way around it")
        self.assertIn("ERASING.is_set()", self.body("rebuild_for_theme"), "a theme change waits too")
        self.assertIn("ERASING.is_set()", self.body("setup_again"), "and Run setup again (it closes the launcher)")
        # (2026-12-29) nor while a backup is being restored
        self.assertLess(close.index("restoring()"), close.index("self.running and not"))
        self.assertIn("restoring()", self.body("rebuild_for_theme"))
        self.assertIn("restoring()", self.body("setup_again"))
        erase = self.body("player_erase")
        self.assertIn("ERASING.set()", erase)
        self.assertIn("ERASING.clear()", erase)
        self.assertLess(erase.index("ERASING.set()"), erase.index("threading.Thread"))

    def test_lines_go_to_launcher_log(self):
        erase = self.body("player_erase")
        self.assertIn("write_launcher_log", erase)
        self.assertIn("log=say", erase)

    def test_play_checks_the_world_before_touching_it(self):
        launch = self.body("launch")
        self.assertIn("wk.unfinished_world(cfg, HERE)", launch)
        self.assertLess(launch.index("wk.unfinished_world"), launch.index("ensure_triggers"))
        self.assertLess(launch.index("wk.unfinished_world"), launch.index("ensure_module_tables"))


if __name__ == "__main__":
    unittest.main()
