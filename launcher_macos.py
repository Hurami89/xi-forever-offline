"""Apple silicon support. Use the existing Windows Ashita host, an isolated
Wine prefix, a native server and local database data kept inside the kit.
This module has no platform-specific imports so release checks can run anywhere.
"""
import hashlib
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

SUMS = "SHA256SUMS-macos.txt"
KIT = r"^xi-forever-offline-v[0-9][A-Za-z0-9.+_-]*-macos-arm64\.tar\.gz$"
SERVER = KIT.replace("offline-v", "offline-server-v")
SUFFIX = "-macos-arm64.tar.gz"


_registered_fonts = set()


def register_font(path):
    """Register a bundled font for this launcher process only, including live theme switches."""
    import ctypes as c
    filename = os.fsencode(os.path.abspath(path))
    if filename in _registered_fonts:
        return True
    cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ct = c.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
    cf.CFURLCreateFromFileSystemRepresentation.argtypes = [c.c_void_p, c.c_char_p, c.c_long, c.c_bool]
    cf.CFURLCreateFromFileSystemRepresentation.restype = c.c_void_p
    cf.CFRelease.argtypes = [c.c_void_p]
    cf.CFRelease.restype = None
    ct.CTFontManagerRegisterFontsForURL.argtypes = [c.c_void_p, c.c_uint32, c.c_void_p]
    ct.CTFontManagerRegisterFontsForURL.restype = c.c_bool
    url = cf.CFURLCreateFromFileSystemRepresentation(None, filename, len(filename), False)
    if not url:
        return False
    try:
        if ct.CTFontManagerRegisterFontsForURL(url, 1, None):  # kCTFontManagerScopeProcess
            _registered_fonts.add(filename)
            return True
        return False
    finally:
        cf.CFRelease(url)


def names(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v[0-9][A-Za-z0-9.+_-]*", tag):
        raise ValueError("Invalid Mac release tag.")
    return tuple("xi-forever-offline-" + part + tag + SUFFIX for part in ("", "server-"))


def complete(release):
    """Only offer a matching kit and server. The combined checksum is published last."""
    try:
        pair = names(release.get("tag_name"))
    except ValueError:
        return False
    files = [a.get("name") for a in release.get("assets") or []]
    return all(files.count(n) == 1 for n in (*pair, SUMS))


def paired_release(releases, test_builds, installed=()):
    from launcher_update import version_key
    candidates = [r for r in releases if not r.get("draft") and (test_builds or not r.get("prerelease"))
                  and complete(r) and all(not v or version_key(r["tag_name"]) >= version_key(v) for v in installed)]
    return max(candidates, key=lambda r: version_key(r["tag_name"]), default=None)


def checksum(text, name):
    matches = [parts[0] for line in text.splitlines()
               if len(parts := line.split()) == 2 and parts[1].lstrip("*") == name]
    if len(matches) != 1 or not re.fullmatch("[0-9a-fA-F]{64}", matches[0]):
        raise RuntimeError(f"Missing or invalid Mac checksum for {name}. Nothing was installed.")
    return matches[0].lower()


BUNDLED_MARIADB = os.path.join("lib", "mariadb-macos")      # in the kit folder: macos_bundle.py puts it in the download
BUNDLED_MARK = "made-with-bundled-database"
BREW_MARIADB = "/opt/homebrew/opt/mariadb"


def _bundled_mariadb():
    import launcher_core
    return os.path.join(getattr(launcher_core, "KIT_DIR", ""), BUNDLED_MARIADB)


def mariadb_base(mdb):
    """The database programs that came with the download. A world made with Homebrew's MariaDB (previews up to v0.5.6)
    stays with that while it is installed: Homebrew's can be the newer one, and MariaDB can't open a newer version's
    data. Never starts Homebrew's system service."""
    own = os.environ.get("XIFO_MARIADB_PREFIX")
    bundled = _bundled_mariadb()
    order = [own] if own else [bundled, BREW_MARIADB]
    if not own and os.path.isdir(os.path.join(mdb, "data", "mysql")) and not os.path.exists(os.path.join(mdb, BUNDLED_MARK)):
        order.reverse()
    prefix = next((p for p in order if os.path.isabs(p) and os.path.isfile(os.path.join(p, "bin", "mariadbd"))), None)
    if not prefix:
        raise RuntimeError("The full path in XIFO_MARIADB_PREFIX has no bin/mariadbd in it." if own else
                           "The database programs (lib/mariadb-macos) are missing from this folder. "
                           "Extract the whole Mac download again.")
    if os.path.realpath(mdb) == os.path.realpath(prefix):
        raise RuntimeError("Choose a private MariaDB data folder inside the kit.")
    return prefix


def mark_bundled(mdb, made_with):
    """After a new world's database was made: remember when the download's own database made it (mariadb_base)."""
    if made_with == _bundled_mariadb():
        Path(mdb, BUNDLED_MARK).write_text("Made by the database in lib/mariadb-macos. Keep this file.\n", encoding="ascii")


def wine_path():
    """Use a standalone Wine with 32-on-64 support. Never select a shared bottle."""
    explicit = os.environ.get("XIFO_WINE")
    choices = [explicit] if explicit else [
        "/Applications/Wine Stable.app/Contents/Resources/wine/bin/wine",
        "/Applications/Wine Crossover.app/Contents/Resources/wine/bin/wine",
        "/opt/homebrew/bin/wine", "/usr/local/bin/wine", shutil.which("wine")]
    for exe in choices:
        if exe and os.path.isabs(exe) and os.path.isfile(exe) and os.access(exe, os.X_OK):
            return os.path.realpath(exe)
    raise RuntimeError("Install 32-on-64 Wine for macOS. Set XIFO_WINE to the full path of its wine executable "
                       "if it is outside Applications. See README-MACOS.md.")


def preflight(mdb, log=print):
    if platform.machine().lower() != "arm64":
        raise RuntimeError("This preview requires the native arm64 launcher on an Apple silicon Mac.")
    mariadb_base(mdb)
    if not native_host():
        try:
            wine_path()
        except RuntimeError as problem:     # vana-client (launcher_vana.py) plays without Wine
            log(f"No Wine found, so setup goes on without it. After setup, install vana-client on the Downloads page "
                f"and turn it on: it runs on this Mac without Wine. Ashita and its plugins need Wine: {problem}")


def without_wine(kit, cfg):
    """vana-client has its own Apple silicon build. While it is switched on, PLAY and visits need no Wine."""
    import launcher_vana
    return launcher_vana.use(kit, cfg)


def verify_server(server):
    """A same-tag Linux server can also contain all five names."""
    import launcher_core as core
    for name in core.SERVERS:
        exe = Path(server, name)
        # The CI build produces thin little-endian Mach-O 64, CPU_TYPE_ARM64.
        with exe.open("rb") as stream:
            header = stream.read(8)
            if header[:4] in (bytes.fromhex("cafebabe"), bytes.fromhex("cafebabf")):
                count = int.from_bytes(header[4:], "big")
                stride = 20 if header[:4] == bytes.fromhex("cafebabe") else 32
                has_arm = 1 <= count <= 32 and any(stream.read(stride)[:4] == bytes.fromhex("0100000c")
                                                    for _ in range(count))
            else:
                has_arm = header == bytes.fromhex("cffaedfe0c000001")
            if not has_arm:
                raise RuntimeError(f"{name} is not a native Apple silicon build. Choose the macos-arm64 package.")
        if not os.access(exe, os.X_OK):
            raise RuntimeError(f"{name} cannot run. Extract the tar.gz again on your Mac.")


def verify_database(data, port, pid=None):
    """Never reuse a Homebrew service or another kit's database on the saved port."""
    import psutil
    try:
        owner = int(Path(data, "mariadb.pid").read_text("ascii").strip())
        proc = psutil.Process(owner)
        args = proc.cmdline()
        if (pid in (None, owner) and proc.name() == "mariadbd" and f"--port={int(port)}" in args
                and f"--datadir={data}" in args and proc.is_running()):
            return
    except (OSError, ValueError, psutil.Error):
        pass
    raise RuntimeError(f"Cannot confirm port {port} belongs to this world's database. Close the other database first.")


def native_host():
    """Optional, locally built XI on Anything executable for the offline world."""
    exe = os.environ.get("XIFO_HOST64")
    if exe and not (os.path.isabs(exe) and os.path.isfile(exe) and os.access(exe, os.X_OK)):
        raise RuntimeError("XIFO_HOST64 must be the full path to the executable from your XI on Anything build.")
    return exe


def native_args(host, game, data):
    return [host, "--game", str(game), "--server", "127.0.0.1", "--loader-version", "3.0.0",
            "--data-dir", str(data), "--user-dir", str(Path(data, "USER"))]


def client_env():
    # The native sign-in screen handles authentication. Never inherit a launcher session.
    env = {k: v for k, v in os.environ.items() if not k.startswith("FFXI_")}
    env["FFXI_ADDONS"] = "1"
    return env


def play_native(kit, cfg, check, log, popen=subprocess.Popen):
    """Run only against the player's local world. Visits use the pinned xiloader flow."""
    import time
    host = native_host()
    if not host:
        raise RuntimeError("Set XIFO_HOST64 to use the native client.")
    data = Path(kit, "Native")
    (data / "USER").mkdir(parents=True, exist_ok=True)
    ashita = Path(cfg["ashita_dir"]).resolve()
    # Share the launcher's managed code and add-on settings, never the boot files or scripts.
    for rel in ("addons", "resources", "config/addons"):
        source = ashita / rel
        if not source.is_dir():
            continue
        dest = data / "ashita" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not os.path.lexists(dest):
            dest.symlink_to(source, target_is_directory=True)
        elif not dest.is_symlink() or dest.resolve() != source.resolve():
            raise RuntimeError(f"Cannot share Ashita files. Move the conflicting path aside first: {dest}")
    log("XI on Anything preview. Sign in to 127.0.0.1 with your local game account. "
        "Load Lua add-ons individually with /addon load NAME. DLL plugins require Wine.")
    with open(Path(kit, "logs", "native-client.log"), "wb") as output:
        proc = popen(native_args(host, cfg["ffxi_client_dir"], data), cwd=Path(host).parent,
                     env=client_env(), stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
        try:
            announced = False
            while proc.poll() is None:
                check()
                if not announced:
                    log("Game is running in the native client.")
                    announced = True
                time.sleep(0.5)
            if proc.returncode:
                raise RuntimeError(f"XI on Anything exited with code {proc.returncode}. See logs/native-client.log.")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def wine_env(kit, base, overrides):
    env = dict(base)
    for name in ("WINEARCH", "WINESERVER", "WINELOADER", "WINEDLLPATH", "DYLD_LIBRARY_PATH",
                 "DYLD_FALLBACK_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES"):
        env.pop(name, None)
    prefix = os.path.join(os.path.abspath(kit), "prefix")
    if os.path.islink(prefix):
        raise RuntimeError("The Mac preview needs a private prefix folder, not a link to another Wine install.")
    env.update(WINEPREFIX=prefix, WINEDLLOVERRIDES=overrides)
    env.setdefault("WINEDEBUG", "-all")
    return env


def command(args):
    args = list(args)
    if args == ["createprefix"]:
        args = ["wineboot", "-u"]
    return [wine_path(), *args]


def runtime_id():
    exe = wine_path()
    return "mac-wine:" + hashlib.sha256(f"{exe}:{os.stat(exe).st_mtime_ns}".encode()).hexdigest()


def ashita_runtime(prefix):
    """Check for x86 VC libraries. Wine's built-in fallback can lack Ashita's regex export."""
    directory = Path(prefix, "drive_c", "windows", "syswow64")
    for name in ("msvcp140.dll", "vcruntime140.dll"):
        try:
            with (directory / name).open("rb") as stream:
                header = stream.read(128)
                if (len(header) != 128 or not header.startswith(b"MZ")
                        or b"Wine builtin DLL" in header or b"Wine placeholder DLL" in header):
                    return False
                offset = int.from_bytes(header[60:64], "little")
                if not 64 <= offset <= 1024 * 1024:
                    return False
                stream.seek(offset)
                if stream.read(6) != b"PE\x00\x00\x4c\x01":
                    return False
        except OSError:
            return False
    return True


def stop_game(kit, run=subprocess.run):
    # No system-wide kill by name. Stop only this kit's private Wine session.
    if not os.path.isdir(os.path.join(kit, "prefix", "drive_c")):
        return
    server = os.path.join(os.path.dirname(wine_path()), "wineserver")
    if not os.path.isfile(server):
        raise RuntimeError("Wine's wineserver is missing. Close this game's window manually.")
    run([server, "-k"], env=wine_env(kit, os.environ, ""), timeout=15, capture_output=True, check=True)
