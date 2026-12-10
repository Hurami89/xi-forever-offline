"""The launcher's 3DS page (under CO-OP): install the 3DS client, build it from this PC's game, put it on the 3DS, and
let the 3DS play on this world.

All the work is in launcher_3ds.py; this file is only the page. Every step runs in a background thread and talks to the
page through a queue, so the window never freezes during the hour-long first build.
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
LOG_LINES = 200
INTRO = ("Play this world on a Nintendo 3DS (or 2DS) with custom firmware, over your home Wi-Fi. The 3DS app and its "
         "data are made here from your own game files, so nothing of the game is downloaded and nothing may be "
         "shared: keep them on your own PC and 3DS. The first build takes about an hour; later ones only redo what "
         "changed. XI on Anything's 3DS port, by its own authors (home page below).")
FTP_HINT = ("Wi-Fi: start ftpd on the 3DS (from the Homebrew Launcher) and type the address it shows, such as "
            "192.168.1.30:5000. A stopped send carries on next time.")
HOME_PAGE = "https://github.com/hasanzainul10/xi-on-3dswitch"


class N3dsTab(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=BG)
        self.app, self.cfg, self.kit = app, app.cfg, core.KIT_DIR
        self.q = queue.Queue()
        self.procs = []
        self.python = None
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
                    self.set_buttons()
                    done, result = value
                    if done:
                        done(result)
                elif kind == "fail":
                    self.busy = False
                    self.set_buttons()
                    self.status.set(str(value))
                    self.log(f"Stopped: {value}")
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
            self.status.set(f"Step {e['n']} of {e['of']}: {e['name']}")
            self.bar["value"] = 0
            self.log(f"[{e['n']}/{e['of']}] {e['name']}")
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
    def section(self, title):
        tk.Label(self.body, text=title, bg=BG, fg=GOLD, font=(_UI_FONT, 11, "bold")).pack(anchor="w", pady=(10, 2))
        frame = tk.Frame(self.body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        frame.pack(fill="x")
        return frame

    def button(self, parent, text, command, side="left"):
        b = tk.Button(parent, text=text, command=command, bg=PANEL2, fg=FG, relief="flat", padx=10,
                      activebackground=BORDER, activeforeground=FG)
        b.pack(side=side, padx=(0, 6), pady=6)
        self.buttons.append(b)
        return b

    def build_page(self):
        self.buttons = []
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=24, pady=6)
        tk.Label(self.body, text=INTRO, bg=BG, fg=DIM, font=SMALL, wraplength=1000, justify="left").pack(anchor="w")
        link = tk.Label(self.body, text=HOME_PAGE, bg=BG, fg=ACCENT, font=SMALL, cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: self.app.open_url(HOME_PAGE))

        box = self.section("1. THE 3DS APP")
        self.state = tk.StringVar(value="Looking...")
        tk.Label(box, textvariable=self.state, bg=PANEL, fg=FG, font=FONT, justify="left", wraplength=1000).pack(
            anchor="w", padx=10, pady=(6, 0))
        row = tk.Frame(box, bg=PANEL)
        row.pack(anchor="w", padx=10)
        self.install_button = self.button(row, "Install the 3DS client", self.install_source)
        self.tools_button = self.button(row, "Install the build tools", self.install_tools)

        box = self.section("2. BUILD IT FROM YOUR GAME")
        row = tk.Frame(box, bg=PANEL)
        row.pack(anchor="w", padx=10)
        self.zones = tk.BooleanVar(value=self.cfg.get("3ds_zones", True))
        tk.Checkbutton(row, text="Make the zone packs too (game windows open and walk the zones by themselves for a "
                       "while: leave them be)", variable=self.zones, bg=PANEL, fg=FG, selectcolor=PANEL2,
                       activebackground=PANEL, activeforeground=FG, font=SMALL).pack(side="left", pady=(6, 0))
        row = tk.Frame(box, bg=PANEL)
        row.pack(anchor="w", padx=10)
        self.build_button = self.button(row, "Build", lambda: self.build(False))
        self.rebuild_button = self.button(row, "Rebuild all data", lambda: self.build(True))
        self.stop_button = self.button(row, "Stop", self.stop)
        self.status = tk.StringVar(value="")
        self.detail = tk.StringVar(value="")
        tk.Label(box, textvariable=self.status, bg=PANEL, fg=FG, font=BOLD).pack(anchor="w", padx=10)
        self.bar = ttk.Progressbar(box, mode="determinate", maximum=100, style="Solo.Horizontal.TProgressbar")
        self.bar.pack(fill="x", padx=10, pady=(4, 0))
        tk.Label(box, textvariable=self.detail, bg=PANEL, fg=DIM, font=SMALL).pack(anchor="w", padx=10)
        self.text = tk.Text(box, height=7, bg=PANEL2, fg=DIM, font=(_UI_FONT, 9), relief="flat", state="disabled",
                            wrap="word")
        self.text.pack(fill="x", padx=10, pady=(4, 10))

        box = self.section("3. PUT IT ON THE 3DS")
        row = tk.Frame(box, bg=PANEL)
        row.pack(anchor="w", padx=10)
        tk.Label(row, text="SD card in this PC:", bg=PANEL, fg=DIM, font=SMALL).pack(side="left", padx=(0, 6))
        self.drive = ttk.Combobox(row, state="readonly", width=34)
        self.drive.pack(side="left", padx=(0, 6))
        self.button(row, "Look again", self.find_drives)
        self.button(row, "Copy to the SD card", self.copy_card)
        row = tk.Frame(box, bg=PANEL)
        row.pack(anchor="w", padx=10)
        tk.Label(row, text="3DS over Wi-Fi:", bg=PANEL, fg=DIM, font=SMALL).pack(side="left", padx=(0, 6))
        self.ftp = tk.StringVar(value=self.cfg.get("3ds_ftp", ""))
        tk.Entry(row, textvariable=self.ftp, width=22, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat",
                 font=FONT).pack(side="left", ipady=3, padx=(0, 6))
        self.button(row, "Send over Wi-Fi", self.send_ftp)
        tk.Label(box, text=FTP_HINT, bg=PANEL, fg=DIM, font=SMALL, wraplength=1000, justify="left").pack(
            anchor="w", padx=10, pady=(0, 8))

        box = self.section("4. PLAY")
        self.service = tk.BooleanVar(value=bool(self.cfg.get("3ds_service")))
        tk.Checkbutton(box, text="Let the 3DS play on this world. PLAY then gives the world this PC's network address "
                       "and starts the 3DS's Squad, Hardcore and Co-op pages with it.", variable=self.service,
                       command=self.toggle_service, bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=FG, font=SMALL, wraplength=1000, justify="left").pack(anchor="w", padx=10,
                                                                                               pady=(6, 0))
        row = tk.Frame(box, bg=PANEL)
        row.pack(anchor="w", padx=10)
        self.button(row, "Show the sign-in code", self.show_code)
        tk.Label(row, text="The 3DS's Scan QR code reads it: this world's address and your game account.", bg=PANEL,
                 fg=DIM, font=SMALL).pack(side="left", padx=(4, 0))
        self.set_buttons()

    def set_buttons(self):
        ready = self.python is not None and n3ds.installed(self.kit)
        for b in self.buttons:
            b.configure(state="disabled" if self.busy else "normal")
        if not self.busy:
            for b in (self.build_button, self.rebuild_button, self.tools_button):
                b.configure(state="normal" if ready else "disabled")
        self.stop_button.configure(state="normal" if self.busy and self.procs else "disabled")
        self.install_button.configure(text="Update the 3DS client" if n3ds.installed(self.kit) else "Install the 3DS client")

    # ----- what it does -----
    def refresh(self):
        def look(on_event):
            python = self.python or n3ds.python312()
            missing = None
            if python and n3ds.installed(self.kit):
                missing = n3ds.check(self.kit, python, on_event)
            return python, missing
        self.job("Looking at this PC...", look, self.show_state)

    def show_state(self, result):
        self.python, missing = result
        self.status.set("")
        lines = []
        if n3ds.installed(self.kit):
            lines.append(f"3DS client installed ({n3ds.build_id(self.kit) or 'from a folder'}).")
        else:
            lines.append("The 3DS client is not installed yet: Install the 3DS client.")
        if self.python is None:
            lines.append("Python 3.12 or newer is missing: the 3DS client's tools need it. Install the 3DS client "
                         "offers to install it.")
        elif missing:
            lines.append("This PC still needs: " + "; ".join(missing) + ". Install the build tools.")
        elif missing is not None:
            lines.append("The build tools are ready.")
        built = self.cfg.get("3ds_built") or {}
        if built:
            lines.append(f"Built {time.strftime('%Y-%m-%d %H:%M', time.localtime(built.get('at', 0)))} from game "
                         f"{built.get('game', '?')}" + (f", data set {built['set']}" if built.get("set") else "") + ".")
            why = n3ds.stale(self.cfg, built)
            if why:
                lines.append(why)
        self.state.set("\n".join(lines))
        self.set_buttons()
        if not self.drive_list:
            self.find_drives()

    def install_source(self):
        if self.python is None:
            if not messagebox.askyesno("3DS", "The 3DS client's tools need Python 3.12 or newer, which this PC does "
                                       "not have. Install it now with winget?", parent=self):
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
                raise n3ds.N3dsError("thirdparty.json has no 3DS client item.")
            tp.install(item, self.kit, self.app.ashita, log=lambda text: on_event({"t": "note", "text": text}),
                       server=self.cfg.get("server_dir"))
        self.job("Installing the 3DS client...", work, lambda _: self.refresh())

    def install_tools(self):
        if not messagebox.askyesno("3DS", "Install what the build needs: devkitPro's free 3DS compiler (its installer "
                                   "opens: keep its folder and tick \"3DS Development\") and a few Python packages. "
                                   "Go on?", parent=self):
            return
        self.job("Installing the build tools...", lambda on_event: n3ds.install_tools(self.kit, self.python, on_event,
                                                                                         self.procs),
                 lambda _: self.refresh())

    def build(self, redo):
        if redo and not messagebox.askyesno("3DS", "Make all the 3DS data again from the game? It takes about an "
                                            "hour.", parent=self):
            return
        n3ds.save_config(self.kit, self.cfg, "3ds_zones", bool(self.zones.get()))
        zones = None if self.zones.get() else "none"

        def done(event):
            n3ds.save_config(self.kit, self.cfg, "3ds_built", {
                "at": int(time.time()), "game_dir": self.cfg.get("ffxi_client_dir", ""), "game": event.get("game", ""),
                "set": event.get("set", ""), "version": event.get("version", "")})
            self.status.set("Built. Now put it on the 3DS (below).")
            self.bar["value"] = 100
            self.show_state((self.python, []))
        self.job("Building...", lambda on_event: n3ds.build(self.kit, self.python, on_event, self.procs, zones, redo),
                 done)

    def stop(self):
        for p in list(self.procs):
            core.kill_tree(p)
        self.status.set("Stopping...")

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
                self.drive.set("no SD card found")
        def look():
            try:
                found = n3ds.drives(self.kit, self.python)
            except Exception:
                found = []
            self.put("call", lambda: show(found))
        threading.Thread(target=look, daemon=True).start()

    def ready_to_send(self):
        if not self.cfg.get("3ds_built"):
            messagebox.showinfo("3DS", "Build it first (step 2).", parent=self)
            return False
        return True

    def copy_card(self):
        at = self.drive.current()
        if not self.ready_to_send() or at < 0 or at >= len(self.drive_list):
            return
        root = self.drive_list[at]["root"]
        self.job(f"Copying to {root}...", lambda on_event: n3ds.deliver(self.kit, self.python, on_event, to=root,
                                                                         procs=self.procs),
                 lambda e: self.status.set(f"On the card ({e.get('sent', 0)} files sent). Put it back in the 3DS."))

    def send_ftp(self):
        where = self.ftp.get().strip()
        if not self.ready_to_send() or not where:
            return
        n3ds.save_config(self.kit, self.cfg, "3ds_ftp", where)
        self.job(f"Sending to the 3DS at {where}...",
                 lambda on_event: n3ds.deliver(self.kit, self.python, on_event, ftp=where, procs=self.procs),
                 lambda e: self.status.set(f"Sent ({e.get('sent', 0)} files). Close ftpd and start xizone."))

    def toggle_service(self):
        on = bool(self.service.get())
        n3ds.save_config(self.kit, self.cfg, "3ds_service", on)
        if on:
            self.job("Letting the 3DS through Windows' firewall...",
                     lambda on_event: n3ds.service_firewall_open(), lambda r: self.status.set(r[1]))
        else:
            self.status.set("Off from the next PLAY.")

    def show_code(self):
        if self.python is None or not n3ds.installed(self.kit):
            return
        if not messagebox.askyesno("3DS", "The code holds your game password as plain text. Show it only to your "
                                   "own 3DS. Show it?", parent=self):
            return
        png = os.path.join(tempfile.gettempdir(), "xiforever-3ds-code.png")
        data_set = (self.cfg.get("3ds_built") or {}).get("set", "")
        address = self.cfg.get("3ds_zoneip_set") or None

        def show(line):
            try:
                image = tk.PhotoImage(file=png)
            finally:
                try:
                    os.remove(png)
                except OSError:
                    pass
            self.hide_code()
            window = self.code_window = tk.Toplevel(self, bg="white")
            window.title("3DS sign-in code")
            window.image = image
            tk.Label(window, image=image, bg="white").pack(padx=16, pady=(16, 6))
            tk.Label(window, text="On the 3DS: Scan QR code on the title page.\n" + line, bg="white", fg="black",
                     font=SMALL).pack(padx=16, pady=(0, 12))
            window.protocol("WM_DELETE_WINDOW", self.hide_code)
            self.status.set("The sign-in code is open in its own window: close it once the 3DS has read it.")
        self.job("Making the sign-in code...",
                 lambda on_event: n3ds.sign_in_code(self.kit, self.python, png, address, data_set), show)

    def hide_code(self):
        if self.code_window is not None and self.code_window.winfo_exists():
            self.code_window.destroy()
        self.code_window = None
