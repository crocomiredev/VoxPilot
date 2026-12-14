"""Commander pages, styled like Elite's panels: engineering materials, mining, earnings, fleet carrier and
colonization. They read VoxPilot's journal tracker (commander.py) and refresh themselves while visible.
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import commander as C
from . import exoenv
from .crewboard import ED, mix
from .theme import UF

RED = "#ff4a3d"


def cr(n) -> str:
    try:
        return f"{int(n):,} CR"
    except (TypeError, ValueError):
        return "–"



class EDPage(tk.Frame):
    """Title bar, Elite styling, tables and a refresh loop that only runs while the page is on screen."""
    TITLE = ""
    HELP_KEY = ""                      # helpwin.HELP entry for the title bar's HELP button
    REFRESH_MS = 1000

    def __init__(self, master, ctl):
        super().__init__(master, bg=ED["bg"])
        self.ctl = ctl
        self.shell = None              # the main window sets this (to open the Stations page)
        self.f = UF
        self._seen_version = -1
        self._style()
        top = tk.Frame(self, bg=ED["bg"])
        top.pack(fill="x", padx=16, pady=(14, 4))
        tk.Label(top, text=self.TITLE, bg=ED["bg"], fg=ED["orange"], font=self.f(18, True)).pack(side="left")
        if self.HELP_KEY:
            from .helpwin import help_button
            help_button(top, self.HELP_KEY).pack(side="left", padx=14)
        self.sub = tk.Label(top, text="", bg=ED["bg"], fg=ED["mid"], font=self.f(11))
        self.sub.pack(side="right")
        tk.Frame(self, bg=ED["orange"], height=2).pack(fill="x", padx=16)
        self.build()
        self.after(300, self._tick)

    @property
    def cmdr(self) -> C.Commander:
        return self.ctl.commander

    def build(self):
        pass

    def refresh(self):
        pass

    def on_show(self):
        self._seen_version = -1
        self._tick(once=True)

    def _tick(self, once=False):
        try:
            if self.winfo_ismapped() or once:
                v = (id(self.cmdr), self.cmdr.version)     # the tracker is replaced once your journals are read
                if v != self._seen_version or self.live():
                    self._seen_version = v
                    self.refresh()
        except tk.TclError:
            return
        if not once:
            self.after(self.REFRESH_MS, self._tick)

    def live(self) -> bool:
        """True if the page shows something that changes with time (a countdown)."""
        return False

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

    def button(self, parent, text, cmd, primary=False):
        bg, fg = (ED["orange"], ED["ink"]) if primary else (ED["panel"], ED["orange"])
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=self.f(10, True), padx=12, pady=6, cursor="hand2")
        hover = mix(bg, "#ffffff", 0.18) if primary else ED["faint"]
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def heading(self, parent, text):
        tk.Label(parent, text=text, bg=ED["bg"], fg=ED["bright"], font=self.f(11, True), anchor="w").pack(
            fill="x", pady=(10, 2))

    def table(self, parent, cols, height=8, expand=True):
        """cols: [(name, title, width, anchor)]."""
        fr = tk.Frame(parent, bg=ED["bg"], highlightthickness=1, highlightbackground=ED["faint"])
        fr.pack(fill="both" if expand else "x", expand=expand)
        tv = ttk.Treeview(fr, columns=[c[0] for c in cols], show="headings", style="ED.Treeview",
                          selectmode="browse", height=height)
        for name, title, width, anchor in cols:
            tv.heading(name, text=title, anchor=anchor)
            tv.column(name, width=width, anchor=anchor, stretch=anchor == "w")
        tv.tag_configure("short", foreground=RED)
        tv.tag_configure("dim", foreground=ED["dim"])
        tv.tag_configure("good", foreground=ED["bright"])
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview, style="ED.Vertical.TScrollbar")
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return tv

    @staticmethod
    def fill(tv, rows, keep=True):
        """rows: [(iid, values, tags)]. Keeps the selection where it can."""
        sel = tv.selection()
        tv.delete(*tv.get_children())
        for iid, values, tags in rows:
            tv.insert("", "end", iid=iid, values=values, tags=tags)
        if keep and sel and tv.exists(sel[0]):
            tv.selection_set(sel[0])

    def selected(self, tv):
        s = tv.selection()
        return s[0] if s else None

    def stat_row(self, parent, items):
        """A row of big numbers: [(caption, attr)] -> {attr: value label}."""
        row = tk.Frame(parent, bg=ED["bg"])
        row.pack(fill="x", pady=(10, 4))
        out = {}
        for caption, key in items:
            box = tk.Frame(row, bg=ED["panel"], highlightthickness=1, highlightbackground=ED["faint"])
            box.pack(side="left", fill="x", expand=True, padx=(0, 8))
            tk.Label(box, text=caption, bg=ED["panel"], fg=ED["mid"], font=self.f(9, True), anchor="w").pack(
                fill="x", padx=10, pady=(6, 0))
            v = tk.Label(box, text="–", bg=ED["panel"], fg=ED["bright"], font=self.f(17, True), anchor="w")
            v.pack(fill="x", padx=10, pady=(0, 6))
            out[key] = v
        return out

    def sections(self, parent, items):
        """Elite-style section buttons ([(key, label)]). Returns {key: frame}; the first is shown."""
        bar = tk.Frame(parent, bg=ED["bg"])
        bar.pack(fill="x", pady=(10, 0))
        holder = tk.Frame(parent, bg=ED["bg"])
        holder.pack(fill="both", expand=True)
        frames, btns = {}, {}

        def pick(key):
            for k, fr in frames.items():
                fr.pack_forget()
                btns[k].configure(bg=ED["orange"] if k == key else ED["panel"], fg=ED["ink"] if k == key else ED["orange"])
            frames[key].pack(fill="both", expand=True)
            self.section = key
        for key, label in items:
            b = tk.Label(bar, text=label, font=self.f(10, True), padx=14, pady=6, cursor="hand2")
            b.pack(side="left", padx=(0, 4))
            b.bind("<Button-1>", lambda e, k=key: pick(k))
            btns[key] = b
            frames[key] = tk.Frame(holder, bg=ED["bg"])
        tk.Frame(parent, bg=ED["orange"], height=1).place(in_=bar, relx=0, rely=1.0, relwidth=1.0)
        self.pick_section = pick
        pick(items[0][0])
        return frames

    def place_table(self, parent, height=10):
        """A results table for Places (systems or bodies)."""
        tv = self.table(parent, [("system", "SYSTEM", 200, "w"), ("name", "BODY", 200, "w"), ("detail", "WHAT", 220, "w"),
                                 ("extra", "MORE", 260, "w"), ("ly", "LY", 70, "e"), ("ls", "LS", 80, "e")], height=height)
        return tv

    def fill_places(self, tv, places):
        self.fill(tv, [(str(i), (p.system, (p.name.replace(p.system, "").strip() or p.name) if p.name else "",
                                 p.detail, p.extra, f"{p.distance:.1f}",
                                 f"{p.arrival:,.0f}" if isinstance(p.arrival, (int, float)) else "–"), ())
                       for i, p in enumerate(places)], keep=False)

    def picked(self, tv, items):
        i = self.selected(tv)
        return items[int(i)] if i is not None and int(i) < len(items) else None

    def locator(self, parent, choices, search, hint_text="", button="SEARCH NEARBY"):
        """A 'find nearby' block: a choice box, a search button, a hint line, a results table and plot/copy.
        search(choice, ref_system) -> (places, error), run in the background."""
        row = tk.Frame(parent, bg=ED["bg"])
        row.pack(fill="x", pady=(10, 4))
        var = tk.StringVar(value=choices[0] if choices else "")
        box = ttk.Combobox(row, textvariable=var, width=34, values=list(choices))
        box.pack(side="left")
        hint = tk.Label(parent, text=hint_text, bg=ED["bg"], fg=ED["bright"], font=self.f(10), anchor="w",
                        justify="left", wraplength=1100)
        tv_holder = tk.Frame(parent, bg=ED["bg"])
        state = {"items": [], "busy": False}

        def go():
            what = var.get().strip()
            if not what or state["busy"]:
                return
            ref = self.current_system() or "Sol"
            state["busy"] = True
            hint.configure(text=f"Searching near {ref}…")

            def done(r):
                state["busy"] = False
                if isinstance(r, Exception):
                    hint.configure(text=f"Search failed: {r}")
                    return
                state["items"], err = r
                self.fill_places(tv, state["items"])
                hint.configure(text=err or f"{len(state['items'])} found near {ref}, nearest first. Double-click one to "
                                           "open the galaxy map with it copied.")
            self.run_bg(lambda: search(what, ref), done)
        self.button(row, button, go, primary=True).pack(side="left", padx=8)
        hint.pack(fill="x", pady=(2, 4))
        tv_holder.pack(fill="both", expand=True)
        tv = self.place_table(tv_holder)
        brow = tk.Frame(parent, bg=ED["bg"])
        brow.pack(fill="x", pady=(6, 0))

        def plot():
            p = self.picked(tv, state["items"])
            if p:
                self.open_map(p.system)

        def copy():
            from . import keys
            p = self.picked(tv, state["items"])
            if p:
                keys.set_clipboard(p.system)
        tv.bind("<Double-1>", lambda e: plot())
        self.button(brow, "OPEN GALAXY MAP", plot, primary=True).pack(side="left")
        self.button(brow, "COPY SYSTEM NAME", copy).pack(side="left", padx=6)
        return {"var": var, "box": box, "hint": hint, "tv": tv, "state": state, "row": row, "buttons": brow}

    def service_buttons(self, parent, services):
        """Buttons that find the nearest station with a service ([(label, service)])."""
        row = tk.Frame(parent, bg=ED["bg"])
        row.pack(fill="x", pady=(10, 0))
        for label, service in services:
            self.button(row, label, lambda s=service: self.find_service(s)).pack(side="left", padx=(0, 6))
        return row

    def find_service(self, service):
        from . import finder
        q = finder.Query(services=[service], label=service)
        if self.shell is not None:
            self.shell.show("finder")
        self.ctl.find(f"nearest {service}", query=q)

    def current_system(self) -> str:
        j = getattr(self.ctl, "journal", None)
        return getattr(getattr(j, "where", None), "system", "") or ""

    def run_bg(self, work, done):
        """Run work() off the GUI thread and call done(result) back on it."""
        import threading
        box = {}

        def go():
            try:
                box["r"] = work()
            except Exception as e:          # shown to you, not swallowed
                box["r"] = e
        threading.Thread(target=go, daemon=True).start()

        def check():
            if "r" in box:
                done(box["r"])
            else:
                self.after(300, check)
        self.after(300, check)

    def find_commodity(self, name, selling, label):
        from . import finder
        q = finder.Query(commodity=name, selling=selling, best_price=selling, label=label)
        if self.shell is not None:
            self.shell.show("finder")
        self.ctl.find(label, query=q)

    def open_map(self, system, station=""):
        """Open Elite's galaxy map with this system's name copied (paste it into the map's search)."""
        from . import finder
        if not system:
            return
        st = finder.Station(name=station, system=system, distance=0.0, arrival=None, kind="", pad="?")
        self.ctl.open_galaxy_map(st, from_click=True)


# ---- engineering materials -----------------------------------------------------------------
class MaterialsPanel(EDPage):
    TITLE = "ENGINEERING"
    HELP_KEY = "materials"
    STORE = "engineering"

    def build(self):
        from . import loadout as L
        self.L = L
        saved = self.ctl.store.load_data(self.STORE) or {}
        self.wishes = [w for w in saved.get("wishes", []) if w.get("blueprint") in L.data()["blueprints"]]
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        fr = self.sections(outer, [("mats", "MATERIALS"), ("find", "TRADERS & BROKERS")])
        fd = fr["find"]
        self.heading(fd, "MATERIAL TRADERS")
        tk.Label(fd, text="Swap materials you have plenty of for ones you're short of. Each trader deals in one kind.",
                 bg=ED["bg"], fg=ED["dim"], font=self.f(10), anchor="w").pack(fill="x")
        row = tk.Frame(fd, bg=ED["bg"])
        row.pack(fill="x", pady=(6, 0))
        for kind in ("raw", "manufactured", "encoded"):
            self.button(row, f"NEAREST {kind.upper()} TRADER", lambda k=kind: self.find_trader(k), primary=True).pack(
                side="left", padx=(0, 6))
        self.heading(fd, "TECHNOLOGY BROKERS")
        tk.Label(fd, text="Unlock special modules (Guardian modules and fighters at Guardian brokers; human tech such as "
                          "the enzyme missile rack at human brokers) in exchange for materials and commodities.",
                 bg=ED["bg"], fg=ED["dim"], font=self.f(10), anchor="w", justify="left", wraplength=1100).pack(fill="x")
        row2 = tk.Frame(fd, bg=ED["bg"])
        row2.pack(fill="x", pady=(6, 0))
        for kind in ("guardian", "human"):
            self.button(row2, f"NEAREST {kind.upper()} TECH BROKER", lambda k=kind: self.find_broker(k), primary=True).pack(
                side="left", padx=(0, 6))
        self.heading(fd, "OTHER")
        self.service_buttons(fd, [("NEAREST OUTFITTING", "Outfitting"), ("NEAREST SHIPYARD", "Shipyard")])
        body = fr["mats"]
        left = tk.Frame(body, bg=ED["bg"])
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg=ED["bg"], width=420)
        right.pack(side="right", fill="both", padx=(12, 0))

        # wish list
        self.heading(left, "BLUEPRINTS YOU WANT")
        row = tk.Frame(left, bg=ED["bg"])
        row.pack(fill="x", pady=(0, 4))
        groups = L.data()["groups"]
        self.types = sorted([(g, "Armor" if g == "bh" else groups.get(g, g)) for g in L.data()["blueprints_for"]],
                            key=lambda x: x[1])
        self.type_var, self.bp_var, self.grade_var, self.rolls_var = (tk.StringVar(), tk.StringVar(),
                                                                      tk.StringVar(), tk.StringVar(value="1"))
        self.type_box = ttk.Combobox(row, textvariable=self.type_var, state="readonly", width=24,
                                     values=[n for _g, n in self.types])
        self.type_box.pack(side="left")
        self.type_box.bind("<<ComboboxSelected>>", lambda e: self._type_changed())
        self.bp_box = ttk.Combobox(row, textvariable=self.bp_var, state="readonly", width=24)
        self.bp_box.pack(side="left", padx=4)
        self.bp_box.bind("<<ComboboxSelected>>", lambda e: self._bp_changed())
        self.grade_box = ttk.Combobox(row, textvariable=self.grade_var, state="readonly", width=4)
        self.grade_box.pack(side="left", padx=4)
        tk.Label(row, text="ROLLS / GRADE", bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left", padx=(6, 2))
        ttk.Combobox(row, textvariable=self.rolls_var, state="readonly", width=3,
                     values=[str(i) for i in range(1, 11)]).pack(side="left")
        self.button(row, "ADD", self.add_wish, primary=True).pack(side="left", padx=(8, 0))
        self.wish_tv = self.table(left, [("bp", "BLUEPRINT", 220, "w"), ("type", "MODULE", 170, "w"),
                                         ("grade", "UP TO", 60, "center"), ("rolls", "ROLLS", 60, "center")],
                                  height=6, expand=False)
        row2 = tk.Frame(left, bg=ED["bg"])
        row2.pack(fill="x", pady=(6, 0))
        self.button(row2, "REMOVE", self.remove_wish).pack(side="left")
        self.button(row2, "ADD FROM MY LOADOUT", self.add_from_loadout).pack(side="left", padx=6)
        self.button(row2, "CLEAR LIST", self.clear_wishes).pack(side="left")
        tk.Label(left, text="Each blueprint counts every grade from 1 up to the one you pick. Raise rolls per grade "
                            "if your engineer needs several rolls to finish a grade.", bg=ED["bg"], fg=ED["dim"],
                 font=self.f(9), anchor="w", justify="left", wraplength=640).pack(fill="x", pady=(4, 0))
        self.heading(left, "WHAT YOU NEED")
        self.need_tv = self.table(left, [("name", "MATERIAL", 260, "w"), ("need", "NEED", 70, "e"),
                                         ("have", "HAVE", 70, "e"), ("short", "SHORT", 70, "e")], height=9)

        # inventory
        self.heading(right, "YOUR MATERIALS")
        frow = tk.Frame(right, bg=ED["bg"])
        frow.pack(fill="x", pady=(0, 4))
        self.cat_var = tk.StringVar(value="All")
        ttk.Combobox(frow, textvariable=self.cat_var, state="readonly", width=14,
                     values=["All", "Raw", "Manufactured", "Encoded"]).pack(side="left")
        self.cat_var.trace_add("write", lambda *a: self.refresh())
        self.inv_tv = self.table(right, [("name", "MATERIAL", 250, "w"), ("cat", "TYPE", 110, "w"),
                                         ("count", "HAVE", 60, "e")], height=18)
        if self.types:
            self.type_var.set(next((n for g, n in self.types if g == "fsd"), self.types[0][1]))
            self._type_changed()

    def _grp(self):
        return next((g for g, n in self.types if n == self.type_var.get()), None)

    def find_trader(self, kind):
        from . import finder
        q = finder.Query(trader=finder.TRADER_KINDS[kind], label=f"{kind} material trader")
        if self.shell is not None:
            self.shell.show("finder")
        self.ctl.find(f"nearest {kind} material trader", query=q)

    def find_broker(self, kind):
        from . import finder
        q = finder.Query(broker=kind.title(), label=f"{kind} technology broker")
        if self.shell is not None:
            self.shell.show("finder")
        self.ctl.find(f"nearest {kind} tech broker", query=q)

    def _type_changed(self):
        self._bps = self.L.blueprints_for(self._grp() or "")
        self.bp_box.configure(values=[n for _k, n in self._bps])
        self.bp_var.set(self._bps[0][1] if self._bps else "")
        self._bp_changed()

    def _bp_key(self):
        return next((k for k, n in self._bps if n == self.bp_var.get()), None)

    def _bp_changed(self):
        bp = self._bp_key()
        grades = sorted(int(g) for g in self.L.data()["blueprints"].get(bp, {}).get("grades", {})) if bp else []
        self.grade_box.configure(values=[f"G{g}" for g in grades])
        self.grade_var.set(f"G{grades[-1]}" if grades else "")

    def _save(self):
        self.ctl.store.save_data(self.STORE, {"wishes": self.wishes})

    def add_wish(self):
        bp = self._bp_key()
        if not bp or not self.grade_var.get():
            return
        self.wishes.append({"blueprint": bp, "grp": self._grp(), "grade": int(self.grade_var.get()[1:]),
                            "rolls": int(self.rolls_var.get() or 1)})
        self._save()
        self.refresh()

    def remove_wish(self):
        i = self.selected(self.wish_tv)
        if i is None:
            return
        del self.wishes[int(i)]
        self._save()
        self.refresh()

    def clear_wishes(self):
        if self.wishes and messagebox.askyesno("Clear list", "Remove every blueprint from the list?", parent=self):
            self.wishes = []
            self._save()
            self.refresh()

    def add_from_loadout(self):
        d = (self.ctl.store.load_data("loadouts") or {}).get("current")
        if not d:
            messagebox.showinfo("Engineering", "Make a build on the Ship loadout page first.", parent=self)
            return
        lo = self.L.Loadout.from_dict(d)
        added = 0
        for key, f in lo.fitted.items():
            if f and f.blueprint and f.grade:
                self.wishes.append({"blueprint": f.blueprint, "grp": self.L.module(f.id)["grp"], "grade": f.grade,
                                    "rolls": 1})
                added += 1
        if lo.armour_eng.blueprint:
            self.wishes.append({"blueprint": lo.armour_eng.blueprint, "grp": "bh", "grade": lo.armour_eng.grade,
                                "rolls": 1})
            added += 1
        if not added:
            messagebox.showinfo("Engineering", f"{lo.name} has no engineering planned. Pick blueprints for its "
                                               "modules on the Ship loadout page.", parent=self)
            return
        self._save()
        self.refresh()

    def refresh(self):
        m = self.cmdr.materials
        groups = self.L.data()["groups"]
        self.fill(self.wish_tv, [(str(i), (self.L.blueprint_name(w["blueprint"]),
                                           "Armor" if w.get("grp") == "bh" else groups.get(w.get("grp"), ""),
                                           f"G{w['grade']}", w.get("rolls", 1)), ()) for i, w in enumerate(self.wishes)])
        rows = C.shopping_list(self.wishes, m)
        self.fill(self.need_tv, [(r["name"], (r["name"], r["need"], r["have"], r["short"] or "✓"),
                                  ("short",) if r["short"] else ("good",)) for r in rows])
        cat = self.cat_var.get()
        inv = sorted((i for i in m.items.values() if i["count"] > 0 and cat in ("All", i["cat"])),
                     key=lambda i: (i["cat"], i["name"]))
        self.fill(self.inv_tv, [(f"m{n}", (i["name"], i["cat"], i["count"]), ()) for n, i in enumerate(inv)], keep=False)
        short = sum(1 for r in rows if r["short"])
        self.sub.configure(text=("Materials from your journal" if m.known else
                                 "Waiting for Elite: start the game so VoxPilot can read your materials")
                           + (f"  ·  {short} material{'s' if short != 1 else ''} short" if rows else ""))


# ---- mining --------------------------------------------------------------------------------
class MiningPanel(EDPage):
    TITLE = "MINING"
    HELP_KEY = "mining"

    def build(self):
        from . import finder
        self.finder = finder
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        fr = self.sections(outer, [("session", "THIS SESSION"), ("find", "FIND RESOURCES TO MINE"), ("guide", "GUIDE")])
        g = fr["guide"]
        self.heading(g, "WHAT TO MINE, AND WHERE")
        gt = self.table(g, [("what", "COMMODITY", 240, "w"), ("ring", "USUALLY IN", 220, "w"), ("how", "HOW", 160, "w")],
                        height=13)
        self.fill(gt, [(k, (k, v[0] + " rings", v[1].capitalize()), ()) for k, v in finder.HOTSPOTS.items()])
        tk.Label(g, text="Laser mining: fit mining lasers, a refinery and collector limpets, and mine in a hotspot. "
                         "Core mining: fit a pulse wave analyzer, seismic charges and abrasion blasters, and crack "
                         "motherlode asteroids. Prospector limpets show what an asteroid holds (and if it has a "
                         "motherlode) before you start. Pristine reserves hold the most.", bg=ED["bg"], fg=ED["dim"],
                 font=self.f(10), anchor="w", justify="left", wraplength=1100).pack(fill="x", pady=(8, 0))
        body = fr["session"]
        self.stats = self.stat_row(body, [("REFINED", "t"), ("PER HOUR", "rate"), ("ASTEROIDS PROSPECTED", "pros"),
                                          ("LIMPETS LAUNCHED", "limp"), ("IN THE HOLD", "hold")])
        cols = tk.Frame(body, bg=ED["bg"])
        cols.pack(fill="both", expand=True)
        left = tk.Frame(cols, bg=ED["bg"])
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(cols, bg=ED["bg"])
        right.pack(side="right", fill="both", expand=True, padx=(12, 0))
        self.heading(left, "REFINED THIS SESSION")
        self.ref_tv = self.table(left, [("name", "COMMODITY", 220, "w"), ("t", "REFINED T", 90, "e"),
                                        ("hold", "IN HOLD T", 90, "e"), ("share", "AVG IN ROCK", 100, "e")], height=8)
        row = tk.Frame(left, bg=ED["bg"])
        row.pack(fill="x", pady=(6, 0))
        self.button(row, "FIND BEST PRICE", self.best_price, primary=True).pack(side="left")
        self.button(row, "RESET SESSION", self.reset).pack(side="left", padx=6)
        tk.Label(left, text="Pick a commodity, then FIND BEST PRICE searches nearby markets and lists the best "
                            "price first.", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w", wraplength=520,
                 justify="left").pack(fill="x", pady=(4, 0))
        self.heading(right, "PROSPECTED ASTEROIDS (NEWEST FIRST)")
        self.pros_tv = self.table(right, [("time", "TIME", 70, "w"), ("content", "CONTENT", 80, "w"),
                                          ("mats", "MATERIALS", 330, "w"), ("ml", "MOTHERLODE", 120, "w")], height=14)

        # ---- find resources
        fd = fr["find"]
        frow = tk.Frame(fd, bg=ED["bg"])
        frow.pack(fill="x", pady=(10, 4))
        tk.Label(frow, text="MINE", bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left")
        self.what_var = tk.StringVar(value="Platinum")
        self.what_box = ttk.Combobox(frow, textvariable=self.what_var, width=24, values=list(finder.HOTSPOTS))
        self.what_box.pack(side="left", padx=(4, 12))
        self.what_box.bind("<<ComboboxSelected>>", lambda e: self._hint())
        tk.Label(frow, text="RING", bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left")
        self.ring_var = tk.StringVar(value="Any")
        ttk.Combobox(frow, textvariable=self.ring_var, state="readonly", width=11,
                     values=["Any", *finder.RING_TYPES]).pack(side="left", padx=(4, 12))
        tk.Label(frow, text="RESERVES", bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left")
        self.res_var = tk.StringVar(value="Any")
        ttk.Combobox(frow, textvariable=self.res_var, state="readonly", width=10,
                     values=["Any", *finder.RESERVES]).pack(side="left", padx=(4, 12))
        tk.Label(frow, text="AT LEAST", bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left")
        self.min_var = tk.StringVar(value="1")
        ttk.Combobox(frow, textvariable=self.min_var, state="readonly", width=3, values=["1", "2", "3"]).pack(
            side="left", padx=(4, 2))
        tk.Label(frow, text="HOTSPOTS", bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left", padx=(0, 12))
        self.search_btn = self.button(frow, "SEARCH NEARBY", self.search, primary=True)
        self.search_btn.pack(side="left")
        self.hint = tk.Label(fd, text="", bg=ED["bg"], fg=ED["bright"], font=self.f(10), anchor="w", justify="left",
                             wraplength=1100)
        self.hint.pack(fill="x", pady=(2, 0))
        self.heading(fd, "HOTSPOTS NEAR YOU")
        self.hot_tv = self.table(fd, [("system", "SYSTEM", 200, "w"), ("ring", "RING", 200, "w"), ("type", "TYPE", 90, "w"),
                                      ("n", "HOTSPOTS", 80, "e"), ("others", "ALSO IN THE RING", 260, "w"),
                                      ("ly", "LY", 70, "e"), ("ls", "LS", 80, "e")], height=9)
        self.hot_tv.bind("<Double-1>", lambda e: self.plot_hotspot())
        brow = tk.Frame(fd, bg=ED["bg"])
        brow.pack(fill="x", pady=(6, 0))
        self.button(brow, "OPEN GALAXY MAP", self.plot_hotspot, primary=True).pack(side="left")
        self.button(brow, "COPY SYSTEM NAME", self.copy_hotspot).pack(side="left", padx=6)
        self.heading(fd, "RINGS IN THIS SYSTEM (FROM YOUR SCANS)")
        self.local_tv = self.table(fd, [("ring", "RING", 260, "w"), ("type", "TYPE", 110, "w"),
                                        ("res", "RESERVES", 100, "w"), ("hot", "HOTSPOTS", 420, "w")], height=5)
        tk.Label(fd, text="Map a ring with probes (the detailed surface scanner) to reveal its hotspots. Hotspot data: "
                          "Spansh, from players' scans.", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w").pack(
            fill="x", pady=(4, 0))
        self.hotspots: list = []
        self._hint()

    def _hint(self):
        what = self.what_var.get().strip()
        tip = self.finder.HOTSPOTS.get(what)
        self.hint.configure(text=f"{what}: usually in {tip[0]} rings, {tip[1]} mining." if tip else
                            "Type any hotspot name Spansh knows, or pick one from the list.")

    def search(self):
        what = self.what_var.get().strip()
        if not what or getattr(self, "_busy", False):
            return
        ref = self.current_system() or "Sol"
        ring = None if self.ring_var.get() == "Any" else self.ring_var.get()
        res = None if self.res_var.get() == "Any" else self.res_var.get()
        self._busy = True
        self.hint.configure(text=f"Searching for {what} hotspots near {ref}…")
        self.run_bg(lambda: self.finder.search_hotspots(what, ref, ring, res, int(self.min_var.get() or 1)),
                    self._found)

    def _found(self, r):
        self._busy = False
        if isinstance(r, Exception):
            self.hint.configure(text=f"Search failed: {r}")
            return
        self.hotspots, err = r
        self.fill(self.hot_tv, [(str(i), (h.system, h.ring.replace(h.system, "").strip() or h.ring, h.ring_type,
                                          h.count, h.others, f"{h.distance:.1f}",
                                          f"{h.arrival:,.0f}" if isinstance(h.arrival, (int, float)) else "–"), ())
                                for i, h in enumerate(self.hotspots)], keep=False)
        self.hint.configure(text=err or f"{len(self.hotspots)} rings with {self.what_var.get()} hotspots, nearest first. "
                                        "Double-click one to open the galaxy map with it copied.")

    def _hotspot(self):
        i = self.selected(self.hot_tv)
        return self.hotspots[int(i)] if i is not None and int(i) < len(self.hotspots) else None

    def plot_hotspot(self):
        h = self._hotspot()
        if h:
            self.open_map(h.system)

    def copy_hotspot(self):
        from . import keys
        h = self._hotspot()
        if h:
            keys.set_clipboard(h.system)

    def refresh(self):
        mi = self.cmdr.mining
        hold = self.cmdr.cargo
        self.stats["t"].configure(text=f"{mi.tonnes:,} t")
        self.stats["rate"].configure(text=f"{mi.per_hour(time.time()):,.0f} t/h" if mi.tonnes else "–")
        self.stats["pros"].configure(text=f"{len(mi.prospects):,}")
        self.stats["limp"].configure(text=f"{mi.limpets['Prospector']} P · {mi.limpets['Collection']} C")
        cap = self.cmdr.cargo_capacity
        held = sum(hold.values())
        self.stats["hold"].configure(text=f"{held:,}" + (f" / {cap:,} t" if cap else " t"))
        names = sorted(set(mi.refined))
        rows = []
        for n in sorted(names, key=lambda n: -mi.refined.get(n, 0)):
            share, count = mi.target_share(n)
            rows.append((n, (n, mi.refined.get(n, 0), self.cmdr.held(n), f"{share:.1f}%" if count else "–"), ()))
        for n, t in sorted(hold.items()):
            if n not in mi.refined and t:
                rows.append((n, (n, 0, t, "–"), ("dim",)))
        self.fill(self.ref_tv, rows)
        prow = []
        for i, p in enumerate(reversed(mi.prospects[-60:])):
            mats = "  ".join(f"{n} {v:.0f}%" for n, v in p["materials"][:4])
            prow.append((f"p{i}", (time.strftime("%H:%M", time.localtime(p["t"])), p["content"].replace(";", ""),
                                   mats, p["motherlode"] or ""), ("good",) if p["motherlode"] else ()))
        self.fill(self.pros_tv, prow, keep=False)
        self.fill(self.local_tv, [(name, (name, r["type"], r["reserve"],
                                          ", ".join(f"{k} ×{v}" for k, v in sorted(r["hotspots"].items(), key=lambda kv: -kv[1]))
                                          or "map it with probes to see"), ("good",) if r["hotspots"] else ())
                                  for name, r in sorted(mi.rings.items())])
        self.sub.configure(text="Counting since you loaded the game" if mi.prospects or mi.refined else
                           "Fire a prospector limpet in Elite to start")

    def best_price(self):
        name = self.selected(self.ref_tv) or next(iter(self.cmdr.mining.refined), None)
        if not name:
            messagebox.showinfo("Mining", "Refine something first, or pick a commodity in the list.", parent=self)
            return
        self.find_commodity(name, True, f"the best price for {name}")

    def reset(self):
        self.cmdr.mining.reset()
        self.cmdr.version += 1


# ---- earnings ------------------------------------------------------------------------------
class SessionPanel(EDPage):
    TITLE = "EARNINGS"
    HELP_KEY = "earnings"
    REFRESH_MS = 2000

    def build(self):
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        fr = self.sections(outer, [("now", "THIS SESSION"), ("log", "SESSION LOG")])
        self._build_log(fr["log"])
        body = fr["now"]
        self.stats = self.stat_row(body, [("EARNED", "in"), ("SPENT", "out"), ("NET", "net"), ("PER HOUR", "rate"),
                                          ("UNREDEEMED", "pending")])
        cols = tk.Frame(body, bg=ED["bg"])
        cols.pack(fill="both", expand=True)
        left = tk.Frame(cols, bg=ED["bg"], width=380)
        left.pack(side="left", fill="both")
        right = tk.Frame(cols, bg=ED["bg"])
        right.pack(side="right", fill="both", expand=True, padx=(12, 0))
        self.heading(left, "BY ACTIVITY")
        self.cat_tv = self.table(left, [("cat", "ACTIVITY", 200, "w"), ("amt", "CREDITS", 150, "e")], height=12)
        self.button(left, "RESET SESSION", self.reset).pack(anchor="w", pady=(8, 0))
        self.heading(right, "LATEST")
        self.log_tv = self.table(right, [("time", "TIME", 70, "w"), ("cat", "ACTIVITY", 140, "w"),
                                         ("what", "WHAT", 300, "w"), ("amt", "CREDITS", 140, "e")], height=16)

    def live(self):
        return True                               # per hour changes as time passes

    def refresh(self):
        s = self.cmdr.session
        net = s.income - s.spent
        self.stats["in"].configure(text=cr(s.income))
        self.stats["out"].configure(text=cr(s.spent))
        self.stats["net"].configure(text=cr(net), fg=RED if net < 0 else ED["bright"])
        self.stats["rate"].configure(text=cr(s.per_hour(time.time())) + "/h")
        pend = sum(s.pending.values())
        self.stats["pending"].configure(text=cr(pend) if pend else "–")
        cats = s.by_category()
        self.fill(self.cat_tv, [(c, (c, cr(a)), ("short",) if a < 0 else ()) for c, a in cats.items()] +
                  ([("tp", ("  of which trade profit", cr(s.trade_profit)), ("dim",))] if s.trade_profit else []) +
                  [(f"pend_{k}", (f"Unredeemed {k.lower()}", cr(v)), ("dim",)) for k, v in s.pending.items() if v])
        rows = []
        for i, (t, c, a, w) in enumerate(reversed(s.entries[-300:])):
            rows.append((f"e{i}", (time.strftime("%H:%M", time.localtime(t)), c, w, cr(a)), ("short",) if a < 0 else ()))
        self.fill(self.log_tv, rows, keep=False)
        self._check_game_closed(s)
        mins = int(s.duration() // 60)
        span = f"({mins // 60}h {mins % 60:02d}m)"
        if s.ended:
            head = (f"Session ended {time.strftime('%H:%M', time.localtime(s.ended))} when you closed the game  ·  "
                    f"{time.strftime('%H:%M', time.localtime(s.started))}–"
                    f"{time.strftime('%H:%M', time.localtime(s.ended))} {span}  ·  a new one starts when you load in")
        else:
            head = f"Since {time.strftime('%H:%M', time.localtime(s.started))} {span}"
        self.sub.configure(text=head + (f"  ·  balance at load {cr(s.credits)}" if s.credits is not None else ""))
        # keep the log current while you play (only the journal being written is read again)
        if getattr(self, "section", "") == "log" and time.time() - self._log_loaded > 60:
            self.load_log()

    def _check_game_closed(self, s):
        """If Elite closed without writing Shutdown (a crash, or killed), end the session at its last event.
        Checked at most once a minute, and only when nothing has been logged for 5 minutes."""
        now = time.time()
        if s.ended or now - s.last < 300 or now - getattr(self, "_closed_check", 0) < 60:
            return
        self._closed_check = now

        def check():
            from . import binds_import
            return binds_import.elite_running()

        def done(running):
            if running is False and not s.ended:
                s.end(s.last)
                self.cmdr.version += 1
        self.run_bg(check, done)

    def reset(self):
        self.cmdr.session.reset(time.time())     # from now on
        self.cmdr.version += 1

    # ---- session log: every game session's earnings, from your journals
    def _build_log(self, body):
        self.log_sessions: list = []
        self._log_loaded = 0.0
        self._log_busy = False
        bar = tk.Frame(body, bg=ED["bg"])
        bar.pack(fill="x", pady=(10, 4))
        self.button(bar, "REFRESH", self.load_log).pack(side="left")
        self.log_hint = tk.Label(bar, text="Reading your journals…", bg=ED["bg"], fg=ED["dim"], font=self.f(10),
                                 anchor="w")
        self.log_hint.pack(side="left", padx=10)
        self.heading(body, "SESSIONS")
        self.sess_tv = self.table(body, [("date", "DATE", 110, "w"), ("time", "START", 70, "w"),
                                         ("len", "LENGTH", 80, "e"), ("cmdr", "COMMANDER", 150, "w"),
                                         ("in", "EARNED", 140, "e"), ("out", "SPENT", 130, "e"),
                                         ("net", "NET", 140, "e"), ("rate", "PER HOUR", 130, "e")], height=7,
                                  expand=False)
        self.sess_tv.bind("<<TreeviewSelect>>", lambda e: self.show_session())
        cols = tk.Frame(body, bg=ED["bg"])
        cols.pack(fill="both", expand=True, pady=(8, 0))
        left = tk.Frame(cols, bg=ED["bg"], width=340)
        left.pack(side="left", fill="both")
        right = tk.Frame(cols, bg=ED["bg"])
        right.pack(side="right", fill="both", expand=True, padx=(12, 0))
        self.heading(left, "BY ACTIVITY")
        self.sess_cat_tv = self.table(left, [("cat", "ACTIVITY", 180, "w"), ("amt", "CREDITS", 140, "e")], height=10)
        head = tk.Frame(right, bg=ED["bg"])
        head.pack(fill="x")
        self.sess_head = tk.Label(head, text="EVENTS", bg=ED["bg"], fg=ED["bright"], font=self.f(11, True),
                                  anchor="w")
        self.sess_head.pack(side="left", pady=(10, 2))
        self.sess_filter = tk.StringVar(value="All activities")
        self.sess_filter_box = ttk.Combobox(head, textvariable=self.sess_filter, width=22, state="readonly",
                                            values=["All activities"])
        self.sess_filter_box.pack(side="right", pady=(10, 2))
        self.sess_filter_box.bind("<<ComboboxSelected>>", lambda e: self.show_session())
        self.sess_ev_tv = self.table(right, [("time", "TIME", 70, "w"), ("cat", "ACTIVITY", 140, "w"),
                                             ("what", "WHAT", 300, "w"), ("amt", "CREDITS", 140, "e")], height=10)
        self.load_log()

    def load_log(self):
        """Bring the session log up to date from your journals (only new or grown journals are read)."""
        if self._log_busy:
            return
        self._log_busy = True
        store = getattr(self.ctl, "store", None)

        def done(r):
            self._log_busy = False
            self._log_loaded = time.time()
            if isinstance(r, Exception):
                self.log_hint.configure(text=f"Couldn't read your journals: {r}")
                return
            self.log_sessions = r.sessions()
            self.fill_sessions()
        self.run_bg(lambda: C.earnings_log(store), done)

    def fill_sessions(self):
        sel = self.selected(self.sess_tv)
        rows = []
        for i, s in enumerate(self.log_sessions):
            mins = int(s["hours"] * 60)
            start = time.localtime(s["start"])
            rows.append((str(i), (time.strftime("%a %d %b %Y", start), time.strftime("%H:%M", start),
                                  f"{mins // 60}h {mins % 60:02d}m", s.get("cmdr") or "", cr(s["income"]),
                                  cr(s["spent"]), cr(s["net"]), cr(s["per_hour"]) + "/h"),
                         ("short",) if s["net"] < 0 else ()))
        self.fill(self.sess_tv, rows, keep=False)
        n = len(self.log_sessions)
        total = sum(s["net"] for s in self.log_sessions)
        self.log_hint.configure(text=(f"{n} session{'s' if n != 1 else ''} with earnings or spending, "
                                      f"{cr(total)} net in all. Pick one to see what happened."
                                      if n else "No sessions with earnings yet."))
        if n:
            pick = sel if sel is not None and self.sess_tv.exists(sel) else "0"
            self.sess_tv.selection_set(pick)
            self.show_session()

    def show_session(self):
        i = self.selected(self.sess_tv)
        if i is None or int(i) >= len(self.log_sessions):
            return
        s = self.log_sessions[int(i)]
        cats = list(s["by_category"])
        self.sess_filter_box.configure(values=["All activities"] + cats)
        want = self.sess_filter.get()
        if want != "All activities" and want not in cats:
            want = "All activities"
            self.sess_filter.set(want)
        self.fill(self.sess_cat_tv, [(c, (c, cr(a)), ("short",) if a < 0 else ())
                                     for c, a in s["by_category"].items()] +
                  ([("tp", ("  of which trade profit", cr(s["trade_profit"])), ("dim",))] if s["trade_profit"] else []),
                  keep=False)
        evs = [e for e in s["entries"] if want == "All activities" or e[1] == want]
        self.fill(self.sess_ev_tv, [(f"e{k}", (time.strftime("%H:%M", time.localtime(t)), c, w, cr(a)),
                                     ("short",) if a < 0 else ()) for k, (t, c, a, w) in enumerate(evs)], keep=False)
        start = time.strftime("%a %d %b %H:%M", time.localtime(s["start"]))
        extra = "  ·  ".join(x for x in (s.get("ship") or "", s.get("mode") or "",
                                         f"balance at load {cr(s['credits'])}" if s.get("credits") is not None else "")
                             if x)
        self.sess_head.configure(text=f"EVENTS  ·  {start}  ·  {len(evs)} of {len(s['entries'])}"
                                      + (f"  ·  {extra}" if extra else ""))


# ---- fleet carrier -------------------------------------------------------------------------
class CarrierPanel(EDPage):
    TITLE = "FLEET CARRIER"
    HELP_KEY = "carrier"

    def build(self):
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self.stats = self.stat_row(body, [("LOCATION", "where"), ("TRITIUM", "fuel"), ("JUMP", "jump"),
                                          ("BALANCE", "bal"), ("FREE SPACE", "space")])
        self.fuel_cv = tk.Canvas(body, height=16, bg=ED["bg"], highlightthickness=0)
        self.fuel_cv.pack(fill="x", pady=(2, 6))
        row = tk.Frame(body, bg=ED["bg"])
        row.pack(fill="x")
        self.button(row, "OPEN GALAXY MAP", self.plot, primary=True).pack(side="left")
        self.button(row, "COPY SYSTEM NAME", self.copy).pack(side="left", padx=6)
        cols = tk.Frame(body, bg=ED["bg"])
        cols.pack(fill="both", expand=True)
        left = tk.Frame(cols, bg=ED["bg"])
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(cols, bg=ED["bg"])
        right.pack(side="right", fill="both", expand=True, padx=(12, 0))
        self.heading(left, "FINANCE & CAPACITY")
        self.info_tv = self.table(left, [("k", "", 230, "w"), ("v", "", 180, "e")], height=12)
        self.heading(right, "MARKET ORDERS")
        self.orders_tv = self.table(right, [("name", "COMMODITY", 220, "w"), ("kind", "ORDER", 90, "w"),
                                            ("amt", "TONNES", 80, "e"), ("price", "PRICE", 120, "e")], height=12)
        self.note = tk.Label(body, text="", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w", justify="left")
        self.note.pack(fill="x", pady=(6, 0))

    def live(self):
        return bool(self.cmdr.carrier.jump)

    def refresh(self):
        c = self.cmdr.carrier
        if not c.known:
            self.sub.configure(text="Open your carrier's management screen in Elite once, so VoxPilot can read it")
        else:
            self.sub.configure(text=f"{c.name}  ·  {c.callsign}".strip(" ·"))
        self.stats["where"].configure(text=c.system or "–")
        self.stats["fuel"].configure(text=f"{c.fuel:,} / 1,000 t" if c.fuel is not None else "–")
        left = c.departure_in()
        if c.jump:
            if left is None:
                when = ""
            elif left <= 0:
                when = "departing"
            elif left < 3600:
                when = f"in {int(left // 60)}:{int(left % 60):02d}"
            else:
                when = "at " + time.strftime("%a %H:%M", time.localtime(time.time() + left))
            self.stats["jump"].configure(text=f"{c.jump['system']} {when}".strip())
        else:
            self.stats["jump"].configure(text="none scheduled")
        fin = c.stats.get("Finance") or {}
        self.stats["bal"].configure(text=cr(fin.get("CarrierBalance")) if fin else "–")
        cap = c.stats.get("SpaceUsage") or c.stats.get("Capacity") or {}
        self.stats["space"].configure(text=f"{cap.get('FreeSpace', 0):,} t" if cap else "–")
        w = max(50, self.fuel_cv.winfo_width())
        self.fuel_cv.delete("all")
        self.fuel_cv.create_rectangle(0, 2, w - 1, 14, outline=ED["faint"], fill=ED["bg"])
        if c.fuel is not None:
            self.fuel_cv.create_rectangle(1, 3, 1 + (w - 3) * min(1, c.fuel / 1000), 13, outline="",
                                          fill=RED if c.fuel < 135 else ED["orange"])
        rows = []
        labels = {"CarrierBalance": "Carrier balance", "ReserveBalance": "Reserved for upkeep",
                  "AvailableBalance": "Available", "ReservePercent": "Reserve %", "TaxRate_rearm": "Tax: rearm",
                  "TaxRate_refuel": "Tax: refuel", "TaxRate_repair": "Tax: repair", "TaxRate_pioneersupplies": "Tax: pioneer supplies",
                  "TaxRate_shipyard": "Tax: shipyard", "TaxRate_outfitting": "Tax: outfitting"}
        for k, lab in labels.items():
            if k in fin:
                v = fin[k]
                rows.append((k, (lab, f"{v}%" if "Rate" in k or "Percent" in k else cr(v)), ()))
        names = {"TotalCapacity": "Total capacity", "Crew": "Crew", "Cargo": "Cargo", "CargoSpaceReserved": "Reserved for orders",
                 "ShipPacks": "Ship packs", "ModulePacks": "Module packs", "FreeSpace": "Free space"}
        for k, lab in names.items():
            if k in cap:
                rows.append((f"c{k}", (lab, f"{cap[k]:,} t"), ()))
        if c.stats.get("DockingAccess"):
            rows.append(("dock", ("Docking access", str(c.stats["DockingAccess"]).title()), ()))
        self.fill(self.info_tv, rows)
        self.fill(self.orders_tv, [(n, (n, o["kind"], f"{o['amount']:,}", cr(o["price"])), ())
                                   for n, o in sorted(c.orders.items())])
        self.note.configure(text=("Each jump burns tritium: keep enough in the carrier's fuel store. " if c.known else "")
                            + "Orders, jumps and balance update from your journal as they happen.")

    def plot(self):
        c = self.cmdr.carrier
        if c.system:
            self.open_map(c.system, c.callsign)

    def copy(self):
        from . import keys
        if self.cmdr.carrier.system:
            keys.set_clipboard(self.cmdr.carrier.system)


# ---- colonization --------------------------------------------------------------------------
class ColonyPanel(EDPage):
    TITLE = "COLONIZATION"
    HELP_KEY = "colony"

    def build(self):
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(6, 10))
        self.heading(body, "YOUR COLONIES")
        self.col_tv = self.table(body, [("sys", "SYSTEM", 220, "w"), ("claimed", "CLAIMED", 110, "w"),
                                        ("building", "BUILDING", 230, "w"), ("built", "FINISHED", 90, "e"),
                                        ("stations", "STATIONS YOU'VE DOCKED AT", 300, "w")], height=4, expand=False)
        self.col_tv.bind("<<TreeviewSelect>>", lambda e: self._pick_colony())
        row = tk.Frame(body, bg=ED["bg"])
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="CONSTRUCTION SITE", bg=ED["bg"], fg=ED["mid"], font=self.f(10, True)).pack(side="left")
        self.site_var = tk.StringVar()
        self.site_box = ttk.Combobox(row, textvariable=self.site_var, state="readonly", width=64)
        self.site_box.pack(side="left", padx=6)
        self.site_box.bind("<<ComboboxSelected>>", lambda e: self._picked())
        self.stats = self.stat_row(body, [("PROGRESS", "prog"), ("TONNES STILL NEEDED", "left"),
                                          ("IN YOUR HOLD", "hold"), ("TRIPS LEFT", "trips")])
        self.bar = tk.Canvas(body, height=18, bg=ED["bg"], highlightthickness=0)
        self.bar.pack(fill="x", pady=(0, 6))
        self.tv = self.table(body, [("name", "COMMODITY", 260, "w"), ("req", "REQUIRED", 100, "e"),
                                    ("done", "DELIVERED", 100, "e"), ("left", "STILL NEEDED", 110, "e"),
                                    ("hold", "IN HOLD", 90, "e"), ("pay", "PAYS PER T", 110, "e")], height=12)
        row2 = tk.Frame(body, bg=ED["bg"])
        row2.pack(fill="x", pady=(8, 0))
        self.button(row2, "WHERE TO BUY", self.where_to_buy, primary=True).pack(side="left")
        self.button(row2, "OPEN GALAXY MAP", self.open_map_to_site).pack(side="left", padx=6)
        self.note = tk.Label(body, text="", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w", justify="left",
                             wraplength=1100)
        self.note.pack(fill="x", pady=(4, 0))
        self._sites = []
        self._chosen = None          # MarketID you picked yourself (otherwise the page follows the active site)

    def _picked(self):
        self._chosen = next((m for m, lab in self._sites if lab == self.site_var.get()), None)
        self.refresh()

    def _pick_colony(self):
        sysname = self.selected(self.col_tv)
        col = self.cmdr.colony
        c = next((c for c in col.colonies() if c["system"] == sysname), None)
        if c and c["sites"]:
            mid = (c["building"] or c["sites"])[0][0]
            if mid != self._chosen:
                self._chosen = mid
                self.refresh()

    def _site(self):
        col = self.cmdr.colony
        mid = next((m for m, label in self._sites if label == self.site_var.get()), None)
        return col.depots.get(mid) if mid is not None else None

    def refresh(self):
        col = self.cmdr.colony
        cm = self.cmdr
        # your colonies
        rows = []
        for c in col.colonies():
            building = ", ".join(f"{d['progress'] * 100:.0f}%" for _m, d in c["building"]) or "–"
            when = time.strftime("%d %b %Y", time.localtime(c["claimed"])) if c["claimed"] else ""
            rows.append((c["system"], (c["system"], when, (f"{len(c['building'])} site"
                                                           f"{'s' if len(c['building']) != 1 else ''}: {building}")
                                       if c["building"] else "–", f"{len(c['built'])}", ", ".join(c["stations"]) or "–"),
                         ("good",) if c["building"] else ()))
        self.fill(self.col_tv, rows)
        # construction sites: yours first, unfinished first, newest first
        sites = sorted(col.depots.items(), key=lambda kv: (kv[1]["complete"] or kv[1]["failed"],
                                                           not col.is_yours(kv[1]), -kv[1]["updated"]))
        self._sites = [(mid, ("★ " if col.is_yours(d) else "") + f"{d['name'] or 'Construction site'}  ·  "
                             f"{d['system'] or '?'}" + ("  (finished)" if d["complete"] else "  (failed)" if d["failed"]
                                                        else f"  ({d['progress'] * 100:.0f}%)"))
                       for mid, d in sites]
        labels = [lab for _m, lab in self._sites]
        self.site_box.configure(values=labels)
        want = self._chosen if self._chosen in col.depots else (col.active() or (None,))[0]
        lab = next((lab for m, lab in self._sites if m == want), None) or (labels[0] if labels else "")
        if self.site_var.get() != lab:
            self.site_var.set(lab)
        d = self._site()
        nyours = len(col.claims)
        if not d:
            self.sub.configure(text=(f"{nyours} colon{'ies' if nyours != 1 else 'y'}  ·  " if nyours else "")
                               + "no construction sites in your journals yet")
            self.fill(self.tv, [])
            for k in self.stats:
                self.stats[k].configure(text="–")
            self.bar.delete("all")
            self.note.configure(text="Dock at a construction site (or your System Colonization Ship) in Elite to load "
                                     "its list. Claims and sites are read from all your journals.")
            return
        left = sum(max(0, r["required"] - r["provided"]) for r in d["resources"])
        held = sum(min(cm.held(r), max(0, r["required"] - r["provided"])) for r in d["resources"])
        cap = cm.cargo_capacity
        self.stats["prog"].configure(text=f"{d['progress'] * 100:.1f}%")
        self.stats["left"].configure(text=f"{left:,} t" if d["resources"] else "–")
        self.stats["hold"].configure(text=f"{held:,} t" + (f" of {sum(cm.cargo.values()):,} t"
                                                          if sum(cm.cargo.values()) != held else ""))
        self.stats["trips"].configure(text=f"{-(-max(0, left - held) // cap):,}" if cap and d["resources"] else "–")
        w = max(50, self.bar.winfo_width())
        self.bar.delete("all")
        self.bar.create_rectangle(0, 2, w - 1, 16, outline=ED["faint"], fill=ED["bg"])
        self.bar.create_rectangle(1, 3, 1 + (w - 3) * min(1.0, d["progress"]), 15, outline="", fill=ED["orange"])
        rows = []
        for r in sorted(d["resources"], key=lambda r: -(r["required"] - r["provided"])):
            need = max(0, r["required"] - r["provided"])
            have = cm.held(r)
            rows.append((r["name"], (r["name"], f"{r['required']:,}", f"{r['provided']:,}", f"{need:,}" if need else "✓",
                                     f"{have:,}" if have else "", cr(r["payment"]) if r.get("payment") else ""),
                         ("dim",) if not need else (("good",) if have else ())))
        self.fill(self.tv, rows)
        whose = "your colony" if col.is_yours(d) else "a system you don't have a claim on"
        self.sub.configure(text=f"{d['name'] or 'Construction site'} in {d['system'] or '?'} ({whose})")
        hold_note = ("" if cm.cargo_known or cm.cargo else
                     "  Your hold shows once Elite writes it (load into the game, or buy or sell something).")
        self.note.configure(text=("Its list loads when you dock there. " if not d["resources"] else
                                  "Deliveries update as you make them; IN HOLD is what you're carrying that the site "
                                  "still needs.") + hold_note)

    def where_to_buy(self):
        name = self.selected(self.tv)
        d = self._site()
        if not name and d:
            name = next((r["name"] for r in d["resources"] if r["required"] > r["provided"]), None)
        if not name:
            return
        self.find_commodity(name, False, f"{name} to buy")

    def open_map_to_site(self):
        d = self._site()
        if d and d["system"]:
            self.open_map(d["system"], d["name"])


# ---- exobiology ----------------------------------------------------------------------------
EXOBIO_GUIDE = [
    ("WHAT IT IS", "Exobiology is sampling alien plants and bacteria on planet surfaces and selling the data to "
                   "Vista Genomics. It needs Elite Dangerous: Odyssey, because you sample on foot. Rare species pay "
                   "millions of credits each, and being the first to log a species on a body pays five times as much."),
    ("1. GET THE GEAR", "Buy the Genetic Sampler (a hand tool) and a suit, ideally the Artemis suit made for "
                        "exploration, at a station's Pioneer Supplies (Suits & Weapons). A ship with a planetary "
                        "vehicle hangar and an SRV makes moving between samples much quicker, and a Detailed Surface "
                        "Scanner lets you map planets. Use FIND PIONEER SUPPLIES below to find a shop."),
    ("2. FIND LIFE", "In a new system, honk (the discovery scanner), then open the Full Spectrum Scanner and scan the "
                     "planets. Bodies with life show Biological signals and a count. Landable bodies with a thin "
                     "atmosphere are the best bets. VoxPilot lists them on this page as you scan."),
    ("3. MAP THE PLANET", "Fly close and fire probes from the Detailed Surface Scanner to map the body. That shows "
                          "which genuses are there (for example Bacterium or Stratum) and colors the regions where "
                          "they grow. VoxPilot shows each genus and what its species pay."),
    ("4. TAKE THREE SAMPLES", "Land, get out on foot, aim the Genetic Sampler at the plant and fire it. Each species "
                              "needs three samples, and each sample must be at least the colony range away from the "
                              "others of that species (for example 500 m for Bacterium, 800 m for Osseus). This page "
                              "shows how far you are from your previous samples, and turns green when you're far "
                              "enough away. The third sample completes the analysis."),
    ("5. SELL THE DATA", "Hand the data in at Vista Genomics, found in most large stations and some fleet carriers. "
                         "Unsold data is lost if you die, so cash in big hauls often. Use FIND VISTA GENOMICS below."),
    ("TIPS", "Start close to home: Bacterium and Fungoida are common but pay little; Stratum, Tussock, Concha and "
             "Fonticulua can pay over 10 million each. Planets around bright stars, with thin atmospheres and "
             "temperatures that suit the genus, are the richest. The composition scanner in your SRV and ship "
             "shows nearby biology when you're close. Flying with friends? Each commander takes and sells their own samples."),
]


def _exobio_help():
    from .helpwin import HELP
    HELP["exobio"]["start"] = EXOBIO_GUIDE


_exobio_help()


class ExobioPanel(EDPage):
    TITLE = "EXOBIOLOGY"
    HELP_KEY = "exobio"

    def build(self):
        from . import finder
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        fr = self.sections(outer, [("track", "SAMPLING"), ("find", "FIND SPECIES")])
        names = sorted({v["name"] for v in C.exo_data()["species"].values()},
                       key=lambda n: -(C.species_info(name=n) or {}).get("value", 0))
        loc = self.locator(fr["find"], names, self._find_species,
                           "Find the nearest bodies where players have logged a species (most valuable first in the "
                           "list), leaving out bodies where you've already analyzed it. Data: Spansh, from players' "
                           "Codex entries.")
        self.unsold_only = tk.BooleanVar(value=False)
        tk.Checkbutton(loc["row"], text="Only planets without a first footfall that suit this species", variable=self.unsold_only,
                       bg=ED["bg"], fg=ED["orange"], selectcolor=ED["panel"], activebackground=ED["bg"],
                       activeforeground=ED["bright"], font=self.f(10)).pack(side="left", padx=(4, 0))
        # how far to look (light years from where you are; blank = no limit), remembered between sessions
        tk.Label(loc["row"], text="Within", bg=ED["bg"], fg=ED["orange"], font=self.f(10)).pack(side="left",
                                                                                               padx=(12, 4))
        saved = (getattr(self.ctl, "settings", None) or {}).get("exobio_radius")
        self.radius_var = tk.StringVar(value=f"{saved:g}" if saved else "")
        tk.Entry(loc["row"], textvariable=self.radius_var, width=6, bg=ED["panel"], fg=ED["bright"],
                 insertbackground=ED["bright"], relief="flat", font=self.f(10)).pack(side="left")
        tk.Label(loc["row"], text="ly (blank: any distance)", bg=ED["bg"], fg=ED["dim"],
                 font=self.f(9)).pack(side="left", padx=(4, 0))
        loc["box"].bind("<<ComboboxSelected>>", lambda e: loc["hint"].configure(
            text=f"{loc['var'].get()}: worth {cr((C.species_info(name=loc['var'].get()) or {}).get('value', 0))} at Vista "
                 f"Genomics; samples {C.colony_range((C.species_info(name=loc['var'].get()) or {}).get('genus', ''))} m apart."
                 + (f" Grows on {_env}." if (_env := exoenv.describe(loc['var'].get())) else "")))
        body = fr["track"]
        bar = tk.Frame(body, bg=ED["bg"])
        bar.pack(fill="x", pady=(10, 0))
        self.button(bar, "HOW TO GET STARTED", lambda: self._help(1), primary=True).pack(side="left")
        self.button(bar, "FIND VISTA GENOMICS", lambda: self.find_service("Vista Genomics")).pack(side="left", padx=6)
        self.button(bar, "FIND PIONEER SUPPLIES", lambda: self.find_service("Pioneer Supplies")).pack(side="left")
        self.stats = self.stat_row(body, [("SAMPLING", "cur"), ("FROM YOUR LAST SAMPLE", "dist"),
                                          ("UNSOLD DATA", "unsold"), ("SOLD THIS SESSION", "sold")])
        self.bar = tk.Canvas(body, height=18, bg=ED["bg"], highlightthickness=0)
        self.bar.pack(fill="x", pady=(0, 4))
        cols = tk.Frame(body, bg=ED["bg"])
        cols.pack(fill="both", expand=True)
        left = tk.Frame(cols, bg=ED["bg"])
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(cols, bg=ED["bg"], width=430)
        right.pack(side="right", fill="both", padx=(12, 0))
        self.sys_head = tk.Label(left, text="BIOLOGICAL SIGNALS", bg=ED["bg"], fg=ED["bright"], font=self.f(11, True),
                                 anchor="w")
        self.sys_head.pack(fill="x", pady=(10, 2))
        self.bio_tv = self.table(left, [("body", "BODY", 150, "w"), ("n", "SIGNAL", 60, "e"),
                                        ("genus", "LIFE (FROM MAPPING AND YOUR SCANS)", 320, "w"),
                                        ("done", "SAMPLES", 80, "e"), ("value", "WORTH", 150, "e")], height=14)
        self.heading(right, "UNSOLD DATA")
        self.unsold_tv = self.table(right, [("sp", "SPECIES", 210, "w"), ("body", "BODY", 120, "w"),
                                            ("v", "VALUE", 110, "e")], height=12)
        self.note = tk.Label(body, text="", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w", justify="left",
                             wraplength=1100)
        self.note.pack(fill="x", pady=(6, 0))

    def _find_species(self, species, ref):
        """Spansh search, minus bodies where you've already analyzed this species (from your journals)."""
        from . import finder
        hist = C.bio_history(getattr(self.ctl, "store", None))
        radius = self.exobio_radius()
        near = f"within {radius:g} ly of {ref}" if radius else f"near {ref}"

        def ids(row):
            return (str(row.get("name") or ""), row.get("system_id64", row.get("system_id", row.get("systemId64"))),
                    row.get("body_id", row.get("bodyId")))

        def done(row):
            return hist.analysed(species, *ids(row))
        if self.unsold_only.get():
            # planets of the species' types and atmospheres that nobody has reported since before Odyssey
            yours = set()

            def skip(r):
                # you've scanned it yourself (so it's not untouched any more), set foot on it, or analyzed there
                if hist.has_scanned(*ids(r)):
                    yours.add(ids(r))
                    return True
                return hist.analysed_any(*ids(r)) or hist.footfalled(*ids(r))
            places, err = finder.search_footfall(species, ref, max_ly=radius, skip=skip)
            mine = (f" {len(yours)} planet{'s' if len(yours) != 1 else ''} you've already scanned "
                    f"{'was' if len(yours) == 1 else 'were'} left out." if yours else "")
            if not places:
                err = (err or "") + mine
            if places:
                m = places.matched
                where = f"within {radius:g} ly of {ref}" if radius else f"within 2000 ly of {ref}"
                err = (f"{m} planet{'s' if m != 1 else ''} {where} that nobody's reported since before Odyssey "
                       f"suit{'s' if m == 1 else ''} {species} ({exoenv.describe(species)})"
                       + (f"; then {len(places) - m} that miss on one thing" if len(places) > m else "")
                       + f" (from {places.checked} planet{'s' if places.checked != 1 else ''} of its types and "
                         "atmospheres Spansh found)." + mine + " Nobody has sent in data on them since Odyssey brought "
                         "footfall, so the first footfall should still be free; someone who shares no data could "
                         "still have been there. The species is a best guess from the planet."
                       + (" It also depends on where in the galaxy it is." if exoenv.needs_place(species) else "")
                       + " Double-click one to open the galaxy map with it copied.")
            return places, err
        places, err = finder.search_species(species, ref, size=60, skip=done, max_ly=radius)
        hidden = getattr(places, "hidden", 0)
        if places and hidden:
            err = (f"{len(places)} found {near}, nearest first ({hidden} where you've already analyzed {species} "
                   "left out). Double-click one to open the galaxy map with it copied.")
        elif places and not err:
            err = f"{len(places)} found {near}, nearest first. Double-click one to open the galaxy map with it copied."
        return places, err

    def exobio_radius(self) -> float | None:
        """The search radius typed in (ly), None for no limit. A valid one is remembered."""
        txt = self.radius_var.get().strip().lower().replace("ly", "").replace(",", "").strip()
        try:
            r = float(txt) if txt else None
        except ValueError:
            r = None
        if r is not None and r <= 0:
            r = None
        settings = getattr(self.ctl, "settings", None)
        if isinstance(settings, dict) and settings.get("exobio_radius") != r:
            settings["exobio_radius"] = r
            save = getattr(self.ctl, "save_settings", None)
            if save:
                save()
        return r

    def refresh(self):
        x = self.cmdr.exobio
        cur = x.current
        dists = x.distances()
        if cur:
            self.stats["cur"].configure(text=f"{cur['species']}  {len(cur['samples'])}/3")
        else:
            self.stats["cur"].configure(text="–")
        w = max(50, self.bar.winfo_width())
        self.bar.delete("all")
        if cur and dists:
            near = min(dists)
            ok = near >= cur["range"]
            self.stats["dist"].configure(text=f"{near:,.0f} m of {cur['range']:,} m" + ("  ✓" if ok else ""),
                                         fg=ED["bright"] if ok else RED)
            self.bar.create_rectangle(0, 2, w - 1, 16, outline=ED["faint"], fill=ED["bg"])
            self.bar.create_rectangle(1, 3, 1 + (w - 3) * min(1.0, near / cur["range"]), 15, outline="",
                                      fill=ED["orange"] if ok else RED)
        elif cur:
            self.stats["dist"].configure(text=f"need {cur['range']:,} m" if x.position else "land to measure",
                                         fg=ED["bright"])
        else:
            self.stats["dist"].configure(text="–", fg=ED["bright"])
        self.stats["unsold"].configure(text=cr(x.unsold_value) if x.unsold else "–")
        self.stats["sold"].configure(text=cr(x.sold_total) if x.sold_total else "–")
        self.sys_head.configure(text=f"BIOLOGICAL SIGNALS IN {x.system.upper()}" if x.system else "BIOLOGICAL SIGNALS")
        rows = []
        for bid, b in sorted(x.bodies.items(), key=lambda kv: str(kv[1]["name"])):
            if not b["count"]:
                continue
            name = b["name"].replace(x.system, "").strip() or b["name"]
            sigs = x.signals(b)
            for i, sg in enumerate(sigs):
                if sg["species"]:
                    life = sg["species"]
                elif sg["genus"] and sg["likely"]:
                    life = f"{sg['genus']}: likely {', '.join(n.split(' ', 1)[-1] for n in sg['likely'][:3])}"
                elif sg["genus"]:
                    life = sg["genus"]
                else:
                    life = "unknown: map with probes to see"
                lo, hi = sg["value"]
                worth = ("" if not hi else cr(hi) if lo == hi else f"{lo / 1e6:.1f}M – {hi / 1e6:.1f}M")
                if not sg["genus"] and not sg["species"]:
                    worth = "map it to see"
                done = sg["samples"]
                rows.append((f"{bid}:{i}", (name if i == 0 else "", f"{i + 1} of {len(sigs)}", life,
                                            "✓ analyzed" if done >= 3 else f"{done}/3" if done else "–", worth),
                             ("good",) if done >= 3 else ("dim",) if not sg["genus"] and not sg["species"] else ()))
        self.fill(self.bio_tv, rows)
        self.fill(self.unsold_tv, [(f"u{i}", (u["species"], u["body"].replace(u.get("system", ""), "").strip() or u["body"],
                                              cr(u["value"])), ()) for i, u in enumerate(reversed(x.unsold))], keep=False)
        bits = []
        if x.unsold:
            bits.append(f"{len(x.unsold)} species ({cr(x.unsold_value)} at standard rates, up to 5× if you were "
                        "first to log them) are lost if you die: sell them at Vista Genomics.")
        if x.lost:
            bits.append(f"Lost on your last death: {len(x.lost)} species.")
        if cur:
            bits.append(f"Samples of {cur['genus']} must be {cur['range']:,} m apart. Worth {cr(cur['value'])}"
                        + (f" ({cur['variant']})" if cur.get("variant") else "") + ".")
        if not x.bodies and not x.unsold and not cur:
            bits.append("Scan a system with the FSS to list planets with life. New to exobiology? Press HOW TO GET STARTED.")
        self.note.configure(text="  ".join(bits))
        self.sub.configure(text=f"Values: Vista Genomics standard payouts")

    def _help(self, tab):
        from .helpwin import show_help
        show_help(self.winfo_toplevel(), "exobio", tab)


# ---- combat ---------------------------------------------------------------------------------
class CombatPanel(EDPage):
    TITLE = "COMBAT"
    HELP_KEY = "combat"

    def build(self):
        from . import finder
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        fr = self.sections(outer, [("session", "THIS SESSION"), ("find", "FIND COMBAT"), ("services", "SERVICES")])
        body = fr["session"]
        self.stats = self.stat_row(body, [("KILLS", "kills"), ("BOUNTIES EARNED", "bounty"), ("COMBAT BONDS", "bonds"),
                                          ("TO HAND IN", "pending"), ("REBUY", "rebuy")])
        cols = tk.Frame(body, bg=ED["bg"])
        cols.pack(fill="both", expand=True)
        left = tk.Frame(cols, bg=ED["bg"], width=460)
        left.pack(side="left", fill="both")
        right = tk.Frame(cols, bg=ED["bg"])
        right.pack(side="right", fill="both", expand=True, padx=(12, 0))
        self.heading(left, "VOUCHERS TO HAND IN, BY FACTION")
        self.vouch_tv = self.table(left, [("fac", "FACTION", 220, "w"), ("b", "BOUNTIES", 110, "e"), ("c", "BONDS", 110, "e")],
                                   height=10)
        tk.Label(left, text="Hand vouchers in at a station of the faction that issued them, or at Interstellar Factors "
                            "(see SERVICES). They're lost if you die.", bg=ED["bg"], fg=ED["dim"], font=self.f(9),
                 anchor="w", justify="left", wraplength=440).pack(fill="x", pady=(4, 0))
        self.heading(right, "KILLS (NEWEST FIRST)")
        self.kill_tv = self.table(right, [("t", "TIME", 70, "w"), ("target", "TARGET", 200, "w"),
                                          ("fac", "FACTION", 200, "w"), ("r", "REWARD", 120, "e")], height=12)
        self.foot = tk.Label(body, text="", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w")
        self.foot.pack(fill="x", pady=(4, 0))
        loc = self.locator(fr["find"], list(finder.COMBAT_SEARCHES),
                           lambda what, ref: finder.search_systems(what, ref),
                           finder.COMBAT_SEARCHES[next(iter(finder.COMBAT_SEARCHES))][2])
        loc["box"].configure(state="readonly")
        loc["box"].bind("<<ComboboxSelected>>", lambda e: loc["hint"].configure(
            text=finder.COMBAT_SEARCHES[loc["var"].get()][2]))
        tk.Label(fr["find"], text="System states: Spansh, from players' data. States change daily, so check the system "
                                  "map before you go.", bg=ED["bg"], fg=ED["faint"], font=self.f(9), anchor="w").pack(
            fill="x", pady=(4, 0))
        sv = fr["services"]
        self.heading(sv, "NEAREST…")
        self.service_buttons(sv, [("INTERSTELLAR FACTORS", "Interstellar Factors Contact"), ("REARM", "Restock"),
                                  ("REPAIR", "Repair"), ("REFUEL", "Refuel"), ("BLACK MARKET", "Black Market")])
        tk.Label(sv, text="Interstellar Factors hand in bounty vouchers from other factions and clear your own fines and "
                          "bounties (for a fee). Results open on the Stations page, ready to open in the galaxy map.",
                 bg=ED["bg"], fg=ED["dim"], font=self.f(10), anchor="w", justify="left", wraplength=1100).pack(
            fill="x", pady=(8, 0))

    def refresh(self):
        c = self.cmdr.combat
        self.stats["kills"].configure(text=f"{len(c.kills):,}")
        self.stats["bounty"].configure(text=cr(c.bounty_total) if c.bounty_total else "–")
        self.stats["bonds"].configure(text=cr(c.bond_total) if c.bond_total else "–")
        pend = sum(v["bounty"] + v["bond"] for v in c.unredeemed.values())
        self.stats["pending"].configure(text=cr(pend) if pend else "–")
        self.stats["rebuy"].configure(text=cr(c.rebuy) if c.rebuy else "–")
        self.fill(self.vouch_tv, [(f, (f, cr(v["bounty"]) if v["bounty"] else "", cr(v["bond"]) if v["bond"] else ""), ())
                                  for f, v in sorted(c.unredeemed.items(), key=lambda kv: -(kv[1]["bounty"] + kv[1]["bond"]))])
        self.fill(self.kill_tv, [(f"k{i}", (time.strftime("%H:%M", time.localtime(k["t"])), k["target"], k["faction"],
                                            cr(k["reward"])), ()) for i, k in enumerate(reversed(c.kills[-200:]))], keep=False)
        self.foot.configure(text=f"Interdicted {c.interdicted}×, escaped {c.escaped}×  ·  deaths this session: {c.deaths}")
        self.sub.configure(text="Counting since you loaded the game")


# ---- xeno (Guardian and Thargoid) -------------------------------------------------------------
class AlienPanel(EDPage):
    TITLE = "XENO"
    HELP_KEY = "aliens"
    REFRESH_MS = 5000

    def build(self):
        from . import finder
        self.finder = finder
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        fr = self.sections(outer, [("guardian", "GUARDIAN"), ("thargoid", "THARGOID")])
        outer_pick = self.pick_section
        saved = (getattr(self.ctl, "settings", None) or {}).get("alien_radius")
        self.radius_var = tk.StringVar(value=f"{saved:g}" if saved else "")

        # Guardian: sites on planets, brain trees, and the brokers that take Guardian blueprints
        g = fr["guardian"]
        self.heading(g, "FIND GUARDIAN SITES")
        sites = finder.GUARDIAN_SITES
        self.g_loc = self.locator(g, list(sites), lambda what, ref: self.find_sites(sites, what, ref),
                                  sites[next(iter(sites))][1])
        self._choice_hints(self.g_loc, sites)
        brow = self.g_loc["buttons"]
        self.button(brow, "NEAREST GUARDIAN TECH BROKER", lambda: self.find_broker("guardian")).pack(
            side="left", padx=(18, 0))
        tk.Label(g, text="From Codex entries players have logged (Spansh). Guardian sites are mostly in the Guardian "
                         "area several hundred light years from Sol (the Synuefe sectors among them), so leave the "
                         "distance blank if nothing turns up nearby. Bring an SRV: the ruins, data terminals and "
                         "pylons are on the surface.", bg=ED["bg"], fg=ED["faint"],
                 font=self.f(9), anchor="w", justify="left", wraplength=1100).pack(fill="x", pady=(4, 0))

        # Thargoid: structures, where their ships are, and the non-human signals you've seen
        t = fr["thargoid"]
        tf = self.sections(t, [("sites", "STRUCTURES"), ("ships", "THARGOID SHIPS"), ("seen", "SIGNALS YOU'VE SEEN")])
        self.pick_section = outer_pick
        self.section = "guardian"
        st = finder.THARGOID_SITES
        self.t_loc = self.locator(tf["sites"], list(st), lambda what, ref: self.find_sites(st, what, ref),
                                  st[next(iter(st))][1])
        self._choice_hints(self.t_loc, st)

        sh = tf["ships"]
        tk.Label(sh, text=finder.THREAT_GUIDE + " Systems with Thargoid surface sites, barnacles and wrecks are where "
                                                "their signal sources gather; drop into the Non-Human Signal Sources "
                                                "you see on the FSS or in the navigation panel.",
                 bg=ED["bg"], fg=ED["dim"], font=self.f(10), anchor="w", justify="left", wraplength=1100).pack(
            fill="x", pady=(8, 0))
        ships = finder.THARGOID_SHIP_SEARCHES
        self.s_loc = self.locator(sh, list(ships), lambda what, ref: finder.search_thargoid_ships(
            ref, max_ly=self.radius(), names=ships.get(what)), "Systems near you with Thargoid sites, nearest first.",
            button="FIND SYSTEMS")
        self.s_loc["box"].configure(state="readonly")
        self.heading(sh, "KNOWN THARGOID SYSTEMS")
        arow = tk.Frame(sh, bg=ED["bg"])
        arow.pack(fill="x")
        for name, why in finder.THARGOID_AREAS:
            b = self.button(arow, name.upper(), lambda n=name: self.open_map(n))
            b.pack(side="left", padx=(0, 6))
        tk.Label(sh, text="  ·  ".join(f"{n}: {w}" for n, w in finder.THARGOID_AREAS) + ". Click one to open the galaxy map with it copied.",
                 bg=ED["bg"], fg=ED["faint"], font=self.f(9), anchor="w", justify="left", wraplength=1100).pack(
            fill="x", pady=(4, 0))

        seen = tf["seen"]
        top = tk.Frame(seen, bg=ED["bg"])
        top.pack(fill="x", pady=(10, 4))
        self.button(top, "READ MY JOURNALS", self.load_seen, primary=True).pack(side="left")
        self.seen_hint = tk.Label(top, text="Non-human signal sources from your journals: where you've seen Thargoid "
                                            "signals, and how dangerous they were.", bg=ED["bg"], fg=ED["bright"],
                                  font=self.f(10), anchor="w")
        self.seen_hint.pack(side="left", padx=10)
        self.seen_tv = self.table(seen, [("system", "SYSTEM", 260, "w"), ("threat", "THREAT", 120, "w"),
                                         ("what", "WHAT TO EXPECT", 340, "w"), ("n", "SEEN", 70, "e"),
                                         ("last", "LAST SEEN", 150, "w")], height=12)
        self.seen = []
        b2 = tk.Frame(seen, bg=ED["bg"])
        b2.pack(fill="x", pady=(6, 0))

        def plot_seen():
            i = self.selected(self.seen_tv)
            if i is not None and int(i) < len(self.seen):
                self.open_map(self.seen[int(i)]["system"])
        self.seen_tv.bind("<Double-1>", lambda e: plot_seen())
        self.button(b2, "OPEN GALAXY MAP", plot_seen, primary=True).pack(side="left")

        # one search radius for every locator on the page (blank: any distance), remembered between sessions
        for loc in (self.g_loc, self.t_loc, self.s_loc):
            tk.Label(loc["row"], text="Within", bg=ED["bg"], fg=ED["orange"], font=self.f(10)).pack(
                side="left", padx=(12, 4))
            tk.Entry(loc["row"], textvariable=self.radius_var, width=6, bg=ED["panel"], fg=ED["bright"],
                     insertbackground=ED["bright"], relief="flat", font=self.f(10)).pack(side="left")
            tk.Label(loc["row"], text="ly (blank: any distance)", bg=ED["bg"], fg=ED["dim"], font=self.f(9)).pack(
                side="left", padx=(4, 0))

    def _choice_hints(self, loc, table):
        loc["box"].configure(state="readonly")
        loc["box"].bind("<<ComboboxSelected>>", lambda e: loc["hint"].configure(
            text=table.get(loc["var"].get(), ([], ""))[1]))

    def find_sites(self, table, what, ref):
        names, _hint = table.get(what, ([what], ""))
        return self.finder.search_landmarks(names, ref, max_ly=self.radius(), what=what.lower())

    def find_broker(self, kind):
        from . import finder
        q = finder.Query(broker=kind.title(), label=f"{kind} technology broker")
        if self.shell is not None:
            self.shell.show("finder")
        self.ctl.find(f"nearest {kind} tech broker", query=q)

    def radius(self) -> float | None:
        """The search radius typed in (ly), None for no limit. A valid one is remembered."""
        txt = self.radius_var.get().strip().lower().replace("ly", "").replace(",", "").strip()
        try:
            r = float(txt) if txt else None
        except ValueError:
            r = None
        if r is not None and r <= 0:
            r = None
        settings = getattr(self.ctl, "settings", None)
        if isinstance(settings, dict) and settings.get("alien_radius") != r:
            settings["alien_radius"] = r
            save = getattr(self.ctl, "save_settings", None)
            if save:
                save()
        return r

    def load_seen(self):
        from . import journal as jr
        d = getattr(getattr(self.ctl, "journal", None), "dir", None)
        self.seen_hint.configure(text="Reading your journals…")

        def done(r):
            if isinstance(r, Exception):
                self.seen_hint.configure(text=f"Couldn't read your journals: {r}")
                return
            self.seen = r
            self.fill(self.seen_tv, [(str(i), (s["system"], ", ".join(str(t) for t in s["threats"]) or "?",
                                               threat_text(s["threats"]), s["count"], s["last"][:16].replace("T", " ")),
                                      ("short",) if s["threats"] and max(s["threats"]) >= 6 else ())
                                     for i, s in enumerate(r)], keep=False)
            self.seen_hint.configure(text=f"{len(r)} system{'s' if len(r) != 1 else ''} where you've seen "
                                          "non-human signals, newest first. Double-click one to open the galaxy map with it copied."
                                     if r else "No non-human signal sources in your journals yet.")
        self.run_bg(lambda: jr.nonhuman_sightings(d), done)

    def refresh(self):
        self.sub.configure(text="Guardian ruins and structures · Thargoid sites and ships")


def threat_text(threats) -> str:
    """What a non-human signal source's threat levels mean."""
    if not threats:
        return "Unknown"
    t = max(threats)
    if t <= 3:
        return "Scout debris"
    if t == 4:
        return "Thargoid scouts"
    if t == 5:
        return "Scouts, with human ships"
    if t == 6:
        return "Scouts and a Cyclops interceptor"
    return "Interceptors (Basilisk or bigger): AX weapons only"


# ---- exploration ----------------------------------------------------------------------------
class ExplorationPanel(EDPage):
    TITLE = "EXPLORATION"
    HELP_KEY = "exploration"
    STORE = "neutron_route"

    def build(self):
        from . import finder, routes
        self.routes = routes
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        fr = self.sections(outer, [("system", "THIS SYSTEM"), ("find", "FIND"), ("neutron", "NEUTRON ROUTE"),
                                   ("riches", "ROAD TO RICHES")])
        # this system
        body = fr["system"]
        self.stats = self.stat_row(body, [("BODIES SCANNED", "scanned"), ("WORTH MAPPING", "worth"),
                                          ("FIRST DISCOVERIES (TRIP)", "first"), ("JUMPS (TRIP)", "jumps"),
                                          ("DISTANCE (TRIP)", "dist")])
        self.sys_head = tk.Label(body, text="", bg=ED["bg"], fg=ED["bright"], font=self.f(11, True), anchor="w")
        self.sys_head.pack(fill="x", pady=(8, 2))
        self.body_tv = self.table(body, [("name", "BODY", 150, "w"), ("kind", "TYPE", 230, "w"), ("ls", "LS", 80, "e"),
                                         ("flags", "", 230, "w"), ("worth", "MAP IT?", 220, "w")], height=12)
        self.service_buttons(body, [("NEAREST UNIVERSAL CARTOGRAPHICS", "Universal Cartographics")])
        tk.Label(body, text="Earth-like, water and ammonia worlds and terraformable planets are worth the most, more so "
                            "if you're the first to discover or map them. Map them with probes (detailed surface "
                            "scanner) before you leave. Sell data at Universal Cartographics; it's lost if you die.",
                 bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w", justify="left", wraplength=1100).pack(fill="x", pady=(6, 0))
        # find
        loc = self.locator(fr["find"], list(finder.EXPLORE_SEARCHES), lambda what, ref: finder.search_bodies(what, ref),
                           "Nearest known bodies of a type, or planets with Guardian, Thargoid, geological or biological "
                           "signals. Data: Spansh, from players' scans.")
        loc["box"].configure(state="readonly")
        # neutron route
        self._neutron(fr["neutron"])
        # road to riches (the existing planner, as a tab)
        from .richeswin import RichesPanel
        self.riches = RichesPanel(fr["riches"], self.ctl)
        self.riches.pack(fill="both", expand=True)

    def _neutron(self, parent):
        saved = self.ctl.store.load_data(self.STORE)
        self.nroute = self.routes.from_dict(saved) if saved else None
        self._njob = None
        self._last_sys = None
        row = tk.Frame(parent, bg=ED["bg"])
        row.pack(fill="x", pady=(10, 4))
        self.nvars = {}

        def field(label, key, value, width):
            tk.Label(row, text=label, bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left", padx=(0, 4))
            v = tk.StringVar(value=str(value))
            tk.Entry(row, textvariable=v, width=width, bg=ED["panel"], fg=ED["bright"], insertbackground=ED["orange"],
                     relief="flat", font=self.f(11), highlightthickness=1, highlightbackground=ED["dim"],
                     highlightcolor=ED["orange"]).pack(side="left", padx=(0, 12), ipady=3)
            self.nvars[key] = v
        r = self.nroute
        where = getattr(getattr(self.ctl, "journal", None), "where", None)
        jr = getattr(where, "jump_range", None)
        field("FROM", "from", r.source if r else (self.current_system() or ""), 20)
        field("TO", "to", r.destination if r else "", 20)
        field("JUMP RANGE LY", "range", r.jump_range if r else (f"{jr:.1f}" if jr else "50"), 6)
        field("EFFICIENCY %", "eff", 60, 4)
        self.overcharge = tk.BooleanVar(value=False)
        tk.Checkbutton(row, text="SCO drive (6× boost)", variable=self.overcharge, bg=ED["bg"], fg=ED["orange"],
                       selectcolor=ED["panel"], activebackground=ED["bg"], font=self.f(10)).pack(side="left", padx=(0, 10))
        self.button(row, "PLOT NEUTRON ROUTE", self.plot_neutron, primary=True).pack(side="left")
        self.nstatus = tk.Label(parent, text="", bg=ED["bg"], fg=ED["bright"], font=self.f(11), anchor="w", justify="left",
                                wraplength=1100)
        self.nstatus.pack(fill="x", pady=(4, 2))
        self.n_tv = self.table(parent, [("n", "#", 40, "e"), ("sys", "SYSTEM", 300, "w"), ("ns", "NEUTRON", 80, "center"),
                                        ("jumps", "JUMPS", 70, "e"), ("ly", "LY", 90, "e"), ("left", "LY LEFT", 110, "e")],
                               height=12)
        self.n_tv.tag_configure("next", foreground=ED["bright"])
        self.n_tv.bind("<Double-1>", lambda e: self.plot_waypoint(False))
        b = tk.Frame(parent, bg=ED["bg"])
        b.pack(fill="x", pady=(6, 0))
        self.button(b, "GALAXY MAP: NEXT STOP", lambda: self.plot_waypoint(True), primary=True).pack(side="left")
        self.button(b, "GALAXY MAP: SELECTED", lambda: self.plot_waypoint(False)).pack(side="left", padx=6)
        self.button(b, "COPY SYSTEM NAME", self.copy_waypoint).pack(side="left")
        self.button(b, "CLEAR ROUTE", self.clear_neutron).pack(side="right")
        tk.Label(parent, text="Fly through a neutron star's jet cone to supercharge your FSD: the next jump goes 4× as "
                              "far (6× with an SCO drive). Each supercharge wears your FSD a little, so carry an AFMU. "
                              "Waypoints tick off as you arrive. Route: Spansh's neutron plotter.", bg=ED["bg"],
                 fg=ED["dim"], font=self.f(9), anchor="w", justify="left", wraplength=1100).pack(fill="x", pady=(6, 0))
        self.show_neutron()

    def plot_neutron(self):
        if self._njob is not None:
            return
        try:
            jr = float(self.nvars["range"].get())
            eff = int(self.nvars["eff"].get())
        except ValueError:
            self.nstatus.configure(text="Jump range and efficiency must be numbers.")
            return
        src, dst = self.nvars["from"].get().strip(), self.nvars["to"].get().strip()
        self._njob = True
        self.nstatus.configure(text=f"Asking Spansh for a neutron route from {src} to {dst}…")
        oc = bool(self.overcharge.get())
        self.run_bg(lambda: self.routes.plan_neutron(src, dst, jr, eff, oc), self._neutron_done)

    def _neutron_done(self, r):
        self._njob = None
        if isinstance(r, Exception) or r.error:
            self.nstatus.configure(text=str(r) if isinstance(r, Exception) else r.error)
            return
        self.nroute = r
        self.ctl.store.save_data(self.STORE, self.routes.to_dict(r))
        self.ctl.log(f"Neutron route: {r.source} → {r.destination}, {r.total_jumps} jumps.", "good")
        self.show_neutron()

    def show_neutron(self):
        r = self.nroute
        if not r:
            self.fill(self.n_tv, [])
            self.nstatus.configure(text="Plot a route to see the neutron stars to fly through, in order.")
            return
        nxt = r.next_stop
        self.fill(self.n_tv, [(str(i), (i, w.system, "★" if w.neutron else "", w.jumps, f"{w.distance_jumped:,.0f}",
                                        f"{w.distance_left:,.0f}"),
                               ("dim",) if w.done else (("next",) if w is nxt else ()))
                              for i, w in enumerate(r.waypoints)])
        done = sum(1 for w in r.waypoints[1:] if w.done)
        self.nstatus.configure(text=f"{r.source} → {r.destination}  ·  {r.distance:,.0f} ly  ·  {r.total_jumps} jumps  ·  "
                               f"{done} of {len(r.waypoints) - 1} stops done" + (f"  ·  next: {nxt.system}" if nxt else ""))

    def _waypoint(self, nxt):
        if not self.nroute:
            return None
        if nxt:
            return self.nroute.next_stop
        return self.picked(self.n_tv, self.nroute.waypoints)

    def plot_waypoint(self, nxt):
        w = self._waypoint(nxt)
        if w:
            self.open_map(w.system)

    def copy_waypoint(self):
        from . import keys
        w = self._waypoint(False) or self._waypoint(True)
        if w:
            keys.set_clipboard(w.system)

    def clear_neutron(self):
        self.nroute = None
        self.ctl.store.clear_data(self.STORE)
        self.show_neutron()

    def on_show(self):
        super().on_show()
        if hasattr(self, "riches") and hasattr(self.riches, "on_show"):
            self.riches.on_show()

    def refresh(self):
        x = self.cmdr.exploration
        sysname = x.system or self.current_system()
        if self.nroute and sysname and sysname != self._last_sys:
            if self.nroute.arrived(sysname):
                self.ctl.store.save_data(self.STORE, self.routes.to_dict(self.nroute))
            self.show_neutron()
        self._last_sys = sysname
        bodies = sorted(x.bodies.values(), key=lambda b: b["ls"])
        worth = [b for b in bodies if C.Exploration.worth(b)]
        self.stats["scanned"].configure(text=f"{len(bodies)}" + (f" / {x.body_count}" if x.body_count else ""))
        self.stats["worth"].configure(text=f"{sum(1 for b in worth if not b['mapped'])} to map" if worth else "–")
        self.stats["first"].configure(text=f"{x.first_discoveries:,}")
        self.stats["jumps"].configure(text=f"{x.jumps:,}")
        self.stats["dist"].configure(text=f"{x.distance:,.0f} ly")
        self.sys_head.configure(text=f"BODIES IN {sysname.upper()}" + ("  (all found)" if x.all_found else "")
                                if sysname else "BODIES")
        rows = []
        for i, b in enumerate(bodies):
            flags = ", ".join(f for f in (("undiscovered" if not b["discovered"] else ""),
                                          ("unmapped" if b["planet"] and not b["was_mapped"] else ""),
                                          ("landable" if b["landable"] else ""),
                                          ("terraformable" if b["terraformable"] else "")) if f)
            w = C.Exploration.worth(b)
            rows.append((f"b{i}", ((b["name"].replace(sysname, "").strip() or b["name"]), b["kind"], f"{b['ls']:,.0f}",
                                   flags, ("✓ mapped" if b["mapped"] else w)),
                         ("good",) if w and not b["mapped"] else (("dim",) if b["mapped"] else ())))
        self.fill(self.body_tv, rows, keep=False)
        self.sub.configure(text="From your scans: honk, then use the FSS")
