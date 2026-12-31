"""The add-ons and plugins in the logs: launcher.log's lines at PLAY and setup.txt in the bundle."""
import json
import os
import struct
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_logbundle as lb          # noqa: E402
import launcher_setup_report as report   # noqa: E402

BOOT = "xiforever.ini"
SCRIPT = """# /addon load commented
/load addons
/load Minimap
/addon load xiui
/addon load autologin 0 SECRETARG
/ADDON LOAD XIUI
/bind ^p /tell SECRETNAME hello
/minimap SECRETCOMMAND
"""


class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kit = temp.name
        self.ashita = os.path.join(self.kit, "Ashita")
        self.game = os.path.join(self.kit, "game")
        self.logs = os.path.join(self.kit, "logs")
        os.makedirs(self.logs)
        self.put("Ashita/config/boot/" + BOOT,
                 "[ashita.launcher]\ncommand = --user SECRETUSER --pass SECRETPASS\n[ashita.boot]\nscript      = xiforever.txt\n"
                 "[ashita.polplugins]\nsandbox = 1\npivot = 0\n[other]\nsecretkey = 1\n")
        self.put("Ashita/scripts/xiforever.txt", SCRIPT)
        self.put("Ashita/addons/xiui/xiui.lua", "addon.name = 'xiui'\naddon.version = '1.2.3'\n")
        self.put("Ashita/addons/fps/fps.lua", "addon.version = '9'\n")
        self.put("Ashita/plugins/Minimap.dll", "")
        self.put("Ashita/plugins/Toon.dll", "")
        self.put("config.json", '{"db_pass": "SECRETDB"}')
        self.dll(2026, 8)

    def put(self, name, text):
        path = os.path.join(self.kit, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def dll(self, year, month):
        import datetime
        stamp = int(datetime.datetime(year, month, 5, tzinfo=datetime.timezone.utc).timestamp())
        head = bytearray(256)
        struct.pack_into("<I", head, 0x3C, 64)
        head[64:68] = b"PE\0\0"
        struct.pack_into("<I", head, 72, stamp)
        os.makedirs(self.game, exist_ok=True)
        with open(os.path.join(self.game, "FFXiMain.dll"), "wb") as f:
            f.write(head)

    def play(self, boot=BOOT):
        return "\n".join(report.play_lines(self.logs, self.ashita, boot, self.game, "Era"))

    def test_loaded(self):
        self.assertEqual(report.loaded(self.ashita, BOOT),
                         {"addons": ["xiui", "autologin"], "plugins": ["addons", "Minimap"], "pol": ["sandbox"]})

    def test_play_lines_and_changes(self):
        first = self.play()
        self.assertIn("August 2026 (built 2026-08-05), OLDER than the server needs; rules: Era", first)
        self.assertIn("add-ons on: xiui, autologin.", first)
        self.assertIn("plugins on: addons, Minimap; PlayOnline plugins: sandbox.", first)
        self.assertNotIn("since the last PLAY", first)
        self.assertIn("since the last PLAY: no change.", self.play())
        self.put("Ashita/scripts/xiforever.txt", "/load addons\n/addon load xiui\n/addon load autologin\n/addon load fps\n")
        self.dll(2026, 12)
        text = self.play()
        self.assertIn("turned on: fps; turned off: Minimap (plugin); game was August 2026", text)

    def test_boot_files_kept_apart(self):
        self.play()
        self.put("Ashita/config/boot/gm.ini", "[ashita.boot]\nscript = gm.txt\n")
        self.put("Ashita/scripts/gm.txt", "/load addons\n")
        self.assertNotIn("since the last PLAY", self.play("gm.ini"))
        self.assertIn("no change", self.play())

    def test_missing_script_and_damaged_memory(self):
        self.play()
        os.remove(os.path.join(self.ashita, "scripts", "xiforever.txt"))
        text = self.play()
        self.assertIn("add-ons on: could not be read.", text)
        self.assertNotIn("turned off", text)
        self.put("Ashita/scripts/xiforever.txt", "/load addons\n/addon load xiui\n/addon load autologin\n")
        self.assertIn("turned off: Minimap (plugin)", self.play())        # compared with the last list that was read
        self.put("logs/last-setup.json", "{broken")
        self.assertIn("add-ons on: xiui", self.play())
        with open(os.path.join(self.logs, "last-setup.json"), encoding="utf-8") as f:
            self.assertIn(BOOT, json.load(f))

    def test_modes(self):
        self.assertEqual([report.mode_text(*m) for m in ((0,), (6,), (6, True), (4, True), (1,))],
                         ["PLAY (the player's own rules)", "Era", "Era+", "Randomized permadeath", "Iron"])

    def bundle(self, **more):
        path, notes = lb.make_bundle(self.kit, os.path.join(self.kit, "server"), ashita_dir=self.ashita, **more)
        with zipfile.ZipFile(path) as z:
            return {n: z.read(n).decode("utf-8") for n in z.namelist()}, notes

    def test_bundle(self):
        self.put("mods/mods.json", '{"mods": {"bigmod": {"enabled": true, "installed_version": "2"}, "gone": {"enabled": true}}}')
        self.put("mods/bigmod/mod.json", '{"id": "bigmod", "name": "Big", "supports": ["v0.5.*"]}')
        self.put("mods/offmod/mod.json", '{"id": "offmod", "name": "Off", "supports": ["v0.5.*"]}')
        self.put("thirdparty-installed.json", '{"xiui": {}}')
        files, notes = self.bundle(game_dir=self.game, boot_name=BOOT)
        text = files["setup.txt"]
        self.assertIn("setup: setup.txt", notes)
        for part in ("xiui (1.2.3, download)", "autologin (NOT INSTALLED)", "Add-ons installed but off: fps",
                     "Plugins installed but off: Toon", "Mods:\n  bigmod (2, on)\n  offmod (off)\n  gone (NOT INSTALLED, was on)\n", "sandbox", "Era-DATs): not installed"):
            self.assertIn(part, text)

    def pack(self, name):
        os.makedirs(os.path.join(self.ashita, "polplugins", "DATs", name, "ROM"))

    def setup_text(self):
        return report.text(self.kit, self.ashita, self.game, BOOT)

    def test_overlays(self):
        for name in ("NextHD", "Remapster", "OffPack"):
            self.pack(name)
        self.put("Ashita/config/pivot/pivot.ini", "[overlays]\n0=Remapster\n1=NextHD\n2=C:\\SECRETFOLDER\\Gone\n")
        text = self.setup_text()
        self.assertIn("XIPivot itself is off", text)
        self.assertLess(text.index("Remapster (on)"), text.index("NextHD (on)"))
        self.assertIn("OffPack (off)", text)
        self.assertIn("  (a path) (listed, but NOT INSTALLED", text)
        self.assertNotIn("SECRET", text)
        self.put("Ashita/config/boot/" + BOOT, "[ashita.boot]\nscript = xiforever.txt\n[ashita.polplugins]\npivot = 1\n")
        self.assertIn("XIPivot itself is NOT INSTALLED", self.setup_text())
        self.put("Ashita/polplugins/pivot.dll", "")
        self.assertNotIn("XIPivot itself", self.setup_text())

    def test_overlay_with_a_note(self):
        self.pack("NextHD")
        self.put("Ashita/config/pivot/pivot.ini", "[overlays]\n0=NextHD ; from C:\\Users\\SECRET Doe\n1=C:\\Users\\SECRET Doe\n")
        text = self.setup_text()
        self.assertIn("  NextHD (on)\n  (a path) (listed", text)
        self.assertNotIn("SECRET", text)
        self.assertNotIn("NextHD (off)", text)
        self.pack("Pack #2")
        self.put("Ashita/config/pivot/pivot.ini", '[overlays]\n0=Pack #2\n1= ; from SECRET Doe\n2="NextHD"; SECRET Doe\n'
                                                  '3="Gone" by SECRET Doe\n4=""\n')
        self.assertIn("load\n  Pack #2 (on)\n  NextHD (on)\n  Gone (listed, but NOT INSTALLED or no game files in it)\n\n", self.setup_text())

    def test_overlay_root_that_is_the_usual_one(self):
        self.pack("NextHD")
        for ini in ("[settings]\nroot_path=.\\polplugins\\DATs\n", "[settings]\nroot_path= ; a note\n", "[other]\nroot_path=C:\\nowhere\n"):
            self.put("Ashita/config/pivot/pivot.ini", ini + "[overlays]\n0=NextHD\n")
            self.assertIn("  NextHD (on)", self.setup_text(), ini)

    def test_no_boot_file(self):
        self.pack("NextHD")
        os.remove(os.path.join(self.ashita, "config", "boot", BOOT))
        text = self.setup_text()
        self.assertIn("(Ashita's boot file): could not be read", text)
        self.assertIn("whether XIPivot itself is on could not be read", text)
        self.assertIn("add-ons on: could not be read.", self.play())

    def test_installed_name_with_a_slash_behind_it(self):
        self.put("Ashita/scripts/xiforever.txt", "/addon load xiui  // my look\n/addon load fps 12:30\n/load Minimap.dll C:/x\n")
        self.assertEqual(report.loaded(self.ashita, BOOT)["addons"], ["xiui", "fps"])
        self.assertEqual(report.loaded(self.ashita, BOOT)["plugins"], ["Minimap"])

    def test_damaged_dlss5_keeps_the_shaders(self):
        self.put("dlss5.json", "[" * 200000)
        self.put("Ashita/bootloader/dxgi.dll", "")
        text = self.setup_text()
        self.assertIn("dxgi.dll (on)", text)
        self.assertIn("DLSS 5: could not be read", text)

    def test_shaders_put_there_by_hand(self):
        base = "Ashita/bootloader/"
        self.put(base + "D3D8.dll", "")
        self.put(base + "dxgi.dll.off", "")
        self.put(base + "dgVoodoo.conf", "OutputAPI = d3d11_fl11_0\n")
        preset = os.path.join(self.kit, "SECRETFOLDER", "My Look.ini")
        self.put("SECRETFOLDER/My Look.ini", "PreprocessorDefinitions=SECRET\nTechniques=Bloom@Bloom.fx,SMAA@SMAA.fx\n"
                                             "TechniqueSorting=Bloom@Bloom.fx,NotOn@NotOn.fx\n")
        self.put(base + "ReShade.ini", "[GENERAL]\nPresetPath=" + preset + "\n[SCREENSHOT]\nSavePath=C:\\SECRETSHOTS\n")
        self.put(base + "reshade-shaders/Shaders/loose.fx", "")
        self.put(base + "reshade-shaders/Shaders/qUINT/sub/a.fx", "")
        self.put(base + "reshade-shaders/Shaders/qUINT/b.fx", "")
        text = self.setup_text()
        for part in ("D3D8.dll (on), dxgi.dll (off)", "dgVoodoo draws with: d3d11_fl11_0", "ReShade preset: My Look.ini\n",
                     "ReShade effects on: Bloom@Bloom.fx, SMAA@SMAA.fx\n", "reshade-shaders (1), qUINT (2)"):
            self.assertIn(part, text)
        for part in ("SECRET", "NotOn", self.kit):
            self.assertNotIn(part, text)

    def test_shaders_none_and_missing_preset(self):
        self.assertIn("Shaders:\n  none\n", self.setup_text())
        self.put("Ashita/bootloader/ReShade.ini", "PresetPath=.\\Lost.ini\n")
        self.assertIn("ReShade preset: Lost.ini (NOT FOUND)", self.setup_text())

    def test_plugin_path_shows_no_folder(self):
        self.put("Ashita/scripts/xiforever.txt", "/load C:\\SECRETFOLDER\\Toon.dll\n")
        self.assertEqual(report.loaded(self.ashita, BOOT)["plugins"], ["Toon"])

    def test_no_part_of_a_path_with_a_space(self):
        self.put("Ashita/scripts/xiforever.txt",
                 '/load "C:\\Users\\SECRET Doe\\My Plugins\\Toon.dll"\n/load C:/Users/SECRET Roe/x\n/load Minimap.dll\n'
                 '/addon load "C:\\SECRET one\n')
        now = report.loaded(self.ashita, BOOT)
        self.assertEqual((now["plugins"], now["addons"]), (["Toon", "(a path)", "Minimap"], ["(a path)"]))
        self.put("Ashita/bootloader/ReShade.ini", "PresetPath=C:\\Users\\SECRET\\\n")
        self.assertNotIn("SECRET", self.setup_text() + self.play())
        self.assertIn("the Addons plugin is not loaded", self.setup_text())

    def test_load_lines_that_are_paths(self):
        for line, plugin, name in ((r"SECRET Doe\p\Toon.dll", True, "(a path)"), (r"C:\Users\SECRET", True, "(a path)"),
                                   ('"C:\\Users\\SECRET Doe\\"', True, "(a path)"), ('"autologin 0 SECRET"', False, "autologin"),
                                   (r"C:\SECRET\xiui", False, "(a path)"), ("Toon ; C:/note", True, "Toon"), ('""', True, "")):
            self.assertEqual(report._load_name(line, plugin), name, line)

    def test_broken_mod_kept_outside(self):
        self.put("SECRETHOME/mod.json", "{broken")
        self.put("mods/mods.json", json.dumps({"mods": {}, "extra": [os.path.join(self.kit, "SECRETHOME", "mod.json")]}))
        text = self.setup_text()
        self.assertIn("a mod kept outside the mods folder (broken)", text)
        self.assertNotIn("SECRET", text)
        self.put("mods/mods.json", '{"extra": [5]}')
        self.assertIn("Mods:\n  could not be read", self.setup_text())

    def test_overlay_folder_quoted_noted_or_gone(self):
        there = os.path.join(self.kit, "SECRETPACKS")
        os.makedirs(there)
        for value, said in (('"%s"' % there, "another folder"), (there + " ; note", "another folder"),
                            (os.path.join(there, "gone"), "a folder that is gone")):
            self.put("Ashita/config/pivot/pivot.ini", "[settings]\nroot_path=" + value + "\n[overlays]\n0=NextHD\n")
            text = self.setup_text()
            self.assertIn(said, text)
            self.assertNotIn("SECRET", text)

    def test_memory_that_cannot_be_written(self):
        with mock.patch.object(report.os, "replace", side_effect=PermissionError):
            self.assertIn("add-ons on: xiui", self.play())
        self.assertEqual(os.listdir(self.logs), [])
        self.put("logs/last-setup.json", "[" * 200000)
        self.assertIn("add-ons on: xiui", self.play())

    def test_damaged_lists(self):
        for damaged in ("[1]", "5", "null", '[{"a": 1}]', "{broken"):
            for name in ("added-addons.json", "thirdparty-installed.json", "gfxmod.json", "mods/mods.json"):
                self.put(name, damaged)
            self.put("Ashita/bootloader/dxgi.dll", "")
            text = self.setup_text()
            for part in ("xiui (1.2.3", "Minimap (Ashita)", "dxgi.dll (on)", "Mods:\n  none"):
                self.assertIn(part, text, damaged)

    def test_nul_in_the_script_name(self):
        self.put("Ashita/config/boot/" + BOOT, "[ashita.boot]\nscript = a\0b.txt\n")
        self.assertIn("could not be read", self.play())
        self.assertIn("Add-ons installed: ", self.setup_text())

    def test_shaders_that_are_off_say_so(self):
        base = "Ashita/bootloader/"
        for name, text in (("D3D8.dll.off", ""), ("dxgi.dll.off", ""), ("dgVoodoo.conf", "OutputAPI = x\n"),
                           ("ReShade.ini", "PresetPath=.\\a.ini\n"), ("a.ini", "Techniques=A@a.fx\n")):
            self.put(base + name, text)
        text = self.setup_text()
        self.assertIn("(dgVoodoo itself is off or not here)", text)
        self.assertIn("ReShade itself is off or not here", text)
        self.put(base + "d3d11.dll", "")                                 # put in by hand under another name
        text = self.setup_text()
        self.assertIn("d3d11.dll (on)", text)
        self.assertNotIn("ReShade itself is off", text)

    def test_overlays_in_another_folder(self):
        os.makedirs(os.path.join(self.kit, "SECRETPACKS"))
        self.put("Ashita/config/pivot/pivot.ini", "[settings]\nroot_path=" + os.path.join(self.kit, "SECRETPACKS") + "\n[overlays]\n0=NextHD\n")
        text = self.setup_text()
        self.assertIn("NextHD (listed)", text)
        self.assertIn("another folder", text)
        self.assertNotIn("SECRET", text)

    def test_a_failing_report_keeps_the_bundle(self):
        self.put("logs/launcher.log", "hello\n")
        with mock.patch.object(report, "loaded", side_effect=RuntimeError("SECRET")):
            files, notes = self.bundle(game_dir=self.game, boot_name=BOOT)
        self.assertIn("logs/launcher.log", files)
        self.assertIn("setup: setup.txt could not be made (RuntimeError)", notes)
        with mock.patch.object(report, "overlay_lines", side_effect=OSError("SECRET")):
            text = self.setup_text()
        self.assertIn("could not be read (OSError)", text)
        with mock.patch.object(report.core, "list_addons", side_effect=PermissionError):      # one folder that can't be read
            self.assertIn("could not be read (PermissionError)", self.setup_text())
            self.assertIn("add-ons on: xiui", self.play())
        self.assertIn("Mods:", text)

    def test_wired_up(self):
        def read(name):
            with open(os.path.join(KIT, name), encoding="utf-8") as f:
                return f.read()
        self.assertEqual(read("launcher_gui.pyw").count("self.log_setup(boot)"), 2)     # Windows and Linux
        self.assertIn('boot_name=app.cfg.get("ashita_boot")', read("launcher_pages.py"))
        for name in ("build_release.ps1", "build_release.sh", ".gitignore"):
            self.assertIn("launcher_setup_report", read(name))

    def test_nothing_private(self):
        self.play()
        files, _ = self.bundle(game_dir=self.game, boot_name=BOOT)
        everything = "\n".join(files.values()) + self.play()
        self.assertNotIn("SECRET", everything)
        self.assertNotIn("secretkey", everything)
        self.assertNotIn(self.kit, files["setup.txt"])

    def test_damaged_record_left_alone(self):
        self.put("thirdparty-installed.json", "{broken")
        files, _ = self.bundle(game_dir=self.game, boot_name=BOOT)
        self.assertIn("xiui", files["setup.txt"])
        self.assertTrue(os.path.exists(os.path.join(self.kit, "thirdparty-installed.json")))

    def test_no_ashita(self):
        path, notes = lb.make_bundle(self.kit, os.path.join(self.kit, "server"))
        self.assertIn("setup: setup.txt", notes)


if __name__ == "__main__":
    unittest.main()
