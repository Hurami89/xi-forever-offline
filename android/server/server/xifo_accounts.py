#!/usr/bin/env python3
"""Player accounts and the login certificate, for the XIFO Server app (called by xifo-ctl-inner).

  fingerprint <login.cert>          SHA256:<base64> of the certificate's key, the way xiloader 3 checks it (--fingerprint)
  accounts                          the player accounts (not the bot players') as JSON
  account-add <login> <password>    make an account
  account-password <login> <pass>   give an account a new password

Accounts are made the way XI: Forever Offline's own setup makes them (launcher_setup.py create_account): MariaDB's
PASSWORD() hash, which the login server accepts and turns into bcrypt at the first login. The database login comes from
MYSQL_PWD (user xi, database xidb).
"""
import base64
import hashlib
import json
import re
import subprocess
import sys

BOT_ACCOUNTS_FROM = 21000000          # bot players' accounts start here (launcher_setup.py)
PASSWORD_BAD_CHARS = "#;\"' \t"       # Ashita's boot file would cut the password off at these


def out(obj, code=0):
    print(json.dumps(obj))
    sys.exit(code)


def fail(msg):
    out({"ok": False, "error": msg}, 1)


# ----- the certificate (same steps as launcher_coop.certificate_fingerprint) -----
def _der_item(data, offset):
    tag, length, pos = data[offset], data[offset + 1], offset + 2
    if length & 0x80:
        count = length & 0x7F
        length = int.from_bytes(data[pos:pos + count], "big")
        pos += count
    return tag, pos, pos + length


def fingerprint(path):
    try:
        with open(path, encoding="ascii", errors="replace") as handle:
            pem = handle.read()
    except OSError:
        return ""
    found = re.search(r"-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", pem, re.S)
    if not found:
        return ""
    der = base64.b64decode("".join(found.group(1).split()))
    _tag, start, _end = _der_item(der, 0)
    _tag, pos, end = _der_item(der, start)
    items = []
    while pos < end:
        tag, _value, after = _der_item(der, pos)
        items.append((tag, pos, after))
        pos = after
    if items and items[0][0] == 0xA0:
        items = items[1:]
    if len(items) < 6:
        return ""
    _tag, key_start, key_end = items[5]
    return "SHA256:" + base64.b64encode(hashlib.sha256(der[key_start:key_end]).digest()).decode("ascii").rstrip("=")


# ----- the database -----
def sql(query):
    result = subprocess.run(["mariadb", "--skip-ssl", "-h127.0.0.1", "-uxi", "-N", "-B", "xidb", "-e", query],
                            capture_output=True, text=True)
    if result.returncode != 0:
        fail("Database: " + (result.stderr.strip().splitlines() or ["error"])[-1])
    return result.stdout


def literal(text):
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def check_login(login):
    if not re.fullmatch(r"[A-Za-z0-9]{3,16}", login or ""):
        fail("An account name is 3 to 16 letters and numbers.")


def check_password(password):
    if len(password or "") < 6:
        fail("Use a password of at least 6 characters.")
    if len(password) > 32:
        fail("Use a password of at most 32 characters.")
    bad = sorted({c for c in password if c in PASSWORD_BAD_CHARS or not c.isprintable()})
    if bad:
        shown = " ".join("space" if c == " " else c for c in bad)
        fail("The password can't contain " + shown + " (the game's start-up file would cut it off there).")


def accounts():
    # (an open world's visitors have accounts here too: theirs, not players' to manage)
    visitors = ("AND a.login NOT IN (SELECT login FROM coop_guest WHERE state <> 'gone') "
                if sql("SHOW TABLES LIKE 'coop_guest'").strip() else "")
    rows = sql("SELECT a.id, a.login, COUNT(c.charid), a.status FROM accounts a LEFT JOIN chars c ON c.accid = a.id "
               f"AND c.charname NOT LIKE '\\\\_%' WHERE a.id > 0 AND a.id < {BOT_ACCOUNTS_FROM} {visitors}"
               "GROUP BY a.id, a.login, a.status ORDER BY a.id")
    items = []
    for line in rows.splitlines():
        parts = line.split("\t")
        if len(parts) == 4:
            status = int(parts[3] or 0)        # (banned: the login server's BANNED bit, or no NORMAL bit)
            items.append({"id": int(parts[0]), "login": parts[1], "characters": int(parts[2]),
                          "banned": bool(status & 2) or not status & 1})
    out({"ok": True, "accounts": items})


def account_add(login, password):
    check_login(login)
    check_password(password)
    if sql(f"SELECT id FROM accounts WHERE login = {literal(login)}").strip():
        fail(f"The account {login} already exists.")
    sql("INSERT INTO accounts (id, login, password, timecreate, timelastmodify, status, priv) "
        f"SELECT GREATEST(1000, IFNULL(MAX(id), 0) + 1), {literal(login)}, PASSWORD({literal(password)}), NOW(), NOW(), 1, 1 "
        f"FROM accounts WHERE id < {BOT_ACCOUNTS_FROM}")
    out({"ok": True, "login": login})


def account_password(login, password):
    check_login(login)
    check_password(password)
    found = sql(f"SELECT id FROM accounts WHERE login = {literal(login)} AND id < {BOT_ACCOUNTS_FROM}").strip()
    if not found:
        fail(f"There is no player account {login}.")
    sql(f"UPDATE accounts SET password = PASSWORD({literal(password)}), timelastmodify = NOW() WHERE id = {int(found)}")
    out({"ok": True, "login": login})


def main(argv):
    if len(argv) < 2:
        fail("usage: xifo_accounts.py fingerprint|accounts|account-add|account-password ...")
    cmd = argv[1]
    if cmd == "fingerprint":
        print(fingerprint(argv[2] if len(argv) > 2 else "login.cert"))
    elif cmd == "accounts":
        accounts()
    elif cmd == "account-add" and len(argv) == 4:
        account_add(argv[2], argv[3])
    elif cmd == "account-password" and len(argv) == 4:
        account_password(argv[2], argv[3])
    else:
        fail("unknown or incomplete command")


if __name__ == "__main__":
    main(sys.argv)
