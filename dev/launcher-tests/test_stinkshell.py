"""Stinkshell (2026-11-23): the relay, the launcher bridge against a real relay on this machine, and the add-on's file
format read by Lua. Run: python3 dev/launcher-tests/test_stinkshell.py"""
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from http.server import ThreadingHTTPServer

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
sys.path.insert(0, os.path.join(KIT, "dev", "stinkshell"))
import stinkshell_relay as relay   # noqa: E402
import launcher_stinkshell as stink  # noqa: E402

relay.POLL_WAIT = 1


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.room = relay.Room(self.tmp)

    def kh(self, n):
        return relay.keyhash("%032x" % n)

    def test_first_come_keeps_the_name(self):
        self.assertEqual(self.room.screen_for(self.kh(1), "Hurami"), "Hurami")
        self.assertEqual(self.room.screen_for(self.kh(2), "Hurami"), "Hurami2")
        self.assertEqual(self.room.screen_for(self.kh(3), "hurami"), "hurami3")
        self.assertEqual(self.room.screen_for(self.kh(1), "Hurami"), "Hurami")      # still his after a restart
        again = relay.Room(self.tmp)
        self.assertEqual(again.screen_for(self.kh(2), "Hurami"), "Hurami2")
        self.assertEqual(self.room.screen_for(self.kh(4), "<b>x"), "Adventurer")

    def test_text_is_cleaned(self):
        self.room.say(self.kh(1), "Hurami", "hi\x1e\x01 there   \n you" + "a" * 500)
        line = [l for l in self.room.lines if l["kind"] == "say"][0]
        self.assertTrue(line["text"].startswith("hi there you"))
        self.assertEqual(len(line["text"]), relay.MAX_TEXT)

    def test_rate_limit(self):
        answers = [self.room.say(self.kh(1), "Hurami", "x%d" % i) for i in range(7)]
        self.assertEqual(sum(1 for a in answers if a.get("ok")), 5)
        self.assertEqual(answers[-1]["error"], "Slow down a little.")

    def test_website_visitors(self):
        """xiforever.com/chat.html (2026-11-23): "website: Nick", never a character name; mods name them in full;
        a ban also covers the visitor's network address."""
        web, game = self.kh(20), self.kh(21)
        self.assertEqual(self.room.screen_for(game, "Hurami"), "Hurami")
        self.assertEqual(self.room.screen_for(web, "Hurami", web=True), "website: Hurami")
        self.assertEqual(self.room.screen_for(self.kh(22), "Hurami", web=True), "website: Hurami2")
        self.assertEqual(self.room.screen_for(self.kh(23), "<i>", web=True), "website: Guest")
        self.assertEqual(relay.web_target(["website:", "Hurami", "5"]), ["website: Hurami", "5"])
        self.assertEqual(relay.web_target(["website:Hurami"]), ["website: Hurami"])
        owner = self.kh(24)
        self.room.say(owner, "Owner", "/login " + self.room.owner_code)
        self.room.note_ip(web, relay.iphash("10.0.0.9"))
        self.room.say(owner, "Owner", "/ban website: Hurami")
        self.assertTrue(self.room.banned(web))
        fresh = self.kh(25)                      # the same visitor after clearing the browser
        self.room.note_ip(fresh, relay.iphash("10.0.0.9"))
        self.assertTrue(self.room.banned(fresh))
        self.assertFalse(self.room.banned(game))  # the player called Hurami is untouched
        self.room.say(owner, "Owner", "/unban website:Hurami")
        self.assertFalse(self.room.banned(fresh))

    def test_owner_mod_codes_mute_ban(self):
        owner, mod, troll = self.kh(1), self.kh(2), self.kh(3)
        self.room.say(troll, "Troll", "hello")
        self.room.say(mod, "Modder", "hey")
        self.room.say(mod, "Modder", "/mute Troll")                       # not a moderator yet
        self.assertFalse(self.room.muted(troll))
        self.room.say(owner, "Hurami", "/login wrong")
        self.assertEqual(self.room.role(owner), "player")
        self.room.say(owner, "Hurami", "/login " + self.room.owner_code)
        self.assertEqual(self.room.role(owner), "owner")
        self.room.say(owner, "Hurami", "/modcode")
        code = list(self.room.state["codes"])[0]
        private = [l for l in self.room.lines if l["to"] == owner and code in l["text"]]
        self.assertTrue(private)
        self.assertFalse(self.room.visible(mod, 0) and any(code in l["text"] for l in self.room.visible(mod, 0)))
        self.room.say(mod, "Modder", "/login " + code)
        self.assertEqual(self.room.role(mod), "mod")
        self.assertNotIn(code, self.room.state["codes"])                   # one use only
        self.room.say(mod, "Modder", "/mute Troll 10")
        self.assertEqual(self.room.say(troll, "Troll", "spam")["error"], "You are muted for now.")
        self.room.say(mod, "Modder", "/ban Hurami")                         # a mod cannot touch the owner
        self.assertFalse(self.room.banned(owner))
        self.room.say(mod, "Modder", "/ban Troll")
        self.assertTrue(self.room.banned(troll))
        # the ban sticks to the launcher, not the name: a new character on the same launcher is still banned
        self.assertEqual(self.room.say(troll, "Newname", "hi")["error"], "You are banned from this room.")
        self.room.say(owner, "Hurami", "/unban Troll")
        self.assertFalse(self.room.banned(troll))
        state = relay.Room(self.tmp).state
        self.assertIn(mod, state["mods"])


class BridgeTests(unittest.TestCase):
    """The launcher's bridge against a real relay on 127.0.0.1 (no HTTPS here; Caddy adds it on the hub)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.room = relay.Room(os.path.join(self.tmp, "relay"))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), relay.make_handler(self.room))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def make(self, who, start=True):
        kit, ashita = os.path.join(self.tmp, who, "kit"), os.path.join(self.tmp, who, "ashita")
        os.makedirs(kit)
        os.makedirs(ashita)
        bridge = stink.Bridge(kit, ashita, url=self.url)
        if start:
            bridge.start()
        else:
            os.makedirs(bridge.folder)
        return bridge

    @staticmethod
    def read(path):
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def wait_for(self, path, needle, seconds=8):
        end = time.time() + seconds
        while time.time() < end:
            if os.path.exists(path) and needle in self.read(path):
                return True
            time.sleep(0.1)
        return False

    def test_two_players_talk(self):
        a, b = self.make("a"), self.make("b")
        try:
            self.assertEqual(len(stink.key_for(a.kit)), 32)
            self.assertEqual(stink.key_for(a.kit), a.key)                  # kept, not made again
            with open(a.path("out.txt"), "a") as f:
                f.write("keep|Hurami|\n")
            # Let A reserve its name before B requests the same one. The sender threads run independently.
            self.assertTrue(self.wait_for(a.path("people.txt"), "#me|Hurami\n"))
            with open(b.path("out.txt"), "a") as f:
                f.write("keep|Hurami|\n")
            self.assertTrue(self.wait_for(b.path("people.txt"), "#me|Hurami2"))
            with open(a.path("out.txt"), "a") as f:
                f.write("say|Hurami|ASL? |pipe| test\n")
            self.assertTrue(self.wait_for(b.path("in.txt"), "|say|Hurami|ASL? pipe test|"))
            self.assertTrue(self.wait_for(a.path("in.txt"), "|enter|Hurami2|Hurami2 has entered the room.|"))
            self.assertTrue(self.wait_for(b.path("people.txt"), "Hurami2\n"))
            for line in self.read(b.path("in.txt")).splitlines():
                self.assertEqual(line.count("|"), 4, line)
        finally:
            a.stop()
            b.stop()

    def test_reload_and_two_windows_share_one_history(self):
        bridge = self.make("shared", start=False)
        for i in range(relay.JOIN_HISTORY + 5):
            self.room.add("say", "Kaza", "before login %d" % i)
        bridge.hello("Hurami")
        bridge.poll_once()
        initial = self.read(bridge.path("in.txt")).splitlines()
        self.assertEqual(len(initial), relay.JOIN_HISTORY)
        with open(bridge.path("out.txt"), "w") as out:
            out.write("keep|Hurami|\nkeep|Kurami|\nsay|Kurami|same\nsay|Hurami|same\n")
        bridge.send_waiting()
        bridge.poll_once()
        lines = self.read(bridge.path("in.txt")).splitlines()
        self.assertEqual(lines[:-2], initial)
        self.assertIn("|say|Kurami|same|", lines[-2])
        self.assertIn("|say|Hurami|same|", lines[-1])
        self.assertEqual(self.read(bridge.path("people.txt")).splitlines()[:2], ["#me|Hurami", "#me|Kurami"])

    def test_one_writer_per_folder_and_handover_after_a_long_poll(self):
        old = self.make("same", start=False)
        touched, release = threading.Event(), threading.Event()
        old.hello("Hurami")

        def waiting(_method, _path, _body):
            touched.set()
            release.wait(5)
            return {"seq": 1, "lines": [{"seq": 1, "screen": "Kaza", "text": "late", "t": 8}]}

        old.opener = waiting
        old.start()
        self.addCleanup(old.stop)
        self.addCleanup(release.set)
        self.assertTrue(touched.wait(3))
        with open(old.path("in.txt"), "a") as f:
            f.write("1|say|Kaza|first|7\n")
        fresh = stink.Bridge(old.kit, os.path.join(old.ashita, "."), url=self.url)
        self.addCleanup(fresh.stop)
        fresh.start()
        self.assertTrue(old.stop_flag.is_set())
        self.assertEqual(self.read(old.path("in.txt")).splitlines(), ["1|say|Kaza|first|7"])
        other = self.make("separate")
        self.addCleanup(other.stop)
        self.assertFalse(fresh.stop_flag.is_set())
        with open(fresh.path("out.txt"), "a") as f:
            f.write("keep|Hurami|\nsay|Hurami|after handover\n")
        release.set()
        self.assertTrue(self.wait_for(fresh.path("in.txt"), "|say|Hurami|after handover|"))
        self.assertFalse(old.thread.is_alive())
        self.assertNotIn("|late|", self.read(fresh.path("in.txt")))
        self.assertEqual(self.read(fresh.path("in.txt")).count("|after handover|"), 1)
        self.assertFalse(other.stop_flag.is_set())

    def test_a_held_folder_lock_defers_start_without_clearing_the_queue(self):
        bridge = self.make("busy", start=False)
        held = bridge._try_lock()
        self.assertIsNotNone(held)
        self.addCleanup(held.close)
        self.assertIsNone(bridge._try_lock())
        with open(bridge.path("out.txt"), "a") as f:
            f.write("keep|Hurami|\nsay|Hurami|preserve me\n")
        bridge.start()
        self.addCleanup(bridge.stop)
        self.assertIn("preserve me", self.read(bridge.path("out.txt")))
        held.close()
        self.assertTrue(self.wait_for(bridge.path("in.txt"), "|say|Hurami|preserve me|"))
        bridge.stop()
        bridge.thread.join(4)
        self.assertFalse(bridge.thread.is_alive())
        with bridge._try_lock() as again:
            self.assertFalse(again.closed)

    @staticmethod
    def send(bridge, *lines):
        with open(bridge.path("out.txt"), "w") as out:
            out.writelines(line + "\n" for line in lines)
        bridge.send_waiting()

    def test_unequip_only_silences_that_window(self):
        bridge = self.make("dual", start=False)
        self.send(bridge, "keep|Hurami|", "keep|Kurami|")
        self.send(bridge, "leave|Kurami|", "say|Kurami|stale", "say|Hurami|still here")
        bridge.poll_once()
        self.assertEqual(self.room.people(), ["Hurami"])
        self.assertNotIn("#me|Kurami", self.read(bridge.path("people.txt")))
        self.assertIn("|say|Hurami|still here|", self.read(bridge.path("in.txt")))
        self.send(bridge, "leave|Hurami|", "say|Hurami|stale", "say|Other|stale")
        self.assertIsNone(bridge.name)
        self.assertFalse(any(line["text"] == "stale" for line in self.room.lines))
        self.send(bridge, "keep|Hurami|", "say|Hurami|back")
        bridge.poll_once()
        lines = self.read(bridge.path("in.txt"))
        self.assertEqual(lines.count("|say|Hurami|still here|"), 1)
        self.assertEqual(lines.count("|say|Hurami|back|"), 1)

    def test_keep_reconnects_and_requires_an_equipped_session(self):
        from unittest.mock import patch
        bridge = self.make("keep", start=False)
        bridge.opener = lambda method, path, body: {"screen": body["name"], "seq": 0}
        with patch.object(stink.time, "monotonic") as clock:
            clock.return_value = 0
            self.send(bridge, "hello|Legacy|", "say|Legacy|bypass")
            self.assertIsNone(bridge.name)
            self.assertFalse(bridge.clients)
            self.assertIn("equip your green pearl", self.read(bridge.path("in.txt")))
            self.send(bridge, "keep|Hurami|")
            self.assertEqual(bridge.name, "Hurami")
            clock.return_value = 60
            self.send(bridge, "keep|Hurami|")
            clock.return_value = 100
            bridge.send_waiting()
            self.assertEqual(bridge.name, "Hurami")
            clock.return_value = 135
            bridge.send_waiting()
            self.assertIsNone(bridge.name)
            self.send(bridge, "keep|Kurami|")
            clock.return_value = 211
            bridge.send_waiting()
            self.assertIsNone(bridge.name)

    def test_inflight_poll_after_last_leave_is_discarded(self):
        bridge = self.make("late", start=False)
        self.send(bridge, "keep|Hurami|")
        calls = []

        def late(method, path, body):
            calls.append(path)
            self.send(bridge, "leave|Hurami|")
            return {"seq": 1, "lines": [{"seq": 1, "screen": "Kaza", "text": "late"}]}

        bridge.opener = late
        bridge.poll_once()
        bridge.poll_once()
        self.assertEqual(calls, ["/poll?since=0"])
        self.assertFalse(os.path.exists(bridge.path("in.txt")))
        self.assertFalse(os.path.exists(bridge.path("people.txt")))

    def test_old_poll_cannot_write_after_re_equip(self):
        bridge = self.make("re-equipment", start=False)
        self.send(bridge, "keep|Hurami|")

        def re_equip(method, path, body):
            if path == "/hello":
                return {"screen": body["name"], "seq": 5}
            self.send(bridge, "leave|Hurami|", "keep|Hurami|")
            return {"seq": 1, "lines": [{"seq": 1, "screen": "Kaza", "text": "old"}]}

        bridge.opener = re_equip
        bridge.poll_once()
        self.assertEqual(bridge.seq, 5)
        self.assertFalse(os.path.exists(bridge.path("in.txt")))

    def test_restart_rejoins_and_recovers_new_messages(self):
        bridge = self.make("restart", start=False)
        bridge.hello("Hurami")
        for i in range(10):
            self.room.add("say", "Kaza", "old %d" % i)
        bridge.poll_once()
        restarted = relay.Room(self.room.data)
        self.server.RequestHandlerClass = relay.make_handler(restarted)
        restarted.add("say", "Kaza", "back online")
        bridge.poll_once()  # an empty result with a lower cursor signals a new relay
        bridge.poll_once()
        self.assertEqual(self.read(bridge.path("in.txt")).count("|say|Kaza|back online|"), 1)
        self.assertIn("Hurami", restarted.people())

    def test_external_screen_names_keep_their_full_suffix(self):
        bridge = self.make("prefixes", start=False)
        bridge.hello("Hurami")
        name = "Abcdefghijklmno"
        for n, prefix in enumerate([relay.WEB_PREFIX, relay.APP_PREFIX], 1):
            self.room.say(relay.keyhash("%032x" % n), name, "hello", web=prefix)
        self.room.discord_say("123", name, "hello")
        bridge.poll_once()
        lines = self.read(bridge.path("in.txt"))
        people = self.read(bridge.path("people.txt")).splitlines()
        for prefix in [relay.WEB_PREFIX, relay.APP_PREFIX, relay.DISCORD_PREFIX]:
            self.assertIn("|say|%s%s|hello|" % (prefix, name), lines)
            if prefix != relay.DISCORD_PREFIX:
                self.assertIn(prefix + name, people)

    def test_no_relay_says_so(self):
        kit, ashita = os.path.join(self.tmp, "c", "kit"), os.path.join(self.tmp, "c", "ashita")
        os.makedirs(kit)
        os.makedirs(ashita)
        bridge = stink.Bridge(kit, ashita, url="http://127.0.0.1:1")
        bridge.start()
        try:
            with open(bridge.path("out.txt"), "a") as f:
                f.write("keep|Hurami|\n")
            self.assertTrue(self.wait_for(bridge.path("in.txt"), "|system||"))
        finally:
            bridge.stop()


# Fake the same inventory item and private server acknowledgement used by the kit.
# The xi_test case checks these bytes against the real server's item encoding.
PEARL_SETUP = r"""
    CLOCK = 0
    os.clock = function() return CLOCK end
    function step(seconds) CLOCK = CLOCK + (seconds or 1); events.d3d_present() end
    function pkt(id, data)
        local e = { id = id, data = data, blocked = false }
        events.packet_in(e)
        return e.blocked
    end
    function confirm(slot)
        local index = slot == 0 and 0 or 9
        local text = 'stinkslot:' .. slot .. '|' .. index .. '|37'
        assert(pkt(0x017, string.rep('\0',4) .. '\6\0\0\0Hurami' .. string.rep('\0',9) .. text .. '\0'))
    end
    ITEM = { Id = 515, Flags = 19, Extra = string.char(37,0,0,0,84,83,240,240,3,181,66,78,45,50,5,48,207) .. string.rep('\0',7) }
    CM = (AshitaCore.GetChatManager and AshitaCore:GetChatManager()) or {}
    CM.AddChatMessage = function(self, mode, indent, msg) printed[#printed+1] = mode .. ' ' .. msg end
    AshitaCore.GetChatManager = function() return CM end
    local memory = AshitaCore:GetMemoryManager()
    memory.GetPlayer = function() return { GetLoginStatus = function() return 2 end } end
    memory.GetInventory = function() return { GetContainerItem = function(self, bag, index)
        if bag == (ITEM_BAG or 0) and index == 9 then return ITEM end end } end
    AshitaCore.GetMemoryManager = function() return memory end
    function login(slot)
        events.load()
        step()
        step(3)
        confirm(slot)
        step()
        printed = {}
    end
"""


class PearlTests(unittest.TestCase):
    """Exercise the addon against a fresh launcher and an isolated relay, including both activation paths."""

    def setUp(self):
        try:
            from lupa import luajit21 as lupa
        except ImportError:
            from lupa import lua54 as lupa
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.room = relay.Room(os.path.join(tmp.name, "relay"))
        server = ThreadingHTTPServer(("127.0.0.1", 0), relay.make_handler(self.room))
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.bridge = stink.Bridge(tmp.name, tmp.name, url="http://127.0.0.1:%d" % server.server_port)
        os.makedirs(self.bridge.folder)
        self.lua = lua = lupa.LuaRuntime()
        lua.execute(r"""
            events, queued, printed, addon = {}, {}, {}, {}
            local cm = { QueueCommand = function(self, mode, cmd) table.insert(queued, cmd) end }
            AshitaCore = {
                GetInstallPath = function() return INSTALL end,
                GetChatManager = function() return cm end,
                GetMemoryManager = function() return {
                    GetParty = function() return { GetMemberName = function() return 'Hurami' end } end
                } end,
            }
            ashita = { events = { register = function(ev, key, fn) events[ev] = fn end }, fs = {} }
            package.preload.common = function()
                string.args = function(s)
                    local args = {}
                    for word in s:gmatch('%S+') do table.insert(args, word) end
                    return args
                end
            end
            print = function(msg) table.insert(printed, msg) end
            function cmd(s) events.command({command = s}) end
            function equip(slot, index)
                pkt(0x0E0, string.rep('\0',4) .. string.char(slot, index, 0, 0))
            end
            function send(kind, text, injected)
                local e = {id = 0x0B5, data = string.rep('\0',4) .. string.char(kind,0) .. text .. '\0', injected = injected}
                events.packet_out(e)
                return e.blocked
            end
        """ + "\nINSTALL = " + repr(tmp.name.replace("\\", "/") + "/"))
        lua.execute(PEARL_SETUP)
        with open(os.path.join(KIT, "addons-src", "stinkshell", "stinkshell.lua"), encoding="utf-8") as f:
            lua.execute(f.read())
        lua.execute("login(0)")
        self.assertEqual(list(lua.eval("queued").values()), ["/bind !l /stink talk", "/say !stinkshell login"])

    def test_gate_both_directions_and_recovery(self):
        lua = self.lua
        lua.execute(r"""
            cmd('/sl no'); cmd('/cm sl'); cmd('/stink who'); cmd('/stink talk'); cmd('/stink')
            assert(not send(5,'private')); assert(not send(27,'private'))
            local line = {message = 'private'}
            events.text_out(line)
            assert(not line.blocked)
            cmd('/stink pearl')
            assert(queued[#queued] == '/say !stinkshell pearl')
        """)
        self.assertFalse(os.path.exists(self.bridge.path("out.txt")))
        self.assertFalse(self.room.people())
        lua.execute("equip(1,9); step(); cmd('/cm sl'); events.text_out({message='hello'}); cmd('/sl second')")
        self.bridge.send_waiting()
        self.assertEqual([l["text"] for l in self.room.lines if l["kind"] == "say"], ["hello", "second"])
        lua.execute("equip(1,0); cmd('/sl no'); step(); printed = {}")
        self.bridge.send_waiting()
        self.assertIsNone(self.bridge.name)
        with open(self.bridge.path("in.txt"), "a") as f:
            f.write("42|say|Kaza|while off|0\n")
        lua.execute("step(); equip(2,9); step()")
        self.assertFalse(any("while off" in row for row in lua.eval("printed").values()))
        self.assertFalse(any(l["text"] == "no" for l in self.room.lines))

    def test_both_slots_private_chat_and_native_echo(self):
        self.room.screen_for(relay.keyhash("other"), "Hurami")
        self.lua.execute(r"""
            equip(1,9); equip(2,4); step()
            assert(send(5,'first'))
            for _, kind in ipairs({0,1,3,4,8,26,27,33}) do assert(not send(kind,'private')) end
            assert(not send(5,'!help')); assert(not send(5,'#gm')); assert(not send(5,'other',true))
            assert(send(5,' |/mute Bob')); assert(send(5,'/login invalid'))
            printed = {}
        """)
        self.bridge.send_waiting()
        self.room.discord_say("7", "Kaza", "first")
        self.room.say(relay.keyhash("web"), "Bob", "web", web=True)
        self.room.say(relay.keyhash("app"), "Mog", "phone", web=relay.APP_PREFIX)
        self.bridge.poll_once()
        self.lua.execute("step()")
        self.assertEqual(list(self.lua.eval("printed").values()),
                         ["14 <discord: Kaza> first", "14 <website: Bob> web", "14 <mobile: Mog> phone"])
        # (3.1) "Kaza" alone means the Discord visitor who just spoke, unless a character called Kaza is on the shell
        self.room.touch(relay.keyhash("ignore"), "Kaza")
        self.bridge.poll_once()
        self.lua.execute(r"""
            equip(1,0); equip(2,9); step()
            assert(not send(5,'private')); assert(send(27,'second'))
            cmd('/sl manual'); cmd('/stink ignore Kaza')
            printed = {}
        """)
        self.bridge.send_waiting()
        self.room.say(relay.keyhash("other"), "Hurami", "second")
        self.room.say(relay.keyhash("ignore"), "Kaza", "ignore me")
        self.bridge.poll_once()
        self.lua.execute("step()")
        self.assertEqual(list(self.lua.eval("printed").values()), ["214 <Hurami2> manual", "214 <Hurami> second"])
        self.assertEqual([l["text"] for l in self.room.lines if l["screen"] == "Hurami2" and l["kind"] == "say"],
                         ["first", "second", "manual"])

    def test_second_bridge_replays_native_and_other_lines_26_seconds_later(self):
        self.lua.execute("equip(1,9); step(); assert(send(5,'first')); printed = {}")
        self.bridge.send_waiting()
        self.room.say(relay.keyhash("other"), "Kaza", "second")
        self.bridge.poll_once()
        self.lua.execute("step()")
        self.assertEqual(list(self.lua.eval("printed").values()), ["14 <Kaza> second"])
        self.bridge.write_in(list(self.room.lines))
        self.lua.execute("step(26)")
        self.assertEqual(list(self.lua.eval("printed").values()), ["14 <Kaza> second"])
        self.room.say(relay.keyhash("other"), "Kaza", "second")
        self.bridge.poll_once()
        self.lua.execute("step()")
        self.assertEqual(list(self.lua.eval("printed").values()), ["14 <Kaza> second"] * 2)

    def test_pearl_worn_from_the_mog_satchel(self):
        self.lua.execute(r"""
            function reply(text)
                assert(pkt(0x017, string.rep('\0',4) .. '\6\0\0\0Hurami' .. string.rep('\0',9) .. text .. '\0'))
            end
            ITEM_BAG = 5
            -- the equip packet names the bag
            pkt(0x0E0, string.rep('\0',4) .. string.char(1, 9, 0, 0)); assert(not send(5,'wrong bag'))
            pkt(0x0E0, string.rep('\0',4) .. string.char(1, 9, 5, 0)); assert(send(5,'from the satchel'))
            -- so does the server's reply, for either linkshell
            reply('stinkslot:0|0|37');   assert(not send(5,'not worn'))
            reply('stinkslot:1|9|37');   assert(not send(5,'inventory'))
            reply('stinkslot:2|9|37|5'); assert(not send(5,'other shell')); assert(send(27,'after a reload'))
        """)
        self.bridge.send_waiting()
        self.assertEqual([l["text"] for l in self.room.lines if l["kind"] == "say"], ["from the satchel", "after a reload"])

    def test_lookalikes_pending_slot_changes_and_zoning(self):
        self.lua.execute(r"""
            local real = ITEM.Extra
            equip(1,9)
            for _, byte in ipairs({1,5,7,9,10}) do
                ITEM.Extra = real:sub(1,byte-1) .. '\0' .. real:sub(byte+1)
                assert(not send(5,'private'))
            end
            ITEM.Extra = real
            ITEM.Flags = 0; assert(not send(5,'private')); ITEM.Flags = 19
            ITEM.Id = 514; assert(not send(5,'private')); ITEM.Id = 515
            events.packet_out({id = 0x0C4, data = string.rep('\0',27) .. '\1'})
            assert(not send(5,'switching'))
            assert(not pkt(0x017, string.rep('\0',4) .. '\5\0\0\0Hurami' .. string.rep('\0',9) .. 'stinkslot:1|9|37'))
            assert(not send(5,'spoofed'))
            pkt(0x00B, string.rep('\0',4)..'\2')
            step(); assert(not send(5,'during zoning'))
            pkt(0x00A,''); step(); step(3)
            assert(queued[#queued] == '/say !stinkshell sync')
            assert(not send(5,'before sync'))
        """)
        self.assertFalse(os.path.exists(self.bridge.path("out.txt")))
        self.lua.execute("confirm(2); step(); assert(send(27,'after sync')); events.unload()")
        self.bridge.send_waiting()
        self.assertIsNone(self.bridge.name)
        self.assertEqual([l["text"] for l in self.room.lines if l["kind"] == "say"], ["after sync"])

    def test_private_channel_retries_and_rejected_equipment_change(self):
        self.lua.execute(r"""
            local requests = {}
            AshitaCore.GetPacketManager = function() return {
                AddOutgoingPacket = function(self, id, bytes)
                    assert(id == 0x1F0 and bytes[1] == 0xF0 and 2 * (bytes[2] - 1) == #bytes)
                    assert(bytes[5] == 1 and #bytes % 4 == 0 and bytes[#bytes] == 0)
                    local text = {}
                    for n = 9,#bytes do
                        if bytes[n] == 0 then break end
                        table.insert(text, string.char(bytes[n]))
                    end
                    table.insert(requests, table.concat(text))
                end,
            } end
            pkt(0x00B, string.rep('\0',4)..'\1')
            pkt(0x00A,''); step(); step(3); step(5)
            assert(#requests == 2 and requests[1] == '!stinkshell login' and requests[2] == requests[1])
            confirm(1); step(6)
            assert(#requests == 2)
            cmd('/cm sl')
            events.packet_out({id = 0x0C4, data = string.rep('\0',27) .. '\1'})
            cmd('/sl off')
            step(4)
            assert(requests[3] == '!stinkshell sync')
            confirm(1); step()
            local text = {message = 'normal chat'}
            events.text_out(text)
            assert(not text.blocked)
            cmd('/stink pearl')
            assert(requests[4] == '!stinkshell pearl' and #queued == 2)
            assert(send(5,'restored'))
        """)
        self.bridge.send_waiting()
        self.assertEqual([l["text"] for l in self.room.lines if l["kind"] == "say"], ["restored"])


class AddonTests(unittest.TestCase):
    """The add-on in LuaJIT with a stand-in Ashita and imgui: it reads in.txt and people.txt, writes out.txt."""

    def test_addon(self):
        try:
            from lupa import luajit21 as lupa
        except ImportError:
            from lupa import lua54 as lupa
        tmp = tempfile.mkdtemp() + "/"
        folder = tmp + "config/addons/stinkshell/"
        os.makedirs(folder)
        with open(folder + "in.txt", "w") as f:
            f.write("1|say|Hurami2|while unequipped|0\n")
        with open(folder + "people.txt", "w") as f:
            f.write("#me|Hurami\nHurami\nHurami2\n")
        lua = lupa.LuaRuntime()
        lua.execute("""
            events = {}; drawn = {}; printed = {}; INSTALL = @@PATH@@
            addon = {}
            AshitaCore = { GetInstallPath = function() return INSTALL end,
              GetMemoryManager = function() return { GetParty = function() return {
                  GetMemberName = function(self, i) return 'Hurami' end } end } end }
            ashita = { events = { register = function(ev, name, fn) events[ev] = fn end }, fs = {} }
            package.preload['common'] = function() string.args = function(s) local t = {} for w in s:gmatch('%S+') do t[#t+1] = w end return t end end
            local function nop() return false end
            local im = setmetatable({}, { __index = function() return nop end })
            im.Begin = function() return true end
            -- (3.2) the game's Text and TextWrapped read their text as a printf format: a '%' that a format would read
            -- ends the game there, so here it fails the test. What the panel draws must come through TextUnformatted.
            im.Text = function(t)
                if (t:gsub('%%%%', '')):find('%%') then error('drawn through a printf format: ' .. t) end
                drawn[#drawn+1] = t
            end
            im.TextWrapped = im.Text
            im.TextUnformatted = function(t) drawn[#drawn+1] = t end
            wraps = { pushed = 0, popped = 0 }
            im.PushTextWrapPos = function() wraps.pushed = wraps.pushed + 1 end
            im.PopTextWrapPos = function() wraps.popped = wraps.popped + 1 end
            im.InputText = function(label, buf) return false end
            package.preload['imgui'] = function() return im end
            print = function(s) printed[#printed+1] = (s:gsub('\\30.', '')) end
        """.replace("@@PATH@@", repr(tmp)))
        with open(os.path.join(KIT, "addons-src", "stinkshell", "stinkshell.lua"), encoding="utf-8") as f:
            lua.execute(f.read())
        lua.execute(PEARL_SETUP)
        # (2.0) the lines go to the chat log like a linkshell; the panel is closed until /stink
        lua.execute("login(1)")
        printed = list(lua.eval("printed").values())
        self.assertEqual(printed, [], "lines already in in.txt at load are not shown again")
        with open(folder + "in.txt", "a") as f:
            f.write("2|enter|Hurami2|Hurami2 has entered the room.|0\n3|say|Hurami2|hi|0\n4|sa")
        lua.execute("step()")
        self.assertEqual(list(lua.eval("printed").values()), ["14 <Hurami2> hi"])
        self.assertEqual(list(lua.eval("drawn").values()), [], "the panel is closed by default")
        with open(folder + "in.txt", "a") as f:
            f.write("y|Hurami|yo|0\n")
        lua.execute("events.command({ command = '/stink', blocked = false }); step()")
        drawn = list(lua.eval("drawn").values())
        self.assertNotIn("while unequipped", drawn)
        self.assertIn("yo", drawn)
        self.assertIn("<Hurami2>", drawn)
        self.assertIn("hi", drawn)
        self.assertIn("Hurami2 has entered the room.", drawn)
        self.assertIn("Members", drawn)
        self.assertIn("2 online", drawn)
        self.assertNotIn("sa", drawn)                                     # a half-written line waits
        # (3.2) a '%' in what people typed is drawn as typed, never read as a printf format (it could end the game)
        with open(folder + "in.txt", "a") as f:
            f.write("5|say|Hurami2|100% sure %s %n|0\n6|say|Hurami2|drop rate 5%|0\n")
        lua.execute("drawn = {}; step()")
        drawn = list(lua.eval("drawn").values())
        self.assertIn("100% sure %s %n", drawn)
        self.assertIn("drop rate 5%", drawn)
        self.assertEqual(lua.eval("wraps.pushed"), lua.eval("wraps.popped"), "every wrap position pushed is popped")
        self.assertGreater(lua.eval("wraps.pushed"), 0, "chat lines still wrap at the panel's edge")
        with open(folder + "out.txt") as f:
            self.assertEqual(f.read(), "keep|Hurami|\n")
        lua.execute("""
            events.command({ command = '/sl hey |all| \\1x', blocked = false })
        """)
        with open(folder + "out.txt") as f:
            self.assertEqual(f.read().splitlines()[-1], "say|Hurami|hey all x")


class AddonLogTests(unittest.TestCase):
    """Native linkshell text, settings and history burst limits."""

    def run_addon(self, in_lines, commands=(), settings=None):
        try:
            from lupa import luajit21 as lupa
        except ImportError:
            from lupa import lua54 as lupa
        tmp = tempfile.mkdtemp() + "/"
        folder = tmp + "config/addons/stinkshell/"
        os.makedirs(folder)
        open(folder + "in.txt", "w").close()
        with open(folder + "people.txt", "w") as f:
            f.write("#me|Hurami\nHurami\nKaza\n")
        if settings:
            with open(folder + "settings.txt", "w") as f:
                f.write(settings)
        lua = lupa.LuaRuntime()
        lua.execute("""
            events = {}; printed = {}; INSTALL = @@PATH@@; CLOCK = 0
            os.clock = function() CLOCK = CLOCK + 1; return CLOCK end
            addon = {}
            AshitaCore = { GetInstallPath = function() return INSTALL end,
              GetMemoryManager = function() return { GetParty = function() return {
                  GetMemberName = function(self, i) return 'Hurami' end } end } end }
            ashita = { events = { register = function(ev, name, fn) events[ev] = fn end }, fs = {} }
            package.preload['common'] = function() string.args = function(s) local t = {} for w in s:gmatch('%S+') do t[#t+1] = w end return t end end
            package.preload['imgui'] = function() error('no imgui') end
            print = function(s) printed[#printed+1] = s end
        """.replace("@@PATH@@", repr(tmp)))
        with open(os.path.join(KIT, "addons-src", "stinkshell", "stinkshell.lua"), encoding="utf-8") as f:
            lua.execute(f.read())
        lua.execute(PEARL_SETUP)
        lua.execute("login(1)")
        for c in commands:
            lua.execute("events.command({ command = %r, blocked = false })" % c)
        with open(folder + "in.txt", "a") as f:
            f.write("".join(l + "\n" for l in in_lines))
        lua.execute("step(); step()")
        out = list(lua.eval("printed").values())
        plain = [__import__("re").sub("\x1e.", "", s) for s in out]
        return out, plain, folder

    def test_linkshell_lines(self):
        out, plain, _ = self.run_addon(["1|say|Kaza|hello|0", "2|say|Hurami|yo|0", "3|enter|Tasou|Tasou has entered the room.|0",
                                        "4|hardcore||Hurami reached 75 (Iron)|0"])
        self.assertEqual(plain, ["14 <Kaza> hello", "14 <Hurami> yo",
                                 "[Stinkshell] Hurami reached 75 (Iron)"])

    def test_only_replayed_relay_ids_are_filtered_before_the_burst_limit(self):
        row = "8|say|Kaza|hello|150"
        _, plain, _ = self.run_addon([row] * 12 + ["9|say|Kaza|hello|150", "8|say|Kaza|hello|250",
                                                    "0|system||local|1", "0|system||local|1"])
        self.assertEqual(plain, ["14 <Kaza> hello"] * 3 + ["[Stinkshell] local"] * 2)

    def test_history_burst_trimmed(self):
        lines = ["%d|say|Kaza|line %d|0" % (i, i) for i in range(1, 21)]
        _, plain, _ = self.run_addon(lines)
        self.assertEqual(plain[0], "[Stinkshell] 14 earlier line(s) on the shell: /stink to read them.")
        self.assertEqual(plain[1:], ["14 <Kaza> line %d" % i for i in range(15, 21)])

    def test_settings(self):
        _, plain, folder = self.run_addon(["1|enter|Tasou|Tasou has entered the room.|0", "2|say|Kaza|hi|0"],
                                          commands=["/stink joins on", "/stink color gold"])
        self.assertIn("[Stinkshell] Tasou has entered the room.", plain)
        with open(folder + "settings.txt") as f:
            self.assertIn("color=gold", f.read())
        out, plain, _ = self.run_addon(["1|say|Kaza|hi|0"], settings="log=0\n")
        self.assertEqual(plain, [])


class QuickTalkTests(unittest.TestCase):
    """(2.2) Alt+L quick talk like the game's Ctrl+L: bound at load, changeable, the game's chat line gets "/sl "."""

    def test_bind_and_talk(self):
        try:
            from lupa import luajit21 as lupa
        except ImportError:
            from lupa import lua54 as lupa
        tmp = tempfile.mkdtemp() + "/"
        os.makedirs(tmp + "config/addons/stinkshell/")
        lua = lupa.LuaRuntime()
        lua.execute("""
            events = {}; queued = {}; printed = {}; INSTALL = @@PATH@@; OPEN = 0; INPUT = nil; DRAWN = 0
            addon = {}
            local cm = { QueueCommand = function(self, mode, c) queued[#queued+1] = c end,
                         IsInputOpen = function() return OPEN end, SetInputText = function(self, t) INPUT = t end }
            AshitaCore = { GetInstallPath = function() return INSTALL end,
              GetChatManager = function() return cm end,
              GetMemoryManager = function() return { GetParty = function() return {
                  GetMemberName = function(self, i) return 'Hurami' end } end } end }
            ashita = { events = { register = function(ev, name, fn) events[ev] = fn end }, fs = {} }
            package.preload['common'] = function() string.args = function(s) local t = {} for w in s:gmatch('%S+') do t[#t+1] = w end return t end end
            local function nop() return false end
            local im = setmetatable({}, { __index = function() return nop end })
            im.Begin = function() DRAWN = DRAWN + 1; return true end
            package.preload['imgui'] = function() return im end
            print = function(s) printed[#printed+1] = s end
        """.replace("@@PATH@@", repr(tmp)))
        with open(os.path.join(KIT, "addons-src", "stinkshell", "stinkshell.lua"), encoding="utf-8") as f:
            lua.execute(f.read())
        lua.execute(PEARL_SETUP)
        lua.execute("login(1)")
        self.assertEqual(list(lua.eval("queued").values()), ["/bind !l /stink talk", "/say !stinkshell login"])
        # chat line already open: "/sl " goes straight in, and the panel stays shut
        lua.execute("OPEN = 1; events.command({ command = '/stink talk', blocked = false }); events.d3d_present()")
        self.assertEqual(lua.eval("INPUT"), "/sl ")
        self.assertEqual(lua.eval("DRAWN"), 0, "quick talk never opens the Stinkshell panel")
        # chat line shut: the add-on opens it (here: the game opens it), then fills it in
        lua.execute("OPEN = 0; INPUT = nil; events.command({ command = '/stink talk', blocked = false }); OPEN = 1; events.d3d_present()")
        self.assertEqual(lua.eval("INPUT"), "/sl ")
        lua.execute("events.command({ command = '/stink key ^k', blocked = false })")
        self.assertEqual(list(lua.eval("queued").values())[-2:], ["/unbind !l", "/bind ^k /stink talk"])
        with open(tmp + "config/addons/stinkshell/settings.txt") as f:
            self.assertIn("key=^k", f.read())
        lua.execute("events.command({ command = '/stink key off', blocked = false })")
        self.assertEqual(list(lua.eval("queued").values())[-1], "/unbind ^k")
        lua.execute("events.command({ command = '/stink key x;y', blocked = false })")
        self.assertEqual(list(lua.eval("queued").values())[-1], "/unbind ^k", "a bad key binds nothing")
        self.assertEqual(lua.eval("DRAWN"), 0)


class DiscordTests(unittest.TestCase):
    """(2026-12-07) The #stinkshell channel on Discord: the relay's /discord and the bridge's two directions."""

    def setUp(self):
        sys.path.insert(0, os.path.join(KIT, "dev", "stinkshell"))
        import stinkshell_discord
        self.d = stinkshell_discord
        self.tmp = tempfile.mkdtemp()
        self.room = relay.Room(self.tmp)

    def test_relay_discord_lines(self):
        self.assertEqual(self.room.discord_say("123", "Bob Smith!", "hello from discord"), {"ok": True})
        line = self.room.lines[-1]
        self.assertEqual((line["kind"], line["screen"], line["text"]), ("say", "discord: BobSmith", "hello from discord"))
        self.assertNotIn("discord: BobSmith", self.room.people(), "Discord people are not listed as in the room")
        self.assertEqual(self.room.discord_say("123", "Bob", "/login x"), {"error": "No commands from Discord."})
        # a moderator mutes them by the shown name; the mute sticks to the account even under another name
        self.room.state["owner"] = relay.keyhash("%032x" % 9)
        self.room.say(relay.keyhash("%032x" % 9), "Hurami", "/mute discord: BobSmith 10")
        self.assertEqual(self.room.discord_say("123", "Bobby", "still here?"), {"error": "muted"})
        self.assertEqual(self.room.discord_say("456", "Bob Smith!", "hi")["ok"], True)
        self.assertEqual(self.room.lines[-1]["screen"], "discord: BobSmith2")

    def test_relay_discord_needs_the_bridge(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), relay.make_handler(self.room))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        import json, urllib.request

        def post(headers):
            body = json.dumps({"user": "77", "name": "Kaza", "text": "hey"}).encode()
            h = {"Content-Type": "application/json", "X-Stink-Key": "%032x" % 5}
            h.update(headers)
            req = urllib.request.Request(f"http://127.0.0.1:{port}/discord", data=body, method="POST", headers=h)
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code
        try:
            self.assertEqual(post({}), 403)
            self.assertEqual(post({"X-Stink-Bridge": "wrong"}), 403)
            self.assertEqual(post({"X-Stink-Bridge": self.room.bridge_code, "X-Forwarded-For": "1.2.3.4"}), 403)
            self.assertEqual(post({"X-Stink-Bridge": self.room.bridge_code}), 200)
            self.assertEqual(self.room.lines[-1]["screen"], "discord: Kaza")
        finally:
            server.shutdown()
            server.server_close()

    def test_shell_to_discord(self):
        d = self.d
        self.assertEqual(d.to_discord({"kind": "say", "screen": "Hurami", "text": "yo @everyone"}),
                         {"content": "yo @everyone", "username": "Hurami (in game)", "allowed_mentions": {"parse": []}})
        self.assertEqual(d.to_discord({"kind": "say", "screen": "mobile: Bob", "text": "hi"})["username"], "mobile: Bob")
        self.assertEqual(d.to_discord({"kind": "say", "screen": "website: Bob", "text": "hi"})["username"], "website: Bob")
        self.assertIsNone(d.to_discord({"kind": "say", "screen": "discord: Bob", "text": "hi"}), "no echo")
        self.assertIsNone(d.to_discord({"kind": "enter", "screen": "Bob", "text": "Bob has entered the room."}))
        posted = []
        lines = [{"seq": 5, "kind": "say", "screen": "Hurami", "text": "a"},
                 {"seq": 6, "kind": "say", "screen": "discord: Kaza", "text": "b"},
                 {"seq": 7, "kind": "leave", "screen": "X", "text": "X has left the room."}]
        since = d.shell_step("r", "k", 4, "https://discord.com/api/webhooks/x",
                             poll=lambda r, k, s: {"seq": 7, "lines": lines}, post=lambda u, b: posted.append(b))
        self.assertEqual(since, 7)
        self.assertEqual([b["content"] for b in posted], ["a"])

    def test_discord_to_shell(self):
        d = self.d
        msg = {"id": "10", "type": 0, "content": "hi <@42> <:chocobo:99> \u00e9t\u00e9", "author": {"id": "7", "username": "kaza"},
               "mentions": [{"id": "42", "global_name": "Hurami"}], "attachments": [{"id": "1"}]}
        self.assertEqual(d.from_discord(msg), ("7", "kaza", "hi @Hurami :chocobo: t [picture]"))
        self.assertIsNone(d.from_discord(dict(msg, webhook_id="1")), "our own webhook posts are skipped")
        self.assertIsNone(d.from_discord(dict(msg, author={"id": "8", "bot": True})))
        self.assertEqual(d.from_discord(dict(msg, content="x" * 300, attachments=[]))[2], "x" * 197 + "...")
        sent = []
        pages = {"/channels/5/messages?limit=1": [{"id": "100"}],
                 "/channels/5/messages?after=100&limit=50": [
                     {"id": "102", "content": "second", "author": {"id": "1", "global_name": "B"}},
                     {"id": "101", "content": "first", "author": {"id": "1", "global_name": "B"}}]}
        get = lambda path, token: pages.get(path, [])
        last = d.discord_step("5", "t", "", lambda *a: sent.append(a), get=get)
        self.assertEqual((last, sent), ("100", []), "the first start does not replay old messages")
        last = d.discord_step("5", "t", last, lambda *a: sent.append(a), get=get)
        self.assertEqual(last, "102")
        self.assertEqual([a[2] for a in sent], ["first", "second"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
