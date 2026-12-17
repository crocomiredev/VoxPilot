"""VoxPilot Smart engine: Vosk listening two ways at once, plus the intent matcher.

Why: a grammar-only recognizer (plain Vosk, Windows Speech) must answer with one
of your phrases, so anything you say slightly differently ("navigator open the
left panel") gets forced onto the nearest phrase, which may be the wrong command.

How it works on each utterance:
  1. A free recognizer writes down what you actually said (in memory only).
  2. A strict grammar recognizer, fed the same audio, picks its best command phrase.
  3. The intent matcher (voxpilot/intent.py) works out which command the free text means.
  4. If they agree, it's accepted with high confidence. If they disagree, the
     matcher's answer wins when it's clear-cut. The grammar answer is only used
     when the free text backs it up. Otherwise nothing is pressed and the log
     says "Not sure what you meant".

PRIVACY: same as the other engines. Audio stays in a small in-memory queue and is
dropped after recognition. The free transcript is matched and then discarded:
it's never emitted, logged or saved. Only command phrases leave this module, plus,
when you ask your crew to find something ("navigator, find ..."), the words of that
search, which go to the station finder in memory.
"""
from __future__ import annotations

import json
import queue
import time

from .. import keys
from ..intent import IntentMatcher
from .common import BaseListener, finder_event, merge_results
from ..profiles import SETUP


class SmartListener(BaseListener):
    def __init__(self, model_path: str, events: queue.Queue, device=None, grammar=None, ptt_key=None,
                 options=None):
        super().__init__(events, device=device, grammar=grammar, ptt_key=ptt_key, options=options)
        self.model_path = str(model_path)
        self.model = None

    def _filter_grammar(self, grammar):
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
            import numpy as np
            from ..audio import sounddevice
            sd = sounddevice()
            import vosk  # type: ignore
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

        audio_q: queue.Queue = queue.Queue(maxsize=30)  # ~3 s max, never more

        def callback(indata, frames, t, status):
            try:
                audio_q.put_nowait(bytes(indata))
            except queue.Full:
                pass

        free = vosk.KaldiRecognizer(self.model, rate)     # open vocabulary: what you actually said
        free.SetWords(True)
        strict = None                                     # your phrases only
        intent = None
        pending_strict = None
        ptt_was_down = False
        held_free: list = []                              # push-to-talk: utterances while the key is held
        held_strict: list = []
        last_level = 0.0
        last_partial = ""
        was_muted = False
        try:
            with sd.RawInputStream(samplerate=rate, blocksize=rate // 10, device=self.device,
                                   dtype="int16", channels=1, callback=callback):
                self._emit("ready", info.get("name", "microphone") + " (Smart)")
                while not self._stop.is_set():
                    g = self._take_grammar()
                    if g is not None:
                        try:
                            gf, missing = self._filter_grammar(g)
                        except Exception:
                            gf, missing = g, []
                        strict = vosk.KaldiRecognizer(self.model, rate, json.dumps(gf))
                        strict.SetWords(True)
                        intent = IntentMatcher.from_grammar(g, self.options.get("activation_words", []),
                                                            self.options.get("groups", {}),
                                                            self.options.get("disabled", []))
                        self._emit("grammar", len(gf) - 1, missing)
                    try:
                        data = audio_q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    now = time.monotonic()
                    if now - last_level > 0.08:
                        s = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                        lvl = float(np.sqrt(np.mean(s * s))) / 32768 if s.size else 0.0
                        self._emit("level", min(1.0, lvl * 6))
                        last_level = now
                    if self._muted():                 # the crew is talking: drop what the mic hears
                        if not was_muted:
                            free.Reset()
                            strict.Reset()
                            pending_strict, last_partial, was_muted = None, "", True
                        del data
                        continue
                    was_muted = False
                    if self.ptt_key:
                        down = keys.is_key_down(self.ptt_key)
                        if down:
                            if not ptt_was_down:
                                free.Reset()
                                strict.Reset()
                                pending_strict = None
                                held_free, held_strict = [], []
                                self._emit("ptt", True)
                            # every pause ends an utterance: keep each one until the key is let go
                            if free.AcceptWaveform(data):
                                held_free.append(free.Result())
                            else:
                                last_partial = self._show_partial(free, last_partial)
                            if strict.AcceptWaveform(data):
                                held_strict.append(strict.Result())
                        elif ptt_was_down:
                            self._emit("ptt", False)
                            free_all = merge_results(held_free + [free.FinalResult()])
                            strict_all = [r for r in held_strict + [strict.FinalResult()] if self._parse(r)[0]]
                            self._decide(intent, free_all, strict_all[-1] if strict_all else "")
                            held_free, held_strict, pending_strict, last_partial = [], [], None, ""
                        ptt_was_down = down
                    else:
                        if strict.AcceptWaveform(data):
                            pending_strict = strict.Result()
                        if free.AcceptWaveform(data):
                            self._decide(intent, free.Result(), pending_strict or strict.FinalResult())
                            pending_strict = None
                            last_partial = ""
                        else:
                            last_partial = self._show_partial(free, last_partial)
                    del data
        except Exception as e:
            self._emit("error", f"Audio error: {e}")
        finally:
            self._emit("stopped")

    def _show_partial(self, rec, last: str) -> str:
        """Live words for the listener's ticker (screen only), when "show what I say" is on."""
        if not self.options.get("show_words"):
            return last
        try:
            p = " ".join(json.loads(rec.PartialResult() or "{}").get("partial", "").replace("[unk]", " ").split())
        except ValueError:
            return last
        if p and p != last:
            self._emit("said_partial", p)
        return p or last

    @staticmethod
    def _parse(raw: str) -> tuple[str, float]:
        r = json.loads(raw or "{}")
        text = r.get("text", "").replace("[unk]", " ").strip()
        words = r.get("result") or []
        conf = sum(w.get("conf", 1.0) for w in words) / len(words) if words else 0.0
        return " ".join(text.split()), conf

    def _decide(self, intent: IntentMatcher | None, free_raw: str, strict_raw: str):
        if intent is None:
            return
        heard, _ = self._parse(free_raw)
        strict_phrase, strict_conf = self._parse(strict_raw)
        if heard and self.options.get("show_words"):
            self._emit("said", heard)     # shown in the listener's ticker; never logged or saved
        fe = finder_event(intent, heard, bool(self.options.get("finder", True)),
                          followup=time.monotonic() < float(self.options.get("finder_followup", 0) or 0))
        if fe:
            heard = None
            self._emit(*fe)
            return
        result = decide(intent, heard, strict_phrase, strict_conf)
        heard = None  # free transcript discarded here
        if result[0] == "final":
            self._emit("final", result[1], result[2])
        elif result[0] in ("unclear", "disabled"):
            self._emit(result[0], result[1])
        elif result[0] == "nomatch":
            self._emit("nomatch")


def decide(intent: IntentMatcher, heard: str, strict_phrase: str, strict_conf: float):
    """Pure decision logic (unit-tested). Returns ("final", phrase, conf), ("unclear", [phrases]),
    ("disabled", phrase), ("nomatch",) or ("none",)."""
    if not heard and not strict_phrase:
        return ("none",)
    m = intent.match(heard) if heard else None
    if m and m.phrase:
        agree = strict_phrase and _same(intent, m.phrase, strict_phrase)
        return ("final", m.phrase, max(m.score, 0.97 if agree else 0.0))
    if strict_phrase and heard:
        # the strict recognizer only wins if what you actually said supports it
        if intent.supports(strict_phrase, heard) >= 0.6 and strict_conf >= 0.6:
            return ("final", strict_phrase, min(strict_conf, 0.9))
    if m and m.disabled:
        return ("disabled", m.disabled)
    if m and m.unclear:
        return ("unclear", [p for p, _ in m.candidates[:2]])
    if m and m.addressed:
        return ("nomatch",)  # you said an activation word, but nothing after it matched
    return ("none",)


def _same(intent: IntentMatcher, a: str, b: str) -> bool:
    wa, ra = intent.split_word(a)
    wb, rb = intent.split_word(b)
    ga, gb = intent.groups.get(ra, ra), intent.groups.get(rb, rb)
    return wa == wb and ga == gb
