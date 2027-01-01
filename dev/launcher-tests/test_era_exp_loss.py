"""(2026-12-31, Dexee) Era and Era+ lose experience on a death from level 4, every other world from level 31."""
import os
import re
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_core as core
import launcher_hardcore as hardcore

MAP = """xi.settings.map =
{
    EXP_LOSS_RATE = 1.0,
    EXP_LOSS_LEVEL = 31,
    USE_PRE_ABYSSEA_EXP_LOSS_TIERS = false,
}
"""
failed = 0


def check(good, what):
    global failed
    print(("ok   " if good else "FAIL ") + what)
    failed += not good


def written(server, rates):
    core.apply_rates(server, rates)
    with open(os.path.join(server, "settings", "map.lua"), encoding="utf-8") as handle:
        text = handle.read()
    return (re.search(r"^\s*EXP_LOSS_LEVEL\s*=\s*(\d+)", text, re.M).group(1),
            re.search(r"^\s*USE_PRE_ABYSSEA_EXP_LOSS_TIERS\s*=\s*(\w+)", text, re.M).group(1))


with tempfile.TemporaryDirectory() as server:
    os.makedirs(os.path.join(server, "settings", "default"))
    for name, text in (("map.lua", MAP), ("main.lua", "xi.settings.main =\n{\n}\n"), ("login.lua", "xi.settings.login =\n{\n}\n")):
        with open(os.path.join(server, "settings", "default", name), "w", encoding="utf-8") as handle:
            handle.write(text)
    mine = dict(core.RATE_DEFAULTS)
    check(written(server, mine) == ("31", "false"), "a normal world: from level 31")
    check(written(server, hardcore.session_rates(KIT, mine, 6)) == ("4", "true"), "Era: from level 4")
    check(written(server, mine) == ("31", "false"), "a normal PLAY after an Era one: from level 31 again")
    check(written(server, hardcore.session_rates(KIT, mine, 6, True)) == ("4", "true"), "Era+: from level 4")
    for mode in (1, 2, 3, 4):
        check(written(server, hardcore.session_rates(KIT, mine, mode)) == ("31", "false"), hardcore.MODES[mode] + ": unchanged")
    check("era_exp_loss" not in mine, "your own rates are not changed")
sys.exit(1 if failed else 0)
