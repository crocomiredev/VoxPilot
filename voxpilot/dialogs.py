"""Small modal dialogs for editing actions and capturing keys."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk

from . import keys
from .theme import C


class Modal(tk.Toplevel):
    def __init__(self, parent, title: str):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=C["bg"])
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.result = None
        self.body = ttk.Frame(self, padding=16)
        self.body.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda e: self.destroy())

    def buttons(self, ok_text="Save"):
        bar = ttk.Frame(self, padding=(16, 0, 16, 16))
        bar.pack(fill="x")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bar, text=ok_text, style="Accent.TButton", command=self._ok).pack(side="right", padx=(0, 8))

    def show(self):
        self.update_idletasks()
        p = self.master.winfo_toplevel()
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_width()) // 2
        y = p.winfo_rooty() + (p.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.grab_set()
        self.wait_window()
        return self.result

    def _ok(self):
        self.result = self.collect()
        if self.result is not None:
            self.destroy()

    def collect(self):
        return None


class KeyCapture(ttk.Frame):
    """A box you click and then press a key (or key combination) in."""

    MOD_SET = set(keys.MODIFIERS)

    def __init__(self, parent, key: str | None = None, mods: list[str] | None = None,
                 allow_mouse=False, allow_mods=True, on_change=None):
        super().__init__(parent)
        self.key = key
        self.mods = list(mods or [])
        self.allow_mods = allow_mods
        self.on_change = on_change
        self._held: list[str] = []
        self._solo_mod: str | None = None
        self.box = tk.Label(self, text="", bg=C["field"], fg=C["text"], font=("Segoe UI Semibold", 12),
                            width=26, height=2, relief="flat", highlightthickness=2,
                            highlightbackground=C["border"], highlightcolor=C["accent"], takefocus=1)
        self.box.pack(fill="x")
        self.hint = ttk.Label(self, text="Click the box, then press the key", style="Dim.TLabel")
        self.hint.pack(anchor="w", pady=(4, 0))
        self.box.bind("<Button-1>", lambda e: self.box.focus_set())
        self.box.bind("<FocusIn>", lambda e: self._focus(True))
        self.box.bind("<FocusOut>", lambda e: self._focus(False))
        self.box.bind("<KeyPress>", self._press)
        self.box.bind("<KeyRelease>", self._release)
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text="or pick:").pack(side="left")
        self.pick = ttk.Combobox(row, state="readonly", width=22,
                                 values=[keys.label(k) for k in (keys.PTT_KEY_NAMES if allow_mouse else keys.KEY_NAMES)])
        self._pick_names = keys.PTT_KEY_NAMES if allow_mouse else keys.KEY_NAMES
        self.pick.pack(side="left", padx=6)
        self.pick.bind("<<ComboboxSelected>>", self._picked)
        self._render()

    def _focus(self, on):
        self.box.configure(bg=C["field_focus"] if on else C["field"])
        self.hint.configure(text="Press a key or combination…" if on else "Click the box, then press the key")

    def _render(self):
        self.box.configure(text=keys.combo_label(self.key, self.mods) if self.key else "— none —")

    def _set(self, key, mods):
        self.key, self.mods = key, mods
        self._render()
        if self.on_change:
            self.on_change(key, mods)

    def _press(self, e):
        name = keys.from_tk_event(e.keysym, e.keycode)
        if not name:
            return "break"
        if name in self.MOD_SET and self.allow_mods:
            if name not in self._held:
                self._held.append(name)
            self._solo_mod = name
            return "break"
        self._solo_mod = None
        mods = [m for m in keys.MODIFIERS if m in self._held] if self.allow_mods else []
        self._set(name, mods)
        return "break"

    def _release(self, e):
        name = keys.from_tk_event(e.keysym, e.keycode)
        if name in self._held:
            self._held.remove(name)
            if self._solo_mod == name:  # modifier pressed on its own
                self._set(name, [])
                self._solo_mod = None
        return "break"

    def _picked(self, _e):
        i = self.pick.current()
        if i >= 0:
            self._set(self._pick_names[i], self.mods if self.allow_mods else [])


class KeyActionDialog(Modal):
    def __init__(self, parent, action: dict | None = None):
        super().__init__(parent, "Key press")
        a = action or {"type": "key", "key": None, "mods": [], "hold_ms": 60, "times": 1, "gap_ms": 80}
        self.cap = KeyCapture(self.body, a.get("key"), a.get("mods"), on_change=self._sync_mods)
        self.cap.pack(fill="x")

        ttk.Label(self.body, text="Hold with", style="H3.TLabel").pack(anchor="w", pady=(14, 4))
        mf = ttk.Frame(self.body)
        mf.pack(fill="x")
        self.mod_vars = {}
        for i, m in enumerate(keys.MODIFIERS):
            v = tk.BooleanVar(value=m in (a.get("mods") or []))
            self.mod_vars[m] = v
            ttk.Checkbutton(mf, text=keys.label(m), variable=v, command=self._mods_from_checks).grid(
                row=i // 3, column=i % 3, sticky="w", padx=(0, 14), pady=2)

        g = ttk.Frame(self.body)
        g.pack(fill="x", pady=(14, 0))
        self.hold = tk.IntVar(value=int(a.get("hold_ms", 60)))
        self.times = tk.IntVar(value=int(a.get("times", 1)))
        self.gap = tk.IntVar(value=int(a.get("gap_ms", 80)))
        for r, (lbl, var, lo, hi, step, tip) in enumerate([
            ("Hold for (ms)", self.hold, 20, 10000, 20, "Use 500+ for 'hold' bindings"),
            ("Repeat", self.times, 1, 20, 1, "e.g. 2 presses for 4 pips"),
            ("Gap between repeats (ms)", self.gap, 20, 2000, 10, ""),
        ]):
            ttk.Label(g, text=lbl).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Spinbox(g, from_=lo, to=hi, increment=step, textvariable=var, width=8).grid(row=r, column=1, sticky="w", padx=8)
            ttk.Label(g, text=tip, style="Dim.TLabel").grid(row=r, column=2, sticky="w")
        self.err = ttk.Label(self.body, text="", style="Error.TLabel")
        self.err.pack(anchor="w", pady=(8, 0))
        self.buttons()
        self.after(50, self.cap.box.focus_set)

    def _sync_mods(self, key, mods):
        for m, v in self.mod_vars.items():
            v.set(m in mods)

    def _mods_from_checks(self):
        self.cap.mods = [m for m in keys.MODIFIERS if self.mod_vars[m].get()]
        self.cap._render()

    def collect(self):
        if not self.cap.key:
            self.err.configure(text="Choose a key first.")
            return None
        try:
            hold, times, gap = int(self.hold.get()), int(self.times.get()), int(self.gap.get())
        except (tk.TclError, ValueError):
            self.err.configure(text="Hold, repeat and gap must be whole numbers.")
            return None
        mods = [m for m in keys.MODIFIERS if self.mod_vars[m].get() and m != self.cap.key]
        return {"type": "key", "key": self.cap.key, "mods": mods, "hold_ms": max(20, hold),
                "times": max(1, times), "gap_ms": max(20, gap)}


class WaitDialog(Modal):
    def __init__(self, parent, action=None):
        super().__init__(parent, "Wait")
        self.sec = tk.DoubleVar(value=(action or {}).get("ms", 500) / 1000)
        ttk.Label(self.body, text="Pause for (seconds)").pack(anchor="w")
        sp = ttk.Spinbox(self.body, from_=0.05, to=60, increment=0.05, textvariable=self.sec, width=10)
        sp.pack(anchor="w", pady=6)
        sp.focus_set()
        self.buttons()

    def collect(self):
        try:
            return {"type": "wait", "ms": int(max(0.0, float(self.sec.get())) * 1000)}
        except (tk.TclError, ValueError):
            return None


class SayDialog(Modal):
    def __init__(self, parent, action=None, speaker=None):
        super().__init__(parent, "Spoken reply")
        self.speaker = speaker
        ttk.Label(self.body, text="Say this out loud (uses Windows' built-in voices)").pack(anchor="w")
        self.text = tk.StringVar(value=(action or {}).get("text", ""))
        e = ttk.Entry(self.body, textvariable=self.text, width=44)
        e.pack(fill="x", pady=6)
        e.focus_set()
        ttk.Button(self.body, text="▶ Preview", command=lambda: speaker and speaker.say(self.text.get())).pack(anchor="w")
        self.buttons()

    def collect(self):
        t = self.text.get().strip()
        return {"type": "say", "text": t} if t else None


class SoundDialog(Modal):
    def __init__(self, parent, action=None):
        super().__init__(parent, "Play sound")
        self.path = tk.StringVar(value=(action or {}).get("path", ""))
        ttk.Label(self.body, text="WAV file").pack(anchor="w")
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=6)
        ttk.Entry(row, textvariable=self.path, width=40).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse…", command=self._browse).pack(side="left", padx=(6, 0))
        self.buttons()

    def _browse(self):
        p = filedialog.askopenfilename(parent=self, filetypes=[("WAV audio", "*.wav")])
        if p:
            self.path.set(p)

    def collect(self):
        p = self.path.get().strip()
        return {"type": "sound", "path": p} if p else None


class TextPrompt(Modal):
    def __init__(self, parent, title, label, initial=""):
        super().__init__(parent, title)
        ttk.Label(self.body, text=label).pack(anchor="w")
        self.var = tk.StringVar(value=initial)
        e = ttk.Entry(self.body, textvariable=self.var, width=36)
        e.pack(fill="x", pady=6)
        e.focus_set()
        e.select_range(0, "end")
        e.bind("<Return>", lambda _e: self._ok())
        self.buttons("OK")

    def collect(self):
        v = self.var.get().strip()
        return v or None


class PttDialog(Modal):
    def __init__(self, parent, current):
        super().__init__(parent, "Push-to-talk key")
        ttk.Label(self.body, text="Hold this key or mouse button while you speak.").pack(anchor="w", pady=(0, 8))
        self.cap = KeyCapture(self.body, current, [], allow_mouse=True, allow_mods=False)
        self.cap.pack(fill="x")
        self.buttons()
        self.after(50, self.cap.box.focus_set)

    def collect(self):
        return self.cap.key
