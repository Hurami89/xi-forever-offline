"""Makes the 3DS game app's data from the player's own game. The launcher's "Set up my 3DS" window runs it.

  py -3.12 make_data.py --game-tools <folder> --data-tools <folder> --game <FINAL FANTASY XI> --out <folder>

Everything here is Inamul_Hasan's work (github.com/hasanzainul10/xi-on-3dswitch); this file only runs its parts in
order. It takes two copies of the source, because no single one can do the whole job for the current game:

  --game-tools  its "3ds/upstream" branch, which knows the December 2026 game: it reads the game's program, builds the
                PC client that walks through every area, and turns what it saw into the 3DS's 3D areas.
  --data-tools  the commit the Hub's 3DS app is built from: it converts pictures, sounds, text, gear and monsters, in
                exactly the form that app reads.

The 3DS app itself is not built, since the Hub's is a download, so no 3DS compiler is needed. One area is made first:
a game this cannot read stops here after minutes, not after hours. Every step skips what an earlier run finished.

It prints one JSON object a line, as those tools do for a launcher: step, note, progress, done, error.
Nothing it makes may be shared: it is the player's own game. It needs Windows and Python 3.12 or newer.
"""
import argparse
from concurrent.futures import CancelledError
from contextlib import ExitStack
import importlib
import hashlib
import json
import os
from pathlib import Path
from queue import SimpleQueue
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "release"))
from check_sd import zone_problem
sys.path.pop(0)

STEPS = ["Reading your game", "Building the area maker", "Testing one area", "Converting pictures, sounds and text",
         "Making the 3D areas", "Getting it ready to copy"]
FIRST_AREA = 235                    # Bastok Markets, which the app also opens with (START_ZONES in setup_3ds.py)
BAR = re.compile(r"\[[#.]+\]\s+(\d+)%\s*(.*)")      # zonedump3ds.py's own progress line
PACKAGES = {"capstone": "capstone", "pefile": "pefile", "PIL": "pillow"}


class Failure(Exception):
    pass


def emit(**event):
    print(json.dumps(event), flush=True)


def step(n):
    emit(t="step", n=n + 1, of=len(STEPS), name=STEPS[n])


def note(text):
    emit(t="note", text=str(text))


def progress(done, total, detail=""):
    emit(t="progress", done=done, total=total, detail=detail)


def load(source):
    """setup_3ds.py of one of the two copies, talking in JSON. Both have modules of the same names, so each copy gets a
    process of its own (see part())."""
    tools = Path(source).resolve() / "tools"
    if not (tools / "setup_3ds.py").is_file():
        raise Failure(f"The 3DS source is not whole: {tools}")
    sys.path.insert(0, str(tools))
    tool = importlib.import_module("setup_3ds")
    tool.JSON_OUT, tool.emit, tool.note, tool.progress = True, emit, note, progress
    tool.say = lambda text: note(text.strip())
    return tool


def python_packages():
    missing = [pip for module, pip in PACKAGES.items() if subprocess.run(
        [sys.executable, "-c", "import " + module], capture_output=True, check=False).returncode]
    if not missing:
        return
    note("adding to Python: " + ", ".join(missing))
    made = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--disable-pip-version-check", "-q"] + missing,
                          capture_output=True, text=True, errors="replace", check=False)
    if made.returncode:
        raise Failure("Python could not add " + ", ".join(missing) + ": " + (made.stderr or made.stdout).strip()[-300:])


# ----- the parts, each in a process of its own -----
def read_game(tool, a):
    game = os.path.normpath(a.game)
    if not tool.ss.is_game(game):
        raise Failure(f"There is no FINAL FANTASY XI in {game} (FFXiMain.dll and the ROM folder).")
    try:
        label = tool.ss.identify(game)
    except tool.ss.Failure as err:
        raise Failure(f"{err} Check the game folder and use Characters > Set up my 3DS in the latest Windows launcher. "
                      "If the version is still unknown, report the game and launcher versions.") from None
    note(f"{game}: game version {label}")
    if tool.ss.prepared(label, game):
        note("read already")
    else:
        tool.run([sys.executable, tool.HERE / "prepare.py", "--game", game])
    emit(t="game", label=label)


def build_client(tool, _a):
    note("The first time takes a long time, an hour or more on some PCs.")
    client = tool.build_pc_client()
    tool.compress_dat()
    emit(t="client", path=str(client))


def area_problem(path):
    """Return the output problem, if any, and whether another worker could repair it."""
    minimum = 8 + 9 * 4 + 6 * 4  # Minimum zone header, as in 3ds/release/check_sd.py.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "is missing", True
    except OSError as exc:
        return f"could not be checked ({type(exc).__name__}, code {exc.errno})", False
    if not stat.S_ISREG(info.st_mode):
        return "is not a regular file", False
    try:
        reason = (f"has {info.st_size} bytes and needs at least {minimum}" if info.st_size < minimum
                  else zone_problem(path, info.st_size))
    except OSError as exc:
        return f"could not be read ({type(exc).__name__}, code {exc.errno})", False
    if reason:
        if info.st_nlink != 1:
            return "is incomplete and cannot safely be replaced in place", False
        return reason, True
    return "", False


def usable_area(path):
    return not area_problem(path)[0]


def control_ports(windows):
    """The pinned dumper takes one --control-port and adds each window's index."""
    # As in the newer XI on Anything dumper, let Windows choose a port if
    # the default is reserved. Check every port before starting this batch.
    for count in dict.fromkeys((windows, 1)):
        for attempt in range(9):
            try:
                with ExitStack() as stack:
                    first = stack.enter_context(socket.socket())
                    first.bind(("127.0.0.1", 54310 if attempt == 0 else 0))
                    base = first.getsockname()[1]
                    if base + count - 1 > 65535:
                        continue
                    for offset in range(1, count):
                        other = stack.enter_context(socket.socket())
                        other.bind(("127.0.0.1", base + offset))
                    return base, count
            except OSError:
                continue
    raise Failure("No local control port is available for the 3DS area maker. "
                  "Close other setup windows and try again.")


def areas(tool, a):
    windows = max(1, tool.dump_windows_default())
    if a.jobs:
        windows = max(1, min(windows, a.jobs))
    zones = Path(a.zones_out)
    zones.mkdir(parents=True, exist_ok=True)
    requested, extra = a.zones, []
    if requested != "missing":
        # 6513247 skips even a 1-byte pack unless --redo is passed. Limit
        # that flag to named, retryable outputs and leave good files alone.
        needed = []
        for zone in requested.split(","):
            if not re.fullmatch("[0-9]+", zone):
                raise Failure("Expected a list of zone numbers.")
            path = zones / f"z{zone}.xz3"
            problem, retryable = area_problem(path)
            if problem and not retryable:
                raise Failure(f"The 3DS area {path.name} {problem}.")
            if retryable:
                needed.append(zone)
                if path.exists():
                    extra = ["--redo"]
        if not needed:
            note("made already")
            return
        requested = ",".join(needed)
        windows = min(windows, len(needed))
    # The built-in control add-on runs at the first frame. Only the dump
    # subprocess needs it, with its own data directory and local server.
    env = None
    if os.environ.get("FFXI_ADDONS") == "0":
        note("Enabling the built-in control add-on for the 3DS area maker only.")
        env = dict(os.environ, FFXI_ADDONS="1")
    # 6513247's staticserver3ds.py calls openssl by name for its first
    # certificate. Without one it skips the auth port used by the dumper.
    # Git for Windows normally exposes only its cmd directory on PATH.
    if sys.platform == "win32" and not shutil.which("openssl"):
        for var in ("ProgramW6432", "ProgramFiles"):
            root = Path(os.environ.get(var, ""))
            folder = root / "Git/mingw64/bin"
            if root.is_absolute() and (folder / "openssl.exe").is_file():
                path = os.environ.get("PATH", "")
                env = dict(env or os.environ, PATH=(path + os.pathsep if path else "") + str(folder))
                break
    port, count = control_ports(windows)
    if port != 54310 or count != windows:
        note(f"Using local control port {port} for the area maker ({count} window(s)).")
    tool.run([sys.executable, "-u", tool.HERE / "zonedump3ds.py", "--game", os.path.normpath(a.game), "--client", a.client,
              "--huffman", tool.compress_dat().parent, "--zones", requested, "--out", zones,
              "--control-port", str(port), "--windows", str(count), "--hidden", *extra], env=env, show=True)


def convert(tool, a):
    note("The first time takes about an hour, most of it the monsters and people.")
    tool.chronicle = lambda _fresh: ""          # its quest guides are not used, so they are not downloaded either
    what = SimpleNamespace(jobs=a.jobs, redo_data=False, guides=False, macros=False, wayfinder=False, set="")
    # 7ab333d cancels queued converters on failure, then calls result() on
    # those futures. Preserve the worker's error and setup.log details if
    # CancelledError masks it. Only this conversion process uses tool.run.
    run = tool.run
    failures = SimpleQueue()

    def run_converter(*args, **kwargs):
        try:
            return run(*args, **kwargs)
        except tool.Failure as exc:
            failures.put(exc)
            raise

    tool.run = run_converter
    try:
        tool.convert_data(os.path.normpath(a.game), a.label, what)
    except CancelledError:
        if failures.empty():
            raise
        raise failures.get_nowait() from None
    finally:
        tool.run = run
    emit(t="data", path=str(tool.DATA))


def collect_start(first, targets):
    """Keep independent, verified copies of the startup area in the PC cache."""
    def digest(path):
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").digest()

    reason, _ = area_problem(first)
    if reason:
        raise Failure(f"The 3DS area {first.name} {reason}.")
    expected = digest(first)
    with ExitStack() as staging:
        replacements = []
        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            if os.path.lexists(target):
                info = target.lstat()
                if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                    raise Failure(f"Cannot replace an unexpected PC path for zone {FIRST_AREA}.")
                if info.st_nlink == 1 and digest(target) == expected:
                    continue
            stage = staging.enter_context(tempfile.TemporaryDirectory(dir=target.parent))
            candidate = Path(stage) / target.name
            shutil.copy2(first, candidate)
            if digest(candidate) != expected:
                raise Failure(f"Could not verify zone {FIRST_AREA} while preparing the PC copy.")
            replacements.append((candidate, target))
        # A Windows file lock can block the second rename even though staging
        # succeeded. Keep a rollback copy of each earlier target until the
        # last rename has succeeded, so a retry sees a consistent pair.
        installed = []
        try:
            for index, (candidate, target) in enumerate(replacements):
                backup = None
                if index + 1 < len(replacements) and os.path.lexists(target):
                    backup = candidate.with_name("previous.xz3")
                    shutil.copy2(target, backup)
                    if digest(backup) != digest(target):
                        raise Failure(f"Could not preserve the previous copy of zone {FIRST_AREA}.")
                staged = candidate.stat()
                os.replace(candidate, target)
                installed.append((target, staged, backup))
        except (OSError, Failure):
            for target, staged, backup in reversed(installed):
                # Never undo another process's repair.
                if not os.path.samestat(staged, target.lstat()) or digest(target) != expected:
                    continue
                if backup is None:
                    target.unlink()
                else:
                    os.replace(backup, target)
            raise


def collect(tool, a):
    """The card's folders. The Hub's app is not among them: the launcher downloads it. The build's own app and its
    server settings are left out, so an XI on Anything already on the card stays as it is."""
    data, out = tool.DATA, Path(a.out)
    pairs = [(p, out / "3ds/xinet" / p.relative_to(data)) for p in sorted(data.rglob("*"))
             if p.is_file() and p.name != tool.MADE.name]
    pairs.append((Path(a.compress), out / "3ds/xinet/compress.dat"))
    first = data / "zones" / f"z{FIRST_AREA}.xz3"
    pairs.append((first, out / "3ds/xizone/zone.xz3"))
    for path, _ in pairs:
        if not path.is_file():
            raise Failure(f"{path.name} was not made. Press Set up again.")
    wanted = {str(dst) for _, dst in pairs}
    for old in [p for p in (out / "3ds").rglob("*") if p.is_file() and str(p) not in wanted]:
        old.unlink()                    # from an older run: the card's copy goes with it
    # Pinned copy_tree can skip newer or equal-age destinations with the
    # same size. Its hard links would also leave no independent recovery copy.
    tool.copy_tree([(src, dst) for src, dst in pairs if src != first])
    collect_start(first, [dst for src, dst in pairs if src == first])
    emit(t="collected", files=len(pairs))


PARTS = {"read_game": read_game, "build_client": build_client, "areas": areas, "convert": convert, "collect": collect}


def log_stamp(path):
    try:
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            return info.st_ino, info.st_mtime_ns, info.st_size
    except OSError:
        pass
    return None


def startup_hint(path, before, port, previous_server=None):
    """The last hidden client overwrites client.log. Never echo private log text."""
    current = log_stamp(path)
    if current is None or current == before:
        return "There is no new client log. Check the Windows Application log for host64-dump.exe."
    try:
        with path.open("rb") as handle:
            handle.seek(max(0, current[2] - 65536))
            tail = handle.read(65536)
    except OSError:
        return "The client log could not be read."
    if not tail.strip():
        return "The client log is empty. Check the Windows Application log for host64-dump.exe."
    if b"sign-in failed:" in tail:
        server = path.with_name("server.log")
        stamp = log_stamp(server)
        if stamp and stamp != previous_server:
            try:
                with server.open("rb") as handle:
                    if b"the auth port is off" in handle.read(65536):
                        return ("The area maker's local sign-in failed because its server could not make a certificate. "
                                "Check that OpenSSL runs on this PC, then retry setup.")
            except OSError:
                pass
        return "The area maker's local sign-in failed. Check server.log beside client.log."
    if f"control: cannot listen on 127.0.0.1:{port}:".encode() in tail:
        return "The client could not listen on its local control port."
    if b"cannot reserve the guest window" in tail:
        return "The client could not reserve its game memory."
    if b"FFXiMain's DllMain failed" in tail or b"FFXi.dll's DllMain failed" in tail:
        return "Game DLL initialization failed."
    return "Check the last startup messages in client.log."


def part(name, source, **more):
    """Runs one part in a new Python and passes its lines on. Returns its events by name."""
    cmd = [sys.executable, "-u", os.path.abspath(__file__), "--part", name, "--source", str(source)]
    for key, value in more.items():
        if value not in (None, "", 0):
            cmd += ["--" + key.replace("_", "-"), str(value)]
    found, error = {}, None
    first = name == "areas" and more.get("zones") == str(FIRST_AREA)
    if first:
        folder = Path(source) / "build/3ds"
        client_log = folder / "dumps/client.log"
        previous = log_stamp(client_log)
        previous_server = log_stamp(client_log.with_name("server.log"))
    unavailable = taken = None
    failed_controls = 0
    child = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                             errors="replace", env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"))
    for line in child.stdout:
        line = line.strip()
        if first:
            missing = re.search(r"no control port on ([0-9]{1,5})\b", line, re.I)
            if missing:
                unavailable = unavailable or missing
                failed_controls += 1
            taken = re.search(r"the control port ([0-9]{1,5}) is taken\b", line, re.I) or taken
        if not line:
            continue
        try:
            event = json.loads(line)
            event["t"]
        except (ValueError, TypeError, KeyError):
            bar = BAR.search(line)
            event = ({"t": "progress", "done": int(bar.group(1)), "total": 100, "detail": bar.group(2)} if bar else
                     {"t": "note", "text": line})
        if event["t"] == "error":
            error = event.get("text", "")
        elif event["t"] in ("note", "progress"):
            emit(**event)
        else:
            found[event["t"]] = event
    code = child.wait()
    # A worker may retry successfully. Only surface the earlier control failure if
    # the child failed or left no usable first area, including a silent exit.
    if (unavailable or taken) and (code or error or not usable_area(Path(more["zones_out"]) / f"z{FIRST_AREA}.xz3")):
        if not unavailable:
            raise Failure(f"Local control port {taken[1]} was unavailable before starting zone {FIRST_AREA}. "
                          f"Worker exit code {code}. Check for another running 3DS setup. See {folder / 'setup.log'}.")
        hint = startup_hint(client_log, previous, unavailable[1], previous_server)
        raise Failure(f"The 3DS area maker could not reach the game client on local control port {unavailable[1]} "
                      f"while testing zone {FIRST_AREA}. {failed_controls} failed control connection(s). "
                      f"Worker exit code {code}. Conversion did not start. {hint} "
                      f"Before retrying, check {client_log} and {folder / 'setup.log'}.")
    if code or error:
        raise Failure(error or f"{name} stopped ({child.returncode}).")
    return found


def whole(a):
    if sys.version_info < (3, 12):
        raise Failure("This needs Python 3.12 or newer.")
    if sys.platform != "win32" and not a.anywhere:
        raise Failure("The 3D areas can only be made on Windows.")
    game_tools, data_tools, jobs = Path(a.game_tools), Path(a.data_tools), a.jobs
    zones = data_tools / "build/3ds/xinet/zones"
    step(0)
    python_packages()
    label = part("read_game", game_tools, game=a.game)["game"]["label"]
    step(1)
    client = part("build_client", game_tools)["client"]["path"]
    step(2)
    dump = {"game": a.game, "client": client, "zones_out": zones, "jobs": jobs}
    probe = zones / f"z{FIRST_AREA}.xz3"
    problem, retryable = area_problem(probe)
    if not problem or retryable:
        part("areas", game_tools, zones=str(FIRST_AREA), **dump)
        problem, retryable = area_problem(probe)
        # A worker can exit normally without a complete output. Explicit errors still stop in part().
        if retryable:
            note(f"The area maker finished but {probe.name} {problem}. Retrying zone {FIRST_AREA} once with one window.")
            part("areas", game_tools, zones=str(FIRST_AREA), **dict(dump, jobs=1))
            problem, _ = area_problem(probe)
    if problem:
        raise Failure(f"The first area could not be made (zone {FIRST_AREA}). {probe.name} {problem}. "
                      f"Conversion did not start. Python {sys.version.split()[0]}. Check the messages under Testing one area "
                      f"and {game_tools / 'build/3ds/setup.log'}, then retry Set up my 3DS.")
    step(3)
    part("convert", data_tools, game=a.game, label=label, jobs=jobs)
    step(4)
    part("areas", game_tools, zones="missing", **dump)
    # A later worker can leave a partial file even after the first probe passed.
    # Ask for those zones explicitly once, before touching the previous card.
    expected = {zones / f"z{FIRST_AREA}.xz3"}
    expected.update(path for path in zones.glob("z*.xz3") if re.fullmatch(r"z[0-9]+\.xz3", path.name))
    retry = [path.stem[1:] for path in sorted(expected) if not path.is_symlink() and not usable_area(path)]
    if retry:
        part("areas", game_tools, zones=",".join(retry), **dump)
    for path in sorted(expected):
        if not usable_area(path):
            raise Failure(f"The 3DS area {path.name} is missing or incomplete. Check "
                          f"{game_tools / 'build/3ds/setup.log'} and retry Set up my 3DS.")
    step(5)
    part("collect", data_tools, out=a.out, compress=game_tools / "build/3ds/lsb/compress.dat")
    emit(t="done", card=str(a.out), game=label, areas=len(list(zones.glob("z*.xz3"))))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--game-tools")
    ap.add_argument("--data-tools")
    ap.add_argument("--game")
    ap.add_argument("--out")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--anywhere", action="store_true", help=argparse.SUPPRESS)      # the tests, with stand-in tools
    ap.add_argument("--part", choices=PARTS, help=argparse.SUPPRESS)
    for name in ("--source", "--client", "--zones", "--zones-out", "--label", "--compress"):
        ap.add_argument(name, help=argparse.SUPPRESS)
    a = ap.parse_args()
    known = (Failure,)
    try:
        if a.part:
            tool = load(a.source)
            known = (Failure, tool.Failure, tool.ss.Failure)
            PARTS[a.part](tool, a)
        else:
            for name in ("game_tools", "data_tools", "game", "out"):
                if not getattr(a, name):
                    ap.error("--" + name.replace("_", "-") + " is needed")
            whole(a)
    except known as e:
        emit(t="error", text=str(e))
        return 1
    except KeyboardInterrupt:
        emit(t="error", text="Stopped. Press Set up to carry on from here.")
        return 130
    except Exception as e:               # pylint: disable=broad-except
        emit(t="error", text=f"{type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
