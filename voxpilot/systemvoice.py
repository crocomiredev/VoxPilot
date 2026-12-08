"""Free, offline, non-AI voices: Windows' built-in voices and (optionally) eSpeak NG.

Used for everything the station finder says (search results, "plotting a course…"), so those lines never
go to ElevenLabs, and for any crew role you set to "use the free voice for all lines".

Voice ids:
    ""                          Windows' default voice
    "win:Microsoft David Desktop"   a Windows (SAPI) voice by name
    "espeak:en-us+robosoft"     an eSpeak NG voice/variant (free, open source, classic robotic sound)
Nothing is sent anywhere: both run on this PC.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = 0x08000000

ESPEAK_PRESETS = [
    ("espeak:en-us", "eSpeak NG · US male"),
    ("espeak:en-gb", "eSpeak NG · UK male"),
    ("espeak:en-us+f3", "eSpeak NG · US female"),
    ("espeak:en-us+robosoft", "eSpeak NG · robot (old-school computer)"),
    ("espeak:en-gb+m7", "eSpeak NG · deep UK"),
]


@dataclass
class SysVoice:
    id: str
    label: str


def find_espeak() -> str | None:
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if exe:
        return exe
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        p = os.path.join(base, "eSpeak NG", "espeak-ng.exe")
        if os.path.isfile(p):
            return p
    return None


def windows_voices() -> list[str]:
    """Names of the Windows (SAPI) voices installed on this PC."""
    if not IS_WINDOWS:
        return []
    try:
        import pyttsx3  # type: ignore
        eng = pyttsx3.init()
        names = [v.name for v in eng.getProperty("voices")]
        try:
            eng.stop()
        except Exception:
            pass
        if names:
            return names
    except Exception:
        pass
    try:
        ps = ("Add-Type -AssemblyName System.Speech; "
              "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | "
              "ForEach-Object { $_.VoiceInfo.Name }")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             timeout=20, creationflags=NO_WINDOW).stdout
        return [l.strip() for l in out.splitlines() if l.strip()]
    except Exception:
        return []


def list_voices() -> list[SysVoice]:
    """Every free voice available here (slow-ish on Windows: call it off the GUI thread)."""
    out = [SysVoice("", "Windows default voice")]
    out += [SysVoice("win:" + n, f"Windows · {n.replace('Microsoft ', '').replace(' Desktop', '')}")
            for n in windows_voices()]
    if find_espeak():
        out += [SysVoice(i, label) for i, label in ESPEAK_PRESETS]
    return out


def label_for(voice_id: str) -> str:
    if not voice_id:
        return "Windows default voice"
    if voice_id.startswith("win:"):
        return "Windows · " + voice_id[4:].replace("Microsoft ", "").replace(" Desktop", "")
    return next((label for i, label in ESPEAK_PRESETS if i == voice_id), voice_id.replace("espeak:", "eSpeak NG · "))


def _wpm(rate: int) -> int:
    """VoxPilot's rate setting (words per minute, ~190 = normal) for eSpeak."""
    return max(80, min(400, int(rate * 0.9)))


def speak(text: str, voice_id: str = "", rate: int = 190, engine=None, log=None) -> bool:
    """Say text with a free voice, waiting until it's finished. engine: an initialised pyttsx3 engine
    (optional). Returns False if the voice isn't available (the caller can fall back)."""
    if not text:
        return True
    if voice_id.startswith("espeak:"):
        exe = find_espeak()
        if not exe:
            return False
        args = [exe, "-v", voice_id[7:] or "en-us", "-s", str(_wpm(rate)), text]
        subprocess.run(args, timeout=60, creationflags=NO_WINDOW if IS_WINDOWS else 0,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    name = voice_id[4:] if voice_id.startswith("win:") else ""
    if engine is not None:
        try:
            default = getattr(speak, "_default_voice", None)
            if default is None:
                speak._default_voice = default = engine.getProperty("voice")
            vid = None
            if name:
                vid = next((v.id for v in engine.getProperty("voices") if v.name == name or name in v.name), None)
            engine.setProperty("voice", vid or default)      # not installed here: Windows' default voice
            engine.setProperty("rate", rate)
            engine.say(text)
            engine.runAndWait()
            return True
        except Exception as e:
            if log:
                log(f"Windows voice error: {e}", "warn")
    if IS_WINDOWS:
        safe = text.replace("'", "''")
        sel = f"try {{ $s.SelectVoice('{name.replace(chr(39), chr(39) * 2)}') }} catch {{ }}; " if name else ""
        ps = ("Add-Type -AssemblyName System.Speech; "
              "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; " + sel +
              f"$s.Rate={max(-10, min(10, (rate - 190) // 12))}; $s.Speak('{safe}')")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW, timeout=60)
        return True
    if log:
        log(f"[speech · {label_for(voice_id)}] {text}")
    return True
