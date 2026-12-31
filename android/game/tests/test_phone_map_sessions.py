"""Run the embedded phone helpers in Bash. Services and the database are stand-ins."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import xifoserver  # noqa: E402


class MapSessions(unittest.TestCase):
    def probe(self, actions):
        script = xifoserver.phone_setup()
        check = script[script.index('map_count_ok() {'):].split('\n}', 1)[0] + '\n}\n'
        watch = xifoserver.WATCH.replace('/root/xifo-state/run', 'run')
        shell = "set -uo pipefail\n" + check + watch + r"""
XIFO_SRV=$PWD
XIFO_LOGS=$PWD/log
mkdir run log
owner=first
echo "$owner" > run/owner
printf '%s\n' xi_connect xi_world xi_map-54230 xi_map-54231 > run/programs
date +%s > run/xi_map-54230.since
date +%s > run/xi_map-54231.since
touch run/xi_map-54231.ready
echo 0 > run/xi_map-54230.from
echo "$BASHPID" > run/xi_map-54230.pid
echo "$BASHPID" > run/xi_map-54231.pid
zone_addr=127.0.0.1
db_ports=$'54230\n54231'
xi_mysql() {
    case "$*" in
        *COUNT*) echo 2 ;;
        *"DISTINCT zoneport"*) printf '%s\n' "$db_ports" ;;
        *) return 1 ;;
    esac
}
pgrep() { echo 2; }
db_running() { return 0; }
show() { if map_count_ok; then echo yes; else echo no; fi; }
ready() { if maps_ready; then echo ready; else echo waiting; fi; }
"""
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(['bash', '-s'], input=(shell + actions + '\n').encode(),
                                    cwd=folder, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode().splitlines()

    def test_same_count_different_zone_ports(self):
        self.assertEqual(self.probe("show\ndb_ports=$'54230\\n54232'\nshow"), ['yes', 'no'])

    def test_stale_map_pid_and_stopped_owner(self):
        self.assertEqual(self.probe("""
show
echo '' > run/xi_map-54231.pid
show
echo "$BASHPID" > run/xi_map-54231.pid
touch run/stop
show
"""), ['yes', 'no', 'no'])

    def test_legacy_start_without_manifest(self):
        self.assertEqual(self.probe("mv run/programs previous; mv run/owner old; show"), ['yes'])

    def test_partial_manifest(self):
        self.assertEqual(self.probe('echo xi_world > run/programs; show'), ['no'])

    def test_truncated_map_log(self):
        self.assertEqual(self.probe("""
echo 4400 > run/xi_map-54230.from
echo loading > log/map-server-54230.log
ready
echo 'The map-server is ready to work' >> log/map-server-54230.log
ready
"""), ['waiting', 'ready'])

    def test_log_replaced_and_larger(self):
        self.assertEqual(self.probe("""
echo 44 > run/xi_map-54230.from
echo 1:0 > run/xi_map-54230.logid
printf 'ready to work\\n%200s\\n' x > log/map-server-54230.log
ready
"""), ['ready'])

    def test_busy_log_with_early_marker(self):
        self.assertEqual(self.probe("""
printf 'ready to work\\n%1000000s\\n' x > log/map-server-54230.log
ready
"""), ['ready'])

    def test_old_marker_does_not_count(self):
        self.assertEqual(self.probe("""
echo 'ready to work' > log/map-server-54230.log
stat -c %s log/map-server-54230.log > run/xi_map-54230.from
stat -c %d:%i log/map-server-54230.log > run/xi_map-54230.logid
ready
echo 'ready to work' >> log/map-server-54230.log
ready
"""), ['waiting', 'ready'])

    def test_all_maps_must_finish_their_current_start(self):
        self.assertEqual(self.probe("""
rm run/xi_map-54231.ready
echo 0 > run/xi_map-54231.from
ready
echo 'ready to work' > log/map-server-54230.log
ready
echo 'ready to work' > log/map-server-54231.log
ready
"""), ['waiting', 'waiting', 'ready'])

    def test_old_supervisor_does_not_restart_new_session(self):
        self.assertEqual(self.probe("""
echo second > run/owner
program_up() { return 1; }
start_program() { echo "restart $1"; }
note_stop() { echo stopped; }
watch_programs
echo done
"""), ['done'])

    def test_stop_while_waiting_for_db_lock(self):
        self.assertEqual(self.probe("""
db_running() { return 1; }
db_lock() { touch run/stop; }
db_start() { echo revived; }
db_unlock() { echo unlocked; }
note_stop() { echo stopped; }
watch_programs
echo done
"""), ['unlocked', 'done'])

    def test_failed_database_restart_is_reported(self):
        self.assertEqual(self.probe("""
db_running() { return 1; }
db_lock() { :; }
db_start() { return 1; }
db_unlock() { echo unlocked; }
note_stop() { echo "$3"; }
program_up() { return 0; }
watch_programs
"""), [' and could not be started again. Check the database log.', 'unlocked'])

    def test_database_recovers_while_waiting_for_lock(self):
        self.assertEqual(self.probe("""
recovered=no
db_running() { [ "$recovered" = yes ]; }
db_lock() { recovered=yes; }
db_start() { echo duplicate; }
db_unlock() { echo unlocked; }
note_stop() { echo false-alarm; }
program_up() { return 0; }
watch_programs
"""), ['unlocked'])


if __name__ == '__main__':
    unittest.main()
