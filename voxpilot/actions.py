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
    if t == "say":
        return f'Say "{action.get("text", "")}"'
    if t == "sound":
        return "Play sound " + str(action.get("path", "")).replace("\\", "/").split("/")[-1]
    return f"Unknown action ({t})"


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
    pyttsx3 if installed, else System.Speech through PowerShell."""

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
            stale_after: float | None = None):
        """voice_ids: ElevenLabs voice id or [preferred, backup]; empty = Windows voice.
        generate: make an ElevenLabs clip for a new line now (None = your auto-generate setting)."""
        if text and (force or not self.muted):
            self.q.put((text, voice_ids, time.monotonic(), generate, stale_after))

    def stop(self):
        self.q.put(None)

    def _windows_tts(self, engine, text):
        if engine is not None:
            engine.setProperty("rate", self.rate)
            engine.say(text)
            engine.runAndWait()
        elif IS_WINDOWS:
            safe = text.replace("'", "''")
            ps = ("Add-Type -AssemblyName System.Speech; "
                  "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  f"$s.Rate={max(-10, min(10, (self.rate - 190) // 12))}; $s.Speak('{safe}')")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           creationflags=0x08000000, timeout=30)
        else:
            self.log(f"[speech] {text}")

    def _run(self):
        engine = None
        try:
            import pyttsx3  # type: ignore
            engine = pyttsx3.init()
        except Exception:
            engine = None
        while True:
            item = self.q.get()
            if item is None:
                return
            text, voice_ids, queued_at, generate, stale = item
            if time.monotonic() - queued_at > (stale or self.STALE_AFTER):
                continue
            try:
                clip = self.bank.clip(text, voice_ids, generate) if (self.bank and voice_ids) else None
                self.speaking = True
                if clip is not None:
                    play_sound(str(clip), self.log, wait=True)
                else:
                    self._windows_tts(engine, text)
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
    elif log:
        log(f"[sound] {path}")


def beep():
    if IS_WINDOWS:
        import winsound
        threading.Thread(target=lambda: winsound.Beep(880, 90), daemon=True).start()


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

    def _run(self):
        while True:
            cmd = self.q.get()
            self._cancel.clear()
            for a in cmd.get("actions", []):
                if self._cancel.is_set():
                    break
                try:
                    self._do(a)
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
        elif t == "wait":
            self._sleep(int(a.get("ms", 0) or 0))
        elif t == "say":
            self.speaker.say(a.get("text", ""))
        elif t == "sound":
            play_sound(a.get("path", ""), self.log)
