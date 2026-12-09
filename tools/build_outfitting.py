"""Build voxpilot/outfitting.json (ships, slots and modules for the loadout builder) from a checkout of
the community ship data at https://github.com/EDCD/coriolis-data (game data (c) Frontier Developments).

    git clone --depth 1 https://github.com/EDCD/coriolis-data
    python tools/build_outfitting.py path/to/coriolis-data
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "voxpilot" / "outfitting.json"

STANDARD = ["pp", "t", "fsd", "ls", "pd", "s", "ft"]          # Coriolis order of the core slots

# names for module groups (Coriolis keeps these in its UI code, not the data)
GROUP_NAMES = {
    "pp": "Power Plant", "t": "Thrusters", "fsd": "Frame Shift Drive", "ls": "Life Support",
    "pd": "Power Distributor", "s": "Sensors", "ft": "Fuel Tank",
    "pl": "Pulse Laser", "ul": "Burst Laser", "bl": "Beam Laser", "mc": "Multi-Cannon",
    "advmc": "Advanced Multi-Cannon", "axmc": "AX Multi-Cannon", "axmce": "Enhanced AX Multi-Cannon",
    "c": "Cannon", "fc": "Fragment Cannon", "rfl": "Remote Release Flak Launcher", "rg": "Rail Gun",
    "pa": "Plasma Accelerator", "mr": "Missile Rack", "amr": "Advanced Missile Rack", "axmr": "AX Missile Rack",
    "axmre": "Enhanced AX Missile Rack", "tp": "Torpedo Pylon", "ntp": "Nanite Torpedo Pylon",
    "nl": "Mine Launcher", "ml": "Mining Laser", "cs": "Manifest Scanner", "csl": "Caustic Sink Launcher",
    "ws": "Frame Shift Wake Scanner", "pwa": "Pulse Wave Analyser", "abl": "Abrasion Blaster",
    "scl": "Seismic Charge Launcher", "kw": "Kill Warrant Scanner", "sb": "Shield Booster",
    "ch": "Chaff Launcher", "ec": "Electronic Countermeasure", "hs": "Heat Sink Launcher", "po": "Point Defence",
    "gpc": "Guardian Plasma Charger", "ggc": "Guardian Gauss Cannon", "sfn": "Shutdown Field Neutraliser",
    "sdm": "Sub-Surface Displacement Missile", "xs": "Xeno Scanner", "tbsc": "Shock Cannon",
    "tbem": "Enzyme Missile Rack", "tbrfl": "Remote Release Flechette Launcher", "gsc": "Guardian Shard Cannon",
    "mvr": "Mining Volley Repeater",
    "am": "Auto Field-Maintenance Unit", "bsg": "Bi-Weave Shield Generator", "cr": "Cargo Rack",
    "crl": "Large Cargo Rack", "cc": "Collector Limpet Controller", "dc": "Docking Computer",
    "dtl": "Decontamination Limpet Controller", "fh": "Fighter Hangar", "fi": "FSD Interdictor",
    "fs": "Fuel Scoop", "fx": "Fuel Transfer Limpet Controller", "hb": "Hatch Breaker Limpet Controller",
    "hr": "Hull Reinforcement Package", "mahr": "Meta-Alloy Hull Reinforcement",
    "mlc": "Multi Limpet Controller", "mrp": "Module Reinforcement Package", "pv": "Planetary Vehicle Hangar",
    "psg": "Prismatic Shield Generator", "pc": "Prospector Limpet Controller",
    "pce": "Economy Class Passenger Cabin", "pci": "Business Class Passenger Cabin",
    "pcm": "First Class Passenger Cabin", "pcq": "Luxury Class Passenger Cabin", "rf": "Refinery",
    "scb": "Shield Cell Bank", "sg": "Shield Generator", "ss": "Detailed Surface Scanner",
    "rpl": "Repair Limpet Controller", "rcpl": "Recon Limpet Controller", "rsl": "Research Limpet Controller",
    "gsrp": "Guardian Shield Reinforcement", "gfsb": "Guardian FSD Booster", "ghrp": "Guardian Hull Reinforcement",
    "gmrp": "Guardian Module Reinforcement", "sua": "Supercruise Assist",
    "ews": "Experimental Weapon Stabiliser", "pas": "Planetary Approach Suite",
}

# Coriolis ship key -> the ship's name in Elite's journal ("Ship" in Loadout events)
JOURNAL = {
    "adder": "adder", "alliance_challenger": "typex_3", "alliance_chieftain": "typex", "alliance_crusader": "typex_2",
    "anaconda": "anaconda", "asp": "asp", "asp_scout": "asp_scout", "beluga": "belugaliner",
    "cobra_mk_iii": "cobramkiii", "cobra_mk_iv": "cobramkiv", "cobramkv": "cobramkv",
    "diamondback_explorer": "diamondbackxl", "diamondback": "diamondback", "dolphin": "dolphin", "eagle": "eagle",
    "explorer_nx": "explorer_nx", "federal_assault_ship": "federation_dropship_mkii",
    "federal_corvette": "federation_corvette", "federal_dropship": "federation_dropship",
    "federal_gunship": "federation_gunship", "fer_de_lance": "ferdelance", "hauler": "hauler",
    "imperial_clipper": "empire_trader", "imperial_corsair": "corsair", "imperial_courier": "empire_courier",
    "imperial_cutter": "cutter", "imperial_eagle": "empire_eagle", "keelback": "independant_trader",
    "kestrel": "smallcombat01_nx", "krait_mkii": "krait_mkii", "krait_phantom": "krait_light", "mamba": "mamba",
    "mandalay": "mandalay", "orca": "orca", "panthermkii": "panthermkii", "python": "python",
    "python_nx": "python_nx", "sidewinder": "sidewinder", "type_10_defender": "type9_military",
    "type_11_prospector": "lakonminer", "type_6_transporter": "type6", "type_7_transport": "type7",
    "type_8_transport": "type8", "type_9_heavy": "type9", "viper": "viper", "viper_mk_iv": "viper_mkiv",
    "vulture": "vulture",
}

KEEP = ("cost", "power", "pgen", "mass", "mount", "symbol", "name", "cargo", "fuel", "bays", "passengers",
        "optmass", "maxfuel", "fuelmul", "fuelpower", "minmass", "maxmass", "minmul", "optmul", "maxmul",
        "shieldboost", "hullreinforcement", "shieldaddition", "jumpboost", "shieldreinforcement", "protection")


def _num(v):
    return int(v) if isinstance(v, float) and v.is_integer() else v


def module_rows(src: Path):
    for kind in ("standard", "hardpoints", "internal"):
        for f in sorted((src / "modules" / kind).glob("*.json")):
            for grp, items in json.loads(f.read_text(encoding="utf-8")).items():
                if grp in ("mh", "mm") or not isinstance(items, list):
                    continue
                for m in items:
                    if "Unrecognised" in str(m.get("name", "")) or m.get("cost") is None:
                        continue
                    row = {"id": kind[0] + str(m["id"]), "grp": m.get("grp", grp), "class": int(m["class"]),
                           "rating": m.get("rating", "")}
                    for k in KEEP:
                        if m.get(k) not in (None, ""):
                            row[k] = _num(m[k])
                    if m.get("preEngineered"):
                        row["pre"] = True             # pre-engineered: can't take another blueprint
                    if kind == "hardpoints":
                        row["slot"] = "utility" if row["class"] == 0 else "hardpoint"
                    else:
                        row["slot"] = "core" if kind == "standard" else "internal"
                    yield row


def build(src: Path) -> dict:
    modules, seen = [], set()
    for m in module_rows(src):
        if m["id"] not in seen:
            seen.add(m["id"])
            modules.append(m)
    ids = {m["id"] for m in modules}
    by_cr = {}
    for m in modules:
        if m["slot"] == "core" and "name" not in m:
            by_cr.setdefault((m["grp"], m["class"], m["rating"]), m["id"])
    ships = {}
    for f in sorted((src / "ships").glob("*.json")):
        for key, s in json.loads(f.read_text(encoding="utf-8")).items():
            p, slots, d = s["properties"], s["slots"], s.get("defaults", {})
            internal = []
            for x in slots["internal"]:
                if isinstance(x, dict):
                    internal.append({"size": x["class"], "name": x.get("name", ""),
                                     "only": sorted(x.get("eligible", {}))})
                else:
                    internal.append({"size": x})
            core_defaults = []
            for grp, code in zip(STANDARD, d.get("standard", [])):
                m = re.match(r"(\d)([A-I])", str(code))
                if m and len(str(code)) == 2 and (grp, int(m.group(1)), m.group(2)) in by_cr:
                    core_defaults.append(by_cr[(grp, int(m.group(1)), m.group(2))])
                else:                                   # newer ships list a module id (e.g. an SCO drive)
                    core_defaults.append("s" + str(code) if "s" + str(code) in ids else None)

            def ids_of(lst, kind):
                return [kind + str(x) if x not in (0, "", None) and kind + str(x) in ids else None for x in lst]
            ships[key] = {
                "name": p["name"], "maker": p.get("manufacturer", ""), "pad": "SML"[p["class"] - 1],
                "hull_cost": p["hullCost"], "retail_cost": s.get("retailCost", p["hullCost"]),
                "hull_mass": p["hullMass"], "journal": JOURNAL.get(key, key),
                "shields": p.get("baseShieldStrength", 0), "armour": p.get("baseArmour", 0),
                "reserve_fuel": p.get("reserveFuelCapacity", 0),
                "fighters": bool(p.get("fighterHangars")), "luxury": bool(p.get("luxuryCabins")),
                "core": slots["standard"],
                "hardpoints": [x["class"] if isinstance(x, dict) else x for x in slots["hardpoints"]],
                "hardpoint_only": {str(i): sorted(x.get("eligible", {})) for i, x in enumerate(slots["hardpoints"])
                                   if isinstance(x, dict)},
                "internal": internal,
                "bulkheads": [{"name": b["name"], "cost": b["cost"], "mass": b["mass"], "hullboost": b.get("hullboost", 0)}
                              for b in s["bulkheads"]],
                "defaults": {"core": core_defaults, "hardpoints": ids_of(d.get("hardpoints", []), "h"),
                             "internal": ids_of(d.get("internal", []), "i")},
            }
    try:
        rev = subprocess.run(["git", "-C", str(src), "log", "-1", "--format=%h %cs"], capture_output=True,
                             text=True).stdout.strip()
    except OSError:
        rev = ""
    # engineering: blueprints (effects per grade, materials) and which module types take them
    mods_dir = src / "modifications"
    bps = json.loads((mods_dir / "blueprints.json").read_text(encoding="utf-8"))
    per_grp = json.loads((mods_dir / "modules.json").read_text(encoding="utf-8"))
    methods = json.loads((mods_dir / "modifications.json").read_text(encoding="utf-8"))
    blueprints = {}
    for key, bp in bps.items():
        blueprints[key] = {"name": bp.get("name", key), "grades": {
            g: {"features": v.get("features", {}), "components": v.get("components", {})}
            for g, v in bp.get("grades", {}).items()}}
    by_grp, engineers = {}, {}
    for grp, info in per_grp.items():
        names = [b for b in info.get("blueprints", {}) if b in blueprints]
        if names:
            by_grp[grp] = names
            engineers[grp] = {b: {g: v.get("engineers", []) for g, v in info["blueprints"][b].get("grades", {}).items()}
                              for b in names}
    return {"source": f"EDCD/coriolis-data {rev}".strip(),
            "blueprints": blueprints, "blueprints_for": by_grp, "engineers": engineers,
            "methods": {k: v.get("method", "multiplicative") for k, v in methods.items()},
            "groups": {g: GROUP_NAMES.get(g, g.upper()) for g in sorted({m["grp"] for m in modules})},
            "modules": modules, "ships": ships}


if __name__ == "__main__":
    data = build(Path(sys.argv[1] if len(sys.argv) > 1 else "coriolis-data"))
    missing = [g for g in data["groups"] if g not in GROUP_NAMES]
    if missing:
        print("groups without a name:", missing)
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"{len(data['ships'])} ships, {len(data['modules'])} modules -> {OUT} ({OUT.stat().st_size // 1024} KB)")
