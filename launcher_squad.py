"""Database layer for the launcher's Squad tab (no GUI code here, so it can be tested on its own).

Works with any DB-API connection that uses '?' placeholders (the `mariadb` package, or sqlite3 in tests).
"""

import json
import os
import re

RACES = ["Hume M", "Hume F", "Elvaan M", "Elvaan F", "Tarutaru M", "Tarutaru F", "Mithra", "Galka"]  # ids 1-8
class _JobNames(list):
    """The job names by id - 1. (2026-12-28) A mate can stand on an optional job (19-22) while this list holds 18 names:
    the switch was turned on, or off again, after the launcher started. Asking for that job's name then answers with the
    name instead of failing (the Squad tab showed an error and no mates); the list's length, and so every grid and
    picker built from it, stays as it is."""

    def __getitem__(self, index):
        if isinstance(index, int) and len(self) <= index < 18 + len(OPTIONAL_NAMES):
            return OPTIONAL_NAMES[index - 18]
        return list.__getitem__(self, index)


OPTIONAL_NAMES = ["DNC", "SCH", "GEO", "RUN"]
JOBS = _JobNames(["WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN",
                  "BLU", "COR", "PUP"])  # ids 1-18 (16-18: the Aht Urhgan jobs, squad.lua v1.17)


# (2026-12-26, the owner: "so that it only shows with a switch") The optional jobs: Dancer 19 and Scholar 20 with RULES >
# Content & quests > "Scholar and Dancer", Geomancer 21 and Rune Fencer 22 with "Geomancer and Rune Fencer". Read once,
# when the launcher starts (the pages are built from JOBS): a switch changed in the launcher shows here from its next
# start. A job's place in JOBS is its number, so with either switch on all four names are there; OPEN_OPTIONAL says
# which of them this world really has, and only those can be chosen.
OPTIONAL_JOBS = (("main.ENABLE_SCH_DNC", (19, 20)), ("main.ENABLE_GEO_RUN", (21, 22)))
OPEN_OPTIONAL = set()


def use_rates(rates):
    """Opens the optional jobs the saved rules have switched on (a dict as in rates.json)."""
    OPEN_OPTIONAL.clear()
    for key, jobs in OPTIONAL_JOBS:
        try:
            on = int(float((rates or {}).get(key, 0) or 0)) != 0
        except (TypeError, ValueError):
            on = False
        if on:
            OPEN_OPTIONAL.update(jobs)
    JOBS[18:] = OPTIONAL_NAMES if OPEN_OPTIONAL else []


def _read_optional_jobs():
    try:
        import launcher_core as core
        use_rates(core.load_rates(os.path.dirname(os.path.abspath(__file__))))
    except Exception:
        use_rates({})


_read_optional_jobs()
MAX_SLOTS = 36  # squad mates a character can keep (2027-01-01: 36; 2026-12-11, Squadmates V2: 18, room for every recruit; 2026-11-29: 9, was 7; 2026-11-26: 7, was 6); the same number as MAX_SLOTS in the server's squad.lua
MAX_LEVEL = 75

# Bot players are real characters too, on accounts reserved from this id up
# (see crowds/bots/bots.cpp, BotAccBase). The Squad tab only lists humans.
BOT_ACCOUNT_BASE = 21000000

# A mate's role and mode (see squad.lua, "Roles and modes"). They are kept on the player as the variable SQUAD_AI_<mate id> = role * 10 + mode,
# the same number the server's !squad role / !squad mode commands write. Change them here with the game closed (the server keeps player
# variables in memory while someone is logged in), or in the game with the commands or the Squad panel.
ROLES = ["auto", "tank", "damage", "healer", "support"]
MODES = ["balanced", "aggressive", "conserve"]

# (role clarity) what each role and mode really does, from the server's squad.lua behaviorFilter / ROLE_KEEPS /
# EMERGENCY_HP (tank 40, damage 30) and MODE_HEAL_SHIFT (+15 / -15, kept between 15 and 90). The same words as the
# in-game Squad menu and Squad panel. Text only: the server decides.
ROLE_HELP = {
    "tank": "Provoke, Sentinel, debuffs, own buffs; cures only below 40% HP, no status removal, no buffs on others; no nukes",
    "damage": "attacks, nukes, debuffs, own buffs; cures only below 30% HP, no status removal, no buffs on others",
    "healer": "cures, status removal, party buffs; no debuffs, nukes or job abilities",
    "support": "party buffs, debuffs, status removal, cures; no nukes or job abilities",
    "auto": "the job's default rules, nothing filtered",
}
MODE_HELP = {
    "aggressive": "cures 15% HP earlier (also on top of a Tank or Damage limit); holds no MP back",
    "conserve": "cures 15% HP later and keeps 40% MP before buffs, debuffs, nukes and status removal",
}
# (2026-12-08) The server no longer reads a role or mode (ROLES, MODES, ROLE_HELP and MODE_HELP above, get_behavior and
# set_behavior below are kept for stored values and older tools): what a mate does in a fight is its Gambits Rule Set.
# This is the whole text of the Squad tab's Behavior page now.
BEHAVIOR_TEXT = ("What a mate does in a fight is its Rule Set in Gambits: type /gambits in the game. A mate with no Rule "
                 "Set of its own runs the Stock set of its job, which opens in the Gambits window so you can change it.\n\n"
                 "Party roles (who counts as Tank, Melee, Mage, Ranged or Healer for a rule's target) are at the top of "
                 "the Gambits window.\n\n"
                 "Where a mate stands (Range, Position), whether it uses its normal attacks, resting and the camp are in "
                 "the Squads menu in the game.\n\n"
                 "The Role and Mode that used to be here, and the job rules editor, are gone: the game no longer uses them.")

# WAR MNK WHM BLM RDM THF are available from the start; the other jobs are "advanced" and must be unlocked
# on the character first (the game keeps that as a bit per job id in char_jobs.unlocked).
STARTER_JOBS = {1, 2, 3, 4, 5, 6}

# ----- greetings -----
# The lines a mate says when called, when they level up, when they fall and on a weaponskill. The launcher edits
# them here and writes them for the server as Lua; the server reads that file when it starts.
GREETING_EVENTS = ("spawn", "levelup", "death", "weaponskill")
GREETING_LABELS = {"spawn": "When called", "levelup": "Level up", "death": "Knocked out", "weaponskill": "Weaponskill"}
GREETING_HELP = ("One line per greeting; one is picked at random. {master}, {zone} and {job} are filled in when the "
                 "mate speaks. Leave a box empty to use the mate's built-in voice lines for that moment.")
GREETINGS_MARKER = "-- Written by the XI: Forever Offline launcher (Squad tab > Greetings). It is rewritten when you save there."


def load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def clean_greeting_lines(lines, limit=12):
    """One line per entry, no newlines, no blanks, and short enough for party chat."""
    out = []
    for line in lines or []:
        text = str(line).replace("\r", " ").replace("\n", " ").strip()
        if text:
            out.append(text[:160])
    return out[:limit]


def greeting_data(default_path, user_path):
    """Every mate's effective lines: the user's entries where given (even an empty list), else the built-in ones."""
    defaults = load_json(default_path)
    user = load_json(user_path)
    data = {}
    for name in sorted(set(defaults) | set(user)):
        built_in = defaults.get(name) if isinstance(defaults.get(name), dict) else {}
        edited = user.get(name) if isinstance(user.get(name), dict) else {}
        row = {}
        for event in GREETING_EVENTS:
            lines = edited[event] if event in edited else built_in.get(event)
            row[event] = clean_greeting_lines(lines)
        data[name] = row
    return data


def _write_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def save_greetings(user_path, name, lines_by_event):
    """Stores one mate's greetings as the user's own. A missing event keeps the built-in lines."""
    user = load_json(user_path)
    row = user.get(name) if isinstance(user.get(name), dict) else {}
    for event in GREETING_EVENTS:
        row[event] = clean_greeting_lines(lines_by_event.get(event))
    user[name] = row
    _write_json(user_path, user)
    return user


def clear_greetings(user_path, name):
    """Drops the user's lines for one mate, so the built-in ones are used again."""
    user = load_json(user_path)
    if name in user:
        del user[name]
        _write_json(user_path, user)
    return user


def rename_greetings(user_path, old, new):
    """Keeps a mate's own lines when the launcher renames them."""
    user = load_json(user_path)
    if old in user and new not in user:
        user[new] = user.pop(old)
        _write_json(user_path, user)
    return user


def write_greetings_lua(lua_path, data):
    """Writes the server's data file. Mates or moments with no lines are left out, so the voice lines are used."""
    import launcher_rules as lr
    clean = {}
    for name, row in data.items():
        events = {}
        for event in GREETING_EVENTS:
            lines = clean_greeting_lines((row or {}).get(event))
            if lines:
                events[event] = lines
        if events:
            clean[name] = events
    lr.write_lua(lua_path, clean, GREETINGS_MARKER)
    return clean


# (slot index, label) in a friendly display order
EQUIP_SLOTS = [
    (0, "Main"), (1, "Sub"), (2, "Range"), (3, "Ammo"),
    (4, "Head"), (9, "Neck"), (11, "Ear 1"), (12, "Ear 2"),
    (5, "Body"), (6, "Hands"), (13, "Ring 1"), (14, "Ring 2"),
    (15, "Back"), (10, "Waist"), (7, "Legs"), (8, "Feet"),
]


def _mariadb():
    # (2026-12-05, Rebirthofsword: "module 'mariadb' has no attribute 'connect'") the kit folder is on sys.path and
    # holds the MariaDB server in a folder named "mariadb"; when that folder is found first it is taken as an empty
    # namespace package. Drop it and import the real driver with the kit folder out of the way.
    import importlib
    import sys
    mod = sys.modules.get("mariadb")
    if mod is None:
        import mariadb as mod  # installed with the server's Python requirements
    if hasattr(mod, "connect"):
        return mod
    sys.modules.pop("mariadb", None)
    kit = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
    saved = sys.path[:]
    sys.path[:] = [p for p in saved if os.path.normcase(os.path.abspath(p or os.getcwd())) != kit]
    try:
        importlib.invalidate_caches()
        mod = importlib.import_module("mariadb")
    except ImportError:
        mod = None
    finally:
        sys.path[:] = saved
    if mod is None or not hasattr(mod, "connect"):
        raise RuntimeError("The MariaDB driver for Python is missing from the launcher. Reinstall the launcher "
                           "(download the latest kit) and try again.")
    return mod


def connect(cfg):
    mariadb = _mariadb()

    return mariadb.connect(
        host=cfg.get("db_host", "127.0.0.1"),
        port=int(cfg.get("db_port", 3306)),
        user=cfg["db_user"],
        password=cfg["db_pass"],
        database=cfg["db_name"],
        # The launcher keeps this connection open. Without autocommit, a plain
        # SELECT leaves a transaction open that holds a lock on the tables it read,
        # and database updates (like re-creating triggers) wait on it forever.
        autocommit=True,
    )


def _all(conn, sql, params=()):
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        cur.close()


def _run(conn, sql, params=()):
    cur = conn.cursor()
    cur.execute(sql, params)
    conn.commit()
    cur.close()


def pretty(item_name):
    return item_name.replace("_", " ").title() if item_name else ""


def list_characters(conn):
    """Only human characters; bot players are chars on reserved accounts too."""
    rows = _all(
        conn,
        "SELECT charid, charname FROM chars "
        "WHERE accid > 0 AND accid < ? ORDER BY charname",
        (BOT_ACCOUNT_BASE,),
    )
    try:        # co-op: a friend's character visiting this world is not one of yours (launcher_passport.py)
        guests = {int(r[0]) for r in _all(conn, "SELECT charid FROM coop_guest WHERE state <> 'gone'")}
    except Exception:       # (this database has never been used for co-op)
        guests = set()
    try:        # ...and one of yours that is away in a friend's world took its squad along: nothing to edit until it is home
        away = {int(r[0]) for r in _all(conn, "SELECT charid FROM coop_away WHERE state = 'away'")}
    except Exception:
        away = set()
    return [(int(r[0]), r[1]) for r in rows if int(r[0]) not in guests and int(r[0]) not in away]


def owner_has_support_jobs(conn, charid):
    """True when this character has support jobs (the quest done, or main level 18): squad.lua levelsFor then gives
    every mate its sub job from level 1 (FalconX51, 2026-11-22: the launcher only showed the sub from level 18)."""
    try:
        rows = _all(conn, "SELECT unlocked FROM char_jobs WHERE charid = ?", (charid,))
        if rows and int(rows[0][0] or 0) & 1:
            return True
        return char_level(conn, charid) >= SUB_UNLOCK_LEVEL
    except Exception:
        return False


def merit_body_id(conn, charid, mate_id):
    """The merit sheet uses the body's character id, not the squad card's id or its display name."""
    if conn is None or not mate_id:
        return None
    try:
        cur = conn.cursor()
        try:
            cur.execute("SELECT body_charid FROM squad_body WHERE owner_charid = ? AND mate_id = ? AND set_aside = 0",
                        (charid, mate_id))
            rows = cur.fetchall()
        finally:
            cur.close()
    except Exception:  # older worlds have no squad_body table
        return None
    return int(rows[0][0]) if len(rows) == 1 else None


def merit_set_aside(conn, charid):
    """Bodies retired before this window opened may still have merit sheets."""
    if conn is None:
        return set()
    try:
        rows = _all(conn, "SELECT body_charid FROM squad_body WHERE owner_charid = ? AND set_aside = 1",
                    (charid,))
        return {int(body) for body, in rows}
    except Exception:  # Older worlds can lack squad_body. Keep their recruit sheets.
        return set()


def merit_slots(conn, charid):
    """Match active, unambiguous merit sheets to this owner's squad slots."""
    if conn is None:
        return {}
    try:
        rows = _all(conn, "SELECT MIN(b.body_charid), m.slot FROM squad_body b "
                    "JOIN squad_mate m ON m.id = b.mate_id AND m.charid = b.owner_charid "
                    "WHERE b.owner_charid = ? AND b.set_aside = 0 "
                    "GROUP BY b.mate_id, m.slot HAVING COUNT(*) = 1", (charid,))
        return {int(body): int(slot) for body, slot in rows}
    except Exception:  # Older worlds can lack squad_body. Keep sheet order.
        return {}


def get_squad(conn, charid):
    mates = {}
    for r in _all(conn, "SELECT id, slot, name, race, face, mjob, sjob FROM squad_mate WHERE charid = ? ORDER BY slot", (charid,)):
        mates[int(r[0])] = {"id": int(r[0]), "slot": int(r[1]), "name": r[2], "race": int(r[3]), "face": int(r[4]),
                            "mjob": int(r[5]), "sjob": int(r[6]), "jobs": {}, "equip": {}}
    if not mates:
        return []
    owner_sub = owner_has_support_jobs(conn, charid)
    for mate in mates.values():
        mate["owner_sub"] = owner_sub
    for r in _all(conn, "SELECT squad_id, job, level, exp FROM squad_job WHERE squad_id IN (SELECT id FROM squad_mate WHERE charid = ?)", (charid,)):
        if int(r[0]) in mates:
            mates[int(r[0])]["jobs"][int(r[1])] = (int(r[2]), int(r[3]))
    for r in _all(conn, "SELECT e.squad_id, e.job, e.slot, e.itemid, i.name FROM squad_equip e "
                        "LEFT JOIN item_equipment i ON i.itemId = e.itemid "
                        "WHERE e.squad_id IN (SELECT id FROM squad_mate WHERE charid = ?)", (charid,)):
        if int(r[0]) in mates:
            mates[int(r[0])]["equip"].setdefault(int(r[1]), {})[int(r[2])] = (int(r[3]), r[4])
    return sorted(mates.values(), key=lambda m: m["slot"])


def job_level(mate, job):
    return mate["jobs"].get(job, (1, 0))[0]


# (2026-11-21, Bob Roberts) the server's map.SUBJOB_RATIO, as squad.lua uses it: 0 none, 1 half, 2 two thirds, 3 equal
SUBJOB_RATIO = 1


def read_subjob_ratio(server_dir):
    """Reads SUBJOB_RATIO from the server's settings/map.lua (1, half, if it can't be read)."""
    global SUBJOB_RATIO
    try:
        with open(os.path.join(server_dir, "settings", "map.lua"), encoding="utf-8", errors="replace") as f:
            m = re.search(r"^\s*SUBJOB_RATIO\s*=\s*(\d+)", f.read(), re.M)
        SUBJOB_RATIO = int(m.group(1)) if m else 1
    except (OSError, TypeError, ValueError):
        SUBJOB_RATIO = 1
    return SUBJOB_RATIO


SUB_UNLOCK_LEVEL = 18       # squad.lua SUB_UNLOCK_LEVEL


def effective_levels(mate):
    """Main level, sub job and sub level, using the same rules as the game side (squad.lua levelsFor)."""
    main = job_level(mate, mate["mjob"])
    sub, sub_level = 0, 0
    ratio = SUBJOB_RATIO
    cap = main if ratio == 3 else main * 2 // 3 if ratio == 2 else 0 if ratio == 0 else main // 2
    if ratio != 0 and cap < 1:
        cap = 1         # a level 1 main job has a level 1 support job
    # the sub works once the mate's main job, or any of its jobs, is 18, or once its owner has support jobs
    unlocked = (main >= SUB_UNLOCK_LEVEL or bool(mate.get("owner_sub"))
                or any(level >= SUB_UNLOCK_LEVEL for level, _exp in mate.get("jobs", {}).values()))
    if mate["sjob"] and mate["sjob"] != mate["mjob"] and unlocked and cap > 0:
        sub = mate["sjob"]
        sub_level = max(1, min(job_level(mate, sub), cap))
    return main, sub, sub_level


def describe(mate):
    main, sub, sub_level = effective_levels(mate)
    text = f"{mate['slot']}. {mate['name']}  {JOBS[mate['mjob'] - 1]}{main}"
    if sub:
        text += f"/{JOBS[sub - 1]}{sub_level}"
    return text


def unlocked_jobs(conn, charid):
    """Job ids (1-15) this character may use: the starter jobs plus any advanced job they have unlocked."""
    rows = _all(conn, "SELECT unlocked FROM char_jobs WHERE charid = ?", (charid,))
    mask = int(rows[0][0]) if rows else 0
    # (2026-12-26) and an optional job that is unlocked, while its switch is on
    return STARTER_JOBS | {j for j in range(7, 19) if (mask >> j) & 1} | {j for j in OPEN_OPTIONAL if (mask >> j) & 1}


def _require_unlocked(conn, charid, jobs, already=()):
    allowed = unlocked_jobs(conn, charid) | set(already)
    for job in jobs:
        if job and job not in allowed:
            raise ValueError(f"{JOBS[job - 1]} is an advanced job that has not been unlocked on this character yet.")


# (2026-12-17, the owner) a player never has two squadmates of the same name (as !squad new and !squad rename in the game)
def name_taken(conn, charid, name, besides=None):
    """The name of this character's squadmate that has `name`, whatever the case, or None. besides: a mate left out."""
    for mate_id, other in _all(conn, "SELECT id, name FROM squad_mate WHERE charid = ?", (charid,)):
        if str(other).casefold() == str(name).casefold() and (besides is None or int(mate_id) != int(besides)):
            return str(other)
    return None


def require_free_name(conn, charid, name, besides=None):
    other = name_taken(conn, charid, name, besides)
    if other is not None:
        raise ValueError(f"You already have a squadmate named {other}. Pick another name.")


NAME_LETTERS = ("a", "o", "e", "i", "u")     # (as the server's: squad_recruits.lua R.NAME_LETTERS)


def single_names(names):
    """A squad that comes from a file (a backup, a character file, a visit): the first mate of a name keeps it, a later one
    gets a letter at its end, so nobody is left out. A list as long as `names`."""
    taken, seen, out = {str(n).casefold() for n in names}, set(), []
    for name in names:
        if str(name).casefold() in seen:
            letters = [""] + list(NAME_LETTERS) + [chr(c) for c in range(ord("a"), ord("z") + 1)]
            name = next(form for form in (name[:15 - len(end)] + end for end in (a + b for a in letters for b in letters) if end)
                        if form.casefold() not in taken)
            taken.add(name.casefold())
        seen.add(str(name).casefold())
        out.append(name)
    return out


def create_mate(conn, charid, name, job, level):
    _require_unlocked(conn, charid, [job])
    require_free_name(conn, charid, name)
    taken = {int(r[0]) for r in _all(conn, "SELECT slot FROM squad_mate WHERE charid = ?", (charid,))}
    slot = next((s for s in range(1, MAX_SLOTS + 1) if s not in taken), None)
    if slot is None:
        raise ValueError(f"Your squad is full ({MAX_SLOTS}). Delete one first.")
    # (2026-12-15, Discord Mechachu) a new mate is of its player's nation, not always San d'Oria (0)
    try:
        row = _all(conn, "SELECT nation FROM chars WHERE charid = ?", (charid,))
        nation = int(row[0][0]) if row and row[0][0] is not None else 0
    except Exception:
        nation = 0
    _run(conn, "INSERT INTO squad_mate (charid, slot, name, race, face, nation, mjob, sjob, template) VALUES (?, ?, ?, 1, 0, ?, ?, 0, 0)",
         (charid, slot, name, nation, job))
    mate_id = int(_all(conn, "SELECT id FROM squad_mate WHERE charid = ? AND slot = ?", (charid, slot))[0][0])
    set_job_level(conn, mate_id, job, level, 0)
    return mate_id


NEW_MATE_MAX_LEVEL = 12      # same as squad.lua: a new mate may start at up to this level, never above the character


def char_level(conn, charid):
    rows = _all(conn, "SELECT mlvl FROM char_stats WHERE charid = ?", (charid,))
    return int(rows[0][0]) if rows and rows[0][0] is not None else 1


def new_mate_max_level(conn, charid):
    return max(1, min(NEW_MATE_MAX_LEVEL, char_level(conn, charid)))


def bag_stacks(conn, mate_id):
    """Squad bags (XITrove, 2026-12-03): how many stacks lie in a mate's own bag in this world (0 where the world has no
    bag table)."""
    if not _all(conn, "SELECT 1 FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = 'warehouse_squad_item'"):
        return 0
    return int(_all(conn, "SELECT COUNT(*) FROM warehouse_squad_item WHERE mate_id = ?", (mate_id,))[0][0])


def delete_mate(conn, mate_id):
    # (squad bags) the same rule as !squad delete in the game: a mate with anything in its bag is not deleted
    stacks = bag_stacks(conn, mate_id)
    if stacks:
        raise ValueError(f"This mate still has {stacks} stack{'' if stacks == 1 else 's'} in its bag. Take them out in the game first "
                         "(Squads menu -> Bag); then it can be deleted.")
    _run(conn, "DELETE FROM char_vars WHERE varname = ?", (look_var(mate_id),))
    for table in ("squad_equip", "squad_job"):
        _run(conn, f"DELETE FROM {table} WHERE squad_id = ?", (mate_id,))
    _run(conn, "DELETE FROM squad_mate WHERE id = ?", (mate_id,))


def rename_mate(conn, mate_id, name):
    row = _all(conn, "SELECT charid, name FROM squad_mate WHERE id = ?", (mate_id,))
    if row and str(row[0][1]).casefold() != str(name).casefold():      # (its own name, in another case too, is always fine)
        require_free_name(conn, int(row[0][0]), name, mate_id)
    _run(conn, "UPDATE squad_mate SET name = ? WHERE id = ?", (name, mate_id))


def look_var(mate_id):
    # the same character variable squad.lua sets on !squad look: a mate's look is picked once
    return f"SQUAD_LOOK_{int(mate_id)}"


def look_locked(conn, charid, mate_id):
    rows = _all(conn, "SELECT value FROM char_vars WHERE charid = ? AND varname = ?", (charid, look_var(mate_id)))
    return bool(rows) and int(rows[0][0]) == 1


def lock_look(conn, charid, mate_id):
    _run(conn, "REPLACE INTO char_vars (charid, varname, value) VALUES (?, ?, 1)", (charid, look_var(mate_id)))


def random_look(conn, charid, mate_id):
    """(2026-11-28, the user: Randomized characters' mates showed the wrong race and picture) a Randomized character
    with the random squad on ([HC]Mode 4, [HC]RSquad 1) calls each mate with the look Fate rolled for it
    ([HC]RSLook<id> = race * 1000 + face * 10 + size, hardcore.lua), not the squad_mate row. Returns (race, face), or
    None when the mate uses its own look (random squad off, or not rolled yet)."""
    # (2026-12-02, the user) a Randomized character always has the random squad: [HC]RSquad is no longer read
    rows = dict(_all(conn, "SELECT varname, value FROM char_vars WHERE charid = ? AND varname IN (?, ?)",
                     (charid, "[HC]Mode", f"[HC]RSLook{int(mate_id)}")))
    if int(rows.get("[HC]Mode", 0) or 0) != 4:
        return None
    look = int(rows.get(f"[HC]RSLook{int(mate_id)}", 0) or 0)
    race, face = look // 1000, (look // 10) % 100
    if not 1 <= race <= 8:
        return None
    return race, min(face, 15)


def sync_random_looks(conn, charid):
    """(2026-12-03, Hasuko: "it still says Hume M when I summon them"; the user: the same in the launcher) a Randomized
    character's mates were made with the row every new mate starts with (a Hume male) and their real look was kept
    apart ([HC]RSLook<id>). Whatever read the row (personality sheets, character pages, the race rule on gear) saw a
    Hume male. This writes each rolled look to its mate's row; the server does the same at log in (hardcore.lua
    H.randomSquadKeepLooks). Mates not rolled yet, and characters that are not Randomized, are left alone. Returns
    how many rows it changed."""
    changed = 0
    for mate_id, race, face in _all(conn, "SELECT id, race, face FROM squad_mate WHERE charid = ?", (charid,)):
        look = random_look(conn, charid, mate_id)
        if look and (int(race or 0), int(face or 0)) != look:
            set_look(conn, int(mate_id), look[0], look[1])
            changed += 1
    return changed


def random_jobs(conn, charid, mate_id):
    """(2026-11-28, Hasuko, Billy: hard to tell which jobs a randomized mate got) the jobs Fate rolled for a mate of a
    Randomized character with the random squad on ([HC]RSJobs<id>, a bit per job, hardcore.lua). Returns the job
    numbers (1 = WAR), or None when the random squad is off or the mate has not been rolled yet."""
    rows = dict(_all(conn, "SELECT varname, value FROM char_vars WHERE charid = ? AND varname IN (?, ?)",
                     (charid, "[HC]Mode", f"[HC]RSJobs{int(mate_id)}")))
    if int(rows.get("[HC]Mode", 0) or 0) != 4:
        return None
    mask = int(rows.get(f"[HC]RSJobs{int(mate_id)}", 0) or 0)
    jobs = [j for j in range(1, len(JOBS) + 1) if mask & (1 << j)]
    return jobs or None


def set_look(conn, mate_id, race, face):
    _run(conn, "UPDATE squad_mate SET race = ?, face = ? WHERE id = ?", (race, face, mate_id))


def set_jobs(conn, charid, mate_id, mjob, sjob):
    if sjob == mjob:
        sjob = 0
    current = _all(conn, "SELECT mjob, sjob FROM squad_mate WHERE id = ?", (mate_id,))
    already = {int(current[0][0]), int(current[0][1])} if current else set()
    # (2026-12-04, PikaFox, Dexee) a Randomized squad mate may be any job Fate gave it, unlocked by the player or not
    # (as squad.lua's jobUnlocked in game): the page offered Blue Mage and then refused it
    already |= set(random_jobs(conn, charid, mate_id) or ())
    _require_unlocked(conn, charid, [mjob, sjob], already)
    _run(conn, "UPDATE squad_mate SET mjob = ?, sjob = ? WHERE id = ?", (mjob, sjob, mate_id))


def set_job_level(conn, mate_id, job, level, exp=0):
    level = max(1, min(MAX_LEVEL, int(level)))
    _run(conn, "REPLACE INTO squad_job (squad_id, job, level, exp) VALUES (?, ?, ?, ?)", (mate_id, job, level, exp))


def set_equip(conn, mate_id, job, slot, item_id):
    if not item_id:
        _run(conn, "DELETE FROM squad_equip WHERE squad_id = ? AND job = ? AND slot = ?", (mate_id, job, slot))
    else:
        _run(conn, "REPLACE INTO squad_equip (squad_id, job, slot, itemid) VALUES (?, ?, ?, ?)", (mate_id, job, slot, item_id))
    lock_if_auto_equip(conn, mate_id, job, slot)


def gear_lock_var(mate_id, job):
    return "SQUAD_GLOCK_%d_%d" % (int(mate_id), int(job))


def lock_if_auto_equip(conn, mate_id, job, slot):
    """(2026-12-01, Hasuko: gear changed here was gone when the mate came back from a venture) with Auto-equip on, the
    server picks a mate's gear again at its next call, so a piece chosen here (or a slot emptied here) was replaced. The
    game itself locks such a slot (squad.lua squadGearLockSet: SQUAD_GLOCK_<mate>_<job>, bit n = equip slot n), and so
    does this now. Returns True when the slot was locked here."""
    try:
        rows = _all(conn, "SELECT charid FROM squad_mate WHERE id = ?", (mate_id,))
        if not rows:
            return False
        charid = int(rows[0][0])
        auto = _all(conn, "SELECT value FROM char_vars WHERE charid = ? AND varname = 'SQUAD_AUTOEQUIP'", (charid,))
        if not auto or int(auto[0][0]) != 1:
            return False
        name = gear_lock_var(mate_id, job)
        have = _all(conn, "SELECT value FROM char_vars WHERE charid = ? AND varname = ?", (charid, name))
        mask = int(have[0][0]) if have else 0
        bit = 1 << int(slot)
        if mask & bit:
            return False
        _run(conn, "REPLACE INTO char_vars (charid, varname, value) VALUES (?, ?, ?)", (charid, name, mask | bit))
        return True
    except Exception:
        return False   # the gear itself is saved either way


def unlocked_count(conn, charid):
    # (itemid 60000+ = spells the squad learned from scrolls, not gear)
    return int(_all(conn, "SELECT COUNT(*) FROM squad_unlock WHERE charid = ? AND itemid < 60000", (charid,))[0][0])


# ----- item stats (Bob's suggestion, 2026-11-18): what a piece of gear gives, from the game database -----
# The modifier ids are named in the server's scripts/enum/mod.codegen.lua (DEF = 1, HP = 2, ... STR = 8 ...).
MOD_LABELS = {
    "DEF": "DEF", "HP": "HP", "MP": "MP", "STR": "STR", "DEX": "DEX", "VIT": "VIT", "AGI": "AGI", "INT": "INT",
    "MND": "MND", "CHR": "CHR", "ATT": "Attack", "RATT": "Ranged Attack", "ACC": "Accuracy", "RACC": "Ranged Accuracy",
    "EVA": "Evasion", "MATT": "Magic Atk. Bonus", "MACC": "Magic Accuracy", "MDEF": "Magic Def. Bonus",
    "MEVA": "Magic Evasion", "ENMITY": "Enmity", "HPP": "HP%", "MPP": "MP%", "STORETP": "Store TP",
    "DOUBLE_ATTACK": "Double Attack", "CRITHITRATE": "Critical hit rate", "REGEN": "Regen", "REFRESH": "Refresh",
    "FASTCAST": "Fast Cast", "CURE_POTENCY": "Cure potency", "HASTE_GEAR": "Haste", "SUBTLE_BLOW": "Subtle Blow",
}
PERCENT_HUNDREDTHS = {"HASTE_GEAR"}   # stored in 1/100 %
_mod_names = {}


def load_mod_names(server_dir):
    """{mod id: 'NAME'} from the server's mod enum (read once per server folder)."""
    if server_dir in _mod_names:
        return _mod_names[server_dir]
    names = {}
    path = os.path.join(server_dir or "", "scripts", "enum", "mod.codegen.lua")
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                m = re.match(r"\s*([A-Z0-9_]+)\s*=\s*(-?\d+)\s*,", line)
                if m:
                    names.setdefault(int(m.group(2)), m.group(1))
    except OSError:
        pass
    _mod_names[server_dir] = names
    return names


def item_stats(conn, item_id, server_dir=""):
    """Lines describing an item: level and jobs, weapon damage and delay, and its stats (DEF:12, STR+2, Haste+3% ...)."""
    lines = []
    eq = _all(conn, "SELECT level, jobs FROM item_equipment WHERE itemId = ?", (item_id,))
    if eq:
        level, jobs = int(eq[0][0]), int(eq[0][1])
        names = [JOBS[i] for i in range(len(JOBS)) if (jobs >> i) & 1]
        job_text = "All squad jobs" if len(names) == len(JOBS) else " ".join(names) or "No squad jobs"
        lines.append(f"Lv{level}  Server jobs: {job_text}")
    wpn = _all(conn, "SELECT dmg, delay FROM item_weapon WHERE itemId = ?", (item_id,))
    if wpn and int(wpn[0][0]) > 0:
        lines.append(f"DMG:{int(wpn[0][0])}  Delay:{int(wpn[0][1])}")
    names = load_mod_names(server_dir)

    def stat_label(mod_id, value):
        name = names.get(int(mod_id), f"mod {mod_id}")
        label = MOD_LABELS.get(name, name.replace("_", " ").title())
        value = int(value)
        if name in PERCENT_HUNDREDTHS:
            return f"{label}{'+' if value >= 0 else ''}{value / 100:g}%"
        if name == "DEF":
            return f"DEF:{value}"
        return f"{label}{value:+d}"

    rows = _all(conn, "SELECT modId, value FROM item_mods WHERE itemId = ? ORDER BY modId", (item_id,))
    stats = [stat_label(mod_id, value) for mod_id, value in rows]
    if stats:
        lines.append(" ".join(stats))
    # The squad scorer reads item_mods only. Display pet effects separately from wearer stats.
    try:
        pet_rows = _all(conn, "SELECT petType, modId, value FROM item_mods_pet "
                              "WHERE itemId = ? ORDER BY petType, modId", (item_id,))
    except Exception as exc:
        if getattr(exc, "errno", None) != 1146 and "no such table: item_mods_pet" not in str(exc).lower():
            raise
        pet_rows = []  # Older schemas without the pet table.
    pets = {}
    for pet, mod_id, value in pet_rows:
        pets.setdefault(int(pet), []).append(stat_label(mod_id, value))
    for pet, effects in pets.items():
        label = {0: "Pet", 1: "Avatar"}.get(pet, f"Pet type {pet}")
        lines.append(f"{label} (outside auto-equip score): {' '.join(effects)}")
    return lines


SEARCH_LIMIT = 600


def search_items(conn, slot, job, max_level, text, charid=None, require_unlock=False, limit=SEARCH_LIMIT):
    """Equipment that fits `slot`. job/max_level filter to what that job can wear at that level (pass 0 to skip).
    Highest level first. (2026-11-22, Gilder: a level 21 Warrior's Main list stopped at level 12. The list was the
    first 300 from level 1 up, and a Warrior can hold so many kinds of weapon that 300 ran out at level 12; a Monk's
    shorter list reached further.) The cut now falls on the low levels, which matter least."""
    sql = "SELECT i.itemId, i.name, i.level FROM item_equipment i WHERE (i.slot & ?) <> 0"
    params = [1 << slot]
    if job:
        sql += " AND ((i.jobs >> ?) & 1) = 1"
        params.append(job - 1)
    if max_level:
        sql += " AND i.level <= ?"
        params.append(max_level)
    if text:
        sql += " AND i.name LIKE ?"
        params.append("%" + text.strip().replace(" ", "_").replace("%", "") + "%")
    if require_unlock:
        sql += " AND i.itemId IN (SELECT itemid FROM squad_unlock WHERE charid = ?)"
        params.append(charid)
    sql += " ORDER BY i.level DESC, i.name LIMIT ?"
    params.append(limit)
    return [(int(r[0]), r[1], int(r[2])) for r in _all(conn, sql, tuple(params))]


# ----- roles and modes -----
def behavior_var(mate_id):
    return f"SQUAD_AI_{int(mate_id)}"


def encode_behavior(role, mode):
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}")
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    return ROLES.index(role) * 10 + MODES.index(mode)


def decode_behavior(code):
    """The server's rule: anything it does not understand means auto / balanced."""
    try:
        code = int(code or 0)
    except (TypeError, ValueError):
        code = 0
    role_index, mode_index = divmod(code, 10)
    return (ROLES[role_index] if 0 <= role_index < len(ROLES) else "auto", MODES[mode_index] if 0 <= mode_index < len(MODES) else "balanced")


def get_behavior(conn, charid, mate_id):
    rows = _all(conn, "SELECT value FROM char_vars WHERE charid = ? AND varname = ?", (int(charid), behavior_var(mate_id)))
    return decode_behavior(rows[0][0]) if rows else ("auto", "balanced")


def set_behavior(conn, charid, mate_id, role, mode):
    """Stores a mate's role and mode. auto + balanced is the default, so it removes the variable (the server does the same for a zero)."""
    code = encode_behavior(role, mode)
    name = behavior_var(mate_id)
    if code == 0:
        _run(conn, "DELETE FROM char_vars WHERE charid = ? AND varname = ?", (int(charid), name))
        return code
    cur = conn.cursor()
    cur.execute("SELECT * FROM char_vars LIMIT 0")
    columns = [d[0] for d in cur.description]
    missing = [c for c in ("charid", "varname", "value") if c not in columns]
    if missing:
        cur.close()
        raise RuntimeError("the char_vars table has no " + ", ".join(missing) + " column, so this game's variables are stored differently")
    cur.execute("UPDATE char_vars SET value = ? WHERE charid = ? AND varname = ?", (code, int(charid), name))
    if cur.rowcount == 0:
        values = {"charid": int(charid), "varname": name, "value": code}
        if "expiry" in columns:
            values["expiry"] = 0                       # never expires
        names = list(values)
        cur.execute(f"INSERT INTO char_vars ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})", [values[n] for n in names])
    conn.commit()
    cur.close()
    return code
