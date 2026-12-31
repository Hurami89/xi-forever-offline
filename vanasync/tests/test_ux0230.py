"""(0.23.0) J-NULL and NØX's Signature UX proposal and NØX's two reports of 30 Dec: the host's side (the player's icon, two
games on one PC, the mini player's controls and requests, the browser choice) and the mini player itself, on the real
hud.lua with a stand-in ImGui."""
import http.client
import json
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import server  # noqa: E402

HUD = HERE.parents[1] / "addons-src" / "vanasync" / "hud.lua"
SNAP = {"v": 1, "engaged": False, "battle": False, "cutscene": False, "members": 1, "alliance": False, "zone": 100}


class HostTest(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.TemporaryDirectory()
        self.addCleanup(self.data.cleanup)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            self.game_port = probe.getsockname()[1]
        self.srv = server.Server(0, Path(self.data.name), bundled=False, game_port=self.game_port)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.games = [self.game(), self.game()]

    def game(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2)
        self.addCleanup(s.close)
        return s

    def call(self, method, path, body=None):
        port = self.srv.server_port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(method, path, body=None if body is None else json.dumps(body), headers={
            "Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}", "X-VanaSync": "1",
            "Content-Type": "application/json"})
        r = conn.getresponse()
        kind, raw = r.getheader("Content-Type"), r.read()
        conn.close()
        return r.status, (json.loads(raw) if kind.startswith("application/json") else raw), kind

    def tell(self, game, **more):
        text = json.dumps({**SNAP, **more}, separators=(",", ":"))
        self.games[game].sendto(text.encode(), ("127.0.0.1", self.game_port))
        return json.loads(self.games[game].recvfrom(8192)[0])

    def test_the_icon_and_nothing_else(self):
        for path, kind, start in (("/favicon.ico", "image/vnd.microsoft.icon", b"\0\0\1\0"), ("/icon.svg", "image/svg+xml", b"<svg"),
                                  ("/icon-32.png", "image/png", b"\x89PNG"), ("/icon-256.png", "image/png", b"\x89PNG")):
            status, body, got = self.call("GET", path)
            self.assertEqual((status, got), (200, kind))
            self.assertTrue(body.startswith(start))
        for path in ("/branding/vanasync.ico", "/branding/", "/icon-64.png"):
            self.assertEqual(self.call("GET", path)[0], 404)

    def test_two_games_on_one_pc_the_player_follows_the_one_in_front(self):
        self.tell(0, front=True)
        for _ in range(4):                                   # the other character fights in the background
            self.tell(1, engaged=True, battle=True)
            self.assertFalse(self.srv.game.state["battle"])
            self.tell(0, front=True)
            self.assertFalse(self.srv.game.state["battle"])
        self.tell(1, engaged=True, battle=True, front=True)  # its window comes to the front
        self.assertTrue(self.srv.game.state["battle"])
        self.tell(0)
        self.assertTrue(self.srv.game.state["battle"])
        with self.srv.game.lock:                             # it closes: the one left is followed
            self.srv.game.lead_at -= server.GameBridge.LEAD_QUIET + 0.1
        self.tell(0)
        self.assertFalse(self.srv.game.state["battle"])

    def test_only_the_game_that_is_followed_quiets_its_battle_intro(self):
        self.tell(0)
        self.srv.game.set_owner(True, True)
        self.assertEqual(self.tell(0), {"own": True, "battle": True})
        self.assertEqual(self.tell(1), {"own": True})

    def test_the_mini_players_controls_are_checked_and_older_pages_have_none(self):
        self.call("POST", "/api/hud", {"mode": "radio", "caps": {"v": 1, "listen": "radio", "prev": False, "toggle": True,
                                                                 "next": "yes", "volume": True, "channel": "x" * 90},
                                       "settings": {"mini": True}})
        hud = self.tell(0)["hud"]
        self.assertEqual(hud["caps"], {"v": 1, "listen": "radio", "channel": "x" * 24, "prev": False, "toggle": True,
                                       "next": False, "volume": True})
        self.assertTrue(hud["set"]["mini"])
        for caps in (None, {"v": 2, "listen": "radio"}, {"v": 1, "listen": "../x"}, []):
            self.call("POST", "/api/hud", {"mode": "radio", "caps": caps})
            hud = self.tell(0)["hud"]
            self.assertIsNone(hud["caps"])
            self.assertFalse(hud["set"]["mini"])

    def test_requests_for_one_mode(self):
        for name, ok in (("next@radio", True), ("vol:66@playlist", True), ("vol:101@radio", False), ("next@", False),
                         ("start@radio", False), ("next@radio@game", False), ("next", True)):
            got = server.GameBridge.request_of(json.dumps({"req": [5, name]}).encode())
            self.assertEqual(got, (5, name) if ok else None, name)

    def test_a_windows_own_sign_of_life(self):
        self.call("GET", "/api/game?page=abcdefgh-1&win=0123abcd")
        self.call("GET", "/api/game?page=abcdefgh-1&win=nothexes")
        self.assertEqual(list(self.srv.game.windows), ["0123abcd"])
        for n in range(20):
            self.srv.game.seen_page("%08x" % n)
        self.assertLessEqual(len(self.srv.game.windows), 8)

    def test_the_browser_choice_keeps_the_shape_and_refuses_what_is_not_offered(self):
        self.srv.window.browsers = [{"id": "chrome", "name": "Google Chrome", "note": ""}]
        self.call("POST", "/api/window", {"shape": "themed"})
        self.assertEqual(self.call("POST", "/api/window", {"browser": "chrome", "reopen": True})[0], 200)
        self.assertEqual(self.srv.game.take_window(), "reopen")
        self.assertEqual((self.srv.window.shape(), self.srv.window.browser()), ("themed", "chrome"))
        self.assertEqual(self.call("POST", "/api/window", {"browser": "firefox"})[0], 400)
        self.call("POST", "/api/window", {"browser": "auto"})
        self.assertEqual(self.call("GET", "/api/window")[1]["browser"], "auto")


IMGUI = """
drawn, texts, press, slide, active, pushes = {}, {}, nil, nil, false, 0
local I = {}
function I.Begin(name) drawn[name] = true; return true end
function I.End() end
function I.SetNextWindowPos(p) pos = p end
function I.TextUnformatted(t) texts[#texts+1] = t end
function I.Button(label) local hit = press ~= nil and label:find('##vanasync_' .. press, 1, true) ~= nil
  texts[#texts+1] = '[' .. label:match('^[^#]*') .. ']'; if hit then press = nil end; return hit end
function I.SameLine() end
function I.PushStyleColor() pushes = pushes + 1 end
function I.PopStyleColor(n) pushes = pushes - (n or 1) end
function I.PushStyleVar() pushes = pushes + 1 end
function I.PopStyleVar(n) pushes = pushes - (n or 1) end
function I.SliderInt(_, v) if slide then v[1] = slide end; return slide ~= nil end
function I.IsItemActive() return active end
function I.IsItemHovered() return false end
function I.GetIO() return { DisplaySize = { x = 1920, y = 1080 } } end
function I.GetCursorScreenPos() return 0, 0 end
function I.InvisibleButton() return false end
function I.GetWindowSize() return 270, 150 end
for _, n in ipairs({'WindowBg','Border','Text','Button','ButtonHovered','ButtonActive','FrameBg','FrameBgHovered','FrameBgActive',
  'SliderGrab','SliderGrabActive'}) do _G['ImGuiCol_' .. n] = 1 end
for _, n in ipairs({'WindowRounding','WindowBorderSize','WindowPadding','WindowMinSize','FramePadding'}) do _G['ImGuiStyleVar_' .. n] = 1 end
package.preload['imgui'] = function() return I end
typing = 0
AshitaCore = { GetInstallPath = function() return '' end, GetChatManager = function() return { IsInputOpen = function() return typing end } end,
  GetMemoryManager = function() return { GetParty = function() return { GetMemberName = function() return 'T' end,
    GetMemberServerId = function() return 5 end } end } end }
said = {}
print = function(s) said[#said+1] = s end
"""


class MiniTest(unittest.TestCase):
    def setUp(self):
        try:
            import lupa.luajit21 as lupa
        except ImportError:
            try:
                import lupa.luajit20 as lupa
            except ImportError:
                self.skipTest("lupa with LuaJIT is not installed")
        self.lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(IMGUI)
        self.H = self.lua.execute(HUD.read_text(encoding="utf-8"))
        self.H.save = self.lua.eval("function() end")
        self.H.load = self.lua.eval("function() end")
        self.g, self.t = self.lua.globals(), 100.0
        self.report()

    def report(self, mini=True, caps=True, **more):
        state = {"page": True, "mode": "radio", "label": "Radio", "paused": False, "playing": True, "started": True, "title": "100 % Song",
                 "artist": "J-NULL", "album": "", "source": "", "context": "", "combat": False, "track": 1, "play": "Radio",
                 "volume": 66, "set": {"show": True, "mini": mini}, **more}
        if caps:
            state["caps"] = {"v": 1, "listen": "radio", "prev": False, "toggle": True, "next": True, "volume": True,
                             "channel": "Playlist, Radio", **(caps if isinstance(caps, dict) else {})}
        self.lua.globals().raw = json.dumps({"own": True, "hud": state})
        self.lua.execute("H2 = ...", self.H)
        self.lua.eval("function(H, t) H.onReply(raw, t) end")(self.H, self.t)

    def frame(self, status=0, world=True, press=None, dt=0.1, fresh=True):
        self.t += dt
        if fresh:
            self.H.replyAt = self.t
        self.lua.execute("drawn, texts = {}, {}")
        self.g.press = press
        self.H.draw(self.t, status, world)
        self.assertEqual(self.g.pushes, 0, "every pushed style is popped")
        self.assertEqual(list(self.g.said.values()), [])
        return bool(self.g.drawn["##vanasync_mini"]), " ".join(self.g.texts.values())

    def open(self):
        self.frame(press="arrow")
        shown, text = self.frame()
        self.assertTrue(shown)
        return text

    def req(self):
        return None if self.H.req is None else self.H.req[2]

    def test_off_unless_chosen_and_an_older_player_has_none(self):
        self.report(mini=False)
        self.frame()
        self.assertIsNone(self.g.drawn["##vanasync_mini_arrow"])
        self.report(caps=False)
        self.frame()
        self.assertIsNone(self.g.drawn["##vanasync_mini_arrow"])
        self.report()
        self.assertFalse(self.frame()[0], "chosen: closed until the arrow is clicked")
        self.assertTrue(self.g.drawn["##vanasync_mini_arrow"])

    def test_it_shows_the_players_own_words(self):
        text = self.open()
        for part in ("Radio · Playing", "100 % Song", "J-NULL", "[Previous]", "[Pause]", "[Next]", "Playlist, Radio volume", "[Open the player]"):
            self.assertIn(part, text)
        self.report(paused=True, playing=False)
        text = self.frame()[1]
        self.assertIn("Radio · Paused", text)
        self.assertIn("[Play]", text)

    def test_a_press_is_asked_once_and_waits_for_the_report(self):
        self.open()
        self.frame(press="next")
        self.assertEqual(self.req(), "next@radio")
        first = self.H.req[1]
        self.assertIn("Asking the player", self.frame(press="next")[1])
        self.assertEqual(self.H.req[1], first, "a second press while waiting asks nothing")
        self.H.req = None                                     # received is not done
        self.assertIn("waiting for the player", self.frame()[1])
        self.report(track=2, title="Next one")
        self.assertNotIn("waiting", self.frame()[1])

    def test_no_report_in_time_is_said_and_nothing_is_sent_again(self):
        self.open()
        self.frame(press="play")
        self.H.req = None
        self.frame(dt=2.6)
        self.assertIn("Not confirmed", self.frame()[1])
        self.assertIsNone(self.req())

    def test_what_means_nothing_does_nothing(self):
        self.open()
        self.frame(press="prev")
        self.assertIsNone(self.req())
        self.report(mode="sync", label="Game Sync", caps={"listen": "game", "toggle": False, "next": False, "volume": True})
        for name in ("prev", "play", "next"):
            self.assertIn("follows the game", self.frame(press=name)[1])
            self.assertIsNone(self.req())

    def test_the_volume_is_sent_once_when_let_go_and_dropped_when_the_mode_changed(self):
        self.open()
        self.g.active, self.g.slide = True, 30
        for _ in range(5):
            self.frame()
            self.assertIsNone(self.req())
        self.g.active, self.g.slide = False, None
        self.frame()
        self.assertEqual(self.req(), "vol:30@radio")
        self.H.req, self.H.mini.wait = None, None
        self.g.active, self.g.slide = True, 90
        self.frame()
        self.report(label="Game Sync", caps={"listen": "game", "channel": "Game Sync"})
        self.g.active, self.g.slide = False, None
        self.frame()
        self.assertIsNone(self.req())

    def test_it_closes_by_itself_and_never_opens_by_itself(self):
        for how in ({"status": 4}, {"status": 1}, {"world": False}, {"fresh": False, "dt": 2}):
            with self.subTest(how=how):
                self.open()
                self.assertFalse(self.frame(**how)[0])
                self.assertFalse(self.frame()[0], "still closed afterwards")
        self.open()
        self.g.typing = 1
        self.assertFalse(self.frame()[0])
        self.g.typing = 0
        self.assertFalse(self.frame()[0])
        self.open()
        self.report(combat=True)
        self.assertFalse(self.frame()[0])

    def test_open_the_player_and_close(self):
        self.open()
        self.frame(press="mini_open")
        self.assertEqual(self.req(), "open")
        self.frame(press="mini_close")
        self.assertFalse(self.frame()[0])


if __name__ == "__main__":
    unittest.main()
