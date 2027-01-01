r"""(2026-12-16, Sethy's R0 report: the failing runs' logs were already overwritten) SYSTEM > Logs > Troubleshooting.

One button makes one zip a player can drop into Discord when a dev asks for their logs:
  logs\...                       everything in the kit's logs folder (each run's own copy, the launcher's log, ...)
  server-log\map-server.log      the last 10 MB of the map server's own log (it keeps earlier runs; logs\xi_map.log is
                                 only the last one), topped up from map-server.old.log when the log is shorter than that
  crash\tombstone_*.log / .dmp   the newest crash report of the servers and its dump, when there is one
  database\mariadb.err          the last 200 KB of the database's own error log (mariadb\data\*.err); the file itself is
                                 left as it is: the running database has it open
  ashita\logs\...                Ashita's own logs of the last few game sessions (one .txt per session)
  ashita\crash\*.dmp             the newest crash dump anywhere in the Ashita folder, when there is one
  vanacore\logs\...              VanaCore's own newest logs, for a player who runs the game through it (a login in them is
                                 blanked). Never the rest of its folder: vanacore.ini holds the password
  hardcore\...                   hardcore.json, hardcore_pending.lua and hardcore_world.lua: which characters wait to become
                                 Hardcore, Randomized or Era, and what the server was told about this session
  about.txt                      when the bundle was made, the version, Windows, the client, whose game, shaders and
                                 DLSS 5 on or off, and what was cut short
  setup.txt                      the add-ons, plugins, HD packs, shaders and mods, on and off (launcher_setup_report)
(2026-12-16, the user) no rates.json: the devs ask for it when they need it. Never config.json (the database password). The files go in as they are.
The zip goes to <kit>\reports (the newest few are kept) and that folder opens with it selected.
(2026-12-18, tealeah's 200 MB bundle) World Monitor keeps its caches in logs (map pictures, item icons, update backups):
those stay out, only world_monitor.log goes in. The whole zip stays under ZIP_LIMIT so Discord takes it: the crash text,
the map log, the crash dump and Ashita's logs and dump go in first, then the logs folder newest first; what does not fit is listed in about.txt.
"""
import os
import platform
import re
import subprocess
import sys
import time
import zipfile
import zlib

MAP_TAIL = 10 * 1024 * 1024        # the map server's own log: its last 10 MB
FILE_TAIL = 5 * 1024 * 1024        # any one file of the logs folder: its last 5 MB
ZIP_LIMIT = 9 * 1024 * 1024        # the whole zip (Discord's limit without Nitro is 10 MB)
ABOUT_ROOM = 64 * 1024             # kept free for about.txt and the zip's own directory
DB_TAIL = 200 * 1024               # the database's own error log: its last 200 KB (about 30 starts)
ASHITA_LOGS = 5                    # Ashita's session logs: the newest 5
VANACORE_LOGS = 10                 # VanaCore's own logs: the newest 10
VANACORE_TAIL = 10 * 1024 * 1024   # and no more than 10 MB of them, so the logs folder still fits
DUMP_MAX = 64 * 1024 * 1024        # a crash dump bigger than this is only named in about.txt
KEEP = 10                          # bundles kept in the reports folder
PREFIX = "XIFO-logs-"


def left_out(rel):
    """Keep World Monitor caches and personal travel and combat history out of support reports, and (2026-12-23) its Live
    Players settings: they hold this install's id, and whoever has it can post in the player's place."""
    parts = rel.lower().replace("\\", "/").split("/")
    if len(parts) > 1 and parts[0] in ("atlas", "stats", "online"):
        return True
    if any(p.startswith("world_monitor") for p in parts[:-1]):
        return True
    name = parts[-1]
    if name in ("config.json", "vanacore.ini"):
        return True
    return name.endswith(".zip") or (name.startswith("world_monitor") and not name.endswith(".log"))


def reports_dir(kit):
    return os.path.join(kit, "reports")


def tail(path, limit):
    """(bytes, cut): the file's last `limit` bytes, starting on a whole line when it was cut."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size <= limit:
            return f.read(size), False
        f.seek(size - limit - 1)
        aligned = f.read(1) == b"\n"
        data = f.read(limit)
    if aligned:
        return data, True
    # Do not emit the middle of a line. Its beginning can include the flag
    # that marks a later value as a login to redact.
    newline = data.find(b"\n")
    return (data[newline + 1:] if newline >= 0 else b""), True


def newest_crash(server_dir):
    """The newest server crash only. Its dump may have been written a second or more before the log."""
    folder = os.path.join(server_dir, "dmp")
    stamps = {}
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if not re.fullmatch(r"tombstone_[0-9]+_[0-9]{8}_[0-9]{6}\.(log|dmp)", entry.name):
                    continue
                try:
                    if entry.is_file(follow_symlinks=False):
                        stamps[entry.name] = entry.stat(follow_symlinks=False).st_mtime_ns
                except OSError:
                    continue
    except OSError:
        return []
    if not stamps:
        return []
    newest = max(stamps, key=lambda n: (stamps[n], n.endswith(".log"), n))
    stem = os.path.splitext(newest)[0]
    if stem + ".log" not in stamps:
        return [os.path.join(folder, newest)]

    log = os.path.join(folder, stem + ".log")
    dump = stem + ".dmp"  # older reports without a dump field
    try:
        with open(log, "rb") as f:
            header = f.read(4096).splitlines()[:8]
    except OSError:
        header = []
    # Windows names the dump before resolving stacks. Only accept an explicit local
    # filename from that process. Never open a path supplied by a log or guess by time.
    pid = stem.split("_")[1]
    for line in header:
        if line.startswith(b"Crash dump:"):
            field = line.partition(b":")[2].strip()
            match = re.fullmatch(rb"dmp[\\/](tombstone_" + pid.encode("ascii") + rb"_[0-9]{8}_[0-9]{6}\.dmp)", field)
            if not match:
                return [log]
            dump = match[1].decode("ascii")
            if dump != stem + ".dmp" and dump[:-4] + ".log" in stamps:
                return [log]
            break
    return [log, os.path.join(folder, dump)] if dump in stamps else [log]


def version_of(kit):
    try:
        with open(os.path.join(kit, "VERSION.txt"), encoding="utf-8") as f:
            return f.read().strip() or "unknown"
    except OSError:
        return "a self-built copy (no VERSION.txt)"


def game_starts(logs_dir):
    """[(when, "VanaCore" or "Ashita" or "vana-client")], oldest first: which client each game start in launcher.log
    went through. The setting alone does not say: a VanaCore that fails to start is followed by Ashita."""
    try:
        data, _cut = tail(os.path.join(logs_dir, "launcher.log"), FILE_TAIL)
    except OSError:
        return []
    return re.findall(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)  .*?(?:[Ss]tarting the game through|Game is running in) (VanaCore|Ashita|vana-client)",
                      data.decode("utf-8", "replace"), re.M)


def vanacore_folder(kit, cfg, logs_dir=None):
    """The VanaCore folder to take logs from, or None for an Ashita player. Also after switching back to Ashita, which is
    what a player does after a crash: launcher.log still has the VanaCore start."""
    import launcher_vanacore as vc
    if not vc.installed(kit):
        return None
    starts = game_starts(logs_dir or os.path.join(kit, "logs"))
    return vc.folder(kit) if vc.switched_on(cfg) or any(client == "VanaCore" for _when, client in starts) else None


def make_bundle(kit, server_dir, logs_dir=None, out_dir=None, now=None, ashita_dir=None, mariadb_dir=None,
                vanacore_dir=None, setup=None, game_dir=None, boot_name=None):
    """Makes the zip. Returns (path of the zip, [lines for about.txt]). vanacore_dir: see vanacore_folder; without it
    the bundle is an Ashita player's. setup: setup_lines(), for about.txt. game_dir, boot_name: for setup.txt."""
    logs_dir = logs_dir or os.path.join(kit, "logs")
    out_dir = out_dir or reports_dir(kit)
    now = time.localtime() if now is None else now
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, PREFIX + time.strftime("%Y%m%d-%H%M%S", now) + ".zip")
    notes = []
    room = {"left": ZIP_LIMIT - ABOUT_ROOM}
    full_up = []                       # what did not fit under ZIP_LIMIT

    def add(archive, name, data):
        """Adds it when its packed size still fits; False when it does not."""
        packed = len(zlib.compress(data, 6)) + 128
        is_map = name == "server-log/map-server.log"
        is_session = name.startswith(("ashita/logs/", "vanacore/logs/")) or name.lower() == "logs/launcher.log"
        if packed > room["left"] and (is_map or is_session):
            # Keep the recent timeout window when the full noisy map log cannot fit.
            # Leave some space for the client logs and start at a complete line.
            budget = max(0, (room["left"] - 512) // 2)
            if budget:
                boundary = data.find(b"\n", max(0, len(data) - budget))
                if 0 <= boundary < len(data) - 1:
                    data = data[boundary + 1:]
                    packed = len(zlib.compress(data, 6)) + 128
                    label = "Map log" if is_map else name
                    notes.append(f"{label} shortened to the newest {len(data)} bytes to fit the report.")
        if packed > room["left"]:
            full_up.append(name)
            return False
        archive.writestr(name, data)
        room["left"] -= packed
        return True

    partial = path + ".part"
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
        setup_notes = add_setup(archive, add, kit, ashita_dir, game_dir, boot_name, server_dir)     # (small, so first: they always fit)
        add_hardcore(archive, add, kit, server_dir)
        database_notes = add_database_log(archive, add, mariadb_dir)
        # Keep the main-thread stack even if the map log or a binary dump fills the remaining room.
        crash = newest_crash(server_dir)
        crash_notes = [] if crash else ["crash: none in server\\dmp"]
        if crash and crash[0].endswith(".log"):
            crash_notes.append(add_crash_file(archive, add, crash.pop(0)))
        server_notes = add_server_log(archive, add, server_dir)
        if crash:
            crash_notes.append(add_crash_file(archive, add, crash[0]))
        client_notes = []
        starts = game_starts(logs_dir)
        if vanacore_dir:
            client_notes = client_lines(kit, starts) + add_vanacore(archive, add, vanacore_dir)
        elif starts and (any(client != "Ashita" for _, client in starts)
                         or any(line in ("Client: VanaCore", "Client: vana-client") for line in setup or [])):
            # The selected client can differ from the last start even without VanaCore installed.
            client_notes.append(f"client: the last game start went through {starts[-1][1]}")
            client_notes += [f"client: {when} {client}" for when, client in reversed(starts[-5:])]
        ashita_notes = add_ashita(archive, add, ashita_dir)
        if starts and starts[-1][1] != "Ashita":
            ashita_notes.append("ashita: NOT from the last game start, which did not go through Ashita")

        # the logs folder, newest first, without World Monitor's caches
        found, skipped = [], 0
        for root, _dirs, files in os.walk(logs_dir):
            for n in files:
                full = os.path.join(root, n)
                rel = os.path.relpath(full, logs_dir).replace(os.sep, "/")
                if left_out(rel):
                    skipped += 1
                    continue
                try:
                    found.append((os.path.getmtime(full), full, rel))
                except OSError:
                    pass
        count, log_notes = 0, []
        for _when, full, rel in sorted(found, reverse=True):
            try:
                data, cut = tail(full, FILE_TAIL)
            except OSError as e:
                log_notes.append(f"logs/{rel}: could not be read ({e.__class__.__name__})")
                continue
            # Only the current run's named files. Never infer a failed login
            # from an old backup, or quote text from a player's logs in about.txt.
            if rel.lower() in ("vana-client.log", "ashita.log", "ashita-gm.log", "xiloader-last.log"):
                client_notes += _disconnect_note(data, os.path.splitext(rel.lower())[0])
            if rel.lower() == "xi_map.log":
                server_notes += _map_timeout_note(data)
            if os.path.basename(rel).lower() in ("vanacore.log", "launcher.log", "vana-client.log",
                                                 "ashita.log", "ashita-gm.log", "xiloader-last.log"):
                data = blank_login(data)
            if not add(archive, "logs/" + rel, data):
                continue
            count += 1
            if cut:
                log_notes.append(f"logs/{rel}: only its last {FILE_TAIL // (1024 * 1024)} MB")
        notes.append(f"logs folder: {count} file(s)"
                     + (f", {skipped} cache or private file(s) left out" if skipped else ""))
        notes += setup_notes + log_notes + database_notes + server_notes + crash_notes + client_notes + ashita_notes
        if full_up:
            notes.append(f"left out to keep the zip under {ZIP_LIMIT // (1024 * 1024)} MB: " + ", ".join(full_up))

        about = ["XI: Forever Offline log bundle",
                 "Made: " + time.strftime("%Y-%m-%d %H:%M:%S", now),
                 "Version: " + version_of(kit),
                 "System: " + platform.platform(),
                 *(setup or []),
                 ""] + notes
        archive.writestr("about.txt", "\n".join(about) + "\n")

    os.replace(partial, path)
    prune(out_dir)
    return path, notes


def _ashita_settings(cfg):
    """Configured launch directives only. Include no script text, overlay names or paths."""
    import launcher_core as core
    import launcher_hd as hd
    ashita = cfg.get("ashita_dir")
    boot = cfg.get("ashita_boot") or core.DEFAULT_BOOT
    if not isinstance(ashita, (str, os.PathLike)) or not ashita or not isinstance(boot, str):
        return []
    if not re.fullmatch(r"[\w .()-]+\.ini", boot, re.I):
        return []
    path = os.path.join(ashita, "config", "boot", boot)
    notes = []
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            ini = f.read(1024 * 1024)
        pivot = "on" if core.polplugin_on(path, "pivot") else "off"
        notes.append(f"Ashita profile: XIPivot {pivot}, configured overlays {len(hd.read_overlays(ashita))}.")
        section = re.search(r"(?ims)^\[ashita\.boot\][^\n]*\n(.*?)(?=^\[|\Z)", ini)
        script = section and re.search(r"(?im)^[ \t]*script[ \t]*=[ \t]*([\w .()-]+\.txt)[ \t]*$", section[1])
        if script:
            manager = core.ScriptManager(ashita, boot, script[1])
            plugins, addons = manager.enabled("plugin"), manager.enabled("addon")
            names = [label for label, enabled in (("TrueFPS plugin", "truefps" in plugins),
                                                   ("fps add-on", "fps" in addons),
                                                   ("FFXIPort", "ffxiport" in addons),
                                                   ("Port", "port" in addons)) if enabled]
            if names:
                notes.append("Ashita startup requests: " + ", ".join(names) + ".")
    except (OSError, ValueError):
        pass
    return notes


def _marker_time(data, offset):
    """Only a clock at the start of this line, including the two server log formats."""
    start = data.rfind(b"\n", 0, offset) + 1
    clock = re.match(rb"^[ \t]*\[?(?:(?:\d{4}[-/]\d\d[-/]\d\d|\d\d/\d\d/\d\d)[ T])?"
                     rb"((?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d)\b", data[start:min(offset, start + 64)])
    return " at " + clock[1].decode("ascii") if clock else ""


def _disconnect_note(data, client):
    """Keep each distinct error type before the zip budget shortens the log."""
    notes = []
    for code in ("3001", "4001"):
        match = re.search(rb"\bFFXI-" + code.encode("ascii") + rb"\b", data, re.I)
        if match:
            notes.append(f"{client} log sample: first FFXI-{code} marker{_marker_time(data, match.start())}.")
    return notes


def _map_timeout_note(data):
    """Report only the last explicit timeout in xi_map's current output, without player details."""
    latest = None
    for match in re.finditer(rb"\[map-timeout\] age=(\d{1,9})s limit=(\d{1,5})s\b", data):
        latest = match
    if latest is None:
        return []
    return [f"xi_map.log sample: latest map timeout{_marker_time(data, latest.start())}, "
            f"age {int(latest[1])}s, limit {int(latest[2])}s."]


def setup_lines(kit, cfg):
    """(2026-12-27, Dexee) What a client problem is asked about first, as plain words for about.txt. Never the files behind
    it: config.json holds the database's password and the game login, and the others hold folder names."""
    import launcher_core as core
    dlss5 = core.dlss5_on(kit)
    client = {"vanacore": "VanaCore", "vana": "vana-client"}.get(str(cfg.get("game_client") or "").lower(), "Ashita")
    return ["Client: " + client,
            "Game: " + ("downloaded by the launcher" if cfg.get("game_own_install") else
                        "the launcher's copy of an installed game" if cfg.get("game_copy") else "the player's own installed game"),
            "Shaders: " + (", ".join(core.shaders_on(kit)) or "off"),
            "DLSS 5: " + ("not installed" if dlss5 is None else "on" if dlss5 else "installed, off"),
            *_ashita_settings(cfg)]


def add_setup(archive, add, kit, ashita_dir, game_dir, boot_name, server_dir):
    """setup.txt: everything the game is set to start with. Returns its line for about.txt. A report that can't be made
    never costs the player the rest of the bundle."""
    try:
        import launcher_setup_report
        data = launcher_setup_report.text(kit, ashita_dir, game_dir, boot_name, server_dir).encode("utf-8", "replace")
    except Exception as e:
        return [f"setup: setup.txt could not be made ({e.__class__.__name__})"]
    return ["setup: setup.txt"] if add(archive, "setup.txt", data) else []


def add_hardcore(archive, add, kit, server_dir):
    """(2026-12-30, Dexee: a Normal character that came out as Era+) the waiting list and the server's copy of it."""
    lua = os.path.join(server_dir, "modules", "custom", "lua")
    for path in (os.path.join(kit, "hardcore.json"), os.path.join(lua, "hardcore_pending.lua"),
                 os.path.join(lua, "hardcore_world.lua")):
        try:
            data, _cut = tail(path, DB_TAIL)
        except OSError:
            continue
        add(archive, "hardcore/" + os.path.basename(path), data)


def add_database_log(archive, add, mariadb_dir):
    """The end of the database's newest error log. Always named mariadb.err in the zip: on Windows the file is named
    after the PC. Returns its line for about.txt."""
    if not mariadb_dir:
        return ["database log: no database folder set"]
    folder = os.path.join(mariadb_dir, "data")
    try:
        logs = [os.path.join(folder, n) for n in os.listdir(folder) if n.lower().endswith(".err")]
        if not logs:
            return ["database log: no .err file in mariadb\\data"]
        data, cut = tail(max(logs, key=os.path.getmtime), DB_TAIL)
    except OSError as e:
        return [f"database log: could not be read ({e.__class__.__name__})"]
    if not add(archive, "database/mariadb.err", data):
        return []
    return [f"database log: mariadb.err, {'its last ' if cut else 'all '}{len(data) // 1024} KB"]


def add_server_log(archive, add, server_dir):
    """The map server's own log, topped up from the one before it. Returns its lines for about.txt."""
    notes = []
    log_dir = os.path.join(server_dir, "log")
    room = MAP_TAIL
    main = os.path.join(log_dir, "map-server.log")
    if os.path.isfile(main):
        try:
            data, cut = tail(main, room)
            if add(archive, "server-log/map-server.log", data):
                included = archive.getinfo("server-log/map-server.log").file_size
                room -= len(data)
                notes.append(f"server log: map-server.log, {'its last ' if cut or included < len(data) else 'all '}{included // 1024} KB")
        except OSError as e:
            notes.append(f"server log: map-server.log could not be read ({e.__class__.__name__})")
    else:
        notes.append("server log: no map-server.log")
    old = os.path.join(log_dir, "map-server.old.log")
    if room > 1024 * 1024 and os.path.isfile(old):
        try:
            data, _cut = tail(old, room)
            if add(archive, "server-log/map-server.old.log", data):
                notes.append(f"server log: the end of map-server.old.log too, {len(data) // 1024} KB")
        except OSError as e:
            notes.append(f"server log: map-server.old.log could not be read ({e.__class__.__name__})")
    return notes


def client_lines(kit, starts):
    """The lines of about.txt that say which client the last game starts went through."""
    try:
        import launcher_thirdparty
        version = (launcher_thirdparty.load_state(kit).get("vanacore") or {}).get("version") or "unknown version"
    except Exception:
        version = "unknown version"
    lines = [f"client: VanaCore is installed ({version} now; launcher.log has its updates)"]
    if not starts:
        return lines + ["client: no game start in launcher.log"]
    lines.append(f"client: the last game start went through {starts[-1][1]}")
    lines += [f"client: {when} {client}" for when, client in reversed(starts[-5:])]
    return lines + ["client: logs/vanacore.log is the last VanaCore start only"]


def blank_login(data):
    """The log without a user name or password: VanaCore is given both, and its logs are not ours to trust with them."""
    data = re.sub(rb"(?i)(--(?:user(?:name)?|pass(?:word)?)[ \t=]+)(\"[^\"\r\n]*\"|[^\s\"]+)", rb"\1***", data)
    return re.sub(rb"(?i)(\bpassword\"?[ \t]*[=:][ \t]*)(\"[^\"\r\n]*\"|[^\s\",]+)", rb"\1***", data)


def add_vanacore(archive, add, vanacore_dir):
    """VanaCore's newest logs (VanaCore\\logs and the folders in it). Returns its lines for about.txt."""
    folder = os.path.join(vanacore_dir, "logs")
    found = []
    for root, _dirs, files in os.walk(folder):
        for n in files:
            full = os.path.join(root, n)
            if not n.lower().endswith((".log", ".txt")):
                continue
            try:
                found.append((os.path.getmtime(full), full))
            except OSError:
                pass
    if not found:
        return ["vanacore: no logs in VanaCore\\logs yet"]
    found.sort(reverse=True)
    notes, count, room = [], 0, VANACORE_TAIL
    for _when, full in found[:VANACORE_LOGS]:
        rel = os.path.relpath(full, folder).replace(os.sep, "/")
        if room <= 0:
            break
        try:
            data, cut = tail(full, min(FILE_TAIL, room))
        except OSError as e:
            notes.append(f"vanacore/logs/{rel}: could not be read ({e.__class__.__name__})")
            continue
        if full == found[0][1]:
            notes += _disconnect_note(data, "VanaCore")
        if not add(archive, "vanacore/logs/" + rel, blank_login(data)):
            continue
        room -= len(data)
        count += 1
        if cut:
            notes.append(f"vanacore/logs/{rel}: only its last {len(data) // 1024} KB")
    newest = time.strftime("%Y-%m-%d %H:%M", time.localtime(found[0][0]))
    return [f"vanacore: {count} of {len(found)} log(s), newest first (the newest from {newest})"] + notes


def add_ashita(archive, add, ashita_dir):
    """Ashita's newest session logs (Ashita\\logs\\*.txt) and its newest crash dump. Returns lines for about.txt."""
    if not ashita_dir or not os.path.isdir(ashita_dir):
        return ["ashita: no Ashita folder set"]
    notes = []
    folder = os.path.join(ashita_dir, "logs")
    try:
        names = [n for n in os.listdir(folder) if n.lower().endswith((".txt", ".log"))]
        logs = sorted((os.path.join(folder, n) for n in names), key=os.path.getmtime, reverse=True)[:ASHITA_LOGS]
    except OSError:
        logs = []
    count = 0
    for full in logs:
        try:
            data, _cut = tail(full, FILE_TAIL)
        except OSError:
            continue
        if full == logs[0]:
            notes += _disconnect_note(data, "Ashita")
        if add(archive, "ashita/logs/" + os.path.basename(full), blank_login(data)):
            count += 1
    notes.append(f"ashita: {count} session log(s), the newest" if logs else "ashita: no session logs in Ashita\\logs")

    # Ashita's docs don't say where its crash dumps go: the newest .dmp anywhere in its folder
    dumps = []
    for root, _dirs, files in os.walk(ashita_dir):
        for n in files:
            if n.lower().endswith(".dmp"):
                full = os.path.join(root, n)
                try:
                    dumps.append((os.path.getmtime(full), full))
                except OSError:
                    pass
    if not dumps:
        notes.append("ashita: no crash dump")
        return notes
    when, full = max(dumps)
    rel = os.path.relpath(full, ashita_dir)
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(when))
    try:
        if os.path.getsize(full) > DUMP_MAX:
            notes.append(f"ashita: crash dump {rel} (from {stamp}) is too big to send, ask for it if needed")
            return notes
        with open(full, "rb") as f:
            if add(archive, "ashita/crash/" + os.path.basename(full), f.read()):
                notes.append(f"ashita: crash dump {rel} (from {stamp})")
    except OSError as e:
        notes.append(f"ashita: crash dump {rel} could not be read ({e.__class__.__name__})")
    return notes


def add_crash_file(archive, add, full):
    """Return an accurate note even if a dump disappeared or did not fit."""
    name = os.path.basename(full)
    try:
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(full)))
        if name.endswith(".dmp") and os.path.getsize(full) > DUMP_MAX:
            return f"crash: {name} (from {stamp}) is too big to send"
        with open(full, "rb") as f:
            if not add(archive, "crash/" + name, f.read()):
                return f"crash: {name} (from {stamp}) did not fit"
    except OSError as e:
        return f"crash: {name} could not be read ({e.__class__.__name__})"
    return f"crash: {name} (from {stamp})"


def prune(out_dir, keep=KEEP):
    """Keeps the newest `keep` bundles in the reports folder (only the ones this makes)."""
    try:
        mine = sorted(n for n in os.listdir(out_dir) if n.startswith(PREFIX) and n.endswith(".zip"))
    except OSError:
        return
    for n in mine[:-keep] if len(mine) > keep else []:
        try:
            os.remove(os.path.join(out_dir, n))
        except OSError:
            pass


def in_game_mode():
    """True in Steam's Game Mode on a Deck: no file manager to show, and no Discord to drag into."""
    if os.name == "nt" or sys.platform == "darwin":
        return False
    try:
        import launcher_linux
        return bool(launcher_linux.in_game_mode())
    except Exception:
        return False


def show_in_folder(path):
    """Opens the folder with the zip selected (Windows, Mac: Finder); Linux: the folder, in the desktop's own program.
    Mac and Linux go through the launcher's own opener, which gives the started program the system's environment back
    (launcher_linux.fix_frozen_environment)."""
    folder = os.path.dirname(path)
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        return
    import launcher_linux
    if sys.platform == "darwin":
        env = dict(os.environ)
        launcher_linux.fix_frozen_environment(env)
        subprocess.Popen(["/usr/bin/open", "-R", path], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    else:
        launcher_linux.open_path(folder)
