"""Ship HUD colour editor window, with a live Elite-style preview.

PERFORMANCE: this only edits Elite's own colour setting (GraphicsConfigurationOverride.xml),
which Elite applies to its HUD whether or not you customise it. VoxPilot injects nothing,
installs no DLLs or shader mods into the game folder, and runs nothing in the game, so the
frame rate is unaffected. (Shader-injection mods such as EDHM hook the renderer, which is
what can cost frames.)
"""
from __future__ import annotations

import math
import random
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, messagebox, ttk

from . import hudcolor as hc
from .crewboard import ED, mix
from .theme import C


def _ship(cv, cx, cy, sc, colr, width=1):
    """A wireframe ship hologram (generic, not any real ship)."""
    pts = [(0, -1.0), (0.32, -0.2), (0.95, 0.35), (0.3, 0.55), (0.18, 0.9), (-0.18, 0.9), (-0.3, 0.55), (-0.95, 0.35),
           (-0.32, -0.2)]
    flat = [v for x, y in pts for v in (cx + x * sc, cy + y * sc * 0.7)]
    cv.create_polygon(*flat, outline=colr, fill="", width=width)
    cv.create_line(cx, cy - sc * 0.7, cx, cy + sc * 0.63, fill=colr)
    cv.create_line(cx - sc * 0.95, cy + sc * 0.245, cx + sc * 0.95, cy + sc * 0.245, fill=colr)


def draw_preview(cv, matrix, w: float, h: float, font=lambda size, bold=False: ("Segoe UI", size)):
    """A mock of Elite's cockpit HUD, laid out like the real one, in the colours this matrix gives:
    nav panel (left), reticle, scanner (centre bottom), target panel and own-ship panel with
    shields either side, throttle (far left) and power distributor (far right)."""
    col = {k: hc.to_hex(hc.transform(v, matrix)) for k, v in hc.SAMPLES.items()}
    dim = lambda c, t=0.55: mix(c, "#000000", t)
    hud, shield, hostile, friend = col["hud"], col["shield"], col["hostile"], col["friendly"]
    cv.delete("all")
    cv.create_rectangle(0, 0, w, h, fill="#010104", outline="")
    rnd = random.Random(7)
    for _ in range(90):
        x, y = rnd.random() * w, rnd.random() * h * 0.6
        s = rnd.choice((1, 1, 1, 2))
        cv.create_rectangle(x, y, x + s, y + s, fill=rnd.choice(("#7c818c", "#cfd5e0", "#4b505e")), outline="")
    # canopy frame (cockpit struts) and dashboard
    cv.create_polygon(0, h * 0.62, w * 0.2, h * 0.58, w * 0.8, h * 0.58, w, h * 0.62, w, h, 0, h, fill="#07080b",
                      outline="#15171d")
    cv.create_line(0, h * 0.05, w * 0.14, h * 0.58, fill="#16181e", width=6)
    cv.create_line(w, h * 0.05, w * 0.86, h * 0.58, fill="#16181e", width=6)
    # --- left holo panel (Navigation), angled like the real one
    x0, y0, x1, y1 = w * 0.03, h * 0.08, w * 0.36, h * 0.5
    sk = 14
    cv.create_polygon(x0, y0, x1, y0 + sk, x1, y1 + sk, x0, y1, fill=dim(hud, 0.92), outline=dim(hud, 0.2))
    tabs = ["NAVIGATION", "TRANSACTIONS", "CONTACTS"]
    tx = x0 + 4
    for i, t in enumerate(tabs):
        tw = len(t) * 5.2 + 8
        if i == 0:
            cv.create_rectangle(tx, y0 + 4, tx + tw, y0 + 17, fill=hud, outline="")
        cv.create_text(tx + 4, y0 + 10.5, text=t, anchor="w", fill="#050200" if i == 0 else dim(hud, 0.35),
                       font=font(6, True))
        tx += tw + 3
    for i, t in enumerate(["SOL", "ALPHA CENTAURI", "BARNARD'S STAR", "WOLF 359", "LUHMAN 16", "SIRIUS"]):
        y = y0 + 30 + i * 15 + (i * sk / 12)
        if i == 1:
            cv.create_rectangle(x0 + 4, y - 6, x1 - 6, y + 7, fill=hud, outline="")
            cv.create_text(x0 + 9, y, text=t, anchor="w", fill="#050200", font=font(7, True))
            cv.create_text(x1 - 10, y, text="4.4 LY", anchor="e", fill="#050200", font=font(7, True))
        else:
            cv.create_text(x0 + 9, y, text=t, anchor="w", fill=hud, font=font(7))
            cv.create_text(x1 - 10, y, text=f"{3 + i * 2.1:.1f} LY", anchor="e", fill=dim(hud, 0.3), font=font(7))
    # --- reticle, target and compass
    cx, cy = w * 0.55, h * 0.3
    cv.create_oval(cx - 20, cy - 20, cx + 20, cy + 20, outline=dim(hud, 0.5))
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        cv.create_line(cx + dx * 26, cy + dy * 26, cx + dx * 36, cy + dy * 36, fill=hud, width=2)
    hx, hy = w * 0.66, h * 0.2
    for (ax, ay) in ((-1, -1), (1, -1), (-1, 1), (1, 1)):   # target brackets
        cv.create_line(hx + ax * 12, hy + ay * 12, hx + ax * 12, hy + ay * 6, fill=hostile, width=2)
        cv.create_line(hx + ax * 12, hy + ay * 12, hx + ax * 6, hy + ay * 12, fill=hostile, width=2)
    cv.create_text(hx + 16, hy - 8, text="PYTHON  WANTED", anchor="w", fill=hostile, font=font(7, True))
    cv.create_text(hx + 16, hy + 3, text="2.1 KM", anchor="w", fill=dim(hostile, 0.3), font=font(7))
    ccx, ccy = w * 0.36, h * 0.66                            # compass
    cv.create_oval(ccx - 11, ccy - 11, ccx + 11, ccy + 11, outline=hud)
    cv.create_oval(ccx + 2, ccy - 6, ccx + 7, ccy - 1, fill=hud, outline="")
    # --- scanner
    rx, ry, rw, rh = w * 0.5, h * 0.82, w * 0.15, h * 0.1
    cv.create_oval(rx - rw, ry - rh, rx + rw, ry + rh, outline=hud)
    for k in (0.66, 0.33):
        cv.create_oval(rx - rw * k, ry - rh * k, rx + rw * k, ry + rh * k, outline=dim(hud, 0.55))
    cv.create_line(rx - rw, ry, rx + rw, ry, fill=dim(hud, 0.6))
    cv.create_line(rx, ry - rh, rx, ry + rh, fill=dim(hud, 0.6))
    cv.create_polygon(rx, ry - 4, rx + 3, ry + 3, rx - 3, ry + 3, fill=hud, outline="")
    for dx, dy, kind, shape in ((-0.45, -0.35, hostile, "tri"), (0.3, 0.25, friend, "sq"), (0.55, -0.45, hud, "sq"),
                                (-0.15, 0.55, col["white"], "sq"), (0.1, -0.7, hud, "sq")):
        x, y = rx + dx * rw, ry + dy * rh
        stem = 12 if dy < 0 else -8
        cv.create_line(x, y, x, y - stem, fill=kind)
        if shape == "tri":
            cv.create_polygon(x, y - stem - 6, x + 4, y - stem + 1, x - 4, y - stem + 1, fill=kind, outline="")
        else:
            cv.create_rectangle(x - 3, y - stem - 3, x + 3, y - stem + 3, fill=kind, outline="")
    # --- target panel (left of scanner): hologram, shields, hull
    tx, ty = w * 0.27, h * 0.82
    _ship(cv, tx, ty, 22, dim(hostile, 0.25))
    for i, r in enumerate((34, 29)):
        cv.create_arc(tx - r, ty - r, tx + r, ty + r, start=30, extent=300, style="arc", outline=shield, width=2)
    cv.create_rectangle(tx - 34, ty + 30, tx + 34, ty + 34, outline=dim(hud, 0.4))
    cv.create_rectangle(tx - 34, ty + 30, tx + 12, ty + 34, fill=hud, outline="")
    cv.create_text(tx - 34, ty - 40, text="TARGET", anchor="w", fill=hud, font=font(6, True))
    # --- own ship panel (right of scanner): hologram, shields, heat, fuel
    ox, oy = w * 0.73, h * 0.82
    _ship(cv, ox, oy, 22, hud)
    for i, r in enumerate((34, 29, 24)):
        cv.create_arc(ox - r, oy - r, ox + r, oy + r, start=0, extent=360 - i * 40, style="arc", outline=shield,
                      width=2)
    for i in range(10):  # heat
        cv.create_rectangle(ox + 44, oy + 24 - i * 5, ox + 50, oy + 27 - i * 5,
                            fill=hud if i < 4 else dim(hud, 0.85), outline="")
    for i in range(6):   # fuel
        cv.create_rectangle(ox - 34 + i * 12, oy + 32, ox - 25 + i * 12, oy + 36, fill=hud if i < 5 else dim(hud, 0.85),
                            outline="")
    # --- throttle (far left) and power distributor (far right)
    sx0, sy0, sy1 = w * 0.12, h * 0.66, h * 0.96
    cv.create_rectangle(sx0, sy0, sx0 + 8, sy1, outline=dim(hud, 0.4))
    cv.create_rectangle(sx0, sy0 + (sy1 - sy0) * 0.35, sx0 + 8, sy0 + (sy1 - sy0) * 0.6, fill=dim(shield, 0.45), outline="")
    cv.create_rectangle(sx0 + 1, sy0 + (sy1 - sy0) * 0.45, sx0 + 7, sy1 - 1, fill=hud, outline="")
    cv.create_text(sx0 + 4, sy1 + 2, text="SPD", anchor="n", fill=dim(hud, 0.3), font=font(6, True))
    for j, (lab, n) in enumerate((("SYS", 2), ("ENG", 4), ("WEP", 2))):
        px = w * 0.855 + j * 22
        for i in range(4):
            y = h * 0.93 - i * 7
            cv.create_rectangle(px, y, px + 10, y + 4, fill=hud if i < n else dim(hud, 0.82), outline="")
        cv.create_text(px + 5, h * 0.955, text=lab, anchor="n", fill=dim(hud, 0.3), font=font(6, True))
    # wing & status
    cv.create_text(w * 0.03, h * 0.56, text="WING", anchor="w", fill=friend, font=font(7, True))
    for i in range(2):
        cv.create_rectangle(w * 0.03, h * 0.59 + i * 9, w * 0.03 + 56 - i * 14, h * 0.59 + i * 9 + 4, fill=friend,
                            outline="")
    cv.create_text(rx, ry - rh - 12, text="HARDPOINTS DEPLOYED", fill=hud, font=font(6, True))
    cv.create_text(w - 6, 6, text="PREVIEW · APPROXIMATE", anchor="ne", fill="#4a4f5c", font=font(6))


class HudPanel(ttk.Frame):
    """Themes, per-ship themes and a live preview (mock cockpit or your own screenshot). A page of the main window."""

    def __init__(self, master, log=None, store: "hc.ThemeStore | None" = None, current_ship=None):
        super().__init__(master)
        self.log = log or (lambda m, lvl="info": None)
        self.store = store or hc.ThemeStore()
        self.current_ship = current_ship or (lambda: None)   # callable -> journal.Ship | None
        self.saved = hc.read_matrix()
        self.matrix = [list(r) for r in self.saved]
        self._job = None
        self._shot = None         # PIL image of the screenshot (scaled), if loaded
        self._shot_path = None
        self._shot_matrix = None  # the HUD colours the screenshot was taken with
        self._photo = None
        self._names: list = []    # listbox row -> theme name (None for headers)

        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=16, pady=(14, 4))
        ttk.Label(head, text="SHIP HUD COLOUR", style="PageTitle.TLabel").pack(side="left")
        from .helpwin import help_button
        help_button(head, "hud").pack(side="left", padx=14)
        tk.Frame(self, bg=C["accent"], height=2).pack(fill="x", padx=16)
        outer = ttk.Frame(self, padding=14)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=3)
        outer.columnconfigure(1, weight=2)
        outer.rowconfigure(1, weight=1)

        # ---- preview (left)
        bar = ttk.Frame(outer)
        bar.grid(row=0, column=0, sticky="ew", padx=(0, 14), pady=(0, 6))
        ttk.Label(bar, text="Preview:", style="H3.TLabel").pack(side="left")
        self.mode = tk.StringVar(value="mock")
        ttk.Radiobutton(bar, text="Cockpit", value="mock", variable=self.mode,
                        command=self.redraw).pack(side="left", padx=(8, 4))
        ttk.Radiobutton(bar, text="My screenshot", value="shot", variable=self.mode,
                        command=self.use_screenshot).pack(side="left", padx=4)
        ttk.Button(bar, text="Choose screenshot…", command=self.choose_screenshot).pack(side="left", padx=6)
        ttk.Label(bar, text="taken with:", style="Dim.TLabel").pack(side="left", padx=(6, 4))
        self.taken = tk.StringVar(value="Standard orange")
        self.taken_box = ttk.Combobox(bar, textvariable=self.taken, state="readonly", width=20,
                                      values=["Standard orange", "My current Elite colours"])
        self.taken_box.pack(side="left")
        self.taken_box.bind("<<ComboboxSelected>>", lambda e: self._taken_changed())
        self.cv = tk.Canvas(outer, bg="#020205", highlightthickness=1, highlightbackground=C["border"])
        self.cv.grid(row=1, column=0, sticky="nsew", padx=(0, 14))
        self.cv.bind("<Configure>", lambda e: self._schedule())
        self.note = ttk.Label(outer, style="Dim.TLabel", wraplength=640, justify="left")
        self.note.grid(row=2, column=0, sticky="w", pady=(6, 0))

        # ---- controls (right)
        side = ttk.Frame(outer)
        side.grid(row=0, column=1, rowspan=3, sticky="nsew")
        ttk.Label(side, text="Uses Elite's own colour setting: no mods, no DLLs, nothing running in the game, "
                             "so your frame rate isn't affected.",
                  style="Good.TLabel", wraplength=380, justify="left").pack(anchor="w", pady=(2, 8))
        nb = ttk.Notebook(side)
        nb.pack(fill="both", expand=True)
        self._themes_tab(nb)
        self._ships_tab(nb)
        self._advanced_tab(nb)

        btns = ttk.Frame(side)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="Apply to Elite", style="Accent.TButton", command=self.apply).pack(side="left")
        ttk.Button(btns, text="Reset to default", command=self.reset_default).pack(side="left", padx=6)
        ttk.Button(btns, text="Undo changes", command=lambda: self.set_matrix(self.saved)).pack(side="left")
        self.status = ttk.Label(side, text="", style="Dim.TLabel", wraplength=380, justify="left")
        self.status.pack(anchor="w", pady=(8, 0))
        self.fill_themes()
        self.fill_ships()
        self._status_text()
        self._note_text()

    # ---- tabs
    def _themes_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Themes")
        self.themes = tk.Listbox(f, height=14, bg=C["field"], fg=C["text"], selectbackground=C["select"],
                                 relief="flat", highlightthickness=1, highlightbackground=C["border"],
                                 activestyle="none", exportselection=False)
        self.themes.pack(fill="both", expand=True)
        self.themes.bind("<<ListboxSelect>>", self.on_theme)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="🎨 Pick a colour…", command=self.pick_colour).pack(side="left")
        ttk.Button(row, text="Save as theme…", command=self.save_theme).pack(side="left", padx=6)
        self.del_btn = ttk.Button(row, text="Delete", command=self.delete_theme)
        self.del_btn.pack(side="left")

    def _ships_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Ships")
        self.ship_now = ttk.Label(f, text="", style="H3.TLabel", wraplength=360, justify="left")
        self.ship_now.pack(anchor="w")
        self.auto = tk.BooleanVar(value=bool(self.store.data.get("auto", True)))
        ttk.Checkbutton(f, text="Switch theme automatically when I change ships", variable=self.auto,
                        command=self.on_auto).pack(anchor="w", pady=(4, 6))
        self.ships = ttk.Treeview(f, columns=("ship", "theme"), show="headings", height=8, selectmode="browse")
        self.ships.heading("ship", text="Ship")
        self.ships.heading("theme", text="Theme")
        self.ships.column("ship", width=210)
        self.ships.column("theme", width=140)
        self.ships.pack(fill="both", expand=True)
        self.ships.bind("<<TreeviewSelect>>", self.on_ship)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(6, 0))
        self.ship_theme = tk.StringVar()
        self.ship_combo = ttk.Combobox(row, textvariable=self.ship_theme, state="readonly", width=22)
        self.ship_combo.pack(side="left")
        ttk.Button(row, text="Use for this ship", command=self.assign_ship).pack(side="left", padx=6)
        ttk.Button(row, text="Clear", command=lambda: self.assign_ship(clear=True)).pack(side="left")
        row2 = ttk.Frame(f)
        row2.pack(fill="x", pady=(8, 0))
        ttk.Label(row2, text="Other ships use:").pack(side="left")
        self.fallback = tk.StringVar(value=self.store.data.get("fallback") or "(leave as is)")
        self.fb_combo = ttk.Combobox(row2, textvariable=self.fallback, state="readonly", width=22)
        self.fb_combo.pack(side="left", padx=6)
        self.fb_combo.bind("<<ComboboxSelected>>", self.on_fallback)
        ttk.Label(f, text="Elite reads the HUD colour when it starts. When you switch ships, VoxPilot saves "
                          "that ship's theme straight away and you'll see it the next time Elite starts.",
                  style="Dim.TLabel", wraplength=360, justify="left").pack(anchor="w", pady=(8, 0))

    def _advanced_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Advanced")
        ttk.Label(f, text="Colour matrix (Elite's own numbers)", style="H3.TLabel").pack(anchor="w")
        grid = ttk.Frame(f)
        grid.pack(anchor="w", pady=4)
        self.vars = []
        for r, name in enumerate(("Red →", "Green →", "Blue →")):
            ttk.Label(grid, text=name, width=8).grid(row=r, column=0, sticky="w")
            row = []
            for c in range(3):
                v = tk.StringVar(value=f"{self.matrix[r][c]:g}")
                sp = ttk.Spinbox(grid, from_=-3, to=3, increment=0.05, width=6, textvariable=v,
                                 command=self.on_numbers)
                sp.grid(row=r, column=c + 1, padx=2, pady=2)
                sp.bind("<KeyRelease>", lambda e: self.on_numbers())
                row.append(v)
            self.vars.append(row)
        ttk.Label(grid, text="   R      G      B  (out)", style="Dim.TLabel").grid(row=3, column=1, columnspan=3,
                                                                                 sticky="w")
        ttk.Label(f, text="Each row says how much of the HUD's red, green and blue goes into the red, green "
                          "and blue you see. Standard orange is 1 0 0 / 0 1 0 / 0 0 1.",
                  style="Dim.TLabel", wraplength=360, justify="left").pack(anchor="w", pady=(6, 0))

    # ---- themes
    def fill_themes(self):
        self.themes.delete(0, "end")
        self._names = []
        def head(t):
            self.themes.insert("end", t)
            self.themes.itemconfigure("end", fg=C["dim"], selectbackground=C["field"])
            self._names.append(None)
        head("PREMADE")
        for n in hc.PRESETS:
            self.themes.insert("end", "   " + n)
            self._names.append(n)
        mine = sorted(self.store.data["themes"])
        head("MY THEMES" if mine else "MY THEMES  (none yet: use Save as theme)")
        for n in mine:
            self.themes.insert("end", "   ★ " + n)
            self._names.append(n)
        names = list(self.store.all_themes())
        self.ship_combo.configure(values=names)
        self.fb_combo.configure(values=["(leave as is)"] + names)
        self._select_theme()

    def _theme_name(self, m=None):
        m = self.matrix if m is None else m
        for n, tm in self.store.all_themes().items():
            if all(abs(a - b) < 1e-4 for ra, rb in zip(m, tm) for a, b in zip(ra, rb)):
                return n
        return None

    def _select_theme(self):
        self.themes.selection_clear(0, "end")
        n = self._theme_name()
        if n in self._names:
            i = self._names.index(n)
            self.themes.selection_set(i)
            self.themes.see(i)
        self.del_btn.state(["!disabled"] if n and self.store.is_user(n) else ["disabled"])

    def on_theme(self, _e=None):
        sel = self.themes.curselection()
        if not sel:
            return
        n = self._names[sel[0]]
        if n is None:
            self._select_theme()
            return
        self.set_matrix(self.store.theme(n))

    def save_theme(self):
        from tkinter import simpledialog
        cur = self._theme_name()
        name = simpledialog.askstring("Save HUD theme", "Name for this theme:", parent=self,
                                      initialvalue=cur if cur and self.store.is_user(cur) else "")
        name = (name or "").strip()
        if not name:
            return
        if name in hc.PRESETS:
            messagebox.showwarning("Save HUD theme", f'"{name}" is a premade theme. Pick another name.', parent=self)
            return
        if self.store.is_user(name) and not messagebox.askyesno(
                "Save HUD theme", f'Replace your theme "{name}"?', parent=self):
            return
        self.store.save_theme(name, self.matrix)
        self.fill_themes()
        self.fill_ships()
        self.log(f'Saved HUD theme "{name}".', "good")

    def delete_theme(self):
        n = self._theme_name()
        if not n or not self.store.is_user(n):
            return
        used = [k for k, v in self.store.data["ships"].items() if v == n]
        extra = f"\n\n{len(used)} ship(s) use it and will go back to the default." if used else ""
        if messagebox.askyesno("Delete theme", f'Delete your theme "{n}"?{extra}', parent=self):
            self.store.delete_theme(n)
            self.fill_themes()
            self.fill_ships()

    def pick_colour(self):
        start = hc.to_hex(hc.transform(hc.SAMPLES["hud"], self.matrix))
        res = colorchooser.askcolor(color=start, title="Main HUD colour", parent=self)
        if res and res[1]:
            self.set_matrix(hc.matrix_for_colour(hc.from_hex(res[1])))

    def reset_default(self):
        """Back to Elite's standard orange, saved straight away."""
        if not messagebox.askyesno("Reset HUD", "Put Elite's HUD back to its default orange?", parent=self):
            return
        self.set_matrix(hc.IDENTITY)
        self.apply(quiet=True)
        messagebox.showinfo("Reset HUD", "Done. Your HUD will be standard orange next time Elite starts.",
                            parent=self)

    # ---- ships
    def _ship_list(self) -> dict:
        """key -> label, for ships from your journals plus any you set up before."""
        out = dict(self.store.data.get("ship_labels", {}))
        try:
            from . import journal
            for k, s in journal.known_ships().items():
                out[k] = s.label
            cur = self.current_ship()
            if cur:
                out[cur.key] = cur.label
        except Exception:
            pass
        return out

    def fill_ships(self):
        cur = self.current_ship()
        self.ship_now.configure(text=f"Flying now: {cur.label}" if cur else
                                "Flying now: unknown (start Elite, or check the journal folder)")
        sel = self.ships.selection()
        self.ships.delete(*self.ships.get_children())
        ships = self._ship_list()
        assigned = self.store.data["ships"]
        for k, label in sorted(ships.items(), key=lambda kv: kv[1].lower()):
            mark = "▶ " if cur and k == cur.key else ""
            self.ships.insert("", "end", iid=k, values=(mark + label, assigned.get(k, "(default)")))
        if not ships:
            self.ships.insert("", "end", iid="_none", values=("No ships found in your Elite journals yet", ""))
        if sel and self.ships.exists(sel[0]):
            self.ships.selection_set(sel[0])
        elif cur and self.ships.exists(cur.key):
            self.ships.selection_set(cur.key)

    def on_ship(self, _e=None):
        sel = self.ships.selection()
        if sel and sel[0] in self.store.data["ships"]:
            self.ship_theme.set(self.store.data["ships"][sel[0]])
            self.set_matrix(self.store.theme(self.ship_theme.get()) or self.matrix)

    def assign_ship(self, clear=False):
        sel = self.ships.selection()
        if not sel or sel[0] == "_none":
            messagebox.showinfo("Ships", "Pick a ship in the list first.", parent=self)
            return
        key = sel[0]
        theme = None if clear else (self.ship_theme.get() or self._theme_name())
        if not clear and not theme:
            messagebox.showinfo("Ships", "Pick a theme for this ship, or save the current colours as a theme first.",
                                parent=self)
            return
        self.store.assign(key, theme, self._ship_list().get(key, ""))
        self.fill_ships()
        cur = self.current_ship()
        if cur and cur.key == key and self.auto.get():
            m = self.store.theme(self.store.theme_for(cur)) if self.store.theme_for(cur) else None
            if m:
                self.set_matrix(m)
                self.apply(quiet=True)

    def on_auto(self):
        self.store.data["auto"] = bool(self.auto.get())
        self.store.save()

    def on_fallback(self, _e=None):
        v = self.fallback.get()
        self.store.data["fallback"] = None if v.startswith("(") else v
        self.store.save()
        self.fill_ships()

    # ---- state
    def set_matrix(self, m):
        self.matrix = [list(r) for r in m]
        for r in range(3):
            for c in range(3):
                self.vars[r][c].set(f"{self.matrix[r][c]:g}")
        self._select_theme()
        self._schedule()
        self._status_text()

    def _status_text(self):
        same = all(abs(a - b) < 1e-6 for ra, rb in zip(self.matrix, self.saved) for a, b in zip(ra, rb))
        name = self._theme_name(self.saved) or "custom colours"
        self.status.configure(text=(f"Elite is set to: {name}." if same else
                                    "Previewing. Not applied yet: click \"Apply to Elite\" to save it.")
                              + f"\n{hc.override_path()}")

    def _note_text(self):
        if self.mode.get() == "shot" and self._shot_path:
            self.note.configure(text=f"Screenshot: {self._shot_path.name}. HUD-coloured pixels are recoloured "
                                     "with the same maths Elite uses, so this is very close to what you'll see. "
                                     "Planets, stars and the cockpit keep their colours. If the colours look off, "
                                     "set \"taken with\" to the colours the screenshot was taken with.")
        else:
            self.note.configure(text="Cockpit preview, laid out like Elite's HUD. For an exact preview, take a "
                                     "screenshot in Elite (F10) and choose \"My screenshot\".")

    def on_numbers(self):
        try:
            m = [[float(self.vars[r][c].get()) for c in range(3)] for r in range(3)]
        except ValueError:
            return
        self.matrix = m
        self._select_theme()
        self._status_text()
        self._schedule()

    # ---- preview
    def _schedule(self, delay=60):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(delay, self.redraw)

    def use_screenshot(self):
        if self._shot is None:
            p = hc.latest_screenshot()
            if not p:
                messagebox.showinfo("Screenshot preview",
                                    "No Elite screenshots found yet.\n\nIn Elite, press F10 to take one (they go to "
                                    f"{hc.screenshots_dir()}), or click \"Choose screenshot…\".", parent=self)
                self.mode.set("mock")
                return
            if not self._load_shot(p):
                return
        self._note_text()
        self.redraw()

    def choose_screenshot(self):
        from tkinter import filedialog
        d = hc.screenshots_dir()
        p = filedialog.askopenfilename(parent=self, title="Choose an Elite screenshot",
                                       initialdir=str(d) if d.is_dir() else None,
                                       filetypes=[("Images", "*.bmp *.png *.jpg *.jpeg"), ("All files", "*.*")])
        if p and self._load_shot(Path(p)):
            self.mode.set("shot")
            self._note_text()
            self.redraw()

    def _load_shot(self, path) -> bool:
        try:
            from PIL import Image
        except ImportError:
            messagebox.showinfo("Screenshot preview", "Screenshot preview needs the Pillow package.\n"
                                "Run setup.bat again to install it.", parent=self)
            self.mode.set("mock")
            return False
        try:
            img = Image.open(path)
            img.load()
        except Exception as e:
            messagebox.showerror("Screenshot preview", f"Couldn't open that image:\n{e}", parent=self)
            self.mode.set("mock")
            return False
        img.thumbnail((1280, 800))       # keep recolouring fast
        self._shot, self._shot_path = img.convert("RGB"), Path(path)
        # your own screenshots show your current colours; ones from elsewhere usually show standard orange
        try:
            mine = Path(path).resolve().parent == hc.screenshots_dir().resolve()
        except OSError:
            mine = False
        self.taken.set("My current Elite colours" if mine else "Standard orange")
        self._taken_changed(redraw=False)
        return True

    def _taken_changed(self, redraw=True):
        self._shot_matrix = tuple(tuple(r) for r in (self.saved if self.taken.get().startswith("My") else hc.IDENTITY))
        if redraw and self._shot is not None:
            self.redraw()

    def redraw(self):
        self._job = None
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        if w < 50:
            w, h = 640, 480
        if self.mode.get() == "shot" and self._shot is not None:
            self._draw_shot(w, h)
            return
        draw_preview(self.cv, self.matrix, w, h, font=lambda size, bold=False: (
            "Bahnschrift SemiCondensed", size, "bold" if bold else "normal"))

    def on_show(self):
        """Called when you switch to this page: pick up a ship change."""
        self.fill_ships()

    def _draw_shot(self, w, h):
        from PIL import ImageTk
        img = self._shot.copy()
        img.thumbnail((max(w - 4, 50), max(h - 4, 50)))
        out = hc.recolour_image(img, self.matrix, self._shot_matrix or hc.IDENTITY)
        self._photo = ImageTk.PhotoImage(out, master=self)
        self.cv.delete("all")
        self.cv.create_rectangle(0, 0, w, h, fill="#020205", outline="")
        self.cv.create_image(w / 2, h / 2, image=self._photo)

    def apply(self, quiet=False):
        try:
            res = hc.write_matrix(self.matrix)
        except Exception as e:
            messagebox.showerror("HUD colour", f"Couldn't save the HUD colour:\n{e}", parent=self)
            return
        self.saved = tuple(tuple(r) for r in self.matrix)
        self.store.data["applied"] = self._theme_name(self.saved)
        self.store.save()
        self._status_text()
        self.log(f"Ship HUD colour saved ({self._theme_name(self.saved) or 'custom'}). "
                 "You'll see it next time Elite starts.", "good")
        if not quiet:
            messagebox.showinfo("HUD colour saved",
                                "Saved. Elite reads its HUD colour when it starts, so restart Elite to see it."
                                + (f"\n\nYour previous file was backed up to:\n{res['backup']}" if res.get("backup")
                                   else ""), parent=self)


HudEditor = HudPanel   # old name
