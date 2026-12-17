"""Whisper engine via faster-whisper (MIT): the most accurate free recognizer.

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
from ..intent import IntentMatcher
from .common import finder_event
from .common import BaseListener, EnergyVAD, bias_prompt
from ..vocab import ELITE_TERMS

SIZES = [
    ("tiny.en", "Tiny: fastest, ~75 MB"),
    ("base.en", "Base: good balance, ~145 MB (recommended)"),
    ("small.en", "Small: most accurate, ~480 MB, wants a decent CPU or a GPU"),
    ("distil-small.en", "Distil small: near-small accuracy, faster"),
]
RATE = 16000


def gpu_lib_error(e: Exception) -> bool:
    m = str(e).lower()
    return any(k in m for k in ("cublas", "cudnn", "cuda", "cudart", "nvrtc"))


def add_nvidia_dll_dirs():
    """GPU support installs NVIDIA's DLLs as pip packages (site-packages/nvidia/*/bin).
    Windows only finds them if we add those folders to the DLL search path."""
    import os
    import site
    import sys
    from pathlib import Path
    if sys.platform != "win32":
        return
    bases = list(site.getsitepackages())
    try:
        bases.append(site.getusersitepackages())
    except Exception:
        pass
    for base in bases:
        for b in (Path(base) / "nvidia").glob("*/bin"):
            try:
                os.add_dll_directory(str(b))
            except (OSError, AttributeError):
                pass
            os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")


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
    add_nvidia_dll_dirs()
    from faster_whisper import WhisperModel  # type: ignore
    return WhisperModel


class WhisperListener(BaseListener):
    def run(self):
        try:
            import numpy as np
            from ..audio import sounddevice
            sd = sounddevice()
            WhisperModel = _import_whisper()
        except Exception as e:
            self._emit("error", f"Whisper isn't installed ({e}). Install it in Settings → Speech engine.")
            return
        size = self.options.get("whisper_model", "base.en")
        device = self.options.get("whisper_device", "auto")
        self._WhisperModel, self._size = WhisperModel, size
        self._emit("status", f"Loading Whisper ({size})… the first time this downloads the model.")
        try:
            model, used = self._load(device)
        except Exception as e:
            self._emit("error", f"Could not load Whisper model {size}: {e}")
            return
        self._device_used = used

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
                self._emit("ready", f"Whisper {size} ({'GPU' if self._device_used == 'cuda' else 'CPU'})")
                while not self._stop.is_set():
                    g = self._take_grammar()
                    if g is not None:
                        grammar = g
                        prompt = bias_prompt(grammar, limit_chars=850, extra=ELITE_TERMS)
                        self._intent = IntentMatcher.from_grammar(g, self.options.get("activation_words", []),
                                                                  self.options.get("groups", {}),
                                                                  self.options.get("disabled", []))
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
                    if self._muted():                 # the crew is talking: drop what the mic hears
                        vad.reset()
                        del block
                        continue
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
                        model = self._recognise(model, utterance, grammar, prompt)
                    utterance = None  # drop the audio
        except Exception as e:
            self._emit("error", f"Audio error: {e}")
        finally:
            self._emit("stopped")

    def _make(self, device):
        import numpy as np
        compute = "float16" if device == "cuda" else "int8"
        m = self._WhisperModel(self._size, device=device, compute_type=compute,
                               download_root=str(MODELS_DIR / "whisper"))
        # warm up: this forces the GPU libraries to load now rather than on your first command
        segs, _ = m.transcribe(np.zeros(RATE // 2, dtype=np.float32), language="en", beam_size=1,
                               without_timestamps=True, condition_on_previous_text=False)
        list(segs)
        return m

    def _cuda_devices(self) -> int:
        try:
            import ctranslate2  # type: ignore
            return ctranslate2.get_cuda_device_count()
        except Exception:
            return 0

    def _load(self, device):
        if device == "cpu" or (device == "auto" and self._cuda_devices() == 0):
            return self._make("cpu"), "cpu"
        try:
            return self._make("cuda"), "cuda"
        except Exception as e:
            if gpu_lib_error(e) or device == "auto":
                self._gpu_fallback_notice(e)
            else:
                self._emit("status", f"GPU didn't work ({e}). Using the CPU instead.")
            return self._make("cpu"), "cpu"

    def _gpu_fallback_notice(self, e):
        self._emit("warn", "Your NVIDIA GPU was found, but Windows is missing the CUDA libraries Whisper needs "
                           f"({str(e).split(':')[0][:80]}). Whisper is running on the CPU instead. For faster "
                           "recognition, click \"Install GPU support\" under Whisper in Settings.")

    def _recognise(self, model, audio, grammar, prompt):
        try:
            text = self._transcribe(model, audio, prompt)
        except Exception as e:
            if gpu_lib_error(e) and getattr(self, "_device_used", "") == "cuda":
                self._gpu_fallback_notice(e)
                try:
                    model = self._make("cpu")
                    self._device_used = "cpu"
                    text = self._transcribe(model, audio, prompt)
                except Exception as e2:
                    self._emit("error", f"Whisper failed: {e2}")
                    return model
            else:
                self._emit("error", f"Whisper failed: {e}")
                return model
        intent = getattr(self, "_intent", None) or IntentMatcher.from_grammar(
            grammar, self.options.get("activation_words", []), self.options.get("groups", {}))
        if text and self.options.get("show_words"):
            self._emit("said", " ".join(text.split()))   # listener ticker only; never logged or saved
        fe = finder_event(intent, text, bool(self.options.get("finder", True)),
                          followup=time.monotonic() < float(self.options.get("finder_followup", 0) or 0))
        if fe:
            self._emit(*fe)
            return model
        m = intent.match(text)
        text = None  # raw transcript discarded here
        if m.phrase:
            self._emit("final", m.phrase, round(m.score, 3))
        elif m.disabled:
            self._emit("disabled", m.disabled)
        elif m.unclear:
            self._emit("unclear", [p for p, _ in m.candidates[:2]])
        elif m.addressed:
            self._emit("nomatch")
        return model

    def _transcribe(self, model, audio, prompt) -> str:
        segments, _info = model.transcribe(
            audio, language="en", beam_size=int(self.options.get("whisper_beam", 3)),
            without_timestamps=True, condition_on_previous_text=False,
            initial_prompt=("Voice commands: " + prompt) if prompt else None,
            vad_filter=False, temperature=0.0)
        return " ".join(s.text for s in segments)
