"""Crew board: an animated window showing each activation word and its commands.

  * Overview: one card per crew member (activation word) with its commands.
  * Say an activation word: that card zooms to fill the board, the others fade
    away, and its commands slide in one by one. A bar counts down the listening
    window, and the card pulses if the crew member prompts you ("Sir?").
  * A command fires: its row flashes, then the board zooms back out. It also
    zooms back out when the listening window ends.

The board never takes keyboard focus (key presses must keep going to the game).
It can stay on top of borderless/windowed games. Right-click it for options.

The look follows Elite Dangerous' cockpit menus: HUD orange on near-black, angular
panels with cut corners, condensed upper-case lettering (Windows' Bahnschrift),
selected rows as solid orange bars, segmented bars and faint scan lines.
"""
from __future__ import annotations

import math
import re
import time
import tkinter as tk
from tkinter import font as tkfont

from . import keys
from .matcher import expand, normalize
from .theme import C

# Elite Dangerous HUD palette
ED = {
    "bg": "#030201", "panel": "#0c0704", "scan": "#0a0603",
    "orange": "#ff7100", "bright": "#ff9a3c", "mid": "#c45700", "dim": "#7a3a0a", "faint": "#3a1d06",
    "ink": "#050200",  # text on orange bars
    "good": "#ff9a3c",
}
ROLE_COLORS = {}          # every crew member uses HUD orange, like the game
EXTRA_COLORS = [ED["orange"]]
FONT_PREFS = ["Bahnschrift SemiCondensed", "Bahnschrift", "Agency FB", "Segoe UI"]
ANY_KEY, ALWAYS_KEY = "__any__", "__always__"


# ---- pure helpers (unit-tested) ------------------------------------------
def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def mix(c1: str, c2: str, t: float) -> str:
    """Blend two #rrggbb colours (t=0 → c1, t=1 → c2)."""
    t = max(0.0, min(1.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def lerp_rect(r1, r2, t):
    return tuple(a + (b - a) * t for a, b in zip(r1, r2))


def pretty_phrase(raw: str, max_alts: int = 2) -> str:
    """'[deploy|lower|retract] landing gear' -> 'deploy/lower… landing gear'."""
    def repl(m):
        opts = [o.strip() for o in re.split(r"[|;]", m.group(1))]
        optional = "" in opts
        opts = [o for o in opts if o]
        if not opts:
            return ""
        shown = "/".join(opts[:max_alts]) + ("…" if len(opts) > max_alts else "")
        return f"({shown})" if optional else shown
    out = re.sub(r"\[([^\]]*)\]", repl, raw)
    return " ".join(out.split())


def display_forms(phrases: list[str], max_alts: int = 4) -> tuple[str, list[str]]:
    """(main label, other ways to say it). Optional words are dropped and the shortest phrasing
    becomes the label: '[open|show|] [the|] [nav panel|left panel]' -> ('nav panel', ['left panel'])."""
    forms, first = [], []
    for i, raw in enumerate(phrases):
        core = re.sub(r"\[([^\]]*)\]", lambda m: "" if "" in [o.strip() for o in re.split(r"[|;]", m.group(1))]
                      else m.group(0), raw)
        for f in expand(core) or expand(raw):
            if f not in forms:
                forms.append(f)
            if i == 0 and f not in first:
                first.append(f)
    if not forms:
        return "(no phrase)", []
    main = first[0] if first else forms[0]        # the phrasing written first is usually the clearest
    words = main.split()
    if len(words) > 2 and " ".join(words[1:]) in forms:  # "deploy landing gear" -> "landing gear"
        main = " ".join(words[1:])
    return main, [f for f in forms if f != main][:max_alts]


def grid_layout(n: int, w: float, h: float, pad: float = 12) -> list[tuple]:
    """Rectangles for n cards filling w×h."""
    if n <= 0:
        return []
    cols = 1 if w < 420 else min(n, max(1, round(math.sqrt(n * w / max(h, 1) / 1.3))))
    rows = math.ceil(n / cols)
    cw = (w - pad * (cols + 1)) / cols
    ch = (h - pad * (rows + 1)) / rows
    out = []
    for i in range(n):
        r, c = divmod(i, cols)
        x0 = pad + c * (cw + pad)
        y0 = pad + r * (ch + pad)
        out.append((x0, y0, x0 + cw, y0 + ch))
    return out


def fit_columns(n_lines: int, body_h: float, line_h: float, width: float, max_cols: int = 3) -> int:
    per_col = max(1, int(body_h // line_h))
    cols = max(1, math.ceil(n_lines / per_col))
    cols = min(cols, max_cols, max(1, int(width // 230)))
    return cols


def board_data(profile: dict, matcher, settings: dict) -> list[dict]:
    """[{key, title, subtitle, color, commands:[{id,label,key,category}]}] for the cards."""
    words = profile.get("activation_words", [])
    roles = profile.get("roles", {})
    mode = settings.get("mode", "activation")

    def entry(c):
        presses = [a for a in c.get("actions", []) if a.get("type") in ("key", "joy")]
        if presses and presses[0]["type"] == "joy":
            key = " + ".join([keys.label(m) for m in presses[0].get("mods") or []] + [f"vJoy {presses[0]['button']}"])
        else:
            key = keys.combo_label(presses[0]["key"], presses[0].get("mods")) if presses else ""
        if len(presses) > 1 or (presses and int(presses[0].get("times", 1) or 1) > 1):
            key += " …"
        label, alts = display_forms(c.get("phrases", []))
        return {"id": c["id"], "label": label, "alts": alts, "key": key, "category": c.get("category", "General")}

    enabled = [c for c in profile.get("commands", []) if c.get("enabled", True) and c.get("phrases")]
    cards = []
    if mode != "activation" or not words:
        cards.append({"key": ALWAYS_KEY, "title": "Commands", "subtitle": "Always listening",
                      "color": ED["orange"], "commands": [entry(c) for c in enabled]})
        return cards
    for i, w in enumerate(words):
        nw = normalize(w)
        own = [entry(c) for c in enabled if not c.get("no_activation")
               and nw in [normalize(x) for x in c.get("activation", [])]]
        voice = (roles.get(w) or {}).get("voice_name", "")
        cards.append({"key": w, "title": w.title(), "subtitle": voice.split(" (")[0] if voice else "",
                      "color": ED["orange"], "commands": own})
    anyw = [entry(c) for c in enabled if not c.get("no_activation")
            and not [x for x in c.get("activation", []) if normalize(x) in [normalize(w) for w in words]]]
    if anyw:
        cards.append({"key": ANY_KEY, "title": "Any crew member", "subtitle": "Answers to every activation word",
                      "color": ED["orange"], "commands": anyw})
    always = [entry(c) for c in enabled if c.get("no_activation")]
    if always:
        cards.append({"key": ALWAYS_KEY, "title": "Always on", "subtitle": "No activation word needed",
                      "color": ED["orange"], "commands": always})
    return cards


# ---- the window ------------------------------------------------------------
class _Board:
    """The board itself: a canvas with the animation. Used as a page in the main window (BoardView)
    and as the pop-out always-on-top window (CrewBoard)."""
    FPS_MS = 16

    def _init_board(self, controller):
        self.ctl = controller
        self.canvas = tk.Canvas(self, bg=ED["bg"], highlightthickness=0, takefocus=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._request())
        self.canvas.bind("<Button-3>", self._menu)
        self.fonts: dict = {}
        try:
            fams = set(tkfont.families(self))
        except Exception:
            fams = set()
        self.family = next((f for f in FONT_PREFS if f in fams), "Segoe UI")
        self.cards: list = []
        self.sig = None
        self.mode = "overview"     # overview | focus
        self.focus_key = None
        self.anim = None           # {"kind", "t0", "dur", ...}
        self.flash = None          # {"id", "t0"}
        self.prompt_t0 = 0.0
        self.focus_t0 = 0.0
        self.listening = False
        self.secs_left, self.window = 0.0, 1.0
        self._loop_job = None
        self._last_sig_check = 0.0
        self.refresh(force=True)

    # --- fonts
    def font(self, size: int, bold=False):
        k = (int(size), bold)
        if k not in self.fonts:
            self.fonts[k] = tkfont.Font(family=getattr(self, "family", "Segoe UI"), size=max(6, int(size)),
                                        weight="bold" if bold else "normal")
        return self.fonts[k]

    # --- data
    def refresh(self, force=False):
        cards = board_data(self.ctl.profile, self.ctl.matcher, self.ctl.settings)
        sig = repr([(c["key"], c["title"], c["subtitle"], [(x["id"], x["label"], x["key"]) for x in c["commands"]])
                    for c in cards])
        if force or sig != self.sig:
            self.sig, self.cards = sig, cards
            if self.focus_key and not any(c["key"] == self.focus_key for c in cards):
                self.mode, self.focus_key = "overview", None
            self._request()

    # --- events from the controller
    def set_listening(self, on: bool):
        self.listening = on
        if not on:
            self.on_idle()
        self._request()

    def on_wake(self, word: str):
        key = self._key_for(word)
        if key is None:
            return
        if self.mode == "focus" and self.focus_key == key:
            self.focus_t0 = time.monotonic()
            return
        self._start("zoom_in", key, dur=0.32)

    def on_prompt(self, word: str):
        self.prompt_t0 = time.monotonic()
        if self.mode != "focus":
            self.on_wake(word)
        self._request()

    def on_command(self, word: str | None, cmd_id: str):
        key = self._key_for(word) if word else None
        if key is None:
            key = next((c["key"] for c in self.cards if any(x["id"] == cmd_id for x in c["commands"])), None)
        if key is None:
            return
        self.flash = {"id": cmd_id, "t0": time.monotonic(), "key": key}
        if self.mode != "focus" or self.focus_key != key:
            self._start("zoom_in", key, dur=0.22, then_out=0.9)
        else:
            self._schedule_out(0.75)
        self._request()

    def on_idle(self):
        if self.mode == "focus" and not (self.anim and self.anim["kind"] == "zoom_out"):
            if self.flash and time.monotonic() - self.flash["t0"] < 0.7:
                return  # let the flash finish; zoom-out is already scheduled
            self._start("zoom_out", self.focus_key, dur=0.3)

    def tick(self, secs_left: float, window: float):
        self.secs_left, self.window = secs_left, max(window, 0.1)
        now = time.monotonic()
        if now - self._last_sig_check > 1.0:
            self._last_sig_check = now
            self.refresh()
        if self.mode == "focus" or self.listening:
            self._request()

    def _key_for(self, word):
        nw = normalize(word or "")
        for c in self.cards:
            if normalize(c["key"]) == nw:
                return c["key"]
        if self.cards and self.cards[0]["key"] == ALWAYS_KEY:
            return ALWAYS_KEY
        return None

    # --- animation control
    def _start(self, kind, key, dur, then_out=None):
        self.anim = {"kind": kind, "key": key, "t0": time.monotonic(), "dur": dur}
        if kind == "zoom_in":
            self.mode, self.focus_key = "focus", key
            self.focus_t0 = time.monotonic() + dur
        if then_out:
            self._schedule_out(then_out)
        self._request()

    def _schedule_out(self, delay):
        def out():
            if self.mode == "focus":
                self._start("zoom_out", self.focus_key, dur=0.3)
        try:
            self.after(int(delay * 1000), out)
        except tk.TclError:
            pass

    def _request(self):
        if self._loop_job is None:
            try:
                self._loop_job = self.after(self.FPS_MS, self._frame)
            except tk.TclError:
                pass

    def _frame(self):
        self._loop_job = None
        try:
            self.draw()
        except tk.TclError:
            return
        now = time.monotonic()
        busy = (self.anim is not None) or (self.flash and now - self.flash["t0"] < 0.9) \
            or (now - self.prompt_t0 < 1.2) or (self.mode == "focus" and now - self.focus_t0 < 1.2)
        if self.anim and now - self.anim["t0"] >= self.anim["dur"]:
            if self.anim["kind"] == "zoom_out":
                self.mode, self.focus_key = "overview", None
            self.anim = None
            busy = True
        if busy:
            self._request()
        elif self.listening or self.mode == "focus":
            self._loop_job = self.after(66, self._frame)  # gentle 15 fps for pulses / countdown

    # --- drawing (Elite Dangerous HUD style)
    def _size(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (w if w > 50 else 760), (h if h > 50 else 500)

    @staticmethod
    def _cut(x0, y0, x1, y1, c=12):
        """Panel outline with the top-left and bottom-right corners cut off, like Elite's panels."""
        c = min(c, (x1 - x0) / 4, (y1 - y0) / 4)
        return [x0 + c, y0, x1, y0, x1, y1 - c, x1 - c, y1, x0, y1, x0, y0 + c]

    def _poly(self, pts, fill, outline, width=1):
        self.canvas.create_polygon(*pts, fill=fill, outline=outline, width=width)

    def _brackets(self, x0, y0, x1, y1, col, n=14):
        cv = self.canvas
        for (x, y, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            cv.create_line(x, y + dy * n, x, y, x + dx * n, y, fill=col, width=2)

    def _tab(self, x, y, text, size, fill, ink, pad=10):
        """A solid orange title tab with an angled right edge (Elite's panel headers)."""
        f = self.font(size, True)
        try:
            tw = f.measure(text)
        except Exception:
            tw = len(text) * size * 0.62
        h = size * 1.9
        self._poly([x, y, x + tw + pad * 2 + h * 0.5, y, x + tw + pad * 2, y + h, x, y + h], fill, "")
        self.canvas.create_text(x + pad, y + h / 2, text=text, anchor="w", fill=ink, font=f)
        return tw + pad * 2 + h * 0.5, h

    def _segments(self, x0, y, x1, frac, col, off, h=6, n=24):
        """Segmented bar, like Elite's capacitor/pip meters."""
        gap = 3
        w = (x1 - x0 - gap * (n - 1)) / n
        lit = frac * n
        for i in range(n):
            sx = x0 + i * (w + gap)
            on = i < lit
            part = min(1.0, max(0.0, lit - i))
            self.canvas.create_rectangle(sx, y, sx + w, y + h, fill=mix(off, col, part) if on else off, outline="")

    def draw(self):
        cv = self.canvas
        cv.delete("all")
        w, h = self._size()
        now = time.monotonic()
        for y in range(0, int(h), 4):  # faint scan lines
            cv.create_line(0, y, w, y, fill=ED["scan"])
        rects = grid_layout(len(self.cards), w, h - 22)
        focus_rect = (14, 14, w - 14, h - 30)
        if not self.cards:
            cv.create_text(w / 2, h / 2, text="NO ACTIVATION WORDS OR COMMANDS YET", fill=ED["dim"],
                           font=self.font(12, True))
            return
        if self.anim:
            t = (now - self.anim["t0"]) / self.anim["dur"]
            p = ease_out(t) if self.anim["kind"] == "zoom_in" else 1 - ease_in_out(t)
        else:
            p = 1.0 if self.mode == "focus" else 0.0
        fkey = self.focus_key if self.mode == "focus" else None
        for card, rect in zip(self.cards, rects):
            if card["key"] == fkey:
                continue
            self._draw_card(card, rect, fade=p if fkey else 0.0, shrink=0.06 * p if fkey else 0.0)
        if fkey:
            idx = next((i for i, c in enumerate(self.cards) if c["key"] == fkey), None)
            if idx is not None:
                r = lerp_rect(rects[idx], focus_rect, p)
                if p < 0.999:
                    self._draw_card(self.cards[idx], r, fade=0.0, grow=p)
                else:
                    self._draw_focus(self.cards[idx], r, now)
        self._draw_footer(w, h, now)

    def _draw_card(self, card, rect, fade=0.0, shrink=0.0, grow=0.0):
        cv = self.canvas
        x0, y0, x1, y1 = rect
        if shrink:
            dx, dy = (x1 - x0) * shrink / 2, (y1 - y0) * shrink / 2
            x0, y0, x1, y1 = x0 + dx, y0 + dy, x1 - dx, y1 - dy
        if fade >= 0.98:
            return
        bg = mix(ED["panel"], ED["bg"], fade)
        org = mix(ED["orange"], ED["bg"], fade)
        mid = mix(ED["mid"], ED["bg"], fade)
        dim = mix(ED["dim"], ED["bg"], fade)
        self._poly(self._cut(x0, y0, x1, y1), bg, mix(ED["mid"], ED["bg"], fade))
        size = 11 + 9 * grow
        tw, th = self._tab(x0 + 1, y0 + 1, card["title"].upper(), size, org, mix(ED["ink"], ED["bg"], fade))
        if card["subtitle"]:
            cv.create_text(x0 + tw + 10, y0 + 1 + th / 2, text=card["subtitle"].upper(), anchor="w", fill=dim,
                           font=self.font(8))
        cv.create_line(x0 + 1, y0 + th + 4, x1 - 1, y0 + th + 4, fill=mix(ED["faint"], ED["bg"], fade))
        if self.listening and fade < 0.5:  # pulsing diamond: listening
            pulse = 0.5 + 0.5 * math.sin(time.monotonic() * 3)
            r = 3.5 + pulse * 1.5
            cx, cy = x1 - 16, y0 + 1 + th / 2
            cv.create_polygon(cx, cy - r, cx + r, cy, cx, cy + r, cx - r, cy,
                              fill=mix(ED["dim"], ED["bright"], pulse), outline="")
        if grow > 0.15:
            return  # while zooming in, rows slide in once the panel has landed
        lh = 17
        top = y0 + th + 12
        avail = int((y1 - top - 8) // lh)
        cmds = card["commands"]
        for i, c in enumerate(cmds[:max(0, avail)]):
            y = top + i * lh
            if i == avail - 1 and len(cmds) > avail:
                cv.create_text(x0 + 14, y, text=f"+{len(cmds) - i} MORE", anchor="nw", fill=dim, font=self.font(8, True))
                break
            cv.create_text(x0 + 14, y, text=c["label"].upper(), anchor="nw", fill=org, font=self.font(9),
                           width=max(40, x1 - x0 - 100))
            if c["key"]:
                cv.create_text(x1 - 12, y, text=c["key"].upper(), anchor="ne", fill=mid, font=self.font(8))
        if not cmds:
            cv.create_text(x0 + 14, top, text="NO COMMANDS YET", anchor="nw", fill=dim, font=self.font(9))

    def _draw_focus(self, card, rect, now):
        cv = self.canvas
        x0, y0, x1, y1 = rect
        pt = now - self.prompt_t0
        glow = max(0.0, 1 - pt / 1.2) * (0.5 + 0.5 * math.sin(pt * 12)) if pt < 1.2 else 0.0
        self._poly(self._cut(x0, y0, x1, y1, 18), ED["panel"], mix(ED["mid"], ED["bright"], glow), 1 + 2 * glow)
        self._brackets(x0 - 5, y0 - 5, x1 + 5, y1 + 5, mix(ED["dim"], ED["bright"], 0.4 + 0.6 * glow))
        tw, th = self._tab(x0 + 1, y0 + 1, card["title"].upper(), 20, ED["orange"], ED["ink"], pad=16)
        status = "LISTENING" if self.secs_left > 0 else ("COMMAND SENT" if self.flash else "")
        sub = " // ".join(x for x in ((card["subtitle"] or "").upper(), status) if x)
        cv.create_text(x0 + tw + 14, y0 + 1 + th / 2, text=sub, anchor="w", fill=ED["mid"], font=self.font(10, True))
        # segmented countdown
        by = y0 + th + 14
        frac = max(0.0, min(1.0, self.secs_left / self.window))
        self._segments(x0 + 18, by, x1 - 90, frac, ED["orange"], ED["faint"])
        cv.create_text(x1 - 18, by + 3, text=f"{self.secs_left:0.1f}S" if frac > 0 else "--", anchor="e",
                       fill=ED["mid"], font=self.font(10, True))
        cv.create_line(x0 + 1, by + 16, x1 - 1, by + 16, fill=ED["faint"])
        # rows slide in one after another
        cmds = list(card["commands"])
        if card["key"] not in (ANY_KEY, ALWAYS_KEY):
            anyc = next((c["commands"] for c in self.cards if c["key"] == ANY_KEY), [])
            cmds += [dict(x, also=True) for x in anyc]
        top = by + 26
        body_h = y1 - top - 14
        width = x1 - x0 - 36
        fs, lh, two = 13, 42, True
        cols = fit_columns(len(cmds), body_h, lh, width)
        if math.ceil(len(cmds) / cols) * lh > body_h:
            fs, lh, two = 12, 26, False
            cols = fit_columns(len(cmds), body_h, lh, width)
        per_col = max(1, math.ceil(len(cmds) / cols))
        while per_col * lh > body_h and fs > 8:
            fs -= 1
            lh -= 2
        colw = width / cols
        since = now - self.focus_t0
        for i, c in enumerate(cmds):
            col_i, row = divmod(i, per_col)
            if row * lh + lh > body_h + 4:
                continue
            appear = ease_out((since - i * 0.025) / 0.2)
            if appear <= 0:
                continue
            x = x0 + 18 + col_i * colw + (1 - appear) * 30
            y = top + row * lh
            fg = mix(ED["panel"], ED["mid"] if c.get("also") else ED["orange"], appear)
            dim = mix(ED["panel"], ED["dim"], appear)
            keyc = mix(ED["panel"], ED["bright"], appear)
            if self.flash and c["id"] == self.flash["id"]:
                # selected row: a solid orange bar with dark text, like Elite's highlighted menu item
                ft = now - self.flash["t0"]
                k = max(0.0, 1 - ft / 0.9)
                blink = 1.0 if ft < 0.5 else (0.6 + 0.4 * math.sin(ft * 20)) * k
                bar = mix(ED["panel"], ED["orange"], max(blink, 0.15))
                self._poly(self._cut(x - 10, y - 4, x + colw - 12, y + lh - 6, 6), bar, "")
                fg = dim = keyc = mix(ED["orange"], ED["ink"], max(blink, 0.15))
            cv.create_text(x, y, text=c["label"].upper(), anchor="nw", fill=fg, font=self.font(fs, True),
                           width=max(60, colw - 100))
            if two and c.get("alts"):
                cv.create_text(x, y + fs * 1.5 + 1, text="OR: " + "  ·  ".join(a.upper() for a in c["alts"]),
                               anchor="nw", fill=dim, font=self.font(8), width=max(60, colw - 40))
            if c["key"]:
                cv.create_text(x + colw - 24, y + (1 if two else 0), text=f"[ {c['key'].upper()} ]", anchor="ne",
                               fill=keyc, font=self.font(max(8, fs - 3), True))

    def _draw_footer(self, w, h, now):
        cv = self.canvas
        cv.create_line(14, h - 22, w - 14, h - 22, fill=ED["faint"])
        cv.create_text(16, h - 11, text="VOXPILOT // CREW", anchor="w", fill=ED["dim"], font=self.font(8, True))
        if self.mode == "overview":
            hint = "SAY AN ACTIVATION WORD" if self.listening else "NOT LISTENING"
            pulse = 0.5 + 0.5 * math.sin(now * 2) if self.listening else 0
            cv.create_text(w - 16, h - 11, text=hint + "   ·   RIGHT-CLICK FOR OPTIONS", anchor="e",
                           fill=mix(ED["dim"], ED["mid"], pulse), font=self.font(8, True))

    def _menu(self, e):
        pass


class BoardView(_Board, tk.Frame):
    """The crew board as a page of the main window. Right-click to pop it out over the game."""

    def __init__(self, master, controller, on_popout=None):
        tk.Frame.__init__(self, master, bg=ED["bg"])
        self.on_popout = on_popout
        self._init_board(controller)

    def _menu(self, e):
        if not self.on_popout:
            return
        m = tk.Menu(self, tearoff=0, bg=C["panel2"], fg=C["text"], activebackground=C["accent"],
                    activeforeground=C["ink"], bd=0)
        m.add_command(label="Pop out over the game", command=self.on_popout)
        m.tk_popup(e.x_root, e.y_root)


class CrewBoard(_Board, tk.Toplevel):
    """The crew board in its own window, for a second monitor or over a borderless game."""

    def __init__(self, master, controller, on_close=None):
        tk.Toplevel.__init__(self, master)
        self.on_close_cb = on_close
        s = controller.settings
        self.title("VoxPilot · Crew board")
        self.configure(bg=ED["bg"])
        if s.get("crew_geom"):
            self.geometry(s["crew_geom"])
        else:                                         # first time: over VoxPilot's window, on its monitor
            from .popups import centre_over
            centre_over(self, master.winfo_toplevel() if master is not None else None, 760, 500)
        self.minsize(360, 260)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._init_board(controller)
        self._apply_window_options()

    # --- options
    def _apply_window_options(self):
        s = self.ctl.settings
        try:
            self.attributes("-topmost", bool(s.get("crew_topmost", True)))
            self.attributes("-alpha", float(s.get("crew_alpha", 0.94)))
        except tk.TclError:
            pass

    def _menu(self, e):
        s = self.ctl.settings
        m = tk.Menu(self, tearoff=0, bg=C["panel2"], fg=C["text"], activebackground=C["select"],
                    activeforeground=C["text"], bd=0)
        top = tk.BooleanVar(value=s.get("crew_topmost", True))
        m.add_checkbutton(label="Always on top", variable=top,
                          command=lambda: self._set("crew_topmost", top.get()))
        sub = tk.Menu(m, tearoff=0, bg=C["panel2"], fg=C["text"], activebackground=C["select"])
        for pct in (100, 90, 80, 70, 55):
            sub.add_command(label=f"{pct}%", command=lambda p=pct: self._set("crew_alpha", p / 100))
        m.add_cascade(label="Opacity", menu=sub)
        m.add_separator()
        m.add_command(label="Close", command=self.close)
        m.tk_popup(e.x_root, e.y_root)

    def _set(self, key, value):
        self.ctl.settings[key] = value
        self.ctl.save_settings()
        self._apply_window_options()

    def close(self):
        try:
            self.ctl.settings["crew_geom"] = self.geometry()
            self.ctl.save_settings()
        except tk.TclError:
            pass
        if self.on_close_cb:
            self.on_close_cb()
        self.destroy()
