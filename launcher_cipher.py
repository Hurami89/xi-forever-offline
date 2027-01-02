"""Cipher looks for squad mates: the launcher's side (Squad tab > Look & jobs).

A squad mate can be drawn as a story character (Lion, Zeid, Shantotto, ...), whatever its own race and gender since
2026-12-04 (Jaymz; the server's C.ANY_RACE; before, only one of its own race and gender). The rules and
the list are the server's: modules/custom/lua/squad_ciphers.lua (C.LOOKS, one look per line). This file reads that
list, works out from the database what a mate can wear, and saves the choice.

- A look with a Cipher is unlocked once the Cipher was given to the squad: a squad_unlock row under the Cipher's item id.
- A story look is unlocked when its bit is set in the character variable [Cipher]Story. The server sets it at log in
  and when the character changes areas, so a look earned a moment ago can be missing here until then.
- The look a mate wears: character variable SQUAD_CIPHER_<mate id> = the model, 0 = its own look. The launcher writes a
  0 and never deletes the row: the server reads the variables from the database again every half minute while you play
  (since 2027-01-01 a mate that is out changes by itself; before, when it was called), and that read only renews rows
  that exist.
"""
import os
import re

import launcher_squad as sq

STORY_VAR = "[Cipher]Story"
ITEM_FIRST, ITEM_LAST = 10112, 10193        # retail's Cipher items (squad_ciphers.lua C.ITEM_FIRST / C.ITEM_LAST)
NONE_LABEL = "None (own look)"
LOOK_LINE = re.compile(
    r"^\s*\{ key = '(?P<key>\w+)', name = '(?P<name>(?:[^'\\]|\\.)*)', model = (?P<model>\d+), race = (?P<race>[1-8]), "
    r"item = (?P<item>\d+), bit = (?P<bit>-?\d+), how = '(?P<how>(?:[^'\\]|\\.)*)' \},\s*$")


def lua_file(server_dir):
    return os.path.join(server_dir or "", "modules", "custom", "lua", "squad_ciphers.lua")


def _unescape(text):
    return re.sub(r"\\(.)", r"\1", text)


def read_looks(server_dir):
    """The server's list, by name: [{key, name, model, race, item, bit, how}]. [] when the server has no such file (an
    older server): the Look page then has no Cipher row."""
    try:
        with open(lua_file(server_dir), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return []
    looks = []
    for line in text.splitlines():
        m = LOOK_LINE.match(line)
        if m:
            looks.append({"key": m["key"], "name": _unescape(m["name"]), "model": int(m["model"]), "race": int(m["race"]),
                          "item": int(m["item"]), "bit": int(m["bit"]), "how": _unescape(m["how"])})
    return sorted(looks, key=lambda look: look["name"])


def mate_var(mate_id):
    return f"SQUAD_CIPHER_{int(mate_id)}"


def unlocked_models(conn, charid, looks):
    """The models of the looks this character's squad may wear."""
    rows = sq._all(conn, "SELECT itemid FROM squad_unlock WHERE charid = ? AND itemid BETWEEN ? AND ?",
                   (int(charid), ITEM_FIRST, ITEM_LAST))
    given = {int(r[0]) for r in rows}
    story = sq._all(conn, "SELECT value FROM char_vars WHERE charid = ? AND varname = ?", (int(charid), STORY_VAR))
    bits = int(story[0][0] or 0) if story else 0
    return {look["model"] for look in looks
            if (look["item"] > 0 and look["item"] in given) or (look["item"] == 0 and look["bit"] >= 0 and (bits >> look["bit"]) & 1)}


def mate_race(conn, charid, mate):
    """The race the game draws the mate as: a Randomized character's mate has the race Fate rolled (as the server)."""
    fate = sq.random_look(conn, charid, mate["id"])
    return fate[0] if fate else (int(mate.get("race") or 0) or 1)


ANY_RACE = True        # (2026-12-04) as the server's squad_ciphers.lua C.ANY_RACE: any mate can wear any unlocked look


def choices(conn, charid, mate, looks):
    """What the Look page shows for a mate: {"race", "current": look or None, "wearable": [looks], "locked": [looks]}.
    current is the look that is set, when it fits the mate's race and is unlocked (the server draws no other)."""
    race = mate_race(conn, charid, mate)
    have = unlocked_models(conn, charid, looks)
    fits = list(looks) if ANY_RACE else [look for look in looks if look["race"] == race]
    wearable = [look for look in fits if look["model"] in have]
    rows = sq._all(conn, "SELECT value FROM char_vars WHERE charid = ? AND varname = ?", (int(charid), mate_var(mate["id"])))
    model = int(rows[0][0] or 0) if rows else 0
    current = next((look for look in wearable if look["model"] == model), None)
    return {"race": race, "current": current, "wearable": wearable, "locked": [look for look in fits if look["model"] not in have]}


def set_look(conn, charid, mate, model, looks):
    """Saves the look a mate wears (0 = its own look). A look that does not fit the mate or is not unlocked is refused,
    as the server would. Returns the model saved."""
    model = int(model or 0)
    if model and not any(look["model"] == model for look in choices(conn, charid, mate, looks)["wearable"]):
        raise ValueError("That look is not one this mate can wear.")
    sq._run(conn, "REPLACE INTO char_vars (charid, varname, value) VALUES (?, ?, ?)", (int(charid), mate_var(mate["id"]), model))
    return model


def locked_text(info):
    """The lines for "what is still to find" (the Look page's button)."""
    race = sq.RACES[info["race"] - 1] if 1 <= info["race"] <= len(sq.RACES) else "this"
    lines = [f"{look['name']}: {look['how']}." for look in info["locked"]]
    return ((f"Looks still to find:\n\n" if ANY_RACE else f"Looks a {race} mate can still find:\n\n") + "\n".join(lines)
            + "\n\nGive a Cipher to your squad in game: Squads menu, Gear, Look, Give, or type !squad give and its name. "
              "The others come with the story.")
