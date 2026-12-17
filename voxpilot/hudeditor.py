"""Ship HUD color page, with a live Elite-style preview. Two tabs, two ways of coloring the HUD:

VOXPILOT MOD (the main tab): VoxPilot's own live HUD mod (hudmod.py), built from scratch on the open-source
3DMigoto engine. Colors change in game straight away (presets fade in half a second), it only touches the
HUD's shaders, and it removes cleanly.

CLASSIC (the fallback tab): only edits Elite's own color setting (GraphicsConfigurationOverride.xml),
which Elite reads when it starts. Nothing in the game folder, no effect on frame rate, but you restart Elite
to see a change.
"""
from __future__ import annotations

import sys

import math
import random
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, messagebox, ttk

from . import hudmod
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
    """A mock of Elite's cockpit HUD, laid out like the real one, in the colors this matrix gives:
    nav panel (left), reticle, scanner (center bottom), target panel and own-ship panel with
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


class HudPage(ttk.Frame):
    """The Ship HUD color page: the VoxPilot mod tab (live, the main way, with per-ship themes) and a Classic
    tab (Elite's own color file, shows after a restart) as the fallback. Both share your themes."""

    def __init__(self, master, log=None, store: "hc.ThemeStore | None" = None, current_ship=None):
        super().__init__(master)
        self.store = store or hc.ThemeStore()
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=16, pady=(14, 4))
        ttk.Label(head, text="SHIP HUD COLOR", style="PageTitle.TLabel").pack(side="left")
        from .helpwin import help_button
        help_button(head, "hud").pack(side="left", padx=14)
        tk.Frame(self, bg=C["accent"], height=2).pack(fill="x", padx=16)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        kw = dict(log=log, store=self.store, current_ship=current_ship, header=False)
        self.live = HudPanel(self.nb, method="mod", **kw)
        self.classic = HudPanel(self.nb, method="classic", **kw)
        self.live.page, self.classic.page = self, self
        import sys
        if sys.platform == "win32":
            self.nb.add(self.live, text="  VOXPILOT MOD · LIVE  ")
        self.nb.add(self.classic, text="  CLASSIC · AFTER A RESTART  ")
        self.skybox = SkyboxPanel(self.nb, log=log)
        self.nb.add(self.skybox, text="  SKYBOX DETAIL  ")
        if self.store.data.get("method", "mod") == "classic" or sys.platform != "win32":
            self.nb.select(self.classic)     # Steam Deck: the live mod needs DirectX 11, which Proton doesn't use
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.current_panel().on_show())

    @property
    def status(self):               # the hub shows "restart Elite to see it" here (classic method only)
        return self.classic.status

    def current_panel(self):
        return self.nametowidget(self.nb.select())

    def fill_ships(self):
        self.live.fill_ships()
        self.classic.fill_ships()

    def on_show(self):
        self.current_panel().on_show()

    def refresh_themes(self):
        for p in (self.live, self.classic):
            p.fill_themes()
            p.fill_ships()


class SkyboxPanel(ttk.Frame):
    """Sharper skybox: the size of the texture Elite draws the Milky Way and background nebulae into, set in the
    same settings file the Classic tab uses (nothing in the game folder). Shows after Elite restarts."""

    def __init__(self, master, log=None):
        super().__init__(master, padding=16)
        self.log = log or (lambda *a: None)
        ttk.Label(self, text="Skybox detail", style="H3.TLabel").pack(anchor="w")
        ttk.Label(self, text="Elite draws the Milky Way, background nebulae and dust clouds into one texture. On "
                             "the High preset it's 2048 pixels, which looks blurry or blocky on big screens. A bigger "
                             "texture makes them sharp. It uses more video memory and takes a moment longer when "
                             "you arrive in a system.", style="Dim.TLabel", wraplength=560,
                  justify="left").pack(anchor="w", pady=(2, 10))
        self.size = tk.IntVar(value=hc.read_skybox())
        for size, label in hc.SKYBOX_SIZES.items():
            ttk.Radiobutton(self, text=label, value=size, variable=self.size).pack(anchor="w", pady=1)
        ttk.Label(self, text="Nebula detail", style="H3.TLabel").pack(anchor="w", pady=(14, 0))
        ttk.Label(self, text="Nebulae are 3D clouds. Elite draws only the nearest one in full detail and the rest "
                             "at a quarter of the resolution, which is what makes them look blocky from a "
                             "distance. These settings sharpen them.", style="Dim.TLabel", wraplength=560,
                  justify="left").pack(anchor="w", pady=(2, 6))
        self.nebula = tk.IntVar(value=max(0, hc.read_nebula()))
        self.nebula_picked = False                 # custom nebula values in the file stay unless a level is picked
        for level, (label, _vals) in hc.NEBULA_LEVELS.items():
            ttk.Radiobutton(self, text=label, value=level, variable=self.nebula,
                            command=lambda: setattr(self, "nebula_picked", True)).pack(anchor="w", pady=1)
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(10, 0))
        ttk.Button(row, text="Apply", style="Accent.TButton", command=self.apply).pack(side="left")
        self.msg = ttk.Label(self, text="", style="Dim.TLabel", wraplength=560, justify="left")
        self.msg.pack(anchor="w", pady=(8, 0))
        ttk.Label(self, text="Restart Elite to see it. These apply to Elite's High quality for Galaxy background "
                             "and Galaxy map (Options > Graphics), which the High and Ultra presets use.",
                  style="Dim.TLabel",
                  wraplength=560, justify="left").pack(anchor="w", pady=(12, 0))
        self.on_show()

    def on_show(self):
        cur, neb = hc.read_skybox(), hc.read_nebula()
        self.size.set(cur if cur in hc.SKYBOX_SIZES else self.size.get())
        if neb >= 0:
            self.nebula.set(neb)
        self.msg.configure(text="Now: skybox " + (hc.SKYBOX_SIZES.get(cur) or f"{cur} pixels").lower()
                           + "; nebulae " + (hc.NEBULA_LEVELS[neb][0].split(":")[0].lower() if neb >= 0
                                             else "your own custom settings") + ".")

    def apply(self):
        size, level = int(self.size.get()), int(self.nebula.get())
        try:
            hc.write_skybox(size)
            cur = hc.read_nebula()
            if cur != level and (cur >= 0 or self.nebula_picked):
                hc.write_nebula(level)
        except OSError as e:
            messagebox.showerror("Skybox detail", f"Couldn't save Elite's graphics settings: {e}", parent=self)
            return
        self.on_show()
        self.msg.configure(text=self.msg.cget("text").replace("Now:", "Saved:") + " Restart Elite to see it.")
        self.log(f"Skybox detail: {hc.SKYBOX_SIZES[size].lower()}, nebulae "
                 f"{hc.NEBULA_LEVELS[level][0].split(':')[0].lower()}. Restart Elite to see it.", "good")


class HudPanel(ttk.Frame):
    """Themes, per-ship themes and a live preview (mock cockpit or your own screenshot), for one method:
    "mod" (live, VoxPilot's own HUD mod) or "classic" (Elite's own color file)."""

    def __init__(self, master, log=None, store: "hc.ThemeStore | None" = None, current_ship=None,
                 method: str = "classic", header: bool = True):
        super().__init__(master)
        self.accent_swatch = None
        self.log = log or (lambda m, lvl="info": None)
        self.store = store or hc.ThemeStore()
        self.current_ship = current_ship or (lambda: None)   # callable -> journal.Ship | None
        self.method = method
        self.is_mod = method == "mod"
        self.page = None          # the HudPage holding both tabs, if any
        self.game = None          # mod: the game folder
        if self.is_mod:
            before = self.store.data.get("game_dir")
            self.game = hudmod.configured_game_dir(self.store.data)
            if self.store.data.get("game_dir") != before:
                self.store.save()
        self.saved = self._read_saved()
        self.matrix = [list(r) for r in self.saved]
        self._job = None
        self._shot = None         # PIL image of the screenshot (scaled), if loaded
        self._shot_path = None
        self._shot_matrix = None  # the HUD colors the screenshot was taken with
        self._photo = None
        self._names: list = []    # listbox row -> theme name (None for headers)

        if header:
            head = tk.Frame(self, bg=C["bg"])
            head.pack(fill="x", padx=16, pady=(14, 4))
            ttk.Label(head, text="SHIP HUD COLOR", style="PageTitle.TLabel").pack(side="left")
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
                                      values=["Standard orange", "My current Elite colors"])
        self.taken_box.pack(side="left")
        self.taken_box.bind("<<ComboboxSelected>>", lambda e: self._taken_changed())
        self.cv = tk.Canvas(outer, bg="#020205", highlightthickness=1, highlightbackground=C["border"])
        self.cv._vp_keep = True              # a preview of the game's colors: never recolored
        self.cv.grid(row=1, column=0, sticky="nsew", padx=(0, 14))
        self.cv.bind("<Configure>", lambda e: self._schedule())
        self.note = ttk.Label(outer, style="Dim.TLabel", wraplength=640, justify="left")
        self.note.grid(row=2, column=0, sticky="w", pady=(6, 0))

        # ---- controls (right)
        side = ttk.Frame(outer)
        side.grid(row=0, column=1, rowspan=3, sticky="nsew")
        if self.is_mod:
            intro = ("VoxPilot's own live HUD mod: colors change in game straight away, no restart. It only adds "
                     "a few instructions to the HUD's shaders, so it's light on frame rate.")
        elif sys.platform != "win32":
            intro = ("Uses Elite's own color setting (on the Steam Deck the live mod can't run: Proton draws "
                     "Elite through Vulkan). Nothing runs in the game, so your frame rate isn't affected, but "
                     "Elite only reads it when the game starts. One color for every ship.")
        else:
            intro = ("Fallback: uses Elite's own color setting. No mods, nothing running in the game, so your "
                     "frame rate isn't affected, but Elite only reads it when the game starts. One color for "
                     "every ship (per-ship themes are on the VoxPilot mod tab).")
        ttk.Label(side, text=intro, style="Good.TLabel", wraplength=380, justify="left").pack(anchor="w", pady=(2, 8))
        nb = ttk.Notebook(side)
        nb.pack(fill="both", expand=True)
        self.side_nb = nb
        if self.is_mod:
            self._mod_tab(nb)
        self._themes_tab(nb)
        if self.is_mod:                   # per-ship themes are a mod feature (the Classic tab has none)
            self._ships_tab(nb)
        self._advanced_tab(nb)
        if self.is_mod and hudmod.installed(self.game):
            nb.select(1)                  # set up already: straight to the themes

        btns = ttk.Frame(side)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="Apply now" if self.is_mod else "Apply to Elite", style="Accent.TButton",
                   command=self.apply).pack(side="left")
        ttk.Button(btns, text="Reset to default", command=self.reset_default).pack(side="left", padx=6)
        ttk.Button(btns, text="Undo changes", command=lambda: self.set_matrix(self.saved)).pack(side="left")
        self.status = ttk.Label(side, text="", style="Dim.TLabel", wraplength=380, justify="left")
        self.status.pack(anchor="w", pady=(8, 0))
        self.fill_themes()
        self.fill_ships()
        if self.is_mod:
            self._mod_refresh()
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
        ttk.Button(row, text="🎨 Pick a color…", command=self.pick_colour).pack(side="left")
        ttk.Button(row, text="Save as theme…", command=self.save_theme).pack(side="left", padx=6)
        self.del_btn = ttk.Button(row, text="Delete", command=self.delete_theme)
        self.del_btn.pack(side="left")
        if self.is_mod:
            arow = ttk.Frame(f)
            arow.pack(fill="x", pady=(8, 0))
            ttk.Label(arow, text="Accent (menu text):").pack(side="left")
            self.accent_swatch = tk.Label(arow, text="      ", bg="#ffffff", relief="flat", bd=0)
            self.accent_swatch.pack(side="left", padx=6)
            ttk.Button(arow, text="Pick accent…", command=self.pick_accent).pack(side="left")
            ttk.Button(arow, text="Default", command=self.reset_accent).pack(side="left", padx=6)
            ttk.Label(f, text="Starport services and other menus: the window takes the theme's color, and text "
                              "in Elite's orange takes the accent.", style="Dim.TLabel", wraplength=360,
                      justify="left").pack(anchor="w", pady=(4, 0))

    # ---- accent color (VoxPilot mod only): menu text in Elite's orange becomes this
    def _accent(self) -> tuple:
        name = self._theme_name()
        if name:
            return hudmod.accent_of(self.store.data, name, self.matrix)
        a = self.store.data.get("accent_current")
        return tuple(a) if a else hudmod.default_accent(self.matrix)

    def _show_accent(self):
        if self.accent_swatch is not None:
            self.accent_swatch.configure(bg=hc.to_hex(self._accent()))

    def pick_accent(self):
        rgb, _hex = colorchooser.askcolor(color=hc.to_hex(self._accent()), parent=self,
                                          title="Accent color for menu text")
        if not rgb:
            return
        a = [round(v / 255, 3) for v in rgb]
        name = self._theme_name()
        if name:
            self.store.data.setdefault("accents", {})[name] = a
        else:
            self.store.data["accent_current"] = a
        self.store.save()
        self._show_accent()
        self._status_text()
        if hudmod.installed(self.game):
            self.apply(quiet=True)

    def reset_accent(self):
        name = self._theme_name()
        if name:
            (self.store.data.get("accents") or {}).pop(name, None)
        else:
            self.store.data.pop("accent_current", None)
        self.store.save()
        self._show_accent()
        if hudmod.installed(self.game):
            self.apply(quiet=True)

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
        note = ("When you switch ships, the HUD fades to that ship's theme straight away. The ships and themes "
                "here are shared with the Classic tab, which takes over if the mod isn't installed."
                if self.is_mod else
                "Elite reads the HUD color when it starts. When you switch ships, VoxPilot saves that ship's "
                "theme straight away and you'll see it the next time Elite starts. (This is used when VoxPilot's "
                "HUD mod isn't installed, or when its \"Use the VoxPilot mod\" is off.)")
        ttk.Label(f, text=note, style="Dim.TLabel", wraplength=360, justify="left").pack(anchor="w", pady=(8, 0))

    def _mod_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="VoxPilot mod")
        ttk.Label(f, text="Game folder", style="H3.TLabel").pack(anchor="w")
        self.game_lbl = ttk.Label(f, text="", style="Dim.TLabel", wraplength=360, justify="left")
        self.game_lbl.pack(anchor="w")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Find it", command=self.find_game).pack(side="left")
        ttk.Button(row, text="Choose folder…", command=self.choose_game).pack(side="left", padx=6)

        self.mod_lbl = ttk.Label(f, text="", wraplength=360, justify="left")
        self.mod_lbl.pack(anchor="w", pady=(8, 4))
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.install_btn = ttk.Button(row, text="Install the mod", style="Accent.TButton", command=self.install_mod)
        self.install_btn.pack(side="left")
        self.uninstall_btn = ttk.Button(row, text="Uninstall", command=self.uninstall_mod)
        self.uninstall_btn.pack(side="left", padx=6)

        self.use_mod = tk.BooleanVar(value=self.store.data.get("method", "mod") != "classic")
        ttk.Checkbutton(f, text="Use the VoxPilot mod for my ships (the Classic tab takes over if it isn't "
                                "installed)", variable=self.use_mod, command=self.on_method).pack(anchor="w", pady=(10, 0))
        self.fade = tk.BooleanVar(value=int(self.store.data.get("mod_fade_ms", hudmod.FADE_MS)) > 0)
        ttk.Checkbutton(f, text="Fade smoothly between themes", variable=self.fade,
                        command=self.on_fade).pack(anchor="w", pady=(4, 0))
        self.panels = tk.BooleanVar(value=bool(self.store.data.get("mod_panels", True)))
        ttk.Checkbutton(f, text="Recolor panels and menus too (starport services, ship panels)",
                        variable=self.panels, command=self.on_panels).pack(anchor="w", pady=(4, 0))
        ttk.Label(f, text="Portraits and other pictures keep their own colors.", style="Dim.TLabel",
                  wraplength=340, justify="left").pack(anchor="w", padx=(22, 0))

        ttk.Label(f, text="Shader check", style="H3.TLabel").pack(anchor="w", pady=(12, 0))
        self.check_lbl = ttk.Label(f, text="", style="Dim.TLabel", wraplength=360, justify="left")
        self.check_lbl.pack(anchor="w")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(4, 0))
        self.check_btn = ttk.Button(row, text="Start a check", command=self.toggle_check)
        self.check_btn.pack(side="left")
        self.results_btn = ttk.Button(row, text="Show results", command=self.check_results)
        self.results_btn.pack(side="left", padx=6)

        ttk.Label(f, text="Troubleshoot", style="H3.TLabel").pack(anchor="w", pady=(12, 0))
        ttk.Label(f, text="If something in the game looks wrong with the mod on (and fine without it), untick parts "
                          "here and restart Elite to look again (3DMigoto can't take a patch back out while the "
                          "game runs). Quickest: untick all three first; if it's fixed, tick them back one at a "
                          "time. A part that's off leaves those shaders exactly as the game made them.",
                  style="Dim.TLabel", wraplength=360,
                  justify="left").pack(anchor="w")
        on = hudmod.parts_on(self.store.data.get("mod_parts"))
        self.part_vars = {}
        for key, label in hudmod.PARTS.items():
            v = tk.BooleanVar(value=key in on)
            self.part_vars[key] = v
            ttk.Checkbutton(f, text=label, variable=v, command=self.set_parts).pack(anchor="w")

        ttk.Label(f, text="Elite's own color setting", style="H3.TLabel").pack(anchor="w", pady=(12, 0))
        self.xml_lbl = ttk.Label(f, text="", style="Dim.TLabel", wraplength=360, justify="left")
        self.xml_lbl.pack(anchor="w")
        self.xml_btn = ttk.Button(f, text="Set it to standard", command=self.reset_classic)
        self.xml_btn.pack(anchor="w", pady=(4, 0))
        ttk.Label(f, text="The mod uses keys F13–F24 (no keyboard has them) to switch themes instantly. Don't "
                          "bind those in Elite.", style="Dim.TLabel", wraplength=360,
                  justify="left").pack(anchor="w", pady=(12, 0))

    def _mod_refresh(self):
        """Update the mod tab: game folder, installed?, shader check, Elite's own color file."""
        st = hudmod.status(self.game)
        if not st["game_dir"]:
            self.game_lbl.configure(text="Not found. Click \"Choose folder…\" and pick the folder with "
                                         "EliteDangerous64.exe in it (…\\Products\\elite-dangerous-odyssey-64).")
        else:
            self.game_lbl.configure(text=st["game_dir"] + ("" if st["game"] else "  (no EliteDangerous64.exe here)"))
        install_text, install_on = "Install the mod", False
        if st["installed"]:
            self.mod_lbl.configure(text="✓ Installed. Themes show in game straight away. It loads with Elite, so "
                                        "if Elite was already running, restart it once.", style="Good.TLabel")
        elif st["other"] and hudmod.can_set_aside(self.game):
            self.mod_lbl.configure(text=f"{st['other']} is installed here and uses the same files. VoxPilot can "
                                        f"move {st['other']}'s files to a backup folder (nothing is deleted) and "
                                        f"install its own mod. Uninstall puts {st['other']} back if you want it.",
                                   style="Warn.TLabel")
            install_text, install_on = f"Move {st['other']} aside and install", True
        elif st["other"]:
            self.mod_lbl.configure(text=f"{st['other']} is installed here and uses the same file (d3d11.dll). "
                                        f"Uninstall {st['other']} first, then click Find it.", style="Warn.TLabel")
        else:
            self.mod_lbl.configure(text="Not installed. Install adds the free, open-source 3DMigoto engine "
                                        f"({hudmod.ENGINE_VERSION}, downloaded from its official GitHub page) and "
                                        "VoxPilot's settings to your game folder. Uninstall removes exactly those.",
                                   style="TLabel")
            install_on = bool(st["game"])
        # a disabled button shouldn't look like the one to click
        self.install_btn.configure(text=install_text, style="Accent.TButton" if install_on else "TButton")
        self.install_btn.state(["!disabled"] if install_on else ["disabled"])
        self.uninstall_btn.state(["!disabled"] if st["installed"] else ["disabled"])
        if not st["installed"]:
            self.check_lbl.configure(text="Available once the mod is installed.")
            self.check_btn.state(["disabled"])
            self.results_btn.state(["disabled"])
        elif st["checking"]:
            self.check_lbl.configure(text="Checking is on. Start Elite (or restart it), fly around a bit, open the "
                                          "panels and the galaxy map, then come back and click \"Show results\". "
                                          "Stop the check when you're done: it makes the game load slower.")
            self.check_btn.configure(text="Stop the check")
            self.check_btn.state(["!disabled"])
            self.results_btn.state(["!disabled"])
        else:
            self.check_lbl.configure(text="See which of Elite's HUD shaders the mod recolors on your PC (useful "
                                          "after a game update). Everything stays on your PC.")
            self.check_btn.configure(text="Start a check")
            self.check_btn.state(["!disabled"])
            self.results_btn.state(["disabled"])
        m = hc.read_matrix()
        if hc.preset_name(m) == hc.DEFAULT_THEME:
            self.xml_lbl.configure(text="Standard. Good: the mod's colors show as they should.")
            self.xml_btn.state(["disabled"])
        else:
            self.xml_lbl.configure(text=f"Changed ({self._theme_name(m) or 'custom colors'}), probably by the "
                                        "Classic tab. Elite applies it too, so it mixes with the mod's colors. "
                                        "Setting it to standard takes effect next time Elite starts.")
            self.xml_btn.state(["!disabled"])

    def _set_game(self, path):
        self.game = Path(path) if path else None
        self.store.data["game_dir"] = str(self.game) if self.game else None
        self.store.save()
        self.saved = self._read_saved()
        self._mod_refresh()
        self.fill_ships()
        self._status_text()

    def find_game(self):
        found = hudmod.find_game_dir()
        if not found:
            messagebox.showinfo("Find Elite", "Couldn't find Elite in the usual Steam, Epic or Frontier folders. "
                                "Click \"Choose folder…\" and pick the folder with EliteDangerous64.exe in it.",
                                parent=self)
            return
        self._set_game(found)

    def choose_game(self):
        from tkinter import filedialog
        p = filedialog.askdirectory(parent=self, title="Pick the folder with EliteDangerous64.exe in it",
                                    initialdir=str(self.game) if self.game else None)
        if not p:
            return
        if not hudmod.is_game_dir(p):
            for prod in hudmod.PRODUCTS:          # picked the game's main folder: look inside Products
                for q in (Path(p) / "Products" / prod, Path(p) / prod):
                    if hudmod.is_game_dir(q):
                        p = q
                        break
        if not hudmod.is_game_dir(p):
            messagebox.showwarning("Game folder", "There's no EliteDangerous64.exe in that folder. It's usually "
                                   "…\\Elite Dangerous\\Products\\elite-dangerous-odyssey-64.", parent=self)
            return
        self._set_game(p)

    def install_mod(self):
        if not hudmod.is_game_dir(self.game):
            return
        from .binds_import import elite_running
        if elite_running():
            messagebox.showinfo("Install the HUD mod", "Close Elite first (the mod's files can't be added while "
                                "the game is running).", parent=self)
            return
        other = hudmod.other_mod(self.game)
        if other and not hudmod.can_set_aside(self.game):
            return
        need = not hudmod.ENGINE_ZIP.is_file()
        msg = (f"{other}'s files ({', '.join(n for n in hudmod.OTHER_MOD_FILES if (self.game / n).exists())}) "
               f"will be moved to a backup folder, not deleted:\n{hudmod.SET_ASIDE}\n"
               f"Uninstalling VoxPilot's mod later offers to put {other} back.\n\n" if other else "")
        msg += ("VoxPilot will download the 3DMigoto engine (version "
               f"{hudmod.ENGINE_VERSION}, about 5 MB) from its official GitHub page:\n{hudmod.ENGINE_URL}\n\n"
               if need else "")
        msg += (f"It then adds d3d11.dll, d3dcompiler_46.dll and d3dx.ini to:\n{self.game}\n\n"
                "3DMigoto is the open-source engine many Elite HUD mods use. Like any graphics mod, it's not made "
                "by Frontier. Install?")
        if not messagebox.askyesno("Install the HUD mod", msg, parent=self):
            return
        self.mod_lbl.configure(text="Downloading…" if need else "Installing…", style="TLabel")

        def work():
            aside = None
            try:
                if need:
                    hudmod.download_engine()      # first, so nothing moves if the download fails
                if other:
                    try:
                        aside = hudmod.set_aside_other(self.game)
                    except Exception as e:
                        raise Exception(f"Couldn't move {other} aside, so your game folder was left as it "
                                        f"was.\n\n{e}") from e
                slots = hudmod.plan_slots(self.store.data, self._theme_name(), self.store.theme)
                self.store.data["mod_slots"] = [sl[0] for sl in slots]
                hudmod.install(self.game, current=self.matrix, slots=slots,
                               panels=bool(self.store.data.get("mod_panels", True)), accent=self._accent())
                err = None
            except Exception as e:
                err = e
                if aside is not None:             # put the other mod back as it was
                    try:
                        hudmod.uninstall(self.game)
                        hudmod.restore_set_aside(self.game, aside)
                    except Exception as e2:
                        err = Exception(f"{e}\n\nAlso couldn't put {other} back: {e2}\nIts files are in {aside}")
            if other and aside is not None and err is None:
                self.log(f"Moved {other}'s files aside to {aside}.", "good")
            self.after(0, lambda: self._installed(err))
        import threading
        threading.Thread(target=work, daemon=True, name="hudmod-install").start()

    def _installed(self, err):
        if err is not None:
            messagebox.showerror("Install the HUD mod", f"Couldn't install it:\n{err}", parent=self)
        else:
            self.store.data["method"] = "mod"
            self.use_mod.set(True)
            self.store.save()
            self.saved = self._read_saved()
            self.log("🎨 VoxPilot's HUD mod is installed. Start Elite and your HUD colors change live.", "good")
        self._mod_refresh()
        self._status_text()

    def uninstall_mod(self):
        if not hudmod.installed(self.game):
            return
        from .binds_import import elite_running
        if elite_running():
            messagebox.showinfo("Uninstall", "Close Elite first.", parent=self)
            return
        if not messagebox.askyesno("Uninstall", "Remove VoxPilot's HUD mod from the game folder? Your HUD goes "
                                   "back to Elite's own colors (the Classic tab's setting).", parent=self):
            return
        removed = hudmod.uninstall(self.game)
        self.log("Removed VoxPilot's HUD mod: " + ", ".join(removed) + ".", "good")
        aside = hudmod.set_aside_folders(self.game)
        if aside:
            what = aside[0].name.split("-")[0]
            if messagebox.askyesno("Uninstall", f"Put {what} back the way it was before VoxPilot's mod?",
                                   parent=self):
                try:
                    hudmod.restore_set_aside(self.game, aside[0])
                    self.log(f"{what} is back in the game folder.", "good")
                except Exception as e:
                    messagebox.showerror("Uninstall", f"Couldn't put {what} back:\n{e}\nIts files are in "
                                         f"{aside[0]}", parent=self)
        self._mod_refresh()
        self._status_text()

    def on_method(self):
        self.store.data["method"] = "mod" if self.use_mod.get() else "classic"
        self.store.save()
        self.log("Ship HUD colors: " + ("VoxPilot mod (live)." if self.use_mod.get() else
                                         "Classic (Elite's own color file, shows after a restart)."), "good")

    def on_fade(self):
        self.store.data["mod_fade_ms"] = hudmod.FADE_MS if self.fade.get() else 0
        self.store.save()
        if hudmod.installed(self.game):
            self.apply(quiet=True)          # rewrites the presets with/without the fade

    def on_panels(self):
        self.store.data["mod_panels"] = bool(self.panels.get())
        self.store.save()
        if hudmod.installed(self.game):
            self.apply(quiet=True)          # switches live (a quick settings reload)

    def set_parts(self):
        on = [k for k, v in self.part_vars.items() if v.get()]
        self.store.data["mod_parts"] = None if len(on) == len(hudmod.PARTS) else on
        self.store.save()
        off = [hudmod.PARTS[k].lower() for k in hudmod.PARTS if k not in on]
        self.log("HUD mod: " + (f"{', '.join(off)} switched off" if off else "every part switched on")
                 + ". Restart Elite to see the difference (3DMigoto can't remove a patch while the game runs).",
                 "good")
        if hudmod.installed(self.game):
            self._apply_mod(quiet=True)

    def toggle_check(self):
        on = not hudmod.status(self.game)["checking"]
        hudmod.set_checking(self.game, on)
        self._mod_refresh()
        if on:
            self.log("Shader check on: start Elite, look around, then click Show results.", "good")

    def check_results(self):
        live = hudmod.has_exports(self.game)
        if live:
            res = hudmod.check_shaders(self.game)
            path = hudmod.save_check(self.game, res)
        else:
            res = hudmod.last_check()
            path = hudmod.CHECK_REPORT if res and hudmod.CHECK_REPORT.is_file() else None
        if not res or not res.get("total"):
            messagebox.showinfo("Shader check", "No shaders exported yet. Start Elite (restart it if it was "
                                "running when you started the check), fly around a bit, then try again.",
                                parent=self)
            return
        txt = ("" if live else f"Results of the check from {res.get('when', 'your last game session')}:\n\n")
        txt += (f"{res['total']} pixel shaders seen. {len(res['patched'])} HUD shaders and "
                f"{len(res['ui_patched'])} panel/menu shaders are recolored by the mod. "
                + (f"{len(res['missed'])} HUD-like and {len(res['ui_missed'])} panel-like shaders use code the "
                   "mod doesn't recognize yet: those parts keep their color." if res["missed"] or res["ui_missed"]
                   else "None were missed."))
        if path:
            txt += f"\n\nThe full report is in:\n{path}\n(Share it if you'd like those missed shaders added.)"
        if live:
            txt += ("\n\nThe check turns itself off when Elite closes (exporting shaders slows the game). "
                    "Click STOP THE CHECK to turn it off now.")
        messagebox.showinfo("Shader check", txt, parent=self)

    def reset_classic(self):
        try:
            hc.write_matrix(hc.IDENTITY)
        except Exception as e:
            messagebox.showerror("Elite's color setting", f"Couldn't save it:\n{e}", parent=self)
            return
        self._mod_refresh()
        if self.page is not None:
            self.page.classic.saved = hc.IDENTITY
            self.page.classic._status_text()
        self.log("Elite's own HUD color setting is back to standard (takes effect next time Elite starts).", "good")

    def _read_saved(self):
        if self.is_mod:
            return (hudmod.read_current(self.game) or hc.IDENTITY) if self.game else hc.IDENTITY
        return hc.read_matrix()

    def _advanced_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Advanced")
        ttk.Label(f, text="Color matrix (Elite's own numbers)", style="H3.TLabel").pack(anchor="w")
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
        if self.is_mod:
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
        res = colorchooser.askcolor(color=start, title="Main HUD color", parent=self)
        if res and res[1]:
            self.set_matrix(hc.matrix_for_colour(hc.from_hex(res[1])))

    def reset_default(self):
        """Back to Elite's standard orange, saved straight away."""
        if not messagebox.askyesno("Reset HUD", "Put Elite's HUD back to its default orange?", parent=self):
            return
        self.set_matrix(hc.IDENTITY)
        self.apply(quiet=True)
        if not self.is_mod:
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
        if not self.is_mod:
            return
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
            name = self.store.data["ships"][sel[0]]
            self.ship_theme.set(name)
            self.set_matrix(self.store.theme(name) or self.matrix)

    def assign_ship(self, clear=False):
        sel = self.ships.selection()
        if not sel or sel[0] == "_none":
            messagebox.showinfo("Ships", "Pick a ship in the list first.", parent=self)
            return
        key = sel[0]
        theme = None if clear else (self.ship_theme.get() or self._theme_name())
        if not clear and not theme:
            messagebox.showinfo("Ships", "Pick a theme for this ship, or save the current colors as a theme first.",
                                parent=self)
            return
        self.store.assign(key, theme, self._ship_list().get(key, ""))
        if self.page is not None:
            self.page.fill_ships()
        else:
            self.fill_ships()
        cur = self.current_ship()
        name = self.store.theme_for(cur) if cur else None
        if not (cur and cur.key == key and self.auto.get() and name):
            return
        if self.store.theme(name):
            self.set_matrix(self.store.theme(name))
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
        self._show_accent()

    def _status_text(self):
        if self.is_mod:
            self._mod_status()
            return
        same = all(abs(a - b) < 1e-6 for ra, rb in zip(self.matrix, self.saved) for a, b in zip(ra, rb))
        name = self._theme_name(self.saved) or "custom colors"
        self.status.configure(text=(f"Elite is set to: {name}." if same else
                                    "Previewing. Not applied yet: click \"Apply to Elite\" to save it.")
                              + f"\n{hc.override_path()}")

    def _mod_status(self):
        if not hudmod.installed(self.game):
            self.status.configure(text="VoxPilot's HUD mod isn't installed yet (see the VoxPilot mod tab), so your "
                                       "ships use the Classic method for now.")
            return
        same = all(abs(a - b) < 1e-6 for ra, rb in zip(self.matrix, self.saved) for a, b in zip(ra, rb))
        name = self._theme_name(self.saved) or "custom colors"
        txt = (f"The mod is set to: {name}." if same else
               "Previewing. Not applied yet: click \"Apply now\" to see it in game.")
        self.status.configure(text=txt + f"\n{self.game}")

    def _note_text(self):
        if self.mode.get() == "shot" and self._shot_path:
            self.note.configure(text=f"Screenshot: {self._shot_path.name}. HUD-colored pixels are recolored "
                                     "with the same maths Elite uses, so this is very close to what you'll see. "
                                     "Planets, stars and the cockpit keep their colors. If the colors look off, "
                                     "set \"taken with\" to the colors the screenshot was taken with.")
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
        img.thumbnail((1280, 800))       # keep recoloring fast
        self._shot, self._shot_path = img.convert("RGB"), Path(path)
        # your own screenshots show your current colors; ones from elsewhere usually show standard orange
        try:
            mine = Path(path).resolve().parent == hc.screenshots_dir().resolve()
        except OSError:
            mine = False
        self.taken.set("My current Elite colors" if mine else "Standard orange")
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
        if self.is_mod:
            self.auto.set(bool(self.store.data.get("auto", True)))
            self.saved = self._read_saved()
            self._mod_refresh()
            self._status_text()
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
        if self.is_mod:
            self._apply_mod(quiet)
            return
        try:
            res = hc.write_matrix(self.matrix)
        except Exception as e:
            messagebox.showerror("HUD color", f"Couldn't save the HUD color:\n{e}", parent=self)
            return
        self.saved = tuple(tuple(r) for r in self.matrix)
        self.store.data["applied"] = self._theme_name(self.saved)
        self.store.save()
        self._status_text()
        self.log(f"Ship HUD color saved ({self._theme_name(self.saved) or 'custom'}). "
                 "You'll see it next time Elite starts.", "good")
        if not quiet:
            messagebox.showinfo("HUD color saved",
                                "Saved. Elite reads its HUD color when it starts, so restart Elite to see it."
                                + (f"\n\nYour previous file was backed up to:\n{res['backup']}" if res.get("backup")
                                   else ""), parent=self)


    def _apply_mod(self, quiet=False):
        if not hudmod.installed(self.game):
            messagebox.showinfo("HUD color", "VoxPilot's HUD mod isn't installed yet. Install it on the "
                                "VoxPilot mod tab, or use the Classic tab.", parent=self)
            self.side_nb.select(0)
            return
        name = self._theme_name()
        try:
            res = hudmod.apply_theme(self.store.data, self.game, self.matrix, name, self.store.theme,
                                     accent=self._accent())
        except Exception as e:
            messagebox.showerror("HUD color", f"Couldn't apply it:\n{e}", parent=self)
            return
        self.store.data["applied_mod"] = name
        self.store.save()
        hudmod.press(res["key"])
        self.saved = tuple(tuple(r) for r in self.matrix)
        self._status_text()
        msg = (f'"{name or "Custom colors"}" is on. ' + ("Your HUD changes now (if Elite is running)."
               if res["key"] else "It was already set."))
        self.log("🎨 " + msg, "good")
        self.status.configure(text=msg + f"\n{self.game}")


HudEditor = HudPanel   # old name
