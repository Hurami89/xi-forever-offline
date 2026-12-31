"""Exercise the packaged readiness checks without running any real services."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import xifoserver  # noqa: E402

NAMES = "xi_connect xi_search xi_profile xi_world xi_map".split()
CORE = ["xi_connect", "xi_world", "xi_map"]      # nobody plays without these; the other two are extras


def already_running(script):
    """The branch of xifo-run for a world that runs already."""
    begin = script.index("\nif pgrep -x xi_map >/dev/null; then\n    if [ \"$bg\" = 1 ]; then\n")
    return script[begin:script.index("\nif update_unfinished; then", begin)]


class Readiness(unittest.TestCase):
    def test_start(self):
        script = xifoserver.phone_setup()
        upstream = xifoserver.phone_setup(edited=False)
        self.assertIn("XIFO_STARTED still loading", upstream)
        self.assertNotIn("XIFO_STARTED still loading", script)
        self.assertGreaterEqual(xifoserver.TOOLS, 2505)
        for var in ("missing", "procs"):
            self.assertEqual(re.search(var + r'=""\s+for s in (.+?); do', script)[1].split(), NAMES)
        probe = script[script.index("core_missing() {"):script.index("\nprogram_title() {")]
        check = already_running(script)
        launched = script.split('\nsleep 5\ndead=$(core_missing)\n', 1)[1]
        failure = launched.split('\nif [ -n "$dead" ]; then', 1)[0]
        self.assertIn('if [ -z "$dead" ] && ! map_count_ok; then', failure)
        self.assertIn('dead=" xi_map"', failure)
        # Return as soon as the pre-existing-world branch is finished.
        shell = r"""
set -uo pipefail
bg=1
addr=fixture
map_count_ok() { return 0; }    # normal count, mismatch exercised separately
pgrep() { [[ " $alive " == *" $2 "* ]]; }
db_running() { [[ "$db" == 1 ]]; }
existing() {
""" + check + r"""
    echo fresh
}
while IFS=: read -r db alive; do
    out=$(existing)
    status=$?
    printf '%s:%s:%s\n' "$status" "$out" "$(core_missing)"
done
"""
        shell = probe + shell
        states = [([n for j, n in enumerate(NAMES) if i & (1 << j)], i >> 5) for i in range(64)]
        lines = "".join(f"{db}:{' '.join(up)}\n" for up, db in states)
        result = subprocess.run(["bash", "-c", shell], input=lines.encode(), capture_output=True, check=True)
        output = result.stdout.decode().splitlines()
        self.assertEqual(len(output), 64)
        for line, (up, db) in zip(output, states):
            status, rest = line.split(":", 1)
            message, dead = rest.rsplit(":", 1)
            missing = [n for n in CORE if n not in up] + ([] if db else ["database"])
            self.assertEqual(dead.split(), missing)
            if "xi_map" not in up:
                self.assertEqual(message, "fresh")
            elif missing:
                self.assertTrue(message.startswith("XIFO_FAILED") and status == "1")
            else:
                self.assertTrue(message.startswith("XIFO_STARTED") and status == "0")

    def test_map_instances(self):
        script = xifoserver.phone_setup()
        self.assertIn('XIFO_MAPS_OK="$map_ok" XIFO_PROCS=', script)
        helper = script.split("map_count_ok() {", 1)[1].split("\n}", 1)[0]
        probe = script[script.index("core_missing() {"):script.index("\nprogram_title() {")]
        check = already_running(script)
        status = script[script.index("        map_ok=0\n"):].split("        why=", 1)[0]
        shell = """
set -uo pipefail
bg=1
addr=fixture
db=1
procs="xi_map=1 "
db_running() { return 0; }
xi_mysql() {
    [[ "$*" == *"COUNT(DISTINCT zoneport)"*"zoneport <> 0;" && "$wanted" != error ]] || return 1
    echo "$wanted"
}
pgrep() {
    if [[ "$*" == "-x -c xi_map" ]]; then echo "$actual"; else [[ "$1" == "-x" ]]; fi
}
map_count_ok() {""" + helper + """
}
maps_ready() { return 0; }
""" + probe + """
existing() {
""" + check + """
}
while IFS=: read -r wanted actual; do
""" + status + """
    out=$(existing)
    echo "$map_ok:$?:$out"
done
"""
        cases = ["1:1", "2:1", "3:3", "1:2", "0:1", "error:1", "bad:1"]
        output = subprocess.run(["bash", "-c", shell], input=("\n".join(cases) + "\n").encode(),
                                capture_output=True, check=True).stdout.decode().splitlines()
        self.assertEqual(len(output), len(cases))
        for case, line in zip(cases, output):
            success = case in ("1:1", "3:3")
            self.assertTrue(line.startswith("1:0:XIFO_STARTED" if success else "0:1:XIFO_FAILED"), (case, line))

    def test_status(self):
        try:
            from lupa.luajit21 import LuaRuntime
        except ImportError:
            self.skipTest("Install lupa for the embedded LuaJIT status matrix")
        ctl = xifoserver.phone_setup().split("<<'XIFOCTL_LUA_EOF'\n")[1].split("\nXIFOCTL_LUA_EOF")[0]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            defaults = root / "settings/default"
            defaults.mkdir(parents=True)
            for name in ["main", "login"]:
                (defaults / (name + ".lua")).write_text("xi = { settings = { " + name + " = {} } }\n")
            (root / "xi_map").touch()
            for i in range(128):
                procs = {n: bool(i & (1 << j)) for j, n in enumerate(NAMES)}
                lua = LuaRuntime()
                lua.globals().arg = lua.table_from([root.as_posix(), "status"])
                lua.globals().env = lua.table_from({
                    "XIFO_PROCS": " ".join(f"{k}={int(v)}" for k, v in procs.items()), "XIFO_DB": str((i >> 5) & 1),
                    "XIFO_MAPS_OK": str(i >> 6)})
                lua.execute("os.getenv=function(k) return env[k] end; io.write=function(s) seen=s end; "
                            "os.exit=function() error(seen) end")
                lua.execute(ctl)
                data = json.loads(lua.globals().seen)
                expected = "running" if all(procs[n] for n in CORE) and i >> 5 == 3 else "partial" if any(procs.values()) else "stopped"
                self.assertEqual((data["state"], data["procs"], data["db"]), (expected, procs, bool(i & 32)))
                self.assertEqual((data["loading"], data["why"]), (False, ""))
                if i == 127:
                    lua.globals().env.XIFO_LOADING, lua.globals().env.XIFO_WHY = "1", "The map server crashed"
                    lua.execute(ctl)
                    data = json.loads(lua.globals().seen)
                    self.assertEqual((data["state"], data["loading"], data["why"]),
                                     ("partial", True, "The map server crashed"))


class Watching(unittest.TestCase):
    """The real functions, with small stand-ins for the server's programs that can be killed like Android does."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in ("srv/log", "logs", "run"):
            (self.root / name).mkdir(parents=True)
        for name in NAMES:
            (self.root / "srv" / name).write_text(
                "#!/bin/bash\n[ -e " + str(self.root) + "/broken-" + name + " ] && exit 1\n"
                'while [ $# -gt 0 ]; do [ "$1" = --log ] && log=$2; shift; done\n'
                "[ -e " + str(self.root) + '/slow ] || echo "The map-server is ready to work" >> "$log"\n'
                'printf "%s\\n" "${XIFO_PAUSE_CONTROL_SOCKET:-}" >> "$log.sockets"\n'
                "exec -a " + name + " sleep 60\n")
            (self.root / "srv" / name).chmod(0o755)
        script = xifoserver.phone_setup()
        watch = xifoserver.WATCH.replace("/root/xifo-state/run", str(self.root / "run"))
        self.assertIn(xifoserver.WATCH.strip(), script)
        self.shell = f"""
set -uo pipefail
XIFO_SRV={self.root}/srv XIFO_LOGS={self.root}/logs zone_addr=127.0.0.1
db_running() {{ [ ! -e {self.root}/db-down ]; }}
db_lock() {{ :; }}; db_unlock() {{ :; }}
db_start() {{ rm -f {self.root}/db-down; }}
{watch}
pgrep() {{ kill -0 "$(cat "$XIFO_RUN/${{2/%xi_map/xi_map-54230}}.pid" 2>/dev/null)" 2>/dev/null; }}   # (only the ones of this test)
cd "$XIFO_SRV" || exit 1
for k in xi_connect xi_search xi_profile xi_world xi_map-54230; do
    start_program "$k"; echo "$k" >> "$XIFO_RUN/programs"
done
sleep 0.6
pid() {{ cat "$XIFO_RUN/$1.pid"; }}
why() {{ cat "$XIFO_RUN/why" 2>/dev/null || echo none; }}
over() {{ for k in $(cat "$XIFO_RUN/programs"); do kill -9 "$(pid "$k")" 2>/dev/null; done; }}
trap over EXIT
"""

    def tearDown(self):
        self.temp.cleanup()

    def run_it(self, text):
        done = subprocess.run(["bash", "-c", self.shell + text], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def test_nothing_wrong(self):
        self.assertEqual(self.run_it('a=$(pid xi_map-54230); watch_programs; [ "$a" = "$(pid xi_map-54230)" ] && why'),
                         ["none"])

    def test_closed_by_android(self):
        said = self.run_it('a=$(pid xi_map-54230); kill -9 "$a"; sleep 0.2; watch_programs; sleep 0.3\n'
                           'program_up xi_map-54230 && [ "$a" != "$(pid xi_map-54230)" ] && echo again; why')
        self.assertEqual(said[0], "again")
        self.assertRegex(said[1], r"^The map server was closed by Android at \d\d:\d\d and was started again\..*Battery")
        self.assertIn("The map server was closed", (self.root / "logs/coop.log").read_text())

    def test_restarted_solo_map_gets_its_own_pause_socket(self):
        sockets = self.run_it('pause_solo=1; kill -9 "$(pid xi_map-54230)"; sleep 0.2\n'
                              'watch_programs; sleep 0.3\n'
                              'cat log/map-server-54230.log.sockets; pid xi_map-54230')
        self.assertEqual(len(sockets), 3)
        self.assertEqual(sockets[:2], ["", f"/root/xifo-state/pause-{sockets[2]}.ctl"])

    def test_crash_is_left_off_after_three(self):
        said = self.run_it('for i in 1 2 3 4; do kill -SEGV "$(pid xi_map-54230)"; sleep 0.3; watch_programs; sleep 0.3; done\n'
                           "program_up xi_map-54230 || echo off; why; watch_programs; program_up xi_map-54230 || echo off")
        self.assertEqual((said[0], said[2]), ("off", "off"))
        self.assertRegex(said[1], r"crashed \(signal 11\).*fourth time.*press Update now once more")

    def test_extra_does_not_end_the_world(self):
        (self.root / "broken-xi_profile").touch()
        said = self.run_it("core_missing; watch_programs; why; watch_programs; wc -l < \"$XIFO_RUN/xi_profile.tries\"\n"
                           "echo 5 > \"$XIFO_RUN/xi_profile.tries\"; rm -f " + str(self.root / "broken-xi_profile") + "\n"
                           "watch_programs; sleep 0.3; program_up xi_profile && echo back")
        self.assertRegex(said[0], "^The friends and chat server stopped by itself .*You can play without it")
        self.assertEqual(said[1:], ["1", "back"])

    def test_stop_wins(self):
        self.assertEqual(self.run_it('touch "$XIFO_RUN/stop"; kill "$(pid xi_map-54230)"; sleep 0.2; watch_programs\n'
                                     "program_up xi_map-54230 || echo stays; why"), ["stays", "none"])

    def test_database(self):
        said = self.run_it(f"touch {self.root}/db-down; watch_programs; db_running && echo back; why")
        self.assertEqual(said[0], "back")
        self.assertTrue(said[1].startswith("The database stopped by itself"))

    def test_loading(self):
        (self.root / "slow").touch()
        (self.root / "srv/log/map-server-54230.log").write_text("The map-server is ready to work\n")   # an earlier start's
        self.assertEqual(self.run_it('maps_ready || echo loading\n'
                                     'echo "ready to work after 90 seconds" >> log/map-server-54230.log\n'
                                     "maps_ready && echo ready; > log/map-server-54230.log; maps_ready && echo ready"),
                         ["loading", "ready", "ready"])
        self.assertEqual(self.run_it('echo 5 > "$XIFO_RUN/xi_map-54230.since"; rm -f "${XIFO_RUN:?}/xi_map-54230.ready"\n'
                                     "maps_ready && echo long enough"), ["long enough"])

    def test_half_an_update(self):
        for folder in ("src/map/utils", "src/common"):
            (self.root / "srv" / folder).mkdir(parents=True)
        code = self.root / "srv/src/map/utils/zoneutils.cpp"
        code.touch()
        mark = str(self.root / "mark")
        ask = f"XIFO_UNFINISHED={mark}; update_unfinished && echo unfinished || echo done\n"
        said = self.run_it(f"touch -d '2 hours ago' {code}; {ask}touch {mark}; {ask}rm -f {mark}; "
                           f"touch -d '1 hour' {code}; {ask}")
        self.assertEqual(said, ["done", "unfinished", "unfinished"])

    def test_old_program_with_new_files_says_so(self):
        said = self.run_it("note_stop xi_map-54230 255 .; why; note_stop xi_map-54230 134 .; why; note_stop xi_map-54230 127 .; why")
        self.assertIn("press Update now once more", said[0])
        self.assertIn("press Update now once more", said[1])
        self.assertNotIn("Update now", said[2])

    def test_script(self):
        script = xifoserver.phone_setup()
        self.assertEqual(script.count('touch "$XIFO_UNFINISHED"'), 2)
        halt = script[script.index("/usr/local/bin/xifo-halt <<"):]
        self.assertLess(halt.index('touch "$XIFO_RUN/stop"'), halt.index("pkill"))
        build = script[script.index("\ninside_main() {"):]
        self.assertLess(build.index("setup_database"), build.index("rm -f /root/.xifo-update-unfinished"))
        self.assertEqual(subprocess.run(["bash", "-n"], input=script.encode()).returncode, 0)
        for name in ("common.sh", "xifo-run", "xifo-halt", "xifo-ctl-inner"):
            body = re.search(
                r"cat > \"?[^\n]*/" + re.escape(name) + r"\"? <<'EOF'\n(.*?)\nEOF\n", script, re.S)[1]
            self.assertEqual(subprocess.run(["bash", "-n"], input=body.encode()).returncode, 0, name)


if __name__ == "__main__":
    unittest.main()
