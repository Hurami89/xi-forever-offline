#!/usr/bin/env python3
"""The XIFO Server app's GM page: the server's GM commands, and running one for a player who is online.

  xifo_gm.py list                    every GM command: {"commands": [{name, usage, desc, level}]}
  xifo_gm.py run <player> <command>  runs <command> (with or without its "!") as that player, who must be online

A command reaches the game server through a small queue (state/gm/queue.txt): the server's own module
(xifo_gm_queue.lua in modules/custom/late, put there at every start) reads it every 2.4 seconds, runs the command the
way the server runs one typed in chat (the same argument rules), and writes the result (state/gm/results.txt). Anything
the command says goes to that player's chat. Standard library only.
"""
import json
import os
import re
import secrets
import sys
import time

SRV = os.environ.get("XIFO_SRV", "/root/xi-forever-offline-server")
GM_DIR = os.environ.get("XIFO_GM_DIR", "/root/xifo-state/gm")
WAIT = 15                       # seconds for the server to answer (it looks every 2.4 seconds)
NAME_RE = re.compile(r"^[A-Za-z]{2,16}$")


def out(obj):
    print(json.dumps(obj))


def fail(text):
    out({"ok": False, "error": text})
    sys.exit(1)


def command_files():
    """The server's own commands, then the ones its modules add (a later file of the same name wins, as in the server)."""
    found = {}
    folders = [os.path.join(SRV, "scripts", "commands")]
    for root, dirs, _files in os.walk(os.path.join(SRV, "modules")):
        dirs[:] = sorted(d for d in dirs if d not in ("disabled", "tests"))     # (modules the server does not load)
        if os.path.basename(root) == "commands":
            folders.append(root)
    for folder in folders:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if name.endswith(".lua"):
                found[name[:-4].lower()] = os.path.join(folder, name)
    return found


def describe(name, path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return None
    if "cmdprops" not in text or "onTrigger" not in text:
        return None
    func = re.search(r"^--\s*func:\s*(.*)$", text, re.M)
    desc = re.search(r"^--\s*desc:\s*(.*)$", text, re.M)
    level = re.search(r"permission\s*=\s*(\d+)", text)
    usage = func.group(1).strip() if func else name
    if not re.search(r"[<(\[]", usage):
        said = re.search(r"printToPlayer\(\s*['\"](!" + re.escape(name) + r"\b[^'\"]*)['\"]", text, re.I)
        usage = said.group(1)[1:].strip() if said else usage
    if not usage.lower().startswith(name):
        usage = name + " " + usage
    return {"name": name, "usage": "!" + " ".join(usage.split()), "desc": (desc.group(1).strip() if desc else ""),
            "level": int(level.group(1)) if level else 1}


def list_commands():
    rows = []
    for name, path in command_files().items():
        row = describe(name, path)
        if row:
            rows.append(row)
    rows.sort(key=lambda r: r["name"])
    out({"ok": True, "commands": rows})


def map_running():
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open(f"/proc/{pid}/comm") as handle:
                    if handle.read().strip() == "xi_map":
                        return True
            except OSError:
                pass
    return False


def run(player, command):
    command = " ".join(str(command or "").replace("\t", " ").split()).lstrip("!").strip()
    if not NAME_RE.match(player or ""):
        fail("Pick a player who is online.")
    if not command or not re.match(r"^[A-Za-z0-9_]+", command):
        fail("Type a command, like !additem 4096 1")
    if len(command) > 240:
        fail("That command is too long.")
    if not map_running():
        fail("The server isn't running. Start it first.")
    os.makedirs(GM_DIR, exist_ok=True)
    rid = secrets.token_hex(6)
    with open(os.path.join(GM_DIR, "queue.txt"), "a", encoding="utf-8") as handle:
        handle.write(f"{rid}\t{player}\t{command}\n")
    results = os.path.join(GM_DIR, "results.txt")
    deadline = time.time() + WAIT
    while time.time() < deadline:
        time.sleep(0.5)
        try:
            with open(results, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
        except OSError:
            continue
        for line in lines:
            parts = line.split("\t", 2)
            if len(parts) == 3 and parts[0] == rid:
                keep = [l for l in lines if not l.startswith(rid + "\t")][-50:]
                try:
                    with open(results + ".part", "w", encoding="utf-8") as handle:
                        handle.write("\n".join(keep) + ("\n" if keep else ""))
                    os.replace(results + ".part", results)
                except OSError:
                    pass
                out({"ok": parts[1] == "ok", "message": parts[2], "error": "" if parts[1] == "ok" else parts[2]})
                return
    fail("The server didn't answer. If it was just started, wait for it to finish loading, then try again.")


def main(argv):
    if len(argv) >= 2 and argv[1] == "list":
        return list_commands()
    if len(argv) >= 4 and argv[1] == "run":
        return run(argv[2], " ".join(argv[3:]))
    fail("usage: xifo_gm.py list | run <player> <command>")


if __name__ == "__main__":
    main(sys.argv)
