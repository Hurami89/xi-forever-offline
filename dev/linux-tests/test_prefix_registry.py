"""Run with python dev/linux-tests/test_prefix_registry.py. No network, Wine or game files."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_linux as ll


class LinuxPrefixRegistry(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kit = Path(temp.name)
        self.prefix = self.kit / "prefix"
        (self.prefix / "drive_c").mkdir(parents=True)
        (self.prefix / ll.VC_STAMP).touch()
        self.ini = self.kit / "Ashita/config/sandbox/sandbox.registry.ini"
        self.ini.parent.mkdir(parents=True)
        self.original = '[PlayOnlineUS\\\\InstallFolder$]\n0001="A"\n'
        self.ini.write_text(self.original, encoding="utf-8")
        self.cfg = {"ashita_dir": str(self.kit / "Ashita"), "ffxi_client_dir": str(self.kit / "Game")}
        self.run = Mock(return_value=0)
        mac_flag = patch.object(ll, "IS_MAC", False)
        mac_flag.start()
        self.addCleanup(mac_flag.stop)

    def prepare(self):
        return ll.prepare_prefix(str(self.kit), self.cfg, log=lambda _: None, run=self.run)

    def test_same_length_change_reimports_once(self):
        self.assertTrue(self.prepare())
        self.assertFalse(self.prepare())
        self.ini.write_text(self.original.replace('"A"', '"B"'), encoding="utf-8")
        self.assertTrue(self.prepare())
        self.assertIn('"0001"="B"', (self.prefix / ll.REGISTRY_FILE).read_text(encoding="utf-16"))
        self.assertFalse(self.prepare())
        self.assertEqual(self.run.call_count, 2)
        self.assertTrue(all(c.args[0][1] == "/S" for c in self.run.call_args_list))

    def test_legacy_stamp_reimports_once(self):
        old = {**ll.wanted_state(str(self.kit), self.cfg), "registry": len(self.original)}
        (self.prefix / ll.PREFIX_STAMP).write_text(json.dumps(old), encoding="utf-8")
        self.assertTrue(self.prepare())
        self.assertFalse(self.prepare())
        self.run.assert_called_once()

    def test_failed_reimport_is_retried(self):
        self.assertTrue(self.prepare())
        self.ini.write_text(self.original.replace('"A"', '"C"'), encoding="utf-8")
        self.run.return_value = 1
        with self.assertRaises(RuntimeError):
            self.prepare()
        self.run.return_value = 0
        self.assertTrue(self.prepare())
        self.assertFalse(self.prepare())
        self.assertEqual(self.run.call_count, 3)

    def test_failed_creation_that_left_drive_c_is_retried_before_import(self):
        drive = self.prefix / "drive_c"
        drive.rmdir()
        def interrupted(args, **kwargs):
            self.assertEqual(args, ["createprefix"])
            drive.mkdir()
            (drive / "keep.txt").write_text("saved")
            return 1
        self.run.side_effect = interrupted
        with self.assertRaisesRegex(RuntimeError, "Proton"):
            self.prepare()
        self.assertFalse((self.prefix / ll.PREFIX_STAMP).exists())
        self.run.side_effect = None
        self.assertTrue(self.prepare())
        self.assertFalse(self.prepare())
        self.assertEqual([c.args[0] for c in self.run.call_args_list[:2]], [["createprefix"]] * 2)
        self.assertEqual(self.run.call_count, 3)
        self.assertEqual((drive / "keep.txt").read_text(), "saved")

    def test_timeout_leaves_retry_pending_even_with_an_old_ready_stamp(self):
        drive = self.prefix / "drive_c"
        drive.rmdir()
        (self.prefix / ll.PREFIX_STAMP).write_text(json.dumps(ll.wanted_state(str(self.kit), self.cfg)))
        def interrupted(args, **kwargs):
            drive.mkdir()
            raise TimeoutError("interrupted")
        self.run.side_effect = interrupted
        with self.assertRaises(TimeoutError):
            self.prepare()
        self.run.side_effect = None
        self.assertTrue(self.prepare())
        self.assertEqual(self.run.call_args_list[1].args[0], ["createprefix"])
        self.assertFalse(self.prepare())


if __name__ == "__main__":
    unittest.main()
