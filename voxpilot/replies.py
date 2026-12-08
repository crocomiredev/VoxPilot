"""Spoken replies: which line to say after a command, and in which role's voice.

Each activation word is a *role* with its own voice and personality:
    profile["roles"]["tactical"] = {"voice_id": "...", "voice_name": "Jerry B.",
                                    "acks": ["Yes, sir!", "Copy that!"],
                                    "wake": ["Tactical, standing by."],       # said when woken
                                    "prompt": ["Sir? Orders?"],               # you paused after the word
                                    "timeout": ["Standing down."]}            # listening window ran out

Each command has a reply setting:
    {"mode": "ack"}                       random acknowledgement from the role
    {"mode": "custom", "lines": [...]}    your own lines (random pick)
    {"mode": "none"}                      silent

Custom lines can depend on the words you said:
    deploy|lower => Deploying landing gear, sir.
    retract|raise => Retracting landing gear, sir.
    Landing gear, sir.                    (used when no rule matches)
"""
from __future__ import annotations

import random

from .matcher import normalize

GENERIC_ACKS = ["Yes, sir.", "On it, sir.", "Right away, sir.", "Done, sir."]
GENERIC_WAKE = ["Yes, Commander?"]
GENERIC_PROMPT = ["Sir?", "Awaiting your instructions, sir."]
GENERIC_TIMEOUT = ["Standing by."]
ROLE_LINE_KINDS = {  # key: (label, generic default)
    "acks": ("Acknowledgements", GENERIC_ACKS),
    "wake": ("When woken", GENERIC_WAKE),
    "prompt": ("If you pause after the word", GENERIC_PROMPT),
    "timeout": ("When the listening window ends", GENERIC_TIMEOUT),
}


def new_role(word: str) -> dict:
    return {"voice_id": "", "voice_name": "", "acks": list(GENERIC_ACKS), "wake": list(GENERIC_WAKE),
            "prompt": list(GENERIC_PROMPT), "timeout": list(GENERIC_TIMEOUT)}


def fix_role(role: dict) -> dict:
    role.setdefault("voice_id", "")
    role.setdefault("voice_name", "")
    role.setdefault("tts_voice", "")          # free voice (Windows / eSpeak NG)
    role.setdefault("free_voice_all", False)  # use it for every line instead of ElevenLabs
    for k, (_, default) in ROLE_LINE_KINDS.items():
        role.setdefault(k, list(default))
    return role


def parse_lines(lines: list[str]) -> list[tuple[list[str] | None, str]]:
    """[(keywords or None, text)]."""
    out = []
    for raw in lines or []:
        raw = raw.strip()
        if not raw:
            continue
        if "=>" in raw:
            keys, text = raw.split("=>", 1)
            kws = [normalize(k) for k in keys.split("|") if normalize(k)]
            text = text.strip()
            if text:
                out.append((kws or None, text))
        else:
            out.append((None, raw))
    return out


def reply_texts(cmd: dict) -> list[str]:
    """Every line this command could say with its own (custom) lines."""
    r = cmd.get("reply") or {}
    if r.get("mode") != "custom":
        return []
    return [t for _, t in parse_lines(r.get("lines", []))]


class ReplyPicker:
    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self._last: dict[str, str] = {}

    def _choose(self, key: str, options: list[str]) -> str | None:
        options = [o for o in options if o.strip()]
        if not options:
            return None
        if len(options) > 1 and self._last.get(key) in options:
            options = [o for o in options if o != self._last[key]]  # don't repeat back-to-back
        pick = self.rng.choice(options)
        self._last[key] = pick
        return pick

    def for_command(self, cmd: dict, heard: str, role: dict | None) -> str | None:
        r = cmd.get("reply") or {"mode": "ack"}
        mode = r.get("mode", "ack")
        acks = (role or {}).get("acks") or GENERIC_ACKS
        if mode == "none":
            return None
        if mode == "custom":
            parsed = parse_lines(r.get("lines", []))
            h = f" {normalize(heard)} "
            ruled = [t for kws, t in parsed if kws and any(f" {k} " in h for k in kws)]
            if ruled:
                return self._choose(cmd.get("id", "") + "/rule", ruled)
            plain = [t for kws, t in parsed if not kws]
            if plain:
                return self._choose(cmd.get("id", ""), plain)
        return self._choose("ack/" + str(id(role)), acks)

    def for_role(self, role: dict | None, kind: str) -> str | None:
        """kind: wake | prompt | timeout | acks"""
        default = ROLE_LINE_KINDS.get(kind, ("", GENERIC_ACKS))[1]
        lines = (role or {}).get(kind)
        if lines is None:
            lines = default
        return self._choose(f"{kind}/{id(role)}", lines)  # an emptied list means: say nothing


def role_for(profile: dict, cmd: dict | None, wake_word: str | None) -> tuple[str | None, dict | None]:
    """Which role answers: the activation word used, else the command's first word."""
    roles = profile.get("roles", {})
    norm = {normalize(k): k for k in roles}
    for w in ([wake_word] if wake_word else []) + list((cmd or {}).get("activation", [])):
        k = norm.get(normalize(w or ""))
        if k:
            return k, roles[k]
    for w in profile.get("activation_words", []):
        k = norm.get(normalize(w))
        if k:
            return k, roles[k]
    return None, None
