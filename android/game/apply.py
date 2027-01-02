"""Install the XIFO Hub overlay on a clean, pinned XI on Anything checkout.

  python3 android/game/apply.py <checkout> [--check]

The checkout is ff-on-anything/xi-on-anything at REVISION, untouched. The overlay
  - adds the app's own pages (java/), its icon (res/), what the pages are drawn with (LOOK: the fonts, the
    Hub's banner, the mode shields and the backdrop) and the licenses the app shows;
  - adds XI: Forever Offline's own add-ons from the kit's addons-src (ADDONS_ON, ADDONS_OFF) with a list of them;
  - writes Config.java: the Hub's address and key, the app's version, the game build it carries, and where
    Ashita's add-on files come from and what they must add up to (ASHITA);
  - replaces the manifest: the app's own name and id, the Hub page as the entry, the game in its own process;
  - lets the packager take the app's version and assets;
  - makes the game check the server's key when the Hub page asks it to (XIFO_LOGIN_PIN);
  - keeps the window mode chosen in the game (Windowed) for the next start (patches/windowed.patch);
  - respects the Soft Keyboard button chosen in Config > Gamepad at the next mobile start;
  - keeps the touch that wakes the on-screen controls from leaving a mouse button held down;
  - adds My world on this phone: UnNamedKiller's XIFO Server from android/server, whose pages run a whole world
    on the phone, with what ties it to the game in this app (xifoserver.py).
Every changed file is checked against the version this overlay was written for, and every edit must match
exactly once, so a newer client stops here until someone has looked at it. --check does everything but write.

Only public settings go into the app. The Hub's address and key come from the kit's worlds.json, or from the
same variables the New 3DS build uses (FOXI_3DS_HOST and FOXI_3DS_PIN together, FOXI_3DS_PORT,
FOXI_3DS_OLD_HOSTS). XIFO_ANDROID_VERSION names the build (a release tag, or test-N).
"""
import argparse
import base64
import fnmatch
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xifoserver  # noqa: E402

UPSTREAM = "ff-on-anything/xi-on-anything"
REVISION = "600c9d85b3e7a5c07e7c5de888d909f205f2ee1c"  # Release 0.4.31, client 0.2.80
GAME_BUILD = "2026-12-03"  # the December 2026 game, client version 30261204_0
GAMEFILES = "Hurami89/xi-forever-gamefiles"
APP_ID = "com.xiforever.game"
LABEL = "XIFO Hub"
HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1]
MAIN = "platforms/android/app/src/main/"
MANIFEST = MAIN + "AndroidManifest.xml"
ACTIVITY = MAIN + "java/com/rubymatrix/xionanything/GameActivity.java"
STARTER = MAIN + "java/com/rubymatrix/xionanything/BuildActivity.java"
PACKAGER = "tools/build_android_apk.py"
LOGIN = "host/signin/lsb_login.c"
DISPLAY = "host/modern.c"
HOST = "host/host64.c"
REGISTRY = "runtime/portable/winapi/reg.c"
TOUCH = "host/touch.c"
# git blob ids at REVISION
BLOBS = {
    MANIFEST: "ffd33426bec13b72f9a1ab5a4996bedfaf86f46e",
    ACTIVITY: "6a045914e7bd1cb370e69b8c9355c57773c4abd8",
    STARTER: "faa91224b42f13687ae6254ba42b26a27388dd63",
    PACKAGER: "935b1608aa19d7e5f7a44368e22a2df11decca0b",
    LOGIN: "cdbc278c4f342afbff7bbf2d8474ff3a100bd3f4",
    DISPLAY: "bcf58956207a536cdddd676fd84402cb034a7b82",
    HOST: "28a580f90a780d3a8fd5bb78aee560dc6bb89f4c",
    REGISTRY: "2e5e2c69736f4cd9a25a7e00c11adf6ace944aee",
    TOUCH: "a10256ff891de4edc981e776d3a0fa601b695887",
}
JAVA = ("Json.java", "Pin.java", "HubException.java", "HubHttp.java", "HubApi.java", "BackupCode.java",
        "Fetch.java", "GameFiles.java", "Addons.java", "Vault.java", "Look.java", "LocalWorld.java", "Stink.java",
        "HubActivity.java")
# What the Hub pages are drawn with, the XIFO app's Dark Fantasy look: {name in the app's assets: file in the
# kit}. The fonts are the launcher's (SIL Open Font License, shown in the app with the other licenses), the
# shields and the banner are the launcher's own, the backdrop is the XIFO app's moonlit vista (art/).
LOOK = {
    "xifo/hub_banner.jpg": "assets/worlds/hub_banner.jpg",
    "xifo/backdrop.png": "android/game/art/backdrop.png",
    "xifo/backdrop_tall.png": "android/game/art/backdrop_tall.png",
    "xifo/fonts/Cinzel-Bold.ttf": "art-src/fonts/Cinzel-Bold.ttf",
    "xifo/fonts/Selawik.ttf": "art-src/fonts/selawk.ttf",
    "xifo/fonts/Selawik-Semibold.ttf": "art-src/fonts/selawksb.ttf",
    "xifo/fonts/Selawik-Bold.ttf": "art-src/fonts/selawkb.ttf",
    "xifo/modes/iron.png": "assets/ui/hc_icon_iron.png",
    "xifo/modes/steel.png": "assets/ui/hc_icon_steel.png",
    "xifo/modes/silver.png": "assets/ui/hc_icon_silver.png",
    "xifo/modes/random.png": "assets/ui/hc_icon_random.png",
    "xifo/modes/random_perma.png": "assets/ui/hc_icon_random_perma.png",
    "xifo/modes/era.png": "assets/ui/hc_icon_era.png",
    "xifo/modes/era_plus.png": "assets/ui/hc_icon_era_plus.png",
    "licenses/Cinzel-font.txt": "art-src/fonts/OFL-cinzel.txt",
    "licenses/Selawik-font.txt": "art-src/fonts/OFL-selawik.txt",
}
# XI: Forever Offline's own add-ons that go into the app, from the kit's addons-src. The game has an add-on host
# of its own (XI on Anything's docs/addons.md) that runs Ashita v4 Lua add-ons as they are. ADDONS_ON start with
# the game the first time, as the launcher starts them on a PC (launcher_setup.py: START_ADDONS, ONCE_ADDONS,
# hcicons, and XITrove at PLAY); ADDONS_OFF are there for the player to switch on. Left out: the ones that need
# the launcher or a PC program beside the game (autologin, discordpresence, dlss5, followme, vanasync, venture,
# worldmonitor) and journal-era, which changes someone else's add-on. stinkshell needs the launcher too: the app
# does that part itself (Stink.java).
ADDONS_ON = ("Gambits", "servermenu", "XITrove", "squadpass", "hcicons")
ADDONS_OFF = ("squadexp", "squadtrade", "squadpanel", "autobox", "autora", "weather", "craftzilla", "chocobo",
              "stinkshell")
ADDON_SKIP = ("*.before-*", "*.bak")        # as launcher_setup.install_own_addons leaves them out
# Ashita's own libraries and add-ons, which every add-on needs. They are Ashita's (GPL v3): like the launcher on
# a PC, the app downloads them from Ashita's own page and never carries them. ref: the version the launcher
# installs (thirdparty.json), which XI: Forever Offline's add-ons are written against. digest: what the files
# the app takes from that archive add up to (ashita_digest; android/release/check_ashita.py says when it must
# change). bytes: the archive's size, roughly, for a line of progress.
ASHITA = {"origin": "https://codeload.github.com", "repo": "AshitaXI/Ashita-v4beta",
          "ref": "a8074265f9be39474d9a5a65c4994a3170b830cb",
          "digest": "092c827de8bcf7f9af2303aa133c82b0ec2ce00321341a150c7a33838dd8d4bf", "bytes": 10502784}
ASHITA_NOTICES = ("LICENSE.md", "LICENSE - GPLv3.md", "LICENSE - LGPLv3.md")
ICONS = ("mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi")
NOTICES = ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYRIGHT", "license.txt")
MARK = "xifo-overlay.json"


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"Source changed near {old[:50]!r}")
    return s.replace(old, new)


def official_hub(kit):
    """(address, port, pin) of the one official Hub in the kit's worlds.json."""
    worlds = json.loads((kit / "worlds.json").read_text(encoding="utf-8-sig"))["worlds"]
    links = [w["link"] for w in worlds if w.get("official") is True]
    if len(links) != 1 or not links[0].startswith("XIFO2-"):
        raise ValueError("Expected one official Hub in worlds.json")
    raw = links[0][len("XIFO2-"):]
    data = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8"))
    return str(data["a"]), int(data["p"]), str(data["f"])


def version_code(name):
    """A release tag's number for Android, which only takes an update with the same or a higher one.
    v0.5.8 is 5008. Any other name is 1 (settings gives a test build the newest release's number)."""
    found = re.fullmatch(r"v([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})(?:-[0-9A-Za-z.-]+)?", name)
    if not found:
        return 1
    major, minor, patch = (int(n) for n in found.groups())
    return major * 1_000_000 + minor * 1_000 + patch


def test_code(kit):
    """The number for a test build: the newest release's in the kit's patch notes. So it goes over the app a player
    has from that release, that release goes back over it, and the next release goes over both."""
    try:
        notes = (Path(kit) / "PATCH-NOTES.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return 1
    return max([version_code(v) for v in re.findall(r"(?m)^## (v[0-9]+\.[0-9]+\.[0-9]+)\b", notes)] or [1])


def settings(env, kit=KIT):
    """The public settings that go into the app, checked."""
    host, pin = env.get("FOXI_3DS_HOST") or "", env.get("FOXI_3DS_PIN") or ""
    if bool(host) != bool(pin):
        raise ValueError("Override FOXI_3DS_HOST and FOXI_3DS_PIN together")
    port = int(env.get("FOXI_3DS_PORT") or 54100)
    if not host:
        host, port, pin = official_hub(kit)
    host = str(ipaddress.IPv4Address(host))
    old = [str(ipaddress.IPv4Address(h)) for h in (env.get("FOXI_3DS_OLD_HOSTS") or "").split()]
    name = env.get("XIFO_ANDROID_VERSION") or "dev"
    if not 1 <= port <= 65535 or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", pin):
        raise ValueError("Expected a port and unpadded SHA256 SPKI pin")
    raw = base64.b64decode(pin[7:] + "=", validate=True)
    if len(raw) != 32 or base64.b64encode(raw).decode()[:-1] != pin[7:]:
        raise ValueError("Invalid public key pin")
    if not re.fullmatch(r"[A-Za-z0-9._+-]{1,28}", name):
        raise ValueError("Invalid version")
    ashita = dict(ASHITA)
    if not (ashita["origin"].startswith("https://") and re.fullmatch(r"[A-Za-z0-9._-]{1,64}/[A-Za-z0-9._-]{1,64}",
                                                                      ashita["repo"])
            and re.fullmatch(r"[0-9a-f]{40}", ashita["ref"]) and re.fullmatch(r"[0-9a-f]{64}", ashita["digest"])
            and isinstance(ashita["bytes"], int) and 0 < ashita["bytes"] < 64 * 1024**2):
        raise ValueError("Expected Ashita's archive by its commit, with what its files add up to")
    return {"host": host, "port": port, "pin": pin, "old": old, "version": name, "code": max(version_code(name), 1 if name.startswith("v") else test_code(kit)),
            "build": GAME_BUILD, "gamefiles": GAMEFILES, "origin": "https://github.com", "ashita": ashita}


def config(cfg):
    old = ", ".join(f'"{h}"' for h in cfg["old"])
    return f'''package com.xiforever.game;

/* Written by android/game/apply.py. Public settings only. */
final class Config {{
    static final String HUB_HOST = "{cfg["host"]}";
    static final int HUB_PORT = {cfg["port"]};
    static final String HUB_PIN = "{cfg["pin"]}";
    /* addresses the same Hub had before, so phones linked there still open */
    static final String[] OLD_HOSTS = {{{old}}};
    static final String VERSION = "{cfg["version"]}";
    /* the game build this app carries, translated: the game's files on the phone must be the same build */
    static final String GAME_BUILD = "{cfg["build"]}";
    /* where the game's files come from: the project's own release of them */
    static final String GAMEFILES_ORIGIN = "{cfg["origin"]}";
    static final String GAMEFILES_REPO = "{cfg["gamefiles"]}";
    /* Ashita's own libraries and add-ons: downloaded from Ashita's page, used only when they add up to this */
    static final String ASHITA_ORIGIN = "{cfg["ashita"]["origin"]}";
    static final String ASHITA_REPO = "{cfg["ashita"]["repo"]}";
    static final String ASHITA_REF = "{cfg["ashita"]["ref"]}";
    static final String ASHITA_DIGEST = "{cfg["ashita"]["digest"]}";
    static final long ASHITA_BYTES = {cfg["ashita"]["bytes"]}L;

    private Config() {{
    }}
}}
'''


CHANGES = "keyboard|keyboardHidden|orientation|screenSize|smallestScreenSize|screenLayout|uiMode|navigation|density|fontScale"


def manifest(original):
    """The app's own manifest. The parts the game needs are upstream's, checked to still be there."""
    for needed in ('android:minSdkVersion="28" android:targetSdkVersion="35"', 'android.hardware.vulkan.level',
                   'android.permission.MANAGE_EXTERNAL_STORAGE', 'android:extractNativeLibs="true"',
                   'android:windowSoftInputMode="adjustPan|stateAlwaysHidden"', f'android:configChanges="{CHANGES}"'):
        if needed not in original:
            raise ValueError(f"Manifest changed near {needed[:40]!r}")
    return f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{APP_ID}"
    android:versionCode="1"
    android:versionName="0.1-local">
    <uses-sdk android:minSdkVersion="28" android:targetSdkVersion="35" />
    <uses-permission android:name="android.permission.INTERNET" />
    <!-- to warn before the game's files come down over mobile data -->
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <!-- a copy of the game the player put on the phone's storage (game-dir.txt), read with plain paths:
         All files access on Android 11+, the storage permissions before it -->
    <uses-permission android:name="android.permission.MANAGE_EXTERNAL_STORAGE" />
    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE" android:maxSdkVersion="32" />
    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE" android:maxSdkVersion="29" />
{xifoserver.manifest_permissions()}    <uses-feature android:name="android.hardware.vulkan.level" android:version="1" android:required="true" />
    <application
        android:label="{LABEL}"
        android:icon="@mipmap/ic_launcher"
        android:allowBackup="false"
        android:requestLegacyExternalStorage="true"
        android:extractNativeLibs="true"
        android:theme="@android:style/Theme.NoTitleBar.Fullscreen">
        <!-- the entry: the Hub's pages and the game's files -->
        <activity
            android:name="com.xiforever.game.HubActivity"
            android:exported="true"
            android:theme="@android:style/Theme.Material.NoActionBar"
            android:configChanges="{CHANGES}"
            android:windowSoftInputMode="adjustResize">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
        <!-- the game, in a process of its own: when it ends, the Hub page is as it was -->
        <activity
            android:name="com.rubymatrix.xionanything.BuildActivity"
            android:process=":game"
            android:exported="false"
            android:screenOrientation="landscape"
            android:configChanges="{CHANGES}" />
        <activity
            android:name="com.rubymatrix.xionanything.GameActivity"
            android:process=":game"
            android:exported="false"
            android:screenOrientation="landscape"
            android:configChanges="{CHANGES}"
            android:launchMode="singleTask"
            android:windowSoftInputMode="adjustPan|stateAlwaysHidden" />
{xifoserver.manifest_application()}    </application>
</manifest>
'''


def activity(s):
    """The one line a player sees that names the app, and Stinkshell's way to the internet (Stink.java) beside the
    game in its own process. The Hub page hands the game its sign-in with these names."""
    for needed in ('public static final String EXTRA_BUILD = "com.rubymatrix.xionanything.BUILD";',
                   'public static final String EXTRA_ARGS = "com.rubymatrix.xionanything.ARGS";',
                   'public static final String EXTRA_ENV = "com.rubymatrix.xionanything.ENV";',
                   'android.system.Os.setenv(pair.substring(0, eq), pair.substring(eq + 1), true);',
                   'File base = getExternalFilesDir(null);', 'File game = new File(base, "FINAL FANTASY XI");',
                   'File note = new File(base, "game-dir.txt");', 'File plan = new File(base, "run.args");',
                   'new File(data, "USER").getPath(), "--aspect", "off"));'):
        if needed not in s:
            raise ValueError(f"Game activity changed near {needed[:44]!r}")
    s = replace(s, "        super.onCreate(savedInstanceState);\n",
                "        super.onCreate(savedInstanceState);\n"
                "        // XIFO: carries the stinkshell add-on's lines to the chat room and back while the game runs\n"
                "        com.xiforever.game.Stink.begin(new File(getExternalFilesDir(null), \"data/ashita\"),\n"
                "                new File(getFilesDir(), \"stinkshell.key\"), getIntent().getStringArrayExtra(EXTRA_ARGS));\n")
    s = replace(s, "        super.onDestroy();\n        if (isFinishing())\n",
                "        super.onDestroy();\n        com.xiforever.game.Stink.end();\n        if (isFinishing())\n")
    return replace(s, 'Toast.makeText(GameActivity.this, "Allow All files access so XI on Anything can read',
                   f'Toast.makeText(GameActivity.this, "Allow All files access so {LABEL} can read')


def starter(s):
    """Only checked: the Hub page starts the game through it, with these extras."""
    for needed in ("public class BuildActivity extends Activity",
                   "startActivity(new Intent(this, GameActivity.class).putExtras(getIntent()));"):
        if needed not in s:
            raise ValueError(f"Starter changed near {needed[:40]!r}")
    return s


def packager(s, cfg):
    """The app's own version, and its assets beside the base registry."""
    s = replace(s, "    return (int(digits) if digits.isdigit() else 1), info['version']\n",
                f"    return {cfg['code']}, {cfg['version']!r}  # XIFO: the kit's release, not the game build\n")
    s = replace(s, "            shutil.copyfile(ROOT / 'assets' / 'ffxi.reg', assets / 'ffxi.reg')\n",
                "            shutil.copyfile(ROOT / 'assets' / 'ffxi.reg', assets / 'ffxi.reg')\n"
                "        # XIFO: the Hub page's pictures and the licenses it shows, then the licenses of\n"
                "        # what android_deps.py built (SDL, glslang and what glslang brings)\n"
                "        if (ROOT / 'platforms/android/app/src/main/assets').is_dir():\n"
                "            shutil.copytree(ROOT / 'platforms/android/app/src/main/assets', assets,\n"
                "                            dirs_exist_ok=True)\n"
                "        (assets / 'licenses').mkdir(exist_ok=True)\n"
                "        for pattern in ('*/LICENSE*', '*/External/*/LICENSE*', '*/External/*/external/*/LICENSE*'):\n"
                "            for found in sorted(CACHE.glob(pattern)):\n"
                "                if found.is_file():\n"
                "                    label = '-'.join(found.relative_to(CACHE).parts[:-1])\n"
                "                    shutil.copyfile(found, assets / 'licenses' / (label + '.txt'))\n")
    return s


def look(kit=KIT):
    """{name in the app's assets: file} of what the Hub pages are drawn with. Each must be there and be what
    its name says: a build without one would still run, with the phone's own lettering on a plain backdrop,
    and nobody would be told."""
    kinds = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".ttf": b"\x00\x01\x00\x00"}
    out = {}
    for name, rel in LOOK.items():
        path = Path(kit) / rel
        if not path.is_file():
            raise ValueError(f"Expected {rel} in the kit")
        start = kinds.get(path.suffix)
        with open(path, "rb") as handle:
            head = handle.read(8)
        if (start and not head.startswith(start)) or not head:
            raise ValueError(f"{rel} is not a {path.suffix[1:]} file")
        out[name] = path
    return out


def safe_path(rel):
    """A path that is safe to write under a folder on any phone or PC (Addons.java: safe)."""
    if not rel or len(rel) > 512 or rel.startswith("/") or "\\" in rel or ":" in rel:
        return False
    if any(ord(c) < 0x20 or ord(c) > 0x7e for c in rel):
        return False
    return all(part and not part.startswith(".") and not part.endswith((" ", ".")) for part in rel.split("/"))


def addons(kit=KIT):
    """{name in the app's assets: bytes} of the add-ons the app carries, and the list of them (index.json) that
    the app reads: each add-on, whether it starts with the game the first time, and its files with their sizes
    and SHA-256, so the app can tell that what it unpacks on the phone is what was packed."""
    out, rows, seen = {}, [], set()
    for start, names in ((True, ADDONS_ON), (False, ADDONS_OFF)):
        for name in names:
            folder = Path(kit) / "addons-src" / name
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,63}", name) or name.lower() in seen or name.lower() == "libs":
                raise ValueError(f"{name} cannot be an add-on's name in the app")
            seen.add(name.lower())
            files = []
            for path in sorted(p for p in folder.rglob("*") if p.is_file()):
                rel = path.relative_to(folder).as_posix()
                if any(part.startswith(".") for part in rel.split("/")) or \
                        any(fnmatch.fnmatch(path.name, pattern) for pattern in ADDON_SKIP):
                    continue
                if not safe_path(rel) or rel.lower().endswith((".dll", ".exe")) or path.is_symlink():
                    raise ValueError(f"addons-src/{name}/{rel} cannot go into the app")
                data = path.read_bytes()
                files.append({"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
                out[f"xifo/addons/{name}/{rel}"] = data
            if not any(f["path"].lower() == name.lower() + ".lua" for f in files):
                raise ValueError(f"Expected addons-src/{name}/{name}.lua in the kit")
            if len({f["path"].lower() for f in files}) != len(files):
                raise ValueError(f"addons-src/{name} holds two files whose names differ only in their capitals")
            rows.append({"name": name, "start": start, "files": files})
    out["xifo/addons/index.json"] = (json.dumps({"format": 1, "addons": rows}, indent=1) + "\n").encode("utf-8")
    return out


def ashita_takes(rel):
    """Whether the app takes this file of Ashita's archive (Addons.java: taken): its add-ons and libraries, its
    settings files and its licenses. Nothing made for Windows alone, and nothing hidden."""
    if rel.lower().endswith((".dll", ".exe")) or any(part.startswith(".") for part in rel.split("/")):
        return False
    return rel.startswith(("addons/", "config/")) or rel in ASHITA_NOTICES


def ashita_digest(archive):
    """(what the files the app takes from Ashita's archive add up to, how many they are), as the app works it
    out on the phone (Addons.java: total): one SHA-256 over "path<tab>its SHA-256<newline>" in the paths'
    order. It does not change when GitHub packs the same files into the archive another way."""
    sums = {}
    with zipfile.ZipFile(archive) as packed:
        # Windows may replace backslashes while reading a ZIP. Reject names
        # the phone would see differently, before choosing the included files.
        if any(info.orig_filename != info.filename for info in packed.infolist()):
            raise ValueError("Unexpected path in Ashita's archive")
        names = [info.filename for info in packed.infolist()]
        if not names or len(names) > 4000 or len({name.split("/", 1)[0] for name in names}) != 1 or \
                any("/" not in name for name in names):
            raise ValueError("Expected an archive of one folder")
        for info in packed.infolist():
            rel = info.filename.split("/", 1)[1]
            if info.is_dir() or not rel or not ashita_takes(rel):
                continue
            if not safe_path(rel) or rel in sums or info.file_size > 16 * 1024**2:
                raise ValueError(f"{rel} in Ashita's archive is not a file the app can take")
            sums[rel] = hashlib.sha256(packed.read(info)).hexdigest()
    if not sums:
        raise ValueError("Ashita's archive holds nothing the app takes")
    lines = "".join(f"{rel}\t{sums[rel]}\n" for rel in sorted(sums))
    return hashlib.sha256(lines.encode("ascii")).hexdigest(), len(sums)


def notices(root):
    """{name in the app: file} of the licenses that travel with the app."""
    out = {"XI-on-Anything.txt": root / "LICENSE", "XI-Forever-Offline.txt": KIT / "LICENSE"}
    for folder in sorted((root / "third_party").iterdir()):
        for name in NOTICES:
            if (folder / name).is_file():
                out[folder.name + ".txt"] = folder / name
                break
    for needed in ("XI-on-Anything.txt", "XI-Forever-Offline.txt", "mbedtls.txt", "luajit.txt", "imgui.txt"):
        if needed not in out or not out[needed].is_file():
            raise ValueError(f"Expected a license for {needed[:-4]}")
    return out


PIN_CHECK = '''/*
 * XIFO_LOGIN_PIN: 64 hex digits, the SHA-256 of a server's public key (its
 * SubjectPublicKeyInfo, as in its certificate). When it is set, every TLS
 * link made here must show that key: the sign-in, the data connection and
 * the lobby view. The Hub page sets it to the Hub's key. Other worlds leave
 * it unset and are not checked, as before.
 */
static int xifo_pin_ok(const mbedtls_ssl_context *ssl)
{
	const char *want = getenv("XIFO_LOGIN_PIN");
	const mbedtls_x509_crt *peer;
	unsigned char pin[32], hash[32];
	size_t length = 0;

	if (!want || !*want)
		return 1;
	if (strlen(want) != 64)
		return 0;
	for (int i = 0; i < 64; i++) {
		char c = want[i];
		int v = c >= '0' && c <= '9' ? c - '0' :
			c >= 'a' && c <= 'f' ? c - 'a' + 10 :
					       -1;

		if (v < 0)
			return 0;
		pin[i / 2] = (unsigned char)(i % 2 ? pin[i / 2] | v : v << 4);
	}
	peer = mbedtls_ssl_get_peer_cert(ssl);
	if (!peer || !peer->pk_raw.p || !peer->pk_raw.len ||
	    psa_hash_compute(PSA_ALG_SHA_256, peer->pk_raw.p, peer->pk_raw.len,
			     hash, sizeof hash, &length) != PSA_SUCCESS ||
	    length != sizeof hash)
		return 0;
	return !memcmp(hash, pin, sizeof hash);
}

'''


def login(s):
    """No credential is written before the key is checked: the check is the last step of the handshake."""
    opener = "static int mb_open(TlsConn *t, uint32_t server, uint16_t port, char *err,\n\t\t   size_t errn)\n{\n"
    s = replace(s, opener, PIN_CHECK + opener)
    done = "\ttls_unlock();\n\tt->ready = 1;\n\treturn 1;\nfail:"
    s = replace(s, done, '''	if (!xifo_pin_ok(&t->ssl)) {
		snprintf(err, errn,
			 "this is not The Hub's server key: look for a newer app");
		goto fail;
	}
''' + done)
    lobby = "\tint lobby_tls = version[0] >= 3;\n"
    s = replace(s, lobby, lobby + '''	if (!lobby_tls && getenv("XIFO_LOGIN_PIN") && *getenv("XIFO_LOGIN_PIN")) {
		snprintf(err, errn, "The Hub needs the TLS lobby (loader 3)");
		return 0;
	}
''')
    return s


def patched(s, diff):
    """s with a unified diff put in. Every line the diff names must stand exactly where it says."""
    lines, out, at = s.splitlines(True), [], 0
    hunks = re.split(r"^@@ -([0-9]+)(?:,[0-9]+)? \+[0-9]+(?:,[0-9]+)? @@.*\n", diff, flags=re.M)[1:]
    if not hunks:
        raise ValueError("Expected changes in the patch")
    for start, body in zip(hunks[::2], hunks[1::2]):
        if int(start) - 1 < at:
            raise ValueError("The patch's parts are out of order")
        out += lines[at:int(start) - 1]
        at = int(start) - 1
        for line in body.splitlines(True):
            if line[0] == "+":
                out.append(line[1:])
                continue
            if line[0] not in " -" or lines[at:at + 1] != [line[1:]]:
                raise ValueError(f"Source changed near line {at + 1}")
            if line[0] == " ":
                out.append(line[1:])
            at += 1
    return "".join(out + lines[at:])


def zone_keyboard(s):
    """A button edit opts in. The game's zone keyboard has a separate Config switch."""
    s = replace(s, '"The game\'s on-screen keyboard, to type with the pad."',
                '"No controller? Tap to cycle free buttons and None. Left/right can reassign a button."')
    # The touch window and the in-game page have separate record handlers.
    # Without a physical controller there is no button event to wait for.
    marker = "static List *list_of(const char *key)"
    s = replace(s, marker, """
#ifdef FFXI_MOBILE
static void xifo_touch_keyboard(void)
{
	int map[PAD_FUNCS];
	pad_read(map);
	/* A tap must never unbind Confirm, Cancel or another control. The
	 * regular left/right picker can still make an explicit reassignment. */
	for (int i = pad_get(25) + 1; i < PAD_NBUTTONS; ++i) {
		int k = 0;
		while (k < PAD_FUNCS && map[k] != PAD_BUTTONS[i].code)
			++k;
		if (k == PAD_FUNCS) {
			pad_set(25, i);
			return;
		}
	}
	pad_set(25, 0);
}
#endif

""" + marker)
    record = "\tif (c < 0 || !padmap_open())\n\t\treturn;"
    s = replace(s, record, """	if (c < 0)
		return;
	int opened = padmap_open();
#ifdef FFXI_MOBILE
	if (c == PAD_ROW + 25 && (!opened || !padmap_device())) {
		xifo_touch_keyboard();
		return;
	}
#endif
	if (!opened)
		return;""")
    select = "\t\telse if (row->kind == PICK && l &&\n\t\t\t (pmap_ctl(row->key) >= 0 || l == &g_pad) &&"
    s = replace(s, select, """#ifdef FFXI_MOBILE
		else if (ev == EV_SELECT && l == &g_pad && rec_key(row) == PAD_ROW + 25 && !padmap_device()) {
			padmap_listen(-1);
			g_pmap_nopad_ctl = g_pmap_missed_ctl = g_pad_listen = -1;
			xifo_touch_keyboard();
		}
#endif
""" + select)
    set_pad = "static void pad_set(int f, int i)"
    s = replace(s, set_pad, """
#if defined(FFXI_MOBILE) && defined(FFXI_WRAP_CONFIG_SET)
/* An old binding cannot tell us whether the player explicitly chose Off. */
static int xifo_pending = -1, xifo_setting, xifo_check;
static uint32_t xifo_owner;
static unsigned xifo_tries;

static int xifo_requested(void)
{
	if (xifo_pending < 0) {
		char request[8];
		xifo_pending = reg_get_string(PAD_KEY, "XifoKeyboardRequest",
					      request, sizeof request) && !strcmp(request, "1");
	}
	return xifo_pending;
}

static void xifo_request(int enabled)
{
	xifo_pending = enabled;
	xifo_tries = 0;
	xifo_check = 1;
	reg_set_string(PAD_KEY, "XifoKeyboardRequest", enabled ? "1" : "0");
}
#endif

""" + set_pad)
    save = '	reg_set_string(PAD_KEY, "padsin000", s);'
    s = replace(s, save, save + """
#if defined(FFXI_MOBILE) && defined(FFXI_WRAP_CONFIG_SET)
	if (f == 25)
		xifo_request(code >= 0);
	else if (v[25] == -1 && (xifo_owner || xifo_requested()))
		xifo_request(0); /* another action took the button */
#endif""")
    wrap = "static void volume_wrap(Guest *g)"
    s = replace(s, wrap, """#ifdef FFXI_MOBILE
/* As in volume_follow, a new character or zone reloads cnf.dat without
 * CONFIG_SET. A direct Config edit, including Off, always takes priority. */
static void xifo_keyboard_follow(void)
{
	static uint64_t zone, since;
	static uint32_t player;
	uint8_t b[8];
	uint64_t when = 0;

	if (!xifo_requested() && !xifo_owner)
		return;
	if (xi_packet_last(0, 0x00A, b, sizeof b, &when) < 8)
		return;
	uint32_t id = (uint32_t)b[4] | (uint32_t)b[5] << 8 |
		      (uint32_t)b[6] << 16 | (uint32_t)b[7] << 24;
	if (!id)
		return;
	if (when != zone || id != player) {
		zone = when;
		player = id;
		since = SDL_GetTicks();
		xifo_check = 1;
		xifo_tries = 0;
		if (xifo_owner != player)
			xifo_owner = 0;
	}
	if (!xifo_check || SDL_GetTicks() - since < 2000)
		return;
	/* Setting 60 is in range once the character's Config has loaded. */
	int ready = (int)guest_call(CONFIG_GET, 1, (uint32_t[]){ 60 });
	if (ready < 25 || ready > 51)
		return;
	int cur = (int)guest_call(CONFIG_GET, 1, (uint32_t[]){ 201 });
	if (cur < 0 || cur > 2)
		return;
	int bound = pad_get(25) != 0;
	if (bound && !cur && (xifo_pending || xifo_owner == player)) {
		xifo_setting = 1;
		guest_call(CONFIG_SET, 2, (uint32_t[]){ 201, 1 });
		xifo_setting = 0;
		if (guest_call(CONFIG_GET, 1, (uint32_t[]){ 201 }) != 1) {
			if (++xifo_tries == 3) {
				/* Do not carry a rejected request to another character. */
				xifo_owner = 0;
				xifo_request(0);
				reg_flush();
			}
			return;
		}
		xifo_owner = player;
	} else if (bound && cur == 1 && xifo_pending) {
		/* Assigning a button while the keyboard is already On is still
		 * an explicit request. Keep it for this character if a zone
		 * reloads an older cnf.dat, just as after a successful SET. */
		xifo_owner = player;
	} else if (!bound || cur == 2)
		xifo_owner = 0;
	if (xifo_pending) {
		xifo_request(0);
		reg_flush();
	}
	xifo_check = 0;
}
#endif

""" + wrap)
    hook = "	RT_NEXT(config_set, volume_wrap, g);"
    s = replace(s, hook, hook + """
#ifdef FFXI_MOBILE
	if (id == 201 && !xifo_setting) {
		xifo_owner = 0;
		if (xifo_requested()) {
			xifo_request(0);
			reg_flush();
		}
	}
#endif""")
    return replace(s, "	volume_follow();", """	volume_follow();
#ifdef FFXI_MOBILE
	xifo_keyboard_follow();
#endif""")


def display(s):
    """The game's settings file (0034: 1 is a window) could lose the window mode: when its last line had no line
    end, the mode was written behind that line, and the next start went back to the old one. Also, the file is
    now left as it was when it cannot be read or replaced."""
    s = patched(s, (HERE / "patches/windowed.patch").read_bytes().decode("utf-8").replace("\r\n", "\n"))
    # When the registry overlay is itself settings.reg, host64 deliberately
    # does not also load it as a final file. Use the existing registry writer
    # in that case so the normal display read fallback sees the saved changes.
    skip = "	if (!g_settings_reg[0])\n		return;"
    s = replace(s, skip, r"""	if (!g_settings_reg[0]) {
#ifdef FFXI_MOBILE
		for (int i = 0; i < 7; ++i)
			if (i != 2 && i != 3)
				reg_set_dword(PAD_KEY, NAMES[i], (uint32_t)v[i]);
		reg_flush();
#endif
		return;
	}""")
    # settings.reg is loaded by the guest as a sectioned registry file.
    # Modern must edit and read only the game's section. Otherwise a trailing
    # section absorbs newly written keys and the guest keeps the previous mode.
    target = r'	   "[HKEY_LOCAL_MACHINE\\SOFTWARE\\PlayOnlineUS\\SquareEnix\\FinalFantasyXI]"'
    start = "static void save_display(void)\n{"
    s = replace(s, start, """static int xifo_game_section(const char *line)
{
	static const char name[] =
""" + target + """;
	return !SDL_strncasecmp(line, name, sizeof name - 1);
}

""" + start)
    s = replace(s, "any = 0, needs_eol = 0;", "any = 0, needs_eol = 0, game_section = 0;")
    s = replace(s, "		for (int i = 0; !needs_eol && i < 7; ++i)", """		if (!needs_eol && line[0] == '[')
			game_section = xifo_game_section(line);
		for (int i = 0; game_section && !needs_eol && i < 7; ++i)""")
    append = "		if (!written[i] && i != 2 && i != 3)\n"
    s = replace(s, append, """		if (any && !game_section && !written[i] && i != 2 && i != 3) {
			fprintf(out, "%s%s",
""" + target + r""", crlf ? "\r\n" : "\n");
			game_section = 1;
		}
""" + append)
    # The preceding loop now includes the section change and the value.
    start = "	for (int i = 0; i < 7; ++i)\n		if (any && !game_section"
    s = replace(s, start, start.replace("++i)", "++i) {"))
    s = replace(s, "	int failed = ferror(out);", "	}\n	int failed = ferror(out);")
    s = replace(s, "		int start = 1;\n		while (fgets(line, sizeof line, f)) {",
                "		int start = 1, game_section = 1;\n		while (fgets(line, sizeof line, f)) {\n"
                "			if (start && line[0] == '[')\n				game_section = xifo_game_section(line);")
    s = replace(s, "if (start && !strncmp(line, want,", "if (game_section && start && !strncmp(line, want,")
    # On a mobile resize, scale_now() needs the OLD window and menu heights.
    # Compare the fitted dimensions, not the requested width before shape clipping.
    resize = """	if (w < 320 || h < 240 ||
	    (w == g_win_w && h == g_win_h && menu_w == g_menu_w &&
	     menu_h == g_menu_h))
		return;
	g_win_w = w, g_win_h = h;
	if (menu_w > 0 && menu_h > 0)
		menu_size(menu_w, menu_h, 1.0f, &g_menu_w,
			  &g_menu_h); /* in the interface's shape */
	else {
		float scale = g_scale.n ? g_scale.v[list_at(&g_scale)] : 1.0f;
		menu_size(w, h, scale, &g_menu_w, &g_menu_h);
	}
"""
    s = replace(s, resize, """#ifdef FFXI_MOBILE
	if (w < 320 || h < 240)
		return;
	int mw, mh;
	if (menu_w > 0 && menu_h > 0)
		menu_size(menu_w, menu_h, 1.0f, &mw, &mh);
	else
		menu_size(w, h, scale_now(), &mw, &mh);
	int sync_borderless = 0;
#ifdef __ANDROID__
	/* A cached resolution can match the first fitted buffer even when
	 * the initial borderless window still has desktop dimensions. */
	static int fitted_once;
	sync_borderless = !fitted_once && g_mode == 3;
	fitted_once = 1;
#endif
	if (!sync_borderless && w == g_win_w && h == g_win_h && mw == g_menu_w && mh == g_menu_h)
		return;
	g_win_w = w, g_win_h = h;
	g_menu_w = mw, g_menu_h = mh;
#else
""" + resize + "#endif\n")
    # The mobile compositor can notify us while a surface is being replaced.
    # Match the lower bounds in modern_window_size and keep the pending size.
    hook = """static void window_resized(uint32_t hwnd, int w, int h)
{
"""
    s = replace(s, hook, hook + """#ifdef FFXI_MOBILE
	if (w < 320 || h < 240)
		return;
#endif
""")
    # A phone can fit the menus between UI Scale steps. Keep the fitted
    # height ratio, including before the list has been populated. When the
    # difference is just even-pixel rounding, keep the original list step.
    fit = """		w = g_now_w, h = g_now_h;
		menu_size(w, h, scale_now(), &mw, &mh);
"""
    s = replace(s, fit, """#ifdef FFXI_MOBILE
		w = g_now_w, h = g_now_h;
		float scale = scale_now();
		if (g_win_h >= 240 && g_menu_h >= 64) {
			float fitted = (float)g_win_h / (float)g_menu_h;
			if (fitted >= 0.5f && fitted <= 4.0f &&
			    fabsf((float)g_win_h / scale - (float)g_menu_h) > 1.5f)
				scale = fitted;
		}
		menu_size(w, h, scale, &mw, &mh);
#else
""" + fit + "#endif\n")
    # On Android the outer surface is always fullscreen. A desktop-sized
    # client (mode 3) stretches hit testing past the fitted back buffer.
    # Give user32 the sized borderless variant while retaining the player's
    # actual mode in the game and in settings.reg.
    window = "		user32_set_window(hwnd, g_mode, w, h);"
    s = replace(s, window, """#ifdef __ANDROID__
		user32_set_window(hwnd, g_mode == 3 ? 2 : g_mode, w, h);
#else
""" + window + "\n#endif")
    # During resume the compositor can announce a valid size before the
    # back buffer accepts it. A failed first resize cleared g_display_live,
    # leaving menus at the old logical size until a second user action.
    resize_device = """	if (!d3d8_resize((uint32_t)w, (uint32_t)h))
		return;
"""
    s = replace(s, resize_device, """#ifdef FFXI_MOBILE
	static int retry_w, retry_h;
	static unsigned failures;
	if (!d3d8_resize((uint32_t)w, (uint32_t)h)) {
		if (w != retry_w || h != retry_h)
			retry_w = w, retry_h = h, failures = 0;
		/* display_fit_frame supplies sizes directly too. It caches the
		 * fitted surface, so another resize callback may never arrive. */
		if ((!g_now_w || (g_now_w == w && g_now_h == h)) && ++failures < 3)
			g_display_live = 1;
		else
			failures = 0;
		return;
	}
	failures = 0;
#else
""" + resize_device + "#endif\n")
    # Shape used to change only the output transform. The menu target kept its
    # old width until the player also edited UI Scale or changed resolution.
    select = '\t\tuser32_set_ui_aspect(v);\n\t\tg_host_touched = 1;\n'
    s = replace(s, select, select + """
#ifdef FFXI_MOBILE
		/* Keep the existing scale, even a fitted height between list steps.
		 * display_apply handles a compositor-supplied size (g_now_w). */
		if (g_win_w >= 320 && g_win_h >= 240) {
			float scale = g_menu_h >= 64 ? (float)g_win_h / g_menu_h : scale_now();
			int w, h;
			menu_size(g_win_w, g_win_h, scale, &w, &h);
			if (w != g_menu_w || h != g_menu_h) {
				g_menu_w = w;
				g_menu_h = h;
				save_display();
				g_display_live = 1;
			}
			if (g_now_w)
				g_display_live = 1;
		}
#endif
""")
    # During surface recreation the scene can lag behind the back buffer.
    # Keep the same bounded retry budget as a failed target allocation.
    ready = """	if (!gfx || !scene || mw < 64 || mh < 64)
		return;
"""
    s = replace(s, ready, """#ifdef FFXI_MOBILE
	static int retry_w, retry_h;
	static unsigned failures;
	if (mw < 64 || mh < 64)
		return;
	if (mw != retry_w || mh != retry_h)
		retry_w = mw, retry_h = mh, failures = 0;
	if (!gfx || !scene) {
		if (++failures < 3)
			g_display_live = 1;
		else
			failures = 0;
		return;
	}
#else
""" + ready + "#endif\n")
    # A surface recreation can leave just one half of a menu target.
    # Reuse only a complete pair or the plain back buffer. If the existing
    # target is sound, repair stale full-screen menu bounds without reallocating.
    reuse = """	if (mw == rd16(scene + 0x14) && mh == rd16(scene + 0x16) &&
	    (rd32(gfx + 0x1e0) != 0) == (mw != bw || mh != bh))
		return;
"""
    s = replace(s, reuse, """#ifdef FFXI_MOBILE
	int separate = mw != bw || mh != bh;
	if (!separate)
		failures = 0;
	if (mw == rd16(scene + 0x14) && mh == rd16(scene + 0x16) &&
	    (rd32(gfx + 0x1e0) != 0) == separate &&
	    (rd32(gfx + 0x1e8) != 0) == separate) {
		failures = 0;
		/* Reusing the target does not imply the display globals survived
		 * a resume. Restore them even if the window manager already fits. */
		if (rd32(DISP_MENU_W) != (uint32_t)mw || rd32(DISP_MENU_H) != (uint32_t)mh)
			wr32(DISP_MENU_W, (uint32_t)mw), wr32(DISP_MENU_H, (uint32_t)mh);
		if (w0 >= 64 && h0 >= 64 && (w0 != mw || h0 != mh) &&
		    !rd16(MGR + 0x7c) && !rd16(MGR + 0x7e)) {
			wr16(MGR + 0x80, (uint16_t)mw), wr16(MGR + 0x82, (uint16_t)mh);
			windows_follow(w0, h0, mw, mh);
		}
		return;
	}
#else
""" + reuse + "#endif\n")
    # A successful resize can still be followed by a failed color or depth
    # allocation. Use the safe fallback for this frame, keeping the requested
    # menu size pending for at most two more Presents.
    resources = """		if (tex && depth)
			wr32(gfx + 0x1e0, tex), wr32(gfx + 0x1e8, depth);
		else {
"""
    s = replace(s, resources, """#ifdef FFXI_MOBILE
		if (tex && depth) {
			failures = 0;
			wr32(gfx + 0x1e0, tex), wr32(gfx + 0x1e8, depth);
		} else {
			if (++failures < 3)
				g_display_live = 1;
			else
				failures = 0;
#else
""" + resources + "#endif\n")
    # The output pointer is scratch + 48. Use the existing back-buffer
    # fallback if the first frame cannot allocate that storage.
    s = replace(s, "			guest_thiscall(DISP_RT, gfx, 5,",
                "			!g_scratch ? 0 : guest_thiscall(DISP_RT, gfx, 5,")
    s = zone_keyboard(s)
    # Only an edit of the keyboard row opts in. A stock map also has a button in this slot.
    save = '\treg_set_string(PAD_KEY, "padsin000", s);\n'
    return replace(s, save, save + '\treg_set_string(PAD_KEY, "XifoPadEdited", "1");\n'
                   '\tif (f == 25)\n'
                   '\t\treg_set_string(PAD_KEY, "XifoSoftKeyboardSet", "1");\n')


def keyboard(s):
    """Keep the original mobile default until the player edits this binding in the game."""
    # Android already passes settings.reg as the writable overlay. If the
    # sign-in screen also names it as a final file, display edits bypass the
    # in-memory registry and a subsequent pad save reverts the display mode.
    signin = '\t\t\tif (!nfinals)\n\t\t\t\tfinals[nfinals++] = strdup(sr.settings_reg);'
    s = replace(s, signin, signin.replace('!nfinals', '!nfinals && (!overlay || strcmp(overlay, sr.settings_reg))'))
    # settings.reg is automatically loaded after the saved control overlay.
    # A stale pad map in that display file used to mask an explicit edit,
    # including a new keyboard binding. Explicit --reg-final still wins.
    final = """	for (unsigned i = 0; i < nfinals; ++i)
		reg_load_final(finals[i]);
"""
    s = replace(s, final, r"""	for (unsigned i = 0; i < nfinals; ++i) {
#ifdef FFXI_MOBILE
		if (overlay && finals[i] == display_reg) {
			static const char key[] =
				"HKEY_LOCAL_MACHINE\\SOFTWARE\\PlayOnlineUS\\SquareEnix\\FinalFantasyXI";
			char marker[16], pad[256];
			int keyboard = reg_get_string(key, "XifoSoftKeyboardSet", marker, sizeof marker)
				&& !strcmp(marker, "1");
			int edited_map = reg_get_string(key, "XifoPadEdited", marker, sizeof marker)
				&& !strcmp(marker, "1");
			int request = keyboard && reg_get_string(key, "XifoKeyboardRequest", marker, sizeof marker)
				&& !strcmp(marker, "1");
			int edited = (keyboard || edited_map)
				&& reg_get_string(key, "padsin000", pad, sizeof pad)
				&& strlen(pad) < sizeof pad - 1;
			reg_load_final(finals[i]);
			/* A display file cannot request a Config change for a character. */
			if (request || reg_get_string(key, "XifoKeyboardRequest", marker, sizeof marker))
				reg_set_string(key, "XifoKeyboardRequest", request ? "1" : "0");
			if (edited) {
				reg_set_string(key, "padsin000", pad);
				/* Editing Confirm is not an opt-in for Soft Keyboard. */
				reg_set_string(key, "XifoSoftKeyboardSet", keyboard ? "1" : "0");
				reg_set_string(key, "XifoPadEdited", "1");
			}
			continue;
		}
#endif
		reg_load_final(finals[i]);
	}
""")
    read = '\tif (!reg_get_string(KEY, "padsin000", v, sizeof v))\n\t\treturn;\n'
    marker = ('\tint marked = reg_get_string(KEY, "XifoSoftKeyboardSet", v, sizeof v);\n'
              '\tif (marked && !strcmp(v, "1"))\n\t\treturn;\n')
    legacy = """
	/* Before XifoSoftKeyboardSet, pad_set wrote 32 fields and moved R3
	 * from function 2 to 25. Keep that choice on the first upgrade.
	 * Stock, incomplete and conflicting maps keep the mobile default. */
	if (!marked) {
		const char *field_start = v;
		int legacy_r3 = 1;
		for (int i = 0; i < 32; ++i) {
			char *end;
			long code = strtol(field_start, &end, 10);
			if (end == field_start || *end != (i == 31 ? 0 : ',') ||
			    code < -36 || code > 36 || (i == 2 && code != -1) ||
			    (i == 25) != (code == 13)) {
				legacy_r3 = 0;
				break;
			}
			field_start = end + 1;
		}
		if (legacy_r3) {
			/* Keep the accepted choice when the player later fills the
			 * vacated row. The next normal pad save persists both. */
			reg_set_string(KEY, "XifoSoftKeyboardSet", "1");
			return;
		}
	}
"""
    return replace(s, read, marker + read + legacy)


def registry(s):
    """Preserve the last good settings if a write fails, including on close."""
    return replace(s, '\tfclose(f);\n\tplat_rename(tmp, g_overlay);', r"""	int failed = ferror(f);
	if (fclose(f) || failed) {
		remove(tmp);
		fprintf(stderr, "[registry] Could not save settings. Kept the previous file.\n");
		return;
	}
	plat_rename(tmp, g_overlay);""")


def touch(s):
    """A controller hid the touch layout. The first touch wakes it without clicking through."""
    return replace(s, r"""	if (!g_shown && !(i >= 0 && g_ctl[i].ctl == C_TOGGLE) &&
	    !finger(POINTER_FINGER))
		keep = 1; /* hidden: only the toggle is ours */
	else if (which == SDL_TOUCH_MOUSEID)
		keep = 0;""", r"""	int game_area = !g_shown && !(i >= 0 && g_ctl[i].ctl == C_TOGGLE) &&
			!finger(POINTER_FINGER);
	if (which == SDL_TOUCH_MOUSEID) {
		/* SDL sends the synthetic mouse press before FINGER_DOWN shows
		 * the controls. Keep both edges together under g_lock. Manual
		 * hiding still allows clicks outside the toggle. */
		static int game_press;
		keep = game_area && (g_hidden || !SDL_GetAtomicInt(&g_pad_used));
		if (e->type == SDL_EVENT_MOUSE_BUTTON_DOWN)
			game_press = keep;
		else if (e->type == SDL_EVENT_MOUSE_BUTTON_UP) {
			keep = game_press;
			game_press = 0;
		}
	} else if (button && e->button.button == SDL_BUTTON_LEFT) {
		/* A mouse press can also straddle a layout change. Match its
		 * release to the same owner, independent of a synthetic tap. */
		static SDL_MouseID owner;
		static int pressed, to_game;
		if (e->type == SDL_EVENT_MOUSE_BUTTON_DOWN) {
			owner = which;
			pressed = 1;
			to_game = game_area;
		} else if (pressed && owner == which) {
			game_area = to_game;
			pressed = 0;
		}
		keep = game_area || pointer(e);
	} else if (game_area)
		keep = 1;""")


def plan(root, cfg):
    """{path under root: bytes} for everything the overlay writes."""
    out = {}
    edits = {MANIFEST: manifest, ACTIVITY: activity, STARTER: starter, PACKAGER: lambda s: packager(s, cfg),
             LOGIN: login, DISPLAY: display, HOST: keyboard, REGISTRY: registry, TOUCH: touch}
    for name, edit in edits.items():
        data = (root / name).read_bytes()
        if blob(data) != BLOBS[name]:
            raise ValueError(f"Expected {name} from {UPSTREAM} at {REVISION[:12]}. Review a different client first.")
        out[name] = edit(data.decode("utf-8")).encode("utf-8")
    package = MAIN + "java/com/xiforever/game/"
    for name in JAVA:
        out[package + name] = (HERE / "java/com/xiforever/game" / name).read_bytes()
    out[package + "Config.java"] = config(cfg).encode("utf-8")
    for density in ICONS:
        rel = f"res/mipmap-{density}/ic_launcher.png"
        if not (root / MAIN / rel).is_file():
            raise ValueError(f"Expected upstream's {rel}")
        out[MAIN + rel] = (HERE / rel).read_bytes()
    for name, path in look().items():
        out[MAIN + "assets/" + name] = path.read_bytes()
    for name, data in addons().items():
        out[MAIN + "assets/" + name] = data
    # My world on this phone: XIFO Server's pages, pictures and setup script (xifoserver.py)
    xifoserver.check_manifest(KIT)
    for name, text in xifoserver.java(KIT).items():
        out[MAIN + "java/" + xifoserver.PACKAGE + name] = text.encode("utf-8")
    for rel, data in xifoserver.resources(KIT).items():
        if (root / MAIN / "res" / rel).exists():
            raise ValueError(f"The client has a res/{rel} of its own")
        out[MAIN + "res/" + rel] = data
    for name, data in xifoserver.assets(KIT).items():
        if MAIN + "assets/" + name in out:
            raise ValueError(f"Two assets named {name}")
        out[MAIN + "assets/" + name] = data
    for name, path in notices(root).items():
        if MAIN + "assets/licenses/" + name in out:
            raise ValueError(f"Two licenses named {name}")
        out[MAIN + "assets/licenses/" + name] = path.read_bytes()
    note = {"upstream": UPSTREAM, "revision": REVISION, "app": APP_ID, "version": cfg["version"],
            "version_code": cfg["code"], "game_build": cfg["build"], "hub": f'{cfg["host"]}:{cfg["port"]}',
            "xifo_server": xifoserver.VERSION, "phone_tools": xifoserver.TOOLS}
    out[MARK] = (json.dumps(note, indent=1) + "\n").encode("utf-8")
    return out


def apply(root, env, check=False):
    root = Path(root).resolve()
    if (root / MARK).exists():
        raise ValueError("This checkout already has the overlay. Start from a clean one.")
    cfg = settings(env)
    files = plan(root, cfg)
    if not check:
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    return cfg, sorted(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--check", action="store_true", help="say what would be written, and write nothing")
    args = parser.parse_args()
    try:
        cfg, names = apply(args.checkout, os.environ, args.check)
    except (OSError, ValueError, KeyError) as problem:
        raise SystemExit(f"Not applied: {problem}")
    print(("Would write" if args.check else "Wrote") + f" {len(names)} files for {LABEL} {cfg['version']} "
          f"(code {cfg['code']}), game {cfg['build']}, Hub {cfg['host']}:{cfg['port']}")


if __name__ == "__main__":
    sys.exit(main())
