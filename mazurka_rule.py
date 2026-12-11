"""RULES > Comforts "Mazurka wherever retail allows it". The launcher runs apply() before it starts the servers.

The base zone data (server/data/zones/<zone>/zone.yaml) allows Mazurka wherever retail does. Some module overlays
(server/modules/*/data/**/zones/<zone>/zone.yaml) rewrite a zone's misc list without it. On = put it back in those
overlay files. Off = take it out again, only from the files this rule changed (remembered in mazurka_rule.json).
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = "mazurka_rule.json"
MISC = re.compile(rb"(?m)^(misc:[ \t]*\[)([^\]\r\n]*)(\])")


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _flags(data):
    m = MISC.search(data)
    return None if m is None else [w.strip() for w in m.group(2).split(b",") if w.strip()]


def _write_flags(path, data, flags):
    new = MISC.sub(lambda m: m.group(1) + b", ".join(flags) + m.group(3), data, count=1)
    with open(path, "wb") as f:
        f.write(new)


def _overlays(server):
    """(zone folder name, path relative to server) for every zone.yaml a module lays over the base data."""
    modules = os.path.join(server, "modules")
    for root, _dirs, files in os.walk(modules):
        parts = os.path.relpath(root, modules).replace("\\", "/").split("/")
        if "zone.yaml" in files and "data" in parts and len(parts) >= 2 and parts[-2] == "zones":
            yield parts[-1], os.path.relpath(os.path.join(root, "zone.yaml"), server).replace("\\", "/")


def _state(here):
    try:
        with open(os.path.join(here, STATE), "r", encoding="utf-8") as f:
            d = json.load(f)
        return bool(d.get("on", True)), list(d.get("files", []))
    except (OSError, ValueError, AttributeError):
        return True, []


def _save(here, on, files):
    with open(os.path.join(here, STATE), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"on": on, "files": files}, f, indent=0)


def wanted(here=HERE):
    return _state(here)[0]


def variable(master, here=HERE):
    """The launcher switch's variable: it remembers itself in mazurka_rule.json (the launcher program does not know it)."""
    import tkinter as tk

    var = tk.BooleanVar(master, value=wanted(here))
    var.trace_add("write", lambda *_: _save(here, bool(var.get()), _state(here)[1]))
    return var


def apply(here=HERE, on=None):
    """Returns the overlay files changed. on=None: as the launcher switch says."""
    server = os.path.join(here, "server")
    saved, done = _state(here)
    on = saved if on is None else bool(on)
    changed = []
    if on:
        for zone, rel in _overlays(server):
            base = os.path.join(server, "data", "zones", zone, "zone.yaml")
            if not os.path.isfile(base) or b"mazurka" not in (_flags(_read(base)) or []):
                continue
            path = os.path.join(server, rel)
            data = _read(path)
            flags = _flags(data)
            if flags is None or b"mazurka" in flags:
                continue
            _write_flags(path, data, flags + [b"mazurka"])
            changed.append(rel)
        done = sorted(set(done) | set(changed))
    else:
        for rel in done:
            path = os.path.join(server, rel)
            if not os.path.isfile(path):
                continue
            data = _read(path)
            flags = _flags(data)
            if flags and b"mazurka" in flags:
                _write_flags(path, data, [w for w in flags if w != b"mazurka"])
                changed.append(rel)
        done = []
    _save(here, on, done)
    return changed
