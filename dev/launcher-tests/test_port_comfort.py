"""Port as a part of the kit (2026-12-26): shipped in addons-src, loaded at PLAY while RULES > Comforts "Port travel window"
is on, and an installed FFXIPort (the separate download until v0.5.8) taken over. Temporary folders only.
Run:  python dev/launcher-tests/test_port_comfort.py"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_core as core
import launcher_port as port
import launcher_setup as setup
import launcher_thirdparty as tp

BOOT = "phoenixsolo.ini"


class PortComfort(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.kit, self.ash = os.path.join(self.tmp.name, "kit"), os.path.join(self.tmp.name, "Ashita")
        for folder in (self.kit, os.path.join(self.ash, "config", "boot"), os.path.join(self.ash, "scripts"),
                       os.path.join(self.ash, "addons")):
            os.makedirs(folder)
        self.put(os.path.join(self.ash, "config", "boot", BOOT), "[ashita.boot]\nscript = xiforever.txt\n")
        self.script("/load addons\n/addon load servermenu\n/addon load XITrove\n")
        self.said = []

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def script(self, text, name="xiforever.txt"):
        self.put(os.path.join(self.ash, "scripts", name), text)

    def lines(self, name="xiforever.txt"):
        with open(os.path.join(self.ash, "scripts", name), encoding="utf-8") as handle:
            return handle.read().split("\n")

    def ship(self):
        self.assertIn("Port", setup.OWN_ADDONS)
        with mock.patch.object(setup, "OWN_ADDONS", ("Port", "servermenu")), mock.patch.object(setup, "install_free_games"):
            setup.install_own_addons(KIT, self.ash)

    def play(self, on):
        return port.sync(self.kit, self.ash, BOOT, on, log=self.said.append)

    def old_install(self, line="/addon load FFXIPort"):
        self.put(os.path.join(self.ash, "addons", "FFXIPort", "FFXIPort.lua"), "old")
        self.put(os.path.join(self.ash, "config", "addons", "FFXIPort", "Me_1", "ffxiport_independent.lua"), "mine")
        self.script("/load addons\n/addon load servermenu\n" + line + "\n")
        self.put(tp.state_path(self.kit), json.dumps({"ffxiport": {"version": "v1.3.0", "files": []}, "chains": {"version": "1"}}))

    def test_shipped_and_off_by_default(self):
        self.assertFalse(core.RATE_DEFAULTS["port_window"])
        self.assertIn("port", core.OWN_ADDONS)
        self.ship()
        for name in ("Port.lua", "NOTICE.md", os.path.join("icons", "bar_port.png"), os.path.join("port", "map_data.lua")):
            self.assertTrue(os.path.isfile(os.path.join(self.ash, "addons", "Port", name)), name)
        self.assertTrue(os.path.isfile(os.path.join(self.ash, "addons", "servermenu", "icons", "bar_port.png")))
        before = self.lines()
        self.assertFalse(self.play(False))
        self.assertEqual(self.lines(), before, "off: the start script is left alone")
        self.assertEqual(self.said, [])

    def test_on_and_off_again(self):
        self.ship()
        self.assertTrue(self.play(True))
        self.assertTrue(self.play(True))
        self.assertEqual(self.lines().count("/addon load Port"), 1)
        self.assertFalse(self.play(False))
        self.assertEqual(self.lines(), ["/load addons", "/addon load servermenu", "/addon load XITrove", ""])

    def test_on_without_the_addon_adds_no_line(self):
        self.play(True)
        self.assertNotIn("/addon load Port", self.lines())
        self.assertTrue(any("Port.lua" in msg for msg in self.said))

    def test_plugin_directive_becomes_one_addon_load(self):
        self.ship()
        self.script("  /LoAd PoRt\n/load addons\n/addon load Port\n/echo done\n")
        self.assertTrue(self.play(True))
        self.assertTrue(self.play(True))
        self.assertEqual(self.lines(), ["/load addons", "  /addon load Port", "/echo done", ""])

    def test_port_plugin_typo_secondary_script(self):
        self.ship()
        self.script("/load FFXIPort\n/echo /load port\n# /load port\n/load Portal\n", "dualbox.txt")
        self.play(False)
        self.assertEqual(self.lines("dualbox.txt"), ["/load addons", "/addon load Port",
                         "/echo /load port", "# /load port", "/load Portal", ""])

    def test_port_plugin_typo_obeys_off_switch(self):
        self.ship()
        self.script("/load port\n/echo safe\n")
        self.assertFalse(self.play(False))
        self.assertEqual(self.lines(), ["/echo safe", ""])

    def test_real_port_plugin_left_alone(self):
        self.ship()
        self.put(os.path.join(self.ash, "plugins", "Port.dll"), "fixture")
        self.script("/load port\n")
        self.assertFalse(self.play(False))
        self.assertEqual(self.lines(), ["/load port", ""])

    def test_existing_load_needs_the_plugin_first(self):
        self.ship()
        for late in ("", "/LOAD Addons\n"):
            with self.subTest(late=late):
                self.script("# /load addons\n/addon load Port\n" + late + "/echo testing\n")
                self.assertTrue(self.play(True))
                self.assertTrue(self.play(True))
                self.assertEqual([line.lower() for line in self.lines()], [
                    "# /load addons", "/load addons", "/addon load port", "/echo testing", ""])

    def test_indented_boot_key_copies_the_selected_script_and_keeps_other_sections(self):
        from pathlib import Path
        import launcher_vanacore
        self.ship()
        boot = Path(self.ash, "config/boot", BOOT)
        original = (b"\xef\xbb\xbf[other]\r\nscript = unrelated.txt\r\n[ASHITA.Boot]\r\n"
                    b"  Script  = custom.txt\r\ncommand = keep\r\n")
        boot.write_bytes(original)
        Path(self.ash, "scripts/xiforever.txt").unlink()
        self.script("/echo mine\n/load addons\n", "custom.txt")
        self.script("/echo wrong\n", "unrelated.txt")
        self.assertTrue(self.play(True))
        self.assertEqual(launcher_vanacore.read_sections(boot)["ashita.boot"]["script"], "xiforever.txt")
        self.assertEqual(boot.read_bytes(), original.replace(b"custom.txt", b"xiforever.txt"))
        self.assertEqual(Path(str(boot) + ".bak").read_bytes(), original)
        self.assertEqual(self.lines()[:3], ["/echo mine", "/load addons", "/addon load Port"])
        self.assertTrue(self.play(True))
        self.assertEqual(self.lines().count("/addon load Port"), 1)

    def test_repeated_and_empty_boot_script_keys_are_unambiguous(self):
        from pathlib import Path
        import launcher_vanacore
        self.ship()
        boot = Path(self.ash, "config/boot", BOOT)
        for keys in ("script = xiforever.txt\n  script = old.txt\n", "script = \n", ""):
            with self.subTest(keys=keys):
                boot.write_text("[Ashita.Boot]\n" + keys + "command = keep\n[other]\nscript = alone.txt\n")
                self.assertTrue(self.play(True))
                sections = launcher_vanacore.read_sections(boot)
                self.assertEqual(sections["ashita.boot"], {"command": "keep", "script": "xiforever.txt"})
                self.assertEqual(sections["other"]["script"], "alone.txt")
                self.assertNotIn("old.txt", boot.read_text())

    def test_plugin_repair_preserves_script_bom_comments_and_newlines(self):
        raw = b"\xef\xbb\xbf# /addon load Port\r\n/ADDON LOAD Port\r\n/echo hi\r\n/LOAD Addons"
        fixed = b"\xef\xbb\xbf# /addon load Port\r\n/LOAD Addons\r\n/ADDON LOAD Port\r\n/echo hi\r\n"
        self.assertEqual(port._plugin_first(raw), fixed)
        self.assertEqual(port._plugin_first(fixed), fixed)

    def test_card_login_cleanup_cannot_remove_the_plugin_port_depends_on(self):
        import launcher_charcards as cards
        self.ship()
        path = os.path.join(self.ash, "scripts", "xiforever.txt")
        for already_on in (True, False):
            with self.subTest(already_on=already_on):
                self.script("/addon load Port\n" if already_on else "/echo hello\n")
                cards.set_autologin(path, 1)
                self.assertTrue(self.play(True))
                self.assertIn("/addon load autologin 1", self.lines())
                # GM opens beside the first window using that same boot script.
                cards.set_autologin(path, None)
                lines = self.lines()
                self.assertEqual(lines.count("/load addons"), 1)
                self.assertLess(lines.index("/load addons"), lines.index("/addon load Port"))
                self.assertNotIn("/addon load autologin 1", lines)

    def test_required_files_cover_the_boot_imports(self):
        required = set(port._REQUIRED)
        for name in required:
            with open(os.path.join(KIT, "addons-src", "Port", name), encoding="utf-8") as handle:
                for module in re.findall(r"""require\(['"](port\.[\w.]+)['"]\)""", handle.read()):
                    self.assertIn(module.replace(".", "/") + ".lua", required)

    def test_missing_module_is_repaired_when_an_earlier_addon_stopped_the_refresh(self):
        self.ship()
        path = os.path.join(self.ash, "addons", "Port", "port", "ui", "mapview.lua")
        os.remove(path)
        shutil.copytree(os.path.join(KIT, "addons-src", "Port"), os.path.join(self.kit, "addons-src", "Port"))
        self.assertTrue(self.play(True))
        self.assertGreater(os.path.getsize(path), 0)
        self.assertEqual(self.lines().count("/addon load Port"), 1)

    def test_truncated_module_does_not_replace_the_working_legacy_addon(self):
        self.old_install()
        self.ship()
        path = os.path.join(self.ash, "addons", "Port", "port", "ui", "mapview.lua")
        self.put(path, "")
        before = self.lines()
        self.assertTrue(self.play(False))
        self.assertEqual(self.lines(), before)
        self.assertIn("ffxiport", tp.load_state(self.kit))
        self.assertTrue(os.path.isfile(os.path.join(self.ash, "addons", "FFXIPort", "FFXIPort.lua")))
        self.assertTrue(any("mapview.lua" in msg for msg in self.said))

    def test_an_installed_ffxiport_in_use_is_taken_over_and_stays_on(self):
        self.old_install("/addon load ffxiport")
        self.script("/addon load FFXIPort\n", "dualbox.txt")
        self.ship()
        self.assertTrue(self.play(False), "in use before: the switch goes on")
        self.assertEqual(self.lines().count("/addon load Port"), 1)
        self.assertFalse(any("ffxiport" in line.lower() for line in self.lines()))
        self.assertEqual(self.lines("dualbox.txt")[0], "/addon load Port")
        self.assertFalse(os.path.exists(os.path.join(self.ash, "addons", "FFXIPort")))
        kept = os.listdir(os.path.join(self.kit, "backups", "port"))
        self.assertEqual(len(kept), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.kit, "backups", "port", kept[0], "FFXIPort.lua")))
        self.assertTrue(os.path.isfile(os.path.join(self.ash, "config", "addons", "FFXIPort", "Me_1", "ffxiport_independent.lua")),
                        "settings and favorites stay for Port to copy")
        self.assertEqual(list(tp.load_state(self.kit)), ["chains"])
        self.assertFalse(self.play(False), "once: switched off later, it stays off")

    def test_failed_refresh_does_not_retire_the_last_working_port(self):
        self.old_install()
        before = self.lines()
        self.assertTrue(self.play(False))
        self.assertEqual(self.lines(), before)
        self.assertTrue(os.path.isfile(os.path.join(self.ash, "addons", "FFXIPort", "FFXIPort.lua")))
        self.assertIn("ffxiport", tp.load_state(self.kit))
        self.put(os.path.join(self.ash, "addons", "Port", "Port.lua"), "new")
        self.assertTrue(self.play(False))
        self.assertEqual(self.lines(), before)
        self.assertIn("ffxiport", tp.load_state(self.kit))
        self.ship()
        self.assertTrue(self.play(False))
        self.assertEqual(self.lines().count("/addon load Port"), 1)
        self.assertNotIn("ffxiport", tp.load_state(self.kit))

    def test_takeover_does_not_load_both_copies_or_edit_echoes(self):
        self.old_install("/addon load FFXIPort\n/addon load port\n/addon load FFXIPort")
        self.ship()
        self.assertTrue(self.play(False))
        self.assertEqual(self.lines(), ["/load addons", "/addon load servermenu", "/addon load Port", ""])
        self.assertFalse(self.play(False))
        self.assertEqual(self.lines(), ["/load addons", "/addon load servermenu", ""])

    def test_takeover_preserves_comments_bom_spacing_and_line_endings(self):
        raw = (b"\xef\xbb\xbf/ADDON LOAD Port\r\n/addon  load FFXIPort\r\n# /addon load FFXIPort\n"
               b"/echo /addon load FFXIPort\n/addon load FFXIPortExtra")
        expected = (b"\xef\xbb\xbf/ADDON LOAD Port\r\n# /addon load Port\n"
                    b"/echo /addon load FFXIPort\n/addon load FFXIPortExtra")
        self.assertEqual(port._migrated_script(raw), expected)
        self.assertEqual(port._migrated_script(expected), expected)
        unrelated = b"/addon load Port\n/addon unload Port\n/addon load Port\n"
        self.assertEqual(port._migrated_script(unrelated), unrelated)

    def test_an_installed_ffxiport_not_in_use_stays_off(self):
        self.old_install("# /addon load FFXIPort")
        self.ship()
        self.assertFalse(self.play(False))
        self.assertNotIn("/addon load Port", self.lines())
        self.assertFalse(os.path.exists(os.path.join(self.ash, "addons", "FFXIPort")))

    def test_somebodys_own_checkout_is_left_alone(self):
        self.old_install()
        os.makedirs(os.path.join(self.ash, "addons", "FFXIPort", ".git"))
        self.ship()
        self.assertTrue(self.play(False))
        self.assertTrue(os.path.isfile(os.path.join(self.ash, "addons", "FFXIPort", "FFXIPort.lua")))
        self.assertFalse(any("ffxiport" in line.lower() for line in self.lines()))

    def test_a_folder_that_cannot_be_moved_keeps_port_on(self):
        self.old_install()
        self.ship()
        real = port.shutil.move

        def refuse(*_):
            raise PermissionError("in use")
        port.shutil.move = refuse
        try:
            self.assertTrue(self.play(False))
        finally:
            port.shutil.move = real
        self.assertIn("/addon load Port", self.lines())

    def test_the_switch_is_saved_but_never_shared(self):
        rates = dict(core.RATE_DEFAULTS, port_window=True)
        core.save_rates(self.kit, rates)
        self.assertIs(core.load_rates(self.kit)["port_window"], True)
        self.assertIn("port_window", core.PROFILE_SKIP)
        self.assertIs(core.apply_preset(rates, "Era default")["port_window"], True, "a preset keeps this PC's choice")

    def test_it_is_no_longer_a_download(self):
        self.assertNotIn("ffxiport", {item["id"] for item in tp.load_manifest(KIT)})
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as handle:
            gui = handle.read()
        self.assertNotIn('"ffxiport"', gui)
        self.assertLess(gui.index("launcher_setup.install_own_addons("), gui.index("launcher_port.sync("))


if __name__ == "__main__":
    unittest.main(verbosity=1)
