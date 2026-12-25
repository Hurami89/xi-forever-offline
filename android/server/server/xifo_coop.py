#!/usr/bin/env python3
"""The XIFO Server app's open world: the PC launcher's CO-OP hosting ("Anyone (world link)" and "List my world in
everyone's OPEN WORLDS"), on the phone.

It runs the launcher's own code (launcher_coop.py, launcher_passport.py and launcher_hardcore.py, fetched from the client
repo into /root/xifo-kit), so visitors' launchers talk to the phone exactly as they would to a PC: they say hello over
TLS with the game server's own certificate, bring a character from their own world, and take it home again.

  xifo_coop.py status                    the app's Open world page (JSON)
  xifo_coop.py set k=v ...               hosting, listed, max_guests, about, password, password_clear, visitors_<mode>
  xifo_coop.py kick|send-home|forget <guest id>
  xifo_coop.py ban <guest id> [address]  ban a visitor's launcher (and the address it came from)
  xifo_coop.py unban <kind> <value>
  xifo_coop.py banner-list | banner-set <file in Download> | banner-remove
  xifo_coop.py prepare <address>         before the game servers start: the address, coop_config.lua for the server
  xifo_coop.py start | stop | serve      the service (started with the server when hosting is on)

The phone's co-op state lives in /root/xifo-state (coop.json, coop/, backups/coop), beside the Rules tab's rates.json.
"""
import contextlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import time

KIT = os.environ.get("XIFO_KIT", "/root/xifo-kit")
STATE = os.environ.get("XIFO_STATE", "/root/xifo-state")
SRV = os.environ.get("XIFO_SRV", "/root/xi-forever-offline-server")
PASS_FILE = os.environ.get("XIFO_PASS_FILE", "/root/.xifo-db-pass")
LOGS = os.environ.get("XIFO_LOGS", "/root/xifo-logs")
DOWNLOAD = "/mnt/xifo-dl"
PID_FILE = os.path.join(STATE, "coop", "service.pid")
NOTE_FILE = os.path.join(STATE, "coop", "service-note.json")
KEEPOUT_FILE = os.path.join(STATE, "coop", "keep-out.json")
WORLD_ID_FILE = os.path.join(STATE, "coop", "world-id")
LOG_FILE = os.path.join(LOGS, "coop.log")
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")


def out(obj):
    sys.stdout.write(json.dumps(obj) + "\n")


def fail(msg):
    out({"ok": False, "error": msg})
    sys.exit(1)


def kit():
    for name in ("launcher_coop.py", "launcher_passport.py"):
        if not os.path.isfile(os.path.join(KIT, name)):
            fail("The launcher's co-op files aren't on the phone yet. Run Update on the Server tab, "
                 "or run the latest xifo-phone-setup.sh in Termux.")
    sys.path.insert(0, KIT)
    with contextlib.redirect_stdout(io.StringIO()):
        import launcher_coop as co
        import launcher_passport as pp
        try:
            import launcher_hardcore as hc
        except Exception:
            hc = None
    return co, pp, hc


def cfg():
    try:
        with open(PASS_FILE, encoding="utf-8") as handle:
            password = handle.read().strip()
    except OSError:
        password = ""
    return {"server_dir": SRV, "db_host": "127.0.0.1", "db_port": 3306, "db_user": "xi", "db_pass": password,
            "db_name": "xidb"}


def log(text):
    os.makedirs(LOGS, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(text) + "\n")


IP_FILE = os.environ.get("XIFO_IP_FILE", "/root/.xifo-ip")


def ipv6_global(address):
    """An IPv6 address of the open internet (Players connect over: IPv6)."""
    import ipaddress
    try:
        return ":" in address and ipaddress.IPv6Address(address).is_global
    except ValueError:
        return False


def relay_address():
    """The relay server's public address when players connect through one (Server > Players connect over), else ""."""
    try:
        with open(IP_FILE) as f:
            line = f.readline().strip()
    except OSError:
        return ""
    return line[len("relay:"):] if line.startswith("relay:") else ""


def relay_check(address, tailscale, running):
    """Connects to the relay's address the way a player's PC does: through the relay to this phone and back."""
    import socket
    if not relay_address():
        fail("Players connect over isn't set to A relay server.")
    if not tailscale:
        out({"ok": True, "good": False, "message": "Tailscale isn't connected on this phone, so the relay can't "
             "reach it. Open the Tailscale app and connect."})
        return
    if running != "1":
        fail("Start your world first, then check the relay.")
    ports = [(54231, "game login"), (54001, "game lobby")]
    if settings_hosting():
        ports.append((int(read_json(os.path.join(STATE, "coop.json"), {}).get("port") or 54100), "open world"))
    bad = []
    for port, what in ports:
        try:
            socket.create_connection((address, port), timeout=6).close()
        except OSError:
            bad.append("%s (TCP %d)" % (what, port))
    if not bad:
        out({"ok": True, "good": True, "message": "The relay at %s reaches your world." % address})
    elif len(bad) == len(ports):
        out({"ok": True, "good": False, "message": "Nothing answered at %s. Check that the relay setup finished, that "
             "the relay server is on, and that your provider's firewall (if it has one) lets the game's ports in."
             % address})
    else:
        out({"ok": True, "good": False, "message": "These didn't answer through the relay: %s. Run the relay setup "
             "again to refresh its ports." % ", ".join(bad)})


def settings_hosting():
    return bool(read_json(os.path.join(STATE, "coop.json"), {}).get("hosting"))


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as handle:
        json.dump(value, handle)
    os.replace(path + ".part", path)


def settings(co):
    """The launcher's co-op settings (coop.json). The phone has one kind of hosting: open to anyone with the link."""
    os.makedirs(STATE, exist_ok=True)
    s = co.load_settings(STATE)
    s["open"] = True
    s["enabled"] = True
    s["max_guests"] = max(1, min(co.MAX_OPEN_GUESTS, int(s.get("max_guests") or 3)))
    return s


def save(co, s):
    co.save_settings(STATE, s)


def server_running():
    try:
        return subprocess.run(["pgrep", "-x", "xi_map"], capture_output=True).returncode == 0
    except OSError:
        return False


def service_pid():
    try:
        with open(PID_FILE, encoding="ascii") as handle:
            pid = int(handle.read().strip())
        os.kill(pid, 0)
        with open("/proc/%d/cmdline" % pid, "rb") as handle:
            if b"xifo_coop.py" not in handle.read():
                return None
        return pid
    except (OSError, ValueError):
        return None


def server_name():
    """The server's name (SERVER_NAME): the Rules tab's file, then the app's Config tab file win over the default."""
    name = "A world"
    for path in ("settings/default/main.lua", "settings/main.lua", "settings/xifo_app_main.lua"):
        try:
            with open(os.path.join(SRV, path), encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            continue
        for m in re.finditer(r"(?m)^[ \t]*(?:xi\.settings\.main\.)?SERVER_NAME[ \t]*=[ \t]*(['\"])(.*?)\1", text):
            name = m.group(2)
    return name


def own_world(pp):
    """This phone's world has an id of its own. A database brought over from a PC carries the PC world's id, and a
    launcher then takes the phone's world for its own ("That invite is for your own world"). So the phone keeps the id
    it gave its world: when the database shows another one (it came from somewhere else), the world gets a new id.
    The phone's own backups carry the phone's id, so restoring one keeps it."""
    conn = connect(pp)
    try:
        current = pp.world_identity(conn, default_name=server_name())["id"]
        try:                               # every id this phone gave its world (an older backup has an older one)
            with open(WORLD_ID_FILE, encoding="ascii") as handle:
                mine = [line.strip() for line in handle if line.strip()]
        except OSError:
            mine = []
        if current not in mine:
            cur = conn.cursor()
            cur.execute("DELETE FROM coop_meta WHERE k = 'world_id'")
            conn.commit()
            cur.close()
            current = pp.world_identity(conn)["id"]
            log("Co-op: this phone's world now has an id of its own (its database came from another world).")
        if not mine or mine[-1] != current:
            mine = [i for i in mine if i != current][-20:] + [current]
            os.makedirs(os.path.dirname(WORLD_ID_FILE), exist_ok=True)
            with open(WORLD_ID_FILE + ".part", "w", encoding="ascii") as handle:
                handle.write("\n".join(mine) + "\n")
            os.replace(WORLD_ID_FILE + ".part", WORLD_ID_FILE)
        return current
    finally:
        conn.close()


def host_of(co, pp, s):
    return co.Host(cfg(), STATE, s, log=log)


def connect(pp):
    return pp.connect(cfg())


def visitor_kinds(hc):
    if hc is None:
        return {}
    try:
        return hc.visitors(hc.settings(STATE))
    except Exception:
        return {mode: True for mode in hc.VISITOR_KINDS}


# ------------------------------------------------------------------ the app's page
def status(co, pp, hc):
    s = settings(co)
    host = host_of(co, pp, s)
    address = s.get("address", "")
    kind = ("ipv6" if ":" in address else co.address_kind(address)) if address else ""
    fingerprint = co.server_fingerprint(SRV)
    note = read_json(NOTE_FILE, {})
    db_ok, guests, places, bans, world, link = False, [], [], [], {}, None
    try:
        own_world(pp)
        conn = connect(pp)
        try:
            world = pp.world_identity(conn, default_name=server_name())
        finally:
            conn.close()
        guests = host.guests()
        places = host.lockers()
        bans = host.bans()
        link = host.link()
        db_ok = True
    except Exception as e:
        note = dict(note, db_error=type(e).__name__)
    kinds = visitor_kinds(hc)
    out({
        "ok": True, "hosting": bool(s.get("hosting")), "listed": bool(s.get("listed")), "max_guests": int(s["max_guests"]),
        "max_most": co.MAX_OPEN_GUESTS, "about": s.get("about", ""), "about_most": co.ABOUT_MOST,
        "password": bool(s.get("password")), "port": int(s["port"]), "address": address, "address_kind": kind,
        "internet": bool(address) and (co.internet_address_ok(address) or ipv6_global(address)), "certificate": bool(fingerprint),
        "server": server_running(), "service": service_pid() is not None, "database": db_ok,
        "world": world.get("name", ""), "link": link or "", "banner": bool(co.banner_bytes(STATE)),
        "listing_note": note.get("announce", ""), "service_note": note.get("note", ""),
        "keep_days": pp.LOCKER_DAYS, "relay": relay_address(),
        "ports": [{"protocol": p, "port": n, "what": w} for p, n, w in co.ports_to_forward(int(s["port"]))],
        "visitors": [{"mode": int(m), "name": (hc.VISITOR_NAMES.get(m, str(m)) if hc else str(m)), "on": bool(on)}
                     for m, on in sorted(kinds.items())],
        "guests": [{"id": g["guest_id"], "name": g.get("local") or g["name"], "state": g["state"], "online": bool(g["online"]),
                    "arrived": str(g.get("arrived", ""))[:16]} for g in guests if g["state"] in ("active", "left")],
        "places": [{"id": p["guest_id"], "name": p["local"], "since": p["since"][:10], "expires": p["expires"][:10]}
                   for p in places],
        "bans": [{"kind": b["kind"], "value": b["value"], "name": b["reason"] or "A visitor", "since": b["since"][:10]}
                 for b in bans],
    })


def first_backup():
    """Like the launcher's first switch-on of co-op: a copy of the whole world before any visitor comes."""
    try:
        subprocess.run(["/usr/local/bin/xifo-backup", "manual"], capture_output=True, timeout=1800)
    except Exception:
        pass


def set_values(co, pp, hc, pairs):
    s = settings(co)
    was_hosting = bool(s.get("hosting"))
    kinds = None
    for pair in pairs:
        m = re.match(r"^([a-z_0-9]+)=(.*)$", pair, re.S)
        if not m:
            fail("unknown setting " + pair)
        key, value = m.group(1), m.group(2)
        on = value.strip().lower() in ("1", "true", "on", "yes")
        if key == "hosting":
            s["hosting"] = on
        elif key == "listed":
            s["listed"] = on
        elif key == "max_guests":
            try:
                n = int(value)
            except ValueError:
                fail("Visitors at most: a whole number")
            if not 1 <= n <= co.MAX_OPEN_GUESTS:
                fail("Visitors at most: 1 to %d" % co.MAX_OPEN_GUESTS)
            s["max_guests"] = n
        elif key == "about":
            s["about"] = co.clean_about(value)
        elif key == "password":
            if not value:
                fail("Type a password, or remove it.")
            s["password"] = co.hash_password(value)
        elif key == "password_clear":
            s["password"] = ""
        elif key.startswith("visitors_") and hc is not None:
            kinds = kinds or visitor_kinds(hc)
            try:
                mode = int(key[len("visitors_"):])
            except ValueError:
                fail("unknown kind of visitor")
            if mode not in kinds:
                fail("unknown kind of visitor")
            kinds[mode] = on
        else:
            fail("unknown setting " + key)
    if kinds is not None:
        if not any(kinds.values()):
            fail("Keep at least one kind of visitor. To take no visitors, switch hosting off.")
        hs = hc.settings(STATE)
        hc.set_visitors(hs, kinds)
        hc.save_settings(STATE, hs)
    if s.get("hosting") and not was_hosting:
        if not s.get("backup_done"):
            first_backup()
            s["backup_done"] = True
        try:
            conn = connect(pp)
            try:
                pp.set_world_name(conn, server_name())
            finally:
                conn.close()
        except Exception:
            pass
    save(co, s)
    messages = []
    if s.get("hosting") != was_hosting:
        write_config(co, pp, s)
        if server_running():
            messages.append("Restart the server: the world opens to visitors (or closes) when it starts again.")
    # (the service itself is started by the server's own start, which looks after it every few seconds: a program
    # started from here would end with this command, since proot-distro ends a session's programs with it)
    return messages


def write_config(co, pp, s):
    """modules/custom/lua/coop_config.lua for the server's co-op script (read when the server starts)."""
    hosting = bool(s.get("hosting") and s.get("address"))
    co.write_host_config(SRV, hosting, lambda: connect(pp), hosting)


def phone_bots():
    """The phone's own bot players (the Bots tab's file), for what visitors are told: (on, online) or None."""
    try:
        found = subprocess.run(["luajit", "/usr/local/lib/xifo/xifoctl.lua", SRV, "world", "bots"], capture_output=True,
                               text=True, timeout=30).stdout
        data = json.loads(found.strip().splitlines()[-1])
        for section in data.get("sections", []):
            if section.get("id") == "bots":
                values = {i["key"]: i["value"] for i in section.get("items", [])}
                return bool(values.get("enabled")), int(values.get("online") or 0)
    except Exception:
        pass
    return None


def tell_bots():
    """A visitor's launcher shows the host's rules from rates.json (the Rules tab's): the bot players there are the
    phone's own (the Bots tab keeps them), so those two lines are made to say what this world really has."""
    bots = phone_bots()
    path = os.path.join(STATE, "rates.json")
    rates = read_json(path, None)
    if bots is None or not isinstance(rates, dict):
        return
    if rates.get("bots") != bots[0] or rates.get("bots_online") != bots[1]:
        rates["bots"], rates["bots_online"] = bots[0], bots[1]
        with open(path + ".part", "w", encoding="utf-8") as handle:
            json.dump(rates, handle, indent=2)
        os.replace(path + ".part", path)


def prepare(co, pp, address):
    """Before the servers start (xifo-run): the hosting address is the one the server starts on."""
    s = settings(co)
    tell_bots()
    if address:
        s["address"] = address
        kind = co.address_kind(address)
        if ":" in address:               # an IPv6 world: reached on its own address (no router in between), like direct
            kind = "direct"
        s["mode"] = "direct" if kind == "direct" else "tailscale" if kind == "tailscale" else "lan"
    s["zoneip_set"] = ""                 # (the phone's own start sets the zone address, always)
    save(co, s)
    try:
        own_world(pp)
    except Exception as e:
        log("Co-op: could not check the world's id (%s)" % type(e).__name__)
    if s.get("hosting"):
        try:
            conn = connect(pp)
            try:
                pp.set_world_name(conn, server_name())
            finally:
                conn.close()
        except Exception as e:
            log("Co-op: could not name the world (%s)" % type(e).__name__)
    write_config(co, pp, s)
    out({"ok": True, "hosting": bool(s.get("hosting")), "address": s.get("address", ""), "mode": s["mode"]})


def guest_action(co, pp, what, guest_id, extra=None):
    s = settings(co)
    host = host_of(co, pp, s)
    rows = host.guests()
    guest = next((g for g in rows if g["guest_id"] == guest_id), None)
    if what == "kick":
        if guest is None or guest["state"] != "active":
            fail("That visitor isn't here any more.")
        if not guest["online"]:
            fail("%s isn't in the game right now." % (guest.get("local") or guest["name"]))
        host.kick(guest_id)
        return "%s is being logged out (it takes a few seconds)." % (guest.get("local") or guest["name"])
    if what == "send-home":
        if guest is None or guest["state"] != "active":
            fail("That visitor isn't here any more.")
        if guest["online"]:
            fail("%s is in the game: kick them first, then send them home." % (guest.get("local") or guest["name"]))
        try:
            host.send_home(guest_id)
        except pp.PassportError as e:
            fail(str(e))
        return "%s is packed for the trip home: their launcher picks the character up the next time it asks." % (
            guest.get("local") or guest["name"])
    if what == "ban":
        name = (guest.get("local") or guest["name"]) if guest else next(
            (p["local"] for p in host.lockers() if p["guest_id"] == guest_id), "")
        relayed = extra == "address" and bool(relay_address())
        who = host.ban(guest_id, reason=name, with_address=extra == "address" and not relayed)
        if who is None:
            fail("That visitor isn't here and has no kept place, so nothing was changed.")
        if guest is not None and guest["state"] == "active":
            keep = read_json(KEEPOUT_FILE, {})
            keep[guest_id] = time.time()
            write_json(KEEPOUT_FILE, keep)
        if relayed:
            return ("%s is banned from your world. (Only their launcher: through the relay every visitor has the "
                    "relay's address, so the address isn't banned.)" % who)
        return "%s is banned from your world." % who
    if what == "forget":
        if not host.forget(guest_id):
            fail("That isn't a kept place (a visitor who is here is sent home, not forgotten).")
        return "The kept place is cleared."
    fail("unknown action")


# ------------------------------------------------------------------ banner
def banner_list():
    items = []
    if os.path.isdir(DOWNLOAD):
        for n in os.listdir(DOWNLOAD):
            p = os.path.join(DOWNLOAD, n)
            if os.path.isfile(p) and n.lower().endswith(PICTURES):
                st = os.stat(p)
                items.append({"path": n, "name": n, "size": st.st_size, "time": int(st.st_mtime)})
    items.sort(key=lambda i: -i["time"])
    out({"ok": True, "storage": os.path.isdir(DOWNLOAD), "items": items[:40]})


def banner_set(co, rel):
    path = os.path.realpath(os.path.join(DOWNLOAD, rel))
    if not path.startswith(os.path.realpath(DOWNLOAD) + os.sep) or not os.path.isfile(path):
        fail("That picture isn't in Download.")
    try:
        co.set_banner(STATE, path)
    except ImportError:
        fail("The picture tools (Pillow) aren't installed yet. Run Update on the Server tab.")
    except Exception as e:
        fail("That picture could not be used (%s)." % type(e).__name__)
    if not co.banner_bytes(STATE):
        co.set_banner(STATE, None)
        fail("That picture is too big even after shrinking. Try a simpler one.")


# ------------------------------------------------------------------ the service
def start_service():
    if service_pid():
        return
    os.makedirs(os.path.dirname(PID_FILE), exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    with open(LOG_FILE, "a") as handle:
        proc = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "serve"], stdout=handle, stderr=handle,
                                stdin=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    with open(PID_FILE, "w", encoding="ascii") as handle:
        handle.write(str(proc.pid))


def stop_service():
    pid = service_pid()
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.1)
    try:
        os.remove(PID_FILE)
    except OSError:
        pass


def serve(co, pp, hc):
    """The service visitors' launchers talk to, with what the launcher's CO-OP page does every few seconds around it:
    the world list, visitors asked out after a ban, and closing the door when hosting is switched off."""
    stop = {"now": False}
    signal.signal(signal.SIGTERM, lambda *_a: stop.update(now=True))
    s = settings(co)
    host = host_of(co, pp, s)
    started_with = None
    mtime = 0
    last_guests, last_home, announced_close, no_server = 0, 0, False, 0
    try:
        own_world(pp)
    except Exception:
        pass
    log("Co-op: the service is on.")
    while not stop["now"]:
        now = time.time()
        try:
            m = os.path.getmtime(os.path.join(STATE, co.SETTINGS_FILE))
        except OSError:
            m = 0
        if m != mtime:                                # the app changed something: the same dict, so Host sees it
            mtime = m
            fresh = settings(co)
            s.clear()
            s.update(fresh)
        if not server_running():
            no_server = no_server or now
            if now - no_server > 20:
                break                                 # (the server was stopped: xifo-halt stops this too)
        else:
            no_server = 0
        shape = (s.get("address"), int(s.get("port", co.PORT)), bool(s.get("open")))
        if s.get("hosting"):
            host.closing, announced_close = False, False
            if host.running() and started_with != shape:
                host.stop()
            if not host.running():
                try:
                    host.start()
                    started_with = shape
                    if host.tls is None:
                        write_json(NOTE_FILE, {"note": "Start the server once: it makes its certificate, which visitors' "
                                                       "launchers check.", "announce": host.announce_note})
                except OSError as e:
                    write_json(NOTE_FILE, {"note": "Could not listen for visitors on port %s (%s)." % (s.get("port"), e),
                                           "announce": ""})
                    time.sleep(10)
                    continue
        else:
            # Hosting is off: no new arrivals. Visitors out of the game are packed for home, and the door stays open
            # (closed to arrivals) until each one's launcher has picked its character up; then the service stops.
            host.closing = True
            if now - last_home >= 20:
                last_home = now
                try:
                    if not announced_close:
                        announced_close = True
                        if any(g["state"] == "active" for g in host.guests()):
                            co.announce(SRV, "This world closes to visitors in one minute. Visitors: log out now, then "
                                             "press COME HOME in your launcher.")
                    host.send_everyone_home()
                    if not host.waiting():
                        log("Co-op: hosting is off and every visitor is home; the service stops.")
                        break
                except Exception as e:
                    log("Co-op: packing visitors for home failed (%s: %s)" % (type(e).__name__, e))
            if not host.running():
                try:
                    host.start()
                    started_with = shape
                except OSError:
                    pass
        keep = read_json(KEEPOUT_FILE, None)
        if keep:
            for guest_id, when in keep.items():
                host.out.setdefault(guest_id, (float(when), float(when)))
            write_json(KEEPOUT_FILE, {})
        if now - last_guests >= 10:
            last_guests = now
            try:
                host.guests()                         # (also asks banned visitors out again)
            except Exception:
                pass
            note = read_json(NOTE_FILE, {})
            if note.get("announce") != host.announce_note or (host.tls is not None and note.get("note")):
                write_json(NOTE_FILE, {"note": "" if host.tls is not None else note.get("note", ""),
                                       "announce": host.announce_note})
        time.sleep(2)
    host.stop()
    try:
        os.remove(PID_FILE)
    except OSError:
        pass
    log("Co-op: the service is off.")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "relay-check":
        relay_check(argv[2] if len(argv) > 2 else "", argv[3] if len(argv) > 3 else "", argv[4] if len(argv) > 4 else "")
        return
    if cmd == "stop":
        stop_service()
        out({"ok": True})
        return
    co, pp, hc = kit()
    if cmd == "status":
        status(co, pp, hc)
    elif cmd == "set":
        out({"ok": True, "messages": set_values(co, pp, hc, argv[2:])})
    elif cmd in ("kick", "send-home", "forget", "ban"):
        if len(argv) < 3 or not re.fullmatch(r"[0-9a-f]{16,32}", argv[2]):
            fail("which visitor?")
        out({"ok": True, "message": guest_action(co, pp, cmd, argv[2], argv[3] if len(argv) > 3 else None)})
    elif cmd == "unban":
        if len(argv) < 4 or argv[2] not in ("key", "ip"):
            fail("usage: unban key|ip <value>")
        host_of(co, pp, settings(co)).unban(argv[2], argv[3])
        out({"ok": True, "message": "The ban is lifted."})
    elif cmd == "banner-list":
        banner_list()
    elif cmd == "banner-set":
        if len(argv) < 3:
            fail("which picture?")
        banner_set(co, argv[2])
        out({"ok": True, "message": "Your world's banner is set."})
    elif cmd == "banner-remove":
        co.set_banner(STATE, None)
        out({"ok": True, "message": "The banner is removed."})
    elif cmd == "prepare":
        prepare(co, pp, argv[2] if len(argv) > 2 else "")
    elif cmd == "start":
        s = settings(co)
        if s.get("hosting") or any(g["state"] in ("active", "left") for g in host_of(co, pp, s).guests()):
            start_service()
            out({"ok": True, "service": True})
        else:
            out({"ok": True, "service": False})
    elif cmd == "serve":
        serve(co, pp, hc)
    else:
        fail("usage: xifo_coop.py status | set k=v... | kick|send-home|forget|ban <id> | unban <kind> <value> | "
             "banner-list | banner-set <file> | banner-remove | prepare <address> | start | stop | serve")


if __name__ == "__main__":
    try:
        main(sys.argv)
    except SystemExit:
        raise
    except Exception as problem:
        fail("Co-op: %s: %s" % (type(problem).__name__, str(problem)[:300]))
