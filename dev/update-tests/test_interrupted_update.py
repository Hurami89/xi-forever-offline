"""Use disposable releases only. No network, real executables, or database."""
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_update as up


class InterruptedUpdate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.kit = self.root / "kit"
        self.kit.mkdir()
        self.version = self.kit / "VERSION.txt"
        self.version.write_bytes(b"v1")
        self.exe = self.kit / "XI Forever Offline.exe"
        self.exe.write_bytes(b"working launcher")
        self.files = {"VERSION.txt": b"server v2\n", self.exe.name: b"new launcher"}
        self.release = {"tag_name": "v2"}
        self.enterContext(mock.patch.object(up, "REPLACE_WAIT", 0))

    def prepare(self, kind):
        self.enterContext(mock.patch.object(up, "IS_WINDOWS", kind != "tar"))
        staged = self.enterContext(mock.patch.object(up, "_stage_changed", return_value=None))
        if kind == "staged":
            def stage(*args, **kwargs):
                folder = self.root / "changed"
                folder.mkdir()
                for rel, data in self.files.items():
                    (folder / rel).write_bytes(data)
                return up._Staged(str(folder), [(rel, str(folder / rel)) for rel in self.files], set(self.files), 0)
            staged.side_effect = stage
            return
        path = self.root / ("release.zip" if kind == "zip" else "release.tar.gz")
        self.enterContext(mock.patch.object(up, "_download", return_value=str(path)))
        if kind == "zip":
            with zipfile.ZipFile(path, "w") as archive:
                for rel, data in self.files.items():
                    archive.writestr("top/" + rel, data)
        else:
            with tarfile.open(path, "w:gz") as archive:
                for rel, data in self.files.items():
                    info = tarfile.TarInfo("top/" + rel)
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))

    def check_old(self):
        self.assertEqual(up.installed_version(self.kit), "v1")
        self.assertFalse((self.kit / "VERSION.txt.part").exists())

    def test_full_zip_write_failure_preserves_running_program(self):
        self.prepare("zip")
        copy = up.shutil.copyfileobj

        def short_write(src, out):
            if out.name.endswith(".exe.part"):
                raise OSError("disk full")
            copy(src, out)
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", str(self.exe)), \
             mock.patch.object(up.shutil, "copyfileobj", side_effect=short_write):
            with self.assertRaisesRegex(OSError, "disk full"):
                up.update_kit(str(self.kit), self.release, None, log=mock.Mock())
        self.assertEqual(self.exe.read_bytes(), b"working launcher")
        self.check_old()

    def check_rename_failure(self, kind):
        self.prepare(kind)
        replace = os.replace

        def held(src, dst):
            if src == str(self.exe) + ".part":
                raise PermissionError("busy")
            return replace(src, dst)
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", str(self.exe)), \
             mock.patch.object(os, "replace", side_effect=held):
            with self.assertRaisesRegex(RuntimeError, "Update again"):
                up.update_kit(str(self.kit), self.release, None, log=mock.Mock())
        self.assertEqual(self.exe.read_bytes(), b"working launcher")
        self.check_old()

    def test_zip_rename_failure(self):
        self.check_rename_failure("zip")

    def test_staged_rename_failure(self):
        self.check_rename_failure("staged")

    def check_migration_retry(self, kind):
        self.prepare(kind)
        cfg = {"server_dir": str(self.kit)}

        def migrate(*args, **kwargs):
            self.assertEqual(self.exe.read_bytes(), b"new launcher")
            self.assertEqual(up.installed_version(self.kit), "v1")
            raise RuntimeError("migration interrupted")

        with mock.patch.object(up, "_save_database_first", return_value="db.sql"), \
             mock.patch.object(up, "update_database", side_effect=migrate) as migration:
            with self.assertRaisesRegex(RuntimeError, "migration interrupted"):
                up.update_server(str(self.kit), cfg, self.release, None, log=mock.Mock())
            self.check_old()
            migration.side_effect = None
            up.update_server(str(self.kit), cfg, self.release, None, log=mock.Mock())
            self.assertEqual(migration.call_count, 2)
        self.assertEqual(self.version.read_bytes(), self.files["VERSION.txt"])
        self.assertFalse((self.kit / "VERSION.txt.part").exists())

    def test_zip_migration_retry(self):
        self.check_migration_retry("zip")

    def test_staged_migration_retry(self):
        self.check_migration_retry("staged")

    def test_tar_migration_retry(self):
        self.check_migration_retry("tar")


if __name__ == "__main__":
    unittest.main()
