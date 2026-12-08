"""Program hub: VoxPilot's home screen, styled like Elite's panels.

Launch VoxPilot's tools (voice commands, crew board, station finder, HUD colour), Elite itself,
companion apps you have installed, handy websites, and your own apps. Listening keeps running
in the background whatever you open, and the listener panel in the corner shows it's alive.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

from . import __version__
from .crewboard import ED, FONT_PREFS, mix

ELITE_STEAM = "steam://rungameid/359320"
COMPANIONS = [  # (title, subtitle, candidate paths)
    ("ED Market Connector", "Market & exploration uploads", [
        r"%ProgramFiles(x86)%\EDMarketConnector\EDMarketConnector.exe",
        r"%ProgramFiles%\EDMarketConnector\EDMarketConnector.exe"]),
    ("EDDiscovery", "Captain's log & 3D map", [
        r"%ProgramFiles%\EDDiscovery\EDDiscovery.exe", r"%ProgramFiles(x86)%\EDDiscovery\EDDiscovery.exe"]),
    ("EDEngineer", "Engineering blueprints", [r"%LOCALAPPDATA%\Apps\EDEngineer\EDEngineer.exe"]),
    ("EDCoPilot", "Voice & HUD companion", [r"%ProgramFiles%\EDCoPilot\EDCoPilot.exe"]),
]
ELITE_LAUNCHERS = [r"%ProgramFiles(x86)%\Steam\steamapps\common\Elite Dangerous\EDLaunch.exe",
                   r"%ProgramFiles(x86)%\Frontier\EDLaunch\EDLaunch.exe",
                   r"%ProgramFiles%\Epic Games\EliteDangerous\EDLaunch.exe"]
WEBSITES = [("Inara", "Commander & galaxy info", "https://inara.cz/elite/"),
            ("Spansh", "Route plotters & search", "https://spansh.co.uk/"),
            ("EDSM", "Star map & logs", "https://www.edsm.net/"),
            ("Coriolis", "Ship builder", "https://coriolis.io/")]


def _expand(p: str) -> Path:
    return Path(os.path.expandvars(p))


def find_first(paths) -> Path | None:
    for p in paths:
        q = _expand(p)
        if "%" not in str(q) and q.is_file():
            return q
    return None


def steam_installed() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return bool(winreg.QueryValueEx(k, "SteamExe")[0])
    except OSError:
        return shutil.which("steam") is not None


def open_target(target: str, args: str = ""):
    """Open an app, file, folder or link."""
    t = (target or "").strip().strip('"')
    if not t:
        raise ValueError("nothing to open")
    if "://" in t:
        if t.startswith(("http://", "https://")):
            webbrowser.open(t)
        elif sys.platform == "win32":
            os.startfile(t)  # e.g. steam:// links
        else:
            webbrowser.open(t)
        return
    p = Path(os.path.expandvars(t))
    if not p.exists():
        raise FileNotFoundError(f"{p} doesn't exist")
    if sys.platform == "win32":
        if args.strip() and p.suffix.lower() in (".exe", ".bat", ".cmd"):
            subprocess.Popen([str(p)] + _split(args), cwd=str(p.parent), creationflags=0x00000008)  # DETACHED
        else:
            os.startfile(str(p))
    else:
        subprocess.Popen(["xdg-open", str(p)])


def _split(args: str) -> list:
    import shlex
    try:
        return shlex.split(args, posix=False)
    except ValueError:
        return args.split()


# ---- layout and drawing (pure: also used to render previews) ---------------------
def hub_layout(w: float, h: float, sections, listener_w: float = 300, listener_h: float = 150):
    """sections: tile counts per section (or a plain total). Each section starts a new row under its heading.
    Returns (tile rects in order, section heading (x, y) list, listener panel rect)."""
    if isinstance(sections, int):
        sections = [sections]
    top, pad, gap, head = 84, 22, 10, 20
    bottom = h - pad - listener_h - 16
    cols = max(2, min(5, int((w - 2 * pad + gap) // (190 + gap))))
    rows = sum(max(1, -(-n // cols)) for n in sections if n)
    secs = sum(1 for n in sections if n)
    th = (bottom - top - secs * head - gap * max(0, rows - secs) - 8 * (secs - 1)) / max(1, rows)
    while th < 52 and cols < 7:                       # crowded: more, narrower tiles
        cols += 1
        rows = sum(max(1, -(-n // cols)) for n in sections if n)
        th = (bottom - top - secs * head - gap * max(0, rows - secs) - 8 * (secs - 1)) / max(1, rows)
    th = max(44, min(104, th))
    tw = (w - 2 * pad - gap * (cols - 1)) / cols
    rects, heads, y = [], [], top
    for n in sections:
        if not n:
            heads.append(None)
            continue
        heads.append((pad, y + head - 6))
        y += head
        for i in range(n):
            r, c = divmod(i, cols)
            x0, y0 = pad + c * (tw + gap), y + r * (th + gap)
            rects.append((x0, y0, x0 + tw, y0 + th))
        y += max(1, -(-n // cols)) * (th + gap) - gap + 8
    lst = (w - pad - listener_w, h - pad - listener_h, w - pad, h - pad)
    return rects, heads, lst


def _sections(tiles):
    names, counts = [], []
    for t in tiles:
        sec = t.get("section", "")
        if not names or names[-1] != sec:
            names.append(sec)
            counts.append(0)
        counts[-1] += 1
    return names, counts


def _cut(cv, x0, y0, x1, y1, c=12, **kw):
    pts = [x0 + c, y0, x1, y0, x1, y1 - c, x1 - c, y1, x0, y1, x0, y0 + c]
    return cv.create_polygon(*pts, **kw)


def draw_icon(cv, kind: str, cx: float, cy: float, s: float, col: str):
    """Small vector icons in Elite's flat style."""
    if kind == "mic":
        cv.create_rectangle(cx - s * .22, cy - s * .55, cx + s * .22, cy + s * .1, outline=col, width=2)
        cv.create_arc(cx - s * .42, cy - s * .35, cx + s * .42, cy + s * .35, start=180, extent=180, style="arc",
                      outline=col, width=2)
        cv.create_line(cx, cy + s * .35, cx, cy + s * .58, fill=col, width=2)
        cv.create_line(cx - s * .25, cy + s * .58, cx + s * .25, cy + s * .58, fill=col, width=2)
    elif kind == "board":
        for i in range(3):
            for j in range(2):
                x, y = cx - s * .55 + i * s * .38, cy - s * .4 + j * s * .45
                cv.create_rectangle(x, y, x + s * .3, y + s * .32, outline=col, width=2)
    elif kind == "finder":
        cv.create_oval(cx - s * .45, cy - s * .45, cx + s * .2, cy + s * .2, outline=col, width=3)
        cv.create_line(cx + s * .12, cy + s * .12, cx + s * .5, cy + s * .5, fill=col, width=4)
    elif kind == "hud":
        cv.create_oval(cx - s * .45, cy - s * .45, cx + s * .45, cy + s * .45, outline=col, width=2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            cv.create_line(cx + dx * s * .2, cy + dy * s * .2, cx + dx * s * .6, cy + dy * s * .6, fill=col, width=2)
    elif kind == "import":
        cv.create_line(cx, cy - s * .5, cx, cy + s * .2, fill=col, width=3)
        cv.create_polygon(cx - s * .28, cy, cx + s * .28, cy, cx, cy + s * .32, fill=col, outline="")
        cv.create_line(cx - s * .5, cy + s * .5, cx + s * .5, cy + s * .5, fill=col, width=3)
    elif kind == "elite":
        cv.create_polygon(cx - s * .3, cy - s * .5, cx + s * .5, cy, cx - s * .3, cy + s * .5, outline=col,
                          fill="", width=3)
    elif kind == "web":
        cv.create_oval(cx - s * .48, cy - s * .48, cx + s * .48, cy + s * .48, outline=col, width=2)
        cv.create_oval(cx - s * .2, cy - s * .48, cx + s * .2, cy + s * .48, outline=col, width=1)
        cv.create_line(cx - s * .48, cy, cx + s * .48, cy, fill=col)
    elif kind == "add":
        cv.create_line(cx - s * .4, cy, cx + s * .4, cy, fill=col, width=3)
        cv.create_line(cx, cy - s * .4, cx, cy + s * .4, fill=col, width=3)
    else:  # app
        cv.create_rectangle(cx - s * .45, cy - s * .38, cx + s * .45, cy + s * .38, outline=col, width=2)
        cv.create_line(cx - s * .45, cy - s * .2, cx + s * .45, cy - s * .2, fill=col, width=2)


def draw_hub(cv, w, h, tiles, hover=None, state=None, font=lambda size, bold=False: ("Segoe UI", size),
             listener=True):
    """tiles: [{"title", "sub", "icon", "section"}]. state: listener panel state dict."""
    state = state or {}
    cv.delete("all")
    cv.create_rectangle(0, 0, w, h, fill=ED["bg"], outline="")
    for y in range(0, int(h), 4):        # faint scan lines
        cv.create_line(0, y, w, y, fill=ED["scan"])
    cv.create_text(22, 30, text="VOXPILOT", anchor="w", fill=ED["orange"], font=font(26, True))
    cv.create_text(206, 34, text="COMMAND HUB", anchor="w", fill=ED["mid"], font=font(13, True))
    cv.create_text(w - 22, 26, text=f"v{__version__}", anchor="e", fill=ED["dim"], font=font(10))
    info = state.get("where") or ""
    cv.create_text(w - 22, 46, text=info.upper(), anchor="e", fill=ED["mid"], font=font(10, True))
    cv.create_line(22, 62, w - 22, 62, fill=ED["orange"], width=2)
    cv.create_line(22, 66, w * 0.35, 66, fill=ED["dim"])
    names, counts = _sections(tiles)
    rects, heads, lst = hub_layout(w, h, counts)
    for name, hd in zip(names, heads):
        if hd and name:
            cv.create_text(hd[0], hd[1], text=name.upper(), anchor="w", fill=ED["mid"], font=font(9, True))
            cv.create_line(hd[0] + len(name) * 8 + 14, hd[1], w - 22, hd[1], fill=ED["faint"])
    for i, (t, r) in enumerate(zip(tiles, rects)):
        x0, y0, x1, y1 = r
        hot = hover == i
        fill = ED["orange"] if hot else ED["panel"]
        fg = ED["ink"] if hot else ED["orange"]
        sub = mix(ED["ink"], ED["orange"], 0.25) if hot else ED["mid"]
        _cut(cv, x0, y0, x1, y1, fill=fill, outline=ED["orange"] if hot else ED["faint"], width=1)
        if not hot:
            cv.create_line(x0 + 12, y0, x1, y0, fill=ED["dim"])
        ih = min(44, (y1 - y0) * 0.45)
        draw_icon(cv, t.get("icon", "app"), x0 + 14 + ih / 2, (y0 + y1) / 2, ih, fg)
        tx = x0 + 26 + ih
        cv.create_text(tx, (y0 + y1) / 2 - 9, text=t["title"].upper(), anchor="w", fill=fg, font=font(11, True),
                       width=max(40, x1 - tx - 8))
        cv.create_text(tx, (y0 + y1) / 2 + 12, text=t.get("sub", ""), anchor="w", fill=sub, font=font(9),
                       width=max(40, x1 - tx - 8))
        if t.get("badge"):
            cv.create_text(x1 - 8, y0 + 10, text=t["badge"], anchor="e", fill=fg, font=font(8, True))
    if listener:
        draw_listener(cv, lst, state, font)
    cv.create_text(22, h - 22, text="Listening keeps running while you use the hub. Closing the hub quits VoxPilot.",
                   anchor="w", fill=ED["faint"], font=font(9))
    return rects, lst


def draw_listener(cv, rect, st, font):
    x0, y0, x1, y1 = rect
    on = st.get("listening")
    awake = st.get("awake")
    edge = ED["orange"] if on else ED["dim"]
    _cut(cv, x0, y0, x1, y1, c=14, fill=ED["panel"], outline=edge, width=2 if awake else 1)
    cv.create_rectangle(x0, y0, x0 + 4, y1 - 14, fill=edge, outline="")
    label = (f"LISTENING · {awake.upper()}" if awake else "LISTENING") if on else "NOT LISTENING"
    dot = ED["bright"] if on and (int(time.monotonic() * 2) % 2 or awake) else ED["dim"]
    cv.create_oval(x0 + 16, y0 + 15, x0 + 26, y0 + 25, fill=dot, outline="")
    cv.create_text(x0 + 34, y0 + 20, text=label, anchor="w", fill=ED["orange"] if on else ED["mid"],
                   font=font(12, True))
    # mic level: segmented bar
    lvl = float(st.get("level", 0.0)) if on else 0.0
    n = 18
    sw = (x1 - x0 - 32 - (n - 1) * 3) / n
    for i in range(n):
        sx = x0 + 16 + i * (sw + 3)
        lit = i / n < lvl
        cv.create_rectangle(sx, y0 + 38, sx + sw, y0 + 46, fill=ED["orange"] if lit else ED["faint"], outline="")
    last = st.get("last") or "-"
    cv.create_text(x0 + 16, y0 + 64, text="LAST COMMAND", anchor="w", fill=ED["dim"], font=font(8, True))
    cv.create_text(x0 + 16, y0 + 80, text=last.upper(), anchor="w", fill=ED["bright"], font=font(10, True),
                   width=x1 - x0 - 30)
    cv.create_text(x0 + 16, y1 - 25, text=(st.get("engine") or "").upper(), anchor="w", fill=ED["dim"],
                   font=font(8, True), width=x1 - x0 - 92 - 14 - 36 - 26)
    # start/stop and pop-out buttons
    bw = 92
    bx0, by0, bx1, by1 = x1 - bw - 14, y1 - 38, x1 - 14, y1 - 12
    hot = st.get("hover_btn") == "toggle"
    cv.create_rectangle(bx0, by0, bx1, by1, fill=(ED["orange"] if (on or hot) else ED["faint"]), outline="")
    cv.create_text((bx0 + bx1) / 2, (by0 + by1) / 2, text="STOP" if on else "START",
                   fill=ED["ink"] if (on or hot) else ED["orange"], font=font(10, True))
    px0 = bx0 - 36
    hot2 = st.get("hover_btn") == "pop"
    cv.create_rectangle(px0, by0, px0 + 28, by1, fill=ED["orange"] if hot2 else ED["faint"], outline="")
    cv.create_rectangle(px0 + 8, by0 + 7, px0 + 20, by1 - 7, outline=ED["ink"] if hot2 else ED["orange"])
    return {"toggle": (bx0, by0, bx1, by1), "pop": (px0, by0, px0 + 28, by1)}


def _inside(r, x, y) -> bool:
    return r[0] <= x <= r[2] and r[1] <= y <= r[3]


# ---- the window ----------------------------------------------------------------------
class Hub:
    def __init__(self, root: tk.Tk, ctl):
        from .gui import App
        from .theme import apply
        self.root = root
        self.ctl = ctl
        apply(root)
        root.title("VoxPilot · Command hub")
        root.configure(bg=ED["bg"])
        root.geometry(ctl.settings.get("hub_geometry") or "1080x660")
        root.minsize(880, 600)
        fams = set()
        try:
            from tkinter import font as tkfont
            fams = set(tkfont.families(root))
        except Exception:
            pass
        fam = next((f for f in FONT_PREFS if f in fams), "Segoe UI")
        self.font = lambda size, bold=False: (fam, size, "bold" if bold else "normal")
        self.cv = tk.Canvas(root, bg=ED["bg"], highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.hover = None
        self.hover_btn = None
        self.rects, self.lst = [], (0, 0, 0, 0)
        self.btns = {}
        self.level = 0.0
        self.awake = None
        self.mini = None
        self.tiles = []
        self.cv.bind("<Configure>", lambda e: self.redraw())
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Leave>", lambda e: self._set_hover(None, None))
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<Button-3>", self.on_right_click)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        # the voice-commands window lives on (hidden) so listening and its event pump keep running
        self.app_win = tk.Toplevel(root)
        self.app_win.withdraw()
        self.app = App(self.app_win, ctl, hub=self)
        self.build_tiles()
        if ctl.settings.get("hub_mini"):
            root.after(400, self.toggle_mini)
        self._loop()

    # ---- tiles
    def build_tiles(self):
        t = [
            dict(title="Voice commands", sub="Commands, crew voices & settings", icon="mic", section="VoxPilot",
                 action=self.app.show),
            dict(title="Crew board", sub="See your crew's commands", icon="board", section="VoxPilot",
                 action=self.app.toggle_board),
            dict(title="Station finder", sub='"Navigator, find …"', icon="finder", section="VoxPilot",
                 action=self.app.open_finder),
            dict(title="Ship HUD colour", sub="Themes, per-ship colours", icon="hud", section="VoxPilot",
                 action=self.app.open_hud_editor),
            dict(title="Import Elite controls", sub="Use your own keybinds", icon="import", section="VoxPilot",
                 action=self._import),
            dict(title="Elite Dangerous", sub="Launch the game", icon="elite", section="Game & tools",
                 action=self.launch_elite),
        ]
        for title, sub, paths in COMPANIONS:
            p = find_first(paths)
            if p:
                t.append(dict(title=title, sub=sub, icon="app", section="Game & tools",
                              action=lambda p=p: self._open(str(p))))
        for app in self.ctl.settings.get("hub_apps", []):
            t.append(dict(title=app.get("name") or "App", sub=_short(app.get("target", "")), icon=(
                "web" if "://" in app.get("target", "") else "app"), section="Your apps", user=app,
                action=lambda a=app: self._open(a.get("target", ""), a.get("args", ""))))
        for title, sub, url in WEBSITES:
            t.append(dict(title=title, sub=sub, icon="web", section="Websites", action=lambda u=url: self._open(u)))
        t.append(dict(title="Add an app", sub="Program, file or website", icon="add", section="Your apps",
                      action=self.add_app))
        # keep sections together, in this order
        order = ["VoxPilot", "Game & tools", "Your apps", "Websites"]
        self.tiles = sorted(t, key=lambda d: order.index(d["section"]))
        self.redraw()

    def _import(self):
        self.app.import_binds()

    def _open(self, target, args=""):
        try:
            open_target(target, args)
        except Exception as e:
            messagebox.showerror("Open", f"Couldn't open {target}:\n{e}", parent=self.root)

    def launch_elite(self):
        if steam_installed():
            self._open(ELITE_STEAM)
            return
        p = find_first(ELITE_LAUNCHERS)
        if p:
            self._open(str(p))
            return
        messagebox.showinfo("Elite Dangerous", "I couldn't find Elite's launcher. Add it with \"Add an app\" "
                                               "(EDLaunch.exe in your Elite install folder).", parent=self.root)

    def add_app(self, existing: dict | None = None):
        d = AppDialog(self.root, existing, font=self.font)
        self.root.wait_window(d)
        if not d.result:
            return
        apps = self.ctl.settings.setdefault("hub_apps", [])
        if existing is not None and existing in apps:
            apps[apps.index(existing)] = d.result
        else:
            apps.append(d.result)
        self.ctl.save_settings()
        self.build_tiles()

    def on_right_click(self, e):
        i = self._tile_at(e.x, e.y)
        if i is None or not self.tiles[i].get("user"):
            return
        app = self.tiles[i]["user"]
        m = tk.Menu(self.root, tearoff=0, bg=ED["panel"], fg=ED["orange"], activebackground=ED["orange"],
                    activeforeground=ED["ink"], bd=0)
        m.add_command(label="Edit…", command=lambda: self.add_app(app))
        m.add_command(label="Remove", command=lambda: self._remove(app))
        m.tk_popup(e.x_root, e.y_root)

    def _remove(self, app):
        if messagebox.askyesno("Remove app", f'Remove "{app.get("name")}" from the hub?', parent=self.root):
            self.ctl.settings["hub_apps"] = [a for a in self.ctl.settings.get("hub_apps", []) if a is not app]
            self.ctl.save_settings()
            self.build_tiles()

    # ---- events from the controller (forwarded by the app's event pump)
    def on_event(self, kind, data):
        if kind == "level":
            self.level = max(float(data), self.level * 0.6)
        elif kind == "crew":
            k = data[0]
            if k == "wake" or k == "prompt":
                self.awake = data[1]
            elif k in ("idle", "command"):
                self.awake = None
            elif k == "listening" and not data[1]:
                self.awake = None
        elif kind in ("ship", "location"):
            pass   # picked up by state() on the next redraw

    def state(self) -> dict:
        ctl = self.ctl
        from .engines import ENGINES
        eng = ENGINES.get(ctl.settings.get("engine", "smart"))
        where = ""
        if ctl.journal is not None:
            w = ctl.journal.where
            ship = ctl.journal.current
            where = "  ·  ".join(x for x in ((ship.label if ship else ""), (w.system or "")) if x)
        return {"listening": ctl.listening, "awake": self.awake if ctl.listening else None, "level": self.level,
                "last": ctl.last_command, "engine": (eng.name.split(" (")[0].replace("VoxPilot ", "") if eng else "") + " engine",
                "where": where, "hover_btn": self.hover_btn}

    # ---- drawing & input
    def redraw(self):
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        if w < 50:
            return
        st = self.state()
        self.rects, self.lst = draw_hub(self.cv, w, h, self.tiles, self.hover, st, self.font, listener=False)
        self._draw_listener(st)
        x0, y0, x1, y1 = self.lst
        bw = 92
        self.btns = {"toggle": (x1 - bw - 14, y1 - 38, x1 - 14, y1 - 12),
                     "pop": (x1 - bw - 50, y1 - 38, x1 - bw - 22, y1 - 12)}

    def _draw_listener(self, st):
        before = set(self.cv.find_all())
        self.cv.delete("lst")
        draw_listener(self.cv, self.lst, st, self.font)
        for i in set(self.cv.find_all()) - before:
            self.cv.addtag_withtag("lst", i)

    def _tile_at(self, x, y):
        return next((i for i, r in enumerate(self.rects) if _inside(r, x, y)), None)

    def _set_hover(self, i, b):
        if (i, b) != (self.hover, self.hover_btn):
            self.hover, self.hover_btn = i, b
            self.cv.configure(cursor="hand2" if (i is not None or b) else "")
            self.redraw()

    def on_motion(self, e):
        b = next((k for k, r in self.btns.items() if _inside(r, e.x, e.y)), None)
        self._set_hover(None if b else self._tile_at(e.x, e.y), b)

    def on_click(self, e):
        if _inside(self.btns.get("toggle", (0, 0, 0, 0)), e.x, e.y):
            self.app.toggle_listening()
            return
        if _inside(self.btns.get("pop", (0, 0, 0, 0)), e.x, e.y):
            self.toggle_mini()
            return
        i = self._tile_at(e.x, e.y)
        if i is not None:
            try:
                self.tiles[i]["action"]()
            except Exception as ex:
                messagebox.showerror("VoxPilot", str(ex), parent=self.root)

    def _loop(self):
        """Refresh only the listener panel (cheap), and nothing while the hub is minimised."""
        self.level *= 0.85
        try:
            st = self.state()
            if self.root.state() != "iconic" and self.rects:
                self._draw_listener(st)
            if self.mini is not None:
                self.mini.draw(st)
        except tk.TclError:
            return
        self.root.after(120, self._loop)

    def toggle_mini(self):
        if self.mini is not None:
            self.mini.destroy()
            self.mini = None
            on = False
        else:
            self.mini = MiniListener(self.root, self, self.font)
            on = True
        self.ctl.settings["hub_mini"] = on
        self.ctl.save_settings()

    def quit(self):
        try:
            self.ctl.settings["hub_geometry"] = self.root.geometry()
        except tk.TclError:
            pass
        self.app.quit_all()


def _short(target: str) -> str:
    t = target.strip().strip('"')
    if "://" in t:
        return t.split("://", 1)[1].split("/", 1)[0]
    return Path(t).name or t


class MiniListener(tk.Toplevel):
    """A small always-on-top listener in the screen's bottom-right corner (works over Elite in borderless mode).
    Click it to bring the hub back; drag to move."""

    W, H = 250, 64

    def __init__(self, master, hub, font):
        super().__init__(master)
        self.hub = hub
        self.font = font
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.92)
        except tk.TclError:
            pass
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        pos = hub.ctl.settings.get("hub_mini_pos")
        x, y = pos if pos else (sw - self.W - 18, sh - self.H - 60)
        self.geometry(f"{self.W}x{self.H}+{int(x)}+{int(y)}")
        self.cv = tk.Canvas(self, width=self.W, height=self.H, bg=ED["bg"], highlightthickness=0)
        self.cv.pack()
        self._drag = None
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<ButtonRelease-1>", self._release)

    def draw(self, st):
        cv, w, h, f = self.cv, self.W, self.H, self.font
        cv.delete("all")
        on, awake = st.get("listening"), st.get("awake")
        edge = ED["orange"] if on else ED["dim"]
        _cut(cv, 1, 1, w - 1, h - 1, c=10, fill=ED["panel"], outline=edge, width=2 if awake else 1)
        dot = ED["bright"] if on and (int(time.monotonic() * 2) % 2 or awake) else ED["dim"]
        cv.create_oval(12, 13, 21, 22, fill=dot, outline="")
        cv.create_text(28, 17, anchor="w", fill=ED["orange"] if on else ED["mid"], font=f(10, True),
                       text=((f"LISTENING · {awake.upper()}" if awake else "VOXPILOT LISTENING") if on
                             else "VOXPILOT · NOT LISTENING"))
        lvl = float(st.get("level", 0)) if on else 0
        n = 14
        for i in range(n):
            x = 12 + i * 16
            cv.create_rectangle(x, 32, x + 12, 37, fill=ED["orange"] if i / n < lvl else ED["faint"], outline="")
        cv.create_text(12, 52, anchor="w", fill=ED["mid"], font=f(8, True), width=w - 20,
                       text=(st.get("last") or "").upper()[:40])

    def _press(self, e):
        self._drag = (e.x_root, e.y_root, self.winfo_x(), self.winfo_y(), False)

    def _move(self, e):
        if self._drag:
            x0, y0, wx, wy, _ = self._drag
            dx, dy = e.x_root - x0, e.y_root - y0
            if abs(dx) + abs(dy) > 3:
                self._drag = (x0, y0, wx, wy, True)
                self.geometry(f"+{wx + dx}+{wy + dy}")

    def _release(self, e):
        moved = self._drag and self._drag[4]
        self._drag = None
        if moved:
            self.hub.ctl.settings["hub_mini_pos"] = [self.winfo_x(), self.winfo_y()]
            self.hub.ctl.save_settings()
        else:
            self.hub.root.deiconify()
            self.hub.root.lift()


class AppDialog(tk.Toplevel):
    def __init__(self, master, existing=None, font=None):
        super().__init__(master)
        self.result = None
        f = font or (lambda size, bold=False: ("Segoe UI", size))
        self.title("Add an app" if existing is None else "Edit app")
        self.configure(bg=ED["bg"])
        self.transient(master)
        self.resizable(False, False)
        ex = existing or {}
        self.vars = {k: tk.StringVar(value=ex.get(k, "")) for k in ("name", "target", "args")}
        rows = (("name", "Name"), ("target", "Program, file, folder or website"), ("args", "Arguments (optional)"))
        for i, (k, label) in enumerate(rows):
            tk.Label(self, text=label.upper(), bg=ED["bg"], fg=ED["mid"], font=f(9, True)).grid(
                row=i * 2, column=0, sticky="w", padx=14, pady=(10 if i == 0 else 4, 0))
            e = tk.Entry(self, textvariable=self.vars[k], width=52, bg=ED["panel"], fg=ED["bright"],
                         insertbackground=ED["orange"], relief="flat", font=f(11))
            e.grid(row=i * 2 + 1, column=0, sticky="ew", padx=14, ipady=4)
            if k == "target":
                b = tk.Label(self, text="BROWSE…", bg=ED["panel"], fg=ED["orange"], font=f(9, True), padx=8, pady=4,
                             cursor="hand2")
                b.grid(row=i * 2 + 1, column=1, padx=(0, 14))
                b.bind("<Button-1>", lambda e: self.browse())
        row = tk.Frame(self, bg=ED["bg"])
        row.grid(row=7, column=0, columnspan=2, sticky="e", padx=14, pady=14)
        for text, cmd, primary in (("CANCEL", self.destroy, False), ("SAVE", self.ok, True)):
            b = tk.Label(row, text=text, bg=ED["orange"] if primary else ED["panel"],
                         fg=ED["ink"] if primary else ED["orange"], font=f(10, True), padx=14, pady=6, cursor="hand2")
            b.pack(side="left", padx=(8, 0))
            b.bind("<Button-1>", lambda e, c=cmd: c())
        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()

    def browse(self):
        p = filedialog.askopenfilename(parent=self, title="Choose a program or file",
                                       filetypes=[("Programs", "*.exe *.bat *.cmd *.lnk"), ("All files", "*.*")])
        if p:
            self.vars["target"].set(p)
            if not self.vars["name"].get():
                self.vars["name"].set(Path(p).stem)

    def ok(self):
        name, target = self.vars["name"].get().strip(), self.vars["target"].get().strip()
        if not target:
            messagebox.showwarning("Add an app", "Choose a program, file or website.", parent=self)
            return
        if "://" not in target and "." in target and "/" not in target and "\\" not in target and \
                not Path(target).exists():
            target = "https://" + target      # e.g. "inara.cz"
        self.result = {"name": name or _short(target), "target": target, "args": self.vars["args"].get().strip()}
        self.destroy()
