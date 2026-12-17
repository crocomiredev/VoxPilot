"""Detect which ship you're flying from Elite's journal (read-only, on this PC).

Elite writes a journal to
    %USERPROFILE%\\Saved Games\\Frontier Developments\\Elite Dangerous\\Journal.*.log
with one JSON event per line. The ship is in these events:
    LoadGame      {"Ship": "krait_mkii", "ShipID": 12, "ShipName": "Wanderer", "ShipIdent": "WN-01"}
    Loadout       {"Ship": "krait_mkii", "ShipID": 12, "ShipName": "Wanderer", "ShipIdent": "WN-01", ...}
    ShipyardSwap  {"ShipType": "python", "ShipID": 7, ...}
    Shutdown      {}  (the game closed)
VoxPilot only reads these files, and nothing leaves your PC.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

SHIP_NAMES = {
    "sidewinder": "Sidewinder", "eagle": "Eagle", "hauler": "Hauler", "adder": "Adder",
    "viper": "Viper Mk III", "viper_mkiv": "Viper Mk IV", "cobramkiii": "Cobra Mk III", "cobramkiv": "Cobra Mk IV",
    "cobramkv": "Cobra Mk V", "type6": "Type-6", "type7": "Type-7", "type8": "Type-8", "type9": "Type-9",
    "type9_military": "Type-10", "dolphin": "Dolphin", "asp": "Asp Explorer", "asp_scout": "Asp Scout",
    "vulture": "Vulture", "empire_courier": "Imperial Courier", "empire_eagle": "Imperial Eagle",
    "empire_trader": "Imperial Clipper", "federation_dropship": "Federal Dropship",
    "federation_dropship_mkii": "Federal Assault Ship", "federation_gunship": "Federal Gunship",
    "federation_corvette": "Federal Corvette", "diamondback": "Diamondback Scout",
    "diamondbackxl": "Diamondback Explorer", "keelback": "Keelback", "independant_trader": "Keelback",
    "krait_mkii": "Krait Mk II", "krait_light": "Krait Phantom", "mamba": "Mamba", "ferdelance": "Fer-de-Lance",
    "python": "Python", "python_nx": "Python Mk II", "anaconda": "Anaconda", "orca": "Orca",
    "belugaliner": "Beluga Liner", "cutter": "Imperial Cutter", "typex": "Alliance Chieftain",
    "typex_2": "Alliance Crusader", "typex_3": "Alliance Challenger", "mandalay": "Mandalay",
    "corsair": "Corsair", "panthermkii": "Panther Clipper Mk II", "explorer_nx": "Caspian Explorer",
    "lakonminer": "Type-11 Prospector", "smallcombat01_nx": "Kestrel Mk II", "mediumtransport01": "Lynx Highliner",
    "anacondamkii": "Anaconda Mk II", "copperhead": "Copperhead",
}
# names Elite gives in the journal (Ship_Localized), for ships newer than the list above
LEARNED_NAMES: dict = {}


@dataclass
class Ship:
    ship_id: int | None
    kind: str          # internal type, e.g. "krait_mkii"
    name: str = ""     # your name for it
    ident: str = ""

    @property
    def key(self) -> str:
        return f"id:{self.ship_id}" if self.ship_id is not None else f"type:{self.kind}"

    @property
    def type_name(self) -> str:
        k = self.kind.lower()
        return SHIP_NAMES.get(k) or LEARNED_NAMES.get(k) or self.kind.replace("_", " ").title()

    @property
    def label(self) -> str:
        bits = [self.type_name]
        if self.name:
            bits.append(f'"{self.name}"')
        if self.ident:
            bits.append(f"[{self.ident}]")
        return " ".join(bits)


def journal_dir() -> Path:
    if sys.platform.startswith("linux"):              # Steam Deck: inside Elite's Proton prefix
        from . import linux
        return linux.journal_dir()
    return Path(os.path.expanduser("~")) / "Saved Games" / "Frontier Developments" / "Elite Dangerous"


def journals(d: Path | None = None) -> list[Path]:
    d = d or journal_dir()
    if not d.is_dir():
        return []
    return sorted(d.glob("Journal.*.log"), key=lambda p: p.stat().st_mtime)


def read_events(path: Path, only=None):
    """The events in one journal file. `only`: event names to keep (others are skipped without parsing)."""
    keys = tuple(f'"event":"{e}"' for e in only) if only else None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if keys and not any(k in line for k in keys):
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def ship_from_event(ev: dict) -> Ship | None:
    e = ev.get("event")
    for k in ("Ship", "ShipType"):           # Elite names new ships itself: remember it
        if ev.get(k) and ev.get(k + "_Localised"):
            LEARNED_NAMES[str(ev[k]).lower()] = str(ev[k + "_Localised"])
    if e in ("LoadGame", "Loadout") and ev.get("Ship"):
        return Ship(ev.get("ShipID"), str(ev["Ship"]).lower(), ev.get("ShipName", "") or "", ev.get("ShipIdent", "") or "")
    if e == "ShipyardSwap" and ev.get("ShipType"):
        return Ship(ev.get("ShipID"), str(ev["ShipType"]).lower())
    if e == "ShipyardNew" and ev.get("ShipType"):
        return Ship(ev.get("NewShipID"), str(ev["ShipType"]).lower())
    return None


def parse_lines(lines) -> list[dict]:
    out = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def known_ships(d: Path | None = None, max_files: int = 60) -> dict[str, Ship]:
    """Every ship seen in your recent journals (newest details win)."""
    ships: dict[str, Ship] = {}
    for p in journals(d)[-max_files:]:
        try:
            events = parse_lines(p.read_text(encoding="utf-8", errors="ignore").splitlines())
        except OSError:
            continue
        for ev in events:
            s = ship_from_event(ev)
            if s and s.ship_id is not None:
                old = ships.get(s.key)
                if old and not s.name:
                    s.name, s.ident = old.name, old.ident
                ships[s.key] = s
    return ships


def read_status(d: Path | None = None) -> dict | None:
    """Elite's Status.json (position, flags), or None if it isn't there or is mid-write."""
    try:
        return json.loads(((d or journal_dir()) / "Status.json").read_text(encoding="utf-8", errors="ignore") or "{}")
    except (OSError, ValueError):
        return None


def read_cargo(d: Path | None = None) -> dict | None:
    """Elite's Cargo.json: what's in your ship's hold right now ({"event": "Cargo", "Vessel", "Inventory"}).
    The journal's own Cargo lines only list the hold when the game loads; after that the list is only in this
    file. None if it isn't there or is mid-write."""
    try:
        c = json.loads(((d or journal_dir()) / "Cargo.json").read_text(encoding="utf-8", errors="ignore") or "{}")
    except (OSError, ValueError):
        return None
    if not isinstance(c, dict) or not isinstance(c.get("Inventory"), list):
        return None
    c.setdefault("event", "Cargo")
    return c


def read_navroute(d: Path | None = None, since: float = 0.0) -> list | None:
    """The route in Elite's NavRoute.json (first entry is where you are), or None if the file is missing,
    mid-write, or older than `since` (a time.time())."""
    p = (d or journal_dir()) / "NavRoute.json"
    try:
        if p.stat().st_mtime < since:
            return None
        return json.loads(p.read_text(encoding="utf-8", errors="ignore") or "{}").get("Route") or []
    except (OSError, ValueError):
        return None


_route_cache: dict = {}


def route_left(d: Path | None = None, system: str = "", max_age: float = 2.0) -> dict | None:
    """What's left of the route plotted in Elite's NavRoute.json from `system` on: {"jumps", "to", "next",
    "next_class"}, or None with no route (or one you're not on). The file is read again only when it changes,
    and looked at no more than every `max_age` seconds."""
    import time as _t
    p = (d or journal_dir()) / "NavRoute.json"
    now = _t.monotonic()
    c = _route_cache
    if c.get("path") != p or now - c.get("checked", -1e9) >= max_age:
        c["path"], c["checked"] = p, now
        try:
            m = p.stat().st_mtime
        except OSError:
            m = None
        if m != c.get("mtime"):
            c["mtime"] = m
            c["route"] = read_navroute(d) if m is not None else None
    route = c.get("route") or []
    names = [str(r.get("StarSystem", "")) for r in route]
    if not system or system not in names:
        return None
    i = names.index(system)
    rest = route[i + 1:]
    if not rest:
        return None
    return {"jumps": len(rest), "to": names[-1], "next": names[i + 1],
            "next_class": str(rest[0].get("StarClass", ""))}


def known_loadouts(d: Path | None = None, max_files: int = 60) -> list[dict]:
    """The newest Loadout event for each of your ships (what's fitted), newest first. Read-only."""
    by_ship: dict = {}
    for p in journals(d)[-max_files:]:
        try:
            events = parse_lines(p.read_text(encoding="utf-8", errors="ignore").splitlines())
        except OSError:
            continue
        for ev in events:
            if ev.get("event") == "Loadout" and ev.get("Ship"):
                by_ship[ev.get("ShipID", ev["Ship"])] = ev
    return sorted(by_ship.values(), key=lambda e: str(e.get("timestamp", "")), reverse=True)


class JournalWatcher:
    """Call poll() every few seconds; it returns ("ship", Ship) / ("shutdown", None) events."""

    def __init__(self, d: Path | None = None):
        self.dir = d or journal_dir()
        self.path: Path | None = None
        self.pos = 0
        self.current: Ship | None = None
        self.on_event = None          # called with every new journal event (commander pages)
        self.session: list = []       # the newest journal's events when VoxPilot started
        from .finder import Whereabouts
        self.where = Whereabouts()
        self._prime()

    def _prime(self):
        files = journals(self.dir)
        if not files:
            return
        self.path = files[-1]
        try:
            text = self.path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return
        self.pos = len(text.encode("utf-8"))
        from .finder import location_from_events
        for p in files[-6:-1]:      # older sessions first, so the newest wins
            try:
                self.where = location_from_events(parse_lines(p.read_text(encoding="utf-8",
                                                                         errors="ignore").splitlines()), self.where)
            except OSError:
                pass
        self.session = parse_lines(text.splitlines())   # this game session so far (for what needs its state)
        self.where = location_from_events(self.session, self.where)
        for ev in self.session:
            s = ship_from_event(ev)
            if s:
                self.current = self._merge(s)
        if self.current is None:  # newest journal has no ship yet: look at older ones
            for p in reversed(files[:-1][-5:]):
                try:
                    evs = parse_lines(p.read_text(encoding="utf-8", errors="ignore").splitlines())
                except OSError:
                    continue
                ships = [s for s in map(ship_from_event, evs) if s]
                if ships:
                    self.current = ships[-1]
                    break

    def _merge(self, s: Ship) -> Ship:
        if self.current and s.ship_id == self.current.ship_id and not s.name:
            s.name, s.ident = self.current.name, self.current.ident
        return s

    def poll(self) -> list[tuple]:
        events = []
        files = journals(self.dir)
        if not files:
            return events
        newest = files[-1]
        if newest != self.path:
            self.path, self.pos = newest, 0   # Elite started a new journal
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                chunk = f.read()
        except OSError:
            return events
        if not chunk:
            return events
        cut = chunk.rfind(b"\n")
        if cut < 0:
            return events  # wait for a whole line
        self.pos += cut + 1
        from .finder import location_from_events
        before = self.where.system
        for ev in parse_lines(chunk[:cut + 1].decode("utf-8", errors="ignore").splitlines()):
            if self.on_event is not None:
                try:
                    self.on_event(ev)
                except Exception:
                    pass
            self.where = location_from_events([ev], self.where)
            if self.where.system != before:
                before = self.where.system
                events.append(("location", self.where.system))
            if ev.get("event") == "Shutdown":
                events.append(("shutdown", None))
            elif ev.get("event") == "Scan" and ev.get("BodyName"):
                events.append(("body_scanned", ev["BodyName"]))     # road to riches progress
            elif ev.get("event") == "SAAScanComplete" and ev.get("BodyName"):
                events.append(("body_mapped", ev["BodyName"]))
                continue
            s = ship_from_event(ev)
            if not s:
                continue
            s = self._merge(s)
            changed = self.current is None or s.key != self.current.key
            self.current = s
            if changed:
                events.append(("ship", s))
        return events


def nonhuman_sightings(d: Path | None = None, newest: int = 200) -> list[dict]:
    """Non-human signal sources (Thargoids) you've seen, from your journals' FSSSignalDiscovered lines (newest
    journals first, up to `newest` files): one entry per system, {"system", "address", "threats": sorted levels,
    "count", "last" (timestamp text)}, most recent first."""
    out: dict = {}
    names: dict = {}
    for path in journals(d)[-newest:]:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "NonHuman" not in text:
            continue                   # (each journal starts with a Location, so its systems have names)
        for ev in parse_lines(text.splitlines()):
            e = ev.get("event")
            if e in ("FSDJump", "Location", "CarrierJump") and ev.get("SystemAddress") is not None:
                names[ev["SystemAddress"]] = ev.get("StarSystem", "")
            elif e == "FSSSignalDiscovered" and "NonHuman" in str(ev.get("USSType", "")):
                addr = ev.get("SystemAddress")
                name = names.get(addr) or ""
                if not name:
                    continue
                s = out.setdefault(addr, {"system": name, "address": addr, "threats": set(), "count": 0,
                                          "last": ""})
                if ev.get("ThreatLevel") is not None:
                    s["threats"].add(int(ev["ThreatLevel"]))
                s["count"] += 1
                s["last"] = max(s["last"], str(ev.get("timestamp", "")))
    rows = sorted(out.values(), key=lambda s: s["last"], reverse=True)
    for s in rows:
        s["threats"] = sorted(s["threats"])
    return rows
