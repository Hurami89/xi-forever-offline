"""A rehearsal of packaging the app, with stand-ins for the Android tools: no SDK, NDK, game or phone.

  python3 android/game/tests/test_package_flow.py <XI on Anything checkout with the overlay applied>

The pinned SDL Java sources must be present in the client's Android dependency cache.
Set XI_ANDROID_DEPS if the cache is outside the client's default location.

It runs the checkout's own packager (tools/build_android_apk.py, as the overlay left it) on the checkout's real
manifest, pictures and Java, the way upstream's own test drives it, and looks at what each tool is handed:
the app's id, name, version and minimum Android, its assets, every Java source, and the libraries that end up in
the APK. It does not prove that the real tools accept them: the build on GitHub does that.
"""
import contextlib
import hashlib
import io
import json
import random
import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "release"))
import apply  # noqa: E402
import package_android  # noqa: E402
import xifoserver  # noqa: E402

ROOT = None
packager = None


class Packaging(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="xifo-package-"))
        self.addCleanup(shutil.rmtree, self.work, True)
        self.note = json.loads((ROOT / apply.MARK).read_text())
        self.build = self.work / "build"
        self.build.mkdir()
        library = b"stand-in for libmain.so"
        (self.build / "libmain.so").write_bytes(library)
        (self.build / "build-config.json").write_text(json.dumps(
            {"minimum_api": 29, "native_tls": True, "libmain_sha256": hashlib.sha256(library).hexdigest()}))
        cache = self.work / "deps"
        (cache / "sdl-build").mkdir(parents=True)
        (cache / "sdl-build/libSDL3.so").write_bytes(b"stand-in for SDL")
        (cache / "test-signing.p12").touch()
        sdl = cache / "SDL3-test"
        java = "android-project/app/src/main/java"
        shutil.copytree(packager.SDL / java, sdl / java)
        # licenses where android_deps.py leaves the sources it built
        (sdl / "LICENSE.txt").write_text("SDL's license")
        tools = cache / "glslang-test/External/spirv-tools"
        (tools / "external/spirv-headers").mkdir(parents=True)
        (cache / "glslang-test/LICENSE.txt").write_text("glslang's license")
        (tools / "LICENSE").write_text("SPIRV-Tools' license")
        (tools / "external/spirv-headers/LICENSE").write_text("SPIRV-Headers' license")
        self.games = self.work / "games"
        self.games.mkdir()
        game = self.work / "libgame.so"
        game.write_bytes(b"stand-in for the game")
        info = self.work / "game.json"
        info.write_text(json.dumps({"build": self.note["game_build"], "platform": "android-arm64"}))
        with tarfile.open(self.games / f"xi-game-{self.note['game_build']}-android-arm64.tar.gz", "w:gz") as archive:
            archive.add(game, "libgame.so")
            archive.add(info, "game.json")
        for name, value in (("CACHE", cache), ("SDL", sdl), ("run", self.tool)):
            replacement = patch.object(packager, name, value)
            replacement.start()
            self.addCleanup(replacement.stop)
        self.seen = {}

    def tool(self, args):
        command = Path(str(args[0])).name
        args = [str(a) for a in args]
        if command == "javac":
            self.seen["java"] = sorted(Path(a).name for a in args if a.endswith(".java"))
            classes = Path(args[args.index("-d") + 1])
            self.seen["classes"] = []
            for source in (a for a in args if a.endswith(".java")):
                (classes / (Path(source).stem + ".class")).write_bytes(b"class")
                # the class a source makes, by the package it names (the stand-in for SDL's source names none)
                named = [line.split()[1].rstrip(";") for line in Path(source).read_text("utf-8").splitlines()
                         if line.startswith("package ")]
                if named:
                    self.seen["classes"].append("L" + named[0].replace(".", "/") + "/" + Path(source).stem + ";")
        elif command == "d8":
            self.seen["min_api"] = args[args.index("--min-api") + 1]
            # a real classes.dex names every class in it, in this form
            (Path(args[args.index("--output") + 1]) / "classes.dex").write_bytes(
                b"dex\x00" + b"\x00".join(name.encode() for name in sorted(self.seen["classes"])) + b"\x00")
        elif command == "aapt":
            self.seen["aapt"] = args
            # the staging folder is gone when the packager returns: look now
            self.seen["manifest"] = Path(args[args.index("-M") + 1]).read_text()
            assets = Path(args[args.index("-A") + 1])
            self.seen["assets"] = sorted(str(p.relative_to(assets)).replace("\\", "/") for p in assets.rglob("*")
                                         if p.is_file())
            self.seen["res"] = Path(args[args.index("-S") + 1])
            # what aapt puts in: the manifest, the resource table, the pictures and the assets as they are
            with zipfile.ZipFile(args[args.index("-F") + 1], "w") as made:
                # (a compiled manifest keeps its words, as UTF-16)
                made.writestr("AndroidManifest.xml", b"binary manifest" + self.seen["manifest"].encode("utf-16-le"))
                made.writestr("resources.arsc", b"resource table")
                for folder, prefix in ((self.seen["res"], "res/"), (assets, "assets/")):
                    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
                        made.write(path, prefix + str(path.relative_to(folder)).replace("\\", "/"))
        elif command == "zipalign":
            shutil.copyfile(args[-2], args[-1])
        elif command == "apksigner" and args[1] == "sign":
            self.seen["signed"] = args
            out = args[args.index("--out") + 1]
            shutil.copyfile(args[-1], out)
            with zipfile.ZipFile(out, "a") as signed:
                signed.comment = b"APK Sig Block 42"      # where the real signing block's magic is found
        else:
            self.assertTrue(command == "llvm-strip" or (command == "apksigner" and args[1] == "verify"), args)

    def package(self, *extra):
        with patch.object(sys, "argv", ["build_android_apk.py", "--build-dir", str(self.build), *extra]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                packager.main()
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def test_one_library_as_the_release_build_makes_it(self):
        # the release workflow builds the game into libmain.so (no --games)
        (self.build / "libmain.so").write_bytes(random.Random(3).randbytes(3_000_000))   # does not compress away
        (self.build / "build-config.json").write_text(json.dumps(
            {"minimum_api": 29, "native_tls": True,
             "libmain_sha256": hashlib.sha256((self.build / "libmain.so").read_bytes()).hexdigest()}))
        said = self.package()
        with zipfile.ZipFile(said["apk"]) as apk:
            names = apk.namelist()
            self.assertEqual(sorted(n for n in names if n.startswith("lib/")),
                             ["lib/arm64-v8a/libSDL3.so", "lib/arm64-v8a/libmain.so"])
        # the release step's own look inside accepts what the packager made, by the packager's record
        package_android.check_apk(said["apk"], self.note["game_build"], said["packed_lib_sha256"])
        with self.assertRaises(ValueError):
            package_android.check_apk(said["apk"], self.note["game_build"], "0" * 64)

    def test_the_app_is_ours(self):
        said = self.package("--games", str(self.games))
        aapt = self.seen["aapt"]
        self.assertEqual(aapt[aapt.index("--version-code") + 1], str(self.note["version_code"]))
        self.assertEqual(aapt[aapt.index("--version-name") + 1], self.note["version"])
        # (the packager's printed summary names a library as the version when it adds game libraries: the APK
        # itself has what aapt was given, checked above)
        self.assertEqual(said["version_code"], self.note["version_code"])
        manifest = self.seen["manifest"]
        self.assertIn('package="com.xiforever.game"', manifest)
        self.assertIn('android:minSdkVersion="29"', manifest)           # the library was built for Android 10
        self.assertNotIn('android:minSdkVersion="28"', manifest)
        self.assertIn('android:name="com.xiforever.game.HubActivity"', manifest)
        self.assertEqual(self.seen["min_api"], "29")
        assets = self.seen["assets"]
        self.assertEqual([a for a in assets if not a.startswith("licenses/")],
                         sorted(["ffxi.reg"] + list(xifoserver.assets())
                                + [name for name in apply.LOOK if name.startswith("xifo/")] + list(apply.addons())))
        for name in ("XI-on-Anything", "XI-Forever-Offline", "mbedtls", "luajit", "imgui", "SDL3-test", "glslang-test",
                     "glslang-test-External-spirv-tools", "glslang-test-External-spirv-tools-external-spirv-headers",
                     "Cinzel-font", "Selawik-font"):
            self.assertIn(f"licenses/{name}.txt", assets)
        self.assertEqual(self.seen["res"], ROOT / apply.MAIN / "res")
        for density in apply.ICONS:
            self.assertEqual((self.seen["res"] / f"mipmap-{density}/ic_launcher.png").read_bytes(),
                             (apply.HERE / f"res/mipmap-{density}/ic_launcher.png").read_bytes())
        java = self.seen["java"]
        for name in apply.JAVA + ("Config.java", "GameActivity.java", "BuildActivity.java", "SDLActivity.java"):
            self.assertIn(name, java)
        # no class is made twice (two files may share a name: the Hub page and XIFO Server each have a Look.java)
        self.assertEqual(len(self.seen["classes"]), len(set(self.seen["classes"])))
        self.assertEqual(sorted(n for n in set(java) if java.count(n) > 1), ["Look.java"])
        # My world on this phone: UnNamedKiller's XIFO Server pages, their pictures and what they hand to Termux
        for name in xifoserver.JAVA + xifoserver.OURS:
            self.assertIn(name, java)
        for name in xifoserver.JAVA + xifoserver.OURS:
            self.assertIn("Lcom/xifo/servercontrol/" + name[:-5] + ";", self.seen["classes"])
        self.assertIn(f'android:name="{xifoserver.PAGES}"', manifest)
        self.assertIn('<uses-permission android:name="com.termux.permission.RUN_COMMAND" />', manifest)
        for rel, data in xifoserver.resources().items():
            self.assertEqual((self.seen["res"] / rel).read_bytes(), data, rel)
        with zipfile.ZipFile(said["apk"]) as apk:
            self.assertEqual(apk.read("assets/" + xifoserver.SCRIPT).decode("utf-8"), xifoserver.phone_setup())
        library = "libgame_" + self.note["game_build"].replace("-", "_") + ".so"
        with zipfile.ZipFile(said["apk"]) as apk:
            self.assertEqual(sorted(n for n in apk.namelist() if n.startswith("lib/") or n.endswith(".dex")),
                             sorted(["classes.dex", "lib/arm64-v8a/libSDL3.so", "lib/arm64-v8a/libmain.so",
                                     "lib/arm64-v8a/" + library]))
            self.assertEqual(apk.read("lib/arm64-v8a/" + library), b"stand-in for the game")
        # what the Hub page loads is what the packager put in
        config = (ROOT / apply.MAIN / "java/com/xiforever/game/Config.java").read_text()
        self.assertIn(f'GAME_BUILD = "{self.note["game_build"]}"', config)

    def test_a_release_is_signed_with_the_project_key(self):
        key = self.work / "xifo.p12"
        key.write_bytes(b"key")
        with patch.dict("os.environ", {"XI_ANDROID_KEYSTORE_PASS": "secret"}):
            self.package("--games", str(self.games), "--keystore", str(key), "--key-alias", "xi")
        signed = self.seen["signed"]
        self.assertEqual(signed[signed.index("--ks") + 1], str(key))
        self.assertEqual(signed[signed.index("--ks-pass") + 1], "env:XI_ANDROID_KEYSTORE_PASS")
        self.assertNotIn("secret", " ".join(signed))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    ROOT = Path(sys.argv.pop(1)).resolve()
    if not (ROOT / apply.MARK).is_file():
        raise SystemExit("That checkout does not have the overlay. Run android/game/apply.py on it first.")
    sys.path.insert(0, str(ROOT / "tools"))
    import build_android_apk as packager  # noqa: E402
    unittest.main()
