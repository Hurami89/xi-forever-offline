"""Unit tests for Steam Frame detection, Proton discovery, VR config, native client, and arm64 packaging."""

import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))

import launcher_linux as ll
import launcher_setup as ls
import launcher_steam_frame as sf
import package_kit as pk
import package_server as ps


class SteamFrameDetectionTests(unittest.TestCase):
    def test_is_steam_frame_vs_deck(self):
        steamos = 'NAME="SteamOS"\nID=steamos\n'
        ubuntu = 'NAME="Ubuntu"\nID=ubuntu\n'
        self.assertTrue(sf.is_steam_frame(os_release=steamos, board="", machine="aarch64", env={}))
        self.assertTrue(ll.is_steam_deck(os_release=steamos, board="Jupiter", env={}))
        self.assertFalse(sf.is_steam_frame(os_release=steamos, board="Jupiter", machine="x86_64", env={}))
        self.assertFalse(sf.is_steam_frame(os_release=ubuntu, board="PC", machine="aarch64", env={}))
        self.assertTrue(sf.is_steam_frame(os_release=ubuntu, board="PC", machine="x86_64", env={"XIFO_STEAM_FRAME": "1"}))
        self.assertFalse(ll.is_steam_deck(os_release=steamos, board="Jupiter", env={"XIFO_STEAM_FRAME": "1"}))

    def test_mariadb_package_selection_and_urls(self):
        x64_name = "mariadb-11.4.5-linux-systemd-x86_64.tar.gz"
        arm_name = "mariadb-11.4.5-linux-systemd-aarch64.tar.gz"
        win_name = "mariadb-11.4.5-winx64.zip"

        self.assertTrue(ls.mariadb_package_wanted(arm_name, linux=True, arch="aarch64"))
        self.assertFalse(ls.mariadb_package_wanted(x64_name, linux=True, arch="aarch64"))
        self.assertTrue(ls.mariadb_package_wanted(x64_name, linux=True, arch="x86_64"))
        self.assertFalse(ls.mariadb_package_wanted("mariadb-11.4.5-linux-aarch64-debug.tar.gz", linux=True, arch="aarch64"))
        self.assertTrue(ls.mariadb_package_wanted(win_name, linux=False))

        url = ls.mariadb_archive_url({"version": "11.4.5", "name": arm_name}, linux=True)
        self.assertEqual(url, f"https://archive.mariadb.org/mariadb-11.4.5/bintar-linux-systemd-aarch64/{arm_name}")
        url_x64 = ls.mariadb_archive_url({"version": "11.4.5", "name": x64_name}, linux=True)
        self.assertEqual(url_x64, f"https://archive.mariadb.org/mariadb-11.4.5/bintar-linux-systemd-x86_64/{x64_name}")


class ProtonDiscoveryTests(unittest.TestCase):
    def test_find_system_proton_priority_and_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            common = root / ".local/share/Steam/steamapps/common"
            p9 = common / "Proton 9.0"
            pexp = common / "Proton - Experimental"
            parm = common / "Proton ARM64"
            for d in (p9, pexp, parm):
                d.mkdir(parents=True)
                (d / "proton").write_text("#!/bin/sh\n", encoding="ascii")

            self.assertEqual(sf.find_system_proton(home=tmp, env={}), str(parm))
            self.assertEqual(
                sf.find_system_proton(home=tmp, env={"XIFO_STEAM_FRAME_PROTON": str(p9)}),
                str(p9),
            )

            kit = str(root / "kit")
            env = sf.frame_proton_env(kit, {"steam_frame": True}, proton_dir=str(parm), base={})
            self.assertEqual(env["STEAM_COMPAT_DATA_PATH"], os.path.join(kit, "prefix"))
            self.assertEqual(env["WINEPREFIX"], os.path.join(kit, "prefix", "pfx"))
            self.assertEqual(env["PROTON_USE_XALIA"], "0")
            self.assertIn(ll.VC_OVERRIDES, env["WINEDLLOVERRIDES"])


class SteamFrameConfigTests(unittest.TestCase):
    def test_configure_vr_boot_ini_disables_hardware_cursor(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = Path(tmp) / "xiforever.ini"
            content = (
                "[ashita.input]\r\n"
                "mouse.unhook = 1\r\n"
                "0021 = 1\r\n"
                "\r\n"
                "[ffxi.registry]\r\n"
                "0020 = 0\r\n"
                "0021 = 1\r\n"
                "padmode000 = 1,1,0,0,1,1\r\n"
                "\r\n"
                "[other]\r\n"
                "foo = bar\r\n"
            )
            ini_path.write_bytes(content.encode("utf-8"))

            self.assertTrue(sf.configure_vr_boot_ini(str(ini_path)))
            updated = ini_path.read_bytes().decode("utf-8")
            self.assertIn("\r\n", updated)
            self.assertIn("[ashita.input]\r\nmouse.unhook = 1\r\n0021 = 1\r\n", updated)
            self.assertIn("[ffxi.registry]\r\n0020 = 0\r\n0021 = 0\r\npadmode000 = 1,1,0,0,1,1\r\n", updated)
            self.assertIn("[other]\r\nfoo = bar\r\n", updated)
            self.assertFalse(sf.configure_vr_boot_ini(str(ini_path)))

            missing_key = Path(tmp) / "missing.ini"
            missing_key.write_bytes(b"[ffxi.registry]\n0020 = 0\n")
            self.assertTrue(sf.configure_vr_boot_ini(str(missing_key)))
            self.assertEqual(missing_key.read_bytes().decode("utf-8"), "[ffxi.registry]\n0020 = 0\n0021 = 0\n")
            self.assertFalse(sf.configure_vr_boot_ini(str(missing_key)))

    def test_configure_vr_gamepad_boot_ini_sets_western_xinput_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = Path(tmp) / "xiforever.ini"
            ini_path.write_bytes(b"[ffxi.registry]\r\n0020 = 0\r\npadsin000 = -1,-1,-1\r\n")
            self.assertTrue(sf.configure_vr_gamepad_boot_ini(str(ini_path)))
            updated = ini_path.read_bytes().decode("utf-8")
            self.assertIn("\r\n", updated)
            self.assertIn("padmode000 = 1,1,0,0,0,1", updated)
            self.assertNotIn("padsin000 = -1", updated)
            # Second call is a no-op once configured
            self.assertFalse(sf.configure_vr_gamepad_boot_ini(str(ini_path)))

            # Custom non-default padsin000 is preserved
            custom_ini = Path(tmp) / "custom.ini"
            custom_ini.write_bytes(b"[ffxi.registry]\npadmode000 = 1,1,0,0,0,1\npadsin000 = 8,9,10,11,0,1,2,3\n")
            self.assertFalse(sf.configure_vr_gamepad_boot_ini(str(custom_ini)))
            self.assertIn("padsin000 = 8,9,10,11,0,1,2,3", custom_ini.read_text(encoding="utf-8"))

            # Enabled (managed) launcher_gamepad config is respected and left untouched
            kit = Path(tmp) / "kit"
            kit.mkdir()
            (kit / "gamepad.json").write_text('{"managed": true, "enabled": true}\n', encoding="utf-8")
            unconf = Path(tmp) / "unconf.ini"
            unconf.write_bytes(b"[ffxi.registry]\n0020 = 0\n")
            self.assertFalse(sf.configure_vr_gamepad_boot_ini(str(unconf), kit=str(kit)))
            self.assertNotIn("padsin000", unconf.read_text(encoding="utf-8"))

    def test_configure_vr_settings_nameplate_and_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "vr-settings.ini"
            self.assertTrue(sf.configure_vr_settings_ini(str(settings_path)))
            text = settings_path.read_text(encoding="utf-8")
            self.assertIn("[vr]", text)
            self.assertIn("scale=1.25", text)
            self.assertIn("ui_dist=1.5", text)
            self.assertIn("ui_size=70", text)
            self.assertIn("ui_down=10", text)
            self.assertIn("ui_yaw=0", text)
            self.assertIn("lying=0", text)
            self.assertIn("labelscale=0.7", text)
            self.assertIn("menu_width=2560", text)
            self.assertIn("menu_height=1080", text)
            self.assertFalse(sf.configure_vr_settings_ini(str(settings_path)))

            custom_vr = Path(tmp) / "custom-vr-settings.ini"
            custom_vr.write_text(
                "[vr]\nui_dist=2.25\nui_size=90\nui_down=-5\nui_yaw=15\nlying=1\n",
                encoding="utf-8",
            )
            self.assertTrue(sf.configure_vr_settings_ini(str(custom_vr)))
            custom_text = custom_vr.read_text(encoding="utf-8")
            self.assertIn("ui_dist=2.25", custom_text)
            self.assertIn("ui_size=90", custom_text)
            self.assertIn("ui_down=-5", custom_text)
            self.assertIn("ui_yaw=15", custom_text)
            self.assertIn("lying=1", custom_text)
            self.assertIn("scale=1.25", custom_text)
            self.assertFalse(sf.configure_vr_settings_ini(str(custom_vr)))

            np_path = Path(tmp) / "nameplate.ini"
            np_path.write_bytes(b"[Settings]\r\nFontSizeInPx=24.000000\r\nHideStars=1\r\nNameMode=2\r\n")
            self.assertTrue(sf.configure_vr_nameplate_ini(str(np_path)))
            np_text = np_path.read_bytes().decode("utf-8")
            self.assertIn("FontSizeInPx=24.000000\r\n", np_text)
            self.assertIn("DamageFontSizeInPx=32.000000\r\n", np_text)
            self.assertIn("HideStars=1\r\n", np_text)
            self.assertIn("NameMode=2\r\n", np_text)
            self.assertFalse(sf.configure_vr_nameplate_ini(str(np_path)))
            self.assertTrue(sf.configure_vr_nameplate_ini(str(np_path), overwrite=True))
            np_over = np_path.read_bytes().decode("utf-8")
            self.assertIn("FontSizeInPx=36.000000\r\n", np_over)
            self.assertIn("DamageFontSizeInPx=32.000000\r\n", np_over)
            self.assertIn("HideStars=1\r\n", np_over)
            self.assertIn("NameMode=2\r\n", np_over)

            script_path = Path(tmp) / "xiforever.txt"
            self.assertFalse(sf.configure_vr_script(str(script_path)))
            script_path.write_bytes(b"/addon load ximenu\r\n/addon load xiris\r\n")
            self.assertTrue(sf.configure_vr_script(str(script_path)))
            st = script_path.read_bytes().decode("utf-8")
            self.assertIn("/wait 1\r\n/drawdistance setw 3\r\n/drawdistance setm 3\r\n", st)
            self.assertFalse(sf.configure_vr_script(str(script_path)))

    def test_start_vr_keyboard_passes_app_name_and_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp) / "kit"
            kb = kit / "lib" / "xifo-vr-keyboard"
            kb.parent.mkdir(parents=True)
            kb.write_bytes(b"KB")
            icon = kit / "assets" / "ui" / "icon.png"
            icon.parent.mkdir(parents=True)
            icon.write_bytes(b"PNG")

            calls = []

            class FakeProc:
                def poll(self):
                    return None

            def fake_popen(cmd, **_kw):
                calls.append(cmd)
                return FakeProc()

            old_proc = sf._VR_KB_PROC
            old_appid = os.environ.get("SteamAppId")
            sf._VR_KB_PROC = None
            os.environ["SteamAppId"] = "3185661019"
            try:
                self.assertIsNone(sf.start_vr_keyboard(str(kit), {"vr_keyboard": False}, None, popen=fake_popen))
                proc = sf.start_vr_keyboard(str(kit), {}, None, popen=fake_popen)
                self.assertIsNotNone(proc)
                self.assertEqual(len(calls), 1)
                self.assertEqual(
                    calls[0],
                    [
                        str(kb),
                        "--app-name",
                        "Final Fantasy XI",
                        "--app-key",
                        "steam.app.3185661019",
                        "--app-image",
                        str(icon),
                    ],
                )
            finally:
                sf._VR_KB_PROC = old_proc
                if old_appid is None:
                    os.environ.pop("SteamAppId", None)
                else:
                    os.environ["SteamAppId"] = old_appid

    def test_steam_shortcut_vdf_name_and_icon_resolution(self):
        import struct

        def vdf_str(k, v):
            return b"\x01" + k.encode("utf-8") + b"\x00" + v.encode("utf-8") + b"\x00"

        def vdf_u32(k, v):
            return b"\x02" + k.encode("utf-8") + b"\x00" + struct.pack("<I", v)

        def vdf_map(k, body):
            return b"\x00" + k.encode("utf-8") + b"\x00" + body + b"\x08"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kit = root / "kit"
            kb = kit / "lib" / "xifo-vr-keyboard"
            kb.parent.mkdir(parents=True)
            kb.write_bytes(b"KB")
            fallback_icon = kit / "assets" / "ui" / "icon.png"
            fallback_icon.parent.mkdir(parents=True)
            fallback_icon.write_bytes(b"PNG")
            custom_icon = root / "custom.png"
            custom_icon.write_bytes(b"ICON")

            steam_root = root / "Steam"
            cfg_dir = steam_root / "userdata" / "68535563" / "config"
            cfg_dir.mkdir(parents=True)
            vdf_path = cfg_dir / "shortcuts.vdf"

            entry0 = (
                vdf_u32("appid", 0x83605FAD)
                + vdf_str("AppName", "Other Game")
                + vdf_str("Exe", '"/opt/other/game"')
                + vdf_str("icon", "")
                + vdf_map("tags", b"")
            )
            entry1 = (
                vdf_u32("appid", 3185661019)
                + vdf_str("AppName", "XI: Forever Offline")
                + vdf_str("Exe", f'"{kit / "XI-Forever-Offline"}"')
                + vdf_str("icon", str(custom_icon))
                + vdf_map("tags", vdf_str("0", "RPG"))
            )
            raw = vdf_map("shortcuts", vdf_map("0", entry0) + vdf_map("1", entry1)) + b"\x08"
            vdf_path.write_bytes(raw)

            entries = sf.parse_steam_shortcuts(raw)
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[1]["appid"], 3185661019)
            self.assertEqual(entries[1]["appname"], "XI: Forever Offline")

            env = {
                "SteamAppId": "3185661019",
                "STEAM_COMPAT_CLIENT_INSTALL_PATH": str(steam_root),
            }
            self.assertEqual(
                sf.vr_app_identity(str(kit), env=env),
                ("steam.app.3185661019", "XI: Forever Offline", str(custom_icon)),
            )

            # Empty icon falls back to kit/assets/ui/icon.png
            entry1_no_icon = (
                vdf_u32("appid", 3185661019)
                + vdf_str("AppName", "My Custom FFXI")
                + vdf_str("Exe", f'"{kit / "XI-Forever-Offline"}"')
                + vdf_str("icon", "")
                + vdf_map("tags", b"")
            )
            vdf_path.write_bytes(vdf_map("shortcuts", vdf_map("0", entry1_no_icon)) + b"\x08")
            self.assertEqual(
                sf.vr_app_identity(str(kit), env=env),
                ("steam.app.3185661019", "My Custom FFXI", str(fallback_icon)),
            )

            # start_vr_keyboard picks up resolved shortcut name from env
            calls = []

            class FakeProc:
                def poll(self):
                    return None

            old_proc = sf._VR_KB_PROC
            old_appid = os.environ.get("SteamAppId")
            old_steam = os.environ.get("STEAM_COMPAT_CLIENT_INSTALL_PATH")
            sf._VR_KB_PROC = None
            os.environ["SteamAppId"] = "3185661019"
            os.environ["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(steam_root)
            try:
                sf.start_vr_keyboard(str(kit), {}, None, popen=lambda cmd, **_kw: calls.append(cmd) or FakeProc())
                self.assertEqual(
                    calls[0],
                    [
                        str(kb),
                        "--app-name",
                        "My Custom FFXI",
                        "--app-key",
                        "steam.app.3185661019",
                        "--app-image",
                        str(fallback_icon),
                    ],
                )
            finally:
                sf._VR_KB_PROC = old_proc
                if old_appid is None:
                    os.environ.pop("SteamAppId", None)
                else:
                    os.environ["SteamAppId"] = old_appid
                if old_steam is None:
                    os.environ.pop("STEAM_COMPAT_CLIENT_INSTALL_PATH", None)
                else:
                    os.environ["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = old_steam

            # Missing shortcuts.vdf falls back to Final Fantasy XI
            vdf_path.unlink()
            self.assertEqual(
                sf.vr_app_identity(str(kit), env=env),
                ("steam.app.3185661019", "Final Fantasy XI", str(fallback_icon)),
            )


class PackagingAndLocalServerTests(unittest.TestCase):
    def test_local_server_package_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            dl = Path(tmp) / "downloads/server"
            dl.mkdir(parents=True)
            tar_path = dl / "xi-forever-offline-server-v0.1.0-linux-arm64.tar.gz"
            with tarfile.open(tar_path, "w:gz") as tf:
                import io
                data = b"ok"
                info = tarfile.TarInfo("xi-forever-offline-server-v0.1.0/README.md")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
            self.assertEqual(sf.local_server_package(tmp, arch="arm64"), str(tar_path))
            self.assertIsNone(sf.local_server_package(tmp, arch="x64"))

    def test_package_names_for_x64_and_arm64(self):
        self.assertEqual(pk.linux_kit_names("v1.0.0", "x64"), ("xi-forever-offline-v1.0.0-linux-x64.tar.gz", "SHA256SUMS-linux.txt"))
        self.assertEqual(pk.linux_kit_names("v1.0.0", "arm64"), ("xi-forever-offline-v1.0.0-linux-arm64.tar.gz", "SHA256SUMS-linux-arm64.txt"))
        self.assertEqual(ps.linux_server_names("v1.0.0", "x64"), ("xi-forever-offline-server-v1.0.0-linux-x64.tar.gz", "SHA256SUMS-linux.txt"))
        self.assertEqual(ps.linux_server_names("v1.0.0", "arm64"), ("xi-forever-offline-server-v1.0.0-linux-arm64.tar.gz", "SHA256SUMS-linux-arm64.txt"))


class GameIdleUiTests(unittest.TestCase):
    def test_game_idle_ui_helper(self):
        import types
        import launcher_widgets as lw

        top_idle = types.SimpleNamespace(game_idle_ui=True)
        w_top = types.SimpleNamespace(winfo_toplevel=lambda: top_idle, app=None)
        self.assertTrue(lw.game_idle_ui(w_top))

        top_active = types.SimpleNamespace(game_idle_ui=False)
        w_app = types.SimpleNamespace(winfo_toplevel=lambda: top_active, app=types.SimpleNamespace(game_idle_ui=True))
        self.assertTrue(lw.game_idle_ui(w_app))

        w_none = types.SimpleNamespace(winfo_toplevel=lambda: top_active, app=types.SimpleNamespace(game_idle_ui=False))
        self.assertFalse(lw.game_idle_ui(w_none))

    def test_crystal_bar_paints_once_when_idle(self):
        import types
        import launcher_widgets as lw

        calls = []
        after_delays = []
        bar = object.__new__(lw._WaveLoader)
        bar.items = [(1, 2)]
        bar.ready = True
        bar._painted_ready = False
        bar.phase = 0.0
        bar.winfo_toplevel = lambda: types.SimpleNamespace(game_idle_ui=True)
        bar.itemconfigure = lambda *a, **kw: calls.append((a, kw))
        bar.after = lambda delay, *_a: after_delays.append(delay) or 1

        bar._tick(40)
        bar._tick(40)
        self.assertEqual(len(calls), 2)
        self.assertEqual(after_delays, [1000, 1000])

    def test_image_crystal_bar_paints_once_when_idle(self):
        import types
        import launcher_widgets as lw

        calls = []
        after_delays = []
        bar = object.__new__(lw.CrystalLoader)
        bar.items = [1, 2]
        bar.LEVELS = 8
        bar.ready_at = 1.0
        bar.green = [f"g{i}" for i in range(16)]
        bar.base_y = 10
        bar._painted_idle = False
        bar.phase = 0.0
        bar.winfo_toplevel = lambda: types.SimpleNamespace(game_idle_ui=True)
        bar.itemconfigure = lambda *a, **kw: calls.append((a, kw))
        bar.coords = lambda *_a: [5, 10]
        bar.after = lambda delay, *_a: after_delays.append(delay) or 1

        bar._tick(40)
        bar._tick(40)
        self.assertEqual(len(calls), 2)
        self.assertEqual(after_delays, [1000, 1000])


class NativeXiOnAnythingTests(unittest.TestCase):
    def test_use_native_vr_client_toggle_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp)
            self.assertFalse(sf.use_native_vr_client(str(kit), {"steam_frame_client": "xionanything"}, env={}))

            exe = kit / "xi-on-anything" / "host64"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"\x7fELF")

            self.assertTrue(sf.use_native_vr_client(str(kit), {}, env={}))
            self.assertTrue(sf.use_native_vr_client(str(kit), {"steam_frame_client": "xionanything"}, env={}))
            self.assertFalse(sf.use_native_vr_client(str(kit), {"steam_frame_client": "proton"}, env={}))
            self.assertTrue(sf.use_native_vr_client(str(kit), {}, env={"XIFO_STEAM_FRAME_CLIENT": "xionanything"}))
            self.assertFalse(sf.use_native_vr_client(str(kit), {"steam_frame_client": "xionanything"}, env={"XIFO_STEAM_FRAME_CLIENT": "proton"}))

            old_flag = os.environ.pop("XIFO_STEAM_FRAME_CLIENT", None)
            orig_mac = ll.IS_MAC
            ll.IS_MAC = False
            try:
                self.assertTrue(ll.uses_native_vr_client(str(kit), {"steam_frame": True}))
                self.assertFalse(ll.uses_native_vr_client(str(kit), {"steam_frame": True, "steam_frame_client": "proton"}))
            finally:
                ll.IS_MAC = orig_mac
                if old_flag is not None:
                    os.environ["XIFO_STEAM_FRAME_CLIENT"] = old_flag

            class FakeProc:
                def __init__(self, rc):
                    self._rc = rc
                def poll(self):
                    return self._rc

            orig_pids = ll.pids_named
            ll.pids_named = lambda _name: []
            try:
                self.assertTrue(ll.game_running(FakeProc(None)))
                self.assertFalse(ll.game_running(FakeProc(0)))
                ll.pids_named = lambda name: [1234] if name == "host64" else []
                self.assertTrue(ll.game_running(FakeProc(0)))
            finally:
                ll.pids_named = orig_pids

    def test_prepare_and_start_native_vr_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp)
            exe = kit / "xi-on-anything" / "host64"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"\x7fELF")
            (kit / "xi-on-anything" / "lib").mkdir(parents=True)
            (kit / "Era-DATs").mkdir()
            reg = kit / "xi-on-anything" / "assets" / "ffxi.reg"
            reg.parent.mkdir(parents=True)
            reg.write_text("REG", encoding="utf-8")

            ashita = kit / "Ashita"
            (ashita / "addons" / "ximenu").mkdir(parents=True)
            (ashita / "addons" / "ximenu" / "ximenu.lua").write_text("-- ximenu", encoding="utf-8")
            (ashita / "addons" / "Gambits").mkdir(parents=True)
            (ashita / "addons" / "Gambits" / "Gambits.lua").write_text("-- gambits", encoding="utf-8")
            (ashita / "addons" / "autologin").mkdir(parents=True)
            (ashita / "addons" / "autologin" / "autologin.lua").write_text("-- autologin", encoding="utf-8")
            (ashita / "addons" / "xiris").mkdir(parents=True)
            (ashita / "config" / "ximenu").mkdir(parents=True)
            (ashita / "config" / "ximenu" / "defaults.ini").write_text("[ok]\n", encoding="utf-8")
            (ashita / "scripts").mkdir(parents=True)
            (ashita / "scripts" / "xiforever.txt").write_text(
                "/load minimap\n"
                "/addon load autologin 0\n"
                "/addon load Gambits\n"
                "/addon load ximenu\n"
                "/addon load xiris\n"
                "/bind insert /ashita\n"
                "/drawdistance setw 3\n",
                encoding="utf-8",
            )

            game = kit / "SquareEnix" / "FINAL FANTASY XI"
            game.mkdir(parents=True)

            captured = {}

            class FakeProc:
                def poll(self):
                    return None
                def terminate(self):
                    captured["terminated"] = True
                def wait(self, timeout=None):
                    return 0

            def fake_popen(cmd, cwd=None, env=None, stdout=None, stderr=None):
                captured["cmd"] = cmd
                captured["cwd"] = cwd
                captured["env"] = env
                return FakeProc()

            sf.start_native_vr_game(
                str(kit),
                {
                    "ffxi_client_dir": str(game),
                    "server_host": "127.0.0.1",
                    "game_user": "player1",
                    "game_pass": "s3cr3t!",
                },
                str(ashita),
                popen=fake_popen,
                env={"XIFO_VR_FAKE": "1"},
            )
            self.assertIn("--vr", captured["cmd"])
            self.assertIn("--vr-fake", captured["cmd"])
            self.assertIn("--dats", captured["cmd"])
            self.assertIn("--reg", captured["cmd"])
            self.assertIn("--user", captured["cmd"])
            self.assertIn("player1", captured["cmd"])
            self.assertNotIn("s3cr3t!", captured["cmd"])
            self.assertEqual(captured["env"]["FFXI_PASSWORD"], "s3cr3t!")
            self.assertEqual(captured["env"]["FFXI_VR"], "1")
            self.assertEqual(captured["cmd"][captured["cmd"].index("--game") + 1], str(game))
            self.assertTrue((kit / "xi-on-anything" / "data" / "vr-settings.ini").is_file())
            self.assertTrue((kit / "xi-on-anything" / "data" / "ashita" / "addons" / "ximenu" / "ximenu.lua").is_file())
            self.assertFalse((kit / "xi-on-anything" / "data" / "ashita" / "addons" / "xiris").exists())
            self.assertTrue((kit / "xi-on-anything" / "data" / "ashita" / "config" / "ximenu" / "defaults.ini").is_file())
            addons_cfg = (kit / "xi-on-anything" / "data" / "addons.cfg").read_text(encoding="utf-8")
            self.assertIn("ximenu = on", addons_cfg)
            self.assertIn("Gambits = on", addons_cfg)
            self.assertNotIn("xiris =", addons_cfg)
            self.assertIn("autologin = on", addons_cfg)
            default_txt = (kit / "xi-on-anything" / "data" / "ashita" / "scripts" / "default.txt").read_text(encoding="utf-8")
            self.assertIn("/autologin 0", default_txt)
            self.assertNotIn("/addon load autologin", default_txt)
            self.assertIn("/bind insert /ashita", default_txt)
            self.assertIn("/drawdistance setw 3", default_txt)
            self.assertNotIn("/load minimap", default_txt)
            native_al = (kit / "xi-on-anything" / "data" / "ashita" / "addons" / "autologin" / "autologin.lua").read_text(encoding="utf-8")
            self.assertIn("write_int32", native_al)
            self.assertNotIn("ffi.cast", native_al)
            sf.stop_native_vr_game()
            self.assertTrue(captured.get("terminated"))

            # Verify start_game dispatches to native client when steam_frame_client == "xionanything".
            captured.clear()
            sf.start_game(
                str(kit),
                {
                    "steam_frame_client": "xionanything",
                    "ffxi_client_dir": str(game),
                    "game_user": "player1",
                    "game_pass": "s3cr3t!",
                },
                str(ashita),
                "xiforever.ini",
                None,
                popen=fake_popen,
            )
            self.assertEqual(captured["cmd"][0], str(exe))
            self.assertIn("--vr", captured["cmd"])
            sf.stop_native_vr_game()


if __name__ == "__main__":
    unittest.main(verbosity=1)
