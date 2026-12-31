"""Offline crash-bundle fixtures. No installed server, reports or logs are read."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_logbundle as reports  # noqa: E402


class CrashBundle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kit = Path(temp.name)
        self.server = self.kit / "server"
        self.dmp = self.server / "dmp"
        self.dmp.mkdir(parents=True)

    def put(self, name, data, offset):
        path = self.dmp / name
        path.write_bytes(data)
        stamp = 1700000000 + offset
        os.utime(path, (stamp, stamp))

    def report(self, name, dump, offset=2, executable="xi_map.exe"):
        data = ("================\r\n*** TOMBSTONE ***\r\n================\r\n"
                "Crash reason:  EXCEPTION_ACCESS_VIOLATION\r\nCrash detail:  <unknown>\r\n"
                f"Crash dump:    {dump}\r\nExecutable:    {executable}\r\n"
                "Stack trace (main thread):\r\n    test frame\r\n")
        self.put(name, data.encode(), offset)

    def bundle(self):
        path, _ = reports.make_bundle(str(self.kit), str(self.server))
        self.assertLess(os.path.getsize(path), reports.ZIP_LIMIT)
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            return {n: z.read(n) for n in z.namelist()}

    def test_dump_precedes_text(self):
        for early, late in (("20261222_140326", "20261222_140327"),
                            ("20261222_140359", "20261222_140401"),
                            ("20261231_235958", "20270101_000001")):
            with self.subTest(early=early):
                dump = f"tombstone_123_{early}.dmp"
                log = f"tombstone_123_{late}.log"
                self.put(dump, b"dump", 0)
                self.put("tombstone_991_20261222_140326.dmp", b"other pid", 1)
                self.report(log, "dmp\\" + dump)
                files = self.bundle()
                self.assertEqual(set(files), {"crash/" + log, "crash/" + dump, "about.txt", "setup.txt"})
                self.assertEqual(files["crash/" + dump], b"dump")
                self.assertIn(b"test frame", files["crash/" + log])
                (self.dmp / log).unlink()

    def test_same_stamp_and_legacy_header(self):
        stem = "tombstone_123_20261222_140326"
        self.put(stem + ".dmp", b"dump", 1)
        self.report(stem + ".log", "dmp/" + stem + ".dmp")
        self.assertIn("crash/" + stem + ".dmp", self.bundle())
        self.put(stem + ".log", b"legacy text", 3)
        self.assertIn("crash/" + stem + ".dmp", self.bundle())

    def test_text_wins_over_dump_when_room_is_tight(self):
        stem = "tombstone_123_20261222_140326"
        self.put(stem + ".dmp", b"small dump", 0)
        self.report(stem + ".log", "dmp\\" + stem + ".dmp")
        one_text = len(zlib.compress((self.dmp / (stem + ".log")).read_bytes(), 6)) + 128
        with patch.object(reports, "ZIP_LIMIT", reports.ABOUT_ROOM + one_text):
            files = self.bundle()
        self.assertIn("crash/" + stem + ".log", files)
        self.assertNotIn("crash/" + stem + ".dmp", files)
        self.assertIn(b"did not fit", files["about.txt"])
        (self.server / "log").mkdir()
        (self.server / "log" / "map-server.log").write_bytes(b"map log")
        with patch.object(reports, "ZIP_LIMIT", reports.ABOUT_ROOM + one_text):
            files = self.bundle()
        self.assertEqual(set(files), {"crash/" + stem + ".log", "about.txt"})

    def test_newer_server_failure_is_not_paired_with_previous_map_dump(self):
        stem = "tombstone_123_20261222_140326"
        self.put(stem + ".dmp", b"previous", 1)
        self.report(stem + ".log", "dmp\\" + stem + ".dmp")
        later = "tombstone_456_20261222_150000.log"
        self.report(later, "none", 3, "xi_connect.exe")
        self.assertEqual(set(self.bundle()), {"crash/" + later, "about.txt", "setup.txt"})

    def test_no_guessing_when_header_is_invalid_or_file_is_missing(self):
        dump = "tombstone_123_20261222_140326.dmp"
        other = "tombstone_456_20261222_140326.dmp"
        log = "tombstone_123_20261222_140327.log"
        self.put(dump, b"same pid", 0)
        self.put(other, b"other pid", 1)
        for field in ("none", "dmp\\" + other, "dmp/../dmp/" + dump, str(self.dmp / dump),
                      "dmp/tombstone_123_20261222_140321.dmp", "dmp/" + dump + ".bak"):
            with self.subTest(field=field):
                self.report(log, field)
                self.assertEqual(set(self.bundle()), {"crash/" + log, "about.txt", "setup.txt"})
        self.report(dump[:-4] + ".log", "dmp\\" + dump, 1)
        self.report(log, "dmp\\" + dump)
        self.assertEqual(set(self.bundle()), {"crash/" + log, "about.txt", "setup.txt"})

    def test_dump_only_and_size_cap(self):
        dump = "tombstone_123_20261222_140326.dmp"
        self.put(dump, b"only dump", 1)
        self.assertIn("crash/" + dump, self.bundle())
        with patch.object(reports, "DUMP_MAX", 5):
            files = self.bundle()
        self.assertEqual(set(files), {"about.txt", "setup.txt"})
        self.assertIn(b"too big", files["about.txt"])

    def test_missing_folder_and_unrelated_files(self):
        self.put("tombstone_123_20261222_140326.log.bak", b"private", 1)
        self.assertEqual(set(self.bundle()), {"about.txt", "setup.txt"})
        self.dmp.rename(self.server / "old")
        self.assertEqual(set(self.bundle()), {"about.txt", "setup.txt"})


if __name__ == "__main__":
    unittest.main()
