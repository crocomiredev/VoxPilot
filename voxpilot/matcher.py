"""Phrase expansion, grammar building and activation-word logic.

Pure Python with no audio or GUI dependencies, so it can be unit-tested.

Phrase syntax (one phrase per line in the editor):
    [deploy|lower] landing gear      -> "deploy landing gear", "lower landing gear"
    [deploy|] landing gear           -> "deploy landing gear", "landing gear"
    four pips to engines             -> digits are also accepted: "4 pips to engines"
VoiceAttack-style ';' separators inside brackets work too: [deploy;lower].
"""
from __future__ import annotations

import itertools
import re
import time
from dataclasses import dataclass, field

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
         "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
         "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
MAX_EXPANSIONS = 64


def number_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _TENS[t] + ("" if o == 0 else " " + _ONES[o])
    if n < 1000:
        h, r = divmod(n, 100)
        return _ONES[h] + " hundred" + ("" if r == 0 else " " + number_words(r))
    return " ".join(_ONES[int(d)] for d in str(n))


def normalize(text: str) -> str:
    text = text.lower().replace("-", " ")
    text = re.sub(r"\d+", lambda m: " " + number_words(int(m.group())) + " ", text)
    text = re.sub(r"[^a-z' ]+", " ", text)
    return " ".join(text.split())


def expand(phrase: str) -> list[str]:
    """Expand [a|b|] alternatives into every concrete phrase."""
    parts = re.split(r"(\[[^\]]*\])", phrase)
    options = []
    for p in parts:
        if p.startswith("[") and p.endswith("]"):
            options.append(re.split(r"[|;]", p[1:-1]))
        else:
            options.append([p])
    out = []
    for combo in itertools.product(*options):
        n = normalize(" ".join(combo))
        if n and n not in out:
            out.append(n)
        if len(out) >= MAX_EXPANSIONS:
            break
    return out


@dataclass
class Result:
    kind: str                 # command | wake | sleep | asleep | unknown | low_confidence | wrong_word
    text: str = ""
    command: dict | None = None
    wake_word: str | None = None
    detail: str = ""


@dataclass
class Matcher:
    """Turns recognised text into commands, applying the activation-word rules.

    Listening modes:
      always     - every command works without an activation word
      activation - commands need an activation word (said before the command,
                   or alone to open a short listening window)
      ptt        - push-to-talk; no activation word needed

    Each command's "activation" list says which activation words unlock it
    (empty list = any of the profile's activation words). Commands with
    "no_activation": true always work, even when asleep.
    """
    commands: list = field(default_factory=list)
    activation_words: list = field(default_factory=list)  # [str]
    mode: str = "activation"
    window_seconds: float = 6.0
    continuous: bool = False         # False: the window closes once a command fires; True: it re-opens
    sleep_phrase: str = "that's all"  # comma-separated list allowed
    min_confidence: float = 0.55

    def __post_init__(self):
        self.awake_word: str | None = None
        self.awake_until: float = 0.0
        self.explicit = False        # window opened by saying the activation word on its own
        self.woke_at = 0.0
        self.commands_since_wake = 0
        self.prompted = False
        self.rebuild()

    # ---- building -------------------------------------------------------
    def rebuild(self):
        self.words = []
        for w in self.activation_words:
            n = normalize(w)
            if n and n not in self.words:
                self.words.append(n)
        self.phrase_map: dict[str, dict] = {}
        self.duplicates: list[str] = []
        for cmd in self.commands:
            if not cmd.get("enabled", True):
                continue
            for raw in cmd.get("phrases", []):
                for p in expand(raw):
                    if p in self.phrase_map and self.phrase_map[p] is not cmd:
                        self.duplicates.append(p)
                        continue
                    self.phrase_map[p] = cmd
        # several stop phrases may be given, separated by commas
        self.sleep_norms: list[str] = []
        for part in (self.sleep_phrase or "").split(","):
            for p in expand(part):
                if p and p not in self.sleep_norms and p not in self.words:
                    self.sleep_norms.append(p)

    def needs_activation(self) -> bool:
        # activation mode with no words defined falls back to always-listening
        return self.mode == "activation" and bool(self.words)

    def allowed_words(self, cmd: dict) -> list[str]:
        chosen = [normalize(w) for w in cmd.get("activation", []) if normalize(w)]
        chosen = [w for w in chosen if w in self.words]
        return chosen or list(self.words)

    def grammar(self) -> list[str]:
        """Every phrase the recogniser is allowed to hear, plus [unk] for anything else."""
        g = list(self.phrase_map.keys())
        if self.needs_activation():
            for w in self.words:
                g.append(w)
            for p, cmd in self.phrase_map.items():
                for w in self.allowed_words(cmd):
                    g.append(f"{w} {p}")
            g.extend(self.sleep_norms)
        seen, out = set(), []
        for x in g:
            if x not in seen:
                seen.add(x)
                out.append(x)
        out.append("[unk]")
        return out

    def vocabulary(self) -> set[str]:
        return {w for p in self.grammar() if p != "[unk]" for w in p.split()}

    # ---- state ----------------------------------------------------------
    def is_awake(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        return self.awake_word is not None and now < self.awake_until

    def seconds_left(self, now: float | None = None) -> float:
        now = time.monotonic() if now is None else now
        return max(0.0, self.awake_until - now) if self.awake_word else 0.0

    def sleep(self):
        self.awake_word = None
        self.awake_until = 0.0
        self.explicit = False

    def _wake(self, word: str, now: float, explicit: bool = False):
        if explicit or not self.is_awake(now):
            self.explicit = explicit
            self.woke_at = now
            self.commands_since_wake = 0
            self.prompted = False
        self.awake_word = word
        self.awake_until = now + self.window_seconds

    def tick(self, now: float | None = None, prompt_after: float = 0.0) -> tuple[str, str] | None:
        """Call often. Returns ("prompt", word) when you've paused after an activation word,
        ("timeout", word) when a window you opened with the word alone runs out, else None."""
        now = time.monotonic() if now is None else now
        if self.awake_word is None:
            return None
        word = self.awake_word
        if now >= self.awake_until:
            explicit = self.explicit
            self.sleep()
            return ("timeout", word) if explicit else None
        if (self.explicit and prompt_after > 0 and not self.prompted and self.commands_since_wake == 0
                and now - self.woke_at >= prompt_after):
            self.prompted = True
            self.awake_until = max(self.awake_until, now + self.window_seconds)  # give time to answer
            return ("prompt", word)
        return None

    # ---- matching -------------------------------------------------------
    def handle(self, text: str, confidence: float = 1.0, now: float | None = None) -> Result:
        now = time.monotonic() if now is None else now
        t = normalize(text.replace("[unk]", " "))
        if not t:
            return Result("unknown", text="")
        if confidence < self.min_confidence:
            return Result("low_confidence", text=t, detail=f"{confidence:.0%}")

        if not self.needs_activation():
            cmd = self.phrase_map.get(t)
            if cmd is None:
                # tolerate an activation word said out of habit
                for w in self.words:
                    if t.startswith(w + " ") and t[len(w) + 1:] in self.phrase_map:
                        cmd = self.phrase_map[t[len(w) + 1:]]
                        break
            return Result("command", text=t, command=cmd) if cmd else Result("unknown", text=t)

        if not self.is_awake(now) and self.awake_word is not None:
            self.sleep()

        # sleep phrase
        if t in self.sleep_norms:
            was, word = self.is_awake(now), self.awake_word
            self.sleep()
            return Result("sleep", text=t, wake_word=word) if was else Result("asleep", text=t)

        # activation word alone -> open listening window
        if t in self.words:
            self._wake(t, now, explicit=True)
            return Result("wake", text=t, wake_word=t)

        # activation word + command in one breath (longest word first)
        for w in sorted(self.words, key=len, reverse=True):
            if t.startswith(w + " "):
                rest = t[len(w) + 1:]
                cmd = self.phrase_map.get(rest)
                if cmd is None:
                    continue
                if cmd.get("no_activation") or w in self.allowed_words(cmd):
                    self.commands_since_wake += 1
                    if self.continuous:
                        self._wake(w, now)
                    else:
                        self.sleep()  # the crew member stops listening once the command fires
                    return Result("command", text=t, command=cmd, wake_word=w)
                return Result("wrong_word", text=t, command=cmd, wake_word=w,
                              detail="needs: " + ", ".join(self.allowed_words(cmd)))

        cmd = self.phrase_map.get(t)
        if cmd is None:
            return Result("unknown", text=t)
        if cmd.get("no_activation"):
            return Result("command", text=t, command=cmd)
        if self.is_awake(now):
            if self.awake_word in self.allowed_words(cmd):
                word = self.awake_word
                self.commands_since_wake += 1
                if self.continuous:
                    self._wake(word, now)
                else:
                    self.sleep()  # the crew member stops listening once the command fires
                return Result("command", text=t, command=cmd, wake_word=word)
            return Result("wrong_word", text=t, command=cmd, wake_word=self.awake_word,
                          detail="needs: " + ", ".join(self.allowed_words(cmd)))
        return Result("asleep", text=t, command=cmd)
