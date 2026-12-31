"""Offline checks for the kit's World Monitor. Never load a player's server or configuration."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

KIT = Path(__file__).resolve().parents[2]
MONITOR = KIT / "world-monitor"
sys.path.insert(0, str(KIT))
import launcher_logbundle as reports  # noqa: E402
import launcher_world_monitor as wm  # noqa: E402


class BundledMonitor(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.server = self.base / "server"
        self.modules = self.server / "modules"
        self.dest = self.modules / "custom/late/world_monitor"
        self.modules.mkdir(parents=True)
        self.init = self.modules / "init.txt"
        self.init.write_bytes(b"custom/late\n")
        self.ashita = self.base / "Ashita"
        self.script = self.ashita / "scripts/xiforever.txt"
        self.script.parent.mkdir(parents=True)
        self.script.write_bytes(b"")
        self.cfg = {"server_dir": str(self.server)}
        self.history = {"kill_log.lua", "player_trail.lua"}
        self.stock = {p.name for p in (MONITOR / "server-addon").glob("*.lua")}

    def prepare(self, setting=False):
        self.cfg[wm.SETTING] = setting
        return wm.prepare(str(KIT), self.cfg, str(self.ashita), "xiforever.ini")

    def installed(self):
        return {p.name for p in self.dest.glob("*.lua")}

    def test_upgrade_repeated_start_and_both_switches(self):
        self.assertIsNone(self.prepare())
        self.assertFalse(self.dest.exists())
        self.dest.mkdir(parents=True)
        for name in self.stock - self.history:
            (self.dest / name).write_bytes(b"-- previous kit")
        self.assertEqual(len(self.stock), 6)
        self.assertIn("Installed", self.prepare(True))
        self.assertEqual(self.installed(), self.stock)
        for name in self.stock:
            self.assertEqual((self.dest / name).read_bytes(), (MONITOR / "server-addon" / name).read_bytes())
        self.assertIn("up to date", self.prepare(True))
        self.script.write_bytes(b"/addon load worldmonitor\n")
        self.assertIn("up to date", self.prepare(False))
        self.script.write_bytes(b"")
        self.assertIn("paused", self.prepare(False))
        self.assertEqual(self.installed(), self.stock - self.history)
        self.assertIsNone(self.prepare(False))
        self.script.write_bytes(b"/addon load worldmonitor\n")
        self.assertIn("Installed", self.prepare(False))
        self.assertEqual(self.installed(), self.stock)
        self.script.write_bytes(b"")
        self.assertIn("paused", self.prepare(False))
        self.assertEqual(self.installed(), self.stock - self.history)
        self.assertEqual(self.init.read_bytes(), b"custom/late\n")

    def test_manual_install_and_edited_writer_are_preserved_on_disable(self):
        self.dest.mkdir(parents=True)
        shutil.copyfile(MONITOR / "server-addon/kill_log.lua", self.dest / "kill_log.lua")
        self.assertIn("Installed", self.prepare(True))
        edited = self.dest / "player_trail.lua"
        edited.write_bytes(b"-- local change")
        self.assertIsNone(self.prepare(False))
        self.assertEqual(self.installed(), self.stock)
        self.assertEqual(edited.read_bytes(), b"-- local change")

    def test_server_owned_feed_is_left_alone(self):
        own = self.dest.parent / "kill_log.lua"
        own.parent.mkdir(parents=True)
        own.write_bytes(b"-- server writer")
        self.prepare(True)
        self.assertEqual(self.installed(), self.stock - {"kill_log.lua"})
        self.prepare(False)
        self.assertEqual(own.read_bytes(), b"-- server writer")
        self.assertEqual(self.installed(), self.stock - self.history)

    def test_legacy_folder(self):
        self.init.write_bytes(b"# no late folder\n")
        self.dest = self.modules / "world_monitor"
        self.assertIn("Installed", self.prepare(True))
        self.assertEqual(self.installed(), self.stock)
        self.prepare(False)
        self.assertEqual(self.installed(), self.stock - self.history)
        self.prepare(True)
        self.assertEqual(self.init.read_text().splitlines().count("world_monitor"), 1)

    def test_troubleshooting_zip(self):
        logs = self.base / "logs"
        for rel in ("atlas/days/day.json.gz", "ATLAS/index.json", "stats/players.json", "stats/wiki/page", "online/settings.json",
                    "world_monitor_updates/backup/file.py", "world_monitor.log", "world-monitor.log", "map.log"):
            p = logs / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"log" if p.suffix == ".log" else b"private marker")
        report, _ = reports.make_bundle(str(self.base), str(self.server))
        with zipfile.ZipFile(report) as z:
            self.assertEqual(set(z.namelist()), {"about.txt", "setup.txt", "logs/world_monitor.log",
                                                 "logs/world-monitor.log", "logs/map.log"})
            for name in z.namelist():
                self.assertNotIn(b"private marker", z.read(name))
        self.assertTrue(reports.left_out(r"Stats\other.json"))
        self.assertTrue((logs / "atlas/days/day.json.gz").exists())

    def test_runtime_and_help(self):
        result = subprocess.run([sys.executable, str(MONITOR / "world_monitor.py"), "--kit", str(KIT),
                                 "--self-check"], capture_output=True, text=True, timeout=60,
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("self-check: ok", result.stdout)
        notes = json.loads((MONITOR / "world_monitor/commands_notes.json").read_bytes())
        self.assertIn("newyear", notes["commands"])
        self.assertEqual(notes["groups"]["Games and events"].count("newyear"), 1)
        for rel in ("index.html", "style.css", "data/zones.json", "tiles/overview.webp", "game/points.json"):
            self.assertTrue((MONITOR / "atlas/public" / rel).is_file(), rel)


class LivePlayers(unittest.TestCase):
    """Sharing with other players' maps starts off, and the version in BUNDLED.md is the one that is here."""

    def test_sharing_is_off_until_turned_on(self):
        sys.path.insert(0, str(MONITOR))
        self.addCleanup(sys.path.remove, str(MONITOR))
        import world_monitor_online as online
        sent = []
        with tempfile.TemporaryDirectory() as folder:
            me = {"name": "Tester", "job": "WAR", "zone": 100, "lvl": 5}
            live = online.Online(folder, lambda: [me], post=lambda *a: sent.append(a) or (200, {}, ""), cities=set())
            self.assertFalse(live.report()["share"])
            for now in (1000, 5000, 90000):
                live.tick(now)
            self.assertEqual(sent, [])
            self.assertEqual(os.listdir(folder), [])

    def test_version_noted(self):
        text = (MONITOR / "world_monitor.py").read_text(encoding="utf-8")
        version = text.split('\nVERSION = "', 1)[1].split('"', 1)[0]
        self.assertIn("World Monitor " + version, (MONITOR / "BUNDLED.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
