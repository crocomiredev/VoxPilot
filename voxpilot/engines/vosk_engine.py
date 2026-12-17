"""Vosk engine (Apache 2.0): offline, grammar-restricted, light. The default.

PRIVACY
  * Microphone audio lives only in a small in-memory queue (a few seconds at
    most) and is discarded right after the recognizer has read it.
  * Nothing here writes audio or transcripts to disk, and nothing goes over
    the network.
  * Grammar mode: it can only output phrases from your command list or "[unk]".
    Free-form speech is never turned into text.
  * Vosk's internal logging is switched off.
"""
from __future__ import annotations

import json
import queue
import time

from .. import keys
from .common import BaseListener, merge_results
from ..profiles import SETUP


class VoskListener(BaseListener):
    def __init__(self, model_path: str, events: queue.Queue, device=None,
                 grammar: list[str] | None = None, ptt_key: str | None = None, options=None):
        super().__init__(events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)
        self.model_path = str(model_path)
        self.model = None

    # ---- thread ---------------------------------------------------------
    def _filter_grammar(self, grammar):
        """Drop phrases containing words the model doesn't know, and report them."""
        # The Python binding names this vosk_model_find_word (older builds may lack it entirely)
        find = getattr(self.model, "vosk_model_find_word", None) or getattr(self.model, "find_word", None)
        if find is None:
            return list(grammar), []
        ok, missing = [], set()
        for phrase in grammar:
            if phrase == "[unk]":
                ok.append(phrase)
                continue
            bad = [w for w in phrase.split() if find(w) < 0]
            if bad:
                missing.update(bad)
            else:
                ok.append(phrase)
        return ok, sorted(missing)

    def run(self):
        try:
            import vosk  # type: ignore
            from ..audio import sounddevice
            sd = sounddevice()
            import numpy as np
        except Exception as e:
            self._emit("error", f"Speech engine not installed ({e}). Run {SETUP} first.")
            return
        vosk.SetLogLevel(-1)
        self._emit("status", "Loading speech model…")
        try:
            self.model = vosk.Model(self.model_path)
        except Exception as e:
            self._emit("error", f"Could not load speech model at {self.model_path}: {e}")
            return

        try:
            info = sd.query_devices(self.device, "input")
            rate = int(info["default_samplerate"]) or 16000
        except Exception as e:
            self._emit("error", f"Microphone not available: {e}")
            return

        audio_q: queue.Queue[bytes] = queue.Queue(maxsize=30)  # ~3 s max, never more

        def callback(indata, frames, time_info, status):
            buf = bytes(indata)
            try:
                audio_q.put_nowait(buf)
            except queue.Full:
                pass  # drop rather than accumulate audio

        rec = None
        ptt_was_down = False
        held: list = []                                   # push-to-talk: utterances while the key is held
        was_muted = False
        last_level = 0.0
        try:
            with sd.RawInputStream(samplerate=rate, blocksize=rate // 10, device=self.device,
                                   dtype="int16", channels=1, callback=callback):
                self._emit("ready", info.get("name", "microphone"))
                while not self._stop.is_set():
                    grammar = self._take_grammar()
                    if grammar is not None:
                        try:
                            g, missing = self._filter_grammar(grammar)
                        except Exception:  # never let the vocabulary check stop listening
                            g, missing = grammar, []
                        rec = vosk.KaldiRecognizer(self.model, rate, json.dumps(g))
                        rec.SetWords(True)
                        self._emit("grammar", len(g) - 1, missing)
                    try:
                        data = audio_q.get(timeout=0.2)
                    except queue.Empty:
                        continue

                    now = time.monotonic()
                    if now - last_level > 0.08:
                        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                        level = float(np.sqrt(np.mean(samples * samples))) / 32768 if samples.size else 0.0
                        self._emit("level", min(1.0, level * 6))
                        last_level = now
                    if self._muted():                 # the crew is talking: drop what the mic hears
                        if not was_muted:
                            rec.Reset()
                            was_muted = True
                        del data
                        continue
                    was_muted = False

                    if self.ptt_key:
                        down = keys.is_key_down(self.ptt_key)
                        if down:
                            if not ptt_was_down:
                                rec.Reset()
                                held = []
                                self._emit("ptt", True)
                            if rec.AcceptWaveform(data):       # a pause ended an utterance: keep it
                                held.append(rec.Result())
                        elif ptt_was_down:
                            self._emit("ptt", False)
                            self._final(merge_results(held + [rec.FinalResult()]))
                            held = []
                        ptt_was_down = down
                    else:
                        if rec.AcceptWaveform(data):
                            self._final(rec.Result())
                        else:
                            partial = json.loads(rec.PartialResult()).get("partial", "")
                            if partial:
                                self._emit("partial", partial)
                                if self.options.get("show_words"):
                                    self._emit("said_partial", partial.replace("[unk]", "").strip())
                    del data  # audio is gone once the recognizer has read it
        except Exception as e:
            self._emit("error", f"Audio error: {e}")
        finally:
            self._emit("stopped")

    def _final(self, raw: str):
        r = json.loads(raw)
        text = r.get("text", "").strip()
        words = r.get("result") or []
        conf = sum(w.get("conf", 1.0) for w in words) / len(words) if words else 1.0
        if text:
            if self.options.get("show_words"):
                self._emit("said", text.replace("[unk]", "").strip())   # listener ticker only
            self._emit("final", text, conf)
