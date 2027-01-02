"""PLAY's character and creation cards. The artwork lives in launcher_charcards.
A single clock animates the current page. Picking, launching and managing characters
use the same slots and mode rules as the game.
"""
import os as _os
import math
import threading
import time as _time
import tkinter as tk
from tkinter import messagebox   # (2026-11-28) it was missing: every message on this screen failed silently
from tkinter import simpledialog  # (2026-12-01) a card's Rename

import launcher_charcards as cc
import launcher_widgets as w

DARK = "#090f20"
MUTED = "#b4c5df"


def wanted(app):
    # (2026-11-29, the user: "i want everything dynamic and on one button"; players liked the cards) always on: the old
    # cfg "char_cards" off no longer brings the plain PLAY, DUALBOX and HARDCORE buttons back
    return bool(app.cfg.get("game_user")) and bool(getattr(app, "ashita", None))


def play_pressed(app):
    """PLAY: the card screen (your characters and CREATE A CHARACTER), else straight to the game as before."""
    if app.running:
        if getattr(app, "world_waiting", False):         # (2026-12-23) START WORLD: the world is up, the game is not
            if wanted(app):
                open_cards(app)
            else:
                app.enter_world()
        return
    if not wanted(app):
        app.autologin_slot = None
        app.start()
        return
    # (2026-12-17, the user: a new install's PLAY "just takes me in game? How do I choose if I want the player to be era")
    # an account with no characters yet used to skip this screen and go straight to the game's own creation screen, so a
    # new player never saw Hardcore, Randomized or Era. It opens now, CREATE A CHARACTER always among its cards (load_live starts the
    # world's database to find characters the saved list doesn't know).
    if getattr(app, "card_window", None) is not None:
        try:
            app.card_window.lift()
            return
        except tk.TclError:
            pass
    app.card_window = CardScreen(app)


def open_cards(app):
    """The "Choose a character" button on SYSTEM > Logs: the card screen even when PLAY is set to skip it. While the world is
    running it opens too: a 2nd-window card then opens the second window."""
    if not app.cfg.get("game_user") or not getattr(app, "ashita", None):
        return
    if getattr(app, "card_window", None) is not None:
        try:
            app.card_window.lift()
            return
        except tk.TclError:
            pass
    app.card_window = CardScreen(app)


def rules_of(c):
    """(mode, perma) a character's session runs under, as picked() and PLAY set them."""
    mode = int(c.get("hc") or 0)
    mode = mode if mode in (1, 2, 3, 4, 6) else 0
    return mode, (bool(c.get("perma")) and mode == 4) or (bool(c.get("plus")) and mode == 6)


def enter_waiting(app, c):
    """(2026-12-23) START WORLD left the world up without the game: this character goes straight in. False when the world
    has to start again for it (another mode's rules), or is not waiting."""
    if not getattr(app, "world_waiting", False) or tuple(getattr(app, "world_rules", (0, False))) != rules_of(c):
        return False
    return app.enter_world(int(c["slot"]), c.get("name"))


def play_recent(app, c):
    """The card beside PLAY: that character, straight in."""
    if app.running:
        if not getattr(app, "world_waiting", False) or enter_waiting(app, c):
            return
        if _ask_restart(app, f"and log {c.get('name') or 'that character'} in"):
            mode, perma = rules_of(c)
            _restart_with(app, int(c["slot"]), c.get("name"), mode, perma=perma)
        return
    app.autologin_slot, app.autologin_name = int(c["slot"]), c.get("name")
    app.hardcore_mode, app.hardcore_perma = rules_of(c)
    app.start()


def _connect(app):
    import launcher_passport as pp
    return pp.connect(app.cfg)


def _open_db(app):
    """(2026-12-01) A connection for the bin and Rename: the world's database is started first when it isn't up (the
    kit's own MariaDB, as making a Randomized character does, or a dev PC's MariaDB service)."""
    try:
        return _connect(app)
    except Exception:
        cfg = app.cfg
        if cfg.get("mariadb_dir"):
            import launcher_setup
            started = launcher_setup.start_portable(cfg)
            if started is not None:
                app.db_proc = started
        elif _os.name == "nt":
            import launcher_core
            launcher_core.ensure_service(cfg.get("mariadb_service", "MariaDB"))
        else:
            raise
        return _connect(app)


def refresh_after_game(app):
    """Called while the world's database is still up (the end of a game): the cards learn new levels, jobs and places."""
    try:
        cc.refresh(cc.HERE, app.cfg, lambda: _connect(app))
    except Exception:
        pass


def before_start(app, visit=None):
    """Called by App.start: the autologin block for the card that was picked (or taken out when none was)."""
    slot = getattr(app, "autologin_slot", None)
    app.autologin_slot = None
    if visit is not None:
        slot = None                                   # a visit to a friend's world uses another account's list
    scripts = getattr(app, "scripts", None)
    if scripts is None:
        if slot is not None:
            app.say("No Ashita start script is available. Choose your character on the character screen.")
        return
    if slot is not None and not cc.ensure_addon(cc.HERE, getattr(app, "ashita", None)):
        app.say("The autologin add-on isn't in Ashita: choose your character on the character screen.")
        slot = None
    try:
        if not cc.set_autologin(scripts.path, slot):
            if slot is not None:
                app.say("Could not read the Ashita start script. Choose your character on the character screen.")
            return
    except Exception as e:
        app.say(f"Could not set up the log in ({e}) - choose your character on the character screen.")
        return
    if slot is not None:
        name = getattr(app, "autologin_name", "") or f"slot {slot + 1}"
        app.say(f"Ashita auto-login is set for {name}.")
        try:                                              # (2026-12-23) the Play page's card shows this one from now on
            login = app.cfg.get("game_user", "")
            charid = next((c.get("charid") for c in cc.load_cache(cc.HERE, login) if c.get("slot") == slot), None)
            if charid:
                cc.save_recent(cc.HERE, login, charid)
        except Exception:
            pass


def before_gm(app):
    """Called by App.start_gm. (2026-11-26, Animelaine, Frenzo: Start GM game went to the character screen and hung there)
    The GM game runs the same start script as the main game (setup_gm.py main_script_name), so a card's one-launch log in
    was still in it when the GM game opened next to the main window: it tried to pick that character's slot on the GM
    account. The block is taken out first (the main window has read it already)."""
    import re
    paths = []
    scripts = getattr(app, "scripts", None)
    if scripts is not None and getattr(scripts, "path", None):
        paths.append(scripts.path)
    try:
        ashita, boot = getattr(app, "ashita", None), app.cfg.get("ashita_boot_gm")
        ini = _os.path.join(ashita, "config", "boot", boot) if (ashita and boot) else ""
        if ini and _os.path.exists(ini):
            with open(ini, encoding="utf-8-sig", errors="replace") as f:
                m = re.search(r"(?im)^\s*script\s*=\s*(\S+)", f.read())
            own = _os.path.join(ashita, "scripts", m.group(1)) if m else ""
            if own and _os.path.exists(own) and not any(_os.path.normcase(own) == _os.path.normcase(p) for p in paths):
                paths.append(own)
    except Exception:
        pass
    for path in paths:
        try:
            with open(path, encoding="utf-8-sig") as f:
                if cc.BEGIN not in f.read():
                    continue                          # nothing of ours in it: the file is left as it is
            cc.set_autologin(path, None)
        except Exception:
            pass


def _restart_with(app, slot=None, name=None, mode=0, then=None, waited=0, perma=False):
    """(2026-11-28, the user: "if i go to create a hardcore character and i choose the name it doesnt work or launch ...
    can we make this more dynamic?") The world is running and a main character was picked or made on the cards: STOP,
    wait for the world to close, then PLAY again with that character (and its mode's rules)."""
    if waited == 0:
        app.say("Restarting your world for " + (name or "your new character") + "...")
        app.stop()
    if app.running:
        if waited < 120:                                 # (up to a minute)
            app.after(500, lambda: _restart_with(app, slot, name, mode, then, waited + 1, perma))
        else:
            app.say("The world did not stop in time: press STOP, then PLAY.")
        return
    app.autologin_slot = slot
    app.autologin_name = name
    app.hardcore_mode = mode if mode in (1, 2, 3, 4, 6) else 0
    app.hardcore_perma = bool(perma) and mode in (4, 6)  # (2026-12-01) its own rates (launcher_hardcore.session_rates); (2026-12-18) for Era: Era+
    app.start()
    if then:
        app.say(then)


def _ask_restart(parent, what):
    return messagebox.askyesno("Your world is running", f"Your world is running. Restart it now {what}?\n\n"
                               "The game closes and opens again (the world is saved as you go).", parent=parent)


def _second_ready(app):
    """The second window is set up (setup_dualbox.py): its boot file and its account."""
    return bool(app.cfg.get("ashita_boot2")) and bool(app.cfg.get("game_user2"))


def _launch_second(app, slot, name=None):
    """The second window, with its character logged straight in (slot) or at its character screen (None)."""
    try:
        manager, _why = app.second_manager()
        if manager is not None:
            if slot is not None:
                cc.ensure_addon(cc.HERE, getattr(app, "ashita", None))
            cc.set_autologin(manager.path, slot)
    except Exception:
        pass
    app.start_second()
    if slot is not None and name:
        app.say(f"Logging {name} straight in, in the second window.")
    try:
        if _second_ready(app) and app.running:          # (it was really started: not one of start_second's notices)
            _watch_second(app, _time.time())
    except Exception:
        pass


def _second_loader_log(began):
    """The text of the log the game loader started after `began` (xiloader keeps one per start), or ''."""
    folder = _os.path.join(_os.environ.get("APPDATA", ""), "xiloader", "logs")
    best, best_time = "", 0.0
    try:
        for name in _os.listdir(folder):
            if name.lower().startswith("xiloader-") and name.lower().endswith(".log"):
                path = _os.path.join(folder, name)
                made = _os.path.getctime(path)
                if made >= began - 3 and made > best_time:
                    best, best_time = path, made
        if best:
            with open(best, encoding="utf-8", errors="replace") as handle:
                return handle.read()
    except OSError:
        pass
    return ""


def second_window_report(loader_log, ashita_tail, trouble_marks):
    """The lines the launcher shows when the second window did not come up (2026-11-26, Thomas: "the second window
    never opens", with nothing on screen to say why)."""
    lines = ["The second window did not open."]
    rows = [row.strip() for row in loader_log.splitlines() if row.strip()]
    trouble = [row for row in rows if any(mark in row.lower() for mark in trouble_marks)]
    if trouble:
        lines.append("Its game loader said: " + " | ".join(trouble[-3:]))
    elif rows:
        lines.append("Its game loader's last line: " + rows[-1])
    else:
        lines.append("Its game loader (xiloader) wrote no log, so Ashita did not get as far as starting it.")
    for row in [r for r in ashita_tail.splitlines() if r.strip()][-5:]:
        lines.append("ashita2.log: " + row.strip())
    lines.append("For a bug report, send logs\\ashita2.log from the launcher's folder.")
    return lines


def _watch_second(app, began, waited=0):
    """After the second window is started: 40 seconds later with still only one game running, say why (above)."""
    import launcher_core as core
    try:
        if core.count_running("xiloader") >= 2 or not app.running:
            return
    except Exception:
        return
    if waited < 40:
        app.after(5000, lambda: _watch_second(app, began, waited + 5))
        return
    try:
        tail = core.tail(_os.path.join(cc.HERE, "logs", "ashita2.log"), 8)
        for line in second_window_report(_second_loader_log(began), tail, core.LOADER_TROUBLE):
            app.say(line)
    except Exception:
        pass


def _second_after_main(app, slot, name, waited=0):
    """(2026-11-25) a 2nd-window card picked with a main one: the second window opens once the main game is up."""
    import launcher_core as core
    try:
        up = app.running and core.is_running("xiloader")
    except Exception:
        up = False
    if up:
        app.after(12000, lambda: _launch_second(app, slot, name))     # the main window logs in first
        return
    if waited > 300 or (waited > 20 and not app.running):
        return
    app.after(3000, lambda: _second_after_main(app, slot, name, waited + 3))


# Steps of Create a Character (value, title, lines, kind, emblem).
KIND_CHOICES = [("normal", "Normal", ["Play by your own rules.", "Choose any job, any time."], "regular", None),
                ("hardcore", "Hardcore", ["Iron, Steel or Silver", "Rates are fixed.", "Earn your own gear."], "steel", "hardcore"),
                ("random", "Randomized", ["You choose the name.", "Fate chooses your looks,", "nation and jobs."], "random", None),
                ("era", "Era", ["Level 75 cap, Era or Era+", "No Trusts. Party with", "Era, Era+ and bots only."], "era", None)]
# (2026-12-18, the user) Era+ shares Era's party and trade rules at 2x experience, gil and skills.
PLUS_CHOICES = [(False, "Era", ["Every rate at 1x,", "as it was.", "Auction house open."], "era", None),
                (True, "Era+", ["2x experience, gil,", "skills, crafting, fishing.", "Drops stay 1x."], "era", "plus")]
MODE_CHOICES = [(1, "Iron", ["No auction house.", "Limited trades.", "Normal death penalties."], "iron", None),
                (2, "Steel", ["A knockout resets", "your current job", "to level 1."], "steel", None),
                (3, "Silver", ["PERMADEATH", "One knockout ends", "your journey for good."], "silver", None)]
PERMA_CHOICES = [(True, "Permadeath", ["One knockout ends", "your journey for good,", "just like Silver."], "silver", "skull"),
                 (False, "No permadeath", ["Normal death penalties.", "Get up and keep rolling."], "random", None)]
SQUAD_CHOICES = [(True, "Random squad", ["Your squad mates roll", "their looks and jobs too."], "random", "dice"),
                 (False, "Own squad", ["Keep your squad mates", "as they are."], "regular", "one")]
WINDOW_CHOICES = [("main", "Main window", ["Play this character", "in your main window."], "regular", "one"),
                  ("second", "2nd window", ["Play alongside your", "main character."], "dualbox", "window")]


class CardScreen(tk.Toplevel):
    """(2026-11-25, the user: "one play screen ... when you press create a character it asks if you want to create a
    hardcore character then shows you the cards then asks if you want perma death ... dualbox character ... all animated
    and stylized") PLAY's one character screen: every character as a card (regular, Iron, Steel, Silver, Randomized,
    second window), and CREATE A CHARACTER, which walks through the choices on cards of their own:
        Normal / Hardcore / Randomized / Era
        Hardcore: Iron / Steel / Silver (Silver is permadeath)
        Randomized: choose whether to play with permadeath
        Main window / 2nd window (when the second window is set up)
        the name (not for a Normal character: the game's own creation screen makes it)
    Picking a Hardcore or Randomized card plays with that mode's rules (as PLAY HARDCORE did). A 2nd-window card picked
    before a main one opens next to it once the main game is up."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Choose your character")
        self.configure(bg=DARK)
        self.minsize(min(1060, self.winfo_screenwidth() - 56), min(600, self.winfo_screenheight() - 100))
        self.cards, self.lights = [], {}
        self.deals = []
        self.frame_job = None
        self.second_pick = None             # a 2nd-window character waiting for the main one
        self.choice = {}
        self.protocol("WM_DELETE_WINDOW", self.close)
        body = tk.Frame(self, bg=DARK)
        body.pack(fill="both", expand=True, padx=24, pady=18)
        title = tk.Frame(body, bg=DARK)
        title.pack(pady=(4, 2))
        for side, x, dx in (("left", 90, -1), ("right", 10, 1)):
            wing = tk.Canvas(title, width=100, height=20, bg=DARK, highlightthickness=0)
            wing.pack(side=side, padx=10)
            wing.create_line(x, 10, x+dx*84, 10, fill="#8f754e")
            wing.create_line(x+dx*13, 13, x+dx*52, 13, fill="#645332")
            for shift, r in ((0, 6), (13, 3), (84, 2)):
                cx = x+shift*dx
                wing.create_polygon(cx-r, 10, cx, 10-r, cx+r, 10, cx, 10+r, fill="#916434", outline="#ffdf92")
        self.heading = tk.Label(title, text="CHOOSE YOUR CHARACTER", bg=DARK, fg="#ffe4a4", font=w.head_font(self, 22))
        self.heading.pack()
        self.sub = tk.Label(body, text="", bg=DARK, fg=MUTED, font=(w.UI_FONT, 10), wraplength=min(965, self.winfo_screenwidth()-112))
        self.sub.pack(pady=(0, 14))
        bottom = tk.Frame(body, bg=DARK)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        rule = tk.Canvas(bottom, height=16, highlightthickness=0, bg=DARK)
        rule.pack(fill="x", pady=(0, 6))
        rule.bind("<Configure>", draw_footer_rule)
        # (2026-12-04, Furion: many characters or a short screen and the cards ran off the bottom with no way to reach
        # them) the cards scroll; the window is as wide as a row of cards and no taller than the screen allows
        self.scroll = w.ScrollPage(body, pad=(0, 0))
        for part in (self.scroll, self.scroll.canvas, self.scroll.body):
            part.configure(bg=DARK)
        self.scroll.pack(fill="both", expand=True)
        for part in (self.scroll.canvas, self.scroll.body):
            part.bind("<Configure>", self.centre_cards, add="+")
        self.grid_box = tk.Frame(self.scroll.body, bg=DARK)
        self.grid_box.pack()
        self.extra = tk.Frame(self.scroll.body, bg=DARK)
        self.extra.pack(pady=(10, 0))
        for box in (self.grid_box, self.extra):
            box.bind("<Configure>", lambda _e: self.fit(), add="+")
        self.show_var = tk.BooleanVar(value=True)      # (2026-11-29) no "Show this at PLAY" box: the cards are always PLAY
        self.cancel_btn = FooterButton(bottom, "Cancel", self.close)
        self.cancel_btn.pack(side="right", padx=(0, 8))
        self.back_btn = FooterButton(bottom, "Back", self.back)
        self.tips = tk.Frame(bottom, bg=DARK)
        self.trash = TrashCan(self.tips)
        self.trash.pack(side="left", padx=(6, 0))
        for title, tip in (("Reorder", "Drag to move"), ("Rename", "Right-click a card")):
            divider = tk.Canvas(self.tips, width=12, height=42, highlightthickness=0, bg=DARK)
            divider.pack(side="left", expand=True)
            divider.create_line(6, 2, 6, 40, fill="#675137")
            divider.create_polygon(6, 16, 10, 21, 6, 26, 2, 21, fill="#9a713f", outline="#e6c385")
            FooterHint(self.tips, title, tip).pack(side="left")
        self.steps = []
        self.chars = cc.load_cache(cc.HERE, app.cfg.get("game_user", ""))
        self.show_list()
        threading.Thread(target=self.load_live, daemon=True).start()
        self.tick()
        # (2026-12-18, Discord AntmanIV, with his patch: "the window defaults to opening on the far left of the screen
        # near the top. It should open at the center of the monitor") Windows puts a new window where it likes; this
        # one opens in the middle of the launcher's screen and stays centred while its size changes, until the player
        # moves it. Anything that goes wrong here leaves the window where Windows put it.
        self.spots = self.placed = None
        if _os.name == "nt":
            self.withdraw()  # hidden until it is in place
            try:
                self.update_idletasks()
                least = self.minsize()
                self.centre(max(self.winfo_reqwidth(), least[0]), max(self.winfo_reqheight(), least[1]))
            except Exception:
                self.spots = None
            self.deiconify()
            self.bind("<Configure>", self.recentre, add="+")

    def centre(self, width, height):
        """In the middle of the launcher's screen (without the taskbar)."""
        import ctypes
        user32, ptr = ctypes.WinDLL("user32"), ctypes.c_void_p
        user32.MonitorFromWindow.restype = ptr
        info = (ctypes.c_long * 10)(40)  # MONITORINFO: its size, the screen (4), the work area (4), flags
        user32.GetMonitorInfoW(ptr(user32.MonitorFromWindow(ptr(self.app.winfo_id()), 2)), info)
        left, top, right, bottom = info[5:9]
        old = (self.winfo_x(), self.winfo_y())
        edge, bar = (self.winfo_rootx() - old[0], self.winfo_rooty() - old[1]) if self.winfo_ismapped() else (8, 31)
        new = (max(left, (left + right - width) // 2 - edge), max(top, (top + bottom - height - bar) // 2))
        self.placed, self.spots = (width, height), (old, new)
        self.geometry("+%d+%d" % new)

    def recentre(self, event):
        """Centred again when its size changes, until the player moves it."""
        try:
            if event.widget is self and self.spots and self.winfo_ismapped():
                if self.state() != "normal" or (self.winfo_x(), self.winfo_y()) not in self.spots:
                    self.spots = None
                elif (event.width, event.height) != self.placed:
                    self.centre(event.width, event.height)
        except Exception:
            self.spots = None

    # ------------------------------------------------------------ the list
    def load_live(self):
        """The database, when it's up, may know newer levels and places than the saved list."""
        # (2026-12-17) nothing saved yet (a new install, or the list was lost): the database is started to look, as the
        # bin and Rename do, so characters made before still show up and a new account shows CREATE A CHARACTER
        connect = _connect if self.chars else _open_db
        try:
            chars = cc.refresh(cc.HERE, self.app.cfg, lambda: connect(self.app))
        except Exception:
            return
        if chars is not None:
            try:
                self.after(0, lambda: self.live(chars))
            except tk.TclError:
                pass

    def live(self, chars):
        self.chars = chars
        if not self.steps:
            self.show_list()

    def centre_cards(self, _event=None):
        """Centre a single row vertically. Long lists scroll from the top as usual."""
        canvas = self.scroll.canvas
        top = max(0, (canvas.winfo_height() - self.scroll.body.winfo_reqheight()) // 2)
        canvas.coords(self.scroll.window, 0, top)

    def fit(self):
        """The card area asks for the room its cards need: all of the width, and the height up to what the screen has."""
        try:
            need_w = max(self.grid_box.winfo_reqwidth(), self.extra.winfo_reqwidth())
            need_h = self.grid_box.winfo_reqheight() + self.extra.winfo_reqheight() + 20
            room = max(240, self.winfo_screenheight() - 300)
            self.scroll.canvas.configure(width=need_w, height=min(need_h, room))
        except (tk.TclError, AttributeError):
            pass

    def clear(self):
        self.cancel_deals()
        self.gen = getattr(self, "gen", 0) + 1           # cards still being dealt for the last step are dropped
        for box in (self.grid_box, self.extra):
            for child in box.winfo_children():
                child.destroy()
        self.cards = []
        self.scroll.canvas.yview_moveto(0)
        self.trash.hot(False)
        self.tips.pack_forget()

    def cancel_deals(self):
        for job in self.deals:
            self.after_cancel(job)
        self.deals.clear()

    def lay_out(self, items, box=None, per_row=None):
        """Reserve the whole grid before the staggered entrance so the row never jumps."""
        box = box or self.grid_box
        n = len(items)
        per_row = per_row or (5 if n > 8 else 4 if n > 4 else max(1, n))
        per_row = min(per_row, max(1, (self.winfo_screenwidth() - 96) // (cc.CARD[0] + 16)))
        gen = self.gen
        for i, (c, render, on_pick) in enumerate(items):
            canvas = tk.Canvas(box, width=cc.CARD[0], height=cc.CARD[1]+12, bg=DARK, highlightthickness=0)
            canvas.grid(row=i // per_row, column=i % per_row, padx=8, pady=2)
            self.deals.append(self.after(65 * i, self.deal, gen, canvas, c, render, on_pick))

    def deal(self, gen, canvas, c, render, on_pick):
        if gen == self.gen and canvas.winfo_exists():
            self.cards.append(Card(canvas, self, c, render, on_pick))

    def show_list(self):
        self.steps, self.choice = [], {}
        self.clear()
        self.back_btn.pack_forget()
        self.heading.configure(text="CHOOSE YOUR CHARACTER")
        waiting = self.second_pick
        self.sub.configure(text=(f"{waiting['name']} opens in the second window with the main character you pick."
                                 if waiting else "Choose an adventurer to enter Vana'diel."))
        self.chars = cc.in_order(self.chars, cc.load_order(cc.HERE, self.app.cfg.get("game_user", "")))
        items = [(c, None, self.picked) for c in self.chars] + [(None, None, lambda _c: self.create())]
        self.lay_out(items)
        seconds = cc.load_second(cc.HERE, self.app.cfg) if _second_ready(self.app) else []
        if self.chars or seconds:
            self.tips.pack(side="left", fill="x", expand=True, padx=(0, 12 if self.trash.compact else 36))
        if seconds:
            tk.Label(self.extra, text="SECOND WINDOW", bg=DARK, fg="#9ad8c8", font=(w.UI_FONT, 11, "bold")).grid(
                row=0, column=0, columnspan=6, pady=(0, 4))
            row = tk.Frame(self.extra, bg=DARK)
            row.grid(row=1, column=0, columnspan=6)
            self.lay_out([(c, None, self.picked_second) for c in seconds], box=row, per_row=6)
        if not self.chars:
            self.sub.configure(text="Your first adventure begins here.")

    # (2026-12-04, the user) dragging a card onto another moves it there; onto CREATE A CHARACTER, to the end
    def card_at(self, x, y, dragged):
        """The main list's card under the screen point (x, y), other than the dragged one, or None."""
        for card in self.cards:
            try:
                if card is dragged or card.canvas.master is not self.grid_box:
                    continue
                left, top = card.canvas.winfo_rootx(), card.canvas.winfo_rooty()
                if left <= x <= left + card.w and top <= y <= top + card.h + 12:
                    return card
            except tk.TclError:
                pass
        return None

    def move_card(self, c, target):
        ids = [x["charid"] for x in self.chars]
        before = target.c["charid"] if target.c is not None else None
        ids = cc.moved(ids, c["charid"], before)
        try:
            cc.save_order(cc.HERE, self.app.cfg.get("game_user", ""), ids)
        except OSError:
            pass
        self.chars = cc.in_order(self.chars, ids)
        self.show_list()

    # ------------------------------------------------------------ picking a card
    def picked(self, c):
        if c.get("perma") and c.get("dead"):
            messagebox.showinfo(c["name"], f"{c['name']} has fallen and rests on the memorial. It is deleted 7 days after it "
                                "fell.", parent=self)
            return
        if self.app.running:
            if getattr(self.app, "world_waiting", False) and tuple(getattr(self.app, "world_rules", (0, False))) == rules_of(c):
                self.close()
                enter_waiting(self.app, c)
                return
            if _ask_restart(self, f"and log {c.get('name') or 'that character'} in"):
                mode = int(c.get("hc") or 0)
                self.close()
                _restart_with(self.app, int(c["slot"]), c.get("name"), mode,
                              perma=bool(c.get("plus")) if mode == 6 else bool(c.get("perma")))
            return
        self.app.autologin_slot = int(c["slot"])
        self.app.autologin_name = c.get("name")
        mode = int(c.get("hc") or 0)
        self.app.hardcore_mode = mode if mode in (1, 2, 3, 4, 6) else 0      # its mode's rules, as PLAY HARDCORE did
        self.app.hardcore_perma = (bool(c.get("perma")) and mode == 4) or (bool(c.get("plus")) and mode == 6)   # (2026-12-01) permadeath Randomized: its own rates; (2026-12-18) Era+
        second = self.second_pick
        if second is not None and self.mode_clash(second, self.app.hardcore_mode):
            second = self.second_pick = None
        self.close()
        self.app.start()
        if second is not None:
            _second_after_main(self.app, second.get("slot"), second.get("name"))

    # (2026-12-14, Reika: the second window took a hardcore character, then the game sent it out) a session started from
    # a card takes only that card's mode (hardcore.lua), the second window's character too: refuse the mismatch here
    def mode_clash(self, c, session_mode):
        mode = int(c.get("hc") or 0)
        mode = mode if mode in (1, 2, 3, 4, 6) else 0
        if mode == int(session_mode or 0):
            return False
        names = {0: "a regular character", 1: "an Iron character", 2: "a Steel character", 3: "a Silver character",
                 4: "a Randomized character", 6: "an Era character"}
        messagebox.showinfo(c.get("name") or "Second window",
                            "%s is %s, and this session is for %s. Both windows need the same mode. "
                            "Era and Era+ can play together."
                            % (c.get("name") or "That character", names[mode], names.get(int(session_mode or 0), "another mode")),
                            parent=self)
        return True

    def picked_second(self, c):
        if c.get("perma") and c.get("dead"):
            self.picked(c)
            return
        if self.app.running:
            if self.mode_clash(c, getattr(self.app, "active_hardcore_mode", 0)):
                return
            self.close()
            _launch_second(self.app, int(c["slot"]), c.get("name"))
            return
        same = self.second_pick is not None and self.second_pick.get("charid") == c.get("charid")
        self.second_pick = None if same else c
        self.sub.configure(text=(f"{c['name']} opens in the second window with the main character you pick." if not same
                                 else "Choose an adventurer to enter Vana'diel."))

    # ------------------------------------------------------------ CREATE A CHARACTER
    def step(self, heading, sub, choices, on_pick):
        self.clear()
        self.heading.configure(text=heading)
        self.sub.configure(text=sub)
        self.back_btn.pack(side="right", padx=8)
        items = []
        for value, title, lines, kind, mark in choices:
            render = (lambda lit, t=title, l=lines, k=kind, m=mark: cc.render_choice_card(t, l, k, lit, None, m, layers=True))
            items.append(({"kind": kind, "value": value}, render, lambda c, v=value: on_pick(v)))
        self.lay_out(items)

    def go(self, name, *args):
        self.steps.append((name, args))
        getattr(self, "step_" + name)(*args)

    def back(self):
        if self.steps:
            self.steps.pop()
        if not self.steps:
            self.show_list()
            return
        name, args = self.steps[-1]
        getattr(self, "step_" + name)(*args)

    def create(self):
        self.steps, self.choice = [], {}
        self.go("kind")

    def step_kind(self):
        def chose(v):
            self.choice = {"kind": v}
            if v == "hardcore":
                self.go("mode")
            elif v == "random":
                self.choice["mode"] = 4
                self.go("perma")
            elif v == "era":
                self.choice["mode"] = 6
                self.go("plus")
            else:
                self.choice["mode"] = 0
                self.go_window()
        self.step("CREATE A CHARACTER", "Choose your path through Vana'diel.", KIND_CHOICES, chose)

    def step_mode(self):
        def chose(v):
            self.choice["mode"] = v
            self.choice["perma"] = v == 3
            self.go_window()
        self.step("HARDCORE", "You can step down to an easier mode later. You can never step up.", MODE_CHOICES, chose)

    def step_plus(self):
        def chose(v):
            self.choice["plus"] = bool(v)
            self.go_window()
        self.step("ERA OR ERA+?", "Both can party with Era, Era+ and bot players. Both can also trade with Randomized players.\n"
                  "This choice is permanent: an Era or Era+ character can never become a Normal one.",
                  PLUS_CHOICES, chose)

    def step_perma(self):
        def chose(v):
            self.choice["perma"] = v
            # (2026-12-02, the user) a Randomized character always has a random squad: no squad question any more
            self.choice["rsquad"] = True
            self.go_window()
        self.step("PERMADEATH?", "With permadeath, a single knockout ends this character's journey.",
                  PERMA_CHOICES, chose)

    def step_squad(self):
        def chose(v):
            self.choice["rsquad"] = v
            self.go_window()
        self.step("RANDOMIZE THE SQUAD?", "Your squad mates can roll their own looks and jobs too "
                  "(you can switch this later: !squad random on / off).", SQUAD_CHOICES, chose)

    def go_window(self):
        if _second_ready(self.app):
            self.go("window")
        else:
            self.choice["window"] = "main"
            self.after_window()

    def step_window(self):
        def chose(v):
            self.choice["window"] = v
            self.after_window()
        self.step("WHICH WINDOW?", "Play it as your main character, or as the dualbox character in the second window.",
                  WINDOW_CHOICES, chose)

    def after_window(self):
        if self.choice.get("mode", 0) == 0:
            self.begin_normal()
        else:
            self.go("name")

    def step_name(self):
        import launcher_hardcore as hc
        mode = self.choice["mode"]
        self.clear()
        self.back_btn.pack(side="right", padx=8)
        title = {1: "IRON", 2: "STEEL", 3: "SILVER", 4: "RANDOMIZED", 6: hc.ERA_LABEL.upper()}[mode]
        if mode == 4 and self.choice.get("perma"):
            title = "RANDOMIZED - PERMADEATH"
        plus = mode == 6 and bool(self.choice.get("plus"))          # (2026-12-18) Era+
        if plus:
            title = hc.ERA_PLUS_LABEL.upper()
        self.heading.configure(text=title)
        self.sub.configure(text="\n".join((hc.ERA_PLUS_RULES if plus else hc.RULES[mode])[:4]))
        form = tk.Frame(self.grid_box, bg=DARK)
        form.pack(pady=6)
        if self.choice.get("perma"):
            tk.Label(form, text="When it falls, it is gone. There is no coming back.", bg=DARK, fg="#ff5a4a",
                     font=(w.UI_FONT, 12, "bold")).pack(pady=(0, 10))
        tk.Label(form, text=("The new character's name. Fate makes the rest now: race, face, size and nation, and its job "
                             "when it first logs in." if mode == 4 else
                             "The character's name: a new one you'll make on the game's character screen, or one that "
                             "hasn't gained a level yet."), bg=DARK, fg=MUTED, font=(w.UI_FONT, 10),
                 wraplength=620).pack(anchor="w")
        self.name_var = tk.StringVar()
        entry = tk.Entry(form, textvariable=self.name_var, font=(w.UI_FONT, 14), width=20, bg=w.PANEL, fg=w.FG,
                         insertbackground=w.FG)
        entry.pack(anchor="w", pady=6)
        entry.focus_set()
        entry.bind("<Return>", lambda e: self.begin())
        if mode in (2, 3) or self.choice.get("perma"):
            tk.Label(form, text="Typing the name is your confirmation: this is not a mode to pick by accident.", bg=DARK,
                     fg=MUTED, font=(w.UI_FONT, 9, "italic")).pack(anchor="w")
        where = "the second window" if self.choice.get("window") == "second" else "your main window"
        w.button(form, f"BEGIN ({where})", self.begin, primary=True).pack(anchor="w", pady=(12, 0))

    def begin_normal(self):
        if self.app.running and self.choice.get("window") != "second":
            if _ask_restart(self, "at the character screen to make your new character"):
                self.close()
                _restart_with(self.app, None, None, 0, "The game's character screen: make your new character there.")
            return
        if self.choice.get("window") == "second":
            if self.app.running and self.mode_clash({"hc": 0}, getattr(self.app, "active_hardcore_mode", 0)):
                return
            self.start_second_screen()
            return
        self.app.autologin_slot = None
        self.app.hardcore_mode = 0
        self.close()
        self.app.start()
        self.app.say("The game's character screen: make your new character there.")

    def start_second_screen(self, mode=0):
        """The second window at its character screen (to make the character there)."""
        if self.app.running:
            self.close()
            _launch_second(self.app, None)
            return
        self.second_pick = {"slot": None, "name": "The second window (character screen)", "charid": -1, "hc": mode}
        self.show_list()
        self.sub.configure(text="Now pick your main character: the second window opens at its character screen beside it.")

    def begin(self):
        import launcher_hardcore as hc
        name = self.name_var.get().strip()
        if not hc.NAME_RE.match(name):
            messagebox.showinfo("New character", "A character name is 3 to 15 letters (A-Z), no spaces.", parent=self)
            return
        name = name[0].upper() + name[1:].lower()
        mode, second = self.choice["mode"], self.choice.get("window") == "second"
        if second and self.app.running and self.mode_clash({"name": name, "hc": mode}, getattr(self.app, "active_hardcore_mode", 0)):
            return
        perma, rsquad = bool(self.choice.get("perma")) and mode == 4, bool(self.choice.get("rsquad"))
        if mode == 4:
            self.make_randomized(name, second, perma, rsquad)
            return
        plus = mode == 6 and bool(self.choice.get("plus"))          # (2026-12-18) Era+: an Era character at its own rates
        try:
            hc.add_pending(cc.HERE, self.app.cfg.get("server_dir"), name, mode, plus=plus)
        except OSError as e:
            messagebox.showinfo("New character", f"Could not save it ({e}).", parent=self)
            return
        if not second and self.app.running:
            if _ask_restart(self, f"with the {hc.MODES[mode]} rules, to make {name} on the character screen"):
                self.close()
                _restart_with(self.app, None, name, mode, f"Make {name} on the character screen: it becomes "
                              f"{hc.MODES[mode]} the first time it logs in.", perma=plus)
            else:
                messagebox.showinfo("New character", f"{name} is saved, but don't make it in this session: it would "
                                    f"be a character of this session's kind. Press STOP first, then make {name} here again "
                                    f"as {hc.MODES[mode]}.", parent=self)
            return
        if second:
            self.start_second_screen(mode)
            if not self.app.running:
                label = hc.ERA_PLUS_LABEL if plus else hc.MODES[mode]
                self.sub.configure(text=f"Make {name} on the second window's character screen. It becomes {label} at its "
                                   f"first log in. Now pick your main character.")
            return
        self.app.autologin_slot = None
        self.app.hardcore_mode = mode
        self.app.hardcore_perma = plus          # (2026-12-18) "the mode's second build": this PLAY is Era+'s world
        self.close()
        self.app.start()
        self.app.say(f"Make {name} on the character screen: it becomes {hc.MODES[mode]} the first time it logs in.")

    def make_randomized(self, name, second, perma, rsquad):
        import launcher_hardcore as hc
        cfg = self.app.cfg
        login = cfg.get("game_user2" if second else "game_user", "")
        self.sub.configure(text="Fate is rolling...")

        def work():
            try:
                try:
                    conn = _connect(self.app)
                except Exception:
                    # (2026-11-28) the database is not up: the kit's own MariaDB is started here (as PLAY would)
                    if not cfg.get("mariadb_dir"):
                        raise
                    import launcher_setup
                    started = launcher_setup.start_portable(cfg)
                    if started is not None:
                        self.app.db_proc = started
                    conn = _connect(self.app)
                try:
                    charid, _roll = hc.create_randomized(conn, login, name, cfg.get("server_dir"))
                finally:
                    conn.close()
                hc.add_pending(cc.HERE, cfg.get("server_dir"), name, 4, charid, perma=perma, rsquad=rsquad)
                chars = cc.refresh(cc.HERE, cfg, lambda: _connect(self.app))
                text, ok = f"Fate has made {name}. Its card is ready: pick it to begin.", True
                made = next((c for c in (chars or []) if int(c.get("charid") or 0) == int(charid)), None)
            except hc.CreateError as e:
                text, ok, chars, made = str(e), False, None, None
            except Exception as e:
                made = None
                text, ok, chars = (f"Could not make the character ({e}). The world's database has to be running: press "
                                   f"PLAY once, close the game, then try again."), False, None

            def done():
                try:
                    if ok:
                        if chars is not None:
                            self.chars = chars
                        if made is not None and not second and made.get("slot") is not None:
                            # (2026-11-28) straight in: the new character logs in now (its card stays for next time)
                            slot = int(made["slot"])
                            if not self.app.running:
                                self.close()
                                self.app.autologin_slot, self.app.autologin_name = slot, name
                                self.app.hardcore_mode = 4
                                self.app.hardcore_perma = bool(perma)
                                self.app.start()
                                self.app.say(f"Fate has made {name}: logging in.")
                                return
                            if _ask_restart(self, f"and log {name} in"):
                                self.close()
                                _restart_with(self.app, slot, name, 4, f"Fate has made {name}: logging in.", perma=bool(perma))
                                return
                        self.show_list()
                        self.sub.configure(text=text)
                    else:
                        self.sub.configure(text="")
                        messagebox.showinfo("Randomized", text, parent=self)
                except tk.TclError:
                    pass
            try:
                self.after(0, done)
            except tk.TclError:
                pass

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ the bin and Rename (2026-12-01)
    def _logins(self):
        return [self.app.cfg.get("game_user", ""), self.app.cfg.get("game_user2", "")]

    def ask_delete(self, c):
        if c is None or c.get("charid") is None:
            return
        name = c.get("name") or "that character"
        if self.app.running:
            messagebox.showinfo("Delete a character", f"Your world is running. Press STOP first, then drag {name} onto the "
                                "bin again.", parent=self)
            return
        if not messagebox.askyesno(f"Delete {name}?", f"Delete {name} ({cc.job_line(c)}) for good?\n\nIts squad mates, "
                                   "their gear and its squad unlocks go with it. A copy of your whole database is saved in "
                                   "the backups folder first, but there is no undo button.", icon="warning", default="no",
                                   parent=self):
            return
        self.sub.configure(text=f"Deleting {name}...")
        app, cfg = self.app, self.app.cfg

        def work():
            chars = None
            try:
                conn = _open_db(app)
                try:
                    dump = cc.backup_database(cfg, cc.HERE, "delete-" + name)
                    gone = cc.delete_character(conn, int(c["charid"]), self._logins())
                finally:
                    conn.close()
            except cc.CardEditError as e:
                self._edit_done(None, str(e), False, c)
                return
            except Exception as e:
                self._edit_done(None, f"Could not delete {name} ({e}). Nothing was deleted.", False, c)
                return
            try:
                import launcher_hardcore as hc
                hc.forget_pending(cc.HERE, [gone], cfg.get("server_dir"))
            except Exception:
                pass
            try:
                chars = cc.refresh(cc.HERE, cfg, lambda: _connect(app))
            except Exception:
                chars = None
            self._edit_done(chars, f"{gone} was deleted, with its squad. Your database from before is in "
                            f"backups\\{_os.path.basename(dump)}.", True, c, removed=True)

        threading.Thread(target=work, daemon=True).start()

    def ask_rename(self, c):
        if c is None or c.get("charid") is None:
            return
        old = c.get("name") or ""
        if self.app.running:
            messagebox.showinfo("Rename a character", f"Your world is running. Press STOP first, then rename {old} here.",
                                parent=self)
            return
        new = simpledialog.askstring(f"Rename {old}", "New name (3 to 15 letters, no spaces):", initialvalue=old, parent=self)
        if new is None or new.strip().lower() == old.lower():
            return
        if not cc.NAME_OK.match(new.strip()):
            messagebox.showinfo("Rename a character", "A character name is 3 to 15 letters (A-Z), no spaces.", parent=self)
            return
        self.sub.configure(text=f"Renaming {old}...")
        app, cfg = self.app, self.app.cfg

        def work():
            try:
                conn = _open_db(app)
                try:
                    was, now = cc.rename_character(conn, int(c["charid"]), new, self._logins())
                finally:
                    conn.close()
            except cc.CardEditError as e:
                self._edit_done(None, str(e), False, c)
                return
            except Exception as e:
                self._edit_done(None, f"Could not rename {old} ({e}).", False, c)
                return
            moved = 0
            try:
                moved = cc.move_addon_settings(getattr(app, "ashita", None), int(c["charid"]), was, now)
            except Exception:
                pass
            try:
                chars = cc.refresh(cc.HERE, cfg, lambda: _connect(app))
            except Exception:
                chars = None
            self._edit_done(chars, f"{was} is now {now}." + (" Its add-on settings moved with it." if moved else ""), True, c)

        threading.Thread(target=work, daemon=True).start()

    def ask_step_down(self, c):
        """(2026-12-18, Discord Yumainai: "all I can do is right-click on a card, and the only options are to rename or
        delete it"; CoronaCyrus) Steel or Silver down to Iron, Iron down to a regular character, from the card. The step
        itself is launcher_hardcore.step_down, the one the Hardcore and Randomized characters list uses (it is
        opened from SYSTEM > Logs > Characters and windows, where neither player found it). The character must be logged out; it can never go back up."""
        if c is None or c.get("charid") is None:
            return
        import launcher_hardcore as hc
        mode, name = int(c.get("hc") or 0), c.get("name") or ""
        if mode not in (1, 2, 3):
            return
        lower = "a regular character" if mode == 1 else "Iron"
        if not messagebox.askyesno("Step down", f"Step {name} down from {hc.MODES[mode]} to {lower}?\n\nThis can't be undone: "
                                   "a character never goes back up to a harder mode.", parent=self):
            return
        self.sub.configure(text=f"Stepping {name} down...")
        app, cfg = self.app, self.app.cfg

        def work():
            try:
                conn = _open_db(app)
                try:
                    hc.step_down(conn, int(c["charid"]))
                finally:
                    conn.close()
            except Exception as e:
                self._edit_done(None, str(e), False, c)
                return
            try:
                chars = cc.refresh(cc.HERE, cfg, lambda: _connect(app))
            except Exception:
                chars = None
            self._edit_done(chars, f"{name} is now {'a regular character' if mode == 1 else 'an Iron character'}.", True, c)

        threading.Thread(target=work, daemon=True).start()

    def _edit_done(self, chars, text, ok, c, removed=False):
        def done():
            try:
                if chars is not None:
                    self.chars = chars
                elif removed:                       # (the database couldn't be read again: at least the card goes)
                    self.chars = [x for x in self.chars if x.get("charid") != c.get("charid")]
                if self.second_pick is not None and removed and self.second_pick.get("charid") == c.get("charid"):
                    self.second_pick = None
                if not self.steps:
                    self.show_list()
                if ok:
                    self.sub.configure(text=text)
                else:
                    self.sub.configure(text="")
                    messagebox.showinfo("Characters", text, parent=self)
            except tk.TclError:
                pass
        try:
            self.after(0, done)
        except tk.TclError:
            pass

    # ------------------------------------------------------------
    def tick(self):
        try:
            if not self.winfo_exists():
                return
            if getattr(self.app, "game_idle_ui", False):
                self.frame_job = self.after(1000, self.tick)
                return
            visible = self.winfo_ismapped()
            now = _time.perf_counter()
            if visible:
                for card in self.cards:
                    card.step(now)
                self.cancel_btn.step()
                self.back_btn.step()
            moving = visible and any(c.active or c.level or now - c.born < 0.4 for c in self.cards)
            self.frame_job = self.after(16 if moving else 33 if visible else 80, self.tick)
        except tk.TclError:
            pass

    def toggle(self):
        self.app.cfg["char_cards"] = bool(self.show_var.get())
        try:
            cc.save_config_value(cc.HERE, "char_cards", self.app.cfg["char_cards"])
        except Exception:
            pass

    def close(self):
        self.app.card_window = None
        self.cards.clear()
        self.lights.clear()
        try:
            self.cancel_deals()
            if self.frame_job:
                self.after_cancel(self.frame_job)
                self.frame_job = None
            self.destroy()
        except tk.TclError:
            pass


class Card:
    """One canvas, with a fixed illustration, floating emblem and a few reusable lights."""

    def __init__(self, canvas, screen, c, render=None, on_pick=None):
        from PIL import ImageTk

        self.screen, self.c, self.canvas = screen, c, canvas
        if render is not None or c is None:
            render = render or (lambda lit: cc.render_screen_card(lit, layers=True))
            normal, self.seal = render(False)
            lit, _ = render(True)
            kind = c["kind"] if c else "regular"
        else:
            normal, lit = cc.render_card(c), cc.render_card(c, True)
            self.seal = None
            kind = cc.kind_of(c)
        self.normal, self.lit_img = ImageTk.PhotoImage(normal), ImageTk.PhotoImage(lit)
        self.w, self.h = cc.CARD
        self.lit = self.active = False
        self.born = _time.perf_counter()
        self.changed = self.born
        self.start_level = 0.0
        self.phase = len(screen.cards) * 1.7
        self.level = 0.0
        self.offset = 36
        self.picture = canvas.create_image(0, self.offset, anchor="nw", image=self.normal)
        if self.seal is not None:
            self.emblem = ImageTk.PhotoImage(self.seal)
            self.badge = canvas.create_image(cc.CROWN[0], cc.CROWN[1] + self.offset, image=self.emblem)
            self.glint = None
        if kind not in screen.lights:
            screen.lights[kind] = [ImageTk.PhotoImage(cc.twinkle(kind, r)) for r in (2, 4, 7, 11)]
        self.lights = screen.lights[kind]
        self.stars = [canvas.create_image(0, 0, state="hidden") for _ in range(10)]
        canvas.configure(cursor="hand2")
        canvas.bind("<Enter>", self.enter)
        canvas.bind("<Leave>", self.leave)
        pick = on_pick or screen.picked
        self.pick, self.ghost, self.press_at, self.target = pick, None, None, None
        if render is None and c is not None:
            self.small = ImageTk.PhotoImage(lit.resize((self.w * 2 // 5, self.h * 2 // 5)))
            canvas.bind("<ButtonPress-1>", self.press)
            canvas.bind("<B1-Motion>", self.drag)
            canvas.bind("<ButtonRelease-1>", self.release)
            canvas.bind("<Button-3>", self.menu)
        else:
            canvas.bind("<Button-1>", lambda e: pick(c))

    # (2026-12-01) dragging a character's card: a see-through copy follows the mouse; dropped on the bin, it asks to delete
    def press(self, e):
        self.press_at = (e.x_root, e.y_root)

    def drag(self, e):
        if self.press_at is None:
            return
        trash = getattr(self.screen, "trash", None)
        if self.ghost is None:
            if abs(e.x_root - self.press_at[0]) + abs(e.y_root - self.press_at[1]) < 12 or trash is None:
                return
            self.ghost = tk.Toplevel(self.canvas)
            self.ghost.overrideredirect(True)
            try:
                self.ghost.attributes("-topmost", True)
                self.ghost.attributes("-alpha", 0.78)
            except tk.TclError:
                pass
            tk.Label(self.ghost, image=self.small, bd=0, bg=DARK).pack()
        self.ghost.geometry(f"+{e.x_root + 18}+{e.y_root - self.h * 2 // 5 - 14}")   # above the pointer: the bin stays in sight
        on_bin = trash.over(e.x_root, e.y_root)
        trash.hot(on_bin)
        # (2026-12-04) the card it would move in front of lights up (only a main-list card moves)
        target = None if on_bin or self.canvas.master is not self.screen.grid_box else \
            self.screen.card_at(e.x_root, e.y_root, self)
        if target is not self.target:
            if self.target is not None:
                self.target.leave()
            self.target = target
            if target is not None:
                target.enter()

    def release(self, e):
        start, self.press_at = self.press_at, None
        if self.ghost is None:
            if start is not None:
                self.pick(self.c)
            return
        try:
            self.ghost.destroy()
        except tk.TclError:
            pass
        self.ghost = None
        trash = self.screen.trash
        dropped = trash.over(e.x_root, e.y_root)
        trash.hot(False)
        target, self.target = self.target, None
        if target is not None:
            target.leave()
        if dropped:
            self.screen.ask_delete(self.c)
        elif target is not None:
            self.screen.move_card(self.c, target)

    def menu(self, e):
        m = tk.Menu(self.canvas, tearoff=0, bg="#16131c", fg="#e8dcc8", activebackground="#3a2f22",
                    activeforeground="#ffe6b0")
        m.add_command(label="Rename...", command=lambda: self.screen.ask_rename(self.c))
        # (2026-12-18, Discord Yumainai, CoronaCyrus) the card screen had no way to step a hardcore character down
        step = {1: "Step down to a regular character...", 2: "Step down to Iron...", 3: "Step down to Iron..."}.get(
            int((self.c or {}).get("hc") or 0))
        if step:
            m.add_command(label=step, command=lambda: self.screen.ask_step_down(self.c))
        m.add_separator()
        m.add_command(label="Delete...", command=lambda: self.screen.ask_delete(self.c))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def enter(self, _e=None):
        self.lit = True
        self.step(_time.perf_counter())

    def leave(self, _e=None):
        self.lit = False
        self.step(_time.perf_counter())

    def step(self, now):
        second = self.screen.second_pick
        held = second and self.c and self.c.get("dualbox") and second.get("charid") == self.c.get("charid")
        active = bool(self.lit or held)
        if active != self.active:
            self.active = active
            self.changed = now
            self.start_level = self.level
            self.canvas.itemconfigure(self.picture, image=self.lit_img if active else self.normal)
            if not active:
                for star in self.stars:
                    self.canvas.itemconfigure(star, state="hidden")
        age = now - self.born
        if not active and not self.level and self.seal is None and self.offset == 6 and age > 0.4:
            return
        progress = min(1.0, (now - self.changed) / 0.18)
        self.level = float(active) + (self.start_level - float(active)) * (1 - progress) ** 3
        # Ease up into the reserved slot, with a small settling motion.
        rest = max(0.0, 1.0 - age / 0.38)
        y = round(6 + 30 * rest * rest * (2.15 * rest - 1.15) - 6 * self.level)
        if y != self.offset:
            self.offset = y
            self.canvas.coords(self.picture, 0, y)
        t = age + self.phase
        if self.seal is not None:
            lift = round((2.5 + 1.5 * self.level) * math.sin(t * 1.9))
            self.canvas.coords(self.badge, cc.CROWN[0], cc.CROWN[1] + y + lift)
            sweep = (now - self.changed) / 0.68 if active else 1.0
            if sweep < 1:
                from PIL import ImageTk

                image = cc.gleam(self.seal, sweep)
                if self.glint is None:
                    self.glint = ImageTk.PhotoImage(image)
                    self.canvas.itemconfigure(self.badge, image=self.glint)
                else:
                    self.glint.paste(image)
            elif self.glint is not None:
                self.canvas.itemconfigure(self.badge, image=self.emblem)
                self.glint = None
            # Two points of light travel on opposite sides of the compass.
            for i, direction in enumerate((-1, 1)):
                angle = t * 0.6 + self.level * 0.35
                self._star(
                    i,
                    cc.CROWN[0] + direction * 76 * math.cos(angle),
                    cc.CROWN[1] + direction * 76 * math.sin(angle),
                    0.44 + 0.32 * self.level + 0.21 * math.sin(t * 3 + i),
                )
        elif active:
            # On portraits the light traces the frame instead of crossing the face.
            path = min(1.0, (now - self.changed) / 1.15)
            distance = 510 * (1 - (1 - path) ** 2)
            x = min(101, distance, 510 - distance)
            for i, side in enumerate((-1, 1)):
                self._star(i, 116 + side * x, max(14, min(316, distance - 87)), 0.98 * math.sin(math.pi * path))
        if active:
            # Light rises along the edges of the illustration, never through the type or face.
            for i in range(2, len(self.stars)):
                p = (t * 0.32 + i / 8) % 1
                x = 18 + (i * 7 % 17) + 5 * math.sin(8 * p + i)
                self._star(
                    i, x if i % 2 else self.w - x, 193 - 166 * p, self.level * math.sin(p * math.pi) * (0.5 + 0.11 * (i % 4))
                )

    def _star(self, index, x, y, power):
        item = self.stars[index]
        self.canvas.coords(item, round(x), round(y) + self.offset)
        self.canvas.itemconfigure(item, state="normal" if power > 0.13 else "hidden", image=self.lights[min(3, int(power * 4))])


def draw_footer_rule(event):
    """Match the title ornament, with a small crystal above the controls."""
    bar, mid = event.widget, event.width // 2
    bar.delete("all")
    for sign in (-1, 1):
        x = mid + sign * 23
        bar.create_line(x, 8, mid + sign * (mid - 12), 8, fill="#876942")
        bar.create_line(x + sign * 8, 11, x + sign * 68, 11, fill="#59432d")
        for dist in (16, mid - 9):
            x = mid + sign * dist
            bar.create_polygon(x-3, 8, x, 5, x+3, 8, x, 11, fill="#a17134", outline="#f2d497")
    bar.create_polygon(mid, 0, mid+6, 8, mid, 15, mid-6, 8, fill="#3283b1", outline="#ffdda2")
    bar.create_polygon(mid, 2, mid, 12, mid-4, 8, fill="#bcfcff")


class FooterButton(tk.Button):
    """A native button with an enamel frame that brightens on hover or keyboard focus."""

    def __init__(self, parent, text, command):
        from PIL import Image, ImageTk
        normal, lit = (cc.footer_button(text == "Back", on) for on in (False, True))
        self.frames = [ImageTk.PhotoImage(Image.blend(normal, lit, i/5)) for i in range(6)]
        super().__init__(parent, text=text, command=command, image=self.frames[0], compound="center",
                         takefocus=True, font=w.head_font(parent, -18), relief="flat", bd=0, highlightthickness=0,
                         cursor="hand2", bg=DARK, activebackground=DARK, fg="#ffe6ac", activeforeground="#fff9e5",
                         padx=0, pady=0)
        self.level, self.hover, self.focused = 0, False, False
        self.bind("<Enter>", lambda _: setattr(self, "hover", True))
        self.bind("<Leave>", lambda _: setattr(self, "hover", False))
        self.bind("<FocusIn>", lambda _: setattr(self, "focused", True))
        self.bind("<FocusOut>", lambda _: setattr(self, "focused", False))

    def step(self):
        target = len(self.frames)-1 if self.hover or self.focused else 0
        if self.level != target:
            self.level += 1 if self.level < target else -1
            self.configure(image=self.frames[self.level])


class FooterHint(tk.Canvas):
    """An illustrated gesture hint, with the same heading and caption spacing for all three actions."""

    def __init__(self, parent, title, tip):
        from PIL import ImageTk
        self.compact = parent.winfo_screenwidth() < 960
        if self.compact and title == "Rename":
            tip = "Right-click"
        super().__init__(parent, width=164 if self.compact else 196, height=60, bg=DARK, highlightthickness=0)
        self.icon = ImageTk.PhotoImage(cc.footer_icon(title))
        self.symbol = self.create_image(30, 30, image=self.icon)
        self.title = self.create_text(70, 18, text=title, font=w.head_font(self, -18), fill="#ffe1a2", anchor="w")
        self.caption = self.create_text(70, 41, text=tip, font=(w.UI_FONT, -12 if self.compact else -14),
                                        fill="#c3d4ef", anchor="w")


class TrashCan(FooterHint):
    """A card dropped here still opens the normal confirmation dialog."""

    def __init__(self, parent):
        from PIL import ImageTk
        super().__init__(parent, "Delete", "Drop a card here")
        self.open_icon = ImageTk.PhotoImage(cc.footer_icon("Delete", opened=True))
        self.lit = None
        self.hot(False)

    def hot(self, on):
        if self.lit == bool(on):
            return
        self.lit = bool(on)
        self.itemconfigure(self.symbol, image=self.open_icon if on else self.icon)
        self.itemconfigure(self.title, text="Delete?" if on else "Delete", fill="#ff796f" if on else "#ffb5a2")
        tip = "Release to review" if on else "Drop a card here"
        if self.compact:
            tip = "Release here" if on else "Drop here"
        self.itemconfigure(self.caption, text=tip, fill="#fff0d9" if on else "#c3d4ef")

    def over(self, x, y):
        if not self.winfo_ismapped():
            return False
        left, top = self.winfo_rootx(), self.winfo_rooty()
        return left <= x < left + self.winfo_width() and top <= y < top + self.winfo_height()
