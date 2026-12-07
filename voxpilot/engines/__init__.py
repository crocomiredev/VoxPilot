"""Speech engines you can switch between in Settings.

All are free and run on your PC. Pick by what matters to you:
    vosk     - light and fast, only hears your commands (default)
    windows  - built into Windows (what VoiceAttack uses), nothing to install
    whisper  - most accurate, heavier; snaps what it hears onto your commands
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass, field


@dataclass
class EngineInfo:
    id: str
    name: str
    summary: str
    pros: list = field(default_factory=list)
    cons: list = field(default_factory=list)
    packages: list = field(default_factory=list)   # pip packages it needs beyond requirements.txt
    module: str = ""                               # import name to test for installation


ENGINES = {
    "vosk": EngineInfo(
        "vosk", "Vosk", "Offline, light and quick. Only listens for your command phrases.",
        pros=["Fast on any PC", "Ignores everything that isn't a command", "Small download (~40 MB)"],
        cons=["Less accurate with accents or noisy rooms than Whisper"],
        packages=[], module="vosk"),
    "windows": EngineInfo(
        "windows", "Windows Speech Recognition",
        "Built into Windows (the engine VoiceAttack uses). Nothing to download.",
        pros=["No install or model download", "Only listens for your command phrases"],
        cons=["Uses the Windows default microphone", "Accuracy varies; older technology",
              "Needs an English speech pack in Windows"],
        packages=[], module=""),
    "whisper": EngineInfo(
        "whisper", "Whisper (faster-whisper)",
        "The most accurate free engine. Understands accents and noisy rooms best.",
        pros=["Best accuracy", "Works well with headsets and background noise", "Uses your GPU if you have one"],
        cons=["Bigger download (75–480 MB model)", "A little slower to respond on older CPUs",
              "Transcribes freely, so VoxPilot snaps it to your commands (the raw text is discarded)"],
        packages=["faster-whisper"], module="faster_whisper"),
}


def is_installed(engine_id: str) -> tuple[bool, str]:
    info = ENGINES[engine_id]
    if engine_id == "windows":
        return (sys.platform == "win32", "Built into Windows" if sys.platform == "win32" else "Windows only")
    if info.module and importlib.util.find_spec(info.module) is None:
        return False, "Not installed"
    return True, "Installed"


def make_listener(engine_id: str, events, device=None, grammar=None, ptt_key=None, options=None,
                  model_path=None):
    if engine_id == "windows":
        from .windows_engine import WindowsSpeechListener
        return WindowsSpeechListener(events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)
    if engine_id == "whisper":
        from .whisper_engine import WhisperListener
        return WhisperListener(events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)
    from .vosk_engine import VoskListener
    return VoskListener(model_path, events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)


def pip_install(packages: list[str], log=None) -> bool:
    """Install extra packages into VoxPilot's own Python environment."""
    import subprocess
    cmd = [sys.executable.replace("pythonw.exe", "python.exe"), "-m", "pip", "install", "--upgrade", *packages]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
    except Exception as e:
        if log:
            log(f"Install failed: {e}", "error")
        return False
    if p.returncode != 0 and log:
        tail = (p.stderr or p.stdout or "").strip().splitlines()[-3:]
        log("Install failed: " + " | ".join(tail), "error")
    return p.returncode == 0
