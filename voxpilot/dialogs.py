"""Small modal dialogs for editing actions and capturing keys."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, ttk

from . import keys
from .theme import C, UF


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
        self.box = tk.Label(self, text="", bg=C["field"], fg=C["text"], font=UF(12, True),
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
                                 values=[keys.label(k) for k in (keys.PTT_KEY_NAMES if allow_mouse else keys.ACTION_KEY_NAMES)])
        self._pick_names = keys.PTT_KEY_NAMES if allow_mouse else keys.ACTION_KEY_NAMES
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


class JoyActionDialog(Modal):
    def __init__(self, parent, action=None):
        super().__init__(parent, "Joystick button (vJoy)")
        a = action or {"type": "joy", "button": 1, "mods": [], "hold_ms": 80, "times": 1, "gap_ms": 80}
        ttk.Label(self.body, text="Press a button on the vJoy virtual joystick. Bind that button to an action in "
                                  "Elite's controls (or let Import Elite keybinds do it).",
                  style="Dim.TLabel", wraplength=380, justify="left").pack(anchor="w", pady=(0, 10))
        g = ttk.Frame(self.body)
        g.pack(fill="x")
        self.btn = tk.IntVar(value=int(a.get("button", 1)))
        self.hold = tk.IntVar(value=int(a.get("hold_ms", 80)))
        self.times = tk.IntVar(value=int(a.get("times", 1)))
        for r, (lbl, var, lo, hi, step) in enumerate([("Button number", self.btn, 1, 128, 1),
                                                       ("Hold for (ms)", self.hold, 30, 10000, 10),
                                                       ("Repeat", self.times, 1, 20, 1)]):
            ttk.Label(g, text=lbl).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Spinbox(g, from_=lo, to=hi, increment=step, textvariable=var, width=8).grid(row=r, column=1, sticky="w", padx=8)
        ttk.Label(self.body, text="Hold these keys too (only if Elite's binding uses a keyboard modifier)",
                  style="H3.TLabel").pack(anchor="w", pady=(12, 4))
        mf = ttk.Frame(self.body)
        mf.pack(fill="x")
        self.mod_vars = {}
        for i, m in enumerate(keys.MODIFIERS):
            v = tk.BooleanVar(value=m in (a.get("mods") or []))
            self.mod_vars[m] = v
            ttk.Checkbutton(mf, text=keys.label(m), variable=v).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 14))
        self.buttons()

    def collect(self):
        try:
            return {"type": "joy", "button": max(1, min(128, int(self.btn.get()))),
                    "mods": [m for m in keys.MODIFIERS if self.mod_vars[m].get()],
                    "hold_ms": max(30, int(self.hold.get())), "times": max(1, int(self.times.get())), "gap_ms": 80}
        except (tk.TclError, ValueError):
            return None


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


class AppActionDialog(Modal):
    """An action on VoxPilot itself, e.g. open the crew board."""

    def __init__(self, parent, action=None):
        from .actions import APP_ACTIONS
        super().__init__(parent, "VoxPilot action")
        self.keys = list(APP_ACTIONS)
        ttk.Label(self.body, text="What should VoxPilot do?").pack(anchor="w")
        self.var = tk.StringVar()
        box = ttk.Combobox(self.body, textvariable=self.var, state="readonly", width=34,
                           values=[APP_ACTIONS[k] for k in self.keys])
        box.pack(fill="x", pady=6)
        cur = (action or {}).get("action")
        box.current(self.keys.index(cur) if cur in self.keys else 0)
        self.box = box
        self.buttons()

    def collect(self):
        i = self.box.current()
        return {"type": "app", "action": self.keys[i]} if i >= 0 else None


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


class ImportDialog(Modal):
    """Choose what an Elite controls import should do."""

    def __init__(self, parent, settings, found, why, vjoy, on_teach=None):
        super().__init__(parent, "Import Elite controls")
        self.path = tk.StringVar(value=str(found) if found else "")
        ttk.Label(self.body, text="Use your Elite Dangerous controls for every command", style="H2.TLabel").pack(anchor="w")
        ttk.Label(self.body, text="Each Elite command in this profile gets the key, mouse button or vJoy button you "
                                  "bound in Elite, replacing VoxPilot's defaults. Commands with nothing bound are "
                                  "switched off, so a wrong key is never pressed.",
                  style="Dim.TLabel", wraplength=520, justify="left").pack(anchor="w", pady=(2, 10))
        row = ttk.Frame(self.body)
        row.pack(fill="x")
        ttk.Label(row, text="Controls file:").pack(side="left")
        self.file_lbl = ttk.Label(row, text="", style="H3.TLabel")
        self.file_lbl.pack(side="left", padx=6)
        ttk.Button(row, text="Choose another…", style="Small.TButton", command=self._browse).pack(side="right")
        self.why_lbl = ttk.Label(self.body, text=why, style="Dim.TLabel", wraplength=520, justify="left")
        self.why_lbl.pack(anchor="w", pady=(2, 10))
        self.other = tk.BooleanVar(value=settings.get("binds_include_other", False))
        self.sync = tk.BooleanVar(value=settings.get("binds_sync", True))
        ttk.Checkbutton(self.body, text="Also add commands for every other action I've bound (they start switched off)",
                        variable=self.other).pack(anchor="w")
        ttk.Checkbutton(self.body, text="Keep VoxPilot in sync when I change my controls in Elite",
                        variable=self.sync).pack(anchor="w", pady=(2, 0))

        box = ttk.Frame(self.body, style="Card.TFrame", padding=12)
        box.pack(fill="x", pady=(14, 0))
        ttk.Label(box, text="Joystick buttons (vJoy)", style="CardH3.TLabel").pack(anchor="w")
        ttk.Label(box, text="VoxPilot can't press your HOTAS buttons, but it can press buttons on vJoy, a free "
                            "virtual joystick. vJoy binds you've made in Elite are imported automatically.",
                  style="CardDim.TLabel", wraplength=500, justify="left").pack(anchor="w", pady=(2, 6))
        ready = vjoy.ready()
        ttk.Label(box, text=("✓ " if ready else "• ") + vjoy.describe(), style="Card.TLabel").pack(anchor="w")
        self.assign = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(box, text="Give vJoy buttons to Elite actions that have no keyboard, mouse or vJoy bind "
                                       "(fills empty slots in this controls file only; a backup is made first)",
                             variable=self.assign, style="Card.TCheckbutton")
        cb.pack(anchor="w", pady=(6, 0))
        if not ready:
            cb.state(["disabled"])
            ttk.Label(box, text="Set it up with Settings → Virtual joystick → Install / set up vJoy (or run "
                                "setup.bat again), then come back here.", style="CardDim.TLabel",
                      wraplength=500, justify="left").pack(anchor="w", pady=(4, 0))
        elif on_teach:
            ttk.Button(box, text="Teach Elite my vJoy device…", style="Small.TButton",
                       command=lambda: on_teach(self)).pack(anchor="w", pady=(8, 0))
        self.err = ttk.Label(self.body, text="", style="Error.TLabel")
        self.err.pack(anchor="w", pady=(6, 0))
        self._render_path()
        self.buttons("Import")

    def _render_path(self):
        p = self.path.get()
        self.file_lbl.configure(text=os.path.basename(p) if p else "— not found —")

    def _browse(self):
        from .binds_import import default_binds_dir
        d = default_binds_dir()
        p = filedialog.askopenfilename(parent=self, title="Choose your Elite Dangerous .binds file",
                                       initialdir=str(d) if d.is_dir() else os.path.expanduser("~"),
                                       filetypes=[("Elite Dangerous controls", "*.binds"), ("All files", "*.*")])
        if p:
            self.path.set(p)
            self.why_lbl.configure(text="Chosen by you")
            self._render_path()

    def collect(self):
        if not self.path.get():
            self.err.configure(text="Choose your controls file first.")
            return None
        return {"path": self.path.get(), "include_other": bool(self.other.get()), "sync": bool(self.sync.get()),
                "assign_vjoy": bool(self.assign.get())}


class ImportResults(Modal):
    """What an import changed."""

    def __init__(self, parent, rep: dict, vjoy_result: dict | None = None):
        super().__init__(parent, "Elite controls imported")
        self.resizable(True, True)
        n = lambda k: len(rep.get(k, []))
        head = (f"{n('updated')} commands now use your keys · {n('added')} added · "
                f"{n('switched_off') + n('hotas_only')} switched off")
        ttk.Label(self.body, text=head, style="H2.TLabel").pack(anchor="w")
        ttk.Label(self.body, text=os.path.basename(rep.get("file", "")), style="Dim.TLabel").pack(anchor="w", pady=(0, 8))
        t = tk.Text(self.body, width=88, height=22, bg=C["field"], fg=C["text"], relief="flat", wrap="word",
                    font=UF(10), padx=10, pady=8)
        t.pack(fill="both", expand=True)
        t.tag_configure("h", foreground=C["accent"], font=UF(10, True))
        t.tag_configure("dim", foreground=C["dim"])
        t.tag_configure("good", foreground=C["good"])

        def section(title, items, fmt, note=""):
            if not items:
                return
            t.insert("end", f"{title} ({len(items)})\n", "h")
            if note:
                t.insert("end", note + "\n", "dim")
            for e in items:
                t.insert("end", "  " + fmt(e) + "\n")
            t.insert("end", "\n")
        if vjoy_result:
            va = vjoy_result.get("assigned", {})
            section("Given vJoy buttons in your Elite controls", sorted(va.items(), key=lambda x: x[1]),
                    lambda e: f"{e[0]}  →  vJoy button {e[1]}",
                    "Restart Elite, or re-select your preset in Options → Controls, so it loads them."
                    + ("" if vjoy_result.get("confirmed") else
                       " If Elite doesn't react to them, use \"Teach Elite my vJoy device\" and import again."))
            section("No empty slot for a vJoy button", vjoy_result.get("no_slot", []), str,
                    "Both slots are bound to other devices. Clear one in Elite if you want voice control.")
            if vjoy_result.get("backup"):
                t.insert("end", f"Backup of your controls: {vjoy_result['backup']}\n\n", "dim")
        section("Now using your keys", rep.get("updated", []), lambda e: f"{e['label']}:  {e['old']}  →  {e['new']}")
        section("Added from your controls", rep.get("added", []), lambda e: f"{e['label']}:  {e['new']}")
        section("Switched off: only on a joystick/HOTAS", rep.get("hotas_only", []), lambda e: e["label"],
                "VoxPilot can't press physical joystick buttons. Give these a keyboard key or a vJoy button in Elite.")
        section("Switched off: not bound in Elite", rep.get("switched_off", []), lambda e: e["label"])
        section("Other bound actions added (switched off)", rep.get("other_added", []),
                lambda e: f"{e['label']}:  {e['new']}", "Turn on the ones you want in the Commands tab.")
        section("Kept as they are (multi-step commands)", rep.get("kept_multi", []), lambda e: e["label"])
        section("Already matched your controls", rep.get("unchanged", []), lambda e: f"{e['label']}:  {e['new']}")
        t.configure(state="disabled")
        bar = ttk.Frame(self, padding=(16, 0, 16, 16))
        bar.pack(fill="x")
        ttk.Button(bar, text="Done", style="Accent.TButton", command=self.destroy).pack(side="right")
