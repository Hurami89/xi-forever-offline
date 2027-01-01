"""Port, the travel window (/port), as a part of the kit (2026-12-26, wildthing).

The add-on is addons-src/Port and is copied into Ashita at every PLAY like the kit's other add-ons. RULES > Comforts "Port
travel window" (rates "port_window", off by default) decides whether it loads with the game: sync() writes or removes its
line in the main window's start script at PLAY. Its server half (custom/late/fpxport.lua) always ships with the server and
follows the Fast travel switch.

Until v0.5.8 it was a separate download called FFXIPort. take_over() moves such an install across, once: both answer to
/port, so the old folder may not stay in Ashita. No GUI here, so it can be tested alone."""
import os
import re
import shutil
import time

KEY = "port_window"
ADDON = "Port"
OLD = "FFXIPort"
SCRIPTS = ("xiforever.txt", "phoenixsolo.txt", "dualbox.txt")
_PORT_LINE = re.compile(rb"([ \t]*(?:#[ \t]*)?/addon[ \t]+load[ \t]+)(FFXIPort|Port)([ \t]*(?:\r?\n)?)", re.I)
_PLUGIN = re.compile(rb"[ \t]*/load[ \t]+addons[ \t]*(?:\r?\n)?", re.I)
_PORT_AS_PLUGIN = re.compile(rb"([ \t]*)/load[ \t]+(FFXIPort|Port)([ \t]*(?:\r?\n)?)", re.I)
# Direct imports of Port.lua and its UI. Optional pictures and map data have fallbacks.
_REQUIRED = ("Port.lua",) + tuple("port/" + module + ".lua" for module in (
    "fpx", "model", "zone", "sync", "catalog", "config", "travel", "chatlog", "echo", "maps",
    "presence", "xifo_escape", "shared_ui", "ui/theme", "ui/rows", "ui/window", "ui/widgets",
    "ui/mapview", "ui/barbutton"))


def _missing(folder):
    for name in _REQUIRED:
        try:
            path = os.path.join(folder, name)
            if not os.path.isfile(path) or not os.path.getsize(path):
                return name
        except OSError:
            return name


def _plugin_first(raw):
    """An already present Port line bypasses ScriptManager.set and its plugin check."""
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    lines = raw[len(bom):].splitlines(keepends=True)
    plugin = next((i for i, line in enumerate(lines) if _PLUGIN.fullmatch(line)), None)
    if plugin is not None and plugin > 0:
        # On a script without a plugin line, selecting a card puts the loader
        # inside a one-launch block. GM removes that block before reading the
        # shared script. Keep the loader available for Port in both windows.
        import launcher_charcards as cards
        if (lines[plugin - 1].strip() == cards.BEGIN.encode("ascii")
                and plugin + 2 < len(lines) and lines[plugin + 2].strip() == cards.END.encode("ascii")):
            lines.insert(plugin - 1, lines.pop(plugin))
            plugin -= 1
    for pos, line in enumerate(lines):
        if _PORT_LINE.fullmatch(line) and not line.lstrip().startswith(b"#"):
            if plugin is not None and plugin < pos:
                break
            ending = b"\r\n" if b"\r\n" in raw else b"\n"
            load = lines.pop(plugin).rstrip(b"\r\n") if plugin is not None else b"/load addons"
            lines.insert(pos, load + ending)
            break
    return bom + b"".join(lines)


def _migrated_script(raw):
    """Keep one active load in its original place. Leave disabled lines disabled."""
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    lines = raw[len(bom):].splitlines(keepends=True)
    migrating = any((m := _PORT_LINE.fullmatch(line)) and m[2].lower() == b"ffxiport"
                    and not m[1].lstrip().startswith(b"#") for line in lines)
    kept, active = [], False
    for line in lines:
        match = _PORT_LINE.fullmatch(line)
        if match:
            if migrating and not match[1].lstrip().startswith(b"#"):
                if active:
                    continue
                active = True
            if match[2].lower() == b"ffxiport":
                line = match[1] + b"Port" + match[3]
        kept.append(line)
    return bom + b"".join(kept)


def _rename_lines(ashita, log, active_script=None, enabled=True):
    """"/addon load ffxiport" -> "/addon load Port" in every window's start script, on or commented out as it was."""
    try:
        plugins = {name.lower() for name in os.listdir(os.path.join(ashita, "plugins"))}
    except FileNotFoundError:
        plugins = set()
    except OSError:
        plugins = None
    for script in SCRIPTS:
        path = os.path.join(ashita, "scripts", script)
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError:
            continue
        # /load port asks Ashita for a DLL. Repair only exact, active lines
        # when no such plugin exists. Use the old add-on name for deduplication.
        bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
        lines = raw[len(bom):].splitlines(keepends=True)
        repaired = False
        for i, line in enumerate(lines):
            match = _PORT_AS_PLUGIN.fullmatch(line)
            if not match or plugins is None or match[2].decode("ascii").lower() + ".dll" in plugins:
                continue
            if script == active_script and not enabled:
                lines[i] = b""
            else:
                lines[i] = match[1] + b"/addon load FFXIPort" + match[3]
                repaired = True
        new = _migrated_script(bom + b"".join(lines))
        if repaired or (script == active_script and enabled):
            new = _plugin_first(new)
        if new != raw:
            with open(path + ".tmp", "wb") as handle:
                handle.write(new)
            os.replace(path + ".tmp", path)
            log(f"Port: updated the travel window load lines in {script}.")


def _move_old(kit, ashita, log):
    """The FFXIPort folder goes to backups/port. Its settings and favorites (config/addons/FFXIPort) stay where they are;
    Port copies them itself. A link or somebody's own git checkout is left alone: no line loads it any more."""
    folder = os.path.join(ashita, "addons", OLD)
    if os.path.isdir(folder) and not os.path.islink(folder) and not os.path.exists(os.path.join(folder, ".git")):
        keep = os.path.join(kit, "backups", "port", f"{OLD}-{time.strftime('%Y%m%d-%H%M%S')}")
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        shutil.move(folder, keep)
        log(f"Port is part of XI: Forever Offline now: the separate {OLD} add-on was moved to {keep}.")
    import launcher_thirdparty
    launcher_thirdparty.forget(kit, "ffxiport")


def sync(kit, ashita, boot_name, on, log=print):
    """At PLAY, after the kit's add-ons were copied. -> whether Port loads with the game: `on`, or True when an installed
    FFXIPort was loaded by the main window (the caller then saves the switch as on)."""
    import launcher_core as core
    scripts = core.ScriptManager(ashita, boot_name)
    scripts.prepare()
    enabled = scripts.enabled("addon")
    on = bool(on) or OLD.lower() in enabled
    folder = os.path.join(ashita, "addons", ADDON)
    missing = _missing(folder)
    if missing and on:
        # The bulk copy aborts on the first locked add-on. Retry only Port from the packaged files.
        source = os.path.join(kit, "addons-src", ADDON)
        if _missing(source) is None:
            try:
                shutil.copytree(source, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.before-*", "*.bak"))
                missing = _missing(folder)
            except OSError as error:
                log(f"Port: could not complete the add-on refresh ({type(error).__name__}).")
    if missing:
        # A failed add-on refresh must not retire the sole working installation.
        if os.path.isdir(os.path.join(ashita, "addons", OLD)) or OLD.lower() in enabled:
            log(f"Port is missing {missing}. Keeping FFXIPort until the next successful refresh.")
            return on
        if on:
            log(f"Port is missing {missing}. Check addons-src/Port and retry PLAY.")
            return on
    else:
        _rename_lines(ashita, log, scripts.script_name, on)
    try:
        _move_old(kit, ashita, log)
    except OSError as e:
        log(f"Port: the old {OLD} folder could not be moved ({e}) - tried again at the next PLAY.")
    loaded = ADDON.lower() in scripts.enabled("addon")
    if on and not loaded:
        scripts.set("addon", ADDON, True)
        log("Port: the travel window now loads with the game (/port).")
    elif not on and loaded:
        scripts.set("addon", ADDON, False)
        log("Port is off: it no longer loads with the game.")
    return on
