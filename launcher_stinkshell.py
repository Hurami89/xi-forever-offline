"""Stinkshell connects players wearing the green pearl to the shared public chat.
Enable the optional add-on in OPTIONS > Addons. The launcher polls chat.xiforever.com
while at least one game window is using the shell.

The add-on and the bridge talk through three files in Ashita's config/addons/stinkshell folder:
  out.txt     written by the add-on: "say|<character>|<text>" or keep and leave for each equipped character
  in.txt      written by the bridge, one line per message: "<seq>|<kind>|<screen name>|<text>|<time>"
  people.txt  written by the bridge: "#me|<screen name>" for each local character, then the people in the room
No tkinter here. Tests: dev/launcher-tests/test_stinkshell.py.
"""
import errno
import json
import os
import secrets
import threading
import time
import urllib.request

URL = "https://chat.xiforever.com"
FOLDER = os.path.join("config", "addons", "stinkshell")
KEY_FILE = "stinkshell.json"            # in the kit folder: this launcher's own random key (never sent to anyone else)
SCREEN_LIMIT = 24                      # relay's 15-character name plus "website: " or "discord: "
KEEP_TIMEOUT = 75                      # tolerate four missed 15-second heartbeats
_bridges = {}                          # one reader/writer for each shared Ashita folder
_bridges_lock = threading.Lock()


def key_for(kit):
    path = os.path.join(kit, KEY_FILE)
    try:
        with open(path, encoding="utf-8") as handle:
            key = json.load(handle).get("key", "")
            if len(key) == 32:
                return key
    except (OSError, ValueError):
        pass
    key = secrets.token_hex(16)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"key": key}, handle)
    return key


def clean(text, limit=200):
    return "".join(ch for ch in str(text) if 32 <= ord(ch) < 127 and ch != "|")[:limit]


class Bridge:
    """Started and stopped by the launcher (App.stinkshell_tick); does its network work on its own thread."""

    def __init__(self, kit, ashita, url=URL, opener=None, log=None):
        self.kit, self.ashita, self.url = kit, ashita, url.rstrip("/")
        self.folder = os.path.join(ashita, FOLDER)
        self.key = key_for(kit)
        self.opener = opener                    # tests: opener(method, path, body) -> dict
        self.log = log or (lambda text: None)
        self.stop_flag = threading.Event()
        self.thread = None
        self.session_lock = threading.Lock()
        self.clients = {}               # equipped character -> (screen, heartbeat deadline)
        self.session = 0                # discard old long polls after the last pearl comes off
        self.name = None
        self.screen = None
        self.seq = 0
        self.problem = None

    # ---------------------------------------------------------------- files
    def path(self, name):
        return os.path.join(self.folder, name)

    def take_out(self):
        """The add-on's waiting lines, and an empty out.txt."""
        path, work = self.path("out.txt"), self.path("out.work")
        try:
            if os.path.getsize(path) == 0:
                return []
            os.replace(path, work)              # the add-on starts a new out.txt if it writes meanwhile: nothing is lost
            with open(work, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
            os.remove(work)
            return lines
        except OSError:
            return []

    def write_in(self, lines):
        if not lines:
            return
        with open(self.path("in.txt"), "a", encoding="utf-8", newline="\n") as handle:
            for line in lines:
                handle.write("%d|%s|%s|%s|%d\n" % (int(line.get("seq", 0)), clean(line.get("kind", "say"), 10),
                                                  clean(line.get("screen", ""), SCREEN_LIMIT), clean(line.get("text", "")), int(line.get("t", 0))))

    def write_people(self, people):
        with open(self.path("people.txt") + ".part", "w", encoding="utf-8", newline="\n") as handle:
            handle.write("#me|%s\n" % clean(self.screen or "", SCREEN_LIMIT))
            for name, (screen, _) in self.clients.items():
                if name != self.name:
                    handle.write("#me|%s\n" % clean(screen, SCREEN_LIMIT))
            for p in people[:200]:
                handle.write(clean(p, SCREEN_LIMIT) + "\n")
        os.replace(self.path("people.txt") + ".part", self.path("people.txt"))

    def note(self, text):
        self.write_in([{"seq": 0, "kind": "system", "screen": "", "text": text, "t": int(time.time())}])

    # ---------------------------------------------------------------- network
    def call(self, method, path, body=None, timeout=10):
        if self.opener is not None:
            return self.opener(method, path, body)
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.url + path, data=data, method=method,
                                         headers={"X-Stink-Key": self.key, "Content-Type": "application/json",
                                                  "User-Agent": "XI-Forever-Offline-Stinkshell"})
        try:
            import launcher_thirdparty
            context = launcher_thirdparty.ssl_context()
        except Exception:
            context = None
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            return json.loads(response.read(65536) or b"{}")

    def hello(self, name, restart=False):
        answer = self.call("POST", "/hello", {"name": name})
        if answer.get("error"):
            self.note(answer["error"])
            return False
        # /hello returns the start of recent history. Reloads and second windows
        # share this bridge's in.txt and must not replay those messages.
        cursor = int(answer.get("seq", 0))
        if restart:
            self.seq = cursor
        elif not self.clients:
            self.seq = max(self.seq, cursor)
        self.screen = answer.get("screen", name)
        deadline = self.clients[name][1] if name in self.clients else time.monotonic() + KEEP_TIMEOUT
        self.clients[name] = self.screen, deadline
        self.name = name
        return True

    def expire_clients(self, leave=None):
        """Called under session_lock. The relay tracks one screen name per launcher."""
        now = time.monotonic()
        for name, (_, deadline) in list(self.clients.items()):
            if name == leave or now >= deadline:
                del self.clients[name]
        if self.name is not None and self.name not in self.clients:
            self.name = self.screen = None
            if self.clients:
                self.hello(next(iter(self.clients)))
            else:
                self.session += 1

    def send_waiting(self):
        with self.session_lock:
            self.expire_clients()
        for line in self.take_out():
            kind, _, rest = line.partition("|")
            name, _, text = rest.partition("|")
            name = clean(name, 20)
            if not name or self.stop_flag.is_set():
                continue
            with self.session_lock:
                if kind == "leave":
                    self.expire_clients(leave=name)
                    continue
                if kind == "hello":
                    # Older copies greet at login, even without a pearl. They must update first.
                    self.note("Update the Stinkshell add-on and equip your green pearl to join the room.")
                    continue
                if kind == "keep":
                    # A running client can outlive the launcher.
                    if name not in self.clients or self.name is None:
                        if not self.hello(name):
                            continue
                    self.clients[name] = self.clients[name][0], time.monotonic() + KEEP_TIMEOUT
                    continue
                if kind != "say" or not text.strip() or name not in self.clients:
                    continue
                if name != self.name and not self.hello(name):
                    continue
            answer = self.call("POST", "/say", {"name": name, "text": clean(text)})
            if answer.get("error"):
                self.note(answer["error"])

    def poll_once(self, timeout=30):
        with self.session_lock:
            self.expire_clients()
            if self.name is None or self.stop_flag.is_set():
                return
            session, since = self.session, self.seq
        # Do not hold the lock during the long poll. A leave must take effect immediately.
        answer = self.call("GET", f"/poll?since={since}", timeout=timeout)
        with self.session_lock:
            if self.stop_flag.is_set() or session != self.session:
                return
            self.expire_clients()
            if self.name is None:
                return
            if answer.get("error"):
                self.note(answer["error"])
            lines = answer.get("lines") or []
            cursor = int(answer.get("seq", since))
            # Unlike /hello, /poll reports the actual sequence, which falls on relay restart.
            if not lines and not answer.get("error") and cursor < since:
                self.hello(self.name, restart=True)
                return
            # Let both windows identify their own echoes before displaying the lines.
            self.write_people(answer.get("people") or [])
            self.write_in(lines)
            self.seq = max(since, max((int(line["seq"]) for line in lines), default=cursor))

    # ---------------------------------------------------------------- the thread
    def _try_lock(self):
        """Keep the same file in place. Closing it releases the OS lock, even on a crash."""
        handle = open(self.path("bridge.lock"), "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            handle.close()
            if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                return None
            raise
        return handle

    def start(self):
        os.makedirs(self.folder, exist_ok=True)
        folder = os.path.normcase(os.path.realpath(self.folder))
        with _bridges_lock:
            if self.thread and self.thread.is_alive():
                return
            owner = self._try_lock()
            previous = _bridges.get(folder)
            if previous is not None:
                previous.stop()
            try:
                if owner is not None and previous is None:
                    for name in ("in.txt", "out.txt"):
                        open(self.path(name), "w").close()
                self.stop_flag.clear()
                self.thread = threading.Thread(target=self._serve, args=(folder, owner), daemon=True)
                self.thread.start()
                _bridges[folder] = self
            except Exception:
                if owner is not None:
                    owner.close()
                raise

    def _serve(self, folder, owner):
        # A previous long poll can take 25 seconds to finish. Wait off the UI
        # thread and preserve messages queued by the game during the handover.
        try:
            while owner is None:
                if self.stop_flag.wait(0.5):
                    return
                owner = self._try_lock()
            if not self.stop_flag.is_set():
                self.run()
        finally:
            if owner is not None:
                owner.close()
            with _bridges_lock:
                if _bridges.get(folder) is self:
                    del _bridges[folder]

    def stop(self):
        self.stop_flag.set()

    def run(self):
        sender = threading.Thread(target=self.send_loop, daemon=True)
        sender.start()
        try:
            self.poll_loop()
        finally:
            self.stop_flag.set()
            sender.join()  # the folder is still ours while a send finishes

    def poll_loop(self):
        wait = 2
        while not self.stop_flag.is_set():
            if self.name is None:
                self.stop_flag.wait(1)
                continue
            try:
                self.poll_once()
                if self.problem and self.name and not self.stop_flag.is_set():
                    self.problem = None
                    self.note("Connected to Stinkshell again.")
                wait = 2
            except Exception as e:
                if self.name is None or self.stop_flag.is_set():
                    continue
                if not self.problem:
                    self.problem = str(e)
                    self.note("Stinkshell can't reach the chat room right now. Trying again...")
                    self.log(f"Stinkshell: {e}")
                self.stop_flag.wait(wait)
                wait = min(60, wait * 2)

    def send_loop(self):
        while not self.stop_flag.is_set():
            try:
                self.send_waiting()
            except Exception as e:
                self.log(f"Stinkshell: {e}")
                self.note("Your line could not be sent (no connection).")
            self.stop_flag.wait(0.5)


def addon_on(ashita, boot_name):
    """True while the stinkshell add-on is switched on in the launcher's script."""
    try:
        import launcher_core as core
        return "stinkshell" in core.ScriptManager(ashita, boot_name).enabled("addon")
    except Exception:
        return False
