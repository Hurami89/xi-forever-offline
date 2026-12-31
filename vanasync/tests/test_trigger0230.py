"""(0.23.0, NOX's battle trigger report of 30 Dec, from J's playtest) What starts battle music, on the add-on's own code:
a target, a monster nearby or an attack only asked for never do; drawing on a monster does at once, and so does the first
hostile action by or against the party. Leftover monsters do not hold a fight. Needs lupa with LuaJIT.
VANASYNC_ADDON=<folder> runs it on another copy of the add-on."""
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADDON = Path(os.environ.get("VANASYNC_ADDON") or HERE.parents[1] / "addons-src" / "vanasync")
ME, MATE = 1000, 1001
MOB = 0x1064000            # the harness's monsters: this plus their place in the list


def runtime():
    try:
        import lupa.luajit21 as lupa
    except ImportError:
        try:
            import lupa.luajit20 as lupa
        except ImportError:
            return None
    return lupa.LuaRuntime(unpack_returned_tuples=True)


class TriggerTest(unittest.TestCase):
    def setUp(self):
        lua = runtime()
        if lua is None:
            self.skipTest("lupa with LuaJIT is not installed")
        self.lua, self.g = lua, lua.globals()
        self.g.SRC = str(ADDON / "vanasync.lua")
        lua.execute((HERE / "addon_harness.lua").read_text(encoding="utf-8").replace(
            "bit = { band=function(a,b) return a & b end, lshift=function(a,b) return a << b end, rshift=function(a,b) return a >> b end }",
            "bit = require('bit')"))
        self.g.NMEM = 2
        self.step(0.3)

    def mob(self, i, status=0, hp=100, claim=0, render=0x200):
        self.lua.execute(f"mobs[{i}] = {{ status={status}, hp={hp}, claim={claim}, render={render} }}")

    def step(self, dt=0.3):
        self.g.step(dt)
        return bool(self.g.battle())

    def starts(self):
        """How many times the fight went from off to on, as the player was told."""
        said = [b'"battle":true' in str(self.g.sentlog[i + 1]).encode() for i in range(len(self.g.sentlog))]
        return sum(1 for a, b in zip([False] + said, said) if b and not a)

    def test_a_target_or_a_monster_nearby_starts_nothing(self):
        self.mob(5)
        self.mob(6, status=1, claim=4242)                 # someone else's fight
        self.g.TARGET = 5
        for _ in range(20):
            self.assertFalse(self.step())
        self.g.TARGET = 6
        self.assertFalse(self.step())

    def test_drawing_on_a_monster_starts_at_once_without_a_hit(self):
        self.mob(5)
        self.g.TARGET = 5
        self.step()
        self.g.PSTATUS = 1
        self.assertTrue(self.step(0.016), "the very next frame, not the next snapshot")

    def test_a_shot_or_a_spell_starts_at_once_and_only_once_it_was_done(self):
        for kind in (2, 4, 3, 6):
            with self.subTest(kind=kind):
                self.setUp()
                self.mob(5)
                self.g.act(ME, 8, MOB + 5)                # a spell begun is an action still pending
                self.assertFalse(self.step(0.016))
                self.g.act(ME, kind, MOB + 5)
                self.assertTrue(self.step(0.016))

    def test_aggro_on_the_character_or_a_party_member(self):
        for victim in (ME, MATE):
            with self.subTest(victim=victim):
                self.setUp()
                self.mob(5, status=1)                     # engaged on someone, not claimed yet
                self.assertFalse(self.step())
                self.g.act(MOB + 5, 1, victim)
                self.assertTrue(self.step(0.016))

    def test_a_party_member_fights(self):
        self.mob(5, status=1, claim=MATE)
        self.g.act(MATE, 1, MOB + 5)
        self.assertTrue(self.step(0.016))
        for _ in range(20):
            self.assertTrue(self.step())
        self.mob(5, status=3, hp=0)
        self.step()
        self.assertFalse(self.step(1.2))

    def test_other_peoples_actions_and_cures_are_no_fight(self):
        self.mob(5, status=1, claim=4242)
        self.g.act(4242, 1, MOB + 5)                      # a stranger hits it
        self.g.act(MOB + 5, 1, 4242)
        self.g.act(ME, 4, MATE)                           # a cure
        self.g.act(ME, 4, ME)
        self.g.act(MOB + 5, 4, MOB + 5)                   # it buffs itself
        self.assertFalse(self.step())

    def test_the_characters_own_pet_is_no_monster(self):
        self.mob(9)
        self.lua.execute("PETS[0x400] = 9")
        self.step()
        self.g.act(ME, 6, MOB + 9)                        # an ability on a charmed pet
        self.assertFalse(self.step())
        self.mob(5)
        self.g.act(MOB + 9, 1, MOB + 5)                   # the pet hits something: a fight
        self.assertTrue(self.step(0.016))

    def test_disengaging_with_nothing_left_ends_it(self):
        self.mob(5)
        self.g.TARGET, self.g.PSTATUS = 5, 1
        self.assertTrue(self.step())
        self.g.PSTATUS = 0
        self.step()
        self.assertFalse(self.step(1.2))
        self.g.PSTATUS = 0
        self.assertFalse(self.step())

    def test_a_monster_left_behind_does_not_hold_the_fight(self):
        """The game keeps the last numbers of a monster that is out of view (still 'engaged', still 'claimed')."""
        self.mob(5, status=1, claim=ME)
        self.g.TARGET, self.g.PSTATUS = 5, 1
        self.g.act(ME, 1, MOB + 5)
        self.assertTrue(self.step())
        self.g.TARGET, self.g.PSTATUS = 0, 0
        self.mob(5, status=1, claim=ME, render=0)         # it is gone from view
        self.step(1)
        self.step(3)
        self.assertFalse(self.step(1.2), "zone music again")
        self.mob(7)
        self.g.TARGET = 7
        self.assertFalse(self.step(), "the next monster is only targeted")

    def test_retargeting_and_several_monsters_are_one_fight(self):
        self.mob(5)
        self.mob(6)
        self.g.TARGET, self.g.PSTATUS = 5, 1
        self.step()
        self.g.act(ME, 1, MOB + 5)
        self.step()
        self.g.TARGET = 6
        self.step()
        self.g.TARGET = 0x401                             # healing a friend while drawn
        self.step()
        self.mob(5, status=3, hp=0)
        self.g.TARGET = 6
        self.step(0.5)
        self.g.act(MOB + 6, 1, MATE)
        self.assertTrue(self.step())
        self.assertEqual(self.starts(), 1)

    def test_zoning_and_conversations(self):
        self.mob(5)
        self.g.act(ME, 1, MOB + 5)
        self.assertTrue(self.step())
        self.lua.execute("handlers.packet_in({ id = 0x0A, data = string.rep('\\2', 0x90) }) mobs = {}")
        self.assertFalse(self.step())
        self.mob(5)
        self.g.PSTATUS = 4
        self.g.act(MATE, 1, MOB + 5)
        self.assertFalse(self.step(), "a conversation starts no fight")

    def test_only_drawing_when_chosen(self):
        self.lua.execute("handlers.command({ command = { args = function() return { '/vanasync', 'battle', 'aggro' } end } })")
        self.mob(5, status=1, claim=MATE)
        self.g.act(MATE, 1, MOB + 5)
        self.assertFalse(self.step())
        self.g.TARGET, self.g.PSTATUS = 5, 1
        self.assertTrue(self.step(0.016))

    def test_broken_packets_change_nothing(self):
        for data in ("''", "string.rep('\\255', 5)", "string.rep('\\255', 22)", "string.rep('\\255', 60)", "nil"):
            self.lua.execute(f"handlers.packet_in({{ id = 0x28, data = {data} }})")
        self.assertFalse(self.step())


if __name__ == "__main__":
    unittest.main()
