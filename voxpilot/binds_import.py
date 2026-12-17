"""Import your Elite Dangerous controls so every command uses *your* keys.

Elite keeps custom controls in:
    %LOCALAPPDATA%\\Frontier Developments\\Elite Dangerous\\Options\\Bindings\\
The active preset is named in StartPreset.4.start (or StartPreset.start), and its
file is <Preset>.<version>.binds, e.g. Custom.4.2.binds. VoxPilot finds the
newest one automatically.

What an import does:
  * every Elite command in your profile gets the key (and modifiers) you bound in
    Elite, replacing VoxPilot's defaults. Keyboard and mouse binds both work.
  * commands whose Elite action has no keyboard/mouse bind are switched off and
    their old default key is removed, so a wrong key can never be pressed.
  * Elite actions VoxPilot knows that you've bound, but that aren't in your
    profile yet, are added.
  * optionally, every *other* action you've bound becomes a command too (added
    switched off, so you choose which to use).
Commands you made yourself, and multi-step commands, are left alone.
"""
from __future__ import annotations

import os
import re
import shutil
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from . import keys
from .matcher import expand
from .profiles import DATA_DIR, new_id
from .starter import TEMPLATES, make_command

_ED_KEYS = {
    "leftcontrol": "LeftCtrl", "rightcontrol": "RightCtrl", "leftshift": "LeftShift",
    "rightshift": "RightShift", "leftalt": "LeftAlt", "rightalt": "RightAlt",
    "uparrow": "Up", "downarrow": "Down", "leftarrow": "Left", "rightarrow": "Right",
    "numpadenter": "NumpadEnter", "numpadadd": "NumpadAdd", "numpadplus": "NumpadAdd",
    "numpadsubtract": "NumpadSubtract", "numpadminus": "NumpadSubtract",
    "numpadmultiply": "NumpadMultiply", "numpadmult": "NumpadMultiply", "numpaddivide": "NumpadDivide",
    "numpaddecimal": "NumpadDecimal", "numpadperiod": "NumpadDecimal",
    "return": "Enter", "enter": "Enter", "backspace": "Backspace", "space": "Space",
    "tab": "Tab", "escape": "Escape", "capslock": "CapsLock", "insert": "Insert",
    "delete": "Delete", "home": "Home", "end": "End", "pageup": "PageUp", "prior": "PageUp",
    "pagedown": "PageDown", "next": "PageDown", "minus": "Minus", "equals": "Equals",
    "leftbracket": "LeftBracket", "rightbracket": "RightBracket", "semicolon": "Semicolon",
    "apostrophe": "Apostrophe", "comma": "Comma", "period": "Period", "slash": "Slash",
    "backslash": "Backslash", "grave": "Grave", "numlock": "NumLock", "scrolllock": "ScrollLock",
}
for _d in range(10):
    _ED_KEYS[f"numpad{_d}"] = f"Numpad{_d}"
_ED_MOUSE = {"mouse1": "MouseLeft", "mouse2": "MouseRight", "mouse3": "MouseMiddle", "mouse4": "Mouse4",
             "mouse5": "Mouse5"}

# Elite actions that are held or continuous (flight axes, look, camera…): never sensible as a one-shot voice command
_SKIP = re.compile(r"Yaw|Roll|Pitch|Thrust|Throttle|Axis|Lateral|Look|Cam[A-Z_]|Camera|Zoom|Mouse|Sensitivity|"
                   r"Deadzone|Steering|Turn|Move|Strafe|Sprint|Walk|Crouch|Jump|Aim|Fire|Primary|Secondary|"
                   r"Invert|Range|Pan[A-Z]|^UI_|Free|Vanity|Increase|Decrease|Radar|Throttle|Accelerat|Brake|"
                   r"Forward|Backward|Ascend|Descend|Up$|Down$|Left$|Right$|Mode$")
_TEMPLATE_BINDS = {t[0] for t in TEMPLATES}


@dataclass
class Binding:
    key: str
    mods: list = field(default_factory=list)
    device: str = "Keyboard"     # Keyboard | Mouse | vJoy
    button: int = 0              # vJoy button number

    def action(self, hold_ms=60, times=1, gap_ms=80) -> dict:
        if self.device == "vJoy":
            return {"type": "joy", "button": self.button, "mods": list(self.mods), "hold_ms": max(hold_ms, 80),
                    "times": times, "gap_ms": gap_ms}
        return {"type": "key", "key": self.key, "mods": list(self.mods), "hold_ms": hold_ms, "times": times,
                "gap_ms": gap_ms}


@dataclass
class ParsedBinds:
    usable: dict = field(default_factory=dict)       # action -> Binding VoxPilot can press (keyboard, mouse, vJoy)
    other_device: dict = field(default_factory=dict)  # action -> device name (physical joystick / HOTAS only)
    unbound: set = field(default_factory=set)
    vjoy_device: str = ""                             # how this file names the vJoy device, if it uses one


def is_vjoy(device: str) -> bool:
    d = (device or "").strip()
    return d.lower() == "vjoy" or (len(d) == 8 and d.upper().startswith("1234"))  # name, or VID 1234 hex id


def ed_key_to_name(ed_key: str, device: str = "Keyboard") -> str | None:
    if device == "Mouse":
        return _ED_MOUSE.get((ed_key or "").replace("_", "").lower())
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


# ---- finding the file ---------------------------------------------------------
def local_appdata() -> Path:
    """%LOCALAPPDATA%: Windows', or on the Steam Deck the one in Elite's Proton prefix."""
    import sys
    if sys.platform.startswith("linux"):
        from . import linux
        return linux.local_appdata()
    return Path(os.environ.get("LOCALAPPDATA", ""))


def default_binds_dir() -> Path:
    return local_appdata() / "Frontier Developments" / "Elite Dangerous" / "Options" / "Bindings"


def find_binds_files(d: Path | None = None) -> list[Path]:
    d = d or default_binds_dir()
    if not d.is_dir():
        return []
    return sorted(d.glob("*.binds"), key=lambda p: p.stat().st_mtime, reverse=True)


def _version(path: Path, preset: str) -> tuple:
    m = re.match(rf"^{re.escape(preset)}((?:\.\d+)*)\.binds$", path.name, re.I)
    return tuple(int(x) for x in m.group(1).split(".") if x) if m else ()


def find_active_binds(d: Path | None = None) -> tuple[Path | None, str]:
    """(path to your active custom .binds file, explanation)."""
    d = d or default_binds_dir()
    if not d.is_dir():
        return None, "Elite's controls folder wasn't found on this PC."
    names: list[str] = []
    for start in ("StartPreset.4.start", "StartPreset.start"):
        f = d / start
        if f.exists():
            try:
                names = [l.strip() for l in f.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
            except OSError:
                names = []
            break
    # Odyssey's file lists 4 presets (general, ship, SRV, on foot); the ship one matters most
    ordered = list(dict.fromkeys(([names[1]] if len(names) > 1 else []) + names))
    for preset in ordered:
        cands = [p for p in d.glob("*.binds") if _version(p, preset) or p.name.lower() == f"{preset.lower()}.binds"]
        if cands:
            best = max(cands, key=lambda p: (_version(p, preset), p.stat().st_mtime))
            return best, f'Active preset "{preset}"'
    files = find_binds_files(d)
    if ordered and not files:
        return None, (f'Your controls use Elite\'s built-in preset "{ordered[0]}", which isn\'t saved as a file. '
                      "In Elite's Controls menu, change any binding and save it as a custom preset, then import again.")
    if files:
        return files[0], "Most recently changed bindings file"
    return None, "No custom bindings file was found."


# ---- reading it ---------------------------------------------------------------
def _slot(b) -> Binding | None:
    if b is None:
        return None
    dev = b.get("Device", "")
    vj = is_vjoy(dev)
    if dev not in ("Keyboard", "Mouse") and not vj:
        return None
    if vj:
        m = re.fullmatch(r"Joy_(\d+)", b.get("Key", ""))
        if not m:
            return None
        key, button = f"Joy{m.group(1)}", int(m.group(1))
    else:
        key, button = ed_key_to_name(b.get("Key", ""), dev), 0
    if not key:
        return None
    mods = []
    for m in b.findall("Modifier"):
        mdev = m.get("Device", "")
        if mdev != "Keyboard":
            return None  # a joystick-button modifier can't be pressed from the keyboard
        mk = ed_key_to_name(m.get("Key", ""))
        if not mk:
            return None
        mods.append(mk)
    return Binding(key, mods, "vJoy" if vj else dev, button)


def parse_binds_full(path: str | Path) -> ParsedBinds:
    root = ET.parse(path).getroot()
    out = ParsedBinds()
    for el in root:
        slots = [el.find("Primary"), el.find("Secondary")]
        if all(s is None for s in slots):
            continue  # a setting (sensitivity, layout…), not an action
        for sl in slots:
            if sl is not None and is_vjoy(sl.get("Device", "")) and not out.vjoy_device:
                out.vjoy_device = sl.get("Device")
        rank = {"Keyboard": 0, "Mouse": 1, "vJoy": 2}
        chosen = None
        for sl in slots:   # prefer keyboard, then mouse, then vJoy; primary over secondary
            b = _slot(sl)
            if b and (chosen is None or rank[b.device] < rank[chosen.device]):
                chosen = b
        if chosen:
            out.usable[el.tag] = chosen
            continue
        devs = [s.get("Device") for s in slots if s is not None and s.get("Device") not in (None, "", "{NoDevice}")]
        if devs:
            out.other_device[el.tag] = devs[0]
        else:
            out.unbound.add(el.tag)
    return out


def parse_binds(path: str | Path) -> dict[str, tuple[str, list[str]]]:
    """Compatibility: {action: (key, [modifiers])} for keyboard and mouse binds."""
    return {a: (b.key, list(b.mods)) for a, b in parse_binds_full(path).usable.items()}


# ---- phrases for actions VoxPilot doesn't know ---------------------------------
def phrase_for_action(action: str) -> tuple[str, str]:
    """('toggle flashlight', 'On foot') from 'HumanoidToggleFlashlightButton'."""
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", action.replace("_", " ")).lower().split()
    cat = "Ship (other)"
    if "humanoid" in words:
        cat = "On foot (other)"
    elif "buggy" in words or "srv" in words:
        cat = "SRV (other)"
    drop = {"humanoid", "button", "buggy", "input", "action", "ship", "srv"}
    words = [w for w in words if w not in drop]
    if words and words[-1] == "toggle":
        words = ["toggle"] + words[:-1]
    prefix = {"On foot (other)": "suit", "SRV (other)": "buggy"}.get(cat)
    phrase = " ".join(words) or action.lower()
    return (f"{prefix} {phrase}" if prefix else phrase), cat


# ---- importing --------------------------------------------------------------
def _label(b: Binding | None) -> str:
    if not b:
        return "none"
    if b.device == "vJoy":
        return " + ".join([keys.label(m) for m in b.mods] + [f"vJoy {b.button}"])
    return keys.combo_label(b.key, b.mods)


def _binding_of(a: dict) -> Binding:
    if a.get("type") == "joy":
        return Binding(f"Joy{a.get('button')}", a.get("mods") or [], "vJoy", int(a.get("button", 0)))
    return Binding(a.get("key", ""), a.get("mods") or [])


def import_into(profile: dict, path: str | Path, include_other: bool = False) -> dict:
    """Make the profile use the controls in this .binds file. Returns a detailed report."""
    parsed = parse_binds_full(path)
    binds = parsed.usable
    by_bind = {c.get("ed_bind"): c for c in profile["commands"] if c.get("ed_bind")}
    words = profile.setdefault("activation_words", [])
    report = {"file": str(path), "updated": [], "unchanged": [], "added": [], "switched_off": [],
              "hotas_only": [], "kept_multi": [], "other_added": [], "other_updated": [],
              "vjoy_device": parsed.vjoy_device}
    tpl_by_bind = {t[0]: t for t in TEMPLATES}

    def label_of(c):
        return expand(c["phrases"][0])[0] if c.get("phrases") and expand(c["phrases"][0]) else c.get("ed_bind", "")

    for bind, tpl in tpl_by_bind.items():
        b = binds.get(bind)
        cmd = by_bind.get(bind)
        if cmd is None:
            if b:
                newc = make_command(tpl, b.key, b.mods)
                if b.device == "vJoy":
                    newc["actions"] = [b.action()] + [a for a in newc["actions"] if a.get("type") != "key"]
                profile["commands"].append(newc)
                if tpl[2] not in words:
                    words.append(tpl[2])
                report["added"].append({"action": bind, "label": expand(tpl[3][0])[0], "new": _label(b)})
            elif bind in parsed.other_device:
                report["hotas_only"].append({"action": bind, "label": expand(tpl[3][0])[0],
                                             "device": parsed.other_device[bind]})
            continue
        presses = [a for a in cmd["actions"] if a.get("type") in ("key", "joy")]
        if len(presses) > 1:
            report["kept_multi"].append({"action": bind, "label": label_of(cmd)})
            continue
        old = _binding_of(presses[0]) if presses else None
        if b:
            if presses:
                p0 = presses[0]
                new = b.action(int(p0.get("hold_ms", 60) or 60), int(p0.get("times", 1) or 1),
                               int(p0.get("gap_ms", 80) or 80))
                cmd["actions"][cmd["actions"].index(p0)] = new
            else:
                cmd["actions"].insert(0, b.action())
            was_on = cmd.get("enabled", True)
            cmd["enabled"] = True
            entry = {"action": bind, "label": label_of(cmd), "old": _label(old), "new": _label(b)}
            changed = (old is None or _label(old) != _label(b) or not was_on)
            report["updated" if changed else "unchanged"].append(entry)
        else:
            # not on keyboard/mouse in Elite: remove VoxPilot's default key so nothing wrong is ever pressed
            already_off = not cmd.get("enabled", True) and old is None
            cmd["actions"] = [a for a in cmd["actions"] if a.get("type") not in ("key", "joy")]
            cmd["enabled"] = False
            entry = {"action": bind, "label": label_of(cmd), "old": _label(old), "changed": not already_off}
            if bind in parsed.other_device:
                entry["device"] = parsed.other_device[bind]
                report["hotas_only"].append(entry)
            else:
                report["switched_off"].append(entry)

    # keep the multi-step "four pips" command in step with the power keys
    for c in profile["commands"]:
        if c.get("ed_combo") != "four_pips_engines" or len(c["actions"]) != 3:
            continue
        a0, _, a2 = c["actions"]
        reset, engines = binds.get("ResetPowerDistribution"), binds.get("IncreaseEnginesPower")
        if reset:
            c["actions"][0] = reset.action(50, 1, 80)
        if engines:
            c["actions"][2] = engines.action(50, 2, 90)
        c["enabled"] = bool(reset and engines)

    # everything else you've bound in Elite
    existing_other = {c.get("ed_other"): c for c in profile["commands"] if c.get("ed_other")}
    taken = {p for c in profile["commands"] for raw in c.get("phrases", []) for p in expand(raw)}
    for action, b in sorted(binds.items()):
        if action in _TEMPLATE_BINDS or _SKIP.search(action):
            continue
        if action in existing_other:
            c = existing_other[action]
            presses = [a for a in c["actions"] if a.get("type") in ("key", "joy")]
            if len(presses) == 1 and _label(_binding_of(presses[0])) != _label(b):
                old = _label(_binding_of(presses[0]))
                c["actions"][c["actions"].index(presses[0])] = b.action()
                report["other_updated"].append({"action": action, "label": label_of(c), "old": old, "new": _label(b)})
            continue
        if not include_other:
            continue
        phrase, cat = phrase_for_action(action)
        if phrase in taken:
            phrase = f"{phrase} {cat.split()[0].lower()}"
        if phrase in taken:
            continue
        taken.add(phrase)
        profile["commands"].append({
            "id": new_id(), "phrases": [phrase], "category": cat, "enabled": False,
            "activation": ["computer"] if "computer" in words else [], "no_activation": False,
            "actions": [b.action()],
            "reply": {"mode": "ack", "lines": []}, "ed_other": action})
        report["other_added"].append({"action": action, "label": phrase, "new": _label(b)})
    return report


def summary(report: dict) -> str:
    parts = []
    for key, text in (("updated", "updated"), ("added", "added"), ("switched_off", "switched off (no key in Elite)"),
                      ("hotas_only", "switched off (HOTAS/joystick only)"), ("other_added", "other actions added")):
        n = len([e for e in report.get(key, []) if not isinstance(e, dict) or e.get("changed", True)])
        if n:
            parts.append(f"{n} {text}")
    return ", ".join(parts) if parts else "no changes"


# ---- giving actions vJoy buttons in your Elite controls -------------------------
ELITE_INSTALL_GUESSES = [
    r"C:\Program Files (x86)\Steam\steamapps\common\Elite Dangerous",
    r"C:\Program Files\Steam\steamapps\common\Elite Dangerous",
    r"C:\Program Files\Epic Games\EliteDangerous",
    r"C:\Program Files (x86)\Frontier\EDLaunch",
    r"C:\Program Files\Frontier\EDLaunch",
]


def vjoy_device_name(parsed: ParsedBinds | None = None, extra_dirs: list[str] | None = None) -> tuple[str, bool]:
    """How Elite names the vJoy device in binds files: (name, confirmed).

    Confirmed when the binds file already uses vJoy, or Elite's DeviceMappings.xml lists it.
    Otherwise falls back to "vJoy"; use "Teach Elite my vJoy device" to confirm."""
    if parsed and parsed.vjoy_device:
        return parsed.vjoy_device, True
    for base in (extra_dirs or []) + ELITE_INSTALL_GUESSES:
        for xml in Path(base).glob("Products/*/ControlSchemes/DeviceMappings.xml") if Path(base).is_dir() else []:
            try:
                root = ET.parse(xml).getroot()
            except (ET.ParseError, OSError):
                continue
            for el in root:
                vid = (el.findtext("VID") or "").upper()
                if vid == "1234":
                    return el.tag, True
    return "vJoy", False


def vjoy_buttons_in_use(path: str | Path, device: str) -> set[int]:
    root = ET.parse(path).getroot()
    used = set()
    for el in root:
        for sl in (el.find("Primary"), el.find("Secondary")):
            if sl is not None and sl.get("Device") == device:
                m = re.fullmatch(r"Joy_(\d+)", sl.get("Key", ""))
                if m:
                    used.add(int(m.group(1)))
    return used


def assign_vjoy_buttons(path: str | Path, actions: list[str], device: str, max_button: int = 128,
                        backup_dir: Path | None = None) -> dict:
    """Put a free vJoy button into an EMPTY slot of each action in your Elite controls file.

    Never replaces a binding you made. Backs the file up first. Returns
    {"assigned": {action: button}, "no_slot": [...], "no_button": [...], "backup": path}."""
    path = Path(path)
    backup_dir = backup_dir or (DATA_DIR / "backups" / "elite_controls")
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / f"{path.stem}.{time.strftime('%Y%m%d-%H%M%S')}{path.suffix}"
    shutil.copy2(path, backup)
    tree = ET.parse(path)
    root = tree.getroot()
    used = vjoy_buttons_in_use(path, device)
    free = (n for n in range(1, max_button + 1) if n not in used)
    result = {"assigned": {}, "no_slot": [], "no_button": [], "backup": str(backup)}
    for action in actions:
        el = root.find(action)
        if el is None:
            el = ET.SubElement(root, action)
            ET.SubElement(el, "Primary", {"Device": "{NoDevice}", "Key": ""})
            ET.SubElement(el, "Secondary", {"Device": "{NoDevice}", "Key": ""})
        slot = None
        for name in ("Secondary", "Primary"):   # prefer Secondary so your main slot stays yours
            sl = el.find(name)
            if sl is None:
                sl = ET.SubElement(el, name, {"Device": "{NoDevice}", "Key": ""})
            if sl.get("Device") in (None, "", "{NoDevice}") or not sl.get("Key"):
                slot = sl
                break
        if slot is None:
            result["no_slot"].append(action)
            continue
        button = next(free, None)
        if button is None:
            result["no_button"].append(action)
            continue
        for child in list(slot):
            slot.remove(child)
        slot.set("Device", device)
        slot.set("Key", f"Joy_{button}")
        result["assigned"][action] = button
    if result["assigned"]:
        tree.write(path, encoding="UTF-8", xml_declaration=True)
    return result


def actions_needing_buttons(profile: dict, path: str | Path) -> list[str]:
    """Elite actions VoxPilot knows that have no keyboard/mouse/vJoy bind in this file."""
    parsed = parse_binds_full(path)
    wanted = [t[0] for t in TEMPLATES]
    return [a for a in wanted if a not in parsed.usable]


def remove_vjoy_buttons(bindings_dir: Path | None = None, backup_dir: Path | None = None) -> dict:
    """Uninstalling: take out the vJoy buttons VoxPilot put into your Elite controls, and nothing else. For each
    controls file VoxPilot changed (it backed each one up first), a vJoy button is removed only where that slot
    was empty in the oldest backup, i.e. before VoxPilot's first change. Returns {file name: buttons removed}."""
    bindings_dir = Path(bindings_dir or default_binds_dir())
    backup_dir = Path(backup_dir or (DATA_DIR / "backups" / "elite_controls"))
    oldest: dict = {}
    for b in sorted(backup_dir.glob("*.binds")) if backup_dir.is_dir() else []:
        m = re.fullmatch(r"(.+)\.\d{8}-\d{6}\.binds", b.name)
        if m:
            oldest.setdefault(m.group(1), b)           # sorted by name = by time: the first is the oldest
    out = {}

    def empty(slot) -> bool:
        return slot is None or slot.get("Device") in (None, "", "{NoDevice}") or not slot.get("Key")
    for stem, before_path in oldest.items():
        cur = bindings_dir / f"{stem}.binds"
        try:
            tree, before = ET.parse(cur), ET.parse(before_path).getroot()
        except (OSError, ET.ParseError):
            continue
        root = tree.getroot()
        names = {"vJoy", vjoy_device_name(parse_binds_full(cur))[0], vjoy_device_name(parse_binds_full(before_path))[0]}
        n = 0
        for el in root:
            for slot_name in ("Primary", "Secondary"):
                sl = el.find(slot_name)
                if sl is None or not re.fullmatch(r"Joy_\d+", sl.get("Key", "")):
                    continue
                if sl.get("Device") not in names and "vjoy" not in (sl.get("Device") or "").lower():
                    continue
                old = before.find(el.tag)
                if empty(old.find(slot_name) if old is not None else None):
                    for child in list(sl):
                        sl.remove(child)
                    sl.set("Device", "{NoDevice}")
                    sl.set("Key", "")
                    n += 1
        if n:
            tree.write(cur, encoding="UTF-8", xml_declaration=True)
            out[cur.name] = n
    return out


def elite_running() -> bool:
    import subprocess
    import sys
    if sys.platform.startswith("linux"):
        from . import linux
        return linux.elite_running()
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EliteDangerous64.exe", "/NH"], capture_output=True,
                             text=True, timeout=5, creationflags=0x08000000).stdout
        return "EliteDangerous64.exe" in out
    except Exception:
        return False
