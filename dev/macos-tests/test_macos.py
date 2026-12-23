"""Offline Mac launcher tests. Build fixtures in temporary folders and fake all subprocesses, services and downloads."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import launcher_linux as unix
import launcher_macos as mac
import launcher_setup as setup
import launcher_thirdparty as tp
import launcher_update as update
import package_kit as pack


TAG = "v0.4.10"
KIT, SERVER = mac.names(TAG)
PROGRAMS = ["xi_connect", "xi_world", "xi_map", "xi_search", "xi_profile"]


def release(tag=TAG, **flags):
    names = (*mac.names(tag), mac.SUMS)
    return dict(tag_name=tag, assets=[dict(name=n, size=i, browser_download_url=n)
                                     for i, n in enumerate(names, 100)], **flags)


def fixture(path, data=b"fixture"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o755)
    return str(path)


class MacCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.kit = self.root / "XI Forever Offline"
        self.kit.mkdir()
        self.enterContext(patch.dict(os.environ, {"PATH": "fixture"}, clear=True))
        if sys.platform != "darwin":
            self.enterContext(patch.multiple(setup, IS_MAC=True, IS_WINDOWS=False, IS_LINUX=False, NO_WINDOW=0))
            self.enterContext(patch.multiple(unix, IS_MAC=True, IS_LINUX=False))
            self.enterContext(patch.object(tp, "PLATFORM", "macos"))
            self.enterContext(patch.multiple(update, IS_MAC=True, IS_WINDOWS=False,
                                             KIT_ASSET=mac.KIT, SERVER_ASSET=mac.SERVER))
            self.enterContext(patch.object(update, "launcher_macos", mac, create=True))


class Updates(MacCase):
    def test_one_feed_selects_newest_complete_pair(self):
        fixture(self.kit / "VERSION.txt", b"XI Forever Offline v0.4.8")
        fixture(self.kit / "server" / "VERSION.txt", b"v0.4.9")
        incomplete = release("v0.4.11")
        incomplete["assets"].pop()
        feeds = [release("v0.4.13", draft=True), release("v0.4.12", prerelease=True),
                 incomplete, release("v0.4.9"), release()]
        for beta, tag in [(False, TAG), (True, "v0.4.12")]:
            fetch = Mock(return_value=json.dumps(feeds))
            info = update.check(self.kit, self.kit / "server", beta, fetch)
            fetch.assert_called_once_with(tp.API + update.KIT_REPO + "/releases?per_page=30")
            self.assertEqual([info[k]["newest"] for k in ("kit", "server")], [tag, tag])
            self.assertEqual(update.download_size(info), 201)
        self.assertIsNone(mac.paired_release(feeds, False, [TAG, "v0.4.11"]))

    def test_wrong_partner_duplicate_and_unsafe_tag(self):
        bad = release()
        bad["assets"][1]["name"] = mac.names("v0.4.9")[1]
        self.assertFalse(mac.complete(bad))
        extra = release()
        extra["assets"].append(extra["assets"][0])
        self.assertFalse(mac.complete(extra))
        with self.assertRaises(ValueError):
            mac.names("v1/../escape")
        fetch = Mock()
        with self.assertRaises(RuntimeError):
            update._download(bad, mac.KIT, self.kit, fetch, Mock(), "kit")
        fetch.assert_not_called()

    def test_download_only_exact_tag_and_verified_bytes(self):
        pair = release()
        pair["assets"].insert(0, release("v0.4.9")["assets"][1])
        digest = hashlib.sha256(b"server").hexdigest()
        line = f"{digest.upper()} *{SERVER}\n"
        files = {mac.SUMS: line.encode(), SERVER: b"server"}
        def download():
            return update._download(pair, update.SERVER_ASSET, self.kit,
                                    lambda url, **kw: files[url], Mock(), "server")
        path = Path(download())
        self.assertEqual(path.name, SERVER)
        files[SERVER] = b"wrong"
        for sums in (line, line * 2, line.replace(SERVER, KIT), f"abc  {SERVER}\n"):
            files[mac.SUMS] = sums.encode()
            with self.subTest(sums=sums), self.assertRaises(RuntimeError):
                download()
            self.assertEqual(path.read_bytes(), b"server")

    def test_initial_server_install_pinned_to_kit(self):
        fixture(self.kit / "thirdparty.json", (ROOT / "thirdparty.json").read_bytes())
        fixture(self.kit / "VERSION.txt", TAG.encode())
        items = {i["id"]: i for i in tp.load_manifest(self.kit)}
        self.assertFalse({"proton", "umu", "vcredist", "vcredist86"} & items.keys())
        self.assertTrue({"xiloader", "ashita"} <= items.keys())
        server = items["server"]
        self.assertEqual(server["check"], "xi_map")
        url = tp.API + update.KIT_REPO + "/releases/tags/" + TAG
        files = {url: json.dumps(release()), mac.SUMS: ("a" * 64 + "  " + SERVER).encode()}
        found = tp.resolve(server, files.__getitem__)
        self.assertEqual((found["version"], found["name"], found["sha256"]), (TAG, SERVER, "a" * 64))
        for bad in (release("v0.4.11"), release(draft=True), dict(tag_name=TAG, assets=[])):
            files[url] = json.dumps(bad)
            with self.assertRaises(RuntimeError):
                tp.resolve(server, files.__getitem__)

    def test_source_checkout_waits_for_matching_server(self):
        fixture(self.kit / "thirdparty.json", (ROOT / "thirdparty.json").read_bytes())
        server = next(i for i in tp.load_manifest(self.kit) if i["id"] == "server")
        feed = [dict(tag_name="v0.4.12", assets=[]), release("v0.4.11", prerelease=True), release()]
        fetch = Mock(side_effect=[json.dumps(feed), ("b" * 64 + "  " + SERVER).encode()])
        self.assertEqual(tp.resolve(server, fetch)["name"], SERVER)


class Setup(MacCase):
    def setUp(self):
        super().setUp()
        self.base = self.root / "brew"
        self.db = str(self.kit / "mariadb")
        self.data = Path(self.db, "data")
        self.data.mkdir(parents=True)
        self.daemon = fixture(self.base / "bin" / "mariadbd")
        os.environ["XIFO_MARIADB_PREFIX"] = str(self.base)
        self.enterContext(patch.dict(sys.modules, launcher_core=SimpleNamespace(SERVERS=PROGRAMS)))

    def test_database_uses_brew_programs_and_local_data(self):
        with self.assertRaises(RuntimeError):
            mac.mariadb_base(str(self.base))
        run = Mock(return_value=SimpleNamespace(returncode=0))
        with patch.object(setup, "no_space_path", side_effect=lambda path: path):
            setup.init_mariadb(self.db, "fixture", 3399, run=run)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], [str(self.base / "bin" / "mariadb-install-db"), "--no-defaults"])
        self.assertIn(f"--basedir={self.base}", cmd)
        self.assertIn(f"--datadir={self.data}", cmd)
        self.assertNotIn("LD_LIBRARY_PATH", run.call_args.kwargs["env"])

    def test_new_worlds_use_the_bundled_database_and_old_ones_keep_homebrew(self):
        os.environ.pop("XIFO_MARIADB_PREFIX")
        bundled = self.kit / "lib" / "mariadb-macos"
        run = Mock(return_value=SimpleNamespace(returncode=0))
        with patch.dict(sys.modules, launcher_core=SimpleNamespace(SERVERS=PROGRAMS, KIT_DIR=str(self.kit))), \
                patch.object(mac, "BREW_MARIADB", str(self.base)):
            self.assertEqual(mac.mariadb_base(self.db), str(self.base))          # an old kit without the folder
            fixture(bundled / "bin" / "mariadbd")
            self.assertEqual(mac.mariadb_base(self.db), str(bundled))
            links = self.root / "links"
            with patch.object(setup, "no_space_path", side_effect=lambda path, real=setup.no_space_path: real(path, str(links))):
                setup.init_mariadb(self.db, "fixture", 3399, run=run)
            cmd = run.call_args.args[0]
            for arg in (cmd[0], cmd[2].removeprefix("--basedir="), cmd[3].removeprefix("--datadir=")):
                self.assertNotIn(" ", arg)                                       # mariadb-install-db splits at spaces
            self.assertEqual(os.path.realpath(cmd[2].removeprefix("--basedir=")), str(bundled))
            (self.data / "mysql").mkdir()
            self.assertEqual(mac.mariadb_base(self.db), str(bundled))            # made by it: stays with it
            Path(self.db, mac.BUNDLED_MARK).unlink()
            self.assertEqual(mac.mariadb_base(self.db), str(self.base))          # made by Homebrew's: stays with that
            (self.base / "bin" / "mariadbd").unlink()
            self.assertEqual(mac.mariadb_base(self.db), str(bundled))            # Homebrew's is gone
            (bundled / "bin" / "mariadbd").unlink()
            with self.assertRaisesRegex(RuntimeError, "whole Mac download"):
                mac.mariadb_base(self.db)

    def test_database_port_must_match_pid_data_and_command(self):
        fixture(self.data / "mariadb.pid", b"71\n")
        proc = Mock(pid=71)
        proc.name.return_value = "mariadbd"
        proc.cmdline.return_value = [self.daemon, "--port=3399", f"--datadir={self.data}"]
        proc.is_running.return_value = True
        self.enterContext(patch.dict(sys.modules, psutil=SimpleNamespace(Process=Mock(return_value=proc), Error=OSError)))
        socket = self.enterContext(patch.object(setup.socket, "socket"))
        socket.return_value.__enter__.return_value.connect_ex.side_effect = [1, 0, 0, 0]
        start = Mock(return_value=proc)
        self.assertIs(setup.start_mariadb(self.db, 3399, popen=start), proc)
        cmd = start.call_args.args[0]
        self.assertEqual(cmd[:2], [self.daemon, "--no-defaults"])
        for arg in (f"--basedir={self.base}", f"--datadir={self.data}", "--bind-address=127.0.0.1"):
            self.assertIn(arg, cmd)
        self.assertIsNone(setup.start_mariadb(self.db, 3399, popen=start))
        with self.assertRaises(RuntimeError):
            mac.verify_database(self.data, 3399, pid=72)
        proc.cmdline.return_value = [self.daemon, "--port=3399", "--datadir=/other"]
        with self.assertRaises(RuntimeError):
            setup.start_mariadb(self.db, 3399, popen=start)
        start.assert_called_once()

    def test_arm64_required_and_native_host_skips_wine(self):
        os.environ["XIFO_HOST64"] = fixture(self.root / "native host")
        with patch.object(mac.platform, "machine", return_value="x86_64"), self.assertRaises(RuntimeError):
            mac.preflight(self.db)
        with patch.object(mac.platform, "machine", return_value="arm64"), patch.object(mac, "wine_path") as wine:
            mac.preflight(self.db)
            wine.assert_not_called()
            os.environ.pop("XIFO_HOST64")
            mac.preflight(self.db)
            wine.assert_called_once()
            wine.side_effect = RuntimeError("Install Wine")
            said = Mock()
            mac.preflight(self.db, said)        # setup goes on: vana-client plays without Wine
            self.assertIn("vana-client", said.call_args.args[0])

    def test_vana_client_switched_on_needs_no_wine(self):
        import launcher_vana as vana
        self.assertFalse(mac.without_wine(self.kit, {"game_client": "vana"}))      # not installed
        fixture(Path(vana.exe(self.kit)))
        self.assertTrue(mac.without_wine(self.kit, {"game_client": "vana"}))
        self.assertFalse(mac.without_wine(self.kit, {}))                           # installed, switched off

    def test_server_architecture_and_version_before_setup(self):
        server = self.kit / "server"
        for name in PROGRAMS:
            fixture(server / name, bytes.fromhex("cffaedfe0c000001"))
        mac.verify_server(server)
        for magic, stride in (("cafebabe", 20), ("cafebabf", 32)):
            fat = bytes.fromhex(magic + "00000002")
            fat += bytes.fromhex("01000007").ljust(stride, b"\0") + bytes.fromhex("0100000c").ljust(stride, b"\0")
            fixture(server / "xi_map", fat)
            mac.verify_server(server)
        with patch.object(mac.os, "access", return_value=False), self.assertRaises(RuntimeError):
            mac.verify_server(server)
        (server / "sql").mkdir()
        fixture(self.kit / "VERSION.txt", TAG.encode())
        fixture(server / "VERSION.txt", b"v0.4.9")
        with patch.object(mac, "preflight"), self.assertRaisesRegex(RuntimeError, TAG):
            setup.run_setup(self.kit, setup.default_layout(self.kit), Mock(load_manifest=Mock(return_value=[])))
        for header in (b"\x7fELF", bytes.fromhex("cffaedfe07000001"), bytes.fromhex("cafebabe0000000101000007")):
            fixture(server / "xi_map", header)
            with self.assertRaisesRegex(RuntimeError, "xi_map"):
                mac.verify_server(server)


class Clients(MacCase):
    def test_macos_must_run_a_32_bit_import_before_it_marks_a_prefix_ready(self):
        os.environ["XIFO_WINE"] = fixture(self.root / "wine")
        cfg = {"ffxi_client_dir": str(self.root / "Game")}
        base = self.kit / "prefix"
        wow = base / "drive_c" / "windows" / "syswow64"
        wow.mkdir(parents=True)
        runner = Mock(return_value=1)
        with self.assertRaisesRegex(RuntimeError, "WoW64"):
            unix.prepare_prefix(self.kit, cfg, log=lambda s: None, run=runner)
        runner.assert_not_called()
        reg = fixture(wow / "regedit.exe")
        with self.assertRaisesRegex(RuntimeError, "32-bit registry"):
            unix.prepare_prefix(self.kit, cfg, log=lambda s: None, run=runner)
        self.assertEqual(runner.call_args.args[0][0], reg)
        self.assertFalse((base / unix.PREFIX_STAMP).exists())
        runner.return_value = 0
        with patch.object(unix, "ensure_vc_runtime", return_value=False):
            self.assertTrue(unix.prepare_prefix(self.kit, cfg, log=lambda s: None, run=runner))
            self.assertFalse(unix.prepare_prefix(self.kit, cfg, log=lambda s: None, run=runner))
        self.assertEqual(unix.prefix_state(self.kit), unix.wanted_state(self.kit, cfg))
        with patch.object(unix, "sandbox_registry_text", side_effect=["old", "new"]):
            self.assertNotEqual(unix.wanted_state(self.kit, cfg), unix.wanted_state(self.kit, cfg))

    def test_wine_rechecks_missing_or_wrong_architecture_vc_files(self):
        prefix = self.kit / "prefix"
        wow = prefix / "drive_c" / "windows" / "syswow64"
        fixture(prefix / unix.VC_STAMP, b"{}")
        report = []
        dll = bytearray(128)
        dll[0:2] = b"MZ"
        dll[60] = 128
        pe = bytes(dll) + b"PE\0\0"
        a = wow / "msvcp140.dll"
        b = wow / "vcruntime140.dll"
        fixture(a, pe + b"\x4c\x01")
        fixture(b, pe + b"\x64\x86")
        with patch.object(tp, "download_file") as download:
            runner = Mock(return_value=1638 & 255)
            self.assertFalse(unix.ensure_vc_runtime(self.kit, {}, log=report.append, run=runner))
            self.assertTrue(any("Lua add-ons" in line for line in report))
            b.write_bytes(pe + b"\x4c\x01")
            self.assertTrue(mac.ashita_runtime(prefix))
            self.assertFalse(unix.ensure_vc_runtime(self.kit, {}, log=report.append, run=runner))
            self.assertEqual(download.call_count, 1)
            b.unlink()
            def install(*args, **kwargs):
                b.write_bytes(pe + b"\x4c\x01")
                return 3010 & 255
            self.assertTrue(unix.ensure_vc_runtime(self.kit, {}, log=report.append, run=install))
            self.assertEqual(download.call_count, 2)

    def test_private_wine_prefix_and_ashita(self):
        wine = fixture(self.root / "Wine Stable.app" / "wine")
        os.environ.update(XIFO_WINE=wine, WINEPREFIX="another", WINESERVER="shared", WINEARCH="win32",
                          DYLD_INSERT_LIBRARIES="foreign")
        ashita = self.kit / "My Ashita"
        cli = fixture(ashita / "Ashita-cli.exe")
        start = Mock()
        with patch.object(unix, "umu_command", side_effect=AssertionError("Linux route")):
            self.assertIs(unix.start_game(self.kit, {}, ashita, "xiforever.ini", None, popen=start), start.return_value)
        self.assertEqual(start.call_args.args[0], [wine, cli, "xiforever.ini"])
        self.assertEqual(mac.command(["createprefix"]), [wine, "wineboot", "-u"])
        env = start.call_args.kwargs["env"]
        self.assertEqual(env["WINEPREFIX"], str(self.kit / "prefix"))
        self.assertEqual(env["WINEDLLOVERRIDES"], unix.VC_OVERRIDES)
        self.assertFalse({"WINESERVER", "WINEARCH", "DYLD_INSERT_LIBRARIES", "PROTONPATH"} & env.keys())
        with patch.object(os.path, "islink", return_value=True), self.assertRaises(RuntimeError):
            unix.game_env(self.kit, {})

    def test_stop_only_private_wineserver(self):
        os.environ["XIFO_WINE"] = fixture(self.root / "wine")
        server = fixture(self.root / "wineserver")
        run = Mock()
        mac.stop_game(self.kit, run=run)
        run.assert_not_called()
        (self.kit / "prefix" / "drive_c").mkdir(parents=True)
        mac.stop_game(self.kit, run=run)
        self.assertEqual(run.call_args.args[0], [server, "-k"])
        self.assertEqual(run.call_args.kwargs["env"]["WINEPREFIX"], str(self.kit / "prefix"))
        with patch.object(mac, "stop_game") as stop:
            unix.stop_game(self.kit)
            stop.assert_called_once_with(self.kit)

    def native(self):
        (self.kit / "logs").mkdir()
        os.environ.update(XIFO_HOST64=fixture(self.root / "XI host"), FFXI_USER="fixture", FFXI_SERVER="elsewhere")
        return {"ashita_dir": str(self.kit / "Ashita"), "ffxi_client_dir": str(self.root / "Game Files")}

    def test_native_login_and_shared_addons(self):
        cfg = self.native()
        for rel in ("addons", "resources", "config/addons", "scripts"):
            (Path(cfg["ashita_dir"]) / rel).mkdir(parents=True)
        proc = Mock(returncode=0)
        proc.poll.side_effect = [None, 0, 0]
        start, check = Mock(return_value=proc), Mock()
        with patch.object(Path, "symlink_to", autospec=True) as link, patch("time.sleep"):
            mac.play_native(self.kit, cfg, check, Mock(), popen=start)
        check.assert_called_once()
        proc.terminate.assert_not_called()
        data = self.kit / "Native"
        self.assertTrue((data / "USER").is_dir())
        self.assertCountEqual([c.args[0] for c in link.call_args_list],
                              [data / "ashita" / rel for rel in ("addons", "resources", "config/addons")])
        self.assertEqual(start.call_args.args[0], [os.environ["XIFO_HOST64"], "--game", cfg["ffxi_client_dir"],
                         "--server", "127.0.0.1", "--loader-version", "3.0.0",
                         "--data-dir", str(data), "--user-dir", str(data / "USER")])
        env = start.call_args.kwargs["env"]
        self.assertEqual({k: v for k, v in env.items() if k.startswith("FFXI_")}, {"FFXI_ADDONS": "1"})

    def test_native_cancel_timeout_and_exit_error(self):
        cfg = self.native()
        proc = Mock()
        proc.poll.return_value = None
        proc.wait.side_effect = [subprocess.TimeoutExpired("fixture", 10), 0]
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            mac.play_native(self.kit, cfg, Mock(side_effect=RuntimeError("cancelled")), Mock(), popen=Mock(return_value=proc))
        proc.terminate.assert_called_once()
        proc.kill.assert_called_once()
        self.assertEqual(proc.wait.call_count, 2)
        proc.poll.return_value = proc.returncode = 17
        with self.assertRaisesRegex(RuntimeError, "17"):
            mac.play_native(self.kit, cfg, Mock(), Mock(), popen=Mock(return_value=proc))

    def test_native_conflicting_addons_folder_kept(self):
        cfg = self.native()
        (Path(cfg["ashita_dir"]) / "addons").mkdir(parents=True)
        saved = Path(fixture(self.kit / "Native" / "ashita" / "addons" / "saved.txt"))
        start = Mock()
        with self.assertRaises(RuntimeError):
            mac.play_native(self.kit, cfg, Mock(), Mock(), popen=start)
        start.assert_not_called()
        self.assertEqual(saved.read_bytes(), b"fixture")


class KitArchive(MacCase):
    def test_arm64_gate_permissions_checksum_and_update(self):
        fixture(self.kit / "setup.sh")
        fixture(self.kit / "config.json", b"private")
        exe = fixture(self.kit / pack.LINUX_EXE)
        out = self.root / "out"
        args = [TAG, "--platform", "macos", "--out", str(out)]
        with patch.object(pack, "HERE", str(self.kit)), patch.object(pack, "tracked", return_value=["setup.sh"]), \
             patch.object(pack.subprocess, "run") as run, redirect_stdout(io.StringIO()):
            fixture(self.kit / "lib" / "mariadb-macos" / "bin" / "mariadbd")
            run.side_effect = subprocess.CalledProcessError(1, "lipo")
            with self.assertRaises(subprocess.CalledProcessError):
                pack.main(args)
            run.assert_called_once_with(["lipo", exe, "-verify_arch", "arm64"], check=True)
            self.assertFalse(out.exists())
            run.side_effect = None
            run.return_value.stdout = ""
            (self.kit / "lib" / "mariadb-macos" / "bin" / "mariadbd").unlink()
            with self.assertRaisesRegex(SystemExit, "macos_bundle.py"):     # no database to put in the download
                pack.main(args)
            fixture(self.kit / "lib" / "mariadb-macos" / "bin" / "mariadbd")
            self.assertEqual(pack.main(args), 0)
        target = out / KIT
        self.assertEqual((out / mac.SUMS).read_text(), f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {KIT}\n")
        command = "Start XI Forever Offline.command"
        with tarfile.open(target) as archive:
            for name in ("setup.sh", pack.LINUX_EXE, command, "lib/mariadb-macos/bin/mariadbd"):
                self.assertEqual(archive.getmember(pack.TOP + name).mode, 0o755)
            self.assertIn(b'exec ./XI-Forever-Offline "$@"', archive.extractfile(pack.TOP + command).read())
            self.assertNotIn(pack.TOP + "config.json", archive.getnames())
        installed = self.root / "installed"
        fixture(installed / "config.json", b"preserve")
        update._unpack_tar(target, installed, log=Mock())
        self.assertEqual(update.installed_version(installed), TAG)
        self.assertEqual((installed / "config.json").read_bytes(), b"preserve")
        if os.name != "nt":
            self.assertTrue(os.access(installed / command, os.X_OK))


if __name__ == "__main__":
    unittest.main()
