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
# git blob ids at REVISION
BLOBS = {
    MANIFEST: "ffd33426bec13b72f9a1ab5a4996bedfaf86f46e",
    ACTIVITY: "6a045914e7bd1cb370e69b8c9355c57773c4abd8",
    STARTER: "faa91224b42f13687ae6254ba42b26a27388dd63",
    PACKAGER: "935b1608aa19d7e5f7a44368e22a2df11decca0b",
    LOGIN: "cdbc278c4f342afbff7bbf2d8474ff3a100bd3f4",
}
JAVA = ("Json.java", "Pin.java", "HubException.java", "HubHttp.java", "HubApi.java", "BackupCode.java",
        "Fetch.java", "GameFiles.java", "Addons.java", "Vault.java", "Look.java", "LocalWorld.java", "HubActivity.java")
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
# the launcher or a PC program beside the game (autologin, discordpresence, dlss5, followme, stinkshell,
# vanasync, venture, worldmonitor) and journal-era, which changes someone else's add-on.
ADDONS_ON = ("Gambits", "servermenu", "XITrove", "squadpass", "hcicons")
ADDONS_OFF = ("squadexp", "squadtrade", "squadpanel", "autobox", "autora", "weather", "craftzilla")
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
    v0.5.8 is 5008. A test build is 1, so any release installs over it."""
    found = re.fullmatch(r"v([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})(?:-[0-9A-Za-z.-]+)?", name)
    if not found:
        return 1
    major, minor, patch = (int(n) for n in found.groups())
    return major * 1_000_000 + minor * 1_000 + patch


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
    return {"host": host, "port": port, "pin": pin, "old": old, "version": name, "code": version_code(name),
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
    """The one line a player sees that names the app. The Hub page hands the game its sign-in with these names."""
    for needed in ('public static final String EXTRA_BUILD = "com.rubymatrix.xionanything.BUILD";',
                   'public static final String EXTRA_ARGS = "com.rubymatrix.xionanything.ARGS";',
                   'public static final String EXTRA_ENV = "com.rubymatrix.xionanything.ENV";',
                   'android.system.Os.setenv(pair.substring(0, eq), pair.substring(eq + 1), true);',
                   'File base = getExternalFilesDir(null);', 'File game = new File(base, "FINAL FANTASY XI");',
                   'File note = new File(base, "game-dir.txt");', 'File plan = new File(base, "run.args");',
                   'new File(data, "USER").getPath(), "--aspect", "off"));'):
        if needed not in s:
            raise ValueError(f"Game activity changed near {needed[:44]!r}")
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


def plan(root, cfg):
    """{path under root: bytes} for everything the overlay writes."""
    out = {}
    edits = {MANIFEST: manifest, ACTIVITY: activity, STARTER: starter, PACKAGER: lambda s: packager(s, cfg),
             LOGIN: login}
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
