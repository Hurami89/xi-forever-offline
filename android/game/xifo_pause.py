"""Bridge one game activity's loopback connection to a private xi_map lease."""

import fcntl
import json
import os
import re
import select
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

STATE = Path("/root/xifo-state")
CAPABILITY = b"XIFO_SOLO_LEASE_1\n"
ADDRESS = "127.0.0.1"
DISPATCH = "pause-dispatch.ctl"


def solo(ip_file, state=STATE):
    try:
        if Path(ip_file).read_text().strip() != ADDRESS:
            return False
        settings = state / "coop.json"
        if not settings.exists():
            return True
        return json.loads(settings.read_text()).get("hosting", False) is False
    except (OSError, ValueError, AttributeError):
        return False


def map_socket(state=STATE):
    # A partial socket set (including an unsupported second map) must fail closed.
    maps = subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True, check=False)
    pids = maps.stdout.split()
    if maps.returncode == 0 and len(pids) == 1 and pids[0].isdigit():
        return state / ("pause-" + pids[0].decode() + ".ctl")
    return None


def line(stream):
    value = stream.readline(129)
    if not value.endswith(b"\n"):
        raise EOFError("Pause control connection closed or invalid")
    return value


def result(app, world, replies):
    ready, _, _ = select.select([app, world], [], [], 15)
    if app in ready or world not in ready:
        # The protocol permits only one in-flight command. Any app data here
        # ends this lease, including EOF during the map's checkpoint.
        raise EOFError("Pause request abandoned")
    return line(replies)


def bridge(app, state, ip_file, login, app_secret):
    with app.makefile("rb", buffering=0) as requests:
        if line(requests) != app_secret + b"\n":
            return
        path = map_socket(state)
        if path is None or not solo(ip_file, state):
            app.sendall(b"UNSUPPORTED\n")
            return
        with socket.socket(socket.AF_UNIX) as world:
            world.settimeout(15)
            world.connect(str(path))
            with world.makefile("rb", buffering=0) as replies, (state / "pause.lock").open("a") as lock:
                world.sendall(b"CAPABILITIES\n")
                if result(app, world, replies) != CAPABILITY:
                    app.sendall(b"UNSUPPORTED\n")
                    return
                app.sendall(CAPABILITY)
                app.settimeout(None)
                paused = False
                status = None
                next_check = time.monotonic()
                while True:
                    wait = None if paused else max(0, next_check - time.monotonic())
                    ready, _, _ = select.select([app, world], [], [], wait)
                    if not ready:
                        if solo(ip_file, state):
                            world.sendall(b"STATUS " + login + b"\n")
                            hint = line(replies)
                            if hint not in (b"ELIGIBLE\n", b"INELIGIBLE\n"):
                                return
                        else:
                            hint = b"INELIGIBLE\n"
                        if hint != status:
                            app.sendall(hint)
                            status = hint
                        next_check = time.monotonic() + 3
                        continue
                    # With no command in flight any map data or EOF retires the lease.
                    if world in ready:
                        return
                    command = line(requests)
                    if command == b"PAUSE\n" and not paused:
                        try:
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except BlockingIOError:
                            app.sendall(b"REFUSED\n")
                            continue
                        if not solo(ip_file, state) or map_socket(state) != path:
                            status = b"INELIGIBLE\n"
                            fcntl.flock(lock, fcntl.LOCK_UN)
                            app.sendall(b"INELIGIBLE\nREFUSED\n")
                            continue
                        world.sendall(b"PAUSE " + login + b"\n")
                        reply = result(app, world, replies)
                        paused = reply == b"PAUSED\n"
                        if not paused:
                            if reply != b"REFUSED\n":
                                return
                            status = None
                            next_check = time.monotonic()
                            fcntl.flock(lock, fcntl.LOCK_UN)
                        app.sendall(reply)
                    elif command == b"RESUME\n" and paused:
                        world.sendall(command)
                        reply = result(app, world, replies)
                        if reply != b"RUNNING\n":
                            return
                        paused = False
                        next_check = time.monotonic() + 3
                        fcntl.flock(lock, fcntl.LOCK_UN)
                        app.sendall(reply)
                    else:
                        return


def ticket(args):
    if len(args) != 4:
        return None
    port, bridge_secret, app_secret, login = args
    if (re.fullmatch(r"[0-9]{1,5}", port) and 1 <= int(port) <= 65535
            and all(re.fullmatch(r"[0-9a-f-]{36}", key) for key in (bridge_secret, app_secret))
            and re.fullmatch(r"[A-Za-z0-9]{3,16}", login)):
        return args
    return None


def submit(state, args):
    with socket.socket(socket.AF_UNIX) as dispatcher:
        dispatcher.settimeout(5)
        dispatcher.connect(str(state / DISPATCH))
        dispatcher.sendall((" ".join(args) + "\n").encode("ascii"))
        with dispatcher.makefile("rb", buffering=0) as reply:
            return line(reply) == b"OK\n"


def dispatch(control, state, ip_file, slots):
    try:
        with control, control.makefile("rb", buffering=0) as request:
            control.settimeout(5)
            args = ticket(line(request).decode("ascii").split())
            if not args:
                return
            control.sendall(b"OK\n")
        port, bridge_secret, app_secret, login = args
        with socket.create_connection((ADDRESS, int(port)), timeout=5) as app:
            app.sendall(bridge_secret.encode("ascii") + b"\n")
            bridge(app, state, ip_file, login.encode("ascii"), app_secret.encode("ascii"))
    except (OSError, EOFError, UnicodeError) as error:
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pause bridge ended: {type(error).__name__}", flush=True)
    finally:
        slots.release()


def serve(state, ip_file):
    # One dispatcher per world. The short Termux command hands over a
    # ticket and never owns the game or map connection.
    path = state / DISPATCH
    slots = threading.BoundedSemaphore(4)
    with (state / "pause-dispatch.lock").open("a") as lock, socket.socket(socket.AF_UNIX) as listener:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path.unlink(missing_ok=True)
        previous_mask = os.umask(0o177)
        try:
            listener.bind(str(path))
        finally:
            os.umask(previous_mask)
        try:
            listener.listen(4)
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pause dispatcher ready", flush=True)
            while True:
                control, _ = listener.accept()
                if not slots.acquire(blocking=False):
                    control.close()
                    continue
                try:
                    threading.Thread(target=dispatch, args=(control, state, ip_file, slots), daemon=True).start()
                except RuntimeError:
                    control.close()
                    slots.release()
                    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} could not start pause worker", flush=True)
        finally:
            path.unlink(missing_ok=True)


def main(args):
    if len(args) == 2 and args[0] == "solo":
        return 0 if solo(args[1]) else 1
    try:
        if len(args) == 2 and args[0] == "serve":
            serve(STATE, args[1])
            return 0
        if ticket(args) and submit(STATE, args):
            return 0
    except (OSError, EOFError):
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
