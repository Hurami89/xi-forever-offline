"""Hub characters on this PC (2026-12-24, Hurami: "bring one character from one platform we support to another").
No window code here: launcher_hubchar_gui.py is the window (Characters > Play on another device > My Hub characters).

A character made on a New 3DS or an Android phone lives on The Hub, under a profile. The device shows the profile's key
as a backup code (3ds/game/fox_core.c fox_backup, android .../BackupCode.java). With that code this PC is one more
device of the same profile:

  read_code, show_code     the backup code <-> the profile's key (the same code on every kind of device)
  roster                   the profile's characters
  ticket, visit_row        a one-time game sign-in for one of them; PLAY then starts the game on The Hub with it
  move_home, resume        the character leaves The Hub for good and becomes a character of this PC's world

Where it talks to: only the one official Hub in the kit's worlds.json (launcher_coop.handheld_site), over TLS, and the
server's key is checked against the link before a byte of the request is sent, as for an open world. The requests are
the ones a handheld sends (/3ds/v1/...); the Hub's side of them is not part of this kit.

What is kept on this PC: coop/hub-profile.json holds the profile's key and, while a move is under way, its journal.
The key is the whole proof of owning the profile, so it is never written to a log or shown in a message.

A move, step by step (move_home). Nothing is ever only in one place that could be lost:
  1. The Hub is asked what would stay behind, and this world is checked: same character layout, the name free.
  2. The Hub packs the character (the same file SAVE FOR ANOTHER PC makes) and sets it aside: it cannot be played
     there any more, and nothing about it is removed yet.
  3. The file is downloaded, checked against its size and SHA-256, and kept in the backups folder.
  4. The character is loaded into this world (launcher_passport.load_carry).
  5. Only then The Hub is told, and removes its copy. Until it hears that, it keeps the character set aside, and
     puts it back by itself after a week.
If anything fails before step 4 is done, The Hub is asked to put the character back. If this PC stops in the middle,
the journal says where it was, and resume() carries on (or takes the move back) at the next start of the launcher.
"""
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import socket
import ssl
import time

import launcher_coop as co
import launcher_passport as pp

BASE = "/3ds/v1/"
PROFILE_FILE = "hub-profile.json"            # in the kit's coop folder, beside the launcher's own key
NAME = re.compile(r"[A-Za-z]{3,15}")
HEX32, HEX64 = re.compile(r"[0-9a-f]{32}"), re.compile(r"[0-9a-f]{64}")
MODES = {0: "", 1: "Iron", 2: "Steel", 3: "Silver", 4: "Randomized", 6: "Era"}
REQUEST_MAX = 4096                           # the Hub reads no more than this
REPLY_MAX = 64 * 1024                        # an ordinary answer (the Hub's own limit is 16 KB)
PART_REPLY_MAX = 512 * 1024                  # one part of a character file
MOVE_MAX = pp.OPEN_PASSPORT_BYTES            # a character file larger than this is not one
PARTS_MAX = 128
SLOW_TRIES, SLOW_WAIT = 12, 6                # "slow down" while a file is fetched: wait and ask again

# ----- the backup code (as fox_core.c and BackupCode.java: 32 key bytes and a CRC-24, base 32, 14 groups of four) -----
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_PREFIX = "XIFOHUB:"                     # what the QR code of a handheld holds in front of the code
KEY_BYTES, CODE_BYTES = 32, 35
CODE_CHARS = CODE_BYTES * 8 // 5


def _crc24(data):
    crc = 0xB704CE
    for byte in data:
        crc ^= byte << 16
        for _bit in range(8):
            crc = ((crc << 1) ^ 0x864CFB) & 0xFFFFFF if crc & 0x800000 else crc << 1
    return crc


def show_code(token):
    """The backup code of a profile's key (64 hex digits), or None."""
    if not isinstance(token, str) or not HEX64.fullmatch(token):
        return None
    key = bytes.fromhex(token)
    data = key + _crc24(key).to_bytes(3, "big")
    number = int.from_bytes(data, "big")
    digits = [CODE_ALPHABET[(number >> (5 * (CODE_CHARS - 1 - i))) & 31] for i in range(CODE_CHARS)]
    return "-".join("".join(digits[i:i + 4]) for i in range(0, CODE_CHARS, 4))


def read_code(text):
    """The profile's key in a typed or pasted backup code, or None. Spaces, dashes, small letters, O for 0, I or L for 1
    and the QR code's prefix are fine; a code with a typing mistake in it is refused (its check digits do not fit)."""
    if not isinstance(text, str):
        return None
    text = text.strip()
    if text[:len(CODE_PREFIX)].upper() == CODE_PREFIX:
        text = text[len(CODE_PREFIX):]
    number, count = 0, 0
    for char in text.upper():
        if char in " -\r\n\t":
            continue
        char = "0" if char == "O" else "1" if char in "IL" else char
        digit = CODE_ALPHABET.find(char)
        if digit < 0 or count == CODE_CHARS:
            return None
        number, count = number << 5 | digit, count + 1
    if count != CODE_CHARS:
        return None
    data = number.to_bytes(CODE_BYTES, "big")
    if _crc24(data[:KEY_BYTES]) != int.from_bytes(data[KEY_BYTES:], "big"):
        return None
    return data[:KEY_BYTES].hex()


# ----- what can go wrong, in words a player can read -----
SAY = {
    "unreachable": "The Hub could not be reached. Check this PC's internet connection and try again.",
    "timeout": "The Hub did not answer in time. Try again.",
    "pin": "That server did not show The Hub's key, so nothing was sent. Update the launcher and try again.",
    "reply": "The Hub sent an answer this launcher does not understand. Update the launcher and try again.",
    "request": "The launcher could not make that request.",
    "no_hub": "This launcher has no link to The Hub. Update the launcher and try again.",
    "off": "The Hub is not taking sign-ins from devices right now. Try again later.",
    "code": "That is not a backup code. It has 56 letters and digits, in 14 groups of four. Check it against the device.",
    "invalid_device": "The Hub does not know this backup code. Check it against the device that shows it.",
    "unauthorized": "The Hub does not know this backup code. Check it against the device that shows it.",
    "account_online": "A character of this profile is in the game on another device. Log out there first.",
    "character_unavailable": "That character can't be used: it has fallen, or it is not on this profile any more.",
    "account_conflict": "The Hub can't open this profile right now. Please tell us in Discord.",
    "account_unavailable": "The Hub can't open this profile right now. Please tell us in Discord.",
    "closed": "The Hub is closed right now. Try again later.",
    "wrong_hub": "The Hub is closed right now. Try again later.",
    "private_world": "The Hub is private right now, so devices can't sign in.",
    "unavailable": "The Hub does not take requests from this connection.",
    "slow_down": "That was a lot of requests in a short time. Wait a minute and try again.",
    "maintenance": "The Hub is being worked on. Try again later.",
    "hub_only": "The Hub is being worked on. Try again later.",
    "hub_policy_unavailable": "The Hub is being worked on. Try again later.",
    "disabled": "The Hub is being worked on. Try again later.",
    "resident_storage_unavailable": "The Hub had a problem with its database. Try again in a moment.",
    "busy": "The Hub had a problem. Try again in a moment.",
    "unknown_route": "The Hub can't do that yet. It needs its next update.",
    "moves_disabled": "Moving a character home is switched off on The Hub right now.",
    "move_pending": "Another character of this profile is on its way to a PC. Finish or cancel that move first.",
    "version": "The Hub and this PC store characters differently (they are on different versions). Update this PC, or "
               "wait until The Hub has its update, then try again.",
    "holdings": "The character has things on The Hub that can't travel. Look at the list and choose again.",
    "too_large": "This character's file is too large to move this way. Please tell us in Discord.",
    "unknown_move": "The Hub has no such move any more.",
    "move_cancelled": "That move was cancelled on The Hub.",
    "move_done": "That move is already finished.",
    "bad_checksum": "The file that arrived is not the one The Hub packed. Nothing was changed. Try again.",
}


class HubError(Exception):
    """A request that did not work. code is The Hub's own short word ("account_online") or one of this module's."""

    def __init__(self, code, status=0):
        super().__init__(code)
        self.code, self.status = str(code), int(status or 0)

    def __str__(self):
        if self.code in SAY:
            return SAY[self.code]
        if self.code == "http":
            return f"The Hub answered with an error ({self.status}). Try again shortly."
        return "The Hub said: " + self.code.replace("_", " ") + "."


class MoveBlocked(Exception):
    """This world cannot take the character as things are. The text says what to do."""


# ----- talking to The Hub -----
def hub_site(kit):
    """The official Hub's address, port and key (worlds.json of the kit), or HubError."""
    site = co.handheld_site(kit)
    if not site or not site.get("pin"):
        raise HubError("no_hub")
    return site


def _post_tls(site, path, body, token, timeout, limit):
    """One request over TLS. The Hub's certificate is its own, so it is checked against the key in the kit's link
    before the request (with the profile's key in it) is sent. Never through a proxy."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    conn = http.client.HTTPSConnection(site["address"], int(site["port"]), timeout=timeout, context=context)
    try:
        conn.connect()
        seen = co.der_fingerprint(conn.sock.getpeercert(binary_form=True))
        if not seen or not hmac.compare_digest(seen, site["pin"]):
            raise HubError("pin")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        conn.request("POST", path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read(limit + 1)
    finally:
        conn.close()


def ask(site, route, token=None, body=None, post=None, timeout=25, limit=REPLY_MAX):
    """One request to The Hub; the answer as a dict. HubError says why not. post: a stand-in for the connection (tests)."""
    raw = json.dumps({} if body is None else body, separators=(",", ":")).encode("utf-8")
    if len(raw) > REQUEST_MAX or (token is not None and not HEX64.fullmatch(str(token))):
        raise HubError("request")
    try:
        status, data = (post or _post_tls)(site, BASE + route, raw, token, timeout, limit)
    except HubError:
        raise
    except (socket.timeout, TimeoutError):
        raise HubError("timeout") from None
    except (OSError, ssl.SSLError, http.client.HTTPException):
        raise HubError("unreachable") from None
    if len(data) > limit:
        raise HubError("reply")
    try:
        reply = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeError):
        reply = None
    if status != 200:
        code = reply.get("code") if isinstance(reply, dict) else None
        if isinstance(code, str) and re.fullmatch("[a-z0-9_]{1,40}", code):
            raise HubError(code, status)
        raise HubError("off" if status in (403, 404) and not data else "http", status)
    if not isinstance(reply, dict) or reply.get("ok") is not True:
        raise HubError("reply")
    return reply


def _whole(value, low, high):
    return type(value) is int and low <= value <= high


def roster(site, token, post=None):
    """The profile's characters on The Hub: {"slots": n, "characters": [{charid, name, mode, job, dead, kind}]}.
    kind is the mode in words ("Iron", "Randomized, Perma", "Era Plus"; "" for a regular character)."""
    reply = ask(site, "resident/list", token, post=post)
    rows, slots = reply.get("characters"), reply.get("slots")
    if not isinstance(rows, list) or len(rows) > 16 or not _whole(slots, 1, 16):
        raise HubError("reply")
    found = []
    for row in rows:
        if not isinstance(row, dict) or not _whole(row.get("charid"), 1, pp.BOT_CHAR_BASE - 1) \
                or not isinstance(row.get("name"), str) or not NAME.fullmatch(row["name"]) \
                or row.get("mode") not in MODES or type(row.get("mode")) is not int or not _whole(row.get("job"), 1, 255):
            raise HubError("reply")
        mode = row["mode"]
        kind = MODES[mode]
        if mode == 4 and row.get("perma") is True:
            kind = "Randomized, Perma"
        elif mode == 6 and row.get("plus") is True:
            kind = "Era Plus"
        found.append({"charid": row["charid"], "name": row["name"], "mode": mode, "job": row["job"],
                      "dead": row.get("dead") is True, "kind": kind})
    return {"slots": slots, "characters": found}


def job_name(job):
    return pp.JOBS[job] if 0 < job < len(pp.JOBS) else "?"


def ticket(site, token, charid, post=None):
    """A one-time game sign-in for one of the profile's characters: {address, login, password, fingerprint}. The Hub
    makes a new password each time, so an older ticket stops working. The answer must name The Hub itself."""
    if not _whole(charid, 1, pp.BOT_CHAR_BASE - 1):
        raise HubError("request")
    game = ask(site, "resident/play", token, {"charid": charid}, post=post).get("game")
    if not isinstance(game, dict) or game.get("address") != site["address"] or game.get("fingerprint") != site["pin"] \
            or not isinstance(game.get("login"), str) or not re.fullmatch("ds[0-9a-f]{14}", game["login"]) \
            or not isinstance(game.get("password"), str) or not re.fullmatch("[A-Za-z0-9]{16}", game["password"]):
        raise HubError("reply")
    return {key: game[key] for key in ("address", "login", "password", "fingerprint")}


def visit_row(site, name, game):
    """What the launcher's PLAY takes to start the game in another world (launcher_gui launch_visit): here The Hub,
    with a profile's ticket in place of a visitor's own key, and nobody to bring home afterwards."""
    return {"name": name, "charid": 0, "resident": True,
            "host": {"address": game["address"], "login": game["login"], "ticket": game["password"],
                     "fingerprint": game["fingerprint"], "world": {"name": site.get("world") or "The Hub"}, "arrived": True}}


# ----- what this PC keeps -----
def _state_path(kit):
    return os.path.join(kit, "coop", PROFILE_FILE)


def load_state(kit):
    """{"token": the profile's key or "", "move": the journal of a move under way or None}."""
    try:
        with open(_state_path(kit), encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        found = {}
    found = found if isinstance(found, dict) else {}
    token = found.get("token")
    move = found.get("move")
    return {"token": token if isinstance(token, str) and HEX64.fullmatch(token) else "",
            "move": move if _journal_ok(move) else None}


def save_state(kit, state):
    path = _state_path(kit)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"token": state.get("token") or "", "move": state.get("move")}, handle, indent=1)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    if os.name != "nt":
        os.chmod(path + ".part", 0o600)
    os.replace(path + ".part", path)


def forget(kit):
    """Takes the profile's key off this PC (the profile itself stays on The Hub). Refused while a move is under way:
    without the key this PC could neither finish it nor take it back."""
    if load_state(kit)["move"]:
        raise MoveBlocked("A move to this PC is not finished yet. Finish or cancel it first.")
    try:
        os.remove(_state_path(kit))
    except FileNotFoundError:
        pass


# ----- moving a character home -----
def _move(found):
    """A move as The Hub describes it, checked field by field."""
    if not isinstance(found, dict) or not isinstance(found.get("moveId"), str) or not HEX32.fullmatch(found["moveId"]) \
            or not _whole(found.get("charid"), 1, pp.BOT_CHAR_BASE - 1) \
            or not isinstance(found.get("name"), str) or not NAME.fullmatch(found["name"]) \
            or not _whole(found.get("size"), 1, MOVE_MAX) or not _whole(found.get("parts"), 1, PARTS_MAX) \
            or not isinstance(found.get("sha256"), str) or not HEX64.fullmatch(found["sha256"]):
        raise HubError("reply")
    return {key: found[key] for key in ("moveId", "charid", "name", "size", "parts", "sha256")}


def _journal_ok(move):
    try:
        _move(move)
    except HubError:
        return False
    return move.get("state") in ("offered", "loading", "loaded", "cancel")


def move_status(site, token, post=None):
    """The move that is under way for this profile (a dict), or None."""
    found = ask(site, "resident/move/status", token, post=post).get("pending")
    return None if found is None else _move(found)


def move_check(site, token, charid, post=None):
    """Before a move: {"name", "created", "schema", "left": {...}}. created is when the character was made (text);
    schema is how The Hub stores characters; left counts what cannot travel and would stay behind:
    auctions, delivery, own_trove, bags (lost with the character) and trove with last (the profile's Trove keeps them)."""
    if not _whole(charid, 1, pp.BOT_CHAR_BASE - 1):
        raise HubError("request")
    reply = ask(site, "resident/move/check", token, {"charid": charid}, post=post)
    left = reply.get("left")
    if not isinstance(reply.get("name"), str) or not NAME.fullmatch(reply["name"]) \
            or not isinstance(reply.get("created"), str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", reply["created"]) \
            or not isinstance(reply.get("schema"), str) or not re.fullmatch("[0-9a-f]{24}", reply["schema"]) \
            or not isinstance(left, dict):
        raise HubError("reply")
    counts = {}
    for key in ("auctions", "delivery", "own_trove", "bags", "trove"):
        if not _whole(left.get(key, 0), 0, 10 ** 9):
            raise HubError("reply")
        counts[key] = left.get(key, 0)
    counts["last"] = left.get("last") is True
    return {"name": reply["name"], "created": reply["created"], "schema": reply["schema"], "left": counts}


def left_behind(left):
    """(lost, kept): two lists of plain phrases for what a move leaves on The Hub. lost goes with the character's
    removal; kept stays in the profile's Trove for its other Hub characters."""
    def count(n, one, many):
        return f"{n} {one if n == 1 else many}"
    lost = []
    if left.get("auctions"):
        lost.append(count(left["auctions"], "auction house listing that has not sold", "auction house listings that have not sold"))
    if left.get("delivery"):
        lost.append(count(left["delivery"], "item in the delivery box", "items in the delivery box"))
    if left.get("own_trove"):
        lost.append(count(left["own_trove"], "stack in the character's own Trove", "stacks in the character's own Trove"))
    if left.get("bags"):
        lost.append(count(left["bags"], "stack in squad mates' bags", "stacks in squad mates' bags"))
    kept = []
    if left.get("trove"):
        kept.append(count(left["trove"], "stack", "stacks") + " in the profile's Trove"
                    + (" (no other Hub character is left to reach them until you make one)" if left.get("last") else ""))
    return lost, kept


def move_offer(site, token, charid, schema, leave=False, post=None):
    """The Hub packs the character and sets it aside. Asking again for the same character returns the same move."""
    reply = ask(site, "resident/move/offer", token, {"charid": charid, "schema": schema, "leave": bool(leave)}, post=post,
                timeout=60)
    move = _move(reply.get("move"))
    if move["charid"] != charid:
        raise HubError("reply")
    return move


def move_fetch(site, token, move, post=None, progress=None, sleep=time.sleep):
    """The character file of a move, whole: every part, then its size and SHA-256 against what The Hub said."""
    data = b""
    for part in range(move["parts"]):
        for attempt in range(SLOW_TRIES):
            try:
                reply = ask(site, "resident/move/part", token, {"moveId": move["moveId"], "part": part}, post=post,
                            limit=PART_REPLY_MAX)
                break
            except HubError as problem:
                if problem.code != "slow_down" or attempt + 1 == SLOW_TRIES:
                    raise
                sleep(SLOW_WAIT)
        try:
            piece = base64.b64decode(reply.get("data"), validate=True)
        except (TypeError, ValueError):
            raise HubError("reply") from None
        data += piece
        if not piece or len(data) > move["size"]:
            raise HubError("bad_checksum")
        if progress:
            progress(len(data), move["size"])
    if len(data) != move["size"] or hashlib.sha256(data).hexdigest() != move["sha256"]:
        raise HubError("bad_checksum")
    return data


def move_done(site, token, move, post=None):
    """This PC has the character: The Hub removes its copy. Safe to send again."""
    ask(site, "resident/move/done", token, {"moveId": move["moveId"], "sha256": move["sha256"]}, post=post, timeout=60)


def move_cancel(site, token, move, post=None):
    """The Hub puts the character back as it was. Safe to send again."""
    ask(site, "resident/move/cancel", token, {"moveId": move["moveId"]}, post=post, timeout=60)


def _created(passport):
    """When the character in a file was made, as 'YYYY-MM-DD HH:MM:SS' ('' when the file does not say)."""
    return pp._trove_created(passport["tables"]) or ""


def _home_copy(conn, name):
    """(charid, account id, creation time as text, play time) of the character with this name in this world, or None.
    Bot players and deleted characters do not count: a bot gets another name on arrival, a deleted one holds none.
    Two characters with one name that were made in the same second are one character: the copy an earlier move (or a
    file from another PC) left here."""
    cur = conn.cursor()
    try:
        row = pp._one(cur, "SELECT charid, accid, timecreated, playtime FROM chars WHERE charname = ? AND accid > 0 AND accid < ? "
                           "LIMIT 1", (name, pp.BOT_ACCOUNT_BASE))
        return (int(row[0]), int(row[1]), str(row[2])[:19], int(row[3] or 0)) if row else None
    finally:
        cur.close()
        conn.rollback()


def home_ready(conn, kit, check):
    """Can this world take the character The Hub described? MoveBlocked says why not. Returns True when a copy of this
    very character (same name, made at the same moment) is already here from an earlier move that was not finished:
    the load puts the newer one over it, after a backup."""
    try:
        import launcher_trove
        pending = launcher_trove.restore_pending(kit) is not None
    except Exception:
        pending = False
    if pending:
        raise MoveBlocked("A restore of this world's database was interrupted. Finish it first (Characters > Finish the "
                          "interrupted restore), then move the character.")
    if pp.schema_signature(conn) != check["schema"]:
        try:                                  # (as a visit does: an updated world whose server has not started since)
            pp.finish_server_columns(conn)
        except Exception:
            pass
        if pp.schema_signature(conn) != check["schema"]:
            raise MoveBlocked(str(HubError("version")) + " If both are up to date, press PLAY once in your own world, "
                              "close the game, and try again.")
    here = _home_copy(conn, check["name"])
    if here is not None:
        if here[2] != check["created"]:
            raise MoveBlocked(f"A character named {check['name']} is already in this PC's world. Rename or delete it first "
                              f"(the Play page's character cards), then move {check['name']} home.")
        return True
    cur = conn.cursor()
    try:
        pp._player_account(cur)
    except pp.PassportError as problem:
        raise MoveBlocked(str(problem).replace("then load the file again", "then move the character again")) from None
    finally:
        cur.close()
        conn.rollback()
    return False


def _keep_file(kit, name, data):
    """The character file, kept in the backups folder whatever happens next. Returns its path."""
    folder = os.path.join(kit, "backups")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{name}-from-the-hub-{time.strftime('%Y%m%d-%H%M%S')}{pp.CARRY_EXT}")
    with open(path + ".part", "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(path + ".part", path)
    return path


def _here(connect, name):
    conn = connect()
    try:
        return _home_copy(conn, name)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _went_through(connect, journal):
    """This PC stopped while it was loading the character (the journal says "loading"). Did that load go through?
    True when the character is in this world and is not just the copy that was here before the load began: its play
    time is no longer what it was then (the load put the file's in, and the player may have played it since). Then
    nothing is put over it again. Not knowing (the database does not answer) raises, and nothing is done."""
    if journal["state"] != "loading" or not journal.get("created"):
        return False
    here = _here(connect, journal["name"])
    return here is not None and here[2] == journal["created"] and here[3] != journal.get("was")


def _kept(journal):
    """The character file fetched before, when it is still in the backups folder and whole."""
    try:
        with open(journal["file"], "rb") as handle:
            data = handle.read(MOVE_MAX + 1)
    except (KeyError, TypeError, OSError):
        return None
    return data if len(data) == journal["size"] and hashlib.sha256(data).hexdigest() == journal["sha256"] else None


def _load(kit, journal, data, connect, stopped):
    """Step 4: the file into this world. Returns load_carry's result."""
    conn = connect()
    try:
        cur = conn.cursor()
        try:                                  # a deleted character that still holds the name: freed as the game frees it
            cur.execute("UPDATE chars SET charname = CONCAT('_', charid) WHERE charname = ? AND accid = 0", (journal["name"],))
            conn.commit()
        finally:
            cur.close()
        return pp.load_carry(conn, data, backup_dir=os.path.join(kit, "backups"), stopped=stopped)
    finally:
        try:                                  # (the load is written by now: a close that fails must not undo the move)
            conn.close()
        except Exception:
            pass


def _finish(cfg, kit, site, token, journal, connect, post, say, stopped, progress=None):
    """Steps 3 to 5 for a move The Hub has packed. Returns {"name", "outcome", ...} for the message:
    outcome "moved" (all done), "unconfirmed" (the character is here; The Hub hears of it at the next start),
    "both" (it is here, and The Hub had already put its own copy back)."""
    state = {"token": token, "move": journal}
    result = {}
    if journal["state"] != "loaded" and not _went_through(connect, journal):
        try:
            data = _kept(journal) if journal["state"] == "loading" else None
            if data is None:
                say(f"Fetching {journal['name']} from The Hub...")
                data = move_fetch(site, token, journal, post=post, progress=progress)
            passport = pp.read_carry(data)
            if passport["name"] != journal["name"]:
                raise HubError("reply")
            journal["created"] = _created(passport)
            here = _here(connect, journal["name"])
            if here is not None and here[2] != journal["created"]:
                raise MoveBlocked(f"A character named {journal['name']} is already in this PC's world. Rename or delete it "
                                  f"first, then move {journal['name']} home.")
            if not _kept(journal):
                journal["file"] = _keep_file(kit, journal["name"], data)
            # Written down before the load: which copy (if any) was here, so a PC that stops now knows afterwards
            # whether the load went through (_went_through).
            journal.update(state="loading", was=here[3] if here else -1)
            save_state(kit, state)
            say(f"Putting {journal['name']} into this world...")
            result = _load(kit, journal, data, connect, stopped)
        except Exception:
            try:                                      # nothing was loaded: The Hub puts the character back
                move_cancel(site, token, journal, post=post)
                state["move"] = None
            except HubError as problem:
                if problem.code in ("unknown_move", "move_cancelled"):
                    state["move"] = None
                else:
                    journal["state"] = "cancel"       # asked again at the next start
            save_state(kit, state)
            raise
    if journal["state"] != "loaded":
        journal["state"] = "loaded"
        save_state(kit, state)
    out = {"name": journal["name"], "file": journal.get("file"), "new": result.get("new", True),
           "notes": list(result.get("notes") or []), "backup": result.get("backup")}
    try:
        move_done(site, token, journal, post=post)
    except HubError as problem:
        if problem.code in ("move_cancelled", "unknown_move"):     # The Hub gave up waiting and put its copy back
            state["move"] = None
            save_state(kit, state)
            return dict(out, outcome="both")
        return dict(out, outcome="unconfirmed", why=str(problem))
    state["move"] = None
    save_state(kit, state)
    return dict(out, outcome="moved")


def move_home(cfg, kit, charid, leave=False, connect=None, post=None, say=None, stopped=True, progress=None):
    """Moves one of the profile's characters from The Hub into this PC's world, for good. The game must be closed
    (stopped=True tells the load that no server runs here). Raises HubError or MoveBlocked when it cannot start, and
    whatever stopped it later, after The Hub was asked to put the character back."""
    say = say or (lambda text: None)
    connect = connect or (lambda: pp.connect(cfg))
    site = hub_site(kit)
    state = load_state(kit)
    token = state["token"]
    if not token:
        raise HubError("code")
    if state["move"]:
        raise HubError("move_pending")
    check = move_check(site, token, charid, post=post)
    conn = connect()
    try:
        home_ready(conn, kit, check)
    finally:
        conn.close()
    lost, _stays = left_behind(check["left"])
    if lost and not leave:
        raise HubError("holdings")
    say(f"The Hub is packing {check['name']}...")
    move = move_offer(site, token, charid, check["schema"], leave=leave, post=post)
    journal = dict(move, state="offered", created=check["created"], at=int(time.time()))
    save_state(kit, {"token": token, "move": journal})
    return _finish(cfg, kit, site, token, journal, connect, post, say, stopped, progress)


def adopt(kit, pending):
    """A move The Hub knows of and this PC does not (its journal was lost, or it was started on another PC): written
    down here, so that resume() can finish it or cancel() can take it back."""
    state = load_state(kit)
    if state["move"] is None:
        state["move"] = dict(_move(pending), state="offered", created="", at=int(time.time()))
        save_state(kit, state)
    return state["move"]


def cancel(cfg, kit, post=None, connect=None):
    """Takes back a move that has not been loaded here yet: The Hub puts the character back. Returns its name."""
    site = hub_site(kit)
    state = load_state(kit)
    journal = state["move"]
    if not journal:
        return None
    if journal["state"] == "loaded" or _went_through(connect or (lambda: pp.connect(cfg)), journal):
        raise MoveBlocked(f"{journal['name']} is already in this PC's world, so the move can only be finished.")
    try:
        move_cancel(site, state["token"], journal, post=post)
    except HubError as problem:
        if problem.code not in ("unknown_move", "move_cancelled"):
            raise
    state["move"] = None
    save_state(kit, state)
    return journal["name"]


def resume(cfg, kit, connect=None, post=None, say=None, stopped=True, progress=None):
    """A move that was cut short: carried on from where its journal says it was, or taken back when that was what was
    left to do. Returns None when there is nothing to do, else {"name", "outcome", ...} as _finish, or outcome
    "cancelled" (the character is on The Hub as before)."""
    say = say or (lambda text: None)
    connect = connect or (lambda: pp.connect(cfg))
    state = load_state(kit)
    journal, token = state["move"], state["token"]
    if not journal or not token:
        return None
    site = hub_site(kit)
    if journal["state"] == "cancel":
        name = cancel(cfg, kit, post=post)
        return {"name": name, "outcome": "cancelled"}
    try:
        return _finish(cfg, kit, site, token, journal, connect, post, say, stopped, progress)
    except HubError as problem:
        if problem.code in ("unknown_move", "move_cancelled") and load_state(kit)["move"] is None:
            return {"name": journal["name"], "outcome": "cancelled"}       # The Hub had put it back already
        raise
