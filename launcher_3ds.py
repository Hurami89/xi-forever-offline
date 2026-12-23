"""Set up my 3DS (2026-12-22): everything a New 3DS needs to play on the Hub, made and copied by one button.

The Hub's 3DS app is a download, but its data is not: it is made on the player's PC from the player's own game and may
not be shared. The makers are Inamul_Hasan's (github.com/hasanzainul10/xi-on-3dswitch), and so is the way this file
talks to them, from his launcher page (#64). What one press does, each part skipped when an earlier press finished it:

  1. Python 3.12, with Windows' own winget: the makers can't run on the launcher's Python
  2. the makers' source: two fixed commits, checked file by file against SOURCES
  3. the data, by 3ds\\setup\\make_data.py, into 3ds-setup\\card (an hour or more to several hours, once)
  4. the data onto the SD card, only what changed
  5. the Hub's app from the newest release (3ds\\release\\refresh_sd.py), so 5 alone is how a player updates it
  6. a look at the card for the files the app needs (3ds\\release\\check_sd.py)

This file has no window: launcher_3ds_gui.py is it.
"""
import hashlib
import json
import os
import re
import shutil
import string
import subprocess
import sys
import zipfile

import launcher_core as core

FOLDER = "3ds-setup"                             # in the kit: the makers, what they keep and the card's folder
REPO = "hasanzainul10/xi-on-3dswitch"
# name: (commit, size to expect in MB, SHA-256 over every file's path and SHA-256). GitHub makes these archives when they
# are asked for, so the archive's own hash may change; the files' may not. "data" is the commit the Hub's app is built from
# (3ds\\game\\apply.py's REVISION; test_3ds_setup.py checks it). "game" is the first that knows the December 2026 game.
SOURCES = {
    "game": ("6513247bc4197b730d57f7063b4585db172d290b", 57, "e9edb4b1153c246882a356f91e6b9919b4dca15fc802462fcb70ecf0cf2b17eb"),
    "data": ("7ab333dee0f0237de29c8ef7bb45353bb48e1b91", 33, "c2c4cb05ad6edfa1b847b83f51c86a0b6cfeb48cb549ea5881515944b210a5a4"),
}
PYTHON_WINGET = "Python.Python.3.12"
STOPPED = "Stopped. Press Set up to carry on from here."
PC_ROOM_GB, CARD_ROOM_GB = 25, 20
NO_WINDOW = core.NO_WINDOW


class N3dsError(Exception):
    pass


class Procs(list):
    """What runs right now, and whether Stop was pressed: then nothing new starts."""
    stopped = False


def home(kit):
    return os.path.join(kit, FOLDER)


def card_dir(kit):
    return os.path.join(home(kit), "card")


def source_dir(kit, name):
    return os.path.join(home(kit), f"{name}-{SOURCES[name][0][:7]}")


def gb(count):
    return count / 2 ** 30


# ----- 1. Python -----
def python312(run=subprocess.run):
    """The command that runs Python 3.12 or newer, or None."""
    tries = [["py", "-3.12"], ["py", "-3"], ["python3.12"], ["python"]] if os.name == "nt" else [["python3.12"], ["python3"]]
    if os.name == "nt":                          # winget's, before a new launcher sees the changed PATH
        tries.append([os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python", "Python312", "python.exe")])
    for cmd in tries:
        if not shutil.which(cmd[0]):
            continue
        try:
            out = run(cmd + ["-c", "import sys; print(sys.version_info >= (3, 12))"], capture_output=True, text=True, timeout=20,
                      creationflags=NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if out.returncode == 0 and out.stdout.strip() == "True":
            return cmd
    return None


def install_python(run=subprocess.run):
    if os.name != "nt" or not shutil.which("winget"):
        raise N3dsError("This PC has no winget. Install Python 3.12 from python.org, then press Set up again.")
    out = run(["winget", "install", "-e", "--id", PYTHON_WINGET, "--scope", "user", "--accept-source-agreements",
               "--accept-package-agreements"], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    found = python312()
    if not found:
        raise N3dsError("Python did not install: " + ((out.stdout or "") + (out.stderr or "")).strip()[-300:])
    return found


# ----- 2. the makers -----
def content_hash(archive):
    """(the archive's top folder, SHA-256 over its files). Refuses a path that leaves the folder and any link."""
    names = [i for i in archive.infolist() if not i.is_dir()]
    if not names:
        raise N3dsError("The download is empty.")
    top = names[0].filename.split("/")[0] + "/"
    total = hashlib.sha256()
    for item in sorted(names, key=lambda i: i.filename):
        rel = item.filename[len(top):]
        if (not item.filename.startswith(top) or not rel or "\\" in rel or ":" in rel or
                any(part in ("", ".", "..") for part in rel.split("/")) or (item.external_attr >> 28) == 0xA):
            raise N3dsError("The download holds a file it should not.")
        total.update(rel.encode() + b"\0" + hashlib.sha256(archive.read(item)).digest())
    return top, total.hexdigest()


def get_source(kit, name, on_event, download=None):
    """One of SOURCES, downloaded and checked before anything of it is unpacked. Returns its folder."""
    commit, size, wanted = SOURCES[name]
    folder = source_dir(kit, name)
    mark = os.path.join(folder, "BUILD_ID")      # the makers read it too; written last
    if os.path.isfile(mark):
        return folder
    if download is None:
        import launcher_game
        download = launcher_game.download_to
    os.makedirs(home(kit), exist_ok=True)
    path = os.path.join(home(kit), f"{name}-{commit[:7]}.zip")
    on_event({"t": "note", "text": f"downloading the 3DS tools, part {list(SOURCES).index(name) + 1} of {len(SOURCES)} ({size} MB)"})
    try:
        download(f"https://codeload.github.com/{REPO}/zip/{commit}", path, log=lambda text: on_event({"t": "note", "text": text.strip()}))
    except Exception as e:
        raise N3dsError(f"The 3DS tools did not download ({e}). Press Set up to try again.") from None
    try:
        with zipfile.ZipFile(path) as archive:
            top, found = content_hash(archive)
            if found != wanted:
                raise N3dsError("The 3DS tools did not download whole, or are not the files this launcher knows. Nothing was unpacked.")
            fresh = folder + ".new"
            shutil.rmtree(fresh, ignore_errors=True)
            for item in archive.infolist():      # without the long top folder: Windows' paths may not pass 260 letters
                if not item.is_dir():
                    into = os.path.join(fresh, *item.filename[len(top):].split("/"))
                    os.makedirs(os.path.dirname(into), exist_ok=True)
                    with archive.open(item) as src, open(into, "wb") as out:
                        shutil.copyfileobj(src, out)
    except zipfile.BadZipFile:
        raise N3dsError("The 3DS tools did not download whole. Press Set up to try again.") from None
    finally:
        os.remove(path)
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(fresh, folder)
    with open(mark, "w", encoding="ascii") as handle:
        handle.write(commit + "\n")
    return folder


# ----- running the tools -----
def run_events(cmd, on_event, procs=None):
    """Runs a tool that prints one JSON object a line and hands each to on_event. Any other line comes as a note. Returns
    the last "done" event; an "error" raises N3dsError. procs, a list, holds the process so stop() can end it."""
    if getattr(procs, "stopped", False):
        raise N3dsError(STOPPED)
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", encoding="utf-8",
                             creationflags=NO_WINDOW, env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"))
    except OSError as e:
        raise N3dsError(f"Could not start {os.path.basename(cmd[0])}: {e}") from None
    if procs is not None:
        procs.append(p)
    done = error = None
    for line in p.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
            if not isinstance(event, dict) or "t" not in event:
                raise ValueError
        except ValueError:
            event = {"t": "note", "text": line}
        if event["t"] == "done":
            done = event
        elif event["t"] == "error":
            error = event.get("text", "")
        elif event["t"] == "stopped":
            error = STOPPED
        on_event(event)
    p.stdout.close()
    code = p.wait()
    if procs is not None and p in procs:
        procs.remove(p)
    if getattr(procs, "stopped", False):
        raise N3dsError(STOPPED)
    if error is not None:
        raise N3dsError(error)
    if code:
        raise N3dsError(f"The 3DS tools stopped ({code}). Press Set up to carry on from here.")
    return done or {}


def stop(procs, run=subprocess.run):
    """Ends the tools with everything they started: the copies of the game that walk the areas are theirs."""
    procs.stopped = True
    for p in list(procs):
        if p.poll() is not None:
            continue
        if os.name == "nt":
            run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)
        else:
            p.terminate()


# ----- 3. the data -----
def game_stamp(cfg):
    """What the data was made from. A game update changes it, and the data is made again."""
    try:
        found = os.stat(os.path.join(cfg.get("ffxi_client_dir") or "", "FFXiMain.dll"))
    except OSError:
        raise N3dsError("The launcher does not know where your game is. Finish the launcher's own setup first.") from None
    return [SOURCES["game"][0], SOURCES["data"][0], os.path.normcase(cfg["ffxi_client_dir"]), found.st_size, int(found.st_mtime)]


def made_for(kit):
    try:
        with open(os.path.join(home(kit), "made.json"), encoding="utf-8") as handle:
            return json.load(handle).get("stamp")
    except (OSError, ValueError, AttributeError):
        return None


def data_ready(kit, cfg):
    return made_for(kit) == game_stamp(cfg) and not missing_files(kit, card_dir(kit))


def make_data(kit, cfg, python, on_event, procs=None):
    stamp = game_stamp(cfg)
    free = gb(shutil.disk_usage(kit).free)
    if made_for(kit) is None and free < PC_ROOM_GB:
        raise N3dsError(f"The 3DS data needs about {PC_ROOM_GB} GB on this PC, and the launcher's drive has {free:.0f} GB free. "
                        "Make room there, then press Set up again.")
    tools = {name: get_source(kit, name, on_event) for name in SOURCES}
    done = run_events(python + [os.path.join(kit, "3ds", "setup", "make_data.py"), "--game-tools", tools["game"],
                                "--data-tools", tools["data"], "--game", cfg["ffxi_client_dir"], "--out", card_dir(kit)],
                      on_event, procs)
    lost = missing_files(kit, card_dir(kit))
    if lost:
        raise N3dsError("The data is not whole: " + ", ".join(sorted(lost)) + ". Press Set up to make what is missing.")
    with open(os.path.join(home(kit), "made.json"), "w", encoding="utf-8") as handle:
        json.dump({"stamp": stamp, "game": done.get("game"), "areas": done.get("areas")}, handle)
    return done


# ----- 4. to 6. the SD card -----
def drives():
    """[(root, label, looks like a 3DS's card, free GB)]: this PC's removable drives, the 3DS ones first."""
    if os.name != "nt":
        return []
    import ctypes
    k32, found = ctypes.windll.kernel32, []
    for letter in string.ascii_uppercase:
        root = letter + ":\\"
        if k32.GetDriveTypeW(root) != 2 or not os.path.exists(root):          # 2: a card reader or a USB stick
            continue
        name = ctypes.create_unicode_buffer(261)
        k32.GetVolumeInformationW(root, name, 261, None, None, None, None, 0)
        try:
            found.append((root, name.value, looks_like_3ds(root), gb(shutil.disk_usage(root).free)))
        except OSError:
            continue
    return sorted(found, key=lambda d: not d[2])


def looks_like_3ds(root):
    return any(os.path.isdir(os.path.join(root, name)) for name in ("Nintendo 3DS", "luma", "3ds"))


def to_copy(kit, root):
    """The bytes of the card's folder that the card does not have yet."""
    total = 0
    base = card_dir(kit)
    for folder, _, names in os.walk(base):
        for name in names:
            path = os.path.join(folder, name)
            size = os.path.getsize(path)
            try:
                same = os.path.getsize(os.path.join(root, os.path.relpath(path, base))) == size
            except OSError:
                same = False
            total += 0 if same else size
    return total


def copy_data(kit, python, root, on_event, procs=None):
    need, free = to_copy(kit, root), shutil.disk_usage(root).free
    if need > free:
        raise N3dsError(f"The SD card needs {gb(need):.1f} GB free and has {gb(free):.1f} GB. Make room or use a bigger card "
                        "(32 GB or more), then press Set up again.")
    run_events(python + [os.path.join(source_dir(kit, "data"), "tools", "card3ds.py"), "send", card_dir(kit), "--to", root,
                         "--json"], on_event, procs)


def release_tools(kit):
    """The kit's own 3ds\\release scripts, which need only Python's own library."""
    folder = os.path.join(kit, "3ds", "release")
    if folder not in sys.path:
        sys.path.append(folder)
    import check_sd
    import refresh_sd
    return refresh_sd, check_sd


def missing_files(kit, root):
    from pathlib import Path
    return release_tools(kit)[1].check(Path(root))


def install_app(kit, root):
    """The newest release's Hub app on the card. Returns (its version, "installed", "updated" or "current")."""
    from pathlib import Path
    refresh, _ = release_tools(kit)
    try:
        tag, data = refresh.download("game")
        os.makedirs(os.path.join(root, "3ds"), exist_ok=True)
        return tag, refresh.install(Path(root), "game", data)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, zipfile.BadZipFile, RuntimeError) as e:
        raise N3dsError(f"The Hub's 3DS app could not be put on the card ({e}). Press the button to try again.") from None


class Awake:
    """Keeps Windows from going to sleep during the hours this can take (the screen may still switch off)."""

    def __enter__(self):
        self.ask(0x80000000 | 0x00000001)        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED, for this thread

    def __exit__(self, *_):
        self.ask(0x80000000)

    @staticmethod
    def ask(state):
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(state))


def set_up(kit, cfg, root, on_event, procs=None):
    """The whole of it. root may be None while the card is not in yet: then it ends with the data made. Returns
    {"app": version or None, "missing": [...]}."""
    def part(text):
        on_event({"t": "part", "text": text})
    python = python312()
    if not python:
        part("Installing Python")
        python = install_python()
    if not data_ready(kit, cfg):
        part("Making the 3DS data")
        with Awake():
            make_data(kit, cfg, python, on_event, procs)
    if not root:
        return {"app": None, "missing": []}
    if not os.path.isdir(root):
        raise N3dsError("The SD card is not in this PC any more. Put it back, then press Set up again.")
    part("Copying the data to the SD card")
    with Awake():
        copy_data(kit, python, root, on_event, procs)
    return update_app(kit, root, on_event)


def update_app(kit, root, on_event):
    on_event({"t": "part", "text": "Putting the Hub's app on the SD card"})
    tag, how = install_app(kit, root)
    on_event({"t": "note", "text": f"XIFO-Hub {tag}: {how}"})
    return {"app": tag, "missing": sorted(missing_files(kit, root))}


def card_root(path):
    """A picked folder as a drive's root ("E:\\"), or None: the files only work at the top of the card."""
    if re.fullmatch(r"[A-Za-z]:[\\/]?", path or ""):
        return path[0].upper() + ":\\"
    return None
