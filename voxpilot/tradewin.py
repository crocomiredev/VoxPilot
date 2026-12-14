"""Trade route page: plan a multi-hop trade route with Spansh, then follow it hop by hop."""
from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import ttk

from . import trade as T
from .commanderwin import EDPage, cr
from .crewboard import ED

STORE = "trade_route"


class TradePanel(EDPage):
    TITLE = "TRADE"
    HELP_KEY = "trade"

    def build(self):
        saved = self.ctl.store.load_data(STORE)
        self.route: T.Route | None = T.from_dict(saved) if saved else None
        self._job = None
        self._docked = None
        st = self.route.settings if self.route else T.Settings()
        outer = tk.Frame(self, bg=ED["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        fr = self.sections(outer, [("route", "ROUTE PLANNER"), ("goods", "COMMODITY FINDER")])
        self._commodity_finder(fr["goods"])
        R = fr["route"]
        form = tk.Frame(R, bg=ED["bg"])
        form.pack(fill="x", pady=(10, 4))
        self.vars = {}

        def field(row, label, key, value, width=10):
            tk.Label(row, text=label, bg=ED["bg"], fg=ED["mid"], font=self.f(9, True)).pack(side="left", padx=(0, 4))
            v = tk.StringVar(value=str(value))
            tk.Entry(row, textvariable=v, width=width, bg=ED["panel"], fg=ED["bright"], insertbackground=ED["orange"],
                     relief="flat", font=self.f(11), highlightthickness=1, highlightbackground=ED["dim"],
                     highlightcolor=ED["orange"]).pack(side="left", padx=(0, 12), ipady=3)
            self.vars[key] = v

        r1 = tk.Frame(form, bg=ED["bg"])
        r1.pack(fill="x", pady=2)
        field(r1, "FROM SYSTEM", "system", st.system, 22)
        field(r1, "STATION", "station", st.station, 26)
        self.button(r1, "USE WHERE I'M DOCKED", self.use_docked).pack(side="left")
        r2 = tk.Frame(form, bg=ED["bg"])
        r2.pack(fill="x", pady=2)
        field(r2, "HOPS", "max_hops", st.max_hops, 4)
        field(r2, "MAX LY PER HOP", "max_hop_distance", st.max_hop_distance, 6)
        field(r2, "CARGO T", "max_cargo", st.max_cargo, 6)
        field(r2, "CAPITAL CR", "starting_capital", st.starting_capital, 12)
        field(r2, "MAX LS FROM STAR", "max_system_distance", st.max_system_distance, 8)
        field(r2, "PRICES UP TO (DAYS)", "max_price_age_days", st.max_price_age_days, 4)
        r3 = tk.Frame(form, bg=ED["bg"])
        r3.pack(fill="x", pady=(4, 2))
        self.flags = {}
        for key, label in (("large_pad", "Large pad"), ("planetary", "Planetary ports"),
                           ("player_owned", "Fleet carriers"), ("prohibited", "Prohibited goods"),
                           ("permit", "Permit systems"), ("unique", "No repeat stations")):
            v = tk.BooleanVar(value=bool(getattr(st, key)))
            tk.Checkbutton(r3, text=label, variable=v, bg=ED["bg"], fg=ED["orange"], selectcolor=ED["panel"],
                           activebackground=ED["bg"], activeforeground=ED["bright"], font=self.f(10)).pack(
                side="left", padx=(0, 10))
            self.flags[key] = v
        self.plan_btn = self.button(r3, "PLAN ROUTE", self.plan, primary=True)
        self.plan_btn.pack(side="right")

        self.status = tk.Label(R, text="", bg=ED["bg"], fg=ED["bright"], font=self.f(11), anchor="w", justify="left",
                               wraplength=1100)
        self.status.pack(fill="x", pady=(4, 2))
        mid = tk.Frame(R, bg=ED["bg"])
        mid.pack(fill="both", expand=True)
        self.tv = self.table(mid, [("n", "#", 34, "e"), ("from", "BUY AT", 250, "w"), ("goods", "BUY", 300, "w"),
                                   ("to", "SELL AT", 250, "w"), ("ly", "LY", 60, "e"), ("profit", "PROFIT", 130, "e"),
                                   ("total", "RUNNING TOTAL", 140, "e")], height=12)
        self.tv.tag_configure("next", foreground=ED["bright"])
        self.tv.bind("<Double-1>", lambda e: self.plot_selected())
        bot = tk.Frame(R, bg=ED["bg"])
        bot.pack(fill="x", pady=(8, 4))
        self.button(bot, "GALAXY MAP: NEXT STOP", self.plot_next, primary=True).pack(side="left")
        self.button(bot, "GALAXY MAP: SELECTED", self.plot_selected).pack(side="left", padx=6)
        self.button(bot, "COPY SYSTEM NAME", self.copy).pack(side="left")
        self.button(bot, "CLEAR ROUTE", self.clear).pack(side="right")
        tk.Label(R, text="Route data: Spansh (spansh.co.uk), from players' market data. Prices move: check them "
                            "before you buy. Planning can take a minute or two.", bg=ED["bg"], fg=ED["faint"],
                 font=self.f(9), anchor="w").pack(fill="x", pady=(0, 4))
        if not st.system:
            self.use_docked(quiet=True)
        self.show_route()

    def _commodity_finder(self, parent):
        from . import finder
        self.heading(parent, "BUY OR SELL A COMMODITY")
        row = tk.Frame(parent, bg=ED["bg"])
        row.pack(fill="x", pady=(4, 0))
        self.goods_var = tk.StringVar(value="Gold")
        ttk.Combobox(row, textvariable=self.goods_var, width=30, values=sorted(finder.COMMODITIES)).pack(side="left")
        self.button(row, "WHERE TO BUY (CHEAPEST)", lambda: self._goods(False), primary=True).pack(side="left", padx=8)
        self.button(row, "WHERE TO SELL (BEST PRICE)", lambda: self._goods(True), primary=True).pack(side="left")
        tk.Label(parent, text="Searches nearby markets on the Stations page, best price first, with stock or demand and "
                              "how old the prices are. From there you can open it in the galaxy map.", bg=ED["bg"], fg=ED["dim"],
                 font=self.f(10), anchor="w", justify="left", wraplength=1100).pack(fill="x", pady=(6, 0))
        self.heading(parent, "IN YOUR HOLD")
        self.hold_tv = self.table(parent, [("name", "COMMODITY", 260, "w"), ("t", "TONNES", 90, "e")], height=8)
        self.hold_tv.bind("<Double-1>", lambda e: self._goods(True, self.selected(self.hold_tv)))
        tk.Label(parent, text="Double-click something in your hold to find the best place to sell it.", bg=ED["bg"],
                 fg=ED["dim"], font=self.f(10), anchor="w").pack(fill="x", pady=(4, 0))

    def _goods(self, selling, name=None):
        from . import finder
        name = (name or self.goods_var.get()).strip()
        if not name:
            return
        q = finder.Query(commodity=name, selling=selling, best_price=True,
                         label=f"the best price for {name}" if selling else f"the cheapest {name}")
        if self.shell is not None:
            self.shell.show("finder")
        self.ctl.find(q.label, query=q)

    def live(self):
        return self._job is not None

    # ---- form
    def use_docked(self, quiet=False):
        d = self.cmdr.docked
        if d:
            self.vars["station"].set(d[0])
            self.vars["system"].set(d[1])
        elif not quiet:
            self.status.configure(text="You're not docked (as far as Elite's journal says). Type a system and station.")
        if self.cmdr.cargo_capacity and quiet:
            self.vars["max_cargo"].set(str(self.cmdr.cargo_capacity))
        if self.cmdr.credits and quiet:
            self.vars["starting_capital"].set(str(self.cmdr.credits))

    def settings(self) -> T.Settings | None:
        try:
            st = T.Settings(system=self.vars["system"].get().strip(), station=self.vars["station"].get().strip(),
                            max_hops=int(self.vars["max_hops"].get()), max_hop_distance=float(self.vars["max_hop_distance"].get()),
                            max_cargo=int(self.vars["max_cargo"].get()),
                            starting_capital=int(str(self.vars["starting_capital"].get()).replace(",", "")),
                            max_system_distance=int(self.vars["max_system_distance"].get()),
                            max_price_age_days=int(self.vars["max_price_age_days"].get()))
        except ValueError:
            self.status.configure(text="Numbers only in hops, light years, cargo, capital, light seconds and days.")
            return None
        for k, v in self.flags.items():
            setattr(st, k, bool(v.get()))
        return st

    # ---- planning (in the background; Spansh is slow)
    def plan(self):
        if self._job is not None:
            return
        st = self.settings()
        if not st:
            return
        self._job = {"done": None, "started": time.time()}
        self.status.configure(text=f"Asking Spansh for a route from {st.station}, {st.system}… this can take a minute or two.")
        job = self._job

        def work():
            job["done"] = T.plan(st)
        threading.Thread(target=work, daemon=True, name="trade").start()
        self.after(500, self._wait)

    def _wait(self):
        job = self._job
        if job is None:
            return
        if job["done"] is None:
            secs = int(time.time() - job["started"])
            self.status.configure(text=f"Spansh is planning the route… {secs}s")
            self.after(1000, self._wait)
            return
        self._job = None
        route = job["done"]
        if route.error:
            self.status.configure(text=route.error)
            self.ctl.log(f"Trade route: {route.error}", "warn")
            return
        self.route = route
        self.ctl.store.save_data(STORE, T.to_dict(route))
        self.ctl.log(f"💰 Trade route: {len(route.hops)} hops, {cr(route.total)} profit.", "good")
        self.show_route()

    # ---- the route
    def show_route(self):
        r = self.route
        if not r or not r.hops:
            self.fill(self.tv, [])
            if not self._job:
                self.status.configure(text="Plan a route from where you're docked. Each hop says what to buy, where "
                                           "to sell it and the profit.")
            return
        nxt = r.next_hop
        rows = []
        for i, h in enumerate(r.hops):
            goods = ", ".join(f"{g.amount} t {g.name} @ {g.buy:,}→{g.sell:,}" for g in h.goods)
            tags = ("dim",) if h.done else (("next",) if h is nxt else ())
            rows.append((str(i), (i + 1, f"{h.from_station} · {h.from_system}", goods, f"{h.to_station} · {h.to_system}",
                                  f"{h.distance:.1f}", cr(h.profit), cr(h.cumulative)), tags))
        self.fill(self.tv, rows)
        done = sum(1 for h in r.hops if h.done)
        self.status.configure(text=f"{len(r.hops)} hops  ·  {cr(r.total)} total profit  ·  {done} done" +
                              (f"  ·  next: sell at {nxt.to_station}, {nxt.to_system}" if nxt else "  ·  route complete"))

    def refresh(self):
        d = self.cmdr.docked
        if d and d != self._docked and self.route:
            if self.route.arrived(*d):
                self.ctl.store.save_data(STORE, T.to_dict(self.route))
                self.ctl.log(f"💰 Trade route: arrived at {d[0]}.", "good")
        self._docked = d
        if self._job is None:
            self.show_route()
        self.fill(self.hold_tv, [(n, (n, t), ()) for n, t in sorted(self.cmdr.cargo.items()) if t])

    def _hop(self, which):
        if not self.route or not self.route.hops:
            return None
        if which == "next":
            return self.route.next_hop
        i = self.selected(self.tv)
        return self.route.hops[int(i)] if i is not None else None

    def plot_next(self):
        h = self._hop("next")
        if h:
            self.open_map(h.to_system, h.to_station)

    def plot_selected(self):
        h = self._hop("sel")
        if h:
            self.open_map(h.to_system, h.to_station)

    def copy(self):
        from . import keys
        h = self._hop("sel") or self._hop("next")
        if h:
            keys.set_clipboard(h.to_system)

    def clear(self):
        self.route = None
        self.ctl.store.clear_data(STORE)
        self.show_route()
