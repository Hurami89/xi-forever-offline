"""(2026-12-19) "Restore a backup..." on CHARACTERS > Whole database, and "Back up database now" refusing while the
game runs.

launcher_trove.restore_backup_file's order (the backup of now if wanted, the removal of an earlier restore's copy, the
restore, the removal of the copy this restore kept), all under the busy lock; and the page: refused while the game
runs, the file picker, the question. The database, the dump, discard_previous and restore_world are stood in for -
what those do is tested in dev/trove-tests. A Tk window is made but never shown. Run: python test_restore_button.py"""
import io
import os
import shutil
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_trove as trove  # noqa: E402


class Sequence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kit = os.path.join(self.tmp, "kit")
        self.mariadb = os.path.join(self.tmp, "mariadb")
        os.makedirs(os.path.join(self.kit, "backups"))
        os.makedirs(os.path.join(self.mariadb, "data"))
        self.cfg = {"mariadb_dir": self.mariadb, "db_name": "xiforever"}
        self.backup = os.path.join(self.kit, "backups", "db-manual-20261219-101500.sql")
        self.calls, self.refusal = [], None

        def held():                                          # (is the busy lock held by this restore just now?)
            return (trove.busy(self.kit) or {}).get("what")

        def dump(cfg, path, reason="manual", kit=None, log=print, run=None, **k):
            self.calls.append(("dump", os.path.basename(path), reason, held()))
            open(path, "w").close()

        def discard(cfg, name, kit=None, log=print, run=None):
            self.calls.append(("discard", name, held()))
            shutil.rmtree(os.path.join(self.mariadb, name))

        def restore(cfg, path, kit=None, confirm=None, log=print, run=None, **k):
            self.calls.append(("restore", path, held(), confirm({"lost": {}})))
            if self.refusal:
                raise trove.TroveRefusal("backup", self.refusal)
            os.makedirs(os.path.join(self.mariadb, "data-before-restore-20261219-150000-0123abcd"))
            return {"restored": True, "previous": "data-before-restore-20261219-150000-0123abcd"}
        self.running_seen = False

        def manifest(path):                                  # (the picked backup, and the backup of now)
            self.calls.append(("manifest", os.path.basename(path)))
            return {"servers_running": self.running_seen if os.path.basename(path).startswith("db-before-restore-") else False}
        for name, value in (("dump_database", dump), ("discard_previous", discard), ("restore_world", restore),
                            ("read_manifest", manifest)):
            self.addCleanup(setattr, trove, name, getattr(trove, name))
            setattr(trove, name, value)

    def run_it(self, backup_first=True):
        return trove.restore_backup_file(self.cfg, self.backup, self.kit, backup_first, log=lambda line: None)

    def test_the_order_with_the_box_ticked(self):
        os.makedirs(os.path.join(self.mariadb, "data-before-restore-20261218-090000-0123abcd"))   # (an earlier restore's copy)
        result = self.run_it()
        self.assertEqual(self.calls[0], ("manifest", os.path.basename(self.backup)))          # the picked backup read first
        self.calls = [c for c in self.calls if c[0] != "manifest"]
        kinds = [c[0] for c in self.calls]
        self.assertEqual(kinds, ["dump", "discard", "restore", "discard"])
        self.assertTrue(self.calls[0][1].startswith("db-before-restore-") and self.calls[0][1].endswith(".sql"))
        self.assertEqual(self.calls[0][2], "before-restore")
        self.assertEqual(self.calls[1][1], "data-before-restore-20261218-090000-0123abcd")     # the older copy first
        self.assertEqual(self.calls[3][1], "data-before-restore-20261219-150000-0123abcd")     # then the one this restore kept
        self.assertTrue(self.calls[2][3])                                                      # (confirmed: the player said Restore)
        self.assertEqual(os.path.basename(result["saved"]), self.calls[0][1])
        self.assertEqual([n for n in os.listdir(self.mariadb) if n.startswith("data-before-restore-")], [])

    def test_the_lock_is_held_across_the_sequence(self):
        os.makedirs(os.path.join(self.mariadb, "data-before-restore-20261218-090000-0123abcd"))
        self.run_it()
        self.calls = [c for c in self.calls if c[0] != "manifest"]
        self.assertEqual({c[3] if c[0] == "dump" else c[2] for c in self.calls}, {"restore"})
        self.assertIsNone(trove.busy(self.kit))                                               # (and let go of afterwards)

    def test_unticked_no_backup_is_made(self):
        result = self.run_it(backup_first=False)
        self.assertEqual([c[0] for c in self.calls if c[0] != "manifest"], ["restore", "discard"])
        self.assertIsNone(result["saved"])
        self.assertEqual([n for n in os.listdir(os.path.join(self.kit, "backups")) if n.endswith(".sql")], [])

    def test_a_refusal_keeps_the_backup(self):
        self.refusal = "That backup is not a backup of this world. Nothing was changed."
        with self.assertRaises(trove.TroveRefusal) as refused:
            self.run_it()
        self.assertEqual(str(refused.exception), self.refusal)
        saved = [n for n in os.listdir(os.path.join(self.kit, "backups")) if n.startswith("db-before-restore-")]
        self.assertEqual(len(saved), 1)                                                        # (never deleted)

    def test_another_holder_of_the_lock(self):
        with trove._Busy(self.kit, "backup"):
            import threading
            got = {}

            def other():
                try:
                    self.run_it()
                except trove.TroveRefusal as e:
                    got["e"] = e
            thread = threading.Thread(target=other)
            thread.start()
            thread.join(10)
        self.assertEqual(got["e"].code, "busy")
        self.assertEqual(self.calls, [])

    def test_a_backup_made_while_a_server_ran_stops_before_anything_is_removed(self):
        os.makedirs(os.path.join(self.mariadb, "data-before-restore-20261218-090000-0123abcd"))
        self.running_seen = True
        with self.assertRaises(trove.TroveRefusal) as refused:
            self.run_it()
        self.assertEqual(refused.exception.code, "running")
        self.assertEqual([c[0] for c in self.calls if c[0] != "manifest"], ["dump"])          # no removal, no restore
        self.assertTrue(os.path.isdir(os.path.join(self.mariadb, "data-before-restore-20261218-090000-0123abcd")))

    def test_a_file_held_while_removing_the_new_copy_is_still_a_restore(self):
        def held(cfg, name, kit=None, log=print, run=None):
            if name.endswith("0123abcd") and "20261219" in name:
                raise PermissionError("[WinError 32] The process cannot access the file")
        trove.discard_previous = held
        result = self.run_it(backup_first=False)
        self.assertTrue(result["out"]["restored"])
        self.assertIn("WinError 32", result["kept"])

    def test_a_copy_that_cannot_be_removed_after_the_restore_is_said(self):
        def refuse_new(cfg, name, kit=None, log=print, run=None):
            raise trove.TroveRefusal("check", "The database folder of before was NOT removed: x.")
        trove.discard_previous = refuse_new
        result = self.run_it(backup_first=False)
        self.assertEqual(result["kept"], "The database folder of before was NOT removed: x.")


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
        except tk.TclError as e:
            raise unittest.SkipTest(f"no display ({e})")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        import tkinter as tk
        import launcher_pages as lp
        self.lp = lp
        kit = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, kit, True)
        self.kit = kit
        self.replace(lp, "G", types.SimpleNamespace(HERE=kit))
        self.boxes = []
        for name in ("showinfo", "showwarning"):
            self.replace(lp.messagebox, name, lambda title, text, name=name, **k: self.boxes.append((name, title, text)))
        from tkinter import filedialog
        self.picked = {}
        self.replace(filedialog, "askopenfilename", lambda **k: (self.picked.update(k), "")[1])
        self.page = tk.Frame(self.root)
        self.page.app = types.SimpleNamespace(running=False, cfg={})
        self.page.coop = None
        for name in ("restore_database", "backup_database"):
            setattr(self.page, name, types.MethodType(getattr(lp.CharactersPage, name), self.page))

    def replace(self, owner, name, value):
        self.addCleanup(setattr, owner, name, getattr(owner, name))
        setattr(owner, name, value)

    def test_refused_while_the_game_runs(self):
        self.page.app.running = True
        self.page.restore_database()
        self.page.backup_database()
        self.assertEqual([b[2] for b in self.boxes], ["Close the game first: a restore replaces your whole world.",
                                                      "Close the game first, so this backup can be restored later."])
        self.assertEqual(self.picked, {})

    def test_the_file_picker(self):
        self.page.restore_database()                         # (nothing picked: nothing more happens)
        self.assertEqual(self.picked["title"], "Pick a backup to restore")
        self.assertEqual(self.picked["initialdir"], os.path.join(self.kit, "backups"))
        self.assertEqual(self.picked["filetypes"], [("Database backup", ("*.sql", "*.sql.gz")), ("All files", "*.*")])
        self.assertEqual(self.boxes, [])

    def test_the_picker_opens_where_the_newest_backup_is(self):
        # (2026-12-21) a "Start the world over" copy is backups\world\db-before-erase-...sql.gz: the picker shows it
        import launcher_world_keep as keep
        world = os.path.join(self.kit, "backups", "world")
        os.makedirs(world)
        older = os.path.join(self.kit, "backups", "db-before-restore-20261219-101500.sql")
        newer = os.path.join(world, "db-before-erase-20261221-012654.sql.gz")
        for path, when in ((older, 1000), (newer, 2000)):
            open(path, "wb").close()
            os.utime(path, (when, when))
        self.assertEqual(keep.newest_backup_folder(self.kit), world)
        os.utime(older, (3000, 3000))
        self.assertEqual(keep.newest_backup_folder(self.kit), os.path.join(self.kit, "backups"))

    def test_a_world_copy_is_restored_by_the_kits_own_restore(self):
        import launcher_world_keep as keep
        calls = []
        self.replace(keep, "backup_now", lambda cfg, kit, kind, log=None, run=None: calls.append(("backup", kind)) or "now.sql.gz")
        self.replace(keep, "restore", lambda cfg, kit, path, log=None, run=None: calls.append(("restore", os.path.basename(path))) or "out")
        result = keep.restore_world_copy({}, self.kit, "x/db-before-erase-20261221-012654.sql.gz", True)
        self.assertEqual(calls, [("backup", "by-hand"), ("restore", "db-before-erase-20261221-012654.sql.gz")])
        self.assertEqual(result, {"out": "out", "saved": "now.sql.gz", "kept": None})
        calls.clear()
        keep.restore_world_copy({}, self.kit, "y.sql.gz", False)
        self.assertEqual(calls, [("restore", "y.sql.gz")])

    def test_a_backup_from_before_a_reinstall_asks_again(self):
        # (2026-12-29) the first try only asks; only a yes restores, and only then with other_world
        from tkinter import filedialog
        self.replace(filedialog, "askopenfilename", lambda **k: "x/db-manual-20261219-101500.sql")
        self.replace(self.lp, "RestoreConfirm", lambda parent, name: types.SimpleNamespace(choose=lambda: True))
        calls, asked, notes = [], [], []

        def restore(cfg, path, kit, backup_first, log=None, other_world=False):
            calls.append(other_world)
            if not other_world:
                raise trove.TroveRefusal(trove.OTHER_WORLD, "From another installation.")
            return {"out": {}, "saved": None, "kept": None}
        self.replace(trove, "restore_backup_file", restore)
        self.page.load = lambda: None
        self.page.coop = types.SimpleNamespace(log=None, note=notes.append, job=lambda work, done, label=None: done(work()))
        for answer in (False, True):
            self.replace(self.lp.messagebox, "askyesno", lambda title, text, **k: (asked.append((text, k["default"])), answer)[1])
            self.page.restore_database()
        self.assertEqual(calls, [False, False, True])
        self.assertTrue(asked[0][0].startswith("From another installation.") and asked[0][1] == "no")
        self.assertIn("not changed", notes[0])
        self.assertEqual([b[0] for b in self.boxes], ["showinfo"])

    def test_the_question(self):
        box = self.lp.RestoreConfirm(self.root, "db-manual-20261219-101500.sql")
        self.addCleanup(lambda: box.winfo_exists() and box.destroy())
        self.assertTrue(box.backup_first.get())              # (ticked by default)
        box.restore()
        self.assertIs(box.result, True)
        unticked = self.lp.RestoreConfirm(self.root, "x.sql")
        unticked.backup_first.set(False)
        unticked.restore()
        self.assertIs(unticked.result, False)
        cancelled = self.lp.RestoreConfirm(self.root, "x.sql")
        cancelled.destroy()
        self.assertIsNone(cancelled.result)


class BackupRefusedWhileRunning(unittest.TestCase):
    def test_setup_gm_backup(self):
        import setup_gm
        kit = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, kit, True)
        self.addCleanup(setattr, setup_gm, "HERE", setup_gm.HERE)
        setup_gm.HERE = kit
        called = []
        self.addCleanup(setattr, trove, "dump_database", trove.dump_database)
        trove.dump_database = lambda *a, **k: called.append(a)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(setup_gm.backup({"db_name": "x"}, running=True), 1)
        self.assertIn("Close the game first, so this backup can be restored later.", out.getvalue())
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
