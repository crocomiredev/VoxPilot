"""Commander pages, styled like Elite's panels: engineering materials, mining, earnings, fleet carrier and
colonisation. They read VoxPilot's journal tracker (commander.py) and refresh themselves while visible.
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import commander as C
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

    def find_commodity(self, name, selling, label):
        from . import finder
        q = finder.Query(commodity=name, selling=selling, best_price=selling, label=label)
        if self.shell is not None:
            self.shell.show("finder")
        self.ctl.find(label, query=q)

    def plot_to(self, system, station=""):
        from . import finder
        if not system:
            return
        st = finder.Station(name=station, system=system, distance=0.0, arrival=None, kind="", pad="?")
        self.ctl.plot_course(st, from_click=True)


# ---- engineering materials -----------------------------------------------------------------
class MaterialsPanel(EDPage):
    TITLE = "ENGINEERING MATERIALS"
    STORE = "engineering"

    def build(self):
        from . import loadout as L
        self.L = L
        saved = self.ctl.store.load_data(self.STORE) or {}
        self.wishes = [w for w in saved.get("wishes", []) if w.get("blueprint") in L.data()["blueprints"]]
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(6, 10))
        left = tk.Frame(body, bg=ED["bg"])
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg=ED["bg"], width=420)
        right.pack(side="right", fill="both", padx=(12, 0))

        # wish list
        self.heading(left, "BLUEPRINTS YOU WANT")
        row = tk.Frame(left, bg=ED["bg"])
        row.pack(fill="x", pady=(0, 4))
        groups = L.data()["groups"]
        self.types = sorted([(g, "Armour" if g == "bh" else groups.get(g, g)) for g in L.data()["blueprints_for"]],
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
                                           "Armour" if w.get("grp") == "bh" else groups.get(w.get("grp"), ""),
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

    def build(self):
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(0, 10))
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
        names = sorted(set(mi.refined) | {n for n in hold if n in mi.refined})
        rows = []
        for n in sorted(names, key=lambda n: -mi.refined.get(n, 0)):
            share, count = mi.target_share(n)
            rows.append((n, (n, mi.refined.get(n, 0), hold.get(n, 0), f"{share:.1f}%" if count else "–"), ()))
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
    REFRESH_MS = 2000

    def build(self):
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(0, 10))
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
        mins = int((time.time() - s.started) // 60)
        self.sub.configure(text=f"Since {time.strftime('%H:%M', time.localtime(s.started))} ({mins // 60}h {mins % 60:02d}m)"
                           + (f"  ·  balance at load {cr(s.credits)}" if s.credits is not None else ""))

    def reset(self):
        self.cmdr.session.reset()
        self.cmdr.version += 1


# ---- fleet carrier -------------------------------------------------------------------------
class CarrierPanel(EDPage):
    TITLE = "FLEET CARRIER"

    def build(self):
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self.stats = self.stat_row(body, [("LOCATION", "where"), ("TRITIUM", "fuel"), ("JUMP", "jump"),
                                          ("BALANCE", "bal"), ("FREE SPACE", "space")])
        self.fuel_cv = tk.Canvas(body, height=16, bg=ED["bg"], highlightthickness=0)
        self.fuel_cv.pack(fill="x", pady=(2, 6))
        row = tk.Frame(body, bg=ED["bg"])
        row.pack(fill="x")
        self.button(row, "PLOT COURSE TO CARRIER", self.plot, primary=True).pack(side="left")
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
            self.plot_to(c.system, c.callsign)

    def copy(self):
        from . import keys
        if self.cmdr.carrier.system:
            keys.set_clipboard(self.cmdr.carrier.system)


# ---- colonisation --------------------------------------------------------------------------
class ColonyPanel(EDPage):
    TITLE = "COLONISATION"

    def build(self):
        body = tk.Frame(self, bg=ED["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(6, 10))
        row = tk.Frame(body, bg=ED["bg"])
        row.pack(fill="x")
        tk.Label(row, text="CONSTRUCTION SITE", bg=ED["bg"], fg=ED["mid"], font=self.f(10, True)).pack(side="left")
        self.site_var = tk.StringVar()
        self.site_box = ttk.Combobox(row, textvariable=self.site_var, state="readonly", width=50)
        self.site_box.pack(side="left", padx=6)
        self.site_box.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        self.stats = self.stat_row(body, [("PROGRESS", "prog"), ("TONNES STILL NEEDED", "left"),
                                          ("IN YOUR HOLD", "hold"), ("TRIPS LEFT", "trips")])
        self.bar = tk.Canvas(body, height=18, bg=ED["bg"], highlightthickness=0)
        self.bar.pack(fill="x", pady=(0, 6))
        self.tv = self.table(body, [("name", "COMMODITY", 260, "w"), ("req", "REQUIRED", 100, "e"),
                                    ("done", "DELIVERED", 100, "e"), ("left", "STILL NEEDED", 110, "e"),
                                    ("hold", "IN HOLD", 90, "e")], height=14)
        row2 = tk.Frame(body, bg=ED["bg"])
        row2.pack(fill="x", pady=(8, 0))
        self.button(row2, "WHERE TO BUY", self.where_to_buy, primary=True).pack(side="left")
        self.button(row2, "PLOT COURSE TO SITE", self.plot).pack(side="left", padx=6)
        tk.Label(body, text="Dock at a construction site in Elite to load its list. Deliveries update as you "
                            "make them.", bg=ED["bg"], fg=ED["dim"], font=self.f(9), anchor="w").pack(fill="x", pady=(4, 0))
        self._sites = []

    def _site(self):
        col = self.cmdr.colony
        name = self.site_var.get()
        mid = next((m for m, label in self._sites if label == name), None)
        return col.depots.get(mid) if mid is not None else None

    def refresh(self):
        col = self.cmdr.colony
        sites = sorted(col.depots.items(), key=lambda kv: (kv[1]["complete"], -kv[1]["updated"]))
        self._sites = [(mid, f"{d['name'] or 'Construction site'}  ·  {d['system'] or '?'}"
                             + ("  (complete)" if d["complete"] else "  (failed)" if d["failed"] else ""))
                       for mid, d in sites]
        self.site_box.configure(values=[lab for _m, lab in self._sites])
        if self._sites and self.site_var.get() not in [lab for _m, lab in self._sites]:
            self.site_var.set(self._sites[0][1])
        d = self._site()
        hold = self.cmdr.cargo
        if not d:
            self.sub.configure(text="No construction sites in your journal yet")
            self.fill(self.tv, [])
            return
        left = sum(max(0, r["required"] - r["provided"]) for r in d["resources"])
        held = sum(min(hold.get(r["name"], 0), max(0, r["required"] - r["provided"])) for r in d["resources"])
        cap = self.cmdr.cargo_capacity
        self.stats["prog"].configure(text=f"{d['progress'] * 100:.1f}%")
        self.stats["left"].configure(text=f"{left:,} t")
        self.stats["hold"].configure(text=f"{held:,} t")
        self.stats["trips"].configure(text=f"{-(-max(0, left - held) // cap):,}" if cap else "–")
        w = max(50, self.bar.winfo_width())
        self.bar.delete("all")
        self.bar.create_rectangle(0, 2, w - 1, 16, outline=ED["faint"], fill=ED["bg"])
        self.bar.create_rectangle(1, 3, 1 + (w - 3) * min(1.0, d["progress"]), 15, outline="", fill=ED["orange"])
        rows = []
        for r in sorted(d["resources"], key=lambda r: -(r["required"] - r["provided"])):
            need = max(0, r["required"] - r["provided"])
            rows.append((r["name"], (r["name"], f"{r['required']:,}", f"{r['provided']:,}", f"{need:,}" if need else "✓",
                                     f"{hold.get(r['name'], 0):,}" if hold.get(r["name"]) else ""),
                         ("dim",) if not need else (("good",) if hold.get(r["name"]) else ())))
        self.fill(self.tv, rows)
        self.sub.configure(text=f"{d['name'] or 'Construction site'} in {d['system'] or '?'}")

    def where_to_buy(self):
        name = self.selected(self.tv)
        d = self._site()
        if not name and d:
            name = next((r["name"] for r in d["resources"] if r["required"] > r["provided"]), None)
        if not name:
            return
        self.find_commodity(name, False, f"{name} to buy")

    def plot(self):
        d = self._site()
        if d and d["system"]:
            self.plot_to(d["system"], d["name"])
