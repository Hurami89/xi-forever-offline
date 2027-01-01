"""(2026-12-27, Discord 4001) A log bundle carries VanaCore's own logs and says which client ran the game. Offline: a made-up
kit in a temporary folder.
  python dev/launcher-tests/test_vanacore_bundle.py"""
import os
from pathlib import Path
import random
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_logbundle as reports  # noqa: E402

VANACORE = "  Starting the game through VanaCore (experimental; OPTIONS > Downloads switches back to Ashita)...\n"
ASHITA = "  Starting the game through Ashita...\n"
ON = {"game_client": "vanacore"}


class VanaCoreBundle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kit = Path(temp.name)
        self.put("Ashita/logs/old.txt", b"ashita session", -90000)
        self.put("logs/launcher.log", b"2026-12-26 15:00:00" + ASHITA.encode())

    def put(self, rel, data, offset=0):
        path = self.kit / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        stamp = 1700000000 + offset
        os.utime(path, (stamp, stamp))

    def install(self):
        self.put("VanaCore/VanaCore.exe", b"MZ")
        self.put("VanaCore/config/vanacore.ini", b'password="secret"')

    def starts(self, *lines):
        self.put("logs/launcher.log", "".join(f"2026-12-26 16:0{i}:00{line}" for i, line in enumerate(lines)).encode())

    def bundle(self, cfg=None):
        path, _ = reports.make_bundle(str(self.kit), str(self.kit / "server"), ashita_dir=str(self.kit / "Ashita"),
                                      now=time.localtime(1700000000),
                                      vanacore_dir=reports.vanacore_folder(str(self.kit), cfg or {}))
        self.assertLess(os.path.getsize(path), reports.ZIP_LIMIT)
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            files = {n: z.read(n) for n in z.namelist()}
        return files, files["about.txt"].decode()

    def test_session_logs_and_client(self):
        self.install()
        self.starts(ASHITA, VANACORE)
        self.put("VanaCore/logs/a.log", b"older", -50)
        self.put("VanaCore/logs/sub/b.log", b"newest", 5)
        self.put("VanaCore/logs/state.bin", b"not a log")
        self.put("thirdparty-state.json", b"{}")
        files, about = self.bundle(ON)
        self.assertEqual({n for n in files if n.startswith("vanacore/")}, {"vanacore/logs/a.log", "vanacore/logs/sub/b.log"})
        self.assertEqual(files["vanacore/logs/sub/b.log"], b"newest")
        self.assertIn("the last game start went through VanaCore", about)
        self.assertIn("client: 2026-12-26 16:01:00 VanaCore\nclient: 2026-12-26 16:00:00 Ashita\n", about)
        self.assertIn("vanacore: 2 of 2 log(s)", about)
        self.assertIn("ashita: NOT from the last game start", about)
        self.assertFalse([n for n, data in files.items() if b"secret" in data])

    def test_ashita_only_is_unchanged(self):
        for cfg in ({}, ON):                                # (switched on but not installed: Ashita starts)
            files, about = self.bundle(cfg)
            self.assertEqual(set(files), {"logs/launcher.log", "ashita/logs/old.txt", "about.txt", "setup.txt"})
            self.assertNotIn("anaCore", about)
            self.assertNotIn("client:", about)
            self.assertNotIn("NOT from", about)
        self.install()                                      # installed, never used
        self.put("VanaCore/logs/a.log", b"x")
        self.assertNotIn("vanacore/logs/a.log", self.bundle()[0])

    def test_switched_back_after_a_crash(self):
        self.install()
        self.put("VanaCore/logs/a.log", b"the crash")
        self.starts(VANACORE, ASHITA)
        files, about = self.bundle({})
        self.assertIn("vanacore/logs/a.log", files)
        self.assertIn("the last game start went through Ashita", about)
        self.assertNotIn("NOT from", about)

    def test_vanacore_that_fell_back(self):
        self.install()
        self.starts(VANACORE, "  VanaCore could not be started (x) - starting the game through Ashita instead.\n")
        about = self.bundle(ON)[1]
        self.assertIn("the last game start went through Ashita", about)
        self.assertIn("vanacore: no logs in VanaCore\\logs yet", about)

    def test_vana_client(self):
        self.install()
        self.starts(VANACORE, "  Game is running in vana-client. Closing it will stop the servers.\n")
        about = self.bundle({"game_client": "vana"})[1]
        self.assertIn("the last game start went through vana-client", about)
        self.assertIn("ashita: NOT from the last game start", about)

    def test_no_start_and_no_launcher_log(self):
        self.install()
        (self.kit / "logs/launcher.log").unlink()
        self.assertIn("no game start in launcher.log", self.bundle(ON)[1])

    def test_big_and_many_logs_stay_under_the_limit(self):
        self.install()
        self.starts(VANACORE)
        noise = random.Random(4001)
        with patch.object(reports, "FILE_TAIL", 300_000), patch.object(reports, "VANACORE_TAIL", 1_000_000), \
                patch.object(reports, "ZIP_LIMIT", 900_000):
            for i in range(14):
                line = b"%02d " % i + noise.randbytes(40).hex().encode() + b"\n"
                self.put(f"VanaCore/logs/{i:02}.log", b"".join(line[:3] + noise.randbytes(40).hex().encode() + b"\n" for _ in range(5000)), i)
            files, about = self.bundle(ON)
        mine = sorted(n for n in files if n.startswith("vanacore/"))
        self.assertIn("vanacore/logs/13.log", mine)
        self.assertNotIn("vanacore/logs/03.log", mine)
        self.assertLessEqual(sum(len(files[n]) for n in mine), 1_000_000)
        self.assertTrue(files["vanacore/logs/13.log"].startswith(b"13 "), "cut on a whole line")
        self.assertIn("vanacore/logs/13.log: only its last", about)
        self.assertIn("logs/launcher.log", files)

    def test_vana_selection_is_not_ashita(self):
        setup = reports.setup_lines(self.kit, {"game_client": "VANA", "game_pass": "secret"})
        self.assertEqual(setup[0], "Client: vana-client")
        self.assertNotIn("secret", str(setup))

    def test_vana_without_a_vanacore_install(self):
        self.starts(ASHITA, "  Game is running in vana-client. Closing it will stop the servers.\n")
        about = self.bundle({"game_client": "vana"})[1]
        self.assertIn("the last game start went through vana-client", about)
        self.assertIn("ashita: NOT from the last game start", about)
        self.assertNotIn("VanaCore is installed", about)

    def test_ashita_fallback_and_no_vanacore_install(self):
        self.starts(ASHITA)
        setup = reports.setup_lines(self.kit, ON)
        path, notes = reports.make_bundle(str(self.kit), str(self.kit / "server"), setup=setup)
        with zipfile.ZipFile(path) as archive:
            about = archive.read("about.txt").decode()
        self.assertIn("Client: VanaCore", about)
        self.assertIn("the last game start went through Ashita", about)
        self.assertNotIn("VanaCore is installed", about)

    def test_kit_side_client_logs_also_blank_login(self):
        for name in ("logs/VanaCore.log", "logs/old/vanacore.log", "logs/launcher.log"):
            self.put(name, b"test --user fixture --pass hidden end")
        self.put("logs/old/vanacore.ini", b"private")
        self.put("logs/config.json", b"private")
        files, _ = self.bundle()
        for name in ("logs/VanaCore.log", "logs/old/vanacore.log", "logs/launcher.log"):
            self.assertEqual(files[name], b"test --user *** --pass *** end")
            self.assertEqual((self.kit / name).read_bytes(), b"test --user fixture --pass hidden end")
        self.assertNotIn("logs/old/vanacore.ini", files)
        self.assertNotIn("logs/config.json", files)

    def test_noisy_map_log_keeps_the_latest_complete_lines(self):
        rng = random.Random(17)
        lines = [rng.randbytes(100).hex().encode() + b"\n" for _ in range(3000)]
        raw = b"".join(lines) + b"LAST TIMEOUT\n"
        self.put("server/log/map-server.log", raw)
        with patch.object(reports, "ZIP_LIMIT", 180000):
            files, about = self.bundle()
        data = files["server-log/map-server.log"]
        self.assertTrue(data.endswith(b"LAST TIMEOUT\n"))
        self.assertTrue(raw.endswith(data))
        self.assertLess(len(data), len(raw))
        self.assertIn(data.splitlines()[0] + b"\n", lines)
        self.assertIn("shortened", about)
        self.assertEqual((self.kit / "server/log/map-server.log").read_bytes(), raw)

    def test_recent_map_and_client_failures_survive_together_under_pressure(self):
        rng = random.Random(18)
        lines = b"".join(rng.randbytes(100).hex().encode() + b"\n" for _ in range(3000))
        self.put("server/log/map-server.log", lines + b"10:22:00 map timeout\n")
        self.put("Ashita/logs/current.txt", lines + b"--user fixture --password hidden\n10:22:01 fault\n")
        self.put("logs/launcher.log", lines + b"10:22:02 game closed\n")
        with patch.object(reports, "ZIP_LIMIT", 180000):
            files, about = self.bundle()
        self.assertTrue(files["server-log/map-server.log"].endswith(b"10:22:00 map timeout\n"))
        self.assertTrue(files["ashita/logs/current.txt"].endswith(b"--user *** --password ***\n10:22:01 fault\n"))
        self.assertTrue(files["logs/launcher.log"].endswith(b"10:22:02 game closed\n"))
        self.assertIn("current.txt shortened", about)
        self.assertNotIn(b"hidden", files["ashita/logs/current.txt"])
        self.assertIn(b"hidden", (self.kit / "Ashita/logs/current.txt").read_bytes())

    def test_noisy_vanacore_keeps_its_last_session_error(self):
        self.install()
        self.starts(VANACORE)
        rng = random.Random(19)
        lines = b"".join(rng.randbytes(100).hex().encode() + b"\n" for _ in range(3000))
        self.put("VanaCore/logs/session.log", lines + b"--user test --pass dummy\nLAST FAULT\n")
        with patch.object(reports, "ZIP_LIMIT", 165000):
            files, about = self.bundle(ON)
        self.assertTrue(files["vanacore/logs/session.log"].endswith(b"--user *** --pass ***\nLAST FAULT\n"))
        self.assertIn("session.log shortened", about)

    def test_single_huge_line_is_omitted_instead_of_sliced(self):
        self.put("server/log/map-server.log", random.Random(33).randbytes(200000).hex().encode())
        with patch.object(reports, "ZIP_LIMIT", 120000):
            files, about = self.bundle()
        self.assertNotIn("server-log/map-server.log", files)
        self.assertIn("left out", about)

    def test_first_explicit_disconnect_is_retained_even_under_zip_pressure(self):
        self.install()
        self.starts(VANACORE)
        first = b"[2026-12-26 17:42:11] FFXI-4001 --pass secret\n"
        noise = random.Random(55)
        rest = b"".join(noise.randbytes(100).hex().encode() + b"\n" for _ in range(2500))
        self.put("VanaCore/logs/session.log", first + rest + b"17:43:00 FFXI-4001\n")
        self.put("Ashita/logs/latest.txt", b"server 54001 FFXI-40011\n")
        self.put("Ashita/logs/old.txt", first, -1)
        with patch.object(reports, "ZIP_LIMIT", 180000):
            files, about = self.bundle(ON)
        self.assertNotIn(b"17:42:11", files["vanacore/logs/session.log"])
        self.assertIn("VanaCore log sample: first FFXI-4001 marker at 17:42:11.", about)
        self.assertNotIn("Ashita log sample:", about)
        self.assertNotIn("secret", about)

    def test_separate_3001_4001_and_map_timeout_markers_without_private_text(self):
        self.put("logs/vana-client.log", b"12:07:01 ffxi-3001 --pass private\n12:07:03 FFXI-4001\n"
                 b"12:07:05 FFXI-3001\n")
        self.put("logs/old/vana-client.log", b"09:12:00 FFXI-4001 --user private\n")
        self.put("logs/ashita-gm.log", b"12:09:01 FFXI-30010 --user private\n")
        self.put("Ashita/logs/current.txt", b"[12:04:51] FFXI-3001 user private\n", 10)
        self.put("logs/xi_map.log", b"[12/31/26 12:05:01:400][map][info] [map-timeout] age=62s limit=60s\n"
                 b"2026/12/31 12:08:03:120 | map | [map-timeout] age=64s limit=60s character=true otherMap=false\n"
                 b"12:12:12 [map-timeout] age=private limit=1s\n")
        files, about = self.bundle({"game_client": "vana"})
        self.assertIn("vana-client log sample: first FFXI-3001 marker at 12:07:01.", about)
        self.assertIn("vana-client log sample: first FFXI-4001 marker at 12:07:03.", about)
        self.assertIn("Ashita log sample: first FFXI-3001 marker at 12:04:51.", about)
        self.assertIn("latest map timeout at 12:08:03, age 64s, limit 60s.", about)
        for other in ("private", "12:07:05", "12:05:01", "12:09:01", "12:12:12", "09:12:00", "otherMap"):
            self.assertNotIn(other, about)
        for name in ("logs/vana-client.log", "logs/old/vana-client.log", "logs/ashita-gm.log"):
            self.assertNotIn(b"private", files[name])

    def test_classic_clock_and_unrecognized_prefix(self):
        self.assertEqual(reports._map_timeout_note(b"[12/31/26 12:05:01:400][map][info] [map-timeout] age=62s limit=60s"),
                         ["xi_map.log sample: latest map timeout at 12:05:01, age 62s, limit 60s."])
        self.assertEqual(reports._disconnect_note(b"private 12:12:12 FFXI-3001", "Ashita"),
                         ["Ashita log sample: first FFXI-3001 marker."])

    def test_tail_keeps_a_complete_first_line_and_discards_a_partial_login(self):
        path = self.kit / "logs/launcher.log"
        line = b"00:12:23 FFXI-4001\n"
        path.write_bytes(b"previous\n" + line)
        self.assertEqual(reports.tail(path, len(line)), (line, True))
        path.write_bytes(b"--pass " + b"x" * 6000 + b" hidden\n" + line)
        self.assertEqual(reports.tail(path, 5000), (line, True))

    def test_support_profile_never_exports_names_or_script_text(self):
        cfg = {"ashita_dir": str(self.kit / "Ashita"), "ashita_boot": "test.ini"}
        self.put("Ashita/config/boot/test.ini", b"[ashita.boot]\nscript=test.txt\n[ashita.polplugins]\npivot=1\n")
        self.put("Ashita/config/pivot/pivot.ini", b"[overlays]\n0=SecretPack\n1=Personal\n3=Missing\n")
        self.put("Ashita/scripts/test.txt", b"/load TrueFPS\n/addon load fps\n#/addon load Port\n/echo Secret\n")
        setup = "\n".join(reports.setup_lines(self.kit, cfg))
        self.assertIn("XIPivot on, configured overlays 2", setup)
        self.assertIn("TrueFPS plugin, fps add-on", setup)
        for private in ("Secret", "Personal", "Port", "test.txt", str(self.kit)):
            self.assertNotIn(private, setup)
        self.assertEqual(reports._ashita_settings(dict(cfg, ashita_boot="../test.ini")), [])
        self.assertEqual((self.kit / "Ashita/scripts/test.txt").read_bytes().count(b"/echo Secret"), 1)

    def test_login_is_blanked(self):
        out = reports.blank_login(b'run --user nick --pass "a b" --lang EU\npassword = hunter2\n{"password": "x y", "a": 1}\nbypass --passive 3')
        self.assertEqual(out, b'run --user *** --pass *** --lang EU\npassword = ***\n{"password": ***, "a": 1}\nbypass --passive 3')


if __name__ == "__main__":
    unittest.main()
