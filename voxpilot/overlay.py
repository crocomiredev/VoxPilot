"""In-game overlay, in two parts (Elite in Borderless or Windowed mode; exclusive Fullscreen draws over both):

- the HUD text: a see-through, click-through strip over Elite showing whether VoxPilot is listening (who's
  awake, or the push-to-talk key), the command it just ran and what the crew said back, fading out. It never
  takes focus or clicks, and by default only shows while Elite is in front.
- the helpers (Ctrl+F11): VoxPilot's own window turns into a borderless, see-through-ish, always-on-top panel
  over the game with every tool in it, ready for the mouse; Ctrl+F11 again puts it back and hands Elite the
  focus. While it's up, the HUD text can be dragged to where you want it.

Nothing here is saved but where things go: the lines live in memory for a few seconds."""
from __future__ import annotations

import collections
import time

DEFAULTS = {"on": True, "corner": "top right", "size": 11, "opacity": 0.9, "elite_only": True, "status": True,
            "commands": True, "replies": True, "samples": True, "seconds": 7, "offset_x": 24, "offset_y": 120,
            "panel": None, "panel_opacity": 0.94}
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


def sample_line(ctl) -> tuple[str, str] | None:
    """While you're sampling a species (from its first scan until the third, or until you leave the planet):
    (kind, text) with how far you are from your nearest earlier sample against the distance it needs, like the
    exobiology Sampling page. kind: sample_ok (far enough) or sample_near."""
    x = getattr(getattr(ctl, "commander", None), "exobio", None)
    cur = getattr(x, "current", None)
    if not cur:
        return None
    n = len(cur.get("samples") or [])
    head = f"{cur['species']}  {n}/3"
    need = int(cur.get("range") or 0)
    dists = x.distances()
    if dists:
        near = min(dists)
        ok = near >= need
        return ("sample_ok" if ok else "sample_near",
                f"{head}  ·  {near:,.0f} m of {need:,} m from your last sample" + ("  ✓" if ok else ""))
    where = f"need {need:,} m from your last sample" if x.position else "land to measure the distance"
    return "sample_near", f"{head}  ·  {where}"


def lines(ctl, notes: Notes, opts: dict, now: float | None = None) -> list[tuple[str, str, float]]:
    """What to draw, top to bottom: (kind, text, how visible 0..1). kinds: status, status_lit, sample_ok,
    sample_near, command, reply."""
    now = time.monotonic() if now is None else now
    out = []
    if opts["status"]:
        text, lit = status_line(ctl)
        out.append(("status_lit" if lit else "status", text, 1.0))
    if opts["samples"]:
        smp = sample_line(ctl)
        if smp:
            out.append((smp[0], smp[1], 1.0))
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


def corner_for(x: int, y: int, w: int, h: int, sw: int, sh: int) -> tuple[str, int, int]:
    """Where a dragged overlay sits, as a corner and distances from the edges (so it stays put at another
    resolution): the screen third its middle is in, top or bottom half."""
    cx, cy = x + w / 2, y + h / 2
    side = "left" if cx < sw / 3 else "right" if cx > sw * 2 / 3 else "centre"
    top = cy < sh / 2
    corner = ("top " if top else "bottom ") + side
    dx = max(0, x) if side == "left" else max(0, sw - x - w) if side == "right" else 0
    dy = max(0, y) if top else max(0, sh - y - h)
    return corner, int(dx), int(dy)


def panel_rect(saved, sw: int, sh: int) -> tuple[int, int, int, int]:
    """The helpers panel: where you last left it (kept on screen), or 72% of the screen, centred."""
    if isinstance(saved, (list, tuple)) and len(saved) == 4:
        x, y, w, h = (int(v) for v in saved)
        w, h = max(520, min(w, sw)), max(360, min(h, sh))
        return max(0, min(x, sw - w)), max(0, min(y, sh - h)), w, h
    w, h = int(sw * 0.72), int(sh * 0.72)
    return (sw - w) // 2, (sh - h) // 2, w, h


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
        self._editing = False
        self._dragging = None

    def _set_editing(self, on: bool):
        """While the helpers are up the HUD text takes the mouse (drag to move it); otherwise clicks go
        through to the game."""
        self._editing = on
        _click_through(self.win, not on)
        if on:
            self.cv.bind("<ButtonPress-1>", self._press)
            self.cv.bind("<B1-Motion>", self._move)
            self.cv.bind("<ButtonRelease-1>", self._release)
            self.cv.configure(cursor="fleur")
            try:
                self.win.lift()
            except self.tk.TclError:
                pass
        else:
            for ev in ("<ButtonPress-1>", "<B1-Motion>", "<ButtonRelease-1>"):
                self.cv.unbind(ev)
            self.cv.configure(cursor="")

    def _press(self, e):
        self._dragging = (e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y())

    def _move(self, e):
        if self._dragging:
            x0, y0, wx, wy = self._dragging
            self.win.geometry(f"+{wx + e.x_root - x0}+{wy + e.y_root - y0}")

    def _release(self, e):
        if not self._dragging:
            return
        self._dragging = None
        try:
            sw, sh = int(self.win.winfo_screenwidth()), int(self.win.winfo_screenheight())
            x, y = int(self.win.winfo_x()), int(self.win.winfo_y())
            w, h = int(self.win.winfo_width()), int(self.win.winfo_height())
        except (TypeError, ValueError, self.tk.TclError):
            return
        corner, dx, dy = corner_for(x, y, w, h, sw, sh)
        o = dict(self.ctl.settings.get("overlay") or {})
        o.update(corner=corner, offset_x=dx, offset_y=dy)
        self.ctl.settings["overlay"] = o
        save = getattr(self.ctl, "save_settings", None)
        if save:
            save()
        events = getattr(self.ctl, "ui_events", None)
        if events is not None:
            events.append(("overlay_moved", None))          # the settings tab shows the new place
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
        editing = bool(getattr(self.ctl, "overlay_editing", False))     # the helpers are up: drag it about
        if self.win is not None and editing != self._editing:
            self._set_editing(editing)
        if not opts["on"] and not editing:
            self._hide()
            return
        if opts["elite_only"] and keys.IS_WINDOWS and not keys.elite_is_active() and not editing:
            self._hide()
            return
        rows = lines(self.ctl, self.notes, opts)
        if editing and len(rows) < 2:
            rows = rows + [("reply", "HUD TEXT · DRAG TO MOVE IT", 1.0)]
        if not rows:
            self._hide()
            return
        if self.win is None:
            self._make()
            if editing:
                self._set_editing(True)
        if self._dragging:
            return
        size = max(8, min(28, int(opts["size"])))
        key = (tuple((k, t, round(f, 2)) for k, t, f in rows), size, opts["corner"], opts["offset_x"],
               opts["offset_y"], editing)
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
            font = (self.family, fs, "bold") if big or kind in ("command", "sample_ok", "sample_near") \
                else (self.family, fs)
            colour = {"status": ED["mid"], "status_lit": ED["bright"], "command": ED["orange"],
                      "reply": ED["bright"], "sample_ok": ED["bright"], "sample_near": "#ff4a3d"}[kind]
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
        if self._editing:
            cv.create_rectangle(1, 1, WIDTH - 2, h - 1, outline=ED["orange"], dash=(4, 3))
        cv.configure(height=h)
        try:
            sw, sh = int(self.win.winfo_screenwidth()), int(self.win.winfo_screenheight())
        except (TypeError, ValueError):
            sw, sh = 1920, 1080
        px, py = place(opts["corner"], sw, sh, WIDTH, h, int(opts["offset_x"]), int(opts["offset_y"]))
        self.win.geometry(f"{WIDTH}x{h}+{px}+{py}")


def _click_through(win, on: bool = True):
    """Windows: on, clicks go straight through to the game; off, the overlay takes the mouse (to drag it). It
    never takes focus or shows in the taskbar either way. (Our own handle to user32, so nobody else's ctypes
    declarations get in the way.)"""
    from . import keys
    if not keys.IS_WINDOWS:
        return
    try:
        import ctypes
        u = ctypes.WinDLL("user32")
        hwnd = u.GetParent(win.winfo_id()) or win.winfo_id()
        GWL_EXSTYLE = -20
        WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80000, 0x20, 0x80, 0x08000000
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        style = style | WS_EX_TRANSPARENT if on else style & ~WS_EX_TRANSPARENT
        u.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass


class HelpersMode:
    """Ctrl+F11: VoxPilot's own window (every tool in it) becomes a borderless, always-on-top panel over the game,
    with a bar to drag it by and a grip to resize it, and takes the mouse and keyboard. Ctrl+F11 again puts the
    window back as it was and gives Elite the focus back if it had it. before: the widget the bar goes above."""

    def __init__(self, root, ctl, before=None):
        self.root, self.ctl, self.before = root, ctl, before
        self.active = False
        self._saved = {}
        self._bar = None
        self._grip = None
        self._drag = None
        self._elite = False

    def toggle(self):
        (self.leave if self.active else self.enter)()

    def enter(self):
        import tkinter as tk
        from tkinter import ttk
        from . import keys
        from .crewboard import ED
        r = self.root
        if self.active:
            return
        self._elite = keys.elite_is_active()
        try:
            self._saved = {"geometry": r.geometry(), "state": r.state(), "minsize": r.minsize(),
                           "topmost": bool(r.attributes("-topmost"))}
        except tk.TclError:
            self._saved = {}
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        try:
            sw, sh = int(sw), int(sh)
        except (TypeError, ValueError):
            sw, sh = 1920, 1080
        x, y, w, h = panel_rect(settings(self.ctl.settings)["panel"], sw, sh)
        r.withdraw()
        r.overrideredirect(True)
        r.minsize(520, 360)
        r.geometry(f"{w}x{h}+{x}+{y}")
        r.attributes("-topmost", True)
        try:
            r.attributes("-alpha", max(0.5, min(1.0, float(settings(self.ctl.settings)["panel_opacity"]))))
        except (tk.TclError, TypeError, ValueError):
            pass
        bar = tk.Frame(r, bg=ED["orange"], height=24, cursor="fleur")
        lab = tk.Label(bar, text="VOXPILOT OVERLAY  ·  drag here to move it, the corner to resize  ·  "
                                 "Ctrl+F11 back to the game", bg=ED["orange"], fg=ED["ink"],
                       font=("Segoe UI", 9, "bold"), cursor="fleur")
        lab.pack(side="left", padx=8)
        close = tk.Label(bar, text="✕", bg=ED["orange"], fg=ED["ink"], font=("Segoe UI", 10, "bold"),
                         cursor="hand2")
        close.pack(side="right", padx=8)
        close.bind("<Button-1>", lambda e: self.leave())
        before = self.before
        if before is None:
            slaves = r.pack_slaves()
            before = slaves[0] if slaves else None
        kw = {"before": before} if before is not None else {}
        try:
            bar.pack(side="top", fill="x", **kw)
        except tk.TclError:
            bar.pack(side="top", fill="x")
        for wdg in (bar, lab):
            wdg.bind("<ButtonPress-1>", self._press)
            wdg.bind("<B1-Motion>", self._move)
            wdg.bind("<ButtonRelease-1>", lambda e: self._remember())
        grip = ttk.Sizegrip(r)
        grip.place(relx=1.0, rely=1.0, anchor="se")
        grip.bind("<ButtonRelease-1>", lambda e: self._remember(), add="+")
        self._bar, self._grip = bar, grip
        self.active = True
        self.ctl.overlay_editing = True
        r.deiconify()
        r.lift()
        r.update_idletasks()
        try:
            keys.bring_to_front(int(r.wm_frame(), 16))     # take the mouse and keyboard from the game
        except (tk.TclError, TypeError, ValueError):
            pass
        r.focus_force()

    def _press(self, e):
        self._drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())

    def _move(self, e):
        if self._drag:
            x0, y0, wx, wy = self._drag
            self.root.geometry(f"+{wx + e.x_root - x0}+{wy + e.y_root - y0}")

    def _remember(self):
        self._drag = None
        r = self.root
        try:
            o = dict(self.ctl.settings.get("overlay") or {})
            o["panel"] = [int(r.winfo_x()), int(r.winfo_y()), int(r.winfo_width()), int(r.winfo_height())]
            self.ctl.settings["overlay"] = o
            save = getattr(self.ctl, "save_settings", None)
            if save:
                save()
        except (TypeError, ValueError):
            pass

    def leave(self):
        import tkinter as tk
        from . import keys
        if not self.active:
            return
        r = self.root
        self._remember()
        for wdg in (self._bar, self._grip):
            if wdg is not None:
                try:
                    wdg.destroy()
                except tk.TclError:
                    pass
        self._bar = self._grip = None
        self.active = False
        self.ctl.overlay_editing = False
        s = self._saved
        r.withdraw()
        r.overrideredirect(False)
        try:
            r.attributes("-alpha", 1.0)
        except tk.TclError:
            pass
        r.attributes("-topmost", bool(s.get("topmost", False)))
        if s.get("minsize"):
            try:
                r.minsize(*s["minsize"])
            except (tk.TclError, TypeError):
                pass
        if s.get("geometry"):
            r.geometry(s["geometry"])
        if s.get("state") == "iconic":
            r.iconify()
        else:
            r.deiconify()
            if s.get("state") == "zoomed":
                try:
                    r.state("zoomed")
                except tk.TclError:
                    pass
        if self._elite:
            r.after(150, keys.focus_elite)      # back to the game, keyboard and all
