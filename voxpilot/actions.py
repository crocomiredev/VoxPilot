"""Runs a command's actions (key presses, waits, spoken replies, sounds) on a worker thread.

Action formats:
    {"type": "key",   "key": "L", "mods": ["LeftShift"], "hold_ms": 60, "times": 1, "gap_ms": 80}
    {"type": "joy",   "button": 5, "mods": [], "hold_ms": 80, "times": 1, "gap_ms": 80}   (vJoy virtual joystick)
    {"type": "wait",  "ms": 500}
    {"type": "say",   "text": "Landing gear deployed"}
    {"type": "sound", "path": "C:/sounds/chirp.wav"}
"""
from __future__ import annotations

import queue
import subprocess
import sys
import threading
import time

from . import keys

IS_WINDOWS = sys.platform == "win32"


def describe(action: dict) -> str:
    t = action.get("type")
    if t == "key":
        s = "Press " + keys.combo_label(action.get("key", "?"), action.get("mods"))
        n = int(action.get("times", 1) or 1)
        if n > 1:
            s += f"  ×{n}"
        hold = int(action.get("hold_ms", 60) or 60)
        if hold >= 300:
            s += f"  (hold {hold / 1000:g}s)"
        return s
    if t == "joy":
        mods = action.get("mods") or []
        s = "Press " + " + ".join([keys.label(m) for m in mods] + [f"vJoy button {action.get('button', '?')}"])
        n = int(action.get("times", 1) or 1)
        return s + (f"  ×{n}" if n > 1 else "")
    if t == "wait":
        return f"Wait {int(action.get('ms', 0)) / 1000:g}s"
    if t == "waitfor":
        return f"Wait for {action.get('what', 'the game')} (up to {int(action.get('ms', 0)) / 1000:g}s)"
    if t == "say":
        return f'Say "{action.get("text", "")}"'
    if t == "sound":
        return "Play sound " + str(action.get("path", "")).replace("\\", "/").split("/")[-1]
    if t == "app":
        return "VoxPilot: " + APP_ACTIONS.get(action.get("action", ""), action.get("action", "?")).lower()
    return f"Unknown action ({t})"


# Actions on VoxPilot itself (not key presses in the game)
APP_ACTIONS = {
    "crew_board_open": "Open the crew board",
    "crew_board_close": "Close the crew board",
    "finder_open": "Show the station finder (and the last results)",
    "finder_clear": "Clear the station search results",
    "riches_open": "Show the Road to Riches planner",
    "riches_plot": "Plot a Road to Riches route from here",
    "riches_next": "Open the galaxy map for the next Road to Riches stop",
    "riches_clear": "Clear the Road to Riches route",
    "test_mode_on": "Turn test mode on",
    "test_mode_off": "Turn test mode off",
    "vr_place": "VR: place the overlay screen where you look",
    "vr_closer": "VR: move the overlay screen closer",
    "vr_further": "VR: move the overlay screen further away",
    "vr_bigger": "VR: make the overlay screen bigger",
    "vr_smaller": "VR: make the overlay screen smaller",
    "vr_show": "VR: show the overlay screen",
    "vr_hide": "VR: hide the overlay screen",
    "vr_reset": "VR: put the overlay screen back where it started",
}


def summarize(actions: list[dict]) -> str:
    if not actions:
        return "— no actions —"
    parts = [describe(a) for a in actions[:3]]
    if len(actions) > 3:
        parts.append(f"+{len(actions) - 3} more")
    return " → ".join(parts)


class Speaker:
    """Spoken replies on their own thread, one line at a time.

    If a role has an ElevenLabs voice, its cached clip is played (and made on
    first use if auto-generate is on). Otherwise Windows' built-in voice is used:
    a free voice is used: a Windows voice (System.Speech, in a small helper process) or eSpeak NG."""

    STALE_AFTER = 4.0  # seconds; drop replies that waited too long behind others

    def __init__(self, rate: int = 190, log=None, bank=None):
        self.rate = rate
        self.log = log or (lambda m, lvl="info": None)
        self.bank = bank            # voicegen.VoiceBank or None
        self.muted = False
        self.speaking = False        # True while a line is playing (VoxPilot ignores the mic meanwhile)
        self.quiet_since = 0.0       # when the last line finished
        self.q: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, daemon=True, name="tts").start()

    def say(self, text: str, voice_ids=None, force: bool = False, generate: bool | None = None,
            stale_after: float | None = None, tts_voice: str = "", free_only: bool = False):
        """voice_ids: ElevenLabs voice id or [preferred, backup]; empty = the free voice.
        generate: make an ElevenLabs clip for a new line now (None = your auto-generate setting).
        tts_voice: the role's free voice (systemvoice ids: "", "win:<name>", "espeak:<variant>").
        free_only: never use ElevenLabs for this line (station finder, or a role set to the free voice)."""
        if text and (force or not self.muted):
            self.q.put((text, voice_ids, time.monotonic(), generate, stale_after, tts_voice, free_only))

    def stop(self):
        self.q.put(None)

    def _run(self):
        engine = None   # Windows voices are spoken by systemvoice's helper process (no pyttsx3)
        while True:
            item = self.q.get()
            if item is None:
                return
            text, voice_ids, queued_at, generate, stale, tts_voice, free_only = item
            if time.monotonic() - queued_at > (stale or self.STALE_AFTER):
                continue
            try:
                clip = None
                if not free_only and self.bank and voice_ids:
                    clip = self.bank.clip(text, voice_ids, generate)
                self.speaking = True
                if clip is not None:
                    play_sound(str(clip), self.log, wait=True)
                else:
                    from . import systemvoice
                    if not systemvoice.speak(text, tts_voice, self.rate, engine, self.log) and tts_voice:
                        systemvoice.speak(text, "", self.rate, engine, self.log)   # e.g. eSpeak uninstalled
            except Exception as e:  # never let speech kill the app
                self.log(f"Speech error: {e}", "warn")
            finally:
                self.speaking = False
                self.quiet_since = time.monotonic()


def play_sound(path: str, log=None, wait: bool = False):
    if IS_WINDOWS:
        import winsound
        try:
            flags = winsound.SND_FILENAME | (0 if wait else winsound.SND_ASYNC)
            winsound.PlaySound(path, flags)
        except RuntimeError as e:
            (log or print)(f"Could not play {path}: {e}")
    elif sys.platform.startswith("linux"):
        from . import linux
        linux.play_file(path, wait=wait, log=log)
    elif log:
        log(f"[sound] {path}")


def beep():
    if IS_WINDOWS:
        import winsound
        threading.Thread(target=lambda: winsound.Beep(880, 90), daemon=True).start()
    elif sys.platform.startswith("linux"):
        from . import linux
        linux.beep()


class Executor:
    """Queues commands and runs them one after another so recognition never blocks."""

    def __init__(self, keyboard: keys.KeyboardBackend, speaker: Speaker, log=None, joystick=None):
        self.kb = keyboard
        self.joy = joystick
        self.speaker = speaker
        self.log = log or (lambda m: None)
        self.q: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self.test_mode = False      # test mode: everything happens except key, mouse and joystick presses
        self.on_app = None          # callback for VoxPilot actions ("app"), e.g. opening the crew board
        threading.Thread(target=self._run, daemon=True, name="executor").start()

    def run(self, command: dict):
        self.q.put(command)

    def cancel_all(self):
        self._cancel.set()
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass

    def _sleep(self, ms: float):
        end = time.monotonic() + ms / 1000
        while time.monotonic() < end:
            if self._cancel.is_set():
                return False
            time.sleep(min(0.02, max(0, end - time.monotonic())))
        return True

    def _wait_for(self, a: dict):
        """Wait until a["check"]() is true (then settle_ms more). check() returns None when it can't tell
        (no Status.json): then just wait fallback_ms. Timing out stops the command if a["abort"]."""
        check = a.get("check")
        if self.test_mode:
            self.log(f"🧪 Test mode: would {describe(a)[0].lower() + describe(a)[1:]}")
            return None
        if check is None:
            self._sleep(int(a.get("fallback_ms", 3000) or 0))
            return None
        end = time.monotonic() + int(a.get("ms", 10000) or 0) / 1000
        while time.monotonic() < end:
            try:
                ok = check()
            except Exception:
                ok = None
            if ok is None:
                self._sleep(int(a.get("fallback_ms", 3000) or 0))
                return None
            if ok:
                self._sleep(int(a.get("settle_ms", 0) or 0))
                return None
            if not self._sleep(100):
                return "stop"
        self.log(f"{a.get('what', 'The game').capitalize()} didn't open, so I stopped there.")
        return "stop" if a.get("abort") else None

    def _run(self):
        while True:
            cmd = self.q.get()
            self._cancel.clear()
            for a in cmd.get("actions", []):
                if self._cancel.is_set():
                    break
                try:
                    if self._do(a) == "stop":
                        break                  # a "waitfor" timed out: don't press the rest blind
                except Exception as e:
                    self.log(f"Action failed ({describe(a)}): {e}")

    def _do(self, a: dict):
        t = a.get("type")
        if self.test_mode and t in ("key", "joy"):
            self.log(f"🧪 Test mode: would {describe(a)[0].lower() + describe(a)[1:]}")
            return
        if t == "key":
            times = max(1, int(a.get("times", 1) or 1))
            for i in range(times):
                self.kb.press(a["key"], a.get("mods") or [], int(a.get("hold_ms", 60) or 60))
                if i < times - 1 and not self._sleep(int(a.get("gap_ms", 80) or 80)):
                    return
        elif t == "joy":
            if self.joy is None:
                raise RuntimeError("joystick support isn't available")
            times = max(1, int(a.get("times", 1) or 1))
            mods = a.get("mods") or []
            for i in range(times):
                for m in mods:
                    self.kb.down(m)
                    time.sleep(0.02)
                try:
                    self.joy.down(int(a["button"]))
                    time.sleep(max(int(a.get("hold_ms", 80) or 80), 30) / 1000)
                finally:
                    self.joy.up(int(a["button"]))
                    for m in reversed(mods):
                        time.sleep(0.02)
                        self.kb.up(m)
                if i < times - 1 and not self._sleep(int(a.get("gap_ms", 80) or 80)):
                    return
        elif t == "app":
            if self.on_app:
                self.on_app(a.get("action", ""))
        elif t == "wait":
            self._sleep(int(a.get("ms", 0) or 0))
        elif t == "waitfor":
            return self._wait_for(a)
        elif t == "say":
            self.speaker.say(a.get("text", ""))
        elif t == "sound":
            play_sound(a.get("path", ""), self.log)
