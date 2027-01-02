"""Set up my 3DS (launcher_3ds.py, 3ds/setup/make_data.py), with stand-in tools, game, downloads and SD card: nothing is
downloaded, and no game file is needed. The event reading is from Inamul_Hasan's #64. Run: python test_3ds_setup.py"""
import ast
import concurrent.futures
import hashlib
import io
import json
import os
import re
import runpy
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path
from unittest import mock

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_3ds as n3ds

MAKE = os.path.join(KIT, "3ds", "setup", "make_data.py")
# Synthetic zone. The 68-byte header declares the exact geometry extent.
ZONE = struct.pack("<8s9f6I", b"XZ3P0002", *([0] * 12), 128, 144, 56).ljust(200, b"\0")
SIZES = {"ui.pak": 400, "tables.bin": 8000, "gear.pak": 400}


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def fake_tools(folder, kind, fail_first=False, control=None):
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
                control = {control!r}
                if control == "reserved":
                    import socket
                    from contextlib import ExitStack
                    base = int(cmd[cmd.index("--control-port") + 1])
                    count = int(cmd[cmd.index("--windows") + 1])
                    assert 54310 not in range(base, base + count)
                    with ExitStack() as stack:
                        for i in range(count):
                            worker = stack.enter_context(socket.socket())
                            worker.bind(("127.0.0.1", base + i))
                    control = None
                # The pinned dumper ignores *any* existing pack unless asked to redo it.
                if zones == "missing":
                    assert "--redo" not in cmd
                elif "--redo" not in cmd and all((out / f"z{{z}}.xz3").exists() for z in zones.split(",")):
                    print("every zone asked for has a pack already")
                    return
                if control == "disabled":
                    assert os.getenv("FFXI_ADDONS") == "0"
                    if (env or os.environ).get("FFXI_ADDONS") == "0":
                        print("window 1: the game did not start: no control port on 54310")
                        return
                    control = None
                if zones == "235" and control in ("login", "empty", "stale", "bind", "taken", "unknown", "memory", "dll", "cert"):
                    assert cmd[cmd.index("--windows") + 1] == "1"
                    if control == "taken":
                        print("window 1: the game did not start: the control port 54310 is taken: is another game still running?")
                        return
                    if control != "stale":
                        dest = OUT / "dumps/client.log"
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        if control == "cert":
                            dest.with_name("server.log").write_bytes(b"no certificate (PRIVATE_USERNAME): the auth port is off")
                            control = "login"
                        dest.write_bytes({{
                            "login": b"sign-in failed: PRIVATE_USERNAME",
                            "bind": b"[addons] control: cannot listen on 127.0.0.1:54310: PRIVATE_USERNAME",
                            "empty": b"",
                            "memory": b"cannot reserve the guest window",
                            "dll": b"FFXiMain's DllMain failed",
                            "unknown": b"\\xffPRIVATE_USERNAME",
                        }}[control])
                    for _ in range(4):
                        print("window 1: the game did not start: no control port on 54310: is FFXI_CONTROL set and the game running?")
                    print("window 1: the game stopped too often")
                    print("0 packs made")
                    print("no pack for zone 235")
                    return
                if control in ("silent", "truncated") and zones == "235":
                    marker = ROOT / "tested"
                    if marker.exists():
                        assert cmd[cmd.index("--windows") + 1] == "1"
                    else:
                        marker.write_text("once")
                        if control == "silent":
                            return
                    if control == "truncated":
                        (out / "z235.xz3").write_bytes(b"z" * 67)
                        return
                elif control and zones == "235":
                    assert Path(cmd[cmd.index("--game") + 1], "FFXiMain.dll").is_file()
                    print("window 1: the game did not start: no control port on 54310: is FFXI_CONTROL set?")
                    if control == "error":
                        raise Failure("stopped too often")
                    if control == "short":
                        (out / "z235.xz3").write_bytes(b"z" * 67)
                        return
                if {fail_first!r}:
                    return
                for z in ("100", "235") if zones == "missing" else zones.split(","):
                    short = z == "100" and (control == "late" or (control == "retry" and zones == "missing"))
                    (out / f"z{{z}}.xz3").write_bytes({ZONE!r}[:67 if short else 200])
        def build_pc_client():
            log("client"); note("building")
            return OUT / "pc/host64-dump.exe"
        def compress_dat():
            path = OUT / "lsb/compress.dat"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"c" * 2048)
            return path
        def dump_windows_default(): return 4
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
            write(os.path.join(folder, "BUILD_ID"), (n3ds.SOURCES[name][0] + "\n").encode("ascii"))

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
            write(os.path.join(self.tmp, "mods", name + ".py"), b"")
        self.enterContext(mock.patch.dict(os.environ, {"PYTHONPATH": os.path.join(self.tmp, "mods")}))
        self.assertIs(real, subprocess.run)

    def test_cancelled_queue_does_not_hide_the_first_converter_error(self):
        maker = runpy.run_path(MAKE)

        class ConverterFailed(Exception):
            pass

        first = ConverterFailed("gear3ds.py failed. See build/3ds/setup.log")
        tool = maker["SimpleNamespace"](Failure=ConverterFailed, run=mock.Mock(side_effect=first))
        saved = tool.run
        args = maker["SimpleNamespace"](game=self.game, label="fixture", jobs=1)

        def convert_data(*_):
            # 7ab333d cancels waiting tasks, then calls result() on each.
            queued = concurrent.futures.Future()
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                try:
                    pool.submit(tool.run, ["gear3ds.py"]).result()
                except ConverterFailed:
                    queued.cancel()
                queued.result()

        tool.convert_data = convert_data
        with mock.patch.dict(maker["convert"].__globals__, emit=mock.Mock()):
            with self.assertRaises(ConverterFailed) as caught:
                maker["convert"](tool, args)
            self.assertIs(caught.exception, first)
            self.assertIs(tool.run, saved)
            # Cancellation without a failed converter must stay a cancellation.
            tool.convert_data = mock.Mock(side_effect=concurrent.futures.CancelledError)
            with self.assertRaises(concurrent.futures.CancelledError):
                maker["convert"](tool, args)
            self.assertIs(tool.run, saved)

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
        with self.assertRaisesRegex(n3ds.N3dsError, r"first area could not be made.*z235\.xz3.*missing.*Python"):
            self.make()
        self.assertEqual(ran(n3ds.source_dir(self.kit, "data")), [])
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")).count("zonedump3ds.py"), 2)

    def test_silent_first_area_gets_one_single_window_retry(self):
        self.tools(control="silent")
        self.assertEqual(self.make()["areas"], 2)
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")),
                         ["prepare.py", "client", "zonedump3ds.py", "zonedump3ds.py", "zonedump3ds.py"])
        self.assertTrue(any("one window" in e.get("text", "") for e in self.events))

    def test_private_dump_can_load_control_with_player_addons_off(self):
        self.tools(control="disabled")
        with mock.patch.dict(os.environ, {"FFXI_ADDONS": "0"}):
            self.assertEqual(self.make()["areas"], 2)
            self.assertEqual(os.getenv("FFXI_ADDONS"), "0")

    def test_private_dump_finds_git_openssl_for_first_login(self):
        maker = runpy.run_path(MAKE)
        tool = mock.Mock()
        tool.HERE = Path(self.tmp)
        tool.dump_windows_default.return_value = 1
        tool.compress_dat.return_value = tool.HERE / "compress.dat"
        args = maker["SimpleNamespace"](jobs=1, zones="235", zones_out=self.tmp, game=self.game, client="fixture")
        git = tool.HERE / "Program Files/Git/mingw64/bin"
        env = {"ProgramFiles": str(tool.HERE / "Program Files"), "ProgramW6432": str(tool.HERE / "Program Files"),
               "PATH": "original", "FFXI_ADDONS": "0"}
        with mock.patch.dict(os.environ, env), mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(shutil, "which", return_value=None) as find:
            maker["areas"](tool, args)
            self.assertEqual(tool.run.call_args.kwargs["env"]["PATH"], "original")
            write(git / "openssl.exe")
            maker["areas"](tool, args)
            child = tool.run.call_args.kwargs["env"]
            self.assertEqual(child["PATH"], "original" + os.pathsep + str(git))
            self.assertEqual(child["FFXI_ADDONS"], "1")
            find.return_value = "existing-openssl"
            maker["areas"](tool, args)
            self.assertEqual(tool.run.call_args.kwargs["env"]["PATH"], "original")
            self.assertEqual(os.environ["PATH"], "original")
            self.assertEqual(os.environ["FFXI_ADDONS"], "0")

    def test_certificate_diagnostic_is_private_and_current(self):
        for mode in ("cert", "login"):
            self.tools(control=mode)
            with self.assertRaises(n3ds.N3dsError) as failure:
                self.make()
            reason = str(failure.exception)
            self.assertEqual("OpenSSL" in reason, mode == "cert")
            self.assertNotIn("PRIVATE_USERNAME", reason)
            self.assertEqual(ran(n3ds.source_dir(self.kit, "data")), [])

    def test_first_area_control_failure_uses_only_this_attempts_diagnostics(self):
        game = n3ds.source_dir(self.kit, "game")
        log = os.path.join(game, "build", "3ds", "dumps", "client.log")
        old = os.path.join(n3ds.card_dir(self.kit), "3ds", "xizone", "zone.xz3")
        write(old, b"previous card")
        for i, (mode, detail) in enumerate((("login", "local sign-in"), ("stale", "no new client log"),
                                            ("empty", "Windows Application"), ("bind", "could not listen"),
                                            ("memory", "reserve its game memory"), ("dll", "DLL initialization"),
                                            ("unknown", "last startup messages"), ("taken", "unavailable before")), 1):
            with self.subTest(mode=mode):
                self.tools(control=mode)
                with self.assertRaises(n3ds.N3dsError) as failure:
                    self.make()
                reason = str(failure.exception)
                self.assertIn("54310", reason)
                self.assertIn("235", reason)
                self.assertIn(detail, reason)
                self.assertNotIn("PRIVATE_USERNAME", reason)
                if mode != "taken":
                    self.assertIn(log, reason)
                if mode != "login":
                    self.assertNotIn("local sign-in", reason)
                self.assertEqual(ran(game).count("zonedump3ds.py"), i)
                self.assertEqual(ran(n3ds.source_dir(self.kit, "data")), [])
                with open(old, "rb") as handle:
                    self.assertEqual(handle.read(), b"previous card")

    def test_worker_exit_and_first_failed_port_survive_repeated_errors(self):
        maker = runpy.run_path(MAKE)
        for code in (0, 7):
            worker = mock.Mock()
            worker.stdout = ["no control port on 54310\n", "no control port on 54311\n", "no control port on 54311\n"]
            worker.returncode = worker.wait.return_value = code
            with mock.patch.object(maker["subprocess"], "Popen", return_value=worker), \
                    mock.patch.dict(maker["part"].__globals__, emit=mock.Mock()):
                with self.assertRaises(maker["Failure"]) as outcome:
                    maker["part"]("areas", self.tmp, zones="235", zones_out=Path(self.tmp))
                reason = str(outcome.exception)
                self.assertIn("port 54310", reason)
                self.assertIn("3 failed", reason)
                self.assertIn(f"exit code {code}", reason)

    def test_first_area_never_asks_for_zero_windows(self):
        maker = runpy.run_path(MAKE)
        tool = mock.Mock()
        tool.HERE = Path(self.tmp)
        tool.dump_windows_default.return_value = 0
        tool.compress_dat.return_value = Path(self.tmp) / "compress.dat"
        args = maker["SimpleNamespace"](jobs=0, zones="235", zones_out=self.tmp, game=self.tmp, client="fixture")
        maker["areas"](tool, args)
        command = tool.run.call_args.args[0]
        self.assertEqual(command[command.index("--windows") + 1], "1")

    def test_area_worker_avoids_reserved_or_busy_control_ports(self):
        maker = runpy.run_path(MAKE)
        for blocked, windows in ((54310, 1), (54311, 3), (None, 3)):
            with self.subTest(blocked=blocked):
                auto = iter((65535, 58010, 58100))
                occupied = set()
                class LocalPort:
                    port = None
                    def __enter__(self):
                        return self
                    def __exit__(self, *_):
                        occupied.discard(self.port)
                    def bind(self, address):
                        host, wanted = address
                        assert host == "127.0.0.1" and 0 <= wanted <= 65535
                        if wanted == blocked:
                            raise PermissionError("reserved")
                        if wanted == 58011:
                            raise OSError("already in use")
                        self.port = wanted or next(auto)
                        occupied.add(self.port)
                    def getsockname(self):
                        return ("127.0.0.1", self.port)

                tool = mock.Mock()
                tool.HERE = Path(self.tmp)
                tool.dump_windows_default.return_value = 3
                tool.compress_dat.return_value = Path(self.tmp) / "compress.dat"
                tool.run.side_effect = lambda *args, **kw: self.assertFalse(occupied)
                args = maker["SimpleNamespace"](jobs=windows, zones="235" if windows == 1 else "missing",
                                                 zones_out=self.tmp, game=self.game, client="fixture")
                with mock.patch.object(socket, "socket", LocalPort):
                    maker["areas"](tool, args)
                cmd = tool.run.call_args.args[0]
                self.assertIn("--control-port", cmd)
                self.assertEqual(int(cmd[cmd.index("--control-port") + 1]),
                                 54310 if blocked is None else (65535 if windows == 1 else 58100))
                self.assertEqual(int(cmd[cmd.index("--windows") + 1]), windows)
                self.assertFalse(occupied)

    def test_reserved_54310_still_produces_first_area_and_later_zones(self):
        self.tools(control="reserved")
        with socket.socket() as reserved:
            try:
                reserved.bind(("127.0.0.1", 54310))
            except OSError:
                pass  # Already unavailable on this machine.
            done = self.make()
        self.assertEqual(done["areas"], 2)
        notes = [event.get("text", "") for event in self.events]
        self.assertEqual(sum("Using local control port" in note for note in notes), 2)
        self.assertEqual(n3ds.missing_files(self.kit, n3ds.card_dir(self.kit)), {})

    def test_no_local_control_port_never_starts_a_worker(self):
        maker = runpy.run_path(MAKE)
        tool = mock.Mock()
        tool.HERE = Path(self.tmp)
        tool.dump_windows_default.return_value = 4
        args = maker["SimpleNamespace"](jobs=0, zones="235", zones_out=self.tmp, game=self.game, client="fixture")
        with mock.patch.object(socket, "socket", side_effect=OSError("no loopback")):
            with self.assertRaisesRegex(maker["Failure"], "local control port"):
                maker["areas"](tool, args)
        tool.run.assert_not_called()

    def test_redo_targets_only_short_unshared_packs(self):
        maker = runpy.run_path(MAKE)
        shared = mock.Mock()
        shared.lstat.return_value = mock.Mock(st_mode=stat.S_IFREG, st_size=4, st_nlink=2)
        problem, retryable = maker["area_problem"](shared)
        self.assertIn("cannot safely", problem)
        self.assertFalse(retryable)
        tool = mock.Mock()
        tool.HERE = Path(self.tmp)
        tool.dump_windows_default.return_value = 4
        args = mock.Mock(zones_out=self.tmp, zones="235,99", client="host64-dump.exe", game=self.game, jobs=0)
        write(os.path.join(self.tmp, "z235.xz3"), ZONE)
        write(os.path.join(self.tmp, "z99.xz3"), b"x")
        maker["areas"](tool, args)
        command = tool.run.call_args.args[0]
        self.assertEqual(command[command.index("--zones") + 1], "99")
        self.assertIn("--redo", command)

    def test_short_first_area_reports_actual_size_and_preserves_card(self):
        self.tools(control="truncated")
        old = os.path.join(n3ds.card_dir(self.kit), "3ds", "xinet", "zones", "z235.xz3")
        write(old, b"previous")
        with self.assertRaisesRegex(n3ds.N3dsError, r"z235\.xz3.*67 bytes.*68.*Conversion did not start"):
            self.make()
        self.assertEqual(ran(n3ds.source_dir(self.kit, "data")), [])
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")).count("zonedump3ds.py"), 2)
        with open(old, "rb") as handle:
            self.assertEqual(handle.read(), b"previous")

    def test_zone_header_and_declared_extents_are_checked(self):
        maker = runpy.run_path(MAKE)
        zone = Path(self.tmp) / "z235.xz3"
        for raw in (ZONE, b"XZ3P0003" + ZONE[8:]):
            zone.write_bytes(raw)
            self.assertTrue(maker["usable_area"](zone))
        for label, raw in (("magic", b"bad data" + ZONE[8:]), ("geometry", ZONE[:-1]),
                           ("textures", ZONE[:139]), ("offsets", ZONE[:60] + bytes(4) + ZONE[64:]),
                           ("index", ZONE[:44] + struct.pack("<I", 42) + ZONE[48:]),
                           ("door table", b"XZ3P0003" + ZONE[8:68] + struct.pack("<I", 7) + ZONE[72:])):
            with self.subTest(label=label):
                zone.write_bytes(raw)
                reason, retry = maker["area_problem"](zone)
                self.assertTrue(reason and retry)
        stat_info = mock.Mock(st_nlink=2, st_mode=stat.S_IFREG, st_size=zone.stat().st_size)
        with mock.patch.object(Path, "lstat", return_value=stat_info):
            reason, retry = maker["area_problem"](zone)
        self.assertTrue(reason and not retry)

    def test_interrupted_geometry_retries_the_first_area_before_conversion(self):
        self.tools()
        first = Path(n3ds.source_dir(self.kit, "data")) / "build/3ds/xinet/zones/z235.xz3"
        write(first, ZONE[:-1])
        self.assertEqual(self.make()["areas"], 2)
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")).count("zonedump3ds.py"), 2)
        self.assertEqual(first.read_bytes(), ZONE)

    def test_collect_refreshes_both_stale_same_size_starts_before_the_sd_copy(self):
        maker = runpy.run_path(MAKE)
        data = Path(self.tmp) / "maker"
        cached = Path(self.tmp) / "card"
        first = data / "zones/z235.xz3"
        write(first, ZONE)
        write(data / "ui.pak", b"ui")
        compress = Path(self.tmp) / "compress.dat"
        write(compress, b"c" * 2048)
        previous = ZONE[:-1] + b"x"
        targets = [cached / rel for rel in ("3ds/xinet/zones/z235.xz3", "3ds/xizone/zone.xz3")]
        for path in targets:
            write(path, previous)

        def copy_tree(pairs):
            # The pinned tool only considers size and source timestamps.
            for src, dst in pairs:
                if not dst.exists() or src.stat().st_size != dst.stat().st_size:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)

        tool = maker["SimpleNamespace"](DATA=data, MADE=data / "made.json", copy_tree=copy_tree)
        args = maker["SimpleNamespace"](out=cached, compress=compress)
        maker["collect"](tool, args)
        self.assertEqual([path.read_bytes() for path in targets], [ZONE, ZONE])
        self.assertEqual((cached / "3ds/xinet/ui.pak").read_bytes(), b"ui")
        self.assertTrue(all(not t.samefile(first) for t in targets))
        for path in targets:
            path.write_bytes(previous)
        original = shutil.copy2
        def partial(src, dst):
            if src == first:
                Path(dst).write_bytes(ZONE[:120])
            else:
                original(src, dst)
        with mock.patch.object(shutil, "copy2", side_effect=partial):
            with self.assertRaisesRegex(maker["Failure"], "235"):
                maker["collect"](tool, args)
        self.assertEqual([path.read_bytes() for path in targets], [previous, previous])

    def test_locked_second_startup_file_keeps_the_prior_pair(self):
        maker = runpy.run_path(MAKE)
        first = Path(self.tmp) / "maker/z235.xz3"
        write(first, ZONE)
        targets = [Path(self.tmp) / rel for rel in ("card/z235.xz3", "card/zone.xz3")]
        previous = ZONE[:-1] + b"s"
        real = os.replace

        def locked(candidate, target):
            if target == targets[1]:
                raise PermissionError("in use")
            return real(candidate, target)

        for had_first in (True, False):
            with self.subTest(previous=had_first):
                for path in targets:
                    write(path, previous)
                if not had_first:
                    targets[0].unlink()
                with mock.patch.object(os, "replace", side_effect=locked):
                    with self.assertRaisesRegex(PermissionError, "in use"):
                        maker["collect_start"](first, targets)
                self.assertEqual(targets[1].read_bytes(), previous)
                self.assertEqual(targets[0].exists(), had_first)
                if had_first:
                    self.assertEqual(targets[0].read_bytes(), previous)
                maker["collect_start"](first, targets)
                self.assertEqual([p.read_bytes() for p in targets], [ZONE, ZONE])
                self.assertFalse(targets[0].samefile(targets[1]))

    def test_wrong_kind_of_first_area_is_not_a_retry_target(self):
        self.tools()
        path = os.path.join(n3ds.source_dir(self.kit, "data"), "build", "3ds", "xinet", "zones", "z235.xz3")
        os.makedirs(path)
        with self.assertRaisesRegex(n3ds.N3dsError, r"z235\.xz3 is not a regular file"):
            self.make()
        self.assertTrue(os.path.isdir(path))
        self.assertNotIn("zonedump3ds.py", ran(n3ds.source_dir(self.kit, "game")))
        self.assertEqual(ran(n3ds.source_dir(self.kit, "data")), [])

    def test_control_port_failure_stops_before_conversion_on_error_or_short_output(self):
        target = os.path.join(self.tmp, "game with spaces")
        os.rename(self.game, target)
        self.game = target
        for mode in ("error", "short"):
            self.tools(control=mode)
            with self.assertRaisesRegex(n3ds.N3dsError, "control port 54310.*zone 235.*setup.log"):
                self.make()
            self.assertEqual(ran(n3ds.source_dir(self.kit, "data")), [])
        # The partial output must not bypass the next probe. A successful retry
        # can have an earlier failure in the worker's output.
        self.tools(control="recovered")
        self.assertEqual(self.make()["areas"], 2)
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")).count("zonedump3ds.py"), 4)

    def test_a_truncated_later_area_is_retried_before_collection(self):
        self.tools(control="retry")
        self.assertEqual(self.make()["areas"], 2)
        zone = os.path.join(n3ds.card_dir(self.kit), "3ds", "xinet", "zones", "z100.xz3")
        self.assertEqual(os.path.getsize(zone), 200)
        self.assertEqual(ran(n3ds.source_dir(self.kit, "game")).count("zonedump3ds.py"), 3)

    def test_a_second_truncated_area_cannot_replace_the_previous_card(self):
        self.tools(control="late")
        zone = os.path.join(n3ds.card_dir(self.kit), "3ds", "xinet", "zones", "z100.xz3")
        write(zone, b"old" * 100)
        with self.assertRaisesRegex(n3ds.N3dsError, "z100.xz3"):
            self.make()
        with open(zone, "rb") as handle:
            self.assertEqual(handle.read(), b"old" * 100)
        self.assertFalse(any(event["t"] == "done" for event in self.events))

    def test_an_unknown_game_stops_at_once_with_its_reason(self):
        self.tools()
        write(os.path.join(self.game, "FFXiMain.dll"), b"january")
        with self.assertRaisesRegex(n3ds.N3dsError, "not one XI on Anything knows.*Characters > Set up my 3DS"):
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

    def test_reader_changed_under_valid_build_id_is_refused(self):
        blob = self.archive({"tools/setup_3ds.py": b"two", "a.txt": b"one"})
        folder, _ = self.get(blob)
        reader = Path(folder) / "tools/setup_3ds.py"
        reader.write_bytes(b"old")
        with self.assertRaisesRegex(n3ds.N3dsError, "out of date"):
            self.get(blob)
        self.assertEqual(reader.read_bytes(), b"old")

    def test_an_unmarked_tools_directory_is_never_erased(self):
        blob = self.archive({"tools/setup_3ds.py": b"two", "a.txt": b"one"})
        folder, _ = self.get(blob)
        (Path(folder) / "BUILD_ID").unlink()
        with self.assertRaisesRegex(n3ds.N3dsError, "build record"):
            self.get(blob)
        self.assertEqual((Path(folder) / "a.txt").read_bytes(), b"one")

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
                for zone in ("z235.xz3", "z100.xz3"):
                    write(os.path.join(base, "xinet", "zones", zone), ZONE)
                write(os.path.join(base, "xizone", "zone.xz3"), ZONE)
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

    def pending(self):
        marker = Path(self.sd) / "3ds/xifo-data.pending"
        write(marker, b"30261204_0\n")
        return marker

    def test_full_copy_finishes_wifi_and_preserves_personal_files(self):
        marker = self.pending()
        saved = marker.parent / "xinet/xifo-device.bin"
        write(saved, b"stand-in")
        write(marker.parent / "xifo-data.pending.old", b"unknown")
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertFalse(marker.exists())
        self.assertEqual(saved.read_bytes(), b"stand-in")
        self.assertEqual((marker.parent / "xifo-data.pending.old").read_bytes(), b"unknown")
        with mock.patch.object(n3ds, "_finish_pending", side_effect=AssertionError("unexpected scan")):
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)

    def test_app_only_failed_app_and_unknown_markers(self):
        marker = self.pending()
        n3ds.update_app(self.kit, self.sd, self.events.append)
        self.assertEqual(marker.read_bytes(), b"30261204_0\n")
        with mock.patch.object(n3ds, "install_app", side_effect=n3ds.N3dsError("failed")):
            with self.assertRaisesRegex(n3ds.N3dsError, "failed"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertTrue(marker.exists())
        for contents in (b"", b"30261204_1\n", b"30261204_0\r\n", b"30261204_0\nx"):
            marker.write_bytes(contents)
            with self.assertRaisesRegex(n3ds.N3dsError, "Unknown Wi-Fi"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            self.assertEqual(marker.read_bytes(), contents)

    def test_normal_copy_repairs_skipped_sd_start_files_only(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        sd = Path(self.sd) / "3ds"
        first, start = sd / "xinet/zones/z235.xz3", sd / "xizone/zone.xz3"
        saved = sd / "xinet/xifo-device.bin"
        saved.write_bytes(b"keep me")
        first.write_bytes(b"x" * 200)
        start.write_bytes(b"x" * 200)
        # Simulate a successful sender that skipped both files because their sizes matched.
        with mock.patch.object(n3ds, "run_events", return_value={"t": "done"}):
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            self.assertEqual(first.read_bytes(), ZONE)
            self.assertEqual(start.read_bytes(), ZONE)
            first.unlink()
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            self.assertEqual(first.read_bytes(), ZONE)
        self.assertEqual(len(self.made), 1)
        self.assertEqual(saved.read_bytes(), b"keep me")

    def test_sd_sender_can_skip_other_stale_startup_packs_too(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        sd = Path(self.sd) / "3ds/xinet"
        pc = Path(n3ds.card_dir(self.kit)) / "3ds/xinet"
        files = ["compress.dat", "ui.pak", "tables.bin", "gear.pak"]
        personal = sd / "xifo-device.bin"
        personal.write_bytes(b"personal")
        for name in files:
            (sd / name).write_bytes(b"x" * (pc / name).stat().st_size)
        with mock.patch.object(n3ds, "run_events", return_value={"t": "done"}):
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        for name in files:
            with self.subTest(name=name):
                self.assertEqual((sd / name).read_bytes(), (pc / name).read_bytes())
        self.assertEqual(personal.read_bytes(), b"personal")

    def test_sd_failed_ui_repair_preserves_the_card_and_pending_marker(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        target = Path(self.sd) / "3ds/xinet/ui.pak"
        old = b"x" * target.stat().st_size
        target.write_bytes(old)
        marker = self.pending()
        with mock.patch.object(n3ds, "run_events", return_value={"t": "done"}), \
                mock.patch.object(n3ds.shutil, "copyfile", side_effect=lambda src, dst: dst.write_bytes(b"partial")):
            with self.assertRaisesRegex(n3ds.N3dsError, "ui.pak changed"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(target.read_bytes(), old)
        self.assertTrue(marker.exists())

    def test_sd_start_repair_rejects_bad_staging_and_retains_previous_copy(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        target = Path(self.sd) / "3ds/xizone/zone.xz3"
        target.write_bytes(b"x" * 200)
        marker = self.pending()
        with mock.patch.object(n3ds, "run_events", return_value={"t": "done"}), \
                mock.patch.object(n3ds.shutil, "copyfile", side_effect=lambda src, dst: dst.write_bytes(b"partial")):
            with self.assertRaisesRegex(n3ds.N3dsError, "235"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(target.read_bytes(), b"x" * 200)
        self.assertTrue(marker.exists())
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_same_size_skip_and_missing_cached_area_do_not_clear_wifi(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        marker = self.pending()
        zone = "3ds/xinet/zones/z100.xz3"
        local, card = Path(n3ds.card_dir(self.kit)) / zone, Path(self.sd) / zone
        card.write_bytes(b"x" * local.stat().st_size)
        with mock.patch.object(n3ds, "copy_data"):
            with self.assertRaisesRegex(n3ds.N3dsError, "z100.xz3.*same size"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            self.assertTrue(marker.exists())
            local.unlink()
            with self.assertRaisesRegex(n3ds.N3dsError, "incomplete"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            self.assertTrue(marker.exists())

    def test_cancel_read_error_or_changed_marker_during_verification(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        marker = self.pending()
        for reason in ("Stopped", "Could not verify", "Unknown Wi-Fi"):
            procs = n3ds.Procs()

            def event(row):
                if row.get("text", "").startswith("Checking every"):
                    if reason == "Stopped":
                        n3ds.stop(procs)
                    elif reason == "Could not verify":
                        (marker.parent / "xinet/zones/z100.xz3").unlink()
                    else:
                        marker.write_bytes(b"30261204_1\n")

            with self.assertRaisesRegex(n3ds.N3dsError, reason):
                n3ds.set_up(self.kit, self.cfg, self.sd, event, procs)
            self.assertTrue(marker.exists())
        self.assertEqual(marker.read_bytes(), b"30261204_1\n")

    def test_stale_reader_stops_before_conversion_and_keeps_the_cache(self):
        folder = n3ds.source_dir(self.kit, "game")
        marker = os.path.join(folder, "BUILD_ID")
        for old in (b"other-build", b"", bytes([255])):
            write(marker, old)
            with self.assertRaisesRegex(n3ds.N3dsError, "out of date"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            with open(marker, "rb") as handle:
                self.assertEqual(handle.read(), old)
        self.assertEqual(self.made, [])
        self.assertEqual(os.listdir(self.sd), [])

    def test_repeat_copy_after_moving_tools_recovers_only_the_pinned_data_tool(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        folder = n3ds.source_dir(self.kit, "data")
        backup = folder + "-backup"
        shutil.move(folder, backup)

        def recover(kit, name, on_event):
            self.assertEqual((kit, name), (self.kit, "data"))
            shutil.copytree(backup, folder)
            return folder
        with mock.patch.object(n3ds, "get_source", side_effect=recover) as fetch:
            result = n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        fetch.assert_called_once()
        self.assertEqual(result["missing"], [])
        self.assertEqual(len(self.made), 1)
        self.assertTrue(os.path.isfile(os.path.join(backup, "BUILD_ID")))

    def test_repeat_copy_rechecks_tools_without_rebuilding_or_writing_the_card(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        folder = n3ds.source_dir(self.kit, "data")
        os.remove(os.path.join(folder, "tools", "card3ds.py"))
        with self.assertRaisesRegex(n3ds.N3dsError, "incomplete"):
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(len(self.made), 1)
        self.assertEqual(os.listdir(self.sd), [])

    def test_old_files_do_not_stamp_a_new_version_after_a_silent_exit(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        write(os.path.join(self.game, "FFXiMain.dll"), b"newer game version")
        for result in ({}, {"game": " ", "areas": 2}, {"game": "test", "areas": False},
                       {"game": "test", "areas": 0}, {"game": "test", "areas": -1}):
            with mock.patch.object(n3ds, "run_events", return_value=result):
                with self.assertRaisesRegex(n3ds.N3dsError, "area count"):
                    n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            self.assertIsNone(n3ds.made_for(self.kit))
            self.assertFalse(n3ds.data_ready(self.kit, self.cfg))
            self.assertEqual(os.listdir(self.sd), [])

    def test_repair_without_a_done_event_cannot_reuse_the_old_receipt(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        target = os.path.join(n3ds.card_dir(self.kit), "3ds", "xinet", "gear.pak")
        os.remove(target)
        self.assertFalse(n3ds.data_ready(self.kit, self.cfg))

        def incomplete(*args):
            self.assertIsNone(n3ds.made_for(self.kit))
            write(target, b"d" * SIZES["gear.pak"])
            return {}

        with mock.patch.object(n3ds, "run_events", side_effect=incomplete):
            with self.assertRaisesRegex(n3ds.N3dsError, "area count"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(n3ds.missing_files(self.kit, n3ds.card_dir(self.kit)), {})
        self.assertFalse(n3ds.data_ready(self.kit, self.cfg))
        self.assertEqual(os.listdir(self.sd), [])
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        self.assertTrue(n3ds.data_ready(self.kit, self.cfg))

    def test_same_size_and_timestamp_game_change_invalidates_new_receipt(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        game = Path(self.game) / "FFXiMain.dll"
        stamp = game.stat()
        game.write_bytes(b"updating")
        os.utime(game, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertEqual(n3ds.made_for(self.kit), n3ds.game_stamp(self.cfg))
        self.assertFalse(n3ds.data_ready(self.kit, self.cfg))
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        self.assertEqual(len(self.made), 2)

    def test_existing_receipt_is_reusable_when_game_has_not_changed(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        path = Path(n3ds.home(self.kit)) / "made.json"
        receipt = json.loads(path.read_text())
        receipt.pop("game_content")
        path.write_text(json.dumps(receipt))
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        self.assertEqual(len(self.made), 1)

    def test_game_changed_during_conversion_gets_no_stamp_or_sd_copy(self):
        make = n3ds.run_events
        def change(*args):
            done = make(*args)
            (Path(self.game) / "FFXiMain.dll").write_bytes(b"updated")
            return done
        with mock.patch.object(n3ds, "run_events", change):
            with self.assertRaisesRegex(n3ds.N3dsError, "game changed"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertFalse(n3ds.made_for(self.kit))
        self.assertEqual(os.listdir(self.sd), [])

    def test_missing_pc_copy_recovers_from_matching_converter_output_only(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        root = Path(n3ds.card_dir(self.kit)) / "3ds"
        original = Path(n3ds.source_dir(self.kit, "data")) / "build/3ds/xinet/zones/z235.xz3"
        original.parent.mkdir(parents=True)
        original.write_bytes(ZONE)
        for missing in (root / "xinet/zones/z235.xz3", root / "xizone/zone.xz3"):
            missing.unlink()
            n3ds.set_up(self.kit, self.cfg, None, self.events.append)
            self.assertEqual(missing.read_bytes(), original.read_bytes())
            self.assertFalse(missing.samefile(original))
        self.assertEqual(len(self.made), 1)
        self.assertEqual(os.listdir(self.sd), [])

    def test_interrupted_pc_zone_copies_recover_without_reconversion(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        base = Path(n3ds.card_dir(self.kit)) / "3ds"
        original = Path(n3ds.source_dir(self.kit, "data")) / "build/3ds/xinet/zones/z235.xz3"
        original.parent.mkdir(parents=True)
        original.write_bytes(ZONE)
        for rel in ("xinet/zones/z235.xz3", "xizone/zone.xz3"):
            for length in (0, 67, 180):
                with self.subTest(path=rel, size=length):
                    for cached in (base / "xinet/zones/z235.xz3", base / "xizone/zone.xz3"):
                        cached.write_bytes(original.read_bytes())
                    target = base / rel
                    target.write_bytes(original.read_bytes()[:length])
                    n3ds.set_up(self.kit, self.cfg, None, self.events.append)
                    self.assertEqual(target.read_bytes(), original.read_bytes())
                    self.assertEqual(len(self.made), 1)
                    self.assertFalse(target.samefile(original))
                    target.write_bytes(original.read_bytes())

    def test_truncated_zone_recovery_rejects_unrelated_content_and_bad_staging(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        base = Path(n3ds.card_dir(self.kit)) / "3ds"
        original = Path(n3ds.source_dir(self.kit, "data")) / "build/3ds/xinet/zones/z235.xz3"
        original.parent.mkdir(parents=True)
        original.write_bytes(ZONE)
        target = base / "xinet/zones/z235.xz3"
        target.write_bytes(b"x" * 96)
        with self.assertRaises(n3ds.N3dsError):
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(target.read_bytes(), b"x" * 96)
        target.write_bytes(ZONE[:96])
        with mock.patch.object(n3ds.shutil, "copyfile", side_effect=lambda src, dst: dst.write_bytes(b"bad")):
            with self.assertRaisesRegex(n3ds.N3dsError, "235"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(target.read_bytes(), ZONE[:96])
        self.assertEqual(os.listdir(self.sd), [])

    def test_disagreeing_converter_and_card_copies_are_not_combined(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        root = Path(n3ds.card_dir(self.kit)) / "3ds"
        original = Path(n3ds.source_dir(self.kit, "data")) / "build/3ds/xinet/zones/z235.xz3"
        original.parent.mkdir(parents=True)
        original.write_bytes(b"q" * 200)
        target = root / "xinet/zones/z235.xz3"
        target.unlink()
        with self.assertRaisesRegex(n3ds.N3dsError, "incomplete"):
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertFalse(target.exists())
        self.assertEqual(os.listdir(self.sd), [])

    def test_damaged_pc_zone_cache_stops_before_normal_card_copy(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        first = Path(n3ds.card_dir(self.kit)) / "3ds/xinet/zones/z235.xz3"
        for content, reason in ((b"q" * 200, "zone 235"), (b"z" * 67, "incomplete"), (None, "incomplete")):
            if content is None:
                first.unlink()
            else:
                first.write_bytes(content)
            with self.assertRaisesRegex(n3ds.N3dsError, reason):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
            self.assertEqual(os.listdir(self.sd), [])

    def test_converter_cannot_certify_missing_zone_with_only_startup_files(self):
        make = n3ds.run_events
        def incomplete(*args):
            done = make(*args)
            (Path(n3ds.card_dir(self.kit)) / "3ds/xinet/zones/z235.xz3").unlink()
            return done
        with mock.patch.object(n3ds, "run_events", incomplete):
            with self.assertRaisesRegex(n3ds.N3dsError, "incomplete"):
                n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertFalse(n3ds.made_for(self.kit))
        self.assertEqual(os.listdir(self.sd), [])

    def test_matching_but_damaged_zone_copies_never_reach_the_card(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        base = Path(n3ds.card_dir(self.kit)) / "3ds"
        for rel in ("xinet/zones/z235.xz3", "xizone/zone.xz3"):
            (base / rel).write_bytes(ZONE[:165])
        with self.assertRaisesRegex(n3ds.N3dsError, "z235.xz3"):
            n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertEqual(os.listdir(self.sd), [])

    def test_incomplete_cached_receipt_cannot_skip_conversion(self):
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        receipt = {"stamp": n3ds.game_stamp(self.cfg), "game": None, "areas": None}
        write(os.path.join(n3ds.home(self.kit), "made.json"), json.dumps(receipt).encode("utf-8"))
        self.assertFalse(n3ds.data_ready(self.kit, self.cfg))
        n3ds.set_up(self.kit, self.cfg, None, self.events.append)
        self.assertEqual(len(self.made), 2)
        self.assertTrue(n3ds.data_ready(self.kit, self.cfg))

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

    def test_app_update_does_not_report_ready_with_incomplete_zone_geometry(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        zone = Path(self.sd) / "3ds/xizone/zone.xz3"
        zone.write_bytes(ZONE[:-1])
        result = n3ds.update_app(self.kit, self.sd, self.events.append)
        self.assertIn("3ds/xizone/zone.xz3", result["missing"])
        self.assertEqual(zone.read_bytes(), ZONE[:-1])

    def test_app_update_reports_a_paused_data_transfer_until_full_verification(self):
        n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        marker = self.pending()
        result = n3ds.update_app(self.kit, self.sd, self.events.append)
        self.assertTrue(result.get("pending"))
        self.assertTrue(marker.is_file())
        completed = n3ds.set_up(self.kit, self.cfg, self.sd, self.events.append)
        self.assertNotIn("pending", completed)
        self.assertFalse(marker.exists())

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
