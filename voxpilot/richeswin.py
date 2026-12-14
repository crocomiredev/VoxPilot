"""Road to Riches page: plan an exploration money route and follow it stop by stop."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import riches
from .crewboard import ED, mix
from .theme import UF


class RichesPanel(tk.Frame):
    COLS = (("stop", 300, "w"), ("type", 200, "w"), ("ls", 90, "e"), ("value", 110, "e"), ("status", 110, "w"))

    def __init__(self, master, ctl):
        super().__init__(master, bg=ED["bg"])
        self.ctl = ctl
        self.f = UF
        self._style()
        top = tk.Frame(self, bg=ED["bg"])
        top.pack(fill="x", padx=16, pady=(14, 4))
        tk.Label(top, text="ROAD TO RICHES", bg=ED["bg"], fg=ED["orange"], font=self.f(18, True)).pack(side="left")
        from .helpwin import help_button
        help_button(top, "riches").pack(side="left", padx=14)
        self.where_lbl = tk.Label(top, text="", bg=ED["bg"], fg=ED["mid"], font=self.f(11))
        self.where_lbl.pack(side="right")
        tk.Frame(self, bg=ED["orange"], height=2).pack(fill="x", padx=16)
        tk.Label(self, text="Nearby systems with valuable planets to scan and map, planned by Spansh. Fly the "
                            "route, scan with the FSS and map with the detailed surface scanner, then sell your data "
                            "at Universal Cartographics.", bg=ED["bg"], fg=ED["mid"], font=self.f(10),
                 anchor="w", justify="left", wraplength=1100).pack(fill="x", padx=16, pady=(6, 2))

        # ---- planner form
        form = tk.Frame(self, bg=ED["bg"])
        form.pack(fill="x", padx=16, pady=(6, 4))
        st = ctl.riches_settings()
        self.vars = {
            "start": tk.StringVar(value=st.start), "finish": tk.StringVar(value=st.finish),
            "jump_range": tk.StringVar(value=f"{st.jump_range:g}"), "radius": tk.StringVar(value=f"{st.radius:g}"),
            "max_systems": tk.StringVar(value=str(st.max_systems)), "min_value": tk.StringVar(value=str(st.min_value)),
            "max_arrival": tk.StringVar(value=str(st.max_arrival)),
            "use_mapping": tk.BooleanVar(value=st.use_mapping), "loop": tk.BooleanVar(value=st.loop),
            "avoid_thargoids": tk.BooleanVar(value=st.avoid_thargoids),
        }
        fields = (("FROM", "start", 26), ("TO (OPTIONAL)", "finish", 22), ("JUMP RANGE LY", "jump_range", 8),
                  ("RADIUS LY", "radius", 7), ("SYSTEMS", "max_systems", 6), ("MIN BODY VALUE CR", "min_value", 10),
                  ("MAX DISTANCE LS", "max_arrival", 9))
        for i, (label, key, width) in enumerate(fields):
            tk.Label(form, text=label, bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).grid(row=0, column=i,
                                                                                         sticky="w", padx=(0, 10))
            e = tk.Entry(form, textvariable=self.vars[key], width=width, bg=ED["panel"], fg=ED["bright"],
                         insertbackground=ED["orange"], relief="flat", font=self.f(12), highlightthickness=1,
                         highlightbackground=ED["dim"], highlightcolor=ED["orange"])
            e.grid(row=1, column=i, sticky="ew", padx=(0, 10), ipady=4)
            e.bind("<Return>", lambda ev: self.plan())
        here = self._button(form, "USE CURRENT", self.use_current)
        here.grid(row=2, column=0, sticky="w", pady=(4, 0))
        opts = tk.Frame(self, bg=ED["bg"])
        opts.pack(fill="x", padx=16, pady=(4, 2))
        for text, key in (("Map bodies with the detailed surface scanner (much more money)", "use_mapping"),
                          ("Loop back to the start", "loop"), ("Avoid Thargoid space", "avoid_thargoids")):
            tk.Checkbutton(opts, text=text, variable=self.vars[key], bg=ED["bg"], fg=ED["orange"],
                           selectcolor=ED["panel"], activebackground=ED["bg"], activeforeground=ED["bright"],
                           font=self.f(10), highlightthickness=0, bd=0).pack(side="left", padx=(0, 18))
        self.plan_btn = self._button(opts, "PLOT ROUTE", self.plan, primary=True)
        self.plan_btn.pack(side="right")

        self.summary = tk.Label(self, text="", bg=ED["bg"], fg=ED["bright"], font=self.f(12, True), anchor="w")
        self.summary.pack(fill="x", padx=16, pady=(8, 2))

        # ---- route
        mid = tk.Frame(self, bg=ED["bg"], highlightthickness=1, highlightbackground=ED["faint"])
        mid.pack(fill="both", expand=True, padx=16, pady=4)
        self.tree = ttk.Treeview(mid, columns=[c[0] for c in self.COLS[1:]], style="ED.Treeview", selectmode="browse")
        self.tree.heading("#0", text="STOP / BODY", anchor="w")
        self.tree.column("#0", width=self.COLS[0][1], anchor="w", stretch=True)
        heads = {"type": "TYPE", "ls": "DISTANCE LS", "value": "VALUE CR", "status": "STATUS"}
        for name, width, anchor in self.COLS[1:]:
            self.tree.heading(name, text=heads[name], anchor=anchor)
            self.tree.column(name, width=width, anchor=anchor, stretch=name == "type")
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview, style="ED.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("done", foreground=ED["dim"])
        self.tree.tag_configure("next", foreground=ED["bright"])
        self.tree.bind("<Double-1>", lambda e: self.plot_selected())

        bot = tk.Frame(self, bg=ED["bg"])
        bot.pack(fill="x", padx=16, pady=(8, 4))
        self._button(bot, "GALAXY MAP: NEXT STOP", self.plot_next, primary=True).pack(side="left")
        self._button(bot, "GALAXY MAP: SELECTED", self.plot_selected).pack(side="left", padx=8)
        self._button(bot, "COPY SYSTEM NAME", self.copy).pack(side="left")
        self._button(bot, "CLEAR ROUTE", self.clear).pack(side="left", padx=8)
        self.status = tk.Label(self, text="", bg=ED["bg"], fg=ED["mid"], font=self.f(10), anchor="w", justify="left",
                               wraplength=1100)
        self.status.pack(fill="x", padx=16, pady=(2, 4))
        tk.Label(self, text='Voice: "Navigator, plot a road to riches" · "Navigator, next riches system" · '
                            '"Navigator, show the road to riches". Route data: Spansh (spansh.co.uk).',
                 bg=ED["bg"], fg=ED["faint"], font=self.f(9), anchor="w").pack(fill="x", padx=16, pady=(0, 8))
        self.refresh_where()
        self.show(ctl.riches)

    # ---- look
    def _style(self):
        s = ttk.Style(self)
        s.configure("ED.Treeview", background=ED["bg"], fieldbackground=ED["bg"], foreground=ED["orange"],
                    rowheight=26, borderwidth=0, font=self.f(11))
        s.map("ED.Treeview", background=[("selected", ED["orange"])], foreground=[("selected", ED["ink"])])
        s.configure("ED.Treeview.Heading", background=ED["panel"], foreground=ED["mid"], relief="flat",
                    font=self.f(10, True))
        s.configure("ED.Vertical.TScrollbar", background=ED["faint"], troughcolor=ED["bg"], arrowcolor=ED["mid"],
                    bordercolor=ED["bg"])

    def _button(self, parent, text, cmd, primary=False):
        bg, fg = (ED["orange"], ED["ink"]) if primary else (ED["panel"], ED["orange"])
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=self.f(11, True), padx=14, pady=6, cursor="hand2")
        hover = mix(bg, "#ffffff", 0.18) if primary else ED["faint"]
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<Button-1>", lambda e: cmd())
        return b

    # ---- planner
    def refresh_where(self):
        w = self.ctl.whereabouts()
        bits = [f"FROM  {w.system.upper()}" if w.system else "LOCATION UNKNOWN"]
        if w.jump_range:
            bits.append(f"JUMP RANGE {w.jump_range:g} LY")
        self.where_lbl.configure(text="   ·   ".join(bits))

    def use_current(self):
        w = self.ctl.whereabouts()
        if w.system:
            self.vars["start"].set(w.system)
        if w.jump_range:
            self.vars["jump_range"].set(f"{w.jump_range:g}")

    def _settings(self):
        def num(key, kind, lo, hi):
            try:
                v = kind(float(str(self.vars[key].get()).replace(",", "")))
            except ValueError:
                raise ValueError(key)
            return max(lo, min(hi, v))
        st = riches.Settings(start=self.vars["start"].get().strip(), finish=self.vars["finish"].get().strip(),
                             jump_range=num("jump_range", float, 1, 120), radius=num("radius", float, 1, 1000),
                             max_systems=num("max_systems", int, 1, 200), min_value=num("min_value", int, 0, 10**9),
                             max_arrival=num("max_arrival", int, 100, 1_000_000),
                             use_mapping=bool(self.vars["use_mapping"].get()), loop=bool(self.vars["loop"].get()),
                             avoid_thargoids=bool(self.vars["avoid_thargoids"].get()))
        return st

    def plan(self):
        try:
            st = self._settings()
        except ValueError as e:
            self.status.configure(text=f"Check the {str(e).replace('_', ' ')} field: it needs a number.")
            return
        saved = {k: getattr(st, k) for k in ("radius", "max_systems", "min_value", "max_arrival", "use_mapping",
                                             "loop", "avoid_thargoids")}
        w = self.ctl.whereabouts()
        if not w.jump_range or abs(st.jump_range - w.jump_range) > 0.05:
            saved["jump_range"], saved["jump_range_set"] = st.jump_range, True
        self.ctl.settings["riches"] = saved
        self.ctl.save_settings()
        self.ctl.riches_plan(st)

    def busy(self, st):
        self.summary.configure(text=f"PLANNING A ROUTE FROM {st.start.upper()}…  (Spansh can take up to a minute)")
        self.status.configure(text="")

    # ---- route
    def show(self, route):
        self.tree.delete(*self.tree.get_children())
        if route is None:
            self.summary.configure(text="NO ROUTE YET. Fill in the planner and click PLOT ROUTE.")
            return
        if route.error:
            self.summary.configure(text=route.error)
            return
        mapping = route.settings.use_mapping
        stops = [s for s in route.systems]
        reached = sum(1 for s in stops if s.visited)
        self.summary.configure(text=f"{len(stops)} SYSTEMS  ·  {route.total_jumps} JUMPS  ·  "
                                    f"{riches.credits(route.total_value)} CR "
                                    f"{'(MAPPED)' if mapping else '(SCANNED)'}  ·  {reached}/{len(stops)} REACHED")
        nxt = route.next_system()
        for i, s in enumerate(stops, 1):
            tags = ("done",) if s.visited else (("next",) if s is nxt else ())
            status = "REACHED" if s.visited else ("NEXT" if s is nxt else "")
            sid = self.tree.insert("", "end", iid=f"s{i}", text=f"{i:>2}.  {s.name}", open=(s is nxt),
                                   values=(f"{s.jumps} jump{'s' if s.jumps != 1 else ''}" if s.jumps else "start",
                                           "", riches.credits(s.value(mapping)) if s.bodies else "", status), tags=tags)
            for j, b in enumerate(s.bodies):
                bstat = "MAPPED" if b.mapped else ("SCANNED" if b.scanned else "")
                kind = b.kind + (" · terraformable" if b.terraformable else "")
                self.tree.insert(sid, "end", iid=f"s{i}b{j}", text=f"      {b.name}",
                                 values=(kind, f"{b.arrival:,.0f}", riches.credits(b.map_value if mapping else
                                                                                    b.scan_value), bstat),
                                 tags=("done",) if (b.mapped or (b.scanned and not mapping)) else ())
        if nxt is not None:
            iid = f"s{stops.index(nxt) + 1}"
            self.tree.selection_set(iid)
            self.tree.see(iid)

    def select_system(self, name):
        r = self.ctl.riches
        if r is None:
            return
        for i, s in enumerate(r.systems, 1):
            if s.name == name and self.tree.exists(f"s{i}"):
                self.tree.selection_set(f"s{i}")
                self.tree.see(f"s{i}")

    def _selected_system(self):
        r = self.ctl.riches
        sel = self.tree.selection()
        if not r or not sel:
            return None
        iid = sel[0]
        i = int(iid[1:].split("b")[0]) - 1
        return r.systems[i] if 0 <= i < len(r.systems) else None

    def plot_next(self):
        if self.ctl.riches_next():
            nxt = self.ctl.riches.next_system() if self.ctl.riches else None
            self.status.configure(text=f"Galaxy map opened with \"{nxt.name}\" copied: paste it into the search "
                                            "with Ctrl+V." if nxt else "")

    def plot_selected(self):
        s = self._selected_system()
        if s is None:
            self.status.configure(text="Pick a stop first.")
            return
        if self.ctl.riches_next(system=s.name):
            self.status.configure(text=f"Galaxy map opened with \"{s.name}\" copied: paste it into the search with "
                                       "Ctrl+V.")

    def copy(self):
        s = self._selected_system() or (self.ctl.riches.next_system() if self.ctl.riches else None)
        if s is None:
            return
        self.clipboard_clear()
        self.clipboard_append(s.name)
        self.status.configure(text=f'Copied "{s.name}". Paste it into the galaxy map search with Ctrl+V.')

    def clear(self):
        self.ctl.clear_riches()

    def on_show(self):
        self.refresh_where()
        if self.ctl.riches is not None:
            self.show(self.ctl.riches)
