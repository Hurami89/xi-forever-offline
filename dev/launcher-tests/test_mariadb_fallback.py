"""launcher_setup: MariaDB when mariadb.org's mirror won't answer (2026-11-30, Laoshi: "[WinError 10060] A connection
attempt failed" on step 4). A package already in downloads/mariadb is used, the archive server is the second try, and
the message says where to put a hand-downloaded zip.  Run from the kit:  python dev/launcher-tests/test_mariadb_fallback.py"""
import ast
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_setup as setup      # noqa: E402


class Fallback(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "downloads/mariadb"
        self.name = "mariadb-11.4.9-linux-systemd-x86_64.tar.gz"
        self.mirror = "https://mirror.invalid/test"
        self.found = dict(name=self.name, url=self.mirror, version="11.4.9")
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as archive:
            member = tarfile.TarInfo("mariadb/bin/mariadbd")
            member.size = 4
            archive.addfile(member, io.BytesIO(b"test"))
        self.good = data.getvalue()
        self.urls = []

    def install(self, *answers):
        # Run step 4 only. Keep the real package selection, fallback and extraction.
        src = Path(KIT, "launcher_setup.py")
        fn = next(n for n in ast.parse(src.read_text(encoding="utf-8-sig")).body
                  if isinstance(n, ast.FunctionDef) and n.name == "run_setup")
        steps = [n for n in fn.body if isinstance(n, ast.If) and "mariadb_exe(mdb" in ast.unparse(n.test)]
        self.assertEqual(len(steps), 2)
        replies = iter(answers)

        def download(url, path, **kwargs):
            file = Path(path)
            file.parent.mkdir(parents=True, exist_ok=True)
            if file.exists():
                return path
            self.urls.append(url)
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            file.write_bytes(reply)
            return path

        tp = Mock(download_file=download)
        with patch.object(setup, "IS_WINDOWS", False), patch.object(setup, "IS_LINUX", True):
            env = dict(vars(setup), kit=str(self.root), mdb=str(self.root / "mdb"), tp=tp, fetch=Mock(),
                       log=Mock(), resolve_mariadb=lambda _: self.found)
            exec(compile(ast.Module(steps, []), str(src), "exec"), env)

    def test_second_corrupt_cache_and_both_partial_files_survive(self):
        files = [self.folder / self.name, self.folder / "retry" / self.name]
        for path in files:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.good[:-6])
            Path(str(path) + ".part").write_bytes(b"partial")
        self.install(self.good)
        self.assertEqual(self.urls, [self.mirror])
        self.assertEqual((self.root / "mdb/bin/mariadbd").read_bytes(), b"test")
        for path in files:
            self.assertEqual(path.read_bytes(), self.good[:-6])
            self.assertEqual(Path(str(path) + ".part").read_bytes(), b"partial")

    def test_bad_fresh_transfer_uses_archive_before_installing(self):
        self.install(self.good[:-4], self.good)
        self.assertEqual(self.urls, [self.mirror, setup.mariadb_archive_url(self.found, linux=True)])
        self.assertEqual((self.folder / self.name).read_bytes(), self.good[:-4])
        self.assertEqual((self.root / "mdb/bin/mariadbd").read_bytes(), b"test")

    def test_good_cached_retry_needs_no_transfer(self):
        folder = self.folder / "retry"
        folder.mkdir(parents=True)
        (self.folder / self.name).write_bytes(b"bad original")
        (folder / self.name).write_bytes(self.good)
        self.install()
        self.assertEqual(self.urls, [])
        self.assertEqual((self.root / "mdb/bin/mariadbd").read_bytes(), b"test")

    def test_empty_archive_is_not_a_database_package(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz"):
            pass
        self.install(stream.getvalue(), self.good)
        self.assertEqual(len(self.urls), 2)
        self.assertEqual((self.root / "mdb/bin/mariadbd").read_bytes(), b"test")

    def test_two_broken_transfers_cannot_leave_a_partial_install(self):
        with self.assertRaisesRegex(RuntimeError, "MariaDB"):
            self.install(self.good[:-4], b"bad archive")
        self.assertFalse((self.root / "mdb").exists())
        self.assertEqual(len(self.urls), 2)

    def test_timeout_still_tries_the_archive(self):
        self.install(TimeoutError("mirror timeout"), self.good)
        self.assertEqual(self.urls, [self.mirror, setup.mariadb_archive_url(self.found, linux=True)])
        self.assertEqual((self.root / "mdb/bin/mariadbd").read_bytes(), b"test")

    def test_incomplete_tarball_can_not_hide_the_usable_package(self):
        with tempfile.TemporaryDirectory() as folder:
            good = Path(folder, "mariadb-11.4.8-linux-systemd-x86_64.tar.gz")
            broken = Path(folder, "mariadb-11.4.9-linux-systemd-x86_64.tar.gz")
            with tarfile.open(good, "w:gz") as archive:
                payload = os.urandom(65536)
                member = tarfile.TarInfo("mariadb/bin/mariadbd")
                member.size = len(payload)
                archive.addfile(member, io.BytesIO(payload))
            raw = good.read_bytes()
            for bad in (raw[:1], raw[:15000], raw[:-4], raw[:-8] + bytes(8)):
                with self.subTest(length=len(bad)):
                    broken.write_bytes(bad)
                    self.assertEqual(setup.local_mariadb_package(folder, linux=True), str(good))
                    self.assertEqual(broken.read_bytes(), bad)

    def test_bad_zip_member_does_not_get_unpacked(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder, "mariadb-11.4.8-winx64.zip")
            with zipfile.ZipFile(bad, "w") as archive:
                archive.writestr("mariadb/bin/mariadbd.exe", b"untouched")
            bad.write_bytes(bad.read_bytes().replace(b"untouched", b"corrupted"))
            self.assertIsNone(setup.local_mariadb_package(folder, linux=False))

    def test_local_zip_is_found_and_junk_is_not(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(setup.local_mariadb_package(folder, linux=False))
            junk = os.path.join(folder, "mariadb-11.4.9-winx64.zip")
            Path(junk).write_bytes(b"not a zip")
            self.assertIsNone(setup.local_mariadb_package(folder, linux=False))
            good = os.path.join(folder, "mariadb-11.4.8-winx64.zip")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("mariadb-11.4.8-winx64/bin/mariadbd.exe", b"x")
            open(good + ".part", "wb").close()
            self.assertEqual(setup.local_mariadb_package(folder, linux=False), good)

    def test_local_tarball_on_linux(self):
        with tempfile.TemporaryDirectory() as folder:
            good = os.path.join(folder, "mariadb-11.4.8-linux-systemd-x86_64.tar.gz")
            Path(good).write_bytes(self.good)
            self.assertEqual(setup.local_mariadb_package(folder, linux=True), good)
            self.assertIsNone(setup.local_mariadb_package(folder, linux=False))

    def test_archive_url(self):
        win = {"version": "11.4.8", "name": "mariadb-11.4.8-winx64.zip"}
        self.assertEqual(setup.mariadb_archive_url(win, linux=False),
                         "https://archive.mariadb.org/mariadb-11.4.8/winx64-packages/mariadb-11.4.8-winx64.zip")
        lin = {"version": "11.4.8", "name": "mariadb-11.4.8-linux-systemd-x86_64.tar.gz"}
        self.assertIn("/bintar-linux-systemd-x86_64/", setup.mariadb_archive_url(lin, linux=True))

    def test_message_names_the_folder(self):
        text = setup.mariadb_by_hand(r"C:\FFXISOLO\downloads\mariadb", OSError("WinError 10060"))
        self.assertIn(r"C:\FFXISOLO\downloads\mariadb", text)
        self.assertIn("10060", text)
        self.assertIn(setup.MARIADB_SERIES, text)


if __name__ == "__main__":
    unittest.main()
