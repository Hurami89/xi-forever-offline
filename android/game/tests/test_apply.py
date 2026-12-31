"""The overlay installer, against a clean XI on Anything checkout at the pinned revision.

  python3 android/game/tests/test_apply.py <checkout> [--android-jar android.jar --sdl-java <SDL's java folder>
                                                         [--oldest-jar <Android 10's android.jar>]]

Works on copies of the few files the overlay touches: the checkout is not changed. With --android-jar and
--sdl-java it also compiles all of the app's Java (SDL's, upstream's and ours) the way the packager does.
With --oldest-jar it then compiles the app's own pages against the oldest Android the app installs on, so a
call that only a newer Android has cannot slip in unnoticed (the few that are there on purpose are NEWER).
"""
import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import apply  # noqa: E402
import background  # noqa: E402
import xifo_sdl  # noqa: E402
import xifoserver  # noqa: E402

CHECKOUT = None
ANDROID_JAR = None
SDL_JAVA = None
OLDEST_JAR = None
# What the app's own pages use that Android 10 (API 29) does not have. Each is used behind a check of the
# Android version (HubActivity: canReadAnywhere, useCopy). Anything else newer fails the test.
NEWER = {"method isExternalStorageManager()": 1, "variable ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION": 1,
         "variable ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION": 1, "variable FOREGROUND_SERVICE_TYPE_SPECIAL_USE": 1}
NS = "{http://schemas.android.com/apk/res/android}"
HUB = {"FOXI_3DS_HOST": "", "FOXI_3DS_PIN": ""}


def clean_copy(to):
    """The files the overlay reads, copied out of the checkout."""
    for name in apply.BLOBS:
        (to / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CHECKOUT / name, to / name)
    shutil.copytree(CHECKOUT / apply.MAIN / "res", to / apply.MAIN / "res")
    shutil.copyfile(CHECKOUT / "LICENSE", to / "LICENSE")
    for folder in sorted((CHECKOUT / "third_party").iterdir()):
        (to / "third_party" / folder.name).mkdir(parents=True)
        for name in apply.NOTICES:
            if (folder / name).is_file():
                shutil.copyfile(folder / name, to / "third_party" / folder.name / name)
    return to


class Overlay(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="xifo-apply-"))
        self.addCleanup(shutil.rmtree, self.work, True)
        self.root = clean_copy(self.work / "client")

    def test_writes_the_app(self):
        cfg, names = apply.apply(self.root, dict(HUB, XIFO_ANDROID_VERSION="v0.5.8"))
        self.assertEqual((cfg["version"], cfg["code"], cfg["build"]), ("v0.5.8", 5008, "2026-12-03"))
        package = self.root / apply.MAIN / "java/com/xiforever/game"
        for name in apply.JAVA + ("Config.java",):
            self.assertTrue((package / name).is_file(), name)
        # the Hub in the app is the one official Hub of the kit's own worlds.json
        import launcher_coop
        hub = [w["invite"] for w in launcher_coop.read_worlds((apply.KIT / "worlds.json").read_text("utf-8-sig"))
               if w["official"]][0]
        config = (package / "Config.java").read_text()
        self.assertIn(f'HUB_HOST = "{hub["address"]}"', config)
        self.assertIn(f"HUB_PORT = {hub['port']};", config)
        self.assertIn(f'HUB_PIN = "{hub["pin"]}"', config)
        self.assertIn('VERSION = "v0.5.8"', config)
        self.assertIn('GAME_BUILD = "2026-12-03"', config)
        self.assertIn("OLD_HOSTS = {};", config)
        # the game's files come from the project's own release, over a secure address
        self.assertIn('GAMEFILES_ORIGIN = "https://github.com";', config)
        self.assertIn('GAMEFILES_REPO = "Hurami89/xi-forever-gamefiles";', config)
        # Ashita's own files come from Ashita's page, by commit, and must add up to the number worked out here
        self.assertIn('ASHITA_ORIGIN = "https://codeload.github.com";', config)
        self.assertIn('ASHITA_REPO = "AshitaXI/Ashita-v4beta";', config)
        self.assertIn(f'ASHITA_REF = "{apply.ASHITA["ref"]}";', config)
        self.assertIn(f'ASHITA_DIGEST = "{apply.ASHITA["digest"]}";', config)
        self.assertRegex(config, r"ASHITA_BYTES = [1-9][0-9]{6,7}L;")
        # nothing of the tests goes into the app
        self.assertEqual(sorted(p.name for p in package.iterdir()), sorted(apply.JAVA + ("Config.java",)))
        self.assertFalse((self.root / apply.MAIN / "java/android").exists())
        # the icon is the kit's
        for density in apply.ICONS:
            self.assertEqual((self.root / apply.MAIN / f"res/mipmap-{density}/ic_launcher.png").read_bytes(),
                             (apply.HERE / f"res/mipmap-{density}/ic_launcher.png").read_bytes())
        # what the pages are drawn with: the kit's own files, each where Look.java reads it
        assets = self.root / apply.MAIN / "assets"
        for name, rel in apply.LOOK.items():
            self.assertEqual((assets / name).read_bytes(), (apply.KIT / rel).read_bytes(), name)
        look = (apply.HERE / "java/com/xiforever/game/Look.java").read_text()
        pages = (apply.HERE / "java/com/xiforever/game/HubActivity.java").read_text()
        for name in apply.LOOK:
            if name.startswith("xifo/modes/"):
                self.assertIn('"xifo/modes/" + name + ".png"', look)
                self.assertIn(f'"{Path(name).stem}"', look, name)
            elif name.startswith("xifo/"):
                self.assertTrue(f'"{name}"' in look or f'"{name}"' in pages, f"{name} is packed and never read")
        for asked in ("Cinzel-Bold.ttf", "Selawik.ttf", "Selawik-Semibold.ttf", "Selawik-Bold.ttf"):
            self.assertIn("xifo/fonts/" + asked, apply.LOOK)
        # the fonts travel with their license (SIL Open Font License), shown with the others
        for name in ("Cinzel-font.txt", "Selawik-font.txt"):
            self.assertIn("SIL OPEN FONT LICENSE", (assets / "licenses" / name).read_text("utf-8"), name)
        # XI: Forever Offline's own add-ons: the kit's files, and the list of them that the app reads
        packed = assets / "xifo/addons"
        index = json.loads((packed / "index.json").read_text("utf-8"))
        self.assertEqual([row["name"] for row in index["addons"]], list(apply.ADDONS_ON + apply.ADDONS_OFF))
        self.assertEqual([row["name"] for row in index["addons"] if row["start"]], list(apply.ADDONS_ON))
        listed = {"index.json"}
        for row in index["addons"]:
            self.assertTrue(any(e["path"].lower() == row["name"].lower() + ".lua" for e in row["files"]), row["name"])
            for entry in row["files"]:
                data = (packed / row["name"] / entry["path"]).read_bytes()
                self.assertEqual(data, (apply.KIT / "addons-src" / row["name"] / entry["path"]).read_bytes())
                self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (entry["size"], entry["sha256"]))
                listed.add(f'{row["name"]}/{entry["path"]}')
        self.assertEqual({p.relative_to(packed).as_posix() for p in packed.rglob("*") if p.is_file()}, listed)
        self.assertGreater(len(listed), 80)
        # the Squads menu with its Orders bar, Gambits and the Trove are among them; nothing of Ashita's is
        for needed in ("servermenu/servermenu.lua", "servermenu/squadplan_orders.lua", "Gambits/Gambits.lua",
                       "XITrove/XITrove.lua"):
            self.assertIn(needed, listed)
        self.assertFalse([name for name in listed if name.lower().startswith("libs/") or name.lower().endswith(".dll")])
        self.assertIn('getAssets().open("xifo/addons/" + name)', pages)
        self.assertIn("XIFO Hub can read", (self.root / apply.ACTIVITY).read_text())
        # the licenses the app shows: the client's, ours, and the libraries'
        licenses = self.root / apply.MAIN / "assets/licenses"
        self.assertEqual((licenses / "XI-on-Anything.txt").read_bytes(), (CHECKOUT / "LICENSE").read_bytes())
        self.assertEqual((licenses / "XI-Forever-Offline.txt").read_bytes(), (apply.KIT / "LICENSE").read_bytes())
        for library in ("mbedtls", "luajit", "imgui", "luasocket", "lfs", "sqlite", "sdl3", "vma"):
            self.assertGreater((licenses / f"{library}.txt").stat().st_size, 20, library)
        self.assertTrue((self.root / apply.MARK).is_file())
        self.assertEqual(len(names), len(set(names)))

    def test_my_world(self):
        """XIFO Server as it goes into the app: its files, the edits, the setup script the app carries."""
        _, names = apply.apply(self.root, dict(HUB, XIFO_ANDROID_VERSION="v0.5.8"))
        main = self.root / apply.MAIN
        # the kit holds XIFO Server's files as they were sent, each one known here, and nothing beside them
        source = apply.KIT / "android/server"
        held = sorted(str(p.relative_to(source)).replace("\\", "/") for p in source.rglob("*") if p.is_file())
        self.assertEqual(held, sorted(list(xifoserver.FILES) + ["README.md"]))
        for rel, pin in xifoserver.FILES.items():
            self.assertEqual(hashlib.sha256((source / rel).read_bytes()).hexdigest(), pin, rel)
        for name in held:                                    # no build tools, keys or built apps
            self.assertFalse(name.startswith("tools/") or name.lower().endswith(
                (".apk", ".jks", ".keystore", ".p12", ".pem", ".key", ".ttf", ".dex")), name)
        package = main / "java/com/xifo/servercontrol"
        self.assertEqual(sorted(p.name for p in package.iterdir()), sorted(xifoserver.JAVA + xifoserver.OURS))
        source = apply.KIT / "android/server/app/src/com/xifo/servercontrol"
        for name in xifoserver.JAVA:
            written, sent = (package / name).read_text("utf-8"), (source / name).read_text("utf-8")
            self.assertEqual(written == sent, name not in xifoserver.EDITS, name)
        pages = (package / "MainActivity.java").read_text("utf-8")
        for hook in ("playHere = new PlayHere(this, c);", "playHere.addChannel(u);",
                     'playHere.channel(o.optString("channel", ""), o.optString("current", ""));', f"return {xifoserver.TOOLS};",
                     '"fixed", "local" };', 'setIp("local".equals(mode) ? PlayHere.HOST : mode);',
                     '"xifo/fonts/Selawik.ttf"', '"xifo/fonts/Cinzel-Bold.ttf"', "by UnNamedKiller, in XIFO Hub",
                     "root.setFitsSystemWindows(true);", "sv.setFitsSystemWindows(true);",
                     '"  2. XIFO Hub may send commands to Termux"', "playHere.zone = zone;"):
            self.assertEqual(pages.count(hook), 1, hook)
        # the buttons, and both ends of a world import
        self.assertEqual(pages.count("playHere.update();"), 3)
        for hook in ("if (!playHere.beforeImport()) return;", 'playHere.imported(!"0".equals(acc));'):
            self.assertEqual(pages.count(hook), 1, hook)
        # Android's settings list the app as XIFO Hub, and a problem report goes to the project
        for gone in ("for XIFO Server", "Allow XIFO Server", "XIFO Server to install", "XIFO Server may", "chat with Claude"):
            self.assertNotIn(gone, pages)
        self.assertEqual(pages.count("XI: Forever Offline Discord"), 3)
        self.assertIn("Tap to open My world on this phone and update.", (package / "UpdateReceiver.java").read_text("utf-8"))
        self.assertIn(f'"XIFO Hub " + version + " (XIFO Server {xifoserver.VERSION} pages) "',
                      (package / "CrashCatcher.java").read_text("utf-8"))
        self.assertNotIn('"fonts/Selawik', pages)
        self.assertNotIn("versionCode;", pages)
        # every font the pages ask for is one the app carries
        for asked in ("Selawik.ttf", "Selawik-Semibold.ttf", "Selawik-Bold.ttf", "Cinzel-Bold.ttf"):
            self.assertIn("xifo/fonts/" + asked, apply.LOOK)
        self.assertIn("SIL OPEN FONT LICENSE", (main / "assets/fonts/FONTS-LICENSE.txt").read_text("utf-8"))
        # PLAY ON THIS PHONE hands the sign-in to the Hub page's side, which only takes this phone's own address
        play = (package / "PlayHere.java").read_text("utf-8")
        self.assertIn('static final String HOST = "127.0.0.1";', play)
        self.assertIn("LocalWorld.play(a, HOST, login, password, a.fingerprint, launch)", play)
        # an account is made by the app or confirmed by its owner before its password is ever replaced
        self.assertEqual(play.count('ready ? "account-password" : "account-add"'), 1)
        self.assertEqual(play.count('"account-password"'), 1)
        self.assertEqual((main / "java/com/xiforever/game/LocalWorld.java").read_text("utf-8").count(
            f'static final String PAGES = "{xifoserver.PAGES}";'), 1)
        # the pictures of its looks and the notification's icon, as they were sent
        for rel in xifoserver.RES:
            self.assertEqual((main / "res" / rel).read_bytes(), (apply.KIT / "android/server/app/res" / rel).read_bytes(), rel)
        looks = (package / "Look.java").read_text("utf-8")
        for rel in xifoserver.RES:
            name = Path(rel).stem
            self.assertTrue(f'"{name}"' in looks or f'"{name}"' in (package / "Notifier.java").read_text("utf-8"), name)
        # the setup script: what XIFO Server's own packager makes, with this app's changes, and nothing left open
        script = (main / "assets" / xifoserver.SCRIPT).read_text("utf-8")
        self.assertEqual(script, xifoserver.phone_setup())
        self.assertIn(f"XIFO_TOOLS_VERSION={xifoserver.TOOLS} ", script)
        self.assertEqual(sorted(set(__import__("re").findall(r"@@[A-Z0-9_]+@@", script))), ["@@PHONE@@"])
        self.assertIn(f'SCRIPT = "{xifoserver.SCRIPT}"', (package / "SetupKit.java").read_text("utf-8"))
        for needed in ("first_defaults() {", "update_channel() {", "newest_release() {", "installed_version() {",
                       "    update-channel)", 'echo "XIFO_UPDATE_DONE $(installed_version)"'):
            self.assertEqual(script.count(needed), 1, needed)
        self.assertEqual(script.count("    first_defaults\n"), 2)       # the full setup and the tools update
        self.assertEqual(subprocess.run(["bash", "-n", str(main / "assets" / xifoserver.SCRIPT)]).returncode, 0)
        # unchanged, it is byte for byte the script XIFO Server itself carries
        sent = xifoserver.phone_setup(edited=False)
        self.assertEqual(hashlib.sha256(sent.encode("utf-8")).hexdigest(), xifoserver.SCRIPT_AS_SENT)
        self.assertIn(f"XIFO_TOOLS_VERSION={xifoserver.CODE} ", sent)
        self.assertGreater(xifoserver.TOOLS, 100 * xifoserver.CODE)
        note = json.loads((self.root / apply.MARK).read_text())
        self.assertEqual((note["xifo_server"], note["phone_tools"]), (xifoserver.VERSION, xifoserver.TOOLS))
        self.assertEqual(len(names), len(set(names)))

    def test_my_world_refuses_what_it_does_not_know(self):
        """A XIFO Server other than the one the edits were written for stops the overlay, whole."""
        kit = self.work / "kit"
        shutil.copytree(apply.KIT / "android/server", kit / "android/server")
        self.assertEqual(xifoserver.phone_setup(kit), xifoserver.phone_setup())
        self.assertEqual(xifoserver.java(kit), xifoserver.java())
        for rel in ("app/src/com/xifo/servercontrol/MainActivity.java", "app/src/com/xifo/servercontrol/Termux.java",
                    "server/setup.template.sh", "server/xifo_accounts.py", "app/res/drawable-nodpi/bg_online_2003.jpg",
                    "app/AndroidManifest.xml", "app/assets/fonts/FONTS-LICENSE.txt"):
            path = kit / "android/server" / rel
            kept = path.read_bytes()
            path.write_bytes(kept + b"\n")
            with self.assertRaises(ValueError, msg=rel):
                xifoserver.java(kit), xifoserver.resources(kit), xifoserver.assets(kit), xifoserver.check_manifest(kit)
            path.unlink()
            with self.assertRaises(ValueError, msg=rel):
                xifoserver.java(kit), xifoserver.resources(kit), xifoserver.assets(kit), xifoserver.check_manifest(kit)
            path.write_bytes(kept)
        xifoserver.java(kit), xifoserver.resources(kit), xifoserver.assets(kit), xifoserver.check_manifest(kit)
        # an edit whose place is gone, or is there twice, is refused: never applied to the wrong lines
        for text in ("no such place", "String fingerprint = \"\";\n" * 2):
            with self.assertRaises(ValueError):
                xifoserver.replace(text, 'String fingerprint = "";\n', "x")
        with unittest.mock.patch.object(xifoserver, "FILES", dict(xifoserver.FILES, **{"app/AndroidManifest.xml": hashlib.sha256(
                (kit / "android/server/app/AndroidManifest.xml").read_bytes().replace(
                    b"REQUEST_INSTALL_PACKAGES", b"READ_CONTACTS")).hexdigest()})):
            path = kit / "android/server/app/AndroidManifest.xml"
            path.write_bytes(path.read_bytes().replace(b"REQUEST_INSTALL_PACKAGES", b"READ_CONTACTS"))
            with self.assertRaises(ValueError):          # a XIFO Server that asks for something else
                xifoserver.check_manifest(kit)

    def test_look_is_whole(self):
        """A kit that lost one of the look's files, or holds something else under its name, is not built from."""
        kit = self.work / "kit"
        for rel in apply.LOOK.values():
            (kit / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(apply.KIT / rel, kit / rel)
        self.assertEqual(sorted(apply.look(kit)), sorted(apply.LOOK))
        for rel in ("art-src/fonts/selawk.ttf", "assets/ui/hc_icon_era_plus.png", "android/game/art/backdrop_tall.png",
                    "art-src/fonts/OFL-cinzel.txt"):
            kept = (kit / rel).read_bytes()
            (kit / rel).unlink()
            with self.assertRaises(ValueError, msg=rel):
                apply.look(kit)
            (kit / rel).write_bytes(b"" if rel.endswith(".txt") else b"<html>not found</html>")
            with self.assertRaises(ValueError, msg=rel):
                apply.look(kit)
            (kit / rel).write_bytes(kept)
        self.assertEqual(len(apply.look(kit)), len(apply.LOOK))
        # two backdrops of the same scene: the tall one is a part of the wide one, for a phone held upright
        import struct
        sizes = []
        for name in ("backdrop.png", "backdrop_tall.png"):
            head = (apply.HERE / "art" / name).read_bytes()[:24]
            sizes.append(struct.unpack(">II", head[16:24]))
        self.assertGreater(sizes[0][0], sizes[0][1])
        self.assertLess(sizes[1][0], sizes[1][1])
        self.assertEqual(sizes[0][1], sizes[1][1])

    def test_addons_are_whole(self):
        """What goes into the app as an add-on is what the kit holds, and a kit that cannot give it is not built from."""
        kit = self.work / "kit"
        for name in apply.ADDONS_ON + apply.ADDONS_OFF:
            shutil.copytree(apply.KIT / "addons-src" / name, kit / "addons-src" / name)
        packed = apply.addons(kit)
        self.assertEqual(packed, apply.addons())
        names = [name.lower() for name in apply.ADDONS_ON + apply.ADDONS_OFF]
        self.assertEqual(len(names), len(set(names)))
        # the add-ons that need the launcher or a PC program beside the game stay on the PC
        for elsewhere in ("autologin", "discordpresence", "dlss5", "followme", "vanasync", "venture",
                          "worldmonitor", "journal-era", "crystalboy", "libs"):
            self.assertNotIn(elsewhere, names)
        # left out as the launcher leaves them out: backups; and what a PC leaves lying about
        (kit / "addons-src/Gambits/Gambits.lua.before-test").write_text("old")
        (kit / "addons-src/Gambits/notes.bak").write_text("old")
        (kit / "addons-src/Gambits/.DS_Store").write_text("x")
        (kit / "addons-src/Gambits/.git").mkdir()
        (kit / "addons-src/Gambits/.git/config").write_text("x")
        self.assertEqual(apply.addons(kit), packed)
        # a file that cannot go onto a phone stops the build
        for rel, data in (("Gambits/core.dll", b"MZ"), ("Gambits/tool.EXE", b"MZ"), ("XITrove/odd:name.lua", b"x"),
                          ("XITrove/trailing /x.lua", b"x"), ("weather/caf\u00e9.lua", b"x")):
            path = kit / "addons-src" / rel
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
            with self.assertRaises(ValueError, msg=rel):
                apply.addons(kit)
            path.unlink()
            if path.parent.name == "trailing ":
                path.parent.rmdir()
        self.assertEqual(apply.addons(kit), packed)
        # an add-on without its main file is not one; its main file in other capitals is found, as the game finds it
        main = kit / "addons-src/squadpass/squadpass.lua"
        main.rename(main.with_name("SquadPass.LUA"))
        self.assertIn("xifo/addons/squadpass/SquadPass.LUA", apply.addons(kit))
        main.with_name("SquadPass.LUA").unlink()
        with self.assertRaises(ValueError):
            apply.addons(kit)
        shutil.rmtree(kit / "addons-src/squadpass")
        with self.assertRaises(ValueError):
            apply.addons(kit)

    def test_ashita_files(self):
        """What the files the app takes from Ashita's archive add up to: only those count, however they are packed."""
        def pack(path, files, top="Ashita-v4beta-abc/", how=zipfile.ZIP_DEFLATED):
            with zipfile.ZipFile(path, "w", how) as packed:
                for rel, data in files:
                    packed.writestr(top + rel if top else rel, data)
            return path

        taken = [("addons/libs/common.lua", b"a"), ("addons/fps/fps.lua", b"b"), ("addons/fps/sounds/a b.wav", b"w"),
                 ("config/ashita/ashita.offsets.ini", b"c"), ("LICENSE.md", b"d"), ("LICENSE - GPLv3.md", b"e")]
        left = [("Ashita.dll", b"MZ"), ("Ashita-cli.exe", b"MZ"), ("plugins/Addons.dll", b"MZ"), ("README.md", b"r"),
                ("addons/libs/socket/ssl.DLL", b"MZ"), ("addons/.vscode/settings.json", b"{}"),
                ("scripts/default.txt", b"s"), ("docs/x.md", b"x"), ("LICENSE-other.md", b"x")]
        for rel, _data in taken:
            self.assertTrue(apply.ashita_takes(rel) and apply.safe_path(rel), rel)
        for rel, _data in left:
            self.assertFalse(apply.ashita_takes(rel), rel)
        digest, count = apply.ashita_digest(pack(self.work / "one.zip", taken + left))
        self.assertEqual(count, len(taken))
        lines = "".join(f"{rel}\t{hashlib.sha256(data).hexdigest()}\n" for rel, data in sorted(taken))
        self.assertEqual(digest, hashlib.sha256(lines.encode("ascii")).hexdigest())
        # the same files in another order, under another folder, packed another way, with other files beside them
        other = list(reversed(taken)) + [("Ashita.dll", b"another build"), ("plugins/New.dll", b"MZ")]
        self.assertEqual(apply.ashita_digest(pack(self.work / "two.zip", other, "Other-top/", zipfile.ZIP_STORED)),
                         (digest, count))
        # a changed, missing or extra file among those it takes is another number
        for files in (taken[:-1], taken + [("addons/new/new.lua", b"n")], [(taken[0][0], b"A")] + taken[1:],
                      [("addons/libs/Common.lua", b"a")] + taken[1:]):
            self.assertNotEqual(apply.ashita_digest(pack(self.work / "three.zip", files))[0], digest)
        # archives that are not laid out as GitHub's, or hold a name that cannot go onto a phone, are refused
        for files, top in (([("loose.lua", b"x")] + [("T/" + rel, data) for rel, data in taken], ""),
                           ([("T/" + taken[0][0], b"a"), ("U/" + taken[1][0], b"b")], ""),
                           ([("addons/a\\b.lua", b"x")], "T/"), ([("addons/a:b.lua", b"x")], "T/"),
                           ([("addons/x /y.lua", b"x")], "T/"), ([("addons/caf\u00e9/x.lua", b"x")], "T/"),
                           (left, "T/"), ([], "T/")):
            with self.assertRaises(ValueError, msg=str(files)[:60]):
                apply.ashita_digest(pack(self.work / "bad.zip", files, top))
        # the app is told a commit and a count, never a branch
        with self.assertRaises(ValueError):
            with unittest.mock.patch.dict(apply.ASHITA, ref="main"):
                apply.settings({})
        with self.assertRaises(ValueError):
            with unittest.mock.patch.dict(apply.ASHITA, digest="0" * 63):
                apply.settings({})
        with self.assertRaises(ValueError):
            with unittest.mock.patch.dict(apply.ASHITA, origin="http://codeload.github.com"):
                apply.settings({})
        self.assertEqual(apply.settings({})["ashita"], apply.ASHITA)

    def test_manifest(self):
        apply.apply(self.root, HUB)
        text = (self.root / apply.MANIFEST).read_text()
        self.assertEqual(text.count('android:minSdkVersion="28"'), 1)        # the packager rewrites exactly this
        tree = ET.fromstring(text)
        self.assertEqual(tree.get("package"), "com.xiforever.game")
        app = tree.find("application")
        self.assertEqual(app.get(NS + "label"), "XIFO Hub")
        self.assertIsNone(app.get(NS + "debuggable"))
        self.assertEqual(app.get(NS + "allowBackup"), "false")
        self.assertEqual(app.get(NS + "extractNativeLibs"), "true")
        activities = {a.get(NS + "name"): a for a in app.findall("activity")}
        self.assertEqual(sorted(activities), ["com.rubymatrix.xionanything.BuildActivity",
                                              "com.rubymatrix.xionanything.GameActivity",
                                              "com.xifo.servercontrol.MainActivity",
                                              "com.xiforever.game.HubActivity"])
        entry = activities["com.xiforever.game.HubActivity"]
        self.assertEqual(entry.get(NS + "exported"), "true")
        self.assertIsNone(entry.get(NS + "launchMode"))       # a single-task entry would end the game on return
        launchers = [a.get(NS + "name") for a in app.findall("activity")
                     if a.find("intent-filter/category[@" + NS + "name='android.intent.category.LAUNCHER']") is not None]
        self.assertEqual(launchers, ["com.xiforever.game.HubActivity"])
        for name in ("com.rubymatrix.xionanything.BuildActivity", "com.rubymatrix.xionanything.GameActivity"):
            self.assertEqual(activities[name].get(NS + "exported"), "false")
            self.assertEqual(activities[name].get(NS + "process"), ":game")
            self.assertEqual(activities[name].get(NS + "screenOrientation"), "landscape")
        permissions = sorted(p.get(NS + "name") for p in tree.findall("uses-permission"))
        self.assertEqual(permissions, ["android.permission.ACCESS_NETWORK_STATE", "android.permission.FOREGROUND_SERVICE",
                                       "android.permission.FOREGROUND_SERVICE_SPECIAL_USE", "android.permission.INTERNET",
                                       "android.permission.MANAGE_EXTERNAL_STORAGE",
                                       "android.permission.POST_NOTIFICATIONS",
                                       "android.permission.READ_EXTERNAL_STORAGE",
                                       "android.permission.RECEIVE_BOOT_COMPLETED",
                                       "android.permission.REQUEST_INSTALL_PACKAGES",
                                       "android.permission.WRITE_EXTERNAL_STORAGE",
                                       "com.termux.permission.RUN_COMMAND"])
        # My world on this phone (XIFO Server): its pages are reached from the Hub page only, in the app's own
        # process, and the three parts its own manifest names are there under this app's names
        world = activities["com.xifo.servercontrol.MainActivity"]
        self.assertEqual(world.get(NS + "exported"), "false")
        self.assertIsNone(world.get(NS + "process"))
        self.assertEqual(world.get(NS + "launchMode"), "singleTask")
        self.assertIsNone(world.find("intent-filter"))
        self.assertEqual([q.get(NS + "name") for q in tree.findall("queries/package")], ["com.termux"])
        services = {s.get(NS + "name"): s for s in app.findall("service")}
        self.assertEqual(set(services), {"com.xifo.servercontrol.UpdateJob", "com.xiforever.game.ClientForegroundService"})
        foreground = services["com.xiforever.game.ClientForegroundService"]
        self.assertEqual(foreground.get(NS + "process"), ":game")
        self.assertEqual(foreground.get(NS + "exported"), "false")
        self.assertEqual(foreground.get(NS + "foregroundServiceType"), "specialUse")
        self.assertEqual(foreground.find("property").get(NS + "name"), "android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE")
        self.assertEqual(activities["com.rubymatrix.xionanything.GameActivity"].get(NS + "taskAffinity"),
                         "com.xiforever.game.game")
        service = services["com.xifo.servercontrol.UpdateJob"]
        provider, receiver = app.find("provider"), app.find("receiver")
        self.assertEqual((service.get(NS + "name"), service.get(NS + "permission")),
                         ("com.xifo.servercontrol.UpdateJob", "android.permission.BIND_JOB_SERVICE"))
        self.assertEqual((provider.get(NS + "name"), provider.get(NS + "exported"), provider.get(NS + "grantUriPermissions")),
                         ("com.xifo.servercontrol.ApkProvider", "false", "true"))
        self.assertEqual((receiver.get(NS + "name"), receiver.get(NS + "exported")),
                         ("com.xifo.servercontrol.UpdateReceiver", "false"))
        # the name Android's installer is handed Termux under is this app's own, and the pages use the same one
        authority = provider.get(NS + "authorities")
        self.assertEqual(authority, "com.xiforever.game.termux")
        self.assertIn(f'AUTHORITY = "{authority}";',
                      (self.root / apply.MAIN / "java/com/xifo/servercontrol/ApkProvider.java").read_text())
        self.assertEqual(len(app.findall("provider")) + len(app.findall("receiver")), 2)
        self.assertEqual(tree.find("uses-sdk").get(NS + "targetSdkVersion"), "35")
        # every Java class the manifest names exists after the overlay
        for name in list(activities) + list(services) + [part.get(NS + "name") for part in (provider, receiver)]:
            self.assertTrue((self.root / apply.MAIN / "java" / (name.replace(".", "/") + ".java")).is_file(), name)

    def test_packager(self):
        apply.apply(self.root, dict(HUB, XIFO_ANDROID_VERSION="v1.12.3"))
        text = (self.root / apply.PACKAGER).read_text()
        compile(text, apply.PACKAGER, "exec")
        start = text.index("def version():")
        scope = {"buildinfo": types.SimpleNamespace(runtime=lambda: {"build": "2026-12-03", "version": "0.2.80"})}
        exec(text[start:text.index("\n\n\n", start)], scope)
        self.assertEqual(scope["version"](), (1012003, "v1.12.3"))
        self.assertIn("shutil.copytree(ROOT / 'platforms/android/app/src/main/assets', assets,", text)
        self.assertIn("for found in sorted(CACHE.glob(pattern)):", text)

    def test_versions(self):
        self.assertEqual(apply.version_code("v0.5.8"), 5008)
        self.assertEqual(apply.version_code("v0.5.8-rc.1"), 5008)
        self.assertEqual(apply.version_code("v12.0.1"), 12000001)
        for test in ("dev", "test-41", "v1.2", "0.5.8", "v0.5.8+x"):
            self.assertEqual(apply.version_code(test), 1, test)
        self.assertLess(apply.version_code("test-9"), apply.version_code("v0.0.2"))
        self.assertLess(apply.version_code("v0.5.999"), apply.version_code("v0.6.0"))

    def test_settings(self):
        pin = "SHA256:" + base64.b64encode(bytes(range(32))).decode()[:-1]
        cfg = apply.settings({"FOXI_3DS_HOST": "10.1.2.3", "FOXI_3DS_PIN": pin, "FOXI_3DS_PORT": "5555",
                              "FOXI_3DS_OLD_HOSTS": "10.1.2.1 10.1.2.2"})
        self.assertEqual((cfg["host"], cfg["port"], cfg["pin"], cfg["old"]), ("10.1.2.3", 5555, pin, ["10.1.2.1", "10.1.2.2"]))
        self.assertIn('OLD_HOSTS = {"10.1.2.1", "10.1.2.2"};', apply.config(cfg))
        bad = [{"FOXI_3DS_HOST": "10.1.2.3"}, {"FOXI_3DS_PIN": pin}, {"FOXI_3DS_HOST": "hub.example", "FOXI_3DS_PIN": pin},
               {"FOXI_3DS_HOST": "10.1.2.3", "FOXI_3DS_PIN": pin[:-1]}, {"FOXI_3DS_HOST": "10.1.2.3", "FOXI_3DS_PIN": pin + "="},
               {"FOXI_3DS_HOST": "10.1.2.3", "FOXI_3DS_PIN": pin, "FOXI_3DS_PORT": "70000"},
               {"FOXI_3DS_OLD_HOSTS": "not-an-address"}, {"XIFO_ANDROID_VERSION": 'v1"; evil'},
               {"XIFO_ANDROID_VERSION": "x" * 29}]
        for env in bad:
            with self.assertRaises(ValueError, msg=str(env)):
                apply.settings(env)

    def test_refuses_what_it_does_not_know(self):
        apply.apply(self.root, HUB, check=True)
        self.assertFalse((self.root / apply.MARK).exists())          # --check writes nothing
        self.assertFalse((self.root / apply.MAIN / "java/com/xiforever").exists())
        for name in apply.BLOBS:
            other = clean_copy(self.work / ("changed-" + Path(name).name))
            with open(other / name, "ab") as handle:
                handle.write(b"\n")
            with self.assertRaises(ValueError, msg=name):
                apply.apply(other, HUB)
            self.assertFalse((other / apply.MARK).exists(), name)       # all or nothing
        apply.apply(self.root, HUB)
        with self.assertRaises(ValueError):
            apply.apply(self.root, HUB)                               # never twice

    def test_login_check_is_in_place(self):
        apply.apply(self.root, HUB)
        text = (self.root / apply.LOGIN).read_text()
        check = text.index("static int xifo_pin_ok(")
        opener = text.index("static int mb_open(")
        guard = text.index("if (!xifo_pin_ok(&t->ssl))")
        ready = text.index("\tt->ready = 1;\n\treturn 1;\nfail:")
        self.assertLess(check, opener)
        self.assertLess(opener, guard)
        self.assertLess(guard, ready)                # the link is not ready before the key is checked
        self.assertEqual(text.count("XIFO_LOGIN_PIN"), 4)

    def test_lifecycle_edits_are_strict(self):
        original = (self.root / apply.VULKAN).read_text()
        anchor = "#if defined(FFXI_ANDROID_VULKAN)\n#include <atomic>\n"
        changed = background.vulkan(original, apply.replace)
        self.assertIn(anchor + "#include <jni.h>\n", changed)
        for text in (original.replace(anchor, "#include <atomic>\n"), original + anchor):
            with self.assertRaises(ValueError):
                background.vulkan(text, apply.replace)

        game = apply.activity((self.root / apply.ACTIVITY).read_text())
        self.assertIn("super.onCreate(savedInstanceState);\n        if (!xifoSession)\n            return;", game)
        destroy = game.split("protected void onDestroy()", 1)[1].split("public void ", 1)[0]
        self.assertRegex(destroy, r"stopXifoBackgroundForDestroy\(\);\s+super.onDestroy\(\);")
        self.assertLess(destroy.index("super.onDestroy();", destroy.index("try {")), destroy.index(".detach(this)"))
        if SDL_JAVA:
            original = (SDL_JAVA / xifo_sdl.SDL_ACTIVITY).read_text(encoding="utf-8")
            for text in (original.replace("    // Setup\n", ""), original + "    // Setup\n"):
                with self.assertRaises(ValueError):
                    xifo_sdl.activity(text)
            staged = xifo_sdl.activity(original)
            self.assertIn("super.onWindowFocusChanged(hasFocus);\n"
                          "        if (mXifoCreateRejected || mBrokenLibraries) return;", staged)
            self.assertLess(staged.index("if (!xifoAllowCreate())"), staged.index("mBrokenLibraries = false;"))

    def test_native_generations_survive_fast_return(self):
        cxx = shutil.which("c++") or shutil.which("clang++")
        if cxx is None:
            self.skipTest("needs a host C++ compiler")
        source = background.vulkan((self.root / apply.VULKAN).read_text(), apply.replace)
        state = source[source.index("std::atomic<uint64_t> androidGeneration{ 0 };"):]
        state = state[:state.index("xifoInputReleased{ 0 };") + len("xifoInputReleased{ 0 };")]
        hooks = source.split('extern "C" bool xifo_accepts_input(void)', 1)[1].split("#endif", 1)[0]
        harness = self.work / "visibility.cpp"
        harness.write_text("""#include <atomic>
#include <cassert>
#include <cstdint>
using Uint32 = uint32_t;
using JNIEnv = void;
using jclass = void *;
using jboolean = bool;
#define JNIEXPORT
#define JNICALL
""" + state + '\nextern "C" bool xifo_accepts_input(void)' + hooks + """
int main() {
    auto visibility = Java_org_libsdl_app_SDLActivity_nativeSetXifoPresentationVisible;
    auto focus = Java_org_libsdl_app_SDLActivity_nativeSetXifoInputEnabled;
    assert(xifo_accepts_input() && xifo_presentation_visible());
    focus(nullptr, nullptr, false);
    focus(nullptr, nullptr, true);
    visibility(nullptr, nullptr, false);
    visibility(nullptr, nullptr, true);
    assert(!xifo_accepts_input() && xifo_presentation_visible());
    assert(xifo_hide_generation() == 1 && androidGeneration.load() == 2);
    Uint32 first = xifo_input_release_generation();
    focus(nullptr, nullptr, false);
    focus(nullptr, nullptr, false);
    focus(nullptr, nullptr, true);
    assert(xifo_input_release_generation() == first + 1);
    xifo_input_released(first);
    assert(!xifo_accepts_input());
    xifo_input_released(first + 1);
    assert(xifo_accepts_input());
}
""", encoding="utf-8")
        binary = self.work / "visibility"
        subprocess.run([cxx, "-std=c++17", str(harness), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)

    def test_java_compiles(self):
        if not (ANDROID_JAR and SDL_JAVA):
            self.skipTest("needs --android-jar and --sdl-java")
        apply.apply(self.root, dict(HUB, XIFO_ANDROID_VERSION="test-1"))
        sources = xifo_sdl.stage_sdl_java(SDL_JAVA, self.work / "sdl-java") + sorted(
            (self.root / apply.MAIN / "java").rglob("*.java"))
        javac = shutil.which("javac") if not os.environ.get("JAVA_HOME") else str(Path(os.environ["JAVA_HOME"]) / "bin/javac")
        done = subprocess.run([javac, "-encoding", "UTF-8", "-Xlint:-options", "-source", "8", "-target", "8",
                               "-bootclasspath", str(ANDROID_JAR), "-d", str(self.work / "classes"),
                               *map(str, sources)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-4000:])
        made = {p.name for p in (self.work / "classes/com/xiforever/game").glob("*.class")}
        for name in apply.JAVA + ("Config.java",):
            self.assertIn(name.replace(".java", ".class"), made)
        world = {p.name for p in (self.work / "classes/com/xifo/servercontrol").glob("*.class")}
        for name in xifoserver.JAVA + xifoserver.OURS:
            self.assertIn(name.replace(".java", ".class"), world)
        if not OLDEST_JAR:
            return
        # XIFO Server's pages are written against an older Android still: nothing in them is newer than Android 10
        theirs = sorted((self.root / apply.MAIN / "java/com/xifo/servercontrol").glob("*.java"))
        old = subprocess.run([javac, "-encoding", "UTF-8", "-Xlint:-options", "-nowarn", "-source", "8", "-target", "8",
                              "-bootclasspath", str(OLDEST_JAR), "-cp", str(self.work / "classes"),
                              "-d", str(self.work / "old-world"), *map(str, theirs)], capture_output=True, text=True)
        self.assertEqual((old.returncode, old.stderr.count(": error:")), (0, 0), old.stderr[-4000:])
        ours = sorted((self.root / apply.MAIN / "java/com/xiforever/game").glob("*.java"))
        old = subprocess.run([javac, "-encoding", "UTF-8", "-Xlint:-options", "-Xmaxerrs", "1000", "-source", "8",
                              "-target", "8", "-bootclasspath", str(OLDEST_JAR), "-cp", str(self.work / "classes"),
                              "-d", str(self.work / "old-classes"), *map(str, ours)], capture_output=True, text=True)
        found = {}
        for line in old.stderr.splitlines():
            if line.strip().startswith("symbol:"):
                symbol = " ".join(line.split()[1:])
                found[symbol] = found.get(symbol, 0) + 1
        self.assertEqual(found, NEWER, "The app's pages use something Android 10 does not have:\n" + old.stderr[-4000:])
        self.assertEqual(old.stderr.count(": error:"), sum(NEWER.values()), old.stderr[-4000:])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--android-jar", type=Path)
    parser.add_argument("--sdl-java", type=Path)
    parser.add_argument("--oldest-jar", type=Path)
    options, rest = parser.parse_known_args()
    CHECKOUT, ANDROID_JAR, SDL_JAVA = options.checkout.resolve(), options.android_jar, options.sdl_java
    OLDEST_JAR = options.oldest_jar
    for given in (ANDROID_JAR, SDL_JAVA, OLDEST_JAR):
        if given and not given.exists():
            raise SystemExit(f"Not found: {given}")
    sys.path.insert(0, str(apply.KIT))
    unittest.main(argv=[sys.argv[0]] + rest)
