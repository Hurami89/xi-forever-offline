"""The call/death timer (2026-12-19, the owner): "Call fallen mates anytime" (main.SQUAD_FALLEN_RECALL) is folded into
the squad call timer, renamed Call/death timer (rates key squad_call_cooldown, squad_config.lua call_cooldown_min).
The launcher no longer shows or writes the old key (the server keeps it at its default for Classic only), and a player
who had it on gets the timer at 0, once (Q8). No screen needed. Run:  python -I dev\\launcher-tests\\test_call_death_timer.py"""
import json
import os
import re
import shutil
import sys
import tempfile

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_core as core          # noqa: E402
import launcher_crystal as crystal    # noqa: E402
import launcher_hardcore as hardcore  # noqa: E402
import launcher_presets as presets    # noqa: E402
import launcher_settings as st        # noqa: E402

OLD = "main.SQUAD_FALLEN_RECALL"
checks = 0


def ok(condition, what):
    global checks
    checks += 1
    if not condition:
        raise AssertionError(what)


def load(saved):
    """load_rates on a rates.json holding exactly saved; returns (loaded rates, folder)."""
    here = tempfile.mkdtemp(prefix="cdtimer-")
    with open(core.rates_path(here), "w", encoding="utf-8") as f:
        json.dump(saved, f)
    return core.load_rates(here), here


# ---------------------------------------------------------------- the settings list
keys = [k for e in st.SETTINGS for k in e["keys"]]
ok(OLD not in keys and OLD not in st.covered_keys(), "the pages no longer show Call fallen mates anytime")
entry = next(e for e in st.SETTINGS if e["key"] == "squad_call_cooldown")
ok(entry["label"] == "Call/death timer (min)" and entry["lo"] == 0 and entry["hi"] == 30, "the timer is called Call/death timer, 0-30")
# (2026-12-19, the owner) travel time: a call is never refused, nobody arrives in a fight, towns bring those on their way
for words in ("Travel time", "fell", "Raise", "fight", "bot player", "never refused", "No travel time in towns",
              "on their way arrive when you enter one", "walks over", "0 = no delay", "Iron, Steel, Silver and permadeath Randomized",
              "2 minutes", "in towns too"):
    ok(words in entry["tip"], "the tip says: " + words)
# (2026-12-20, the owner) "Call back after a fall" retired: calling a fallen member sends it on its way at once, for everyone
for words in ("Calling a fallen one sends it on its way at once", "do not call it, it waits for a Raise first", "holds a Raise",
              "a fallen one you call is back right away, or once the fight is over", "battlefield or an instance"):
    ok(words in entry["tip"], "the tip says: " + words)
ok("Call back after a fall" not in [e["label"] for e in st.SETTINGS] and "squad_perk_callBack" not in keys,
   "the perk Call back after a fall is gone from the pages")
ok(all(ord(c) < 128 for c in entry["tip"] + entry["label"]), "label and tip are plain ASCII")
ok(OLD not in [f[0] for f in core.RATE_FIELDS] and OLD not in core.RATE_DEFAULTS, "the launcher no longer writes the key")
ok(core.FALLEN_RECALL_MERGED in st.INTERNAL and core.FALLEN_RECALL_MERGED in core.PROFILE_SKIP,
   "the migration's record is internal and never shared in a profile")
ok(st.missing_keys(dict(core.RATE_DEFAULTS)) == [], "every default key still has a place on the pages")
calling = [keys for (_t, _d, groups) in crystal.RULES for (name, keys, *_n) in groups if name == "Calling"]
ok(calling == [["squad_call_cooldown"]], "the Calling section keeps the timer without the old Trust Raise switch")
for name in ("Era+", "Era Classic", "Easy mode"):
    try:
        preset = presets.preset(name)
    except Exception:
        continue
    ok(OLD not in preset, "preset %s has no Call fallen mates anytime" % name)
for build in (presets.ERA_PLUS,):
    ok(OLD not in build, "Era+ build has no Call fallen mates anytime")
for mode, extras in hardcore.SESSION_EXTRAS.items():
    ok(OLD not in extras, "SESSION_EXTRAS %s: no Call fallen mates anytime" % (mode,))
for mode in list(hardcore.MODES):
    rates = hardcore.session_rates(KIT, dict(core.RATE_DEFAULTS), mode)
    ok(OLD not in rates and 0 <= int(rates["squad_call_cooldown"]) <= 30, "a PLAY HARDCORE session (mode %s) loads" % (mode,))
iron = hardcore.session_rates(KIT, dict(core.RATE_DEFAULTS, squad_call_cooldown=0), 1)
ok(iron["squad_call_cooldown"] == hardcore.profiles(KIT)[1].get("squad_call_cooldown", 0), "Iron keeps its profile's timer")

# ---------------------------------------------------------------- Q8: the comfort on -> timer 0, once
fresh = dict(core.RATE_DEFAULTS)
ok(fresh["squad_call_cooldown"] == presets.ERA_PLUS["squad_call_cooldown"] and fresh[core.FALLEN_RECALL_MERGED] is True,
   "a new install: Era+'s timer, nothing to move")

before = {"squad_call_cooldown": 5, OLD: 1, "defaults_version": 6}
rates, here = load(before)
try:
    ok(rates["squad_call_cooldown"] == 0, "the comfort was on: the timer becomes 0")
    ok(OLD not in rates and rates[core.FALLEN_RECALL_MERGED] is True, "the old key is dropped and the move is recorded")
    core.save_rates(here, rates)
    with open(core.rates_path(here), encoding="utf-8") as f:
        saved = json.load(f)
    ok(saved.get(core.FALLEN_RECALL_MERGED) is True and OLD not in saved and saved["squad_call_cooldown"] == 0,
       "rates.json records it, without the old key")
    rates["squad_call_cooldown"] = 7          # the player sets a timer afterwards
    core.save_rates(here, rates)
    ok(core.load_rates(here)["squad_call_cooldown"] == 7, "it never runs again: a timer set later stays")
    with open(core.rates_path(here), "w", encoding="utf-8") as f:
        json.dump(dict(saved, **{OLD: 1, "squad_call_cooldown": 4}), f)    # a stray old key in a recorded file
    ok(core.load_rates(here)["squad_call_cooldown"] == 4, "a recorded file is never moved again, even with the old key")
finally:
    shutil.rmtree(here, ignore_errors=True)

for value, moved in ((0, False), (None, False), ("1", True), (1.0, True), (True, True), ("on", False),
                     ("1e999", False), (float("inf"), False), (float("nan"), False), ([1], False), ({}, False)):
    saved = {"squad_call_cooldown": 5}
    if value is not None:
        saved[OLD] = value
    rates, here = load(saved)
    shutil.rmtree(here, ignore_errors=True)
    ok(rates["squad_call_cooldown"] == (0 if moved else 5), "comfort %r: timer %s" % (value, "0" if moved else "kept"))
rates, here = load({OLD: 1})
shutil.rmtree(here, ignore_errors=True)
ok(rates["squad_call_cooldown"] == 0, "comfort on with no saved timer (the default 5): 0")

# a saved build (RULES > My builds) from before the change
text = "# old build\n" + json.dumps({"name": "Mine", "rates": {"squad_call_cooldown": 6, OLD: 1}})
name, rates = core.parse_profile(text)
ok(rates.get("squad_call_cooldown") == 0 and OLD not in rates, "an old build with the comfort on loads with the timer at 0")
name, rates = core.parse_profile(json.dumps({"name": "Mine", "rates": {"squad_call_cooldown": 6, OLD: 0}}))
ok(rates.get("squad_call_cooldown") == 6, "an old build with the comfort off keeps its timer")
name, rates = core.parse_profile('{"name": "Odd", "rates": {"squad_call_cooldown": 6, "%s": 1e999}}' % OLD)
ok(rates.get("squad_call_cooldown") == 6, "an odd comfort value (1e999) does not crash a build's import")
ok(core.FALLEN_RECALL_MERGED not in core.profile_text("x", dict(core.RATE_DEFAULTS)), "a shared build carries no record")
ok(OLD not in core.apply_preset(dict(core.RATE_DEFAULTS), "Era+") and
   core.apply_preset(dict(core.RATE_DEFAULTS), "Era+")[core.FALLEN_RECALL_MERGED] is True, "a preset keeps the record")

# ---------------------------------------------------------------- what reaches the server
server = tempfile.mkdtemp(prefix="cdtimer-server-")
try:
    settings = os.path.join(server, "settings")
    os.makedirs(os.path.join(settings, "default"))
    os.makedirs(os.path.join(settings, ".launcher-base"))
    default = "xi.settings.main =\n{\n    SQUAD_FALLEN_RECALL = 0,\n    SQUAD_FALLEN_WAIT_MIN = 2,\n    SERVER_NAME = 'Nameless',\n}\n"
    with open(os.path.join(settings, "default", "main.lua"), "w", encoding="utf-8", newline="\n") as f:
        f.write(default)
    # the old launcher wrote the comfort on (live file and its base agree: not a hand edit)
    old = core.RATES_MARKER + "main.lua\n" + default.replace("SQUAD_FALLEN_RECALL = 0", "SQUAD_FALLEN_RECALL = 1")
    for path in (os.path.join(settings, "main.lua"), os.path.join(settings, ".launcher-base", "main.lua")):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(old)
    rates, here = load({"squad_call_cooldown": 5, OLD: 1})
    shutil.rmtree(here, ignore_errors=True)
    core.apply_rates(server, rates)
    with open(os.path.join(settings, "main.lua"), encoding="utf-8") as f:
        live = f.read()
    ok(re.search(r"(?m)^\s*SQUAD_FALLEN_RECALL = 0,", live) and re.search(r"(?m)^\s*SQUAD_FALLEN_WAIT_MIN = 2,", live),
       "main.lua goes back to the server's defaults (no stale comfort)")
    core.write_crowds_config(server, rates)
    with open(os.path.join(server, "modules", "custom", "lua", "squad_config.lua"), encoding="utf-8") as f:
        ok("call_cooldown_min = 0," in f.read(), "squad_config.lua: call_cooldown_min = 0, the same key as before")
    core.write_crowds_config(server, dict(core.RATE_DEFAULTS, squad_call_cooldown=5))
    with open(os.path.join(server, "modules", "custom", "lua", "squad_config.lua"), encoding="utf-8") as f:
        ok("call_cooldown_min = 5," in f.read(), "squad_config.lua is written as before")
finally:
    shutil.rmtree(server, ignore_errors=True)

print(f"test_call_death_timer: {checks} checks passed")
