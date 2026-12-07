"""Speech engines you can switch between in Settings.

All are free and run on your PC. Pick by what matters to you:
    smart    - Vosk listening two ways + the intent matcher: understands natural phrasing (default)
    vosk     - strict: only hears your exact command phrases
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
    "smart": EngineInfo(
        "smart", "VoxPilot Smart (recommended)",
        "Understands natural phrasing (\"open the left panel\") and won't guess when unsure.",
        pros=["Matches what you meant, not just exact phrases", "Presses nothing rather than the wrong key",
              "Light; uses the same model as Vosk"],
        cons=["Uses a little more CPU than strict Vosk"],
        packages=[], module="vosk"),
    "vosk": EngineInfo(
        "vosk", "Vosk (strict)", "Only listens for your exact command phrases.",
        pros=["Fast on any PC", "Ignores everything that isn't a command", "Small download (~40 MB)"],
        cons=["Saying a command differently can trigger the wrong one"],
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
    if engine_id == "whisper" and importlib.util.find_spec("ctranslate2") is None:
        return False, "Incomplete install (CTranslate2 missing)"
    return True, "Installed"


def make_listener(engine_id: str, events, device=None, grammar=None, ptt_key=None, options=None,
                  model_path=None):
    if engine_id == "windows":
        from .windows_engine import WindowsSpeechListener
        return WindowsSpeechListener(events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)
    if engine_id == "whisper":
        from .whisper_engine import WhisperListener
        return WhisperListener(events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)
    if engine_id == "smart":
        from .smart_engine import SmartListener
        return SmartListener(model_path, events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)
    from .vosk_engine import VoskListener
    return VoskListener(model_path, events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)


def _pip(args: list[str], log=None, quiet_fail=False) -> bool:
    import subprocess
    cmd = [sys.executable.replace("pythonw.exe", "python.exe"), "-m", "pip", "install", *args]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
    except Exception as e:
        if log and not quiet_fail:
            log(f"Install failed: {e}", "error")
        return False
    if p.returncode != 0 and log and not quiet_fail:
        lines = [l for l in (p.stderr or p.stdout or "").splitlines() if l.strip().startswith(("ERROR", "error"))]
        log("Install failed: " + (" | ".join(lines[-2:]) or "see run_with_console.bat"), "error")
    return p.returncode == 0


def pip_install(packages: list[str], log=None) -> bool:
    """Install extra packages into VoxPilot's own Python environment."""
    return _pip(["--upgrade", *packages], log)


def install_engine(engine_id: str, log=None) -> bool:
    if engine_id == "whisper":
        return _install_whisper(log)
    return pip_install(ENGINES[engine_id].packages, log)


def _install_whisper(log=None) -> bool:
    import platform
    log = log or (lambda m, lvl="info": None)
    ver = platform.python_version()
    log(f"Using Python {ver} ({platform.machine()}).")
    # 1) normal install, but never try to compile PyAV from source
    if _pip(["--upgrade", "--only-binary=av,ctranslate2,tokenizers,onnxruntime", "faster-whisper"], log, quiet_fail=True):
        return True
    # 2) PyAV (only used for reading audio *files*) has no build for this Python: install without it
    log("PyAV has no ready-made build for this Python. Installing Whisper without it "
        "(VoxPilot passes live audio, so it isn't needed).", "warn")
    if not _pip(["--upgrade", "--no-deps", "faster-whisper"], log):
        return False
    if not _pip(["--upgrade", "--only-binary=:all:", "ctranslate2", "tokenizers", "huggingface_hub", "tqdm"], log):
        log(f"Whisper's core (CTranslate2) has no ready-made build for Python {ver} yet. Whisper needs Python "
            "3.10 to 3.13. Install Python 3.12 from python.org, delete the .venv folder, then run setup.bat again.",
            "error")
        return False
    _pip(["--upgrade", "--only-binary=:all:", "onnxruntime"], log, quiet_fail=True)  # optional (unused VAD)
    return True


GPU_PACKAGES = ["nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*"]


def install_gpu_support(log=None) -> bool:
    """NVIDIA's CUDA 12 cuBLAS + cuDNN 9 as pip packages, so Whisper can use the GPU
    without a full CUDA Toolkit install. About 1 GB."""
    return _pip(["--upgrade", "--only-binary=:all:", *GPU_PACKAGES], log)
