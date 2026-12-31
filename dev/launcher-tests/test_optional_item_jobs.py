"""Geomancer and Rune Fencer on the game's own job lists (optional_item_jobs.py, launcher_core.optional_item_jobs).

Small made-up item files in a temp folder; nothing outside it is written. With XIFO_GAME set to a game folder, its
real item files are copied to the temp folder and checked too (the folder itself is only read).

    python dev/launcher-tests/test_optional_item_jobs.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import optional_item_jobs as oij                                    # noqa: E402
import launcher_core as core                                        # noqa: E402

GEO, RUN = oij.BIT["GEO"], oij.BIT["RUN"]
WAR_PLD_DRK = 0x182
EVERY = 0x7FFFFE


def record(item, jobs, level=1):
    rec = bytearray(oij.SIZE)
    struct.pack_into("<I", rec, 0, item)
    struct.pack_into("<H", rec, 0x10, level)
    struct.pack_into("<I", rec, 0x18, jobs)
    return bytes(rec).translate(oij.ENC)


def jobs_of(path, first, item):
    with open(path, "rb") as stream:
        stream.seek((item - first) * oij.SIZE)
        rec = stream.read(oij.SIZE).translate(oij.DEC)
    return struct.unpack_from("<I", rec, 0x18)[0]


class Made(unittest.TestCase):
    """Two small tables: items 100-105 (English and Japanese) and 200-201 (English only)."""
    ROWS = {100: WAR_PLD_DRK,          # a great sword: the server adds RUN
            101: 0,                    # the bell: the server adds GEO
            102: EVERY,                # an every-job piece: names both already
            103: GEO,                  # the job's own weapon, written by optional_jobs_gear.py
            104: WAR_PLD_DRK,          # a piece the server gives neither job
            105: 0x40}                 # the server adds both

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="xifo-item-jobs-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = os.path.join(self.tmp, "game")
        for rel, first, rows in (("T/a.DAT", 100, self.ROWS), ("T/b.DAT", 100, self.ROWS), ("T/c.DAT", 200, {200: 0x2, 201: 0x4})):
            path = os.path.join(self.game, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(b"".join(record(item, rows[item]) for item in sorted(rows)))
        self.data = os.path.join(self.tmp, "list.json")
        with open(self.data, "w") as handle:
            json.dump({"GEO": [101, 102, 103, 105, 201, 999], "RUN": [100, 102, 105, 200]}, handle)
        self.keep = (oij.DATA, oij.TABLES)
        oij.DATA, oij.TABLES = self.data, (("T/a.DAT", "T/b.DAT", 100), ("T/c.DAT", "T/none.DAT", 200))
        self.addCleanup(lambda: (setattr(oij, "DATA", self.keep[0]), setattr(oij, "TABLES", self.keep[1])))
        self.before = {rel: self.read(rel) for rel in ("T/a.DAT", "T/b.DAT", "T/c.DAT")}

    def read(self, rel):
        with open(os.path.join(self.game, rel), "rb") as handle:
            return handle.read()

    def jobs(self, rel, first, item):
        return jobs_of(os.path.join(self.game, rel), first, item)

    def test_on_writes_what_the_server_allows(self):
        self.assertEqual(oij.follow(self.game, True), (10, 0))       # (100, 101, 105 twice) in two files, 200 and 201
        for rel in ("T/a.DAT", "T/b.DAT"):
            self.assertEqual(self.jobs(rel, 100, 100), WAR_PLD_DRK | RUN)
            self.assertEqual(self.jobs(rel, 100, 101), GEO)
            self.assertEqual(self.jobs(rel, 100, 102), EVERY)
            self.assertEqual(self.jobs(rel, 100, 103), GEO)
            self.assertEqual(self.jobs(rel, 100, 104), WAR_PLD_DRK, "a piece the server gives neither job is left alone")
            self.assertEqual(self.jobs(rel, 100, 105), 0x40 | GEO | RUN)
        self.assertEqual(self.jobs("T/c.DAT", 200, 200), 0x2 | RUN)
        self.assertEqual(self.jobs("T/c.DAT", 200, 201), 0x4 | GEO)
        self.assertEqual(oij.follow(self.game, True), (0, 0), "a second run has nothing to do")

    def test_only_the_jobs_field_changes(self):
        oij.follow(self.game, True)
        after = self.read("T/a.DAT")
        differing = {at % oij.SIZE for at in range(len(after)) if after[at] != self.before["T/a.DAT"][at]}
        self.assertTrue(differing and differing <= {0x18, 0x19, 0x1A, 0x1B}, differing)

    def test_off_gives_the_files_back_byte_for_byte(self):
        oij.follow(self.game, True)
        self.assertEqual(oij.follow(self.game, False), (0, 10))
        for rel, old in self.before.items():
            self.assertEqual(self.read(rel), old, rel)
        self.assertEqual(self.jobs("T/a.DAT", 100, 102), EVERY, "the every-job piece keeps both")
        self.assertEqual(self.jobs("T/a.DAT", 100, 103), GEO, "the job's own weapon keeps its job")
        self.assertEqual(oij.follow(self.game, False), (0, 0))

    def test_off_on_a_game_never_changed_does_nothing(self):
        self.assertEqual(oij.follow(self.game, False), (0, 0))
        self.assertFalse(os.path.exists(os.path.join(self.game, oij.STATE)))
        for rel, old in self.before.items():
            self.assertEqual(self.read(rel), old, rel)

    def test_a_file_the_era_pack_put_back(self):
        oij.follow(self.game, True)
        with open(os.path.join(self.game, "T/a.DAT"), "wb") as handle:      # the era file again, our record still says "ours"
            handle.write(self.before["T/a.DAT"])
        self.assertEqual(oij.follow(self.game, True), (4, 0), "written again")
        self.assertEqual(self.jobs("T/a.DAT", 100, 100), WAR_PLD_DRK | RUN)
        with open(os.path.join(self.game, "T/a.DAT"), "wb") as handle:
            handle.write(self.before["T/a.DAT"])
        self.assertEqual(oij.follow(self.game, False), (0, 6), "only the other files had anything to take out")
        self.assertEqual(self.read("T/a.DAT"), self.before["T/a.DAT"])

    def test_a_piece_that_left_the_list_loses_the_job_again(self):
        oij.follow(self.game, True)
        with open(self.data, "w") as handle:
            json.dump({"GEO": [101], "RUN": []}, handle)
        oij.follow(self.game, True)
        self.assertEqual(self.jobs("T/a.DAT", 100, 100), WAR_PLD_DRK)
        self.assertEqual(self.jobs("T/a.DAT", 100, 101), GEO)
        self.assertEqual(self.jobs("T/a.DAT", 100, 105), 0x40)

    def test_another_record_in_the_slot_is_left_alone(self):
        path = os.path.join(self.game, "T/a.DAT")
        with open(path, "r+b") as handle:
            handle.write(record(4242, WAR_PLD_DRK))                          # where item 100 should be
        oij.follow(self.game, True)
        self.assertEqual(jobs_of(path, 100, 100), WAR_PLD_DRK)

    def test_dry_run_and_the_log_lines(self):
        self.assertEqual(oij.follow(self.game, True, write=False), (10, 0))
        self.assertEqual(self.read("T/a.DAT"), self.before["T/a.DAT"])
        self.assertIn("10 job entries", oij.apply(self.game, True))
        self.assertIsNone(oij.apply(self.game, True))
        self.assertIn("era's jobs again", oij.apply(self.game, False))
        self.assertIsNone(oij.apply(os.path.join(self.tmp, "no-such-folder"), True))

    # ---- the launcher's side: follows the session's switch, only for the kit's own world
    def kit(self, server):
        kit = os.path.join(self.tmp, "kit")
        os.makedirs(kit, exist_ok=True)
        with open(os.path.join(kit, "config.json"), "w") as handle:
            json.dump({"ffxi_client_dir": self.game, "server_dir": server}, handle)
        return kit

    def test_launcher_follows_the_session(self):
        server = os.path.join(self.tmp, "server")
        os.makedirs(server)
        kit = self.kit(server)
        self.assertIn("10 job entries", core.optional_item_jobs(server, {"main.ENABLE_GEO_RUN": 1}, kit=kit))
        self.assertIsNone(core.optional_item_jobs(server, {"main.ENABLE_GEO_RUN": 1}, kit=kit))
        self.assertIn("era's jobs again", core.optional_item_jobs(server, {"main.ENABLE_GEO_RUN": 0, "main.ENABLE_SCH_DNC": 1}, kit=kit))
        self.assertEqual(self.read("T/a.DAT"), self.before["T/a.DAT"])
        self.assertIsNone(core.optional_item_jobs(server, {}, kit=kit), "no value: off")

    def test_another_server_folder_changes_no_game_file(self):
        server, other = os.path.join(self.tmp, "server"), os.path.join(self.tmp, "other")
        os.makedirs(server), os.makedirs(other)
        kit = self.kit(server)
        self.assertIsNone(core.optional_item_jobs(other, {"main.ENABLE_GEO_RUN": 1}, kit=kit))
        self.assertIsNone(core.optional_item_jobs(server, {"main.ENABLE_GEO_RUN": 1}, kit=os.path.join(self.tmp, "no-kit")))
        self.assertEqual(self.read("T/a.DAT"), self.before["T/a.DAT"])


class TheList(unittest.TestCase):
    def test_the_list(self):
        with open(os.path.join(KIT, "optional_item_jobs.json"), encoding="utf-8") as handle:
            data = json.load(handle)
        with open(os.path.join(KIT, "optional_jobs_gear.json"), encoding="utf-8") as handle:
            own = json.load(handle)
        self.assertIn(21460, data["GEO"], "the Matre Bell")
        self.assertIn(16606, data["RUN"], "the Rusty Greatsword")
        self.assertNotIn(16606, data["GEO"])
        for job in ("GEO", "RUN"):
            self.assertEqual(data[job], sorted(set(data[job])))
            self.assertFalse({entry["id"] for entry in own["armour"] + own["weapons"]} & set(data[job]), "the jobs' own gear is optional_jobs_gear.py's")
            self.assertTrue(all(any(first <= item for _en, _jp, first in oij.TABLES) for item in data[job]))


@unittest.skipUnless(os.environ.get("XIFO_GAME"), "XIFO_GAME (a game folder, only read) is not set")
class RealFiles(unittest.TestCase):
    def test_real_item_files(self):
        source = os.environ["XIFO_GAME"]
        tmp = tempfile.mkdtemp(prefix="xifo-item-jobs-real-")
        self.addCleanup(shutil.rmtree, tmp, True)
        before = {}
        for english, japanese, _first in oij.TABLES:
            for rel in (english, japanese):
                if os.path.isfile(os.path.join(source, rel)):
                    os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
                    shutil.copyfile(os.path.join(source, rel), os.path.join(tmp, rel))
                    with open(os.path.join(tmp, rel), "rb") as handle:
                        before[rel] = handle.read()
        added, removed = oij.follow(tmp, True)
        print("\n  real files: %d job entries written in %d files" % (added, len(before)))
        self.assertGreater(added, 1000)
        self.assertEqual(removed, 0)
        for rel in ("ROM/118/108.DAT", "ROM/0/6.DAT"):
            path = os.path.join(tmp, rel)
            self.assertTrue(jobs_of(path, 16384, 16606) & RUN, "Rusty Greatsword")
            self.assertTrue(jobs_of(path, 16384, 21460) & GEO, "Matre Bell")
            self.assertFalse(jobs_of(path, 16384, 16606) & GEO)
        print("  " + "\n  ".join(oij.status(tmp)))
        self.assertEqual(oij.follow(tmp, True), (0, 0))
        self.assertEqual(oij.follow(tmp, False), (0, added))
        for rel, old in before.items():
            with open(os.path.join(tmp, rel), "rb") as handle:
                self.assertEqual(handle.read(), old, rel + " is byte for byte as before")


if __name__ == "__main__":
    unittest.main(verbosity=1)
