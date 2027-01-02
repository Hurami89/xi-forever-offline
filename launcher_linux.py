"""Linux and Steam Deck support for the XI: Forever Offline launcher (no GUI code here, so it can be tested on its own).

On Linux the game server, the database (MariaDB's own Linux build) and the launcher run natively. Only the game itself
(PlayOnline, FINAL FANTASY XI, Ashita, xiloader and our addons) is a Windows program: it runs through Proton, started
with umu (the standard way to run Proton outside Steam, also used by Lutris and Heroic). Everything stays inside the
install folder:

    proton/GE-Proton<version>/   Proton itself (GE-Proton, downloaded at setup)
    proton/umu/umu-run           umu (a small Python program)
    proton/runtime/              the Steam Linux Runtime umu downloads the first time
    prefix/                      the game's own Windows "drive" (a Wine prefix): nothing else uses it

PlayOnline and FINAL FANTASY XI are registered inside that prefix only, from the registry and COM data Ashita ships for
its Sandbox plugin (config/sandbox/sandbox.registry.ini). So there is no administrator prompt and no switching of the
registry before and after playing, as there is on Windows.
"""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

IS_LINUX = sys.platform.startswith("linux")
PROTON_DIR = "proton"
PREFIX_DIR = "prefix"
UMU_RELATIVE = os.path.join(PROTON_DIR, "umu", "umu-run")
PREFIX_STAMP = "xiforever-prefix.json"
REGISTRY_FILE = "xiforever-game.reg"
DESKTOP_ID = "xi-forever-offline"
APP_NAME = "XI: Forever Offline"


# ----- what machine is this -----
def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def is_steam_deck(os_release=None, board=None, env=None):
    """True on a Steam Deck (SteamOS, or another system on Deck hardware: boards Jupiter = LCD, Galileo = OLED)."""
    import launcher_steam_frame as sf
    if sf.is_steam_frame(os_release=os_release, board=board, env=env):
        return False
    env = os.environ if env is None else env
    if env.get("SteamDeck") == "1":
        return True
    text = _read("/etc/os-release") if os_release is None else os_release
    if re.search(r"(?m)^ID=\"?steamos\"?\s*$", text):
        return True
    board = _read("/sys/class/dmi/id/board_name") if board is None else board
    return board.strip() in ("Jupiter", "Galileo")


def in_game_mode(env=None):
    """True when started from Steam's Game Mode (gamescope) on the Deck: Steam sets SteamGamepadUI."""
    env = os.environ if env is None else env
    return env.get("SteamGamepadUI") == "1" or env.get("XDG_CURRENT_DESKTOP", "").lower() == "gamescope"


def fix_frozen_environment(env=None):
    """The packaged launcher (PyInstaller) points LD_LIBRARY_PATH at its own unpacked libraries. Programs it starts
    (MariaDB, the servers, Python for umu, Proton) must see the system's libraries instead, so put back the value from
    before (LD_LIBRARY_PATH_ORIG), or remove it. The launcher itself already loaded what it needs."""
    env = os.environ if env is None else env
    if not getattr(sys, "frozen", False) and env is os.environ:
        return
    for name in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
        orig = env.get(name + "_ORIG")
        if orig is not None:
            env[name] = orig
        elif name == "LD_LIBRARY_PATH":
            env.pop(name, None)


# ----- processes (Linux /proc, macOS psutil) -----
IS_MAC = sys.platform == "darwin"


class _MacPid(int):
    """Keep the process identity from discovery through SIGTERM and SIGKILL, even if the PID is reused."""
    def __new__(cls, proc):
        pid = int.__new__(cls, proc.pid)
        pid.process = proc
        return pid


def _mac_live(proc):
    import psutil
    uid = os.getuid()
    ids = proc.uids()
    return (proc.pid > 1 and proc.pid != os.getpid() and ids.real == ids.effective == uid
            and proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE)


def _mac_from_kit(proc, exe, argv, kit):
    """Find processes from this install even after they have lost their parent launcher."""
    import launcher_core as core
    name = os.path.basename(exe)
    if name in core.SERVERS:
        return os.path.realpath(exe) == os.path.realpath(os.path.join(kit, "server", name))
    if any(matches(image, name, argv) for image in ("xiloader", "Ashita-cli", "pol")):
        prefix = proc.environ().get("WINEPREFIX")
        return bool(prefix) and os.path.realpath(prefix) == os.path.realpath(prefix_path(kit))
    if os.path.realpath(exe) != os.path.realpath(sys.executable):
        return False
    if core.FROZEN:
        return True
    args = argv[2:] if argv[1:2] == ["-u"] else argv[1:]
    return bool(args) and os.path.isabs(args[0]) and os.path.realpath(args[0]) in (
        os.path.realpath(os.path.join(kit, "launcher_gui.pyw")),
        os.path.realpath(os.path.join(kit, "squad-chat", "squad_chat.py")))


def _mac_table():
    """Current user's launcher children and this kit's detached servers, helpers and Wine clients."""
    import psutil
    import launcher_core as core
    rows, roots = [], {os.getpid()}
    for pid in psutil.pids():
        if pid <= 1 or pid == os.getpid():
            continue
        try:
            proc = psutil.Process(pid)
            if not _mac_live(proc):
                continue
            ppid, exe, argv = proc.ppid(), proc.exe(), proc.cmdline()
            rows.append((_MacPid(proc), ppid, os.path.basename(exe), argv))
            if ppid != os.getpid() and _mac_from_kit(proc, exe, argv, core.KIT_DIR):
                roots.add(pid)
        except (OSError, psutil.Error):              # exited or inaccessible
            continue
    keep = roots.copy()
    for root in roots:
        keep.update(descendants(root, rows))
    return [row for row in rows if row[0] in keep]


def _proc_table(*, strict=False):
    """Live (pid, ppid, comm, argv) rows. Never infer a safe logout from an incomplete strict scan."""
    if IS_MAC:
        return _mac_table()
    out = []
    try:
        names = os.listdir("/proc")
        if strict and not any(name.isdigit() for name in names):
            raise OSError("No process information in /proc")
    except OSError:
        if strict:
            raise
        return out
    for name in names:
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            with open(f"/proc/{pid}/stat", "rb") as handle:
                stat = handle.read().decode("utf-8", "replace")
            # comm can contain spaces and parentheses. The state follows its final ')'.
            end = stat.rindex(")")
            comm = stat[stat.index("(") + 1:end]
            fields = stat[end + 1:].split()
            if fields[0] in ("Z", "X", "x"):  # exited, awaiting collection by the parent
                continue
            ppid = int(fields[1])
            with open(f"/proc/{pid}/cmdline", "rb") as handle:
                argv = [part.decode("utf-8", "replace") for part in handle.read().split(b"\0") if part]
        except (FileNotFoundError, ProcessLookupError):
            continue  # exited since listdir
        except (OSError, ValueError, IndexError):
            if strict:
                raise
            continue
        out.append((pid, ppid, comm, argv))
    return out


def _names_for(image):
    low = image.lower()
    base = low[:-4] if low.endswith(".exe") else low
    return {base, base + ".exe"}


def matches(image, comm, argv):
    """A process is `image` (xi_map, xiloader...) when its short name or its program file is that name. Wine shows a
    Windows program as e.g. 'xiloader.exe' (short names are cut at 15 letters)."""
    wanted = _names_for(image)
    if IS_MAC:
        # Wine may put the whole Windows path in argv[0], or after the Wine loader. Never split at spaces.
        if comm.lower() in wanted:
            return True
        count = 2 if comm.lower() in ("wine", "wine64", "wine-preloader", "wine64-preloader") else 1
        return any(re.split(r"[\\/]", arg.strip('"'))[-1].lower() in wanted for arg in argv[:count])
    if comm.lower() in {name[:15] for name in wanted}:
        return True
    if argv:
        first = re.split(r"[\\/]", argv[0])[-1].lower()
        if first in wanted:
            return True
        if first in ("wine", "wine64", "wine-preloader", "wine64-preloader", "wineloader", "wineloader64"):
            for arg in argv[1:]:
                if re.split(r"[\\/]", arg)[-1].lower() in wanted:
                    return True
    return False


def pids_named(image, table=None):
    me = os.getpid()
    return [pid for pid, _pp, comm, argv in (_proc_table() if table is None else table)
            if pid != me and matches(image, comm, argv)]


def pids_where(test, table=None):
    """Processes whose command line (a list) passes test(argv)."""
    me = os.getpid()
    return [pid for pid, _pp, _comm, argv in (_proc_table() if table is None else table) if pid != me and test(argv)]


def descendants(pid, table=None):
    table = _proc_table() if table is None else table
    children = {}
    for p, pp, _c, _a in table:
        children.setdefault(pp, []).append(p)
    out, todo = [], [pid]
    while todo:
        for child in children.get(todo.pop(), []):
            if child not in out:
                out.append(child)
                todo.append(child)
    return out


def signal_pids(pids, sig):
    if IS_MAC:
        import psutil
        for pid in pids:
            try:
                if isinstance(pid, _MacPid) and _mac_live(pid.process):
                    pid.process.send_signal(sig)    # checks for PID reuse again
            except (OSError, psutil.Error):
                pass
        return
    for pid in pids:
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass


def alive(pid):
    if IS_MAC:
        import psutil
        try:
            return _mac_live(pid.process if isinstance(pid, _MacPid) else psutil.Process(pid))
        except (OSError, ValueError, psutil.Error):
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:                                   # a finished child we never waited for is gone too
        with open(f"/proc/{pid}/stat", "rb") as handle:
            return b") Z " not in handle.read()
    except OSError:
        return False


def stop_pids(pids, grace=4.0, sleep=time.sleep):
    """SIGTERM, then SIGKILL whatever is still there after `grace` seconds."""
    pids = [p for p in pids if p != os.getpid()]
    if IS_MAC:
        # A raw PID (e.g. from a lock file) must belong to the same install before it can be signalled.
        raw = {p for p in pids if not isinstance(p, _MacPid)}
        if raw:
            pids = [p for p in pids if isinstance(p, _MacPid)] + [p for p, *_ in _mac_table() if p in raw]
    signal_pids(pids, signal.SIGTERM)
    waited = 0.0
    while waited < grace and any(alive(p) for p in pids):
        sleep(0.2)
        waited += 0.2
    signal_pids([p for p in pids if alive(p)], signal.SIGKILL)


def kill_tree(pid, grace=4.0):
    """Stops a process and everything it started (the packaged helpers are a starter and the real program)."""
    if IS_MAC:
        table = _mac_table()
        root = next((p for p, *_ in table if p == pid), None)
        if root is not None:
            stop_pids([root] + descendants(root, table), grace)
        return
    stop_pids([pid] + descendants(pid), grace)


# ----- one launcher at a time -----
def lock_path(kit):
    return os.path.join(kit, "logs", "launcher.lock")


def take_lock(kit):
    """Locks the install for this launcher. Returns the open lock (keep it until the launcher closes) or None when
    another launcher holds it. The lock goes away by itself when that launcher's process ends, even after a crash."""
    import fcntl
    os.makedirs(os.path.dirname(lock_path(kit)), exist_ok=True)
    fd = os.open(lock_path(kit), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    os.ftruncate(fd, 0)
    os.write(fd, str(os.getpid()).encode())
    return fd


def lock_holder(kit):
    """The process id written by the launcher that holds the lock, or None."""
    try:
        return int(_read(lock_path(kit)).strip() or 0) or None
    except ValueError:
        return None


# ----- Windows paths for the game -----
def windows_path(path):
    """A Linux path as the game sees it inside Proton: Z: is the whole Linux file system."""
    return "Z:" + os.path.abspath(path).replace("/", "\\")


# ----- Proton and umu -----
def proton_root(kit):
    return os.path.join(kit, PROTON_DIR)


def installed_proton(kit, version=None):
    """The folder of the newest (or the named) Proton in proton/, or None."""
    root = proton_root(kit)
    try:
        names = [n for n in os.listdir(root) if os.path.isfile(os.path.join(root, n, "proton"))]
    except OSError:
        return None
    if version:
        names = [n for n in names if n == version]
    if not names:
        return None
    names.sort(key=lambda n: [int(x) for x in re.findall(r"\d+", n)] or [0])
    return os.path.join(root, names[-1])


def umu_path(kit):
    path = os.path.join(kit, UMU_RELATIVE)
    return path if os.path.isfile(path) else None


def host_python(which=shutil.which, run=subprocess.run):
    """A Python 3.10 or newer on this system (umu needs one), or None."""
    for name in ("python3", "python"):
        exe = which(name)
        if not exe:
            continue
        try:
            out = run([exe, "-c", "import sys; print(sys.version_info[0] * 100 + sys.version_info[1])"],
                      capture_output=True, text=True, errors="replace", timeout=10)
            if int((out.stdout or "0").strip() or 0) >= 310:
                return exe
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    return None


def umu_command(kit, args, python=None):
    """The command that runs umu-run with args: the system's Python, or the packaged launcher's own (--run)."""
    umu = umu_path(kit)
    if not umu:
        raise RuntimeError("Proton's starter (umu) is not installed yet: run the setup again, or OPTIONS > Get more > umu.")
    python = python if python is not None else host_python()
    if python:
        return [python, umu] + list(args)
    if getattr(sys, "frozen", False):
        return [sys.executable, "--run", umu] + list(args)
    return [sys.executable, umu] + list(args)


def prefix_path(kit):
    return os.path.join(kit, PREFIX_DIR)


# (2026-12-10, Zadagast) Discord Rich Presence (the discordpresence add-on): GE-Proton's Wine Discord RPC Bridge looks
# for the Discord app's socket in these places under XDG_RUNTIME_DIR. The runtime's container shows the game only
# part of that folder, and not where the Snap, Flatpak and Vesktop apps keep theirs, so the bridge finds no Discord.
DISCORD_SOCKET_DIRS = ("snap.discord", "snap.discord-canary", os.path.join("app", "com.discordapp.Discord"),
                       os.path.join(".flatpak", "com.discordapp.Discord", "xdg-run"),
                       os.path.join(".flatpak", "dev.vencord.Vesktop", "xdg-run"))


def discord_socket_paths(env=None, exists=os.path.exists):
    """Where a running Discord app has its socket: the folders of DISCORD_SOCKET_DIRS that are there, and the native
    app's discord-ipc-0 to -9 in XDG_RUNTIME_DIR itself. Empty without XDG_RUNTIME_DIR or without Discord."""
    env = os.environ if env is None else env
    run = env.get("XDG_RUNTIME_DIR") or ""
    if not run:
        return []
    found = [os.path.join(run, name) for name in DISCORD_SOCKET_DIRS]
    found += [os.path.join(run, "discord-ipc-%d" % i) for i in range(10)]
    return [path for path in found if exists(path)]


def proton_game_share(kit, share_parent=False):
    """Give pressure-vessel the resolved game directory on secondary Linux mounts.

    A setup needing S: to start one level higher may opt in to sharing sibling folders with
    proton_share_game_parent. Never expand to a mount root. Colons would add extra shares.
    """
    import posixpath
    path = os.path.realpath(kit)
    if ":" in path or "\n" in path or "\r" in path:
        return None
    below_drive = r"/(?:mnt/[^/]+|(?:run/)?media/[^/]+/[^/]+)/.+"
    parent = posixpath.dirname(path)
    # An admin-mounted /media/<volume>/<kit> has no username component.
    # Require a real mount there to distinguish /media/<user>/<volume>.
    if not re.fullmatch(below_drive, path) and not (
            re.fullmatch(r"/media/[^/]+", parent) and os.path.ismount(parent)):
        return None
    if os.path.ismount(path):
        return None
    if share_parent is True and re.fullmatch(below_drive, parent) and not os.path.ismount(parent):
        return parent
    return path


def game_env(kit, cfg, base=None):
    """The environment for umu: our prefix, our Proton, umu's runtime inside the install folder."""
    env = dict(os.environ if base is None else base)
    fix_frozen_environment(env)
    if IS_MAC:
        import launcher_macos
        return launcher_macos.wine_env(kit, env, VC_OVERRIDES)
    import launcher_steam_frame as sf
    if sf.is_steam_frame() or (cfg or {}).get("steam_frame"):
        return sf.frame_proton_env(kit, cfg, base=base)
    proton = installed_proton(kit, cfg.get("proton_version"))
    if not proton:
        raise RuntimeError("Proton is not installed yet: run the setup again, or OPTIONS > Get more > GE-Proton.")
    env.update({
        "WINEPREFIX": prefix_path(kit),
        "PROTONPATH": proton,
        "GAMEID": "umu-default",
        "STORE": "none",
        "PROTON_NO_D8VK": "1",
        "UMU_FOLDERS_PATH": os.path.join(proton_root(kit), "runtime"),
        "WINEDEBUG": env.get("WINEDEBUG", "-all"),
        # Microsoft's own C++ runtime first when it is in the prefix (ensure_vc_runtime puts it there), Wine's own
        # otherwise. (2026-11-27, Xcthol: Wine's msvcp140 has no _Xregex_error, so the add-on host stopped every add-on)
        "WINEDLLOVERRIDES": ";".join(x for x in (env.get("WINEDLLOVERRIDES", ""), VC_OVERRIDES) if x),
    })
    # (2026-12-02, Alis: crackling, stuttering sound on the Steam Deck) a larger PulseAudio/PipeWire buffer for Wine's
    # sound, the usual cure; an own value (the environment, or proton_env below) wins
    env.setdefault("PULSE_LATENCY_MSEC", "60")
    # (2026-12-09, Dexee, Aldroen, Asanda Nima, Red) GE-Proton 11-15 runs the game through D8VK (DirectX 8 on Vulkan) by
    # default, and that crashes on zone changes with nothing in any log. Its own wined3d neither crashes nor leaks
    # memory, so that is the default now; "proton_env": {"PROTON_NO_D8VK": "0"} in config.json brings D8VK back.
    env.setdefault("PROTON_NO_D8VK", "1")
    # (2026-12-10, Zadagast) the Discord app's socket, visible inside the container (see DISCORD_SOCKET_DIRS); what is
    # shared already (the environment, or proton_env below) stays
    shared = [p for p in env.get("PRESSURE_VESSEL_FILESYSTEMS_RW", "").split(":") if p]
    # Keep libraries supplied by Steam (e.g. the player's game on a second
    # disk), and include a linked kit's real location as well as its alias.
    # Library paths use the same colon delimiter as pressure-vessel.
    libraries = [p for p in env.get("STEAM_COMPAT_LIBRARY_PATHS", "").split(":") if p]
    resolved = os.path.realpath(kit)
    if not os.path.ismount(resolved):
        for path in (os.path.abspath(kit), resolved):
            if not any(c in path for c in ":\n\r") and path not in libraries:
                libraries.append(path)
    if libraries:
        env["STEAM_COMPAT_LIBRARY_PATHS"] = ":".join(libraries)
    # Some Steam runtimes do not make STEAM_COMPAT_LIBRARY_PATHS visible to Wine.
    game = proton_game_share(kit, cfg.get("proton_share_game_parent"))
    if game and game not in shared:
        shared.append(game)
    shared += [p for p in discord_socket_paths(env) if p not in shared]
    if shared:
        env["PRESSURE_VESSEL_FILESYSTEMS_RW"] = ":".join(shared)
    # (2026-12-13, Zadagast) DLSS 5 (launcher_dlss5) puts Windows DLLs into Ashita's bootloader folder: dgVoodoo's
    # d3d8.dll and ReShade's dxgi.dll beside xiloader.exe, ReShade's dxgi.dll and OptiScaler's winmm.dll beside the DLSS 5
    # Feed host (host64\). Wine uses its own d3d8 and winmm unless told to take the one beside the program first; where
    # there is none it still falls back to its own. NVIDIA's DLSS needs Proton's NVAPI, which is off by default.
    # d3dcompiler_47: Microsoft's shader compiler in the prefix (prepare_dlss5), which ReShade needs for the DLSS 5 effect.
    if os.path.isfile(os.path.join(kit, DLSS5_STATE)):
        env["WINEDLLOVERRIDES"] = ";".join(x for x in (env.get("WINEDLLOVERRIDES", ""), DLSS5_OVERRIDES) if x)
        env.setdefault("PROTON_ENABLE_NVAPI", "1")
    if cfg.get("proton_log"):
        env["PROTON_LOG"] = "1"
        env["PROTON_LOG_DIR"] = os.path.join(kit, "logs")
        env["UMU_LOG"] = "1"
    for key, value in (cfg.get("proton_env") or {}).items():    # extra switches a tester can try in config.json
        env[str(key)] = str(value)
    return env


def run_windows(kit, cfg, args, cwd=None, log_file=None, wait=True, timeout=None, popen=subprocess.Popen):
    """Runs a Windows program (or a Wine tool such as regedit) through umu in our prefix. wait=False returns the
    process; otherwise its exit code."""
    if IS_MAC:
        import launcher_macos
        cmd = launcher_macos.command(args)
    else:
        import launcher_steam_frame as sf
        if sf.is_steam_frame() or (cfg or {}).get("steam_frame"):
            return sf.run_windows(kit, cfg, args, cwd=cwd, log_file=log_file, wait=wait, timeout=timeout, popen=popen)
        cmd = umu_command(kit, args)
    proc = popen(cmd, cwd=cwd or kit, env=game_env(kit, cfg), stdin=subprocess.DEVNULL,
                 stdout=log_file or subprocess.DEVNULL, stderr=subprocess.STDOUT if log_file else subprocess.DEVNULL,
                 start_new_session=True)
    if not wait:
        return proc
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc.pid)
        raise RuntimeError(f"{os.path.basename(args[0])} did not finish in {timeout} seconds.")


# ----- registering the game inside the prefix -----
def _expand(pattern):
    """'(PlayOnline|PlayOnlineUS)\\\\InstallFolder$' -> ['PlayOnline\\InstallFolder', 'PlayOnlineUS\\InstallFolder']
    (the section names in Ashita's sandbox.registry.ini are patterns)."""
    pattern = pattern.rstrip("$")
    match = re.search(r"\(([^()]*)\)", pattern)
    if match:
        out = []
        for choice in match.group(1).split("|"):
            out += _expand(pattern[:match.start()] + choice + pattern[match.end():])
        return out
    text = pattern.replace("\\\\", "\0").replace("\\", "").replace("\0", "\\")
    return [text]


def parse_sandbox_registry(text):
    """Ashita's sandbox.registry.ini -> [(key, [(name, kind, value)])]; kind is 'sz' or 'dword', name '' is the
    default value. Keys are relative: PlayOnline keys go under Software, CLSID keys under Software\\Classes."""
    out, current = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = []
            for key in _expand(line[1:-1]):
                out.append((key, current))
            continue
        if current is None or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        name = "" if name == "@" else name.strip('"')
        value = value.strip()
        if value.lower().startswith("dword:"):
            current.append((name, "dword", int(value[6:], 16)))
        else:
            current.append((name, "sz", value[1:-1] if len(value) >= 2 and value[0] == value[-1] == '"' else value))
    return out


FALLBACK_REGISTRY = r"""
[(PlayOnline|PlayOnlineUS|PlayOnlineEU)\\InstallFolder$]
0001="{FFXI_PATH}"
1000="{POL_PATH}"
[CLSID\\\{3501F5DD-7894-42DF-866A-A2B6527D8049\}\\InprocServer32$]
@="{POL_PATH}\viewer\com\polcore.dll"
ThreadingModel="Apartment"
[CLSID\\\{07974581-0DF6-4EF0-BD05-604B3ADA9BE9\}\\InprocServer32$]
@="{POL_PATH}\viewer\com\polcore.dll"
ThreadingModel="Apartment"
[CLSID\\\{E5966FB3-C97B-42EB-84BF-37F95EE54A9F\}\\InprocServer32$]
@="{POL_PATH}\viewer\com\polcoreeu.dll"
ThreadingModel="Apartment"
[CLSID\\\{989D790D-6236-11D4-80E9-00105A81E890\}\\InprocServer32$]
@="{FFXI_PATH}\ffxi.dll"
[CLSID\\\{0DF0E951-D03C-4A94-90EF-40AE60668F5F\}\\InprocServer32$]
@="{FFXI_PATH}\ffxi.dll"
[CLSID\\\{1027DC46-750D-4B1F-8834-1D25B8BEBAB8\}\\InprocServer32$]
@="{FFXI_PATH}\ffximain.dll"
"""


def _reg_string(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def registry_file_text(sandbox_text, paths):
    """A .reg file (for the 32-bit regedit inside the prefix) that registers PlayOnline and FFXI at `paths`
    (pol, ffxi, common, tetra: Windows paths)."""
    fill = {"{POL_PATH}": paths["pol"], "{FFXI_PATH}": paths["ffxi"], "{COMMON_PATH}": paths.get("common", ""),
            "{TETRA_PATH}": paths.get("tetra", "")}
    lines = ["Windows Registry Editor Version 5.00", ""]
    for key, values in parse_sandbox_registry(sandbox_text):
        root = "HKEY_LOCAL_MACHINE\\Software\\Classes\\" if key.upper().startswith("CLSID\\") else "HKEY_LOCAL_MACHINE\\Software\\"
        lines.append(f"[{root}{key}]")
        for name, kind, value in values:
            label = "@" if name == "" else _reg_string(name)
            if kind == "dword":
                lines.append(f"{label}=dword:{value:08x}")
            else:
                for marker, real in fill.items():
                    value = value.replace(marker, real)
                lines.append(f"{label}={_reg_string(value)}")
        lines.append("")
    return "\r\n".join(lines) + "\r\n"


def sandbox_registry_text(ashita_dir):
    text = _read(os.path.join(ashita_dir, "config", "sandbox", "sandbox.registry.ini"))
    return text if "InstallFolder" in text else FALLBACK_REGISTRY


def game_paths(cfg, kit):
    """Windows paths for the registry: PlayOnline, FFXI, Common Files, TetraMaster."""
    ffxi = cfg["ffxi_client_dir"]
    pol = cfg.get("pol_dir") or os.path.join(os.path.dirname(os.path.normpath(ffxi)), "PlayOnlineViewer")
    tetra = os.path.join(os.path.dirname(os.path.normpath(ffxi)), "TetraMaster")
    return {"pol": windows_path(pol), "ffxi": windows_path(ffxi), "tetra": windows_path(tetra),
            "common": "C:\\Program Files (x86)\\Common Files"}


DLSS5_STATE = "dlss5.json"          # launcher_dlss5.STATE_FILE: there while DLSS 5 is installed
DLSS5_PROTON_STAMP = "xiforever-dlss5.json"     # launcher_dlss5_linux.PROTON_STAMP
DLSS5_OVERRIDES = "d3d8,dxgi,winmm,d3dcompiler_47=n,b"
VC_OVERRIDES = "msvcp140,msvcp140_1,msvcp140_2,vcruntime140,vcruntime140_1,concrt140=n,b"
VC_RUNTIME_URL = "https://aka.ms/vc14/vc_redist.x86.exe"     # the game and Ashita are 32-bit
VC_STAMP = "xiforever-vcrun.json"


def ensure_vc_runtime(kit, cfg, log=print, run=None, fetch=None):
    """Installs Microsoft's 32-bit Visual C++ runtime into the prefix once (what winetricks vcrun2022 does). Wine's own
    msvcp140 lacks some functions: Ashita's add-on host calls std::_Xregex_error and Wine stopped it with "unimplemented
    function" (2026-11-27, Xcthol, GE-Proton11-11). Returns True when it was installed now; a failure is only logged,
    PLAY goes on with Wine's own runtime, and the next PLAY tries again."""
    stamp = os.path.join(prefix_path(kit), VC_STAMP)
    if IS_MAC:
        import launcher_macos
    if os.path.isfile(stamp):
        if not IS_MAC or launcher_macos.ashita_runtime(prefix_path(kit)):
            return False
        log("The 32-bit Visual C++ libraries for Ashita are missing. Retrying installation.")
    run = run or (lambda args, **kw: run_windows(kit, cfg, args, **kw))
    import launcher_thirdparty as tp
    exe = os.path.join(kit, "downloads", "vc_redist.x86.exe")
    try:
        log("Installing Microsoft's Visual C++ runtime into the game's Windows folder (once, about 15 MB)...")
        tp.download_file(VC_RUNTIME_URL, exe, log=log, fetch=fetch)
        os.makedirs(os.path.join(kit, "logs"), exist_ok=True)
        with open(os.path.join(kit, "logs", "proton-setup.log"), "ab") as out:
            code = run([exe, "/install", "/quiet", "/norestart"], log_file=out, timeout=900)
        if IS_MAC and not launcher_macos.ashita_runtime(prefix_path(kit)):
            raise RuntimeError("32-bit Visual C++ libraries were not found in this Wine folder. Lua add-ons may fail")
        # POSIX process status retains only the low byte. On a Mac, also require the installed x86 files.
        if code not in (0, None, 1638, 3010) and not (IS_MAC and code in (1638 & 255, 3010 & 255)):
            raise RuntimeError(f"its installer ended with code {code}")
    except Exception as problem:
        log(f"The Visual C++ runtime could not be installed ({problem}); Wine's own is used. PLAY tries again next time.")
        return False
    finally:
        try:
            os.remove(exe)
        except OSError:
            pass
    with open(stamp, "w", encoding="utf-8") as handle:
        json.dump({"url": VC_RUNTIME_URL, "code": code}, handle)
    return True


def prepare_dlss5(kit, cfg, log=print, fetch=None):
    """(2026-12-13, Zadagast) Proton as DLSS 5 needs it while it is installed (launcher_dlss5_linux.prepare_proton: Wine's
    own names hidden from dgVoodoo, Microsoft's shader compiler in the prefix), and as it came once it is removed.
    At every PLAY, before anything runs in the prefix: a Proton update brings its own files back."""
    if IS_MAC:
        return
    proton = installed_proton(kit, cfg.get("proton_version"))
    installed = os.path.isfile(os.path.join(kit, DLSS5_STATE))
    if not installed:
        try:
            patched = any(os.path.isfile(os.path.join(proton_root(kit), n, DLSS5_PROTON_STAMP)) for n in os.listdir(proton_root(kit)))
        except OSError:
            patched = False
        if not patched and not os.path.isdir(os.path.join(kit, "downloads", "dlss5")):
            return                      # DLSS 5 was never installed here: nothing to put back
    import launcher_dlss5_linux
    launcher_dlss5_linux.prepare_proton(kit, proton, prefix_path(kit), installed, log=log, fetch=fetch)
    if installed:                       # (2026-12-14) a newer pinned feeder build reaches an existing install
        try:
            with open(os.path.join(kit, DLSS5_STATE), encoding="utf-8") as handle:
                bootloader = str(json.load(handle).get("bootloader", ""))
        except (OSError, ValueError, AttributeError):       # a dlss5.json that is no object never stops PLAY
            bootloader = ""
        if bootloader and os.path.isfile(os.path.join(bootloader, "dlss5-feed.cfg")):
            launcher_dlss5_linux.update_feeder(kit, bootloader, log=log, fetch=fetch)


def prefix_state(kit):
    try:
        with open(os.path.join(prefix_path(kit), PREFIX_STAMP), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def wanted_state(kit, cfg):
    paths = game_paths(cfg, kit)
    registry = hashlib.sha256(sandbox_registry_text(cfg.get("ashita_dir", "")).encode()).hexdigest()
    if IS_MAC:
        import launcher_macos
        return {"paths": paths, "wine": launcher_macos.runtime_id(), "registry": registry}
    return {"paths": paths, "proton": os.path.basename(installed_proton(kit, cfg.get("proton_version")) or ""),
            "registry": registry}


def prepare_prefix(kit, cfg, log=print, run=None, fetch=None):
    """Makes the prefix (first time) and registers the game in it. Done again only when the game folder, Proton or
    Ashita's registry data changed, so PLAY normally skips it. Then Microsoft's C++ runtime, once (ensure_vc_runtime).
    Returns True when something was done."""
    run = run or (lambda args, **kw: run_windows(kit, cfg, args, **kw))
    if not IS_MAC:
        import launcher_steam_frame as sf
        if sf.is_steam_frame() or (cfg or {}).get("steam_frame"):
            return sf.prepare_prefix(kit, cfg, log=log, run=run, fetch=fetch)
    want = wanted_state(kit, cfg)
    prepare_dlss5(kit, cfg, log=log, fetch=fetch)
    regedit = os.path.join(prefix_path(kit), "drive_c", "windows", "syswow64", "regedit.exe")
    # Proton can create drive_c before its first run fails or is interrupted.
    # Retry in place without removing the player's prefix or installed files.
    pending = os.path.join(prefix_path(kit), "xiforever-proton.pending")
    creating = (not os.path.isdir(os.path.join(prefix_path(kit), "drive_c"))
                or (not IS_MAC and os.path.isfile(pending)))
    if (not creating and prefix_state(kit) == want
            and (not IS_MAC or os.path.isfile(regedit))):
        return ensure_vc_runtime(kit, cfg, log=log, run=run, fetch=fetch)
    os.makedirs(prefix_path(kit), exist_ok=True)
    os.makedirs(os.path.join(kit, "logs"), exist_ok=True)
    with open(os.path.join(kit, "logs", "proton-setup.log"), "ab") as out:
        if creating:
            log("Creating a private Wine folder..." if IS_MAC else
                "Making the game's Windows folder (Proton's first start downloads its runtime, a few minutes)...")
            if not IS_MAC:
                with open(pending, "a"):
                    pass
            code = run(["createprefix"], log_file=out, timeout=1800)
            if IS_MAC and (code not in (0, None) or not os.path.isdir(os.path.join(prefix_path(kit), "drive_c"))):
                raise RuntimeError(f"Wine could not create the game folder (code {code}). See logs/proton-setup.log.")
            if code not in (0, None) or not os.path.isdir(os.path.join(prefix_path(kit), "drive_c")):
                raise RuntimeError(f"Proton could not finish creating the game's Windows folder (code {code}). "
                                   "Press PLAY to retry. See logs/proton-setup.log.")
        if IS_MAC and not os.path.isfile(regedit):
            raise RuntimeError("Ashita needs 32-bit Wine support. Select a macOS Wine build with WoW64. "
                               "The private Wine folder has no 32-bit regedit.exe.")
        log("Registering PlayOnline and FINAL FANTASY XI inside it...")
        reg = os.path.join(prefix_path(kit), REGISTRY_FILE)
        with open(reg, "w", encoding="utf-16", newline="") as handle:
            handle.write(registry_file_text(sandbox_registry_text(cfg.get("ashita_dir", "")), want["paths"]))
        tool = regedit if os.path.isfile(regedit) else "regedit"        # 32-bit regedit: the game is 32-bit
        code = run([tool, "/S", windows_path(reg)], log_file=out, timeout=300)
        if IS_MAC and code not in (0, None):
            raise RuntimeError(f"Wine could not run the 32-bit registry import (code {code}). Check WoW64 and logs/proton-setup.log.")
        if code not in (0, None):
            raise RuntimeError(f"Registering the game in Proton failed (code {code}); see logs/proton-setup.log.")
    with open(os.path.join(prefix_path(kit), PREFIX_STAMP), "w", encoding="utf-8") as handle:
        json.dump(want, handle, indent=1)
    if creating and not IS_MAC:
        os.remove(pending)
    prepare_dlss5(kit, cfg, log=log, fetch=fetch)       # again: the prefix (and its Windows folder) may be new
    ensure_vc_runtime(kit, cfg, log=log, run=run, fetch=fetch)
    return True


# ----- starting the game -----
def start_game(kit, cfg, ashita_dir, boot, log_file, popen=subprocess.Popen):
    """Starts Ashita (Ashita-cli.exe <boot file>) through Proton. Returns umu's process: it stays until every program in
    the prefix has closed."""
    if not IS_MAC:
        import launcher_steam_frame as sf
        if sf.is_steam_frame() or (cfg or {}).get("steam_frame"):
            return sf.start_game(kit, cfg, ashita_dir, boot, log_file, popen=popen)
    cli = os.path.join(ashita_dir, "Ashita-cli.exe")
    if not os.path.isfile(cli):
        raise RuntimeError(f"Missing {cli}")
    return run_windows(kit, cfg, [cli, boot], cwd=ashita_dir, log_file=log_file, wait=False, popen=popen)


def uses_native_vr_client(kit, cfg=None):
    """True when Steam Frame should launch native ARM64 xi-on-anything instead of Proton."""
    if IS_MAC:
        return False
    import launcher_steam_frame as sf
    if sf.is_steam_frame() or (cfg or {}).get("steam_frame"):
        return sf.use_native_vr_client(kit, cfg)
    return False


def game_running(proc=None):
    """True while xiloader or native host64 runs, or while the launcher child process is still up."""
    if pids_named("xiloader") or pids_named("host64"):
        return True
    return proc is not None and proc.poll() is None


def stop_game(kit, cfg=None):
    """Ends every program in our prefix (wineserver -k through Proton's own wine)."""
    if IS_MAC:
        import launcher_macos
        return launcher_macos.stop_game(kit)
    import launcher_steam_frame as sf
    if sf.is_steam_frame() or (cfg or {}).get("steam_frame"):
        return sf.stop_game(kit, cfg=cfg)
    for pid in pids_named("xiloader") + pids_named("Ashita-cli"):
        signal_pids([pid], signal.SIGTERM)
    proton = installed_proton(kit)
    wineserver = os.path.join(proton, "files", "bin", "wineserver") if proton else None
    if wineserver and os.path.isfile(wineserver):
        env = dict(os.environ)
        fix_frozen_environment(env)
        env["WINEPREFIX"] = prefix_path(kit)
        try:
            subprocess.run([wineserver, "-k"], env=env, timeout=15, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            pass


# ----- Ashita on Linux -----
WINE_PLUGINS = ("winefix",)      # Ashita's own fix for a Wine hitch (PlayOnline polls network statistics every second)


def wine_plugin_lines(ashita_dir):
    return [f"/load {name}" for name in WINE_PLUGINS
            if os.path.isfile(os.path.join(ashita_dir, "plugins", name + ".dll"))]


def ensure_wine_plugins(manager):
    """Adds winefix to the launcher's Ashita script (core.ScriptManager) when it isn't there. Returns what was added."""
    added = []
    have = manager.enabled("plugin")
    for name in WINE_PLUGINS:
        if name not in have and os.path.isfile(os.path.join(manager.ashita, "plugins", name + ".dll")):
            manager.set("plugin", name, True)
            added.append(name)
    return added


SANDBOX_BEGIN = "; >>> XI: Forever Offline (Linux): Ashita's Sandbox finds the game"
SANDBOX_END = "; <<< XI: Forever Offline (Linux)"


def set_sandbox(boot_ini, cfg, on):
    """Optional (config.json "linux_sandbox": true): Ashita's Sandbox plugin answers the game's registry and COM
    questions itself, instead of the prefix's registry. A second way in, for testers, if registering doesn't work."""
    import launcher_core as core
    core.set_polplugin(boot_ini, "sandbox", on)
    with open(boot_ini, encoding="utf-8-sig", errors="replace") as handle:
        text = handle.read()
    begin, end = text.find(SANDBOX_BEGIN), text.find(SANDBOX_END)
    if begin >= 0 and end > begin:
        text = text[:begin].rstrip("\n") + "\n" + text[end + len(SANDBOX_END):].lstrip("\n")
    if on:
        ffxi = cfg["ffxi_client_dir"]
        pol = cfg.get("pol_dir") or os.path.join(os.path.dirname(os.path.normpath(ffxi)), "PlayOnlineViewer")
        text = (text.rstrip("\n") + f"\n\n{SANDBOX_BEGIN}\n[sandbox.paths]\ncommon = C:\\Program Files (x86)\\Common Files\n"
                f"pol    = {windows_path(pol)}\nffxi   = {windows_path(ffxi)}\n{SANDBOX_END}\n")
    with open(boot_ini, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(text)


# ----- Steam Deck screen -----
DECK_GRAPHICS = {"screen_w": 1280, "screen_h": 800, "menu_w": 1280, "menu_h": 800, "window_mode": 3,
                 "bg_w": 2048, "bg_h": 2048}      # the Deck's own screen, borderless; the "Balanced" background size


def deck_defaults(kit, boot_ini):
    """Steam Deck: the game at the Deck's screen size (graphics.json and the boot file). Returns the values."""
    import launcher_core as core
    values = core.load_graphics(kit, boot_ini if os.path.exists(boot_ini) else None)
    values.update(DECK_GRAPHICS)
    core.save_graphics(kit, values)
    if os.path.exists(boot_ini):
        core.apply_graphics(boot_ini, values)
    return values


# ----- the game copy (Linux: from a folder) -----
def find_game_parts(folder):
    """Given the folder a player picked (SquareEnix, FINAL FANTASY XI or the folder above SquareEnix), returns
    (ffxi, viewer) or (None, None). Looks one or two levels down, letter case ignored."""
    from launcher_game import main_dll

    def child(parent, name):
        try:
            for entry in os.listdir(parent):
                if entry.lower() == name.lower() and os.path.isdir(os.path.join(parent, entry)):
                    return os.path.join(parent, entry)
        except OSError:
            pass
        return None

    folder = os.path.normpath(folder or "")
    candidates = [folder, os.path.dirname(folder)]
    for base in list(candidates):
        for name in ("SquareEnix", "PlayOnline"):
            sub = child(base, name)
            if sub:
                candidates.append(sub)
                deeper = child(sub, "SquareEnix")
                if deeper:
                    candidates.append(deeper)
    for base in candidates:
        if os.path.isfile(main_dll(base)):          # the FFXI folder itself
            viewer = child(os.path.dirname(base), "PlayOnlineViewer")
            return base, viewer
        ffxi = child(base, "FINAL FANTASY XI")
        if ffxi and os.path.isfile(main_dll(ffxi)):
            return ffxi, child(base, "PlayOnlineViewer")
    return None, None


def detect_lang(viewer):
    """EU when PlayOnline's EU core is there, else US (the registry has entries for every language anyway)."""
    for root, _dirs, files in os.walk(viewer or ""):
        if "patchfiles" in root.lower():
            continue
        if any(f.lower() == "polcoreeu.dll" for f in files):
            return "EU"
    return "US"


def game_lang(cfg):
    """JP, US or EU for xiloader: the setup's choice when it is not US, else EU when the copy has only the EU core."""
    lang = (cfg.get("pol_lang") or "US").upper()
    if lang in ("JP", "EU"):
        return lang
    viewer = cfg.get("pol_dir") or os.path.join(os.path.dirname(os.path.normpath(cfg.get("ffxi_client_dir", ""))), "PlayOnlineViewer")
    if detect_lang(viewer) == "EU" and not any(f.lower() == "polcore.dll" for _r, _d, fs in os.walk(viewer)
                                               if "patchfiles" not in _r.lower() for f in fs):
        return "EU"
    return "US"


def apply_boot_lang(boot_ini, lang):
    """Keep the Proton profile in sync with the viewer while retaining the Linux return value."""
    import launcher_game
    launcher_game.apply_boot_lang(os.fspath(boot_ini), lang)
    return lang


# ----- menu entry and Steam -----
def desktop_entry_text(kit, exe):
    icon = os.path.join(kit, "assets", "ui", "icon.png")
    return ("[Desktop Entry]\nType=Application\nVersion=1.0\n"
            f"Name={APP_NAME}\nComment=Offline FINAL FANTASY XI with squad mates and a living world\n"
            f"Exec=\"{exe}\"\nPath={kit}\nIcon={icon}\nTerminal=false\nCategories=Game;RolePlaying;\n"
            "StartupWMClass=XI Forever Offline\n")


def launcher_exe(kit):
    """The program a menu entry or Steam starts: the packaged launcher, else the launcher started with Python."""
    if getattr(sys, "frozen", False):
        return sys.executable
    for name in ("XI-Forever-Offline", "XI Forever Offline"):
        if os.path.isfile(os.path.join(kit, name)):
            return os.path.join(kit, name)
    return os.path.join(kit, "xi-forever-offline.sh")


def install_desktop_entry(kit, home=None):
    """Adds XI: Forever Offline to the application menu (and so to Steam's 'Add a Non-Steam Game' list).
    Returns the .desktop file's path."""
    home = home or os.path.expanduser("~")
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    folder = os.path.join(data, "applications")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, DESKTOP_ID + ".desktop")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(desktop_entry_text(kit, launcher_exe(kit)))
    os.chmod(path, 0o755)
    desktop = os.path.join(home, "Desktop")
    if os.path.isdir(desktop):
        shutil.copy2(path, os.path.join(desktop, DESKTOP_ID + ".desktop"))
        os.chmod(os.path.join(desktop, DESKTOP_ID + ".desktop"), 0o755)
    return path


def steam_running():
    return bool(pids_named("steam"))


def open_steam_add_game(popen=subprocess.Popen):
    """Opens Steam's 'Add a Non-Steam Game' window, where XI: Forever Offline is now listed. False when Steam isn't
    there."""
    steam = shutil.which("steam")
    if not steam:
        return False
    env = dict(os.environ)
    fix_frozen_environment(env)
    popen([steam, "steam://addnonsteamgame"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
          start_new_session=True)
    return True


def open_path(path, popen=subprocess.Popen):
    """A folder, file or web page in the desktop's own program (xdg-open)."""
    env = dict(os.environ)
    fix_frozen_environment(env)
    if IS_MAC:
        return popen(["/usr/bin/open", path], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    opener = shutil.which("xdg-open") or shutil.which("gio")
    if not opener:
        raise RuntimeError("No program to open it with (xdg-open is missing).")
    args = [opener, path] if opener.endswith("xdg-open") else [opener, "open", path]
    popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def ask_in_window(root, title, text, yes="Yes", no="No"):
    """(2026-12-04, mark devlin: in Game Mode the launcher seemed stuck until PLAY was pressed a second time) Gamescope
    shows one window at a time, and a separate question box (the update offer) stayed behind the launcher, out of
    reach. In Game Mode the question is asked inside the launcher's own window instead. Returns True for yes."""
    import tkinter as tk
    try:        # (2026-12-15) in the launcher's crystal look, as its other boxes (launcher_dialogs.py)
        import launcher_dialogs
        return launcher_dialogs.ask(title, text, [(no, False), (yes, True)], kind="question", cancel=False,
                                    parent=root, inside=True) is True
    except Exception:
        pass
    answer = tk.IntVar(master=root, value=-1)
    shade = tk.Frame(root, bg="#000000")
    shade.place(relx=0, rely=0, relwidth=1, relheight=1)
    box = tk.Frame(shade, bg="#1b1712", highlightbackground="#c9a048", highlightthickness=2)
    box.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.8)
    tk.Label(box, text=title, bg="#1b1712", fg="#ffd27a", font=("TkDefaultFont", 16, "bold")).pack(anchor="w", padx=20,
                                                                                                    pady=(16, 6))
    tk.Label(box, text=text, bg="#1b1712", fg="#f0e6d2", justify="left", wraplength=int(root.winfo_width() * 0.7) or 800,
             font=("TkDefaultFont", 12)).pack(anchor="w", padx=20, pady=(0, 12))
    bar = tk.Frame(box, bg="#1b1712")
    bar.pack(anchor="e", padx=20, pady=(0, 16))
    for label, value in ((no, 0), (yes, 1)):
        tk.Button(bar, text=label, command=lambda v=value: answer.set(v), font=("TkDefaultFont", 13, "bold"),
                  padx=22, pady=8, bg="#c9a048" if value else "#3a3226", fg="#1b1712" if value else "#f0e6d2",
                  relief="flat").pack(side="left", padx=(10, 0))
    shade.lift()
    try:
        root.deiconify()
        root.lift()
        root.focus_force()
    except tk.TclError:
        pass
    root.wait_variable(answer)
    shade.destroy()
    return answer.get() == 1
