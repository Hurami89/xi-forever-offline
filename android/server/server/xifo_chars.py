#!/usr/bin/env python3
"""The XIFO Server app's characters (Server tab, Players): the players' characters, and deleting one the way the PC
launcher's CHARACTERS page does (launcher_charcards.delete_character, from /root/xifo-kit): its party place, session,
squad mates with their jobs and gear, and squad unlocks go with it, and its number is never given out again.

  xifo_chars.py list
  xifo_chars.py delete <charid>      only while the server is stopped; a backup of the world is saved first
  xifo_chars.py account-delete <login>   the same for a player account: each of its characters, then the account
  xifo_chars.py online               who is logged in now: name, job, zone (and how many bot players)
  xifo_chars.py jail <charid> [reason]   to Mordion Gaol (the server's own !jail; online or not), free <charid>
  xifo_chars.py ban <login> [reason]     the account can't log in (accounts.status, as the login server checks it);
                                         its characters online are logged off. unban <login>
  xifo_chars.py strip-players        after a PC world is imported: its players' accounts and characters stay behind
                                     (they come over when their players visit); the bot players are the world's

Never a bot player's character (accounts from 21000000 up) and never a visitor's (the Open world page sends those home).
"""
import contextlib
import io
import json
import os
import subprocess
import sys

KIT = os.environ.get("XIFO_KIT", "/root/xifo-kit")
STATE = os.environ.get("XIFO_STATE", "/root/xifo-state")
PASS_FILE = os.environ.get("XIFO_PASS_FILE", "/root/.xifo-db-pass")
BOT_ACCOUNT_BASE = 21000000
JOBS = ["", "WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN",
        "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"]


def out(obj):
    sys.stdout.write(json.dumps(obj) + "\n")


def fail(msg):
    out({"ok": False, "error": msg})
    sys.exit(1)


def connect():
    import mariadb
    with open(PASS_FILE, encoding="utf-8") as handle:
        password = handle.read().strip()
    return mariadb.connect(host="127.0.0.1", port=3306, user="xi", password=password, database="xidb", autocommit=False)


def has_table(cur, name):
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = ?", (name,))
    return int(cur.fetchone()[0]) > 0


def visitors(cur):
    """Characters and logins of the open world's visitors (theirs to take home, not to delete here)."""
    if not has_table(cur, "coop_guest"):
        return set(), set()
    cur.execute("SELECT charid, login FROM coop_guest WHERE state <> 'gone'")
    rows = cur.fetchall()
    return {int(r[0]) for r in rows}, {str(r[1]).lower() for r in rows if r[1]}


def player_logins(cur):
    _chars, guest_logins = visitors(cur)
    cur.execute("SELECT login FROM accounts WHERE id > 0 AND id < ?", (BOT_ACCOUNT_BASE,))
    return [r[0] for r in cur.fetchall() if r[0] and str(r[0]).lower() not in guest_logins]


def job(j, lvl):
    j = int(j or 0)
    return "%s %d" % (JOBS[j] if 0 < j < len(JOBS) else "?", int(lvl or 0)) if j else ""


def list_chars():
    conn = connect()
    try:
        cur = conn.cursor()
        guest_chars, guest_logins = visitors(cur)
        cur.execute("SELECT c.charid, c.charname, a.login, s.mjob, s.mlvl, s.sjob, s.slvl, a.status, "
                    "(SELECT v.value FROM char_vars v WHERE v.charid = c.charid AND v.varname = 'inJail'), "
                    "(SELECT COUNT(*) FROM accounts_sessions x WHERE x.charid = c.charid) "
                    "FROM chars c JOIN accounts a ON a.id = c.accid LEFT JOIN char_stats s ON s.charid = c.charid "
                    "WHERE c.accid > 0 AND c.accid < ? AND c.charname NOT LIKE '\\_%' ORDER BY a.login, c.charname",
                    (BOT_ACCOUNT_BASE,))
        rows = []
        for charid, name, login, mjob, mlvl, sjob, slvl, status, jail, sessions in cur.fetchall():
            if int(charid) in guest_chars or str(login).lower() in guest_logins:
                continue
            main, sub = job(mjob, mlvl), job(sjob, slvl)
            rows.append({"id": int(charid), "name": name, "account": login,
                         "job": main + (" / " + sub if main and sub else ""),
                         "jailed": bool(jail and int(jail) > 0), "banned": banned_status(status),
                         "online": bool(sessions)})
        cur.close()
        conn.rollback()
    finally:
        conn.close()
    running = subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True).returncode == 0
    out({"ok": True, "characters": rows, "running": running})


# ----- jail and bans (2026-12-20, the user: "add a thing to where I can ban and unban someone ... and an easy way to
# send to jail and out of jail") -----
JAIL_ZONE = 131                     # Mordion Gaol
JAIL_CELL = (-620.0, 11.0, 660.0)   # cell 1 of the server's own !jail
FREED_VAR = "[XIFO]FreedFromJail"  # freed while offline: home point at the next login (the server module)
BANNED, NORMAL = 0x02, 0x01         # accounts.status, as the login server reads it (auth_session.h)


def banned_status(status):
    try:
        status = int(status)
    except (TypeError, ValueError):
        return False
    return bool(status & BANNED) or not status & NORMAL


def map_running():
    return subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True).returncode == 0


def in_game(name, command):
    """A GM command run in the game as that (online) character, through the app's GM queue (xifo_gm.py)."""
    gm = os.path.join(os.path.dirname(os.path.abspath(__file__)), "xifo_gm.py")
    try:
        done = subprocess.run([sys.executable, "-I", gm, "run", name, command], capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return False, "The server didn't answer."
    for line in reversed(done.stdout.splitlines()):
        if line.startswith("{"):
            try:
                answer = json.loads(line)
            except ValueError:
                break
            return bool(answer.get("ok")), answer.get("message") or answer.get("error") or ""
    return False, (done.stderr.strip() or "No answer.")[:200]


def one_character(cur, charid):
    cur.execute("SELECT c.charname, c.accid, (SELECT COUNT(*) FROM accounts_sessions x WHERE x.charid = c.charid) "
                "FROM chars c WHERE c.charid = ?", (charid,))
    row = cur.fetchone()
    if row is None or not 0 < int(row[1]) < BOT_ACCOUNT_BASE or str(row[0]).startswith("_"):
        fail("There is no such player character.")
    return row[0], bool(row[2]) and map_running()


def jail(charid, reason):
    reason = " ".join(str(reason or "").split())[:120] or "Jailed from the XIFO Server app"
    conn = connect()
    try:
        cur = conn.cursor()
        name, online = one_character(cur, charid)
        if not online:
            cur.execute("INSERT INTO char_vars (charid, varname, value) VALUES (?, 'inJail', 1) "
                        "ON DUPLICATE KEY UPDATE value = 1", (charid,))
            cur.execute("DELETE FROM char_vars WHERE charid = ? AND varname = ?", (charid, FREED_VAR))
            cur.execute("UPDATE chars SET pos_x = ?, pos_y = ?, pos_z = ?, pos_rot = 0, pos_zone = ?, moghouse = 0 "
                        "WHERE charid = ?", JAIL_CELL + (JAIL_ZONE, charid))
            conn.commit()
            out({"ok": True, "message": f"{name} is in jail (Mordion Gaol) from their next login."})
            return
        cur.close()
        conn.rollback()
    finally:
        conn.close()
    ok, said = in_game(name, f"jail {name} 1 {reason}")
    if not ok:
        fail(f"{name} couldn't be jailed: {said}")
    out({"ok": True, "message": f"{name} is in jail (Mordion Gaol)."})


def free(charid):
    conn = connect()
    try:
        cur = conn.cursor()
        name, online = one_character(cur, charid)
        if not online:
            cur.execute("DELETE FROM char_vars WHERE charid = ? AND varname = 'inJail'", (charid,))
            # at their next login the server sends them to their home point (xifo_gm_queue.lua), as !pardon does
            cur.execute("INSERT INTO char_vars (charid, varname, value) VALUES (?, ?, 1) "
                        "ON DUPLICATE KEY UPDATE value = 1", (charid, FREED_VAR))
            conn.commit()
            out({"ok": True, "message": f"{name} is out of jail, back at their home point from their next login."})
            return
        cur.close()
        conn.rollback()
    finally:
        conn.close()
    ok, said = in_game(name, f"pardon {name}")
    if not ok:
        fail(f"{name} couldn't be freed: {said}")
    out({"ok": True, "message": f"{name} is out of jail, back at their home point."})


def ban(login, reason, on):
    reason = " ".join(str(reason or "").split())[:200] or "Banned from the XIFO Server app"
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, status FROM accounts WHERE login = ?", (login,))
        row = cur.fetchone()
        if row is None or not 0 < int(row[0]) < BOT_ACCOUNT_BASE:
            fail(f"There is no player account {login}.")
        accid, status = int(row[0]), int(row[1] or 0)
        status = (status & ~NORMAL) | BANNED if on else (status & ~BANNED) | NORMAL
        cur.execute("UPDATE accounts SET status = ?, timelastmodify = NOW() WHERE id = ?", (status, accid))
        if has_table(cur, "accounts_banned"):
            if on:
                cur.execute("INSERT INTO accounts_banned (accid, timebann, timeunbann, banncomment) "
                            "VALUES (?, NOW(), '2037-12-31 00:00:00', ?) ON DUPLICATE KEY UPDATE timebann = NOW(), "
                            "timeunbann = '2037-12-31 00:00:00', banncomment = VALUES(banncomment)", (accid, reason))
            else:
                cur.execute("DELETE FROM accounts_banned WHERE accid = ?", (accid,))
        cur.execute("SELECT c.charname FROM chars c JOIN accounts_sessions x ON x.charid = c.charid WHERE c.accid = ?",
                    (accid,))
        playing = [r[0] for r in cur.fetchall()] if on and map_running() else []
        conn.commit()
    finally:
        conn.close()
    if not on:
        out({"ok": True, "message": f"{login} can log in again."})
        return
    gone = [name for name in playing if in_game(name, "logoff")[0]]
    words = f"{login} is banned: it can't log in."
    if gone:
        words += " Logged off: " + ", ".join(gone) + "."
    out({"ok": True, "message": words})


def delete(charid):
    if subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True).returncode == 0:
        fail("Stop the server first: a character is deleted while the world is closed.")
    if not os.path.isfile(os.path.join(KIT, "launcher_charcards.py")):
        fail("The launcher's files aren't on the phone yet. Run Update on the Server tab, or the latest "
             "xifo-phone-setup.sh in Termux.")
    sys.path.insert(0, KIT)
    with contextlib.redirect_stdout(io.StringIO()):
        import launcher_charcards as cc
    conn = connect()
    try:
        cur = conn.cursor()
        guest_chars, _logins = visitors(cur)
        logins = player_logins(cur)
        cur.execute("SELECT charname FROM chars WHERE charid = ?", (charid,))
        row = cur.fetchone()
        cur.close()
        conn.rollback()
        if row is None:
            fail("That character isn't in this world any more.")
        if charid in guest_chars:
            fail("%s is a visitor's character: send them home on the Open world page instead." % row[0])
        where = save_first()               # like the launcher: a copy of the whole world first
        try:
            gone = cc.delete_character(conn, charid, logins)
        except cc.CardEditError as e:
            fail(str(e))
    finally:
        conn.close()
    try:
        import launcher_hardcore as hc
        hc.forget_pending(STATE, [gone])
    except Exception:
        pass
    out({"ok": True, "message": "%s was deleted, with its squad. Your world from before is in %s." % (gone, where)})


def save_first():
    """Like the launcher: a copy of the whole world first, or nothing is deleted. Returns where it went."""
    saved = subprocess.run(["/usr/local/bin/xifo-backup", "manual"], capture_output=True, text=True, timeout=1800)
    line = next((l for l in saved.stdout.splitlines() if l.startswith("XIFO_BACKUP")), "")
    if not line.startswith("XIFO_BACKUP ") or saved.returncode != 0:
        fail("Couldn't save a backup of your world first, so nothing was deleted. "
             + (line.replace("XIFO_BACKUP_FAILED", "").strip() or (saved.stderr or "")[-200:]))
    return line.split(" ", 2)[1] if line.count(" ") >= 1 else "Download/XIFO-Backups"


def delete_account(login):
    """A player account: each of its characters the launcher's way (their numbers are never given out again), then the
    account itself. (The database's own account_delete trigger would remove the characters' rows outright.)"""
    if subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True).returncode == 0:
        fail("Stop the server first: an account is deleted while the world is closed.")
    if not os.path.isfile(os.path.join(KIT, "launcher_charcards.py")):
        fail("The launcher's files aren't on the phone yet. Run Update on the Server tab, or the latest "
             "xifo-phone-setup.sh in Termux.")
    sys.path.insert(0, KIT)
    with contextlib.redirect_stdout(io.StringIO()):
        import launcher_charcards as cc
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, login FROM accounts WHERE login = ? AND id > 0 AND id < ?", (login, BOT_ACCOUNT_BASE))
        row = cur.fetchone()
        if row is None:
            fail("There is no player account called %s." % login)
        accid, login = int(row[0]), row[1]
        _chars, guest_logins = visitors(cur)
        if str(login).lower() in guest_logins:
            fail("%s is a visitor's account: send them home on the Open world page instead." % login)
        cur.execute("SELECT charid, charname FROM chars WHERE accid = ?", (accid,))
        chars = cur.fetchall()
        cur.execute("SELECT COUNT(*) FROM accounts_sessions WHERE accid = ?", (accid,))
        online = int(cur.fetchone()[0])
        cur.close()
        conn.rollback()
        if online:
            fail("%s is still logged in. Stop the server first." % login)
        # the account's own rows elsewhere, worked out before anything is deleted (their column names differ)
        cur = conn.cursor()
        extra = []
        for table in ("account_vars", "accounts_banned", "accounts_friends"):
            if has_table(cur, table):
                cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = DATABASE() "
                            "AND table_name = ? AND column_name IN ('accid', 'accountid')", (table,))
                found = cur.fetchone()
                if found:
                    extra.append((table, found[0]))
        cur.close()
        conn.rollback()
        where = save_first()
        gone = []
        for charid, name in chars:
            gone.append(cc.delete_character(conn, int(charid), [login]))
        cur = conn.cursor()
        for table, column in extra:
            cur.execute(f"DELETE FROM `{table}` WHERE `{column}` = ?", (accid,))
        cur.execute("DELETE FROM accounts WHERE id = ? AND login = ? AND id < ?", (accid, login, BOT_ACCOUNT_BASE))
        conn.commit()
        cur.close()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
    try:
        import launcher_hardcore as hc
        hc.forget_pending(STATE, gone)
    except Exception:
        pass
    what = (" with " + ", ".join(gone)) if gone else ""
    out({"ok": True, "message": "The account %s was deleted%s. Your world from before is in %s." % (login, what, where)})


ZONE_WORDS = {"dOria": "d'Oria", "RuLude": "Ru'Lude", "RuAun": "Ru'Aun", "RuHmet": "Ru'Hmet", "PsoXja": "Pso'Xja",
              "Sealions": "Sealion's", "Carpenters": "Carpenters'", "Ifrits": "Ifrit's", "Garliage": "Garlaige",
              "Behemoths": "Behemoth's", "Dragons": "Dragon's", "Kings": "King's", "Gods": "Gods'"}


def zone_name(raw):
    """Southern_San_dOria -> Southern San d'Oria."""
    words = str(raw or "").replace("_", " ").split(" ")
    return " ".join(ZONE_WORDS.get(w, w) for w in words).strip()


def online():
    """Who is in the game now (the server's own login records), with job and zone. Visitors to the open world are
    marked; the bot players are only counted."""
    try:
        conn = connect()
    except Exception:
        out({"ok": True, "running": False, "players": [], "bots": 0})
        return
    try:
        cur = conn.cursor()
        guests = {}
        if has_table(cur, "coop_guest"):
            cur.execute("SELECT charid, COALESCE(alias, name) FROM coop_guest WHERE state = 'active'")
            guests = {int(r[0]): r[1] for r in cur.fetchall()}
        cur.execute("SELECT c.charid, c.charname, a.login, c.accid, st.mjob, st.mlvl, st.sjob, st.slvl, z.name "
                    "FROM accounts_sessions se JOIN chars c ON c.charid = se.charid "
                    "JOIN accounts a ON a.id = c.accid LEFT JOIN char_stats st ON st.charid = c.charid "
                    "LEFT JOIN zone_settings z ON z.zoneid = c.pos_zone ORDER BY c.charname")
        players, bots = [], 0
        for charid, name, login, accid, mjob, mlvl, sjob, slvl, zone in cur.fetchall():
            if int(accid) >= BOT_ACCOUNT_BASE:
                bots += 1
                continue
            main, sub = job(mjob, mlvl), job(sjob, slvl)
            players.append({"name": name, "account": login, "job": main + (" / " + sub if main and sub else ""),
                            "zone": zone_name(zone), "visitor": int(charid) in guests})
        cur.close()
        conn.rollback()
    finally:
        conn.close()
    out({"ok": True, "running": True, "players": players, "bots": bots})


def strip_players():
    """A world brought over from a PC arrives without its players: each player character the launcher's way, then the
    player accounts, and the PC's own visitor records (whose places and bans belonged to that world). The bot players
    (accounts from 21000000 up) are the world's and stay. Called by the import, with the server stopped."""
    if subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True).returncode == 0:
        fail("Stop the server first.")
    sys.path.insert(0, KIT)
    with contextlib.redirect_stdout(io.StringIO()):
        import launcher_charcards as cc
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, login FROM accounts WHERE id > 0 AND id < ?", (BOT_ACCOUNT_BASE,))
        accounts = [(int(r[0]), r[1]) for r in cur.fetchall()]
        cur.execute("SELECT c.charid, a.login FROM chars c JOIN accounts a ON a.id = c.accid WHERE c.accid > 0 AND c.accid < ?",
                    (BOT_ACCOUNT_BASE,))
        chars = [(int(r[0]), r[1]) for r in cur.fetchall()]
        extra = []
        for table in ("account_vars", "accounts_banned", "accounts_friends"):
            if has_table(cur, table):
                cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = DATABASE() "
                            "AND table_name = ? AND column_name IN ('accid', 'accountid')", (table,))
                found = cur.fetchone()
                if found:
                    extra.append((table, found[0]))
        visits = [t for t in ("coop_guest", "coop_visitor", "coop_away", "coop_ban") if has_table(cur, t)]
        cur.close()
        conn.rollback()
        for charid, login in chars:
            cc.delete_character(conn, charid, [login])
        cur = conn.cursor()
        for accid, login in accounts:
            for table, column in extra:
                cur.execute(f"DELETE FROM `{table}` WHERE `{column}` = ?", (accid,))
            cur.execute("DELETE FROM accounts WHERE id = ? AND login = ?", (accid, login))
        for table in visits:
            cur.execute(f"DELETE FROM `{table}`")
        conn.commit()
        cur.close()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
    out({"ok": True, "accounts": len(accounts), "characters": len(chars)})


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "list":
        list_chars()
    elif cmd == "online":
        online()
    elif cmd == "strip-players":
        strip_players()
    elif cmd == "account-delete":
        if len(argv) < 3 or not argv[2]:
            fail("which account?")
        delete_account(argv[2])
    elif cmd in ("jail", "free"):
        try:
            charid = int(argv[2])
        except (IndexError, ValueError):
            fail("which character?")
        jail(charid, " ".join(argv[3:])) if cmd == "jail" else free(charid)
    elif cmd in ("ban", "unban"):
        if len(argv) < 3 or not argv[2]:
            fail("which account?")
        ban(argv[2], " ".join(argv[3:]), cmd == "ban")
    elif cmd == "delete":
        try:
            charid = int(argv[2])
        except (IndexError, ValueError):
            fail("which character?")
        delete(charid)
    else:
        fail("usage: xifo_chars.py list | delete <charid> | account-delete <login>")


if __name__ == "__main__":
    try:
        main(sys.argv)
    except SystemExit:
        raise
    except Exception as problem:
        fail("Characters: %s: %s" % (type(problem).__name__, str(problem)[:300]))
