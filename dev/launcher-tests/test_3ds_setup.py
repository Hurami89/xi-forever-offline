"""Set up my 3DS (launcher_3ds.py, 3ds/setup/make_data.py), with stand-in tools, game, downloads and SD card: nothing is
downloaded, and no game file is needed. The event reading is from Inamul_Hasan's #64. Run: python test_3ds_setup.py"""
import ast
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile
from unittest import mock

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_3ds as n3ds

MAKE = os.path.join(KIT, "3ds", "setup", "make_data.py")
SIZES = {"ui.pak": 400, "tables.bin": 8000, "gear.pak": 400}


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def fake_tools(folder, kind, fail_first=False):
    """A stand-in for one copy of the source: the names make_data.py uses, and what they would leave behind."""
    write(os.path.join(folder, "tools", "setup_3ds.py"), textwrap.dedent(f'''
        import os
        from pathlib import Path
        from types import SimpleNamespace
        KIND = {kind!r}
        HERE = Path(__file__).resolve().parent
        ROOT = HERE.parent
        OUT = ROOT / "build/3ds"
        DATA = OUT / "xinet"
        MADE = DATA / "made.json"
        class Failure(Exception):
            pass
        class ssFailure(Exception):
            pass
        def identify(game):
            if (Path(game) / "FFXiMain.dll").read_bytes() != b"december":
                raise ssFailure("This game version is not one XI on Anything knows yet")
            return "2026-12-03"
        ss = SimpleNamespace(Failure=ssFailure, identify=identify, prepared=lambda label, game: (ROOT / "ready").exists(),
                             is_game=lambda g: (Path(g) / "FFXiMain.dll").exists())
        def note(text): raise AssertionError("not replaced")
        emit = progress = say = note
        def log(*what):
            with open(ROOT / "ran.txt", "a") as f:
                f.write(" ".join(str(w) for w in what) + "\\n")
        def run(cmd, env=None, show=False):
            cmd = [str(c) for c in cmd]
            name = next(os.path.basename(c) for c in cmd if c.endswith(".py"))
            assert KIND == "game"
            log(name)
            if name == "prepare.py":
                (ROOT / "ready").write_text("")
            if name == "zonedump3ds.py":
                zones, out = cmd[cmd.index("--zones") + 1], Path(cmd[cmd.index("--out") + 1])
                print("  [###...]  50%  zone 100")
                if {fail_first!r}:
                    return
                for z in ("100", "235") if zones == "missing" else zones.split(","):
                    (out / f"z{{z}}.xz3").write_bytes(b"z" * 200)
        def build_pc_client():
            log("client"); note("building")
            return OUT / "pc/host64-dump.exe"
        def compress_dat():
            path = OUT / "lsb/compress.dat"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"c" * 2048)
            return path
        def dump_windows_default(): return 2
        def convert_data(game, label, a):
            assert KIND == "data" and label == "2026-12-03" and not a.redo_data and not a.wayfinder
            log("convert")
            DATA.mkdir(parents=True, exist_ok=True)
            for name, size in {SIZES!r}.items():
                (DATA / name).write_bytes(b"d" * size)
            MADE.write_text("{{}}")
            progress(1, 1, "gear")
        def copy_tree(pairs):
            import shutil
            for src, dst in pairs:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    ''').encode())
    write(os.path.join(folder, "tools", "card3ds.py"), textwrap.dedent('''
        import json, shutil, sys
        folder, to = sys.argv[2], sys.argv[sys.argv.index("--to") + 1]
        shutil.copytree(folder, to, dirs_exist_ok=True)
        print(json.dumps({"t": "done", "sent": 3}))
    ''').encode())


def ran(folder):
    try:
        with open(os.path.join(folder, "ran.txt"), encoding="utf-8") as handle:
            return handle.read().split()
    except OSError:
        return []


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kit = os.path.join(self.tmp, "kit")
        self.game = os.path.join(self.tmp, "game")
        self.sd = os.path.join(self.tmp, "sd")
        os.makedirs(self.sd)
        write(os.path.join(self.game, "FFXiMain.dll"), b"december")
        for rel in ("3ds/setup", "3ds/release"):
            shutil.copytree(os.path.join(KIT, *rel.split("/")), os.path.join(self.kit, *rel.split("/")),
                            ignore=shutil.ignore_patterns("__pycache__"))
        self.cfg = {"ffxi_client_dir": self.game}
        self.events = []

    def tools(self, **more):
        for name in n3ds.SOURCES:
            folder = n3ds.source_dir(self.kit, name)
            fake_tools(folder, name, **(more if name == "game" else {}))
            write(os.path.join(folder, "BUILD_ID"), b"stand-in")

    def make(self, *extra):
        cmd = [sys.executable, MAKE, "--game-tools", n3ds.source_dir(self.kit, "game"), "--data-tools", n3ds.source_dir(self.kit, "data"),
               "--game", self.game, "--out", n3ds.card_dir(self.kit), "--anywhere", *extra]
        return n3ds.run_events(cmd, self.events.append)


class MakeData(Folders):
    def setUp(self):
        super().setUp()
        real = subprocess.run
        # the packages the real tools need are not needed by the stand-ins
        for name in ("capstone", "pefile", "PIL"):
            write(os.path.join(self.tmp, "mods", name + ".py"))
        self.enterContext(mock.patch.dict(os.environ, {"PYTHONPATH": os.path.join(self.tmp, "mods")}))
        self.assertIs(real, subprocess.run)

    def test_the_whole_run_makes_a_card_the_checker_accepts(self):
        self.tools()
        done = self.make()
        self.assertEqual((done["game"], done["areas"]), ("2026-12-03", 2))
        self.assertEqual(n3ds.missing_files(self.kit, n3ds.card_dir(self.kit)), {})
        self.assertEqual([e["n"] for e in self.events if e["t"] == "step"], [1, 2, 3, 4, 5, 6])
        self.assertIn({"t": "progress", "done": 50, "total": 100, "detail": "zone 100"}, self.events)
        self.assertFalse(os.path.exists(os.path.join(n3ds.card_dir(self.kit), "3ds", "xinet", "made.json")))
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")), ["prepare.py", "client", "zonedump3ds.py", "zonedump3ds.py"])
        # again: nothing that is there is read or tested a second time, and a file of an older run goes away
        write(os.path.join(n3ds.card_dir(self.kit), "3ds", "xinet", "old.bin"))
        self.make()
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")).count("prepare.py"), 1)
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")).count("zonedump3ds.py"), 3)
        self.assertFalse(os.path.exists(os.path.join(n3ds.card_dir(self.kit), "3ds", "xinet", "old.bin")))

    def test_a_game_that_gives_no_area_stops_before_the_long_part(self):
        self.tools(fail_first=True)
        with self.assertRaisesRegex(n3ds.N3dsError, "first area could not be made"):
            self.make()
        self.assertEqual(ran(n3ds.source_dir(self.kit, "data")), [])

    def test_an_unknown_game_stops_at_once_with_its_reason(self):
        self.tools()
        write(os.path.join(self.game, "FFXiMain.dll"), b"january")
        with self.assertRaisesRegex(n3ds.N3dsError, "not one XI on Anything knows"):
            self.make()
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")), [])


class Source(Folders):
    def archive(self, files, top="xi-on-3dswitch-abc/"):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name, data in files.items():
                z.writestr(name if isinstance(name, zipfile.ZipInfo) else top + name, data)
        return out.getvalue()

    def get(self, blob, wanted=None):
        good = hashlib.sha256()
        for name, data in (("a.txt", b"one"), ("tools/setup_3ds.py", b"two")):
            good.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
        asked = []

        def download(url, path, log=None):
            asked.append(url)
            write(path, blob)
        with mock.patch.dict(n3ds.SOURCES, {"data": ("c" * 40, 1, wanted or good.hexdigest())}):
            try:
                return n3ds.get_source(self.kit, "data", self.events.append, download), asked
            finally:
                self.assertEqual([f for f in os.listdir(n3ds.home(self.kit)) if f.endswith((".zip", ".part"))], [])

    def test_the_files_are_checked_then_unpacked_once(self):
        blob = self.archive({"tools/setup_3ds.py": b"two", "a.txt": b"one"})
        folder, asked = self.get(blob)
        with open(os.path.join(folder, "tools", "setup_3ds.py"), "rb") as handle:
            self.assertEqual(handle.read(), b"two")
        self.assertEqual(asked, ["https://codeload.github.com/hasanzainul10/xi-on-3dswitch/zip/" + "c" * 40])
        self.assertEqual(self.get(b"never read")[1], [])

    def test_a_changed_broken_or_climbing_archive_leaves_nothing(self):
        link = zipfile.ZipInfo("xi-on-3dswitch-abc/a.txt")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for blob in (self.archive({"tools/setup_3ds.py": b"two", "a.txt": b"changed"}), b"not a zip", self.archive({}),
                     self.archive({"../a.txt": b"one"}), self.archive({"a:b.txt": b"one"}), self.archive({link: b"/etc"})):
            with self.assertRaises(n3ds.N3dsError):
                self.get(blob)
            self.assertEqual(os.listdir(n3ds.home(self.kit)), [])


class SetUp(Folders):
    def setUp(self):
        super().setUp()
        self.tools()
        self.made = []

        def make(cmd, on_event, procs=None):
            if cmd[1].endswith("make_data.py"):
                self.made.append(cmd)
                base = os.path.join(n3ds.card_dir(self.kit), "3ds")
                for name, size in SIZES.items():
                    write(os.path.join(base, "xinet", name), b"d" * size)
                write(os.path.join(base, "xinet", "compress.dat"), b"c" * 2048)
                write(os.path.join(base, "xizone", "zone.xz3"), b"z" * 200)
                return {"game": "2026-12-03", "areas": 2}
            return self.real(cmd, on_event, procs)
        self.real = n3ds.run_events
        self.enterContext(mock.patch.object(n3ds, "run_events", make))
        self.enterContext(mock.patch.object(n3ds, "python312", lambda: [sys.executable]))
        self.app = b"new app"
        refresh = n3ds.release_tools(self.kit)[0]
        self.enterContext(mock.patch.object(refresh, "download", lambda product: ("v0.5.7", self.app)))
        self.enterContext(mock.patch.object(refresh, "check_binary", lambda data: None))
        self.enterContext(mock.patch.object(n3ds.shutil, "disk_usage", lambda _p: mock.Mock(free=100 * 2 ** 30)))

    def test_one_press_makes_copies_and_adds_the_app(self):
        write(os.path.join(self.sd, "3ds", "xinet", "xifo-device.bin"), b"login")
        got = n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(got, {"app": "v0.5.7", "missing": []})
        with open(os.path.join(self.sd, "3ds", "XIFO-Hub", "XIFO-Hub.3dsx"), "rb") as handle:
            self.assertEqual(handle.read(), self.app)
        with open(os.path.join(self.sd, "3ds", "xinet", "xifo-device.bin"), "rb") as handle:
            self.assertEqual(handle.read(), b"login")
        # a second press copies only, and a game update makes the data again
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(len(self.made), 1)
        write(os.path.join(self.game, "FFXiMain.dll"), b"december and more")
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(len(self.made), 2)

    def test_the_card_can_come_later(self):
        self.assertEqual(n3ds.set_up(self.kit, self.cfg, None, self.events.append), {"app": None, "missing": []})
        self.assertEqual(os.listdir(self.sd), [])
        self.assertTrue(n3ds.data_ready(self.kit, self.cfg))

    def test_no_room_is_said_before_anything_starts(self):
        with mock.patch.object(n3ds.shutil, "disk_usage", lambda _p: mock.Mock(free=9 * 2 ** 30)):
            with self.assertRaisesRegex(n3ds.N3dsError, "9 GB free"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(self.made, [])
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        with mock.patch.object(n3ds.shutil, "disk_usage", lambda _p: mock.Mock(free=10)):
            with self.assertRaisesRegex(n3ds.N3dsError, "SD card needs"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(os.listdir(self.sd), [])

    def test_updating_the_app_alone(self):
        got = n3ds.update_app(self.kit, self.sd, self.events.append)
        self.assertEqual(got["app"], "v0.5.7")
        self.assertIn("3ds/xinet/gear.pak", got["missing"])
        with mock.patch.object(n3ds.release_tools(self.kit)[0], "download", side_effect=ValueError("no 3DS build yet")):
            with self.assertRaisesRegex(n3ds.N3dsError, "no 3DS build yet"):
                n3ds.update_app(self.kit, self.sd, self.events.append)

    def test_no_game_and_stop(self):
        with self.assertRaisesRegex(n3ds.N3dsError, "where your game is"):
            n3ds.set_up(self.kit, {}, self.sd, self.events.append)
        procs = n3ds.Procs()
        n3ds.stop(procs)
        with self.assertRaisesRegex(n3ds.N3dsError, "Stopped"):
            self.real([sys.executable, "-c", "print(1)"], self.events.append, procs)


class Small(unittest.TestCase):
    def events(self, body):
        got = []
        return n3ds.run_events([sys.executable, "-c", body], got.append), got

    def test_reading_the_tools_lines(self):
        done, got = self.events("import json\nprint(json.dumps({'t': 'step', 'n': 1, 'of': 7, 'name': 'x'}))\nprint('plain')\n"
                                "print(json.dumps({'t': 'done', 'card': 'X'}))")
        self.assertEqual(done["card"], "X")
        self.assertEqual([e["t"] for e in got], ["step", "note", "done"])
        for body, reason in (("import json\nprint(json.dumps({'t': 'error', 'text': 'no game'}))\nraise SystemExit(1)", "no game"),
                             ("raise SystemExit(3)", "3"), ("import json\nprint(json.dumps({'t': 'stopped'}))", "carry on")):
            with self.assertRaisesRegex(n3ds.N3dsError, reason):
                self.events(body)

    def test_only_a_drive_is_a_card(self):
        self.assertEqual(n3ds.card_root("e:/"), "E:\\")
        self.assertEqual(n3ds.card_root("E:"), "E:\\")
        for bad in ("E:/3ds", "/media/card", "", None, "\\\\pc\\share"):
            self.assertIsNone(n3ds.card_root(bad))

    def test_the_data_is_for_the_app_the_hub_ships(self):
        with open(os.path.join(KIT, "3ds", "game", "apply.py"), encoding="utf-8") as handle:
            pin = re.search(r'^REVISION = "([0-9a-f]{40})"', handle.read(), re.M).group(1)
        self.assertEqual(n3ds.SOURCES["data"][0], pin)

    def test_the_kit_carries_every_file(self):
        """The release builds see the modules, and git the files, which is what the player zip is made of."""
        with open(os.path.join(KIT, ".gitignore"), encoding="utf-8") as handle:
            allowed = handle.read()
        for line in ("!/launcher_3ds.py", "!/launcher_3ds_gui.py", "!/3ds/setup/"):
            self.assertIn(line, allowed)
        for script in ("build_release.ps1", "build_release.sh"):
            with open(os.path.join(KIT, script), encoding="utf-8") as handle:
                self.assertIn("launcher_3ds_gui", handle.read())

    def test_the_window_uses_names_that_exist(self):
        """This PC may have no Tk: read the window's code instead of opening it."""
        with open(os.path.join(KIT, "launcher_3ds_gui.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        used = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "n3ds"}
        self.assertEqual([name for name in used if not hasattr(n3ds, name)], [])
        made = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
        for name in ("find_cards", "other_card", "start", "start_app", "stop", "close", "pump", "show", "log", "finished"):
            self.assertIn(name, made)


if __name__ == "__main__":
    unittest.main()
