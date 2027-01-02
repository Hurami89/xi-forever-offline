"""VanaCore as an optional game client (launcher_vanacore.py, 2026-12-17; redhairss's set-up, Hurami: off by default).
python dev/launcher-tests/test_vanacore.py      (nothing outside a temporary folder is touched)"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_thirdparty as tp   # noqa: E402
import launcher_vanacore as vc     # noqa: E402

BOOT = """[ashita.launcher]
autoclose = 1

[ashita.boot]
; the loader
file        = .\\\\bootloader\\\\xiloader.exe
command     = --server 127.0.0.1 --user player1 --pass secret1
script      = xiforever.txt

[ffxi.registry]
0001 = 1920
0002 = 1080
0037 = 1280
0038 = 720
padmode000 = 1,0,0,0,1,1
padsin000 = -1
"""
SCRIPT = """# made by the launcher
/load addons
/load minimap
/load truefps
/addon load fps
/addon load squad
/addon load autologin Hurami
/addon load dlss5
/addon load gone
/bind SYSRQ /screenshot hide
/bind !l /sl
/wait 3
"""


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.kit, self.ashita = os.path.join(self.root, "kit"), os.path.join(self.root, "ashita")
        self.vc = os.path.join(self.kit, "VanaCore")
        write(os.path.join(self.vc, "VanaCore.exe"), "x")
        write(os.path.join(self.vc, "addons", "vanacore", "vana", "vana.lua"))
        write(os.path.join(self.ashita, "bootloader", "xiloader.exe"), "loader")
        write(os.path.join(self.ashita, "plugins", "minimap.dll"), "m")
        for name in ("squad", "fps", "autologin", "dlss5", "libs"):
            write(os.path.join(self.ashita, "addons", name, name + ".lua"), "-- " + name)
        write(os.path.join(self.ashita, "config", "addons", "squad", "settings.lua"), "one")
        write(os.path.join(self.ashita, "scripts", "xiforever.txt"), SCRIPT)
        write(os.path.join(self.ashita, "config", "boot", "xiforever.ini"), BOOT)
        # the game's own folders (2026-12-18): VanaCore is told where they are, as Ashita's Sandbox is
        self.game = os.path.join(self.root, "game", "SquareEnix")
        self.ffxi, self.pol = os.path.join(self.game, "FINAL FANTASY XI"), os.path.join(self.game, "PlayOnlineViewer")
        write(os.path.join(self.ffxi, "FFXiMain.dll"), "g")
        write(os.path.join(self.pol, "pol.exe"), "p")
        self.cfg = {"ffxi_client_dir": self.ffxi, "pol_dir": self.pol}

    def boot_lines(self):
        with open(os.path.join(self.vc, "scripts", "boot.txt"), encoding="utf-8") as handle:
            return [line.strip() for line in handle if line.strip() and not line.startswith("#")]


class Switch(Base):
    def test_off_unless_switched_on_and_installed(self):
        self.assertFalse(vc.use(self.kit, {}, True, windows=True))                       # the default: Ashita
        self.assertFalse(vc.use(self.kit, {"game_client": "ashita"}, True, windows=True))
        self.assertTrue(vc.use(self.kit, {"game_client": "vanacore"}, True, windows=True))
        self.assertFalse(vc.use(self.kit, {"game_client": "vanacore"}, False, windows=True))   # GM game, a visit
        self.assertFalse(vc.use(self.kit, {"game_client": "vanacore"}, True, windows=False))   # Linux, Mac
        os.remove(os.path.join(self.vc, "VanaCore.exe"))
        self.assertFalse(vc.use(self.kit, {"game_client": "vanacore"}, True, windows=True))    # not installed

    def test_start_runs_vanacore_in_its_own_folder(self):
        calls = []
        vc.start(self.kit, popen=lambda args, **kw: calls.append((args, kw)))
        self.assertEqual(calls[0][0], [os.path.join(self.vc, "VanaCore.exe")])
        self.assertEqual(calls[0][1]["cwd"], self.vc)


class CharacterCards(Base):
    def test_no_choice_or_invalid_slot(self):
        for slot in (None, -1, 16, "3", False):
            self.assertIsNone(vc.card_notice({"autologin": "1"}, slot))

    def test_selected_card_matches_one_based_slot(self):
        self.assertIn("both point to slot 1", vc.card_notice({"autologin": "1"}, 0))
        self.assertIn("both point to slot 16", vc.card_notice({"autologin": "1", "autologin.character": "16"}, 15))

    def test_native_default_and_disabled(self):
        for client in ({}, {"autologin": "0", "autologin.character": "4"}):
            self.assertIn("Auto-login is off", vc.card_notice(client, 2))
        self.assertIn("slot 1, but you picked slot 3", vc.card_notice({"autologin": "1"}, 2))

    def test_unrecognized_value_is_not_printed(self):
        message = vc.card_notice({"autologin": "1", "autologin.character": "badsetting"}, 1)
        self.assertIn("Hold Shift", message)
        self.assertNotIn("badsetting", message)

    def test_era_card_diagnosis_leaves_native_settings_alone(self):
        path = os.path.join(self.vc, "vanacore.ini")
        write(path, "\ufeff[CLIENT]\nAutoLogin = 1\nAutologin.Character = 2\nkeep=value\n[ffxi]\nautologin.character=3\n")
        # This test needs only a synthetic settings file. No folder links or client processes.
        with patch.object(vc, "join_folders", return_value=([], [])):
            said = vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg, card_slot=2)
            again = vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        text = "\n".join(said)
        self.assertIn("slot 2, but you picked slot 3", text)
        self.assertIn("Hold Shift", text)
        self.assertNotIn("secret1", text)
        self.assertNotIn("player1", text)
        self.assertNotIn("Hold Shift", "\n".join(again))
        sections = vc.read_sections(path)
        self.assertEqual(sections["client"]["autologin.character"], "2")
        self.assertEqual(sections["client"]["autologin"], "1")
        self.assertEqual(sections["client"]["keep"], "value")
        self.assertEqual(sections["ffxi"]["autologin.character"], "3")


class ControllerHandoff(Base):
    def test_controller_disable_overrides_every_old_mode_but_preserves_other_sections(self):
        from pathlib import Path
        settings = Path(self.vc) / "vanacore.ini"
        settings.write_text("[ffxi]\ngamepad.mode=old\ngamepad.mode=stale\n[FFXI]\nGamepad.Mode=on\n"
                            "gamepad.buttons=old\ngamepad.guid=usb\nkeep=mine\n"
                            "[plugin]\ngamepad.mode=custom\n[client]\nautologin=1\nautologin.character=3\n")
        profile = Path(self.ashita) / "config" / "boot" / "xiforever.ini"
        profile.write_text(BOOT + "padmode000=0,0,0,0,0,0 ; disabled\npadsin000=-1 # untouched\n")
        with patch.object(vc, "join_folders", return_value=([], [])):
            for _ in range(2):
                vc.prepare(self.kit, self.ashita, profile.name, self.cfg)
                ini = vc.read_sections(settings)
                self.assertEqual(ini["ffxi"]["gamepad.mode"], "0,0,0,0,0,0")
                self.assertNotIn("gamepad.buttons", ini["ffxi"])
                self.assertNotIn("gamepad.guid", ini["ffxi"])
                self.assertEqual(ini["ffxi"]["keep"], "mine")
                self.assertEqual(ini["plugin"]["gamepad.mode"], "custom")
                self.assertEqual(ini["client"]["autologin.character"], "3")
                self.assertEqual(settings.read_text().lower().count("gamepad.mode="), 2)

    def test_editing_an_unrelated_setting_never_clears_the_pad(self):
        from pathlib import Path
        settings = Path(self.vc) / "vanacore.ini"
        settings.write_text("[ffxi]\ngamepad.mode=manual\n")
        vc.set_ini(settings, {"client": {"autoclose": "1"}})
        self.assertEqual(vc.read_sections(settings)["ffxi"]["gamepad.mode"], "manual")


class MapPacks(Base):
    def test_pivot_notice_follows_the_boot_switch_without_loading_an_ashita_polplugin(self):
        path = os.path.join(self.ashita, "config", "boot", "xiforever.ini")
        for value, active in (("1", True), ("True", True), ("1 ; maps", True), ("0", False), ("false", False), ("", False)):
            write(path, BOOT + "\n[Ashita.PolPlugins]\nPIVOT = " + value + "\n")
            with patch.object(vc, "join_folders", return_value=(0, [])):
                lines = vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
            warnings = [line for line in lines if "XIPivot" in line]
            self.assertEqual(len(warnings), int(active))
            if active:
                self.assertIn("/map", warnings[0])
                self.assertIn("Switch to Ashita", warnings[0])
            self.assertIn("/plugin load minimap", self.boot_lines())
            self.assertFalse(any("pivot" in cmd.lower() for cmd in self.boot_lines()))


class Prepare(Base):
    def test_boot_txt_follows_the_ashita_script(self):
        said = vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        lines = self.boot_lines()
        self.assertEqual(lines, ["/plugin load minimap", "/addon load squad", "/bind !l /sl", "/wait 3"])
        self.assertTrue(any("gone" in line for line in said))                  # an add-on with no folder is named
        self.assertTrue(os.path.exists(os.path.join(self.vc, "plugins", "ashita", "minimap.dll")))

    def test_skip_and_extra_from_config(self):
        vc.prepare(self.kit, self.ashita, "xiforever.ini", dict(self.cfg, vanacore_skip=["Squad"], vanacore_extra=["/addon load yunaui vanacore"]))
        lines = self.boot_lines()
        self.assertNotIn("/addon load squad", lines)
        self.assertEqual(lines[-1], "/addon load yunaui vanacore")

    def test_addons_and_settings_are_shared_not_copied(self):
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        there = os.path.join(self.vc, "addons", "ashita", "squad")
        self.assertTrue(vc.is_link(there))
        self.assertTrue(vc.same_place(there, os.path.join(self.ashita, "addons", "squad")))
        self.assertFalse(os.path.lexists(os.path.join(self.vc, "addons", "ashita", "libs")))    # VanaCore has its own
        write(os.path.join(self.vc, "config", "addons", "squad", "settings.lua"), "two")         # saved under VanaCore...
        with open(os.path.join(self.ashita, "config", "addons", "squad", "settings.lua")) as handle:
            self.assertEqual(handle.read(), "two")                                               # ...is Ashita's file too

    def test_an_addon_taken_out_of_ashita_leaves_no_link_and_none_of_its_files_are_touched(self):
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        os.rename(os.path.join(self.ashita, "addons", "squad"), os.path.join(self.root, "squad-moved"))
        own = os.path.join(self.vc, "addons", "ashita", "theirs")
        write(os.path.join(own, "theirs.lua"), "keep")                                           # a real folder put there by hand
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        self.assertFalse(os.path.lexists(os.path.join(self.vc, "addons", "ashita", "squad")))
        self.assertTrue(os.path.exists(os.path.join(self.root, "squad-moved", "squad.lua")))
        self.assertTrue(os.path.exists(os.path.join(own, "theirs.lua")))
        self.assertNotIn("/addon load squad", self.boot_lines())

    def test_a_link_to_another_ashita_is_made_again(self):
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        other = os.path.join(self.root, "ashita2")
        shutil.copytree(self.ashita, other)
        vc.prepare(self.kit, other, "xiforever.ini", self.cfg)
        self.assertTrue(vc.same_place(os.path.join(self.vc, "addons", "ashita", "squad"), os.path.join(other, "addons", "squad")))
        self.assertTrue(os.path.exists(os.path.join(self.ashita, "addons", "squad", "squad.lua")))   # the first one is whole

    def test_settings_file(self):
        settings = os.path.join(self.vc, "vanacore.ini")
        write(settings, "; mine\n[graphics]\nupscaler=dlss\n\n[ffxi]\ngamepad.buttons=1,2,3\n")
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        ini = vc.read_sections(settings)
        self.assertEqual(ini["client"], {"bootloader": "bootloader\\xiloader.exe", "autoclose": "1",
                                         "pol": os.path.normpath(self.pol), "ffxi": os.path.normpath(self.ffxi)})
        self.assertEqual(ini["server"], {"server": "127.0.0.1", "user": "player1", "password": '"secret1"'})
        self.assertEqual(ini["addons"]["boot.follow"], "0")
        self.assertEqual(ini["ffxi"]["resolution.game"], "1920x1080")
        self.assertEqual(ini["ffxi"]["resolution.ui"], "1280x720")
        self.assertEqual(ini["ffxi"]["gamepad.mode"], "1,0,0,0,1,1")
        self.assertNotIn("gamepad.buttons", ini["ffxi"])               # -1 in the boot file: VanaCore's own
        self.assertEqual(ini["graphics"]["upscaler"], "dlss")          # the player's own settings stay
        with open(settings, encoding="utf-8") as handle:
            self.assertTrue(handle.read().startswith("; mine"))

    def test_discord_status_is_switched_off_once_only(self):
        settings = os.path.join(self.vc, "vanacore.ini")
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        self.assertEqual(vc.read_sections(settings)["discord"]["enabled"], "0")
        vc.set_ini(settings, {"discord": {"enabled": "1"}})            # the player turns it on in /vana
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        self.assertEqual(vc.read_sections(settings)["discord"]["enabled"], "1")

    def test_what_cannot_work_raises_so_ashita_starts(self):
        os.remove(os.path.join(self.ashita, "bootloader", "xiloader.exe"))
        with self.assertRaises(RuntimeError):
            vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        write(os.path.join(self.ashita, "bootloader", "xiloader.exe"), "loader")
        write(os.path.join(self.ashita, "config", "boot", "nologin.ini"), "[ashita.boot]\nscript = xiforever.txt\n")
        with self.assertRaises(RuntimeError):
            vc.prepare(self.kit, self.ashita, "nologin.ini", self.cfg)

    @patch("launcher_game.viewer_dir", return_value=None)
    def test_the_games_own_folders_are_named_or_ashita_starts(self, _registered):
        """(2026-12-18, CoronaCyrus's log: "InstallFolder has no viewer folder") VanaCore answers for Windows' PlayOnline
        keys itself, with [client] pol= and ffxi=: without them the loader finds no game."""
        self.assertEqual(vc.game_folders(self.cfg), (os.path.normpath(self.pol), os.path.normpath(self.ffxi)))
        self.assertEqual(vc.game_folders({"ffxi_client_dir": self.ffxi})[0], os.path.normpath(self.pol))   # beside the game
        for cfg in ({}, {"ffxi_client_dir": os.path.join(self.root, "nowhere")}):
            with self.assertRaises(RuntimeError):
                vc.prepare(self.kit, self.ashita, "xiforever.ini", cfg)
        shutil.rmtree(self.pol)
        with self.assertRaises(RuntimeError):
            vc.prepare(self.kit, self.ashita, "xiforever.ini", {"ffxi_client_dir": self.ffxi})

    def test_viewer_order_after_a_move(self):
        other = os.path.join(self.root, "retail", "PlayOnlineViewer")
        write(os.path.join(other, "pol.exe"))
        moved = {"ffxi_client_dir": self.ffxi, "pol_dir": os.path.join(self.root, "old")}
        with patch("launcher_game.viewer_dir", return_value=other) as registered:
            self.assertEqual(vc.game_folders(dict(moved, pol_dir=other))[0], other)
            self.assertEqual(vc.game_folders(moved)[0], self.pol)
            self.assertEqual(vc.game_folders({"ffxi_client_dir": self.ffxi})[0], self.pol)
            registered.assert_not_called()
            os.rename(os.path.join(self.pol, "pol.exe"), os.path.join(self.pol, "polboot.exe"))
            self.assertEqual(vc.game_folders(moved)[0], self.pol)
            os.remove(os.path.join(self.pol, "polboot.exe"))
            self.assertEqual(vc.game_folders(moved)[0], other)
            registered.assert_called_once_with(moved)

    def test_what_else_the_boot_command_carries_goes_to_the_loader(self):
        self.assertEqual(vc.extra_arguments("--server 127.0.0.1 --user player1 --pass secret1"), [])
        self.assertEqual(vc.extra_arguments("--server 127.0.0.1 --user p --pass s --lang EU --hairpin"), ["--lang", "EU", "--hairpin"])
        self.assertEqual(vc.extra_arguments('--lang JP --username p --password "a b"'), ["--lang", "JP"])
        self.assertEqual(vc.extra_arguments("stray --lang EU"), ["--lang", "EU"])     # never a program for VanaCore to start
        self.assertEqual(vc.boot_command(self.ashita, "xiforever.ini"), "--server 127.0.0.1 --user player1 --pass secret1")
        calls = []
        vc.start(self.kit, popen=lambda args, **kw: calls.append(args), arguments=["--lang", "EU"])
        self.assertEqual(calls[0], [os.path.join(self.vc, "VanaCore.exe"), "--lang", "EU"])

    def test_before_an_update_the_joined_folders_are_taken_out_and_come_back(self):
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        link = os.path.join(self.vc, "addons", "ashita", "squad")
        self.assertTrue(vc.is_link(link))
        self.assertGreaterEqual(vc.unjoin_all(self.kit), 2)                      # the add-on and its settings folder
        self.assertFalse(os.path.lexists(link))
        self.assertFalse(os.path.lexists(os.path.join(self.vc, "config", "addons", "squad")))
        self.assertTrue(os.path.exists(os.path.join(self.ashita, "addons", "squad", "squad.lua")))      # Ashita's are whole
        self.assertTrue(os.path.exists(os.path.join(self.ashita, "config", "addons", "squad", "settings.lua")))
        self.assertTrue(os.path.exists(os.path.join(self.vc, "addons", "vanacore", "vana", "vana.lua")))   # VanaCore's own stay
        vc.prepare(self.kit, self.ashita, "xiforever.ini", self.cfg)
        self.assertTrue(vc.is_link(link))


class Updates(unittest.TestCase):
    def test_only_a_player_who_opted_in_and_only_a_newer_release(self):
        self.assertIsNone(vc.update_due("v0.9.67", "v0.9.68", {}))                                   # the default: his version stays
        self.assertEqual(vc.update_due("v0.9.67", "v0.9.68", {"vanacore_auto_update": True}), "v0.9.68")
        self.assertIsNone(vc.update_due("v0.9.68", "v0.9.68", {"vanacore_auto_update": True}))
        self.assertIsNone(vc.update_due("v0.9.68", "v0.9.67", {"vanacore_auto_update": True}))       # never back
        self.assertIsNone(vc.update_due("v0.9.68", None, {"vanacore_auto_update": True}))            # GitHub gave no answer
        self.assertIsNone(vc.update_due("v0.9.68", "app-v0.1.23", {"vanacore_auto_update": True}))   # its app is not VanaCore

    def test_the_newest_release_is_vanacores_own_not_its_apps(self):
        import json
        releases = [{"tag_name": "app-v0.1.23", "assets": []}, {"tag_name": "v0.9.70", "prerelease": True},
                    {"tag_name": "v0.9.69", "draft": True},
                    {"tag_name": "v0.9.68", "assets": [{"name": "VanaCore-0.9.68.zip", "browser_download_url": "u", "size": 5,
                                                         "digest": "sha256:" + "ab" * 32}]},
                    {"tag_name": "v0.9.67", "assets": []}]
        item = {"id": "vanacore", "name": "VanaCore", "source": {"type": "github_release", "repo": "x/y", "tag": "latest",
                                                               "tag_match": "^v[0-9]", "asset": "^VanaCore-[0-9.]+\\.zip$"}}
        fetch = lambda url, timeout=60: json.dumps(releases).encode()    # noqa: E731
        self.assertEqual(tp.latest_version(item, fetch), "v0.9.68")
        found = tp.resolve(item, fetch)
        self.assertEqual((found["version"], found["name"], found["sha256"]), ("v0.9.68", "VanaCore-0.9.68.zip", "ab" * 32))


class Shipped(unittest.TestCase):
    def item(self, platform):
        return next((i for i in tp.load_manifest(KIT, platform=platform, test_builds=False) if i["id"] == "vanacore"), None)

    def test_download_is_optional_and_windows_only_and_takes_the_newest_release(self):
        item = self.item("windows")
        self.assertIsNotNone(item)
        self.assertFalse(item.get("required"))                         # never installed unless the player asks
        self.assertEqual(item["into"], "kit")
        # (2026-12-18) no one release and checksum: VanaCore's team replaced v0.9.67's file and every install was refused
        self.assertEqual(item["source"]["tag"], "latest")
        self.assertEqual(item["source"]["tag_match"], "^v[0-9]")
        self.assertNotIn("sha256", item["source"])
        self.assertTrue(item.get("confirm"))
        self.assertIsNone(self.item("linux"))
        self.assertIsNone(self.item("macos"))

    def test_files_land_where_the_module_looks(self):
        item = self.item("windows")
        moves = dict(tp.plan(item, ["VanaCore/", "VanaCore/VanaCore.exe", "VanaCore/addons/vanacore/vana/vana.lua", "README.txt"]))
        self.assertEqual(moves, {"VanaCore/VanaCore.exe": "VanaCore/VanaCore.exe",
                                 "VanaCore/addons/vanacore/vana/vana.lua": "VanaCore/addons/vanacore/vana/vana.lua"})
        self.assertEqual(os.path.join(KIT, *item["check"].split("/")), vc.exe(KIT))

    def test_the_launcher_ships_and_calls_the_module(self):
        for name in (".gitignore", "build_release.ps1", "build_release.sh"):
            with open(os.path.join(KIT, name), encoding="utf-8", errors="replace") as handle:
                self.assertIn("launcher_vanacore", handle.read(), name)
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as handle:
            gui = handle.read()
        self.assertIn("vana = self.start_vanacore(boot)", gui)
        self.assertIn("def toggle_vanacore(self, on):", gui)
        self.assertIn("def toggle_vanacore_updates(self, on):", gui)
        self.assertIn("self.update_vanacore(vc)", gui)
        self.assertIn("arguments=vc.extra_arguments(vc.boot_command(self.ashita, boot))", gui)
        self.assertIn("launcher_vanacore.unjoin_all(HERE)", gui)          # Reinstall / update, before anything is unpacked


if __name__ == "__main__":
    unittest.main()
