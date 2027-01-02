"""hcicons (the mode shields) is switched on once, and a player who switches it off keeps it off.
    python dev/launcher-tests/test_hcicons_choice.py
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_core as core  # noqa: E402
import launcher_setup as S  # noqa: E402


def write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Choice(unittest.TestCase):
    def setUp(self):
        self.kit, self.ashita = tempfile.mkdtemp(), tempfile.mkdtemp()
        for name in ("hcicons", "squadpass"):
            write(os.path.join(self.kit, "addons-src", name, name + ".lua"), "-- " + name)
        write(os.path.join(self.ashita, "config", "boot", "phoenixsolo.ini"), "[ashita.boot]\nscript      = default.txt\n")
        write(os.path.join(self.ashita, "scripts", "default.txt"), "/load addons\n/addon load servermenu\n")
        self.said = []

    def manager(self):
        m = core.ScriptManager(self.ashita, "phoenixsolo.ini")
        m.prepare()
        return m

    def on(self):
        return "hcicons" in {a.lower() for a in self.manager().enabled("addon")}

    def play(self):
        S.install_own_addons(self.kit, self.ashita)
        S.enable_new_addons(self.kit, self.ashita, "phoenixsolo.ini", log=self.said.append)

    def played_before(self):
        """The marker as v0.4.10 to v0.5.10 wrote it: the date alone."""
        write(os.path.join(self.ashita, "config", "addons", "squadpass", "enabled-once.txt"), "2026-12-10 20:00:00\n")

    def test_new_install_gets_it_on(self):
        self.play()
        self.assertTrue(self.on())

    def test_off_stays_off(self):
        self.play()
        self.manager().set("addon", "hcicons", False)
        self.play()
        self.play()
        self.assertFalse(self.on())

    def test_off_before_this_update_stays_off(self):
        self.played_before()
        self.play()
        self.play()
        self.assertFalse(self.on())
        self.assertEqual(self.said, [])

    def test_on_before_this_update_stays_on(self):
        self.played_before()
        self.manager().set("addon", "hcicons", True)
        self.play()
        self.play()
        self.assertTrue(self.on())
        self.assertEqual(self.said, [])

    def test_can_be_switched_on_again(self):
        self.played_before()
        self.play()
        self.manager().set("addon", "hcicons", True)
        self.play()
        self.assertTrue(self.on())

    def test_a_failed_first_play_is_tried_again(self):
        real = core.ScriptManager.set

        def fails(manager, kind, name, on):
            if name == "hcicons":
                raise PermissionError("the start script is locked")
            return real(manager, kind, name, on)

        with mock.patch.object(core.ScriptManager, "set", fails):
            self.play()
        self.assertFalse(self.on())
        self.assertTrue(os.path.exists(os.path.join(self.ashita, "config", "addons", "squadpass", "enabled-once.txt")))
        self.play()
        self.assertTrue(self.on(), "squadpass's new marker is not taken for a choice about hcicons")

    def test_last_played_before_squadpass_gets_it_once_more(self):
        write(os.path.join(self.ashita, "config", "addons", "tetramaster", "enabled-once.txt"), "2026-11-25 20:00:00\n")
        self.play()
        self.assertTrue(self.on(), "nothing tells a choice from an install that never had it")
        self.manager().set("addon", "hcicons", False)
        self.play()
        self.assertFalse(self.on())

    def test_play_no_longer_forces_it(self):
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
            self.assertNotIn("hcicons", f.read())
        self.assertFalse(hasattr(S, "enable_hcicons"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
