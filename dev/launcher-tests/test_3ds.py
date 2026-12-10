"""The 3DS page's engine (launcher_3ds.py): reading the 3DS tools' JSON lines, and telling when the built data is out
of date. The tools themselves are XI on Anything's (xi3ds\\tools); stand-in scripts play them here.
Run: python test_3ds.py
"""
import json
import os
import sys
import tempfile
import time

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_3ds as n3ds

passed = failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL:", name)


def script(body):
    handle = tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8")
    handle.write(body)
    handle.close()
    return handle.name


def run(body):
    events = []
    path = script(body)
    try:
        try:
            return n3ds.run_events([sys.executable, path], events.append), events, None
        except n3ds.N3dsError as e:
            return None, events, str(e)
    finally:
        os.remove(path)


# a whole build: steps, progress, a stray line, then done
done, events, error = run(
    "import json\n"
    "for e in ({'t': 'step', 'n': 1, 'of': 7, 'name': 'Checking this PC'},\n"
    "          {'t': 'progress', 'done': 3, 'total': 23, 'detail': 'maps'}):\n"
    "    print(json.dumps(e))\n"
    "print('a line a tool printed by itself')\n"
    "print(json.dumps({'t': 'done', 'card': 'X', 'set': 'xifo', 'game': '30261102_0'}))\n")
check("no error on a good run", error is None)
check("the done event comes back", done and done.get("set") == "xifo" and done.get("game") == "30261102_0")
check("every event is passed on", [e["t"] for e in events] == ["step", "progress", "note", "done"])
check("a plain line becomes a note", events[2].get("text") == "a line a tool printed by itself")

# a tool's error event is raised with its words
done, events, error = run("import json, sys\nprint(json.dumps({'t': 'error', 'text': 'Give the FINAL FANTASY XI folder'}))\n"
                          "sys.exit(1)\n")
check("an error event raises its words", error == "Give the FINAL FANTASY XI folder")

# a tool that dies without an event still fails
done, events, error = run("import sys\nsys.exit(3)\n")
check("a silent failure raises", error is not None and "3" in error)

# Ctrl+C in the tool: the stopped event
done, events, error = run("import json\nprint(json.dumps({'t': 'stopped'}))\nraise SystemExit(130)\n")
check("stopped raises with a carry-on hint", error is not None and "carry on" in error)

# stale(): nothing built, the same game, another game folder
cfg = {"ffxi_client_dir": r"C:\Games\FINAL FANTASY XI"}
check("nothing built is not stale", n3ds.stale(cfg, {}) == "")
built = {"game_dir": r"c:\games\final fantasy xi", "at": int(time.time()) + 60}
check("the same folder (any case) is not stale", n3ds.stale(cfg, built) == "")
check("another game folder is stale", "game folder" in n3ds.stale(dict(cfg, ffxi_client_dir=r"D:\Other"), built))

# save_config keeps the rest of config.json and the launcher's copy in step
with tempfile.TemporaryDirectory() as kit:
    with open(os.path.join(kit, "config.json"), "w", encoding="utf-8") as handle:
        json.dump({"game_user": "me"}, handle)
    live = {"game_user": "me"}
    n3ds.save_config(kit, live, "3ds_service", True)
    with open(os.path.join(kit, "config.json"), encoding="utf-8") as handle:
        stored = json.load(handle)
    check("a value is saved", stored == {"game_user": "me", "3ds_service": True} and live["3ds_service"] is True)
    n3ds.save_config(kit, live, "3ds_service", None)
    with open(os.path.join(kit, "config.json"), encoding="utf-8") as handle:
        check("None removes it", "3ds_service" not in json.load(handle) and "3ds_service" not in live)

# the accounts a sign-in code can hold: those with a password, each login once, the main one first
cfg = {"game_user": "me", "game_pass": "a", "game_user2": "ME", "game_pass2": "b", "game_user_gm": "gm",
       "game_pass_gm": "c"}
check("accounts with a password, no repeats", n3ds.accounts(cfg) == ["me", "gm"])
check("an account without a password is left out", n3ds.accounts({"game_user": "me", "game_user2": "two",
                                                                   "game_pass2": "b"}) == ["two"])

# PLAY with co-op: the 3DS shares a home-network address, sits out an internet one, and sets its own otherwise
import launcher_coop as co
world = {"zoneip": "127.0.0.1"}
co.zone_address = lambda cfg, connect=None: world["zoneip"]
co.set_zone_address = lambda cfg, address, connect=None: world.update(zoneip=address)
co.suggest_address = lambda mode, addresses=None: "192.168.1.20" if mode == "lan" else ""
co.away = lambda cfg, connect=None: []
with tempfile.TemporaryDirectory() as kit:
    with open(os.path.join(kit, "config.json"), "w", encoding="utf-8") as handle:
        json.dump({}, handle)
    said = []
    cfg = {"3ds_service": True}
    got = n3ds.before_servers(kit, cfg, False, said.append)
    check("3DS alone: the world answers on the home network", got == "192.168.1.20" and world["zoneip"] == got
          and cfg.get("3ds_zoneip_set") == got)
    world["zoneip"] = "192.168.1.20"
    check("co-op on the home network: shared", n3ds.before_servers(kit, cfg, True, said.append) == "192.168.1.20")
    world["zoneip"] = "100.101.1.2"
    said.clear()
    got = n3ds.before_servers(kit, cfg, True, said.append)
    check("co-op over Tailscale: no 3DS this time, and it says so", got is None and world["zoneip"] == "100.101.1.2"
          and said and "cannot join" in said[0])
    cfg["3ds_service"] = None
    world["zoneip"] = "192.168.1.20"
    n3ds.before_servers(kit, cfg, False, said.append)
    check("switched off: private again", world["zoneip"] == "127.0.0.1" and not cfg.get("3ds_zoneip_set"))
    co.load_settings = lambda k: {"enabled": True, "hosting": True, "address": "100.101.1.2"}
    check("co-op's kind of address", n3ds.coop_hosting(kit) == "tailscale")
    co.load_settings = lambda k: {"enabled": True, "hosting": False, "address": "192.168.1.20"}
    check("not hosting", n3ds.coop_hosting(kit) == "")

script = n3ds.firewall_script(r"D:\XI\server")
check("the firewall rule has its own name and covers the servers and the service",
      "XI Forever Offline 3DS" in script and "xi_map.exe" in script and "54290" in script and "LocalSubnet" in script
      and co.FIREWALL_RULE not in script)

# switched off, PLAY touches neither the database nor the folder
def refuse(*a, **k):
    raise AssertionError("called with the 3DS switched off")


saved = {name: getattr(co, name) for name in ("zone_address", "set_zone_address", "away")}
for name in saved:
    setattr(co, name, refuse)
with tempfile.TemporaryDirectory() as kit:
    try:
        quiet = n3ds.before_servers(kit, {}, False, lambda line: None) is None
    except AssertionError:
        quiet = False
    check("3DS switched off: PLAY leaves co-op and the database alone", quiet and os.listdir(kit) == [])
for name, value in saved.items():
    setattr(co, name, value)

# trip markers in the character folder: this PC's come and go, another PC's are read
import launcher_3ds_service as service
with tempfile.TemporaryDirectory() as kit, tempfile.TemporaryDirectory() as other, \
        tempfile.TemporaryDirectory() as folder:
    cfg = {"char_sync": True, "char_sync_dir": folder}
    trip = [{"name": "Ayame", "since": "2026-12-10 10:00:00", "host": {"world": {"name": "The Hub"}}}]
    service.mark_trips(cfg, kit, trip)
    check("a trip leaves a marker", os.listdir(folder) == ["Ayame.away.json"])
    check("this PC's own marker is not a trip elsewhere", service.trips_elsewhere(cfg, kit) == [])
    check("another PC reads it", n3ds.trip_lines(cfg, other) == [
        "Ayame is on a trip to The Hub from another PC: play it there, or wait until it comes home."])
    service.mark_trips(cfg, other, [])
    check("another PC never removes it", os.listdir(folder) == ["Ayame.away.json"])
    service.mark_trips(cfg, kit, [])
    check("home again: the marker goes", os.listdir(folder) == [])
    service.mark_trips({"char_sync_dir": folder}, kit, trip)
    check("folder sync off: no marker", os.listdir(folder) == [])

# a character back from a trip goes to the folder at once, in the kit's own bookkeeping
class FakeCursor:
    def execute(self, query, params=()):
        self.found = [("Ayame",)]

    def fetchall(self):
        return self.found

    def close(self):
        pass


class FakeConn:
    def cursor(self):
        return FakeCursor()

    def close(self):
        pass


class FakePassport:
    CARRY_EXT = ".xichar"

    def __init__(self, kit_dir):
        self.state = {}

    connect = staticmethod(lambda cfg: FakeConn())
    save_carry = staticmethod(lambda conn, charid: b"carry-bytes")
    unpack = staticmethod(lambda data: {"tables": {}, "squad": None, "made": 7})
    _fingerprint = staticmethod(lambda data: "fp-" + str(len(data)))

    def _sync_state(self, kit_dir):
        return dict(self.state)

    def _write_sync_state(self, kit_dir, state):
        self.state = state


class FakeKit:
    pass


with tempfile.TemporaryDirectory() as kit, tempfile.TemporaryDirectory() as folder:
    fake = FakeKit()
    fake.dir, fake.pp = kit, FakePassport(kit)
    fake.cfg = {"char_sync": True, "char_sync_dir": folder}
    service.carry_home(fake, 1)
    path = os.path.join(folder, "Ayame.xichar")
    check("back home: saved to the folder at once", os.path.exists(path)
          and fake.pp.state["Ayame"]["mark"] == "fp-11" and fake.pp.state["Ayame"]["made"] == 7)
    os.remove(path)
    fake.pp.state = {"Ayame": {"refused": True}}
    service.carry_home(fake, 1)
    check("a refused file waits for the launcher's own sync", not os.path.exists(path))
    fake.cfg = {"char_sync": False, "char_sync_dir": folder}
    fake.pp.state = {}
    service.carry_home(fake, 1)
    check("folder sync off: nothing written", not os.path.exists(path))

# Azahar: portable in the kit, its update question answered once, the app sent as links
with tempfile.TemporaryDirectory() as kit:
    card = n3ds.azahar_ready(kit)
    config = os.path.join(kit, "azahar", "user", "config", "qt-config.ini")
    with open(config, encoding="utf-8") as handle:
        first = handle.read()
    check("Azahar's card and settings are in the kit", os.path.isdir(card) and card.endswith(os.path.join("user", "sdmc"))
          and "check_for_update_on_start=false" in first)
    dsp = os.path.join(card, "3ds", "dspfirm.cdc")
    check("the sound firmware's stand-in is on Azahar's card", open(dsp, "rb").read() == n3ds.AZAHAR_DSP)
    with open(dsp, "wb") as handle:
        handle.write(b"real")
    n3ds.azahar_ready(kit)
    check("a real sound firmware is left alone", open(dsp, "rb").read() == b"real")
    with open(config, "w", encoding="utf-8") as handle:
        handle.write("[Miscellaneous]\nmine=1\n")
    n3ds.azahar_ready(kit)
    with open(config, encoding="utf-8") as handle:
        check("Azahar's own settings are left alone", handle.read() == "[Miscellaneous]\nmine=1\n")
    seen = {}
    real = n3ds.run_events
    n3ds.run_events = lambda cmd, on_event, procs=None: seen.setdefault("cmd", cmd)
    n3ds.deliver(kit, ["py"], None, to=card, link=True)
    n3ds.run_events = real
    check("the app goes to Azahar's card as links", seen["cmd"][-3:] == ["--to", card, "--link"])
    try:
        n3ds.start_azahar(kit)
        check("no app on Azahar's card: a plain message", False)
    except n3ds.N3dsError as e:
        check("no app on Azahar's card: a plain message", "press Play in Azahar" in str(e))

# Start world only: the launcher's own world-only start, with the 3DS switched on first
import tkinter as tk
from tkinter import messagebox
import launcher_3ds_gui as gui
with tempfile.TemporaryDirectory() as kit:
    with open(os.path.join(kit, "config.json"), "w", encoding="utf-8") as handle:
        json.dump({}, handle)
    import launcher_core as core
    old_kit, core.KIT_DIR = core.KIT_DIR, kit
    started = []

    class FakeApp:
        running = False
        ashita = None
        cfg = {}
        open_url = say = staticmethod(lambda *a: None)
        start_world_only = staticmethod(lambda: started.append(1))
    root = tk.Tk()
    root.withdraw()
    page = gui.N3dsTab(root, FakeApp())
    page.refresh = lambda: None
    asked = []
    messagebox.askyesno = lambda *a, **k: asked.append(1) or True
    page.job = lambda *a, **k: None          # (the firewall step)
    page.start_world()
    check("Start world only: the 3DS is switched on, then the world-only start", asked and started == [1]
          and FakeApp.cfg.get("3ds_service") is True)
    told = []
    messagebox.showinfo = lambda *a, **k: told.append(a[1])
    co.away = lambda cfg, connect=None: [{"name": "Inaha", "host": {"world": {"name": "The Hub"}}}]
    page.start_world()
    check("a character on a trip: no start, and it says why", started == [1] and told
          and "Inaha is on a trip to The Hub" in told[0])
    co.away = lambda cfg, connect=None: []
    FakeApp.running = True
    told = []
    messagebox.showinfo = lambda *a, **k: told.append(a[1])
    page.start_world()
    check("a running world is not started again", started == [1] and told and "running already" in told[0])
    root.destroy()
    core.KIT_DIR = old_kit

print(f"{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
