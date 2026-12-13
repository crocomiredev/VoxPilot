"""Ship loadout page: pick a ship, fit its core and optional internals, hardpoints and utilities, and watch
the cost tally and power draw (retracted and deployed, by power priority) as you go.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from . import loadout as L
from .crewboard import ED, mix
from .theme import UF

RED = "#ff4a3d"
PRIO_COLS = {1: ED["orange"], 2: mix(ED["orange"], ED["bg"], 0.25), 3: mix(ED["orange"], ED["bg"], 0.45),
             4: mix(ED["orange"], ED["bg"], 0.6), 5: mix(ED["orange"], ED["bg"], 0.72)}
from .shipcolours import RECOLOURER as _RC  # noqa: E402
_RC.register(PRIO_COLS)
SECTIONS = [("core", "CORE INTERNALS"), ("hardpoint", "HARDPOINTS"), ("utility", "UTILITY MOUNTS"),
            ("internal", "OPTIONAL INTERNALS")]
STORE_NAME = "loadouts"


def _mw(x: float) -> str:
    return f"{x:.2f}" if x else "–"


class LoadoutPanel(tk.Frame):
    def __init__(self, master, ctl):
        super().__init__(master, bg=ED["bg"])
        self.ctl = ctl
        self.shell = None              # the main window sets this (to open the Stations page)
        self.f = UF
        self._style()
        saved = ctl.store.load_data(STORE_NAME) or {}
        self.builds: list = [b for b in saved.get("builds", []) if b.get("ship") in L.data()["ships"]]
        try:
            self.lo = L.Loadout.from_dict(saved["current"]) if saved.get("current") else L.Loadout.new("sidewinder")
        except (KeyError, ValueError, TypeError):
            self.lo = L.Loadout.new("sidewinder")
        self.sel_key: str | None = None
        self.journal_ships: list = []

        # title
        top = tk.Frame(self, bg=ED["bg"])
        top.pack(fill="x", padx=16, pady=(14, 4))
        tk.Label(top, text="SHIP LOADOUT", bg=ED["bg"], fg=ED["orange"], font=self.f(18, True)).pack(side="left")
        from .helpwin import help_button
        help_button(top, "loadout").pack(side="left", padx=14)
        self.title_lbl = tk.Label(top, text="", bg=ED["bg"], fg=ED["mid"], font=self.f(11))
        self.title_lbl.pack(side="right")
        tk.Frame(self, bg=ED["orange"], height=2).pack(fill="x", padx=16)

        # toolbar
        bar = tk.Frame(self, bg=ED["bg"])
        bar.pack(fill="x", padx=16, pady=(10, 4))
        tk.Label(bar, text="SHIP", bg=ED["bg"], fg=ED["mid"], font=self.f(10, True)).pack(side="left")
        self.ship_names = L.ships()
        self.ship_var = tk.StringVar(value=self.lo.info["name"])
        self.ship_box = ttk.Combobox(bar, textvariable=self.ship_var, state="readonly", width=22,
                                     values=[n for _k, n in self.ship_names])
        self.ship_box.pack(side="left", padx=(6, 6))
        self._button(bar, "STOCK", lambda: self.new_ship(stock=True)).pack(side="left")
        self._button(bar, "EMPTY", lambda: self.new_ship(stock=False)).pack(side="left", padx=(4, 16))
        tk.Label(bar, text="BUILD", bg=ED["bg"], fg=ED["mid"], font=self.f(10, True)).pack(side="left")
        self.build_var = tk.StringVar()
        self.build_box = ttk.Combobox(bar, textvariable=self.build_var, width=22)
        self.build_box.pack(side="left", padx=(6, 6))
        self.build_box.bind("<<ComboboxSelected>>", lambda e: self.load_build())
        self._button(bar, "SAVE", self.save_build, primary=True).pack(side="left")
        self._button(bar, "DELETE", self.delete_build).pack(side="left", padx=4)
        self._button(bar, "IMPORT FROM GAME", self.import_menu).pack(side="right")
        self._button(bar, "WHERE TO BUY", self.where_to_buy).pack(side="right", padx=6)

        # body: slots (and the module picker) on the left, the tally on the right
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(6, 10))
        right = tk.Frame(body, bg=ED["panel"], width=330, highlightthickness=1, highlightbackground=ED["faint"])
        right.pack(side="right", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        left = tk.Frame(body, bg=ED["bg"])
        left.pack(side="left", fill="both", expand=True)

        tf = tk.Frame(left, bg=ED["bg"], highlightthickness=1, highlightbackground=ED["faint"])
        tf.pack(fill="both", expand=True)
        cols = (("module", 300, "w"), ("mw", 70, "e"), ("prio", 52, "center"), ("cost", 130, "e"))
        self.tree = ttk.Treeview(tf, columns=[c[0] for c in cols], show="tree headings", style="ED.Treeview",
                                 selectmode="browse")
        self.tree.heading("#0", text="SLOT", anchor="w")
        self.tree.column("#0", width=210, stretch=False)
        for name, width, anchor in cols:
            self.tree.heading(name, text={"module": "MODULE", "mw": "POWER MW", "prio": "PRIO",
                                          "cost": "AVG COST"}[name], anchor=anchor)
            self.tree.column(name, width=width, anchor=anchor, stretch=name == "module")
        self.tree.tag_configure("section", foreground=ED["bright"], font=self.f(10, True))
        self.tree.tag_configure("empty", foreground=ED["dim"])
        self.tree.tag_configure("off", foreground=ED["dim"])
        self.tree.tag_configure("shed", foreground=RED)
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview, style="ED.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.slot_selected())
        self.tree.bind("<Delete>", lambda e: self.empty_slot())

        # module picker
        pick = tk.Frame(left, bg=ED["bg"])
        pick.pack(fill="x", pady=(8, 0))
        row = tk.Frame(pick, bg=ED["bg"])
        row.pack(fill="x")
        self.pick_lbl = tk.Label(row, text="Pick a slot above.", bg=ED["bg"], fg=ED["bright"], font=self.f(11, True),
                                 anchor="w")
        self.pick_lbl.pack(side="left")
        self.filter_var = tk.StringVar()
        self.filter = tk.Entry(row, textvariable=self.filter_var, bg=ED["panel"], fg=ED["bright"],
                               insertbackground=ED["orange"], relief="flat", font=self.f(11), width=22,
                               highlightthickness=1, highlightbackground=ED["dim"], highlightcolor=ED["orange"])
        self.filter.pack(side="right", ipady=3)
        tk.Label(row, text="FILTER", bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="right", padx=6)
        self.filter_var.trace_add("write", lambda *a: self.fill_options())
        of = tk.Frame(pick, bg=ED["bg"], highlightthickness=1, highlightbackground=ED["faint"])
        of.pack(fill="x", pady=(4, 0))
        ocols = (("module", 300, "w"), ("mw", 70, "e"), ("mass", 70, "e"), ("cost", 130, "e"))
        self.opts = ttk.Treeview(of, columns=[c[0] for c in ocols], show="headings", style="ED.Treeview",
                                 selectmode="browse", height=7)
        for name, width, anchor in ocols:
            self.opts.heading(name, text={"module": "MODULE", "mw": "POWER MW", "mass": "MASS T",
                                          "cost": "AVG COST"}[name], anchor=anchor)
            self.opts.column(name, width=width, anchor=anchor, stretch=name == "module")
        self.opts.tag_configure("current", foreground=ED["bright"])
        osb = ttk.Scrollbar(of, orient="vertical", command=self.opts.yview, style="ED.Vertical.TScrollbar")
        self.opts.configure(yscrollcommand=osb.set)
        self.opts.pack(side="left", fill="x", expand=True)
        osb.pack(side="right", fill="y")
        self.opts.bind("<Double-1>", lambda e: self.fit_selected())
        self.opts.bind("<Return>", lambda e: self.fit_selected())
        acts = tk.Frame(pick, bg=ED["bg"])
        acts.pack(fill="x", pady=(6, 0))
        self._button(acts, "FIT MODULE", self.fit_selected, primary=True).pack(side="left")
        self._button(acts, "EMPTY SLOT", self.empty_slot).pack(side="left", padx=6)
        self.power_btn = self._button(acts, "POWER: ON", self.toggle_power)
        self.power_btn.pack(side="right")
        self._button(acts, "▶", lambda: self.change_priority(1)).pack(side="right", padx=(0, 6))
        self.prio_lbl = tk.Label(acts, text="PRIORITY –", bg=ED["bg"], fg=ED["bright"], font=self.f(11, True),
                                 width=11)
        self.prio_lbl.pack(side="right")
        self._button(acts, "◀", lambda: self.change_priority(-1)).pack(side="right")
        eng = tk.Frame(pick, bg=ED["bg"])
        eng.pack(fill="x", pady=(8, 0))
        tk.Label(eng, text="ENGINEERING", bg=ED["bg"], fg=ED["mid"], font=self.f(10, True)).pack(side="left")
        self.bp_var, self.grade_var, self.roll_var = tk.StringVar(), tk.StringVar(), tk.StringVar(value="100%")
        self.bp_box = ttk.Combobox(eng, textvariable=self.bp_var, state="readonly", width=26)
        self.bp_box.pack(side="left", padx=(6, 4))
        self.bp_box.bind("<<ComboboxSelected>>", lambda e: self._bp_changed())
        self.grade_box = ttk.Combobox(eng, textvariable=self.grade_var, state="readonly", width=4)
        self.grade_box.pack(side="left", padx=4)
        self.grade_box.bind("<<ComboboxSelected>>", lambda e: self._show_engineers())
        self.roll_box = ttk.Combobox(eng, textvariable=self.roll_var, state="readonly", width=6,
                                     values=["0%", "25%", "50%", "75%", "100%"])
        self.roll_box.pack(side="left", padx=4)
        self._button(eng, "APPLY", self.apply_engineering, primary=True).pack(side="left", padx=(6, 4))
        self._button(eng, "REMOVE", self.remove_engineering).pack(side="left")
        self.eng_lbl = tk.Label(pick, text="", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w", justify="left",
                                wraplength=760)
        self.eng_lbl.pack(fill="x", pady=(2, 0))

        # tally
        self.sum_cv = tk.Canvas(right, bg=ED["panel"], highlightthickness=0)
        self.sum_cv.pack(fill="both", expand=True)
        self.sum_cv.bind("<Configure>", lambda e: self.draw_summary())
        self.ship_box.bind("<<ComboboxSelected>>", lambda e: self.new_ship(stock=True))
        self.refresh_builds()
        self.refresh()

    # ---- look
    def _style(self):
        s = ttk.Style(self)
        s.configure("ED.Treeview", background=ED["bg"], fieldbackground=ED["bg"], foreground=ED["orange"],
                    rowheight=26, borderwidth=0, font=self.f(11))
        s.map("ED.Treeview", background=[("selected", ED["orange"])], foreground=[("selected", ED["ink"])])
        s.configure("ED.Treeview.Heading", background=ED["panel"], foreground=ED["mid"], relief="flat",
                    font=self.f(10, True))
        s.map("ED.Treeview.Heading", background=[("active", ED["faint"])])
        s.configure("ED.Vertical.TScrollbar", background=ED["faint"], troughcolor=ED["bg"], arrowcolor=ED["mid"],
                    bordercolor=ED["bg"])

    def _button(self, parent, text, cmd, primary=False):
        bg, fg = (ED["orange"], ED["ink"]) if primary else (ED["panel"], ED["orange"])
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=self.f(10, True), padx=12, pady=6, cursor="hand2")
        hover = mix(bg, "#ffffff", 0.18) if primary else ED["faint"]
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def on_show(self):
        self.refresh()

    # ---- the slots
    def refresh(self, keep: str | None = None):
        lo = self.lo
        keep = keep or self.sel_key
        self.ship_var.set(lo.info["name"])
        own = f"{lo.name}  ·  " if lo.name and lo.name != lo.info["name"] else ""
        self.title_lbl.configure(text=f"{own}{lo.info['maker']} {lo.info['name']}  ·  {lo.info['pad']} pad")
        t = lo.totals()
        shed = set(t.shut_down)
        self.tree.delete(*self.tree.get_children())
        slots = lo.slots()
        for kind, title in SECTIONS:
            sec = [s for s in slots if s.kind == kind or (kind == "core" and s.kind == "armour")]
            if not sec:
                continue
            parent = self.tree.insert("", "end", iid=f"sec_{kind}", text=title, open=True, tags=("section",))
            for sl in sec:
                if sl.kind == "armour":
                    bh = lo.info["bulkheads"][lo.armour]
                    e = lo.armour_eng
                    extra = f"  ✦ G{e.grade} {L.blueprint_name(e.blueprint)}" if e.blueprint else (" ✦" if e.stats else "")
                    self.tree.insert(parent, "end", iid=sl.key, text="  " + sl.label,
                                     values=(bh["name"] + extra, "–", "", L.credits(bh["cost"])))
                    continue
                f = lo.fitted.get(sl.key)
                label = "  " + sl.label
                if not f:
                    self.tree.insert(parent, "end", iid=sl.key, text=label, values=("empty", "", "", ""),
                                     tags=("empty",))
                    continue
                m = L.module(f.id)
                pw = lo.power_of(f) if m["grp"] != "pp" else 0
                mw = (f"+{m.get('pgen', 0) if f.pgen is None else f.pgen:.1f}" if m["grp"] == "pp" else _mw(pw))
                name = L.module_name(m) + (f"  ✦ G{f.grade} {L.blueprint_name(f.blueprint)}" if f.blueprint
                                           else (" ✦" if f.engineered else ""))
                tags = ("off",) if not f.on else (("shed",) if sl.key in shed else ())
                self.tree.insert(parent, "end", iid=sl.key, text=label,
                                 values=(name, mw if f.on else f"({mw})", "" if m["grp"] == "pp" else f.priority,
                                         L.credits(m["cost"])), tags=tags)
            if kind == "core":
                h = lo.hatch
                self.tree.insert(parent, "end", iid="hatch", text="  Cargo hatch",
                                 values=("Cargo hatch", _mw(L.HATCH_MW) if h.on else f"({_mw(L.HATCH_MW)})",
                                         h.priority, "–"),
                                 tags=("off",) if not h.on else (("shed",) if "hatch" in shed else ()))
        if keep and self.tree.exists(keep):
            self.tree.selection_set(keep)
            self.tree.see(keep)
        self.draw_summary(t)
        self._save_current()

    def slot_selected(self):
        sel = self.tree.selection()
        key = sel[0] if sel else None
        if not key or key.startswith("sec_"):
            self.sel_key = None
            self.pick_lbl.configure(text="Pick a slot above.")
            self.opts.delete(*self.opts.get_children())
            self._update_controls()
            return
        self.sel_key = key
        self.filter_var.set("")
        self.fill_options()
        self._update_controls()

    def _update_controls(self):
        self._fill_engineering()
        f = self._fitted_sel()
        if f:
            self.prio_lbl.configure(text=f"PRIORITY {f.priority}")
            self.power_btn.configure(text="POWER: ON" if f.on else "POWER: OFF")
        else:
            self.prio_lbl.configure(text="PRIORITY –")
            self.power_btn.configure(text="POWER: –")

    def _fitted_sel(self):
        if self.sel_key == "hatch":
            return self.lo.hatch
        if self.sel_key and self.sel_key.startswith(("core", "hp", "int")):
            f = self.lo.fitted.get(self.sel_key)
            if f and L.module(f.id) and L.module(f.id)["grp"] != "pp":
                return f
        return None

    def fill_options(self):
        self.opts.delete(*self.opts.get_children())
        key = self.sel_key
        if not key or key == "hatch":
            self.pick_lbl.configure(text="The cargo hatch is built in: set its priority or switch it off."
                                    if key == "hatch" else "Pick a slot above.")
            return
        lo = self.lo
        sl = lo.slot(key)
        flt = self.filter_var.get().strip().lower()
        if sl.kind == "armour":
            self.pick_lbl.configure(text="ARMOUR")
            for i, bh in enumerate(lo.info["bulkheads"]):
                if flt and flt not in bh["name"].lower():
                    continue
                self.opts.insert("", "end", iid=f"bh{i}", values=(bh["name"], "–", bh["mass"], L.credits(bh["cost"])),
                                 tags=("current",) if i == lo.armour else ())
            return
        cur = lo.fitted.get(key)
        self.pick_lbl.configure(text=f"FIT TO  {sl.label.upper()}")
        for m in lo.options(sl):
            name = L.module_name(m)
            if flt and flt not in name.lower() and flt not in L.data()["groups"].get(m["grp"], "").lower():
                continue
            mw = f"+{m.get('pgen', 0):.1f}" if m["grp"] == "pp" else _mw(m.get("power", 0) or 0)
            self.opts.insert("", "end", iid=m["id"], values=(name, mw, m.get("mass", 0), L.credits(m["cost"])),
                             tags=("current",) if cur and cur.id == m["id"] else ())
        if cur and self.opts.exists(cur.id):
            self.opts.see(cur.id)

    def fit_selected(self):
        sel = self.opts.selection()
        if not sel or not self.sel_key:
            return
        try:
            if sel[0].startswith("bh"):
                self.lo.fit("armour", int(sel[0][2:]))
            else:
                self.lo.fit(self.sel_key, sel[0])
        except ValueError as e:
            messagebox.showinfo("Loadout", str(e), parent=self)
            return
        self.refresh(keep=self.sel_key)
        self.fill_options()
        self._update_controls()

    def empty_slot(self):
        if not self.sel_key or self.sel_key in ("armour", "hatch"):
            return
        if self.sel_key.startswith("core"):
            messagebox.showinfo("Loadout", "Core internals can't be empty. Pick a different module instead.",
                                parent=self)
            return
        self.lo.fit(self.sel_key, None)
        self.refresh(keep=self.sel_key)
        self.fill_options()
        self._update_controls()

    def change_priority(self, step):
        f = self._fitted_sel()
        if not f:
            return
        f.priority = max(1, min(5, f.priority + step))
        self.refresh(keep=self.sel_key)
        self._update_controls()

    def toggle_power(self):
        f = self._fitted_sel()
        if not f:
            return
        f.on = not f.on
        self.refresh(keep=self.sel_key)
        self._update_controls()

    # ---- engineering
    def _eng_target(self):
        """(module group, current blueprint, grade, roll) for the selected slot, or None."""
        key = self.sel_key
        if key == "armour":
            e = self.lo.armour_eng
            return "bh", e.blueprint, e.grade, e.roll
        if key and key.startswith(("core", "hp", "int")):
            f = self.lo.fitted.get(key)
            m = L.module(f.id) if f else None
            if m:
                return m["grp"], f.blueprint, f.grade, f.roll
        return None

    def _fill_engineering(self):
        t = self._eng_target()
        self._bps = L.blueprints_for(t[0]) if t else []
        m = L.module(self.lo.fitted[self.sel_key].id) if t and self.sel_key != "armour" else None
        if m and m.get("pre"):
            self._bps = []
        self.bp_box.configure(values=[n for _k, n in self._bps])
        if t and t[1]:
            self.bp_var.set(L.blueprint_name(t[1]))
            self._bp_changed(keep_grade=t[2])
            self.roll_var.set(f"{round(t[3] * 100 / 25) * 25:.0f}%")
        else:
            self.bp_var.set(self._bps[0][1] if self._bps else "")
            self._bp_changed()
        if not t:
            self.eng_lbl.configure(text="")
        elif m and m.get("pre"):
            self.eng_lbl.configure(text="Pre-engineered module: it can't take another blueprint.")
        elif not self._bps:
            self.eng_lbl.configure(text="This module can't be engineered.")

    def _bp_key(self):
        name = self.bp_var.get()
        return next((k for k, n in self._bps if n == name), None)

    def _bp_changed(self, keep_grade=None):
        bp = self._bp_key()
        grades = sorted(int(g) for g in L.data()["blueprints"].get(bp, {}).get("grades", {})) if bp else []
        self.grade_box.configure(values=[f"G{g}" for g in grades])
        self.grade_var.set(f"G{keep_grade or (grades[-1] if grades else '')}" if grades else "")
        self._show_engineers()

    def _show_engineers(self):
        t = self._eng_target()
        bp = self._bp_key()
        if not (t and bp and self.grade_var.get()):
            return
        g = int(self.grade_var.get()[1:])
        names = L.engineers_for(t[0], bp, g)
        mats = L.blueprint_components(bp, g)
        self.eng_lbl.configure(text=(f"G{g} engineers: {', '.join(names)}" if names else "") +
                               ("   ·   per roll: " + ", ".join(f"{n} ×{c}" for n, c in mats.items()) if mats else ""))

    def apply_engineering(self):
        bp = self._bp_key()
        if not (self.sel_key and bp and self.grade_var.get()):
            return
        try:
            self.lo.engineer(self.sel_key, bp, int(self.grade_var.get()[1:]),
                             int(self.roll_var.get().rstrip("%") or 100) / 100)
        except ValueError as e:
            messagebox.showinfo("Engineering", str(e), parent=self)
            return
        self.refresh(keep=self.sel_key)
        self._update_controls()

    def remove_engineering(self):
        if not self._eng_target():
            return
        self.lo.engineer(self.sel_key, None)
        self.refresh(keep=self.sel_key)
        self._update_controls()

    def where_to_buy(self):
        if self.shell is not None:
            self.shell.show("finder")         # results arrive on the Stations page, ready to plot a course
        self.ctl.find_build(self.lo)

    # ---- ships and builds
    def new_ship(self, stock=True):
        name = self.ship_var.get()
        key = next((k for k, n in self.ship_names if n == name), None)
        if not key:
            return
        self.lo = L.Loadout.new(key, stock=stock)
        self.sel_key = None
        self.build_var.set("")
        self.refresh()
        self.slot_selected()

    def refresh_builds(self):
        self.build_box.configure(values=[b.get("name", "?") for b in self.builds])

    def save_build(self):
        name = self.build_var.get().strip() or self.lo.name
        self.lo.name = name
        d = self.lo.to_dict()
        self.builds = [b for b in self.builds if b.get("name") != name] + [d]
        self.builds.sort(key=lambda b: b.get("name", "").lower())
        self.build_var.set(name)
        self.refresh_builds()
        self.refresh()
        self.ctl.log(f"Loadout saved: {name}")

    def load_build(self):
        name = self.build_var.get()
        b = next((b for b in self.builds if b.get("name") == name), None)
        if not b:
            return
        self.lo = L.Loadout.from_dict(b)
        self.sel_key = None
        self.refresh()
        self.slot_selected()

    def delete_build(self):
        name = self.build_var.get()
        if not any(b.get("name") == name for b in self.builds):
            return
        if not messagebox.askyesno("Delete build", f"Delete the saved build \"{name}\"?", parent=self):
            return
        self.builds = [b for b in self.builds if b.get("name") != name]
        self.build_var.set("")
        self.refresh_builds()
        self._save_current()

    def _save_current(self):
        try:
            self.ctl.store.save_data(STORE_NAME, {"builds": self.builds, "current": self.lo.to_dict()})
        except OSError as e:
            self.ctl.log(f"Couldn't save loadouts: {e}", "warn")

    def import_menu(self):
        from .journal import known_loadouts
        events = known_loadouts()
        if not events:
            messagebox.showinfo("Import from game", "No ship loadouts found in your Elite journal yet. Board a "
                                "ship in Elite (or open outfitting) and try again.", parent=self)
            return
        menu = tk.Menu(self, tearoff=0, bg=ED["panel"], fg=ED["orange"], activebackground=ED["orange"],
                       activeforeground=ED["ink"], font=self.f(11))
        for ev in events[:20]:
            key = L.ship_by_journal(ev.get("Ship", ""))
            kind = L.data()["ships"][key]["name"] if key else ev.get("Ship", "?")
            label = f"{ev.get('ShipName') or kind}  ·  {kind}" + (f"  ({ev['ShipIdent']})" if ev.get("ShipIdent") else "")
            menu.add_command(label=label, command=lambda e=ev: self.import_event(e))
        try:
            menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        finally:
            menu.grab_release()

    def import_event(self, ev):
        try:
            lo, notes = L.from_journal(ev)
        except ValueError as e:
            messagebox.showinfo("Import from game", str(e), parent=self)
            return
        self.lo = lo
        self.sel_key = None
        self.build_var.set(lo.name)
        self.refresh()
        self.slot_selected()
        self.ctl.log(f"Loadout imported from the game: {lo.name} ({lo.info['name']})")
        for n in notes:
            self.ctl.log(f"Loadout import: {n}", "warn")

    # ---- the tally
    def draw_summary(self, t: L.Totals | None = None):
        cv = self.sum_cv
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 50:
            return
        t = t or self.lo.totals()
        cv.delete("all")
        x0, x1 = 16, w - 16
        y = 16
        f = self.f

        def head(text):
            nonlocal y
            cv.create_text(x0, y, text=text, anchor="w", fill=ED["orange"], font=f(12, True))
            cv.create_line(x0, y + 12, x1, y + 12, fill=ED["dim"])
            y += 26

        def line(label, value, bold=False, col=None):
            nonlocal y
            cv.create_text(x0, y, text=label, anchor="w", fill=ED["mid"], font=f(10, bold))
            cv.create_text(x1, y, text=value, anchor="e", fill=col or (ED["bright"] if bold else ED["orange"]),
                           font=f(11 if bold else 10, bold))
            y += 20

        head("AVERAGE COST")
        line("Hull", L.credits(t.hull_cost))
        line("Armour", L.credits(t.armour_cost))
        line("Modules", L.credits(t.module_cost))
        line("Total", L.credits(t.total), bold=True)
        line("Rebuy (5%)", L.credits(t.rebuy))
        if t.paid is not None:
            line("Value in game", L.credits(t.paid), col=ED["mid"])
        cv.create_text(x0, y, text="List prices. Some stations sell for less.", anchor="w", fill=ED["dim"],
                       font=f(9))
        y += 26

        head("POWER")
        line("Power plant output", f"{t.capacity:.2f} MW", bold=True)
        rcol = RED if t.capacity and t.retracted > t.capacity else None
        dcol = RED if t.capacity and t.deployed > t.capacity else None
        line("Hardpoints retracted", f"{t.retracted:.2f} MW  ({t.retracted_pct:.0f}%)", col=rcol)
        line("Hardpoints deployed", f"{t.deployed:.2f} MW  ({t.deployed_pct:.0f}%)", col=dcol)
        y += 4
        # bars, stacked by priority group like Elite's modules panel
        scale = max(t.capacity, t.deployed, 0.01) * 1.08
        bw = x1 - x0

        def bar(label, deployed):
            nonlocal y
            cv.create_text(x0, y, text=label, anchor="w", fill=ED["mid"], font=f(9, True))
            y += 12
            cv.create_rectangle(x0, y, x1, y + 18, fill=ED["bg"], outline=ED["faint"])
            x = x0
            for p in L.PRIORITIES:
                ret, wep = t.by_priority.get(p, (0, 0))
                mw = ret + (wep if deployed else 0)
                if mw <= 0:
                    continue
                seg = bw * mw / scale
                cv.create_rectangle(x, y + 1, x + seg, y + 17, fill=PRIO_COLS[p], outline=ED["bg"])
                if seg > 16:
                    cv.create_text(x + seg / 2, y + 9, text=str(p), fill=ED["ink"], font=f(9, True))
                x += seg
            if t.capacity:
                cx = x0 + bw * t.capacity / scale
                cv.create_line(cx, y - 4, cx, y + 22, fill=ED["bright"], width=2)
            y += 26

        bar("RETRACTED", False)
        bar("DEPLOYED", True)
        if t.capacity:
            cv.create_text(x1, y - 2, text="│ = power plant output", anchor="e", fill=ED["dim"], font=f(8))
        y += 16
        for p in L.PRIORITIES:
            ret, wep = t.by_priority.get(p, (0, 0))
            if not ret and not wep:
                continue
            cv.create_rectangle(x0, y - 6, x0 + 12, y + 6, fill=PRIO_COLS[p], outline="")
            cv.create_text(x0 + 20, y, text=f"Priority {p}", anchor="w", fill=ED["mid"], font=f(10))
            txt = f"{ret:.2f} MW" + (f"  +{wep:.2f} weapons" if wep else "")
            cv.create_text(x1, y, text=txt, anchor="e", fill=ED["orange"], font=f(10))
            y += 19
        y += 10
        head("PERFORMANCE")
        line("Jump range, empty hold", f"{t.jump_empty:.2f} ly", bold=True)
        line("Jump range, full hold", f"{t.jump_laden:.2f} ly")
        line("Max single jump", f"{t.jump_max:.2f} ly")
        line("Shields", f"{t.shields:,.0f} MJ" if t.shields else "none")
        line("Armour", f"{t.armour:,.0f}")
        line("Cargo  ·  fuel", f"{t.cargo:,.0f} t  ·  {t.fuel:,.0f} t")
        line("Mass (hull + modules)", f"{t.mass:,.1f} t")
        y += 6
        msgs = list(t.warnings)
        if t.shut_down and not any("deployed" in m for m in msgs):
            msgs.append("Red modules lose power when you deploy hardpoints.")
        for msg in msgs:
            item = cv.create_text(x0, y, text="▲ " + msg, anchor="nw", fill=RED, font=f(10), width=x1 - x0)
            bb = cv.bbox(item)
            y = (bb[3] if bb else y + 18) + 6
        cv.create_text(x0, h - 12, text="Ship data: Coriolis (EDCD), game data © Frontier", anchor="w",
                       fill=ED["faint"], font=f(8))
