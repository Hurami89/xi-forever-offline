"""The look and the small controls of the launcher's newer pages (World, Rules, Play, System): one gold accent,
square corners, switches, minus / plus number boxes, choice buttons, cards. Plain Tk (frames and a canvas), so it
looks the same on Windows and Linux. Nothing here reads or writes settings: every control shows a Tk variable."""
import math
import tkinter as tk
from tkinter import ttk

import launcher_core as core

UI_FONT, MONO_FONT = core.ui_fonts()
BG, PANEL, PANEL2, FG, DIM = "#0a1118", "#101c28", "#162634", "#e9f1f5", "#8aa0ad"
BORDER, LINE, OFF = "#1d3445", "#2a4358", "#5c7488"
GOLD, GOLD_LIT, GOLD_DIM, PARCH = "#e6be64", "#f3d58c", "#6b5a2e", "#efe6d0"
try:        # a limited-time look (a dated .json in assets\press) stands in for these colours while it is in date: launcher_theme.py
    import launcher_theme
    globals().update(launcher_theme.colours(globals()))
except Exception:
    pass
HEAD_FONT = ("Georgia", 20, "bold")      # page titles; head_font() swaps in the nearest serif this PC has


def is_on(value):
    """A switch value: a real True / False, or the 1 / 0 text the server settings use."""
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "0.0", "false", "off", "no")
    return bool(value)


def game_idle_ui(widget):
    """True while the game is running and the launcher should avoid X11/GPU redraws."""
    try:
        top = widget.winfo_toplevel()
        if getattr(top, "game_idle_ui", False):
            return True
    except Exception:
        pass
    return bool(getattr(getattr(widget, "app", None), "game_idle_ui", False))


def number_text(value, integer=False):
    """12.0 -> '12', 0.125 -> '0.125', 2.50 -> '2.5'."""
    if integer:
        return str(int(round(value)))
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def parse_number(text):
    try:
        return float(str(text).strip().replace(",", ".").replace("%", "").replace("x", "").replace("×", ""))
    except ValueError:
        return None


def step_value(current, step, direction, lo, hi):
    """The next value on the step grid above (direction 1) or below (-1) current, kept inside lo..hi. Where lo is
    below zero (a special value such as -1 = always), one step down from 0 lands on it and one step up leaves it for 0."""
    grid = current / step
    if direction > 0:
        nxt = 0.0 if current < 0 else (math.floor(grid + 1e-6) + 1) * step
    else:
        nxt = (math.ceil(grid - 1e-6) - 1) * step
        if nxt < 0:
            nxt = lo
    return max(lo, min(hi, round(nxt, 6)))


class Tip:
    """A small text box under a widget while the pointer is on it. text is a string or a function giving one."""

    def __init__(self, widget, text):
        self.widget, self.text, self.box = widget, text, None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<Button-1>", self.hide, add="+")

    def show(self, _event=None):
        text = self.text() if callable(self.text) else self.text
        if not text or self.box is not None:
            return
        self.box = tk.Toplevel(self.widget)
        self.box.wm_overrideredirect(True)
        x, y = self.widget.winfo_rootx() + 12, self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.box.wm_geometry(f"+{x}+{y}")
        tk.Label(self.box, text=text, bg=PANEL2, fg=FG, relief="solid", bd=1, justify="left", wraplength=380,
                 padx=8, pady=5, font=(UI_FONT, 9)).pack()

    def hide(self, _event=None):
        if self.box is not None:
            self.box.destroy()
            self.box = None


class Switch(tk.Canvas):
    """An on / off switch for a Tk variable (BooleanVar, or a StringVar holding 1 / 0). command runs after a click."""
    W, H = 38, 20

    def __init__(self, parent, variable, command=None, bg=None):
        bg = PANEL if bg is None else bg              # (live themes) the colour now, not the one when this file loaded
        super().__init__(parent, width=self.W, height=self.H, bg=bg, highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self.variable, self.command, self.enabled = variable, command, True
        self.textual = isinstance(variable, tk.StringVar)
        self.bind("<Button-1>", self.toggle)
        self.bind("<space>", self.toggle)
        self.bind("<Return>", self.toggle)
        self.bind("<FocusIn>", lambda e: self.draw())
        self.bind("<FocusOut>", lambda e: self.draw())
        self._trace = variable.trace_add("write", lambda *a: self.draw())
        self.bind("<Destroy>", self._forget, add="+")
        self.draw()

    def _forget(self, _event=None):
        try:
            self.variable.trace_remove("write", self._trace)
        except (tk.TclError, ValueError):
            pass

    def on(self):
        try:
            return is_on(self.variable.get())
        except tk.TclError:
            return False

    def toggle(self, _event=None):
        if not self.enabled:
            return
        new = not self.on()
        self.variable.set(("1" if new else "0") if self.textual else new)
        if self.command:
            self.command()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.configure(cursor="hand2" if self.enabled else "arrow")
        self.draw()

    def draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        on = self.on()
        edge = (GOLD if on else OFF) if self.enabled else LINE
        fill = (GOLD if on else self.cget("bg")) if self.enabled else PANEL2
        self.create_rectangle(0, 0, self.W - 1, self.H - 1, outline=edge, fill=fill)
        x = self.W - 17 if on else 3
        knob = (BG if on else DIM) if self.enabled else OFF
        self.create_rectangle(x, 3, x + 13, self.H - 4, outline=knob, fill=knob)
        if self.focus_displayof() is self:
            self.create_rectangle(1, 1, self.W - 2, self.H - 2, outline=GOLD_LIT if on else FG, dash=(2, 2))


class Stepper(tk.Frame):
    """A number with minus and plus beside it. The number can also be typed. variable holds the stored value as text;
    scale turns it into what is shown (100 shows 0.15 as 15). The mouse wheel does nothing here on purpose."""

    def __init__(self, parent, variable, lo, hi, step=1.0, integer=False, scale=1.0, unit="", width=5, bg=None, command=None,
                 special=None):
        bg = PANEL if bg is None else bg              # (live themes)
        super().__init__(parent, bg=bg)
        self.variable, self.lo, self.hi, self.step, self.integer, self.scale = variable, lo, hi, step, integer, scale
        self.command, self.special = command, dict(special or {})      # special: stored value -> the word shown for it
        self.shown = tk.StringVar()
        self.minus = self._button("−", -1)
        self.minus.pack(side="left")
        self.entry = tk.Entry(self, textvariable=self.shown, width=width, justify="center", bg=bg, fg=FG, insertbackground=FG,
                              relief="flat", bd=0, highlightthickness=1, highlightbackground=bg, highlightcolor=GOLD,
                              font=(UI_FONT, 10, "bold"), disabledbackground=bg, disabledforeground=DIM)
        self.entry.pack(side="left", padx=2, ipady=2)
        self.plus = self._button("+", 1)
        self.plus.pack(side="left")
        tk.Label(self, text=unit, width=1, anchor="w", bg=bg, fg=DIM, font=(UI_FONT, 10)).pack(side="left", padx=(3, 0))
        self.entry.bind("<Return>", self.typed)
        self.entry.bind("<FocusOut>", self.typed)
        self._trace = variable.trace_add("write", lambda *a: self.show())
        self.bind("<Destroy>", self._forget, add="+")
        self.enabled = True
        self.show()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.entry.configure(state="normal" if self.enabled else "disabled")
        for button in (self.minus, self.plus):
            button.configure(fg=FG if self.enabled else OFF, cursor="hand2" if self.enabled else "arrow")

    def _forget(self, event=None):
        if event is not None and event.widget is not self:
            return
        try:
            self.variable.trace_remove("write", self._trace)
        except (tk.TclError, ValueError):
            pass

    def _button(self, text, direction):
        b = tk.Label(self, text=text, width=1, bg=PANEL2, fg=FG, font=(UI_FONT, 10), cursor="hand2", padx=5, pady=1,
                     highlightthickness=1, highlightbackground=LINE)
        b.bind("<Button-1>", lambda e, d=direction: self.nudge(d))
        b.bind("<Enter>", lambda e: b.configure(bg=LINE))
        b.bind("<Leave>", lambda e: b.configure(bg=PANEL2))
        return b

    def stored(self):
        try:
            value = parse_number(self.variable.get())
        except tk.TclError:
            value = None
        return self.lo if value is None else value

    def show(self):
        if self.focus_displayof() is self.entry:
            return
        try:
            value = self.stored()
            word = next((text for number, text in self.special.items() if abs(number - value) < 1e-6), None)
            self.shown.set(word or number_text(round(value * self.scale, 3), self.integer))
        except tk.TclError:
            pass

    def store(self, value):
        value = max(self.lo, min(self.hi, value))
        self.variable.set(number_text(value, self.integer))
        self.show()
        if self.command:
            self.command()

    def nudge(self, direction):
        if not self.enabled:
            return
        self.winfo_toplevel().focus_set()
        self.store(step_value(self.stored(), self.step, direction, self.lo, self.hi))

    def typed(self, event=None):
        text = self.shown.get().strip().lower()
        value = next((number * self.scale for number, word in self.special.items() if word == text), None)
        if value is None:
            value = parse_number(text)
        if event is not None and getattr(event, "keysym", "") == "Return":
            self.winfo_toplevel().focus_set()
        if value is not None:
            value = value / self.scale
            self.store(round(value) if self.integer else round(value, 3))
        self.after_idle(self.show)


class Choice(tk.Frame):
    """A row of buttons where one is chosen. options: (stored value, shown text) pairs. variable: a StringVar."""

    def __init__(self, parent, variable, options, command=None, bg=None):
        bg = PANEL if bg is None else bg              # (live themes)
        super().__init__(parent, bg=bg)
        self.variable, self.command, self.buttons = variable, command, []
        for value, text in options:
            b = tk.Label(self, text=text, font=(UI_FONT, 9), padx=10, pady=4, cursor="hand2", highlightthickness=1)
            b.pack(side="left", padx=(0, 4))
            b.bind("<Button-1>", lambda e, v=value: self.pick(v))
            self.buttons.append((value, b))
        self._trace = variable.trace_add("write", lambda *a: self.draw())
        self.bind("<Destroy>", self._forget, add="+")
        self.draw()

    def _forget(self, event=None):
        if event is not None and event.widget is not self:
            return
        try:
            self.variable.trace_remove("write", self._trace)
        except (tk.TclError, ValueError):
            pass

    def pick(self, value):
        self.variable.set(value)
        if self.command:
            self.command()

    def draw(self):
        try:
            now = self.variable.get()
        except tk.TclError:
            return
        for value, b in self.buttons:
            on = value == now
            try:
                b.configure(bg=GOLD if on else PANEL, fg=BG if on else FG, highlightbackground=GOLD if on else LINE,
                            font=(UI_FONT, 9, "bold") if on else (UI_FONT, 9))
            except tk.TclError:
                pass


class Card(tk.Frame):
    """A titled box. Rows go into .body. master: a Tk variable for a switch beside the title (the whole feature on / off)."""

    def __init__(self, parent, title, master=None, command=None):
        super().__init__(parent, bg=BORDER)
        inner = tk.Frame(self, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(inner, bg=PANEL)
        head.pack(fill="x", padx=14, pady=(9, 2))
        tk.Label(head, text=title.upper(), bg=PANEL, fg=GOLD, font=(UI_FONT, 9, "bold")).pack(side="left")
        self.switch = None
        if master is not None:
            self.switch = Switch(head, master, command=command)
            self.switch.pack(side="right")
        self.body = tk.Frame(inner, bg=PANEL)
        self.body.pack(fill="both", expand=True, padx=14, pady=(0, 10))

    def row(self, label, control=None, tip=None):
        """One line: the label on the left, the control (made by control(parent)) on the right. Returns the control."""
        line = tk.Frame(self.body, bg=PANEL)
        line.pack(fill="x", pady=2)
        made = None
        if control is not None:         # packed first, so a long label is the thing that gets cut short, never the control
            made = control(line)
            made.pack(side="right")
        text = tk.Label(line, text=label, bg=PANEL, fg=FG, font=(UI_FONT, 10), anchor="w")
        text.pack(side="left")
        if tip:
            Tip(text, tip)
        return made

    def note(self, text, color=None, wrap=300):
        color = DIM if color is None else color       # (live themes)
        label = tk.Label(self.body, text=text, bg=PANEL, fg=color, font=(UI_FONT, 9), anchor="w", justify="left", wraplength=wrap)
        label.pack(fill="x", pady=(0, 2))
        return label


class ChoiceCard(tk.Frame):
    """A box to click: a name, a few words about it, and SELECTED when it is the one in use."""

    def __init__(self, parent, title, text, command, wrap=290):
        super().__init__(parent, bg=BORDER, cursor="hand2")
        self.inner = tk.Frame(self, bg=PANEL)
        self.inner.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(self.inner, bg=PANEL)
        head.pack(fill="x", padx=14, pady=(10, 2))
        self.title = tk.Label(head, text=title, bg=PANEL, fg=FG, font=(UI_FONT, 11, "bold"), anchor="w")
        self.title.pack(side="left")
        self.mark = tk.Label(head, text="", bg=PANEL, fg=GOLD, font=(UI_FONT, 8, "bold"))
        self.mark.pack(side="right")
        self.text = tk.Label(self.inner, text=text, bg=PANEL, fg=DIM, font=(UI_FONT, 9), anchor="nw", justify="left", wraplength=wrap)
        self.text.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self.parts = (self.inner, head, self.title, self.mark, self.text)
        for widget in (self,) + self.parts:
            widget.bind("<Button-1>", lambda e: command())
            widget.configure(cursor="hand2")
        self.selected = None
        self.set_selected(False)

    def set_selected(self, selected):
        if selected == self.selected:
            return
        self.selected = selected
        self.configure(bg=GOLD if selected else BORDER)
        for widget in self.parts:
            widget.configure(bg=PANEL2 if selected else PANEL)
        self.mark.configure(text="SELECTED" if selected else "")


def button(parent, text, command, primary=False, small=False):
    """A flat text button. primary: the one gold button of a group."""
    return tk.Button(parent, text=text, command=command, relief="flat", bd=0, cursor="hand2",
                     bg=GOLD if primary else PANEL2, fg=BG if primary else FG,
                     activebackground=GOLD_LIT if primary else LINE, activeforeground=BG if primary else FG,
                     font=(UI_FONT, 9 if small else 10, "bold" if primary else "normal"), padx=10 if small else 14, pady=3 if small else 5)


def link(parent, text, command, bg=None, size=9):
    """Underlined gold text that runs command when clicked."""
    bg = BG if bg is None else bg                     # (live themes)
    label = tk.Label(parent, text=text, bg=bg, fg=GOLD, cursor="hand2", font=(UI_FONT, size, "underline"))
    label.bind("<Button-1>", lambda e: command())
    return label


def chip(parent, text, bg=None):
    """A small framed note, such as 'Applies at your next PLAY'."""
    bg = BG if bg is None else bg                     # (live themes)
    frame = tk.Frame(parent, bg=GOLD_DIM)
    tk.Label(frame, text=text, bg=bg, fg=GOLD, font=(UI_FONT, 8), padx=8, pady=3).pack(padx=1, pady=1)
    return frame


_HEAD = None


def head_font(widget, size=20):
    """The serif for page titles: the first of these this PC has (Windows has Georgia; Linux usually DejaVu Serif)."""
    global _HEAD
    if _HEAD is None:
        try:
            from tkinter import font as tkfont
            have = set(tkfont.families(widget))
        except tk.TclError:
            have = set()
        _HEAD = next((name for name in ("Caladea", "Georgia", "Cambria", "DejaVu Serif", "Noto Serif", "Liberation Serif")
                      if name in have), HEAD_FONT[0])
    return (_HEAD, size, "bold")


def page_header(parent, title, subtitle, note="Applies at your next PLAY"):
    """The top line of a page: its name, a few words about it, and a note on the right."""
    head = tk.Frame(parent, bg=BG)
    tk.Label(head, text=title, bg=BG, fg=PARCH, font=head_font(parent)).pack(side="left", anchor="s")
    if subtitle:
        tk.Label(head, text=subtitle, bg=BG, fg=DIM, font=(UI_FONT, 10)).pack(side="left", anchor="s", padx=(14, 0), pady=(0, 5))
    if note:
        chip(head, note).pack(side="right", anchor="s", pady=(0, 4))
    return head


class ScrollPage(tk.Frame):
    """A page whose content (.body) scrolls only when it is taller than the window; the bar hides itself otherwise."""

    def __init__(self, parent, pad=(24, 16)):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._set_bar)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=BG)
        self.window = self.canvas.create_window((pad[0], pad[1]), window=self.body, anchor="nw")
        self.pad, self.bar_shown = pad, False
        self.body.bind("<Configure>", self._sized)
        self.canvas.bind("<Configure>", self._sized)
        # the wheel scrolls the page from anywhere on it, when there is something to scroll; it never changes a setting
        for wheel in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(wheel, self._wheel, add="+")

    def _sized(self, _event=None):
        width = max(200, self.canvas.winfo_width() - 2 * self.pad[0])
        self.canvas.itemconfigure(self.window, width=width)
        self.canvas.configure(scrollregion=(0, 0, width + 2 * self.pad[0], self.body.winfo_reqheight() + 2 * self.pad[1]))

    def _set_bar(self, first, last):
        needed = float(first) > 0.0 or float(last) < 1.0
        if needed != self.bar_shown:
            self.bar_shown = needed
            if needed:
                self.bar.pack(side="right", fill="y")
            else:
                self.bar.pack_forget()
        self.bar.set(first, last)

    def _wheel(self, event):
        try:
            if not self.bar_shown or not self.winfo_ismapped():
                return
            x, y = self.winfo_pointerxy()
            left, top = self.winfo_rootx(), self.winfo_rooty()
            if not (left <= x < left + self.winfo_width() and top <= y < top + self.winfo_height()):
                return
            step = -1 if (getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4) else 1
            self.canvas.yview_scroll(step * 2, "units")
        except tk.TclError:
            pass                        # the page is gone


class _WaveLoader(tk.Canvas):
    """Fallback (no Pillow or no assets/ui/loader_crystals.png): a row of small diamonds that light up in a slow golden wave,
    with a brighter glint running through it. Same start(ms) / stop() as the ttk progress bar it replaces."""

    def __init__(self, parent, bg=None, height=22, count=15, **kw):
        bg = BG if bg is None else bg                 # (live themes)
        super().__init__(parent, bg=bg, height=height, highlightthickness=0, bd=0, **kw)
        self.count, self.phase, self.job, self.items = count, 0.0, None, []
        self.bind("<Configure>", lambda e: self._layout())

    @staticmethod
    def _mix(a, b, t):
        a, b = a.lstrip("#"), b.lstrip("#")
        rgb = [int(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (0, 2, 4)]
        return "#%02x%02x%02x" % tuple(rgb)

    def _layout(self):
        self.delete("all")
        width, height = max(self.winfo_width(), 60), int(self.cget("height"))
        step = width / self.count
        r = min(step * 0.32, height * 0.42)
        mid = height / 2
        self.items = []
        for i in range(self.count):
            x = step * (i + 0.5)
            shape = self.create_polygon(x, mid - r, x + r * 0.62, mid, x, mid + r, x - r * 0.62, mid,
                                        fill=GOLD_DIM, outline=BORDER, width=1)
            shine = self.create_line(x - r * 0.25, mid - r * 0.35, x, mid - r * 0.75, fill=BG, width=1)
            self.items.append((shape, shine))
        self._paint()

    def _paint(self):
        import math
        for i, (shape, shine) in enumerate(self.items):
            wave = (math.sin(self.phase - i * 0.55) + 1) / 2            # 0..1, a slow wave down the row
            glint = max(0.0, math.cos(self.phase * 0.5 - i * 0.42)) ** 12  # a narrow bright run now and then
            fill = self._mix(GOLD_DIM, GOLD, wave)
            if glint > 0.05:
                fill = self._mix(fill, PARCH, min(1.0, glint))
            self.itemconfigure(shape, fill=fill, outline=self._mix(BORDER, GOLD_LIT, wave * 0.7))
            self.itemconfigure(shine, fill=self._mix(fill, PARCH, 0.6 + 0.4 * glint))

    def _tick(self, ms):
        if getattr(self, "ready", False):
            if not getattr(self, "_painted_ready", False):
                for shape, shine in self.items:
                    self.itemconfigure(shape, fill="#46dc6e", outline="#9ff0b4")
                    self.itemconfigure(shine, fill="#d8ffe4")
                self._painted_ready = True
            self.job = self.after(1000 if game_idle_ui(self) else ms, self._tick, ms)
            return
        if game_idle_ui(self):
            self.job = self.after(1000, self._tick, ms)
            return
        self.phase += 0.18
        self._paint()
        self.job = self.after(ms, self._tick, ms)

    def success(self):
        self.ready = True

    def start(self, ms=40):
        if self.job is None:
            self._painted_ready = False
            if not self.items:
                self._layout()
            self._tick(max(30, int(ms) * 3))

    def stop(self):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None
        self.phase = 0.0
        self.ready = False
        self._painted_ready = False
        if self.items:
            for shape, shine in self.items:
                self.itemconfigure(shape, fill=GOLD_DIM, outline=BORDER)
                self.itemconfigure(shine, fill=BG)


class WorldCrystal(tk.Canvas):
    """The Play row's progress. The light rises with the reading, even if the scene beside it loops."""

    def __init__(self, parent):
        super().__init__(parent, width=286, height=96, bg=BG, bd=0, highlightthickness=0)
        self.job, self.readout, self.phase = None, None, 0
        self.bind("<Map>", lambda _: self._animate())
        self.bind("<Unmap>", lambda _: self._cancel())
        self.bind("<Configure>", lambda _: self._draw())
        self.tip = Tip(self, self._hint)

    def _hint(self):
        if not self.readout:
            return ""
        label, number = self.readout
        if number == 100:
            return label + "  •  100%"
        if label in ("Loading world", "Starting game"):
            return "Estimated from startup steps and the last launch on this PC."
        if label == "Retail sync":
            return "Checking the retail folders, then copying changed files."
        return "Checking, downloading and installing files. Finishes after the last step succeeds."

    def _cancel(self):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        self.tip.hide()

    def show(self, reading, before):
        if reading == self.readout:
            return
        self.readout = reading
        if not reading:
            self._cancel()
            self.pack_forget()
            return
        if reading[1] == 100:
            self._cancel()
        if not self.winfo_manager():
            self.pack(side="right", before=before)
        self._draw()
        self._animate()

    def _animate(self):
        if self.job or not self.readout or self.readout[1] == 100 or not self.winfo_ismapped():
            return
        self.job = self.after(90, self._step)

    def _step(self):
        self.job = None
        if game_idle_ui(self):
            self.job = self.after(1000, self._step)
            return
        if self.winfo_ismapped() and self.readout:
            self.phase = (self.phase + 1) % 48
            self._draw()
            self._animate()

    def _draw(self):
        if not self.readout or self.winfo_width() < 10:
            return
        label, number = self.readout
        self.delete("all")
        end = self.winfo_width() - 12
        start = 98 if end >= 240 else 88
        full = number == 100
        angle = 0 if full else math.tau * self.phase / 48
        light = "#87ffdf" if full else "#83eaff"
        try:
            from PIL import ImageTk
            self.gem = ImageTk.PhotoImage(self._jewel(number, angle), master=self)
            self.create_image(start - 50, 48, image=self.gem)
        except (ImportError, OSError, AttributeError):
            # Minimal installs keep the value, track and crystal without Pillow.
            x = start - 48
            self.create_polygon(x, 10, x + 18, 40, x, 86, x - 18, 40, fill=PANEL2, outline=GOLD)
            self.create_polygon(x, 10, x + 18, 40, x, 86, fill=light)

        # Pixel sizes keep the type in the same proportions as the launcher's painted buttons.
        title = self.create_text(start, 22, text=label.upper(), anchor="w", fill=GOLD,
                                 font=(UI_FONT, -13, "bold"))
        if self.bbox(title)[2] > end:
            self.itemconfigure(title, font=(UI_FONT, -11, "bold"))
        if self.bbox(title)[2] > end:
            self.itemconfigure(title, text=label.split()[-1].upper())
        self.create_text(start, 48, text=f"{number}%", anchor="w", fill=FG, font=("Georgia", -31, "bold"))
        # A thin double bezel, with a travelling star at the actual leading edge.
        x, y = start + 3, 76
        edge = round(x + (end - x) * number / 100)
        self.create_polygon(x - 6, y, x, y - 5, end, y - 5, end + 6, y, end, y + 5, x, y + 5,
                            fill="#09172f", outline=GOLD_DIM)
        self.create_line(x, y - 5, end, y - 5, fill=GOLD)
        self.create_line(x, y, edge, y, width=6, fill="#159d87" if full else "#266dda")
        self.create_line(x, y - 1, edge, y - 1, width=3, fill=light)
        self.create_line(x, y - 2, edge, y - 2, fill="#edffff")
        for i in range(1, 5):
            tick = round(x + (end - x) * i / 5)
            self.create_line(tick, y + 5, tick, y + 7, fill=GOLD)
        self.create_polygon(end, y - 4, end + 4, y, end, y + 4, end - 4, y, fill=GOLD_LIT)
        h = 7 + round(2 * math.sin(2 * angle))
        self.create_polygon(edge - 5, y, edge - 1, y - 1, edge, y - h, edge + 1, y - 1,
                            edge + 5, y, edge + 1, y + 1, edge, y + h, edge - 1, y + 1, fill="white")

    @staticmethod
    def _jewel(number, angle):
        """A cut crystal inside a brass astrolabe. Draw at 3x to smooth the facets and fine rings."""
        from PIL import Image, ImageDraw
        scale = 3
        image = Image.new("RGB", (96 * scale, 96 * scale), BG)
        pen = ImageDraw.Draw(image)
        full = number == 100
        ink = "#39e3be" if full else "#3287f8"
        mix = _WaveLoader._mix
        pulse = 0.5 + 0.5 * math.sin(angle * 2)

        def points(*coords):
            return [round(scale * p) for p in coords]

        def star(x, y, size, colour):
            s = size / 4
            pen.polygon(points(x - size, y, x - s, y - s, x, y - size * 1.45, x + s, y - s,
                               x + size, y, x + s, y + s, x, y + size * 1.45, x - s, y + s), colour)

        for r in range(47, 0, -1):
            shade = mix(BG, ink, (1 - r / 47) ** 2 * (0.74 + pulse * 0.24))
            pen.ellipse(points(48 - r, 48 - r, 48 + r, 48 + r), fill=shade)
        for r, colour in ((34, GOLD_DIM), (30, mix(BG, GOLD, 0.4))):
            for a in (16, 108, 196, 288):
                pen.arc(points(48 - r, 48 - r, 48 + r, 48 + r), a, a + 56, colour, 2)
        for i in range(16):
            t = math.tau * i / 16
            dx, dy = math.cos(t), math.sin(t)
            r = 38 if i % 4 else 43
            pen.line(points(48 + dx * 33, 48 + dy * 33, 48 + dx * r, 48 + dy * r), GOLD, 2)
        for side in (-1, 1):
            star(48 + side * 34, 48, 4, GOLD_LIT)
            # Flanking splinters sit behind the main stone.
            pen.polygon(points(48 + side * 11, 65, 48 + side * 28, 39, 48 + side * 24, 58),
                        mix(ink, BG, 0.4), outline=ink)
            pen.polygon(points(48 + side * 11, 65, 48 + side * 28, 39, 48 + side * 20, 54), "#99e5ff")
        lift = 2 * math.sin(angle)
        a, b, c, d, e, f = (49, 6), (68, 34), (64, 57), (46, 88), (29, 58), (28, 35)
        g, h, j, k = (43, 28), (57, 37), (50, 63), (39, 52)
        facets = [(a, f, g), (a, g, h), (a, h, b), (f, k, g), (g, k, h), (h, k, j),
                  (h, j, c), (b, h, c), (f, e, k), (e, d, k), (k, d, j), (c, j, d)]
        colours = ("#6ce5ff", "#f3ffff", "#8fbaff", "#179edc", "#4fe6ff", "#defdff",
                   "#439aff", "#354cd1", "#216bda", "#80ccff", "#3ce6ff", "#4081ff")
        if full:
            colours = ("#81ffe2", "#ffffff", "#a1fdea", "#18bca5", "#54f6dc", "#f4ffff",
                       "#3eefbd", "#1e99a1", "#15899e", "#76f6da", "#8ffff0", "#41ceb6")
        bright = image.copy()
        face = ImageDraw.Draw(bright)
        for triangle, colour in zip(facets, colours):
            vertices = points(*(p for x, y in triangle for p in (x, y + lift)))
            pen.polygon(vertices, mix("#0a1c47", colour, 0.32), outline="#6486bd")
            face.polygon(vertices, colour, outline=mix(colour, "#faffff", 0.45))
        level = round((88 + lift - 82 * number / 100) * scale)
        image.paste(bright.crop((0, level, image.width, image.height)), (0, level))
        pen.line(points(*(p for x, y in (e, f, a, b, c, d, e) for p in (x, y + lift))), "#c2f7ff", 3)
        star(43, 28 + lift, 3 + pulse * 3, "white")
        for i, x in enumerate((18, 71, 33, 76, 60, 22)):
            t = (angle / math.tau + i * 0.37) % 1
            star(x + math.sin(angle + i) * 3, 84 - 72 * t, 0.5 + 2 * math.sin(math.pi * t),
                 mix(BG, "#c2fdff", math.sin(math.pi * t)))
        return image.resize((96, 96), Image.LANCZOS)


class Journey:
    """The Home route. Startup selects the view. The clock only animates the ride within it.

    See art-src/scripts/journey_art.py for the atlas layout. Valkurm can
    replace the shared courier with its own runner and one-shot finale.
    """
    SIZE = (450, 150)

    def __init__(self, folder, key):
        from pathlib import Path
        from PIL import Image
        root = Path(folder) / "journey"

        def sheet(name, size, directory=root):
            with Image.open(directory / (name + ".png")) as image:
                if image.size != size:
                    raise ValueError("Unexpected journey sheet size")
                return image.convert("RGBA")

        atlas = sheet(Path(key).name, (896, 702))
        self.bomber = None
        if key == "valkurm":
            try:
                self.bomber = sheet("valkurm-bomber", (1800, 1050), root.parent)
            except (OSError, ValueError):
                pass  # Older installs still have the shared courier.
        if self.bomber is not None:
            self.poses = [self.bomber.crop((x, 0, x+150, 150)) for x in range(0, 1200, 150)]
        else:
            courier = sheet("courier", (512, 480))
            self.poses = [courier.crop((x, y, x+128, y+120)) for y in range(0, 480, 120)
                          for x in range(0, 512, 128)][:13]
        self.sky = atlas.crop((0, 0, 896, 504)).convert("RGB")
        self.ground = atlas.crop((0, 504, 896, 552))
        self.border = atlas.crop((0, 552, 450, 702))
        self.names = [atlas.crop((450, y, 670, y+30)) for y in range(552, 702, 30)]
        self.gates = [atlas.crop((x, 552, x+100, 676)) for x in (670, 770)]
        self.mote = atlas.crop((670, 680, 683, 693))
        self.glint = atlas.crop((690, 680, 703, 693))
        self.winter = key == "starlight"
        self.view = None

    @staticmethod
    def stage(percent):
        """Four legs and an arrival. 99% must never show an open gate."""
        return min(4, max(0, int(percent) // 25))

    def render(self, percent, tick):
        from PIL import Image, ImageDraw
        stage = self.stage(percent)
        arrived = stage == 4
        if arrived and self.bomber is not None:
            tick = max(0, min(tick, 23))
        zone = min(3, stage)
        distance = min(24, max(0, percent - 25 * zone)) / 24
        # Ease the distant panorama into place as progress advances in whole
        # percentages. A long wait can never carry it into the next zone.
        # End Valkurm over open water so the fuse and orange burst stay clear
        # of the dark headland on the right of the sunset photograph.
        target = (303 if zone == 3 and self.bomber is not None else 446) * distance
        if not self.view or self.view[0] != zone or tick == 0 or arrived:
            offset = target
        else:
            previous = self.view[1]
            offset = previous + (target - previous) * .15
        self.view = (zone, offset)
        x, y = round(offset), 126 * zone
        image = Image.new("RGB", self.SIZE)
        image.paste(self.sky.crop((x, y, x+450, y+126)))
        pen = ImageDraw.Draw(image, "RGBA")

        def stamp(sprite, left, top):
            image.paste(sprite, (left, top), sprite)

        for i in range(24 if self.winter else 8):
            u = (107*i - (i%3+1)*tick//2) % 480 - 15
            v = (i*47 + (i%2+1)*tick//2) % 144 - 12
            if self.winter and i%4:
                pen.rectangle((u, v, u+1, v+1), (248, 252, 255, 195))
            else:
                stamp(self.mote, u, v)

        # Road speed matches the planted feet. At the gate the camera stops.
        road = 0 if arrived else (tick * 12) % self.ground.width
        stamp(self.ground, -road, 102)
        if road + 450 > self.ground.width:
            stamp(self.ground, self.ground.width-road, 102)
        if self.bomber is not None and arrived:
            # Same 24 ticks as the courier arrival. A long 99% wait never enters here.
            row, col = divmod(tick, 4)
            left, top = 450 * col, 150 * (row + 1)
            stamp(self.bomber.crop((left, top, left+450, top+150)), 0, 0)
            stamp(self.names[stage], 9, 8)
            stamp(self.border, 0, 0)
            return image
        if zone == 3 and self.bomber is None:
            stamp(self.gates[int(arrived)], 345 + min(125, 446-x), 5)
        rider = 146 + round(1.25 * min(percent, 99))
        if self.bomber is not None:
            rider = 171 + min(percent, 99)  # keep the ears clear of the longest caption
        if arrived:
            rider += min(30, tick * 5)
        pen.ellipse((rider-35, 127, rider+32, 136), (21, 9, 44, 90))
        pen.ellipse((rider-26, 129, rider+23, 134), (19, 6, 37, 110))
        if not arrived:
            for i in range(5):
                age = (tick + i*3) % 15
                left, top = rider - 29 - 5*age, 131 - (age*i % 17)
                pen.rectangle((left, top, left+4, top+2), (255, 239, 204, 205 - 12*age))
        if self.bomber is not None:
            stamp(self.poses[tick % len(self.poses)], rider-75, 0)
        else:
            stamp(self.poses[12 if arrived and tick >= 6 else tick % 12], rider-64, 14)
        if arrived:
            for i in range(12):
                angle = i * math.pi / 6
                radius = min(1, tick / 16) * (46 + 13 * (i%2))
                stamp(self.glint, 388 + round(math.cos(angle)*radius),
                      69 + round(math.sin(angle)*radius) - min(5, tick//4))
        stamp(self.names[stage], 9, 8)
        stamp(self.border, 0, 0)
        return image


class SceneLoader(tk.Label):
    """One clock for the journey or a theme's legacy GIF. Only a confirmed start shows the arrival."""

    BOX = (600, 150)                    # the most it is drawn: as large as fits in this, never larger than made
    FRAME_MS, ARRIVAL_END = 60, 23

    @classmethod
    def load(cls, parent):
        """Try the journey, then the matching theme GIF. None keeps the crystal fallback."""
        try:
            import json
            import os
            from PIL import Image, ImageTk
            here = os.path.join(core.KIT_DIR, "assets", "loading")
            key = "default"
            try:
                import launcher_theme
                key = launcher_theme.worn() or "default"
            except Exception:
                pass
            try:
                return Journey(here, key)
            except (OSError, ValueError, KeyError):
                pass
            with open(os.path.join(here, "loading.json"), encoding="utf-8-sig") as handle:
                table = json.load(handle).get("themes", {})
            entry = table.get(key) or table.get(key.split("_")[0] + "_*")
            if not isinstance(entry, dict):
                return None
            picture = Image.open(os.path.join(here, os.path.basename(str(entry["file"]))))
            scale = min(cls.BOX[0] / picture.width, cls.BOX[1] / picture.height, 1.0)
            size = (max(1, round(picture.width * scale)), max(1, round(picture.height * scale)))
            frames = []
            for index in range(getattr(picture, "n_frames", 1)):
                picture.seek(index)
                frame = picture.convert("RGBA")
                if frame.size != size:
                    frame = frame.resize(size, Image.LANCZOS)
                ms = max(150, min(1200, int(picture.info.get("duration") or 300)))
                frames.append((ImageTk.PhotoImage(frame, master=parent), ms))
            finished = int(entry.get("finished", len(frames) - 1))
            if len(frames) < 2 or not 0 < finished < len(frames):
                return None
            return frames, finished
        except Exception:
            return None

    def __init__(self, parent, scene, bg=None, **_kw):
        bg = BG if bg is None else bg                 # (live themes)
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0, anchor="w")
        self.journey = None if isinstance(scene, tuple) else scene
        if self.journey is None:
            self.frames, self.finished = scene
            self.originals = self.frames
            self.natural_width = self.frames[0][0].width()
        else:
            self.natural_width = self.journey.SIZE[0]
        self.display_width = self.natural_width
        self.active, self.done, self.job = False, False, None
        self.percent, self.photo = 1, None
        self._show(0)
        self.bind("<Map>", lambda _: self._schedule())
        self.bind("<Unmap>", lambda _: self._cancel())
        self.bind("<Destroy>", lambda _: self._cancel())

    def set_progress(self, number):
        if self.journey is None or not self.active or self.done or number == self.percent:
            return
        if number == 100:
            self.success()
        else:
            self.percent = number
            if self.winfo_ismapped():
                self._show(self.index)

    def fit(self, room):
        """Keep the entire themed picture visible beside the meter in a narrow window."""
        from PIL import Image, ImageTk
        width = min(self.natural_width, max(80, room))
        if self.display_width == width:
            return
        self.display_width = width
        if self.journey is None:
            self.frames = self.originals
            if width < self.natural_width:
                first = self.originals[0][0]
                size = (width, round(first.height() * width / first.width()))
                self.frames = [(ImageTk.PhotoImage(ImageTk.getimage(pic).resize(size, Image.LANCZOS), master=self), ms)
                               for pic, ms in self.originals]
        self._show(self.index)

    def _show(self, index):
        self.index = index
        if self.journey is None:
            self.photo = self.frames[index][0]
        else:
            from PIL import Image, ImageTk
            frame = self.journey.render(self.percent, index)
            width = self.display_width
            if width != frame.width:
                frame = frame.resize((width, round(frame.height * width / frame.width)), Image.BILINEAR)
            if self.photo is not None and self.photo.width() == width:
                self.photo.paste(frame)
                return
            self.photo = ImageTk.PhotoImage(frame, master=self)
        self.configure(image=self.photo)

    def _cancel(self):
        if self.job is not None:
            try:
                self.after_cancel(self.job)
            except Exception:
                pass
        self.job = None

    def _schedule(self):
        if not self.active or self.job is not None or not self.winfo_ismapped():
            return
        if game_idle_ui(self):
            self.job = self.after(1000, self._schedule)
            return
        if self.journey is not None:
            if self.done and self.index >= self.ARRIVAL_END:
                return
            delay = self.FRAME_MS
        else:
            if self.done and self.finished == len(self.frames) - 1:
                return
            delay = self.frames[self.index][1]
        self.job = self.after(delay, self._tick)

    def _tick(self):
        self.job = None
        if self.journey is not None:
            nxt = self.index + 1
        elif self.done:
            nxt = self.index + 1 if self.index + 1 < len(self.frames) else self.finished
        else:
            nxt = (self.index + 1) % self.finished
        self._show(nxt)
        self._schedule()

    def start(self, ms=40):
        if self.active and not self.done:
            return
        self._cancel()
        self.active, self.done, self.percent = True, False, 1
        self._show(0)
        self._schedule()

    def success(self):
        if not self.done:
            self._cancel()
            self.active, self.done, self.percent = True, True, 100
            self._show(0 if self.journey is not None else self.finished)
            self._schedule()

    def stop(self):
        self._cancel()
        self.active, self.done, self.percent = False, False, 1
        self._show(0)


class CrystalLoader(tk.Canvas):
    """The loading animation while the world starts: the eight elemental crystals (fire, ice, wind, earth, lightning,
    water, light, dark) glow up one after another in a slow wave, bob a little, and now and then catch a glint.
    The crystals are drawn ahead of time (dev/launcher-tests/make_loader_crystals.py -> assets/ui/loader_crystals.png:
    8 rows, 10 glow levels, then the same 10 with a glint), so this only swaps pictures. start(ms) / stop() as before;
    without Pillow or the picture it falls back to the plain diamond wave."""

    CELL = (32, 50)
    LEVELS = 10

    def __new__(cls, parent, bg=None, **kw):
        bg = BG if bg is None else bg                 # (live themes)
        scene = SceneLoader.load(parent)            # (2026-12-04) the worn theme's own loading animation, when it has one
        if scene is not None:
            return SceneLoader(parent, scene, bg=bg)
        frames = cls._load_frames(parent)
        if frames is None:
            return _WaveLoader(parent, bg=bg, **{k: v for k, v in kw.items() if k in ("width", "height", "count")})
        self = super().__new__(cls)
        self._frames = frames
        return self

    @classmethod
    def _load_frames(cls, parent):
        try:
            import os
            from PIL import Image, ImageTk
            here = os.path.dirname(os.path.abspath(__file__))
            path = os.path.join(here, "assets", "ui", "loader_crystals.png")
            # (2026-11-27, the user) each theme's own crystals: assets\\press\\<key>-ui\\loader_crystals.png, drawn on its BG
            # (art-src\\scripts\\theme_loader_crystals.py); the usual sheet when the worn look has none
            try:
                import launcher_theme
                look = getattr(launcher_theme, "LOOK", None)
                art = look.get("art") if isinstance(look, dict) else None
                own = launcher_theme.swapped(path, art) if isinstance(art, dict) else None
                if own:
                    path = own
            except Exception:
                pass
            sheet = Image.open(path).convert("RGB")
            cw, ch = cls.CELL
            rows = sheet.height // ch
            frames = []
            for r in range(rows):
                row = []
                for c in range(cls.LEVELS * 2):
                    row.append(ImageTk.PhotoImage(sheet.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)), master=parent))
                frames.append(row)
            return frames
        except Exception:
            return None

    def __init__(self, parent, bg=None, width=380, height=None, **_kw):
        bg = BG if bg is None else bg                 # (live themes)
        cw, ch = self.CELL
        super().__init__(parent, bg=bg, width=width, height=height or ch + 4, highlightthickness=0, bd=0)
        self.phase, self.job, self.items = 0.0, None, []
        # the sheet's 9th row is green: success() turns the crystals green one by one once the game has started
        self.count = min(8, len(self._frames))
        self.green = self._frames[8] if len(self._frames) > 8 else None
        self.ready_at = None
        self.bind("<Configure>", lambda e: self._layout())

    def _layout(self):
        self.delete("all")
        count = self.count
        width = max(self.winfo_width(), int(self.cget("width")))
        step = width / count
        self.items = [self.create_image(step * (i + 0.5), int(self.cget("height")) / 2, image=self._frames[i][0]) for i in range(count)]
        self.base_y = int(self.cget("height")) / 2
        self._paint()

    def _paint(self):
        import math
        for i, item in enumerate(self.items):
            if self.ready_at is not None and self.green is not None:
                since = self.phase - self.ready_at - i * 0.55        # each crystal turns a moment after the one before it
                if since >= 0:
                    pulse = (math.sin(self.phase * 0.6 - i * 0.5) + 1) / 2
                    level = 6 + int(round(pulse * (self.LEVELS - 7)))    # a calm bright green, gently breathing
                    flash = since < 0.6                                   # the glint as it turns
                    self.itemconfigure(item, image=self.green[level + (self.LEVELS if flash else 0)])
                    self.coords(item, self.coords(item)[0], self.base_y)
                    continue
            wave = (math.sin(self.phase - i * 0.7) + 1) / 2
            glint = max(0.0, math.cos(self.phase * 0.5 - i * 0.6)) ** 14
            level = min(self.LEVELS - 1, int(round(wave * (self.LEVELS - 1))))
            frame = self._frames[i][level + (self.LEVELS if glint > 0.45 else 0)]
            self.itemconfigure(item, image=frame)
            x = self.coords(item)[0]
            self.coords(item, x, self.base_y - round(math.sin(self.phase - i * 0.7) * 2) if self.job else self.base_y)

    def _tick(self, ms):
        if game_idle_ui(self):
            if not getattr(self, "_painted_idle", False):
                if self.ready_at is not None and self.green is not None:
                    for item in self.items:
                        self.itemconfigure(item, image=self.green[self.LEVELS - 1])
                        self.coords(item, self.coords(item)[0], self.base_y)
                self._painted_idle = True
            self.job = self.after(1000, self._tick, ms)
            return
        self._painted_idle = False
        self.phase += 0.16
        self._paint()
        self.job = self.after(ms, self._tick, ms)

    def success(self):
        """The game has started: the crystals turn green, left to right, and stay green until stop()."""
        if self.ready_at is None:
            if self.job is None:
                self.start()
            self.ready_at = self.phase

    def start(self, ms=40):
        if self.job is None:
            self.ready_at = None
            self._painted_idle = False
            if not self.items:
                self._layout()
            self.job = True
            self._tick(max(40, int(ms) * 4))

    def stop(self):
        if self.job is not None and self.job is not True:
            self.after_cancel(self.job)
        self.job = None
        self.phase = 0.0
        self.ready_at = None
        self._painted_idle = False
        if self.items:
            for i, item in enumerate(self.items):
                self.itemconfigure(item, image=self._frames[i][0])
                self.coords(item, self.coords(item)[0], self.base_y)
