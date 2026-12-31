"""Exercise only temporary installs. XIFO_ERA_TEST_KIT optionally checks a local pack."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_client as client
import launcher_era_paths as paths
import launcher_setup as setup
import stack_mode

REL = Path("ROM/118/110.DAT")
AT = (8451 - 8192) * 0x1400 + 20


def table(cost):
    data = bytearray(512 * 0x1400)
    for item, fire in [(8450, 2), (8451, cost), (8452, 3), (8459, 2)]:
        start = (item - 8192) * 0x1400
        data[start:start + 24] = stack_mode._rot_enc(struct.pack("<I12xII", item, 3, fire))
    return bytes(data)


class Inhibitor(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.kit = Path(folder.name)
        self.game = self.kit / "game"
        self.dest = self.game / REL
        self.saved = self.kit / "dat-backup" / REL
        self.era = self.kit / "Era-DATs" / REL
        for path, data in ((self.dest, table(1)), (self.era, table(2))):
            path.parent.mkdir(parents=True)
            path.write_bytes(data)
        setup.install_era_dats(str(self.kit), str(self.game))
        self.digest = patch.object(client, "_ERA_PUPPET_SHA256", hashlib.sha256(table(2)).hexdigest())
        self.digest.start()
        self.addCleanup(self.digest.stop)

    def apply(self):
        return client.inhibitor_cost(str(self.kit), str(self.game))

    def test_first_play_and_repeat(self):
        # Distinguish the genuine original from the corrected era file.
        retail = b"different original"
        self.saved.write_bytes(retail)
        self.assertTrue(self.apply())
        setup.check_era_dats(str(self.kit), str(self.game), log=lambda msg: None)
        self.assertEqual(self.saved.read_bytes(), retail)
        self.assertEqual(self.dest.read_bytes(), table(1))
        self.assertEqual(self.era.read_bytes(), table(2))
        self.assertIsNone(self.apply())
        setup.record_era_state(str(self.kit), str(self.game))
        self.assertEqual(setup.check_era_dats(str(self.kit), str(self.game)), [])

    def test_game_update_still_backed_up(self):
        self.apply()
        update = table(1)[:-1] + b"X"
        self.dest.write_bytes(update)
        setup.check_era_dats(str(self.kit), str(self.game), log=lambda msg: None)
        self.assertEqual(self.saved.read_bytes(), update)
        self.assertTrue(self.apply())

    def test_play_order(self):
        def only_puppet(steps, game, log):
            names = [name for name, _ in steps]
            self.assertLess(names.index("Era-DATs in place"), names.index("Automaton Inhibitor"))
            self.assertLess(names.index("Item stacks"), names.index("Automaton Inhibitor"))
            return [dict(steps)["Automaton Inhibitor"]()]

        with patch.object(client, "run_steps", side_effect=only_puppet):
            client.apply_all(str(self.kit), str(self.game), "")
        self.assertEqual(self.dest.read_bytes(), table(1))

    def test_changed_and_unknown_tables_untouched(self):
        for data in (table(1), table(3), table(2)[:-1], table(2)[:-1] + b"X"):
            self.dest.write_bytes(data)
            self.assertIsNone(self.apply())
            self.assertEqual(self.dest.read_bytes(), data)

    def test_relocated_file(self):
        meta = self.kit / "client-patches" / "era_file_ids.json"
        meta.parent.mkdir()
        meta.write_text(json.dumps({"files": {REL.as_posix(): [77]}}))
        (self.game / "VTABLE.DAT").write_bytes(bytes(77) + b"\x01")
        (self.game / "FTABLE.DAT").write_bytes(bytes(154) + struct.pack("<H", 120 * 128 + 7))
        paths.apply(str(self.kit), str(self.game))
        self.assertTrue(self.apply())
        self.assertEqual((self.game / "ROM/120/7.DAT").read_bytes(), table(1))
        self.assertEqual(self.dest.read_bytes(), table(2))

    def test_replace_failure(self):
        with patch.object(os, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.apply()
        self.assertEqual(list(self.dest.parent.iterdir()), [self.dest])
        self.assertEqual(self.dest.read_bytes(), table(2))

    @unittest.skipUnless(os.environ.get("XIFO_ERA_TEST_KIT"), "optional local kit")
    def test_real_pack(self):
        self.digest.stop()
        root = Path(os.environ["XIFO_ERA_TEST_KIT"])
        source = (root / "Era-DATs" / REL).read_bytes()
        retail = (root / "dat-backup" / REL).read_bytes()
        self.era.write_bytes(source)
        self.saved.write_bytes(retail)
        self.dest.write_bytes(source)
        server = os.environ.get("XIF_SERVER_DIR")
        for modern in (True, False):
            if server:
                rows = stack_mode.overrides(server)
                self.assertTrue(rows)
                stack_mode.apply_dats(str(self.game), rows, modern)
            self.apply()
            setup.check_era_dats(str(self.kit), str(self.game), log=lambda msg: None)
            self.assertEqual(self.dest.read_bytes(), source[:AT] + stack_mode._rot_enc(b"\x01") + source[AT + 1:])
            self.assertEqual(self.saved.read_bytes(), retail)
            self.assertEqual(self.era.read_bytes(), source)


if __name__ == "__main__":
    unittest.main()
