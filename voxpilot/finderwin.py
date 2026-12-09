"""Station finder page, styled like Elite's own panels.

Type what you need (or ask your crew: "navigator, find the nearest station with a 4A FSD"),
pick a result and plot a course to it in the galaxy map.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import finder
from .crewboard import ED, mix
from .theme import UF

EXAMPLES = ["4A gimballed multi-cannon", "5A frame shift drive", "raw material trader", "interstellar factors",
            "where can I buy a Python", "where can I sell tritium", "guardian tech broker", "where can I buy a Taipan",
            "large pad selling low temperature diamonds within 50 ly"]


class Autofill:
    """Suggestions under the search box while you type. Up/Down to pick, Enter or Tab or a click to take one,
    Escape to close. Enter with nothing picked searches as normal."""

    def __init__(self, panel, entry, var, on_enter, font):
        self.panel, self.entry, self.var, self.on_enter = panel, entry, var, on_enter
        self.items: list = []
        self.index = -1
        self._last = None
        self._muted = False
        self.box = tk.Listbox(panel, bg=ED["panel"], fg=ED["bright"], font=font(12), relief="flat", bd=0,
                              highlightthickness=1, highlightbackground=ED["orange"], highlightcolor=ED["orange"],
                              selectbackground=ED["orange"], selectforeground=ED["bg"], activestyle="none",
                              exportselection=False, takefocus=0)
        self.box.bind("<ButtonRelease-1>", self._click)
        self.box.bind("<Motion>", self._hover)
        entry.bind("<KeyRelease>", self._typed, add="+")
        entry.bind("<Down>", lambda e: self._move(1))
        entry.bind("<Up>", lambda e: self._move(-1))
        entry.bind("<Return>", self._enter)
        entry.bind("<Tab>", self._tab)
        entry.bind("<Escape>", lambda e: self.hide())
        entry.bind("<FocusOut>", lambda e: entry.after(180, self._focus_gone), add="+")
        self.visible = False

    def _typed(self, e):
        if e.keysym in ("Up", "Down", "Return", "KP_Enter", "Tab", "Escape", "Shift_L", "Shift_R",
                        "Control_L", "Control_R", "Alt_L", "Alt_R"):
            return
        self.refresh()

    def refresh(self):
        text = self.var.get()
        if text == self._last and self.visible:
            return
        self._last = text
        self.items = finder.suggestions(text) if text.strip() else []
        # don't offer exactly what's already typed
        if len(self.items) == 1 and self.items[0].text.lower() == text.strip().lower():
            self.items = []
        if not self.items:
            self.hide()
            return
        self.box.delete(0, "end")
        width = max(len(s.label) for s in self.items)
        for s in self.items:
            self.box.insert("end", f"  {s.label.ljust(width)}    {s.hint}")
        self.index = -1
        self.box.configure(height=len(self.items))
        self.box.place(in_=self.entry, x=0, rely=1.0, y=2, relwidth=1.0)
        self.box.lift()
        self.visible = True

    def hide(self):
        if self.visible:
            self.box.place_forget()
        self.visible = False
        self.index = -1

    def _select(self, i):
        self.box.selection_clear(0, "end")
        self.index = i
        if 0 <= i < len(self.items):
            self.box.selection_set(i)
            self.box.see(i)

    def _move(self, step):
        if not self.visible:
            self.refresh()
            return "break"
        n = len(self.items)
        i = self.index + step
        self._select(-1 if i < 0 else min(i, n - 1))
        return "break"

    def take(self, i):
        if not (0 <= i < len(self.items)):
            return
        text = self.items[i].text + " "
        self.var.set(text)
        self._last = text
        self.entry.icursor("end")
        self.entry.xview_moveto(1.0)
        self.hide()
        self.entry.focus_set()

    def _enter(self, e=None):
        if self.visible and self.index >= 0:
            self.take(self.index)
        else:
            self.hide()
            self.on_enter()
        return "break"

    def _tab(self, e=None):
        if self.visible and self.items:
            self.take(self.index if self.index >= 0 else 0)
            return "break"
        return None

    def _click(self, e):
        self.take(self.box.nearest(e.y))

    def _hover(self, e):
        self._select(self.box.nearest(e.y))

    def _focus_gone(self):
        try:
            if self.panel.focus_get() is not self.entry:
                self.hide()
        except (KeyError, tk.TclError):
            self.hide()


class FinderPanel(tk.Frame):
    COLS = (("#", 34, "e"), ("station", 210, "w"), ("system", 170, "w"), ("ly", 70, "e"), ("ls", 80, "e"),
            ("pad", 44, "center"), ("has", 230, "w"), ("updated", 96, "w"))

    def __init__(self, master, ctl):
        super().__init__(master, bg=ED["bg"])
        self.ctl = ctl
        self.result = None
        self.f = UF
        self._style()

        # title bar
        top = tk.Frame(self, bg=ED["bg"])
        top.pack(fill="x", padx=16, pady=(14, 4))
        tk.Label(top, text="STATION FINDER", bg=ED["bg"], fg=ED["orange"], font=self.f(18, True)).pack(side="left")
        from .helpwin import help_button
        help_button(top, "finder").pack(side="left", padx=14)
        self.where_lbl = tk.Label(top, text="", bg=ED["bg"], fg=ED["mid"], font=self.f(11))
        self.where_lbl.pack(side="right")
        tk.Frame(self, bg=ED["orange"], height=2).pack(fill="x", padx=16)

        # search row
        row = tk.Frame(self, bg=ED["bg"])
        row.pack(fill="x", padx=16, pady=(12, 4))
        self.q = tk.StringVar()
        self.entry = tk.Entry(row, textvariable=self.q, bg=ED["panel"], fg=ED["bright"], insertbackground=ED["orange"],
                              relief="flat", font=self.f(14), highlightthickness=1,
                              highlightbackground=ED["dim"], highlightcolor=ED["orange"])
        self.entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.btn = self._button(row, "SEARCH", self.search, primary=True)
        self.btn.pack(side="left", padx=(8, 0))
        self.auto = Autofill(self, self.entry, self.q, self.search, self.f)
        self.hint = tk.Label(self, text="Try: " + "  ·  ".join(EXAMPLES[:4]), bg=ED["bg"], fg=ED["dim"],
                             font=self.f(10), anchor="w", justify="left")
        self.hint.pack(fill="x", padx=16)
        self.understood = tk.Label(self, text="", bg=ED["bg"], fg=ED["bright"], font=self.f(11), anchor="w",
                                   justify="left", wraplength=940)
        self.understood.pack(fill="x", padx=16, pady=(6, 4))

        # results
        mid = tk.Frame(self, bg=ED["bg"], highlightthickness=1, highlightbackground=ED["faint"])
        mid.pack(fill="both", expand=True, padx=16, pady=4)
        self.tree = ttk.Treeview(mid, columns=[c[0] for c in self.COLS], show="headings", style="ED.Treeview",
                                 selectmode="browse")
        heads = {"#": "#", "station": "STATION", "system": "SYSTEM", "ly": "DIST LY", "ls": "ARRIVAL LS",
                 "pad": "PAD", "has": "HAS", "updated": "UPDATED"}
        for name, width, anchor in self.COLS:
            self.tree.heading(name, text=heads[name], anchor=anchor)
            self.tree.column(name, width=width, anchor=anchor, stretch=name in ("station", "system", "has"))
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview, style="ED.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.plot())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._sel_changed())

        # actions
        bot = tk.Frame(self, bg=ED["bg"])
        bot.pack(fill="x", padx=16, pady=(8, 4))
        self.plot_btn = self._button(bot, "PLOT COURSE", self.plot, primary=True)
        self.plot_btn.pack(side="left")
        self._button(bot, "COPY SYSTEM NAME", self.copy).pack(side="left", padx=8)
        self._button(bot, "CLEAR RESULTS", self.clear).pack(side="left")
        self._button(bot, "PLOT STEPS…", self.edit_steps).pack(side="right")
        self.status = tk.Label(self, text="", bg=ED["bg"], fg=ED["mid"], font=self.f(10), anchor="w",
                               justify="left", wraplength=940)
        self.status.pack(fill="x", padx=16, pady=(2, 12))
        tk.Label(self, text="Data: Spansh (spansh.co.uk), from players' game data. Stock can be a few days old.",
                 bg=ED["bg"], fg=ED["faint"], font=self.f(9), anchor="w").pack(fill="x", padx=16, pady=(0, 8))
        self.refresh_where()
        if ctl.finder_result is not None:          # the last search (also after a restart)
            self.show(ctl.finder_result)


    def on_show(self):
        self.refresh_where()
        if self.ctl.finder_result is not None and self.result is not self.ctl.finder_result:
            self.show(self.ctl.finder_result)     # come back to the last results
        self.entry.focus_set()

    # ---- look
    def _style(self):
        s = ttk.Style(self)
        s.configure("ED.Treeview", background=ED["bg"], fieldbackground=ED["bg"], foreground=ED["orange"],
                    rowheight=28, borderwidth=0, font=self.f(11))
        s.map("ED.Treeview", background=[("selected", ED["orange"])], foreground=[("selected", ED["ink"])])
        s.configure("ED.Treeview.Heading", background=ED["panel"], foreground=ED["mid"], relief="flat",
                    font=self.f(10, True))
        s.map("ED.Treeview.Heading", background=[("active", ED["faint"])])
        s.configure("ED.Vertical.TScrollbar", background=ED["faint"], troughcolor=ED["bg"], arrowcolor=ED["mid"],
                    bordercolor=ED["bg"])

    def _button(self, parent, text, cmd, primary=False):
        bg, fg = (ED["orange"], ED["ink"]) if primary else (ED["panel"], ED["orange"])
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=self.f(11, True), padx=16, pady=7, cursor="hand2")
        hover = mix(bg, "#ffffff", 0.18) if primary else ED["faint"]
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<Button-1>", lambda e: cmd())
        return b

    # ---- data
    def refresh_where(self):
        w = self.ctl.whereabouts()
        need = finder.pad_for_ship(w.ship_kind)
        bits = [f"FROM  {w.system.upper()}" if w.system else "LOCATION UNKNOWN (searching from Sol)"]
        if need:
            bits.append({"S": "SMALL", "M": "MEDIUM", "L": "LARGE"}[need] + " PAD SHIP")
        self.where_lbl.configure(text="   ·   ".join(bits))

    def search(self):
        self.auto.hide()
        text = self.q.get().strip()
        if not text:
            return
        q = self.ctl.find(text, word=None, spoken=False)
        if q is None:
            self.understood.configure(text="I didn't catch what to look for. Try a module, ship, commodity or "
                                           "service, e.g. \"" + EXAMPLES[0] + "\".")
            return
        self.busy(q)

    def busy(self, q, text=None):
        self.auto.hide()
        if text:                                   # what you said, in the search box
            self.q.set(text)
        self.understood.configure(text=f"SEARCHING FOR  {q.describe().upper()}…")
        self.tree.delete(*self.tree.get_children())
        self.status.configure(text="")

    def show(self, res):
        self.auto.hide()
        self.result = res
        self.refresh_where()
        # the search box shows what you asked for (or, after a restart, VoxPilot's reading of it)
        self.q.set(self.ctl.finder_text or res.query.describe())
        q = res.query
        head = f"{len(res.stations)} RESULTS FOR  {q.describe().upper()}  NEAR {res.reference.upper()}"
        if res.error:
            head = res.error
        self.understood.configure(text=head + ("\n" + " ".join(q.notes) if q.notes else ""))
        self.tree.delete(*self.tree.get_children())
        for i, s in enumerate(res.stations, 1):
            ls = f"{s.arrival:,.0f}" if isinstance(s.arrival, (int, float)) else "?"
            has = ", ".join(s.matched[:3]) + (f"  ({len(s.matched) - 3} more)" if len(s.matched) > 3 else "")
            if s.price:
                has = (has + "  " if has else "") + f"{s.price:,} CR" + (f" · {s.stock:,} t" if s.stock else "")
            self.tree.insert("", "end", iid=str(i - 1), values=(i, s.name, s.system, f"{s.distance:.1f}", ls, s.pad,
                                                                has, s.age))
        if res.stations:
            self.tree.selection_set("0")
            self.tree.focus("0")
        if not res.stations and not res.error:
            self.status.configure(text="Nothing nearby. Try fewer details (e.g. leave out the rating or mount).")
        else:
            self._sel_changed()

    def select(self, index: int):
        """Highlight a result (e.g. the one you asked the navigator to plot a course to)."""
        iid = str(index)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
            self._sel_changed()

    def clear(self):
        self.auto.hide()
        self.ctl.clear_search()

    def clear_view(self):
        self.result = None
        self.q.set("")
        self.tree.delete(*self.tree.get_children())
        self.understood.configure(text="")
        self.status.configure(text="Results cleared.")

    def _selected(self):
        sel = self.tree.selection()
        if not sel or not self.result:
            return None
        return self.result.stations[int(sel[0])]

    def _sel_changed(self):
        s = self._selected()
        if s:
            self.status.configure(text=f"{s.name} · {s.system} · {s.kind}"
                                       + (f" · {s.arrival:,.0f} ls from the star" if isinstance(s.arrival, (int, float))
                                          else "") + ".   Double-click or PLOT COURSE to set it in the galaxy map.")

    def plot(self):
        s = self._selected()
        if not s:
            self.status.configure(text="Pick a station first.")
            return
        here = finder.same_system(self.ctl.whereabouts().system, s.system)
        ok = self.ctl.plot_course(s, from_click=True)
        if not ok:
            self.copy()
        elif here:
            self.status.configure(text=f"You're already in {s.system}, so there's no route to plot. VoxPilot opened "
                                       f"your navigation panel: select {s.name} there and lock it as your "
                                       "destination (its name is copied).")
        else:
            self.status.configure(text=f"Plotting a course to {s.name}, {s.system} in Elite… (the galaxy map opens "
                                       "and searches for it). If it doesn't land on the right button, adjust "
                                       "PLOT STEPS.")

    def copy(self):
        s = self._selected()
        if not s:
            return
        self.clipboard_clear()
        self.clipboard_append(s.system)
        self.status.configure(text=f"Copied \"{s.system}\". In Elite's galaxy map, click the search box and press "
                                   "Ctrl+V.")

    def edit_steps(self):
        win = tk.Toplevel(self)
        win.title("Plot course steps")
        win.configure(bg=ED["bg"])
        from .popups import popup
        popup(win, self, 580, 640)
        tk.Label(win, text="How VoxPilot plots a course in the galaxy map. It uses your Elite keys. "
                           "Lengthen the waits if your PC loads the map slowly.",
                 bg=ED["bg"], fg=ED["mid"], font=self.f(10), wraplength=520, justify="left").pack(anchor="w", padx=12,
                                                                                               pady=(10, 4))
        txt = tk.Text(win, bg=ED["panel"], fg=ED["bright"], insertbackground=ED["orange"], relief="flat",
                      font=("Consolas", 10), height=16)
        txt.pack(fill="both", expand=True, padx=12)
        txt.insert("1.0", self.ctl.settings.get("finder_plot_steps") or finder.DEFAULT_PLOT_STEPS)
        tk.Label(win, text="WHEN THE STATION IS IN THE SYSTEM YOU'RE ALREADY IN", bg=ED["bg"], fg=ED["mid"],
                 font=self.f(9, True)).pack(anchor="w", padx=12, pady=(8, 2))
        txt2 = tk.Text(win, bg=ED["panel"], fg=ED["bright"], insertbackground=ED["orange"], relief="flat",
                       font=("Consolas", 10), height=6)
        txt2.pack(fill="x", padx=12)
        txt2.insert("1.0", self.ctl.settings.get("finder_insystem_steps") or finder.DEFAULT_INSYSTEM_STEPS)
        row = tk.Frame(win, bg=ED["bg"])
        row.pack(fill="x", padx=12, pady=10)
        msg = tk.Label(win, text="", bg=ED["bg"], fg=ED["orange"], font=self.f(10), wraplength=520, justify="left")

        def save():
            steps = txt.get("1.0", "end").strip() + "\n"
            steps2 = txt2.get("1.0", "end").strip() + "\n"
            _acts, problems = finder.plot_actions(steps, self.ctl.elite_binds())
            _a2, problems2 = finder.plot_actions(steps2, self.ctl.elite_binds())
            problems = list(dict.fromkeys(problems + problems2))
            self.ctl.settings["finder_plot_steps"] = "" if steps.strip() == finder.DEFAULT_PLOT_STEPS.strip() \
                else steps
            self.ctl.settings["finder_insystem_steps"] = "" if steps2.strip() == \
                finder.DEFAULT_INSYSTEM_STEPS.strip() else steps2
            self.ctl.save_settings()
            msg.configure(text=("Saved. " + " ".join(problems)) if problems else "Saved.")

        def reset():
            txt.delete("1.0", "end")
            txt.insert("1.0", finder.DEFAULT_PLOT_STEPS)
            txt2.delete("1.0", "end")
            txt2.insert("1.0", finder.DEFAULT_INSYSTEM_STEPS)

        self._button(row, "SAVE", save, primary=True).pack(side="left")
        self._button(row, "RESET TO DEFAULT", reset).pack(side="left", padx=8)
        msg.pack(fill="x", padx=12, pady=(0, 10))
