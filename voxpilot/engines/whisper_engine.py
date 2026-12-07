"""Whisper engine via faster-whisper (MIT): the most accurate free recogniser.

Whisper transcribes freely, so VoxPilot snaps each utterance onto your closest
command phrase and throws the raw transcript away. Only the matched command
(or nothing) leaves this module.

PRIVACY
  * Audio is held in memory for one utterance (7 s max), transcribed on this PC,
    then discarded. Nothing is written to disk.
  * The model is downloaded once (from Hugging Face) into models/whisper. After
    that, recognition is fully offline.
"""
from __future__ import annotations

import queue
import time

from .. import keys
from ..profiles import MODELS_DIR
from .common import BaseListener, EnergyVAD, bias_prompt, snap_to_grammar

SIZES = [
    ("tiny.en", "Tiny: fastest, ~75 MB"),
    ("base.en", "Base: good balance, ~145 MB (recommended)"),
    ("small.en", "Small: most accurate, ~480 MB, wants a decent CPU or a GPU"),
    ("distil-small.en", "Distil small: near-small accuracy, faster"),
]
RATE = 16000


def _import_whisper():
    """Import faster-whisper. If PyAV couldn't be installed (no build for this Python), put a
    stand-in in its place: PyAV is only used to decode audio *files*, and we pass live audio."""
    import sys
    import types
    try:
        import av  # noqa: F401
    except Exception:
        stub = types.ModuleType("av")

        def _missing(name):
            raise ImportError("PyAV isn't installed (only needed for audio files)")
        stub.__getattr__ = _missing
        sys.modules["av"] = stub
    from faster_whisper import WhisperModel  # type: ignore
    return WhisperModel


class WhisperListener(BaseListener):
    def run(self):
        try:
            import numpy as np
            import sounddevice as sd  # type: ignore
            WhisperModel = _import_whisper()
        except Exception as e:
            self._emit("error", f"Whisper isn't installed ({e}). Install it in Settings → Speech engine.")
            return
        size = self.options.get("whisper_model", "base.en")
        device = self.options.get("whisper_device", "auto")
        self._emit("status", f"Loading Whisper ({size})… the first time this downloads the model.")
        try:
            compute = "int8" if device in ("cpu", "auto") else "float16"
            model = WhisperModel(size, device=device, compute_type=compute,
                                 download_root=str(MODELS_DIR / "whisper"))
        except Exception as e:
            if device != "cpu":
                try:
                    model = WhisperModel(size, device="cpu", compute_type="int8",
                                         download_root=str(MODELS_DIR / "whisper"))
                except Exception as e2:
                    self._emit("error", f"Could not load Whisper model {size}: {e2}")
                    return
            else:
                self._emit("error", f"Could not load Whisper model {size}: {e}")
                return

        audio_q: queue.Queue = queue.Queue(maxsize=50)  # ~2.5 s of blocks, never more

        def callback(indata, frames, t, status):
            try:
                audio_q.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass

        vad = EnergyVAD(RATE)
        grammar = ["[unk]"]
        prompt = ""
        ptt_buf: list = []
        ptt_was_down = False
        last_level = 0.0
        try:
            with sd.InputStream(samplerate=RATE, blocksize=RATE // 20, device=self.device,
                                dtype="float32", channels=1, callback=callback):
                self._emit("ready", "Whisper " + size)
                while not self._stop.is_set():
                    g = self._take_grammar()
                    if g is not None:
                        grammar = g
                        prompt = bias_prompt(grammar)
                        self._emit("grammar", len(grammar) - 1, [])
                    try:
                        block = audio_q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    now = time.monotonic()
                    if now - last_level > 0.08:
                        lvl = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
                        self._emit("level", min(1.0, lvl * 6))
                        last_level = now
                    utterance = None
                    if self.ptt_key:
                        down = keys.is_key_down(self.ptt_key)
                        if down:
                            if not ptt_was_down:
                                ptt_buf = []
                                self._emit("ptt", True)
                            if sum(len(b) for b in ptt_buf) < RATE * 8:
                                ptt_buf.append(block)
                        elif ptt_was_down:
                            self._emit("ptt", False)
                            utterance = np.concatenate(ptt_buf) if ptt_buf else None
                            ptt_buf = []
                        ptt_was_down = down
                    else:
                        utterance = vad.feed(block)
                    del block
                    if utterance is not None and utterance.size > RATE * 0.25:
                        self._recognise(model, utterance, grammar, prompt)
                    utterance = None  # drop the audio
        except Exception as e:
            self._emit("error", f"Audio error: {e}")
        finally:
            self._emit("stopped")

    def _recognise(self, model, audio, grammar, prompt):
        try:
            segments, _info = model.transcribe(
                audio, language="en", beam_size=int(self.options.get("whisper_beam", 3)),
                without_timestamps=True, condition_on_previous_text=False,
                initial_prompt=("Voice commands: " + prompt) if prompt else None,
                vad_filter=False, temperature=0.0)
            text = " ".join(s.text for s in segments)
        except Exception as e:
            self._emit("error", f"Whisper failed: {e}")
            return
        phrase, score = snap_to_grammar(text, grammar, float(self.options.get("snap_score", 0.72)))
        text = None  # raw transcript discarded here
        if phrase:
            self._emit("final", phrase, round(score, 3))
