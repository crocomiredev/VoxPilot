"""VoxPilot's main window: a navigation bar and one page per program, styled like Elite's panels.

Pages: Home (launch tiles for VoxPilot's tools, Elite, companion apps, websites and your own apps),
Voice commands, Crew board, Station finder and HUD color. Listening keeps running whatever page
you're on, and the listener status sits in the navigation bar's corner (it can also pop out as a
small always-on-top widget).
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .crewboard import ED, FONT_PREFS, mix
from .navtabs import DEFAULT_NAV, MAX_NAV, NAV_TABS, PAGES, nav_tabs  # noqa: F401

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
    if sys.platform.startswith("linux"):                # Steam Deck / Linux
        from . import linux
        return bool(shutil.which("steam") or linux.steam_roots())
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
        elif t.startswith("steam://") and shutil.which("steam"):
            subprocess.Popen(["steam", t], start_new_session=True)
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", t], start_new_session=True)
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
    top, pad, gap, head = 58, 16, 10, 20
    bottom = h - 34 - (listener_h + 16 if listener_h else 0)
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
    elif kind == "riches":                       # a planet with a ring and a credit mark
        cv.create_oval(cx - s * .32, cy - s * .32, cx + s * .32, cy + s * .32, outline=col, width=2)
        cv.create_oval(cx - s * .58, cy - s * .12, cx + s * .58, cy + s * .12, outline=col, width=2)
        cv.create_text(cx, cy, text="Cr", fill=col, font=("Segoe UI", max(6, int(s * .22)), "bold"))
    elif kind == "loadout":                      # a ship seen from above, with module slots
        cv.create_polygon(cx, cy - s * .58, cx + s * .5, cy + s * .45, cx, cy + s * .25, cx - s * .5, cy + s * .45,
                          outline=col, fill="", width=2)
        for dy in (-.12, .12):
            cv.create_rectangle(cx - s * .1, cy + s * dy - s * .07, cx + s * .1, cy + s * dy + s * .07,
                                outline=col, width=2)
    elif kind == "combat":                       # crosshairs
        cv.create_oval(cx - s * .42, cy - s * .42, cx + s * .42, cy + s * .42, outline=col, width=2)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            cv.create_line(cx + dx * s * .2, cy + dy * s * .2, cx + dx * s * .6, cy + dy * s * .6, fill=col, width=2)
    elif kind == "exobio":                       # a sprouting plant
        cv.create_line(cx, cy + s * .5, cx, cy - s * .2, fill=col, width=2)
        cv.create_oval(cx - s * .45, cy - s * .35, cx, cy, outline=col, width=2)
        cv.create_oval(cx, cy - s * .55, cx + s * .45, cy - s * .2, outline=col, width=2)
        cv.create_line(cx - s * .35, cy + s * .5, cx + s * .35, cy + s * .5, fill=col, width=2)
    elif kind == "aliens":                       # a Thargoid-style flower: a hexagon with petals
        pts = []
        for i in range(6):
            a = math.pi / 3 * i + math.pi / 6
            pts += [cx + math.cos(a) * s * .22, cy + math.sin(a) * s * .22]
        cv.create_polygon(*pts, outline=col, fill="", width=2)
        for i in range(5):
            a = 2 * math.pi / 5 * i - math.pi / 2
            cv.create_line(cx + math.cos(a) * s * .3, cy + math.sin(a) * s * .3,
                           cx + math.cos(a) * s * .6, cy + math.sin(a) * s * .6, fill=col, width=2)
    elif kind == "settings":                     # a gear
        import math as _m
        for i in range(8):
            a = i * _m.pi / 4
            cv.create_line(cx + _m.cos(a) * s * .3, cy + _m.sin(a) * s * .3, cx + _m.cos(a) * s * .52,
                           cy + _m.sin(a) * s * .52, fill=col, width=4)
        cv.create_oval(cx - s * .34, cy - s * .34, cx + s * .34, cy + s * .34, outline=col, width=2)
        cv.create_oval(cx - s * .13, cy - s * .13, cx + s * .13, cy + s * .13, outline=col, width=2)
    elif kind == "materials":                    # three stacked crystals
        for dx, dy in ((-.3, .2), (.3, .2), (0, -.25)):
            x, y = cx + s * dx, cy + s * dy
            cv.create_polygon(x, y - s * .25, x + s * .2, y, x, y + s * .25, x - s * .2, y, outline=col, fill="", width=2)
    elif kind == "trade":                        # two arrows, out and back
        cv.create_line(cx - s * .5, cy - s * .18, cx + s * .45, cy - s * .18, fill=col, width=3, arrow="last")
        cv.create_line(cx + s * .5, cy + s * .22, cx - s * .45, cy + s * .22, fill=col, width=3, arrow="last")
    elif kind == "mining":                       # an asteroid and a laser
        cv.create_polygon(cx - s * .1, cy - s * .2, cx + s * .35, cy - s * .3, cx + s * .5, cy + s * .1, cx + s * .2,
                          cy + s * .45, cx - s * .2, cy + s * .3, outline=col, fill="", width=2)
        cv.create_line(cx - s * .55, cy - s * .5, cx - s * .05, cy - s * .02, fill=col, width=2)
    elif kind == "earnings":                     # a rising bar chart
        for i, hgt in enumerate((.3, .55, .8)):
            x = cx - s * .45 + i * s * .33
            cv.create_rectangle(x, cy + s * .45 - s * hgt, x + s * .22, cy + s * .45, outline=col, width=2)
    elif kind == "carrier":                      # a fleet carrier from the side
        cv.create_polygon(cx - s * .6, cy + s * .1, cx + s * .6, cy + s * .1, cx + s * .45, cy + s * .35, cx - s * .45,
                          cy + s * .35, outline=col, fill="", width=2)
        cv.create_rectangle(cx - s * .15, cy - s * .35, cx + s * .15, cy + s * .1, outline=col, width=2)
    elif kind == "colony":                       # a flag on a planet
        cv.create_arc(cx - s * .6, cy + s * .1, cx + s * .6, cy + s * .9, start=0, extent=180, style="arc",
                      outline=col, width=2)
        cv.create_line(cx, cy + s * .12, cx, cy - s * .5, fill=col, width=2)
        cv.create_polygon(cx, cy - s * .5, cx + s * .35, cy - s * .38, cx, cy - s * .26, outline=col, fill="", width=2)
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
             listener=False):
    """tiles: [{"title", "sub", "icon", "section"}]. state: listener panel state dict."""
    state = state or {}
    cv.delete("all")
    cv.create_rectangle(0, 0, w, h, fill=ED["bg"], outline="")
    for y in range(0, int(h), 4):        # faint scan lines
        cv.create_line(0, y, w, y, fill=ED["scan"])
    cv.create_text(16, 30, text="HOME", anchor="w", fill=ED["orange"], font=font(18, True))
    info = state.get("where") or ""
    cv.create_text(w - 16, 30, text=info.upper(), anchor="e", fill=ED["mid"], font=font(11))
    cv.create_line(16, 48, w - 16, 48, fill=ED["orange"], width=2)
    names, counts = _sections(tiles)
    rects, heads, lst = hub_layout(w, h, counts, listener_w=0 if not listener else 300,
                                   listener_h=0 if not listener else 150)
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
    cv.create_text(16, h - 16, text=f"VoxPilot {__version__}  ·  Listening keeps running on every page.  "
                                    "Right-click your own apps to edit them.", anchor="w", fill=ED["faint"],
                   font=font(9))
    return rects, lst


def draw_listener(cv, rect, st, font):
    x0, y0, x1, y1 = rect
    on = st.get("listening")
    awake = st.get("awake")
    edge = ED["orange"] if on else ED["dim"]
    _cut(cv, x0, y0, x1, y1, c=14, fill=ED["panel"], outline=edge, width=2 if awake else 1)
    cv.create_rectangle(x0, y0, x0 + 4, y1 - 14, fill=edge, outline="")
    label = (f"LISTENING · {awake.upper()}" if awake else (st.get("idle") or "LISTENING")) if on else "NOT LISTENING"
    dot = ED["bright"] if on and ((int(time.monotonic() * 2) % 2 and not st.get("idle")) or awake) else ED["dim"]
    cv.create_oval(x0 + 16, y0 + 15, x0 + 26, y0 + 25, fill=dot, outline="")
    cv.create_text(x0 + 34, y0 + 20, text=label, anchor="w", fill=ED["orange"] if on else ED["mid"],
                   font=font(12, True))
    # mic level: segmented bar
    lvl = float(st.get("level", 0.0)) if on and not st.get("idle") else 0.0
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


# ---- navigation bar (pure drawing, also used for previews) ----------------------------
TEST_BLUE = "#59b8ff"     # test mode (like Elite's blue shields): clearly not "live"
NAV_H = 54
SHORT_TABS = {"board": "CREW", "finder": "STATIONS", "riches": "RICHES", "hud": "HUD", "loadout": "LOADOUT",
              "materials": "MATS", "colony": "COLONY", "exobio": "EXOBIO",
              "aliens": "XENO", "exploration": "EXPLORE",
              "earnings": "EARN", "settings": "SETTINGS", "carrier": "CARRIER", "combat": "COMBAT"}





def draw_nav(cv, w, active, hover=None, st=None, font=lambda size, bold=False: ("Segoe UI", size), tabs=True,
             can_back=False, tab_list=None):
    """The bar across the top: logo, a back button, one tab per program, and the listener in the right-hand
    corner. tabs=False (on Home, whose tiles open every program) shows only the logo, back and the listener.
    can_back: there's a page to go back to (otherwise the back button is dimmed).
    Returns {name: rect} for the tabs and the listener's buttons."""
    st = st or {}
    h = NAV_H
    cv.delete("all")
    cv.create_rectangle(0, 0, w, h, fill=ED["panel"], outline="")
    cv.create_line(0, h - 1, w, h - 1, fill=ED["orange"], width=2)
    cv.create_polygon(14, 14, 24, 14, 14, 40, fill=ED["orange"], outline="")        # little ◢ mark
    cv.create_text(30, h / 2 - 1, text="VOXPILOT", anchor="w", fill=ED["orange"], font=font(16, True))
    hits = {}
    x = 142
    def measure(text, size, bold=True):
        try:
            from tkinter import font as tkfont
            f = font(size, bold)
            return (f if hasattr(f, "measure") else tkfont.Font(font=f)).measure(text)
        except Exception:
            return len(text) * size * 0.75
    # back
    bw_ = measure("‹  BACK", 10) + 20
    hot = hover == "back" and can_back
    cv.create_rectangle(x, 14, x + bw_, h - 14, fill=ED["faint"] if hot else ED["panel"],
                        outline=ED["orange"] if can_back else ED["faint"])
    cv.create_text(x + bw_ / 2, h / 2, text="‹  BACK", font=font(10, True),
                   fill=(ED["bright"] if hot else ED["orange"]) if can_back else ED["faint"])
    if can_back:
        hits["back"] = (x, 10, x + bw_, h - 10)
    x += bw_ + 14
    pages = (tab_list or NAV_TABS) if tabs else []
    # narrow window: short tab names, so the listener keeps its room; still too many: drop tabs from the
    # end (never the page you're on or Settings) until they fit
    room = w - 420
    def width(ps):
        return x + sum(measure(lb, 10) + 26 for _n, lb in ps)
    if pages and width(pages) > room:
        pages = [(n, SHORT_TABS.get(n, lb)) for n, lb in pages]
        while len(pages) > 1 and width(pages) > room:
            drop = next((i for i in range(len(pages) - 1, -1, -1) if pages[i][0] not in (active, "settings")), None)
            if drop is None:
                break
            pages.pop(drop)
    for name, label in pages:
        tw = measure(label, 10) + 22
        on, hot = name == active, name == hover
        if on:
            cv.create_polygon(x, 10, x + tw, 10, x + tw, h - 8, x + 10, h - 8, x, h - 18, fill=ED["orange"],
                              outline="")
        elif hot:
            cv.create_polygon(x, 10, x + tw, 10, x + tw, h - 8, x + 10, h - 8, x, h - 18, fill=ED["faint"],
                              outline="")
        cv.create_text(x + tw / 2, h / 2 - 1, text=label, fill=ED["ink"] if on else (ED["bright"] if hot else ED["mid"]),
                       font=font(10, True))
        hits[name] = (x, 6, x + tw, h - 6)
        x += tw + 4
    # listener, right-hand corner
    on, awake = st.get("listening"), st.get("awake")
    rx1 = w - 12
    bw = 74
    bx0 = rx1 - bw
    hotb = hover == "toggle"
    cv.create_rectangle(bx0, 14, rx1, h - 14, fill=ED["orange"] if (on or hotb) else ED["faint"], outline="")
    cv.create_text((bx0 + rx1) / 2, h / 2, text="STOP" if on else "LISTEN",
                   fill=ED["ink"] if (on or hotb) else ED["orange"], font=font(10, True))
    hits["toggle"] = (bx0, 14, rx1, h - 14)
    px1 = bx0 - 8
    px0 = px1 - 26
    hotp = hover == "pop"
    cv.create_rectangle(px0, 14, px1, h - 14, fill=ED["orange"] if hotp else ED["faint"], outline="")
    cv.create_rectangle(px0 + 7, 21, px1 - 7, h - 21, outline=ED["ink"] if hotp else ED["orange"])
    hits["pop"] = (px0, 14, px1, h - 14)
    # test mode: fire commands without pressing anything
    test = st.get("test")
    tx1 = px0 - 8
    tx0 = tx1 - 48
    hott = hover == "test"
    cv.create_rectangle(tx0, 14, tx1, h - 14, fill=TEST_BLUE if test else (ED["faint"] if not hott else ED["dim"]),
                        outline=TEST_BLUE if (hott or test) else "")
    cv.create_text((tx0 + tx1) / 2, h / 2, text="TEST", fill=ED["ink"] if test else (TEST_BLUE if hott else ED["mid"]),
                   font=font(9, True))
    hits["test"] = (tx0, 14, tx1, h - 14)
    lx1 = tx0 - 12
    lx0 = max(x + 14, lx1 - (380 if tabs else 560))
    # row 1: status and mic level
    label = (f"LISTENING · {awake.upper()}" if awake else (st.get("idle") or "LISTENING")) if on else "NOT LISTENING"
    if test:
        label = "TEST MODE · " + (awake.upper() if (on and awake) else ("LISTENING" if on else "NOT LISTENING"))
    dot = ED["bright"] if on and ((int(time.monotonic() * 2) % 2 and not st.get("idle")) or awake) else ED["dim"]
    if test and on:
        dot = TEST_BLUE if (int(time.monotonic() * 2) % 2 or awake) else ED["dim"]
    cv.create_oval(lx0, 10, lx0 + 9, 19, fill=dot, outline="")
    lab_w = min(measure(label, 10) + 8, (lx1 - lx0) * 0.68)
    cv.create_text(lx0 + 15, 14.5, text=label, anchor="w", fill=TEST_BLUE if test else (ED["orange"] if on else ED["mid"]),
                   font=font(10, True), width=lab_w)
    mx0 = lx0 + 15 + lab_w + 8
    if lx1 - mx0 > 40:
        n = max(6, min(18, int((lx1 - mx0) / 9)))
        lvl = float(st.get("level", 0.0)) if on and not st.get("idle") else 0.0
        sw = (lx1 - mx0 - (n - 1) * 3) / n
        for i in range(n):
            sx = mx0 + i * (sw + 3)
            cv.create_rectangle(sx, 11, sx + sw, 18, fill=ED["orange"] if i / n < lvl else ED["faint"], outline="")
    # row 2: scrolling ticker of the last few words you said (newest on the right)
    ty0, ty1 = 25, h - 9
    cv.create_rectangle(lx0, ty0, lx1, ty1, fill=ED["bg"], outline=ED["faint"])
    cv.create_text(lx0 + 7, (ty0 + ty1) / 2, text="›", anchor="w", fill=ED["mid"], font=font(11, True))
    said = st.get("said") or ""
    room = lx1 - lx0 - 26
    if said:
        shown = ticker_window(said, room, lambda t: measure(t, 10, bold=False))
        fresh = st.get("said_age", 99) < 8
        cv.create_text(lx0 + 20, (ty0 + ty1) / 2, text=shown, anchor="w", fill=ED["bright"] if fresh else ED["dim"],
                       font=font(10))
    elif on and st.get("show_words", True):
        cv.create_text(lx0 + 20, (ty0 + ty1) / 2, text="say something…", anchor="w", fill=ED["faint"], font=font(10))
    hits["listener"] = (lx0, 8, lx1, h - 8)
    return hits


def ticker_window(text: str, width: float, measure) -> str:
    """The right-hand end of text that fits in width (the ticker scrolls left as new words arrive)."""
    if measure(text) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:                                 # smallest start index that fits, with a leading "…"
        mid = (lo + hi) // 2
        if measure("…" + text[mid:]) <= width:
            hi = mid
        else:
            lo = mid + 1
    return "…" + text[lo:]


def ticker_step(shown: str, target: str, prev_target: str) -> str:
    """Advance the typewriter: new words type in from the right a few letters per frame. If old words
    dropped off the front of target, keep the same lag so nothing jumps."""
    if not target:
        return ""
    if not target.startswith(shown):
        lag = max(0, len(prev_target) - len(shown))
        shown = target[:max(0, len(target) - lag)]
        if not target.startswith(shown):
            shown = target
    missing = len(target) - len(shown)
    if missing <= 0:
        return target
    return target[:len(shown) + max(2, missing // 3)]


# ---- the main window -----------------------------------------------------------------
class HomeView(tk.Frame):
    """Launch tiles: VoxPilot's programs, Elite, companion apps, your apps and websites."""

    def __init__(self, master, shell):
        super().__init__(master, bg=ED["bg"])
        self.shell = shell
        self.ctl = shell.ctl
        self.cv = tk.Canvas(self, bg=ED["bg"], highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.hover = None
        self.rects = []
        self.tiles = []
        self.cv.bind("<Configure>", lambda e: self.redraw())
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Leave>", lambda e: self._set_hover(None))
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<Button-3>", self.on_right_click)
        self.build_tiles()

    def build_tiles(self):
        sh = self.shell
        t = [
            dict(title="Voice commands", sub="Your commands and phrases", icon="mic", section="VoxPilot",
                 action=lambda: sh.show("voice")),
            dict(title="Crew board", sub="See your crew's commands", icon="board", section="VoxPilot",
                 action=lambda: sh.show("board")),
            dict(title="Station finder", sub='"Navigator, find …"', icon="finder", section="VoxPilot",
                 action=lambda: sh.show("finder")),
            dict(title="Settings", sub="Engine, listening, voices, privacy", icon="settings", section="VoxPilot",
                 action=lambda: sh.show("settings")),
            dict(title="Elite controls", sub="Import your own keybinds", icon="import", section="VoxPilot",
                 action=lambda: sh.app.import_binds()),
            dict(title="Ship loadout", sub="Outfit, engineer, cost & power", icon="loadout", section="Commander tools",
                 action=lambda: sh.show("loadout")),
            dict(title="Engineering", sub="Materials, traders, brokers", icon="materials",
                 section="Commander tools", action=lambda: sh.show("materials")),
            dict(title="Trade", sub="Routes and commodity prices", icon="trade", section="Commander tools",
                 action=lambda: sh.show("trade")),
            dict(title="Mining", sub="Hotspots, prospects, prices", icon="mining", section="Commander tools",
                 action=lambda: sh.show("mining")),
            dict(title="Exploration", sub="Bodies, neutron routes, riches", icon="riches", section="Commander tools",
                 action=lambda: sh.show("exploration")),
            dict(title="Exobiology", sub="Bio signals, samples, species", icon="exobio", section="Commander tools",
                 action=lambda: sh.show("exobio")),
            dict(title="Xeno", sub="Guardian and Thargoid sites, ships", icon="aliens", section="Commander tools",
                 action=lambda: sh.show("aliens")),
            dict(title="Combat", sub="Bounties, bonds, conflict zones", icon="combat", section="Commander tools",
                 action=lambda: sh.show("combat")),
            dict(title="Earnings", sub="Credits this session", icon="earnings", section="Commander tools",
                 action=lambda: sh.show("earnings")),
            dict(title="Fleet carrier", sub="Fuel, jumps, orders", icon="carrier", section="Commander tools",
                 action=lambda: sh.show("carrier")),
            dict(title="Colonization", sub="Construction deliveries", icon="colony", section="Commander tools",
                 action=lambda: sh.show("colony")),
            dict(title="Ship HUD color", sub="Themes, per-ship colors", icon="hud", section="Commander tools",
                 action=lambda: sh.show("hud")),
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
        t.append(dict(title="Add an app", sub="Program, file or website", icon="add", section="Your apps",
                      action=self.add_app))
        for title, sub, url in WEBSITES:
            t.append(dict(title=title, sub=sub, icon="web", section="Websites", action=lambda u=url: self._open(u)))
        order = ["VoxPilot", "Commander tools", "Game & tools", "Your apps", "Websites"]
        self.tiles = sorted(t, key=lambda d: order.index(d["section"]))
        self.redraw()

    def _open(self, target, args=""):
        try:
            open_target(target, args)
        except Exception as e:
            messagebox.showerror("Open", f"Couldn't open {target}:\n{e}", parent=self)

    def launch_elite(self):
        if steam_installed():
            self._open(ELITE_STEAM)
            return
        p = find_first(ELITE_LAUNCHERS)
        if p:
            self._open(str(p))
            return
        messagebox.showinfo("Elite Dangerous", "I couldn't find Elite's launcher. Add it with \"Add an app\" "
                                               "(EDLaunch.exe in your Elite install folder).", parent=self)

    def add_app(self, existing: dict | None = None):
        d = AppDialog(self.winfo_toplevel(), existing, font=self.shell.font)
        self.wait_window(d)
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
        m = tk.Menu(self, tearoff=0, bg=ED["panel"], fg=ED["orange"], activebackground=ED["orange"],
                    activeforeground=ED["ink"], bd=0)
        m.add_command(label="Edit…", command=lambda: self.add_app(app))
        m.add_command(label="Remove", command=lambda: self._remove(app))
        m.tk_popup(e.x_root, e.y_root)

    def _remove(self, app):
        if messagebox.askyesno("Remove app", f'Remove "{app.get("name")}" from the home page?', parent=self):
            self.ctl.settings["hub_apps"] = [a for a in self.ctl.settings.get("hub_apps", []) if a is not app]
            self.ctl.save_settings()
            self.build_tiles()

    def redraw(self):
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        if w < 50:
            return
        self.rects, _lst = draw_hub(self.cv, w, h, self.tiles, self.hover, self.shell.state(), self.shell.font)

    def on_show(self):
        self.redraw()

    def _tile_at(self, x, y):
        return next((i for i, r in enumerate(self.rects) if _inside(r, x, y)), None)

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self.cv.configure(cursor="hand2" if i is not None else "")
            self.redraw()

    def on_motion(self, e):
        self._set_hover(self._tile_at(e.x, e.y))

    def on_click(self, e):
        i = self._tile_at(e.x, e.y)
        if i is not None:
            try:
                self.tiles[i]["action"]()
            except Exception as ex:
                messagebox.showerror("VoxPilot", str(ex), parent=self)


class Shell:
    """VoxPilot's one window: navigation bar on top, the chosen program below."""

    def __init__(self, root: tk.Tk, ctl):
        from .gui import App
        from .theme import UF, apply
        self.root = root
        self.ctl = ctl
        try:                                       # start in your ship's HUD color, before anything is drawn
            from . import shipcolours as sc
            from .overlay import settings as ov_settings
            if ctl.settings.get("match_hud", True) or ov_settings(ctl.settings).get("match_hud", True):
                sc.detect(ctl.current_ship(), force=True)
            sc.register_palettes()
            if ctl.settings.get("match_hud", True):
                sc.RECOLOURER.set_primary(sc.CURRENT["primary"])
        except Exception:
            pass
        apply(root)
        root.title("VoxPilot")
        root.configure(bg=ED["bg"])
        root.geometry(ctl.settings.get("hub_geometry") or "1240x800")
        root.minsize(1000, 640)
        self.font = UF
        self.level = 0.0
        self.mini = None
        self.hover = None
        self.hits = {}
        self.current = None
        self.previous = None
        self.history: list[str] = []                 # pages you came from, newest last (for BACK)
        self.ticker = ""              # what the ticker shows now (types in toward ctl.said_text())
        self._ticker_target = ""
        self.nav = tk.Canvas(root, height=NAV_H, bg=ED["panel"], highlightthickness=0)
        self.nav.pack(fill="x", side="top")
        self.nav.bind("<Configure>", lambda e: self.draw_nav())
        self.nav.bind("<Motion>", self._nav_motion)
        self.nav.bind("<Leave>", lambda e: self._nav_hover(None))
        self.nav.bind("<Button-1>", self._nav_click)
        self.body = tk.Frame(root, bg=ED["bg"])
        self.body.pack(fill="both", expand=True)
        self.pages: dict = {}
        voice = ttk.Frame(self.body)
        self.pages["voice"] = voice
        self.app = App(voice, ctl, shell=self)   # its event pump keeps running on every page
        self.pages["settings"] = self.app.settings_page
        self.pages["home"] = HomeView(self.body, self)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self._bind_nav_keys()
        root.bind_all("<Alt-Left>", lambda e: self.back())        # like a web browser
        self.show(ctl.settings.get("last_page") if ctl.settings.get("last_page") in dict(PAGES) else "home")
        if ctl.settings.get("hub_mini"):
            root.after(400, self.toggle_mini)
        self._loop()

    # ---- pages
    def page(self, name):
        if name not in self.pages:
            if name == "board":
                from .crewboard import BoardView
                v = BoardView(self.body, self.ctl, on_popout=self.app.toggle_board)
                v.set_listening(self.ctl.listening)
                self.app.board_view = v
            elif name == "finder":
                from .finderwin import FinderPanel
                v = FinderPanel(self.body, self.ctl)
            elif name == "riches":                  # Road to Riches is a tab of Exploration
                v = self.page("exploration").riches
            elif name == "loadout":
                from .loadoutwin import LoadoutPanel
                v = LoadoutPanel(self.body, self.ctl)
            elif name in ("materials", "mining", "earnings", "carrier", "colony", "exobio", "combat", "exploration",
                          "aliens"):
                from . import commanderwin as cw
                v = {"materials": cw.MaterialsPanel, "mining": cw.MiningPanel, "earnings": cw.SessionPanel,
                     "carrier": cw.CarrierPanel, "colony": cw.ColonyPanel, "exobio": cw.ExobioPanel,
                     "combat": cw.CombatPanel, "exploration": cw.ExplorationPanel,
                     "aliens": cw.AlienPanel}[name](self.body, self.ctl)
            elif name == "trade":
                from .tradewin import TradePanel
                v = TradePanel(self.body, self.ctl)
            elif name == "hud":
                from .hudeditor import HudPage
                v = HudPage(self.body, log=self.ctl.log, current_ship=self.ctl.current_ship)
            else:
                raise KeyError(name)
            v.shell = self
            self.pages[name] = v
        return self.pages[name]

    def show(self, name, bring_up=False, _going_back=False):
        """Switch to a page. bring_up: also restore VoxPilot if it's minimized (by voice), handing keyboard
        focus straight back to Elite if Elite had it, so your next commands still reach the game."""
        if name == "riches":                         # Road to Riches lives in the Exploration tool, as a tab
            ex = self.show("exploration", bring_up, _going_back)
            ex.pick_section("riches")
            return self.page("riches")
        p = self.page(name)
        if bring_up:
            self._bring_up()
        if self.current == name:
            return p
        if self.current:
            if not _going_back:                      # remember where you were, for BACK
                self.history.append(self.current)
                del self.history[:-40]
            self.previous = self.current
            self.pages[self.current].pack_forget()
        p.pack(fill="both", expand=True)
        self.current = name
        if hasattr(p, "on_show"):
            p.on_show()
        self.ctl.settings["last_page"] = name
        self.draw_nav()
        return p

    def back(self):
        """Back to the page you were on before: the nav bar's BACK, Alt+Left, or "close the crew board"."""
        while self.history and self.history[-1] == self.current:
            self.history.pop()
        if self.history:
            self.show(self.history.pop(), _going_back=True)
        elif self.current != "home":
            self.show("home", _going_back=True)

    @property
    def can_back(self) -> bool:
        return any(p != self.current for p in self.history) or self.current != "home"

    def _bring_up(self):
        from . import keys
        try:
            if self.root.state() == "iconic":
                elite_had_focus = keys.elite_is_active()
                self.root.deiconify()
                if elite_had_focus:
                    self.root.after(200, keys.focus_elite)
            else:
                self.root.lift()
        except tk.TclError:
            pass

    # ---- events forwarded by the voice-commands page's event pump
    def on_event(self, kind, data):
        if kind == "level":
            self.level = max(float(data), self.level * 0.6)
        elif kind == "finder_busy":
            q, text, spoken = data
            if spoken and self.ctl.settings.get("finder_open", True):
                self.show("finder")                  # show your search straight away, while it runs
            if "finder" in self.pages:
                self.pages["finder"].busy(q, text)
        elif kind == "riches_busy":
            if "riches" in self.pages:
                self.pages["riches"].busy(data)
        elif kind == "riches":
            self.show("riches")
            self.pages["riches"].show(data)
        elif kind in ("riches_progress", "riches_cleared"):
            if "riches" in self.pages:
                self.pages["riches"].show(self.ctl.riches)
        elif kind == "riches_pick":
            if "riches" in self.pages:
                self.pages["riches"].select_system(data)
        elif kind == "finder_cleared":
            if "finder" in self.pages:
                self.pages["finder"].clear_view()
        elif kind == "finder":
            res, spoken = data
            if spoken and self.ctl.settings.get("finder_open", True):
                self.show("finder")
            if "finder" in self.pages:
                self.pages["finder"].show(res)
        elif kind == "finder_pick":
            if "finder" in self.pages:
                self.pages["finder"].select(data)
        elif kind in ("ship", "location"):
            if "finder" in self.pages:
                self.pages["finder"].refresh_where()
            if "riches" in self.pages:
                self.pages["riches"].refresh_where()
            if kind == "ship" and "hud" in self.pages:
                self.pages["hud"].fill_ships()
        elif kind == "hud_live" and "hud" in self.pages:
            self.pages["hud"].live.on_show()
        elif kind == "hud_pending" and "hud" in self.pages:
            self.pages["hud"].status.configure(
                text=f'Saved "{data["theme"]}" for your {data["ship"]}. Elite only reads HUD colors when it starts: '
                     "restart Elite to see it.")
            if self.current == "home":
                self.pages["home"].redraw()

    def state(self) -> dict:
        ctl = self.ctl
        where = ""
        if ctl.journal is not None:
            w = ctl.journal.where
            ship = ctl.journal.current
            where = "  ·  ".join(x for x in ((ship.label if ship else ""), (w.system or "")) if x)
        # who's awake comes from the matcher itself (not remembered events), so it clears the moment the
        # listening window ends, however it ends
        awake = None
        idle = ""
        if ctl.listening:
            if ctl.settings.get("mode") == "ptt":
                # push-to-talk: lit up while the key is held, otherwise says which key to hold
                if getattr(ctl, "ptt_active", False):
                    awake = "push-to-talk"
                else:
                    from . import keys
                    idle = f"HOLD {keys.label(ctl.settings.get('ptt_key', 'Mouse4')).upper()} TO TALK"
            elif ctl.matcher.is_awake():
                awake = ctl.matcher.awake_word
            elif ctl.finder_pending:
                awake = ctl.finder_pending.get("word")
        return {"listening": ctl.listening, "awake": awake, "idle": idle, "level": self.level,
                "last": ctl.last_command, "where": where, "said": self.ticker,
                "said_age": time.monotonic() - ctl.said_at, "show_words": ctl.settings.get("show_words", True),
                "test": ctl.test_mode}

    # ---- navigation bar
    def nav_tabs(self) -> list[tuple]:
        return nav_tabs(self.ctl.settings.get("nav_tabs"))

    def set_nav_tabs(self, names):
        """Save the nav bar's tabs (Settings > Navigation bar) and show them straight away."""
        self.ctl.settings["nav_tabs"] = [n for n, _l in nav_tabs(list(names))]
        self.ctl.save_settings()
        self._bind_nav_keys()
        self.draw_nav()

    def _bind_nav_keys(self):
        """Ctrl+1 … Ctrl+9 open the nav bar's tabs, in order."""
        tabs = self.nav_tabs()
        for i in range(1, MAX_NAV + 1):
            if i <= len(tabs):
                self.root.bind_all(f"<Control-Key-{i}>", lambda e, n=tabs[i - 1][0]: self.show(n))
            else:
                self.root.unbind_all(f"<Control-Key-{i}>")

    def draw_nav(self):
        w = self.nav.winfo_width()
        if w < 50:
            return
        self.hits = draw_nav(self.nav, w, self.current, self.hover, self.state(), self.font,
                             tabs=self.current != "home", can_back=self.can_back, tab_list=self.nav_tabs())

    def _hit(self, x, y):
        return next((k for k, r in self.hits.items() if k != "listener" and _inside(r, x, y)), None)

    def _nav_hover(self, k):
        if k != self.hover:
            self.hover = k
            self.nav.configure(cursor="hand2" if k else "")
            self.draw_nav()

    def _nav_motion(self, e):
        self._nav_hover(self._hit(e.x, e.y))

    def _nav_click(self, e):
        k = self._hit(e.x, e.y)
        if k == "toggle":
            self.app.toggle_listening()
        elif k == "pop":
            self.toggle_mini()
        elif k == "test":
            self.ctl.set_test_mode(not self.ctl.test_mode)
            self.draw_nav()
        elif k == "back":
            self.back()
        elif k in dict(PAGES):
            self.show(k)

    def _loop(self):
        """Keep the listener status alive: redraws only the small navigation bar, and nothing while minimized."""
        self.level *= 0.85
        target = self.ctl.said_text() if self.ctl.settings.get("show_words", True) else ""
        self.ticker = ticker_step(self.ticker, target, self._ticker_target)
        self._ticker_target = target
        try:
            if self.root.state() != "iconic":
                self.draw_nav()
            if self.mini is not None:
                self.mini.draw(self.state())
        except tk.TclError:
            return
        self.root.after(40 if self.ticker != target else 120, self._loop)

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


Hub = Shell   # old name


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
        pos = hub.ctl.settings.get("hub_mini_pos")
        if pos:
            x, y = pos
        else:                                         # first time: inside VoxPilot's window, bottom right
            r = hub.root
            r.update_idletasks()
            x = r.winfo_rootx() + r.winfo_width() - self.W - 18
            y = r.winfo_rooty() + r.winfo_height() - self.H - 18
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
        dot = ED["bright"] if on and ((int(time.monotonic() * 2) % 2 and not st.get("idle")) or awake) else ED["dim"]
        cv.create_oval(12, 13, 21, 22, fill=dot, outline="")
        cv.create_text(28, 17, anchor="w", fill=ED["orange"] if on else ED["mid"], font=f(10, True),
                       text=(("TEST · " if st.get("test") else "")
                             + ((f"LISTENING · {awake.upper()}" if awake else (st.get("idle") or "VOXPILOT LISTENING"))
                                if on else "VOXPILOT · NOT LISTENING")))
        lvl = float(st.get("level", 0)) if on and not st.get("idle") else 0
        n = 14
        for i in range(n):
            x = 12 + i * 16
            cv.create_rectangle(x, 32, x + 12, 37, fill=ED["orange"] if i / n < lvl else ED["faint"], outline="")
        said = st.get("said") or ""
        if said and st.get("said_age", 99) < 20:
            def m(t):
                try:
                    from tkinter import font as tkfont
                    ff = f(9)
                    return (ff if hasattr(ff, "measure") else tkfont.Font(font=ff)).measure(t)
                except Exception:
                    return len(t) * 6.5
            cv.create_text(12, 52, anchor="w", fill=ED["bright"], font=f(9), text="› " + ticker_window(said, w - 34, m))
        else:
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
            self.hub.root.focus_force()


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
        from .popups import popup
        popup(self, master, upper=True)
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
