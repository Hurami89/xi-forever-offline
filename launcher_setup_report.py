r"""What a player's game is set up with, for the devs who read their logs (2026-12-29).

  launcher.log, at every PLAY    play_lines(): the game's version, the rules, the add-ons and plugins the start script
                                 loads, and what changed since the PLAY before (kept in logs\last-setup.json). Through
                                 Ashita or VanaCore; vana-client loads none of these
  setup.txt in the log bundle    text(): the same with versions and where each comes from, what is installed but off,
                                 the Ashita plugins of the boot file, the game's and the era files' state, the mods, the
                                 HD packs (XIPivot overlays) and the shaders: dgVoodoo, ReShade, its preset and effects

It lists what is set to load. What a player loads or unloads by hand in the game, or an add-on that failed to start, is
not known here. Only the names on the load lines are read from the start script: never a key bind, a command, or what
follows a name. Of a ReShade preset only its file name and the effects it has on. Nothing of config.json, no folder paths
and no rates.json go in.

No GUI code.
"""
import json
import os
import re

import launcher_core as core

LAST = "last-setup.json"
LOAD = re.compile(r"^\s*/(addon\s+load|load)\s+(\S.*)", re.I)
A_PATH = "(a path)"                 # shown for a load line whose name can't be told from its folders
SCRIPT = re.compile(r"(?mi)^script[ \t]*=[ \t]*(.*?)[ \t]*$")
POL = re.compile(r"(?ms)^\[ashita\.polplugins\]\s*$(.*?)(?=^\[|\Z)")


def _read(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as handle:
            return handle.read()
    except (OSError, ValueError):           # (ValueError: a NUL in the name)
        return None


def _base(name):
    """The last part of a name or a path: a report never shows a folder."""
    return re.split(r"[\\/]", str(name).strip().strip('"').rstrip("\\/"))[-1]


def _load_name(rest, plugin, known=()):
    """The name on a load line. Of a path only a .dll's own name is shown: any other part could be a folder, and a folder
    can be somebody's name (C:\\Users\\Jane Doe). known: the installed names in lower case, shown whatever words follow them."""
    rest = rest.strip()
    first = rest.split()[0].strip('"')
    if plugin and first.lower().endswith(".dll"):
        first = first[:-4]
    if first.lower() in known:
        return first
    quoted = re.match(r'"([^"]*)"', rest)
    whole = quoted.group(1) if quoted else re.split(r"\s[;#]", rest)[0]
    words = whole.split()
    if re.search(r"[\\/:]", whole):
        if not (plugin and whole.lower().endswith(".dll") and (quoted or len(words) == 1)):
            return A_PATH
        name = _base(whole)
    else:
        name = words[0].strip('"') if words else ""
    return name[:-4] if plugin and name.lower().endswith(".dll") else name


def _installed(names_in, ashita_dir):
    """The installed names in lower case; none when the folder can't be read (the load lines are still listed)."""
    try:
        return {n.lower() for n in names_in(ashita_dir)}
    except OSError:
        return set()


def loaded(ashita_dir, boot_name):
    """{"addons": [...], "plugins": [...], "pol": [...]} the boot file starts the game with, in load order.
    None for addons and plugins when the start script can't be read, and for all three without the boot file."""
    out = {"addons": None, "plugins": None, "pol": None}
    boot = _read(os.path.join(ashita_dir or "", "config", "boot", boot_name or core.DEFAULT_BOOT))
    if boot is None:
        return out
    out["pol"] = []
    section = POL.search(boot)
    for line in section.group(1).splitlines() if section else ():
        found = re.match(r"\s*([\w.-]+)\s*=\s*(\S+)", line)
        if found and found.group(2).lower() not in ("0", "false"):
            out["pol"].append(found.group(1))
    named = SCRIPT.search(boot)
    script = _read(os.path.join(ashita_dir, "scripts", (named.group(1) if named else "") or "default.txt"))
    if script is None:
        return out
    out["addons"], out["plugins"] = [], []
    known = {False: _installed(core.list_addons, ashita_dir), True: _installed(core.list_plugins, ashita_dir)}
    for line in script.splitlines():
        found = LOAD.match(line)
        if found:
            plugin = found.group(1).lower() == "load"
            names = out["plugins" if plugin else "addons"]
            name = _load_name(found.group(2), plugin, known[plugin])
            if name and name.lower() not in (n.lower() for n in names):
                names.append(name)
    return out


def game_text(game_dir):
    """The game's version in words, and whether an update stopped part-way."""
    import launcher_game
    import launcher_gamefiles
    build = launcher_game.game_build(game_dir) if game_dir else None
    if not build:
        return "version unknown (FFXiMain.dll not found or not readable)"
    text = "%s (built %04d-%02d-%02d)" % ((launcher_game.build_text(build),) + tuple(build))
    if launcher_game.too_old(build):
        text += ", OLDER than the server needs"
    if launcher_gamefiles.update_pending(game_dir):
        text += ", an update stopped part-way"
    return text


def mode_text(mode, plus=False):
    """The rules a PLAY uses, from the launcher's mode number (launcher_hardcore)."""
    import launcher_hardcore as hc
    if mode not in hc.MODES:
        return "PLAY (the player's own rules)"
    if mode == hc.ERA:
        return "Era+" if plus else "Era"
    return hc.MODES[mode] + (" permadeath" if plus and mode == 4 else "")


def _names(names):
    return "could not be read" if names is None else ", ".join(names) or "none"


def _changes(before, now):
    """["on: ...", "off: ..."] between two loaded() results; [] when nothing changed or one could not be read."""
    on, off = [], []
    for key, word in (("addons", ""), ("plugins", " (plugin)"), ("pol", " (PlayOnline plugin)")):
        old, new = before.get(key), now.get(key)
        if not isinstance(old, list) or not isinstance(new, list):
            continue
        had, have = {str(n).lower() for n in old}, {n.lower() for n in new}
        on += [n + word for n in new if n.lower() not in had]
        off += [str(n) + word for n in old if str(n).lower() not in have]
    return [label + ", ".join(names) for label, names in (("turned on: ", on), ("turned off: ", off)) if names]


def play_lines(logs_dir, ashita_dir, boot_name, game_dir, mode="", save=True):
    """The lines PLAY writes to launcher.log. Remembers this setup for the next PLAY (one entry for each boot file, so
    the GM game is not compared with the main one)."""
    boot_name = boot_name or core.DEFAULT_BOOT
    now = loaded(ashita_dir, boot_name)
    now["game"] = game_text(game_dir)
    lines = ["Setup: game " + now["game"] + (f"; rules: {mode}" if mode else "") + ".",
             "Setup: add-ons on: " + _names(now["addons"]) + ".",
             "Setup: plugins on: " + _names(now["plugins"])
             + (f"; PlayOnline plugins: {', '.join(now['pol'])}" if now["pol"] else "") + "."]
    path = os.path.join(logs_dir, LAST)
    try:
        kept = json.loads(_read(path) or "{}")
    except (ValueError, RecursionError):
        kept = {}
    kept = kept if isinstance(kept, dict) else {}
    before = kept.get(boot_name)
    if isinstance(before, dict):
        changes = _changes(before, now)
        if before.get("game") != now["game"]:
            changes.append(f"game was {before.get('game')}")
        lines.append("Setup: since the last PLAY: " + ("; ".join(changes) or "no change") + ".")
    if save:
        # what could not be read this time keeps its older list, so the next PLAY still has something to compare with
        kept[boot_name] = {k: v if v is not None else (before or {}).get(k) if isinstance(before, dict) else None
                           for k, v in now.items()}
        try:
            with open(path + ".tmp", "w", encoding="utf-8") as handle:
                json.dump(kept, handle, indent=1)
            os.replace(path + ".tmp", path)
        except OSError:                     # (read-only, or another program has it open) the list still goes in the log
            try:
                os.remove(path + ".tmp")
            except OSError:
                pass
    return lines


def _mods(kit, server_dir=None):
    """Every mod the Mods page knows, with its state there, and the ones it remembers whose files are gone."""
    import launcher_mods as lm
    found, reg = lm.find_mods(kit), lm.load_registry(kit)
    version = lm.forever_version(kit, server_dir)
    words = {"ok": "on", "waiting": "on, but waits: not made for this version", "reapply": "on, to be applied again",
             "broken": "broken"}
    inside = os.path.normcase(os.path.abspath(lm.mods_dir(kit))) + os.sep
    out = []
    for name, info in sorted(found.items()):
        if info["problems"] and not os.path.normcase(os.path.abspath(info["path"])).startswith(inside):
            out.append("a mod kept outside the mods folder (broken)")      # (its key can be its folder's name)
            continue
        entry = reg["mods"].get(name)
        have = (entry.get("installed_version") if isinstance(entry, dict) else None) or info["manifest"].get("version")
        try:
            state = lm.status(kit, server_dir, name, info, reg, version)
        except Exception:
            state = "state unknown"
        out.append(f"{_base(name)} ({_base(have) + ', ' if have else ''}{words.get(state, state)})")
    out += [f"{_base(name)} (NOT INSTALLED, was {'on' if isinstance(entry, dict) and entry.get('enabled') else 'off'})"
            for name, entry in sorted(reg["mods"].items()) if name not in found]
    return ["  " + line for line in out] or ["  none"]


def _pack_name(name, have):
    """An overlay's name as its folder has it (have: {lower case: name} of the installed packs), else without quotes and the
    note behind it; "" for a line that is only a note. A pack is one folder name; anything else is a path."""
    name = name.strip()
    if name.strip('"').lower() in have:
        return have[name.strip('"').lower()]
    if name.startswith('"'):
        name = name[1:].split('"')[0].strip()
    else:
        name = re.split(r"(?:^|[ \t]+)[;#]", name)[0].strip()
    return A_PATH if re.search(r"[\\/:]", name) else have.get(name.lower(), name)


def _pivot_root(ashita_dir):
    """(the folder pivot.ini sends XIPivot to, whether it can be looked at here), or None for the usual one. Quotes, a note
    and the section are read as launcher_hd.fix_root does."""
    import launcher_hd as hd
    ini = hd._read_ini(ashita_dir) or ""
    for found in hd._ROOT.finditer(ini):
        sections = re.findall(r"(?m)^[ \t]*\[([^]\r\n]+)\]", ini[:found.start()])
        value = re.fullmatch(r'(?:"([^"]+)"|([^";#][^"]*?))(?:[ \t]+[;#].*)?', found.group(2))
        if not value or sections and sections[-1].strip().lower() != "settings":
            continue
        root = value.group(1) or value.group(2)
        if os.name != "nt":
            if re.match(r"[A-Za-z]:", root):          # (a drive letter of Proton's: not ours to resolve)
                return root, False
            root = root.replace("\\", os.sep)
        root = os.path.join(ashita_dir, root)          # (a relative one is Ashita's, not the launcher's)
        if os.path.normcase(os.path.abspath(root)) != os.path.normcase(os.path.abspath(hd.dats_dir(ashita_dir))):
            return root, True
    return None


def overlay_lines(ashita_dir, pivot_on):
    """The HD packs in XIPivot's folder, the one that wins first. pivot_on: None when the boot file can't be read."""
    import launcher_hd as hd
    if not ashita_dir:
        return ["  no Ashita folder set"]
    have = {p["name"].lower(): p["name"] for p in hd.installed(ashita_dir)}
    listed = [name for name in (_pack_name(n, have) for n in hd.read_overlays(ashita_dir)) if name]
    root = _pivot_root(ashita_dir)
    if root:
        gone = root[1] and not os.path.isdir(root[0])
        out = ["  XIPivot is set to a folder that is gone, so none of these load" if gone else
               "  XIPivot is set to another folder; what is in it was not checked", *(f"  {name} (listed)" for name in listed)]
    else:
        on = [name.lower() for name in listed]
        out = [f"  {have[name.lower()]} (on)" if name.lower() in have else
               f"  {name} (listed, but NOT INSTALLED or no game files in it)" for name in listed]
        out += [f"  {name} (off)" for low, name in have.items() if low not in on]
    if out and pivot_on is None:
        out.insert(0, "  whether XIPivot itself is on could not be read")
    elif out and not pivot_on:
        out.insert(0, "  XIPivot itself is off, so none of these load")
    elif out and not hd.pivot_installed(ashita_dir):
        out.insert(0, "  XIPivot itself is NOT INSTALLED, so none of these load")
    return out or ["  none"]


def _ini_value(text, *keys):
    for key in keys:
        found = re.search(r"(?mi)^[ \t]*%s[ \t]*=[ \t]*(.*?)[ \t]*\r?$" % key, text or "")
        if found and found.group(1):
            return found.group(1)
    return ""


def _reshade_lines(folder, files):
    """ReShade's preset, the effects it has on, and the shader folders, for one loader folder."""
    ini = _read(os.path.join(folder, files["reshade.ini"])) if "reshade.ini" in files else None
    if ini is None:
        return []
    named = _ini_value(ini, "PresetPath", "CurrentPresetPath").strip('"')
    lines = []
    if named:
        wine = os.name != "nt" and re.match(r"[A-Za-z]:", named)       # (a drive letter of Proton's: not ours to resolve)
        path = named.replace("\\", os.sep) if os.name != "nt" else named
        preset = None if wine else _read(os.path.join(folder, path))
        # (a path that ends in a folder would show that folder's name)
        shown = _base(named) if named.lower().endswith((".ini", ".txt")) else "not a preset file"
        lines.append("  ReShade preset: " + shown + (" (not checked)" if wine else " (NOT FOUND)" if preset is None else ""))
        if preset is not None:
            # "Name@File.fx,Name@File.fx": what is switched on; TechniqueSorting lists the rest too
            on = [_base(part) for part in _ini_value(preset, "Techniques").split(",") if part.strip()]
            lines.append("  ReShade effects on: " + (", ".join(on) or "none"))
    else:
        lines.append("  ReShade preset: none chosen")
    packs = []
    for name in sorted(files.values(), key=str.lower):
        shaders = os.path.join(folder, name, "Shaders")
        if not name.lower().endswith("shaders") or not os.path.isdir(shaders):
            continue
        for sub in ["", *sorted(os.listdir(shaders), key=str.lower)]:
            where = os.path.join(shaders, sub)
            if not os.path.isdir(where):
                continue
            # the folder itself: only the files loose in it, its subfolders have a line of their own
            tree = [next(os.walk(where), (where, [], []))] if not sub else os.walk(where)
            count = sum(f.lower().endswith(".fx") for _root, _dirs, found in tree for f in found)
            if count:
                packs.append(f"{sub or name} ({count})")
    lines.append("  Shader folders (effect files in each): " + (", ".join(packs) or "none"))
    return lines


RESHADE_DLLS = ("d3d9.dll", "d3d11.dll", "opengl32.dll")      # ReShade put in by hand under another name than dxgi.dll


def shader_lines(kit, ashita_dir):
    """dgVoodoo, ReShade and DLSS 5 beside the game loader, put there by the Shaders page or by hand."""
    lines, seen = [], set()
    try:
        target = core.gfx_load(kit)["target"]
    except Exception:                       # (a damaged gfxmod.json: the loader folder is still looked at)
        target = ""
    for folder in (target, os.path.join(ashita_dir, "bootloader") if ashita_dir else ""):
        key = os.path.normcase(os.path.abspath(folder)) if folder else ""
        if not key or key in seen:
            continue
        seen.add(key)
        try:
            files = {n.lower(): n for n in os.listdir(folder)}
        except OSError:
            continue
        dlls = [f"{n} ({'on' if n.lower() in files else 'off'})" for n in core.GFX_HOOK_DLLS + RESHADE_DLLS
                if n.lower() in files or n.lower() + ".off" in files]
        if dlls:
            lines.append("  Graphics DLLs beside the game loader: " + ", ".join(dlls))
        api = core.gfx_read_output_api(folder)
        if api:
            on = any(n.lower() in files for n in ("D3D8.dll", "D3DImm.dll", "DDraw.dll"))
            lines.append("  dgVoodoo draws with: " + api + ("" if on else " (dgVoodoo itself is off or not here)"))
        reshade = _reshade_lines(folder, files)
        if reshade and not any(n in files for n in ("dxgi.dll", *RESHADE_DLLS)):
            lines.append("  ReShade itself is off or not here, so none of this loads:")
        lines += reshade
    try:
        dlss5 = core.dlss5_on(kit)
    except Exception:                       # (a damaged dlss5.json)
        lines.append("  DLSS 5: could not be read")
        dlss5 = None
    if dlss5 is not None:
        lines.append("  DLSS 5: " + ("on" if dlss5 else "installed, off"))
    return lines or ["  none"]


def _part(make, *args):
    """One part of the report; a part that fails says so and the others still go in."""
    try:
        return make(*args)
    except Exception as problem:
        return [f"  could not be read ({type(problem).__name__})"]


def _ids(path):
    """The names in one of the launcher's own lists ({name: ...} or [name, ...]); none from a damaged file, left as it is."""
    try:
        data = json.loads(_read(path) or "[]")
    except (ValueError, RecursionError):
        return set()
    return {n for n in data if isinstance(n, str)} if isinstance(data, (dict, list)) else set()


def _item_lines(kind, title, on, have, ashita_dir, third, added):
    lines = [f"{title} on, in load order:"]
    if on is None:
        lines.append("  the start script could not be read")
    installed = {n.lower() for n in have}
    for name in on or ():
        words = [core.item_origin(kind, name, third, added).replace("by you", "by the player")]
        if name == A_PATH:
            words = ["not checked"]
        elif name.lower() not in installed:
            words = ["NOT INSTALLED"]
        elif kind == "addon":
            version = core.addon_info(ashita_dir, name)["version"]
            if version:
                words.insert(0, version)
        if core.addon_warning(kind, name):
            words.append("does harm on this server")
        lines.append(f"  {name} ({', '.join(words)})")
    if on == []:
        lines.append("  none")
    using = {n.lower() for n in on or ()}
    lines.append(f"{title} installed{'' if on is None else ' but off'}: "
                 + (", ".join(n for n in have if n.lower() not in using) or "none"))
    return lines


def _addon_lines(ashita_dir, now, third, added):
    lines = _item_lines("addon", "Add-ons", now["addons"], core.list_addons(ashita_dir) if ashita_dir else [], ashita_dir, third, added)
    if now["addons"] and "addons" not in (n.lower() for n in now["plugins"] or ()):
        lines.insert(1, "  the Addons plugin is not loaded, so none of these load")
    return lines


def _plugin_lines(ashita_dir, now, third, added):
    return _item_lines("plugin", "Plugins", now["plugins"], core.list_plugins(ashita_dir) if ashita_dir else [], ashita_dir, third, added)


def text(kit, ashita_dir, game_dir, boot_name=None, server_dir=None):
    """setup.txt of the log bundle."""
    now = loaded(ashita_dir, boot_name)
    third, added = _ids(os.path.join(kit, "thirdparty-installed.json")), _ids(os.path.join(kit, "added-addons.json"))
    lines = ["What the game is set to start with (read when this bundle was made; launcher.log has it for each PLAY).",
             "Not here: what was loaded or unloaded by hand in the game or by a script of the player's own (/exec), and add-ons",
             "that failed to start.",
             "This is Ashita's setup. In VanaCore only the add-ons (without the few it does itself) and Minimap load; the other",
             "plugins, the HD packs, the shaders and DLSS 5 here do not. about.txt says which client ran the game.", "",
             *_part(lambda: ["Game: " + game_text(game_dir)]),
             "Era files (Era-DATs): " + ("installed" if os.path.isdir(os.path.join(kit, "dat-backup")) else "not installed"),
             "PlayOnline plugins (Ashita's boot file): " + _names(now["pol"]),
             "", *_part(_addon_lines, ashita_dir, now, third, added),
             "", *_part(_plugin_lines, ashita_dir, now, third, added),
             "", "HD packs (XIPivot overlays), the first one wins:",
             *_part(overlay_lines, ashita_dir, None if now["pol"] is None else "pivot" in (n.lower() for n in now["pol"])),
             "", "Shaders:", *_part(shader_lines, kit, ashita_dir),
             "", "Mods:", *_part(_mods, kit, server_dir)]
    return "\n".join(lines) + "\n"
