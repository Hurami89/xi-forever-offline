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
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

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
    label = tool.ss.identify(game)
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


def areas(tool, a):
    windows = tool.dump_windows_default()
    if a.jobs:
        windows = max(1, min(windows, a.jobs))
    zones = Path(a.zones_out)
    zones.mkdir(parents=True, exist_ok=True)
    if a.zones != "missing" and all((zones / f"z{z}.xz3").exists() for z in a.zones.split(",")):
        note("made already")
        return
    tool.run([sys.executable, "-u", tool.HERE / "zonedump3ds.py", "--game", os.path.normpath(a.game), "--client", a.client,
              "--huffman", tool.compress_dat().parent, "--zones", a.zones, "--out", zones,
              "--windows", str(windows), "--hidden"], show=True)


def convert(tool, a):
    note("The first time takes about an hour, most of it the monsters and people.")
    tool.chronicle = lambda _fresh: ""          # its quest guides are not used, so they are not downloaded either
    what = SimpleNamespace(jobs=a.jobs, redo_data=False, guides=False, macros=False, wayfinder=False, set="")
    tool.convert_data(os.path.normpath(a.game), a.label, what)
    emit(t="data", path=str(tool.DATA))


def collect(tool, a):
    """The card's folders. The Hub's app is not among them: the launcher downloads it. The build's own app and its
    server settings are left out, so an XI on Anything already on the card stays as it is."""
    data, out = tool.DATA, Path(a.out)
    pairs = [(p, out / "3ds/xinet" / p.relative_to(data)) for p in sorted(data.rglob("*"))
             if p.is_file() and p.name != tool.MADE.name]
    pairs.append((Path(a.compress), out / "3ds/xinet/compress.dat"))
    pairs.append((data / "zones" / f"z{FIRST_AREA}.xz3", out / "3ds/xizone/zone.xz3"))
    for path, _ in pairs:
        if not path.is_file():
            raise Failure(f"{path.name} was not made. Press Set up again.")
    wanted = {str(dst) for _, dst in pairs}
    for old in [p for p in (out / "3ds").rglob("*") if p.is_file() and str(p) not in wanted]:
        old.unlink()                    # from an older run: the card's copy goes with it
    tool.copy_tree(pairs)
    emit(t="collected", files=len(pairs))


PARTS = {"read_game": read_game, "build_client": build_client, "areas": areas, "convert": convert, "collect": collect}


def part(name, source, **more):
    """Runs one part in a new Python and passes its lines on. Returns its events by name."""
    cmd = [sys.executable, "-u", os.path.abspath(__file__), "--part", name, "--source", str(source)]
    for key, value in more.items():
        if value not in (None, "", 0):
            cmd += ["--" + key.replace("_", "-"), str(value)]
    found, error = {}, None
    child = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                             errors="replace", env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"))
    for line in child.stdout:
        line = line.strip()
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
    if child.wait() or error:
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
    part("areas", game_tools, zones=str(FIRST_AREA), **dump)
    if not (zones / f"z{FIRST_AREA}.xz3").is_file():
        raise Failure("The game opened, but the first area could not be made from it. Nothing else was started. Please send "
                      f"the log to the Discord: {game_tools / 'build/3ds/setup.log'}")
    step(3)
    part("convert", data_tools, game=a.game, label=label, jobs=jobs)
    step(4)
    part("areas", game_tools, zones="missing", **dump)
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
