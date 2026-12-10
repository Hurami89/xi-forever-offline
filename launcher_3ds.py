"""The 3DS client: built on this PC from the player's own game, put on the 3DS's SD card or sent to it over Wi-Fi.

The 3DS client (XI on Anything's 3DS port) cannot be downloaded ready-made: its app holds code translated from the
player's own FFXiMain.dll, and its data is made from the player's own DAT files. So the launcher installs its source
(thirdparty.json "xi3ds", into xi3ds\\) and runs that source's own tools, which need Python 3.12 (not the launcher's):
  xi3ds\\tools\\setup_3ds.py --kit <kit> --json   builds the app and data into 3ds-card\\ (about an hour the first time)
  xi3ds\\tools\\card3ds.py send ... --json         puts 3ds-card\\ on the SD card, or on the 3DS over FTP (ftpd)
  xi3ds\\tools\\xifo_kit.py qr ...                 the sign-in code the 3DS's "Scan QR code" reads
Each prints one JSON object a line ({"t": "step" | "note" | "progress" | "check" | "drives" | "done" | "error"}).
This file has no window: launcher_3ds_gui.py is the page.

The 3DS service (launcher_3ds_service.py, TCP 54290) starts with the world when "3ds_service" is on in config.json:
the 3DS's Squad, Hardcore, Visit and Co-op pages go through it.
"""
import json
import os
import shutil
import subprocess
import sys

import launcher_core as core

ITEM = "xi3ds"                                   # thirdparty.json's item
SOURCE = "xi3ds"                                 # where it unpacks, in the kit
CARD = "3ds-card"                                # what the 3DS gets, in the kit (hard links into xi3ds\build\3ds)
SERVICE_PORT = 54290
# The accounts the launcher keeps a password for (the main one, the dualbox window's, the GM's), as in the tool's
# xifo_kit.ACCOUNT_KEYS.
ACCOUNT_KEYS = (("game_user", "game_pass"), ("game_user2", "game_pass2"), ("game_user_gm", "game_pass_gm"))
SERVICE_RULE = "XI Forever Offline 3DS"
AZAHAR = "azahar"                                # thirdparty.json's item, and where it unpacks in the kit
# Azahar runs portable when a "user" folder is beside it: its settings and its SD card (user\sdmc) stay in the kit.
# Its first start would ask about updates over the game, so a new config says no.
AZAHAR_CONFIG = """[Miscellaneous]
check_for_update_on_start\\default=false
check_for_update_on_start=false
"""
# The 3DS app's sound needs sdmc:/3ds/dspfirm.cdc, the 3DS's sound firmware, which only a real 3DS can dump. Azahar's
# usual sound emulation (HLE) never runs it, only logs its hash, so any file does there. With Azahar set to LLE sound,
# the real file is needed after all.
AZAHAR_DSP = b"XI on Anything: a stand-in for Azahar, whose HLE sound needs no DSP firmware.\n"
PYTHON_WINGET = "Python.Python.3.12"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class N3dsError(Exception):
    pass


def source_dir(kit):
    return os.path.join(kit, SOURCE)


def card_dir(kit):
    return os.path.join(kit, CARD)


def installed(kit):
    return os.path.isfile(os.path.join(source_dir(kit), "tools", "setup_3ds.py"))


def build_id(kit):
    """The 3DS source's commit (BUILD_ID in its archive), or ''."""
    try:
        with open(os.path.join(source_dir(kit), "BUILD_ID"), encoding="ascii") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def python312():
    """The command that runs Python 3.12 or newer (the 3DS tools' own), or None. The launcher's Python is not used:
    the tools install their own packages (capstone, pefile, pillow, qrcode) with pip."""
    tries = [["py", "-3.12"], ["py", "-3"], ["python3.12"], ["python"]] if os.name == "nt" else [["python3.12"], ["python3"]]
    for cmd in tries:
        if not shutil.which(cmd[0]):
            continue
        try:
            out = subprocess.run(cmd + ["-c", "import sys; print(sys.version_info >= (3, 12))"], capture_output=True,
                                 text=True, timeout=20, creationflags=NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if out.returncode == 0 and out.stdout.strip() == "True":
            return cmd
    return None


def install_python():
    """winget's Python 3.12, as the 3DS port's own setup-3ds.bat installs it. Returns (ok, text)."""
    if os.name != "nt" or not shutil.which("winget"):
        return False, "Install Python 3.12 or newer from python.org, then come back to this page."
    out = subprocess.run(["winget", "install", "-e", "--id", PYTHON_WINGET, "--accept-source-agreements",
                          "--accept-package-agreements"], capture_output=True, text=True, errors="replace",
                         creationflags=NO_WINDOW)
    if python312():
        return True, "Python 3.12 installed."
    return False, "Python did not install: " + ((out.stdout or "") + (out.stderr or "")).strip()[-300:]


def tool(kit, name):
    return os.path.join(source_dir(kit), "tools", name)


def run_events(cmd, on_event, procs=None):
    """Runs one of the 3DS tools and hands each event to on_event (from this thread). Lines that are not JSON (a tool
    that printed past --json) come as notes. Returns the last "done" event; an "error" event raises N3dsError.
    procs, a list, gets the process so Stop can end it."""
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                             encoding="utf-8", creationflags=NO_WINDOW, env=dict(os.environ, PYTHONUNBUFFERED="1"))
    except OSError as e:
        raise N3dsError(f"Could not start {os.path.basename(cmd[-1])}: {e}") from None
    if procs is not None:
        procs.append(p)
    done = error = None
    for line in p.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
            if not isinstance(event, dict) or "t" not in event:
                raise ValueError
        except ValueError:
            event = {"t": "note", "text": line}
        if event["t"] == "done":
            done = event
        elif event["t"] == "error":
            error = event.get("text", "")
        elif event["t"] == "stopped":
            error = "Stopped. Build again to carry on from where it was."
        on_event(event)
    code = p.wait()
    if procs is not None and p in procs:
        procs.remove(p)
    if error is not None:
        raise N3dsError(error)
    if code:
        raise N3dsError(f"{os.path.basename(cmd[1] if len(cmd) > 1 else cmd[0])} stopped ({code}).")
    return done or {}


def setup_cmd(kit, python, *args):
    return python + [tool(kit, "setup_3ds.py"), "--kit", kit, "--json", "--sd", card_dir(kit)] + list(args)


def check(kit, python, on_event):
    """What this PC lacks for the build, and what it can run at once: {"missing": [lines; empty = ready], "cores",
    "ram_gb", "jobs" (the workers Auto uses), "dump_windows"}."""
    found = {}

    def keep(event):
        if event["t"] == "check":
            found.update(event)
        on_event(event)
    try:
        run_events(python + [tool(kit, "setup_3ds.py"), "--check", "--json"], keep)
    except N3dsError:
        if not found:
            raise
    found.setdefault("missing", [])
    return found


def install_tools(kit, python, on_event, procs=None):
    """devkitPro's 3DS compiler and the Python packages (the tools' own --install). devkitPro's installer opens a
    window of its own the first time."""
    return run_events(python + [tool(kit, "setup_3ds.py"), "--install", "--check", "--json"], on_event, procs)


def build(kit, python, on_event, procs=None, zones=None, redo=False, jobs=0, hidden=False):
    """The app and the data, into 3ds-card\\. jobs: workers at once (0 = what this PC suits); hidden: the game copies
    that make the 3D areas open no window. Returns the "done" event (card, server, version, loader, set, game)."""
    os.makedirs(card_dir(kit), exist_ok=True)
    args = []
    if zones:
        args += ["--zones", zones]
    if redo:
        args.append("--redo-data")
    if jobs:
        args += ["--jobs", str(int(jobs))]
    if hidden:
        args.append("--dump-hidden")
    return run_events(setup_cmd(kit, python, *args), on_event, procs)


def drives(kit, python):
    """[{"root", "label", "3ds"}]: the PC's removable drives, the 3DS cards first."""
    found = []
    run_events(python + [tool(kit, "card3ds.py"), "drives", "--json"],
               lambda e: found.extend(e.get("drives") or []) if e["t"] == "drives" else None)
    return found


def deliver(kit, python, on_event, to=None, ftp=None, procs=None, link=False):
    """3ds-card\\ to the card at to (E:\\) or to the 3DS's FTP server at ftp (address[:port]). link: hard links,
    for Azahar's card on the kit's own drive."""
    cmd = python + [tool(kit, "card3ds.py"), "send", card_dir(kit), "--json"]
    cmd += ["--to", to] if to else ["--ftp", ftp]
    if link:
        cmd.append("--link")
    return run_events(cmd, on_event, procs)


def azahar_exe(kit):
    return os.path.join(kit, AZAHAR, "azahar.exe")


def azahar_card(kit):
    return os.path.join(kit, AZAHAR, "user", "sdmc")


def azahar_ready(kit):
    """Azahar's portable folders, its first settings and the sound firmware's stand-in when it has none. Returns its
    card folder."""
    card = azahar_card(kit)
    os.makedirs(card, exist_ok=True)
    dsp = os.path.join(card, "3ds", "dspfirm.cdc")
    if not os.path.exists(dsp):
        os.makedirs(os.path.dirname(dsp), exist_ok=True)
        with open(dsp, "wb") as handle:
            handle.write(AZAHAR_DSP)
    config = os.path.join(kit, AZAHAR, "user", "config", "qt-config.ini")
    if not os.path.exists(config):
        os.makedirs(os.path.dirname(config), exist_ok=True)
        with open(config, "w", encoding="utf-8") as handle:
            handle.write(AZAHAR_CONFIG)
    return card


def start_azahar(kit):
    """Azahar, running the 3DS app from its card."""
    app = os.path.join(azahar_card(kit), "3ds", "xizone.3dsx")
    if not os.path.exists(app):
        raise N3dsError("Azahar has no 3DS app yet: press Play in Azahar again.")
    return subprocess.Popen([azahar_exe(kit), app], cwd=os.path.dirname(azahar_exe(kit)))


def accounts(cfg):
    """The logins the launcher keeps a password for, the main one first: the ones a sign-in code can hold."""
    found = []
    for user_key, pass_key in ACCOUNT_KEYS:
        login = cfg.get(user_key, "")
        if login and cfg.get(pass_key) and login.lower() not in (f.lower() for f in found):
            found.append(login)
    return found


def sign_in_code(kit, python, out_png, address=None, data_set="", account=None):
    """The 3DS's sign-in code (address, versions, and one of accounts() with its password) as a picture. The tool
    reads the password from config.json itself. Returns the line without its password."""
    cmd = python + [tool(kit, "xifo_kit.py"), "qr", "--kit", kit, "--out", out_png, "--set", data_set or ""]
    if address:
        cmd += ["--address", address]
    if account:
        cmd += ["--account", account]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    if out.returncode:
        raise N3dsError("No sign-in code: " + (out.stderr or out.stdout).strip()[-300:])
    return out.stdout.strip()


def stale(cfg, built):
    """Why the 3DS data is out of date for this world ('' when it is not): the game folder changed, or the Era-DATs
    were applied after the build. built is config.json's "3ds_built"."""
    if not built:
        return ""
    if os.path.normcase(built.get("game_dir", "")) != os.path.normcase(cfg.get("ffxi_client_dir", "")):
        return "The game folder changed since the 3DS data was built: build it again."
    era = os.path.join(core.KIT_DIR, "dat-backup")
    try:
        if os.path.getmtime(era) > built.get("at", 0):
            return "The Era-DATs changed since the 3DS data was built: build again (Rebuild all data)."
    except OSError:
        pass
    return ""


def service_cmd(kit, address="0.0.0.0"):
    return core.py_cmd(os.path.join(kit, "launcher_3ds_service.py"), "--kit", kit, "--address", address,
                       "--port", str(SERVICE_PORT), unbuffered=True)


def firewall_script(server_dir):
    """PowerShell that lets the home network reach the game servers and the 3DS service, and removes the block rules
    Windows makes when its prompt is cancelled, as co-op's does. The rule has its own name, so co-op closing its door
    when hosting stops leaves the 3DS's open."""
    import launcher_coop as co
    programs = ", ".join("'" + os.path.normpath(os.path.join(server_dir, name + ".exe")).replace("'", "''") + "'"
                         for name in co.SERVER_PROGRAMS)
    return (f"$n = '{SERVICE_RULE}'; Get-NetFirewallRule -DisplayName $n -ErrorAction SilentlyContinue | Remove-NetFirewallRule; "
            f"foreach ($p in @({programs})) {{ "
            "Get-NetFirewallApplicationFilter -Program $p -ErrorAction SilentlyContinue | Get-NetFirewallRule | "
            "Where-Object { $_.Action -eq 'Block' -and $_.Direction -eq 'Inbound' } | Remove-NetFirewallRule; "
            "New-NetFirewallRule -DisplayName $n -Direction Inbound -Action Allow -Program $p -RemoteAddress LocalSubnet "
            "-Profile Any | Out-Null }; "
            f"New-NetFirewallRule -DisplayName $n -Direction Inbound -Action Allow -Protocol TCP -LocalPort {SERVICE_PORT} "
            "-RemoteAddress LocalSubnet -Profile Any | Out-Null; (Get-NetFirewallRule -DisplayName $n | Measure-Object).Count")


def service_firewall_open(server_dir, run=subprocess.run):
    """Lets the 3DS reach the world and the service from this network (the launcher runs as administrator). Returns
    (ok, text)."""
    import launcher_coop as co
    if os.name != "nt":
        return True, (f"If this PC has a firewall switched on, let in TCP port {SERVICE_PORT} and the game servers from "
                      "your network.")
    expected = len(co.SERVER_PROGRAMS) + 1
    script = firewall_script(server_dir)
    try:
        out = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], capture_output=True,
                  text=True, errors="replace", creationflags=NO_WINDOW, timeout=60)
    except Exception as e:
        return False, f"Could not change the Windows firewall ({type(e).__name__})."
    if out.returncode == 0 and (out.stdout or "").strip().splitlines()[-1:] == [str(expected)]:
        return True, "Windows firewall: the 3DS can reach this PC."
    return False, ("Could not let the 3DS through Windows' firewall, so it may not reach this PC. The launcher needs to "
                   "run as administrator for it.")


def save_config(kit, cfg, key, value):
    """One value in config.json and in cfg (the launcher's copy). None removes it."""
    path = os.path.join(kit, "config.json")
    with open(path, encoding="utf-8-sig") as handle:
        stored = json.load(handle)
    for target in (stored, cfg):
        if value is None:
            target.pop(key, None)
        else:
            target[key] = value
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(stored, handle, indent=2)


def coop_hosting(kit):
    """How co-op hosts, for the 3DS: '' when it does not, 'lan' on the home network (the 3DS plays too), else the kind
    of address ('tailscale', 'direct'), which the 3DS cannot reach."""
    import launcher_coop as co
    settings = co.load_settings(kit)
    if not (settings.get("enabled") and settings.get("hosting") and settings.get("address")):
        return ""
    return co.address_kind(settings["address"])


def trip_lines(cfg, kit):
    """What other PCs' trip markers in the character folder mean here, as lines for the log and the 3DS page."""
    import launcher_3ds_service as service
    return [f"{name} is on a trip to {world} from another PC: play it there, or wait until it comes home."
            for name, world in service.trips_elsewhere(cfg, kit)]


def before_servers(kit, cfg, hosting, log):
    """Called by PLAY before the servers start, after co-op's own setup. With the 3DS switched on, the world answers on
    this PC's LAN address (the 3DS cannot reach 127.0.0.1; the game on this PC can reach either). Co-op hosting keeps
    its own address: on the home network the 3DS shares it, on any other the 3DS sits this one out. Switched off, an
    address this page set goes back to 127.0.0.1, and nothing else is touched. Returns the address the service answers
    on, or None for no service."""
    import launcher_coop as co
    import launcher_3ds_service as service
    try:
        for line in trip_lines(cfg, kit):
            log(line)
    except OSError:
        pass
    set_by_us = cfg.get("3ds_zoneip_set") or ""
    if not cfg.get("3ds_service"):
        if set_by_us:
            if co.zone_address(cfg) == set_by_us and not hosting:
                co.set_zone_address(cfg, "127.0.0.1")
                log("3DS: switched off, the world is private to this PC again.")
            save_config(kit, cfg, "3ds_zoneip_set", None)
        return None
    try:
        service.mark_trips(cfg, kit, co.away(cfg))
    except Exception as e:
        log(f"3DS: the character folder's trip notes were not updated ({e}).")
    current = co.zone_address(cfg)
    if hosting:
        if co.address_kind(current or "") == "lan":
            return current
        log("3DS: co-op hosts this world over the internet, which the 3DS cannot reach, so it cannot join this time. "
            "Host on your home network (CO-OP page) to play from both.")
        return None
    lan = co.suggest_address("lan")
    if not lan:
        log("3DS: this PC is on no local network, so the 3DS cannot reach the world this time.")
        return None
    if current != lan:
        co.set_zone_address(cfg, lan)
        log(f"3DS: the world now answers on {lan}, for the 3DS and this PC.")
    if set_by_us != lan:
        save_config(kit, cfg, "3ds_zoneip_set", lan)
    return lan


def start_service(kit, address, logs, log):
    """The 3DS service, with the world. Returns its process or None."""
    import socket
    with socket.socket() as probe:
        try:
            probe.bind((address, SERVICE_PORT))
        except OSError:
            log(f"3DS: port {SERVICE_PORT} is taken, so the 3DS's Forever Offline pages are off this time.")
            return None
    try:
        handle = open(os.path.join(logs, "3ds-service.log"), "wb")
        proc = subprocess.Popen(service_cmd(kit, address), cwd=kit, stdin=subprocess.DEVNULL, stdout=handle,
                                stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        handle.close()
    except Exception as e:
        log(f"3DS: the service did not start ({e}).")
        return None
    log(f"3DS service started on {address}:{SERVICE_PORT}.")
    return proc


if __name__ == "__main__":         # a quick look from a console: python launcher_3ds.py
    kit = core.KIT_DIR
    print("source:", "installed " + build_id(kit) if installed(kit) else "not installed")
    print("python:", python312())
    sys.exit(0)
