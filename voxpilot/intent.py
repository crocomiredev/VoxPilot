"""Work out which command you meant from what you actually said.

Used by the Smart and Whisper engines (and the "Try a phrase" box). Instead of
forcing every utterance onto the nearest phrase, it:

  * splits off the activation word (allowing for mis-hearings like "navigate her")
  * ignores filler words ("the", "please", "uh") and plural endings
  * weights words by how distinctive they are: "left" or "galaxy" count for far
    more than "open" or "panel", which appear in many commands
  * tolerates small mis-hearings of single words ("heatsink" vs "heat sink")
  * refuses to guess when two different commands are about equally likely

"navigator open the left panel" → "navigator left panel" (the Nav panel), not
"navigator open galaxy map".

PRIVACY: only command phrases ever leave this module; whatever was transcribed
is discarded by the caller.
"""
from __future__ import annotations

import difflib
import math
import re
from dataclasses import dataclass

from .matcher import normalize

FILLERS = {"the", "a", "an", "please", "uh", "um", "er", "ah", "hmm", "okay", "ok", "hey", "could",
           "can", "would", "will", "kindly", "now", "just", "my", "our", "that", "this", "us", "i",
           "want", "need", "let's", "lets", "do", "it", "for", "some"}
# common words that carry little meaning on their own (weighted like the most common command word)
GENERIC = {"me", "on", "off", "to", "up", "down", "in", "out", "of", "at", "all", "you", "your", "is",
           "are", "be", "get", "give", "put", "make", "turn", "set", "with", "from", "into", "what", "how"}
JOINS = [("heat sinks", "heatsink"), ("heat sink", "heatsink"), ("hard points", "hardpoint"),
         ("hard point", "hardpoint"), ("f s d", "fsd"), ("frame shift drive", "fsd"), ("e c m", "ecm"),
         ("f s s", "fss"), ("full spectrum scanner", "fss"), ("land gear", "landing gear"),
         ("night vision", "nightvision"), ("silent running", "silentrunning"), ("super cruise", "supercruise"),
         ("nav", "navigation"), ("comms", "comm"), ("communications", "comm"), ("communication", "comm")]


def tokens(text: str) -> list[str]:
    t = " " + normalize(text) + " "
    for a, b in JOINS:
        t = t.replace(f" {a} ", f" {b} ")
    out = []
    for w in t.split():
        if w in FILLERS:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]           # crude plural folding: lights -> light, panels -> panel
        out.append(w)
    return out


def _sim(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if min(len(a), len(b)) < 3:
        return 0.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    return r if r >= 0.8 else 0.0


@dataclass
class Match:
    phrase: str | None          # full phrase to hand to the matcher ("navigator left panel"), or None
    score: float
    candidates: list            # [(phrase, score)] best first, for "did you mean…"
    unclear: bool = False
    disabled: str | None = None  # matched a command that is switched off (e.g. no key bound)
    addressed: bool = False      # an activation word was heard


class IntentMatcher:
    def __init__(self, phrases: list[str], activation_words: list[str] = (), groups: dict | None = None,
                 disabled: list[str] = ()):
        """phrases: bare command phrases (and stop phrases). groups: phrase -> command id, so
        alternative phrasings of one command never count as ambiguous. disabled: phrases of commands
        that are switched off; they're recognised only to explain why nothing happened."""
        self.words = sorted({normalize(w) for w in activation_words if normalize(w)}, key=len, reverse=True)
        self.groups = groups or {}
        enabled = [p for p in dict.fromkeys(phrases) if p and p != "[unk]"]
        self.disabled = {p for p in dict.fromkeys(disabled) if p and p not in enabled}
        self.phrases = enabled + sorted(self.disabled)
        self.toks = {p: tokens(p) for p in self.phrases}
        df: dict[str, int] = {}
        for p in self.phrases:
            for t in set(self.toks[p]):
                df[t] = df.get(t, 0) + 1
        n = max(len(self.phrases), 1)
        self.idf = {t: math.log(1 + n / c) for t, c in df.items()}
        low = min(self.idf.values()) if self.idf else 1.0
        for t in GENERIC & set(self.idf):
            self.idf[t] = low
        self.unknown_w = 0.35 * low
        self.vocab = set(self.idf)

    @classmethod
    def from_grammar(cls, grammar: list[str], activation_words, groups=None, disabled=()):
        words = {normalize(w) for w in activation_words}
        bare = []
        for p in grammar:
            if p == "[unk]" or p in words:
                continue
            w = next((w for w in words if p.startswith(w + " ")), None)
            bare.append(p[len(w) + 1:] if w else p)   # "navigator left panel" -> "left panel"
        return cls(bare, list(words), groups, disabled)

    def _w(self, t: str) -> float:
        return self.idf.get(t, self.unknown_w)

    def split_word(self, text: str) -> tuple[str | None, str]:
        """Separate a leading activation word (fuzzy) from the rest of the utterance."""
        raw = normalize(text).split()
        if not raw:
            return None, ""
        for w in self.words:
            n = len(w.split())
            for take in (n, n + 1):            # allow "navigate her" for "navigator"
                if len(raw) < take:
                    continue
                head = "".join(raw[:take])
                if head == w.replace(" ", "") or difflib.SequenceMatcher(None, head, w.replace(" ", "")).ratio() >= 0.8:
                    return w, " ".join(raw[take:])
        return None, " ".join(raw)

    def _score(self, said: list[str], p: str) -> float:
        pt = self.toks[p]
        if not pt or not said:
            return 0.0
        # recall: how much of the command's (weighted) meaning was said
        got = sum(self._w(t) * max((_sim(t, s) for s in said), default=0) for t in pt)
        recall = got / sum(self._w(t) for t in pt)
        # precision: how much of what was said belongs to this command
        has = sum(self._w(s) * max((_sim(s, t) for t in pt), default=0) for s in said)
        precision = has / sum(self._w(s) for s in said)
        if recall == 0:
            return 0.0
        content = [t for t in pt if t not in GENERIC]
        content_hit = any(max((_sim(t, x) for x in said), default=0) for t in content)
        b2 = 1.5 ** 2  # recall matters more than extra words
        f = (1 + b2) * precision * recall / (b2 * precision + recall)
        # small bonus when the shared words come in the same order
        common = [t for t in said if t in pt]
        if len(common) > 1 and common == [t for t in pt if t in common]:
            f = min(1.0, f + 0.02)
        if content and not content_hit:
            f *= 0.5  # only generic words like "me" or "on" matched: not real evidence
        return f

    def match(self, text: str, accept: float = 0.62, margin: float = 0.1) -> Match:
        from .vocab import elite_fix
        text = elite_fix(text)           # common mis-hearings of Elite words
        word, rest = self.split_word(text)
        said = tokens(rest)
        addressed = word is not None
        if word and not said:
            return Match(word, 1.0, [(word, 1.0)], addressed=True)
        if not said:
            return Match(None, 0.0, [])
        joined = " ".join(said)
        exact = [p for p in self.phrases if " ".join(self.toks[p]) == joined]
        if exact:
            best = exact[0]
            if best in self.disabled:
                return Match(None, 1.0, [(best, 1.0)], disabled=best, addressed=addressed)
            return Match(f"{word} {best}" if word else best, 1.0, [(best, 1.0)], addressed=addressed)
        scored = sorted(((self._score(said, p), p) for p in self.phrases), reverse=True)
        scored = [(p, round(s, 3)) for s, p in scored if s > 0][:5]
        if not scored:
            return Match(None, 0.0, [], addressed=addressed)
        best, s1 = scored[0]
        rival = next(((p, s) for p, s in scored[1:]
                      if self.groups.get(p, p) != self.groups.get(best, best)), (None, 0.0))
        clear_winner = s1 - rival[1] >= margin or (s1 >= 0.85 and s1 - rival[1] >= 0.04)
        full = lambda p: f"{word} {p}" if word else p
        if s1 >= accept and clear_winner:
            if best in self.disabled:
                return Match(None, s1, [(best, s1)], disabled=best, addressed=addressed)
            return Match(full(best), s1, [(full(p), s) for p, s in scored], addressed=addressed)
        unclear = s1 >= 0.45 and (addressed or s1 >= 0.55)  # don't nag about unaddressed chatter
        cands = [(full(best), s1)] + ([(full(rival[0]), rival[1])] if rival[0] else [])
        return Match(None, s1, cands, unclear=unclear, addressed=addressed)

    def supports(self, phrase: str, text: str) -> float:
        """How well a free transcript backs up a phrase from the strict grammar recogniser (0–1)."""
        _, rest = self.split_word(phrase)
        _, said = self.split_word(text)
        return self._score(tokens(said), rest) if rest in self.toks else 0.0
