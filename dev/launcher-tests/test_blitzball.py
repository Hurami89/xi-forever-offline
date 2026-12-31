"""Offline Crystal Boy checks. Only temporary install and save folders are used."""
import base64
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest

KIT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(KIT), str(KIT / "dev/armory")]
import crystalboy_hub as hub
import install_crystalboy_items as items
import launcher_crystalboy_sync as sync
import launcher_setup as setup

TITLE = "BLITZBALL"
ITEM = 8116
ROM = KIT / "crystalboy-games/Blitzball.gbc"


class BlitzRelease(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def test_header_and_cartridge_maps(self):
        raw = ROM.read_bytes()
        self.assertEqual(len(raw), 8 << 20)
        self.assertEqual(raw[0x134:0x143].rstrip(b"\0").decode(), TITLE)
        self.assertEqual((raw[0x143], *raw[0x147:0x14a]), (0xc0, 0x1b, 8, 2))
        self.assertEqual(int.from_bytes(raw[0x14e:0x150], "big"), (sum(raw[:0x14e])+sum(raw[0x150:])) & 65535)
        self.assertEqual(sync.GAMES[ITEM], (TITLE, 8192, 3))
        self.assertEqual(hub.GAMES[ITEM], dict(title=TITLE, file="blitz.gbc", name="Blitzball", ram=8192, hours=3))
        self.assertEqual(sync.NAMES[TITLE], "Blitzball")
        for folder, file in (("crystalboy-lua","cartridges.lua"), ("crystalboy","cb/carts.lua")):
            cart = (KIT / folder / file).read_text("utf-8")
            rows = [s for s in cart.splitlines() if "[8116]" in s]
            self.assertEqual(len(rows), 1)
            self.assertIn(TITLE, rows[0])
            self.assertIn("Blitz Recollection", rows[0])
            reward = (KIT / folder / "rewards_default.lua").read_text("utf-8")
            self.assertRegex(reward, r"BLITZBALL.*playtime_hours = 3\b")
        site = KIT / "dev/armory/static/cb"
        self.assertIn("'blitz.gbc': 'cart_blitz.png'", (site / "cb.js").read_text("utf-8"))
        self.assertEqual((site / "cart_blitz.png").read_bytes(), (KIT / "assets/crystalboy/cart_blitz.png").read_bytes())
        game, = [it for it in items.ITEMS if it["id"] == ITEM]
        record = items.build_record(bytes(3072), 3072, game)
        self.assertEqual(items.item_name(record), "Blitz Recollection")
        self.assertIn(b"item8116", record)
        self.assertIn("blitz_recollection", items.sql_text())

    def test_both_rom_locations_and_upgrade(self):
        # Keep runs focused on this addon, including in a full developer tree.
        src = self.tmp / "kit"
        for folder in ("crystalboy-lua", "crystalboy-games"):
            shutil.copytree(KIT / folder, src / folder)
        a = self.tmp / "Ashita"
        setup.install_own_addons(str(src), str(a))
        cfg = a / "config/addons/crystalboy"
        addon = a / "addons/crystalboy"
        old = cfg / "saves/kept.sav"
        old.write_bytes(b"own save")
        (cfg / "roms/My Game.gb").write_bytes(b"private")
        (addon / "roms" / ROM.name).write_bytes(b"stale")
        setup.install_own_addons(str(src), str(a))
        for d in (cfg, addon):
            self.assertEqual((d / "roms" / ROM.name).read_bytes(), ROM.read_bytes())
        self.assertEqual(old.read_bytes(), b"own save")
        self.assertEqual((cfg / "roms/My Game.gb").read_bytes(), b"private")
        self.assertIn(ROM.name, (addon / "core_adapter.lua").read_text("utf8"))

    def test_phone_and_launcher_round_trip(self):
        box = hub.CrystalBoy(str(self.tmp), threading.RLock())
        cfg = {"ashita_dir": str(self.tmp / "ashita")}
        root = Path(sync.cb_dir(cfg))
        folder = root / "sync/Nia"
        folder.mkdir(parents=True)
        old = folder / (TITLE + ".sav")
        old.write_bytes(bytes(8192))
        os.utime(old, (1000, 1000))
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE char_inventory (charid int, itemId int)")
        db.executemany("INSERT INTO char_inventory VALUES (?, ?)", [(1,8100),(1,ITEM),(2,8100)])
        db.commit()
        chars = [(1,"Nia"),(2,"Rin")]
        pc = sync.pc_state(cfg, chars, sync.owned(db))
        self.assertTrue(box.pc("test", {"chars":pc}, ["Nia","Rin"])["ok"])
        self.assertEqual(box.phone("test", ["Nia"])["chars"]["Nia"]["carts"], [ITEM])
        self.assertEqual(base64.b64decode(box.get_save("test", "Nia", TITLE)["data"]), old.read_bytes())
        new = b"BZ01"+bytes(8188)
        payload = {"title":TITLE,"at":1200,"data":base64.b64encode(new).decode(),"played":10800}
        self.assertIn("error", box.phone_save("test", "Rin", payload))
        self.assertIn("error", box.phone_save("test", "Nia", dict(payload, data="AA==")))
        self.assertTrue(box.phone_save("test", "Nia", payload)["ok"])

        def api(data, route, body=None):
            if route.endswith("/pending"):
                return box.pending("test")
            self.assertTrue(route.endswith("/done"))
            return box.done("test", body)

        sync.take_in(cfg, api, {}, log=lambda *_: None)
        sync.take_in(cfg, api, {}, log=lambda *_: None)
        self.assertEqual((folder/"incoming"/old.name).read_bytes(), new)
        claim = root / "claims/Nia"
        self.assertEqual(sync.read_playtime(claim/"playtime.lua")[TITLE],10800)
        self.assertEqual(sync.claimed_titles(claim/"claims.lua"),{TITLE})
        self.assertEqual(len(sync.claimed_titles(claim/"claims.lua")),1)


if __name__ == "__main__":
    unittest.main()
