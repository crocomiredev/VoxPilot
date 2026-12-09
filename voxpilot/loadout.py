"""Ship loadout builder: fit core and optional internals, hardpoints and utilities, and keep a running
tally of cost, mass and power draw (retracted and deployed, by power priority, like Elite's own panel).

Ship and module data comes from the community dataset used by Coriolis (game data (c) Frontier
Developments), bundled as outfitting.json. tools/build_outfitting.py rebuilds it.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

DATA_FILE = Path(__file__).with_name("outfitting.json")

CORE = [("pp", "Power Plant"), ("t", "Thrusters"), ("fsd", "Frame Shift Drive"), ("ls", "Life Support"),
        ("pd", "Power Distributor"), ("s", "Sensors"), ("ft", "Fuel Tank")]
MOUNTS = {"F": "Fixed", "G": "Gimballed", "T": "Turreted"}
HP_SIZES = {1: "Small", 2: "Medium", 3: "Large", 4: "Huge"}
# only one of each of these per ship
UNIQUE = {"fs": "fuel scoop", "rf": "refinery", "fh": "fighter hangar", "dc": "docking computer",
          "sua": "supercruise assist", "fi": "FSD interdictor", "pv": "planetary vehicle hangar",
          "ss": "detailed surface scanner", "gfsb": "Guardian FSD booster", "sg": "shield generator",
          "psg": "shield generator", "bsg": "shield generator"}
PRIORITIES = (1, 2, 3, 4, 5)
HATCH_MW = 0.6                   # the cargo hatch is always there and draws a little power
REBUY = 0.05                     # Elite's standard insurance: 5% of the ship's value

_DATA: dict | None = None


def data() -> dict:
    global _DATA
    if _DATA is None:
        _DATA = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        _DATA["by_id"] = {m["id"]: m for m in _DATA["modules"]}
        _DATA["by_symbol"] = {}
        for m in _DATA["modules"]:
            _DATA["by_symbol"].setdefault(m.get("symbol", "").lower(), m)
    return _DATA


def ships() -> list[tuple[str, str]]:
    """(key, name) for every ship, by name."""
    return sorted(((k, s["name"]) for k, s in data()["ships"].items()), key=lambda x: x[1])


def ship_by_journal(name: str) -> str | None:
    n = (name or "").lower()
    for k, s in data()["ships"].items():
        if s["journal"] == n or k == n:
            return k
    if n == "keelback":
        return "keelback"
    return None


def module(mid: str | None) -> dict | None:
    return data()["by_id"].get(mid) if mid else None


def module_name(m: dict | None, short: bool = False) -> str:
    if not m:
        return ""
    grp = data()["groups"].get(m["grp"], m["grp"])
    base = m.get("name") or grp
    if m.get("mount") and not m.get("name"):
        base = f"{MOUNTS.get(m['mount'], '')} {base}".strip()
    if short:
        return base
    return f"{m['class']}{m['rating']} {base}"


def credits(n: float) -> str:
    return f"{n:,.0f} CR"


@dataclass
class Slot:
    key: str               # "armour", "core0".., "hp0".., "int0"..
    kind: str              # armour, core, hardpoint, utility, internal
    size: int
    label: str
    grp: str | None = None          # core slots take one group
    only: tuple = ()                # restricted internal slots (military, planetary approach suite…)


@dataclass
class Fitted:
    id: str
    priority: int = 1
    on: bool = True
    power: float | None = None      # engineered value from the journal, when known
    pgen: float | None = None
    mass: float | None = None
    paid: int | None = None
    engineered: bool = False

    def to_dict(self) -> dict:
        d = {"id": self.id, "priority": self.priority, "on": self.on}
        for k in ("power", "pgen", "mass", "paid"):
            if getattr(self, k) is not None:
                d[k] = getattr(self, k)
        if self.engineered:
            d["engineered"] = True
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Fitted":
        return cls(id=d["id"], priority=int(d.get("priority", 1)), on=bool(d.get("on", True)),
                   power=d.get("power"), pgen=d.get("pgen"), mass=d.get("mass"), paid=d.get("paid"),
                   engineered=bool(d.get("engineered")))


@dataclass
class Totals:
    hull_cost: int = 0
    armour_cost: int = 0
    module_cost: int = 0
    total: int = 0
    rebuy: int = 0
    paid: int | None = None         # what the journal says your ship is worth (imported ships)
    mass: float = 0.0
    capacity: float = 0.0
    retracted: float = 0.0
    deployed: float = 0.0
    by_priority: dict = field(default_factory=dict)   # p -> (retracted MW, weapons MW)
    shut_down: list = field(default_factory=list)     # slot keys that lose power with hardpoints deployed
    shut_down_retracted: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def retracted_pct(self) -> float:
        return 100 * self.retracted / self.capacity if self.capacity else 0.0

    @property
    def deployed_pct(self) -> float:
        return 100 * self.deployed / self.capacity if self.capacity else 0.0


class Loadout:
    def __init__(self, ship: str, name: str = ""):
        if ship not in data()["ships"]:
            raise KeyError(f"unknown ship {ship!r}")
        self.ship = ship
        self.name = name or self.info["name"]
        self.armour = 0
        self.fitted: dict[str, Fitted | None] = {}
        self.paid_total: int | None = None         # hull + modules value from the journal
        self.hatch = Fitted("hatch", priority=1, on=True)

    # ---- ship
    @property
    def info(self) -> dict:
        return data()["ships"][self.ship]

    def slots(self) -> list[Slot]:
        s = self.info
        out = [Slot("armour", "armour", 0, "Armour")]
        for i, ((grp, label), size) in enumerate(zip(CORE, s["core"])):
            out.append(Slot(f"core{i}", "core", size, label, grp=grp))
        n_util = 0
        counts: dict[int, int] = {}
        for i, size in enumerate(s["hardpoints"]):
            if size == 0:
                n_util += 1
                out.append(Slot(f"hp{i}", "utility", 0, f"Utility {n_util}"))
            else:
                counts[size] = counts.get(size, 0) + 1
                only = tuple(s.get("hardpoint_only", {}).get(str(i), ()))
                out.append(Slot(f"hp{i}", "hardpoint", size,
                                f"{HP_SIZES[size]} {'mining ' if only else ''}hardpoint {counts[size]}", only=only))
        for i, slot in enumerate(s["internal"]):
            name = slot.get("name", "")
            label = {"Military": "Military", "PlanetaryApproachSuite": "Planetary approach suite"}.get(
                name, name or "Optional")
            out.append(Slot(f"int{i}", "internal", slot["size"], f"{label} (size {slot['size']})",
                            only=tuple(slot.get("only", ()))))
        return out

    def slot(self, key: str) -> Slot:
        return next(s for s in self.slots() if s.key == key)

    # ---- fitting
    @classmethod
    def new(cls, ship: str, stock: bool = True, name: str = "") -> "Loadout":
        lo = cls(ship, name)
        d = lo.info["defaults"]
        for sl in lo.slots():
            lo.fitted[sl.key] = None
            if sl.kind == "core":
                i = int(sl.key[4:])
                mid = d["core"][i] if stock and i < len(d["core"]) else None
                if not mid or not module(mid):
                    mid = lo._cheapest_core(sl)
                lo.fitted[sl.key] = Fitted(mid)
            elif stock and sl.kind in ("hardpoint", "utility"):
                i = int(sl.key[2:])
                mid = d["hardpoints"][i] if i < len(d["hardpoints"]) else None
                lo.fitted[sl.key] = Fitted(mid) if mid else None
            elif stock and sl.kind == "internal":
                i = int(sl.key[3:])
                mid = d["internal"][i] if i < len(d["internal"]) else None
                lo.fitted[sl.key] = Fitted(mid) if mid else None
        return lo

    def _cheapest_core(self, sl: Slot) -> str:
        opts = [m for m in self.options(sl) if not m.get("name")] or self.options(sl)
        return min(opts, key=lambda m: (-m["class"], m["cost"]))["id"]

    def options(self, sl: Slot) -> list[dict]:
        """Every module that can go in this slot, best first within each type."""
        if sl.kind == "armour":
            return []
        s = self.info
        out = []
        for m in data()["modules"]:
            if sl.kind == "core":
                ok = m["slot"] == "core" and m["grp"] == sl.grp and m["class"] <= sl.size
            elif sl.kind == "hardpoint":
                ok = m["slot"] == "hardpoint" and m["class"] <= sl.size and (not sl.only or m["grp"] in sl.only)
            elif sl.kind == "utility":
                ok = m["slot"] == "utility"
            else:
                ok = m["slot"] == "internal" and m["class"] <= sl.size
                if ok and sl.only:
                    ok = m["grp"] in sl.only
                elif ok:
                    ok = m["grp"] != "pas"
                if ok and m["grp"] == "fh" and not s["fighters"]:
                    ok = False
                if ok and m["grp"] == "pcq" and not s["luxury"]:
                    ok = False
            if ok:
                out.append(m)
        groups = data()["groups"]
        out.sort(key=lambda m: (groups.get(m["grp"], ""), m.get("name", ""), -m["class"], m["rating"],
                                m.get("mount", "")))
        return out

    def fit(self, key: str, mid: str | None, priority: int | None = None):
        sl = self.slot(key)
        if sl.kind == "armour":
            self.armour = int(mid)
            return
        if mid is None:
            if sl.kind == "core":
                raise ValueError("Core slots can't be empty.")
            self.fitted[key] = None
            return
        if not any(m["id"] == mid for m in self.options(sl)):
            raise ValueError(f"{module_name(module(mid))} doesn't fit in {sl.label}.")
        old = self.fitted.get(key)
        self.fitted[key] = Fitted(mid, priority=priority or (old.priority if old else 1),
                                  on=old.on if old else True)

    # ---- numbers
    def power_of(self, f: Fitted) -> float:
        m = module(f.id) or {}
        return float(f.power if f.power is not None else m.get("power", 0) or 0)

    def is_weapon(self, key: str) -> bool:
        """Hardpoint modules only draw power while hardpoints are deployed."""
        return key.startswith("hp") and self.slot(key).kind == "hardpoint"

    def totals(self) -> Totals:
        t = Totals()
        s = self.info
        t.hull_cost = s["hull_cost"]
        bh = s["bulkheads"][self.armour]
        t.armour_cost = bh["cost"]
        t.mass = s["hull_mass"] + bh["mass"]
        draws = []                          # (priority, MW, weapon?, key)
        groups_seen: dict[str, str] = {}
        for key, f in self.fitted.items():
            if not f:
                continue
            m = module(f.id)
            if not m:
                t.warnings.append(f"Unknown module in {key}.")
                continue
            t.module_cost += m["cost"]
            t.mass += float(f.mass if f.mass is not None else m.get("mass", 0) or 0)
            if m["grp"] == "pp":
                t.capacity = float(f.pgen if f.pgen is not None else m.get("pgen", 0))
                continue
            if f.on:
                mw = self.power_of(f)
                if mw:
                    draws.append((f.priority, mw, self.is_weapon(key), key))
            u = UNIQUE.get(m["grp"])
            if u and key.startswith("int"):
                if u in groups_seen.values():
                    t.warnings.append(f"Only one {u} can be fitted.")
                groups_seen[key] = u
        if self.hatch.on:
            draws.append((self.hatch.priority, HATCH_MW, False, "hatch"))
        t.total = t.hull_cost + t.armour_cost + t.module_cost
        t.rebuy = round(t.total * REBUY)
        if self.paid_total is not None:
            t.paid = self.paid_total
        for p in PRIORITIES:
            ret = sum(mw for pr, mw, w, _ in draws if pr == p and not w)
            wep = sum(mw for pr, mw, w, _ in draws if pr == p and w)
            t.by_priority[p] = (ret, wep)
        t.retracted = sum(mw for _, mw, w, _ in draws if not w)
        t.deployed = t.retracted + sum(mw for _, mw, w, _ in draws if w)
        # Elite turns off whole priority groups, highest number first, until the rest fits
        t.shut_down = self._shed(draws, t.capacity, deployed=True)
        t.shut_down_retracted = self._shed(draws, t.capacity, deployed=False)
        if t.capacity and t.retracted > t.capacity:
            t.warnings.append("Over power with hardpoints retracted: modules in the highest priority groups "
                              "will be switched off.")
        elif t.capacity and t.deployed > t.capacity:
            t.warnings.append("Over power with hardpoints deployed: deploying turns off the highest priority "
                              "groups (see the red modules).")
        return t

    @staticmethod
    def _shed(draws, capacity, deployed) -> list[str]:
        if not capacity:
            return []
        live = [d for d in draws if deployed or not d[2]]
        off = []
        for p in reversed(PRIORITIES):
            if sum(mw for _pr, mw, _w, _k in live) <= capacity:
                break
            off.append(p)
            live = [d for d in live if d[0] != p]
        return [k for pr, _mw, w, k in draws if pr in off and (deployed or not w)]

    # ---- saving
    def to_dict(self) -> dict:
        return {"ship": self.ship, "name": self.name, "armour": self.armour, "hatch": self.hatch.to_dict(),
                "fitted": {k: f.to_dict() for k, f in self.fitted.items() if f},
                **({"paid_total": self.paid_total} if self.paid_total is not None else {})}

    @classmethod
    def from_dict(cls, d: dict) -> "Loadout":
        lo = cls(d["ship"], d.get("name", ""))
        lo.armour = int(d.get("armour", 0))
        if d.get("hatch"):
            lo.hatch = Fitted.from_dict(d["hatch"])
        keys = {s.key for s in lo.slots()}
        lo.fitted = {k: None for k in keys}
        for k, f in d.get("fitted", {}).items():
            if k in keys and module(f.get("id")):
                lo.fitted[k] = Fitted.from_dict(f)
        for sl in lo.slots():                    # a core slot is never empty
            if sl.kind == "core" and not lo.fitted.get(sl.key):
                lo.fitted[sl.key] = Fitted(lo._cheapest_core(sl))
        lo.paid_total = d.get("paid_total")
        return lo


# ---- your current ship, from the journal ---------------------------------------------------------
_CORE_JOURNAL = {"PowerPlant": 0, "MainEngines": 1, "FrameShiftDrive": 2, "LifeSupport": 3,
                 "PowerDistributor": 4, "Radar": 5, "FuelTank": 6}
_HP_JOURNAL = {"Huge": 4, "Large": 3, "Medium": 2, "Small": 1, "Tiny": 0}
_ARMOUR = {"grade1": 0, "grade2": 1, "grade3": 2, "mirrored": 3, "reactive": 4}


def from_journal(ev: dict) -> tuple[Loadout, list[str]]:
    """Build a Loadout from Elite's Loadout journal event. Returns (loadout, notes)."""
    key = ship_by_journal(ev.get("Ship", ""))
    if not key:
        raise ValueError(f"VoxPilot doesn't know the ship type {ev.get('Ship')!r} yet.")
    lo = Loadout(key, ev.get("ShipName") or "")
    lo.fitted = {s.key: None for s in lo.slots()}
    notes: list[str] = []
    slots = lo.slots()
    hp_by_size: dict[int, list[str]] = {}
    for s in slots:
        if s.kind in ("hardpoint", "utility"):
            hp_by_size.setdefault(s.size, []).append(s.key)
    names = {f"int{i}": x.get("name", "") for i, x in enumerate(lo.info["internal"])}
    military = [s.key for s in slots if names.get(s.key) == "Military"]
    pas = [s.key for s in slots if s.kind == "internal" and s.only == ("pas",)]
    regular = [s for s in slots if s.kind == "internal" and s.key not in military and s.key not in pas]
    used: set[str] = set()
    pending_internal = []
    for mod in ev.get("Modules", []):
        slot_name, item = mod.get("Slot", ""), str(mod.get("Item", "")).lower()
        target = None
        if slot_name == "Armour":
            m = re.search(r"_armour_(\w+)$", item)
            lo.armour = _ARMOUR.get(m.group(1), 0) if m else 0
            continue
        if slot_name in _CORE_JOURNAL:
            target = f"core{_CORE_JOURNAL[slot_name]}"
        else:
            m = re.match(r"(Huge|Large|Medium|Small|Tiny)Hardpoint(\d+)$", slot_name)
            if m:
                lst = hp_by_size.get(_HP_JOURNAL[m.group(1)], [])
                n = int(m.group(2)) - 1
                target = lst[n] if n < len(lst) else None
            elif slot_name.startswith("Military"):
                n = int(re.sub(r"\D", "", slot_name) or 1) - 1
                target = military[n] if n < len(military) else None
            elif slot_name == "PlanetaryApproachSuite":
                target = pas[0] if pas else None
            elif slot_name == "CargoHatch":
                lo.hatch = Fitted("hatch", priority=max(1, min(5, int(mod.get("Priority", 0)) + 1)),
                                  on=bool(mod.get("On", True)))
                continue
            elif re.match(r"Slot\d+_Size\d+$", slot_name):
                pending_internal.append((slot_name, mod))
                continue
            else:
                continue                        # cockpit, cargo hatch, paint and other cosmetics
        _place(lo, target, mod, item, notes, used)
    # optional internals: in slot order, matched by size
    pending_internal.sort(key=lambda x: int(re.search(r"Slot(\d+)", x[0]).group(1)))
    for slot_name, mod in pending_internal:
        size = int(re.search(r"Size(\d+)", slot_name).group(1))
        m = data()["by_symbol"].get(str(mod.get("Item", "")).lower())
        free = [s for s in regular if s.key not in used and (not s.only or (m and m["grp"] in s.only))]
        target = next((s.key for s in free if s.size == size), None) or \
            next((s.key for s in free if s.size >= size), None)
        _place(lo, target, mod, str(mod.get("Item", "")).lower(), notes, used)
    for sl in slots:
        if sl.kind == "core" and not lo.fitted.get(sl.key):
            lo.fitted[sl.key] = Fitted(lo._cheapest_core(sl))
    hv, mv = ev.get("HullValue"), ev.get("ModulesValue")
    if isinstance(hv, (int, float)) and isinstance(mv, (int, float)):
        lo.paid_total = int(hv + mv)
    return lo, notes


def _place(lo: Loadout, target, mod: dict, item: str, notes: list, used: set):
    m = data()["by_symbol"].get(item)
    if not target:
        notes.append(f"No slot for {mod.get('Slot')} ({item}).")
        return
    if not m:
        notes.append(f"Unknown module {item} in {mod.get('Slot')}.")
        return
    f = Fitted(m["id"], priority=int(mod.get("Priority", 0)) + 1, on=bool(mod.get("On", True)),
               paid=mod.get("Value"))
    eng = mod.get("Engineering") or {}
    for mf in eng.get("Modifiers", []):
        label, val = mf.get("Label"), mf.get("Value")
        if not isinstance(val, (int, float)):
            continue
        if label == "PowerDraw":
            f.power = float(val)
        elif label == "PowerCapacity":
            f.pgen = float(val)
        elif label == "Mass":
            f.mass = float(val)
    f.engineered = bool(eng)
    f.priority = max(1, min(5, f.priority))
    lo.fitted[target] = f
    used.add(target)
