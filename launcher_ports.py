"""Who holds a game server's port (2026-12-18, a Steam Deck tester: "xi_profile stopped unexpectedly ... bind: Address
already in use"), and (2026-12-19) PLAY's check of every game port before the servers start (check_ports,
wait_until_free).

When a server stops on start because its port is taken, PLAY writes into logs/launcher.log which port it was and what
holds it: the program, its process number and the connection. On Windows, Linux and macOS the game's default ports
(54001-54003, 54230, 54231, 51220, 51240) lie inside the range the system hands out to ordinary outgoing connections,
so any program's connection can sit on one of them for a while. Nothing is changed or stopped here: it only looks.

  Linux    /proc/net/{tcp,tcp6,udp,udp6} and /proc/<pid>/fd (no administrator rights; another user's program shows
           its user, not its name)
  Windows  netstat -ano, then tasklist for the program's name
  macOS    lsof
"""
import os
import re
import subprocess
import sys

IS_WINDOWS = os.name == "nt"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0

# What each server listens on with the server's default settings (settings/default/network.lua): (protocol, port, what)
DEFAULT_PORTS = {
    "xi_connect": [("TCP", 54231, "login"), ("TCP", 54230, "lobby"), ("TCP", 54001, "lobby view")],
    "xi_world": [("TCP", 54003, "world messages (ZMQ)")],
    "xi_search": [("TCP", 54002, "search")],
    "xi_profile": [("TCP", 51220, "profile"), ("TCP", 51240, "chat (IRC)")],
    "xi_map": [("UDP", 54230, "game world")],
}
# (setting in settings/network.lua, server, protocol, what): a port the player's own settings moved
SETTINGS = [("LOGIN_AUTH_PORT", "xi_connect", "TCP", "login"), ("LOGIN_DATA_PORT", "xi_connect", "TCP", "lobby"),
            ("LOGIN_VIEW_PORT", "xi_connect", "TCP", "lobby view"), ("ZMQ_PORT", "xi_world", "TCP", "world messages (ZMQ)"),
            ("SEARCH_PORT", "xi_search", "TCP", "search"), ("PROFILE_PORT", "xi_profile", "TCP", "profile"),
            ("MAP_PORT", "xi_map", "UDP", "game world")]

BUSY_WORDS = ("address already in use", "only one usage of each socket address",
              "forbidden by its access permissions")

TCP_STATES = {"01": "ESTABLISHED", "02": "SYN_SENT", "03": "SYN_RECV", "04": "FIN_WAIT1", "05": "FIN_WAIT2",
              "06": "TIME_WAIT", "07": "CLOSE", "08": "CLOSE_WAIT", "09": "LAST_ACK", "0A": "LISTEN", "0B": "CLOSING"}


def server_ports(server_dir=""):
    """{server: [(protocol, port, what)]}: the defaults, with any port the server's own settings/network.lua sets."""
    ports = {name: list(items) for name, items in DEFAULT_PORTS.items()}
    try:
        with open(os.path.join(server_dir, "settings", "network.lua"), encoding="utf-8", errors="replace") as f:
            text = re.sub(r"--[^\n]*", "", f.read())
    except OSError:
        return ports
    for key, name, proto, what in SETTINGS:
        found = re.search(r"\b" + key + r"\s*=\s*(\d+)", text)
        if found and int(found.group(1)):
            ports[name] = [p for p in ports[name] if p[2] != what] + [(proto, int(found.group(1)), what)]
    return ports


def failed_server(text):
    """'xi_profile' from the launcher's "xi_profile stopped unexpectedly." when the reason is a busy port, else None."""
    low = str(text).lower()
    if not any(word in low for word in BUSY_WORDS):
        return None
    found = re.search(r"\b(xi_[a-z]+) stopped", str(text))
    return found.group(1) if found else None


# ----- Linux: /proc -----
def _hex_address(text):
    """'0100007F:C834' or a 32-digit IPv6 address with its port -> ('127.0.0.1', 51252)."""
    addr, port = text.split(":")
    raw = bytes.fromhex(addr)
    words = b"".join(raw[i:i + 4][::-1] for i in range(0, len(raw), 4))      # each 32-bit word is little-endian
    if len(words) == 4:
        host = ".".join(str(b) for b in words)
    elif words[:12] == b"\0" * 10 + b"\xff\xff":
        host = ".".join(str(b) for b in words[12:])                         # IPv4 seen through IPv6
    else:
        host = "[" + ":".join(words[i:i + 2].hex() for i in range(0, 16, 2)) + "]"
    return host, int(port, 16)


def parse_proc_net(text, proto, port):
    """Rows of one /proc/net/{tcp,udp}[6] file whose local port is `port`: dicts with local, remote, state, uid, inode."""
    rows = []
    for line in text.splitlines()[1:]:
        cols = line.split()
        if len(cols) < 10:
            continue
        try:
            local, remote = _hex_address(cols[1]), _hex_address(cols[2])
        except ValueError:
            continue
        if local[1] != port:
            continue
        state = TCP_STATES.get(cols[3].upper(), cols[3]) if proto == "TCP" else ""
        rows.append({"local": f"{local[0]}:{local[1]}", "remote": f"{remote[0]}:{remote[1]}", "state": state,
                     "uid": int(cols[7]) if cols[7].isdigit() else None, "inode": cols[9],
                     "family": "6" if local[0].startswith("[") else "4"})    # (an IPv4-mapped one reads as IPv4)
    return rows


def _socket_owners(inodes, proc="/proc"):
    """{inode: (pid, program)} for the sockets of processes this user may look into."""
    owners, wanted = {}, {f"socket:[{i}]" for i in inodes if i and i != "0"}
    if not wanted:
        return owners
    try:
        pids = [n for n in os.listdir(proc) if n.isdigit()]
    except OSError:
        return owners
    for pid in pids:
        fd_dir = os.path.join(proc, pid, "fd")
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue                                     # another user's process: not ours to look into
        for fd in fds:
            try:
                link = os.readlink(os.path.join(fd_dir, fd))
            except OSError:
                continue
            if link in wanted:
                try:
                    with open(os.path.join(proc, pid, "comm"), encoding="utf-8", errors="replace") as f:
                        name = f.read().strip()
                except OSError:
                    name = "?"
                owners[link[8:-1]] = (int(pid), name)
    return owners


def _user_name(uid):
    try:
        import pwd
        return pwd.getpwuid(uid).pw_name
    except Exception:
        return str(uid)


def holders_linux(proto, port, proc="/proc"):
    rows = []
    for name in (("tcp", "tcp6") if proto == "TCP" else ("udp", "udp6")):
        try:
            with open(os.path.join(proc, "net", name), encoding="ascii", errors="replace") as f:
                rows += parse_proc_net(f.read(), proto, port)
        except OSError:
            pass
    owners = _socket_owners([r["inode"] for r in rows], proc)
    for row in rows:
        pid, program = owners.get(row["inode"], (None, None))
        row["pid"], row["program"] = pid, program
        if program is None:
            if row["inode"] == "0":
                row["program"] = ("no program (a connection that was just closed)" if row["state"] == "TIME_WAIT"
                                  else "no program (a connection that is closing)")
            elif row["uid"] is not None:
                row["program"] = f"a program of the user '{_user_name(row['uid'])}' (not visible to the launcher)"
    return rows


# ----- Windows: netstat + tasklist -----
def _decode(raw):
    for codec in ("oem", "mbcs", "utf-8"):
        try:
            return raw.decode(codec, "replace")
        except LookupError:
            continue
    return raw.decode("latin-1", "replace")


def parse_netstat(text, proto, port):
    """Rows of `netstat -ano` whose local port is `port`."""
    rows = []
    for line in text.splitlines():
        cols = line.split()
        if len(cols) < 4 or cols[0].upper() != proto:
            continue
        local, remote = cols[1], cols[2]
        if not local.rsplit(":", 1)[-1] == str(port):
            continue
        state = cols[3] if proto == "TCP" and len(cols) >= 5 else ""
        pid = cols[-1] if cols[-1].isdigit() else None
        rows.append({"local": local, "remote": remote, "state": state, "pid": int(pid) if pid else None,
                     "program": None, "family": "6" if local.startswith("[") else "4"})
    return rows


def parse_tasklist(text):
    """The program's name from `tasklist /FO CSV /NH`'s answer, or None."""
    found = re.match(r'\s*"([^"]+)","(\d+)"', text)
    return found.group(1) if found else None


def _run(cmd, timeout=10):
    done = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    return _decode(done.stdout)


def holders_windows(proto, port, run=_run):
    rows = parse_netstat(run(["netstat", "-ano", "-p", proto]) + "\n" + run(["netstat", "-ano", "-p", proto + "v6"]),
                         proto, port)
    names = {}
    for row in rows:
        pid = row["pid"]
        if pid is None:
            continue
        if pid == 0:
            row["program"] = "no program (a connection that was just closed)"
            continue
        if pid not in names:
            try:
                names[pid] = parse_tasklist(run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"]))
            except Exception:                    # (2026-12-19) a tasklist that failed or hung never drops the holder
                names[pid] = None
            if not names[pid]:
                names[pid] = os.path.basename(program_path(pid) or "") or "?"
        row["program"] = names[pid]
    return rows


# ----- macOS: lsof -----
def parse_lsof(text, port=None):
    """Rows of `lsof -nP -i...`. port: only sockets whose LOCAL port it is (lsof -iTCP:N also lists connections whose
    far end is N, 2026-12-19)."""
    rows = []
    for line in text.splitlines()[1:]:
        cols = line.split()
        if len(cols) < 9:
            continue
        name = " ".join(cols[8:])
        state = name[name.find("(") + 1:name.find(")")] if "(" in name else ""
        local, _, remote = name.split(" ")[0].partition("->")
        if port is not None and local.rsplit(":", 1)[-1] != str(port):
            continue
        rows.append({"local": local, "remote": remote, "state": state,
                     "pid": int(cols[1]) if cols[1].isdigit() else None, "program": cols[0],
                     "family": "6" if cols[4].upper() == "IPV6" else "4"})
    return rows


def holders_mac(proto, port, run=_run):
    return parse_lsof(run(["lsof", "-nP", f"-i{proto}:{port}"]), port)


def holders(proto, port):
    """Every socket of this computer on that local port, as dicts (local, remote, state, pid, program)."""
    if IS_WINDOWS:
        return holders_windows(proto, port)
    if IS_MAC:
        return holders_mac(proto, port)
    return holders_linux(proto, port)


def describe(row):
    who = row.get("program") or "?"
    if row.get("pid"):
        who += f" (PID {row['pid']})"
    what = row["local"]
    if row.get("remote") and not (row["remote"].endswith(":0") or row["remote"].startswith("*")):   # (none: listening)
        what += " -> " + row["remote"]
    if row.get("state"):
        what += f" ({row['state']})"
    return f"{who}: {what}"


def busy_report(text, server_dir="", find=holders):
    """Lines for launcher.log when `text` (the launcher's error) says a server's port was taken: each of that server's
    ports, and what holds it now. [] for any other error. Never raises."""
    try:
        name = failed_server(text)
        if not name:
            return []
        lines = [f"Ports of {name} (it could not open one of them):"]
        for proto, port, what in server_ports(server_dir).get(name, []):
            try:
                rows = find(proto, port)
            except Exception as e:
                lines.append(f"  {proto} {port} ({what}): could not be looked at ({type(e).__name__}: {e})")
                continue
            if not rows:
                lines.append(f"  {proto} {port} ({what}): free now (what held it has let it go)")
                continue
            lines.append(f"  {proto} {port} ({what}): held by")
            lines += ["    " + describe(row) for row in rows]
        return lines
    except Exception as e:
        return [f"Could not look at the ports ({type(e).__name__}: {e})."]


# ----- (2026-12-19, the owner: "a port availability check when play is pressed, and if there is a port conflict it asks
# the player to close the program that has the port") the check at PLAY -----
# Windows lends 49152-65535 to every program's outgoing connections, Linux 32768-60999, macOS 49152-65535, and the
# game's default ports (54001-54003, 54230, 54231, 51220, 51240) lie inside. Now and then a browser's, Discord's or any
# app's connection sits on one of them when PLAY is pressed, and a server then stops with "bind: ...". The launcher no
# longer changes the system's range (the netsh prompt of 2026-12-18 is gone: the launcher never changes OS settings).
# Before the servers start, PLAY looks at every port they are about to open and, when one is taken, names the program
# holding it, says what to do, and waits for Try again, Start anyway or Stop. Nothing is changed or stopped here: it
# only looks.
#
# What counts: a socket of this computer whose LOCAL port is a game port (a listener, an outgoing connection's own
# port, UDP) and that can stand in the way of the servers, which open IPv4 sockets only:
#   - not a connection that has just closed and has no program any more (process 0 on Windows; TIME_WAIT on Linux and
#     macOS, where a connection still closing does count). The login, search and profile servers open their ports with
#     SO_REUSEADDR (asio's acceptor default, set by
#     hand in login and search), the map server's port is UDP (no TIME_WAIT), and ZeroMQ uses SO_REUSEADDR on Linux and
#     macOS and SO_EXCLUSIVEADDRUSE on Windows; on Windows a listener opens a port in TIME_WAIT all the same (tried on
#     2026-12-19, with and without either option). Counting them would hold PLAY for up to two minutes after every
#     quick restart.
#   - not an IPv6 socket: on Windows one never blocks an IPv4 bind (tried on this PC, 2026-12-19); on Linux and macOS
#     only a wildcard listener ([::] or *, which takes IPv4 too unless IPv6-only) and an IPv4-mapped address (::ffff:)
#     do.
# Windows can also set whole blocks of ports aside for Hyper-V, WSL or Docker ("excluded port ranges", from WinNAT): no
# program holds them and netstat shows nothing, so that list is read too (netsh ... show excludedportrange: read only).
# A range an administrator added by hand (marked '*') does not stop a program's own bind, so only unmarked ones count.
# A false alarm never stops play: the window has Start anyway, and a world only warns.

# What the window says for each kind of holder (with the program's name and folder filled in)
KIND_ADVICE = {
    "program": "Close {program}, then press Try again.",
    "game": ("That is another copy of the game's servers{where}, such as a test install or another launcher's world. "
             "Close that copy (its launcher or its world) first, then press Try again."),
    "own": ("That is the game's own server from an earlier start, still running. End it in {monitor} ({program}, "
            "process {pid}), then press Try again."),
    "launcher": ("That is another XI: Forever Offline launcher{where}. Close it, then press Try again."),
    "self": ("That is one of this launcher's own connections. It closes by itself within a minute: press Try again "
             "then."),
    "system": ("Windows or a system service holds it ({program}). It is often freed within a minute (press Try again "
               "then); otherwise restart the PC."),
    "closed": ("A connection that just closed is still holding this port. The system frees it within about two "
               "minutes; then press Try again."),
    "closing": ("A connection that is closing is still holding this port. The system frees it within about two "
                "minutes; then press Try again."),
    "reserved": ("Windows has set this port aside (Hyper-V, WSL or Docker reserve blocks of ports: {span}). Nothing "
                 "here can be closed for it, and the launcher does not change Windows' settings. Restarting the PC "
                 "usually clears it."),
}
# Windows' own parts that hold ports for services (process 4 is the kernel itself, e.g. http.sys)
SYSTEM_PROGRAMS = {"system", "svchost.exe", "services.exe", "lsass.exe", "wininit.exe", "spoolsv.exe", "smss.exe",
                   "csrss.exe", "system idle process", "registry", "memory compression", "launchd", "systemd",
                   "systemd-resolved", "systemd-networkd", "avahi-daemon", "mDNSResponder", "mdnsresponder"}
LAUNCHER_NAMES = ("xi forever offline", "xi-forever-offline")
CLOSED_STATES = {"TIME_WAIT", "TIME-WAIT", "TIMEWAIT"}


class CheckFailed(Exception):
    """The ports could not be looked at (netstat, lsof or /proc failed or hung): PLAY goes on without the check."""


def program_path(pid):
    """The program file of a process, or None when it cannot be read (another user's, or a part of the system). Only
    looks; never raises."""
    try:
        pid = int(pid)
        if pid <= 4:
            return None
        if IS_WINDOWS:
            import ctypes
            from ctypes import wintypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.restype = wintypes.HANDLE
            handle = kernel.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return None
            try:
                size = wintypes.DWORD(1024)
                buffer = ctypes.create_unicode_buffer(1024)
                if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                    return buffer.value or None
                return None
            finally:
                kernel.CloseHandle(handle)
        if IS_MAC:
            done = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, timeout=5)
            text = _decode(done.stdout).strip()
            return text if text.startswith("/") else None
        return os.readlink(f"/proc/{pid}/exe")
    except Exception:
        return None


def _in_server_folder(path):
    """A program inside a game server's folder (beside xi_map), such as a renamed copy of a server."""
    if not path:
        return False
    folder = os.path.dirname(path)
    return any(os.path.isfile(os.path.join(folder, name)) for name in ("xi_map.exe", "xi_map"))


def _same_folder(a, b):
    try:
        return bool(a and b) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))
    except Exception:
        return False


def classify(row, own_pid=None, server_dir=None):
    """What holds a port, for the window: 'closed' (left out), 'closing' (Linux: no program, not yet TIME_WAIT), 'self',
    'own' (this install's own server, still running), 'game', 'launcher', 'system' or 'program'."""
    program = str(row.get("program") or "")
    low = program.lower()
    pid = row.get("pid")
    if pid == 0 or (not pid and str(row.get("state") or "").upper() in CLOSED_STATES):
        return "closed"                          # (Windows' process 0; elsewhere TIME_WAIT only)
    if not pid and low.startswith("no program"):
        return "closing"                         # (Linux: a connection still closing, no program: it can be in the way)
    if pid and own_pid and int(pid) == int(own_pid):
        return "self"
    path = str(row.get("path") or "")
    base = os.path.basename(path).lower() or low
    if base.startswith("xi_") or low.startswith("xi_") or _in_server_folder(path):
        return "own" if server_dir and _same_folder(os.path.dirname(path), server_dir) else "game"
    if any(name in base or name in low for name in LAUNCHER_NAMES):
        return "launcher"
    if pid == 4 or low in SYSTEM_PROGRAMS or base in SYSTEM_PROGRAMS or "of the user 'root'" in low:
        return "system"
    return "program"


def _ipv6_only_default():
    """Linux: whether a wildcard IPv6 listener leaves IPv4 alone (net.ipv6.bindv6only, 0 on every common system)."""
    try:
        with open("/proc/sys/net/ipv6/bindv6only", encoding="ascii") as handle:
            return handle.read().strip() == "1"
    except OSError:
        return False


def blocks_ipv4(row, windows=None, v6only=None):
    """Whether a socket can stand in the way of the servers' IPv4 sockets (see above)."""
    windows = IS_WINDOWS if windows is None else windows
    local = str(row.get("local") or "")
    host = local.rsplit(":", 1)[0] if ":" in local else local
    six = row.get("family") == "6" or host.startswith("[") or host.count(":") >= 2
    if not six:
        return True
    if windows:
        return False
    host = host.strip("[]").lower()
    if host.startswith("::ffff:") and "." in host:
        return True                                              # an IPv4 address through an IPv6 socket
    if host in ("*", "::", "0:0:0:0:0:0:0:0") or re.fullmatch(r"(0000:){7}0000", host):
        return not (_ipv6_only_default() if v6only is None else v6only)
    return False


def parse_excluded(text):
    """[(start, end, administered)] from `netsh int ipv4 show excludedportrange protocol=tcp`. Only lines of two numbers
    are read (the words around them are in Windows' own language); administered: the range ends in '*' (added by hand
    with add excludedportrange)."""
    spans = []
    for line in (text or "").splitlines():
        found = re.match(r"\s*(\d+)\s+(\d+)\s*(\*?)\s*$", line)
        if found:
            start, end = int(found.group(1)), int(found.group(2))
            if 0 < start <= end <= 65535:
                spans.append((start, end, bool(found.group(3))))
    return spans


def excluded_ranges(proto, run=_run):
    """Windows: the IPv4 port ranges the system (WinNAT: Hyper-V, WSL, Docker) has set aside for `proto`, [(start, end)]
    (the servers open IPv4 sockets only, so IPv6's ranges do not matter). A range an administrator added ('*') is left
    out: it does not stop a program's own bind. [] elsewhere or when netsh cannot be asked. Read only."""
    if not IS_WINDOWS and run is _run:
        return []
    try:
        return sorted({(a, b) for a, b, by_hand in parse_excluded(run(["netsh", "int", "ipv4", "show", "excludedportrange",
                                                                          "protocol=" + proto.lower()])) if not by_hand})
    except Exception:
        return []


def _once(run):
    """run() for one check: each question asked once; one that failed or hung is not asked again, and after a program
    hung (netstat, tasklist, netsh) it is not asked anything more (each would wait as long)."""
    asked, hung = {}, {}

    def once(cmd):
        key = tuple(cmd)
        if key[0] in hung:
            raise CheckFailed(f"{' '.join(hung[key[0]])} did not answer")
        if key not in asked:
            try:
                asked[key] = ("ok", run(cmd))
            except subprocess.TimeoutExpired:
                hung[key[0]] = key
                asked[key] = ("failed", CheckFailed(f"{' '.join(key)} did not answer"))
            except Exception as e:
                asked[key] = ("failed", CheckFailed(f"{' '.join(key)}: {type(e).__name__}: {e}"))
        kind, value = asked[key]
        if kind == "failed":
            raise value
        return value
    return once


def snapshot_finder(run=_run):
    """holders() for one check of many ports: on Windows each netstat and tasklist question is asked once (a netstat
    per port took seconds), elsewhere as holders()."""
    if not IS_WINDOWS and run is _run:
        return holders
    once = _once(run)
    return lambda proto, port: holders_windows(proto, port, run=once)


def snapshot_excluded(run=_run):
    """excluded_ranges() for one check: netsh is asked once per protocol, and not again after it failed or hung."""
    if not IS_WINDOWS and run is _run:
        return lambda proto: []
    once = _once(run)
    return lambda proto: excluded_ranges(proto, run=once)


def check_ports(server_dir="", servers=None, find=None, excluded=None, own_pid=None, path_of=None, windows=None):
    """Every game port of this install (settings/network.lua) that something holds now, for the servers about to start:
    [{"proto", "port", "what", "servers", "rows": [row + "kind", "path"], "reserved": (start, end) or None}].
    [] when all are free. Connections that just closed and IPv6 sockets that leave IPv4 alone are left out. A port that
    cannot be looked at raises CheckFailed (naming it): PLAY then goes on without the check."""
    find = find or snapshot_finder()
    path_of = path_of or program_path
    own_pid = os.getpid() if own_pid is None else own_pid
    spans_of = excluded if excluded is not None else snapshot_excluded()
    ports = {}
    for name, items in server_ports(server_dir).items():
        if servers is not None and name not in servers:
            continue
        for proto, port, what in items:
            entry = ports.setdefault((proto, port), {"proto": proto, "port": port, "what": what, "servers": []})
            entry["servers"].append(name)
    spans_cache = {}
    found = []
    for (proto, port), entry in sorted(ports.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        try:
            rows = list(find(proto, port))
        except Exception as e:
            raise CheckFailed(f"port {proto} {port} could not be looked at ({type(e).__name__}: {e})") from e
        busy = []
        for row in rows:
            row = dict(row)
            if classify(row, own_pid) == "closed" or not blocks_ipv4(row, windows):
                continue
            if row.get("pid") and not row.get("path"):
                row["path"] = path_of(row["pid"])
            row["kind"] = classify(row, own_pid, server_dir)
            busy.append(row)
        if proto not in spans_cache:
            try:
                spans_cache[proto] = spans_of(proto)
            except Exception:
                spans_cache[proto] = []
        reserved = next(((a, b) for a, b, *_rest in spans_cache[proto] if a <= port <= b), None)
        if busy or reserved:
            found.append(dict(entry, rows=busy, reserved=reserved))
    return found


def _program_words(row):
    program = row.get("program") or "a program"
    if row.get("pid"):
        program += f" (process {row['pid']})"
    return program


def advice(row, reserved=None):
    """The plain sentence for one holder (or for a reserved range when row is None)."""
    if row is None:
        return KIND_ADVICE["reserved"].format(span=f"{reserved[0]}-{reserved[1]}" if reserved else "")
    folder = os.path.dirname(row.get("path") or "")
    where = f" (in {folder})" if folder else ""
    name = row.get("program") or "that program"
    if name.lower().endswith(".exe") and row["kind"] == "program":
        name = name[:-4]
    monitor = "Task Manager" if IS_WINDOWS else ("Activity Monitor" if IS_MAC else "your system monitor")
    return KIND_ADVICE.get(row["kind"], KIND_ADVICE["program"]).format(program=name, where=where, pid=row.get("pid"),
                                                                        monitor=monitor)


def window_text(found, world=False):
    """The window's text: for each busy port a heading, who holds it, and what to do. world: the same words for a
    world's log, where nobody presses a button."""
    parts = []
    for item in found:
        parts.append(f"## Port {item['port']} ({item['what']}, {item['proto']})")
        seen = set()
        for row in item["rows"]:
            key = (row.get("pid"), row.get("program"))
            if key in seen:
                continue
            seen.add(key)
            line = "- Held by " + _program_words(row)
            if row.get("path"):
                line += ", " + os.path.dirname(row["path"])
            parts.append(line)
            parts.append(advice(row))
        if item.get("reserved"):
            parts.append(f"- Set aside by Windows ({item['reserved'][0]}-{item['reserved'][1]})")
            parts.append(advice(None, item["reserved"]))
        parts.append("")
    if world:
        parts.append("The game's servers need these ports free. The world starts anyway: if a server cannot open its "
                     "port, the log says which program holds it.")
        return "\n".join(parts).replace(", then press Try again", "").replace(" (press Try again then)", "") \
            .replace(": press Try again then", "").replace("; then press Try again", "")
    parts.append("The game's servers need these ports free. Try again checks them all again. Start anyway goes on (if "
                 "a server then cannot open its port, the launcher says which program holds it). Stop ends PLAY "
                 "(nothing has been started).")
    return "\n".join(parts)


def log_lines(found):
    """The same, for launcher.log (one line per holder, with the connection)."""
    lines = []
    for item in found:
        lines.append(f"Port {item['proto']} {item['port']} ({item['what']}, for {', '.join(item['servers'])}) is in use:")
        for row in item["rows"]:
            lines.append(f"    {describe(row)} [{row['kind']}]" + (f" {row['path']}" if row.get("path") else ""))
        if item.get("reserved"):
            lines.append(f"    set aside by Windows: {item['reserved'][0]}-{item['reserved'][1]}")
    return lines


def wait_until_free(server_dir="", ask=None, log=print, servers=None, check=None):
    """PLAY's check before the servers start. True when PLAY goes on: every port is free (now, or after Try again), the
    player chose Start anyway, or the check could not be made. With ask (the window: ask(text) -> 'retry', 'anyway' or
    anything else for Stop) it asks until one of those; without one (a world with nobody to answer) it logs the plain
    message as a warning and goes on. False only for Stop. Never raises."""
    check = check or (lambda: check_ports(server_dir, servers=servers))
    try:
        found = check()
    except Exception as e:
        log(f"Could not check the game's ports ({type(e).__name__}: {e}) - starting anyway.")
        return True
    while found:
        log("\n".join(log_lines(found)))
        if ask is None:
            log("Warning: " + window_text(found, world=True))
            return True
        answer = ask(window_text(found))
        if answer == "anyway":
            log("Ports in use: started anyway, as the player chose.")
            return True
        if answer != "retry":
            return False
        try:
            found = check()
        except Exception as e:
            log(f"Could not check the game's ports ({type(e).__name__}: {e}) - starting anyway.")
            return True
    return True


def box_hint(text, server_dir="", find=holders):
    """A few lines for the error box when a server could not open its port: which program holds it now (not one of
    the game's own servers). '' for any other error."""
    try:
        name = failed_server(text)
        if not name:
            return ""
        lines = []
        for proto, port, what in server_ports(server_dir).get(name, []):
            for row in find(proto, port):
                program = (row.get("program") or "").lower()
                if program.startswith("xi_") or not row.get("pid"):
                    continue
                lines.append(f"Port {port} ({what}) is held by {describe(row)}")
        if not lines:
            return ""
        return ("\n\n" + "\n".join(lines[:4]) + "\n\nThat is another program's connection that the system happened to "
                "give one of the game's ports. Closing that program (or waiting a minute) frees it.")
    except Exception:
        return ""
