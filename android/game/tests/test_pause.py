"""Host regressions for cooperative pause. Uses Linux sockets and compiler tools."""

import argparse
import fcntl
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
GAME = HERE.parent
sys.path.insert(0, str(GAME))
import pause_native  # noqa: E402
import xifo_pause as pause  # noqa: E402


class Lease(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.state = Path(self.work.name)
        self.address = self.state / "address"
        self.address.write_text(pause.ADDRESS)
        self.path = self.state / "map.ctl"
        self.errors = []

    def server(self, callback):
        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        listener.bind(str(self.path))
        listener.listen(2)
        listener.settimeout(3)

        def run():
            try:
                with listener.accept()[0] as peer, peer.makefile("rb") as requests:
                    peer.settimeout(3)
                    callback(peer, requests)
            except Exception as err:
                self.errors.append(err)

        thread = threading.Thread(target=run)
        thread.start()
        return thread

    def client(self, key=b"client"):
        app, relay = socket.socketpair()
        self.addCleanup(app.close)
        app.settimeout(3)

        def run():
            with relay, patch.object(pause, "map_socket", return_value=self.path):
                try:
                    pause.bridge(relay, self.state, self.address, b"Player123", b"client")
                except (EOFError, ConnectionError):
                    pass
                except Exception as err:
                    self.errors.append(err)

        thread = threading.Thread(target=run)
        thread.start()
        app.sendall(key + b"\n")
        stream = app.makefile("rb")
        self.addCleanup(stream.close)
        return app, stream, thread

    def done(self, *threads):
        for t in threads:
            t.join(timeout=4)
            self.assertFalse(t.is_alive())
        self.assertEqual(self.errors, [])

    def capability(self, peer, wire, cap=pause.CAPABILITY):
        self.assertEqual(pause.line(wire), b"CAPABILITIES\n")
        peer.sendall(cap)

    def status(self, peer, wire):
        self.assertEqual(pause.line(wire), b"STATUS Player123\n")
        peer.sendall(b"ELIGIBLE\n")

    def test_pause_resume_and_multiplayer_refusal(self):
        def world(peer, wire):
            self.capability(peer, wire)
            self.status(peer, wire)
            self.assertEqual(pause.line(wire), b"PAUSE Player123\n")
            peer.sendall(b"REFUSED\n")
            self.status(peer, wire)
            self.assertEqual(pause.line(wire), b"PAUSE Player123\n")
            peer.sendall(b"PAUSED\n")
            self.assertEqual(pause.line(wire), b"RESUME\n")
            peer.sendall(b"RUNNING\n")

        server = self.server(world)
        app, wire, client = self.client()
        self.assertEqual(pause.line(wire), pause.CAPABILITY)
        self.assertEqual(pause.line(wire), b"ELIGIBLE\n")
        app.sendall(b"PAUSE\n")
        self.assertEqual(pause.line(wire), b"REFUSED\n")
        self.assertEqual(pause.line(wire), b"ELIGIBLE\n")
        app.sendall(b"PAUSE\n")
        self.assertEqual(pause.line(wire), b"PAUSED\n")
        with (self.state / "pause.lock").open("a") as cfg:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(cfg, fcntl.LOCK_EX | fcntl.LOCK_NB)
            app.sendall(b"RESUME\n")
            self.assertEqual(pause.line(wire), b"RUNNING\n")
            fcntl.flock(cfg, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.done(server, client)

    def test_server_owned_dispatch_outlives_the_short_command(self):
        def world(peer, wire):
            self.capability(peer, wire)
            self.status(peer, wire)
            self.assertEqual(pause.line(wire), b"PAUSE Player123\n")
            peer.sendall(b"PAUSED\n")
            self.assertEqual(wire.readline(), b"")

        program = """from pathlib import Path
import sys
import xifo_pause
state, ip_file, map_path = sys.argv[1:]
xifo_pause.map_socket = lambda state: Path(map_path)
xifo_pause.serve(Path(state), ip_file)
"""
        bridge_key = "a" * 36
        app_key = "b" * 36
        with subprocess.Popen([sys.executable, "-c", program, self.state, self.address, self.path],
                              cwd=GAME, stdout=subprocess.DEVNULL) as daemon, socket.socket() as listener:
            try:
                deadline = time.monotonic() + 5
                control = self.state / pause.DISPATCH
                while not control.is_socket():
                    self.assertIsNone(daemon.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.01)
                self.assertEqual(control.stat().st_mode & 0o777, 0o600)
                listener.bind((pause.ADDRESS, 0))
                listener.listen(1)
                listener.settimeout(3)
                server = self.server(world)
                args = [str(listener.getsockname()[1]), bridge_key, app_key, "Player123"]
                # The submission has exited by the time the app authenticates.
                self.assertTrue(pause.submit(self.state, args))
                with listener.accept()[0] as app:
                    app.settimeout(3)
                    with app.makefile("rb") as wire:
                        self.assertEqual(pause.line(wire), bridge_key.encode() + b"\n")
                        app.sendall(app_key.encode() + b"\n")
                        self.assertEqual(pause.line(wire), pause.CAPABILITY)
                        self.assertEqual(pause.line(wire), b"ELIGIBLE\n")
                        app.sendall(b"PAUSE\n")
                        self.assertEqual(pause.line(wire), b"PAUSED\n")
                self.done(server)
            finally:
                daemon.terminate()

    def test_lost_resume_confirmation_closes_lease(self):
        def world(peer, wire):
            self.capability(peer, wire)
            self.status(peer, wire)
            self.assertEqual(pause.line(wire), b"PAUSE Player123\n")
            peer.sendall(b"PAUSED\n")
            self.assertEqual(pause.line(wire), b"RESUME\n")
            peer.sendall(b"unrecognised reply\n")
            self.assertEqual(wire.readline(), b"")

        server = self.server(world)
        app, wire, client = self.client()
        self.assertEqual(pause.line(wire), pause.CAPABILITY)
        self.assertEqual(pause.line(wire), b"ELIGIBLE\n")
        app.sendall(b"PAUSE\n")
        self.assertEqual(pause.line(wire), b"PAUSED\n")
        app.sendall(b"RESUME\n")
        self.assertEqual(wire.readline(), b"")
        self.done(server, client)

    def test_legacy_capability(self):
        server = self.server(lambda peer, wire: self.capability(peer, wire, b"unknown command\n"))
        _, wire, client = self.client()
        self.assertEqual(pause.line(wire), b"UNSUPPORTED\n")
        self.done(server, client)

    def test_config_excludes_shared_or_malformed_settings(self):
        settings = self.state / "coop.json"
        for address, config, eligible in (
            ("127.0.0.1", '{"hosting":false}', True),
            ("192.168.0.10", '{"hosting":false}', False),
            ("auto", '{"hosting":false}', False),
            ("127.0.0.1", '{"hosting":true}', False),
            ("127.0.0.1", '{"hosting":', False),
        ):
            self.address.write_text(address)
            settings.write_text(config)
            self.assertEqual(pause.solo(self.address, self.state), eligible)

    def test_second_map_or_no_map_never_gets_a_lease(self):
        for pids in (b"", b"101\n102\n"):
            with patch.object(pause.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, pids)):
                self.assertIsNone(pause.map_socket(self.state))
        with patch.object(pause.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"101\n")):
            self.assertEqual(pause.map_socket(self.state), self.state / "pause-101.ctl")

    def test_invalid_bridge_owner_is_refused_before_map_connection(self):
        _, wire, client = self.client(key=b"stale")
        self.assertEqual(wire.readline(), b"")
        self.done(client)

    def test_second_connection_cannot_steal_or_resume_active_lease(self):
        def world(peer, wire):
            self.capability(peer, wire)
            self.status(peer, wire)
            self.assertEqual(pause.line(wire), b"PAUSE Player123\n")
            peer.sendall(b"PAUSED\n")
            self.assertEqual(pause.line(wire), b"RESUME\n")
            peer.sendall(b"RUNNING\n")

        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        listener.bind(str(self.path))
        listener.listen(4)
        listener.settimeout(3)

        def accept_two():
            try:
                with listener.accept()[0] as peer1, peer1.makefile("rb") as wire1:
                    peer1.settimeout(3)
                    world(peer1, wire1)
            except Exception as err:
                self.errors.append(err)

        def accept_second():
            try:
                with listener.accept()[0] as peer2, peer2.makefile("rb") as wire2:
                    peer2.settimeout(3)
                    self.capability(peer2, wire2)
                    self.assertEqual(pause.line(wire2), b"STATUS Player123\n")
                    peer2.sendall(b"INELIGIBLE\n")
                    self.assertEqual(wire2.readline(), b"")
            except Exception as err:
                self.errors.append(err)

        t1 = threading.Thread(target=accept_two)
        t1.start()
        app1, wire1, client1 = self.client()
        self.assertEqual(pause.line(wire1), pause.CAPABILITY)
        self.assertEqual(pause.line(wire1), b"ELIGIBLE\n")
        app1.sendall(b"PAUSE\n")
        self.assertEqual(pause.line(wire1), b"PAUSED\n")

        # Second connection cannot acquire pause.lock or send RESUME for the first owner.
        t2 = threading.Thread(target=accept_second)
        t2.start()
        app2, wire2, client2 = self.client()
        self.assertEqual(pause.line(wire2), pause.CAPABILITY)
        self.assertEqual(pause.line(wire2), b"INELIGIBLE\n")
        app2.sendall(b"PAUSE\n")
        self.assertEqual(pause.line(wire2), b"REFUSED\n")
        app2.sendall(b"RESUME\n")  # Not paused on this connection -> closes second connection only.
        self.assertEqual(wire2.readline(), b"")
        self.done(t2, client2)

        # Original lease owner still owns the pause and can resume cleanly.
        app1.sendall(b"RESUME\n")
        self.assertEqual(pause.line(wire1), b"RUNNING\n")
        self.done(t1, client1)

    def test_config_flip_to_shared_before_pause_refuses_and_unlocks(self):
        def world(peer, wire):
            self.capability(peer, wire)
            self.status(peer, wire)
            # No PAUSE reaches xi_map when solo() turned false before PAUSE.
            self.assertEqual(wire.readline(), b"")

        server = self.server(world)
        app, wire, client = self.client()
        self.assertEqual(pause.line(wire), pause.CAPABILITY)
        self.assertEqual(pause.line(wire), b"ELIGIBLE\n")
        (self.state / "coop.json").write_text('{"hosting":true}')
        app.sendall(b"PAUSE\n")
        self.assertEqual(pause.line(wire), b"INELIGIBLE\n")
        self.assertEqual(pause.line(wire), b"REFUSED\n")
        # pause.lock must have been released after refusal.
        with (self.state / "pause.lock").open("a") as cfg:
            fcntl.flock(cfg, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(cfg, fcntl.LOCK_UN)
        app.shutdown(socket.SHUT_RDWR)
        self.done(server, client)

    def test_client_death_releases_acknowledged_and_partial_pause(self):
        for acknowledged in (True, False):
            with self.subTest(acknowledged=acknowledged):
                entered = threading.Event()

                def world(peer, wire):
                    self.capability(peer, wire)
                    self.status(peer, wire)
                    self.assertEqual(pause.line(wire), b"PAUSE Player123\n")
                    if acknowledged:
                        peer.sendall(b"PAUSED\n")
                    entered.set()
                    self.assertEqual(wire.readline(), b"")

                server = self.server(world)
                app, wire, client = self.client()
                self.assertEqual(pause.line(wire), pause.CAPABILITY)
                self.assertEqual(pause.line(wire), b"ELIGIBLE\n")
                app.sendall(b"PAUSE\n")
                self.assertTrue(entered.wait(3))
                if acknowledged:
                    self.assertEqual(pause.line(wire), b"PAUSED\n")
                # shutdown closes the simulated process' side even with a reader open.
                app.shutdown(socket.SHUT_RDWR)
                self.done(server, client)
                self.path.unlink()


CLIENT = None


class Native(unittest.TestCase):
    def test_contended_guest_lock_parks_until_resume(self):
        if CLIENT is None:
            self.skipTest("pass --client to exercise the pinned guest runtime")
        javac = os.environ.get("JAVA_HOME") or str(Path(shutil.which("javac")).resolve().parents[1])
        jni = Path(javac) / "include"
        with tempfile.TemporaryDirectory() as work:
            temp = Path(work)
            out = {name: (CLIENT / name).read_bytes() for name in pause_native.FILES}

            def replace(source, old, new):
                self.assertEqual(source.count(old), 1)
                return source.replace(old, new)

            pause_native.stage(out, replace, GAME, "2026-12-03")
            runtime = temp / "runtime"
            shutil.copytree(CLIENT / "runtime", runtime, ignore=shutil.ignore_patterns("*.c", "*.cpp"))
            portable = runtime / "portable"
            for name in ("gthread.c", "plat.h", "xifo_clock.c", "xifo_clock.h"):
                (portable / name).write_bytes(out["runtime/portable/" + name])
            kobj = portable / "winapi/kobj.c"
            kobj.write_bytes(out["runtime/portable/winapi/kobj.c"])
            shutil.copyfile(CLIENT / "runtime/portable/plat_posix.c", portable / "plat_posix.c")
            binary = temp / "guest-lock"
            subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-pthread", "-D__ANDROID__", "-D_GNU_SOURCE",
                            "-ffunction-sections", "-fdata-sections", "-I", jni, "-I", jni / "linux",
                            "-I", runtime, "-I", portable,
                            HERE / "guest_lock_harness.c", portable / "gthread.c", portable / "xifo_clock.c",
                            portable / "plat_posix.c", kobj, "-Wl,--gc-sections",
                            "-Wl,--wrap=pthread_cond_wait,--wrap=plat_wait32_ms,--wrap=rt_monotonic_ns", "-o", binary],
                           check=True, timeout=40)
            subprocess.run([binary], check=True, timeout=12)

    def test_guest_clock(self):
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "clock"
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", GAME, HERE / "guest_clock_harness.c", "-o", binary],
                           check=True, timeout=20)
            subprocess.run([binary], check=True, timeout=5)

    def test_lobby_and_map_admission_exclude_each_other(self):
        with tempfile.TemporaryDirectory() as work:
            temp = Path(work)
            subprocess.run(["git", "apply", "--include=src/common/pause_admission.h",
                            GAME / "server-patches/solo-pause.patch"], cwd=temp, check=True, timeout=10)
            program = temp / "test.cpp"
            program.write_text(r"""
#include "src/common/pause_admission.h"
#include <cassert>
#include <cstdio>

int main(int argc, char** argv)
{
    PauseAdmission admission;
    const char role = argv[1][0];
    if (role == 'p')
        return PauseAdmission::lobbyReady() ? 0 : 1;
    if (role == 'l')
        admission.markLobbyReady();
    else if (!admission.acquire(role == 's' ? LOCK_SH : LOCK_EX))
        return 1;
    std::puts("locked");
    std::fflush(stdout);
    char release;
    return std::scanf("%c", &release) == 1 ? 0 : 2;
}
""", encoding="ascii")
            binary = temp / "admit"
            subprocess.run([os.environ.get("CXX", "c++"), "-std=c++23", str(program), "-o", binary],
                           check=True, timeout=30)
            env = dict(os.environ, XIFO_PAUSE_ADMISSION_LOCK=str(temp / "admission.lock"))
            probe = [binary, "probe"]
            self.assertEqual(subprocess.run(probe, env=env, timeout=3).returncode, 1)
            with subprocess.Popen([binary, "lobby"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env=env) as lobby:
                self.assertEqual(lobby.stdout.readline(), b"locked\n")
                self.assertEqual(subprocess.run(probe, env=env, timeout=3).returncode, 0)
                lobby.communicate(b"x", timeout=3)
            self.assertEqual(subprocess.run(probe, env=env, timeout=3).returncode, 1)
            for winner, loser in (("shared", "exclusive"), ("exclusive", "shared")):
                with subprocess.Popen([binary, winner], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, env=env) as owner:
                    self.assertEqual(owner.stdout.readline(), b"locked\n")
                    refused = subprocess.run([binary, loser], input=b"x", capture_output=True, env=env, timeout=3)
                    self.assertEqual(refused.returncode, 1)
                    owner.kill()  # Kernel releases the gate even if the process dies without cleanup.
                    owner.wait(timeout=3)
                admitted = subprocess.run([binary, loser], input=b"x", capture_output=True, env=env, timeout=3)
                self.assertEqual(admitted.returncode, 0)
            # Multiple concurrent shared logins may overlap, but never with an exclusive pause lock.
            with subprocess.Popen([binary, "shared"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env=env) as login1, \
                 subprocess.Popen([binary, "shared"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env=env) as login2:
                self.assertEqual(login1.stdout.readline(), b"locked\n")
                self.assertEqual(login2.stdout.readline(), b"locked\n")
                self.assertEqual(subprocess.run([binary, "exclusive"], input=b"x",
                                                capture_output=True, env=env, timeout=3).returncode, 1)
                login1.communicate(b"x", timeout=3)
                # Still held by login2 -> pause must still be refused.
                self.assertEqual(subprocess.run([binary, "exclusive"], input=b"x",
                                                capture_output=True, env=env, timeout=3).returncode, 1)
                login2.communicate(b"x", timeout=3)
            self.assertEqual(subprocess.run([binary, "exclusive"], input=b"x",
                                            capture_output=True, env=env, timeout=3).returncode, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--client", type=Path)
    args, rest = parser.parse_known_args()
    CLIENT = args.client
    unittest.main(argv=[sys.argv[0], *rest])
