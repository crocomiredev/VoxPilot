"""Compatibility shim: speech engines now live in voxpilot/engines/."""
from __future__ import annotations

from .engines.vosk_engine import VoskListener as Listener  # noqa: F401


def list_microphones() -> list[tuple[int, str]]:
    try:
        from .audio import sounddevice
        sd = sounddevice()
        out = []
        for i, d in enumerate(sd.query_devices()):
            if d.get("max_input_channels", 0) > 0:
                api = sd.query_hostapis(d["hostapi"])["name"]
                if api in ("MME", "Windows WASAPI", "Core Audio", "ALSA", "PulseAudio", "PipeWire"):
                    out.append((i, f"{d['name']}  [{api}]"))
        return out
    except Exception:
        return []
