"""Offline package tests. Fixtures contain synthetic files only and need no Apple tools."""
import contextlib
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import package_server as pack


class ServerPackages(unittest.TestCase):
    tag = "v0.4.28"
    root = f"xi-forever-offline-server-{tag}/"

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.server = Path(scratch.name) / "Fake Server"
        self.out = Path(scratch.name) / "dist"
        for rel in (pack.PROGRAMS + pack.DLLS + pack.LINUX_PROGRAMS +
                    ["settings/default/network.lua", "settings/network.lua", "login.key",
                     "scripts/enum/job.codegen.lua", "sql/test.sql", "sql/test.sql.bak",
                     "lib/stale.so", "navmeshes/fixture", "navmeshes/.git"]):
            path = self.server / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
            if rel in pack.LINUX_PROGRAMS:
                path.chmod(0o755)
        git = mock.patch.object(pack, "git", side_effect=lambda server, command, *args: {
            "ls-files": "sql/test.sql\0sql/test.sql.bak\0",
            "status": "",
            "rev-parse": "123abc\n",
        }[command])
        git.start()
        self.addCleanup(git.stop)
        import macos_bundle

        def bundle(server, names, out):          # macos_bundle has its own tests
            for name in names + ["lib/libexample.1.dylib", "licenses/example/LICENSE"]:
                path = Path(out, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"bundled")
                path.chmod(0o755)
            return ["libexample.1.dylib"]

        staged = Path(scratch.name) / "staged"
        staged.mkdir()
        for patch in (mock.patch.object(macos_bundle, "server", side_effect=bundle),
                      mock.patch.object(tempfile, "mkdtemp", return_value=str(staged))):
            patch.start()
            self.addCleanup(patch.stop)

    def build(self, platform=None, tag=None):
        args = [tag or self.tag, "--server", str(self.server), "--out", str(self.out)]
        if platform:
            args.extend(["--platform", platform])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pack.main(args), 0)

    def verify_digest(self, suffix, sums):
        name = f"xi-forever-offline-server-{self.tag}-{suffix}"
        expected = hashlib.sha256((self.out / name).read_bytes()).hexdigest()
        self.assertEqual((self.out / sums).read_text(), f"{expected}  {name}\n")
        # (2026-12-19) a Windows zip also gets files-sha256.json (every file's SHA-256, for updates of changed files only)
        extra = {"files-sha256.json"} if name.endswith(".zip") else set()
        self.assertEqual({f.name for f in self.out.iterdir()}, {name, sums} | extra)
        return self.out / name

    def test_macos_archive(self):
        with mock.patch.object(pack.subprocess, "check_output", return_value="arm64\n") as probe, \
             mock.patch.object(pack, "bundle_libs", side_effect=AssertionError("unexpected Linux packaging")):
            self.build("macos")
        self.assertEqual(probe.call_count, 5)
        for call in probe.call_args_list:
            self.assertEqual(call.args[0][:2], ["lipo", "-archs"])
        target = self.verify_digest("macos-arm64.tar.gz", "SHA256SUMS-macos.txt")
        with tarfile.open(target) as archive:
            expected = pack.LINUX_PROGRAMS + ["settings/default/network.lua", "scripts/enum/job.codegen.lua",
                                             "sql/test.sql", "navmeshes/fixture", "VERSION.txt",
                                             "lib/libexample.1.dylib", "licenses/example/LICENSE"]
            self.assertCountEqual(archive.getnames(), [self.root + name for name in expected])
            for program in pack.LINUX_PROGRAMS:
                info = archive.getmember(self.root + program)
                self.assertEqual(archive.extractfile(info).read(), b"bundled")
                self.assertTrue(info.isfile())
                if sys.platform != "win32":
                    self.assertTrue(info.mode & 0o111)
            self.assertEqual(archive.extractfile(self.root + "VERSION.txt").read().decode(),
                             f"XI: Forever Offline server {self.tag}\ncommit 123abc\n")

    def test_darwin_default(self):
        with mock.patch.object(pack.sys, "platform", "darwin"), mock.patch.object(pack.os, "name", "posix"), \
             mock.patch.object(pack.subprocess, "check_output", return_value="x86_64 arm64"):
            self.build()
        self.verify_digest("macos-arm64.tar.gz", "SHA256SUMS-macos.txt")

    def test_wrong_cpu(self):
        with mock.patch.object(pack.subprocess, "check_output", return_value="x86_64\n"):
            with self.assertRaisesRegex(RuntimeError, "no arm64"):
                self.build("macos")
        self.assertFalse(self.out.exists())

    def test_non_macho_binary(self):
        with mock.patch.object(pack.subprocess, "check_output", side_effect=subprocess.CalledProcessError(1, "lipo")):
            with self.assertRaisesRegex(RuntimeError, "lipo"):
                self.build("macos")
        self.assertFalse(self.out.exists())

    def test_missing_program(self):
        (self.server / "xi_map").unlink()
        with self.assertRaisesRegex(RuntimeError, "xi_map is missing"):
            self.build("macos")

    def test_unsafe_tag(self):
        for tag in ("other", "v1.2/../v0.1", "v0.1\nfoo"):
            with self.subTest(tag=tag), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.build("macos", tag)
        self.assertFalse(self.out.exists())

    def test_windows_still_uses_zip_and_dlls(self):
        self.build("windows")
        target = self.verify_digest("win64.zip", "SHA256SUMS.txt")
        with zipfile.ZipFile(target) as archive:
            for name in pack.PROGRAMS + pack.DLLS:
                self.assertIn(self.root + name, archive.namelist())
            self.assertNotIn(self.root + "xi_map", archive.namelist())

    def test_linux_still_bundles_libraries(self):
        def bundle(server, dest):
            Path(dest).mkdir()
            (Path(dest) / "example.so").write_bytes(b"test")
            return ["example.so"]

        with mock.patch.object(pack, "bundle_libs", side_effect=bundle), \
             mock.patch.object(tempfile, "mkdtemp", return_value=str(self.server.parent)):
            self.build("linux")
        target = self.verify_digest("linux-x64.tar.gz", "SHA256SUMS-linux.txt")
        with tarfile.open(target) as archive:
            self.assertIn(self.root + "lib/example.so", archive.getnames())
            self.assertIn(self.root + "xi_map", archive.getnames())
            self.assertNotIn(self.root + "xi_map.exe", archive.getnames())


if __name__ == "__main__":
    unittest.main(verbosity=2)
