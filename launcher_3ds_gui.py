"""The "Set up my 3DS" window (Characters > Play on another device). All the work is in launcher_3ds.py, in a background
thread that talks to the window through a queue, so the launcher never freezes during the hours the first time takes.

    launcher_3ds_gui.open_window(page, cfg, kit)

Before a release has it, it also opens by itself: python launcher_3ds_gui.py C:\\FFXISOLO\\config.json
"""
import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import launcher_3ds as n3ds
import launcher_widgets as w

LOG_LINES = 300
WRAP = 640
NEEDS = ("For a New 3DS, New 3DS XL or New 2DS XL with the Homebrew Launcher, and an SD card of 32 GB or more. The older 3DS and "
         "2DS can't run it.")
WHAT = ("One button makes the 3DS data from your own game, copies it to the SD card and adds the Hub's 3DS app. The first time "
        "takes several hours, so leave this PC on. Stop whenever you like: the next press carries on from there.")
ASK = ("The first time, this will:\n\n"
       "- Install Python 3.12 if this PC has none, with Windows' winget, which accepts Python's licence for you\n"
       "- Download the 3DS tools by Inamul_Hasan and the free compiler they use, a few hundred MB\n"
       "- Use about 25 GB on the launcher's drive and 20 GB on the SD card\n"
       "- Run copies of your game with no window while it makes the 3D areas\n\n"
       "The data is made from your own game. Keep it on your own PC and 3DS, and never share it.\n\nStart now?")
DONE = ("Your 3DS is ready. Eject the card, put it in the 3DS and open XIFO-Hub in the Homebrew Launcher. Then choose Register this "
        "system, and save a backup code from its menu.")
_window = None


def open_window(page, cfg, kit):
    """One window at a time: a second press brings the first one back, with its work still going."""
    global _window
    if _window is not None and _window.winfo_exists():
        _window.deiconify()
        _window.lift()
        return _window
    _window = SetupWindow(page.winfo_toplevel(), cfg, kit)
    return _window


class SetupWindow(tk.Toplevel):
    def __init__(self, parent, cfg, kit):
        super().__init__(parent, bg=w.BG)
        self.cfg, self.kit = cfg, kit
        self.queue, self.procs, self.busy, self.stopping = queue.Queue(), n3ds.Procs(), False, False
        self.cards = []
        self.title("Set up my 3DS")
        self.geometry("720x640")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Destroy>", self.destroyed)
        self.build()
        self.find_cards()
        self.pump()

    # ----- the window -----
    def words(self, parent, text, color=None):
        label = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=color or w.DIM, font=(w.UI_FONT, 10), justify="left", anchor="w",
                         wraplength=WRAP)
        label.pack(fill="x", pady=(0, 6))
        return label

    def build(self):
        body = tk.Frame(self, bg=w.BG)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        self.words(body, WHAT, w.FG)
        self.words(body, NEEDS)
        card = w.Card(body, "SD card")
        card.pack(fill="x", pady=(4, 8))
        bar = tk.Frame(card.body, bg=w.PANEL)
        bar.pack(fill="x", pady=(4, 2))
        self.card_box = ttk.Combobox(bar, state="readonly", width=46)
        self.card_box.pack(side="left")
        self.look = w.button(bar, "Look again", self.find_cards, small=True)
        self.look.pack(side="left", padx=8)
        self.other = w.button(bar, "Other drive...", self.other_card, small=True)
        self.other.pack(side="left")
        bar = tk.Frame(body, bg=w.BG)
        bar.pack(fill="x", pady=(2, 8))
        self.go = w.button(bar, "Set up my 3DS", self.start, primary=True)
        self.go.pack(side="left")
        self.app_only = w.button(bar, "Only update the 3DS app", self.start_app)
        self.app_only.pack(side="left", padx=8)
        self.halt = w.button(bar, "Stop", self.stop)
        self.halt.pack(side="left")
        self.status = self.words(body, "", w.GOLD)
        self.bar = ttk.Progressbar(body, maximum=100)
        self.bar.pack(fill="x")
        self.detail = self.words(body, "")
        self.text = tk.Text(body, height=10, bg=w.PANEL, fg=w.DIM, relief="flat", wrap="word", font=(w.MONO_FONT, 9), state="disabled")
        self.text.pack(fill="both", expand=True)
        self.words(body, "The 3DS version is built on XI on Anything's 3DS port by Inamul_Hasan.").pack_configure(pady=(6, 0))
        self.buttons()

    def buttons(self):
        for button in (self.go, self.app_only, self.look, self.other):
            button.configure(state="disabled" if self.busy else "normal")
        self.card_box.configure(state="disabled" if self.busy else "readonly")
        self.halt.configure(state="normal" if self.busy and not self.stopping else "disabled")

    def find_cards(self, extra=None):
        picked = extra or self.card()
        try:
            self.cards = n3ds.drives()
        except Exception as e:                   # (a reader that answers oddly must not close the window)
            self.log(f"The drives could not be listed: {e}")
            self.cards = []
        if extra and extra not in [c[0] for c in self.cards]:
            self.cards.insert(0, (extra, "", n3ds.looks_like_3ds(extra), n3ds.gb(n3ds.shutil.disk_usage(extra).free)))
        names = [f"{root}  {label or 'no name'}, {free:.0f} GB free" + (", a 3DS card" if ours else "")
                 for root, label, ours, free in self.cards]
        self.card_box.configure(values=names or ["No SD card in this PC yet"])
        roots = [c[0] for c in self.cards]
        self.card_box.current(roots.index(picked) if picked in roots else 0)
        if not self.busy:
            self.status.configure(text="" if self.cards else "You can start without the card. Put it in when the data is made.")

    def other_card(self):
        folder = filedialog.askdirectory(parent=self, title="Pick the SD card's drive", mustexist=True)
        if not folder:
            return
        root = n3ds.card_root(folder)
        if not root or root[0] == "C":
            messagebox.showinfo("Set up my 3DS", "Pick the SD card's own drive, such as E:, not a folder in it.", parent=self)
            return
        self.find_cards(root)

    def card(self):
        at = self.card_box.current()
        return self.cards[at][0] if 0 <= at < len(self.cards) else None

    # ----- the work -----
    def card_ok(self, root):
        """A drive with nothing of a 3DS on it may be a backup stick: ask before 20 GB go there."""
        return n3ds.looks_like_3ds(root) or messagebox.askyesno(
            "Set up my 3DS", f"{root} has no 3DS folders on it. Is it really your 3DS's SD card?", parent=self)

    def start(self):
        root = self.card()
        if root and not self.card_ok(root):
            return
        if n3ds.made_for(self.kit) is None and not messagebox.askyesno("Set up my 3DS", ASK, parent=self):
            return
        self.job(lambda say: n3ds.set_up(self.kit, self.cfg, root, say, self.procs))

    def start_app(self):
        root = self.card()
        if not root:
            messagebox.showinfo("Set up my 3DS", "Put the 3DS's SD card in this PC and press Look again.", parent=self)
        elif self.card_ok(root):
            self.job(lambda say: n3ds.update_app(self.kit, root, say))

    def job(self, work):
        if self.busy:
            return
        self.busy, self.stopping, self.procs.stopped = True, False, False
        self.buttons()
        self.show({"t": "part", "text": "Starting"})

        def run():
            try:
                self.queue.put(("done", work(lambda event: self.queue.put(("event", event)))))
            except Exception as e:
                self.queue.put(("fail", e))
        threading.Thread(target=run, daemon=True).start()

    def stop(self):
        self.stopping = True
        self.buttons()
        self.status.configure(text="Stopping...")
        threading.Thread(target=n3ds.stop, args=(self.procs,), daemon=True).start()

    def close(self):
        if self.busy:
            if messagebox.askyesno("Set up my 3DS", "It is still working. Keep it going with this window hidden?\n\n"
                                   "Set up my 3DS brings the window back.", parent=self):
                self.withdraw()
                return
            self.stop()
        self.destroy()

    def destroyed(self, event):
        if event.widget is self and self.procs:              # the launcher closes: nothing may be left running
            n3ds.stop(self.procs)

    def pump(self):
        try:
            while True:
                kind, value = self.queue.get_nowait()
                if kind == "event":
                    self.show(value)
                    continue
                self.busy = False
                self.buttons()
                self.bar["value"] = 0
                self.detail.configure(text="")
                if self.stopping:
                    self.status.configure(text="Stopped. Press Set up my 3DS to carry on from there.")
                elif kind == "fail":
                    self.status.configure(text=str(value) if isinstance(value, n3ds.N3dsError) else f"{type(value).__name__}: {value}")
                    self.log(f"Stopped: {value}")
                    self.deiconify()
                else:
                    self.finished(value)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(200, self.pump)

    def finished(self, result):
        self.deiconify()
        if not result["app"]:
            self.status.configure(text="The data is made. Put the 3DS's SD card in this PC, press Look again, then Set up my 3DS.")
        elif result["missing"]:
            self.status.configure(text="The app is on the card, but the game data is not whole. Press Set up my 3DS. Missing: "
                                  + ", ".join(result["missing"]))
        else:
            self.bar["value"] = 100
            self.status.configure(text=DONE)

    def show(self, event):
        kind = event.get("t")
        if kind == "part":
            self.status.configure(text=event["text"] + "...")
            self.detail.configure(text="")
            self.bar["value"] = 0
            self.log(event["text"])
        elif kind == "step":
            self.status.configure(text=f"Making the 3DS data, part {event['n']} of {event['of']}: {event['name']}")
            self.detail.configure(text="")
            self.bar["value"] = 0
            self.log(f"[{event['n']}/{event['of']}] {event['name']}")
        elif kind == "progress":
            self.bar["value"] = 100 * int(event.get("done") or 0) / max(int(event.get("total") or 1), 1)
            self.detail.configure(text=event.get("detail") or "")
        elif kind == "note" and event.get("text"):
            self.log(event["text"])

    def log(self, text):
        self.text.configure(state="normal")
        self.text.insert("end", str(text).rstrip() + "\n")
        lines = int(self.text.index("end-1c").split(".")[0])
        if lines > LOG_LINES:
            self.text.delete("1.0", f"{lines - LOG_LINES}.0")
        self.text.see("end")
        self.text.configure(state="disabled")


def main(config):
    with open(config, encoding="utf-8-sig") as handle:
        cfg = json.load(handle)
    root = tk.Tk()
    root.withdraw()
    window = open_window(root, cfg, os.path.dirname(os.path.abspath(__file__)))
    window.bind("<Destroy>", lambda event: root.quit() if event.widget is window else None, add="+")
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python launcher_3ds_gui.py <the launcher's config.json>")
    main(sys.argv[1])
