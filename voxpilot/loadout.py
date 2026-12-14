"""Ship loadout builder: fit core and optional internals, hardpoints and utilities, and keep a running
tally of cost, mass and power draw (retracted and deployed, by power priority, like Elite's own panel).

Ship and module data comes from the community dataset used by Coriolis (game data (c) Frontier
Developments), bundled as outfitting.json. tools/build_outfitting.py rebuilds it.
"""
from __future__ import annotations

import json
import math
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
    key: str               # "armor", "core0".., "hp0".., "int0"..
    kind: str              # armor, core, hardpoint, utility, internal
    size: int
    label: str
    grp: str | None = None          # core slots take one group
    only: tuple = ()                # restricted internal slots (military, planetary approach suite…)


@dataclass
class Fitted:
    id: str
    priority: int = 1
    on: bool = True
    paid: int | None = None
    blueprint: str | None = None    # engineering blueprint (e.g. "FSD_LongRange")
    grade: int = 0
    roll: float = 1.0               # 0..1: how far through the grade's range (1 = a full roll)
    stats: dict = field(default_factory=dict)   # exact values from the journal (engineered modules)

    @property
    def engineered(self) -> bool:
        return bool(self.blueprint or self.stats)

    # older saves kept these three as fields
    @property
    def power(self):
        return self.stats.get("power")

    @property
    def pgen(self):
        return self.stats.get("pgen")

    @property
    def mass(self):
        return self.stats.get("mass")

    def to_dict(self) -> dict:
        d = {"id": self.id, "priority": self.priority, "on": self.on}
        if self.paid is not None:
            d["paid"] = self.paid
        if self.blueprint:
            d.update(blueprint=self.blueprint, grade=self.grade, roll=self.roll)
        if self.stats:
            d["stats"] = dict(self.stats)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Fitted":
        stats = dict(d.get("stats") or {})
        for k in ("power", "pgen", "mass"):          # 1.7.0 saves
            if d.get(k) is not None:
                stats.setdefault(k, d[k])
        return cls(id=d["id"], priority=int(d.get("priority", 1)), on=bool(d.get("on", True)),
                   paid=d.get("paid"), blueprint=d.get("blueprint"), grade=int(d.get("grade", 0) or 0),
                   roll=float(d.get("roll", 1.0)), stats=stats)


@dataclass
class Eng:
    """Engineering on the armor (bulkheads)."""
    blueprint: str | None = None
    grade: int = 0
    roll: float = 1.0
    stats: dict = field(default_factory=dict)


def blueprints_for(grp: str) -> list[tuple[str, str]]:
    """(key, name) of the blueprints this module type can take."""
    d = data()
    return [(k, d["blueprints"][k]["name"]) for k in d.get("blueprints_for", {}).get(grp, [])]


def blueprint_name(key: str | None) -> str:
    return data()["blueprints"].get(key, {}).get("name", key or "") if key else ""


def eng_mod(bp: str | None, grade: int, roll: float, stat: str) -> float:
    """The blueprint's change to one stat, as a fraction (0.5 = +50%)."""
    if not bp or not grade:
        return 0.0
    g = data()["blueprints"].get(bp, {}).get("grades", {}).get(str(grade), {})
    rng = g.get("features", {}).get(stat)
    if not rng:
        return 0.0
    lo, hi = rng
    return lo + (hi - lo) * max(0.0, min(1.0, roll))


def apply_mod(base: float, mod: float, stat: str) -> float:
    if not mod:
        return base
    if stat == "shieldboost":                    # boosts compound with the booster's own boost
        return (1 + base) * (1 + mod) - 1
    if data().get("methods", {}).get(stat, "multiplicative") == "multiplicative":
        return base * (1 + mod)
    return base + mod


def blueprint_components(bp: str, grade: int) -> dict:
    return dict(data()["blueprints"].get(bp, {}).get("grades", {}).get(str(grade), {}).get("components", {}))


def engineers_for(grp: str, bp: str, grade: int) -> list[str]:
    return list(data().get("engineers", {}).get(grp, {}).get(bp, {}).get(str(grade), []))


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
    fuel: float = 0.0               # t
    cargo: float = 0.0              # t
    jump_empty: float = 0.0         # ly, full fuel, empty hold
    jump_laden: float = 0.0         # ly, full fuel, full hold
    jump_max: float = 0.0           # ly, just enough fuel for one jump, empty hold
    shields: float = 0.0            # MJ
    armour: float = 0.0             # hull strength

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
        self.armour_eng = Eng()

    # ---- ship
    @property
    def info(self) -> dict:
        return data()["ships"][self.ship]

    def slots(self) -> list[Slot]:
        s = self.info
        out = [Slot("armour", "armour", 0, "Armor")]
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
    def stat(self, f: Fitted, name: str) -> float:
        """A module's stat with its engineering applied."""
        if name in f.stats:
            return float(f.stats[name])
        m = module(f.id) or {}
        return float(apply_mod(float(m.get(name, 0) or 0), eng_mod(f.blueprint, f.grade, f.roll, name), name))

    def power_of(self, f: Fitted) -> float:
        if f.id == "hatch":
            return HATCH_MW
        return self.stat(f, "power")

    def bulkhead_stat(self, name: str) -> float:
        e = self.armour_eng
        if name in e.stats:
            return float(e.stats[name])
        base = float(self.info["bulkheads"][self.armour].get(name, 0) or 0)
        return float(apply_mod(base, eng_mod(e.blueprint, e.grade, e.roll, name), name))

    def engineer(self, key: str, blueprint: str | None, grade: int = 5, roll: float = 1.0):
        """Apply (or with blueprint=None remove) engineering on a slot ("armor" for the bulkheads)."""
        if key == "armour":
            if blueprint and blueprint not in dict(blueprints_for("bh")):
                raise ValueError("That blueprint can't be applied to armor.")
            self.armour_eng = Eng(blueprint, grade if blueprint else 0, roll)
            return
        f = self.fitted.get(key)
        if not f:
            raise ValueError("There's no module in that slot.")
        m = module(f.id)
        if blueprint:
            if m.get("pre"):
                raise ValueError("Pre-engineered modules can't take another blueprint.")
            if blueprint not in dict(blueprints_for(m["grp"])):
                raise ValueError(f"{blueprint_name(blueprint)} can't be applied to {module_name(m)}.")
            if not 1 <= grade <= len(data()["blueprints"][blueprint]["grades"]):
                raise ValueError("No such grade for that blueprint.")
        f.blueprint, f.grade, f.roll = (blueprint, grade, roll) if blueprint else (None, 0, 1.0)
        f.stats = {}                              # your choice replaces the journal's exact values

    def is_weapon(self, key: str) -> bool:
        """Hardpoint modules only draw power while hardpoints are deployed."""
        return key.startswith("hp") and self.slot(key).kind == "hardpoint"

    def totals(self) -> Totals:
        t = Totals()
        s = self.info
        t.hull_cost = s["hull_cost"]
        bh = s["bulkheads"][self.armour]
        t.armour_cost = bh["cost"]
        t.mass = s["hull_mass"] + self.bulkhead_stat("mass")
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
            t.mass += self.stat(f, "mass")
            if m["grp"] == "pp":
                t.capacity = self.stat(f, "pgen")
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
        self._performance(t)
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

    def _performance(self, t: Totals):
        """Fuel, cargo, jump range, shields and armor."""
        s = self.info
        fsd = boost = None
        boosts, add_shield, hull_add = 0.0, 0.0, 0.0
        gen = None
        for key, f in self.fitted.items():
            if not f or not module(f.id):
                continue
            grp = module(f.id)["grp"]
            if grp == "ft":
                t.fuel += self.stat(f, "fuel")
            elif grp in ("cr", "crl"):
                t.cargo += self.stat(f, "cargo")
            elif grp == "fsd":
                fsd = f
            elif grp == "gfsb" and f.on:
                boost = (boost or 0) + self.stat(f, "jumpboost")
            elif grp in ("sg", "psg", "bsg"):
                gen = f
            elif grp == "sb" and f.on:
                boosts += self.stat(f, "shieldboost")
            elif grp == "gsrp" and f.on:
                add_shield += self.stat(f, "shieldaddition")
            elif grp in ("hr", "mahr", "ghrp"):
                hull_add += self.stat(f, "hullreinforcement")
        empty = t.mass + t.fuel + float(s.get("reserve_fuel", 0) or 0)
        if fsd:
            opt, maxf = self.stat(fsd, "optmass"), self.stat(fsd, "maxfuel")
            mul, pw = self.stat(fsd, "fuelmul"), self.stat(fsd, "fuelpower")

            def rng(mass, fuel):
                if not (opt and mul and pw and mass):
                    return 0.0
                return opt / mass * (min(maxf, fuel) / mul) ** (1 / pw) + (boost or 0)
            t.jump_empty = rng(empty, t.fuel)
            t.jump_laden = rng(empty + t.cargo, t.fuel)
            t.jump_max = rng(t.mass + min(maxf, t.fuel) + float(s.get("reserve_fuel", 0) or 0), t.fuel)
        if gen and gen.on:
            t.shields = self.shield_strength(gen) * (1 + boosts) + add_shield
            if t.shields <= 0 and s["hull_mass"] > self.stat(gen, "maxmass"):
                t.warnings.append("This shield generator is too small for the hull: it won't work.")
        t.armour = float(s.get("armour", 0)) * (1 + self.bulkhead_stat("hullboost")) + hull_add

    def shield_strength(self, gen: Fitted) -> float:
        """Coriolis's shield curve: the generator's multiplier at this hull mass, times the ship's base shield."""
        m = module(gen.id)
        base_opt = float(m.get("optmul", 0) or 0)
        opt_mul = self.stat(gen, "optmul")
        k = opt_mul / base_opt if base_opt else 1.0       # engineering scales the whole curve
        min_mul, max_mul = float(m.get("minmul", 0)) * k, float(m.get("maxmul", 0)) * k
        base_om = float(m.get("optmass", 0) or 0)
        km = self.stat(gen, "optmass") / base_om if base_om else 1.0
        min_mass, opt_mass, max_mass = (float(m.get("minmass", 0)) * km, float(m.get("optmass", 0)) * km,
                                        float(m.get("maxmass", 0)) * km)
        mass = float(self.info["hull_mass"])
        if mass > max_mass or max_mass <= min_mass:
            return 0.0
        xnorm = min(1.0, (max_mass - mass) / (max_mass - min_mass))
        exponent = math.log((opt_mul - min_mul) / (max_mul - min_mul)) / \
            math.log(min(1.0, (max_mass - opt_mass) / (max_mass - min_mass)))
        mul = min_mul + xnorm ** exponent * (max_mul - min_mul)
        return float(self.info.get("shields", 0)) * mul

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
        e = self.armour_eng
        eng = {k: v for k, v in (("blueprint", e.blueprint), ("grade", e.grade), ("roll", e.roll),
                                 ("stats", e.stats)) if v} if (e.blueprint or e.stats) else None
        return {"ship": self.ship, "name": self.name, "armour": self.armour, "hatch": self.hatch.to_dict(),
                **({"armour_eng": eng} if eng else {}),
                "fitted": {k: f.to_dict() for k, f in self.fitted.items() if f},
                **({"paid_total": self.paid_total} if self.paid_total is not None else {})}

    @classmethod
    def from_dict(cls, d: dict) -> "Loadout":
        lo = cls(d["ship"], d.get("name", ""))
        lo.armour = int(d.get("armour", 0))
        if d.get("hatch"):
            lo.hatch = Fitted.from_dict(d["hatch"])
        if d.get("armour_eng"):
            e = d["armour_eng"]
            lo.armour_eng = Eng(e.get("blueprint"), int(e.get("grade", 0) or 0), float(e.get("roll", 1.0)),
                                dict(e.get("stats") or {}))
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
        if slot_name == "Armour":                       # Elite's own slot name in the journal
            m = re.search(r"_armour_(\w+)$", item)
            lo.armour = _ARMOUR.get(m.group(1), 0) if m else 0
            eng = mod.get("Engineering") or {}
            if eng:
                bp, grade, roll, stats = _journal_engineering(eng)
                lo.armour_eng = Eng(bp, grade, roll, stats)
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


# journal modifier labels -> (stat, divide by)
_LABELS = {"PowerDraw": ("power", 1), "PowerCapacity": ("pgen", 1), "Mass": ("mass", 1),
           "FSDOptimalMass": ("optmass", 1), "MaxFuelPerJump": ("maxfuel", 1),
           "ShieldGenStrength": ("optmul", 100), "ShieldGenOptimalMass": ("optmass", 1),
           "DefenceModifierShieldMultiplier": ("shieldboost", 100), "DefenceModifierHealthMultiplier": ("hullboost", 100),
           "DefenceModifierHealthAddition": ("hullreinforcement", 1), "CargoCapacity": ("cargo", 1),
           "FuelCapacity": ("fuel", 1), "ShieldGenStrengthAddition": ("shieldaddition", 1)}


def _journal_engineering(eng: dict):
    """(blueprint, grade, roll, exact stats) from a journal Engineering block."""
    want = str(eng.get("BlueprintName", "")).lower()
    bp = next((k for k in data()["blueprints"] if k.lower() == want), None)
    stats = {}
    for mf in eng.get("Modifiers", []):
        label, val = mf.get("Label"), mf.get("Value")
        if label in _LABELS and isinstance(val, (int, float)):
            stat, div = _LABELS[label]
            stats[stat] = float(val) / div
    return bp, int(eng.get("Level", 0) or 0), float(eng.get("Quality", 1.0) or 0.0), stats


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
    if eng:
        f.blueprint, f.grade, f.roll, f.stats = _journal_engineering(eng)
        if f.blueprint and f.blueprint not in dict(blueprints_for(m["grp"])):
            f.blueprint = None
    f.priority = max(1, min(5, f.priority))
    lo.fitted[target] = f
    used.add(target)
