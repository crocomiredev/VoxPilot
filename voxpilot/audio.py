"""The microphone library for the speech engines: sounddevice (PortAudio) where it works, which is always on
Windows; on Linux / the Steam Deck, where PortAudio usually isn't installed, the same few functions done
through PipeWire (see linux.PipeSoundDevice). Audio only ever goes to the speech engine."""
from __future__ import annotations

import sys

_SD = None


def sounddevice():
    """The sounddevice module, or on Linux a PipeWire stand-in with the same functions. Raises ImportError if
    there's no way to hear the mic."""
    global _SD
    if _SD is not None:
        return _SD
    try:
        import sounddevice as sd  # type: ignore
        sd.query_devices()                 # PortAudio loads and finds devices
        _SD = sd
        return sd
    except Exception as e:
        if not sys.platform.startswith("linux"):
            raise ImportError(str(e)) from e
    from . import linux
    if linux._recorder(16000) is None:
        raise ImportError("no microphone access: PortAudio isn't installed and neither is PipeWire's parec / "
                          "pw-record")
    _SD = linux.PipeSoundDevice()
    return _SD
