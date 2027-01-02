"""Alliance plans for the launcher (2026-12-13, alliances step A6): read, edit, import and export. No GUI code.

A plan holds what an alliance fight needs: the line-up, the places of each party with the job they need, roles, marks,
routes and layouts by zone, watchlists, tactic names, party values and suggested macro lines. The game keeps the saved
plans of every character in one file of the server folder,

    <server>/modules/custom/lua/alliance_plans_data.lua        one plan on each line

and this file reads and writes it exactly as the server's alliance_plans.lua does (the same text for the same plan, so
a share code made here is the code the game makes). The game reads the file again for every !squad plan command, so a
plan saved here is there at once; the plan IN USE in a running game is the game's own and is not touched.

Sharing: a plan describes places, not people. A shared plan has no line-up; its roles name places ('#2.3' = party 2,
place 3) and every place says the job it needs. It travels as a share code (AP1 + letters and digits, for Discord) or
as a text file (<name>.plan.txt, the same file !squad plan export writes).

Everything read here (the data file, a share file, a share code) is DATA: it is parsed by read_value below, which
knows tables, texts, numbers, true and false and nothing else. No text is ever run, and what is read is then cut to
what a plan may hold (clean): names are one word, lists and texts have a largest size.
"""
import math
import os
import re
import time

FORMAT = "xifo-plan"
VERSION = 1
PREFIX = "AP1"
MAX_PLANS = 20
# (2026-12-14) a plan carries the Rule Sets its places name (alliance_plans.lua plans.MAX_CODE / MAX_TEXT)
MAX_CODE = 64000
MAX_TEXT = 96000
MAX_SETS = 18
SET_RULES = 32
RULE_TEXT = 300
MAX_STRING = 400
MAX_NODES = 6000
MAX_DEPTH = 10
NAME_MAX = 16
MAX_ZONES = 30
MAX_MARKS = 40
MAX_LIST = 30
# (2026-12-15) a tactic's list: what it calls when it turns on (alliance_plans.lua, the same limits). Turning it off returns
# what it changed to the plan's Defaults: a tactic has no list for that (an older plan's is dropped when it is read)
TACTIC_CALLS = 8
TACTIC_CALL = 100
TACTIC_ABOUT = 80
# (2026-12-15) the plan's Defaults (alliance_plans.lua plans.DEFAULT_CALLS): how the alliance stands when no tactic is on, as
# calls. The first three rows are always there, for everyone: where everyone stands, Auto-assist, sleep adds (a new plan's
# below); a plan read without one gets the new plan's row put in. Then the player's own (2026-12-17: 30 rows in all, as the game)
DEFAULT_CALLS = 30
# (2026-12-16, F17) "sleep adds" is no row any more: members sleep adds by their Gambits rules. The game's base rows, in their order
# (alliance_plans.lua plans.BASE; 2026-12-17: twelve): base_kind says them 0-based. A plan from before has fewer, some in other words
# (OLD_WORDS): the game writes it anew at its next read, so its rows are kept as they stand. This file's own fallback rows for a
# plan with none are the first two
NEW_DEFAULTS = ["follow", "assist on"]
BASE_KINDS = ["place", "join", "engagedist", "tankpos", "meleepos", "rangedpos", "spacing", "raisewait", "getup", "weakness", "rest",
              "restfight"]
# the words of every base row and its kind, as the game's plans.BASE_WORDS, plus "to <mark>", "layout <name>", "tankpos front | <mark>",
# "meleepos" and "rangedpos" with a direction, and the rows with a number (NUMBER_ROWS)
BASE_WORDS = {
    "follow": "place", "follow normal": "place", "follow close": "place", "follow far": "place", "stay": "place", "to marks": "place",
    "join defend": "join", "join me": "join", "join order": "join",
    "getup safe": "getup", "getup now": "getup", "getup call": "getup",
    "weakness rest": "weakness", "weakness act": "weakness",
    "rest off": "rest",
    "restfight off": "restfight",
}
# (2026-12-17) the words of a plan from before. "defend on | off" was a row of its own in the third place: the game joins it with the
# join row, so it must not count as a second join row here
OLD_WORDS = {"join engage": "join", "join first": "join", "assist on": "join", "assist off": "join", "defend on": "engagedist",
             "defend off": "engagedist", "rest on": "rest"}
DIRECTIONS = ("any", "behind", "side", "front")
# the base rows with a number: the lowest and the highest
NUMBER_ROWS = {"rest": (10, 100), "restfight": (10, 100), "engagedist": (5, 60), "raisewait": (0, 999), "spacing": (0, 20)}
# a row of a plan saved before F17: left where it is for the game, which drops it at its next read (and says so)
GONE_ROW = r"^(\S+ )*sleep adds( off)?$"
# (code review 2026-12-15) one row per who and kind in the Defaults (alliance_calls.lua C.rowKey, the same words): the kind
# a call word starts (None: a call with no such rule: once, a kill order, a tactic, a monster to keep asleep). (second review
# 2026-12-15) "spread" and "stack" are a kind of their own, and "bring" another: they do not replace follow, to and layout
ROW_WORDS = {"hold": "hold", "go": "hold", "support": "support", "mb": "mb", "holdhate": "holdhate", "dodgespells": "dodgespells", "to": "place", "layout": "place", "spread": "spread",
             "stack": "spread", "bring": "bring", "follow": "place", "stay": "place", "away": "away", "side": "side", "front": "side",
             "kite": "kite", "assist": "assist", "tankswap": None, "tank": None, "swap": None, "kill": None, "tactic": None,
             "tactics": None, "reset": None, "back": None, "release": None, "readycheck": None}
ROW_PAIRS = {"keep asleep": None, "sleep adds": "sleep", "ready check": None, "go to": "place", "move to": "place",
             "tank swap": None, "swap tank": None, "get up": None}
ROW_STOPS = {"melee", "magic", "casting", "nukes", "nuking", "damage", "dmg", "dps"}
# (second review 2026-12-15) what a hold row holds (alliance_calls.lua HOLDS, STOPS; "" is all of it)
ROW_HOLDS = {"melee": "melee", "magic": "magic"}
ROW_STOP_HOLDS = {"melee": "melee", "magic": "magic", "casting": "magic", "nukes": "magic", "nuking": "magic", "damage": "", "dmg": "",
                  "dps": ""}
ROW_SKIP = {"please", "pls", "plz", "and", "all", "everyone", "everybody"}
ROLE_ORDER = ["tanks", "healers", "melee", "mages", "ranged", "stunners", "sleepers", "kiters", "pullers", "raisers", "2hr", "dispellers"]  # (2026-12-30: dispellers, the server's alliance.lua)
# (alliances fix 6) the roles shown: the pullers role is kept and loaded (old plans, share codes), nothing acts on it yet
SHOWN_ROLES = [role for role in ROLE_ORDER if role != "pullers"]
JOBS = ["WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU", "COR",
        "PUP", "DNC", "SCH", "GEO", "RUN"]
NEEDS = ("healer", "tank", "any")
PARTY_ROOM = {1: 5, 2: 6, 3: 6}     # places for members: the player stands in the first place of party 1
COMMAND_WORDS = {"save", "load", "new", "delete", "check", "macros", "list", "export", "import", "slot", "ui", "code", "call",
                 "yes", "as", "off", "show", "tactic", "default",     # (the same words as alliance_plans.lua plans.WORDS)
                 "rename", "preset", "copy", "empty", "keep", "members", "general"}   # (2026-12-16, plans: S1's reserved names)
# (2026-12-16, plans) what the launcher reads of a place; the game's plan format 2 keeps more there per member (gambits, s,
# getup, proles), which is kept as it was read and written back (slot_extras)
SLOT_KEYS = {"job", "sub", "need", "name", "auto", "rs"}
GENERAL = "general"     # (2026-12-16, plans) everyone's first plan: it cannot be deleted
WORKING = "#working"    # alliance_plans.lua plans.WORKING: the plan a character has in use, kept across a server restart
LUA_WORDS = set("and break do else elseif end false for function goto if in local nil not or repeat return then true until while".split())
DATA_FILE = os.path.join("modules", "custom", "lua", "alliance_plans_data.lua")
SHARE_DIR = os.path.join("modules", "custom", "alliance_plans")
# (the same lines as alliance_plans.lua plans.HEADER: the file does not change with who wrote it last)
HEADER = ("-- Saved alliance plans (alliance_plans.lua). One plan on each line: a line that cannot be read is left out and\n"
          "-- kept below as a comment, the other plans stay. Data only (the map server runs this file). The previous file is kept as .bak.\n"
          "return {")
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
DIGITS_FOR = {1: 2, 2: 3, 3: 5, 4: 6, 5: 7}
BYTES_FOR = {2: 1, 3: 2, 5: 3, 6: 4, 7: 5}


class PlanError(Exception):
    """A text that is not a plan, or a file that cannot be used. The message is ready to show."""


# ---------------------------------------------------------------- a value as text (the server's valueText, to the letter)
def quoted(text):
    return '"' + re.sub(r"[\x00-\x1f\x7f\"'\\\x80-\xff]", lambda m: "\\%03d" % ord(m.group(0)), text) + '"'


def number_text(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (math.inf, -math.inf):
        raise PlanError("a number that is not finite cannot be saved")
    if v == math.floor(v) and abs(v) < 2 ** 53:
        return "%d" % v
    text = ("%.2f" % v).rstrip("0")
    return text[:-1] if text.endswith(".") else text


def _pairs(v):
    """(key, value) of a list (keys 1..n) or a dict, as a Lua table has them."""
    if isinstance(v, (list, tuple)):
        return [(i + 1, one) for i, one in enumerate(v)]
    return list(v.items())


def value_text(v, depth=0, top=False):
    if isinstance(v, str):
        return quoted(v)
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return number_text(v)
    if not isinstance(v, (list, tuple, dict)):
        raise PlanError("a %s cannot be saved" % type(v).__name__)
    if depth >= MAX_DEPTH:
        raise PlanError("the plan is nested too deeply")
    table = {}
    for key, one in _pairs(v):
        if one is None:
            continue
        if isinstance(key, float) and key == math.floor(key):
            key = int(key)
        if isinstance(key, bool) or not isinstance(key, (int, float, str)):
            raise PlanError("a table key that is not a text or a number cannot be saved")
        table[key] = one
    count = 0
    while (count + 1) in table:
        count += 1
    parts = [value_text(table[i], depth + 1) for i in range(1, count + 1)]
    rest = [k for k in table if not (isinstance(k, int) and 1 <= k <= count)]
    rest.sort(key=lambda k: (0, k, "") if not isinstance(k, str) else (1, 0, k))
    for key in rest:
        if isinstance(key, str) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key) and key not in LUA_WORDS:
            name = key
        else:
            name = "[%s]" % (quoted(key) if isinstance(key, str) else number_text(key))
        parts.append("%s=%s" % (name, value_text(table[key], depth + 1)))
    if top and parts:
        return "{\n    %s,\n}" % ",\n    ".join(parts)
    return "{%s}" % ",".join(parts)


# ---------------------------------------------------------------- reading such a text: data only, nothing is run
class _Reader:
    ESCAPES = {"n": "\n", "t": " ", "\\": "\\", '"': '"', "'": "'"}

    def __init__(self, text):
        self.text, self.pos, self.nodes = text, 0, 0

    def fail(self, what):
        raise PlanError("%s at character %d" % (what, self.pos + 1))

    def skip(self):
        text, n = self.text, len(self.text)
        while True:
            start = self.pos
            while self.pos < n and text[self.pos] in " \t\r\n\f\v":
                self.pos += 1
            if text.startswith("--", self.pos):
                end = text.find("\n", self.pos)
                self.pos = n if end < 0 else end + 1
            elif self.pos == start:
                return

    def expect(self, ch):
        self.skip()
        if not self.text.startswith(ch, self.pos):
            self.fail("%s was expected" % ch)
        self.pos += 1

    def string(self):
        text, quote = self.text, self.text[self.pos]
        out, at = [], self.pos + 1
        while True:
            m = re.compile(r"[\\\"'\n]").search(text, at)
            if not m or m.group(0) == "\n":
                self.fail("a text has no end")
            stop, ch = m.start(), m.group(0)
            out.append(text[at:stop])
            if ch == quote:
                self.pos = stop + 1
                break
            if ch != "\\":
                out.append(ch)
                at = stop + 1
                continue
            digits = re.compile(r"[0-9]{1,3}").match(text, stop + 1)
            if digits and int(digits.group(0)) <= 255:
                out.append(chr(int(digits.group(0))))
                at = digits.end()
            elif text[stop + 1:stop + 2] in self.ESCAPES:
                out.append(self.ESCAPES[text[stop + 1]])
                at = stop + 2
            else:
                self.pos = stop
                self.fail("an unknown \\ code")
        value = "".join(out)
        if len(value) > MAX_STRING:
            self.fail("a text is longer than %d characters" % MAX_STRING)
        return value

    def value(self, depth):
        self.skip()
        self.nodes += 1
        if self.nodes > MAX_NODES:
            self.fail("the text holds too much")
        text = self.text
        ch = text[self.pos:self.pos + 1]
        if ch in ('"', "'") and ch:
            return self.string()
        if ch != "{":
            number = re.compile(r"-?[0-9]+\.?[0-9]*").match(text, self.pos)
            word = re.compile(r"[A-Za-z]+").match(text, self.pos)
            if number:
                self.pos = number.end()
                raw = number.group(0)
                return float(raw) if "." in raw else int(raw)
            if word and word.group(0) in ("true", "false"):
                self.pos = word.end()
                return word.group(0) == "true"
            self.fail("a value was expected")
        if depth >= MAX_DEPTH:
            self.fail("the text is nested too deeply")
        self.pos += 1
        out, count = {}, 0
        while True:
            self.skip()
            ch = text[self.pos:self.pos + 1]
            if ch == "}":
                self.pos += 1
                break
            key = None
            named = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=").match(text, self.pos)
            if ch == "[":
                self.pos += 1
                key = self.value(depth + 1)
                if isinstance(key, bool) or not isinstance(key, (str, int, float)):
                    self.fail("a key must be a text or a number")
                if isinstance(key, float) and key == math.floor(key):
                    key = int(key)
                self.expect("]")
                self.expect("=")
            elif named and text[named.end():named.end() + 1] != "=":
                key = named.group(1)
                self.pos = named.end()
            value = self.value(depth + 1)
            if key is None:
                count += 1
                out[count] = value
            else:
                out[key] = value
            self.skip()
            ch = text[self.pos:self.pos + 1]
            if ch in (",", ";") and ch:
                self.pos += 1
            elif ch != "}":
                self.fail("a comma or } was expected")
        return out


def read_value(text):
    """The value a text describes: dicts (a Lua table; a list has the keys 1..n), texts, numbers, True and False."""
    if not isinstance(text, str):
        raise PlanError("there is no text")
    if len(text) > MAX_TEXT:
        raise PlanError("the text is longer than %d characters" % MAX_TEXT)
    reader = _Reader(text)
    reader.skip()
    lead = re.compile(r"return\s").match(text, reader.pos)
    if lead:
        reader.pos = lead.end()
    try:
        value = reader.value(0)
    except RecursionError:
        raise PlanError("the text is nested too deeply")
    reader.skip()
    if reader.pos < len(text):
        reader.fail("there is text left over")
    return value


# ---------------------------------------------------------------- a plan made safe (the server's plans.clean)
def word(v, most=NAME_MAX):
    """A name the player chooses: one word of letters and digits, in lower case; None for anything else."""
    if not isinstance(v, str):
        return None
    w = v.lower()
    return w if len(w) <= most and re.match(r"^[a-z0-9]+$", w) else None


def who(v):
    """A member's name in lower case, or a place of the plan ('#2.3'); None for anything else."""
    if not isinstance(v, str) or len(v) > 15:
        return None
    w = v.lower()
    return w if re.match(r"^[a-z]+$", w) or re.match(r"^#[1-3]\.[1-6]$", w) else None


def line(v, most):
    """One line of plain text, at most `most` characters; None when nothing is left."""
    if not isinstance(v, str):
        return None
    text = re.sub(r"\s+", " ", re.sub(r"[^\x20-\x7e]", " ", v))
    text = re.sub(r"^ ", "", text)[:most]
    text = re.sub(r" $", "", text)
    return text or None


def _table(v):
    return v if isinstance(v, dict) else {}


def _list(v):
    """The positional part of a table: its values at 1, 2, 3 ... until the first gap."""
    if isinstance(v, (list, tuple)):
        return list(v)
    out, i = [], 1
    v = _table(v)
    while i in v:
        out.append(v[i])
        i += 1
    return out


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != math.inf


def _lines(raw, most, size, lower):
    out = []
    for v in _list(raw):
        text = line(v, size)
        if text and lower:
            text = text.lower()
        if text and text not in out and len(out) < most:
            out.append(text)
    return out


# (2026-12-16) rowOrder = 1: the plan's Defaults rows are in the game's new read order (read from the top, the base rows last;
# alliance_plans.lua). The game reorders once a plan read without it; the launcher never reorders rows, keeps the mark where
# it was, and gives it only to a plan it makes new
ROW_ORDER = 1


# (2026-12-17) the game's marks of a plan's format besides rowOrder, as a plan made here has them (attackWords: its Attack words are
# the ones of now; without it the game reads a tactic's "off" in the old way). In a plan read from a file or a code every whole
# number the launcher does not know is kept, also in a shared one: such a mark says nothing about a player
FORMAT_MARKS = {"attackWords": 1}
PLAN_KEYS = {"rowOrder", "version", "name", "lineup", "partyNames", "roles", "zones", "watchlists", "tactics", "defaultCalls", "cleanse",
             "defaults", "macros", "cautions", "slots", "rulesets", "rsOn", "careful"}


def format_marks(raw):
    out = {}
    for key, v in raw.items():
        if isinstance(key, str) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key) and len(key) <= 24 and len(out) < 12 \
                and key not in PLAN_KEYS and _number(v) and v == int(v) and 0 <= v < 1000:
            out[key] = int(v)
    return out


def empty_plan():
    return {"rowOrder": ROW_ORDER, "name": None, "lineup": {1: [], 2: [], 3: []}, "partyNames": {}, "roles": {}, "zones": {}, "watchlists": {},
            "tactics": {}, "defaultCalls": list(NEW_DEFAULTS), "cleanse": None, "defaults": {}, "macros": [], "cautions": [],
            "slots": {1: {}, 2: {}, 3: {}}, "more": dict(FORMAT_MARKS)}


def _plain(v, depth, budget):
    if isinstance(v, bool) or _number(v):
        return v
    if isinstance(v, str):
        return v if len(v) <= MAX_STRING else None
    if isinstance(v, (list, tuple)):
        v = {i + 1: one for i, one in enumerate(v)}
    if not isinstance(v, dict) or depth > 5:
        return None
    out = {}
    for key, one in v.items():
        budget[0] -= 1
        if budget[0] >= 0 and (not isinstance(key, str) or len(key) <= 32):
            copy = _plain(one, depth + 1, budget)
            if copy is not None:
                out[key] = copy
    return out


def _clean_zone(raw, left, keep_more):
    zone = {"marks": {}, "routes": {}, "layouts": {}}
    for name, at in _table(raw.get("marks")).items():
        w = word(name)
        good = w is not None and isinstance(at, dict) and all(_number(at.get(a)) and abs(at.get(a)) < 100000 for a in "xyz")
        if good and len(zone["marks"]) < MAX_MARKS:
            mark = {"x": at["x"], "y": at["y"], "z": at["z"]}
            for key, v in (at.items() if keep_more else ()):
                plain = isinstance(v, bool) or (_number(v) and abs(v) < 100000)
                if isinstance(key, str) and re.match(r"^[A-Za-z][A-Za-z0-9]*$", key) and len(key) <= 12 and plain:
                    mark[key] = v
            zone["marks"][w] = mark
        else:
            left.append("the mark %s" % name)
    for name, marks in _table(raw.get("routes")).items():
        w = word(name)
        route = []
        for mark in _list(marks):
            m = word(mark) if len(route) < 20 else None
            if m is None:
                break
            route.append(m)
        if w and route and len(zone["routes"]) < MAX_MARKS // 2:
            zone["routes"][w] = route
        else:
            left.append("the route %s" % name)
    for name, places in _table(raw.get("layouts")).items():
        w = word(name)
        layout = {}
        for party in (1, 2, 3):
            mark = word(_table(places).get(party))
            if mark:
                layout[party] = mark
        if w and layout and len(zone["layouts"]) < MAX_MARKS // 2:
            zone["layouts"][w] = layout
        else:
            left.append("the layout %s" % name)
    # (as alliance_plans.lua cleanZone) each party's mark here ("To marks"), when it is one of the zone's marks
    if isinstance(raw.get("assign"), (dict, list)):
        given = raw["assign"] if isinstance(raw["assign"], dict) else dict(enumerate(raw["assign"], start=1))
        zone["assign"] = {}
        for party in (1, 2, 3):
            mark = word(given.get(party) or given.get(str(party)))
            if mark and mark in zone["marks"]:
                zone["assign"][party] = mark
    return zone


def clean_rs(raw, carried):
    """The Rule Set a place names (alliance_plans.lua plans.cleanRs): 'auto', 'alliance', a set of the player's own
    {num, hash, job, name}, or {set: n}, the n-th set the plan carries. None: the member keeps its own choice."""
    if raw in ("auto", "alliance"):
        return raw
    if not isinstance(raw, dict):
        return None
    if raw.get("set") is not None:
        n = raw.get("set")
        return {"set": n} if _number(n) and 1 <= n <= len(carried) and n == int(n) else None
    num, h, job = raw.get("num"), raw.get("hash"), raw.get("job")
    job = job.upper() if isinstance(job, str) else None
    if not (_number(num) and _number(h) and num >= 1 and num == int(num) and job in JOBS):
        return None
    out = {"num": int(num), "hash": h, "job": job}
    name = line(raw.get("name"), 40)
    if name:
        out["name"] = name
    return out


def call_text(v):
    """One call as alliance_plans.lua plans.callText keeps it: lower case, one blank between words, letters, digits, blanks
    and . ' - only, at most TACTIC_CALL characters; None for anything else (left out, never cut)."""
    if not isinstance(v, str) or len(v) > TACTIC_CALL * 2:
        return None
    text = re.sub(r"\s+", " ", v).strip().lower()
    if not text or len(text) > TACTIC_CALL or not re.match(r"^[a-z0-9 .'\-]+$", text):
        return None
    return text


def _calls(raw, most):
    out = []
    for v in _list(raw):
        text = call_text(v)
        if text and text not in out and len(out) < most:
            out.append(text)
    return out


def clean_tactic(value, keep_more=False):
    """(2026-12-15) A tactic: {about, on: [calls]}: one list, what it calls when it turns on (turning it off returns what it
    changed to the plan's Defaults). A plan saved before has its description as a text (no calls); an off-list it had is
    dropped. A call is a party chat line as typed after /p (call_text), TACTIC_CALLS at most. (2026-12-16, plans) keep_more:
    what else the game keeps with a tactic (pin) is kept as it was read."""
    if not isinstance(value, dict):
        return {"about": line(value, TACTIC_ABOUT) or "", "on": []}
    out = {"about": line(value.get("about"), TACTIC_ABOUT) or "", "on": _calls(value.get("on"), TACTIC_CALLS)}
    if keep_more:
        out.update(_extras(value, {"about", "on", "off"}))
    return out


def _extras(raw, known):
    """(2026-12-16, plans) the fields of a table the launcher does not read, as they were read (plain data only)."""
    out, budget = {}, [400]
    for key, v in _table(raw).items():
        if isinstance(key, str) and key not in known and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key) and len(key) <= 24:
            copy = _plain(v, 1, budget)
            if copy is not None:
                out[key] = copy
    return out


def slot_extras(slot):
    """(2026-12-16, plans) what the game keeps in a place beyond what the launcher reads (gambits, s, getup, proles ...)."""
    return {key: v for key, v in (slot or {}).items() if key not in SLOT_KEYS}


def tactic_text(tactic):
    """A tactic's calls in one line, read only: 'hold; away 20' ('' when it calls nothing)."""
    return "; ".join(tactic.get("on") or [])


# (2026-12-16, F5) Rest in fights is a base row of the game's Defaults (alliance_plans.lua plans.BASE): restfight off,
# or restfight 10 to 100 (below that MP %). (2026-12-17) Rest between fights reads alike: rest off, or rest 10 to 100 (HP or MP)
RESTFIGHT_ROW = BASE_KINDS.index("restfight")
REST_ROW = BASE_KINDS.index("rest")


def base_kind(call):
    """Which base row of the Defaults a call can be (its place in BASE_KINDS), or None: a call with a who in front, or of another kind (alliance_plans.lua
    plans.baseOf and plans.BASE_WORDS)."""
    if call in ("to off", "layout off"):
        return None
    if re.match(r"^(to|layout) [a-z0-9]+$", call or ""):
        return 0
    m = re.match(r"^([a-z]+) (\d+)$", call or "")
    if m and m.group(1) in NUMBER_ROWS:
        low, high = NUMBER_ROWS[m.group(1)]
        return BASE_KINDS.index(m.group(1)) if low <= int(m.group(2)) <= high else None
    if re.match(r"^tankpos [a-z0-9]+$", call or ""):
        return BASE_KINDS.index("tankpos")
    m = re.match(r"^(meleepos|rangedpos) ([a-z]+)$", call or "")
    if m:
        return BASE_KINDS.index(m.group(1)) if m.group(2) in DIRECTIONS else None
    kind = BASE_WORDS.get(call or "", OLD_WORDS.get(call or ""))
    return BASE_KINDS.index(kind) if kind is not None else None


def row_key(call):
    """(code review 2026-12-15) What a row of the Defaults says, as 'who|kind' ('' for everyone; the who-words sorted, "party
    2" as pt2), as alliance_calls.lua C.rowKey reads it; None for a call with no such rule."""
    return row_parts(call)[0]


def merge_hold(had, call):
    """(second review 2026-12-15) Two hold rows for the same who add up ("pt2 hold melee" and "pt2 hold magic" are "pt2
    hold", alliance_plans.lua plans.mergeHold): the row they make together, or None."""
    key_a, kind_a, held_a, who_a = row_parts(had)
    key_b, _, held_b, _ = row_parts(call)
    if key_a is None or key_a != key_b or kind_a != "hold" or held_a is None or held_b is None or held_a == "all" or held_a == held_b:
        return None
    return "%s hold" % who_a if who_a else "hold"


def row_parts(call):
    """The key of a row (row_key), its kind, what a hold row holds ('melee', 'magic', 'all'; None for any other row or one
    that ends a hold) and the who as typed, as alliance_calls.lua C.rowKey returns them; (None, None, None, None) for a call
    with no such rule."""
    toks, who = (call or "").split(), []
    typed = list(toks)
    for i, tok in enumerate(toks):
        pair = " ".join(toks[i:i + 2])
        if pair in ROW_PAIRS or tok in ROW_WORDS or (tok == "stop" and i + 1 < len(toks) and toks[i + 1] in ROW_STOPS):
            if pair in ROW_PAIRS:
                kind = ROW_PAIRS[pair]
            elif tok == "stop":
                kind = "hold"
            elif tok == "hold" and i + 1 < len(toks) and toks[i + 1] in ("2hr", "2hrs", "sp"):
                kind = "hold2hr"
            elif tok == "reset" and toks[i + 1:] == ["positions"]:
                kind = "place"
            else:
                kind = ROW_WORDS[tok]
            if kind is None:
                return None, None, None, None
            held = None
            after = toks[i + 1:]
            if kind == "hold" and tok == "stop":
                held = ROW_STOP_HOLDS[toks[i + 1]] or "all"
            elif kind == "hold" and tok == "hold" and (not after or after[-1] != "off"):
                held = ROW_HOLDS.get(after[0]) if after else "all"
            return "%s|%s" % (" ".join(sorted(who)), kind), kind, held, " ".join(typed[:i])
        if tok in ("party", "pt") and i + 1 < len(toks) and re.match(r"^\d$", toks[i + 1]):
            toks[i + 1] = "pt" + toks[i + 1]
        elif tok not in ROW_SKIP:
            who.append(tok)
    return None, None, None, None


def clean_defaults(raw, legacy=None, left=None):
    """(2026-12-15) The plan's Defaults: the three base rows first (the first call of each kind with no who; missing: a new
    plan's), then the other rows in their order, each once, DEFAULT_CALLS rows in all. A plan with no Defaults yet (saved
    before) takes a party's Auto-assist off of its old defaults as a row "ptN assist off" (legacy: the defaults table).
    (code review 2026-12-15) One row per who and kind, as the game keeps them (alliance_plans.lua plans.cleanDefaults): a
    second row of a base kind for everyone, or one of the who and kind of an earlier row, is left out and said in left."""
    base, rest, left = [None] * len(NEW_DEFAULTS), [], left if left is not None else []
    for call in _calls(raw, 1000):
        kind = base_kind(call)
        # (a base row of the game's that is not one of this file's three, Rest in fights: kept where it stands)
        kind = kind if kind is not None and kind < len(base) else None
        if kind is not None and base[kind] is not None and base[kind] != call:
            left.append("the Defaults row %s (row %d says that for everyone: %s)" % (call, kind + 1, base[kind]))
        elif kind is not None:
            base[kind] = call
        elif call not in rest:
            rest.append(call)
    if raw is None:
        for party in (1, 2, 3):
            assist = _table(_table(legacy).get(party)).get("assist")
            if assist is False or (_number(assist) and assist == 0):
                rest.append("pt%d assist off" % party)
    out = [base[i] or NEW_DEFAULTS[i] for i in range(len(NEW_DEFAULTS))]
    keys = {row_key(row): i for i, row in enumerate(out) if row_key(row) is not None}
    for call in rest:
        key = row_key(call)
        merged = merge_hold(out[keys[key]], call) if key is not None and key in keys else None
        if merged is not None:
            out[keys[key]] = merged
        elif key is not None and key in keys:
            left.append("the Defaults row %s (row %d says that for them: %s)" % (call, keys[key] + 1, out[keys[key]]))
        elif len(out) >= DEFAULT_CALLS:
            left.append("the Defaults row %s (%d rows at most)" % (call, DEFAULT_CALLS))
        else:
            out.append(call)
            if key is not None:
                keys[key] = len(out) - 1
    return out


# (2026-12-16) the game's base rows of a plan in the new read order lead its list (alliance_plans.lua plans.BASE): as many as
# the game keeps (not a fixed number: the Sleep adds row is going, F17), each a call for everyone of a base kind
GAME_BASE_WORDS = ("follow", "stay", "to", "layout", "join", "assist", "defend", "sleep", "getup", "rest", "restfight",
                   "engagedist", "raisewait", "weakness", "tankpos", "meleepos", "rangedpos", "spacing")


def game_base_rows(calls):
    """How many of the leading calls are the game's base rows (for everyone, of a base kind)."""
    n = 0
    for call in calls:
        word = (call or "").split(" ", 1)[0]
        if word not in GAME_BASE_WORDS or (word == "to" and call == "to off"):
            break
        n += 1
    return n


def defaults_text(plan):
    """The Defaults in one line, read only: 'follow; assist on; sleep adds; pt2 to ledge'. A plan in the new read order
    (rowOrder) is shown as the menu shows it: the player's own rows in their order, the base rows last."""
    calls = list(plan.get("defaultCalls") or NEW_DEFAULTS)
    base = game_base_rows(calls) if plan.get("rowOrder") == ROW_ORDER else 0
    if base:
        calls = calls[base:] + calls[:base]
    # (F17) an old "sleep adds" row is shown, marked: the game removes it at the next load
    # (2026-12-17) "rest on" of a plan from before is shown as what the game reads it as: rest 100
    calls = [re.sub(r"(^|\s)rest on$", r"\1rest 100", c or "") for c in calls]
    return "; ".join("%s (removed by the game at the next load)" % c if re.match(GONE_ROW, c) else c for c in calls)


def clean(raw, keep_more=False):
    """A new plan from anything a file or a share code gives, and the list of what was left out.

    The plan: name, lineup {1..3: [names]}, partyNames {n: word}, slots {1..3: {place: {job, sub, need, name, auto}}},
    roles {role: [name or '#p.i']}, zones {id: {marks, routes, layouts}}, watchlists, tactics, cleanse,
    defaults {0..3: {...}}, macros, cautions, more (plain fields a newer server added; kept only with keep_more)."""
    plan, left = empty_plan(), []
    if not isinstance(raw, dict):
        return plan, ["everything (it is not a plan)"]
    plan["more"] = {} if keep_more else format_marks(raw)
    # (a plan read without the mark stays without it: the game converts it at its next read)
    marked = _number(raw.get("rowOrder")) and raw.get("rowOrder") == ROW_ORDER
    if not marked:
        del plan["rowOrder"]
    plan["name"] = word(raw.get("name"))
    # (2026-12-14) the Rule Sets a shared plan carries: {job, name, rules: [wire text]}; the game checks them when it adds them
    carried = []
    for one in _list(raw.get("rulesets")):
        one = one if isinstance(one, dict) else {}
        job = one["job"].upper() if isinstance(one.get("job"), str) else None
        rules = [t for t in _list(one.get("rules")) if isinstance(t, str) and len(t) <= RULE_TEXT][:SET_RULES]
        if job in JOBS and rules and len(carried) < MAX_SETS:
            carried.append({"job": job, "name": line(one.get("name"), 40) or job, "rules": rules})
        else:
            left.append("a Rule Set it carried")
    plan["rulesets"] = carried or None
    lined = {}
    for party in (1, 2, 3):
        for v in _list(_table(raw.get("lineup")).get(party)):
            name = who(v)
            if name and not name.startswith("#") and name not in lined and len(plan["lineup"][party]) < PARTY_ROOM[party]:
                plan["lineup"][party].append(name)
                lined[name] = party
        party_name = word(_table(raw.get("partyNames")).get(party))
        if party_name:
            plan["partyNames"][party] = party_name
        slots = _table(_table(raw.get("slots")).get(party))
        for place in range(1, PARTY_ROOM[party] + 1):
            slot = slots.get(place)
            if isinstance(slot, dict):
                name = who(slot.get("name"))
                job = slot["job"].upper() if isinstance(slot.get("job"), str) else None
                sub = slot["sub"].upper() if isinstance(slot.get("sub"), str) else None
                out = {}
                if job in JOBS:
                    out["job"] = job
                    if sub in JOBS:
                        out["sub"] = sub
                if isinstance(slot.get("need"), str) and slot.get("need") in NEEDS:
                    out["need"] = slot["need"]
                if name and lined.get(name) == party:
                    out["name"] = name
                if slot.get("auto") is True:
                    out["auto"] = True
                rs = clean_rs(slot.get("rs"), carried)
                if rs is not None:
                    out["rs"] = rs
                if keep_more:
                    out.update(_extras(slot, SLOT_KEYS))
                plan["slots"][party][place] = out
    for role in ROLE_ORDER:
        out = []
        for v in _list(_table(raw.get("roles")).get(role)):
            name = who(v)
            if name and name not in out and len(out) < 18:
                out.append(name)
        if out:
            plan["roles"][role] = out
    for zone_id, zone in _table(raw.get("zones")).items():
        if isinstance(zone_id, int) and not isinstance(zone_id, bool) and 0 <= zone_id < 1000 and isinstance(zone, dict) \
                and len(plan["zones"]) < MAX_ZONES:
            cleaned = _clean_zone(zone, left, keep_more)
            if cleaned["marks"] or cleaned["routes"] or cleaned["layouts"]:
                plan["zones"][zone_id] = cleaned
        else:
            left.append("the zone %s" % zone_id)
    for name, entries in _table(raw.get("watchlists")).items():
        w = word(name)
        if w and len(plan["watchlists"]) < 12:
            plan["watchlists"][w] = _lines(entries, MAX_LIST, 40, True)
        else:
            left.append("the watchlist %s" % name)
    for name, value in _table(raw.get("tactics")).items():
        w = word(name)
        if w and len(plan["tactics"]) < 32:
            plan["tactics"][w] = clean_tactic(value, keep_more)
        else:
            left.append("the tactic %s" % name)
    plan["defaultCalls"] = clean_defaults(raw.get("defaultCalls"), raw.get("defaults"), left)
    # (2026-12-16) a plan in the new read order keeps its rows as the game wrote them, in every path (stored and shared)
    if marked and isinstance(raw.get("defaultCalls"), (dict, list, tuple)):
        plan["defaultCalls"] = _calls(raw.get("defaultCalls"), 1000)
    # (2026-12-16, plans) a plan of the game's format 2 keeps its Defaults rows as the game wrote them (its base rows are not
    # this file's three): read, shown and written back unchanged
    if keep_more and _number(raw.get("version")) and raw["version"] >= 2 and isinstance(raw.get("defaultCalls"), (dict, list, tuple)):
        plan["defaultCalls"] = _calls(raw.get("defaultCalls"), 1000)
    for party in (0, 1, 2, 3):
        given, out = _table(_table(raw.get("defaults")).get(party)), {}
        for key in ("follow", "engage", "defend", "hold2hr"):
            v = given.get(key)
            if isinstance(v, bool) or (_number(v) and abs(v) < 100000):
                out[key] = v
            elif word(v):
                out[key] = word(v)
        if out:
            plan["defaults"][party] = out
    # (a file gives a table, which is read as a dict; as_table() gives a list: both are the cleanse order)
    plan["cleanse"] = _lines(raw.get("cleanse"), MAX_LIST, 24, True) if isinstance(raw.get("cleanse"), (dict, list, tuple)) else None
    plan["macros"] = _lines(raw.get("macros"), MAX_LIST, 120, False)
    plan["cautions"] = _lines(raw.get("cautions"), MAX_LIST, 40, True)
    # (2026-12-14) the places' Rule Sets are in force in the game (own plans only)
    plan["rsOn"] = True if keep_more and raw.get("rsOn") is True else None
    if keep_more:
        budget = [300]
        for key, v in raw.items():
            if isinstance(key, str) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key) and len(key) <= 24 and key not in plan \
                    and key not in ("rulesets", "rsOn", "careful"):
                # (careful: the setting the game removed on 2026-12-14; a plan saved before still has it, and it is dropped)
                copy = _plain(v, 1, budget)
                if copy is not None:
                    plan["more"][key] = copy
    return plan, left


def as_table(plan):
    """The plan as the table that is written: the server's field names, nothing empty that the server leaves out."""
    out = {"lineup": {n: list(plan["lineup"][n]) for n in (1, 2, 3)}, "partyNames": dict(plan["partyNames"]),
           "roles": {r: list(v) for r, v in plan["roles"].items()}, "zones": plan["zones"], "watchlists": plan["watchlists"],
           "tactics": {name: dict(t, on=list(t["on"])) for name, t in plan["tactics"].items()},
           "defaultCalls": list(plan.get("defaultCalls") or NEW_DEFAULTS),
           "defaults": plan["defaults"], "macros": list(plan["macros"]),
           "cautions": list(plan["cautions"]), "slots": {n: dict(plan["slots"][n]) for n in (1, 2, 3)}}
    if plan.get("name"):
        out["name"] = plan["name"]
    if plan.get("cleanse") is not None:
        out["cleanse"] = list(plan["cleanse"])
    if plan.get("rulesets"):
        out["rulesets"] = [dict(one, rules=list(one["rules"])) for one in plan["rulesets"]]
    if plan.get("rsOn"):
        out["rsOn"] = True
    if plan.get("rowOrder") == ROW_ORDER:
        out["rowOrder"] = ROW_ORDER
    for key, v in plan.get("more", {}).items():
        out.setdefault(key, v)
    return out


# ---------------------------------------------------------------- places (slots)
def need_text(slot):
    if slot.get("job"):
        return "%s/%s" % (slot["job"], slot["sub"]) if slot.get("sub") else slot["job"]
    if slot.get("need") in ("healer", "tank"):
        return "any " + slot["need"]
    return "anyone"


def parse_need(text):
    """What a place needs, from what a person types: 'WHM', 'whm/blm', 'any healer', 'tank', 'anyone', '' (nothing)."""
    t = re.sub(r"\s+", " ", str(text or "").strip().lower())
    if t in ("", "-", "nothing", "off"):
        return None
    if t in ("anyone", "any"):
        return {"need": "any"}
    if t in ("any healer", "healer"):
        return {"need": "healer"}
    if t in ("any tank", "tank"):
        return {"need": "tank"}
    m = re.match(r"^([a-z]{3})(?:\s*/\s*([a-z]{3}))?$", t)
    if m and m.group(1).upper() in JOBS and (m.group(2) is None or m.group(2).upper() in JOBS):
        slot = {"job": m.group(1).upper()}
        if m.group(2):
            slot["sub"] = m.group(2).upper()
        return slot
    raise PlanError("%s is not a job (WHM), a job and support job (WHM/BLM), any healer, any tank or anyone" % text)


def sync_slots(plan):
    """A member that left the line-up frees its place; a member without a place gets one; a '#2.3' whose place has a
    member becomes that member's name in roles. (The launcher does not know the members' jobs: a new place
    takes anyone until the game saves the plan again.)"""
    for party in (1, 2, 3):
        slots, lined, seated = plan["slots"][party], plan["lineup"][party], set()
        for place in sorted(slots):
            slot = slots[place]
            name = slot.get("name")
            if name and name in lined and name not in seated:
                seated.add(name)
            elif name:
                del slot["name"]
                if slot.get("auto"):
                    del slots[place]
        for name in lined:
            if name in seated:
                continue
            open_any = [p for p in sorted(slots) if "name" not in slots[p] and not slots[p].get("job") and slots[p].get("need") in (None, "any")]
            free = [p for p in range(1, PARTY_ROOM[party] + 1) if p not in slots]
            other = [p for p in sorted(slots) if "name" not in slots[p]]
            if open_any:
                place = open_any[0]
            elif free:
                place = free[0]
                slots[place] = {"auto": True}
            elif other:
                place = other[0]
            else:
                continue
            slots[place]["name"] = name
            seated.add(name)

    def seated_in(w):
        m = re.match(r"^#(\d)\.(\d)$", w)
        slot = plan["slots"][int(m.group(1))].get(int(m.group(2))) if m else None
        return slot.get("name") if slot else None

    for role, names in list(plan["roles"].items()):
        out = []
        for w in names:
            name = seated_in(w) or w
            if name not in out:
                out.append(name)
        plan["roles"][role] = out


def slot_of(plan, name):
    for party in (1, 2, 3):
        for place, slot in plan["slots"][party].items():
            if slot.get("name") == name:
                return party, place
    return None


# (2026-12-17) the words a call can start with before its command: never a member's name
WHO_WORDS = set(ROLE_ORDER) | ROW_SKIP | {"party", "pt1", "pt2", "pt3", "1", "2", "3"} | {j.lower() for j in JOBS}
CALL_WORDS = set(ROW_WORDS) | {"join", "defend", "engage", "engagedist", "getup", "get", "raisewait", "weakness", "rest", "restfight", "tankpos",
                               "meleepos", "rangedpos", "spacing", "position", "range", "autoattack", "attack", "stop", "keep", "sleep",
                               "ready", "move", "2hr", "stand"}


def unnamed_call(call, known, words, slot_word):
    """A call without members' names: each is the place it stands for (slot12: party 1, place 2); None when there is none."""
    out, who = [], True
    toks = call.split()
    for i, tok in enumerate(toks):
        if who and tok in CALL_WORDS and not (tok in WHO_WORDS and i + 1 < len(toks)):
            who = False
        mark = i > 0 and toks[i - 1] in ("to", "layout", "tankpos")   # (a mark may have a member's name)
        name = not mark and (tok in known or (who and tok not in WHO_WORDS and tok not in words and not re.match(r"^slot\d\d$", tok)))
        if name:
            at = slot_word(tok)
            if at is None:
                return None
            tok = "slot" + re.sub(r"\D", "", at)
        out.append(tok)
    return " ".join(out)


def to_share(plan):
    """The plan as it is shared: no line-up, no names; roles name places; every place says what it needs."""
    share, _ = clean(as_table(plan), False)
    sync_slots(share)
    known = {w for party in (1, 2, 3) for w in plan["lineup"][party]}
    known |= {slot["name"] for party in (1, 2, 3) for slot in plan["slots"][party].values() if slot.get("name")}
    known |= {w for names in plan["roles"].values() for w in names if not w.startswith("#")}

    def slot_word(w):
        if w.startswith("#"):
            return w
        at = slot_of(share, w)
        if at is None:
            for party in (1, 2, 3):
                for place in range(1, PARTY_ROOM[party] + 1):
                    if at is None and place not in share["slots"][party]:
                        share["slots"][party][place] = {"auto": True, "name": w}
                        at = (party, place)
        return "#%d.%d" % at if at else None

    for role, names in list(share["roles"].items()):
        out = [s for s in (slot_word(w) for w in names) if s]
        if out:
            share["roles"][role] = out
        else:
            del share["roles"][role]
    # (2026-12-17) and so do the rows and the tactics' calls, as the game's own share: "koten meleepos side" leaves as "slot11 meleepos
    # side"; a macro line that names a member stays here
    words = set(share["partyNames"].values())

    def rows_without_names(rows):
        out = [unnamed_call(call, known, words, slot_word) for call in rows]
        return [call for call in out if call]

    share["defaultCalls"] = rows_without_names(share["defaultCalls"])
    for tactic in share["tactics"].values():
        tactic["on"] = rows_without_names(tactic["on"])
    share["macros"] = [text for text in share["macros"] if not known & set(re.findall(r"[a-z0-9]+", text.lower()))]
    for party in (1, 2, 3):
        for slot in share["slots"][party].values():
            slot.pop("name", None)
            slot.pop("auto", None)
            if slot.get("job"):
                slot.pop("need", None)
            else:
                slot.setdefault("need", "any")
            # (2026-12-14) a set of the player's own is in the game's Rule Set store, which the launcher does not read: such a
            # place is shared without it (uncarried() says how many); the game's own export carries the sets
            if isinstance(slot.get("rs"), dict) and slot["rs"].get("set") is None:
                del slot["rs"]
    share["lineup"] = None
    share["rsOn"] = None
    return share


def uncarried_note(plan):
    """What a share made here leaves out, as a sentence ('' when nothing)."""
    n = uncarried(plan)
    if not n:
        return ""
    return (" %d place%s name%s a Rule Set of yours, which only the game can put in a share: Squads menu, Plan tab, "
            "Share... (or !squad plan export)." % (n, "" if n == 1 else "s", "s" if n == 1 else ""))


def rs_text(plan, slot):
    """The Rule Set a place names, in words ('' when none)."""
    rs = (slot or {}).get("rs")
    if rs == "auto":
        return "built-in"
    if rs == "alliance":
        return "Stock Alliance"
    if isinstance(rs, dict) and rs.get("set") is not None:
        carried = plan.get("rulesets") or []
        n = rs["set"]
        return "%s (to add)" % carried[n - 1]["name"] if 1 <= n <= len(carried) else ""
    if isinstance(rs, dict):
        return rs.get("name") or "Rule Set %s" % rs.get("num")
    return ""


def uncarried(plan):
    """How many places name a set of the player's own, which a share made here leaves out."""
    return sum(1 for n in (1, 2, 3) for slot in plan["slots"][n].values()
               if isinstance(slot.get("rs"), dict) and slot["rs"].get("set") is None)


def _share_table(share):
    table = as_table(dict(share, lineup={1: [], 2: [], 3: []}))
    del table["lineup"]
    return table


# ---------------------------------------------------------------- share codes and share files
def check_number(text):
    h = 7
    for byte in text.encode("latin-1"):
        h = (h * 31 + byte) % 4294967291
    return "%08x" % h


def encode(share):
    """The share code of a shared plan (to_share)."""
    text = value_text({"format": FORMAT, "version": VERSION, "plan": _share_table(share)})
    payload = (check_number(text) + text).encode("latin-1")
    out = [PREFIX]
    for at in range(0, len(payload), 5):
        chunk = payload[at:at + 5]
        n = int.from_bytes(chunk, "big")
        digits = []
        for _ in range(DIGITS_FOR[len(chunk)]):
            n, d = divmod(n, 58)
            digits.append(ALPHABET[d])
        out.append("".join(reversed(digits)))
    code = "".join(out)
    if len(code) > MAX_CODE:
        raise PlanError("the plan is too large for a share code (%d characters, at most %d): share it as a file" % (len(code), MAX_CODE))
    return code


def decode(code):
    """The text inside a share code."""
    code = re.sub(r"\s+", "", str(code or ""))
    if len(code) > MAX_CODE:
        raise PlanError("the code is too long")
    if code[:2] != PREFIX[:2]:
        raise PlanError("this is not a plan share code (one starts with AP)")
    if code[:len(PREFIX)] != PREFIX:
        raise PlanError("this share code was made by a newer version")
    body = code[len(PREFIX):]
    if any(ch not in ALPHABET for ch in body):
        raise PlanError("the code has a character that does not belong in one")
    out = bytearray()
    for at in range(0, len(body), 7):
        chunk = body[at:at + 7]
        size = BYTES_FOR.get(len(chunk))
        if size is None:
            raise PlanError("the code was cut")
        n = 0
        for ch in chunk:
            n = n * 58 + ALPHABET.index(ch)
        if n >= 256 ** size:
            raise PlanError("the code was changed")
        out += n.to_bytes(size, "big")
    payload = out.decode("latin-1")
    text = payload[8:]
    if len(payload) < 9 or check_number(text) != payload[:8]:
        raise PlanError("the code was cut or changed (its check number is wrong)")
    return text


def parse(text):
    """A shared plan from a share code or a share file's text: (plan, what was left out). Raises PlanError."""
    text = str(text or "").strip()
    if not text:
        raise PlanError("there is nothing to import")
    if re.match(r"^[A-Za-z0-9]+$", re.sub(r"\s+", "", text)):
        text = decode(text)
    value = read_value(text)
    if not isinstance(value, dict) or value.get("format") != FORMAT or not isinstance(value.get("plan"), dict):
        raise PlanError("this is not a plan")
    if not _number(value.get("version")) or value["version"] > VERSION:
        raise PlanError("this plan was made by a newer version")
    plan, left = clean(value["plan"], False)
    plan["lineup"] = {1: [], 2: [], 3: []}
    for party in (1, 2, 3):
        for slot in plan["slots"][party].values():
            slot.pop("name", None)
            slot.pop("auto", None)
            if isinstance(slot.get("rs"), dict) and slot["rs"].get("set") is None:
                del slot["rs"]
            if slot.get("job"):
                slot.pop("need", None)
            else:
                slot.setdefault("need", "any")

    def there(w):
        m = re.match(r"^#(\d)\.(\d)$", w)
        return bool(m) and int(m.group(2)) in plan["slots"][int(m.group(1))]

    for role in list(plan["roles"]):
        plan["roles"][role] = [w for w in plan["roles"][role] if there(w)]
        if not plan["roles"][role]:
            del plan["roles"][role]
    return plan, left


def file_text(share):
    """The text of a share file, the same !squad plan export writes."""
    name = share.get("name")
    text = '{format="%s",version=%d,plan=%s}' % (FORMAT, VERSION, value_text(_share_table(share), 0, True))
    return "\n".join(["-- An alliance plan for XI: Forever Offline (%s). Import it in the launcher (Squad tab, Alliance plans), or put this" % (name or "no name"),
                      "-- file in the server folder %s and type: !squad plan import %s" % (SHARE_DIR.replace(os.sep, "/"), name or "<file name>"),
                      text, ""])


# ---------------------------------------------------------------- the saved plans: one file, one plan on each line
def data_path(server_dir):
    """The server's plan file. Raises PlanError without a server folder: a path of its own would be the launcher's folder."""
    if not server_dir or not os.path.isdir(server_dir):
        raise PlanError("the launcher has no server folder%s, so there are no plans to read or save" % (" (%s is not there)" % server_dir if server_dir else ""))
    return os.path.join(server_dir, DATA_FILE)


def read_store(server_dir):
    """{"entries": [{"owner", "name", "saved", "shared", "plan"}, ...], "bad": [line, ...], "working": [line, ...]}. A
    line that cannot be read is in "bad" (it is written back as a comment); a file that cannot be opened raises PlanError.
    "working" holds the server's own entries for the plan each character has in use (name "#working"): they are no saved
    plans, so they are not in "entries" (not listed, not counted towards the most a character may save), and each line
    is written back exactly as it was read."""
    store = {"entries": [], "bad": [], "working": [], "read": None}
    path = data_path(server_dir)
    if not os.path.exists(path):
        return store
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as problem:
        raise PlanError("cannot read %s: %s" % (path, problem))
    # (the file as it was read: write_store refuses to replace a file the map server changed since)
    store["read"] = raw
    text = raw.decode("latin-1")
    at, working_at = {}, {}

    def value(written):
        try:
            return read_value(written)
        except PlanError:
            return None

    def working(entry, written):
        """The line of a plan in use (also one an older launcher turned into a comment): kept as it is, the last one of
        a character counts, as the server reads it."""
        if not (isinstance(entry, dict) and entry.get("name") == WORKING and _number(entry.get("owner"))
                and isinstance(entry.get("plan"), dict)):
            return False
        owner = int(entry["owner"])
        if owner in working_at:
            store["working"][working_at[owner]] = written
        else:
            working_at[owner] = len(store["working"])
            store["working"].append(written)
        return True

    for raw_line in re.split(r"[\r\n]+", text):
        body = re.sub(r"[\s,]+$", "", raw_line.lstrip())
        unreadable = re.match(r"^-- unreadable: (.+)$", body)
        if body.startswith("{"):
            entry = value(body)
            if working(entry, body):
                continue
            name = word(entry.get("name")) if isinstance(entry, dict) else None
            if name and _number(entry.get("owner")) and isinstance(entry.get("plan"), dict):
                plan, _ = clean(entry["plan"], True)
                plan["name"] = name
                key = (entry["owner"], name)
                record = {"owner": int(entry["owner"]), "name": name, "saved": int(entry["saved"]) if _number(entry.get("saved")) else 0,
                          "shared": entry.get("shared") is True, "plan": plan}
                if key in at:
                    store["entries"][at[key]] = record
                else:
                    at[key] = len(store["entries"])
                    store["entries"].append(record)
            else:
                store["bad"].append(body)
        elif unreadable and not working(value(unreadable.group(1)), unreadable.group(1)):
            store["bad"].append(unreadable.group(1))
    return store


def store_text(store):
    lines = [HEADER]
    for entry in store["entries"]:
        table = {"owner": entry["owner"], "name": entry["name"], "saved": entry["saved"], "plan": as_table(entry["plan"])}
        if entry.get("shared"):
            table["shared"] = True
        lines.append(value_text(table) + ",")
    for written in store.get("working", []):
        lines.append(written + ",")
    for bad in store["bad"]:
        lines.append("-- unreadable: " + bad)
    lines.append("}\n")
    return "\n".join(lines)


class ChangedMeanwhile(PlanError):
    """The map server wrote the plan file after the launcher read it: nothing was written over it."""


def write_store(server_dir, store):
    """Writes the saved plans: a new file beside the old one, read back, the old one kept as .bak, then put in place.

    The map server writes the same file (alliance_plans.lua, its own .tmp). The launcher writes through a name of its own,
    and reads the file again just before it replaces it: when it is no longer what read_store read (store["read"]), the
    server changed it meanwhile and nothing is replaced (ChangedMeanwhile; the person does it again, on the new file)."""
    path = data_path(server_dir)
    text = store_text(store).encode("latin-1")
    tmp = path + ".launcher.tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "wb") as f:
            f.write(text)
        with open(tmp, "rb") as f:
            if f.read() != text:
                raise OSError("the new file did not read back")
        current = None
        if os.path.exists(path):
            with open(path, "rb") as f:
                current = f.read()
        if "read" in store and current != store["read"]:
            os.remove(tmp)
            raise ChangedMeanwhile("the game changed the plans while this was being saved; nothing was changed: do it again")
        if current is not None:
            with open(path + ".bak", "wb") as bak:
                bak.write(current)
        os.replace(tmp, path)
    except OSError as problem:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise PlanError("the plans could not be saved (%s); nothing was changed" % problem)


def saved(store, owner, name=None):
    """This character's plan of that name (or None); without a name, its plans in name order."""
    mine = [e for e in store["entries"] if e["owner"] == owner]
    if name is not None:
        return next((e for e in mine if e["name"] == name), None)
    return sorted(mine, key=lambda e: e["name"])


def in_use(store, owner):
    """(2026-12-16, plans) the name of the plan a character has in use in the game, or None. The game keeps it as its
    "#working" entry, a pointer {inUse = <name>} (an older game kept a whole plan there: no named plan is in use then)."""
    for written in store.get("working", []):
        try:
            entry = read_value(written)
        except PlanError:
            continue
        if isinstance(entry, dict) and _number(entry.get("owner")) and int(entry["owner"]) == owner:
            pointer = _table(entry.get("plan")).get("inUse")
            return word(pointer) if isinstance(pointer, str) else None
    return None


IN_USE = ("%s is the plan in use in the game, which changes it as you play: while the game runs, change it there (the "
          "Squads menu, Plan tab), or close the game first")


def keep(server_dir, owner, name, plan, shared=False, now=None, running=False):
    """Saves (plan) or deletes (plan None) one plan of a character: the file is read, that entry changed, and written.
    (2026-12-16, plans) running: the game runs; the plan it has in use is then read only here (both write the same file).
    General cannot be deleted."""
    name = word(name)
    if not name:
        raise PlanError("a plan name is one word of letters and digits, at most %d, and not a word of !squad plan" % NAME_MAX)
    store = read_store(server_dir)
    if running and in_use(store, owner) == name:
        raise PlanError(IN_USE % name)
    entry = saved(store, owner, name)
    if plan is None and name == GENERAL and entry is not None and entry["plan"].get("more", {}).get("general") is True:
        raise PlanError("General is everyone's first plan and cannot be deleted")
    # (code review 2026-12-15) a word of !squad plan is no name for a new plan; a plan that has it already ("default", saved
    # before it became a word) keeps it, as the game's save does
    if name in COMMAND_WORDS and entry is None:
        raise PlanError("a plan name is one word of letters and digits, at most %d, and not a word of !squad plan" % NAME_MAX)
    if plan is None:
        if entry is None:
            raise PlanError("there is no plan called %s" % name)
        store["entries"].remove(entry)
    else:
        if entry is None and len(saved(store, owner)) >= MAX_PLANS:
            raise PlanError("this character has %d saved plans, the most there can be: delete one first" % MAX_PLANS)
        plan = dict(plan, name=name)
        record = {"owner": owner, "name": name, "saved": int(now if now is not None else time.time()), "shared": bool(shared), "plan": plan}
        if entry is None:
            store["entries"].append(record)
        else:
            store["entries"][store["entries"].index(entry)] = record
    write_store(server_dir, store)


def rename(server_dir, owner, old, name, plan, shared=False, now=None, running=False):
    """(fix pass, 2026-12-16) Saves a plan under a new name and takes the old one away in ONE read and write: everything that
    could refuse (General, the plan in use while the game runs, a name taken, the old plan gone) is checked before anything
    is written, so a refusal never leaves a copy behind. General cannot be renamed."""
    old, name = word(old), word(name)
    if not name or (name in COMMAND_WORDS):
        raise PlanError("a plan name is one word of letters and digits, at most %d, and not a word of !squad plan" % NAME_MAX)
    store = read_store(server_dir)
    entry = saved(store, owner, old)
    if entry is None:
        raise PlanError("there is no plan called %s" % old)
    if old == GENERAL or entry["plan"].get("more", {}).get("general") is True:
        raise PlanError("General is everyone's first plan and keeps its name: Save it under another name to make a copy")
    if running and in_use(store, owner) in (old, name):
        raise PlanError(IN_USE % in_use(store, owner))
    if saved(store, owner, name) is not None:
        raise PlanError("There is a plan called %s already." % name)
    plan = dict(plan, name=name)
    record = {"owner": owner, "name": name, "saved": int(now if now is not None else time.time()), "shared": bool(shared), "plan": plan}
    store["entries"][store["entries"].index(entry)] = record
    write_store(server_dir, store)


class GameCheck:
    """(fix pass, 2026-12-16) "does the game run?" for the plans window: asked once in a few seconds (not a tasklist per
    click), and only an xi_map.exe of THIS install counts (its program file in the server folder) when the system says where
    a program runs from (Windows: QueryFullProcessImageNameW; elsewhere psutil). Where it cannot say, any xi_map counts, as
    before (core.is_running)."""
    KEEP = 3.0

    UNSURE = ("An xi_map.exe is running that could not be examined (no access to it): it may be this game. Close the game, "
              "or that program, to change the plan in use here.")

    def __init__(self, server_dir, fallback=None, clock=None, lister=None):
        self.server_dir = self.real(server_dir or "")
        self.fallback = fallback
        self.clock = clock or time.monotonic
        self.lister = lister or map_programs
        self.at, self.value, self.why = None, False, None

    @staticmethod
    def real(path):
        """A folder as it really is (a junction or a subst drive resolved), for comparing."""
        try:
            return os.path.normcase(os.path.realpath(os.path.abspath(path)))
        except OSError:
            return os.path.normcase(os.path.abspath(path))

    def __call__(self):
        t = self.clock()
        if self.at is not None and t - self.at < self.KEEP:
            return self.value
        self.at = t
        paths = None
        try:
            paths = self.lister()
        except Exception:
            paths = None
        self.why = None
        if paths is None:
            self.value = bool(self.fallback()) if self.fallback else False
        elif any(not p for p in paths):
            # (fix round 2) a running xi_map whose program file could not be read: it may be this game (fail closed)
            self.value, self.why = True, self.UNSURE
        else:
            self.value = any(self.real(p).startswith(self.server_dir + os.sep) for p in paths)
        return self.value


def map_programs():
    """The full paths of every running xi_map.exe, or None when this system cannot say. (fix round 2) Windows: the processes
    are listed by name (a snapshot, which needs no access to them); an xi_map.exe whose program file cannot be read is listed
    as "" (it may be this game)."""
    if os.name != "nt":
        try:
            import psutil
        except ImportError:
            return None
        out = []
        for proc in psutil.process_iter(["name", "exe"]):
            if (proc.info.get("name") or "").lower().startswith("xi_map"):
                out.append(proc.info.get("exe") or "")
        return out
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32")

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = kernel.CreateToolhelp32Snapshot(0x2, 0)   # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return None
    pids = []
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel.Process32FirstW(snap, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == "xi_map.exe":
                pids.append(entry.th32ProcessID)
            more = kernel.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snap)
    out = []
    for pid in pids:
        path = ""
        handle = kernel.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if handle:
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)
                if kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    path = buf.value
            finally:
                kernel.CloseHandle(handle)
        out.append(path)
    return out


def import_text(server_dir, owner, text, name=None):
    """Keeps a shared plan (a share code or a share file's text) among a character's saved plans. Returns the name it
    got and what was left out. An existing plan of that name is not replaced."""
    plan, left = parse(text)
    name = word(name) or plan.get("name")
    if not name:
        raise PlanError("the plan has no name: give it one")
    if saved(read_store(server_dir), owner, name) is not None:
        raise PlanError("there is a plan called %s already: import it under another name, or delete that one first" % name)
    keep(server_dir, owner, name, plan, shared=True)
    return name, left


def export_file(path, plan):
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(file_text(to_share(plan)))


# ---------------------------------------------------------------- what a person types in the editor
def summary(plan):
    """A few lines about a plan, for the list."""
    slots = [len(plan["slots"][n]) for n in (1, 2, 3)]
    marks = sum(len(z["marks"]) for z in plan["zones"].values())
    return "%d / %d / %d places, %d roles, %d marks in %d zones, %d tactics" % (
        slots[0], slots[1], slots[2], len(plan["roles"]), marks, len(plan["zones"]), len(plan["tactics"]))


def names_text(names):
    return ", ".join(names)


def parse_names(text):
    """A role's members from what a person types: names or places ('#2.3', also 'pt2 3' or '2.3'), in order."""
    out = []
    for part in re.split(r"[,;]+", str(text or "")):
        part = part.strip().lower()
        if not part:
            continue
        m = re.match(r"^(?:#|pt)?\s*([1-3])\s*[. ]\s*([1-6])$", part)
        name = "#%s.%s" % (m.group(1), m.group(2)) if m else who(part)
        if name is None:
            raise PlanError("%s is not a member's name or a place (#2.3 = party 2, place 3)" % part)
        if name not in out:
            out.append(name)
    return out[:18]


def keyed_text(table, joiner=": "):
    """{'air': 'ranged only'} as lines 'air: ranged only'; a list value as 'stun: a, b'."""
    out = []
    for key in sorted(table):
        v = table[key]
        out.append("%s%s%s" % (key, joiner, ", ".join(v) if isinstance(v, list) else v))
    return "\n".join(out)


def parse_keyed(text, lists, what):
    """Lines 'name: text' (lists False) or 'name: a, b, c' (lists True) into a table; the name is one word."""
    out = {}
    for raw_line in str(text or "").splitlines():
        if not raw_line.strip():
            continue
        name, _, rest = raw_line.partition(":")
        key = word(name.strip())
        if key is None:
            raise PlanError("%s: a %s name is one word of letters and digits (then a colon)" % (raw_line.strip()[:30], what))
        if lists:
            out[key] = [e for e in (line(p, 40) for p in rest.split(",")) if e][:MAX_LIST]
            out[key] = [e.lower() for e in out[key]]
        else:
            out[key] = line(rest, 80) or ""
    return out
