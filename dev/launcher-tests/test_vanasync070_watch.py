"""(0.7.0, J's Long-Session Stability handoff) the launcher's watch over the VanaSync player window: a crash or a page
that stops answering opens the window again (2, 10, 30 s), at most three times in five minutes; a window closed on
purpose stays closed; the player's switch turns the watch off; only our own window is ever closed.
Run: python3 dev/launcher-tests/test_vanasync070_watch.py"""
import os
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_vanasync as vs  # noqa: E402


def free_port(kind):
    s = socket.socket(socket.AF_INET, kind)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Window:
    """Our own browser process, as far as the watch can see it."""
    def __init__(self):
        self.code = None
        self.terminated = False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True
        self.code = 1

    def wait(self, timeout=None):
        return self.code

    def kill(self):
        self.code = -9


class WatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self.tmp.name
        os.environ["VANASYNC_LAUNCHER_DIR"] = os.path.join(self.tmp.name, "no-launcher-songs")
        self.ports = (vs.PORT, vs.GAME_PORT)
        vs.PORT, vs.GAME_PORT = free_port(socket.SOCK_STREAM), free_port(socket.SOCK_DGRAM)
        self.opened = []
        self.real_open = vs.Player.open_window

        def fake_open(player, recover=False, check=True):
            player.window = Window()
            player.launched_at = self.now
            self.opened.append(recover)
        vs.Player.open_window = fake_open
        self.logs = []
        self.now = 1000.0
        self.player = vs.Player(KIT, log=self.logs.append)
        self.game = self.player.server.game

    def tearDown(self):
        self.player.close()
        vs.Player.open_window = self.real_open
        vs.PORT, vs.GAME_PORT = self.ports
        os.environ.pop("VANASYNC_LAUNCHER_DIR", None)
        self.tmp.cleanup()

    def page_asks(self):
        with self.game.lock:
            self.game.page_at = self.now

    def watch(self, seconds=3.0, page=True):
        self.now += seconds
        if page:
            self.page_asks()
        with self.game.lock:   # the bridge's clock follows the test's clock
            pass
        self.player.watch(self.now)

    def notes(self):
        return self.game.note

    def test_a_crash_opens_the_window_again_and_says_so_once_back(self):
        self.watch()
        self.player.window.code = 3221225477            # ended, and no goodbye from the page
        self.watch(page=False)
        self.assertEqual(self.opened, [False])            # not at once: after 2 s
        self.watch(2.0, page=False)
        self.assertEqual(self.opened, [False, True])
        self.assertIsNone(self.notes())
        self.watch()                                      # its page asks: back
        self.assertEqual(self.notes()[1], "recovered")
        self.assertTrue(any("back" in line for line in self.logs))

    def test_closed_on_purpose_stays_closed(self):
        self.watch()
        self.game.said_bye()
        with self.game.lock:
            self.game.bye_at = self.now
        self.player.window.code = 0
        for _ in range(10):
            self.watch(page=False)
        self.assertEqual(self.opened, [False])
        self.assertTrue(self.player.closed_by_user)
        self.player.reopen()                              # the icon or /vanasync open: by hand it opens again
        self.assertEqual(len(self.opened), 2)

    def test_a_frozen_page_is_closed_then_opened_again(self):
        self.watch()
        frozen = self.player.window
        for _ in range(int(vs.Player.HANG // 3) + 1):     # the page stopped asking; the window process still runs
            self.watch(3.0, page=False)
        self.assertTrue(frozen.terminated)                # quiet before another one starts
        self.watch(2.0, page=False)
        self.assertEqual(self.opened, [False, True])

    def test_a_page_that_never_loads_counts_too(self):
        self.now += vs.Player.FIRST_LOAD + 1
        self.player.watch(self.now)
        self.assertTrue(self.player.next_try is not None)

    def test_three_tries_in_five_minutes_then_it_stops_and_says_so(self):
        self.watch()
        for n, delay in enumerate((2.0, 10.0, 30.0), 1):
            self.player.window.code = 1
            self.watch(page=False)
            self.assertAlmostEqual(self.player.next_try - self.now, delay)
            self.watch(delay, page=False)
            self.watch()
        self.player.window.code = 1
        self.watch(page=False)
        self.assertTrue(self.player.gave_up)
        self.assertEqual(self.notes()[1], "failed")
        self.watch(60.0, page=False)
        self.assertEqual(len(self.opened), 4)             # the first window and three tries, no more
        self.player.reopen()                              # by hand it starts over
        self.assertFalse(self.player.gave_up)

    def test_tries_older_than_five_minutes_do_not_count(self):
        self.watch()
        for _ in range(3):
            self.player.window.code = 1
            self.watch(page=False)
            self.watch(40.0, page=False)
            self.watch(vs.Player.WITHIN / 3)
        self.player.window.code = 1
        self.watch(page=False)
        self.assertFalse(self.player.gave_up)

    def test_switched_off_in_the_player_nothing_reopens(self):
        self.game.set_hud({"title": "x", "settings": {"autoRecover": False}})
        self.watch()
        self.player.window.code = 1
        self.watch(page=False)
        self.watch(60.0, page=False)
        self.assertEqual(self.opened, [False])
        self.assertTrue(any("switched off" in line for line in self.logs))

    def test_after_sleep_the_page_gets_time_before_it_counts_as_frozen(self):
        self.watch()
        self.now += 3600                                  # the PC slept an hour: the page could not ask
        self.player.watch(self.now)
        self.assertIsNone(self.player.next_try)
        self.assertFalse(self.player.window.terminated)
        self.watch()                                      # it asks again soon after waking
        self.assertIsNone(self.player.next_try)

    def test_opening_again_by_hand_frees_the_music_for_the_new_window(self):
        self.watch()
        self.player.server.lease.claim("page-oldwindow")
        self.player.reopen()                              # our old window was closed by force: no goodbye from it
        self.assertEqual(self.player.server.lease.claim("page-newwindow")["mine"], True)

    def test_a_window_handed_to_a_running_browser_is_not_a_crash(self):
        # (Ricc: opening 4 times) the launch process ends with 0 at once; the window plays on in the running browser
        self.player.window.code = 0
        self.watch(1.0, page=False)                       # its page has not asked yet: wait
        self.assertIsNone(self.player.next_try)
        self.watch(3.0)                                   # it asks: handed over, not a crash
        self.assertIsNone(self.player.window)
        for _ in range(20):
            self.watch(10.0)
        self.assertEqual(self.opened, [False])            # one window, never opened again
        self.assertTrue(any("already open" in line for line in self.logs))

    # ---- (0.23.0, NØX's report of 30 Dec: "it is not watched this session") ----
    def handed_over(self, found):
        saved = vs.adopt
        self.addCleanup(lambda: setattr(vs, "adopt", saved))
        self.asked = []
        vs.adopt = lambda profile: self.asked.append(profile) or found
        self.player.window.code = 0
        self.watch(3.0)

    def adopted(self):
        class Theirs(vs.Adopted):                          # a browser on our own profile, without Windows
            code = None
            terminated = False

            def __init__(self):
                pass

            def poll(self):
                return self.code

            def wait(self, timeout=None):
                return self.code

            def terminate(self):
                self.terminated, self.code = True, 1
        return Theirs()

    def test_a_handed_over_window_is_watched_through_the_browser_on_our_profile(self):
        theirs = self.adopted()
        self.handed_over(theirs)
        self.assertEqual(self.asked, [os.path.join(str(self.player.data), "window")])
        self.assertIs(self.player.window, theirs)
        for _ in range(20):
            self.watch(3.0)
        self.assertEqual(self.opened, [False])            # it plays on, no second window
        for _ in range(int(vs.Player.HANG // 3) + 1):     # its page stops answering
            self.watch(3.0, page=False)
        self.assertTrue(theirs.terminated)                # quiet first
        self.assertEqual(self.opened, [False])
        self.watch(2.0, page=False)
        self.assertEqual(self.opened, [False, True])      # then one new window

    def test_the_browser_on_our_profile_crashes(self):
        theirs = self.adopted()
        self.handed_over(theirs)
        self.watch()
        theirs.code = 0
        self.watch(1.0, page=False)
        self.watch(2.0, page=False)
        self.assertEqual(self.opened, [False, True])

    def test_a_handed_over_window_closed_on_purpose_stays_closed(self):
        theirs = self.adopted()
        self.handed_over(theirs)
        self.watch()
        self.game.said_bye()
        with self.game.lock:
            self.game.bye_at = self.now
        for _ in range(30):                               # its browser stays in the background
            self.watch(3.0, page=False)
        self.assertEqual(self.opened, [False])
        self.assertFalse(theirs.terminated)
        self.player.reopen()                              # by hand: one new window, the old browser let go
        self.assertTrue(theirs.terminated)
        self.assertEqual(len(self.opened), 2)

    def test_a_window_nobody_can_find_is_never_closed(self):
        self.handed_over(None)
        self.assertTrue(self.player.loose)
        saved = vs.find_player_windows
        self.addCleanup(lambda: setattr(vs, "find_player_windows", saved))
        vs.find_player_windows = lambda user32=None: [77]
        for _ in range(30):
            self.watch(3.0, page=False)
        self.assertEqual(self.opened, [False])            # it is there but silent: said once, nothing done
        self.assertEqual(sum("not the launcher's to close" in line for line in self.logs), 1)
        vs.find_player_windows = lambda user32=None: []   # gone without a goodbye: a crash
        self.watch(3.0, page=False)
        self.watch(2.0, page=False)
        self.assertEqual(self.opened, [False, True])

    def test_another_tab_does_not_count_as_our_windows_sign_of_life(self):
        self.player.mark = "0123abcd"
        with self.game.lock:
            self.game.windows["0123abcd"] = self.now
        ours = self.player.window
        for _ in range(int(vs.Player.HANG // 3) + 2):     # another VanaSync tab goes on asking
            self.watch(3.0)
        self.assertTrue(ours.terminated)

    def test_browsers(self):
        with tempfile.TemporaryDirectory() as root:
            def put(*parts):
                path = os.path.join(root, *parts)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").close()
                return path
            with mock.patch.dict(os.environ, {"ProgramFiles(x86)": os.path.join(root, "x86"),
                                              "ProgramFiles": os.path.join(root, "pf"), "LOCALAPPDATA": os.path.join(root, "la")}):
                self.assertEqual(vs.pick_browser("auto"), (None, "window"))
                chrome = put("pf", "Google", "Chrome", "Application", "chrome.exe")
                self.assertEqual(vs.pick_browser("auto"), (chrome, "window"))          # no Edge: Chrome, as before
                self.assertEqual(vs.pick_browser("chrome"), (chrome, "window"))
                edge = put("x86", "Microsoft", "Edge", "Application", "msedge.exe")
                self.assertEqual(vs.pick_browser("auto"), (edge, "window"))
                self.assertEqual(vs.pick_browser("chrome"), (chrome, "window-chrome"))
                self.assertEqual(vs.pick_browser("vivaldi"), (edge, "window"))         # gone: Automatic
                with mock.patch.object(vs, "default_browser", lambda: None):
                    self.assertEqual(vs.pick_browser("system"), (None, "window"))
                    self.assertIn("tab", vs.browser_choices()[-1]["note"])
                with mock.patch.object(vs, "default_browser", lambda: "chrome"):
                    self.assertEqual(vs.pick_browser("system"), (chrome, "window-chrome"))
                    self.assertEqual([b["id"] for b in vs.browser_choices()], ["edge", "chrome", "system"])
        line = vs.window_command("b.exe", "D", "http://127.0.0.1:1/?live=1", "window-chrome")
        self.assertIn(f"--user-data-dir={os.path.join('D', 'window-chrome')}", line)

    def test_code_0_and_no_page_ever_still_counts(self):
        self.player.window.code = 0
        self.watch(vs.Player.FIRST_LOAD + 1, page=False)
        self.assertIsNotNone(self.player.next_try)

    def test_a_window_already_open_is_used_not_doubled(self):
        # (JØ's Single Player Window hotfix) the real open_window, with a VanaSync window already on the screen
        started = []
        saved = vs.find_player_windows, vs.pick_browser, vs.subprocess.Popen
        vs.find_player_windows = lambda user32=None: [4242]
        vs.pick_browser = lambda choice="auto": ("msedge.exe", "window")
        vs.subprocess.Popen = lambda *a, **k: started.append(a) or Window()
        try:
            self.real_open(self.player)
            self.assertEqual(started, [])
            self.assertIsNone(self.player.window)
            self.real_open(self.player, recover=True)
            self.assertEqual(started, [])
            vs.find_player_windows = lambda user32=None: []
            self.real_open(self.player)
            self.assertEqual(len(started), 1)
        finally:
            vs.find_player_windows, vs.pick_browser, vs.subprocess.Popen = saved

    def test_a_reload_is_not_a_close(self):
        self.watch()
        self.game.said_bye()
        with self.game.lock:
            self.game.bye_at = time.monotonic() - 5
            self.game.page_at = time.monotonic()        # it asked again right after: a reload
        self.assertFalse(self.game.closed_on_purpose())


if __name__ == "__main__":
    unittest.main()
