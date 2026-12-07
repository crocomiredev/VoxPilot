"""Import keyboard bindings from an Elite Dangerous .binds file.

Elite keeps them in:
    %LOCALAPPDATA%\\Frontier Developments\\Elite Dangerous\\Options\\Bindings\\*.binds
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from pathlib import Path

from . import keys
from .starter import TEMPLATES, make_command

_ED_KEYS = {
    "leftcontrol": "LeftCtrl", "rightcontrol": "RightCtrl", "leftshift": "LeftShift",
    "rightshift": "RightShift", "leftalt": "LeftAlt", "rightalt": "RightAlt",
    "uparrow": "Up", "downarrow": "Down", "leftarrow": "Left", "rightarrow": "Right",
    "numpadenter": "NumpadEnter", "numpadadd": "NumpadAdd", "numpadplus": "NumpadAdd",
    "numpadsubtract": "NumpadSubtract", "numpadminus": "NumpadSubtract",
    "numpadmultiply": "NumpadMultiply", "numpaddivide": "NumpadDivide",
    "numpaddecimal": "NumpadDecimal", "numpadperiod": "NumpadDecimal",
    "return": "Enter", "enter": "Enter", "backspace": "Backspace", "space": "Space",
    "tab": "Tab", "escape": "Escape", "capslock": "CapsLock", "insert": "Insert",
    "delete": "Delete", "home": "Home", "end": "End", "pageup": "PageUp",
    "pagedown": "PageDown", "minus": "Minus", "equals": "Equals",
    "leftbracket": "LeftBracket", "rightbracket": "RightBracket", "semicolon": "Semicolon",
    "apostrophe": "Apostrophe", "comma": "Comma", "period": "Period", "slash": "Slash",
    "backslash": "Backslash", "grave": "Grave", "numlock": "NumLock", "scrolllock": "ScrollLock",
}
for _d in range(10):
    _ED_KEYS[f"numpad{_d}"] = f"Numpad{_d}"


def ed_key_to_name(ed_key: str) -> str | None:
    if not ed_key or not ed_key.startswith("Key_"):
        return None
    raw = ed_key[4:]
    norm = raw.replace("_", "").lower()
    if norm in _ED_KEYS:
        return _ED_KEYS[norm]
    if len(raw) == 1 and raw.isalnum():
        return raw.upper()
    if norm.startswith("f") and norm[1:].isdigit():
        return f"F{norm[1:]}" if f"F{norm[1:]}" in keys.SCAN else None
    return None


def default_binds_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Frontier Developments" / "Elite Dangerous" / "Options" / "Bindings"


def find_binds_files() -> list[Path]:
    d = default_binds_dir()
    if not d.is_dir():
        return []
    return sorted(d.glob("*.binds"), key=lambda p: p.stat().st_mtime, reverse=True)


def parse_binds(path: str | Path) -> dict[str, tuple[str, list[str]]]:
    """Return {bind name: (key, [modifiers])} for keyboard bindings only."""
    root = ET.parse(path).getroot()
    out = {}
    for el in root:
        for slot in ("Primary", "Secondary"):
            b = el.find(slot)
            if b is None or b.get("Device") != "Keyboard":
                continue
            key = ed_key_to_name(b.get("Key", ""))
            if not key:
                continue
            mods = []
            ok = True
            for m in b.findall("Modifier"):
                if m.get("Device") != "Keyboard":
                    ok = False
                    break
                mk = ed_key_to_name(m.get("Key", ""))
                if mk:
                    mods.append(mk)
            if ok:
                out[el.tag] = (key, mods)
                break
    return out


def import_into(profile: dict, path: str | Path) -> dict:
    """Update the profile from a .binds file. Commands you've made yourself are left alone.

    Returns a report: {"updated": [...], "added": [...], "unbound": [...]}.
    """
    binds = parse_binds(path)
    by_bind = {c.get("ed_bind"): c for c in profile["commands"] if c.get("ed_bind")}
    words = profile.setdefault("activation_words", [])
    report = {"updated": [], "added": [], "unbound": []}
    for tpl in TEMPLATES:
        bind = tpl[0]
        if bind not in binds:
            report["unbound"].append(bind)
            if bind in by_bind:  # binding was removed in-game: disable rather than delete
                by_bind[bind]["enabled"] = False
            continue
        key, mods = binds[bind]
        if bind in by_bind:
            cmd = by_bind[bind]
            key_actions = [a for a in cmd["actions"] if a.get("type") == "key"]
            if len(key_actions) == 1:
                key_actions[0]["key"] = key
                key_actions[0]["mods"] = mods
            elif not key_actions:
                cmd["actions"].insert(0, {"type": "key", "key": key, "mods": mods,
                                          "hold_ms": 60, "times": 1, "gap_ms": 80})
            cmd["enabled"] = True
            report["updated"].append(bind)
        else:
            profile["commands"].append(make_command(tpl, key, mods))
            if tpl[2] not in words:
                words.append(tpl[2])
            report["added"].append(bind)
    # keep the hand-made multi-step power command in sync with the pip keys
    pip = {b: binds.get(b) for b in ("ResetPowerDistribution", "IncreaseEnginesPower")}
    for c in profile["commands"]:
        if c.get("ed_combo") != "four_pips_engines" or len(c["actions"]) != 3:
            continue
        a0, _, a2 = c["actions"]
        if pip["ResetPowerDistribution"]:
            a0["key"], a0["mods"] = pip["ResetPowerDistribution"]
        if pip["IncreaseEnginesPower"]:
            a2["key"], a2["mods"] = pip["IncreaseEnginesPower"]
    return report
