"""In-game overlay: a see-through, click-through strip of HUD-style text drawn over Elite (borderless or windowed
mode; exclusive fullscreen draws over everything else). It shows whether VoxPilot is listening (and who's
awake, or the push-to-talk key), the command it just ran and what the crew said back, then fades them out.
It never takes focus or clicks, and by default only shows while Elite is the window in front.

Nothing here is saved: the lines live in memory for a few seconds."""
from __future__ import annotations

import collections
import time

DEFAULTS = {"on": True, "corner": "top right", "size": 11, "opacity": 0.9, "elite_only": True, "status": True,
            "commands": True, "replies": True, "seconds": 7, "offset_x": 24, "offset_y": 120}
CORNERS = ["top left", "top centre", "top right", "bottom left", "bottom centre", "bottom right"]
WIDTH = 460
KEY_COLOUR = "#010101"          # see-through: the window's background, and anything drawn in it, is invisible


def settings(all_settings: dict) -> dict:
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (all_settings.get("overlay") or {}).items() if k in DEFAULTS})
    return out


class Notes:
    """The last few things to show (commands, crew replies), each with when it happened."""

    def __init__(self):
        self.items = collections.deque(maxlen=6)

    def add(self, kind: str, text: str, who: str = ""):
        text = " ".join(str(text or "").split())
        if text:
            self.items.append((time.monotonic(), kind, text, who))


def status_line(ctl) -> tuple[str, bool]:
    """(what the listener says, whether it's lit up): like the listener at the top right of VoxPilot."""
    from . import keys
    if not getattr(ctl, "listening", False):
        return "VOXPILOT · NOT LISTENING", False
    test = "TEST · " if getattr(ctl, "test_mode", False) else ""
    s = getattr(ctl, "settings", {}) or {}
    if s.get("mode") == "ptt":
        if getattr(ctl, "ptt_active", False):
            return test + "LISTENING · PUSH-TO-TALK", True
        return test + f"HOLD {keys.label(s.get('ptt_key', 'Mouse4')).upper()} TO TALK", False
    m = getattr(ctl, "matcher", None)
    if m is not None and m.is_awake():
        return test + f"LISTENING · {str(m.awake_word or '').upper()}", True
    fp = getattr(ctl, "finder_pending", None)
    if fp:
        return test + f"LISTENING · {str(fp.get('word', '')).upper()}", True
    return test + "VOXPILOT LISTENING", False


def lines(ctl, notes: Notes, opts: dict, now: float | None = None) -> list[tuple[str, str, float]]:
    """What to draw, top to bottom: (kind, text, how visible 0..1). kinds: status, status_lit, command, reply."""
    now = time.monotonic() if now is None else now
    out = []
    if opts["status"]:
        text, lit = status_line(ctl)
        out.append(("status_lit" if lit else "status", text, 1.0))
    life = max(2.0, float(opts["seconds"]))
    for t, kind, text, who in notes.items:
        age = now - t
        if age > life or (kind == "command" and not opts["commands"]) or (kind == "reply" and not opts["replies"]):
            continue
        fade = 1.0 if age < life - 1.5 else max(0.0, (life - age) / 1.5)
        shown = f"› {text}" if kind == "command" else (f"{who.upper()}: {text}" if who else text)
        out.append((kind, shown, fade))
    return out


def place(corner: str, sw: int, sh: int, w: int, h: int, dx: int, dy: int) -> tuple[int, int]:
    """Where the overlay's top-left corner goes on a screen sw x sh."""
    x = dx if "left" in corner else sw - w - dx if "right" in corner else (sw - w) // 2
    y = dy if corner.startswith("top") else sh - h - dy
    return int(x), int(y)


def _mix(hex_colour: str, k: float) -> str:
    """The colour faded towards the see-through background (k=1 full, 0 gone)."""
    c = hex_colour.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    k = max(0.0, min(1.0, k))
    return "#%02x%02x%02x" % tuple(max(2, int(v * k)) for v in (r, g, b))


class Overlay:
    """The window. Call update() often (the app's tick); it hides itself when it shouldn't show."""

    def __init__(self, root, ctl, notes: Notes):
        import tkinter as tk
        from .crewboard import ED, FONT_PREFS
        self.tk, self.ED = tk, ED
        self.ctl, self.notes = ctl, notes
        self.win = None
        self.cv = None
        self.root = root
        self.shown = False
        self.family = "Segoe UI"
        try:
            from tkinter import font as tkfont
            fams = set(tkfont.families(root))
            self.family = next((f for f in FONT_PREFS if f in fams), "Segoe UI")
        except Exception:
            pass
        self._last = None

    def _make(self):
        tk = self.tk
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=KEY_COLOUR)
        try:
            w.attributes("-transparentcolor", KEY_COLOUR)     # Windows: the background is see-through
        except tk.TclError:
            pass
        self.cv = tk.Canvas(w, width=WIDTH, height=40, bg=KEY_COLOUR, highlightthickness=0)
        self.cv.pack()
        w.update_idletasks()
        _click_through(w)
        self.win = w

    def close(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None

    def _hide(self):
        if self.win is not None and self.shown:
            try:
                self.win.attributes("-alpha", 0.0)    # not withdrawn: showing again mustn't take Elite's focus
            except self.tk.TclError:
                pass
        self.shown = False

    def update(self):
        from . import keys
        opts = settings(self.ctl.settings)
        if not opts["on"]:
            self._hide()
            return
        if opts["elite_only"] and keys.IS_WINDOWS and not keys.elite_is_active():
            self._hide()
            return
        rows = lines(self.ctl, self.notes, opts)
        if not rows:
            self._hide()
            return
        if self.win is None:
            self._make()
        size = max(8, min(28, int(opts["size"])))
        key = (tuple((k, t, round(f, 2)) for k, t, f in rows), size, opts["corner"], opts["offset_x"],
               opts["offset_y"])
        if key != self._last or not self.shown:
            self._last = key
            self._draw(rows, size, opts)
        if not self.shown:
            try:
                self.win.attributes("-alpha", max(0.2, min(1.0, float(opts["opacity"]))))
            except self.tk.TclError:
                pass
            self.shown = True

    def _draw(self, rows, size, opts):
        ED, cv = self.ED, self.cv
        cv.delete("all")
        right = "right" in opts["corner"]
        centre = "centre" in opts["corner"]
        anchor = "ne" if right else "n" if centre else "nw"
        x = WIDTH - 4 if right else WIDTH // 2 if centre else 4
        y = 2
        for kind, text, fade in rows:
            big = kind in ("status", "status_lit")
            fs = size if big else size + 1
            font = (self.family, fs, "bold") if big or kind == "command" else (self.family, fs)
            colour = {"status": ED["mid"], "status_lit": ED["bright"], "command": ED["orange"],
                      "reply": ED["bright"]}[kind]
            if big:
                text = "● " + text if not right else text + " ●"
            # a dark edge keeps the text readable over bright space
            for ox, oy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                cv.create_text(x + ox, y + oy, text=text, anchor=anchor, font=font, fill="#000000",
                               width=WIDTH - 8)
            item = cv.create_text(x, y, text=text, anchor=anchor, font=font, fill=_mix(colour, fade),
                                  width=WIDTH - 8)
            bbox = cv.bbox(item)
            y = (bbox[3] if bbox else y + fs * 2) + 4
        h = max(20, int(y))
        cv.configure(height=h)
        try:
            sw, sh = int(self.win.winfo_screenwidth()), int(self.win.winfo_screenheight())
        except (TypeError, ValueError):
            sw, sh = 1920, 1080
        px, py = place(opts["corner"], sw, sh, WIDTH, h, int(opts["offset_x"]), int(opts["offset_y"]))
        self.win.geometry(f"{WIDTH}x{h}+{px}+{py}")


def _click_through(win):
    """Windows: clicks go straight through to the game, and the overlay never takes focus or shows in the
    taskbar. (Our own handle to user32, so nobody else's ctypes declarations get in the way.)"""
    from . import keys
    if not keys.IS_WINDOWS:
        return
    try:
        import ctypes
        u = ctypes.WinDLL("user32")
        hwnd = u.GetParent(win.winfo_id()) or win.winfo_id()
        GWL_EXSTYLE = -20
        WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80000, 0x20, 0x80, 0x08000000
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW |
                         WS_EX_NOACTIVATE)
    except Exception:
        pass
