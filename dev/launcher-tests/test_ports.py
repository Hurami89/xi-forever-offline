"""Who holds a game server's busy port, for launcher.log (launcher_ports, 2026-12-18), and (2026-12-19) PLAY's check of
the ports before the servers start, with its Try again / Stop window. Saved outputs only: nothing here runs netstat,
tasklist, netsh or lsof, or reads this computer's /proc.
python dev/launcher-tests/test_ports.py"""
import os
import re
import shutil
import sys
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_ports as P  # noqa: E402

TMP = os.path.join(KIT, "tmp", "test_ports")       # the kit's own git-ignored tmp folder, never the system's

DECK_ERROR = ("xi_profile stopped unexpectedly.\n\nLast lines of its log:\n"
              "[12/18/26 08:52:34:922][profile][critical] The profile-server could not start: bind: Address already in use (run:344)")

# /proc/net/tcp: 127.0.0.1:51240 -> 127.0.0.1:3306 ESTABLISHED (inode 4242), 0.0.0.0:51220 TIME_WAIT (inode 0),
# and a line for another port
PROC_TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:C828 0100007F:0CEA 01 00000000:00000000 00:00000000 00000000  1000        0 4242 1 0000000000000000 20 4 30 10 -1
   1: 00000000:C814 0100007F:D2F1 06 00000000:00000000 03:00000F9C 00000000     0        0 0 3 0000000000000000
   2: 0100007F:0CEA 0100007F:C828 01 00000000:00000000 00:00000000 00000000   999        0 5151 1 0000000000000000 20 4 30 10 -1
"""
PROC_TCP6 = """  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000000000000000000001000000:C828 00000000000000000000000001000000:01BB 01 00000000:00000000 00:00000000 00000000  1000        0 777 1 0000000000000000 20 4 30 10 -1
"""

NETSTAT = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1100
  TCP    127.0.0.1:51240        127.0.0.1:3306         ESTABLISHED     6120
  TCP    127.0.0.1:3306         127.0.0.1:51240        ESTABLISHED     5004
  TCP    127.0.0.1:51220        127.0.0.1:443          TIME_WAIT       0
  TCP    [::]:51220             [::]:0                 LISTENING       7000
"""
NETSTAT_UDP = """
  Proto  Local Address          Foreign Address        State           PID
  UDP    0.0.0.0:54230          *:*                                    8000
"""
TASKLIST = '"mysqld.exe","6120","Console","1","210,112 K"\r\n'

LSOF = """COMMAND   PID  USER   FD   TYPE             DEVICE SIZE/OFF NODE NAME
Python  4321  meli   12u  IPv4 0x1234567890abcdef      0t0  TCP 127.0.0.1:51240->127.0.0.1:3306 (ESTABLISHED)
"""

# (2026-12-19) /proc/net/tcp6 with a wildcard listener, ::1 and an IPv4-mapped connection, all on 54230
PROC_TCP6_PLAY = """  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000000000000000000000000000:D3D6 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 900 1 0000000000000000 20 4 30 10 -1
   1: 00000000000000000000000001000000:D3D6 00000000000000000000000001000000:CB20 01 00000000:00000000 00:00000000 00000000  1000        0 901 1 0000000000000000 20 4 30 10 -1
   2: 0000000000000000FFFF00000100007F:D3D6 0000000000000000FFFF00000100007F:CB21 01 00000000:00000000 00:00000000 00000000  1000        0 902 1 0000000000000000 20 4 30 10 -1
"""
# lsof -nP -iTCP:54230 on a Mac: IPv4 and IPv6 wildcard listeners, ::1, a mapped one, and a connection whose FAR end is
# 54230 (its own port is 61000)
LSOF_PLAY = """COMMAND   PID  USER   FD   TYPE             DEVICE SIZE/OFF NODE NAME
nginx      70  meli    6u  IPv4 0x1               0t0  TCP *:54230 (LISTEN)
nginx      70  meli    7u  IPv6 0x2               0t0  TCP *:54230 (LISTEN)
ssh        71  meli    3u  IPv6 0x3               0t0  TCP [::1]:54230 (LISTEN)
java       72  meli    9u  IPv6 0x4               0t0  TCP [::ffff:127.0.0.1]:54230->[::ffff:127.0.0.1]:3306 (ESTABLISHED)
curl       73  meli    5u  IPv4 0x5               0t0  TCP 127.0.0.1:61000->127.0.0.1:54230 (ESTABLISHED)
"""


class Reading(unittest.TestCase):
    def test_failed_server_only_for_a_busy_port(self):
        self.assertEqual(P.failed_server(DECK_ERROR), "xi_profile")
        self.assertEqual(P.failed_server("xi_map stopped unexpectedly.\n\nbind: Only one usage of each socket address "
                                         "(protocol/network address/port) is normally permitted."), "xi_map")
        self.assertIsNone(P.failed_server("xi_map stopped unexpectedly.\n\nSegmentation fault"))
        self.assertIsNone(P.failed_server("Missing C:\\x\\xi_map.exe - did the build finish?"))

    def test_hex_addresses(self):
        self.assertEqual(P._hex_address("0100007F:C828"), ("127.0.0.1", 51240))
        self.assertEqual(P._hex_address("00000000000000000000000001000000:C828"),
                         ("[0000:0000:0000:0000:0000:0000:0000:0001]", 51240))
        self.assertEqual(P._hex_address("0000000000000000FFFF00000100007F:C834"), ("127.0.0.1", 51252))

    def test_proc_net_rows(self):
        rows = P.parse_proc_net(PROC_TCP, "TCP", 51240)
        self.assertEqual(len(rows), 1)                       # (3306's own side of the connection is not on 51240)
        self.assertEqual(rows[0]["local"], "127.0.0.1:51240")
        self.assertEqual(rows[0]["remote"], "127.0.0.1:3306")
        self.assertEqual(rows[0]["state"], "ESTABLISHED")
        self.assertEqual((rows[0]["uid"], rows[0]["inode"]), (1000, "4242"))
        waiting = P.parse_proc_net(PROC_TCP, "TCP", 51220)
        self.assertEqual((waiting[0]["state"], waiting[0]["inode"]), ("TIME_WAIT", "0"))
        self.assertEqual(len(P.parse_proc_net(PROC_TCP6, "TCP", 51240)), 1)

    def test_netstat_and_tasklist(self):
        rows = P.parse_netstat(NETSTAT, "TCP", 51240)
        self.assertEqual([(r["local"], r["remote"], r["state"], r["pid"]) for r in rows],
                         [("127.0.0.1:51240", "127.0.0.1:3306", "ESTABLISHED", 6120)])
        self.assertEqual(len(P.parse_netstat(NETSTAT, "TCP", 51220)), 2)
        udp = P.parse_netstat(NETSTAT_UDP, "UDP", 54230)
        self.assertEqual((udp[0]["pid"], udp[0]["state"]), (8000, ""))
        self.assertEqual(P.parse_tasklist(TASKLIST), "mysqld.exe")
        self.assertIsNone(P.parse_tasklist("INFO: No tasks are running which match the specified criteria.\r\n"))

    def test_windows_names_the_program(self):
        asked = []

        def run(cmd):
            asked.append(cmd[0])
            if cmd[0] == "tasklist":
                return TASKLIST
            return NETSTAT if cmd[-1] == "TCP" else ""
        rows = P.holders_windows("TCP", 51240, run=run)
        self.assertEqual(P.describe(rows[0]), "mysqld.exe (PID 6120): 127.0.0.1:51240 -> 127.0.0.1:3306 (ESTABLISHED)")
        self.assertEqual(asked.count("tasklist"), 1)
        closed = P.holders_windows("TCP", 51220, run=run)
        self.assertTrue(any("just closed" in P.describe(r) for r in closed))

    def test_lsof(self):
        rows = P.parse_lsof(LSOF)
        self.assertEqual(P.describe(rows[0]), "Python (PID 4321): 127.0.0.1:51240 -> 127.0.0.1:3306 (ESTABLISHED)")


class Report(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(os.path.join(TMP, "settings"))

    def tearDown(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def test_the_deck_report(self):
        def find(proto, port):
            if port == 51240:
                return [{"local": "127.0.0.1:51240", "remote": "127.0.0.1:3306", "state": "ESTABLISHED",
                         "pid": 6120, "program": "xi_world"}]
            return []
        lines = P.busy_report(DECK_ERROR, TMP, find=find)
        self.assertEqual(lines, [
            "Ports of xi_profile (it could not open one of them):",
            "  TCP 51220 (profile): free now (what held it has let it go)",
            "  TCP 51240 (chat (IRC)): held by",
            "    xi_world (PID 6120): 127.0.0.1:51240 -> 127.0.0.1:3306 (ESTABLISHED)"])

    def test_nothing_for_other_errors(self):
        self.assertEqual(P.busy_report("xi_map stopped unexpectedly.\n\nlua error", TMP, find=lambda *a: 1 / 0), [])

    def test_a_failing_look_is_one_line(self):
        def find(proto, port):
            raise OSError("netstat is missing")
        lines = P.busy_report(DECK_ERROR, TMP, find=find)
        self.assertIn("could not be looked at (OSError: netstat is missing)", lines[1])

    def test_ports_the_settings_moved(self):
        with open(os.path.join(TMP, "settings", "network.lua"), "w") as f:
            f.write("xi.settings.network = {\n    PROFILE_PORT = 51300, -- moved\n    -- SEARCH_PORT = 1,\n}\n")
        ports = P.server_ports(TMP)
        self.assertIn(("TCP", 51300, "profile"), ports["xi_profile"])
        self.assertNotIn(("TCP", 51220, "profile"), ports["xi_profile"])
        self.assertIn(("TCP", 51240, "chat (IRC)"), ports["xi_profile"])
        self.assertEqual(ports["xi_search"], [("TCP", 54002, "search")])

    def test_linux_owner_from_fake_proc(self):
        """A /proc of its own: net/tcp, and process 77's socket. readlink is the fake's (no symlinks needed)."""
        proc = os.path.join(TMP, "proc")
        os.makedirs(os.path.join(proc, "net"))
        os.makedirs(os.path.join(proc, "77", "fd"))
        with open(os.path.join(proc, "net", "tcp"), "w") as f:
            f.write(PROC_TCP)
        with open(os.path.join(proc, "77", "comm"), "w") as f:
            f.write("xi_world\n")
        open(os.path.join(proc, "77", "fd", "5"), "w").close()
        real = os.readlink
        os.readlink = lambda path: "socket:[4242]" if path.endswith(os.path.join("77", "fd", "5")) else real(path)
        try:
            rows = P.holders_linux("TCP", 51240, proc=proc)
        finally:
            os.readlink = real
        self.assertEqual(P.describe(rows[0]), "xi_world (PID 77): 127.0.0.1:51240 -> 127.0.0.1:3306 (ESTABLISHED)")
        closed = P.holders_linux("TCP", 51220, proc=proc)
        self.assertIn("just closed", closed[0]["program"])


class BoxHint(unittest.TestCase):
    def test_box_names_the_program_not_our_servers(self):
        text = ("xi_connect stopped unexpectedly.\n\nbind: An attempt was made to access a socket in a way forbidden "
                "by its access permissions.")
        rows = {54001: [{"local": "192.168.1.5:54001", "remote": "160.79.104.10:443", "state": "ESTABLISHED",
                         "pid": 30548, "program": "claude.exe"}],
                54230: [{"local": "0.0.0.0:54230", "remote": "*:*", "state": "", "pid": 900, "program": "xi_map.exe"}]}
        hint = P.box_hint(text, find=lambda proto, port: rows.get(port, []))
        self.assertIn("Port 54001 (lobby view) is held by claude.exe (PID 30548)", hint)
        self.assertNotIn("xi_map", hint)
        self.assertEqual(P.box_hint("xi_map stopped unexpectedly.\n\nSegmentation fault"), "")


# ----- (2026-12-19) PLAY's port check -----
# netstat -ano on a PC where Discord sits on 54001 with an outgoing connection, another install's xi_map holds UDP
# 54230, Windows' http.sys (PID 4) listens on 51220, a closed connection waits on 54231, and the launcher's own
# connection (PID 777) sits on 54002
PLAY_TCP = """
  Proto  Local Address          Foreign Address        State           PID
  TCP    192.168.1.5:54001      162.159.130.234:443    ESTABLISHED     4120
  TCP    0.0.0.0:51220          0.0.0.0:0              LISTENING       4
  TCP    127.0.0.1:54231        127.0.0.1:61000        TIME_WAIT       0
  TCP    127.0.0.1:54002        127.0.0.1:3307         ESTABLISHED     777
  TCP    127.0.0.1:3307         127.0.0.1:54003        ESTABLISHED     5004
"""
PLAY_UDP = """
  Proto  Local Address          Foreign Address        State           PID
  UDP    0.0.0.0:54230          *:*                                    9100
"""
TASKS = {4120: '"Discord.exe","4120","Console","1","210,112 K"\r\n', 4: '"System","4","Services","0","1,000 K"\r\n',
         9100: '"xi_map.exe","9100","Console","1","900,000 K"\r\n', 777: '"XI Forever Offline.exe","777","Console","1","1 K"\r\n'}
PATHS = {4120: r"C:\Users\me\AppData\Local\Discord\app-1.0\Discord.exe",
         9100: r"C:\XI Forever Offline Test\server\xi_map.exe", 777: r"C:\XI Forever Offline\XI Forever Offline.exe"}
EXCLUDED = """
Protocol tcp Port Exclusion Ranges

Start Port    End Port
----------    --------
      5357        5357
     54200       54299
     50000       50059     *

* - Administered port exclusions.
"""


# (2026-12-19) IPv6 sockets on the game's ports: never in the way of the servers' IPv4 ones on Windows
PLAY_TCP6 = """
  Proto  Local Address          Foreign Address        State           PID
  TCP    [::]:54003             [::]:0                 LISTENING       6060
  TCP    [::1]:24230            [::1]:52000            ESTABLISHED     6061
"""
PLAY_UDP6 = """
  Proto  Local Address          Foreign Address        State           PID
  UDP    [::]:54230             *:*                                    6062
"""


def windows_run(calls=None):
    def run(cmd):
        if calls is not None:
            calls.append(tuple(cmd))
        if cmd[0] == "tasklist":
            return TASKS.get(int(cmd[2].split()[-1]), "INFO: No tasks are running which match the specified criteria.\r\n")
        if cmd[0] == "netstat":
            return {"TCP": PLAY_TCP, "UDP": PLAY_UDP, "TCPv6": PLAY_TCP6, "UDPv6": PLAY_UDP6}.get(cmd[-1], "")
        return ""
    return run


class PlayCheck(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(os.path.join(TMP, "settings"))

    def tearDown(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def check(self, excluded=None, calls=None, **kw):
        return P.check_ports(TMP, find=P.snapshot_finder(run=windows_run(calls)), own_pid=777,
                             excluded=excluded or (lambda proto: []), path_of=PATHS.get, windows=True, **kw)

    def test_kinds(self):
        found = {item["port"]: item for item in self.check()}
        self.assertEqual(sorted(found), [51220, 54001, 54002, 54230])           # 54231 is TIME_WAIT only: not in the way
        self.assertEqual([r["kind"] for r in found[54001]["rows"]], ["program"])
        self.assertEqual([r["kind"] for r in found[51220]["rows"]], ["system"])
        self.assertEqual([r["kind"] for r in found[54002]["rows"]], ["self"])
        udp = found[54230]
        self.assertEqual((udp["proto"], [r["kind"] for r in udp["rows"]]), ("UDP", ["game"]))
        self.assertEqual(udp["rows"][0]["path"], PATHS[9100])
        self.assertEqual(found[54001]["servers"], ["xi_connect"])
        self.assertNotIn(3307, found)                                            # (the other side of a connection)
        self.assertNotIn(54003, found)                                           # (IPv6 only: Windows keeps them apart)
        self.assertEqual(len(found[54230]["rows"]), 1)                           # (the UDPv6 [::]:54230 does not count)

    def test_classify(self):
        self.assertEqual(P.classify({"pid": 0, "program": "no program (a connection that was just closed)",
                                     "state": "TIME_WAIT"}), "closed")
        self.assertEqual(P.classify({"pid": None, "program": "no program (a connection that was just closed)",
                                     "state": "TIME_WAIT"}), "closed")              # (Linux: inode 0, TIME_WAIT)
        closing = {"pid": None, "program": "no program (a connection that is closing)", "state": "FIN_WAIT2"}
        self.assertEqual(P.classify(closing), "closing")                         # (Linux: inode 0, not TIME_WAIT: counts)
        closing["kind"] = "closing"
        self.assertIn("is closing is still holding this port", P.advice(closing))
        self.assertEqual(P.classify({"pid": 12, "program": "svchost.exe"}), "system")
        self.assertEqual(P.classify({"pid": None, "program": "a program of the user 'root' (not visible to the launcher)",
                                     "state": "LISTEN"}), "system")
        self.assertEqual(P.classify({"pid": 50, "program": "?", "path": "/opt/xifo/XI-Forever-Offline"}), "launcher")
        self.assertEqual(P.classify({"pid": 51, "program": "xi_connect"}), "game")
        self.assertEqual(P.classify({"pid": 52, "program": "firefox"}), "program")
        self.assertEqual(P.classify({"pid": 52, "program": "firefox"}, own_pid=52), "self")
        server = os.path.join(TMP, "copy", "server")                     # a renamed copy of a server (a soak instance)
        os.makedirs(server)
        open(os.path.join(server, "xi_map.exe"), "w").close()
        self.assertEqual(P.classify({"pid": 53, "program": "soak_map.exe", "path": os.path.join(server, "soak_map.exe")}),
                         "game")
        # this install's own server, still running (e.g. an elevated one taskkill could not end)
        own = {"pid": 54, "program": "xi_map.exe", "path": os.path.join(server, "xi_map.exe")}
        self.assertEqual(P.classify(own, server_dir=server), "own")
        self.assertEqual(P.classify(own, server_dir=os.path.join(TMP, "other")), "game")
        own["kind"] = "own"
        self.assertIn("the game's own server from an earlier start", P.advice(own))
        self.assertIn("(xi_map.exe, process 54)", P.advice(own))
        system = {"pid": 4, "program": "System", "kind": "system"}
        self.assertIn("Windows or a system service holds it (System). It is often freed within a minute",
                      P.advice(system))
        self.assertIn("otherwise restart the PC", P.advice(system))

    def test_netstat_asked_once_per_check(self):
        calls = []
        self.check(calls=calls)
        netstats = [c for c in calls if c[0] == "netstat"]
        self.assertEqual(len(netstats), len(set(netstats)))                       # not once per port
        self.assertLessEqual(len(netstats), 4)

    def test_excluded_range(self):
        self.assertEqual(P.parse_excluded(EXCLUDED), [(5357, 5357, False), (54200, 54299, False), (50000, 50059, True)])
        self.assertEqual(P.parse_excluded("The requested operation requires elevation."), [])
        spans = P.excluded_ranges("TCP", run=lambda cmd: EXCLUDED if cmd[2] == "ipv4" else "")
        self.assertIn((54200, 54299), spans)
        self.assertNotIn((50000, 50059), spans)          # (added by an administrator, '*': a program's own bind still works)
        found = {i["port"]: i for i in self.check(excluded=lambda proto: [(54200, 54299)] if proto == "TCP" else [])}
        self.assertEqual(found[54231]["reserved"], (54200, 54299))               # nothing holds it, Windows set it aside
        self.assertEqual(found[54231]["rows"], [])
        text = P.window_text([found[54231]])
        self.assertIn("Windows has set this port aside", text)
        self.assertIn("Restarting the PC usually clears it", text)
        self.assertNotIn("netsh", text)

    def test_ports_from_network_lua(self):
        with open(os.path.join(TMP, "settings", "network.lua"), "w") as f:
            f.write("xi.settings.network = {\n    LOGIN_VIEW_PORT = 23001,\n}\n")
        rows = {23001: [{"local": "0.0.0.0:23001", "remote": "0.0.0.0:0", "state": "LISTENING", "pid": 60,
                         "program": "nginx.exe"}]}
        found = P.check_ports(TMP, find=lambda proto, port: rows.get(port, []), excluded=lambda proto: [],
                              path_of=lambda pid: None, own_pid=1)
        self.assertEqual([(i["port"], i["what"]) for i in found], [(23001, "lobby view")])

    def test_only_the_servers_asked_for(self):
        found = self.check(servers={"xi_map"})
        self.assertEqual([i["port"] for i in found], [54230])

    def test_window_text(self):
        text = P.window_text(self.check())
        self.assertIn("## Port 54001 (lobby view, TCP)", text)
        self.assertIn("Held by Discord.exe (process 4120), C:\\Users\\me\\AppData\\Local\\Discord\\app-1.0", text)
        self.assertIn("Close Discord, then press Try again.", text)
        self.assertIn("another copy of the game's servers (in C:\\XI Forever Offline Test\\server)", text)
        self.assertIn("Windows or a system service holds it (System)", text)
        self.assertIn("this launcher's own connections", text)
        self.assertIn("Start anyway goes on", text)
        self.assertNotIn("54231", text)
        world = P.window_text(self.check(), world=True)
        self.assertNotIn("Try again", world)
        self.assertIn("The world starts anyway", world)
        self.assertIn("Close Discord.", world)

    def test_closed_message(self):
        row = {"pid": 0, "program": "no program", "state": "TIME_WAIT", "kind": "closed"}
        self.assertIn("frees it within about two minutes; then press Try again", P.advice(row))

    def test_linux_and_mac_rows(self):
        proc = os.path.join(TMP, "proc")
        os.makedirs(os.path.join(proc, "net"))
        with open(os.path.join(proc, "net", "tcp"), "w") as f:
            f.write(PROC_TCP)
        rows = P.holders_linux("TCP", 51240, proc=proc)       # (no process folder: another user's program)
        self.assertEqual(P.classify(rows[0]), "program")
        self.assertEqual(P.classify(P.holders_linux("TCP", 51220, proc=proc)[0]), "closed")
        self.assertEqual(P.classify(P.parse_lsof(LSOF)[0]), "program")

    def test_ipv6_on_linux(self):
        """Only a wildcard IPv6 listener (it takes IPv4 too unless IPv6-only) and an IPv4-mapped address count."""
        proc = os.path.join(TMP, "proc")
        os.makedirs(os.path.join(proc, "net"))
        with open(os.path.join(proc, "net", "tcp6"), "w") as f:
            f.write(PROC_TCP6_PLAY)
        rows = {r["local"]: r for r in P.holders_linux("TCP", 54230, proc=proc)}
        wildcard = "[0000:0000:0000:0000:0000:0000:0000:0000]:54230"
        self.assertTrue(P.blocks_ipv4(rows[wildcard], windows=False, v6only=False))
        self.assertFalse(P.blocks_ipv4(rows[wildcard], windows=False, v6only=True))
        self.assertFalse(P.blocks_ipv4(rows["[0000:0000:0000:0000:0000:0000:0000:0001]:54230"], windows=False))
        self.assertTrue(P.blocks_ipv4(rows["127.0.0.1:54230"], windows=False))          # (::ffff:127.0.0.1)
        self.assertFalse(P.blocks_ipv4(rows[wildcard], windows=True))

    def test_mac_local_side_and_ipv6(self):
        rows = P.parse_lsof(LSOF_PLAY, 54230)
        self.assertEqual([r["local"] for r in rows], ["*:54230", "*:54230", "[::1]:54230", "[::ffff:127.0.0.1]:54230"])
        counted = [r["local"] for r in rows if P.blocks_ipv4(r, windows=False, v6only=False)]
        self.assertEqual(counted, ["*:54230", "*:54230", "[::ffff:127.0.0.1]:54230"])
        far = P.holders_mac("TCP", 54230, run=lambda cmd: LSOF_PLAY)
        self.assertNotIn("127.0.0.1:61000", [r["local"] for r in far])       # (its far end is 54230, not its own port)

    def test_a_hung_netsh_is_asked_once_and_the_check_goes_on(self):
        import subprocess
        asked = []

        def run(cmd):
            asked.append(cmd[2] + " " + cmd[-1])
            raise subprocess.TimeoutExpired(cmd, 10)
        spans_of = P.snapshot_excluded(run=run) if os.name == "nt" else (lambda proto: P.excluded_ranges(proto, run=P._once(run)))
        found = P.check_ports(TMP, find=P.snapshot_finder(run=windows_run()), excluded=spans_of, own_pid=777,
                              path_of=PATHS.get, windows=True)
        self.assertEqual(sorted(i["port"] for i in found), [51220, 54001, 54002, 54230])   # (the holders, as before)
        self.assertEqual(asked, ["ipv4 protocol=tcp"])          # (IPv4 only; not again after it hung, not for UDP either)

    def test_netsh_failure_is_remembered(self):
        asked = []

        def run(cmd):
            asked.append(cmd[-1])
            raise OSError("netsh is missing")
        once = P._once(run)
        self.assertEqual(P.excluded_ranges("TCP", run=once), [])
        self.assertEqual(P.excluded_ranges("TCP", run=once), [])
        self.assertEqual(asked, ["protocol=tcp"])

    def test_a_failing_tasklist_keeps_the_holder(self):
        import subprocess

        def run(cmd):
            if cmd[0] == "tasklist":
                raise subprocess.TimeoutExpired(cmd, 10)
            return windows_run()(cmd)
        real = P.program_path
        P.program_path = lambda pid: PATHS.get(pid)
        try:
            found = {i["port"]: i for i in P.check_ports(TMP, find=P.snapshot_finder(run=run), excluded=lambda proto: [],
                                                         own_pid=777, path_of=PATHS.get, windows=True)}
        finally:
            P.program_path = real
        self.assertEqual(sorted(found), [51220, 54001, 54002, 54230])          # (nothing dropped, the check went on)
        self.assertEqual(found[54001]["rows"][0]["program"], "Discord.exe")     # (from the program's file)
        self.assertEqual(found[51220]["rows"][0]["program"], "?")               # (process 4 has no file)
        self.assertEqual(found[54230]["rows"][0]["kind"], "game")

    def test_a_hung_netstat_fails_the_check_once(self):
        import subprocess
        calls = []

        def run(cmd):
            calls.append(cmd[0])
            raise subprocess.TimeoutExpired(cmd, 10)
        with self.assertRaises(P.CheckFailed) as said:
            P.check_ports(TMP, find=P.snapshot_finder(run=run), excluded=lambda proto: [], windows=True)
        self.assertIn("did not answer", str(said.exception))
        self.assertEqual(calls, ["netstat"])                      # (not asked again for every port)
        logged = []
        self.assertTrue(P.wait_until_free(TMP, ask=lambda t: "stop", log=logged.append,
                                          check=lambda: P.check_ports(TMP, find=P.snapshot_finder(run=run),
                                                                      excluded=lambda proto: [], windows=True)))
        self.assertIn("starting anyway", logged[0])
        self.assertIn("port TCP", logged[0])                      # (the port it could not look at is named)


class TryAgainAndStop(unittest.TestCase):
    BUSY = [{"proto": "TCP", "port": 54001, "what": "lobby view", "servers": ["xi_connect"], "reserved": None,
             "rows": [{"local": "192.168.1.5:54001", "remote": "1.2.3.4:443", "state": "ESTABLISHED", "pid": 4120,
                       "program": "Discord.exe", "kind": "program", "path": None}]}]

    def test_free_at_once(self):
        asked = []
        self.assertTrue(P.wait_until_free(ask=asked.append, check=lambda: [], log=lambda t: None))
        self.assertEqual(asked, [])

    def test_try_again_until_free(self):
        answers, checks, asked = ["retry", "retry"], [self.BUSY, self.BUSY, []], []

        def ask(text):
            asked.append(text)
            return answers.pop(0)
        self.assertTrue(P.wait_until_free(ask=ask, check=lambda: checks.pop(0), log=lambda t: None))
        self.assertEqual(len(asked), 2)
        self.assertIn("Close Discord", asked[0])

    def test_stop(self):
        self.assertFalse(P.wait_until_free(ask=lambda text: "stop", check=lambda: self.BUSY, log=lambda t: None))

    def test_start_anyway(self):
        logged = []
        self.assertTrue(P.wait_until_free(ask=lambda text: "anyway", check=lambda: self.BUSY, log=logged.append))
        self.assertIn("started anyway", logged[-1])

    def test_nobody_to_ask_warns_and_goes_on(self):
        """A world: never refuses (a service manager restarting it would only loop)."""
        logged = []
        self.assertTrue(P.wait_until_free(ask=None, check=lambda: self.BUSY, log=logged.append))
        self.assertTrue(any("Discord.exe (PID 4120)" in line for line in logged))
        self.assertTrue(any(line.startswith("Warning: ") and "The world starts anyway" in line for line in logged))

    def test_a_failing_check_lets_play_go_on(self):
        logged = []
        self.assertTrue(P.wait_until_free(ask=lambda t: "stop", check=lambda: 1 / 0, log=logged.append))
        self.assertIn("starting anyway", logged[0])


def _gui_methods():
    """ports_free, ask_ports and show_ports_window from launcher_gui.pyw (no window is opened), and the part of launch()
    from the check to the servers' start."""
    import ast
    import textwrap
    with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source)
    app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
    wanted = {n.name: ast.get_source_segment(source, n) for n in app.body
              if isinstance(n, ast.FunctionDef) and n.name in ("ports_free", "ask_ports", "show_ports_window", "launch")}
    launch = wanted.pop("launch")
    start = launch.index("        self.check()\n        self.ports_free(cfg)")
    block = textwrap.dedent(launch[start:launch.index("        self.wait_for_map()", start)])
    return {name: textwrap.dedent(text) for name, text in wanted.items()}, block


class Play(unittest.TestCase):
    """PLAY's side (launcher_gui.pyw): the servers start only once the ports are free; Stop starts nothing."""
    @classmethod
    def setUpClass(cls):
        import queue
        import threading
        cls.methods, cls.block = _gui_methods()

        class Cancelled(Exception):
            pass
        cls.Cancelled = Cancelled
        class Dialogs:                                   # the launcher's dialogs: records each window shown
            shown = []

            @classmethod
            def ask(cls, title, text, buttons, **kw):
                cls.shown.append((title, [label for label, _answer in buttons]))
                return "retry"

            @staticmethod
            def _game_mode():
                return False
        cls.Dialogs = Dialogs
        space = {"threading": threading, "Cancelled": Cancelled, "core": None, "dialogs": Dialogs, "messagebox": None}
        for text in cls.methods.values():
            exec(text, space)
        cls.space, cls.queue = space, queue

    def app(self, answers):
        import threading
        test = self

        class App:
            stop_requested = False

            def __init__(self):
                self.q, self.said, self.started = test.queue.Queue(), [], []

            def say(self, text):
                self.said.append(text)

            def check(self):
                if self.stop_requested:
                    raise test.Cancelled()
        for name in ("ports_free", "ask_ports", "show_ports_window"):
            setattr(App, name, self.space[name])
        app = App()
        app.boxes = []

        def window():                                    # the window's thread: answers each question in turn
            while True:
                kind, val = app.q.get()
                if kind == "ask_ports":
                    text, box = val
                    app.boxes.append(box)
                    answer = answers.pop(0)
                    if answer == "STOP-BUTTON":          # the launcher's STOP instead of an answer in the window
                        app.stop_requested = True
                        continue
                    box["answer"] = answer
                    box["event"].set()
                elif kind == "stop":
                    return
        threading.Thread(target=window, daemon=True).start()
        return app

    def run_play(self, app, busy_checks):
        import types
        checks = list(busy_checks)
        started = []
        core = types.SimpleNamespace(SERVERS=["xi_connect", "xi_search", "xi_map"],
                                     start_server=lambda cfg, n, logs: (started.append(n) or (n, None)))
        real = P.check_ports
        P.check_ports = lambda server_dir, servers=None: checks.pop(0)
        self.space["core"] = core
        app.procs, app.logfiles = {}, []
        space = {"self": app, "cfg": {"server_dir": TMP}, "core": core, "LOGS": TMP,
                 "time": types.SimpleNamespace(sleep=lambda s: None)}
        try:
            exec(self.block, space)
        finally:
            P.check_ports = real
            app.q.put(("stop", None))
        return started

    def test_continues_once_free(self):
        app = self.app(["retry"])
        started = self.run_play(app, [TryAgainAndStop.BUSY, []])
        self.assertEqual(started, ["xi_connect", "xi_search", "xi_map"])
        self.assertIn("Checking the ports again...", app.said)

    def test_stop_starts_nothing(self):
        app = self.app(["stop"])
        with self.assertRaises(self.Cancelled):
            self.run_play(app, [TryAgainAndStop.BUSY])
        self.assertEqual(app.procs, {})

    def test_start_anyway_starts_the_servers(self):
        app = self.app(["anyway"])
        started = self.run_play(app, [TryAgainAndStop.BUSY])
        self.assertEqual(started, ["xi_connect", "xi_search", "xi_map"])
        self.assertIn("Checking the game's ports...", app.said)

    def test_launchers_stop_button_while_asking(self):
        app = self.app(["STOP-BUTTON"])                  # the window is up; the launcher's STOP is pressed instead
        with self.assertRaises(self.Cancelled):
            self.run_play(app, [TryAgainAndStop.BUSY])
        self.assertEqual(len(app.boxes), 1)              # (the question did reach the window's thread)
        self.assertTrue(app.boxes[0]["abandoned"])
        self.Dialogs.shown.clear()
        app.stop_requested = False
        app.show_ports_window("text", app.boxes[0])      # the window's thread gets to it late: nothing is shown
        self.assertEqual(self.Dialogs.shown, [])
        self.assertEqual(app.boxes[0]["answer"], "stop")
        self.assertTrue(app.boxes[0]["event"].is_set())

    def test_window_buttons(self):
        import threading
        app = self.app([])
        app.write_launcher_log = lambda text: None
        box = {"event": threading.Event(), "answer": "stop", "abandoned": False}
        self.Dialogs.shown.clear()
        app.show_ports_window("text", box)
        self.assertEqual(self.Dialogs.shown, [("Ports in use", ["Stop", "Start anyway", "Try again"])])
        self.assertEqual(box["answer"], "retry")
        app.stop_requested = True                        # STOP already pressed: not shown
        app.show_ports_window("text", {"event": threading.Event(), "answer": "stop", "abandoned": False})
        self.assertEqual(len(self.Dialogs.shown), 1)
        app.q.put(("stop", None))

    def test_order_in_launch(self):
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
            source = f.read()
        launch = source[source.index("    def launch(self):"):source.index("    def start_world_only(self):")]
        self.assertLess(launch.index("self.ports_free(cfg)"), launch.index("core.start_server("))
        self.assertLess(launch.index('core.kill(n)'), launch.index("self.ports_free(cfg)"))
        self.assertIn('elif kind == "ask_ports":', source)            # the window's thread shows it


class HeadlessWorld(unittest.TestCase):
    """A world (launcher_world.py) with a busy port logs the plain message as a warning and starts all the same."""
    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(os.path.join(TMP, "server", "settings"))

    def tearDown(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def world(self):
        import launcher_world as wd

        class Done(Exception):
            pass

        class World(wd.World):
            def take_lock(self):                         # (the launcher's own lock: a launcher open on this PC holds it)
                return True

            def clean_up(self):
                self.steps.append("clean up")

            def database(self):
                self.steps.append("database")
                raise Done()
        lines = []
        world = World(TMP, {"server_dir": os.path.join(TMP, "server")}, log=lines.append)
        world.steps = []
        return world, lines, Done, wd

    def test_busy_port_warns_and_goes_on(self):
        world, lines, done, _wd = self.world()
        real = P.check_ports
        P.check_ports = lambda server_dir, servers=None: TryAgainAndStop.BUSY
        try:
            with self.assertRaises(done):
                world.start()
        finally:
            P.check_ports = real
        self.assertEqual(world.steps, ["clean up", "database"])     # (no WorldError: no restart loop)
        self.assertTrue(any("Discord.exe (PID 4120)" in line for line in lines))
        self.assertTrue(any(line.startswith("Warning: ") for line in lines))

    def test_free_ports_go_on(self):
        world, _lines, done, _wd = self.world()
        real = P.check_ports
        P.check_ports = lambda server_dir, servers=None: []
        try:
            with self.assertRaises(done):
                world.start()
        finally:
            P.check_ports = real
        self.assertEqual(world.steps, ["clean up", "database"])


class NoSystemChanges(unittest.TestCase):
    """(2026-12-19, the owner: the launcher never changes OS settings) no launcher file changes Windows' port range or
    Linux' reserved ports, or asks for administrator rights for it."""
    def test_no_range_change_anywhere(self):
        bad = re.compile(r"set\s+dynamicport|ip_local_reserved_ports|ip_local_port_range|port_range_fix|apply_range_fix")
        hits = []
        for root, dirs, files in os.walk(KIT):
            dirs[:] = [d for d in dirs if d not in (".git", "tmp", "build", "dist", "__pycache__")]
            for name in files:
                if not name.endswith((".py", ".pyw", ".sh", ".ps1", ".bat", ".cmd")):
                    continue
                path = os.path.join(root, name)
                if os.path.abspath(path) == os.path.abspath(__file__):
                    continue
                with open(path, encoding="utf-8", errors="replace") as f:
                    for number, line in enumerate(f, 1):
                        if bad.search(line):
                            hits.append(f"{os.path.relpath(path, KIT)}:{number}: {line.strip()}")
        self.assertEqual(hits, [])

    def test_the_check_only_reads(self):
        with open(os.path.join(KIT, "launcher_ports.py"), encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("RunAs", source)
        self.assertNotIn("dynamicport", source)
        self.assertEqual(re.findall(r'"netsh", "int", "ipv4", "(\w+)"', source), ["show"])


if __name__ == "__main__":
    unittest.main()
