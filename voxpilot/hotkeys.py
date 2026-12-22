"""Global hotkeys: key combinations that work wherever you are, Elite included (it watches the keyboard state,
the way push-to-talk does, and never stops the key reaching the game)."""
from __future__ import annotations

import threading
import time

from . import keys

# name -> (title, what it does, default combo)
HOTKEYS = {
    "listen": ("Toggle listening", "Starts or stops listening, from anywhere (even while you're in Elite).",
               {"key": "F12", "mods": ["LeftCtrl"]}),
    "overlay": ("In-game overlay", "Puts VoxPilot and its helpers over the game, ready for the mouse; again to "
                                   "put them away and go back to the game.",
                {"key": "F11", "mods": ["LeftCtrl"]}),
    "vr_place": ("Place the VR screen", "In VR: the overlay's screen follows your gaze; look where you want it in "
                                        "the cockpit and hold still, and it stays there.",
                 {"key": "F11", "mods": ["LeftCtrl", "LeftShift"]}),
}
SETTING = "hotkeys"                    # settings["hotkeys"] = {name: {"key": ..., "mods": [...]} or None}

# VoxPilot's own window shortcuts and the keys it sends itself, for the Hotkeys tab
APP_SHORTCUTS = [("Ctrl+S", "Save the profile now"), ("Ctrl+1 … Ctrl+9", "Open the pages on the navigation bar"),
                 ("Alt+Left", "Back to the previous page")]
SENT_KEYS = [("F13 … F22", "HUD mod: switch the HUD theme (VoxPilot presses these itself)"),
             ("F24", "HUD mod: reload its settings in the game (VoxPilot presses this itself)")]


def combo(settings: dict, name: str) -> dict | None:
    """The combo set for a hotkey ({"key", "mods"}), the default if never set, None if switched off."""
    saved = (settings.get(SETTING) or {})
    c = saved[name] if name in saved else HOTKEYS[name][2]
    if not c or not c.get("key"):
        return None
    return {"key": c["key"], "mods": [m for m in c.get("mods") or [] if m in keys.MODIFIERS]}


def set_combo(settings: dict, name: str, key: str | None, mods=()):
    settings.setdefault(SETTING, {})
    settings[SETTING][name] = {"key": key, "mods": list(mods)} if key else None


def describe(c: dict | None) -> str:
    """'Ctrl + F12' (either Ctrl works, so no side), or 'Off'."""
    if not c:
        return "Off"
    mods = []
    for m in c["mods"]:
        base = m.replace("Left", "").replace("Right", "")
        if base not in mods:
            mods.append(base)
    return " + ".join(mods + [keys.label(c["key"])])


def _either_side(mod: str) -> tuple[str, str]:
    base = mod.replace("Left", "").replace("Right", "")
    return "Left" + base, "Right" + base


class Watcher:
    """Polls the keyboard on its own thread and calls on_fire(name) once each time a hotkey's combo goes down.
    A modifier counts on either side (L-Ctrl or R-Ctrl). paused: ignore everything (while you're choosing a key)."""

    def __init__(self, get_settings, on_fire, is_down=keys.is_key_down, interval: float = 0.03):
        self.get_settings = get_settings
        self.on_fire = on_fire
        self.is_down = is_down
        self.interval = interval
        self.paused = False
        self._held: set[str] = set()
        self._stop = threading.Event()
        self._thread = None

    def _down(self, c: dict) -> bool:
        if not self.is_down(c["key"]):
            return False
        return all(any(self.is_down(m) for m in _either_side(mod)) for mod in c["mods"])

    def step(self):
        settings = self.get_settings()
        combos = {name: combo(settings, name) for name in HOTKEYS}
        pressed = {n for n, c in combos.items() if c and not self.paused and self._down(c)}
        for name in HOTKEYS:
            c = combos[name]
            # Ctrl+Shift+F11 held: only the hotkey with the most modifiers on that key fires, not Ctrl+F11 too
            covered = name in pressed and any(
                o != name and combos[o]["key"] == c["key"] and set(c["mods"]) < set(combos[o]["mods"])
                for o in pressed)
            if covered:
                self._held.add(name)          # and it won't fire either when you let go of Shift first
                continue
            down = name in pressed
            if down and name not in self._held:
                self._held.add(name)
                self.on_fire(name)
            elif not down:
                self._held.discard(name)

    def _run(self):
        while not self._stop.is_set():
            try:
                self.step()
            except Exception:
                pass                      # a hotkey must never take the app down
            time.sleep(self.interval)

    def start(self):
        if self._thread is None and keys.IS_WINDOWS:
            self._thread = threading.Thread(target=self._run, daemon=True, name="hotkeys")
            self._thread.start()

    def stop(self):
        self._stop.set()
