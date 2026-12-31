"""(0.20.0, add-on 0.8.0) J-NULL and NØX's Boss Chronicles pilot v1.3: the add-on's own code (vanasync.lua, boss.lua, hud.lua,
run in LuaJIT against stand-in game objects) and the host's part. Ids of 03_Acceptance_Tests.csv are named where one is covered."""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import server  # noqa: E402

ADDON = HERE.parents[1] / "addons-src" / "vanasync"
FIRST, SECOND, GUIVRE = (17453057, 17453058, 17453059), (17453060, 17453061, 17453062), 17490234
SNAP = {"v": 1, "engaged": True, "cutscene": False, "members": 1, "alliance": False, "zone": 165}
BOSS = {"key": "shadow_lord", "phase": 1, "state": "active", "ep": 7, "id": FIRST[0], "hp": 63}

HARNESS = r"""
T = 5000; PSTATUS = 0; TARGET = 0; ZONE = 165; BUFFS = {}; mobs = {}; inbox = {}; sentlog = {}; vols = {}; looked = 0
local sock = { settimeout=function() end, setpeername=function() end, close=function() end,
  send=function(_, d) sentlog[#sentlog+1] = d end, receive=function() return table.remove(inbox, 1) end }
socket = { gettime=function() return T end, udp=function() return sock end }
package.preload['socket'] = function() return socket end
package.preload['common'] = function() return {} end
package.preload['hud'] = function() error('no hud in test') end
if WITHBOSS then package.preload['boss'] = function() return dofile(DIR .. '/boss.lua') end
else package.preload['boss'] = function() error('no boss.lua') end end
addon = {}; handlers = {}
ashita = { events = { register = function(ev, _, fn) handlers[ev] = fn end } }
GetPlayerEntity = function() return { Status = PSTATUS, TargetIndex = 0x400 } end
local party = { GetMemberIsActive=function(_, i) return i < 3 and 1 or 0 end, GetMemberServerId=function(_, i) return 1000 + i end,
  GetMemberZone=function() return ZONE end, GetMemberTargetIndex=function(_, i) return 0x400 + i end, GetMemberName=function() return 'Tester' end }
local function f(k, none) return function(_, i) local m = mobs[i]; if not m then return none end; return m[k] end end
local ent = { GetSpawnFlags=function(_, i) looked = looked + 1; return mobs[i] and 0x10 or 0 end, GetStatus=f('status', 0),
  GetHPPercent=f('hp', 0), GetClaimStatus=f('claim', 0), GetServerId=f('id', 0), GetRenderFlags0=f('render', 0), GetDistance=f('dist', 0),
  GetPetTargetIndex=function() return 0 end }
local MM = { GetParty=function() return party end, GetEntity=function() return ent end,
  GetTarget=function() return { GetTargetIndex=function(_, slot) return slot == 0 and TARGET or 0 end } end,
  GetPlayer=function() return { GetLoginStatus=function() return 2 end, GetBuffs=function() return BUFFS end } end }
AshitaCore = { GetMemoryManager=function() return MM end, GetInstallPath=function() return '' end,
  GetPacketManager=function() return { AddIncomingPacket=function(_, id, b) vols[#vols+1] = b[7] end } end }
print = function(s) said = s end
bit = require('bit')
dofile(DIR .. '/vanasync.lua')
handlers.load()
function mob(id, status, hp, claim, dist, render)
  mobs[bit.band(id, 0xFFF)] = { id=id, status=status or 0, hp=hp or 100, claim=claim or 0, dist=dist or 100, render=render or 0x200 } end
function gone(id) mobs[bit.band(id, 0xFFF)] = nil end
function step(dt, reply) T = T + dt; if reply then inbox[#inbox+1] = reply end; handlers.d3d_present() end
function zone(z) ZONE = z; mobs = {}; BUFFS = {}; handlers.packet_in({ id = 0x0A, data = string.rep('\2', 0x90) }) end
function buffs(on) BUFFS = on and { 33, 254, 255 } or { 33, 255 } end
function last() return sentlog[#sentlog] end
"""


def runtime():
    try:
        import lupa.luajit21 as lupa
    except ImportError:
        try:
            import lupa.luajit20 as lupa
        except ImportError:
            return None
    return lupa.LuaRuntime(unpack_returned_tuples=True)


class AddonTest(unittest.TestCase):
    def game(self, with_boss=True):
        lua = runtime()
        if lua is None:
            self.skipTest("lupa with LuaJIT is not installed (python -m pip install lupa)")
        g = lua.globals()
        g.DIR, g.WITHBOSS = str(ADDON).replace("\\", "/"), with_boss
        lua.execute(HARNESS)
        return g

    def tell(self, g, dt=0.3):
        g.step(dt)
        state = json.loads(g.last())
        self.assertEqual(server.GameBridge.parse(g.last().encode()).get("boss") is None, "boss" not in state)
        boss = state.get("boss")
        return (boss["key"], boss["phase"], boss["state"], boss["hp"]) if boss else None

    def test_the_ids_are_the_servers_own(self):
        text = (ADDON / "boss.lua").read_text(encoding="utf-8")
        for number in (*FIRST, *SECOND, GUIVRE):
            self.assertIn(str(number), text)
            self.assertEqual(number >> 12 & 0xFFF, 174 if number == GUIVRE else 165)

    def test_shadow_lord_in_each_area(self):
        """SL01-SL05, SL07, SL12, SL13, HP01, HP02."""
        for area in range(3):
            g = self.game()
            one, two = FIRST[area], SECOND[area]
            g.mob(one, 0, 100)
            self.assertIsNone(self.tell(g), "SL02: no Battlefield status, no fight")
            g.buffs(True)
            self.assertEqual(self.tell(g), ("shadow_lord", 1, "active", 100), "nobody drew or targeted")
            ep = json.loads(g.last())["boss"]["ep"]
            for hp in (99, 51, 49, 0):                         # HP and stances: the same part
                g.mob(one, 1, hp, 1001)
                self.assertEqual(self.tell(g), ("shadow_lord", 1, "active", hp))
            g.PSTATUS, g.TARGET = 1, 700                       # fighting an add
            self.assertEqual(self.tell(g), ("shadow_lord", 1, "active", 0))
            g.PSTATUS = 0
            g.mob(one, 3, 0)
            self.assertEqual(self.tell(g), ("shadow_lord", 1, "gap", None))
            g.PSTATUS = 4                                      # the cutscene
            g.gone(one)
            self.assertEqual(self.tell(g, 6), ("shadow_lord", 1, "gap", None))
            g.mob(two, 1, 100, 1000)
            self.assertEqual(self.tell(g), ("shadow_lord", 2, "active", 100))
            g.PSTATUS, g.TARGET = 1, two & 0xFFF
            g.mob(two, 1, 0, 1000)                             # he stands on at 0% until his last move
            self.assertEqual(self.tell(g), ("shadow_lord", 2, "active", 0))
            g.gone(two)
            self.assertEqual(self.tell(g), ("shadow_lord", 2, "active", None), "out of sight is no victory")
            g.mob(two, 1, 1, 1000)
            self.tell(g)
            g.mob(two, 3, 0, 1000)
            self.assertEqual(self.tell(g, 0.12), ("shadow_lord", 2, "won", None), "until the battle music would end")
            self.assertEqual(json.loads(g.last())["boss"]["ep"], ep)
            g.PSTATUS = 0
            self.tell(g, 1.1)
            self.assertIsNone(self.tell(g, 0.3))
            self.assertIsNone(self.tell(g, 3), "still inside, still over")

    def test_what_does_not_start_the_shadow_lord(self):
        g = self.game()
        g.buffs(True)
        self.assertIsNone(self.tell(g), "another battlefield in the Throne Room")
        g.mob(FIRST[0], 0, 100, 0, 90 * 90)
        self.assertIsNone(self.tell(g), "too far off")
        g.mob(FIRST[0], 0, 100, 0, 100, 0)
        g.mobs[1].render = 0
        self.assertIsNone(self.tell(g), "an entity the game no longer shows")
        g.mob(FIRST[0], 3, 0)
        self.assertIsNone(self.tell(g), "a body")
        g.mobs[1] = None
        g.mob(17453063, 0, 100)
        self.assertIsNone(self.tell(g), "somebody else in the same zone")
        g.BUFFS = None
        g.mob(FIRST[0], 0, 100)
        self.assertIsNone(self.tell(g), "no list of status effects: no guess")

    def test_leaving_dying_and_zoning(self):
        """SL08, SL09."""
        g = self.game()
        g.buffs(True)
        g.mob(SECOND[1], 1, 80, 1000)
        self.assertEqual(self.tell(g)[1], 2, "loaded in the middle of part 2")
        first = json.loads(g.last())["boss"]["ep"]
        g.buffs(False)
        self.assertIsNotNone(self.tell(g, 0.2), "a refresh of the status list is no exit")
        g.buffs(True)
        self.assertIsNotNone(self.tell(g, 0.9))
        g.PSTATUS = 3
        self.assertIsNone(self.tell(g, 0.12), "dead")
        g.PSTATUS = 0
        self.assertEqual(self.tell(g)[1], 2, "raised: the part that is on now")
        self.assertNotEqual(json.loads(g.last())["boss"]["ep"], first)
        g.zone(230)
        self.assertIsNone(self.tell(g, 0.01))

    def test_guivre(self):
        """GV01-GV04, GV06, HUD03."""
        g = self.game()
        g.zone(174)
        i = GUIVRE & 0xFFF
        g.mob(GUIVRE, 0, 100)
        g.TARGET = i
        self.assertIsNone(self.tell(g), "selected, not fought")
        g.mob(GUIVRE, 1, 90, 5555)
        self.assertIsNone(self.tell(g), "somebody else's fight")
        g.PSTATUS, g.TARGET = 1, 20
        g.mob(17490196, 1, 100, 1000)
        self.assertIsNone(self.tell(g), "an ordinary monster next to him")
        g.mob(GUIVRE, 1, 80, 1002)
        self.assertEqual(self.tell(g), ("guivre", 1, "active", 80), "the party fights him while we are drawn")
        g.PSTATUS = 0
        self.assertEqual(self.tell(g), ("guivre", 1, "active", 80))
        g.mob(GUIVRE, 0, 80, 0)
        self.assertEqual(self.tell(g, 0.5)[0], "guivre", "the short exit delay")
        self.assertIsNone(self.tell(g, 1.1), "he is off us; the other monster is not")
        self.assertTrue(json.loads(g.last())["battle"])
        g.gone(17490196)
        self.tell(g, 0.2); self.tell(g, 1.2)
        g.PSTATUS, g.TARGET = 1, i
        self.assertEqual(self.tell(g, 0.12)[0], "guivre", "drawn on him, before the first hit")
        g.mob(GUIVRE, 1, 40, 1000)
        self.tell(g)
        g.PSTATUS = 0
        g.mob(GUIVRE, 3, 0, 1000)
        self.assertEqual(self.tell(g, 0.12)[2], "won")
        while json.loads(g.last())["battle"]:
            self.tell(g, 0.12)
        self.assertIsNone(self.tell(g, 0.12))

    def test_a_victory_is_told_when_the_battle_is_already_over(self):
        """(0.8.1, VF02) a pet or a poison lands the last blow, nobody is drawn: "won" for one second, then nothing."""
        g = self.game()
        g.buffs(True)
        g.mob(SECOND[0], 1, 5, 1000)
        self.assertEqual(self.tell(g)[2], "active")
        self.assertFalse(json.loads(g.last())["engaged"])
        g.mob(SECOND[0], 3, 0, 1000)
        self.assertEqual(self.tell(g, 0.12)[2], "won")
        while json.loads(g.last())["battle"]:
            self.tell(g, 0.12)
        self.tell(g, 1.1)
        self.assertIsNone(self.tell(g, 0.3))

    def test_outside_a_boss_fight_every_snapshot_is_the_older_one(self):
        """COMP02, COMP06, R03: with boss.lua and without it, the same bytes and the same volume requests."""
        both = [self.game(True), self.game(False)]
        for g in both:
            for z in (100, 165, 174):
                g.zone(z)
                for status, claim in ((0, 0), (1, 0), (1, 1000), (0, 1000), (0, 0), (4, 0), (5, 0), (3, 0)):
                    g.PSTATUS = status
                    g.mob(17490196, 1, 70, claim)
                    for _ in range(6):
                        g.step(0.21, '{"own":false,"battle":true}')
        self.assertEqual(list(both[0].sentlog.values()), list(both[1].sentlog.values()))
        self.assertEqual(list(both[0].vols.values()), list(both[1].vols.values()))
        self.assertEqual(both[0].looked, both[1].looked, "not one more look at the monster list")

    def test_no_silence_when_the_boss_keeps_the_games_music(self):
        for replaces, wanted in ((True, 0), (False, 127)):
            g = self.game()
            g.zone(174)
            on = '{"own":false,"battle":true}'
            g.step(0.3, on)
            g.PSTATUS, g.TARGET = 1, GUIVRE & 0xFFF
            g.mob(GUIVRE, 0, 100)
            g.step(0.12, on)
            self.assertEqual(g.vols[len(g.vols)], 0, "the game's battle intro is quieted as always")
            for _ in range(3):
                g.step(0.26, on if replaces else '{"own":false}')
            self.assertEqual(g.vols[len(g.vols)], wanted)

    def test_the_cost_of_the_look(self):
        g = self.game()
        g.buffs(True)
        g.mob(FIRST[0], 1, 90, 1000)
        g.step(0.3)
        before = g.looked
        for _ in range(600):                                   # ten seconds at 60 frames a second
            g.step(1 / 60)
        self.assertLess(g.looked - before, 100 * 2 * 1030, "at most two walks over the list, ten times a second")


class HudTest(unittest.TestCase):
    def test_skull_and_card(self):
        """HUD01, HUD04, HUD05."""
        lua = runtime()
        if lua is None:
            self.skipTest("lupa with LuaJIT is not installed")
        hud = lua.execute((ADDON / "hud.lua").read_text(encoding="utf-8"))

        def view(context, badge=True, boss=None):
            state = {"page": True, "mode": "sync", "label": "", "paused": False, "playing": False, "started": True, "title": "",
                     "artist": "", "source": "", "context": context, "set": lua.table_from({"badge": badge, "artist": True})}
            hud.state = lua.table_from(state)
            hud.boss = lua.table_from(boss) if boss else None
            hud.replyAt = 10
            v = hud.view(10)
            return v.badge, list(v.lines.values())

        fight = {"name": "Shadow Lord", "parts": 2, "phase": 2, "state": "active", "hp": 63}
        badge, lines = view("boss", boss=fight)
        self.assertEqual(badge, "badges\\boss.png")
        self.assertIn("Shadow Lord · Part 2 · 63%", lines)
        self.assertIn("Shadow Lord · Part 2", view("boss", boss={**fight, "hp": None})[1])
        self.assertIsNone(view("boss", badge=False, boss=fight)[0])
        self.assertEqual(view("battle", boss=fight), ("badges\\battle.png", view("battle")[1]))
        hud.state.context = "boss"
        hud.boss = lua.table_from(fight)
        hud.view(10)
        hud.boss.hp = 40
        self.assertIn("Shadow Lord · Part 2 · 40%", list(hud.view(10).lines.values()), "the HP on the card moves")

    def test_every_look_has_the_skull(self):
        for folder in ("badges", "skins/crystal/badges", "skins/nox/badges", "skins/vsr/badges"):
            data = (ADDON / folder / "boss.png").read_bytes()
            self.assertEqual((data[:4], data[16:24]), (b"\x89PNG", (64).to_bytes(4, "big") * 2), folder)


class HostTest(unittest.TestCase):
    parse = staticmethod(lambda **more: server.GameBridge.parse(json.dumps({**SNAP, **more}).encode()))

    def test_the_fight_passes_and_the_hp_stays_apart(self):
        self.assertEqual(self.parse(boss=BOSS)["boss"], {"key": "shadow_lord", "phase": 1, "state": "active", "ep": 7})
        self.assertEqual(self.parse(boss=BOSS), self.parse(boss={**BOSS, "hp": 1}), "a moving HP is no new state")
        hp = lambda **more: server.GameBridge.boss_hp(json.dumps({**SNAP, "boss": {**BOSS, **more}}).encode())
        self.assertEqual(hp(), {"id": FIRST[0], "phase": 1, "hp": 63})
        self.assertEqual(hp(hp=0)["hp"], 0)
        for odd in (None, 101, -1, "5", True, 3.5):
            self.assertIsNone(hp(hp=odd)["hp"])
        self.assertIsNone(server.GameBridge.boss_hp(json.dumps(SNAP).encode()))

    def test_no_boss_or_a_wrong_one_is_the_older_state(self):
        old = self.parse()
        self.assertNotIn("boss", old)
        for odd in (5, "x", [], {}, {**BOSS, "key": "No Such"}, {**BOSS, "phase": 0}, {**BOSS, "phase": True}, {**BOSS, "state": "?"},
                    {**BOSS, "ep": -1}, {**BOSS, "ep": "7"}):
            self.assertEqual(self.parse(boss=odd), old)

    def test_versions(self):
        self.assertTrue(re.search(r"addon\.version = '0\.9\.0'", (ADDON / "vanasync.lua").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
