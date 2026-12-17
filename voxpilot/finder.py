"""Station finder: "navigator, find the nearest station with size 4 multi-cannons".

Searches Spansh (https://spansh.co.uk, the free galaxy database most Elite tools use),
sorted by distance from where you are now (read from Elite's journal on this PC).

PRIVACY: no audio ever reaches this module. What leaves your PC is only the search itself:
the item names/sizes you asked for and your current system name (or its coordinates).
Nothing is saved.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from . import net

SPANSH_URL = "https://spansh.co.uk/api/stations/search"
BODIES_URL = "https://spansh.co.uk/api/bodies/search"
SYSTEMS_URL = "https://spansh.co.uk/api/systems/search"
USER_AGENT = "VoxPilot (Elite voice commands; https://github.com/crocomiredev/VoxPilot)"

# ---- what you can ask for -----------------------------------------------------
# name -> (Spansh spellings, spoken synonyms, kind, sizes)
#   kind: "weapon" (hardpoint), "utility", "core", "optional"
MODULES = {
    "Multi-Cannon": (["Multi-Cannon", "Multi-cannon"],
                     ["multi cannon", "multicannon", "multi cannons", "gatling", "gatling gun", "gatlin", "gattling",
                      "minigun", "mini gun", "chain gun", "mc"], "weapon", (1, 4)),
    "Pulse Laser": (["Pulse Laser"], ["pulse laser", "pulse"], "weapon", (1, 4)),
    "Burst Laser": (["Burst Laser"], ["burst laser", "burst"], "weapon", (1, 4)),
    "Beam Laser": (["Beam Laser"], ["beam laser", "beam"], "weapon", (1, 4)),
    "Cannon": (["Cannon"], ["cannon", "cannons"], "weapon", (1, 4)),
    "Fragment Cannon": (["Fragment Cannon"], ["fragment cannon", "frag cannon", "frag", "shotgun"], "weapon", (1, 3)),
    "Plasma Accelerator": (["Plasma Accelerator"], ["plasma accelerator", "plasma"], "weapon", (2, 4)),
    "Rail Gun": (["Rail Gun", "Railgun"], ["rail gun", "railgun", "rails"], "weapon", (1, 2)),
    "Missile Rack": (["Missile Rack"], ["missile rack", "missiles", "dumbfire"], "weapon", (1, 3)),
    "Seeker Missile Rack": (["Seeker Missile Rack"], ["seeker missile", "seekers", "seeker"], "weapon", (1, 3)),
    "Torpedo Pylon": (["Torpedo Pylon"], ["torpedo", "torpedoes", "torpedo pylon"], "weapon", (1, 3)),
    "Mine Launcher": (["Mine Launcher"], ["mine launcher", "mines"], "weapon", (1, 2)),
    "Mining Laser": (["Mining Laser"], ["mining laser"], "weapon", (1, 2)),
    "Abrasion Blaster": (["Abrasion Blaster"], ["abrasion blaster"], "weapon", (1, 1)),
    "Seismic Charge Launcher": (["Seismic Charge Launcher"], ["seismic charge", "seismic"], "weapon", (2, 2)),
    "Sub-Surface Displacement Missile": (["Sub-Surface Displacement Missile"], ["displacement missile", "sub surface"],
                                         "weapon", (1, 2)),
    "Frame Shift Drive": (["Frame Shift Drive"], ["frame shift drive", "frame shift", "fsd", "f s d", "jump drive"],
                          "core", (2, 8)),
    # 2024+: Supercruise Overcharge drives, and the Mk II "Supercharge Optimised" one (8A only)
    "Frame Shift Drive (SCO)": (["Frame Shift Drive (SCO)"],
                                ["sco frame shift drive", "frame shift drive sco", "sco fsd", "fsd sco", "s c o fsd",
                                 "s c o frame shift drive", "s c o", "sco", "sco drive",
                                 "supercruise overcharge fsd", "supercruise overcharge frame shift drive",
                                 "supercruise overcharge", "overcharge fsd", "overcharge frame shift drive",
                                 "overcharged fsd", "overcharged frame shift drive"], "core", (2, 8)),
    "Mk II Supercharge Optimised Frame Shift Drive (SCO)": (
        ["Mk II Supercharge Optimised Frame Shift Drive (SCO)"],
        ["mk ii supercharge optimised frame shift drive", "mk ii supercharge optimized frame shift drive",
         "supercharge optimised frame shift drive", "supercharge optimized frame shift drive",
         "supercharge optimised fsd", "supercharge optimized fsd", "supercharge overdrive frame shift drive",
         "supercharge overdrive fsd", "supercharge overdrive", "supercharged frame shift drive", "supercharged fsd",
         "supercharge fsd", "supercharge frame shift drive", "mk ii sco", "mk 2 sco", "mark 2 sco", "mark ii sco",
         "mk 2 sco fsd", "mark 2 sco fsd", "mk ii fsd", "mk 2 fsd", "mark 2 fsd", "mark 2 frame shift drive",
         "mk 2 frame shift drive", "mark ii frame shift drive"], "core", (8, 8)),
    "Power Plant": (["Power Plant"], ["power plant", "powerplant", "reactor"], "core", (2, 8)),
    "Thrusters": (["Thrusters"], ["thrusters", "thruster", "engines"], "core", (2, 8)),
    "Power Distributor": (["Power Distributor"], ["power distributor", "distributor"], "core", (1, 8)),
    "Life Support": (["Life Support"], ["life support"], "core", (1, 8)),
    "Sensors": (["Sensors"], ["sensors", "sensor"], "core", (1, 8)),
    "Fuel Tank": (["Fuel Tank"], ["fuel tank"], "core", (1, 8)),
    "Fuel Scoop": (["Fuel Scoop"], ["fuel scoop", "scoop"], "optional", (1, 8)),
    "Shield Generator": (["Shield Generator"], ["shield generator", "shields", "shield"], "optional", (1, 8)),
    "Bi-Weave Shield Generator": (["Bi-Weave Shield Generator"], ["bi weave", "biweave", "bi weave shield"],
                                  "optional", (1, 8)),
    "Prismatic Shield Generator": (["Prismatic Shield Generator"], ["prismatic", "prismatic shield"], "optional",
                                   (1, 8)),
    "Shield Cell Bank": (["Shield Cell Bank"], ["shield cell bank", "shield cells", "scb", "s c b"], "optional", (1, 8)),
    "Cargo Rack": (["Cargo Rack"], ["cargo rack", "cargo racks"], "optional", (1, 8)),
    "Hull Reinforcement Package": (["Hull Reinforcement Package"], ["hull reinforcement", "hull reinforcements",
                                                                    "hrp"], "optional", (1, 5)),
    "Module Reinforcement Package": (["Module Reinforcement Package"], ["module reinforcement", "mrp"], "optional",
                                     (1, 5)),
    "Auto Field-Maintenance Unit": (["Auto Field-Maintenance Unit"], ["auto field maintenance", "afmu",
                                                                      "a f m u", "field maintenance"], "optional", (1, 8)),
    "Detailed Surface Scanner": (["Detailed Surface Scanner"], ["detailed surface scanner", "surface scanner",
                                                                "dss"], "optional", (1, 1)),
    "Fighter Hangar": (["Fighter Hangar"], ["fighter hangar", "fighter bay"], "optional", (5, 7)),
    "Planetary Vehicle Hangar": (["Planetary Vehicle Hangar"], ["vehicle hangar", "srv hangar", "srv bay"],
                                 "optional", (2, 6)),
    # 2026: the Rhino mining SRV needs a large hangar; the Nomad (a ship-launched vessel) a vessel hangar
    "Large Planetary Vehicle Hangar": (["Large Planetary Vehicle Hangar", "Mk II Large Planetary Vehicle Hangar"],
                                       ["large planetary vehicle hangar", "large vehicle hangar", "large srv hangar",
                                        "large srv bay", "rhino hangar", "rhino bay"], "optional", (1, 8)),
    "Vessel Hangar": (["Vessel Hangar", "Mk II Vessel Hangar"], ["vessel hangar", "vessel bay", "nomad hangar",
                                                                "nomad bay", "ship launched vessel hangar"],
                      "optional", (1, 8)),
    "Standard Docking Computer": (["Standard Docking Computer"], ["docking computer"], "optional", (1, 1)),
    "Advanced Docking Computer": (["Advanced Docking Computer"], ["advanced docking computer",
                                                                  "advanced docking"], "optional", (1, 1)),
    "Supercruise Assist": (["Supercruise Assist"], ["supercruise assist"], "optional", (1, 1)),
    "Refinery": (["Refinery"], ["refinery"], "optional", (1, 4)),
    "Collector Limpet Controller": (["Collector Limpet Controller"], ["collector limpet", "collector limpets",
                                                                      "collector"], "optional", (1, 7)),
    "Prospector Limpet Controller": (["Prospector Limpet Controller"], ["prospector limpet", "prospector"],
                                     "optional", (1, 7)),
    "Repair Limpet Controller": (["Repair Limpet Controller"], ["repair limpet"], "optional", (1, 7)),
    "Passenger Cabin": (["Economy Class Passenger Cabin", "Business Class Passenger Cabin",
                         "First Class Passenger Cabin", "Luxury Class Passenger Cabin"],
                        ["passenger cabin", "passenger cabins", "cabin"], "optional", (2, 6)),
    "Shield Booster": (["Shield Booster"], ["shield booster", "shield boosters", "booster", "boosters"], "utility",
                       (0, 0)),
    "Heat Sink Launcher": (["Heat Sink Launcher"], ["heat sink", "heat sinks", "heatsink"], "utility", (0, 0)),
    "Chaff Launcher": (["Chaff Launcher"], ["chaff"], "utility", (0, 0)),
    "Point Defence": (["Point Defence", "Point Defense"], ["point defence", "point defense"], "utility", (0, 0)),
    "Electronic Countermeasure": (["Electronic Countermeasure"], ["ecm", "electronic countermeasure"], "utility",
                                  (0, 0)),
    "Kill Warrant Scanner": (["Kill Warrant Scanner"], ["kill warrant scanner", "warrant scanner", "kws"], "utility",
                             (0, 0)),
    "Frame Shift Wake Scanner": (["Frame Shift Wake Scanner"], ["wake scanner"], "utility", (0, 0)),
    "Manifest Scanner": (["Cargo Scanner", "Manifest Scanner"], ["manifest scanner", "cargo scanner"], "utility",
                         (0, 0)),
    "Pulse Wave Analyser": (["Pulse Wave Analyser"], ["pulse wave", "pulse wave analyser", "pulse wave analyzer"],
                            "utility", (0, 0)),
    # Law & Disorder (Dec 2026). Several spellings each: Spansh's names for these aren't published yet.
    "Scanner Scrambler": (["Scanner Scrambler", "Scan Scrambler"],
                          ["scanner scrambler", "scan scrambler", "scrambler", "scanner jammer"], "utility", (0, 0)),
    "FSD Destabiliser Mine Launcher": (["FSD Destabiliser Mine Launcher"],
                                       ["fsd destabiliser mine launcher", "fsd destabilizer mine launcher",
                                        "destabiliser mine", "destabilizer mine", "fsd destabiliser", "fsd destabilizer",
                                        "frame shift drive destabiliser", "frame shift drive destabilizer",
                                        "destabiliser", "destabilizer", "fsd disruptor mine", "fsd mine",
                                        "mass lock mine", "mass lock device"], "weapon", (1, 3)),
    # the Copperhead's own modules (they only fit the Copperhead)
    "Manifest Scan Neutraliser": (["Manifest Scan Neutraliser", "Manifest Scan Neutralizer"],
                                  ["manifest scan neutraliser", "manifest scan neutralizer", "manifest neutraliser",
                                   "scan neutraliser", "cargo scan blocker"], "utility", (0, 0)),
    "Emissions Sink Stabiliser": (["Emissions Sink Stabiliser", "Emissions Sink Stabilizer"],
                                  ["emissions sink stabiliser", "emissions sink stabilizer", "emission sink",
                                   "sink stabiliser"], "utility", (0, 0)),
}
MODULE_NOTES = {
    "Scanner Scrambler": "The scanner scrambler is new with Law & Disorder: if nothing comes up, Spansh may not "
                         "list it yet.",
    "FSD Destabiliser Mine Launcher": "The FSD destabiliser mine launcher is new with Law & Disorder: if nothing "
                                      "comes up, Spansh may not list it yet.",
    "Manifest Scan Neutraliser": "This module only fits the Copperhead (ARX early access for now).",
    "Emissions Sink Stabiliser": "This module only fits the Copperhead (ARX early access for now).",
}


# ---- every other module: voxpilot/modules.json (EDCD's list, the names Spansh uses; tools/build_modules.py) --
def _module_data() -> list:
    try:
        from pathlib import Path
        return json.loads(Path(__file__).with_name("modules.json").read_text(encoding="utf-8"))["modules"]
    except (OSError, ValueError, KeyError):
        return []


# first words that don't name one module on their own
_GENERIC_FIRST = {"guardian", "enhanced", "advanced", "ax", "remote", "rapid", "long", "heavy", "high", "double",
                  "support", "extended", "balanced", "lightweight", "military", "mirrored", "reactive",
                  "reinforced", "planetary", "large", "standard", "economy", "business", "first", "luxury",
                  "operations", "rescue", "mining", "universal", "xeno", "frame", "shield", "fuel", "power",
                  "hull", "module", "auto", "detailed", "corrosion", "meta", "research", "recon", "decontamination",
                  "hatch", "collector", "prospector", "repair", "sub", "seeker", "missile", "pulse", "burst",
                  "beam", "plasma", "rail", "shock", "mine", "torpedo", "experimental", "caustic", "thargoid",
                  "shutdown", "electronic", "kill", "cargo", "manifest", "emissions", "scanner", "fsd", "far",
                  "force", "overloaded", "regenerative", "enduring", "exposing", "lockdown", "drag", "heat",
                  "enzyme", "concord", "basic", "intermediate", "frag", "fragment", "multi"}
_AMERICAN = {"optimised": "optimized", "stabiliser": "stabilizer", "neutraliser": "neutralizer",
             "analyser": "analyzer", "armour": "armor", "destabiliser": "destabilizer"}


def _n(text: str) -> str:                         # the same as _norm() below (defined later in this file)
    t = (text or "").lower().replace("-", " ").replace(",", " ")
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", t).split())


def _spoken_names(name: str) -> list:
    """Ways to say a module's name: its own words, and the usual shortenings (FSD, Mk 2, limpets, ...)."""
    base = _n(name)
    out = {base}
    if "(" in name:                                   # "Frame Shift Drive (SCO)" -> "sco frame shift drive"
        inner = _n(name[name.index("(") + 1:name.rindex(")")] if ")" in name else name[name.index("(") + 1:])
        rest = _n(re.sub(r"\(.*?\)", "", name))
        out |= {f"{inner} {rest}", f"{rest} {inner}"}
    for x in list(out):
        out.add(x.replace("frame shift drive", "fsd"))
        out.add(x.replace("multi cannon", "multicannon"))
        if "limpet controller" in x:
            out |= {x.replace("limpet controller", "limpet"), x.replace("limpet controller", "limpets")}
        if "passenger cabin" in x:
            out.add(x.replace("passenger cabin", "cabin"))
    for x in list(out):
        if re.search(r"\bmk ?ii\b", x):
            for say in ("mk 2", "mark 2", "mark ii", "mk2"):
                out.add(re.sub(r"\bmk ?ii\b", say, x))
            out.add(re.sub(r"\bmk ?ii\s*", "", x).strip())            # "gravity optimised thrusters"
    words = base.split()
    if len(words) >= 3 and words[0] not in _GENERIC_FIRST and not words[0].startswith(("mk", "mark")):
        for cut in (2, 1):                           # "cytoscrambler burst laser" -> "cytoscrambler"
            head = " ".join(words[:len(words) - cut])
            if len(head) >= 6:
                out.add(head)
    for x in list(out):
        y = x
        for uk, us in _AMERICAN.items():
            y = y.replace(uk, us)
        out.add(y)
    return sorted(out, key=len, reverse=True)


MODULE_GRADES: dict = {}        # MODULES key -> {size: {mount ("" if none): "ABCDE"}}
ARMOUR_SHIPS: dict = {}         # armor MODULES key -> the ships it's sold for
_DATA = _module_data()
_by_name = {m["name"].lower(): m for m in _DATA}
for _key, (_names, _syns, _kind, _sizes) in list(MODULES.items()):          # what the data knows about ours
    _hits = [_by_name[n.lower()] for n in _names if n.lower() in _by_name]
    if not _hits:
        continue
    _grades: dict = {}
    for _m in _hits:
        for _sz, _mounts in _m["sizes"].items():
            for _mt, _g in _mounts.items():
                _cur = _grades.setdefault(int(_sz), {}).setdefault(_mt, "")
                _grades[int(_sz)][_mt] = "".join(sorted(set(_cur + _g), key="ABCDEFGHI".index))
    MODULE_GRADES[_key] = _grades
    _kind2 = _hits[0]["kind"] if _hits[0]["kind"] != "armour" else "armour"
    _others = {x for k2, v2 in MODULES.items() if k2 != _key for x in v2[1]}
    _syns = list(_syns) + [x for n in [_key] + list(_names) for x in _spoken_names(n)
                           if x not in _syns and x not in _others]
    _sz = [s for s in _grades if s > 0] or [0]
    MODULES[_key] = (_names, _syns, _kind2, (min(_sz), max(_sz)) if _kind2 not in ("utility", "armour") else (0, 0))
_taken = {n.lower() for v in MODULES.values() for n in v[0]}
_said = {x for v in MODULES.values() for x in v[1]}
for _m in _DATA:                                                             # and everything else
    if _m["name"].lower() in _taken:
        continue
    _grades = {int(sz): dict(mt) for sz, mt in _m["sizes"].items()}
    _syns = [x for x in _spoken_names(_m["name"]) if x not in _said]
    _said |= set(_syns)
    _sz = [s for s in _grades if s > 0] or [0]
    MODULES[_m["name"]] = ([_m["name"]], _syns, _m["kind"],
                           (min(_sz), max(_sz)) if _m["kind"] not in ("utility", "armour") else (0, 0))
    MODULE_GRADES[_m["name"]] = _grades
    if _m.get("ships"):
        ARMOUR_SHIPS[_m["name"]] = list(_m["ships"])
del _by_name, _taken, _said


def module_grades(key: str, size: int | None = None, mount: str | None = None) -> str:
    """The grades a module comes in ("ABCDE"), for one size and mount if given."""
    g = MODULE_GRADES.get(key) or {}
    out = set()
    for sz, mounts in g.items():
        if size is not None and sz != size:
            continue
        for mt, grades in mounts.items():
            if mount and mt and mt != mount:
                continue
            out |= set(grades)
    return "".join(sorted(out, key="ABCDEFGHI".index))


def module_sizes(key: str, rating: str | None = None, mount: str | None = None) -> list:
    """The sizes a module comes in (with that grade and mount, if given)."""
    g = MODULE_GRADES.get(key)
    if not g:
        lo, hi = MODULES[key][3]
        return list(range(lo, hi + 1))
    return [sz for sz in sorted(g) if not rating or rating in module_grades(key, sz, mount)]

SHIPS = {
    "Sidewinder": ["sidewinder"], "Eagle": ["eagle"], "Hauler": ["hauler"], "Adder": ["adder"],
    "Viper MkIII": ["viper", "viper mark three", "viper mark 3"], "Viper MkIV": ["viper mark four", "viper mark 4"],
    "Cobra MkIII": ["cobra", "cobra mark three", "cobra mark 3"], "Cobra MkIV": ["cobra mark four", "cobra mark 4"],
    "Cobra MkV": ["cobra mark five", "cobra mark 5"], "Diamondback Scout": ["diamondback scout"],
    "Diamondback Explorer": ["diamondback explorer", "dbx", "diamondback"], "Imperial Courier": ["courier"],
    "Imperial Eagle": ["imperial eagle"], "Imperial Clipper": ["clipper", "imperial clipper"],
    "Imperial Cutter": ["cutter", "imperial cutter"], "Federal Dropship": ["dropship", "federal dropship"],
    "Federal Assault Ship": ["assault ship", "federal assault ship"], "Federal Gunship": ["gunship"],
    "Federal Corvette": ["corvette", "federal corvette"], "Asp Explorer": ["asp explorer", "asp"],
    "Asp Scout": ["asp scout"], "Vulture": ["vulture"], "Keelback": ["keelback"], "Type-6 Transporter": ["type 6"],
    "Type-7 Transporter": ["type 7"], "Type-8 Transporter": ["type 8"], "Type-9 Heavy": ["type 9"],
    "Type-10 Defender": ["type 10"], "Dolphin": ["dolphin"], "Orca": ["orca"], "Beluga Liner": ["beluga"],
    "Fer-de-Lance": ["fer de lance", "ferdelance", "fdl"], "Mamba": ["mamba"], "Krait MkII": ["krait",
                                                                                              "krait mark two"],
    "Krait Phantom": ["krait phantom", "phantom"], "Python": ["python"], "Python MkII": ["python mark two",
                                                                                      "python mark 2"],
    "Anaconda": ["anaconda", "conda"], "Alliance Chieftain": ["chieftain"], "Alliance Crusader": ["crusader"],
    "Alliance Challenger": ["challenger"], "Mandalay": ["mandalay"], "Corsair": ["corsair"],
    "Panther Clipper Mk II": ["panther clipper", "panther"], "Caspian Explorer": ["caspian"],
    "Type-11 Prospector": ["type 11", "type eleven", "prospector ship", "type 11 prospector"],
    "Kestrel Mk II": ["kestrel", "kestrel mark two", "kestrel mark 2"],
    "Lynx Highliner": ["lynx highliner", "lynx", "highliner"],
    "Anaconda Mk II": ["anaconda mark two", "anaconda mark 2", "anaconda mk 2", "anaconda mk two",
                       "conda mark two", "conda mark 2"],
    "Copperhead": ["copperhead", "copper head"],
}
# ships only in the Elite store (ARX early access) for now. The finder still searches shipyards (so it works
# the day they go on sale for credits) but says why nothing may come up.
STORE_SHIPS = {"Anaconda Mk II", "Copperhead"}


def ship_note(name: str) -> str:
    return (f"The {name} is ARX early access for now (Elite store), so shipyards may not sell it for credits yet. "
            "I searched anyway.")

# Fighters and SRVs aren't listed in station data: Elite sells them by rule, so VoxPilot searches for stations
# that match the rule (with outfitting). name -> (spoken synonyms, kind, rule)
VEHICLES = {
    "GU-97 Imperial Fighter": (["gu 97", "gu97", "imperial fighter", "imperial fighters", "gu ninety seven"],
                               "fighter", {"allegiance": ["Empire"]}),
    "F63 Condor": (["f63 condor", "f 63 condor", "condor", "condors", "federal fighter", "federal fighters"],
                   "fighter", {"allegiance": ["Federation"]}),
    "Taipan": (["taipan", "taipans", "type pan", "independent fighter"], "fighter",
               {"allegiance": ["Independent", "Alliance"]}),
    "XG7 Trident": (["xg7 trident", "xg 7 trident", "trident"], "fighter", {"broker": "Guardian"}),
    "XG8 Javelin": (["xg8 javelin", "xg 8 javelin", "javelin"], "fighter", {"broker": "Guardian"}),
    "XG9 Lance": (["xg9 lance", "xg 9 lance", "lance fighter", "guardian lance"], "fighter", {"broker": "Guardian"}),
    "Guardian fighter": (["guardian fighter", "guardian fighters"], "fighter", {"broker": "Guardian"}),
    "Scorpion SRV": (["scorpion srv", "scorpion s r v", "scorpion", "scorpions", "combat srv"], "srv",
                     {"economy": "Military"}),
    "Scarab SRV": (["scarab srv", "scarab s r v", "scarab", "scarabs"], "srv", {}),
    # not sold at stations yet (Elite store, ARX): the finder looks for the hangar they need
    "Rhino SRV": (["rhino srv", "rhino s r v", "rhino", "rhinos", "mining srv", "mining buggy", "surface mining vehicle"],
                  "srv", {"hangar": ["Large Planetary Vehicle Hangar", "Mk II Large Planetary Vehicle Hangar"], "store": True}),
    "Nomad": (["nomad", "nomads", "ship launched vessel", "ship launched vessels"], "vessel",
              {"hangar": ["Vessel Hangar", "Mk II Vessel Hangar"], "store": True}),
}
VEHICLE_NOTES = {
    "fighter": "Fighters are bought for your fighter hangar at stations with outfitting: GU-97 at Empire stations, "
               "the Condor at Federation stations, the Taipan at Independent and Alliance stations, and Guardian "
               "fighters (once unlocked) wherever there's a Guardian tech broker.",
    "srv": "SRVs come with a planetary vehicle hangar: the Scarab anywhere with outfitting, the Scorpion (Odyssey) "
           "at stations in military economies (and Jameson Memorial).",
}



def vehicle_note(name: str) -> str:
    """One short spoken line explaining which stations sell this fighter or SRV."""
    _syn, kind, rule = VEHICLES[name]
    if rule.get("store"):
        what = "a large planetary vehicle hangar" if kind == "srv" else "a vessel hangar"
        return (f"The {name.replace(' SRV', '')} isn't sold at stations yet: it comes from the Elite store. It launches "
                f"from {what}, so here's where to buy one.")
    plural = {"GU-97 Imperial Fighter": "GU-97s", "Scorpion SRV": "Scorpions", "Scarab SRV": "Scarabs",
              "Guardian fighter": "Guardian fighters"}.get(name, name + "s")
    if rule.get("allegiance"):
        return f"{plural} are sold at {' and '.join(rule['allegiance'])} stations with a fighter hangar in outfitting."
    if rule.get("broker"):
        return f"{plural} are fitted where there's a Guardian tech broker, once you've unlocked them."
    if rule.get("economy"):
        return f"{plural} need Odyssey and are sold at military economy stations with outfitting."
    return f"{plural} come with a planetary vehicle hangar, sold at stations with outfitting."


SERVICES = {
    "Material Trader": ["material trader", "mat trader", "materials trader"],
    "Technology Broker": ["technology broker", "tech broker"],
    "Interstellar Factors Contact": ["interstellar factors", "factors", "pay off my bounty", "pay my fines",
                                     "pay off my fines", "clear my bounty"],
    "Black Market": ["black market"],
    "Universal Cartographics": ["universal cartographics", "cartographics", "cartography", "exploration data",
                                "sell exploration data", "sell my data", "cash in exploration", "sell my scans"],
    "Shipyard": ["shipyard"], "Outfitting": ["outfitting"], "Market": ["market"],
    "Refuel": ["refuel", "fuel up"], "Repair": ["repair", "repairs", "get repaired", "fix the ship"],
    "Restock": ["restock", "rearm", "ammo", "reload"],
    "Fleet Carrier Administration": ["carrier administration"],
    "Vista Genomics": ["vista genomics", "genomics", "sell exobiology", "exobiology"],
    "Pioneer Supplies": ["pioneer supplies"], "Bartender": ["bartender"],
    # Law & Disorder (Dec 2026): ways to clear your record and notoriety
    "Record Cleaner": ["record cleaner", "record cleaners", "clean my record", "clear my record", "wipe my record",
                       "clear my notoriety", "remove my notoriety", "lower my notoriety", "clean record"],
    "Syndicate Administrator": ["syndicate administrator", "syndicate administrators", "syndicate admin"],
}
# Spansh may list a service under another spelling: all of these are searched for and accepted
SERVICE_VARIANTS = {
    "Record Cleaner": ["Record Cleaner", "Record Cleaners", "Records Cleaner", "Record Cleaner Contact"],
    "Syndicate Administrator": ["Syndicate Administrator", "Syndicate Administrators", "Syndicate Administration",
                                "Syndicate Administrator Contact"],
}
SERVICE_NOTES = {
    "Record Cleaner": "Record cleaners are new with Law & Disorder and are found in Criminal systems. They clear "
                      "a whole crime tier and everything below it, and can remove ship notoriety.",
    "Syndicate Administrator": "Syndicate administrators are new with Law & Disorder: they can clear your record.",
}
TRADER_KINDS = {"raw": "Raw", "encoded": "Encoded", "manufactured": "Manufactured", "data": "Encoded"}
BROKER_KINDS = {"guardian": "Guardian", "human": "Human"}

COMMODITIES = [
    "Tritium", "Gold", "Silver", "Palladium", "Platinum", "Painite", "Osmium", "Low Temperature Diamonds",
    "Void Opal", "Agronomic Treatment", "Bertrandite", "Indite", "Gallite", "Coltan", "Lithium Hydroxide", "Bauxite",
    "Water", "Food Cartridges", "Liquid oxygen", "Steel", "Aluminium", "Titanium", "Copper", "Polymers",
    "Semiconductors", "Superconductors", "Ceramic Composites", "CMM Composite", "Insulating Membrane",
    "Power Generators", "Water Purifiers", "Fruit and Vegetables", "Grain", "Biowaste", "Hydrogen Fuel", "Mineral Oil",
    "Tea", "Coffee", "Wine", "Beer", "Liquor", "Tobacco", "Imperial Slaves", "Battle Weapons", "Combat Stabilisers",
    "Narcotics", "Performance Enhancers", "Progenitor Cells", "Advanced Medicines", "Basic Medicines",
    "Building Fabricators", "Emergency Power Cells", "Survival Equipment", "Thermal Cooling Units", "Rhodplumsite",
    "Serendibite", "Monazite", "Musgravite", "Benitoite", "Grandidierite", "Alexandrite", "Bromellite", "Rutile",
    "Uraninite", "Lepidolite", "Cobalt", "Samarium", "Praseodymium", "Bismuth", "Lanthanum", "Thallium", "Thorium",
    "Hafnium 178", "Beryllium", "Gallium", "Indium", "Tantalum", "Uranium", "Lithium", "Methane Clathrate",
    "Methanol Monohydrate Crystals", "Haematite", "Pyrophyllite", "Moissanite", "Taaffeite", "Jadeite", "Cryolite",
    "Goslarite", "Steel", "Microbial Furnaces", "Robotics", "Auto-Fabricators", "Computer Components",
    "Medical Diagnostic Equipment", "Land Enrichment Systems", "Heliostatic Furnaces", "Explosives", "Pesticides",
]
COMMODITY_SYN = {"ltd": "Low Temperature Diamonds", "ltds": "Low Temperature Diamonds",
                 "low temp diamonds": "Low Temperature Diamonds", "void opals": "Void Opal", "opals": "Void Opal",
                 "lox": "Liquid oxygen", "liquid oxygen": "Liquid oxygen", "cmm": "CMM Composite",
                 "slaves": "Imperial Slaves", "fruit and veg": "Fruit and Vegetables", "hafnium": "Hafnium 178",
                 "meth": "Methanol Monohydrate Crystals", "ag treatment": "Agronomic Treatment",
                 "aluminum": "Aluminium", "fuel": "Hydrogen Fuel"}

# ships -> landing pad they need
LARGE_SHIPS = {"anaconda", "cutter", "federation_corvette", "type9", "type9_military", "belugaliner", "panthermkii",
               "orca", "type7", "empire_trader", "explorer_nx", "anacondamkii"}
SMALL_SHIPS = {"sidewinder", "eagle", "hauler", "adder", "viper", "viper_mkiv", "cobramkiii", "cobramkiv",
               "cobramkv", "empire_courier", "empire_eagle", "dolphin", "diamondback", "diamondbackxl", "vulture",
               "smallcombat01_nx"}


def pad_for_ship(kind: str | None) -> str | None:
    k = (kind or "").lower()
    if not k:
        return None
    return "L" if k in LARGE_SHIPS else "S" if k in SMALL_SHIPS else "M"


# ---- parsing what you said ----------------------------------------------------
NUM_WORDS = {"zero": 0, "one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
             "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000}
SIZE_WORDS = {"small": 1, "medium": 2, "large": 3, "huge": 4}
MOUNTS = {"fixed": "Fixed", "gimballed": "Gimballed", "gimbaled": "Gimballed", "gimbal": "Gimballed",
          "gimbals": "Gimballed", "turret": "Turreted", "turreted": "Turreted", "turrets": "Turreted"}
_POLITE = r"^(?:(?:please|okay|ok|hey|so|right|alright)\s+)*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
# always a station search
TRIGGER = re.compile(
    _POLITE + r"(?:find(?:\s+me|\s+us)?|search(?:\s+for)?|locate|look\s+for|look\s+up|hunt\s+down|track\s+down|"
    r"i'?m\s+looking\s+for|i\s+am\s+looking\s+for|we'?re\s+looking\s+for|"
    r"where\s+can\s+(?:i|we)\s+(?:buy|get|find|sell|pick\s+up|purchase|offload|unload|dump|cash\s+in|fit|install|"
    r"refuel|repair|rearm)|where\s+(?:do|does)\s+(?:they|anyone|someone)\s+(?:sell|buy)|who\s+(?:sells|buys|has)|"
    r"where\s+to\s+(?:buy|sell|get|find)|best\s+place\s+to\s+(?:buy|sell|get))\b")
# a search only if it isn't one of your commands ("navigator, show me the galaxy map" stays a command)
WEAK_TRIGGER = re.compile(
    _POLITE + r"(?:i\s+(?:need|want)(?:\s+to\s+(?:find|buy|get|sell))?|we\s+need(?:\s+to\s+(?:find|buy|get|sell))?|"
    r"get\s+(?:me|us)|show\s+me|tell\s+me|"
    r"where'?s|where\s+is|where\s+are|is\s+there|are\s+there|any|"
    r"(?:the\s+)?(?:nearest|closest)|anywhere)\b")
# "plot a course to ..." (strong: always a course request) / "go to the nearest one" (weak: only if it
# isn't one of your commands, so "computer, go to supercruise" still works)
PLOT_STRONG = re.compile(
    _POLITE + r"(?:(?:plot|set|lay\s+in|make|plan|chart|program|put\s+in|get)\s+(?:in\s+)?(?:a\s+|the\s+|our\s+|me\s+a\s+|us\s+a\s+)?"
    r"(?:course|route|path)(?:\s+(?:to|for|towards))?|set\s+course(?:\s+(?:to|for))?|"
    r"plot\s+(?:it|that|this|that\s+one|this\s+one|them|one)|plot\s+(?:the\s+)?(?:first|second|third|nearest|closest|farthest)|"
    r"(?:navigate|route|guide|direct|fly|take|bring|get)\s+(?:me|us)\s+(?:to|there|over\s+there|over\s+to)|"
    r"navigate\s+to|take\s+(?:me|us)\s+there|there|"
    r"(?:that|this)\s+(?:one|station|place)\s+(?:please|will\s+do|looks\s+good)?|"
    r"let'?s\s+go\s+(?:with|to)|i'?ll\s+(?:take|go\s+with)|i\s+will\s+take|go\s+with)\b")
PLOT_WEAK = re.compile(_POLITE + r"(?:let's\s+)?(?:go|head|fly|jump|move|warp)\s+(?:over\s+)?(?:to|there|for)\b")
# right after results, "the second one" / "number three" / "the closest one" alone means plot a course
PLOT_BARE = re.compile(r"^(?:the\s+)?(?:first|second|third|fourth|fifth|1st|2nd|3rd|4th|5th|last|nearest|closest|"
                       r"farthest|furthest|top)\s*(?:one|station|result|option|closest|nearest|farthest)?(?:\s+please)?$"
                       r"|^(?:number|result|option|station)\s+\w+(?:\s+please)?$")
ORDINALS = {"first": 1, "1st": 1, "top": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4,
            "fifth": 5, "5th": 5, "sixth": 6, "6th": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10}
NEAREST = {"nearest", "closest"}
FARTHEST = {"farthest", "furthest", "last"}
PLOT_FILLER = {"the", "a", "an", "to", "for", "that", "this", "station", "stations", "result", "results", "one", "ones",
               "please", "system", "port", "starport", "there", "it", "on", "list", "in", "of", "from"}


def _norm(text: str) -> str:
    t = (text or "").lower().replace("-", " ").replace(",", " ")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return " ".join(t.split())


def _words_to_numbers(t: str) -> str:
    """'four a' -> '4 a', 'fifty light years' -> '50 light years', 'one hundred' -> '100'.
    'to'/'too'/'for' only count as numbers straight after size/class/slot/rated."""
    out, acc = [], None
    for w in t.split():
        homophone = w in ("to", "too", "for")
        if w in NUM_WORDS and (not homophone or (acc is None and out and out[-1] in ("size", "class", "slot",
                                                                                     "rated", "grade"))):
            v = NUM_WORDS[w]
            if acc is None:
                acc = v
            elif v in (100, 1000):
                acc *= v                                   # "one hundred"
            elif v < 10 and acc >= 20 and acc % 10 == 0:
                acc += v                                   # "twenty one" -> 21
            elif v < 100 and acc >= 100 and acc % 100 == 0:
                acc += v                                   # "one hundred fifty" -> 150
            else:                                          # "three five nine" -> 3 5 9
                out.append(str(acc))
                acc = v
            continue
        if acc is not None:
            out.append(str(acc))
            acc = None
        out.append(w)
    if acc is not None:
        out.append(str(acc))
    return " ".join(out)


@dataclass
class Query:
    module: str | None = None          # MODULES key
    size: int | None = None
    rating: str | None = None
    mount: str | None = None
    ship: str | None = None            # SHIPS key (for sale)
    vehicle: str | None = None         # VEHICLES key (fighter or SRV for your vehicle bay)
    services: list = field(default_factory=list)
    trader: str | None = None          # Raw / Encoded / Manufactured
    broker: str | None = None          # Guardian / Human
    commodity: str | None = None
    selling: bool = False              # you want to sell the commodity (needs demand)
    max_ly: float | None = None
    pad: str | None = None             # S/M/L you asked for (else from your ship)
    carriers: bool = False             # include fleet carriers
    notes: list = field(default_factory=list)
    label: str = ""                    # how to describe a search VoxPilot built (e.g. a whole loadout)
    best_price: bool = False           # sort by price (best first) instead of distance
    for_ship: str | None = None        # armor: the ship it's for

    def empty(self) -> bool:
        return not (self.module or self.ship or self.vehicle or self.services or self.trader or self.broker
                    or self.commodity)

    def describe(self) -> str:
        if self.label:
            return self.label
        bits = []
        if self.module:
            size = f"size {self.size}" if self.size is not None and MODULES[self.module][2] not in ("utility",
                                                                                                    "armour") else ""
            rating = self.rating or ""
            cls = f"{self.size}{rating}" if self.size is not None and rating else (size or (f"{rating}-rated"
                                                                                           if rating else ""))
            bits.append(" ".join(x for x in (cls, (self.mount or "").lower(), self.module) if x)
                        + (f" for the {self.for_ship}" if self.for_ship else ""))
        if self.ship:
            bits.append(("an " if self.ship[0] in "AEIOU" else "a ") + f"{self.ship} for sale")
        if self.vehicle:
            if VEHICLES[self.vehicle][2].get("store"):
                bits.append(f"a hangar for the {self.vehicle}")
            else:
                bits.append(f"the {self.vehicle} for your vehicle bay")
        if self.trader:
            bits.append(("an " if self.trader[0] in "AEIOU" else "a ") + f"{self.trader.lower()} material trader")
        if self.broker:
            bits.append(f"a {self.broker.lower()} tech broker")
        for s in self.services:
            if s not in ("Material Trader", "Technology Broker") or not (self.trader or self.broker):
                bits.append(s.lower() if s not in ("Interstellar Factors Contact",) else "interstellar factors")
        if self.commodity:
            bits.append(("a market buying " if self.selling else "") + self.commodity +
                        ("" if self.selling else " for sale"))
        return " and ".join(bits) or "anything"


# Windows Speech: free dictation is only allowed after one of these openers, so it never competes with
# your commands (see engines/windows_engine.py).
SAPI_SEARCH_HEADS = [
    "find", "find me", "find us", "find the nearest", "find the closest", "find a station with",
    "find the nearest station with", "find the nearest station that sells", "search for", "locate", "look for",
    "look up", "where can I buy", "where can I sell", "where can I get", "where can I find", "where can we buy",
    "where can we sell", "where can I offload", "where can I fit", "who sells", "who buys", "I'm looking for",
    "I need", "we need", "is there a", "is there an", "nearest", "closest", "take me to the nearest",
    "take me to the closest", "get me to the nearest", "plot a course to the nearest", "plot a course to the closest",
]
SAPI_PLOT_HEADS = [
    "plot a course", "plot a course to", "plot a route to", "set a course for", "set course for", "set course to",
    "lay in a course to", "lay in a course for", "route me to", "take me to", "take us to", "navigate to",
    "plot it", "plot that", "plot that one", "take me there", "let's go with", "I'll take", "go with",
]
SAPI_PLOT_TARGETS = [
    "the nearest station", "the closest station", "the nearest one", "the closest one", "the nearest result",
    "the closest result", "the first one", "the second one", "the third one", "the fourth one", "the fifth one",
    "the farthest one", "the last one", "the second closest one", "the third closest one", "result number one",
    "result number two", "result number three", "result number four", "result number five", "number one",
    "number two", "number three", "number four", "number five", "it", "there", "that one",
]


def sapi_item_phrases() -> list[str]:
    """Everything the finder can look for, as fixed phrases for Windows Speech (far more accurate than
    dictation for Elite names)."""
    out = set()
    for _key, (_names, syns, _kind, _sizes) in MODULES.items():
        out.update(s for s in syns if len(s) > 2)
        out.update(s + "s" for s in syns if len(s) > 3 and not s.endswith("s"))
    for syns in SHIPS.values():
        out.update(syns)
        out.update("a " + s for s in syns)
        out.update("an " + s for s in syns if s[0] in "aeiou")
    for syns, _kind, _rule in VEHICLES.values():
        out.update(syns)
        out.update("a " + v for v in syns)
        out.update("an " + v for v in syns if v[0] in "aeiou")
    for syns in SERVICES.values():
        out.update(syns)
    for k in TRADER_KINDS:
        out.add(f"{k} material trader")
    for k in BROKER_KINDS:
        out.add(f"{k} tech broker")
        out.add(f"{k} technology broker")
    out.update(c.lower() for c in COMMODITIES)
    out.update(COMMODITY_SYN)
    return sorted(p for p in out if "|" not in p and p.strip())


# ---- autofill for the search box ----------------------------------------------------
@dataclass
class Suggestion:
    label: str      # shown in the list
    text: str       # what goes in the search box
    hint: str       # module, ship for sale, fighter, ...


_CATALOGUE: list | None = None


def _catalogue() -> list:
    """(label, hint, keys) for everything the finder understands."""
    global _CATALOGUE
    if _CATALOGUE is None:
        cat = []
        for key, (_n, syns, _kind, _sizes) in MODULES.items():
            cat.append((key, "module", [key.lower()] + [x for x in syns if "|" not in x]))
        for key, syns in SHIPS.items():
            cat.append((key, "ship for sale", [key.lower()] + list(syns)))
        for key, (syns, kind, _rule) in VEHICLES.items():
            cat.append((key, {"fighter": "fighter for your hangar", "vessel": "ship-launched vessel"}.get(
                kind, "SRV for your vehicle bay"),
                        [key.lower()] + list(syns)))
        for key, syns in SERVICES.items():
            cat.append((key, "service", [key.lower()] + list(syns)))
        for k in TRADER_KINDS:
            cat.append((f"{k.title()} Material Trader", "service", [f"{k} material trader", f"{k} trader"]))
        for k in BROKER_KINDS:
            cat.append((f"{k.title()} Tech Broker", "service", [f"{k} tech broker", f"{k} technology broker"]))
        syn_by = {}
        for syn, name in COMMODITY_SYN.items():
            syn_by.setdefault(name, []).append(syn)
        for c in COMMODITIES:
            keys = [c.lower()] + syn_by.get(c, [])
            cat.append((c, "commodity to buy", keys))
            cat.append((f"sell {c}", "commodity to sell", ["sell " + k for k in keys]))
        cat += [("with a large pad", "filter", ["with a large pad", "large pad"]),
                ("with a medium pad", "filter", ["with a medium pad", "medium pad"]),
                ("within 50 ly", "filter", ["within 50 ly", "within 50 light years"]),
                ("including fleet carriers", "filter", ["including fleet carriers", "fleet carriers"])]
        _CATALOGUE = cat
    return _CATALOGUE


def _score(frag: str, keys: list) -> tuple[int, str]:
    """(how well, which name matched)."""
    best, via = 0, ""
    fw = frag.split()
    for k in keys:
        sc = 0
        if k == frag:
            sc = 5                                 # exactly a name ("sco"): before longer ones ("scoop")
        elif k.startswith(frag):
            sc = 4 if len(k) - len(frag) < 3 and len(frag) >= 3 else 3
        else:
            kw = k.split()
            if fw and len(fw) <= len(kw) and any(all(a.startswith(b) for a, b in zip(kw[i:], fw))
                                                 for i in range(len(kw) - len(fw) + 1)):
                sc = 2
            elif len(frag) >= 4 and frag in k:
                sc = 1
        if sc > best:
            best, via = sc, k
    return best, via


_POPULAR = {"Frame Shift Drive", "Multi-Cannon", "Shield Generator", "Power Plant", "Thrusters", "Fuel Scoop",
            "Power Distributor", "Material Trader", "Interstellar Factors Contact", "Shipyard", "Painite",
            "Low Temperature Diamonds", "Tritium", "Anaconda", "Python", "Krait MkII", "Taipan", "Scarab SRV"}
_SIZE_LEAD = re.compile(r"\b(size|class) ?\d|\b\d ?slot\b|\b\d[a-e]\b|\b[a-e] ?rated\b|\bgrade\b")


def _range(xs: list) -> str:
    xs = list(xs)
    if not xs:
        return ""
    return xs[0] if len(xs) == 1 else (f"{xs[0]}–{xs[-1]}" if len(xs) > 2 else f"{xs[0]}, {xs[1]}")


def module_hint(key: str) -> str:
    """'sizes 2–8 · grades A–E' for a module (what the autofill shows next to it)."""
    kind = MODULES[key][2]
    if kind == "armour":
        ships = ARMOUR_SHIPS.get(key) or []
        return f"armor for {len(ships)} ships" if len(ships) > 1 else (f"armor for the {ships[0]}" if ships else "armor")
    grades = module_grades(key)
    bits = []
    if kind not in ("utility",):
        sizes = [str(x) for x in module_sizes(key) if x > 0]
        if sizes:
            bits.append(("size " if len(sizes) == 1 else "sizes ") + _range(sizes))
    if grades:
        bits.append(("grade " if len(grades) == 1 else "grades ") + _range(list(grades)))
    return " · ".join(bits)


_LEAD_TOKENS = [
    (re.compile(r"(?:^|\s)(?:size|class)\s*(\d)$", re.I), "size"),
    (re.compile(r"(?:^|\s)(\d)\s*([a-i])$", re.I), "both"),
    (re.compile(r"(?:^|\s)(\d)$"), "size"),
    (re.compile(r"(?:^|\s)([a-i])[\s-]rated$", re.I), "grade"),
    (re.compile(r"(?:^|\s)(?:grade|rated|rating)\s*([a-i])$", re.I), "grade"),
    (re.compile(r"(?:^|\s)(fixed|gimballed|gimbaled|gimbal|turreted|turret)$", re.I), "mount"),
]


def _lead_parts(lead: str) -> tuple[str, int | None, str | None, str | None]:
    """Split what's typed before the module: ("find the nearest", 5, "A", "Gimballed") from
    "find the nearest 5A gimballed". Only the size, grade and mount right before the module count."""
    size = grade = mount = None
    rest = lead.strip()
    for _ in range(4):
        for rx, what in _LEAD_TOKENS:
            m = rx.search(rest)
            if not m:
                continue
            if what == "size" and size is None:
                size = int(m.group(1))
            elif what == "both" and size is None and grade is None:
                size, grade = int(m.group(1)), m.group(2).upper()
            elif what == "grade" and grade is None:
                grade = m.group(1).upper()
            elif what == "mount" and mount is None:
                mount = MOUNTS[m.group(1).lower()]
            else:
                continue
            rest = rest[:m.start()].strip()
            break
        else:
            break
    return rest, size, grade, mount


def module_variants(key: str, size: int | None = None, grade: str | None = None, mount: str | None = None,
                    best_only: bool = False) -> list[str]:
    """The size-and-grade forms of a module that really exist, as you'd type them: "5A Frame Shift Drive (SCO)",
    "3C Gimballed Multi-Cannon", "A-rated Shield Booster". best_only: one per size (its best grade)."""
    kind = MODULES[key][2]
    if kind == "armour" or not MODULE_GRADES.get(key):
        return []
    mt = f"{mount} " if mount and kind == "weapon" else ""
    if kind == "utility":
        grades = module_grades(key)
        if len(grades) < 2 and not grade:
            return []
        return [f"{g}-rated {key}" for g in grades if not grade or g == grade]
    out = []
    for sz in module_sizes(key, mount=mount if kind == "weapon" else None):
        if sz <= 0 or (size is not None and sz != size):
            continue
        grades = module_grades(key, sz, mount if kind == "weapon" else None)
        if grade:
            grades = grade if grade in grades else ""
        for g in (grades[:1] if best_only else grades):
            out.append(f"{sz}{g} {mt}{key}")
    return out


def suggestions(text: str, limit: int = 8) -> list[Suggestion]:
    """What to offer while someone types in the search box: the end of what they typed is completed to a
    module, ship, fighter or SRV, service, commodity or filter; the start ("5A ", "where can I sell ") is kept.
    Modules come with the sizes and grades they're really sold in: "5A Frame Shift Drive (SCO)"."""
    raw = text.rstrip()
    if not raw or text.endswith("  "):
        return []
    words = raw.split(" ")
    low = [w.lower() for w in words]
    for i in range(len(words)):                  # longest typed tail that matches something
        frag = " ".join(low[i:]).strip()
        if len(frag) < 2:
            continue
        lead = " ".join(words[:i]).strip()
        lead_low = lead.lower()
        rest, size, grade, mount = _lead_parts(lead)
        sized = size is not None or grade is not None or mount is not None or bool(_SIZE_LEAD.search(lead_low))
        selling = bool(re.search(r"\bsell\b", lead_low))
        found = []
        for label, hint, keys in _catalogue():
            if hint == "commodity to sell" and (selling or lead):
                continue                         # "sell" already typed, or mid-sentence: plain names
            if sized and hint != "module":
                continue
            sc, via = _score(frag, keys)
            if sc:
                if via and via != label.lower() and not via.startswith("sell ") and via not in label.lower():
                    hint = f"{hint} · {via}"     # say why "gat" offered Multi-Cannon
                found.append((-sc, label not in _POPULAR, len(label), label, hint))
        if not found:
            continue
        found.sort()
        out, seen = [], set()

        def add(label, text, hint):
            if text.lower() not in seen and len(out) < limit:
                seen.add(text.lower())
                out.append(Suggestion(label, text, hint))
        if size is not None or grade is not None or mount is not None:
            # "5A fr…" / "size 5 sco" / "gimballed multi": only what really comes like that, each grade
            for _sc, _pop, _ln, label, hint in found:
                if label not in MODULES:
                    continue
                kind = MODULES[label][2]
                if (size is not None and kind in ("utility", "armour")) or (mount and kind != "weapon"):
                    continue                     # no sizes / not a weapon: not what was typed
                for v in module_variants(label, size, grade, mount):
                    add(v, (rest + " " + v).strip(), "module · " + module_hint(label))
            if out:
                return out
            continue                             # nothing comes in that size/grade: try a shorter tail
        for _sc, _pop, _ln, label, hint in found:
            if label in MODULES and hint.startswith("module"):
                extra = module_hint(label)
                hint = hint + (" · " + extra if extra else "")
            add(label, (lead + " " + label).strip(), hint)
        top = found[0]
        if top[3] in MODULES and -top[0] >= 3:   # a clear match: its sizes, each with its best grade
            for v in module_variants(top[3], best_only=True):
                add(v, (lead + " " + v).strip(), "module · " + module_hint(top[3]))
        return out
    return []


SAPI_SIZES = ([f"size {w}" for w in ("one", "two", "three", "four", "five", "six", "seven", "eight")]
              + [f"class {w}" for w in ("one", "two", "three", "four", "five", "six", "seven", "eight")]
              + [f"{w} slot" for w in ("one", "two", "three", "four", "five", "six", "seven", "eight")]
              + [f"{w} {r}" for w in ("one", "two", "three", "four", "five", "six", "seven", "eight")
                 for r in ("a", "b", "c", "d", "e")]
              + ["a small", "a medium", "a large", "a huge", "small", "medium", "large", "huge", "a", "an", "some"])
SAPI_MOUNTS = ["fixed", "gimballed", "turreted"]


def is_search(rest: str) -> bool:
    return bool(TRIGGER.match(_norm(rest)))


def is_weak_search(rest: str) -> bool:
    """'I need a material trader', 'nearest interstellar factors', 'is there a shipyard nearby': a search,
    but only when it names something to look for (and isn't one of your commands)."""
    t = _norm(rest)
    return bool(WEAK_TRIGGER.match(t)) and not parse(t).empty()


def plot_course_target(rest: str):
    """Understand a course request about the last search results.
    Returns (target, strong) or None. target: 1-based position (-1 = farthest) or a station/system name.
      "plot a course to the nearest station"      -> (1, True)
      "plot a course to the second closest one"   -> (2, True)
      "plot a course to the farthest result"      -> (-1, True)
      "plot a course to result number 3"          -> (3, True)
      "plot a course to Jameson Memorial"         -> ("jameson memorial", True)
      "go to the closest one"                     -> (1, False)"""
    t = _norm(rest)
    m = PLOT_STRONG.match(t)
    strong = bool(m)
    if not m:
        m = PLOT_WEAK.match(t)
        if not m:
            return None
    tail = t[m.end():].strip()
    if not tail and m.group(0).split()[-1] in ("first", "second", "third", "nearest", "closest", "farthest"):
        tail = m.group(0).split()[-1]          # "plot the second" -> "second"
    words = tail.split()
    num = _words_to_numbers(tail)
    # "take me to the nearest material trader": search for it, then plot the nearest
    if not any(w in ORDINALS for w in words) and not re.search(r"\b(number|result|option)\s+\d", num):
        if not parse(tail).empty():
            return ("search", tail), strong
    n = re.search(r"\b(?:number|result|station|option|no)\s+(\d+)\b", num)
    if n:
        return int(n.group(1)), strong
    pos = next((ORDINALS[w] for w in words if w in ORDINALS), None)
    if any(w in FARTHEST for w in words):
        return (-pos if pos else -1), strong       # "second farthest" -> -2
    if pos is not None:
        return pos, strong                         # "second", "second closest"
    if any(w in NEAREST for w in words):
        return 1, strong
    name = " ".join(w for w in words if w not in PLOT_FILLER)
    if not name:
        return 1, strong                           # "plot a course there", "plot a course"
    if not strong:
        return None                                # "go to supercruise" is a command, not a course
    return tail, strong


def bare_plot(rest: str):
    """Right after results: "the second one", "number three", "the closest one" -> position, else None."""
    t = _norm(rest)
    if not PLOT_BARE.match(t):
        return None
    r = plot_course_target("plot a course to " + t)
    return r[0] if r and not isinstance(r[0], tuple) else None


def incomplete(text: str) -> bool:
    """A search that stopped before saying what to look for ("find the nearest station with ...")."""
    return parse(text).empty()


def plot_request(rest: str):
    """Compatibility: the target of a course request, or None."""
    r = plot_course_target(rest)
    return r[0] if r and not isinstance(r[0], tuple) else None


def pick_station(stations: list, target):
    """The station a course request means. target: 1-based position, -N from the far end, or a name."""
    if not stations:
        return None
    if isinstance(target, int):
        i = target - 1 if target > 0 else len(stations) + target
        return stations[i] if 0 <= i < len(stations) else None
    import difflib
    squash = lambda x: re.sub(r"[^a-z0-9]", "", _words_to_numbers(_norm(x)))
    want = squash(" ".join(w for w in _norm(target).split() if w not in PLOT_FILLER))
    if not want:
        return stations[0]
    best, score = None, 0.0
    for s in stations:
        for cand in (s.name, s.system, f"{s.name} {s.system}"):
            c = squash(cand)
            r = 1.0 if c == want else 0.95 if (want in c or c in want) and len(want) >= 4 else \
                difflib.SequenceMatcher(None, want, c).ratio()
            if r > score:
                best, score = s, r
    return best if score >= 0.72 else None


def _find_phrase(t: str, table: dict) -> tuple[str | None, str]:
    """Longest synonym found in t. Returns (key, t with it removed)."""
    best, best_len, best_syn = None, 0, ""
    for key, syns in table.items():
        for s in syns:
            if len(s) > best_len and re.search(rf"\b{re.escape(s)}(?:s|es)?\b", t):   # plurals too
                best, best_len, best_syn = key, len(s), s
    if best:
        t = re.sub(rf"\b{re.escape(best_syn)}(?:s|es)?\b", " ", t, count=1)
    return best, " ".join(t.split())


def _phrase_len(t: str, table: dict) -> int:
    """Length of the longest synonym from `table` found in t (0 if none)."""
    return max((len(s) for syns in table.values() for s in syns
                if re.search(rf"\b{re.escape(s)}(?:s|es)?\b", t)), default=0)


def parse(text: str) -> Query:
    """Understand a spoken or typed search. Unknown words are ignored."""
    import difflib
    from .vocab import elite_fix
    q = Query()
    text = elite_fix(_norm(text))
    t = _words_to_numbers(text)
    # "Mk II vessel hangar" / "Mk 2 large vehicle hangar": the Mk II isn't a size (both marks are searched anyway)
    t = re.sub(r"\b(?:mk|mark)\s*(?:ii|2|two)\s+(?=(?:vessel|large|planetary))", "", t)
    t = TRIGGER.sub("", t).strip()
    t = WEAK_TRIGGER.sub("", t).strip()
    selling = bool(re.search(r"^sell\b|\b(where can (i|we) (sell|offload|unload|dump|cash in)|i want to sell|i need to sell|"
                             r"we need to sell|to sell|sell my|sell our|offload|unload|buys|buying|who buys|"
                             r"demand for|high demand|best price for)\b", _norm(text)))
    # distance limit
    m = re.search(r"\bwithin (\d+(?:\.\d+)?) ?(?:light years?|ly|lightyears?)\b", t)
    if m:
        q.max_ly = float(m.group(1))
        t = t.replace(m.group(0), " ")
    # pads / carriers
    if re.search(r"\blarge (landing )?pads?\b", t):
        q.pad = "L"
        t = re.sub(r"\blarge (landing )?pads?\b", " ", t)
    elif re.search(r"\bmedium (landing )?pads?\b", t):
        q.pad = "M"
        t = re.sub(r"\bmedium (landing )?pads?\b", " ", t)
    if re.search(r"\b(fleet )?carriers?\b", t) and not re.search(r"\bno (fleet )?carriers?\b|\bnot a carrier", t):
        q.carriers = True
    # services (before modules: "shipyard" vs ship names; traders)
    m = re.search(r"\b(raw|encoded|manufactured|data)\b(?: material)? trader", t)
    if m:
        q.trader = TRADER_KINDS[m.group(1)]
        q.services.append("Material Trader")
        t = t.replace(m.group(0), " ")
    m = re.search(r"\b(guardian|human)\b (?:tech(?:nology)?) broker", t)
    if m:
        q.broker = BROKER_KINDS[m.group(1)]
        q.services.append("Technology Broker")
        t = t.replace(m.group(0), " ")
    mod_table = {k: v[1] for k, v in MODULES.items()}
    held = ""
    if _phrase_len(t, mod_table) > _phrase_len(t, SERVICES):       # e.g. "repair limpet controller"
        best = max((s for syns in mod_table.values() for s in syns
                    if re.search(rf"\b{re.escape(s)}(?:s|es)?\b", t)), key=len)
        if any(re.search(rf"\b{re.escape(x)}\b", best) for syns in SERVICES.values() for x in syns):
            held = best                                              # keep it out of the service search
            t = " ".join(re.sub(rf"\b{re.escape(best)}(?:s|es)?\b", " ", t, count=1).split())
    while True:
        svc, t2 = _find_phrase(t, SERVICES)
        if not svc:
            break
        if svc not in q.services:
            q.services.append(svc)
            if svc in SERVICE_NOTES:
                q.notes.append(SERVICE_NOTES[svc])
        t = t2
    if held:
        t = f"{t} {held}".strip()
    # fighter or SRV for your vehicle bay
    veh, t2 = _find_phrase(t, {k: v[0] for k, v in VEHICLES.items()})
    # "guardian fighter hangar" is the module, "a taipan for my fighter bay" is the fighter
    if veh and not (veh == "Guardian fighter" and re.search(r"\bhangars?\b", t2)):
        q.vehicle, t = veh, t2
        q.notes.append(vehicle_note(veh))
        _check_sizes(q)
        return q
    # module
    # "type 11 prospector" is a ship, not the prospector limpet controller: the longer match wins
    if _phrase_len(t, SHIPS) > _phrase_len(t, mod_table):
        mod = None
    else:
        mod, t = _find_phrase(t, mod_table)
    if mod:
        q.module = mod
        if mod in MODULE_NOTES:
            q.notes.append(MODULE_NOTES[mod])
        if MODULES[mod][2] == "armour":                    # "military grade composite for my anaconda"
            ship, t = _find_phrase(t, SHIPS)
            if ship:
                q.for_ship = ship
    # ship for sale (only when no module: "python" could also be noise)
    if not mod:
        ship, t2 = _find_phrase(t, SHIPS)
        if ship and (re.search(r"\b(buy|sale|sells?|shipyard|selling)\b", _norm(text)) or not q.services):
            q.ship = ship
            t = t2
            if ship in STORE_SHIPS:
                q.notes.append(ship_note(ship))
            if "Shipyard" in q.services:
                q.services.remove("Shipyard")
    # commodity
    if not (q.module or q.ship):
        found = None
        for syn, name in COMMODITY_SYN.items():
            if re.search(rf"\b{re.escape(syn)}\b", t):
                found = name
                break
        if not found:
            for name in sorted(COMMODITIES, key=len, reverse=True):
                if re.search(rf"\b{re.escape(_norm(name))}s?\b", t):
                    found = name
                    break
        if not found and t and not q.services:  # fuzzy, for mis-heard names
            words = [w for w in t.split() if len(w) > 3 and w not in ("station", "nearest", "closest", "with",
                                                                      "that", "sells", "where")]
            lower = {c.lower(): c for c in COMMODITIES}
            for w in words:
                hit = difflib.get_close_matches(w, list(lower), n=1, cutoff=0.85)
                if hit:
                    found = lower[hit[0]]
                    break
        if found:
            q.commodity = found
            q.selling = selling
    # mount, size, rating
    for w, mount in MOUNTS.items():
        if re.search(rf"\b{w}\b", t):
            q.mount = mount
            break
    m = (re.search(r"\b(?:size|class|slot)\s*(\d)\b", t) or re.search(r"\b(\d)\s*(?:slot|size|class)\b", t)
         or re.search(r"\b(\d)\s*([a-i])\b", t) or re.search(r"\b(\d)([a-i])\b", t)
         or re.search(r"\b(\d)\b", t))
    if m:
        q.size = int(m.group(1))
    else:
        for w, v in SIZE_WORDS.items():
            if re.search(rf"\b{w}\b", t) and not re.search(rf"\b{w} (landing )?pads?\b", t):
                q.size = v
                break
    m = (re.search(r"\b\d\s*([abcde])\b(?!\s*(?:rated))", t) or re.search(r"\b\d([a-i])\b", t)
         or re.search(r"\b(?:rated|rating|grade)\s+([abcde])\b", t) or re.search(r"\b([abcde])\s+(?:rated|grade)\b", t))
    if m:
        q.rating = m.group(1).upper()
    _check_sizes(q)
    return q


def _check_sizes(q: Query):
    if not q.module:
        if q.size is not None and not q.commodity:
            q.size = None
        return
    kind = MODULES[q.module][2]
    plural = q.module + ("s" if not q.module.endswith("s") else "")
    if q.mount and kind != "weapon":
        q.mount = None
    if kind in ("utility", "armour"):
        q.size = None
    else:
        sizes = module_sizes(q.module, mount=q.mount) or module_sizes(q.module)
        if q.size is not None and sizes and q.size not in sizes:
            nearest = min(sizes, key=lambda s: (abs(s - q.size), -s))
            span = f"size {sizes[0]}" if len(sizes) == 1 else (
                f"sizes {sizes[0]} to {sizes[-1]}" if sizes == list(range(sizes[0], sizes[-1] + 1))
                else "sizes " + ", ".join(map(str, sizes[:-1])) + f" and {sizes[-1]}")
            subject = f"The {q.module} only comes" if q.module.endswith(")") else f"{plural} only come"
            q.notes.append(f"{subject} in {span}, so I searched for size {nearest}"
                           + (", huge." if kind == "weapon" and nearest == 4 else "."))
            q.size = nearest
    if q.rating:
        grades = module_grades(q.module, q.size, q.mount)
        if grades and q.rating not in grades:
            where = f"size {q.size} " if q.size is not None else ""
            what = (f"{where}{(q.mount or '').lower() + ' ' if q.mount else ''}{plural}").strip()
            q.notes.append(f"{what[0].upper() + what[1:]} only come{'s' if not what.endswith('s') else ''} in "
                           f"grade{'s' if len(grades) > 1 else ''} {', '.join(grades)}, so I searched for any grade.")
            q.rating = None


# ---- searching ------------------------------------------------------------------
@dataclass
class Station:
    name: str
    system: str
    distance: float            # light years from you
    arrival: float | None      # light seconds from the star
    kind: str
    pad: str                   # L / M / S / ?
    updated: str = ""          # when this info was last reported
    matched: list = field(default_factory=list)   # e.g. ["4A Gimballed Multi-Cannon", ...]
    price: int | None = None
    stock: int | None = None

    @property
    def age(self) -> str:
        return _age(self.updated)


def _age(stamp: str) -> str:
    if not stamp:
        return ""
    try:
        import datetime as dt
        t = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00").replace(" ", "T").split("+")[0])
        d = (dt.datetime.utcnow() - t).total_seconds()
    except Exception:
        return ""
    if d < 3600:
        return "just now"
    if d < 86400:
        return f"{int(d // 3600)} h ago"
    if d < 86400 * 60:
        return f"{int(d // 86400)} days ago"
    return f"{int(d // (86400 * 30))} months ago"


def build_request(q: Query, ref_system: str | None = None, ref_coords=None, size: int = 40,
                  shape: int = 0, need_pad: str | None = None) -> dict:
    """The Spansh request body. shape picks between the API's two known module/ship filter layouts."""
    f: dict = {}
    if q.module:
        g: dict = {"name": list(MODULES[q.module][0])}
        if q.size is not None:
            g["class"] = [str(q.size)]
        if q.rating:
            g["rating"] = [q.rating]
        f["modules"] = [g] if shape == 0 else [{k: {"value": v} for k, v in g.items()}]
    if q.ship:
        f["ships"] = {"value": [q.ship]} if shape == 0 else [{"name": [q.ship]}]
    if q.vehicle:
        _syn, kind, rule = VEHICLES[q.vehicle]
        hangars = list(rule.get("hangar") or ["Fighter Hangar" if kind == "fighter" else "Planetary Vehicle Hangar"])
        f["modules"] = [{"name": hangars}] if shape == 0 else [{"name": {"value": hangars}}]
        if rule.get("allegiance"):
            f["allegiance"] = {"value": list(rule["allegiance"])}
        if rule.get("economy"):
            f["primary_economy"] = {"value": [rule["economy"]]}
        if rule.get("broker"):
            f["technology_broker"] = {"value": [rule["broker"]]}
    svcs = [s for s in q.services]
    if svcs:
        groups = [{"name": {"value": list(SERVICE_VARIANTS.get(s, [s]))}} for s in svcs]
        f["services"] = groups[0] if len(groups) == 1 else groups
    if q.trader:
        f["material_trader"] = {"value": [q.trader]}
    if q.broker:
        f["technology_broker"] = {"value": [q.broker]}
    if q.commodity:
        key = "demand" if q.selling else "supply"
        f["market"] = [{"name": q.commodity, key: {"value": ["1", "999999999"], "comparison": "<=>"}}]
    pad = max((p for p in (q.pad, need_pad) if p), key=lambda p: "SML".index(p), default=None)
    if pad == "L":
        f["has_large_pad"] = {"value": True}
    elif pad == "M":
        f["medium_pads"] = {"value": ["1", "999"], "comparison": "<=>"}
    if q.max_ly:
        f["distance"] = {"min": "0", "max": str(q.max_ly)}
    body = {"filters": f, "sort": [{"distance": {"direction": "asc"}}], "size": size, "page": 0}
    if ref_coords:
        x, y, z = ref_coords
        body["reference_coords"] = {"x": x, "y": y, "z": z}
    else:
        body["reference_system"] = ref_system or "Sol"
    return body


def _post(body: dict, timeout: float = 20, url: str | None = None) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url or SPANSH_URL, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with net.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _station_pad(row: dict) -> str:
    if row.get("has_large_pad") or (row.get("large_pads") or 0) > 0:
        return "L"
    if (row.get("medium_pads") or 0) > 0:
        return "M"
    if (row.get("small_pads") or 0) > 0:
        return "S"
    return "?"


def _fits(pad: str, need: str | None) -> bool:
    if not need or pad == "?":
        return True
    order = {"S": 1, "M": 2, "L": 3}
    return order.get(pad, 0) >= order[need]


def match_row(q: Query, row: dict, need_pad: str | None = None) -> Station | None:
    """Turn one Spansh result into a Station, double-checking it really has what you asked for."""
    kind = str(row.get("type") or "")
    if not q.carriers and "carrier" in kind.lower():
        return None
    pad = _station_pad(row)
    if not _fits(pad, need_pad or q.pad):
        return None
    st = Station(name=row.get("name", "?"), system=row.get("system_name", "?"),
                 distance=float(row.get("distance") or 0.0),
                 arrival=row.get("distance_to_arrival"), kind=kind or "Station", pad=pad,
                 updated=str(row.get("updated_at") or ""))
    if q.module:
        names = {n.lower() for n in MODULES[q.module][0]}
        mods = row.get("modules")
        if mods is not None:
            hits = []
            for mo in mods:
                if str(mo.get("name", "")).lower() not in names:
                    continue
                if q.size is not None and str(mo.get("class")) != str(q.size):
                    continue
                if q.rating and str(mo.get("rating", "")).upper() != q.rating:
                    continue
                if q.for_ship and _n(str(mo.get("ship", ""))).replace(" ", "") != _n(q.for_ship).replace(" ", ""):
                    continue
                mode = mo.get("weapon_mode") or mo.get("mount") or ""
                if q.mount and mode and q.mount.lower()[:5] not in str(mode).lower():
                    continue
                label = f"{mo.get('class', '')}{mo.get('rating', '')} " + (f"{mode} " if mode else "") + mo.get("name", "")
                hits.append(label.strip())
            if not hits:
                return None
            st.matched = sorted(set(hits))
        st.updated = str(row.get("outfitting_updated_at") or st.updated)
    if q.vehicle:
        _syn, kind, rule = VEHICLES[q.vehicle]
        hangars = {h.lower() for h in (rule.get("hangar") or
                                        ["Fighter Hangar" if kind == "fighter" else "Planetary Vehicle Hangar"])}
        mods = row.get("modules")
        if mods is not None and not any(str(m.get("name", "")).lower() in hangars for m in mods):
            return None
        alleg = str(row.get("allegiance") or "")
        if rule.get("allegiance") and alleg and alleg not in rule["allegiance"]:
            return None
        econ = str(row.get("primary_economy") or row.get("economy") or "")
        if rule.get("economy") and econ and rule["economy"].lower() not in econ.lower():
            if not (q.vehicle == "Scorpion SRV" and st.name == "Jameson Memorial"):
                return None
        if rule.get("broker") and row.get("technology_broker") and \
                str(row["technology_broker"]).lower() != rule["broker"].lower():
            return None
        st.matched = [q.vehicle]
        if rule.get("store"):                    # what's actually sold there is the hangar
            st.matched = sorted({str(m.get("name")) for m in (mods or []) if str(m.get("name", "")).lower() in hangars}) \
                or [q.vehicle]
        st.updated = str(row.get("outfitting_updated_at") or st.updated)
    if q.ship:
        ships = row.get("ships")
        if ships is not None:
            hit = [s for s in ships if str(s.get("name", "")).lower() == q.ship.lower()]
            if not hit:
                return None
            st.matched = [q.ship]
            st.price = hit[0].get("price")
        st.updated = str(row.get("shipyard_updated_at") or st.updated)
    if q.commodity:
        market = row.get("market")
        if market is not None:
            hit = [c for c in market if str(c.get("commodity", c.get("name", ""))).lower() == q.commodity.lower()]
            if not hit:
                return None
            c = hit[0]
            if q.selling:
                if (c.get("demand") or 0) <= 0:
                    return None
                st.price, st.stock = c.get("sell_price"), c.get("demand")
            else:
                if (c.get("supply") or 0) <= 0:
                    return None
                st.price, st.stock = c.get("buy_price"), c.get("supply")
            st.matched = [q.commodity]
        st.updated = str(row.get("market_updated_at") or st.updated)
    if q.services:
        have = row.get("services")
        if have is not None:
            names = {str(s.get("name", s) if isinstance(s, dict) else s).lower() for s in have}
            for s in q.services:
                variants = [v.lower() for v in SERVICE_VARIANTS.get(s, [s])]
                if not any(v in names or any(v in n for n in names) for v in variants):
                    return None
    if q.trader and row.get("material_trader") and str(row["material_trader"]).lower() != q.trader.lower():
        return None
    if q.broker and row.get("technology_broker") and str(row["technology_broker"]).lower() != q.broker.lower():
        return None
    if q.max_ly is not None and st.distance > q.max_ly + 0.01:
        return None
    return st


@dataclass
class SearchResult:
    query: Query
    stations: list
    reference: str
    error: str = ""
    count: int = 0


def search(q: Query, ref_system: str | None = None, ref_coords=None, need_pad: str | None = None,
           post=_post, limit: int = 20) -> SearchResult:
    """Ask Spansh, then keep only stations that really match. post is swappable for tests."""
    ref = ref_system or "Sol"
    if q.empty():
        return SearchResult(q, [], ref, "I didn't catch what to look for. Try a module, ship, commodity or service.")
    last_err = ""
    for shape in (0, 1):
        body = build_request(q, ref_system, ref_coords, size=max(limit * 2, 30), shape=shape, need_pad=need_pad)
        try:
            data = post(body)
        except urllib.error.HTTPError as e:
            last_err = f"Spansh said: HTTP {e.code}"
            if e.code in (400, 422) and (q.module or q.ship or q.vehicle):
                continue         # try the other filter layout
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last_err = net.problem(e, "Spansh")
            break
        except ValueError:
            last_err = "Spansh sent back something unexpected."
            break
        rows = data.get("results") or []
        if data.get("error"):
            last_err = str(data["error"])
            if q.module or q.ship:
                continue
            break
        stations = [s for s in (match_row(q, r, need_pad) for r in rows) if s]
        if not stations and rows and shape == 0 and (q.module or q.ship or q.vehicle):
            continue   # filter layout probably ignored: results didn't contain the item. Try the other layout.
        if q.best_price and q.commodity:
            stations.sort(key=lambda st: (-(st.price or 0) if q.selling else (st.price or 1 << 60), st.distance))
        return SearchResult(q, stations[:limit], ref, "", int(data.get("count") or len(rows)))
    return SearchResult(q, [], ref, last_err or "No stations found.")


def search_build(items: list, label: str, ref_system: str | None = None, ref_coords=None,
                 need_pad: str | None = None, post=_post, scan: int = 80, limit: int = 30) -> SearchResult:
    """Where to buy a whole loadout: the nearest outfitters, ranked by how many of the modules they stock.
    items: [(game symbol, name)]. One request; Spansh's results list every module a station sells."""
    ref = ref_system or "Sol"
    q = Query(services=["Outfitting"], label=label)
    want = {}
    for sym, name in items:
        want.setdefault(str(sym).lower(), name)
    if not want:
        return SearchResult(q, [], ref, "Nothing in this build to buy (stock modules only?).")
    body = build_request(q, ref_system, ref_coords, size=scan, need_pad=need_pad)
    try:
        data = post(body)
    except urllib.error.HTTPError as e:
        return SearchResult(q, [], ref, f"Spansh said: HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return SearchResult(q, [], ref, net.problem(e, "Spansh"))
    except ValueError:
        return SearchResult(q, [], ref, "Spansh sent back something unexpected.")
    if data.get("error"):
        return SearchResult(q, [], ref, str(data["error"]))
    found = []
    for row in data.get("results") or []:
        st = match_row(Query(carriers=False), row, need_pad)
        if not st:
            continue
        stocked = {str(m.get("ed_symbol", "")).lower() for m in (row.get("modules") or [])}
        have = [n for sym, n in want.items() if sym in stocked]
        if not have:
            continue
        missing = [n for sym, n in want.items() if sym not in stocked]
        st.matched = [f"{len(have)} of {len(want)} modules"] + (["missing: " + ", ".join(missing[:4]) +
                                                                  ("…" if len(missing) > 4 else "")] if missing else [])
        st.stock = len(have)
        st.updated = str(row.get("outfitting_updated_at") or st.updated)
        found.append(st)
    found.sort(key=lambda st: (-(st.stock or 0), st.distance))
    full = sum(1 for st in found if st.stock == len(want))
    q.notes.append(f"{full} station{'s' if full != 1 else ''} nearby stock{'s' if full == 1 else ''} the whole build."
                   if full else "No nearby station stocks the whole build; these have the most of it.")
    return SearchResult(q, found[:limit], ref, "", int(data.get("count") or 0))


# ---- mining hotspots ---------------------------------------------------------------------
# what to mine, where it's usually found, and how (laser or core). Hotspot names as Spansh lists them.
HOTSPOTS = {
    "Platinum": ("Metallic", "laser"), "Painite": ("Metallic, Metal Rich", "laser or core"),
    "Low Temperature Diamonds": ("Icy", "laser or core"), "Void Opals": ("Icy", "core"),
    "Tritium": ("Icy", "laser"), "Monazite": ("Metal Rich, Metallic", "core or laser"),
    "Alexandrite": ("Metal Rich, Rocky", "core"), "Benitoite": ("Metal Rich", "core"),
    "Bromellite": ("Icy", "core or laser"), "Grandidierite": ("Icy", "core"), "Musgravite": ("Rocky, Metal Rich", "core"),
    "Rhodplumsite": ("Metal Rich", "core"), "Serendibite": ("Rocky, Metal Rich", "core"),
}
RING_TYPES = ("Metallic", "Metal Rich", "Rocky", "Icy")
RESERVES = ("Pristine", "Major", "Common", "Low", "Depleted")


@dataclass
class Hotspot:
    system: str
    body: str
    ring: str
    ring_type: str
    distance: float           # ly
    arrival: float | None     # ls
    count: int                # hotspots of what you searched for
    others: str = ""          # other hotspots in the same ring
    reserve: str = ""


def search_hotspots(commodity: str, ref_system: str | None = None, ring_type: str | None = None,
                    reserve: str | None = None, min_count: int = 1, size: int = 40, post=None) -> tuple[list, str]:
    """Rings with hotspots of this commodity, nearest first (Spansh body search). Returns (hotspots, error)."""
    filters: dict = {"ring_signals": [{"comparison": "<=>", "count": [max(1, int(min_count)), 9999],
                                       "name": [commodity]}]}
    if ring_type:
        filters["rings"] = [{"type": [ring_type]}]
    if reserve:
        filters["reserve_level"] = {"value": [reserve]}
    body = {"filters": filters, "reference_system": ref_system or "Sol",
            "sort": [{"distance": {"direction": "asc"}}], "size": size, "page": 0}
    try:
        data = (post or (lambda b: _post(b, url=BODIES_URL)))(body)
    except urllib.error.HTTPError as e:
        return [], f"Spansh said: HTTP {e.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return [], net.problem(e, "Spansh")
    except ValueError:
        return [], "Spansh sent back something unexpected."
    if data.get("error"):
        return [], str(data["error"])
    out = []
    for b in data.get("results") or []:
        for ring in b.get("rings") or []:
            if ring_type and str(ring.get("type", "")) != ring_type:
                continue
            sig = {str(x.get("name")): int(x.get("count", 0) or 0) for x in ring.get("signals") or [] if x.get("name")}
            if sig.get(commodity, 0) < max(1, int(min_count)):
                continue
            others = ", ".join(f"{n} ×{c}" for n, c in sorted(sig.items(), key=lambda kv: -kv[1]) if n != commodity)
            out.append(Hotspot(str(b.get("system_name", "?")), str(b.get("name", "?")), str(ring.get("name", "")),
                               str(ring.get("type", "")), float(b.get("distance", 0) or 0), b.get("distance_to_arrival"),
                               sig[commodity], others, str(b.get("reserve_level") or "")))
    out.sort(key=lambda h: (h.distance, -h.count))
    return out, ("" if out else f"No {commodity} hotspots found near {ref_system or 'Sol'} with those filters.")


# ---- system and body locators (combat, exploration, exobiology) --------------------------
@dataclass
class Place:
    system: str
    distance: float               # ly
    name: str = ""                # body name, for body searches
    detail: str = ""              # state / subtype / what was found
    extra: str = ""               # security, faction, landmarks…
    arrival: float | None = None  # ls


# combat: what to look for -> (system filters, wants populated systems, what it means)
COMBAT_SEARCHES = {
    "Conflict zones (wars)": ({"state": {"value": ["War", "Civil War"]}}, True,
                              "Systems at war: look for Conflict Zones in the navigation panel and pick a side."),
    "Pirate attacks": ({"state": {"value": ["Pirate Attack"]}}, True,
                       "Systems under pirate attack: plenty of wanted ships at nav beacons and Resource Extraction Sites."),
    "Bounty hunting (low security)": ({"security": {"value": ["Low"]}}, True,
                                      "Low security systems: Resource Extraction Sites there have lots of wanted pirates."),
    "Anarchy systems": ({"security": {"value": ["Anarchy"]}}, True,
                        "No police: everyone's fair game (no bounties, but no fines either)."),
}

WHITE_DWARFS = ["White Dwarf (D) Star", "White Dwarf (DA) Star", "White Dwarf (DAB) Star", "White Dwarf (DAV) Star",
                "White Dwarf (DAZ) Star", "White Dwarf (DB) Star", "White Dwarf (DBV) Star", "White Dwarf (DBZ) Star",
                "White Dwarf (DC) Star", "White Dwarf (DCV) Star", "White Dwarf (DQ) Star"]
# exploration: what to look for -> body filters
EXPLORE_SEARCHES = {
    "Earth-like worlds": {"subtype": {"value": ["Earth-like world"]}},
    "Water worlds": {"subtype": {"value": ["Water world"]}},
    "Ammonia worlds": {"subtype": {"value": ["Ammonia world"]}},
    "Gas giants with life": {"subtype": {"value": ["Gas giant with water-based life", "Gas giant with ammonia-based life"]}},
    "Black holes": {"subtype": {"value": ["Black Hole"]}},
    "Neutron stars (jet cone boost)": {"subtype": {"value": ["Neutron Star"]}},
    "White dwarfs": {"subtype": {"value": WHITE_DWARFS}},
    "Wolf-Rayet stars": {"subtype": {"value": ["Wolf-Rayet Star", "Wolf-Rayet C Star", "Wolf-Rayet N Star",
                                               "Wolf-Rayet NC Star", "Wolf-Rayet O Star"]}},
    "Planets with Guardian sites": {"signals": [{"comparison": "<=>", "count": [1, 999], "name": "Guardian"}]},
    "Planets with Thargoid sites": {"signals": [{"comparison": "<=>", "count": [1, 999], "name": "Thargoid"}]},
    "Planets with geological signals": {"signals": [{"comparison": "<=>", "count": [1, 999], "name": "Geological"}]},
    "Planets with biological signals": {"signals": [{"comparison": "<=>", "count": [1, 999], "name": "Biological"}]},
}


def _spansh_search(url: str, filters: dict, ref_system: str | None, size: int, post=None,
                   max_ly: float | None = None, page: int = 0):
    """Spansh search, nearest first. max_ly: only results within that many light years of the reference (asked
    of Spansh, and checked again here)."""
    if max_ly:
        filters = dict(filters, distance={"min": "0", "max": str(float(max_ly))})
    body = {"filters": filters, "reference_system": ref_system or "Sol",
            "sort": [{"distance": {"direction": "asc"}}], "size": size, "page": int(page)}
    try:
        data = (post or (lambda b: _post(b, url=url)))(body)
    except urllib.error.HTTPError as e:
        return None, f"Spansh said: HTTP {e.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, net.problem(e, "Spansh")
    except ValueError:
        return None, "Spansh sent back something unexpected."
    if data.get("error"):
        return None, str(data["error"])
    rows = data.get("results") or []
    if max_ly:
        rows = [r for r in rows if float(r.get("distance", 0) or 0) <= float(max_ly) + 0.01]
    return rows, ""


def search_systems(what: str, ref_system: str | None = None, size: int = 40, post=None) -> tuple[list, str]:
    """Nearest systems for a combat activity (COMBAT_SEARCHES key)."""
    filters, populated, _why = COMBAT_SEARCHES[what]
    rows, err = _spansh_search(SYSTEMS_URL, filters, ref_system, size, post)
    if rows is None:
        return [], err
    out = []
    for r in rows:
        if populated and not (r.get("population") or 0):
            continue
        out.append(Place(str(r.get("name", "?")), float(r.get("distance", 0) or 0), "",
                         str(r.get("controlling_minor_faction_state") or r.get("state") or ""),
                         "  ·  ".join(x for x in (str(r.get("security") or ""), str(r.get("allegiance") or ""),
                                                   str(r.get("controlling_minor_faction") or "")) if x)))
    return out, ("" if out else f"Nothing found near {ref_system or 'Sol'}.")


def search_bodies(what: str, ref_system: str | None = None, size: int = 40, post=None,
                  filters: dict | None = None) -> tuple[list, str]:
    """Nearest bodies for an exploration target (EXPLORE_SEARCHES key), or custom body filters."""
    rows, err = _spansh_search(BODIES_URL, filters or EXPLORE_SEARCHES[what], ref_system, size, post)
    if rows is None:
        return [], err
    out = []
    for r in rows:
        sig = ", ".join(f"{x.get('name')} ×{x.get('count')}" for x in (r.get("signals") or []) if x.get("name"))
        out.append(Place(str(r.get("system_name", "?")), float(r.get("distance", 0) or 0), str(r.get("name", "")),
                         str(r.get("subtype") or ""), sig, r.get("distance_to_arrival")))
    return out, ("" if out else f"Nothing found near {ref_system or 'Sol'}.")


def search_species(species: str, ref_system: str | None = None, size: int = 40, post=None,
                   skip=None, max_ly: float | None = None) -> tuple[list, str]:
    """Nearest bodies where players have logged this exobiology species (Codex landmarks). `skip(row)` -> True
    leaves a body out (e.g. one where you've already analyzed this species); `.hidden` on the returned list
    says how many were left out."""
    rows, err = _spansh_search(BODIES_URL, {"landmark_subtype": {"value": [species]}}, ref_system, size, post,
                               max_ly)
    if rows is None:
        return [], err
    out = _PlaceList()
    for r in rows:
        if skip and skip(r):
            out.hidden += 1
            continue
        marks = [m for m in (r.get("landmarks") or []) if str(m.get("subtype", "")) == species]
        variants = sorted({str(m.get("variant") or "") for m in marks} - {""})
        out.append(Place(str(r.get("system_name", "?")), float(r.get("distance", 0) or 0), str(r.get("name", "")),
                         species, (f"{len(marks)} sites" if marks else "") + (f"  ·  {', '.join(variants)}" if variants else ""),
                         r.get("distance_to_arrival")))
    if not out and out.hidden:
        return out, (f"You've already analyzed {species} on all {out.hidden} nearby bodies where it's logged. "
                     "Try another species.")
    return out, ("" if out else f"No logged {species} found {_within(ref_system, max_ly)}.")


# ---- alien sites (Guardian and Thargoid) ------------------------------------------------------------
# Spansh's body landmarks: Codex entries players have logged on planet surfaces. Each search: the landmark
# names it looks for, and what to tell the person about them.
GUARDIAN_SITES = {
    "Guardian ruins (relic towers)": (["Guardian Relic Tower"],
        "Guardian ruins: relic towers and obelisks among the ruins. Scan the obelisks for Guardian data (it opens "
        "the Guardian blueprints at a Guardian technology broker) and take relics and orbs to the pylons."),
    "Guardian structures (data terminals)": (["Guardian Data Terminal"],
        "Guardian structures with data terminals: power them up to get the blueprints for Guardian modules, "
        "weapons and fighters. Guardian sentinels guard most of them, so come in an SRV with shields up."),
    "Guardian beacons": (["Guardian Beacon"],
        "Guardian beacons in orbit: scan one to find where its structure is."),
    "Guardian obelisks (codex)": (["Guardian Codex"],
        "Guardian codex obelisks: scan them for the Codex and Guardian data."),
    "Guardian pylons": (["Guardian Pylon"], "Guardian pylons: they take the relics and orbs found at the site."),
    "Guardian sentinels": (["Guardian Sentinel"],
        "Guardian sentinels: the automated defenses at Guardian sites, and where Guardian sentinel weapon parts "
        "come from."),
    "Any Guardian site": (["Guardian Relic Tower", "Guardian Data Terminal", "Guardian Beacon", "Guardian Codex",
                           "Guardian Pylon", "Guardian Sentinel"],
        "Every planet where someone has logged anything Guardian."),
    "Brain trees": (["Aureum Brain Tree", "Gypseeum Brain Tree", "Lindigoticum Brain Tree", "Lividum Brain Tree",
                     "Ostrinum Brain Tree", "Puniceum Brain Tree", "Roseum Brain Tree", "Viride Brain Tree"],
        "Brain trees: the alien life that grows near Guardian sites (and gives a lot of exobiology credits)."),
}
THARGOID_SITES = {
    "Thargoid surface sites": (["Thargoid Structure"],
        "Thargoid surface sites (Unknown Structure): ruined Thargoid structures with scavengers. Their systems "
        "are usually full of non-human signal sources."),
    "Thargoid barnacles": (["Common Thargoid Barnacle", "Thargoid Barnacle Matrix", "Thargoid Barnacle Barbs"],
        "Thargoid barnacles: meta-alloys grow on them. Interceptors have been seen at barnacle fields."),
    "Thargoid spires": (["Thargoid Spire", "Thargoid Spires", "Major Thargoid Spire", "Minor Thargoid Spire",
                         "Primary Thargoid Spire"], "Thargoid spires and spire sites on planet surfaces."),
    "Thargoid shipwrecks": (["Thargoid Interceptor Shipwreck", "Thargoid Scout Shipwreck"],
        "Crashed Thargoid interceptors and scouts: Thargoid sensors, tissue samples and other salvage."),
    "Thargoid devices": (["Thargoid Device", "Thargoid Uplink Device"], "Thargoid devices on planet surfaces."),
    "Thargoid caustic generators": (["Thargoid Caustic Generator"], "Thargoid caustic generators."),
    "Thargoid pods": (["Thargoid Pod"], "Thargoid pods."),
    "Thargoid scavengers and banshees": (["Thargoid Scavengers", "Thargoid Banshees"],
        "Where Thargoid scavengers and banshees have been logged."),
    "Any Thargoid site": (["Thargoid Structure", "Common Thargoid Barnacle", "Thargoid Barnacle Matrix",
                           "Thargoid Barnacle Barbs", "Thargoid Spire", "Thargoid Spires", "Major Thargoid Spire",
                           "Minor Thargoid Spire", "Primary Thargoid Spire", "Thargoid Interceptor Shipwreck",
                           "Thargoid Scout Shipwreck", "Thargoid Device", "Thargoid Uplink Device",
                           "Thargoid Caustic Generator", "Thargoid Pod", "Thargoid Scavengers", "Thargoid Banshees"],
        "Every planet where someone has logged anything Thargoid."),
}
# where Thargoid ships turn up: systems with Thargoid sites (surface sites, barnacles, wrecks), whose
# non-human signal sources are where scouts and interceptors are found
THARGOID_SHIP_SITES = ["Thargoid Structure", "Common Thargoid Barnacle", "Thargoid Barnacle Matrix",
                       "Thargoid Barnacle Barbs", "Thargoid Interceptor Shipwreck", "Thargoid Scout Shipwreck"]
THREAT_GUIDE = ("Non-human signal sources: threat 3–4 are Thargoid scouts (or scout debris), threat 5 is scouts "
                "with human ships, threat 6 adds a Cyclops interceptor, and higher threats bring bigger "
                "interceptors. Thargoids mostly turn up around the Pleiades, Witch Head and Coalsack nebulae.")


def search_landmarks(names, ref_system: str | None = None, size: int = 60, post=None,
                     max_ly: float | None = None, what: str = "") -> tuple[list, str]:
    """Nearest planets where players have logged any of these Codex landmarks (Guardian and Thargoid sites,
    brain trees...), one row per planet: what's there and how many."""
    names = list(names)
    rows, err = _spansh_search(BODIES_URL, {"landmark_subtype": {"value": names}}, ref_system, size, post, max_ly)
    if rows is None:
        return [], err
    out = _PlaceList()
    wanted = {n.lower() for n in names}
    for r in rows:
        marks = [str(m.get("subtype", "")) for m in (r.get("landmarks") or [])
                 if str(m.get("subtype", "")).lower() in wanted]
        counts = {}
        for m in marks:
            counts[m] = counts.get(m, 0) + 1
        top = sorted(counts.items(), key=lambda kv: -kv[1])
        detail = top[0][0] if top else (names[0] if len(names) == 1 else what or "logged")
        more = "  ·  ".join(f"{n} ×{c}" if c > 1 else n for n, c in top)
        out.append(Place(str(r.get("system_name", "?")), float(r.get("distance", 0) or 0), str(r.get("name", "")),
                         detail, more, r.get("distance_to_arrival")))
    return out, ("" if out else f"Nobody has logged {what or 'that'} {_within(ref_system, max_ly)}.")


THARGOID_SHIP_SEARCHES = {
    "Any Thargoid site (surface sites, barnacles, wrecks)": THARGOID_SHIP_SITES,
    "Thargoid surface sites": ["Thargoid Structure"],
    "Barnacle fields": ["Common Thargoid Barnacle", "Thargoid Barnacle Matrix", "Thargoid Barnacle Barbs"],
    "Thargoid shipwrecks": ["Thargoid Interceptor Shipwreck", "Thargoid Scout Shipwreck"],
}
# systems players have named for Thargoid activity (the Pleiades and Coalsack nebulae)
THARGOID_AREAS = [("Merope", "in the Pleiades, where Thargoids first turned up"),
                  ("Pleiades Sector IH-V c2-5", "a Thargoid system in the Pleiades"),
                  ("Coalsack Sector VU-O b6-6", "a Thargoid system in the Coalsack nebula")]


def search_thargoid_ships(ref_system: str | None = None, post=None, max_ly: float | None = None,
                          size: int = 100, names=None) -> tuple[list, str]:
    """Systems where Thargoid ships are likely: ones with Thargoid surface sites, barnacles or wrecks (their
    non-human signal sources are where scouts and interceptors are found). One row per system, nearest first."""
    places, err = search_landmarks(names or THARGOID_SHIP_SITES, ref_system, size, post, max_ly, "Thargoid sites")
    if not places:
        return places, err
    systems = {}
    for p in places:
        s = systems.get(p.system)
        if s is None:
            systems[p.system] = s = {"p": p, "bodies": 0, "what": set()}
        s["bodies"] += 1
        s["what"].add(p.detail)
    out = _PlaceList()
    for name, s in systems.items():
        p = s["p"]
        kinds = sorted(s["what"])
        out.append(Place(name, p.distance, "", "Thargoid ships likely",
                         f"{s['bodies']} planet{'s' if s['bodies'] != 1 else ''} with " + ", ".join(kinds)
                         + "  ·  drop into non-human signal sources", None))
    out.sort(key=lambda p: p.distance)
    return out, ""


# ---- first footfall ----------------------------------------------------------------------------
# Built on a Spansh bodies search (the Stratum Tectonicas one): planets of the right type and atmosphere whose
# data nobody has sent in since before Odyssey (so nobody has landed there with a tool that reports it), up to
# 0.45 g, within 2000 ly, nearest first. For each species the planet types and atmospheres are swapped for the
# ones it grows on; everything else stays as in the template.
FOOTFALL_TEMPLATE = {
    "filters": {
        "subtype": {"value": ["High metal content world"]},
        "atmosphere": {"value": ["Hot thin Carbon dioxide", "Hot thin Sulphur dioxide", "Thin Carbon dioxide",
                                 "Thin Carbon dioxide-rich", "Thin Sulphur dioxide", "Thin Water", "Thin Water-rich",
                                 "Thin Oxygen", "Thin Ammonia", "Thin Ammonia and Oxygen", "Thin Ammonia-rich"]},
        "distance": {"max": 2000, "min": 0},
        "gravity": {"comparison": "<=>", "value": [0, 0.45]},
        "updated_at": {"comparison": "<=>", "value": ["2016-11-06T15:17:20.000Z", "2021-04-02T04:22:19.310Z"]},
    },
    "sort": [{"distance": {"direction": "asc"}}],
}
FOOTFALL_PAGE, FOOTFALL_PAGES = 100, 5      # results per request, and requests per search


def footfall_filters(species: str, max_ly: float | None = None) -> dict:
    """The template's filters with the species' planet types and atmospheres (every environment it grows in;
    hot thin versions too). max_ly replaces the template's 2000 ly. If the species never grows at 0.45 g or less,
    the gravity range is widened to what it needs (the template's would find nothing)."""
    import copy
    from . import exoenv
    f = copy.deepcopy(FOOTFALL_TEMPLATE["filters"])
    envs = exoenv.environments(species)
    if envs:
        bodies, atms = set(), set()
        for e in envs:
            if "body" not in e:
                bodies = None
            elif bodies is not None:
                bodies |= {exoenv.SPANSH_BODY.get(exoenv._body_key(b), b) for b in e["body"]}
            if "atm" not in e:
                atms = None
            elif atms is not None:
                for a in e["atm"]:
                    name = exoenv.SPANSH_ATM.get(a, a)
                    atms.add(name)
                    if name.startswith("Thin "):
                        atms.add("Hot thin " + name[5:])
        if bodies:
            f["subtype"] = {"value": sorted(bodies)}
        else:
            f.pop("subtype")
        if atms:
            f["atmosphere"] = {"value": sorted(atms)}
        else:
            f.pop("atmosphere")
        lows = [e["g"][0] or 0 for e in envs if "g" in e]
        if lows and min(lows) > f["gravity"]["value"][1]:
            highs = [e["g"][1] for e in envs if "g" in e and e["g"][1] is not None]
            f["gravity"] = {"comparison": "<=>", "value": [min(lows), max(highs) if highs else 100]}
    if max_ly:
        f["distance"] = {"max": float(max_ly), "min": 0}
    return f


def search_footfall(species: str, ref_system: str | None = None, max_ly: float | None = None, post=None,
                    skip=None, size: int = 60) -> tuple[list, str]:
    """Planets where the first footfall should still be free, for a species: the template search above with the
    species' planet types and atmospheres. Each planet is then checked against the species' full environment
    (gravity, temperature, pressure, volcanism): ones that suit it first, then ones that miss on one thing, each
    nearest first. skip(row) -> True leaves one out (your journals say someone has set foot there)."""
    from . import exoenv
    filters = footfall_filters(species, max_ly)
    send = post or (lambda b: _post(b, url=BODIES_URL))
    rows, err = [], ""
    for page in range(FOOTFALL_PAGES):
        body = {"filters": filters, "sort": FOOTFALL_TEMPLATE["sort"], "reference_system": ref_system or "Sol",
                "size": FOOTFALL_PAGE, "page": page}
        try:
            data = send(body)
        except urllib.error.HTTPError as e:
            err = f"Spansh said no (HTTP {e.code})."
            break
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            err = net.problem(e, "Spansh")
            break
        if not isinstance(data, dict) or data.get("error"):
            err = str((data or {}).get("error") or "Spansh sent nothing back.") if isinstance(data, dict) \
                else "Spansh sent nothing back."
            break
        got = data.get("results") or []
        rows += got
        exact = sum(1 for r in rows if not (skip and skip(r)) and (exoenv.best_match(r, species) or (0,))[0] == 0)
        if len(got) < FOOTFALL_PAGE or exact >= size:
            break
    if not rows and err:
        return _PlaceList(), err
    out, close = _PlaceList(), []
    has_env = bool(exoenv.environments(species))
    seen = set()
    for r in rows:
        k = (r.get("system_id64"), r.get("body_id"), r.get("name"))
        if k in seen:
            continue
        seen.add(k)
        if skip and skip(r):
            out.hidden += 1
            continue
        up = str(r.get("updated_at") or "")[:10]
        why = f"nobody's reported it since {up}" if up else "nobody's reported it since before Odyssey"
        sub = "  ·  ".join(x for x in (r.get("subtype"), r.get("atmosphere")) if x)
        if not has_env:
            out.append(Place(str(r.get("system_name", "?")), float(r.get("distance", 0) or 0), str(r.get("name", "")),
                             "first footfall likely free", why + ("  ·  " + sub if sub else ""),
                             r.get("distance_to_arrival")))
            continue
        nfail, fails, _env = exoenv.best_match(r, species)
        if nfail > 1:
            out.unsuited += 1
            continue
        place = Place(str(r.get("system_name", "?")), float(r.get("distance", 0) or 0), str(r.get("name", "")),
                      f"suits {species}" if not nfail else f"nearly suits {species}",
                      ("matches its environment" if not nfail else "except " + fails[0]) + "  ·  " + why
                      + ("  ·  " + sub if sub else ""), r.get("distance_to_arrival"))
        (out if not nfail else close).append(place)
    out.matched = len(out)
    out.checked = len(seen)
    out.extend(close)
    del out[max(size, 60):]
    if not out:
        return out, (f"No planets {_within(ref_system, max_ly or 2000)} that nobody's reported since before Odyssey "
                     f"suit {species}" + (f" (it needs {exoenv.describe(species)})" if has_env else "")
                     + ". Try a bigger radius, another species, or search from somewhere else.")
    return out, ""


def _within(ref_system, max_ly) -> str:
    return f"within {max_ly:g} ly of {ref_system or 'Sol'}" if max_ly else f"near {ref_system or 'Sol'}"


class _PlaceList(list):
    hidden = 0                          # left out: your journals say someone has set foot there (or you analyzed)
    matched = 0                         # planets that suit the species exactly (first in the list)
    checked = 0                         # planets Spansh found
    unsuited = 0                        # left out: miss the species' environment on more than one thing


def result_to_dict(res: SearchResult) -> dict:
    """For remembering the last search between sessions. Holds VoxPilot's reading of the search (e.g.
    module and size) and the stations, never the words you said."""
    from dataclasses import asdict
    return {"query": asdict(res.query), "stations": [asdict(st) for st in res.stations], "reference": res.reference,
            "error": res.error, "count": res.count, "saved": time.time()}


def result_from_dict(d: dict) -> SearchResult | None:
    try:
        qf = {k: v for k, v in (d.get("query") or {}).items() if k in Query.__dataclass_fields__}
        q = Query(**qf)
        sf = Station.__dataclass_fields__
        stations = [Station(**{k: v for k, v in st.items() if k in sf}) for st in d.get("stations", [])]
        return SearchResult(q, stations, d.get("reference", ""), d.get("error", ""), int(d.get("count", 0) or 0))
    except (TypeError, ValueError):
        return None


def speak_summary(res: SearchResult) -> str:
    """What the crew member says about the results."""
    notes = " ".join(res.query.notes)
    if res.error:
        return (notes + " " if notes else "") + ("I couldn't reach the galaxy database, sir."
                                                  if "reach" in res.error else res.error)
    if not res.stations:
        return (notes + " " if notes else "") + f"No stations with {res.query.describe()} nearby, sir."
    s = res.stations[0]
    dist = "right here" if s.distance < 0.05 else f"{s.distance:.1f} light years away" if s.distance < 10 else \
        f"{s.distance:.0f} light years away"
    more = f" I found {len(res.stations)} options." if len(res.stations) > 1 else ""
    say = f"Nearest is {s.name} in {s.system}, {dist}.{more}"
    return (notes + " " if notes else "") + say


# ---- where you are (journal) ------------------------------------------------------
@dataclass
class Whereabouts:
    system: str | None = None
    coords: tuple | None = None
    ship_kind: str | None = None
    docked_at: str | None = None
    jump_range: float | None = None   # laden max jump range from your loadout (for route planners)


def location_from_events(events, start: Whereabouts | None = None) -> Whereabouts:
    w = start or Whereabouts()
    for ev in events:
        e = ev.get("event")
        if e in ("Location", "FSDJump", "CarrierJump") and ev.get("StarSystem"):
            w.system = ev["StarSystem"]
            pos = ev.get("StarPos")
            w.coords = tuple(pos) if isinstance(pos, list) and len(pos) == 3 else None
            w.docked_at = ev.get("StationName") if ev.get("Docked") else None
        elif e == "Docked":
            w.docked_at = ev.get("StationName")
            if ev.get("StarSystem") and ev["StarSystem"] != w.system:
                w.system, w.coords = ev["StarSystem"], None
        elif e == "Undocked":
            w.docked_at = None
        elif e in ("LoadGame", "Loadout") and ev.get("Ship"):
            w.ship_kind = str(ev["Ship"]).lower()
            if e == "Loadout" and ev.get("MaxJumpRange"):
                try:
                    w.jump_range = round(float(ev["MaxJumpRange"]), 1)
                except (TypeError, ValueError):
                    pass
        elif e == "ShipyardSwap" and ev.get("ShipType"):
            w.ship_kind = str(ev["ShipType"]).lower()
    return w


def whereabouts(d=None) -> Whereabouts:
    """Your current system and ship, from the newest journals."""
    from . import journal
    files = journal.journals(d)
    w = Whereabouts()
    for p in files[-6:]:
        try:
            evs = journal.parse_lines(p.read_text(encoding="utf-8", errors="ignore").splitlines())
        except OSError:
            continue
        w = location_from_events(evs, w)
    return w


# ---- opening the galaxy map in game ------------------------------------------------
def same_system(a: str | None, b: str | None) -> bool:
    return bool(a and b) and _norm(a) == _norm(b)


DEFAULT_KEYS = {"UI_Back": "Backspace", "GalaxyMapOpen": "M"}


# Elite's Status.json "GuiFocus": which screen has focus
GUI_FOCUS = {0: "cockpit", 1: "right panel", 2: "left panel", 3: "comms panel", 4: "role panel",
             5: "station services", 6: "galaxy map", 7: "system map", 8: "orrery", 9: "FSS scanner",
             10: "surface scanner", 11: "codex"}
GALAXY_MAP = 6
_PANELS = (1, 2, 3, 4)                    # closed with UI_Back before opening the map
_MAP_BINDS = {"ship": "GalaxyMapOpen", "srv": "GalaxyMapOpen_Buggy", "foot": "GalaxyMapOpen_Humanoid"}
MIN_HOLD_MS = 150                         # Elite misses very short key taps


def vehicle_from_status(st: dict | None) -> str:
    """"ship", "srv" or "foot" from Status.json flags."""
    if not st:
        return "ship"
    if int(st.get("Flags2", 0) or 0) & 1:
        return "foot"
    if int(st.get("Flags", 0) or 0) & 0x04000000:
        return "srv"
    return "ship"


def map_actions(binds: dict, focus: int | None = None, vehicle: str = "ship",
                other_device: dict | None = None) -> tuple[list, list]:
    """The key presses that open Elite's galaxy map. binds: {EliteBind: action dict}. focus: Elite's GuiFocus
    right now (None if unknown): if the map is already open nothing is pressed (the key would close it), and an
    open cockpit panel is closed first. vehicle: on foot or in the SRV the map has its own key. other_device:
    {EliteBind: device} for controls bound only to a joystick/HOTAS (VoxPilot can't press those).
    Returns (actions, problems)."""
    other_device = other_device or {}
    problems: list = []
    if focus == GALAXY_MAP:
        return [], problems
    out = []
    if focus in _PANELS:
        back = binds.get("UI_Back") or {"type": "key", "key": DEFAULT_KEYS["UI_Back"], "mods": [], "hold_ms": 60}
        out += [dict(back, times=1, hold_ms=MIN_HOLD_MS), {"type": "wait", "ms": 500}]
    own = _MAP_BINDS.get(vehicle, "GalaxyMapOpen")
    a = binds.get(own) or binds.get("GalaxyMapOpen")
    if a is None:
        a = {"type": "key", "key": DEFAULT_KEYS["GalaxyMapOpen"], "mods": [], "hold_ms": 60}
        if "GalaxyMapOpen" in other_device:
            problems.append(f"The galaxy map is only bound to your {other_device['GalaxyMapOpen']} in Elite's "
                            f"controls, which VoxPilot can't press, so it pressed {DEFAULT_KEYS['GalaxyMapOpen']} "
                            "(Elite's default) instead. Give it a keyboard key as its secondary binding in Elite "
                            "if the map doesn't open.")
        else:
            problems.append("The galaxy map (GalaxyMapOpen) isn't bound in your Elite controls; using Elite's "
                            f"default key {DEFAULT_KEYS['GalaxyMapOpen']}.")
    out.append(dict(a, times=1, hold_ms=max(int(a.get("hold_ms", 60) or 60), MIN_HOLD_MS)))
    return out, problems
