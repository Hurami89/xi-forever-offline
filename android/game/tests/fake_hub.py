"""Stand-ins for the tests: a Hub door that answers the handheld routes, and a file host that behaves
like a GitHub release (a redirect, then a file that answers ranges) and like GitHub's archive of a repository at
one commit. Loopback only, nothing real is contacted.

The door follows what the New 3DS client expects (3ds/game/fox_core.c). It is not the Hub's own code.
"""
import http.server
import json
import os
import re
import secrets
import ssl
import threading
import time


class Door:
    """The handheld routes, with everything kept in memory."""

    def __init__(self, address, pin, kit="v0.5.7"):
        self.address, self.pin, self.kit = address, pin, kit
        self.devices, self.requests, self.codes, self.visits = {}, {}, {}, {}
        self.next_id = 21000
        self.log = []
        self.fail_next = None                 # (status, body bytes) for the next request, once
        self.fallen = set()                   # names that are listed as fallen (a hardcore death) from the start

    def add_code(self, code, charid, name):
        self.codes[code] = (charid, name)

    def handle(self, path, token, body):
        """(status, reply dict or bytes)."""
        self.log.append((path, bool(token), body))
        if self.fail_next:
            answer, self.fail_next = self.fail_next, None
            return answer
        if path == "/3ds/v1/version":
            return 200, {"ok": True, "kit": self.kit}
        if path == "/3ds/v1/device/register":
            if token or body != {}:
                return 400, {"ok": False, "code": "bad_request"}
            key = secrets.token_hex(32)
            self.devices[key] = {"characters": [], "visit": None}
            return 200, {"ok": True, "token": key}
        device = self.devices.get(token or "")
        if device is None:
            return 401, {"ok": False, "code": "unknown_device"}
        if path == "/3ds/v1/resident/list":
            return 200, {"ok": True, "characters": device["characters"]}
        if path == "/3ds/v1/resident/create":
            done = self.requests.get(body.get("requestId"))
            if done:
                return 200, {"ok": True, "character": done}
            name = str(body.get("name", ""))
            if not re.fullmatch("[A-Za-z]{3,15}", name) or body.get("mode") not in (0, 1, 2, 3, 4, 6):
                return 400, {"ok": False, "code": "bad_request"}
            if any(c["name"].lower() == name.lower() for d in self.devices.values() for c in d["characters"]):
                return 409, {"ok": False, "code": "name_taken"}
            if len(device["characters"]) >= 16:
                return 409, {"ok": False, "code": "roster_full"}
            self.next_id += 1
            mode = body["mode"]
            made = {"charid": self.next_id, "name": name.capitalize(), "mode": mode,
                    "dead": name.capitalize() in self.fallen,
                    "job": body.get("job", 3), "race": body.get("race", 5), "face": body.get("face", 7),
                    "size": body.get("size", 1), "nation": body.get("nation", 2)}
            if mode == 4:
                made["perma"] = body.get("perma") is True
            if mode == 6:
                made["plus"] = body.get("plus") is True
            device["characters"].append(made)
            self.requests[body.get("requestId")] = made
            return 200, {"ok": True, "character": made}
        if path == "/3ds/v1/resident/play":
            if not any(c["charid"] == body.get("charid") and not c["dead"] for c in device["characters"]):
                return 403, {"ok": False, "code": "not_yours"}
            return 200, {"ok": True, "game": self.game(16)}
        if path == "/3ds/v1/visit/claim":
            found = self.codes.pop(body.get("code"), None)
            if not found:
                return 403, {"ok": False, "code": "invalid_code"}
            visit = {"visitId": secrets.token_hex(12), "state": "active", "charid": found[0], "name": found[1],
                     "online": False}
            self.visits[visit["visitId"]] = (token, visit)
            return 200, dict(visit, ok=True)
        owner, visit = self.visits.get(body.get("visitId"), (None, None))
        if owner != token or visit is None:
            return 403, {"ok": False, "code": "no_visit"}
        if path == "/3ds/v1/visit/status":
            return 200, dict(visit, ok=True)
        if path == "/3ds/v1/visit/return":
            if visit["online"]:
                return 409, {"ok": False, "code": "still_online"}
            visit["state"] = "left"
            return 200, dict(visit, ok=True)
        if path == "/3ds/v1/visit/play":
            return 200, dict(visit, ok=True, game=self.game(12))
        return 404, {"ok": False, "code": "no_route"}

    def game(self, login_length):
        letters = "abcdefghijklmnopqrstuvwxyz0123456789"
        pick = lambda n: "".join(secrets.choice(letters) for _ in range(n))
        return {"address": self.address, "fingerprint": self.pin, "login": pick(login_length), "password": pick(16)}


def answer(door, handler):
    """One request from a BaseHTTPRequestHandler, answered by the door."""
    size = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(size)
    auth = handler.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else ""
    try:
        body = json.loads(raw.decode("utf-8"))
    except ValueError:
        body = None
    status, reply = door.handle(handler.path, token, body)
    data = reply if isinstance(reply, bytes) else json.dumps(reply, separators=(",", ":")).encode("ascii")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


class Gateway:
    """The door as the kit's own listener (launcher_coop.Host.handheld) calls it: handle(handler)."""

    def __init__(self, door):
        self.door = door

    def handle(self, handler):
        answer(self.door, handler)


def serve_door(door, cert, key):
    """Starts the door over TLS on a free loopback port. Returns (server, port)."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            answer(door, self)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.daemon_threads = True
    server.handle_error = lambda *_args: None       # a refused handshake is the point of some tests
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


class Release:
    """A folder of files served the way a GitHub release serves them. <repository>-<commit>.zip in it is also
    served as that repository's archive at that commit, the way codeload.github.com sends one."""

    def __init__(self, root):
        self.root = root
        self.cut = {}                         # {file name: [bytes to send before hanging up, ...]}, used once each
        self.swap = {}                        # {file name: other bytes to send in full, once}
        self.pause = 0.0                      # seconds to wait half way through each file, as a slow line does
        self.requests = []                    # (file name, first byte asked for)

    def start(self):
        release = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                parts = self.path.split("/")
                # /<owner>/<repo>/releases/latest/download/<name> and .../releases/download/<tag>/<name>
                if len(parts) >= 7 and parts[3] == "releases":
                    self.send_response(302)
                    self.send_header("Location", "/assets/" + parts[-1])
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                # /<owner>/<repo>/zip/<commit>: the repository's archive at that commit, sent at once
                archive = len(parts) == 5 and parts[3] == "zip"
                name = f"{parts[2]}-{parts[4]}.zip" if archive else parts[-1]
                path = os.path.join(release.root, name)
                if not (archive or (len(parts) == 3 and parts[1] == "assets")) or os.sep in name \
                        or not os.path.isfile(path):
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                with open(path, "rb") as handle:
                    data = handle.read()
                if name in release.swap:
                    data = release.swap.pop(name)
                start = 0
                wanted = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range", ""))
                release.requests.append((name, int(wanted.group(1)) if wanted else 0))
                if wanted:
                    start = int(wanted.group(1))
                    if start >= len(data):
                        self.send_response(416)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                else:
                    self.send_response(200)
                body = data[start:]
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                cuts = release.cut.get(name)
                if cuts:
                    self.wfile.write(body[:cuts.pop(0)])
                    self.wfile.flush()
                    self.close_connection = True
                    self.connection.shutdown(2)        # the line drops mid-file
                    return
                if release.pause and len(body) > 1:
                    self.wfile.write(body[:len(body) // 2])
                    self.wfile.flush()
                    time.sleep(release.pause)
                    body = body[len(body) // 2:]
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.handle_error = lambda *_args: None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self.server.server_address[1]
