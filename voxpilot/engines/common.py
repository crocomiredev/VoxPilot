"""Shared pieces for speech engines: microphone capture, a simple voice-activity
detector, and snapping free-form transcripts onto your command phrases.

PRIVACY: audio only ever lives in small in-memory buffers that are dropped as
soon as they've been recognised. Nothing is written to disk.
"""
from __future__ import annotations

import difflib
import queue
import threading
import time

from ..matcher import normalize


class BaseListener(threading.Thread):
    """Common plumbing: event queue, grammar updates, stop flag, push-to-talk key."""

    def __init__(self, events: queue.Queue, device=None, grammar=None, ptt_key=None, options=None):
        super().__init__(daemon=True, name=self.__class__.__name__)
        self.events = events
        self.device = device
        self.ptt_key = ptt_key
        self.options = options or {}
        self._grammar = list(grammar or ["[unk]"])
        self._grammar_dirty = True
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def set_grammar(self, grammar):
        with self._lock:
            self._grammar = list(grammar)
            self._grammar_dirty = True

    def set_ptt(self, key):
        self.ptt_key = key

    def stop(self):
        self._stop.set()

    def _emit(self, *event):
        try:
            self.events.put_nowait(event)
        except queue.Full:
            pass

    def _muted(self) -> bool:
        """True while VoxPilot's crew is talking: the mic is ignored so the crew can't hear itself
        (push-to-talk is never muted: holding the key means you're talking)."""
        return not self.ptt_key and time.monotonic() < float(self.options.get("mute_until", 0) or 0)

    def _take_grammar(self):
        with self._lock:
            if not self._grammar_dirty:
                return None
            self._grammar_dirty = False
            return list(self._grammar)


def finder_event(intent, text: str, enabled: bool = True, followup: bool = False):
    """Station-finder speech, decided before command matching. Returns one of
      ("query", word, words)        "navigator, find the nearest material trader"
      ("query_plot", word, words)   "navigator, take me to the nearest material trader" (search, then plot)
      ("plot", word, target)        "navigator, plot a course to the second one"
      ("followup", word, words)     anything that isn't a command while the crew is waiting on you
                                    (the rest of an unfinished search, or "the second one" after results)
    or None. Only these words are passed on (in memory) to the station finder; nothing else of the transcript.
    followup: True while the crew is waiting for the rest of a search or just read out results."""
    if not enabled or not text or intent is None:
        return None
    from ..finder import is_search, is_weak_search, plot_course_target
    from ..vocab import elite_fix
    word, rest = intent.split_word(text)
    if not rest:
        return None
    rest = elite_fix(rest)
    def clear_command():
        m = intent.match(text)
        return bool(m.phrase and m.score >= 0.8)

    if is_search(rest):
        from ..finder import incomplete
        if incomplete(rest) and clear_command():   # "find me a road to riches" is a command, not a station
            return None
        return ("query", word, rest)

    r = plot_course_target(rest)
    if r is not None:
        target, strong = r
        named = isinstance(target, str)
        if (strong and not named) or not clear_command():   # "go to supercruise" stays a command
            if isinstance(target, tuple):
                return ("query_plot", word, target[1])
            return ("plot", word, target)
    if is_weak_search(rest) and not clear_command():
        return ("query", word, rest)
    if followup and not clear_command():
        return ("followup", word, rest)
    return None


def snap_to_grammar(text: str, grammar: list[str], min_score: float = 0.72) -> tuple[str | None, float]:
    """Map a free-form transcript onto the closest command phrase.

    Returns (phrase, score) or (None, best_score). Only the matched *command
    phrase* ever leaves this function; the raw transcript is discarded."""
    t = normalize(text)
    if not t:
        return None, 0.0
    phrases = [p for p in grammar if p and p != "[unk]"]
    if t in phrases:
        return t, 1.0
    best, best_score = None, 0.0
    tw = t.split()
    for p in phrases:
        pw = p.split()
        # whole-string similarity, blended with word overlap so small mis-hearings still match
        ratio = difflib.SequenceMatcher(None, t, p).ratio()
        overlap = len(set(tw) & set(pw)) / max(len(set(tw) | set(pw)), 1)
        length_penalty = min(len(tw), len(pw)) / max(len(tw), len(pw))
        score = 0.65 * ratio + 0.35 * overlap
        score *= 0.85 + 0.15 * length_penalty
        if score > best_score:
            best, best_score = p, score
    if best_score >= min_score:
        return best, best_score
    return None, best_score


def bias_prompt(grammar: list[str], limit_chars: int = 600, extra: list[str] | None = None) -> str:
    """A short vocabulary hint for transcription engines: your command words first (activation words and
    common words), then Elite terms (extra) in whatever room is left."""
    counts: dict[str, int] = {}
    for p in grammar:
        if p == "[unk]":
            continue
        for w in p.split():
            counts[w] = counts.get(w, 0) + 1
    words = sorted(counts, key=lambda w: (-counts[w], w))
    out, n = [], 0
    budget = limit_chars * (0.55 if extra else 1.0)
    for w in words:
        if n + len(w) + 2 > budget:
            break
        out.append(w)
        n += len(w) + 2
    have = set(out)
    for w in extra or []:
        if w.lower() in have or n + len(w) + 2 > limit_chars:
            continue
        out.append(w)
        n += len(w) + 2
    return ", ".join(out)


class EnergyVAD:
    """Tiny voice-activity detector on RMS energy with an adaptive noise floor."""

    def __init__(self, rate: int, start_ratio: float = 3.0, min_level: float = 0.012,
                 end_silence: float = 0.6, max_seconds: float = 7.0, preroll: float = 0.3):
        self.rate = rate
        self.start_ratio = start_ratio
        self.min_level = min_level
        self.end_blocks_s = end_silence
        self.max_samples = int(max_seconds * rate)
        self.preroll_samples = int(preroll * rate)
        self.noise = 0.005
        self.active = False
        self.buf: list = []
        self.pre: list = []
        self.silence = 0.0

    def feed(self, samples):
        """samples: float32 mono array. Returns a finished utterance (float32 array) or None."""
        import numpy as np
        level = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
        dur = samples.size / self.rate
        threshold = max(self.min_level, self.noise * self.start_ratio)
        if not self.active:
            self.noise = 0.95 * self.noise + 0.05 * level if level < threshold else self.noise
            self.pre.append(samples)
            while sum(len(p) for p in self.pre) > self.preroll_samples and len(self.pre) > 1:
                self.pre.pop(0)
            if level >= threshold:
                self.active = True
                self.buf = list(self.pre)
                self.pre = []
                self.silence = 0.0
            return None
        self.buf.append(samples)
        self.silence = self.silence + dur if level < threshold * 0.7 else 0.0
        total = sum(len(b) for b in self.buf)
        if self.silence >= self.end_blocks_s or total >= self.max_samples:
            out = np.concatenate(self.buf) if self.buf else None
            self.reset()
            return out
        return None

    def reset(self):
        self.active = False
        self.buf = []
        self.pre = []
        self.silence = 0.0


def merge_results(raws) -> str:
    """Join Vosk results (JSON strings) into one, in order. While push-to-talk is held, Vosk closes an utterance
    at every pause, including the one after you finish speaking but before you let go; each must be kept or the
    command is lost."""
    import json
    texts, words = [], []
    for raw in raws:
        try:
            r = json.loads(raw or "{}")
        except ValueError:
            continue
        t = " ".join(str(r.get("text", "")).split())
        if t:
            texts.append(t)
            words += r.get("result") or []
    return json.dumps({"text": " ".join(texts), "result": words})
