"""Mazurka comfort: isolated on/off/rerun, captured rollback and path confinement.

Run: python -I dev/launcher-tests/test_mazurka_rule.py
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import mazurka_rule as rule
import launcher_core as core
import launcher_presets as presets
import launcher_settings as settings

checks = 0


def ok(condition, message):
    global checks
    checks += 1
    if not condition:
        raise AssertionError(message)


def put(root, rel, data):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


kit = tempfile.mkdtemp(prefix="mazurka-kit-")
server = tempfile.mkdtemp(prefix="mazurka-server-")
try:
    put(server, "data/zones/tower/zone.yaml", b"misc: [escape, mazurka]\n")
    put(server, "data/zones/city/zone.yaml", b"misc: [escape]\n")
    overlay = put(server, "modules/phoenix/data/zones/tower/zone.yaml", b"a: 1\r\nmisc: [escape, pet]\r\nb: 2\r\n")
    untouched = put(server, "modules/phoenix/data/zones/city/zone.yaml", b"misc: [escape]\n")
    original = pathlib.Path(overlay).read_bytes()

    first = rule.apply(kit, server, True)
    ok(first["changed"] == ["modules/phoenix/data/zones/tower/zone.yaml"], first)
    ok(pathlib.Path(overlay).read_bytes() == b"a: 1\r\nmisc: [escape, pet, mazurka]\r\nb: 2\r\n", "adds only the missing retail flag and keeps CRLF")
    ok(pathlib.Path(untouched).read_bytes() == b"misc: [escape]\n", "base zones without Mazurka are untouched")
    state_path = rule._state_path(kit, server)
    with open(state_path, encoding="utf-8") as handle:
        receipt = json.load(handle)
    ok(receipt["entries"][0]["path"] == "modules/phoenix/data/zones/tower/zone.yaml", "the recorded receipt is server-relative")
    ok(rule.apply(kit, server, True)["changed"] == [], "rerun is idempotent")

    off = rule.apply(kit, server, False)
    ok(off["changed"] == ["modules/phoenix/data/zones/tower/zone.yaml"], off)
    ok(pathlib.Path(overlay).read_bytes() == original, "off restores the captured bytes exactly")

    rule.apply(kit, server, True)
    with open(overlay, "ab") as handle:
        handle.write(b"# local edit\n")
    changed = rule.apply(kit, server, False)
    ok(changed["changed"] == [] and changed["conflicts"] == ["modules/phoenix/data/zones/tower/zone.yaml"], changed)
    ok(pathlib.Path(overlay).read_bytes().endswith(b"# local edit\n"), "changed overlay is never rolled back over")

    with open(state_path, "w", encoding="utf-8") as handle:
        json.dump({"server": os.path.realpath(server), "entries": [{"path": "../../outside/zone.yaml"}]}, handle)
    ok(rule._path(server, "../../outside/zone.yaml") is None, "a receipt path cannot escape the server")
    invalid = rule.apply(kit, server, False)
    ok(invalid["changed"] == [] and invalid["state_problem"], "an invalid saved receipt is reported and never followed")

    rates_kit = tempfile.mkdtemp(prefix="mazurka-rates-")
    try:
        ok(core.load_rates(rates_kit)["mazurka_retail"] is True, "the normal launcher setting defaults on")
        with open(core.rates_path(rates_kit), "w", encoding="utf-8") as handle:
            json.dump({"mazurka_retail": False}, handle)
        ok(core.load_rates(rates_kit)["mazurka_retail"] is False, "the normal launcher setting saves off")
    finally:
        shutil.rmtree(rates_kit)

    entry = next(item for item in settings.SETTINGS if item["key"] == "mazurka_retail")
    ok(entry["label"] == "Mazurka wherever retail allows it", "the setting appears on Rules > Comforts")
    ok(all(profile["mazurka_retail"] is True for profile in (presets.ERA_PLUS, presets.ERA_CLASSIC, presets.EASY_MODE)),
       "every built-in preset keeps the retail default")
    with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as handle:
        gui = handle.read()
    ok('self.mazurka_retail = tk.BooleanVar(value=rates.get("mazurka_retail", True))' in gui
       and 'rates["mazurka_retail"] = bool(self.mazurka_retail.get())' in gui,
       "the normal GUI loads and saves the setting")
finally:
    shutil.rmtree(kit)
    shutil.rmtree(server)

print(f"test_mazurka_rule: {checks} checks passed")
