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

print(f"{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
