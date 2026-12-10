"""The launcher's 3DS page (its own button on the bottom bar): get the 3DS app's source, make the app from this PC's game, copy it to the
3DS, and let the 3DS play on this world.

All the work is in launcher_3ds.py; this file is only the page. Every step runs in a background thread and talks to the
page through a queue, so the window never freezes during the long first build. The words are for players who have
never built anything: what to press next is always on top, and the tools' own lines go to Details.
"""
import os
import queue
import tempfile
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import launcher_3ds as n3ds
import launcher_core as core

BG, PANEL, PANEL2, FG, DIM = "#0a1118", "#101c28", "#162634", "#e9f1f5", "#8aa0ad"
BORDER, GOLD, GREEN, RED, ACCENT = "#1d3445", "#e6be64", "#3ecf6e", "#e5534b", "#35c4e0"
try:        # a limited-time look (launcher_theme.py) stands in for these colours while it is in date
    import launcher_theme
    globals().update(launcher_theme.colours(globals()))
except Exception:
    pass
_UI_FONT = core.ui_fonts()[0]
FONT, SMALL, BOLD = (_UI_FONT, 10), (_UI_FONT, 9), (_UI_FONT, 10, "bold")
WRAP = 1060
LOG_LINES = 200
MOST_WORKERS = 32
HOME_PAGE = "https://github.com/hasanzainul10/xi-on-3dswitch"
FTPD_PAGE = "https://github.com/mtheall/ftpd/releases/latest"
# the build's parts (setup_3ds.py's STEPS) in the page's words; a part not listed keeps the tool's own name
PARTS = {"Finding the game": "Finding your game", "Preparing the game's code": "Reading the game's program",
         "Building the app": "Making the 3DS app", "Converting the game's data": "Converting the game's pictures, "
         "sounds and text", "Zone packs": "Making the 3D areas", "Putting it on the SD card": "Getting it ready to copy"}

INTRO = "Play this world on a New Nintendo 3DS or New 2DS XL, over your home Wi-Fi."
NEEDS = ("You need: a New 3DS, New 3DS XL or New 2DS XL (the older 3DS and 2DS can't run it) that runs homebrew "
         "(custom firmware such as Luma3DS, with the Homebrew Launcher), an SD card with about 20 GB free, and about "
         "25 GB free on this PC.")
PRIVATE = ("The 3DS app is made on this PC from your own copy of the game. Nothing of the game is downloaded, and what "
           "is made must not be shared: keep it on your own PC and 3DS.")
STEP1 = ("Downloads the 3DS app's source (a few MB, from XI on Anything's 3DS port) and the free helpers that turn it "
         "into an app: Python, and devkitPro's 3DS compiler. devkitPro's installer opens its own window once: keep its "
         "folder as it is and tick \"3DS Development\".")
STEP2 = ("The first time takes one to a few hours. Most of it is the 3D areas: copies of the game open by themselves and "
         "walk through every area of the world. Leave them alone until this ends. After that, only what changed is "
         "made again, in minutes. Pause stops it; Make it carries on from there.")
WORKERS_HINT = ("How many parts are made at the same time. More is faster but needs more memory. Choose fewer if this "
                "PC gets slow while it works, or if the build stops with a memory error.")
STEP3 = ("The first copy is about 20 GB: put the SD card in this PC for that, it is much faster. Wi-Fi suits the "
         "small updates later.")
FTP_HINT = ("On the 3DS: open the Homebrew Launcher and start ftpd. It shows an address such as 192.168.1.30:5000. "
            "Type that here.")
AZAHAR_HINT = ("No 3DS? Azahar is a free 3DS emulator that plays the 3DS app on this PC. The first press downloads it "
               "(about 55 MB) and puts the 3DS app on its own SD card, a folder in this launcher's folder "
               "(azahar\\user\\sdmc), not a real SD card. That takes no extra room on this PC. Keys: A, S, Z "
               "and X are the 3DS's A, B, X and Y, the arrow keys walk, M is START. A gamepad: Azahar's Emulation "
               "menu, Configure, Controls.")
AFTER_COPY = ("Then on the 3DS: open the Homebrew Launcher and start XI on Anything. To have it on the HOME Menu, "
              "install cias\\xizone.cia from the SD card with FBI.")
STEP4 = ("When this is on, starting the world makes it reachable from your home network, and starts the 3DS's own "
         "menus: squad, hardcore characters and visits. The launcher lets the 3DS through Windows' firewall.")
WORLD_ONLY_HINT = ("Start world only starts the world and skips launching the game on this PC: the 3DS plays, and the "
                   "PC stays free. STOP closes the world. PLAY starts the world and the game on this PC.")
COOP_LAN = "Co-op is hosting on your home network: your friends and the 3DS can both play."
COOP_AWAY = ("Co-op is hosting over the internet, which the 3DS cannot reach: it cannot join while you host this way. "
             "To play from both, choose Same network on the CO-OP page.")
CODE_HINT = ("On the 3DS, choose Scan QR code and point the camera at it: it fills in this PC's address and signs in "
             "with the account you choose there. Each account's code makes its own profile on the 3DS.")
ACCOUNT_HINT = ("The list holds the accounts this launcher keeps a password for: your own, and the dualbox and GM "
                "ones once they are set up.")


class N3dsTab(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=BG)
        self.app, self.cfg, self.kit = app, app.cfg, core.KIT_DIR
        self.q = queue.Queue()
        self.procs = []
        self.python = None
        self.pc = {}
        self.busy = False
        self.code_window = None
        self.drive_list = []
        self.build_page()
        self.after(300, self.pump)
        self.refresh()

    # ----- plumbing -----
    def put(self, kind, value=None):
        self.q.put((kind, value))

    def job(self, label, work, done=None):
        """work(on_event) in the background; done(result) in the window. One at a time."""
        if self.busy:
            return
        self.busy = True
        self.set_buttons()
        self.status.set(label)
        self.detail.set("")
        self.bar["value"] = 0

        def run():
            try:
                self.put("done", (done, work(lambda e: self.put("event", e))))
            except Exception as e:
                self.put("fail", e)
        threading.Thread(target=run, daemon=True).start()

    def pump(self):
        try:
            while True:
                kind, value = self.q.get_nowait()
                if kind == "event":
                    self.show_event(value)
                elif kind == "done":
                    self.busy = False
                    self.detail.set("")
                    self.set_buttons()
                    done, result = value
                    if done:
                        done(result)
                elif kind == "fail":
                    self.busy = False
                    self.set_buttons()
                    self.status.set("It stopped. The reason is in the details below.")
                    self.log(f"Stopped: {value}")
                    self.toggle_details(True)
                    if not isinstance(value, n3ds.N3dsError):
                        messagebox.showerror("3DS", f"{type(value).__name__}: {value}", parent=self)
                elif kind == "call":
                    value()
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(200, self.pump)

    def show_event(self, e):
        t = e.get("t")
        if t == "step":
            self.status.set(f"Part {e['n']} of {e['of']}: {PARTS.get(e['name'], e['name'])}")
            self.bar["value"] = 0
            self.log(f"[{e['n']}/{e['of']}] {PARTS.get(e['name'], e['name'])}")
        elif t == "progress":
            total = max(int(e.get("total") or 1), 1)
            self.bar["value"] = 100 * int(e.get("done") or 0) / total
            if e.get("detail"):
                self.detail.set(e["detail"])
        elif t == "note":
            self.log(e.get("text", ""))

    def log(self, text):
        self.text.configure(state="normal")
        self.text.insert("end", text.rstrip() + "\n")
        lines = int(self.text.index("end-1c").split(".")[0])
        if lines > LOG_LINES:
            self.text.delete("1.0", f"{lines - LOG_LINES}.0")
        self.text.see("end")
        self.text.configure(state="disabled")
        try:
            self.app.say("3DS: " + text.strip())
        except Exception:
            pass

    # ----- the page -----
    def words(self, parent, text, fg=DIM, font=SMALL, pady=(0, 0)):
        label = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=fg, font=font, wraplength=WRAP, justify="left")
        label.pack(anchor="w", padx=10, pady=pady)
        return label

    def section(self, title):
        tk.Label(self.body, text=title, bg=BG, fg=GOLD, font=(_UI_FONT, 11, "bold")).pack(anchor="w", pady=(12, 2))
        frame = tk.Frame(self.body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        frame.pack(fill="x")
        return frame

    def row(self, parent):
        frame = tk.Frame(parent, bg=PANEL)
        frame.pack(anchor="w", padx=10, fill="x")
        return frame

    def button(self, parent, text, command, main=False):
        b = tk.Button(parent, text=text, command=command, bg=ACCENT if main else PANEL2, fg=BG if main else FG,
                      relief="flat", padx=12, activebackground=BORDER, activeforeground=FG)
        b.pack(side="left", padx=(0, 6), pady=6)
        b.main = main
        self.buttons.append(b)
        return b

    def scroller(self):
        """The page scrolls: it is taller than the launcher's window."""
        canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG)
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")

        def wheel(e):
            canvas.yview_scroll(int(-e.delta / 120), "units")
        inner.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        inner.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        return inner

    def build_page(self):
        self.buttons = []
        outer = self.scroller()
        self.body = tk.Frame(outer, bg=BG)
        self.body.pack(fill="both", expand=True, padx=24, pady=(6, 16))
        tk.Label(self.body, text=INTRO, bg=BG, fg=FG, font=(_UI_FONT, 12, "bold")).pack(anchor="w")
        for text in (NEEDS, PRIVATE):
            tk.Label(self.body, text=text, bg=BG, fg=DIM, font=SMALL, wraplength=WRAP + 20, justify="left").pack(
                anchor="w")
        link = tk.Label(self.body, text="About the 3DS app: " + HOME_PAGE, bg=BG, fg=ACCENT, font=SMALL, cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: self.app.open_url(HOME_PAGE))
        nxt = tk.Frame(self.body, bg=PANEL2, highlightbackground=GOLD, highlightthickness=1)
        nxt.pack(fill="x", pady=(10, 0))
        self.next_text = tk.StringVar(value="Looking at this PC...")
        tk.Label(nxt, textvariable=self.next_text, bg=PANEL2, fg=GOLD, font=BOLD, wraplength=WRAP,
                 justify="left").pack(anchor="w", padx=10, pady=8)

        box = self.section("1. DOWNLOAD")
        self.words(box, STEP1, pady=(6, 0))
        self.state = tk.StringVar(value="")
        tk.Label(box, textvariable=self.state, bg=PANEL, fg=FG, font=FONT, justify="left", wraplength=WRAP).pack(
            anchor="w", padx=10, pady=(6, 0))
        row = self.row(box)
        self.install_button = self.button(row, "Download the 3DS app", self.install_source, main=True)
        self.tools_button = self.button(row, "Install the helpers", self.install_tools)

        box = self.section("2. MAKE THE 3DS APP")
        self.words(box, STEP2, pady=(6, 0))
        row = self.row(box)
        tk.Label(row, text="Workers at once:", bg=PANEL, fg=FG, font=FONT).pack(side="left", pady=(8, 0))
        self.workers = ttk.Combobox(row, state="readonly", width=7,
                                    values=["Auto"] + [str(n) for n in range(1, MOST_WORKERS + 1)])
        jobs = int(self.cfg.get("3ds_jobs") or 0)
        self.workers.set(str(jobs) if jobs else "Auto")
        self.workers.pack(side="left", padx=6, pady=(8, 0))
        self.workers.bind("<<ComboboxSelected>>", lambda e: self.workers_changed())
        self.workers_note = tk.Label(row, text="", bg=PANEL, fg=DIM, font=SMALL)
        self.workers_note.pack(side="left", pady=(8, 0))
        self.words(box, WORKERS_HINT)
        self.hidden = tk.BooleanVar(value=bool(self.cfg.get("3ds_hidden", False)))
        tk.Checkbutton(box, text="Keep the game copies out of sight while they make the 3D areas", variable=self.hidden,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL, activeforeground=FG,
                       font=SMALL).pack(anchor="w", padx=6, pady=(4, 0))
        row = self.row(box)
        self.build_button = self.button(row, "Make it", lambda: self.build(False), main=True)
        self.stop_button = self.button(row, "Pause", self.stop)
        self.rebuild_button = self.button(row, "Make everything again", lambda: self.build(True))
        self.status = tk.StringVar(value="")
        self.detail = tk.StringVar(value="")
        tk.Label(box, textvariable=self.status, bg=PANEL, fg=FG, font=BOLD, wraplength=WRAP, justify="left").pack(
            anchor="w", padx=10)
        self.bar = ttk.Progressbar(box, mode="determinate", maximum=100, style="Solo.Horizontal.TProgressbar")
        self.bar.pack(fill="x", padx=10, pady=(4, 0))
        tk.Label(box, textvariable=self.detail, bg=PANEL, fg=DIM, font=SMALL).pack(anchor="w", padx=10)
        self.details_label = tk.Label(box, text="Show details", bg=PANEL, fg=ACCENT, font=SMALL, cursor="hand2")
        self.details_label.pack(anchor="w", padx=10, pady=(0, 8))
        self.details_label.bind("<Button-1>", lambda e: self.toggle_details())
        self.text = tk.Text(box, height=8, bg=PANEL2, fg=DIM, font=(_UI_FONT, 9), relief="flat", state="disabled",
                            wrap="word")

        box = self.section("3. COPY IT TO THE 3DS")
        self.words(box, STEP3, pady=(6, 0))
        row = self.row(box)
        tk.Label(row, text="SD card in this PC:", bg=PANEL, fg=FG, font=FONT, width=18, anchor="w").pack(side="left")
        self.words(box, "Put the 3DS's SD card in this PC (a card reader), then press Look again if it is not listed.")
        self.drive = ttk.Combobox(row, state="readonly", width=34)
        self.drive.pack(side="left", padx=(0, 6))
        self.button(row, "Look again", self.find_drives)
        self.button(row, "Copy to the SD card", self.copy_card, main=True)
        row = self.row(box)
        tk.Label(row, text="Or over Wi-Fi:", bg=PANEL, fg=FG, font=FONT, width=18, anchor="w").pack(side="left")
        self.ftp = tk.StringVar(value=self.cfg.get("3ds_ftp", ""))
        tk.Entry(row, textvariable=self.ftp, width=22, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat",
                 font=FONT).pack(side="left", ipady=3, padx=(0, 6))
        self.button(row, "Send over Wi-Fi", self.send_ftp)
        self.words(box, FTP_HINT)
        link = self.words(box, "No ftpd yet? Download ftpd.3dsx and put it in the 3ds folder of the SD card: "
                          + FTPD_PAGE, fg=ACCENT)
        link.configure(cursor="hand2")
        link.bind("<Button-1>", lambda e: self.app.open_url(FTPD_PAGE))
        self.words(box, AFTER_COPY, fg=FG, pady=(4, 8))
        row = self.row(box)
        tk.Label(row, text="Or in Azahar:", bg=PANEL, fg=FG, font=FONT, width=18, anchor="w").pack(side="left")
        self.button(row, "Play in Azahar", self.play_azahar)
        self.words(box, AZAHAR_HINT, pady=(0, 8))

        box = self.section("4. PLAY")
        self.service = tk.BooleanVar(value=bool(self.cfg.get("3ds_service")))
        tk.Checkbutton(box, text="Let the 3DS play on this world", variable=self.service, command=self.toggle_service,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL, activeforeground=FG,
                       font=BOLD).pack(anchor="w", padx=6, pady=(6, 0))
        self.step4 = self.words(box, STEP4)
        self.coop_note = self.words(box, "", fg=GOLD)
        self.coop_note.pack_forget()
        self.bind("<Map>", lambda e: self.show_coop() if e.widget is self else None)
        row = self.row(box)
        self.button(row, "Start world only", self.start_world, main=True)
        self.button(row, "Show the sign-in code", self.show_code)
        self.words(box, WORLD_ONLY_HINT)
        self.words(box, CODE_HINT, pady=(0, 8))
        self.set_buttons()

    def toggle_details(self, show=None):
        shown = bool(self.text.winfo_manager())
        show = not shown if show is None else show
        if show and not shown:
            self.text.pack(fill="x", padx=10, pady=(0, 10), after=self.details_label)
        elif not show and shown:
            self.text.pack_forget()
        self.details_label.configure(text="Hide details" if show else "Show details")

    def set_buttons(self):
        ready = self.python is not None and n3ds.installed(self.kit)
        for b in self.buttons:
            b.configure(state="disabled" if self.busy else "normal")
        if not self.busy:
            for b in (self.build_button, self.rebuild_button, self.tools_button):
                b.configure(state="normal" if ready else "disabled")
        self.stop_button.configure(state="normal" if self.busy and self.procs else "disabled")
        for b in self.buttons:          # a greyed main button loses its colour too, so it does not look pressable
            if b.main:
                on = str(b.cget("state")) == "normal"
                b.configure(bg=ACCENT if on else PANEL2, fg=BG if on else DIM)
        self.install_button.configure(text="Update the 3DS app" if n3ds.installed(self.kit) else "Download the 3DS app")

    # ----- what it says -----
    def chosen_workers(self):
        value = self.workers.get()
        return int(value) if value.isdigit() else 0

    def workers_changed(self):
        n3ds.save_config(self.kit, self.cfg, "3ds_jobs", self.chosen_workers() or None)
        self.show_workers()

    def show_workers(self):
        auto = int(self.pc.get("jobs") or 0)
        chosen = self.chosen_workers()
        if not auto:
            self.workers_note.configure(text="", fg=DIM)
        elif chosen > auto:
            self.workers_note.configure(text=f"More than this PC's memory suits (Auto is {auto}): it may run out of "
                                        "memory.", fg=GOLD)
        else:
            why = f"{self.pc.get('cores', '?')} processor cores, {self.pc.get('ram_gb', '?')} GB of memory"
            self.workers_note.configure(text=(f"Auto would use {auto} here ({why})." if chosen else
                                              f"Auto uses {auto} on this PC ({why})."), fg=DIM)

    def next_step(self):
        """The one thing to do next, for the box on top."""
        built = self.cfg.get("3ds_built") or {}
        if not n3ds.installed(self.kit) or self.python is None:
            return "Next: press Download the 3DS app (1)."
        if self.pc.get("missing"):
            return "Next: press Install the helpers (1)."
        if not built:
            return "Next: press Make it (2). Leave the PC on until it ends."
        why = n3ds.stale(self.cfg, built)
        if why:
            return "Next: press Make it (2). " + why
        if (self.cfg.get("3ds_sent") or 0) < built.get("at", 0):
            return "Next: copy it to the 3DS (3)."
        if not self.cfg.get("3ds_service"):
            return "Next: tick Let the 3DS play on this world (4), then press Start world only (4)."
        return ("Ready. Press Start world only (4), then start XI on Anything on the 3DS and sign in: Show "
                "the sign-in code (4) does it for you.")

    def show_state(self):
        self.status.set("")
        lines = []
        if n3ds.installed(self.kit):
            lines.append("The 3DS app is downloaded" + (f" ({n3ds.build_id(self.kit)})." if n3ds.build_id(self.kit)
                                                       else "."))
        else:
            lines.append("The 3DS app is not downloaded yet.")
        if self.python is None:
            lines.append("Python is missing: Download the 3DS app installs it first.")
        elif self.pc.get("missing"):
            lines.append("Some helpers are missing (Show details lists them): Install the helpers.")
            for line in self.pc["missing"]:
                self.log("missing: " + line)
        elif self.pc:
            lines.append("The helpers are ready.")
        built = self.cfg.get("3ds_built") or {}
        if built:
            when = time.strftime("%d %b %Y, %H:%M", time.localtime(built.get("at", 0)))
            lines.append(f"Last made on {when}, from your game (version {built.get('game', '?')}).")
        self.state.set("\n".join(lines))
        self.next_text.set(self.next_step())
        self.show_workers()
        self.set_buttons()

    # ----- what it does -----
    def refresh(self):
        def look(on_event):
            python = self.python or n3ds.python312()
            found = {}
            if python and n3ds.installed(self.kit):
                found = n3ds.check(self.kit, python, on_event)
            return python, found

        def done(result):
            self.python, self.pc = result
            self.show_state()
            if not self.drive_list:
                self.find_drives()
        self.job("Looking at this PC...", look, done)

    def install_source(self):
        if self.python is None:
            if not messagebox.askyesno("3DS", "The 3DS app's tools need Python (free, from python.org), which this PC "
                                       "does not have yet. Install it now?", parent=self):
                return
        import launcher_thirdparty as tp

        def work(on_event):
            if self.python is None:
                ok, said = n3ds.install_python()
                on_event({"t": "note", "text": said})
                if not ok:
                    raise n3ds.N3dsError(said)
            item = next((i for i in tp.load_manifest(self.kit) if i["id"] == n3ds.ITEM), None)
            if item is None:
                raise n3ds.N3dsError("thirdparty.json has no 3DS app item.")
            tp.install(item, self.kit, self.app.ashita, log=lambda text: on_event({"t": "note", "text": text}),
                       server=self.cfg.get("server_dir"))
        self.job("Downloading the 3DS app...", work, lambda _: self.refresh())

    def install_tools(self):
        if not messagebox.askyesno("3DS", "Install the free helpers the 3DS app is made with?\n\ndevkitPro's installer "
                                   "opens in its own window: keep its folder as it is, tick \"3DS Development\" and "
                                   "finish it. The rest installs by itself.", parent=self):
            return
        self.job("Installing the helpers...",
                 lambda on_event: n3ds.install_tools(self.kit, self.python, on_event, self.procs),
                 lambda _: self.refresh())

    def build(self, redo):
        if redo and not messagebox.askyesno("3DS", "Make everything again from the start? It takes as long as the "
                                            "first time. Only needed when something looks wrong on the 3DS.",
                                            parent=self):
            return
        n3ds.save_config(self.kit, self.cfg, "3ds_hidden", bool(self.hidden.get()) or None)
        jobs, hidden = self.chosen_workers(), bool(self.hidden.get())

        def done(event):
            n3ds.save_config(self.kit, self.cfg, "3ds_built", {
                "at": int(time.time()), "game_dir": self.cfg.get("ffxi_client_dir", ""), "game": event.get("game", ""),
                "set": event.get("set", ""), "version": event.get("version", "")})
            self.show_state()
            self.status.set("Made. Now copy it to the 3DS (3).")
            self.bar["value"] = 100
        self.job("Making the 3DS app...",
                 lambda on_event: n3ds.build(self.kit, self.python, on_event, self.procs, redo=redo, jobs=jobs,
                                             hidden=hidden), done)

    def stop(self):
        for p in list(self.procs):
            core.kill_tree(p)
        self.status.set("Pausing...")

    def find_drives(self):
        if self.python is None or not n3ds.installed(self.kit):
            return

        def show(found):
            self.drive_list = found
            names = [f"{d['root']}  {d.get('label', '')}" + ("  (a 3DS card)" if d.get("3ds") else "") for d in found]
            self.drive["values"] = names
            if names:
                self.drive.current(0)
            else:
                self.drive.set("none found")

        def look():
            try:
                found = n3ds.drives(self.kit, self.python)
            except Exception:
                found = []
            self.put("call", lambda: show(found))
        threading.Thread(target=look, daemon=True).start()

    def ready_to_send(self):
        if not self.cfg.get("3ds_built"):
            messagebox.showinfo("3DS", "Make the 3DS app first (2).", parent=self)
            return False
        return True

    def sent(self, what):
        def done(event):
            n3ds.save_config(self.kit, self.cfg, "3ds_sent", int(time.time()))
            count = event.get("sent", 0)
            self.status.set((f"Copied ({count} files)" if count else "The 3DS already had everything") + f" {what}.")
            self.show_state()
        return done

    def copy_card(self):
        at = self.drive.current()
        if not self.ready_to_send():
            return
        if at < 0 or at >= len(self.drive_list):
            messagebox.showinfo("3DS", "Put the 3DS's SD card in this PC, then press Look again.", parent=self)
            return
        root = self.drive_list[at]["root"]
        self.job(f"Copying to the SD card ({root})...",
                 lambda on_event: n3ds.deliver(self.kit, self.python, on_event, to=root, procs=self.procs),
                 self.sent("to the SD card. Put it back in the 3DS"))

    def send_ftp(self):
        where = self.ftp.get().strip()
        if not self.ready_to_send():
            return
        if not where:
            messagebox.showinfo("3DS", FTP_HINT, parent=self)
            return
        n3ds.save_config(self.kit, self.cfg, "3ds_ftp", where)
        self.job(f"Sending to the 3DS at {where}...",
                 lambda on_event: n3ds.deliver(self.kit, self.python, on_event, ftp=where, procs=self.procs),
                 self.sent("over Wi-Fi. Close ftpd on the 3DS"))

    def play_azahar(self):
        """Azahar, downloaded the first time, with the 3DS app on its card (hard links), then started."""
        if not self.ready_to_send():
            return
        import launcher_thirdparty as tp
        have = os.path.exists(n3ds.azahar_exe(self.kit))
        if not have and not messagebox.askyesno(
                "3DS", "Download Azahar, the free 3DS emulator (about 55 MB, from its own GitHub page), and play the "
                "3DS app in it on this PC?", parent=self):
            return

        def work(on_event):
            if not os.path.exists(n3ds.azahar_exe(self.kit)):
                item = next((i for i in tp.load_manifest(self.kit) if i["id"] == n3ds.AZAHAR), None)
                if item is None:
                    raise n3ds.N3dsError("thirdparty.json has no Azahar item.")
                tp.install(item, self.kit, self.app.ashita, log=lambda text: on_event({"t": "note", "text": text}),
                           server=self.cfg.get("server_dir"))
            card = n3ds.azahar_ready(self.kit)
            n3ds.deliver(self.kit, self.python, on_event, to=card, procs=self.procs, link=True)
            n3ds.start_azahar(self.kit)

        def done(_result):
            n3ds.save_config(self.kit, self.cfg, "3ds_sent", int(time.time()))
            self.next_text.set(self.next_step())
            self.status.set("Azahar is starting. Sign in there with your launcher account: its profile is ready."
                            + ("" if self.cfg.get("3ds_service") else
                               " For the Forever Offline menus, tick Let the 3DS play on this world (4).")
                            + " If the world is not running yet, press Start world only (4).")
        self.job("Getting Azahar ready...", work, done)

    def show_coop(self):
        """What co-op hosting means for the 3DS while it is switched on, and the characters another PC has on a trip.
        Both can change while this page is hidden, so they are looked at each time it shows."""
        kind = n3ds.coop_hosting(self.kit) if self.service.get() else ""
        lines = [COOP_LAN if kind == "lan" else COOP_AWAY] if kind else []
        try:
            lines += n3ds.trip_lines(self.cfg, self.kit)
        except OSError:
            pass
        if lines:
            self.coop_note.configure(text="\n".join(lines))
            self.coop_note.pack(anchor="w", padx=10, after=self.step4)
        else:
            self.coop_note.pack_forget()

    def toggle_service(self):
        on = bool(self.service.get())
        n3ds.save_config(self.kit, self.cfg, "3ds_service", on or None)
        self.show_coop()
        self.next_text.set(self.next_step())
        if on:
            self.job("Letting the 3DS through Windows' firewall...",
                     lambda on_event: n3ds.service_firewall_open(self.cfg.get("server_dir", "")), lambda r: self.status.set(r[1]))
        else:
            self.status.set("The 3DS can no longer join from the next PLAY.")

    def start_world(self):
        """The launcher's own Start the world only: the database and the servers as PLAY starts them, the 3DS's
        service with them when it is switched on, and not the game on this PC."""
        if getattr(self.app, "running", False):
            messagebox.showinfo("3DS", "The world is running already. STOP closes it.", parent=self)
            return
        try:
            import launcher_coop as co
            away = co.away(self.cfg)
        except Exception:
            away = []
        if away:
            # the launcher's start plays a trip when a character is on one, and opens the game on this PC for it
            trip = away[0]
            world = str(((trip.get("host") or {}).get("world") or {}).get("name", "")) or "another world"
            messagebox.showinfo("3DS", f"{trip['name']} is on a trip to {world}: Start world only would play that trip "
                                "on this PC. Come home first (on the 3DS: Come home, or the CO-OP page here).",
                                parent=self)
            return
        if not self.service.get():
            if not messagebox.askyesno("3DS", "Let the 3DS play on this world too? Without it the 3DS cannot reach "
                                       "the world.", parent=self):
                return
            self.service.set(True)
            self.toggle_service()
        self.app.start_world_only()

    def show_code(self):
        if self.python is None or not n3ds.installed(self.kit):
            return
        logins = n3ds.accounts(self.cfg)
        if not logins:
            messagebox.showinfo("3DS", "This launcher keeps no game account yet. Set up the game first.", parent=self)
            return
        if not messagebox.askyesno("3DS", "The code holds your game password. Show it only to your own 3DS, not on "
                                   "a stream or a screenshot. Show it?", parent=self):
            return
        self.hide_code()
        window = self.code_window = tk.Toplevel(self, bg="white")
        window.title("3DS sign-in code")
        window.protocol("WM_DELETE_WINDOW", self.hide_code)
        row = tk.Frame(window, bg="white")
        row.pack(padx=16, pady=(14, 0))
        tk.Label(row, text="Account:", bg="white", fg="black", font=FONT).pack(side="left")
        account = ttk.Combobox(row, state="readonly", width=24, values=logins)
        chosen = self.cfg.get("3ds_account", "")
        account.set(next((x for x in logins if x.lower() == chosen.lower()), logins[0]))
        account.pack(side="left", padx=6)
        picture = tk.Label(window, bg="white", width=36, height=18)
        picture.pack(padx=16, pady=(10, 6))
        tk.Label(window, text=ACCOUNT_HINT, bg="white", fg="black", font=SMALL, wraplength=320,
                 justify="left").pack(padx=16)
        tk.Label(window, text="On the 3DS: Scan QR code, then point the camera here.\nClose this window once "
                 "the 3DS has signed in.", bg="white", fg="black", font=SMALL).pack(padx=16, pady=(6, 12))
        data_set = (self.cfg.get("3ds_built") or {}).get("set", "")
        address = self.cfg.get("3ds_zoneip_set") or None

        def make(_event=None):
            login = account.get()
            n3ds.save_config(self.kit, self.cfg, "3ds_account", login)
            png = os.path.join(tempfile.gettempdir(), "xiforever-3ds-code.png")

            def show(_line):
                try:
                    image = tk.PhotoImage(file=png)
                finally:
                    try:
                        os.remove(png)
                    except OSError:
                        pass
                if window is self.code_window and window.winfo_exists():
                    picture.configure(image=image, width=image.width(), height=image.height())
                    picture.image = image
                    self.status.set("The sign-in code for " + login + " is open in its own window.")
            self.job("Making the sign-in code...",
                     lambda on_event: n3ds.sign_in_code(self.kit, self.python, png, address, data_set, login), show)
        account.bind("<<ComboboxSelected>>", make)
        make()


    def hide_code(self):
        if self.code_window is not None and self.code_window.winfo_exists():
            self.code_window.destroy()
        self.code_window = None
