"""The "My Hub characters" window (Characters > Play on another device). All the work is in launcher_hubchar.py, in a
background thread that talks to the window through a queue, so the launcher never waits on The Hub.

    launcher_hubchar_gui.open_window(page, app, kit)      the window
    launcher_hubchar_gui.at_start(app)                    at the launcher's start: a move that was cut short is finished

It also opens by itself, to look at it: python launcher_hubchar_gui.py C:\\FFXISOLO\\config.json
"""
import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox

import launcher_hubchar as hub
import launcher_passport as pp
import launcher_widgets as w

WRAP = 640
KIT = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
WHAT = ("Characters made on a New 3DS or an Android phone live on The Hub. With their backup code this PC can play them "
        "there too, or move one home into this PC's own world.")
HOW = ("On the 3DS or the phone, open Back up characters and choose Show my backup code. Type the code here. Dashes and "
       "spaces don't matter, and a typing mistake is noticed.")
SECRET = "The code is the key to those characters. Never post it or send it to anyone."
PLAYING = ("PLAY ON THE HUB starts the game there with this profile, and you pick the character on the game's own screen. "
           "Your own world stays closed meanwhile.")
MOVING = ("Move home takes the picked character out of The Hub for good and makes it a character of this PC's world, with "
          "its squad mates.")
TITLE = "My Hub characters"
_window = None
_moving = threading.Lock()                # one thing at a time may touch a move: this window, or the check at the start


def open_window(page, app, kit):
    """One window at a time: a second press brings the first one back."""
    global _window
    if _window is not None and _window.winfo_exists():
        _window.deiconify()
        _window.lift()
        return _window
    _window = HubWindow(page.winfo_toplevel(), app, kit)
    return _window


def _connect(app):
    """A connection to this world's database, which is started first when it is not up (as the character cards do)."""
    try:
        import launcher_charcards_gui
        return launcher_charcards_gui._open_db(app)
    except ImportError:
        return pp.connect(app.cfg)


def outcome_text(result):
    """What a finished (or taken back) move is in words."""
    name = result.get("name") or "The character"
    kind = result.get("outcome")
    if kind == "moved":
        text = f"{name} is home: it is in this PC's world now, and The Hub has removed its copy."
    elif kind == "unconfirmed":
        text = (f"{name} is in this PC's world. The Hub could not be told yet ({result.get('why') or 'no answer'}), so it keeps "
                "its copy set aside. The launcher tells it at its next start.")
    elif kind == "both":
        text = (f"{name} is in this PC's world. The Hub had already put its own copy back, because the move was not "
                f"finished within a week, so {name} is in both places now.")
    else:
        return f"The move was taken back. {name} is on The Hub as before."
    notes = " ".join(result.get("notes") or [])
    return text + (" " + notes if notes else "")


def at_start(app, kit=None, delay=8000):
    """A move home that was cut short (the PC went off, the connection dropped) is finished or taken back in the
    background, and the activity log says what happened. Nothing is asked of The Hub unless such a move is written down."""
    kit = kit or KIT
    journal = hub.load_state(kit)["move"]
    if not journal:
        return False

    def work():
        if getattr(app, "running", False) or not _moving.acquire(blocking=False):
            return                                # the game runs, or the window is on it: the next start looks again
        try:
            result = hub.resume(app.cfg, kit, connect=lambda: _connect(app), say=app.say)
            if result:
                app.say("Hub characters: " + outcome_text(result))
        except Exception as problem:
            app.say(f"Hub characters: the move of {journal['name']} to this PC is not finished yet ({problem}). "
                    "Characters > My Hub characters shows it.")
        finally:
            _moving.release()

    app.after(delay, lambda: threading.Thread(target=work, daemon=True).start())
    return True


class HubWindow(tk.Toplevel):
    def __init__(self, parent, app, kit):
        super().__init__(parent, bg=w.BG)
        self.app, self.kit = app, kit
        self.queue, self.busy = queue.Queue(), False
        self.rows, self.pending, self.token = [], None, hub.load_state(kit)["token"]
        self.title(TITLE)
        self.geometry("720x560")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self.show()
        self.pump()
        if self.token:
            self.refresh()

    # ----- the window -----
    def words(self, parent, text, color=None, size=10):
        label = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=color or w.DIM, font=(w.UI_FONT, size), justify="left",
                         anchor="w", wraplength=WRAP)
        label.pack(fill="x", pady=(0, 6))
        return label

    def build(self):
        body = tk.Frame(self, bg=w.BG)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        self.words(body, WHAT, w.FG)

        self.code_card = w.Card(body, "Backup code")
        self.code_card.note(HOW, wrap=WRAP - 40)
        bar = tk.Frame(self.code_card.body, bg=w.PANEL)
        bar.pack(fill="x", pady=(6, 4))
        self.code = tk.StringVar()
        self.entry = tk.Entry(bar, textvariable=self.code, bg=w.BG, fg=w.FG, insertbackground=w.FG, relief="flat",
                              font=(w.MONO_FONT, 10), width=70, highlightthickness=1, highlightbackground=w.LINE,
                              highlightcolor=w.GOLD)
        self.entry.pack(side="left", ipady=4)
        self.entry.bind("<Return>", lambda event: self.open_code())
        bar = tk.Frame(self.code_card.body, bg=w.PANEL)
        bar.pack(fill="x", pady=(4, 4))
        self.open_button = w.button(bar, "Open", self.open_code, primary=True)
        self.open_button.pack(side="left")
        self.code_card.note(SECRET, wrap=WRAP - 40)

        self.list_card = w.Card(body, "Characters on The Hub")
        self.listbox = tk.Listbox(self.list_card.body, height=8, bg=w.BG, fg=w.FG, selectbackground=w.GOLD, selectforeground=w.BG,
                                  relief="flat", exportselection=False, font=(w.MONO_FONT, 10), activestyle="none",
                                  highlightthickness=1, highlightbackground=w.LINE, highlightcolor=w.LINE)
        self.listbox.pack(fill="x", pady=(6, 6))
        self.listbox.bind("<<ListboxSelect>>", lambda event: self.buttons())
        self.listbox.bind("<Double-Button-1>", lambda event: self.play())
        bar = tk.Frame(self.list_card.body, bg=w.PANEL)
        bar.pack(fill="x", pady=(0, 6))
        self.play_button = w.button(bar, "PLAY ON THE HUB", self.play, primary=True)
        self.play_button.pack(side="left")
        self.move_button = w.button(bar, "Move home to this PC...", self.move)
        self.move_button.pack(side="left", padx=8)
        self.refresh_button = w.button(bar, "Refresh", self.refresh)
        self.refresh_button.pack(side="left")
        self.list_card.note(PLAYING, wrap=WRAP - 40)
        self.list_card.note(MOVING, wrap=WRAP - 40)
        self.pending_bar = tk.Frame(self.list_card.body, bg=w.PANEL)
        self.pending_text = tk.Label(self.pending_bar, text="", bg=w.PANEL, fg=w.GOLD, font=(w.UI_FONT, 10), justify="left",
                                     anchor="w", wraplength=WRAP - 40)
        self.pending_text.pack(fill="x", pady=(4, 4))
        bar = tk.Frame(self.pending_bar, bg=w.PANEL)
        bar.pack(fill="x")
        self.finish_button = w.button(bar, "Finish the move", self.finish, primary=True)
        self.finish_button.pack(side="left")
        self.cancel_button = w.button(bar, "Cancel the move", self.cancel_move)
        self.cancel_button.pack(side="left", padx=8)
        self.forget_bar = tk.Frame(self.list_card.body, bg=w.PANEL)
        self.forget_bar.pack(fill="x", pady=(8, 0))
        w.link(self.forget_bar, "Forget the code on this PC", self.forget, bg=w.PANEL).pack(side="left")

        self.status = self.words(body, "", w.GOLD)

    def show(self):
        """The code card while no profile is open here, the list once one is."""
        for card in (self.code_card, self.list_card):
            card.pack_forget()
        (self.list_card if self.token else self.code_card).pack(fill="x", pady=(4, 8), before=self.status)
        if not self.token:
            self.entry.focus_set()
        self.buttons()

    def journal(self):
        return hub.load_state(self.kit)["move"]

    def buttons(self):
        """What can be pressed right now. While a move is open, it is the only thing to deal with."""
        open_move = self.journal() or self.pending
        picked = self.picked()
        idle = "disabled" if self.busy else "normal"
        self.open_button.configure(state=idle)
        self.refresh_button.configure(state=idle)
        self.play_button.configure(state="normal" if not self.busy and not open_move and picked and not picked["dead"] else "disabled")
        self.move_button.configure(state="normal" if not self.busy and not open_move and picked else "disabled")
        self.finish_button.configure(state=idle)
        self.cancel_button.configure(state="disabled" if self.busy or (self.journal() or {}).get("state") == "loaded" else "normal")
        if open_move:
            name = open_move["name"]
            where = self.journal()
            if where and where["state"] == "loaded":
                text = f"{name} is in this PC's world already. The Hub still has to be told, so that it removes its copy."
            elif where and where["state"] == "cancel":
                text = f"The move of {name} to this PC is being taken back. The Hub still has to be told."
            elif where:
                text = f"The move of {name} to this PC was not finished."
            else:
                text = f"A move of {name} to a PC was started and not finished. It can be finished on this PC, or cancelled."
            self.pending_text.configure(text=text)
            self.pending_bar.pack(fill="x", pady=(6, 0), before=self.forget_bar)
        else:
            self.pending_bar.pack_forget()

    def picked(self):
        at = self.listbox.curselection()
        return self.rows[at[0]] if at and at[0] < len(self.rows) else None

    def fill(self, rows):
        keep = (self.picked() or {}).get("charid")
        self.rows = rows
        self.listbox.delete(0, "end")
        for row in rows:
            marks = ", ".join(part for part in (row["kind"], "fallen" if row["dead"] else "") if part)
            self.listbox.insert("end", f" {row['name']:<16} {hub.job_name(row['job']):<4}  {marks}")
        ids = [row["charid"] for row in rows]
        if rows:
            self.listbox.selection_set(ids.index(keep) if keep in ids else 0)
        self.buttons()

    def say(self, text):
        self.status.configure(text=text)

    # ----- one thing at a time, in the background -----
    def job(self, work, done, label, move=False):
        """work(say) runs in a thread; done(result) runs here when it finished. move=True: it touches a move, and waits
        its turn behind the launcher's own check at the start."""
        if self.busy:
            return
        if move and not _moving.acquire(blocking=False):
            self.say("The launcher is finishing a move right now. Try again in a moment.")
            return
        self.busy = True
        self.buttons()
        self.say(label)

        def run():
            try:
                self.queue.put((done, work(lambda text: self.queue.put(("say", text, None))), None))
            except Exception as problem:
                self.queue.put((done, None, problem))
            finally:
                if move:
                    _moving.release()
        threading.Thread(target=run, daemon=True).start()

    def pump(self):
        try:
            while True:
                done, result, problem = self.queue.get_nowait()
                if done == "say":
                    self.say(result)
                    continue
                self.busy = False
                if problem is not None:
                    self.fail(problem)
                else:
                    done(result)
                self.buttons()
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(150, self.pump)

    def fail(self, problem):
        text = str(problem) if isinstance(problem, (hub.HubError, hub.MoveBlocked, pp.PassportError)) \
            else f"{type(problem).__name__}: {problem}"
        self.say(text)
        self.deiconify()
        messagebox.showwarning(TITLE, text, parent=self)

    def close(self):
        if self.busy:                             # the work goes on; the window comes back when it is done
            self.withdraw()
            return
        self.destroy()

    # ----- opening a profile -----
    def open_code(self):
        token = hub.read_code(self.code.get())
        if token is None:
            self.fail(hub.HubError("code"))
            return

        def work(say):
            return token, hub.roster(hub.hub_site(self.kit), token)

        def done(result):
            state = hub.load_state(self.kit)
            state["token"] = self.token = result[0]
            hub.save_state(self.kit, state)
            self.code.set("")
            self.show()
            self.listed({"roster": result[1], "pending": None})
            self.refresh()

        self.job(work, done, "Asking The Hub for this profile's characters...")

    def refresh(self):
        if not self.token:
            return

        def work(say):
            site = hub.hub_site(self.kit)
            found = {"roster": hub.roster(site, self.token), "pending": None}
            try:
                found["pending"] = hub.move_status(site, self.token)
            except hub.HubError as problem:       # a Hub from before moves, or with them switched off: nothing is open
                if problem.code not in ("unknown_route", "moves_disabled", "off"):
                    raise
            return found

        self.job(work, self.listed, "Asking The Hub for this profile's characters...")

    def listed(self, found):
        self.pending = found["pending"]
        self.fill(found["roster"]["characters"])
        count = len(self.rows)
        self.say("No characters on this profile yet. Make one on the 3DS or the phone." if not count
                 else f"{count} character{'s' if count != 1 else ''} on this profile.")

    def forget(self):
        if self.busy:
            return
        if not messagebox.askyesno(TITLE, "Forget the backup code on this PC?\n\nThe characters stay on The Hub, and the 3DS "
                                   "or phone still opens them. This PC needs the code again to open them.", parent=self):
            return
        try:
            hub.forget(self.kit)
        except hub.MoveBlocked as problem:
            self.fail(problem)
            return
        self.token, self.rows, self.pending = "", [], None
        self.listbox.delete(0, "end")
        self.show()
        self.say("The code is off this PC.")

    # ----- playing on The Hub -----
    def play(self):
        row, app = self.picked(), self.app
        if self.busy or row is None or self.journal() or self.pending:
            return
        if row["dead"]:
            messagebox.showinfo(TITLE, f"{row['name']} has fallen and can't be played. It can still be moved home.", parent=self)
            return
        if getattr(app, "running", False):
            messagebox.showinfo(TITLE, "Press STOP first: your own world closes while you play on The Hub.", parent=self)
            return
        if not getattr(app, "ashita", None):
            messagebox.showinfo(TITLE, "Playing on The Hub needs Ashita (ashita_dir in config.json).", parent=self)
            return

        def work(say):
            site = hub.hub_site(self.kit)
            return hub.visit_row(site, row["name"], hub.ticket(site, self.token, row["charid"]))

        self.job(work, self.start_game, "Asking The Hub for a sign-in...")

    def start_game(self, visit):
        app = self.app
        if getattr(app, "running", False):
            self.say("Your own world was started meanwhile. Press STOP, then PLAY ON THE HUB again.")
            return
        coop = getattr(app, "coop_tab", None)
        if coop is not None:                      # (as PLAY THERE: the game loader may connect on every kind of network)
            try:
                coop.allow_loader()
            except Exception:
                pass
        app.visit = visit
        try:
            app.go("Play")
        except Exception:
            pass
        app.start()
        self.say(f"Starting the game on The Hub. Pick {visit['name']} on the game's character screen.")
        self.withdraw()

    # ----- moving a character home -----
    def move(self):
        row, app = self.picked(), self.app
        if self.busy or row is None or self.journal() or self.pending:
            return
        if getattr(app, "running", False):
            messagebox.showinfo(TITLE, "Press STOP first: a character is put into your world while the game is closed.", parent=self)
            return

        def work(say):
            check = hub.move_check(hub.hub_site(self.kit), self.token, row["charid"])
            conn = _connect(app)
            try:
                return row, check, hub.home_ready(conn, self.kit, check)
            finally:
                conn.close()

        self.job(work, self.move_ask, f"Asking The Hub about {row['name']}...")

    def move_ask(self, found):
        row, check, same = found
        name = check["name"]
        lost, kept = hub.left_behind(check["left"])
        text = (f"Move {name} home to this PC?\n\n{name} leaves The Hub for good and becomes a character of this PC's world, "
                "with its squad mates. From then on it reaches a 3DS or a phone only as a visitor from this PC "
                "(Play on 3DS, or Co-op).\n")
        if same:
            text += f"\nA copy of {name} from an earlier move is in this world already. It is replaced, after a backup.\n"
        if lost:
            text += "\nThese can't travel and are lost:\n" + "".join(f"  - {line}\n" for line in lost)
        if kept:
            text += "\nThese stay on The Hub:\n" + "".join(f"  - {line}\n" for line in kept)
        text += "\nThe character's file is kept in this PC's backups folder."
        self.say("")
        if not messagebox.askyesno("Move home to this PC", text, icon="warning" if lost else "question", default="no",
                                   parent=self):
            return
        if getattr(self.app, "running", False):
            self.say("Your own world was started meanwhile. Press STOP, then move the character again.")
            return

        def work(say):
            return hub.move_home(self.app.cfg, self.kit, row["charid"], leave=bool(lost), connect=lambda: _connect(self.app),
                                 say=say, stopped=True)

        self.job(work, self.moved, f"Moving {name} home...", move=True)

    def moved(self, result):
        self.deiconify()
        self.lift()
        text = outcome_text(result)
        self.say(text)
        if result.get("outcome") != "cancelled":
            self.home_changed()
            if result.get("file"):
                text += f"\n\nThe character's file: {result['file']}"
        messagebox.showinfo(TITLE, text, parent=self)
        self.after(50, self.refresh)

    def home_changed(self):
        """A character arrived in this world: the launcher's own lists learn of it."""
        app = self.app
        try:
            import launcher_charcards_gui
            launcher_charcards_gui.refresh_after_game(app)
        except Exception:
            pass
        try:
            if getattr(app, "coop_tab", None) is not None:
                app.coop_tab.refresh()
        except Exception:
            pass

    def finish(self):
        if self.busy:
            return
        if getattr(self.app, "running", False):
            messagebox.showinfo(TITLE, "Press STOP first: a character is put into your world while the game is closed.", parent=self)
            return
        if not self.journal() and self.pending:
            name = self.pending["name"]
            if not messagebox.askyesno(TITLE, f"Finish the move of {name} on this PC?\n\n{name} leaves The Hub for good and "
                                       "becomes a character of this PC's world. If the move was started on another PC and "
                                       f"that PC already has {name}, cancel here instead and finish it there.", parent=self):
                return
            hub.adopt(self.kit, self.pending)

        def work(say):
            return hub.resume(self.app.cfg, self.kit, connect=lambda: _connect(self.app), say=say, stopped=True)

        def done(result):
            if result:
                self.moved(result)
            else:                                 # (the launcher's own check at the start got there first)
                self.say("Nothing is left to finish.")
                self.after(50, self.refresh)

        self.job(work, done, "Finishing the move...", move=True)

    def cancel_move(self):
        if self.busy:
            return
        name = (self.journal() or self.pending or {}).get("name", "the character")
        if not messagebox.askyesno(TITLE, f"Cancel the move of {name}?\n\nThe Hub puts {name} back as it was, and nothing "
                                   "comes to this PC.", parent=self):
            return
        if not self.journal() and self.pending:
            hub.adopt(self.kit, self.pending)

        def work(say):
            return {"name": hub.cancel(self.app.cfg, self.kit, connect=lambda: _connect(self.app)) or name,
                    "outcome": "cancelled"}

        self.job(work, self.moved, "Asking The Hub to put the character back...", move=True)


def main(config):
    """The window by itself, for a look at it: a stand-in for the launcher's own window, nothing is started."""
    with open(config, encoding="utf-8-sig") as handle:
        cfg = json.load(handle)
    root = tk.Tk()
    root.withdraw()
    root.cfg, root.running, root.ashita, root.coop_tab, root.visit = cfg, False, cfg.get("ashita_dir"), None, None
    root.say = print
    root.go = lambda name: None
    root.start = lambda: print("PLAY would start here, on The Hub.")
    window = open_window(root, root, os.path.dirname(os.path.abspath(__file__)))
    window.bind("<Destroy>", lambda event: root.quit() if event.widget is window else None, add="+")
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python launcher_hubchar_gui.py <the launcher's config.json>")
    main(sys.argv[1])
