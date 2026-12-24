"""Self-contained tests. The APKs here are structural stand-ins, never installable apps."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from package_android import LOOK, PREFIX, SUMS, check_apk, checked_tag, digest, package, records, version

BUILD = "2026-12-03"
NOTE = {"upstream": "ff-on-anything/xi-on-anything", "revision": "6" * 40, "app": "com.xiforever.game",
        "version": "v0.5.8", "version_code": 5008, "game_build": BUILD, "hub": "10.0.0.1:54100"}


LIBRARY = bytes(range(256)) * 9000                # stands in for the stripped libmain.so with the game in it


def stand_in(path, leave_out=(), extra=(), signed=True):
    entries = {"AndroidManifest.xml": b"manifest", "classes.dex": b"dex", "resources.arsc": b"resources",
               "lib/arm64-v8a/libmain.so": LIBRARY, "lib/arm64-v8a/libSDL3.so": b"sdl", "assets/ffxi.reg": b"reg",
               "assets/licenses/XI-on-Anything.txt": b"MIT",
               "assets/licenses/XI-Forever-Offline.txt": b"GPL", "assets/licenses/SDL3-3.4.16.txt": b"zlib",
               "assets/licenses/glslang-16.5.0.txt": b"BSD", "res/mipmap-xxxhdpi-v4/ic_launcher.png": b"png"}
    entries.update({"assets/" + name: b"look" for name in LOOK})
    for name in leave_out:
        del entries[name]
    entries.update({name: b"extra" for name in extra})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as apk:
        for name, data in entries.items():
            apk.writestr(name, data)
        if signed:
            apk.comment = b"APK Sig Block 42"       # where a real signing block's magic would be found
    return path


def fixture(root, note=NOTE, split=False, **how):
    """A client checkout after a build, as far as the packager reads it. Returns the checkout."""
    client = root / "client"
    (client / "generated").mkdir(parents=True, exist_ok=True)
    (client / "build/android").mkdir(parents=True, exist_ok=True)
    (client / "xifo-overlay.json").write_text(json.dumps(note))
    (client / "generated/build.json").write_text(json.dumps({"build": BUILD, "game": "/tmp/dlls"}))
    made = {"schema": 1, "minimum_api": 29, "native_tls": True, "libmain_sha256": "1" * 64}
    if split:
        made["split_game"] = True
        how = dict(how, extra=list(how.get("extra", ())) + ["lib/arm64-v8a/libgame_2026_12_03.so"])
    (client / "build/android/build-config.json").write_text(json.dumps(made))
    (client / "build/android/package.json").write_text("built\n" + json.dumps(
        {"apk": "x", "unstripped_lib_sha256": "1" * 64, "packed_lib_sha256": digest(LIBRARY)}) + "\n")
    stand_in(client / "build/android/xi-native-test.apk", **how)
    return client


class PackageTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_release_files(self):
        client = fixture(self.root)
        apk = client / "build/android/xi-native-test.apk"
        info = package(client, "Owner/repo", "a" * 40, self.root / "android-out")
        files = self.root / "android-out"
        self.assertEqual(json.loads((files / f"{PREFIX}.json").read_bytes()), info)
        versioned = files / f"{PREFIX}-v0.5.8.apk"
        self.assertEqual(info["file"], versioned.name)
        self.assertEqual(versioned.read_bytes(), apk.read_bytes())
        self.assertEqual(versioned.read_bytes(), (files / f"{PREFIX}.apk").read_bytes())
        self.assertEqual(info["sha256"], digest(versioned.read_bytes()))
        self.assertEqual((info["platform"], info["product"], info["hardware_test"], info["hub_only"]),
                         ("android", "game", True, True))
        self.assertEqual((info["app_id"], info["version_code"], info["game_build"], info["upstream_commit"]),
                         ("com.xiforever.game", 5008, BUILD, "6" * 40))
        self.assertEqual(sorted(p.name for p in files.iterdir()),
                         sorted([versioned.name, f"{PREFIX}.apk", f"{PREFIX}.json", SUMS]))
        sums = (files / SUMS).read_text().splitlines()
        self.assertEqual(len(sums), 3)
        for line in sums:
            expected, name = line.split("  ")
            self.assertEqual(expected, digest((files / name).read_bytes()))
        with self.assertRaises(FileExistsError):          # never mixed with an earlier run's files
            package(client, "Owner/repo", "a" * 40, self.root / "android-out")

    def test_review_build(self):
        client = fixture(self.root, dict(NOTE, version="test-41", version_code=1))
        info = package(client, "Owner/repo", "b" * 40, self.root / "out")
        self.assertEqual((info["tag"], info["file"]), ("test-41", f"{PREFIX}-test-41.apk"))

    def test_game_in_its_own_library(self):
        client = fixture(self.root, split=True)
        self.assertEqual(records(client)[1], None)
        info = package(client, "Owner/repo", "b" * 40, self.root / "out")
        self.assertEqual(info["game_build"], BUILD)

    def test_build_records_must_agree(self):
        client = fixture(self.root)
        self.assertEqual(records(client)[1], digest(LIBRARY))
        changes = {"generated/build.json": {"build": "2026-11-02"},
                   "build/android/build-config.json": {"schema": 1, "minimum_api": 28, "native_tls": False,
                                                       "libmain_sha256": "1" * 64},
                   "build/android/package.json": {"unstripped_lib_sha256": "2" * 64,
                                                  "packed_lib_sha256": digest(LIBRARY)}}
        for name, content in changes.items():
            with self.subTest(name=name):
                before = (client / name).read_text()
                (client / name).write_text(json.dumps(content))
                with self.assertRaises(ValueError):
                    package(client, "Owner/repo", "a" * 40, self.root / "out")
                (client / name).write_text(before)
        # another library than the one the build made: for one, the game left out
        (client / "build/android/package.json").write_text(json.dumps(
            {"unstripped_lib_sha256": "1" * 64, "packed_lib_sha256": "3" * 64}))
        with self.assertRaises(ValueError):
            package(client, "Owner/repo", "a" * 40, self.root / "out")
        self.assertFalse((self.root / "out").exists())

    def test_refuses_an_app_that_is_not_whole(self):
        cases = [dict(signed=False), dict(leave_out=["lib/arm64-v8a/libmain.so"]),
                 dict(leave_out=["classes.dex"]), dict(leave_out=["assets/licenses/XI-on-Anything.txt"]),
                 dict(leave_out=["assets/licenses/SDL3-3.4.16.txt"]), dict(leave_out=["assets/licenses/glslang-16.5.0.txt"]),
                 dict(leave_out=["assets/xifo/hub_banner.jpg"]), dict(leave_out=["assets/xifo/fonts/Selawik.ttf"]),
                 dict(leave_out=["assets/xifo/backdrop_tall.png"]), dict(leave_out=["assets/xifo/modes/era_plus.png"]),
                 dict(leave_out=["assets/licenses/Cinzel-font.txt"]),
                 dict(extra=["lib/arm64-v8a/libgame_2026_11_02.so"]), dict(extra=["lib/x86_64/libmain.so"]),
                 dict(extra=["assets/ROM/0/0.DAT"]), dict(extra=["assets/FFXiMain.dll"]),
                 dict(extra=["assets/xifo-release.jks"]), dict(extra=["assets/other.reg"])]
        for number, how in enumerate(cases):
            with self.subTest(how=how):
                with self.assertRaises(ValueError):
                    check_apk(stand_in(self.root / f"bad-{number}.apk", **how), BUILD, digest(LIBRARY))
        check_apk(stand_in(self.root / "good.apk"), BUILD, digest(LIBRARY))
        with self.assertRaises(ValueError):                 # no record that the library has the game in it
            check_apk(stand_in(self.root / "unknown.apk"), BUILD)
        with self.assertRaises(ValueError):                 # the game for another build than the note names
            check_apk(stand_in(self.root / "other.apk", extra=["lib/arm64-v8a/libgame_2026_12_03.so"]), "2026-11-02")
        (self.root / "small.apk").write_bytes(b"PK")
        with self.assertRaises(ValueError):
            check_apk(self.root / "small.apk", BUILD)

    def test_the_look_is_the_overlays(self):
        """The list checked here is the list the overlay packs (android/game/apply.py), name for name."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("xifo_apply", Path(__file__).resolve().parents[1] / "game/apply.py")
        overlay = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(overlay)
        self.assertEqual(sorted(LOOK), sorted(overlay.LOOK))
        for name in LOOK:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    check_apk(stand_in(self.root / "lost.apk", leave_out=["assets/" + name]), BUILD, digest(LIBRARY))

    def test_refuses_a_wrong_source(self):
        client = fixture(self.root)
        for repository, commit in (("Owner", "a" * 40), ("Owner/repo", "a" * 39), ("Owner/repo", "A" * 40)):
            with self.assertRaises(ValueError):
                package(client, repository, commit, self.root / "out")
        for change in (dict(app="com.other.app"), dict(game_build="december"), dict(revision="main"),
                       dict(version="latest"), dict(version_code="5008")):
            changed = fixture(self.root, dict(NOTE, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                package(changed, "Owner/repo", "a" * 40, self.root / "out")
        self.assertFalse((self.root / "out").exists())

    def test_versions(self):
        self.assertEqual(version("v0.5.8", ""), "v0.5.8")
        self.assertEqual(version("v1.2.3-rc.1", "7"), "v1.2.3-rc.1")
        self.assertEqual(version("", "41"), "test-41")
        for tag, run in (("0.5.8", ""), ("v0.5", ""), ("v0.5.8 ", ""), ("", ""), ("", "x"), ("v" + "1" * 30 + ".0.0", "")):
            with self.assertRaises(ValueError):
                version(tag, run)
        self.assertEqual(checked_tag("v10.20.30"), "v10.20.30")


if __name__ == "__main__":
    unittest.main()
