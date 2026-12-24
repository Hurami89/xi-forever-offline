"""Runs the Android app's own code on a PC: no phone, no game, no Android tools.

  python3 android/game/tests/run_tests.py [--real-list gamefiles.json] [--pictures folder] [--keep]

Needs a JDK (javac, java), a C compiler and openssl on PATH. It checks, against stand-ins on this machine:
  - the Hub requests and how every kind of answer is taken (HubApi, HubHttp), over real TLS with the key check;
  - that a server key is worked out exactly as the launcher does (launcher_coop.certificate_fingerprint);
  - that backup codes are the New 3DS client's own (3ds/game/fox_core.c is compiled and asked);
  - the game files: a release made by the launcher's own builder (launcher_gamefiles.build) is fetched over a
    line that drops and damages downloads, stopped half way and carried on;
  - the Hub page itself (HubActivity): every page opened and every button pressed, as a player would, with
    stand-ins for Android (tests/shim). That finds a page that breaks or says the wrong thing. It does not show
    what a real phone does differently.
--pictures writes each page the walk passes into the folder as a web page (open index.html in a browser): a
close sketch of how the pages look, drawn on this machine from what the page set, not a phone's own picture.
--real-list also reads the project's real list of game files. Nothing real is contacted.
"""
import argparse
import base64
import datetime
import os
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parent
KIT = GAME.parents[1]
LOGIC = ["Json", "Pin", "HubException", "HubHttp", "HubApi", "BackupCode", "GameFiles"]

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(GAME))
sys.path.insert(0, str(KIT))
import apply  # noqa: E402
import fake_hub  # noqa: E402
import launcher_coop  # noqa: E402
import launcher_gamefiles  # noqa: E402


def run(args, **kw):
    kw.setdefault("timeout", 900)            # nothing here takes minutes: a hang is a failure, not a wait
    return subprocess.run([str(a) for a in args], check=True, **kw)


def tool(name):
    home = os.environ.get("JAVA_HOME")
    if home and (Path(home) / "bin" / name).exists():
        return str(Path(home) / "bin" / name)
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"{name} was not found. Install a JDK (17 or newer).")
    return found


def certificate(work, name, kind):
    """A self-signed certificate like a game server's own. Returns (cert, key, pin, pin as hex)."""
    cert, key = work / f"{name}.pem", work / f"{name}.key"
    kinds = {"rsa": ["-newkey", "rsa:2048"], "ec": ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1"]}
    run(["openssl", "req", "-x509", "-nodes", *kinds[kind], "-keyout", key, "-out", cert, "-days", "2",
         "-subj", "/CN=xi_connect"], capture_output=True)
    run(["openssl", "x509", "-in", cert, "-outform", "der", "-out", work / f"{name}.der"], capture_output=True)
    pin = launcher_coop.certificate_fingerprint(cert.read_text(encoding="ascii"))
    raw = base64.b64decode(pin[len("SHA256:"):] + "=")
    return cert, key, pin, raw.hex()


def backup_codes(work):
    """Codes from the 3DS client's own source for a set of keys."""
    stub = work / "stub"
    (stub / "net").mkdir(parents=True)
    (stub / "fox_config.h").write_text('#pragma once\n#define FOX_HOST "127.0.0.1"\n#define FOX_PORT 1\n'
                                       '#define FOX_PIN "SHA256:x"\n#define FOX_VERSION "test"\n'
                                       '#define FOX_CLIENT "30261204_0"\n#define FOX_OLD_HOSTS\n')
    (stub / "net" / "json.h").write_text(
        "#pragma once\n#include <stddef.h>\n"
        "const char *json_find(const char *json, const char *key);\n"
        "int json_true(const char *json, const char *key);\n"
        "int json_int(const char *json, const char *key, long long *out);\n"
        "int json_each(const char *json, const char *key, const char **at, char *obj, size_t cap);\n")
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise SystemExit("A C compiler was not found (set CC).")
    exe = work / "backup_harness"
    run([cc, "-std=c11", "-O1", "-I", stub, "-I", KIT / "3ds" / "game", HERE / "backup_harness.c",
         KIT / "3ds" / "game" / "fox_core.c", "-o", exe])
    rng = random.Random(20261223)
    keys = ["00" * 32, "ff" * 32, "0123456789abcdef" * 4] + ["%064x" % rng.getrandbits(256) for _ in range(40)]
    out = run([exe, *keys], capture_output=True, text=True).stdout
    (work / "backup.txt").write_text(out)
    return len(out.splitlines())


def small_release(work):
    """A release as the launcher builds it, small enough to fetch in a second. Returns (folder, bundle names)."""
    rng = random.Random(7)
    ffxi, viewer, out = work / "pc" / "FINAL FANTASY XI", work / "pc" / "PlayOnlineViewer", work / "release"
    # what FFXiMain.dll says about when it was built: the December 2026 game
    stamp = int(datetime.datetime(2026, 12, 3, 12, tzinfo=datetime.timezone.utc).timestamp())
    head = bytearray(512)
    head[0:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<I", head, 0x88, stamp)
    files = {"FFXiMain.dll": bytes(head) + rng.randbytes(30000), "FFXi.dll": rng.randbytes(9000),
             "patch.ver": rng.randbytes(288), "VTABLE.DAT": rng.randbytes(4000)}
    for n in range(24):
        files[f"ROM/0/{n}.DAT"] = rng.randbytes(rng.randrange(1000, 90000))
    for n in range(12):
        files[f"ROM2/14/{n}.DAT"] = rng.randbytes(rng.randrange(1000, 90000))
    files["sound/win/music/data/music101.bgw"] = rng.randbytes(120000)
    files["ROM/0/empty.DAT"] = b""
    for rel, data in files.items():
        path = ffxi / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for rel in ("viewer/com/app.dll", "viewer/pol.exe", "data/logo.bmp", "viewer/ax/polmvf.dll"):
        path = viewer / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(rng.randbytes(rng.randrange(2000, 40000)))
    manifest = launcher_gamefiles.build(str(ffxi), str(viewer), str(out), "game-test", log=lambda *_a: None,
                                        limit=500_000)
    with open(work / "release-files.txt", "w", encoding="utf-8") as handle:
        for entry in manifest["files"]:
            handle.write(f"{entry['sha256']} {entry['path']}\n")
    return out, [b["name"] for b in manifest["bundles"]]


def kit_door(work, door, cert, key, kit):
    """The stand-in Hub behind the kit's own door: launcher_coop.Host, the code a world answers the handheld
    routes with (its TLS, its request handling, its own answer to "which release"). Only the Hub's private
    service behind it is the stand-in. Returns the port, or None when that code can no longer be started this way."""
    folder = work / "kit-door"
    folder.mkdir()
    shutil.copyfile(cert, folder / "login.cert")
    shutil.copyfile(key, folder / "login.key")
    (folder / "VERSION.txt").write_text(f"XI Forever Offline {kit}\n", encoding="utf-8")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    try:
        host = launcher_coop.Host({"server_dir": str(folder)}, str(folder),
                                  {"open": True, "address": "127.0.0.1", "port": port, "mode": "direct"},
                                  log=lambda _text: None, connect=lambda: None)
        host.sweep = lambda: None
        host.announcer = object()
        host.handheld = fake_hub.Gateway(door)
        host.start()
        if host.tls is None:
            host.stop()
            return None
    except (TypeError, AttributeError, KeyError, OSError):
        return None
    return port


def pages(work, folder, cert, key, pin, pin_hex, pictures=None):
    """Walks the Hub page through, against a Hub and a file host of its own. Returns what they saw."""
    kit, code = "v0.5.7", "AB12CD34EF56"
    door = fake_hub.Door("127.0.0.1", pin, kit=kit)
    door.add_code(code, 9, "Hurami")
    door.fallen.add("Fellow")              # the walk makes one by this name, to see a fallen character's line
    port = kit_door(work, door, cert, key, kit)
    door.through_kit = port is not None
    if port is None:
        print("NOTE: the kit's own door could not be started here; the pages use the stand-in door alone")
        _server, port = fake_hub.serve_door(door, cert, key)
    release = fake_hub.Release(str(folder))
    release.pause = 0.3                    # a download that takes a moment, so the page is seen while it runs
    files_port = release.start()
    # the app's own files as apply.py puts them in: the fonts, pictures and their licenses
    assets = work / "pages-assets"
    for name, path in apply.look().items():
        (assets / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, assets / name)
    shutil.copyfile(KIT / "LICENSE", assets / "licenses" / "XI-Forever-Offline.txt")
    (assets / "licenses" / "XI-on-Anything.txt").write_text("A stand-in for a license.\n")
    # the app as apply.py writes its settings: an older release than the Hub's kit, here
    generated = work / "pages-src" / "com" / "xiforever" / "game"
    generated.mkdir(parents=True)
    (generated / "Config.java").write_text(apply.config({
        "host": "127.0.0.1", "port": port, "pin": pin, "old": ["127.0.0.9"], "version": "v0.5.6", "code": 5006,
        "build": apply.GAME_BUILD, "gamefiles": apply.GAMEFILES, "origin": f"http://127.0.0.1:{files_port}"}))
    classes = work / "pages-classes"
    sources = sorted((HERE / "shim").rglob("*.java"))
    sources += [GAME / "java" / "com" / "xiforever" / "game" / name for name in apply.JAVA]
    sources += [generated / "Config.java"]
    sources += [HERE / "java" / "com" / "xiforever" / "game" / f"{n}.java"
                for n in ("FakeKeystore", "Picture", "Pages")]
    run([tool("javac"), "-encoding", "UTF-8", "-Xlint:-options", "-nowarn", "-source", "8", "-target", "8",
         "-d", classes, *sources])
    command = [tool("java"), "-ea", "-cp", classes, "com.xiforever.game.Pages", work, assets, pin_hex, code, kit]
    if pictures:
        # the pictures name the fonts and pictures by where they are: kept beside them, not in the work folder
        kept = pictures / "files"
        shutil.rmtree(kept, ignore_errors=True)
        shutil.copytree(assets, kept)
        command[command.index(assets)] = kept
        command.append(pictures)
    run(command)
    return door, release


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--real-list", type=Path, help="the project's own gamefiles.json, to read as well")
    parser.add_argument("--pictures", type=Path, help="a folder for the pages drawn as web pages")
    parser.add_argument("--keep", action="store_true", help="leave the work folder in place")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="xifo-android-tests-"))
    try:
        cert, key, pin, pin_hex = certificate(work, "hub", "rsa")
        other_cert, other_key, other_pin, other_hex = certificate(work, "other", "ec")
        if pin == other_pin or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", pin):
            raise SystemExit("The test certificates did not come out as two different keys.")
        (work / "pins.txt").write_text(f"hub.der {pin} {pin_hex}\nother.der {other_pin} {other_hex}\n")
        codes = backup_codes(work)
        folder, bundles = small_release(work)
        if len(bundles) < 3:
            raise SystemExit("The test release should have at least three bundles.")

        door = fake_hub.Door("127.0.0.1", pin)
        door.add_code("0123456789AB", 9, "Hurami")
        other = fake_hub.Door("127.0.0.1", other_pin)
        _server, port = fake_hub.serve_door(door, cert, key)
        _other, other_port = fake_hub.serve_door(other, other_cert, other_key)
        release = fake_hub.Release(str(folder))
        damaged = bytearray((folder / bundles[0]).read_bytes())
        damaged[len(damaged) // 2] ^= 0x55
        release.swap[bundles[0]] = bytes(damaged)          # arrives damaged once
        release.cut[bundles[1]] = [1000, 30000]            # the line drops twice
        files_port = release.start()

        classes = work / "classes"
        sources = [GAME / "java" / "com" / "xiforever" / "game" / f"{n}.java" for n in LOGIC]
        sources.append(HERE / "java" / "com" / "xiforever" / "game" / "Tests.java")
        run([tool("javac"), "-encoding", "UTF-8", "-Xlint:-options", "-nowarn", "-source", "8", "-target", "8",
             "-d", classes, *sources])
        command = [tool("java"), "-ea", "-cp", classes, "com.xiforever.game.Tests", work, port, pin, other_port,
                   files_port]
        if args.real_list:
            command.append(args.real_list.resolve())
        run(command)

        # what the stand-ins saw
        problems = []
        if other.log:
            problems.append(f"a server with another key was sent {len(other.log)} request(s)")
        if not any(path == "/3ds/v1/device/register" for path, _t, _b in door.log):
            problems.append("the door never saw a registration")
        if any(body is None for _p, _t, body in door.log):
            problems.append("the door was sent something that is not JSON")
        starts = [start for name, start in release.requests if name == bundles[1]]
        if starts[:3] != [0, 1000, 31000]:
            problems.append(f"the dropped download did not carry on where it stopped: {starts[:3]}")
        if [name for name, _s in release.requests].count(bundles[0]) < 2:
            problems.append("the damaged bundle was not fetched again")
        name, length = (work / "resume.txt").read_text().split()
        if (name, int(length)) not in release.requests:
            problems.append(f"the stopped download did not carry on at byte {length} of {name}")
        if problems:
            raise SystemExit("FAILED: " + "; ".join(problems))
        print(f"stand-ins: {len(door.log)} door requests, {len(release.requests)} file requests, "
              f"{codes} backup codes from the 3DS client's source; nothing reached the other key's server")

        pictures = None
        if args.pictures:
            pictures = args.pictures.resolve()
            pictures.mkdir(parents=True, exist_ok=True)
        walked, fetched = pages(work, folder, cert, key, pin, pin_hex, pictures)
        sent = {}
        for path, _token, body in walked.log:
            sent.setdefault(path.rsplit("/v1/", 1)[-1], []).append(body)
        made = {b.get("name"): b for b in sent.get("resident/create", []) if isinstance(b, dict)}
        era, rolled = made.get("Testera", {}), made.get("Rolled", {})
        if len(sent.get("device/register", [])) != 1:
            problems.append(f"the pages linked {len(sent.get('device/register', []))} profiles, not one")
        if any(body is None for bodies in sent.values() for body in bodies):
            problems.append("the pages sent something that is not JSON")
        if [era.get(k) for k in ("mode", "plus", "race", "face", "size", "job", "nation")] != [6, True, 7, 7, 2, 5, 2]:
            problems.append(f"the Era+ character was not asked for as chosen: {era}")
        if not re.fullmatch("[0-9a-f]{32}", str(era.get("requestId"))) or "perma" in era:
            problems.append(f"the Era+ request is not well formed: {era}")
        if (rolled.get("mode"), rolled.get("perma")) != (4, True) or "plus" in rolled:
            problems.append(f"the Randomized character was not asked for as chosen: {rolled}")
        # behind the kit's own door, "which release" is answered by the kit's code and never reaches the stand-in
        for route in ([] if walked.through_kit else ["version"]) + [
                "resident/list", "resident/play", "visit/claim", "visit/status", "visit/play", "visit/return"]:
            if route not in sent:
                problems.append(f"the pages never asked the Hub for {route}")
        if walked.through_kit and "version" in sent:
            problems.append("the kit's door did not answer the release question itself")
        if not any(name == "gamefiles.json" for name, _start in fetched.requests):
            problems.append("the pages never fetched the list of game files")
        if problems:
            raise SystemExit("FAILED: " + "; ".join(problems))
        print(f"stand-ins for the pages: {len(walked.log)} door requests"
              + (" through the kit's own door (launcher_coop.Host)" if walked.through_kit else "")
              + f", {len(fetched.requests)} file requests")
    finally:
        if args.keep:
            print("kept", work)
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
