"""The three era magic switches (2027-01-02): RULES > Combat > Era settings > "Era Elemental Magic Damage"
(main.ERA_ELEMENTAL_MAGIC_DAMAGE), "Era Mob Magic Evasion" (main.ERA_MOB_MAGIC_EVASION) and "Era Day and Weather Cap"
(main.ERA_DAY_WEATHER_CAP). All are on by default, for a new install and for one whose rates.json never saved them, on
in Era+, Era Classic and Easy mode, and on in every mode session (Iron, Steel, Silver, Randomized, Era, Era+) whatever
your own rules say. A saved choice counts for a regular PLAY. Each goes into settings/main.lua as 1 / 0; an older server
without the keys gets no line and no message.
No screen needed. Run:  python dev\\launcher-tests\\test_era_magic_switches.py"""
import itertools
import json
import os
import shutil
import sys
import tempfile

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_core as core          # noqa: E402
import launcher_crystal as crystal    # noqa: E402
import launcher_hardcore as hardcore  # noqa: E402
import launcher_presets as presets    # noqa: E402
import launcher_settings as settings  # noqa: E402

DAMAGE, EVASION, CAP = "main.ERA_ELEMENTAL_MAGIC_DAMAGE", "main.ERA_MOB_MAGIC_EVASION", "main.ERA_DAY_WEATHER_CAP"
KEYS = (DAMAGE, EVASION, CAP)
LABELS = {DAMAGE: "Era Elemental Magic Damage", EVASION: "Era Mob Magic Evasion", CAP: "Era Day and Weather Cap"}
SECTION = "Era settings"
count = 0


def check(condition, what):
    global count
    assert condition, what
    count += 1


def loaded(saved):
    """What load_rates makes of a rates.json with these values (None = no file at all)."""
    here = tempfile.mkdtemp()
    try:
        if saved is not None:
            with open(core.rates_path(here), "w", encoding="utf-8") as f:
                json.dump(saved, f)
        return core.load_rates(here)
    finally:
        shutil.rmtree(here, ignore_errors=True)


def saved_build(name, **changes):
    """A rates.json as an install holds it after picking a preset, without the keys (they are new), plus any changes."""
    saved = core.apply_preset(dict(core.RATE_DEFAULTS), name)
    for key in KEYS:
        saved.pop(key)
    saved.update(changes)
    return saved


def others_on(rates, key):
    return all(rates[other] == 1 for other in KEYS if other != key)


# --- the fields, the defaults and the presets --------------------------------------------------------------------
check("main.ERA_BLACK_MAGIC_DAMAGE" not in core.RATE_DEFAULTS, "the first switch has one name only")
for key in KEYS:
    field = next(f for f in core.RATE_FIELDS if f[0] == key)
    check(field[1:3] == ("main.lua", key.split(".")[1]), f"{key}: written to settings/main.lua under its own name")
    check(field[4:] == (1, 0, 1, "int"), f"{key}: a 1 / 0 switch, on by default")
    check(core.RATE_DEFAULTS[key] == 1, f"{key}: on by default")
    check(key not in core.PLAYER_HIDDEN_RATES, f"{key}: players may change it")
    check(key not in core.V4_DEFAULTS, f"{key}: an install from before Era+ gets it on too")
    check(key.split(".")[1] in core.MAIN_OPTIONAL_KEYS, f"{key}: an older server may not have it")
    check(key not in core.PROFILE_SKIP, f"{key}: saved in a shared build")
    for name, build in presets.PRESETS.items():
        check(build[key] == 1, f"{key}: on in {name}")
        check(core.apply_preset({key: 0}, name)[key] == 1, f"{key}: picking {name} turns it on")

# --- what an install gets ------------------------------------------------------------------------------------------
for key in KEYS:
    check(loaded(None)[key] == 1, f"{key}: a new install: on")
    check(loaded({"defaults_version": 6})[key] == 1, f"{key}: an install that never saved the key: on")
    check(loaded({"defaults_version": 1})[key] == 1, f"{key}: the oldest installs: on")
    for name in presets.NAMES:
        check(loaded(saved_build(name))[key] == 1, f"{key}: a saved {name} install without the key: on")
        got = loaded(saved_build(name, **{key: 0}))
        check(got[key] == 0 and others_on(got, key), f"{key}: a {name} player who turned it off keeps it off, the others stay on")
    name, build = core.parse_profile(core.profile_text("mine", dict(core.RATE_DEFAULTS, **{key: 0})))
    check(build[key] == 0 and others_on(build, key), f"{key}: a saved build keeps the choice")

# --- the mode sessions: on, whatever your own rules say --------------------------------------------------------------
mine_off = dict(core.RATE_DEFAULTS, **{key: 0 for key in KEYS})
for mode, second, label in ((1, False, "Iron"), (2, False, "Steel"), (3, False, "Silver"), (4, False, "Randomized"),
                            (4, True, "Randomized permadeath"), (hardcore.ERA, False, "Era"), (hardcore.ERA, True, "Era+")):
    session = hardcore.session_rates(KIT, mine_off, mode, second)
    for key in KEYS:
        check(session[key] == 1, f"{label}: {key} on, whatever your own rules say")
for key in KEYS:
    check(hardcore.SESSION_EXTRAS["all"][key] == 1, f"{key}: decided for every mode")
    check(hardcore.session_rates(KIT, mine_off, 0)[key] == 0, f"{key}: a regular PLAY keeps your own choice")

# --- the Rules page: Combat > Era settings -----------------------------------------------------------------------------
by_key = {e["key"]: e for e in settings.SETTINGS}
for key in KEYS:
    entry, label = by_key[key], LABELS[key]
    check((entry["page"], entry["section"], entry["kind"], entry["label"]) == ("rules", SECTION, settings.FLAG, label),
          f"RULES > {SECTION} > {label}, a switch")
    check(not entry["dev"], f"{label}: shown to players")
    check(all(ord(c) < 128 for c in entry["label"] + entry["tip"]), f"{label}: label and help are plain ASCII")
    check("(out of era)" in entry["tip"] and "Off: " in entry["tip"], f"{label}: the help says what Off is")
tip = by_key[DAMAGE]["tip"]
check("pre-2013 damage formula" in tip and "players, bots and squadmates" in tip and "about 10-25% less" in tip
      and "about 35% less" in tip and tip.endswith("Off: the modern retail formula (out of era)."),
      "Era Elemental Magic Damage: the help says what it changes, by how much, and what Off is")
tip = by_key[EVASION]["tip"]
check("mob skill curve (rank C)" in tip and "instead of the player skill table" in tip and "level 61 and above" in tip
      and "no definitive era source has been found and it is likely only partly accurate" in tip
      and tip.endswith("Off: modern retail behaviour (out of era)."),
      "Era Mob Magic Evasion: the help says what it changes, how sure it is, and what Off is")
tip = by_key[CAP]["tip"]
check("capped at +35% instead of +40%" in tip and "One era in-game measurement gave +35%" in tip
      and "several era sources say +30%" in tip and "Only reduces the double weather + day bonus" in tip
      and tip.endswith("Off: the modern retail cap (out of era)."),
      "Era Day and Weather Cap: the help says the two caps, what the sources say, when it matters, and what Off is")
check(SECTION not in settings.SECTION_NOTES, "the section has no note of its own: each switch says what it does")
column = next(col for col in settings.LAYOUT["rules"] if SECTION in col)
check(column.index(SECTION) == column.index("Damage") + 1, "the classic layout: Era settings comes after Damage")
check([e["key"] for e in settings.section_entries("rules", SECTION, player=True)] == list(KEYS),
      "the section holds the three switches in order, for players too")
check(settings.missing_keys(dict(core.RATE_DEFAULTS)) == [], "every default key still has a place on the pages")
combat = next(groups for name, _blurb, groups in crystal.RULES if name == "Combat")
titles = [group[0] for group in combat]
check(titles.index(SECTION) == titles.index("Damage") + 1, "Combat: Era settings comes after Damage")
check([list(group[1:]) for group in combat if group[0] == SECTION] == [[list(KEYS)]],
      "Combat > Era settings: the three switches in order, and no note")
placed = [key for _n, _b, groups in crystal.RULES for g in groups if g != "@presets" for key in g[1]]
check(all(placed.count(key) == 1 for key in KEYS), "each switch is placed once on the crystal Rules page")
for name in presets.NAMES:
    rates = core.apply_preset(dict(core.RATE_DEFAULTS), name)
    for player in (False, True):
        mine = core.lock_player_rates(rates) if player else rates
        check(settings.preset_now(core, mine, presets.NAMES, player) == name, f"{name} is still shown as the preset in use")
        for key in KEYS:
            check(settings.preset_now(core, dict(mine, **{key: 0}), presets.NAMES, player) is None,
                  f"{name} with {LABELS[key]} off is your own rules")

# --- written to the server's settings ------------------------------------------------------------------------------------
LINES = {DAMAGE: "    ERA_ELEMENTAL_MAGIC_DAMAGE   = %d,     -- era nukes\n",
         EVASION: "    ERA_MOB_MAGIC_EVASION        = %d,     -- era magic evasion\n",
         CAP: "    ERA_DAY_WEATHER_CAP          = %d,     -- era day and weather cap\n"}
HEAD = "xi = xi or {}\nxi.settings = xi.settings or {}\nxi.settings.main = {\n"
MAIN = HEAD + "    DARK_POWER                   = 1.000, -- dark magic\n" + "".join(LINES[key] % 1 for key in KEYS) + "}\n"
MAIN_OFF = HEAD + "".join(LINES[key] % 0 for key in KEYS) + "}\n"
MAIN_OLD = HEAD + "    DARK_POWER                   = 1.000,\n}\n"


def write_server(main_text):
    root = tempfile.mkdtemp(prefix="eramagic-")
    default = os.path.join(root, "settings", "default")
    os.makedirs(default)
    for name, text in (("main.lua", main_text), ("login.lua", "xi.settings.login = {\n}\n"),
                       ("map.lua", "xi.settings.map = {\n}\n")):
        with open(os.path.join(default, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return root


def main_after(main_text, rates):
    """settings/main.lua after a PLAY with these rates, and the launcher's messages about the keys."""
    root = write_server(main_text)
    try:
        messages = [m for m in core.apply_rates(root, rates) if "ERA_" in m]
        with open(os.path.join(root, "settings", "main.lua"), encoding="utf-8") as f:
            return f.read(), messages
    finally:
        shutil.rmtree(root, ignore_errors=True)


for values in itertools.product((1, 0), repeat=len(KEYS)):
    chosen = dict(zip(KEYS, values))
    text, messages = main_after(MAIN, dict(core.RATE_DEFAULTS, **chosen))
    for key, value in chosen.items():
        check(LINES[key] % value in text, f"settings/main.lua gets {key.split('.')[1]} = {value} with {values}, comment kept")
    check("    DARK_POWER                   = 1.0, -- dark magic\n" in text, "the line above is left as the launcher writes it")
    check(messages == [], f"no message about the keys ({messages})")

# a rates.json from before the switches (through load_rates), on a server whose own defaults say 0: every line says 1
text, messages = main_after(MAIN_OFF, loaded({"defaults_version": 6}))
check(all(LINES[key] % 1 in text for key in KEYS), "an install that never saved the keys: the server is told on, three times")

# an older server has none of the keys: nothing is added to its file, and nothing is said about it
text, messages = main_after(MAIN_OLD, dict(core.RATE_DEFAULTS))
check("ERA_" not in text, "an older server's settings are not given the keys")
check(messages == [], f"an older server: no message about the keys ({messages})")

print("era magic switches: %d checks passed" % count)
