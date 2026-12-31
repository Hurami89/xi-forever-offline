"""Exercise the assembled phone scripts without starting services or writing outside a temporary folder."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import xifoserver  # noqa: E402


class Recovery(unittest.TestCase):
    def probe(self, actions):
        watch = xifoserver.WATCH.replace('/root/xifo-state/run', 'run')
        watch = watch.replace('/root/xifo-state/pause-', 'run/pause-')
        watch = watch.replace('/root/.xifo-update-unfinished', 'unfinished')
        shell = "set -uo pipefail\n" + watch + r"""
XIFO_SRV=$PWD
mkdir run log
echo xi_map-54230 > run/programs
since=run/xi_map-54230.since
start=run/xi_map-54230.from
log=log/map-server-54230.log
echo 0 > "$start"
date +%s > "$since"
ready() { if maps_ready; then echo ready; else echo waiting; fi; }
"""
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(['bash', '-s'], input=(shell + actions + '\n').encode(),
                                    cwd=folder, capture_output=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        return result.stdout.decode().splitlines()

    def test_no_clock_record_is_not_a_timeout(self):
        self.assertEqual(self.probe("""
mv "$since" old
ready
echo 'ready to work' > "$log"
ready
"""), ["waiting", "ready"])

    def test_torn_clock_record_keeps_status_alive(self):
        self.assertEqual(self.probe("""
: > "$since"
ready
echo 08 > "$since"
ready
echo 0 > "$since"
ready
echo broken > "$since"
echo 'ready to work' > "$log"
ready
"""), ["waiting"] * 3 + ["ready"])

    def test_no_offset_cannot_reuse_old_log(self):
        self.assertEqual(self.probe("""
echo 'ready to work' > "$log"
mv "$start" old
ready
echo bad > "$start"
ready
echo 5 > "$since"
ready
"""), ["waiting", "waiting", "ready"])

    def test_current_pause_socket_signals_readiness_without_log_offset(self):
        self.assertEqual(self.probe("""
rm "$start"
echo 1234 > run/xi_map-54230.pid
python3 -c 'import socket; socket.socket(socket.AF_UNIX).bind("run/pause-1234.ctl")'
touch -d '+1 second' "$since"
ready
touch -d '-1 second' "$since"
ready
"""), ["waiting", "ready"])

    def test_surviving_services_do_not_get_a_second_world(self):
        script = xifoserver.phone_setup()
        begin = script.index('\nif update_unfinished; then')
        end = script.index('\ndb_lock ', begin)
        self.assertEqual(self.probe(r"""
bg=1
pgrep() { [ "$2" = "$alive" ]; }
launch() {
""" + script[begin:end] + r"""
echo fresh
}
for alive in none xi_connect xi_world xi_profile xi_search xi_map; do
    result=$(launch)
    if [[ "$result" == *"XIFO_FAILED"* ]]; then echo blocked; else echo "$result"; fi
done
"""), ['fresh'] + ['blocked'] * 5)

    def test_first_launch_requires_every_requested_map(self):
        script = xifoserver.phone_setup()
        begin = script.index('\ndead=$(core_missing)\n', script.index('\nsleep 5\ndead=$(core_missing)'))
        end = script.index('\nif [ -n "$dead" ]; then', begin)
        self.assertEqual(self.probe(r"""
core_missing() { printf '%s' "$missing"; }
map_count_ok() { [ "$ports" = complete ]; }
for ports in partial complete; do
    for missing in '' ' xi_world'; do
""" + script[begin:end] + r"""
        printf '%s\n' "$dead"
    done
done
"""), [" xi_map", " xi_world", "", " xi_world"])

    def test_recovery_flag_covers_helper_install(self):
        build = xifoserver.phone_setup().split('\ninside_main() {', 1)[1]
        self.assertLess(build.index('\n    install_app_control\n'), build.index('rm -f /root/.xifo-update-unfinished'))


if __name__ == '__main__':
    unittest.main()
