"""Synthetic Mac preview packages. No real game, settings, database or downloads."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import assemble_preview as preview
import launcher_setup as setup
import launcher_update as update
import package_kit as pack

TAG = "v0.4.28"
KIT, SERVER = preview.mac.names(TAG)
ROOT = "XI Forever Offline Mac Preview " + TAG
LONG = "addons/" + "long" * 30 + "/example.lua"


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.dist = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.dist / "preview"
        self.kit = {"XI-Forever-Offline": b"launcher", preview.START: b"start", LONG: b"script",
                    "VERSION.txt": f"XI: Forever Offline {TAG}\ncommit abc\n".encode()}
        self.server = {p: b"server" for p in preview.PROGRAMS}
        self.server.update({"sql/sample.sql": b"sample", "VERSION.txt": f"XI: Forever Offline server {TAG}\n".encode()})
        self.write()

    def write(self, no_exec="", link=""):
        for name, files, top in [(KIT, self.kit, "XI Forever Offline/"),
                                 (SERVER, self.server, f"xi-forever-offline-server-{TAG}/")]:
            with tarfile.open(self.dist / name, "w:gz") as archive:
                for rel, content in files.items():
                    entry = tarfile.TarInfo(top + rel)
                    entry.mode = 0o644 if rel == no_exec else 0o755
                    if rel == link:
                        entry.type = tarfile.SYMTYPE
                        entry.linkname = "/"
                    else:
                        entry.size = len(content)
                    archive.addfile(entry, io.BytesIO(content))
        sums = "".join(f"{preview.sha256(self.dist / n)}  {n}\n" for n in (KIT, SERVER))
        (self.dist / preview.mac.SUMS).write_text(sums)

    def build(self, extras=None):
        return preview.assemble(TAG, self.dist, self.out, extras)

    def reports(self):
        folder = self.dist / "reports"
        folder.mkdir()
        (folder / "Apple-Addons.json").write_bytes(b'{"inventory":1}')
        (folder / "Apple-Addons.md").write_bytes(b"reference")
        (folder / "mac-manifest.json").write_bytes(b'{"files":{}}')
        plan = dict(inventory_sha256=preview.sha256(folder / "Apple-Addons.json"),
                    manifest_sha256=preview.sha256(folder / "mac-manifest.json"),
                    log_checked=False, plugins={"addons": {"present": None}}, addons={"example": {"files": "unchecked"}})
        (folder / "mac-plan.json").write_text(json.dumps(plan))
        (folder / "Results-private.json").write_bytes(b"private")
        (folder / "XI-Apple-Tests.zip").write_bytes(b"legacy")
        return folder

    def test_new_kit_refreshes_only_reference_files_and_preview_keeps_one_copy(self):
        reports = self.reports()
        (self.dist / pack.LINUX_EXE).write_bytes(b"launcher")
        daemon = self.dist / "lib" / "mariadb-macos" / "bin" / "mariadbd"
        daemon.parent.mkdir(parents=True)
        daemon.write_bytes(b"database")
        with patch.object(pack, "HERE", str(self.dist)), patch.object(pack, "tracked", return_value=[]), \
             patch.object(pack.subprocess, "run") as run, redirect_stdout(io.StringIO()):
            run.return_value.stdout = ""
            pack.main([TAG, "--platform", "macos", "--out", str(self.dist), "--mac-reports", str(reports)])
        with (self.dist / preview.mac.SUMS).open("a") as handle:
            handle.write(f"{preview.sha256(self.dist / SERVER)}  {SERVER}\n")
        installed = self.dist / "installed"
        old = installed / "Apple tests"
        old.mkdir(parents=True)
        (old / "Results-private.json").write_bytes(b"keep")
        (old / "mac-manifest.json").write_bytes(b"outdated")
        update._unpack_tar(self.dist / KIT, installed, log=lambda _: None)
        self.assertEqual((old / "Results-private.json").read_bytes(), b"keep")
        self.assertEqual((installed / pack.MAC_CHECKER).read_bytes(), pack.CHECKER)
        for name in pack.MAC_REPORTS:
            self.assertEqual((old / name).read_bytes(), (reports / name).read_bytes())
        (reports / "mac-manifest.json").write_bytes(b"old extras must not replace the new kit")
        with tarfile.open(self.build(reports)) as archive:
            names = archive.getnames()
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(archive.getmember(ROOT + "/" + pack.MAC_CHECKER).mode, 0o755)
            self.assertIn(ROOT + "/lib/mariadb-macos/bin/mariadbd", names)
            self.assertEqual(archive.extractfile(ROOT + "/Apple tests/mac-manifest.json").read(), b'{"files":{}}')
            self.assertEqual({n for n in names if "/Apple tests/" in n},
                             {ROOT + "/Apple tests/" + n for n in pack.MAC_REPORTS})

    def test_missing_stale_and_personal_reports_refused(self):
        folder = self.reports()
        plan = folder / "mac-plan.json"
        stored = json.loads(plan.read_bytes())
        for change in ({"log_checked": True}, {"plugins": {"addons": {"present": True}}}, {"manifest_sha256": "old"}):
            with self.subTest(change=change):
                plan.write_text(json.dumps({**stored, **change}))
                with self.assertRaisesRegex(ValueError, "fresh Mac"):
                    pack.mac_test_files(folder)
        (folder / "Apple-Addons.md").unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            pack.mac_test_files(folder)

    def test_reports_are_mac_only(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                pack.main([TAG, "--platform", platform, "--mac-reports", "reports"])

    def test_incomplete_or_unexpected_kit_reports_refused(self):
        for name, data in (("Apple tests/Results-private.json", b"private"),
                           ("Apple tests/mac-manifest.json", b"partial"), (pack.MAC_CHECKER, b"unexpected")):
            with self.subTest(name=name):
                self.kit[name] = data
                self.write(no_exec=name if name.startswith("Apple tests/") else "")
                with self.assertRaises(ValueError):
                    self.build()
                del self.kit[name]

    def test_unpacks_to_wizard_defaults(self):
        extras = self.dist / "extras"
        extras.mkdir()
        (extras / "Apple-Addons.md").write_bytes(b"test")
        (extras / "Apple-Addons.json").write_bytes(b"{}")
        (extras / "mac-manifest.json").write_bytes(b"{}")
        (extras / "personal.txt").write_bytes(b"excluded")
        result = self.build(extras)
        self.assertEqual(result.name, f"XI-Forever-Offline-{TAG}-macos-arm64-preview.tar.gz")
        sums = (self.out / "SHA256SUMS-preview.txt").read_text()
        self.assertEqual(sums, f"{hashlib.sha256(result.read_bytes()).hexdigest()}  {result.name}\n")
        with tarfile.open(result) as archive:
            self.assertTrue(all(m.name.startswith(ROOT + "/") and m.isfile() for m in archive))
            for name in ["XI-Forever-Offline", preview.START] + ["server/" + p for p in preview.PROGRAMS]:
                self.assertEqual(archive.getmember(ROOT + "/" + name).mode, 0o755)
            self.assertEqual(archive.extractfile(ROOT + "/" + LONG).read(), b"script")
            self.assertNotIn(ROOT + "/Apple tests/personal.txt", archive.getnames())
            command = archive.getmember(ROOT + "/Check Ashita Add-ons.command")
            self.assertEqual(command.mode, 0o755)
            self.assertIn(b'--record --out', archive.extractfile(command).read())
            self.assertEqual(archive.extractfile(ROOT + "/Apple tests/Apple-Addons.md").read(), b"test")
            archive.extractall(self.dist, filter="data")
        kit = self.dist / ROOT
        server = setup.default_layout(kit)["server_dir"]
        with patch.object(setup, "IS_WINDOWS", False):
            self.assertTrue(setup.valid_server(server))
        self.assertEqual(update.installed_version(kit), TAG)
        self.assertEqual(update.installed_version(server), TAG)

    def test_extras_are_optional_and_output_is_preserved(self):
        result = self.build()
        with tarfile.open(result) as archive:
            self.assertEqual(len(archive.getnames()), len(self.kit) + len(self.server))
        before = result.read_bytes()
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual(result.read_bytes(), before)

    def test_bad_checksum(self):
        (self.dist / SERVER).write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.build()
        self.assertFalse(self.out.exists())

    def test_mismatched_version(self):
        self.server["VERSION.txt"] = b"XI: Forever Offline server v0.4.27\n"
        self.write()
        with self.assertRaisesRegex(ValueError, "version"):
            self.build()
        self.assertFalse(list(self.out.iterdir()))

    def test_missing_sql_or_permissions(self):
        self.write(no_exec="xi_map")
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.build()
        del self.server["sql/sample.sql"]
        self.write()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.build()

    def test_reject_link(self):
        self.write(link="xi_map")
        with self.assertRaisesRegex(ValueError, "Unexpected archive entry"):
            self.build()

    def test_unsafe_duplicate_and_private_paths(self):
        for path in ("../file", "/file", "foo\\bar", "Server/xi_map", "Config.json", "version.txt", "prefix/drive_c"):
            with self.subTest(path=path):
                self.kit[path] = b"invalid"
                self.write()
                with self.assertRaises(ValueError):
                    self.build()
                del self.kit[path]


if __name__ == "__main__":
    unittest.main()
