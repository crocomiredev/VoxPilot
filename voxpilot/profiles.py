"""Profiles (command sets) and app settings, stored as JSON next to the app.

Only configuration is stored here. No audio and no transcripts are ever written.
"""
from __future__ import annotations

import copy
import json
import os
import re
import uuid
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = APP_DIR / "data"
PROFILE_DIR = DATA_DIR / "profiles"
SETTINGS_FILE = DATA_DIR / "settings.json"
MODELS_DIR = APP_DIR / "models"
# what to run to (re)install VoxPilot's parts: setup.bat on Windows, the Steam Deck installer on Linux
SETUP = "steamdeck/install.sh" if sys.platform.startswith("linux") else "setup.bat"

DEFAULT_SETTINGS = {
    "mode": "activation",          # always | activation | ptt
    "window_seconds": 6.0,
    "continuous": False,           # keep listening after a command (False: stop once it fires)
    "sleep_phrase": "that's all, dismissed, stand down",  # comma-separated
    "ack": "voice",                # beep | voice | none  (said when woken)
    "prompt_after": 3.0,           # seconds of silence after the word before "Sir?" (0 = off)
    "say_timeout": True,           # say a line when the listening window ends
    "replies": True,               # spoken replies after commands
    "speak_unprompted": True,      # also speak for actions that aren't voice commands (clicks, game events)
    "voice_lines": {},             # your edits to VoxPilot's own lines (Settings > Voice lines; voicelines.py)
    "elevenlabs_key": "",          # encrypted (DPAPI)
    "el_model": "eleven_multilingual_v2",
    "el_auto": True,               # make missing voice clips on first use
    "wake_ack_delay": 0.9,         # seconds after an activation word before the crew says "listening" (0 = at once)
    "ignore_while_speaking": True, # ignore the mic while the crew talks (stops speakers feeding back)
    "show_words": True,            # show the words you say in the listener (screen only, never saved)
    "finder_voice": True,          # "navigator, find the nearest ..." station searches by voice
    "finder_speak": True,          # crew reads out the nearest result
    "finder_open": True,           # open the Station finder window with the results
    "finder_role": "navigator",
    "riches": {},                  # road to riches planner choices (radius, min value, mapping, loop ...)
    "riches_announce": True,       # navigator tells you about each stop when you arrive    # who answers searches when you didn't say an activation word
    "hud_auto_apply": True,        # apply your ship's HUD theme when you switch ships
    "match_hud": True,             # VoxPilot's own colors follow your ship's HUD color
    "hub_apps": [],                # your own apps/links on the hub: {"name", "target", "args"}
    "hub_geometry": "",
    "settings_version": 5,
    "engine": "smart",             # smart | vosk | windows | whisper
    "whisper_model": "base.en",
    "whisper_device": "auto",      # auto | cpu | cuda
    "windows_dictation": False,    # Windows engine: free dictation for everything (less accurate; off)
    "check_updates": True,         # check GitHub for a new version on startup
    "skip_version": "",
    "crew_open": False,            # reopen the crew board on start
    "crew_topmost": True,
    "crew_alpha": 0.94,
    "crew_geom": "",
    "vjoy_device": 1,              # vJoy device number used for virtual joystick buttons
    "binds_sync": True,            # re-import Elite controls automatically when they change
    "binds_path": "",
    "binds_mtime": 0,
    "binds_include_other": False,
    "ack_text": "Yes?",
    "ptt_key": "Mouse4",
    "exobio_radius": None,         # exobiology search radius in ly (None = any distance)
    "eddn": True,                  # send exploration/station data from the journal to EDDN (community sites)
    "min_confidence": 0.55,
    "device": None,                # microphone index, None = system default
    "model_path": "",              # empty = first model found in ./models
    "last_profile": "",
    "start_listening_on_launch": False,
    "voice_rate": 190,
}


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def new_command(phrase: str = "new command", category: str = "General") -> dict:
    return {"id": new_id(), "phrases": [phrase], "category": category, "enabled": True,
            "activation": [], "no_activation": False, "actions": [], "reply": {"mode": "ack", "lines": []}}


def new_profile(name: str) -> dict:
    from .replies import new_role
    from .starter import PROFILE_VERSION
    return {"name": name, "version": PROFILE_VERSION, "activation_words": ["computer"],
            "roles": {"computer": new_role("computer")}, "target_window": "", "commands": []}


def _slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9 _-]+", "", name).strip().replace(" ", "_")
    return s or "profile"


def _atomic_write(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def fix_profile(p: dict) -> dict:
    """Fill in missing fields so older or hand-edited files still load."""
    p.setdefault("name", "Profile")
    p.setdefault("version", 1)
    p.setdefault("activation_words", ["computer"])
    p.setdefault("target_window", "")
    p.setdefault("commands", [])
    p.setdefault("roles", {})
    for c in p["commands"]:
        c.setdefault("id", new_id())
        c.setdefault("phrases", [])
        c.setdefault("category", "General")
        c.setdefault("enabled", True)
        c.setdefault("activation", [])
        c.setdefault("no_activation", False)
        c.setdefault("actions", [])
        c.setdefault("reply", {"mode": "ack", "lines": []})
    return p


class Store:
    def __init__(self, profile_dir: Path = PROFILE_DIR, settings_file: Path = SETTINGS_FILE):
        self.profile_dir = Path(profile_dir)
        self.settings_file = Path(settings_file)
        self.profile_dir.mkdir(parents=True, exist_ok=True)

    # settings
    def load_settings(self) -> dict:
        s = copy.deepcopy(DEFAULT_SETTINGS)
        try:
            saved = json.loads(self.settings_file.read_text(encoding="utf-8"))
            if saved.get("settings_version", 1) < 2:  # upgrade: spoken wake replies + more stop phrases
                saved["settings_version"] = 2
                if saved.get("ack") == "beep":
                    saved["ack"] = "voice"
                if saved.get("sleep_phrase") == "that's all":
                    saved["sleep_phrase"] = DEFAULT_SETTINGS["sleep_phrase"]
            if saved.get("settings_version", 1) < 3:  # 1.2.0: the Smart engine replaces strict Vosk as default
                saved["settings_version"] = 3
                if saved.get("engine", "vosk") == "vosk":
                    saved["engine"] = "smart"
            if saved.get("settings_version", 1) < 4:  # 1.2.0: crew stop listening once a command fires
                saved["settings_version"] = 4
                saved["continuous"] = False
            if saved.get("settings_version", 1) < 5:  # 1.5.4: free dictation hurt Windows Speech accuracy
                saved["settings_version"] = 5
                saved["windows_dictation"] = False
            # 1.35.0: VoxPilot no longer plots courses itself (it opens the galaxy map), so the custom plot steps
            # and the old plotting voice lines go
            for k in ("finder_plot_steps", "finder_insystem_steps"):
                saved.pop(k, None)
            vl = saved.get("voice_lines")
            if isinstance(vl, dict):
                for k in [k for k in vl if str(k).startswith("course.") or k == "search.nearest_plot"]:
                    vl.pop(k, None)
            s.update(saved)
        except (OSError, ValueError):
            pass
        return s

    def save_settings(self, s: dict):
        _atomic_write(self.settings_file, s)

    # small saved data (e.g. the road to riches route), kept next to settings.json
    def save_data(self, name: str, d: dict):
        _atomic_write(self.settings_file.parent / f"{name}.json", d)

    def load_data(self, name: str) -> dict | None:
        try:
            return json.loads((self.settings_file.parent / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def clear_data(self, name: str):
        try:
            (self.settings_file.parent / f"{name}.json").unlink()
        except OSError:
            pass

    # the last station search (its reading and results, not your words), shown again next time
    @property
    def finder_file(self) -> Path:
        return self.settings_file.parent / "finder_last.json"

    def save_finder_last(self, d: dict):
        _atomic_write(self.finder_file, d)

    def load_finder_last(self) -> dict | None:
        try:
            return json.loads(self.finder_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def clear_finder_last(self):
        try:
            self.finder_file.unlink()
        except OSError:
            pass

    # profiles
    def path_for(self, name: str) -> Path:
        return self.profile_dir / f"{_slug(name)}.json"

    def list_profiles(self) -> list[str]:
        names = []
        for f in sorted(self.profile_dir.glob("*.json")):
            try:
                names.append(json.loads(f.read_text(encoding="utf-8")).get("name", f.stem))
            except (OSError, ValueError):
                continue
        return names

    def load(self, name: str) -> dict:
        path = self.path_for(name)
        if not path.exists():  # fall back to matching on the name inside the file
            for f in self.profile_dir.glob("*.json"):
                try:
                    d = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if d.get("name") == name:
                    return fix_profile(d)
            raise FileNotFoundError(name)
        return fix_profile(json.loads(path.read_text(encoding="utf-8")))

    def save(self, profile: dict):
        _atomic_write(self.path_for(profile["name"]), profile)

    def delete(self, name: str):
        p = self.path_for(name)
        if p.exists():
            p.unlink()

    def rename(self, profile: dict, new_name: str):
        old = self.path_for(profile["name"])
        profile["name"] = new_name
        self.save(profile)
        if old != self.path_for(new_name) and old.exists():
            old.unlink()

    def unique_name(self, base: str) -> str:
        existing = {n.lower() for n in self.list_profiles()}
        name, i = base, 2
        while name.lower() in existing or self.path_for(name).exists():
            name = f"{base} {i}"
            i += 1
        return name


def find_model(settings: dict) -> Path | None:
    mp = settings.get("model_path")
    if mp and Path(mp).is_dir():
        return Path(mp)
    if MODELS_DIR.is_dir():
        for d in sorted(MODELS_DIR.iterdir()):
            if d.is_dir() and ((d / "am").exists() or (d / "conf").exists()):
                return d
    return None
