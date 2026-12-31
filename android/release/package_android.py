"""Name, check and describe one built Android app for a release.

  python3 android/release/package_android.py version [--tag v1.2.3] [--run 41]
  python3 android/release/package_android.py package --client <the built XI on Anything checkout>
        --repository Owner/repo --commit <40 hex> [--out android-out]

version prints the build's name: the release tag, checked, or test-<run> for a review build.
package takes the app the client's packager made (build/android/xi-native-test.apk), checks the build's own
records (the overlay's note, the game build that was translated, the library's fingerprint) and looks inside the
signed APK (the app's pages and what they are drawn with, its add-ons as they were packed, My world on this
phone, the game, the licenses, a signature, and no game data), then writes into --out:
  XIFO-Hub-Android-<name>.apk   the app
  XIFO-Hub-Android.apk          the same bytes under a fixed name
  XIFO-Hub-Android.json         what it is and where it came from
  SHA256SUMS-Android.txt        the three files' SHA-256
"""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

PREFIX = "XIFO-Hub-Android"
SUMS = "SHA256SUMS-Android.txt"
APP_ID = "com.xiforever.game"
# What the Hub pages are drawn with (android/game/apply.py LOOK): an app without one of these still runs,
# in the phone's own lettering on a plain backdrop, so a build that lost one is stopped here instead.
LOOK = ("xifo/hub_banner.jpg", "xifo/backdrop.png", "xifo/backdrop_tall.png", "xifo/fonts/Cinzel-Bold.ttf",
        "xifo/fonts/Selawik.ttf", "xifo/fonts/Selawik-Semibold.ttf", "xifo/fonts/Selawik-Bold.ttf",
        "xifo/modes/iron.png", "xifo/modes/steel.png", "xifo/modes/silver.png", "xifo/modes/random.png",
        "xifo/modes/random_perma.png", "xifo/modes/era.png", "xifo/modes/era_plus.png",
        "licenses/Cinzel-font.txt", "licenses/Selawik-font.txt")
# XI: Forever Offline's own add-ons that start with the game (android/game/apply.py ADDONS_ON): an app without
# them still runs, with nothing in its Add-ons page, so a build that lost one is stopped here too.
ADDONS_START = ("Gambits", "servermenu", "XITrove", "squadpass", "hcicons")
ADDONS = "assets/xifo/addons/"
# My world on this phone (android/game/xifoserver.py: UnNamedKiller's XIFO Server pages in the app): the setup
# script the pages hand to Termux, the fonts' notice they show, their pictures, and the classes themselves. An
# app without them still opens, and its row on the Hub page says the build has no such pages: so a build that
# lost them is stopped here.
WORLD_ASSETS = ("xifo-phone-setup.sh", "fonts/FONTS-LICENSE.txt")
WORLD_PICTURES = ("drawable-nodpi/bg_dark_fantasy.png", "drawable-nodpi/bg_frutiger_aero.jpg",
                  "drawable-nodpi/bg_online_2003.jpg", "drawable-nodpi/bg_vanadiel_2006.jpg",
                  "drawable-mdpi/ic_stat_xifo.png", "drawable-hdpi/ic_stat_xifo.png",
                  "drawable-xhdpi/ic_stat_xifo.png", "drawable-xxhdpi/ic_stat_xifo.png",
                  "drawable-xxxhdpi/ic_stat_xifo.png")
WORLD_CLASSES = ("com.xifo.servercontrol.MainActivity", "com.xifo.servercontrol.PlayHere",
                 "com.xifo.servercontrol.UpdateJob", "com.xifo.servercontrol.UpdateReceiver",
                 "com.xifo.servercontrol.ApkProvider", "com.xifo.servercontrol.PauseTermux", "com.xiforever.game.LocalWorld")
WORLD_PAGES = "com.xifo.servercontrol.MainActivity"
GAMEPLAY_SERVICE = "com.xiforever.game.ClientForegroundService"
GAMEPLAY_CLASSES = ("com.xiforever.game.GameSession", "com.xiforever.game.OfflinePause",
                    "com.xiforever.game.PauseChannel", "com.xiforever.game.PauseState", GAMEPLAY_SERVICE)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_tag(tag):
    require(isinstance(tag, str) and len(tag) <= 28 and
            re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", tag), "Expected a version like v1.2.3")
    return tag


def version(tag, run):
    """A release tag, or the name of a review build."""
    if tag:
        return checked_tag(tag)
    require(re.fullmatch(r"[0-9]{1,9}", str(run or "")), "A review build needs its run number")
    return f"test-{run}"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_addons(apk, names):
    """The add-ons in the APK, against the list of them the app reads (index.json): every listed file is there
    and is the file that was packed, nothing else sits beside them, the ones that start with the game are the
    expected ones, and nothing of Ashita's own is carried (the app downloads that from Ashita's page)."""
    require(ADDONS + "index.json" in names, f"The APK has no {ADDONS}index.json")
    try:
        listed = json.loads(apk.read(ADDONS + "index.json").decode("utf-8"))
        rows = listed["addons"]
        require(listed["format"] == 1 and isinstance(rows, list), "The APK's list of add-ons is not in order")
        expected, starting = {ADDONS + "index.json"}, []
        for row in rows:
            name, files = row["name"], row["files"]
            require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,63}", name) and name.lower() != "libs"
                    and isinstance(files, list) and files, "The APK's list of add-ons is not in order")
            require(any(f["path"].lower() == name.lower() + ".lua" for f in files), f"The add-on {name} has no main file")
            if row.get("start") is True:
                starting.append(name)
            for entry in files:
                inside = ADDONS + name + "/" + entry["path"]
                require(inside in names and inside not in expected, f"The APK has no {inside}")
                data = apk.read(inside)
                require(len(data) == entry["size"] and digest(data) == entry["sha256"],
                        f"{inside} is not the file that was packed")
                expected.add(inside)
    except (KeyError, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("The APK's list of add-ons is not in order")
    require(tuple(starting) == ADDONS_START, "The add-ons that start with the game are not the expected ones")
    extra = sorted(n for n in names if n.startswith(ADDONS) and n not in expected)
    require(not extra, f"{extra[0] if extra else ''} is in the APK and not in its list of add-ons")
    require(not any(n.lower().startswith(ADDONS + "libs/") or "/addons/libs/" in n.lower() for n in names),
            "Ashita's libraries do not belong in the app")


def check_world(apk, names):
    """My world on this phone is in the app, whole: what its pages need at hand, and the pages themselves."""
    for name in WORLD_ASSETS:
        require("assets/" + name in names and apk.getinfo("assets/" + name).file_size > 0,
                f"The APK has no assets/{name}")
    script = apk.read("assets/" + WORLD_ASSETS[0])
    # the script this app's pages expect: its own tools number, and the choice of released versions
    require(script.startswith(b"#!/usr/bin/env bash\n") and re.search(rb"\nXIFO_TOOLS_VERSION=[0-9]{3,6} ", script)
            and b"\nfirst_defaults() {\n" in script and b"\n    update-channel)\n" in script,
            "The phone setup script in the APK is not the one this app's pages expect")
    for picture in WORLD_PICTURES:
        folder, name = picture.split("/")
        # (the packager names a folder for the oldest Android that reads it: drawable-nodpi-v4)
        found = [n for n in names if re.fullmatch(rf"res/{re.escape(folder)}(-v[0-9]+)?/{re.escape(name)}", n)]
        require(len(found) == 1 and apk.getinfo(found[0]).file_size > 0, f"The APK has no res/{picture}")

def check_components(apk, names):
    code = b"".join(apk.read(n) for n in sorted(names) if re.fullmatch(r"classes[0-9]*\.dex", n))
    for name in WORLD_CLASSES + GAMEPLAY_CLASSES:
        require(b"L" + name.replace(".", "/").encode() + b";" in code, f"The APK has no class {name}")
    manifest = apk.read("AndroidManifest.xml")           # compiled: its words are there as UTF-16 or UTF-8
    for name in (WORLD_PAGES, GAMEPLAY_SERVICE):
        require(name.encode("utf-16-le") in manifest or name.encode() in manifest,
                f"The APK's manifest does not name {name}")


def check_apk(path, build, library_sha256=None):
    """What the APK holds, checked. The game is either inside libmain.so (then library_sha256, from the
    build's own record, must be that library's) or beside it as libgame_<build>.so. Returns its file names."""
    data_size = Path(path).stat().st_size
    require(2 * 1024**2 <= data_size <= 600 * 1024**2, "Unexpected APK size")
    with zipfile.ZipFile(path) as apk:
        require(apk.testzip() is None, "Damaged APK")
        names = apk.namelist()
        require(len(names) == len(set(names)), "A file is in the APK twice")
        for needed in ("AndroidManifest.xml", "classes.dex", "resources.arsc", "lib/arm64-v8a/libmain.so",
                       "lib/arm64-v8a/libSDL3.so", "assets/ffxi.reg", "assets/licenses/XI-on-Anything.txt",
                       "assets/licenses/XI-Forever-Offline.txt") + tuple("assets/" + name for name in LOOK):
            require(needed in names, f"The APK has no {needed}")
            require(apk.getinfo(needed).file_size > 0, f"{needed} is empty")
        check_addons(apk, names)
        check_world(apk, names)
        check_components(apk, names)
        for built in ("SDL3-", "glslang-"):                # what the build fetched and compiled: its licenses too
            require(any(n.startswith("assets/licenses/" + built) and apk.getinfo(n).file_size > 0 for n in names),
                    f"The APK has no license for {built[:-1]}")
        libraries = sorted(n for n in names if n.startswith("lib/"))
        require(all(n.startswith("lib/arm64-v8a/") and n.endswith(".so") for n in libraries), "Unexpected library")
        games = [n for n in libraries if "/libgame_" in n]
        if games:
            require(games == ["lib/arm64-v8a/libgame_" + build.replace("-", "_") + ".so"],
                    "Expected the game for one build")
        else:
            require(library_sha256 and digest(apk.read("lib/arm64-v8a/libmain.so")) == library_sha256,
                    "The library in the APK is not the one this build made with the game in it")
        # the game's own data never goes into the app: players get it from the game-files release
        for name in names:
            low = name.lower()
            require(not low.endswith((".dat", ".dll", ".exe", ".p12", ".jks", ".keystore", ".pem", ".key")),
                    f"{name} does not belong in the app")
            require(not low.endswith(".reg") or name == "assets/ffxi.reg", f"{name} does not belong in the app")
    with open(path, "rb") as handle:
        handle.seek(max(0, data_size - 4 * 1024**2))
        require(b"APK Sig Block 42" in handle.read(), "The APK is not signed")
    return names


def records(client):
    """(the overlay's note, the packed library's SHA-256 or None) from a built client checkout, cross-checked.

    None means the build keeps the game in a library of its own (libgame_<build>.so), which the APK must hold.
    """
    client = Path(client)
    info = json.loads((client / "xifo-overlay.json").read_text(encoding="utf-8"))
    chosen = json.loads((client / "generated/build.json").read_text(encoding="utf-8"))
    require(chosen.get("build") == info["game_build"], "The game that was translated is not the one the app names")
    made = json.loads((client / "build/android/build-config.json").read_text(encoding="utf-8"))
    require(made.get("minimum_api") == 29 and made.get("native_tls") is True, "Expected a build for Android 10")
    if made.get("split_game"):
        return info, None
    # the packager strips debug info from the library it packs, and says what came out (its last line)
    said = json.loads((client / "build/android/package.json").read_text(encoding="utf-8").strip().splitlines()[-1])
    require(said.get("unstripped_lib_sha256") == made.get("libmain_sha256") and
            re.fullmatch(r"[0-9a-f]{64}", str(said.get("packed_lib_sha256"))), "The packager's record does not match")
    return info, said["packed_lib_sha256"]


def package(client, repository, commit, out):
    require(re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", repository), "Bad repository")
    require(re.fullmatch(r"[0-9a-f]{40}", commit), "Expected full Git commit")
    apk, out = Path(client) / "build/android/xi-native-test.apk", Path(out)
    require(apk.is_file() and not apk.is_symlink(), "Missing APK")
    info, library = records(client)
    name, build = info["version"], info["game_build"]
    require(name.startswith("test-") or checked_tag(name), "Unexpected version")
    require(info["app"] == APP_ID and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", build) and
            re.fullmatch(r"[0-9a-f]{40}", info["revision"]) and isinstance(info["version_code"], int),
            "Unexpected overlay note")
    check_apk(apk, build, library)
    data = apk.read_bytes()
    versioned = f"{PREFIX}-{name}.apk"
    manifest = {"schema": 1, "product": "game", "platform": "android", "tag": name, "hardware_test": True,
                "hub_only": True, "repository": repository, "commit": commit, "file": versioned,
                "sha256": digest(data), "bytes": len(data), "app_id": APP_ID, "version_code": info["version_code"],
                "game_build": build, "minimum_android": 10, "abi": "arm64-v8a",
                "upstream": info["upstream"], "upstream_commit": info["revision"]}
    out.mkdir(parents=True)  # Never mix outputs from different runs.
    (out / versioned).write_bytes(data)
    (out / f"{PREFIX}.apk").write_bytes(data)
    (out / f"{PREFIX}.json").write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    lines = [f"{digest(p.read_bytes())}  {p.name}\n" for p in sorted(out.iterdir())]
    (out / SUMS).write_bytes("".join(lines).encode("ascii"))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("action", choices=["version", "package"])
    parser.add_argument("--tag", default="")
    parser.add_argument("--run", default="")
    parser.add_argument("--client", type=Path)
    parser.add_argument("--repository", default="")
    parser.add_argument("--commit", default="")
    parser.add_argument("--out", type=Path, default=Path("android-out"))
    args = parser.parse_args()
    try:
        if args.action == "version":
            print(version(args.tag, args.run))
        else:
            require(args.client, "package needs --client")
            print(json.dumps(package(args.client, args.repository, args.commit, args.out)))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as problem:
        raise SystemExit(f"Not packaged: {problem}")
