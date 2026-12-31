"""Stand-in tests for launcher_game.py (no Windows needed): python test_game.py [kit folder]"""
import json
import os, shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, sys.argv.pop(1) if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", ".."))
import launcher_game as lg   # noqa: E402

RETAIL_V = r"C:\Program Files (x86)\PlayOnline\SquareEnix\PlayOnlineViewer"
RETAIL_F = r"C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI"


class FakeReg:
    def __init__(self, values=None):
        self.v = dict(values or {})

    def get(self, path, name):
        return self.v.get((path, name))

    def set(self, path, name, value):
        self.v[(path, name)] = value

    def delete(self, path, name):
        self.v.pop((path, name), None)

    def com_servers(self):
        out = []
        for (path, name), value in self.v.items():
            if name == "" and path.startswith("SOFTWARE\\Classes\\CLSID\\") and lg._game_dll(value or ""):
                out.append((path.split("\\")[3], value))
        return out


def retail():
    folder = r"SOFTWARE\PlayOnlineUS\InstallFolder"
    return FakeReg({(folder, "0001"): RETAIL_F, (folder, "1000"): RETAIL_V,
                    (rf"SOFTWARE\Classes\CLSID\{lg.POLCORE_CLSID['US']}\InprocServer32", ""): RETAIL_V + r"\polcore.dll",
                    (rf"SOFTWARE\Classes\CLSID\{lg.FFXI_CLSID}\InprocServer32", ""): RETAIL_F + r"\FFXi.dll"})


class GameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kit = self.tmp.name
        self.copy = lg.game_paths(os.path.join(self.kit, "Game"))
        self.cfg = {"game_copy": True, "pol_lang": "US", "pol_dir": self.copy["viewer"], "ffxi_client_dir": self.copy["ffxi"]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_entries_keep_file_names(self):
        reg = retail()
        want = dict(((p, n), v) for p, n, v in lg.entries("US", r"D:\G\V", r"D:\G\F", reg))
        self.assertEqual(want[(rf"SOFTWARE\Classes\CLSID\{lg.FFXI_CLSID}\InprocServer32", "")], r"D:\G\F\FFXi.dll")
        self.assertEqual(want[(r"SOFTWARE\PlayOnlineUS\InstallFolder", "1000")], r"D:\G\V")

    def test_ffximain_in_custom_install(self):
        main = r"SOFTWARE\Classes\CLSID\{0df0e951-d03c-4a94-90ef-40ae60668f5f}\InprocServer32"
        other = r"SOFTWARE\Classes\CLSID\{11111111-2222-3333-4444-555555555555}\InprocServer32"
        root = r"X:\Games\My XI"
        reg = retail()
        reg.set(r"SOFTWARE\PlayOnlineUS\InstallFolder", "0001", root)
        reg.set(main, "", root + r"\FFXiMain.dll")
        reg.set(main, lg.MSI_DESCRIPTOR, ["example"])
        reg.set(other, "", root + r"\FFXiMain.dll")

        # Exercise the real class enumeration without accessing the Windows registry.
        def servers():
            win = lg.WinRegistry.__new__(lg.WinRegistry)
            win.w = MagicMock()
            win.w.EnumKey.side_effect = [main.split("\\")[3], other.split("\\")[3], OSError()]
            win.w.QueryValueEx.side_effect = [(reg.get(k, ""), 1) for k in (main, other)]
            return win.com_servers()

        reg.com_servers = servers

        def targets():
            return {(p, n): v for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg)}

        self.assertNotIn((main, ""), targets())
        copied = self._touch(self.copy["ffxi"], "FFXiMain.dll")
        want = targets()
        self.assertEqual(want.get((main, ""), "").replace("\\", "/"), copied.replace("\\", "/"))
        self.assertIsNone(want[(main, lg.MSI_DESCRIPTOR)])
        self.assertNotIn((other, ""), want)
        reg.set(main, "", root + r"2\FFXiMain.dll")
        self.assertNotIn((main, ""), targets())  # outside the registered folder
        self.assertNotIn((main, lg.MSI_DESCRIPTOR), targets())
        reg.set(main, "", root + r"\Other.dll")
        self._touch(self.copy["ffxi"], "Other.dll")
        self.assertNotIn((main, ""), targets())

    def test_quoted_registered_path_preserves_subfolder(self):
        with patch.object(lg.os.path, "exists", return_value=True):
            actual = lg._moved(r'"X:\My XI\sub\FFXi.dll"', r"X:\My XI", r"Q:\Game", "FFXi.dll")
        self.assertEqual(actual, r"Q:\Game\sub\FFXi.dll")

    def test_ffximain_com_class_follows_the_copy(self):
        # FFXi.dll creates FFXiMain.dll through COM: that class must point at the copy too (shujimi, 2026-11-16)
        main = r"SOFTWARE\Classes\CLSID\{0DF0E951-D03C-4A94-90EF-40AE60668F5F}\InprocServer32"
        other = r"SOFTWARE\Classes\CLSID\{11111111-2222-3333-4444-555555555555}\InprocServer32"
        reg = retail()
        reg.set(main, "", RETAIL_F + r"\FFXiMain.dll")
        reg.set(other, "", RETAIL_F + r"\NotInTheCopy.dll")
        self._touch(self.copy["ffxi"], "FFXiMain.dll")
        want = dict(((p, n), v) for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg))
        self.assertEqual(want[(main, "")].replace("\\", "/"), os.path.join(self.copy["ffxi"], "FFXiMain.dll").replace("\\", "/"))
        self.assertNotIn((other, ""), want)                 # the copy has no such file: left alone
        self.assertTrue(lg.needs_switch(self.cfg, reg))
        # the switch puts it back afterwards
        state = os.path.join(self.kit, lg.STATE_FILE)
        with open(state, "w", encoding="utf-8") as handle:
            json.dump({"lang": "US", "viewer": self.copy["viewer"], "ffxi": self.copy["ffxi"]}, handle)
        seen = []
        lg.hold(state, reg, lambda: (seen.append(reg.get(main, "")) or len(seen) < 2), sleep=lambda s: None)
        self.assertTrue(any(v.replace("\\", "/") == os.path.join(self.copy["ffxi"], "FFXiMain.dll").replace("\\", "/") for v in seen))
        self.assertEqual(reg.get(main, ""), RETAIL_F + r"\FFXiMain.dll")

    def test_ffximain_redirected_even_when_the_folders_already_point_at_the_copy(self):
        # a registry left pointing at the copy for the four main values still had FFXiMain.dll at retail
        main = r"SOFTWARE\Classes\CLSID\{0DF0E951-D03C-4A94-90EF-40AE60668F5F}\InprocServer32"
        reg = retail()
        for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg)[:4]:
            reg.set(p, n, v)
        reg.set(main, "", RETAIL_F + r"\FFXiMain.dll")
        self._touch(self.copy["ffxi"], "FFXiMain.dll")
        self.assertTrue(lg.needs_switch(self.cfg, reg))
        reg.set(main, "", os.path.join(self.copy["ffxi"], "FFXiMain.dll"))
        self._touch(self.copy["ffxi"], "FFXi.dll")
        self._touch(self.copy["viewer"], "polcore.dll")
        for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg)[:4]:
            reg.set(p, n, v)
        self.assertFalse(lg.needs_switch(self.cfg, reg))

    def test_a_broken_playonline_of_an_installed_game_is_named(self):
        # (Dexee) no copy: the game folder was checked, the two PlayOnline values the loader reads never were
        folder = r"SOFTWARE\PlayOnlineUS\InstallFolder"
        polcore = rf"SOFTWARE\Classes\CLSID\{lg.POLCORE_CLSID['US']}\InprocServer32"
        ffxi, viewer = self.copy["ffxi"], self.copy["viewer"]
        self._touch(ffxi, "FFXiMain.dll")
        self._touch(viewer, "polcore.dll")
        cfg = {"ffxi_client_dir": ffxi}

        def reg(**changes):
            values = {(folder, "0001"): ffxi, (folder, "1000"): viewer, (polcore, ""): os.path.join(viewer, "polcore.dll")}
            for key, value in changes.items():
                values[{"viewer": (folder, "1000"), "dll": (polcore, "")}[key]] = value
            return FakeReg({k: v for k, v in values.items() if v is not None})

        self.assertEqual(lg.pol_trouble(cfg, reg()), "")
        self.assertEqual(lg.pol_trouble(cfg, reg(dll='"' + os.path.join(viewer, "polcore.dll") + '"')), "")
        for bad in (None, "", 5, ["x"], b"x", "x" * 260, os.path.join(viewer, "gone")):
            self.assertIn("value 1000", lg.pol_trouble(cfg, reg(viewer=bad)), bad)
        for dll in (r"\viewer\com\polcore.dll", r"C:viewer\polcore.dll", "polcore.dll"):
            with self.subTest(dll=dll), patch.object(lg.os.path, "isfile", return_value=True):
                self.assertIn("not a full path", lg.pol_trouble(cfg, reg(dll=dll)))
        for dll in (r"C:\viewer\polcore.dll", "C:/viewer/polcore.dll", r"\\server\share\viewer\polcore.dll"):
            with self.subTest(dll=dll), patch.object(lg.os.path, "isfile", return_value=True):
                self.assertEqual(lg.pol_trouble(cfg, reg(dll=dll)), "")
        self.assertIn("not registered", lg.pol_trouble(cfg, reg(dll=None)))
        self.assertIn("not where it should be", lg.pol_trouble(cfg, reg(dll=os.path.join(viewer, "gone.dll"))))
        # a copy has its own switch, and a whole PlayOnline of another language is left alone when the game's is not known
        self.assertEqual(lg.pol_trouble(dict(cfg, game_copy=True), reg(viewer=None)), "")
        whole = reg()
        whole.set(folder, "0001", r"C:\Somewhere else")
        self.assertEqual(lg.pol_trouble(cfg, whole), "")
        self.assertIn("value 1000", lg.pol_trouble(cfg, FakeReg()))

    def _pol_install(self, lang="US"):
        """The player's own installed game, whole on disk, and what Windows should say about it."""
        ffxi, viewer = self.copy["ffxi"], self.copy["viewer"]
        dll = os.path.join(viewer, "viewer", "com", lg.POLCORE_DLL[lang])
        self._touch(ffxi, "FFXiMain.dll")
        self._touch(viewer, "pol.exe")
        self._touch(os.path.dirname(dll), os.path.basename(dll))
        dll = viewer + "\\viewer\\com\\" + lg.POLCORE_DLL[lang]      # as Windows writes it (the tests run anywhere)
        folder = rf"SOFTWARE\{lg.LANG_KEY[lang]}\InstallFolder"
        polcore = rf"SOFTWARE\Classes\CLSID\{lg.POLCORE_CLSID[lang]}\InprocServer32"
        return {"ffxi_client_dir": ffxi}, folder, polcore, dll, {(folder, "0001"): ffxi, (folder, "1000"): viewer,
                                                                 (polcore, ""): dll, (polcore, "ThreadingModel"): "Both"}

    def test_pol_repair(self):
        # (2026-12-30, Dexee) every break pol_trouble names is put right, and only what is wrong is written
        for lang in ("US", "EU", "JP"):
            cfg, folder, polcore, dll, good = self._pol_install(lang)
            self.assertEqual(lg.pol_repair_plan(cfg, FakeReg(good)), [])
            for name, bad in (("1000", None), ("1000", ""), ("1000", 5), ("1000", "x" * 260), ("1000", "/gone")):
                reg = FakeReg({**good, (folder, name): bad} if bad is not None else {k: v for k, v in good.items() if k != (folder, name)})
                with self.subTest(lang=lang, viewer=bad):
                    self.assertEqual([tuple(c) for c in lg.pol_repair_plan(cfg, reg)], [(folder, "1000", self.copy["viewer"])])
            for bad in (None, "", 7, "polcore.dll", r"C:viewer\polcore.dll", "/gone/polcore.dll"):
                values = dict(good)
                values.pop((polcore, "")) if bad is None else values.update({(polcore, ""): bad})
                with self.subTest(lang=lang, dll=bad):
                    self.assertEqual(lg.pol_repair_plan(cfg, FakeReg(values)), [(polcore, "", dll)])
            os.remove(dll.replace("\\", os.sep))

    def test_pol_repair_whole_key_missing(self):
        cfg, folder, polcore, dll, _good = self._pol_install()
        reg = FakeReg({(polcore, lg.MSI_DESCRIPTOR): ["x>y"]})
        changes = lg.pol_repair_plan(cfg, reg)
        self.assertEqual(changes, [(folder, "1000", self.copy["viewer"]), (folder, "0001", self.copy["ffxi"]), (polcore, "", dll),
                                   (polcore, "ThreadingModel", "Apartment"), (polcore, lg.MSI_DESCRIPTOR, None)])
        plan, undo = lg.write_pol_repair(self.kit, changes, reg)
        before = dict(reg.v)
        self.assertEqual(lg.pol_repair_apply(plan, reg), 0)
        with open(plan + ".done", encoding="utf-8") as handle:
            self.assertEqual(handle.readline().strip(), "0")
        self.assertEqual(lg.pol_trouble(cfg, reg), "")
        self.assertEqual(lg.pol_repair_plan(cfg, reg), [])
        self.assertIsNone(reg.get(polcore, lg.MSI_DESCRIPTOR))
        with open(undo, encoding="utf-16", newline="") as handle:
            text = handle.read()
        self.assertTrue(text.startswith("Windows Registry Editor Version 5.00\r\n"))
        self.assertIn("[HKEY_LOCAL_MACHINE\\SOFTWARE\\WOW6432Node\\PlayOnlineUS\\InstallFolder]\r\n\"1000\"=-", text)
        self.assertIn("\r\n@=-\r\n", text)
        self.assertIn('"InprocServer32"=hex(7):78,00,3e,00,79,00,00,00,00,00', text)
        self.assertEqual(before, {(polcore, lg.MSI_DESCRIPTOR): ["x>y"]})

    def test_pol_repair_refuses_what_it_cannot_mend(self):
        cfg, folder, polcore, dll, good = self._pol_install()
        os.remove(dll.replace("\\", os.sep))               # PlayOnline itself is broken: nothing to point Windows at
        with self.assertRaises(ValueError):
            lg.pol_repair_plan(cfg, FakeReg(good))
        self.assertEqual(lg.pol_repair_plan(dict(cfg, game_copy=True), FakeReg()), [])

    def test_pol_repair_writes_only_playonline_values(self):
        cfg, folder, polcore, _dll, _good = self._pol_install()
        for change in ((r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "x", "evil.exe"), (folder, "0002", "x"),
                       (folder, "1000", None), (polcore, "Other", "x"), (polcore, lg.MSI_DESCRIPTOR, "x")):
            plan = os.path.join(self.kit, "plan.json")
            with open(plan, "w", encoding="utf-8") as handle:
                json.dump({"changes": [[folder, "1000", "ok"], list(change)]}, handle)
            reg = FakeReg()
            self.assertEqual(lg.pol_repair_apply(plan, reg), 1)
            self.assertEqual(reg.v, {})                      # not even the good one before it

    def test_reg_file_values(self):
        self.assertEqual([lg._reg_file_value(v) for v in (None, 1, b"\x01\xff", 'C:\\a "b"')],
                         ["-", "dword:00000001", "hex:01,ff", '"C:\\\\a \\"b\\""'])

    def test_msi_descriptors_removed_during_the_game_and_put_back(self):
        # the official installer is an MSI: its descriptor made COM load the retail DLLs whatever the default value
        # said (2026-11-18: crash in the retail FFXiMain.dll right after the switch)
        game = rf"SOFTWARE\Classes\CLSID\{lg.FFXI_CLSID}\InprocServer32"
        main = r"SOFTWARE\Classes\CLSID\{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}\InprocServer32"
        other = r"SOFTWARE\Classes\CLSID\{11111111-2222-3333-4444-555555555555}\InprocServer32"
        desc = ["V fJs_Hn"]
        reg = retail()
        reg.set(game, lg.MSI_DESCRIPTOR, desc)
        reg.set(main, "", RETAIL_F + r"\FFXiMain.dll")
        reg.set(main, lg.MSI_DESCRIPTOR, desc)
        reg.set(other, "", RETAIL_F + r"\NotInTheCopy.dll")
        reg.set(other, lg.MSI_DESCRIPTOR, desc)
        for name in ("FFXi.dll", "FFXiMain.dll"):
            self._touch(self.copy["ffxi"], name)
        want = {(p, n): v for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg)}
        self.assertIn((game, lg.MSI_DESCRIPTOR), want)
        self.assertIsNone(want[(main, lg.MSI_DESCRIPTOR)])
        self.assertNotIn((other, lg.MSI_DESCRIPTOR), want)        # still the retail DLL: its descriptor stays
        state = os.path.join(self.kit, lg.STATE_FILE)
        with open(state, "w", encoding="utf-8") as handle:
            json.dump({"lang": "US", "viewer": self.copy["viewer"], "ffxi": self.copy["ffxi"]}, handle)
        seen = []
        lg.hold(state, reg, lambda: (seen.append((reg.get(game, lg.MSI_DESCRIPTOR), reg.get(main, lg.MSI_DESCRIPTOR)))
                                     or len(seen) < 2), sleep=lambda s: None)
        self.assertEqual(seen[0], (None, None))
        self.assertEqual(reg.get(game, lg.MSI_DESCRIPTOR), desc)       # put back exactly, as a list (REG_MULTI_SZ)
        self.assertEqual(reg.get(main, lg.MSI_DESCRIPTOR), desc)
        self.assertEqual(reg.get(other, lg.MSI_DESCRIPTOR), desc)

    def test_descriptor_alone_still_needs_a_switch(self):
        # every path already points at the copy (fixed by hand) but a descriptor is left: still switch
        game = rf"SOFTWARE\Classes\CLSID\{lg.FFXI_CLSID}\InprocServer32"
        self._touch(self.copy["ffxi"], "FFXi.dll")
        self._touch(self.copy["viewer"], "polcore.dll")
        reg = retail()
        for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg):
            reg.set(p, n, v)
        self.assertFalse(lg.needs_switch(self.cfg, reg))
        reg.set(game, lg.MSI_DESCRIPTOR, ["x"])
        self.assertTrue(lg.needs_switch(self.cfg, reg))

    def test_every_language_key_follows_the_copy(self):
        # an EU install (or a second install under another language) left Ashita and FFXi.dll on the retail folder
        us = r"SOFTWARE\PlayOnlineUS\InstallFolder"
        eu = r"SOFTWARE\PlayOnlineEU\InstallFolder"
        jp = r"SOFTWARE\PlayOnline\InstallFolder"
        reg = FakeReg({(eu, "0001"): RETAIL_F, (eu, "1000"): RETAIL_V, (us, "0001"): r"C:\Other\FINAL FANTASY XI"})
        want = dict(((p, n), v) for p, n, v in lg.entries("EU", self.copy["viewer"], self.copy["ffxi"], reg))
        for key in (eu, us):
            self.assertEqual(want[(key, "0001")], self.copy["ffxi"])
            self.assertEqual(want[(key, "1000")], self.copy["viewer"])
        self.assertNotIn((jp, "0001"), want)                  # JP doesn't exist here: not created
        state = os.path.join(self.kit, lg.STATE_FILE)
        with open(state, "w", encoding="utf-8") as handle:
            json.dump({"lang": "EU", "viewer": self.copy["viewer"], "ffxi": self.copy["ffxi"]}, handle)
        seen = []
        lg.hold(state, reg, lambda: (seen.append(reg.get(us, "0001")) or len(seen) < 2), sleep=lambda s: None)
        self.assertEqual(seen[0], self.copy["ffxi"])
        self.assertEqual(reg.get(us, "0001"), r"C:\Other\FINAL FANTASY XI")   # put back
        self.assertIsNone(reg.get(us, "1000"))                             # created only for the game: removed again
        self.assertEqual(reg.get(eu, "0001"), RETAIL_F)

    def _ffximain(self, folder, when):
        import struct
        import datetime
        os.makedirs(folder, exist_ok=True)
        stamp = int(datetime.datetime(*when, 12, tzinfo=datetime.timezone.utc).timestamp())
        head = bytearray(512)
        head[0:2] = b"MZ"
        struct.pack_into("<I", head, 0x3C, 0x80)
        head[0x80:0x84] = b"PE\0\0"
        struct.pack_into("<I", head, 0x88, stamp)
        with open(os.path.join(folder, "FFXiMain.dll"), "wb") as handle:
            handle.write(head)

    def test_game_build_and_age(self):
        self._ffximain(self.copy["ffxi"], (2026, 8, 17))
        self.assertEqual(lg.game_build(self.copy["ffxi"]), (2026, 8, 17))
        self.assertTrue(lg.too_old(lg.game_build(self.copy["ffxi"])))
        self.assertEqual(lg.build_text((2026, 8, 17)), "August 2026")
        self._ffximain(self.copy["ffxi"], (2026, 10, 21))
        self.assertTrue(lg.too_old(lg.game_build(self.copy["ffxi"])))      # (2026-12-16) before the December update now
        self._ffximain(self.copy["ffxi"], (2026, 12, 3))
        self.assertFalse(lg.too_old(lg.game_build(self.copy["ffxi"])))
        self.assertIsNone(lg.game_build(os.path.join(self.kit, "nowhere")))

    def test_game_check_finds_a_newer_retail_install(self):
        retail_f = os.path.join(self.kit, "retail", "FINAL FANTASY XI")
        retail_v = os.path.join(self.kit, "retail", "PlayOnlineViewer")
        os.makedirs(retail_v)
        self._ffximain(self.copy["ffxi"], (2026, 8, 17))
        self._ffximain(retail_f, (2026, 12, 3))
        folder = r"SOFTWARE\PlayOnlineUS\InstallFolder"
        reg = FakeReg({(folder, "0001"): retail_f, (folder, "1000"): retail_v})
        info = lg.game_check(self.kit, self.cfg, reg)
        self.assertTrue(info["too_old"])
        self.assertTrue(info["retail_ok"])
        self.assertEqual(info["retail"], (retail_f, retail_v))
        # while a switch is in place the registry points at the copy: no retail is reported
        open(os.path.join(self.kit, lg.STATE_FILE), "w").close()
        self.assertFalse(lg.game_check(self.kit, self.cfg, reg)["retail_ok"])

    def test_refresh_copy_keeps_era_files(self):
        retail = os.path.join(self.kit, "retail", "FINAL FANTASY XI")
        backup = os.path.join(self.kit, "dat-backup")
        def write(path, text):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as handle:
                handle.write(text)
        write(os.path.join(retail, "FFXiMain.dll"), "new main")
        write(os.path.join(retail, "ROM", "1", "1.DAT"), "new retail event")
        write(os.path.join(retail, "ROM", "9", "9.DAT"), "retail only")
        write(os.path.join(retail, "ROM", "5", "5.DAT"), "retail file the era pack also adds")
        write(os.path.join(self.copy["ffxi"], "FFXiMain.dll"), "old main")
        write(os.path.join(self.copy["ffxi"], "ROM", "1", "1.DAT"), "ERA")
        write(os.path.join(self.copy["ffxi"], "ROM", "5", "5.DAT"), "ERA added")
        write(os.path.join(backup, "ROM", "1", "1.DAT"), "old retail event")
        write(os.path.join(backup, "new-files.txt"), os.path.join("ROM", "5", "5.DAT") + "\n")
        import time as _time
        for root, _dirs, files in os.walk(retail):                 # the regular install was updated after the copy
            for name in files:
                os.utime(os.path.join(root, name), (_time.time() + 100, _time.time() + 100))
        n = lg.refresh_copy(self.kit, self.cfg, retail, None, log=lambda m: None)
        read = lambda p: open(p).read()
        self.assertEqual(read(os.path.join(self.copy["ffxi"], "FFXiMain.dll")), "new main")
        self.assertEqual(read(os.path.join(self.copy["ffxi"], "ROM", "1", "1.DAT")), "ERA")                 # era kept
        self.assertEqual(read(os.path.join(backup, "ROM", "1", "1.DAT")), "new retail event")              # original refreshed
        self.assertEqual(read(os.path.join(self.copy["ffxi"], "ROM", "9", "9.DAT")), "retail only")
        self.assertEqual(read(os.path.join(self.copy["ffxi"], "ROM", "5", "5.DAT")), "ERA added")
        self.assertEqual(n, 3)
        self.assertEqual(lg.refresh_copy(self.kit, self.cfg, retail, None, log=lambda m: None), 0)       # nothing left

    def _touch(self, *parts):
        path = os.path.join(*parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
        return path

    def _polcore(self, reg):
        key = (rf"SOFTWARE\Classes\CLSID\{lg.POLCORE_CLSID['US']}\InprocServer32", "")
        return dict(((p, n), v) for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg))[key]

    def test_polcore_in_viewer_com_not_patchfiles(self):
        # newer PlayOnline: polcore.dll lives in viewer\com, with an update copy under patchfiles (shujimi, 2026-11-16)
        v = self.copy["viewer"]
        self._touch(v, "patchfiles", "PlayOnlineViewer", "viewer", "com", "polcore.dll")
        live = self._touch(v, "viewer", "com", "polcore.dll")
        self.assertEqual(os.path.normpath(self._polcore(retail()).replace("\\", os.sep)), os.path.normpath(live))

    def test_polcore_keeps_registered_subfolder(self):
        reg = retail()
        reg.set(rf"SOFTWARE\Classes\CLSID\{lg.POLCORE_CLSID['US']}\InprocServer32", "", RETAIL_V + r"\viewer\com\polcore.dll")
        live = self._touch(self.copy["viewer"], "viewer", "com", "polcore.dll")
        self.assertEqual(os.path.normpath(self._polcore(reg).replace("\\", os.sep)), os.path.normpath(live))

    def test_polcore_at_top_still_works(self):
        live = self._touch(self.copy["viewer"], "polcore.dll")
        self.assertEqual(os.path.normpath(self._polcore(retail()).replace("\\", os.sep)), os.path.normpath(live))

    def test_other_server_install_restored_exactly(self):
        # a player with another private server: their own registry values come back unchanged after play
        reg = retail()
        reg.set(rf"SOFTWARE\Classes\CLSID\{lg.POLCORE_CLSID['US']}\InprocServer32", "", r"E:\Horizon\PlayOnlineViewer\viewer\com\polcore.dll")
        self._touch(self.copy["viewer"], "viewer", "com", "polcore.dll")
        before = dict(reg.v)
        state = os.path.join(self.kit, lg.STATE_FILE)
        with open(state, "w") as h:
            json.dump({"lang": "US", "viewer": self.copy["viewer"], "ffxi": self.copy["ffxi"]}, h)
        running = iter([True, False])
        lg.hold(state, reg, lambda: next(running), sleep=lambda s: None)
        self.assertEqual(reg.v, before)

    def test_no_switch_without_copy_or_when_already_pointing(self):
        reg = retail()
        self.assertFalse(lg.needs_switch({"ffxi_client_dir": RETAIL_F}, reg))
        self.assertTrue(lg.needs_switch(self.cfg, reg))
        for p, n, v in lg.entries("US", self.copy["viewer"], self.copy["ffxi"], reg):
            reg.set(p, n, v)
        self.assertFalse(lg.needs_switch(self.cfg, reg))

    def test_hold_switches_then_restores(self):
        reg, before = retail(), dict(retail().v)
        state = os.path.join(self.kit, lg.STATE_FILE)
        with open(state, "w") as h:
            json.dump({"lang": "US", "viewer": self.copy["viewer"], "ffxi": self.copy["ffxi"]}, h)
        seen = []
        running = iter([False, True, True, False])      # not yet started, two windows of play, closed

        def is_running():
            seen.append(lg.needs_switch(self.cfg, reg))  # while held, the registry points at the copy
            return next(running)
        lg.hold(state, reg, is_running, sleep=lambda s: None)
        self.assertEqual(seen[:3], [False, False, False])
        self.assertEqual(reg.v, before)
        self.assertFalse(os.path.exists(state))

    def test_missing_ffxi_dll_put_back_for_windows_installer(self):
        # the player deleted their own install after making the copy: Windows Installer checked FFXi.dll there on every
        # start and asked for FINAL_FANTASY_XI.msi (Hurami, 2026-11-24). Hold puts the copy's file back first.
        gone = os.path.join(self.kit, "old", "SquareEnix", "FINAL FANTASY XI")
        also = os.path.join(self.kit, "msi", "FINAL FANTASY XI")
        self._touch(self.copy["ffxi"], "FFXi.dll")
        reg = retail()
        reg.set(rf"SOFTWARE\Classes\CLSID\{lg.FFXI_CLSID}\InprocServer32", "", os.path.join(gone, "ffxi.dll"))
        before = dict(reg.v)
        state = os.path.join(self.kit, lg.STATE_FILE)
        with open(state, "w") as h:
            json.dump({"lang": "US", "viewer": self.copy["viewer"], "ffxi": self.copy["ffxi"]}, h)
        lg.hold(state, reg, lambda: False, sleep=lambda s: None, start_wait=2,
                msi_paths=lambda: [os.path.join(also, "FFXi.dll"), os.path.join(gone, "ffxi.dll")])
        self.assertTrue(os.path.isfile(os.path.join(gone, "ffxi.dll")))
        self.assertTrue(os.path.isfile(os.path.join(also, "FFXi.dll")))
        self.assertEqual(reg.v, before)                     # the registry is still put back as before

    def test_fill_missing_ffxi_dll_never_overwrites_or_strays(self):
        self._touch(self.copy["ffxi"], "FFXi.dll")
        have = os.path.join(self.kit, "have", "FINAL FANTASY XI")
        self._touch(have, "FFXi.dll")
        with open(os.path.join(have, "FFXi.dll"), "w") as h:
            h.write("retail")
        odd = os.path.join(self.kit, "somewhere", "FFXi.dll")                    # not in a FINAL FANTASY XI folder
        wrong = os.path.join(self.kit, "x", "FINAL FANTASY XI", "FFXiMain.dll")  # not FFXi.dll
        written = lg.fill_missing_ffxi_dll([os.path.join(have, "FFXi.dll"), odd, wrong, None, "",
                                            os.path.join(self.copy["ffxi"], "FFXi.dll"),
                                            r"C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI\FFXi.dll"],
                                           self.copy["ffxi"])
        self.assertEqual(written, [])
        with open(os.path.join(have, "FFXi.dll")) as h:
            self.assertEqual(h.read(), "retail")
        self.assertFalse(os.path.exists(odd) or os.path.exists(wrong))
        # no FFXi.dll in the copy: nothing to put back
        self.assertEqual(lg.fill_missing_ffxi_dll([os.path.join(self.kit, "g", "FINAL FANTASY XI", "FFXi.dll")],
                                                  os.path.join(self.kit, "nocopy")), [])

    def test_hold_restores_a_value_that_was_missing(self):
        reg = retail()
        reg.delete(rf"SOFTWARE\Classes\CLSID\{lg.FFXI_CLSID}\InprocServer32", "")
        before = dict(reg.v)
        state = os.path.join(self.kit, lg.STATE_FILE)
        with open(state, "w") as h:
            json.dump({"lang": "US", "viewer": "V", "ffxi": "F"}, h)
        lg.hold(state, reg, lambda: False, sleep=lambda s: None, start_wait=2)
        self.assertEqual(reg.v, before)

    def test_recover_after_crash(self):
        reg, before = retail(), dict(retail().v)
        state = os.path.join(self.kit, lg.STATE_FILE)
        originals = [(p, n, reg.get(p, n)) for p, n, _v in lg.entries("US", "V", "F", reg)]
        for p, n, v in lg.entries("US", "V", "F", reg):
            reg.set(p, n, v)
        with open(state, "w") as h:
            json.dump({"lang": "US", "viewer": "V", "ffxi": "F", "originals": originals, "applied": True}, h)
        self.assertTrue(lg.pending_recovery(self.kit))
        self.assertTrue(lg.recover(state, reg))
        self.assertEqual(reg.v, before)
        self.assertFalse(lg.pending_recovery(self.kit))

    def test_start_switch_runs_helper_and_waits(self):
        reg = retail()
        calls = []

        def run_elevated(args):          # stands in for the elevated helper: it marks the state as applied
            calls.append(args[0])
            with open(args[1]) as h:
                s = json.load(h)
            s["applied"] = True
            with open(args[1], "w") as h:
                json.dump(s, h)
        self.assertTrue(lg.start_switch(self.kit, self.cfg, run_elevated, reg=reg, sleep=lambda s: None))
        self.assertEqual(calls, ["hold"])
        self.assertFalse(lg.start_switch(self.kit, {"ffxi_client_dir": RETAIL_F}, run_elevated, reg=reg))

    def test_start_switch_refused(self):
        with self.assertRaises(RuntimeError):
            lg.start_switch(self.kit, self.cfg, lambda a: None, reg=retail(), sleep=lambda s: None, timeout=1)
        self.assertFalse(lg.pending_recovery(self.kit))

    def test_copy_install_and_resume(self):
        src = os.path.join(self.kit, "src", "SquareEnix")
        for sub, name in (("PlayOnlineViewer", "polcore.dll"), ("FINAL FANTASY XI", "FFXiMain.dll"),
                          (os.path.join("FINAL FANTASY XI", "ROM", "0", "0"), "0.DAT")):
            os.makedirs(os.path.join(src, sub), exist_ok=True)
            with open(os.path.join(src, sub, name), "wb") as h:
                h.write(b"x" * 1000)
        logs = []
        paths = lg.copy_install(os.path.join(src, "FINAL FANTASY XI"), os.path.join(src, "PlayOnlineViewer"),
                                os.path.join(self.kit, "Game"), log=logs.append, free=10 ** 12)
        self.assertTrue(os.path.isfile(os.path.join(paths["ffxi"], "ROM", "0", "0", "0.DAT")))
        self.assertTrue(os.path.isfile(os.path.join(paths["viewer"], "polcore.dll")))
        logs.clear()
        lg.copy_install(os.path.join(src, "FINAL FANTASY XI"), os.path.join(src, "PlayOnlineViewer"),
                        os.path.join(self.kit, "Game"), log=logs.append, free=10 ** 12)
        self.assertIn("Copying 0 game files", logs[0])
        with self.assertRaises(RuntimeError):
            lg.copy_install(os.path.join(src, "FINAL FANTASY XI"), os.path.join(src, "PlayOnlineViewer"),
                            os.path.join(self.kit, "Game2"), free=1000)

    def test_run_setup_again_takes_updated_files_and_keeps_era_files(self):
        """(2026-12-11, Emi42) an official update changed files without changing their size: run again, the copy takes
        them. Era-DATs: a replaced file keeps the era version (its saved original is refreshed), an added one is left."""
        src = os.path.join(self.kit, "src2", "SquareEnix")
        ffxi, viewer, game = os.path.join(src, "FINAL FANTASY XI"), os.path.join(src, "PlayOnlineViewer"), os.path.join(self.kit, "Game")
        files = {os.path.join(viewer, "polcore.dll"): b"p" * 100, os.path.join(ffxi, "FFXiMain.dll"): b"m" * 100,
                 os.path.join(ffxi, "ROM", "1", "1.DAT"): b"a" * 100, os.path.join(ffxi, "ROM", "1", "2.DAT"): b"b" * 100,
                 os.path.join(ffxi, "ROM", "1", "3.DAT"): b"c" * 100}
        for path, data in files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as h:
                h.write(data)
            os.utime(path, (1_700_000_000, 1_700_000_000))
        paths = lg.copy_install(ffxi, viewer, game, log=lambda m: None, free=10 ** 12)
        # the Era-DATs: 2.DAT replaced (original saved in dat-backup), ROM/9/9.DAT added
        backup = os.path.join(self.kit, "dat-backup")
        os.makedirs(os.path.join(backup, "ROM", "1"), exist_ok=True)
        shutil.copy2(os.path.join(paths["ffxi"], "ROM", "1", "2.DAT"), os.path.join(backup, "ROM", "1", "2.DAT"))
        with open(os.path.join(paths["ffxi"], "ROM", "1", "2.DAT"), "wb") as h:
            h.write(b"E" * 100)
        with open(os.path.join(backup, "new-files.txt"), "w", encoding="utf-8") as h:
            h.write(os.path.join("ROM", "9", "9.DAT") + "\n")
        os.makedirs(os.path.join(paths["ffxi"], "ROM", "9"), exist_ok=True)
        with open(os.path.join(paths["ffxi"], "ROM", "9", "9.DAT"), "wb") as h:
            h.write(b"N" * 10)
        # the official update: same sizes, new content, a later date; one file also on the retail side under ROM/9
        for name, data in (("1.DAT", b"A" * 100), ("2.DAT", b"B" * 100)):
            path = os.path.join(ffxi, "ROM", "1", name)
            with open(path, "wb") as h:
                h.write(data)
            os.utime(path, (1_800_000_000, 1_800_000_000))
        os.makedirs(os.path.join(ffxi, "ROM", "9"), exist_ok=True)
        with open(os.path.join(ffxi, "ROM", "9", "9.DAT"), "wb") as h:
            h.write(b"R" * 10)
        logs = []
        lg.copy_install(ffxi, viewer, game, log=logs.append, free=10 ** 12, kit=self.kit)

        def read(*parts):
            with open(os.path.join(*parts), "rb") as h:
                return h.read()
        self.assertEqual(read(paths["ffxi"], "ROM", "1", "1.DAT"), b"A" * 100, "the updated file came over")
        self.assertEqual(read(paths["ffxi"], "ROM", "1", "2.DAT"), b"E" * 100, "the era file stays in the game")
        self.assertEqual(read(backup, "ROM", "1", "2.DAT"), b"B" * 100, "its saved original is the updated one")
        self.assertEqual(read(paths["ffxi"], "ROM", "9", "9.DAT"), b"N" * 10, "a file the Era-DATs added is left")
        self.assertEqual(read(paths["ffxi"], "ROM", "1", "3.DAT"), b"c" * 100)
        self.assertIn("Copying 2 game files", logs[0])
        logs.clear()
        lg.copy_install(ffxi, viewer, game, log=logs.append, free=10 ** 12, kit=self.kit)
        self.assertIn("Copying 0 game files", logs[0], "a third run copies nothing")

    def test_detect_lang(self):
        self.assertEqual(lg.detect_lang(RETAIL_F, reg=retail()), "US")
        eu = FakeReg({(r"SOFTWARE\PlayOnlineEU\InstallFolder", "0001"): RETAIL_F})
        self.assertEqual(lg.detect_lang(RETAIL_F, reg=eu), "EU")

    def test_download_official_until_last_part(self):
        import urllib.error
        got = []

        def download(url, path, log=None, context=None):
            number = int(url.rsplit(".part", 1)[1].split(".")[0])
            if number > 5:
                raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
            got.append(os.path.basename(path))
            return path
        files = lg.download_official(self.kit, log=lambda m: None, download=download)
        self.assertEqual(got, ["FFXIFullSetup_US.part1.exe"] + [f"FFXIFullSetup_US.part{n}.rar" for n in range(2, 6)])
        self.assertEqual(len(files), 5)

    def test_download_official_missing_part_is_an_error(self):
        import urllib.error

        def download(url, path, log=None, context=None):
            if ".part3." in url:
                raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
            return path
        with self.assertRaises(urllib.error.HTTPError):
            lg.download_official(self.kit, log=lambda m: None, download=download)

    def test_run_official_installer_unpacks_then_runs_setup(self):
        ran = []
        unpacked = os.path.join(lg.official_folder(self.kit), "FFXIFullSetup_US")

        class Proc:
            returncode = 0

            def __init__(self, cmd, cwd=None):
                ran.append(os.path.basename(cmd[0]))
                if cmd[0].endswith(".exe") and "part1" in cmd[0]:     # the unpacker makes the setup folder
                    os.makedirs(unpacked, exist_ok=True)
                    open(os.path.join(unpacked, "FFXISetup.exe"), "w").close()

            def wait(self):
                return 0
        part1 = os.path.join(lg.official_folder(self.kit), "FFXIFullSetup_US.part1.exe")
        lg.run_official_installer(self.kit, [part1], log=lambda m: None, popen=Proc)
        self.assertEqual(ran, ["FFXIFullSetup_US.part1.exe", "FFXISetup.exe"])
        ran.clear()
        lg.run_official_installer(self.kit, [part1], log=lambda m: None, popen=Proc)   # already unpacked: setup only
        self.assertEqual(ran, ["FFXISetup.exe"])

    def test_find_viewer_sibling(self):
        ffxi = os.path.join(self.kit, "SquareEnix", "FINAL FANTASY XI")
        os.makedirs(ffxi)
        os.makedirs(os.path.join(self.kit, "SquareEnix", "PlayOnlineViewer"))
        self.assertEqual(lg.find_viewer(ffxi, reg=FakeReg()), os.path.join(self.kit, "SquareEnix", "PlayOnlineViewer"))


    def test_version_check_trick(self):
        ffxi = os.path.join(self.kit, "ffxi")
        os.makedirs(ffxi)
        self.assertEqual(lg.finish_version_check(ffxi), "unchanged")
        table = os.path.join(ffxi, lg.VTABLE)
        with open(table, "w") as f:
            f.write("old")
        self.assertTrue(lg.force_version_check(ffxi))
        self.assertFalse(os.path.exists(table))
        self.assertTrue(lg.force_version_check(ffxi))          # pressing it twice is fine
        self.assertEqual(lg.finish_version_check(ffxi), "restored")   # PlayOnline didn't rebuild it: ours goes back
        with open(table) as f:
            self.assertEqual(f.read(), "old")
        lg.force_version_check(ffxi)
        with open(table, "w") as f:                            # PlayOnline rebuilt it
            f.write("new")
        self.assertEqual(lg.finish_version_check(ffxi), "updated")
        self.assertFalse(os.path.exists(os.path.join(ffxi, lg.VTABLE_BACKUP)))
        with open(table) as f:
            self.assertEqual(f.read(), "new")

    def test_open_playonline(self):
        viewer = os.path.join(self.kit, "PlayOnlineViewer")
        ffxi = os.path.join(self.kit, "FINAL FANTASY XI")
        os.makedirs(viewer)
        os.makedirs(ffxi)
        cfg = {"ffxi_client_dir": ffxi}
        with self.assertRaises(RuntimeError):
            lg.open_playonline(cfg, start=lambda p: None, reg=FakeReg())
        open(os.path.join(viewer, "pol.exe"), "w").close()
        started = []
        self.assertEqual(lg.open_playonline(cfg, start=started.append, reg=FakeReg()), os.path.join(viewer, "pol.exe"))
        self.assertEqual(started, [os.path.join(viewer, "pol.exe")])
        other = os.path.join(self.kit, "copy-viewer")          # a game copy uses its own viewer folder
        os.makedirs(other)
        open(os.path.join(other, "pol.exe"), "w").close()
        self.assertEqual(lg.pol_exe({"ffxi_client_dir": ffxi, "pol_dir": other}, reg=FakeReg()), os.path.join(other, "pol.exe"))


if __name__ == "__main__":
    unittest.main()
