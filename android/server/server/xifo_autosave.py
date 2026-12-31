#!/usr/bin/env python3
"""(1.19) Save and load players' characters as passports (the co-op format), and choose a default character.

  xifo_autosave.py list                   the players' characters on this server; the default is marked, online ones too
  xifo_autosave.py select <charid|name>   the default character (save and load use it when none is given)
  xifo_autosave.py save [charid]          save one character now (default: the selected one)
  xifo_autosave.py load <file>            put a saved character back over the same character (server stopped)
  xifo_autosave.py read <file>            print a save as base64 (the app copies it to Google Drive)
  xifo_autosave.py write <file> <base64>  store a save in the save folder (the app copies it from Google Drive)
  xifo_autosave.py tick                   the watcher: save every character that logged off since the last tick
  xifo_autosave.py tick-halt              at halt: save every character that was logged in at the last tick
  xifo_autosave.py status                 the folder, the default character, and the saves
  xifo_autosave.py json                   the same as list and status, as JSON for the XIFO Server app

Saves go to /mnt/xifo-characters (the save folder on the phone) as carry files, the same .xichar files the PC
client loads and saves: <name>-<charid>.xichar, and the save before it is kept as <name>-<charid>.previous.xichar.
Older .xifo backups in the folder still show and still restore. Visitors' and bot players' characters are never saved here.
"""
import base64
import json
import os
import subprocess
import sys

LIB = "/usr/local/lib/xifo"
sys.path.insert(0, LIB)
import xifo_chars as xc  # connect(), visitors(), BOT_ACCOUNT_BASE, KIT

SAVES = os.environ.get("XIFO_CHAR_SAVES", "/mnt/xifo-characters")
STATE = os.environ.get("XIFO_STATE", "/root/xifo-state")
EXT = ".xichar"          # the PC client's carry file (new saves)
OLD_EXT = ".xifo"        # the phone's earlier backup files (still listed and restored)
SAVE_EXTS = (EXT, OLD_EXT)
SELECTED = os.path.join(STATE, "autosave-selected.txt")
ONLINE = os.path.join(STATE, "autosave-online.json")


def passport():
    sys.path.insert(0, xc.KIT)
    import launcher_passport as pp
    return pp


def server_running():
    return subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True).returncode == 0


def players(cur):
    """(charid, name, login) of the players' characters: not a bot's, not a visitor's, not a deleted one."""
    guest_chars, guest_logins = xc.visitors(cur)
    cur.execute("SELECT c.charid, c.charname, a.login FROM chars c JOIN accounts a ON a.id = c.accid "
                "WHERE c.accid > 0 AND c.accid < ? AND c.charname NOT LIKE '\\_%' ORDER BY c.charname",
                (xc.BOT_ACCOUNT_BASE,))
    return [(int(c), n, l) for c, n, l in cur.fetchall()
            if int(c) not in guest_chars and str(l).lower() not in guest_logins]


def online_ids(cur, plist):
    wanted = {p[0] for p in plist}
    cur.execute("SELECT DISTINCT charid FROM accounts_sessions")
    return {int(r[0]) for r in cur.fetchall() if int(r[0]) in wanted}


def load_online():
    try:
        with open(ONLINE) as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def store_online(ids):
    os.makedirs(STATE, exist_ok=True)
    with open(ONLINE + ".tmp", "w") as f:
        json.dump(sorted(ids), f)
    os.replace(ONLINE + ".tmp", ONLINE)


def read_selected():
    try:
        with open(SELECTED) as f:
            value = f.read().split()
        return int(value[0]) if value else None
    except (OSError, ValueError):
        return None


def file_name(name, charid):
    safe = "".join(ch for ch in name if ch.isalnum() or ch in "-_") or "character"
    return "%s-%d%s" % (safe, charid, EXT)


def is_save_file(name):
    return name.endswith(SAVE_EXTS) and ".previous." not in name


def previous_of(path):
    ext = next(e for e in SAVE_EXTS if path.endswith(e))
    return path[:-len(ext)] + ".previous" + ext


def check_save_name(name):
    """A save's file name in the save folder: no folders, ends in .xichar (or an older .xifo)."""
    if not name or os.sep in name or name.startswith(".") or not name.endswith(SAVE_EXTS):
        raise SystemExit("That is not a save file: %s" % name)
    return name


def save(conn, charid, stopped=False):
    """Writes one character's carry file to the folder; returns (name, path). Keeps the save before it.
    stopped=True: the server is not running, so a session row left behind means nothing."""
    cur = conn.cursor()
    cur.execute("SELECT charname FROM chars WHERE charid = ?", (charid,))
    row = cur.fetchone()
    cur.close()
    conn.rollback()
    if row is None:
        raise ValueError("no character with number %d" % charid)
    name = row[0]
    data = passport().save_carry(conn, charid, stopped=stopped)
    os.makedirs(SAVES, exist_ok=True)
    path = os.path.join(SAVES, file_name(name, charid))
    if os.path.exists(path):
        os.replace(path, previous_of(path))
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return name, path


def tick(halt=False):
    conn = xc.connect()
    try:
        cur = conn.cursor()
        plist = players(cur)
        now = online_ids(cur, plist)
        cur.close()
        conn.rollback()
        before = load_online()
        gone = before if halt else before - now
        for charid in sorted(gone):
            try:
                name, path = save(conn, charid, stopped=halt)
                print("%s logged off: saved to %s" % (name, path))
            except Exception as e:
                print("could not save character %d: %s" % (charid, e))
        store_online(set() if halt else now)
    finally:
        conn.close()


def list_chars():
    conn = xc.connect()
    try:
        cur = conn.cursor()
        plist = players(cur)
        now = online_ids(cur, plist)
        cur.close()
        conn.rollback()
    finally:
        conn.close()
    chosen = read_selected()
    if not plist:
        print("No players' characters on this server yet.")
    for charid, name, login in plist:
        mark = "*" if charid == chosen else " "
        state = "online" if charid in now else "offline"
        print("%s %4d  %-16s  account %-16s  %s" % (mark, charid, name, login, state))
    print("* = the default character (xifo_autosave.py select <number or name>)")


def select(arg):
    conn = xc.connect()
    try:
        cur = conn.cursor()
        plist = players(cur)
        cur.close()
        conn.rollback()
    finally:
        conn.close()
    match = None
    for charid, name, login in plist:
        if arg == str(charid) or arg.lower() == name.lower():
            match = (charid, name)
    if match is None:
        raise SystemExit("No player's character called or numbered '%s'. Run: xifo-ctl char list" % arg)
    os.makedirs(STATE, exist_ok=True)
    with open(SELECTED, "w") as f:
        f.write("%d %s\n" % match)
    print("Default character: %s (%d)" % (match[1], match[0]))


def default_or_fail(arg):
    if arg is not None:
        return int(arg)
    chosen = read_selected()
    if chosen is None:
        raise SystemExit("No default character yet. Run: xifo-ctl char select <number or name>")
    return chosen


def load(name):
    if server_running():
        raise SystemExit("Stop the server first (xifo-halt): a character can only be put back while it is stopped.")
    name = check_save_name(name)
    path = os.path.join(SAVES, name)
    if not os.path.isfile(path):
        raise SystemExit("No save called '%s' in the save folder." % name)
    with open(path, "rb") as f:
        data = f.read()
    pp = passport()
    conn = xc.connect()
    try:
        if pp.unpack(data).get("kind") == pp.CARRY:
            # a .xichar from this PC or another one: the newer copy goes over the character of the same name
            done = pp.load_carry(conn, data, backup_dir=os.path.join(STATE, "backups"), stopped=True)
            notes = "".join("\n" + n for n in done.get("notes", []))
            print("Put back: %s%s" % (done["name"], notes))
        else:
            pp.restore_backup(conn, data)
            conn.commit()
            print("Put back: %s" % path)
    finally:
        conn.close()


def read_save(name):
    name = check_save_name(name)
    path = os.path.join(SAVES, name)
    if not os.path.isfile(path):
        raise SystemExit("No save called '%s' in the save folder." % name)
    with open(path, "rb") as f:
        print(base64.b64encode(f.read()).decode("ascii"))


def write_save(name, encoded):
    name = check_save_name(name)
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise SystemExit("That save did not arrive whole. Try again.")
    os.makedirs(SAVES, exist_ok=True)
    path = os.path.join(SAVES, name)
    if os.path.exists(path):
        os.replace(path, previous_of(path))
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    print("Saved %s" % path)


def status():
    print("Folder: %s (%s)" % (SAVES, "found" if os.path.isdir(SAVES) else "not found, so saves stay in the Ubuntu system"))
    chosen = read_selected()
    print("Default character: %s" % (chosen if chosen is not None else "none (xifo-ctl char select <number or name>)"))
    if os.path.isdir(SAVES):
        for name in sorted(os.listdir(SAVES)):
            if is_save_file(name):
                print("  %s" % name)


def as_json():
    conn = xc.connect()
    try:
        cur = conn.cursor()
        plist = players(cur)
        now = online_ids(cur, plist)
        cur.close()
        conn.rollback()
    finally:
        conn.close()
    chosen = read_selected()
    chars = [{"id": c, "name": n, "account": str(l), "online": c in now, "default": c == chosen}
             for c, n, l in plist]
    saves = []
    if os.path.isdir(SAVES):
        for name in sorted(os.listdir(SAVES)):
            if is_save_file(name):
                full = os.path.join(SAVES, name)
                saves.append({"file": name, "bytes": os.path.getsize(full), "time": int(os.path.getmtime(full))})
    print(json.dumps({"ok": True, "folder": os.path.isdir(SAVES), "default": chosen,
                      "characters": chars, "saves": saves, "running": server_running()}))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "list":
        list_chars()
    elif cmd == "select" and len(argv) > 2:
        select(argv[2])
    elif cmd == "save":
        charid = default_or_fail(argv[2] if len(argv) > 2 else None)
        conn = xc.connect()
        try:
            name, path = save(conn, charid)
        finally:
            conn.close()
        print("Saved %s to %s" % (name, path))
    elif cmd == "load" and len(argv) > 2:
        load(argv[2])
    elif cmd == "read" and len(argv) > 2:
        read_save(argv[2])
    elif cmd == "write" and len(argv) > 3:
        write_save(argv[2], argv[3])
    elif cmd == "tick":
        tick()
    elif cmd == "tick-halt":
        tick(halt=True)
    elif cmd == "status":
        status()
    elif cmd == "json":
        try:
            as_json()
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except SystemExit:
        raise
    except Exception as e:
        print("Error: %s" % e)
        sys.exit(1)
