"""Station finder: "navigator, find the nearest station with size 4 multi-cannons".

Searches Spansh (https://spansh.co.uk, the free galaxy database most Elite tools use),
sorted by distance from where you are now (read from Elite's journal on this PC).

PRIVACY: no audio ever reaches this module. What leaves your PC is only the search itself:
the item names/sizes you asked for and your current system name (or its coordinates).
The first footfall cross-check sends Canonn and EDSM the names of the systems it checks, nothing else.
Nothing is saved.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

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
    "Manifest Scanner": (["Manifest Scanner"], ["manifest scanner", "cargo scanner"], "utility", (0, 0)),
    "Pulse Wave Analyser": (["Pulse Wave Analyser"], ["pulse wave", "pulse wave analyser", "pulse wave analyzer"],
                            "utility", (0, 0)),
    # Law & Disorder (Dec 2026). Several spellings each: Spansh's names for these aren't published yet.
    "Scanner Scrambler": (["Scanner Scrambler", "Scan Scrambler"],
                          ["scanner scrambler", "scan scrambler", "scrambler", "scanner jammer"], "utility", (0, 0)),
    "FSD Destabiliser": (["Frame Shift Drive Destabiliser", "FSD Destabiliser", "Frame Shift Drive Destabilizer",
                          "FSD Destabilizer"],
                         ["fsd destabiliser", "fsd destabilizer", "frame shift drive destabiliser",
                          "frame shift drive destabilizer", "destabiliser", "destabilizer", "fsd disruptor",
                          "mass lock device"], "utility", (0, 0)),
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
    "FSD Destabiliser": "The FSD destabiliser is new with Law & Disorder: if nothing comes up, Spansh may not "
                        "list it yet.",
    "Manifest Scan Neutraliser": "This module only fits the Copperhead (ARX early access for now).",
    "Emissions Sink Stabiliser": "This module only fits the Copperhead (ARX early access for now).",
}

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

    def empty(self) -> bool:
        return not (self.module or self.ship or self.vehicle or self.services or self.trader or self.broker
                    or self.commodity)

    def describe(self) -> str:
        if self.label:
            return self.label
        bits = []
        if self.module:
            size = f"size {self.size}" if self.size is not None and MODULES[self.module][2] != "utility" else ""
            rating = self.rating or ""
            cls = f"{self.size}{rating}" if self.size is not None and rating else (size or (f"{rating}-rated"
                                                                                           if rating else ""))
            bits.append(" ".join(x for x in (cls, (self.mount or "").lower(), self.module) if x))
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
        if k.startswith(frag):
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


def suggestions(text: str, limit: int = 8) -> list[Suggestion]:
    """What to offer while someone types in the search box: the end of what they typed is completed to a
    module, ship, fighter or SRV, service, commodity or filter; the start ("5A ", "where can I sell ") is kept."""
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
        sized = bool(_SIZE_LEAD.search(lead_low))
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
        if found:
            found.sort()
            out, seen = [], set()
            for _sc, _pop, _ln, label, hint in found:
                if label.lower() in seen:
                    continue
                seen.add(label.lower())
                out.append(Suggestion(label, (lead + " " + label).strip(), hint))
                if len(out) >= limit:
                    break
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
    while True:
        svc, t2 = _find_phrase(t, SERVICES)
        if not svc:
            break
        if svc not in q.services:
            q.services.append(svc)
            if svc in SERVICE_NOTES:
                q.notes.append(SERVICE_NOTES[svc])
        t = t2
    # fighter or SRV for your vehicle bay
    veh, t2 = _find_phrase(t, {k: v[0] for k, v in VEHICLES.items()})
    # "guardian fighter hangar" is the module, "a taipan for my fighter bay" is the fighter
    if veh and not (veh == "Guardian fighter" and re.search(r"\bhangars?\b", t2)):
        q.vehicle, t = veh, t2
        q.notes.append(vehicle_note(veh))
        _check_sizes(q)
        return q
    # module
    mod_table = {k: v[1] for k, v in MODULES.items()}
    # "type 11 prospector" is a ship, not the prospector limpet controller: the longer match wins
    if _phrase_len(t, SHIPS) > _phrase_len(t, mod_table):
        mod = None
    else:
        mod, t = _find_phrase(t, mod_table)
    if mod:
        q.module = mod
        if mod in MODULE_NOTES:
            q.notes.append(MODULE_NOTES[mod])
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
         or re.search(r"\b(\d)\s*([abcdefgi])\b", t) or re.search(r"\b(\d)([abcdefgi])\b", t)
         or re.search(r"\b(\d)\b", t))
    if m:
        q.size = int(m.group(1))
    else:
        for w, v in SIZE_WORDS.items():
            if re.search(rf"\b{w}\b", t) and not re.search(rf"\b{w} (landing )?pads?\b", t):
                q.size = v
                break
    m = (re.search(r"\b\d\s*([abcde])\b(?!\s*(?:rated))", t) or re.search(r"\b\d([abcde])\b", t)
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
    lo, hi = MODULES[q.module][3]
    kind = MODULES[q.module][2]
    if kind == "utility":
        q.size = None
        return
    if q.size is not None and not lo <= q.size <= hi:
        plural = q.module + ("s" if not q.module.endswith("s") else "")
        nearest = min(max(q.size, lo), hi)
        if kind == "weapon":
            q.notes.append(f"{plural} only come in sizes {lo} to {hi}, so I searched for size {nearest}"
                           + (", huge." if nearest == 4 else "."))
        else:
            q.notes.append(f"{plural} come in sizes {lo} to {hi}, so I searched for size {nearest}.")
        q.size = nearest
    if q.mount and kind != "weapon":
        q.mount = None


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
    with urllib.request.urlopen(req, timeout=timeout) as r:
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
            last_err = f"Couldn't reach Spansh ({getattr(e, 'reason', e)}). Check your internet connection."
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
        return SearchResult(q, [], ref, f"Couldn't reach Spansh ({getattr(e, 'reason', e)}). Check your internet connection.")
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
        return [], f"Couldn't reach Spansh ({getattr(e, 'reason', e)}). Check your internet connection."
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
        return None, f"Couldn't reach Spansh ({getattr(e, 'reason', e)}). Check your internet connection."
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
    leaves a body out (e.g. one where you've already analysed this species); `.hidden` on the returned list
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
        return out, (f"You've already analysed {species} on all {out.hidden} nearby bodies where it's logged. "
                     "Try another species.")
    return out, ("" if out else f"No logged {species} found {_within(ref_system, max_ly)}.")


# how hard to look for planets that suit a species: pages of results per query, and Spansh requests in all
ENV_PAGE, ENV_PAGES, ENV_REQUESTS = 100, 8, 24


def _environment_rows(species, bio, ref_system, want, post, max_ly, organic=(), skip=None, keep=None):
    """Candidate planets for a species, asking Spansh for its environments directly so most results already
    match: for each environment, its planet types, atmospheres, gravity and temperature (pressure and volcanism
    are checked here), several pages deep. If Spansh won't take a filter, or there still aren't enough exact
    matches, it loosens (atmosphere only, then any planet with biological signals) to fill up with near misses.
    Returns (rows without repeats, nearest first; error) like _spansh_search."""
    from . import exoenv
    names = {str(n).lower() for n in organic}
    seen, rows, err, budget = set(), [], "", [ENV_REQUESTS]

    def key(r):
        return (r.get("system_id64") or r.get("system_name"), r.get("body_id") if r.get("body_id") is not None
                else r.get("name"))

    def exact_count():
        n = 0
        for r in rows:
            if r.get("landmarks") or was_mapped_for_bio(r) or (skip and skip(r)) or (keep and not keep(r)):
                continue
            if exoenv.best_match(r, species)[0] == 0:
                n += 1
        return n

    def run(filters, pages):
        nonlocal err
        got_any = False
        for page in range(pages):
            if budget[0] <= 0:
                break
            budget[0] -= 1
            got, e = _spansh_search(BODIES_URL, filters, ref_system, ENV_PAGE, post, max_ly, page)
            if got is None:
                err = err or e
                return None                  # Spansh refused this filter (or couldn't be reached)
            got_any = True
            for r in got:
                k = key(r)
                if k not in seen:
                    seen.add(k)
                    rows.append(r)
            if len(got) < ENV_PAGE or exact_count() >= want:
                break
        return got_any

    strict_ok = False
    for f in exoenv.spansh_filters(species):
        if exact_count() >= want:
            break
        if run(dict(bio, **f), ENV_PAGES):
            strict_ok = True
    if exact_count() < want:
        atms = exoenv.spansh_atmospheres(species)
        if atms:
            run(dict(bio, atmosphere={"value": atms}), 2 if strict_ok else ENV_PAGES)
    if not rows:
        run(bio, 2)
    if not rows and err:
        return None, err
    rows.sort(key=lambda r: float(r.get("distance", 0) or 0))
    return rows, ""


ODYSSEY_RELEASE = "2021-05-19"        # first footfall (on foot) came with Odyssey


def was_mapped_for_bio(row: dict) -> bool:
    """Has anyone mapped this body's biology with probes? Spansh only knows its genuses from a probe map
    (SAASignalsFound, which lists genuses since Odyssey)."""
    g = row.get("genuses")
    return bool(g) and any((x.get("name") if isinstance(x, dict) else x) for x in g)


def footfall_hint(row: dict) -> tuple[int, str]:
    """How sure we are nobody has set foot on a body, from what's shared (no game data says footfall directly:
    the journal's WasFootfalled never reaches EDDN or Spansh). (0 sure .. 1 unsure, why)."""
    up = str(row.get("updated_at") or row.get("updatedAt") or "")[:10]
    if up and up < ODYSSEY_RELEASE:
        return 0, "nobody's reported it since Odyssey: first footfall very likely free"
    if up:
        return 1, f"reported since Odyssey ({up}): someone may have landed"
    return 1, "no report date: someone may have landed"


# ---- first footfall: cross-checking the galaxy databases ----------------------------------
# Footfall itself is never shared (Elite only writes it in your own journal), but other databases show when
# someone has been down on a planet, or near it:
#   Spansh   Codex sites logged on the body (already in its search results)
#   Canonn   organic scans (sampling means walking there), Codex reports with a surface position and
#            commanders' surface points of interest, per body: getSystemPoi
#   EDSM     how many commanders have ever logged a visit to the system: /traffic
CANONN_POI_URL = "https://us-central1-canonn-api-236217.cloudfunctions.net/query/getSystemPoi"
EDSM_TRAFFIC_URL = "https://www.edsm.net/api-system-v1/traffic"
FOOTFALL_METHODS = {"crosscheck": "Cross-check databases", "odyssey": "No report since Odyssey"}
CROSS_MAX_SYSTEMS = 40          # systems checked per search (each is one Canonn and one EDSM request)
QUIET_VISITORS = 2              # EDSM visitors at or below this: very likely nobody else has been down
FEW_VISITORS = 15
_CROSS_CACHE: dict = {}         # system (lower case) -> (time, SystemCheck); kept for a few hours
CROSS_CACHE_SECONDS = 6 * 3600


def _get_json(url: str, params: dict, timeout: float = 15):
    import urllib.parse
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "null")


@dataclass
class SystemCheck:
    """What Canonn and EDSM say about one system."""
    system: str
    taken: dict = field(default_factory=dict)    # body name (lower case) -> why someone has been down there
    visitors: int | None = None                  # EDSM: commanders who've logged a visit (None: unknown)
    canonn_ok: bool = False                      # Canonn answered
    edsm_ok: bool = False                        # EDSM answered (an unknown system counts: nobody logged it)


def _full_body(system: str, body: str) -> str:
    body = " ".join(str(body or "").split())
    if not body:
        return ""
    return body if body.lower().startswith(system.lower()) else f"{system} {body}"


def canonn_surface_visits(system: str, data) -> dict:
    """{body (lower case): why} from a Canonn getSystemPoi answer: bodies where someone has sampled biology,
    logged a Codex entry at a surface position, or saved a surface point of interest."""
    out = {}
    if not isinstance(data, dict):
        return out

    def add(body, why):
        b = _full_body(system, body).lower()
        if b and b not in out:
            out[b] = why
    for r in data.get("ScanOrganic") or []:
        if isinstance(r, dict):
            add(r.get("body"), f"Canonn: someone sampled {r.get('english_name') or 'biology'} there")
    for r in data.get("codex") or []:
        if isinstance(r, dict) and (r.get("latitude") is not None or str(r.get("hud_category") or "").lower()
                                    in ("biology", "geology")):
            add(r.get("body"), f"Canonn: {r.get('english_name') or 'a Codex entry'} logged on the surface")
    for r in data.get("cmdr") or []:
        if isinstance(r, dict) and r.get("latitude") is not None:
            add(r.get("body"), "Canonn: a commander saved a point on the surface")
    return out


def check_system(system: str, get=None) -> SystemCheck:
    """Ask Canonn and EDSM about one system. get(url, params) -> parsed JSON (for tests)."""
    get = get or _get_json
    chk = SystemCheck(system)
    try:
        data = get(CANONN_POI_URL, {"system": system, "cmdr": "", "odyssey": "Y"})
        chk.taken = canonn_surface_visits(system, data)
        chk.canonn_ok = True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        pass
    try:
        data = get(EDSM_TRAFFIC_URL, {"systemName": system})
        chk.edsm_ok = True
        t = data.get("traffic") if isinstance(data, dict) else None
        if isinstance(t, dict) and t.get("total") is not None:
            chk.visitors = int(t.get("total") or 0)
        elif not data:
            chk.visitors = 0                     # EDSM has never heard of it
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError):
        pass
    return chk


def cross_check(systems, get=None, workers: int = 6, cache: bool = True) -> dict:
    """{system (lower case): SystemCheck} for each system, several at once. Answers are kept for a few hours,
    so searching again doesn't ask again."""
    from concurrent.futures import ThreadPoolExecutor
    now, out, todo = time.time(), {}, []
    for s in dict.fromkeys(x for x in systems if x):
        hit = _CROSS_CACHE.get(s.lower()) if cache else None
        if hit and now - hit[0] < CROSS_CACHE_SECONDS:
            out[s.lower()] = hit[1]
        else:
            todo.append(s)
    if todo:
        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(todo)))) as pool:
            for chk in pool.map(lambda s: check_system(s, get), todo):
                out[chk.system.lower()] = chk
                if cache and chk.canonn_ok and chk.edsm_ok:
                    _CROSS_CACHE[chk.system.lower()] = (now, chk)
    return out


def footfall_crosscheck(row: dict, chk: SystemCheck | None, unfooted=None) -> tuple[int | None, str]:
    """(tier, why) from the databases: None = someone has been down there (leave it out); 0 = they agree
    nobody has; 1 = nobody has reported being down, but a few commanders have passed through; 2 = a busy
    system, so someone may have landed without telling anyone."""
    name = str(row.get("name") or "").lower()
    up = str(row.get("updated_at") or row.get("updatedAt") or "")[:10]
    since = f"last reported {up}" if up else ""
    if chk and name in chk.taken:
        return None, chk.taken[name]
    if unfooted and unfooted(row):
        return 0, "your scan said nobody had landed: first footfall free"
    if chk is None or not (chk.canonn_ok or chk.edsm_ok):
        return 2, "couldn't cross-check it (Canonn and EDSM didn't answer)"
    bits = ["Canonn: nobody's sampled or logged anything on it" if chk.canonn_ok else "Canonn didn't answer"]
    v = chk.visitors
    if v is None:
        bits.append("EDSM didn't answer" if not chk.edsm_ok else "EDSM: no visit count")
        tier = 1
    else:
        bits.append("EDSM: no visits logged" if v == 0 else
                    f"EDSM: {v} commander{'s' if v != 1 else ''} logged a visit")
        tier = 0 if v <= QUIET_VISITORS else 1 if v <= FEW_VISITORS else 2
    if not chk.canonn_ok:
        tier = max(tier, 1)
    if since:
        bits.append(since)
    return tier, "  ·  ".join(bits)


def search_unlogged_bio(ref_system: str | None = None, size: int = 100, post=None, organic=(),
                        skip=None, species: str = "", max_ly: float | None = None, unfooted=None,
                        include_recent: bool = False, method: str = "odyssey", get=None) -> tuple[list, str]:
    """Nearest planets with biological signals where the first footfall is most likely still free. Nothing
    shared says so outright (Elite only writes footfall in your own journal), so it goes by what does show it.
    Always: nobody has logged a Codex site on the body in Spansh (any site, biology or not, means a visit), and
    your journals (`skip(row)` -> True leaves out a body you know has a footfall or where you've analysed
    something; `unfooted(row)` -> True: your own scan said nobody had landed). organic: species names.
    method "odyssey": no shared report of the body since Odyssey brought footfall (best);
        include_recent also lists bodies reported since Odyssey (someone may have landed: less sure).
    method "crosscheck": asks Canonn (organic scans, surface Codex reports and points of interest on the
        body: any of them means someone walked there, so it's left out) and EDSM (how many commanders have
        visited the system: fewer is surer) about each candidate's system. get(url, params) is for tests.
    species: rank by how well each planet suits that species' preferred environment (planet type, atmosphere,
    gravity, temperature, pressure, volcanism): planets that suit it first, then ones that miss on one thing.
    Within each, the surest footfalls come first, then nearest."""
    from . import exoenv
    cross = method == "crosscheck"
    bio = EXPLORE_SEARCHES["Planets with biological signals"]
    envs = exoenv.environments(species) if species else []
    if envs:
        keep = None if (include_recent or cross) else \
            (lambda r: (unfooted and unfooted(r)) or footfall_hint(r)[0] == 0)
        rows, err = _environment_rows(species, bio, ref_system, max(size, 60), post, max_ly, organic, skip, keep)
    else:
        rows, err = _spansh_search(BODIES_URL, bio, ref_system, size, post, max_ly)
    if rows is None:
        return [], err
    out, close = _PlaceList(), []
    cands = []                                     # (rows that pass the environment check, how many misses)
    for r in rows:
        # any Codex site logged on the body (biology, geology, anything) means someone has been down there
        if (r.get("landmarks") or []) or (skip and skip(r)):
            out.hidden += 1
            continue
        # someone mapped it with probes after Odyssey (the genuses only come from that): an exobiologist has been
        # there, and they nearly always land. By far the commonest way a footfall hides from the databases.
        if was_mapped_for_bio(r):
            out.mapped += 1
            continue
        nfail = exoenv.best_match(r, species)[0] if envs else 0
        if nfail > 1:
            continue
        cands.append((r, nfail))
    checks = {}
    if cross:
        cands.sort(key=lambda c: (c[1], float(c[0].get("distance", 0) or 0)))
        systems = list(dict.fromkeys(str(r.get("system_name") or "") for r, _n in cands))[:CROSS_MAX_SYSTEMS]
        checks = cross_check(systems, get) if systems else {}
        cands = [c for c in cands if str(c[0].get("system_name") or "").lower() in checks]
        out.crosschecked = len(checks)
        out.canonn_ok = sum(1 for c in checks.values() if c.canonn_ok)
        out.edsm_ok = sum(1 for c in checks.values() if c.edsm_ok)
    for r, nfail in cands:
        n = sum(int(x.get("count", 0) or 0) for x in (r.get("signals") or []) if x.get("name") == "Biological")
        signals = f"{n} biological signal{'s' if n != 1 else ''}"
        if cross:
            tier, why = footfall_crosscheck(r, checks.get(str(r.get("system_name") or "").lower()), unfooted)
            if tier is None:
                out.taken += 1
                continue
        else:
            tier, why = (0, "your scan said nobody had landed: first footfall free") if unfooted and unfooted(r) \
                else footfall_hint(r)
            if tier and not include_recent:
                out.recent += 1
                continue
        sub = f"  ·  {r.get('subtype')}" if r.get("subtype") else ""
        if not envs:
            p = Place(str(r.get("system_name", "?")), float(r.get("distance", 0) or 0), str(r.get("name", "")),
                      signals, why + sub, r.get("distance_to_arrival"))
            out.append((tier, p))
            continue
        fails = exoenv.best_match(r, species)[1]
        place = Place(str(r.get("system_name", "?")), float(r.get("distance", 0) or 0), str(r.get("name", "")),
                      f"suits {species}" if not nfail else f"nearly suits {species}",
                      ("matches its environment" if not nfail else "except " + fails[0]) + "  ·  " + why
                      + "  ·  " + signals + sub, r.get("distance_to_arrival"))
        (out if not nfail else close).append((tier, place))
    order = lambda tp: (tp[0], tp[1].distance)          # surest first footfall first, then nearest
    ranked = sorted(out, key=order)
    out.sure = sum(1 for t, _p in ranked if t == 0)
    out[:] = [p for _t, p in ranked]
    if envs:
        out.matched = len(out)
        out.checked = len(rows)
        out.extend(p for _t, p in sorted(close, key=order))
        del out[max(size, 60):]
        if not out:
            if cross:
                return out, (f"None of the planets with biological signals {_within(ref_system, max_ly)} that suit "
                             f"{species} (it needs {exoenv.describe(species)}) look footfall-free"
                             + (f": Canonn shows someone has been down on {out.taken}" if out.taken else "")
                             + ". Try another species, a bigger radius, or search from somewhere else.")
            return out, (f"None of the planets with biological signals {_within(ref_system, max_ly)} that look "
                         f"footfall-free suit {species} (it needs {exoenv.describe(species)})"
                         + (f"; {out.recent} more {'was' if out.recent == 1 else 'were'} reported since Odyssey, so someone may have landed (tick "
                            "INCLUDE PLANETS REPORTED SINCE ODYSSEY to see them)" if out.recent else "")
                         + ". Try another species, a bigger radius, or search from somewhere else.")
        return out, ""
    return out, ("" if out else f"Every planet with biological signals {_within(ref_system, max_ly)} looks like "
                                "someone has set foot on it. Try a bigger radius, or search from somewhere further out.")


def _within(ref_system, max_ly) -> str:
    return f"within {max_ly:g} ly of {ref_system or 'Sol'}" if max_ly else f"near {ref_system or 'Sol'}"


class _PlaceList(list):
    hidden = 0
    sure = 0
    recent = 0                          # left out: reported since Odyssey (someone may have landed)
    matched = 0
    checked = 0
    taken = 0                           # left out: Canonn shows someone has been down there (cross-check)
    mapped = 0                          # left out: someone mapped its biology with probes (genuses known)
    crosschecked = 0                    # systems asked about (cross-check)
    canonn_ok = 0
    edsm_ok = 0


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


# ---- plotting a course in game ----------------------------------------------------
DEFAULT_PLOT_STEPS = """\
# Plot a course in Elite: opens the galaxy map, searches for the system and plots the route.
# Edit this if your galaxy map needs different steps. One step per line:
#   bind <EliteBind>      press the key you've bound to that Elite control
#   bind? <EliteBind>     the same, but skipped if it has no key
#   hold <EliteBind> <s>  hold it for <s> seconds
#   key <Key>             press a key (Enter, Space, ...)
#   paste                 Ctrl+V the system name (VoxPilot copies it first)
#   wait <seconds>
#   waitmap <s> [settle]  wait until the galaxy map is open (up to <s> seconds), then [settle] seconds
#                         more while it finishes loading. If it never opens, the rest is skipped so
#                         nothing gets typed into another screen.
# If the galaxy map is already open, the "bind GalaxyMapOpen" step and the wait after it are skipped,
# and VoxPilot first moves the map's cursor back to the top left (left, left, hold up).
bind GalaxyMapOpen
waitmap 15 2.5
# up to the search box (twice: the first press only wakes the map's menus) and into it
bind UI_Up
wait 0.4
bind UI_Up
wait 0.4
bind UI_Select
wait 0.6
paste
wait 0.5
key Enter
wait 0.5
# back onto the search box, across to the search button, pick the first result
bind UI_Down
wait 0.3
bind UI_Up
wait 0.3
bind UI_Right
wait 0.3
bind UI_Select
wait 1.5
# zooming hands the controls back to the map; holding select then plots the route
bind? CamZoomIn
wait 0.6
hold UI_Select 1
"""

DEFAULT_INSYSTEM_STEPS = """\
# When the station is in the system you're already in. Elite's galaxy map only plots to other systems,
# and there's no search for stations inside a system, so VoxPilot opens your navigation panel (the
# station is listed there) and copies its name. Same step format as above.
bind FocusLeftPanel
"""


def same_system(a: str | None, b: str | None) -> bool:
    return bool(a and b) and _norm(a) == _norm(b)


DEFAULT_KEYS = {"UI_Up": "W", "UI_Down": "S", "UI_Left": "A", "UI_Right": "D", "UI_Select": "Space",
                "UI_Back": "Backspace", "GalaxyMapOpen": "M", "FocusLeftPanel": "1"}


# Elite's Status.json "GuiFocus": which screen has focus
GUI_FOCUS = {0: "cockpit", 1: "right panel", 2: "left panel", 3: "comms panel", 4: "role panel",
             5: "station services", 6: "galaxy map", 7: "system map", 8: "orrery", 9: "FSS scanner",
             10: "surface scanner", 11: "codex"}
GALAXY_MAP = 6
_PANELS = (1, 2, 3, 4)                    # closed with UI_Back before opening the map
_MAP_BINDS = {"ship": "GalaxyMapOpen", "srv": "GalaxyMapOpen_Buggy", "foot": "GalaxyMapOpen_Humanoid"}
MAP_SETTLE_MS = 2500                      # the map reports open before it takes input: give it time
MIN_HOLD_MS = 150                         # the galaxy map misses very short key taps


def vehicle_from_status(st: dict | None) -> str:
    """"ship", "srv" or "foot" from Status.json flags."""
    if not st:
        return "ship"
    if int(st.get("Flags2", 0) or 0) & 1:
        return "foot"
    if int(st.get("Flags", 0) or 0) & 0x04000000:
        return "srv"
    return "ship"


def plot_actions(steps_text: str, binds: dict, focus: int | None = None, vehicle: str = "ship",
                 map_check=None, other_device: dict | None = None) -> tuple[list, list]:
    """Turn the plot steps into executor actions. binds: {EliteBind: action dict}.
    focus: Elite's GuiFocus right now (None if unknown). If the galaxy map is already open, opening it is
    skipped (pressing the key again would close it); an open cockpit panel is closed first. vehicle: on foot
    or in the SRV the galaxy map has its own key. map_check: () -> GuiFocus or None, used by "waitmap".
    other_device: {EliteBind: device} for controls bound only to a joystick/HOTAS (VoxPilot can't press those).
    Returns (actions, problems)."""
    out, problems = [], []
    other_device = other_device or {}
    skip_wait = False

    def key_for(name):
        a = binds.get(name)
        if a is None and name in DEFAULT_KEYS:
            a = {"type": "key", "key": DEFAULT_KEYS[name], "mods": [], "hold_ms": 60}
            if name in other_device:
                problems.append(f"{name} is only bound to your {other_device[name]} in Elite's controls, which "
                                f"VoxPilot can't press, so it pressed {DEFAULT_KEYS[name]} (Elite's default) "
                                f"instead. If plotting stops there, give {name} a keyboard key as its secondary "
                                "binding in Elite (Controls > Interface mode).")
            else:
                problems.append(f"{name} isn't bound in your Elite controls; using Elite's default "
                                f"key {DEFAULT_KEYS[name]}.")
        return a

    uses_map = any(w in (steps_text or "").split() for w in _MAP_BINDS.values())
    if focus == GALAXY_MAP and not uses_map:
        # these steps work from the cockpit (the navigation panel): close the galaxy map first
        m = key_for(_MAP_BINDS.get(vehicle, "GalaxyMapOpen")) or key_for("GalaxyMapOpen")
        if m:
            out += [dict(m, times=1, hold_ms=MIN_HOLD_MS), {"type": "wait", "ms": 1500}]
    elif focus == GALAXY_MAP:
        # already open: the cursor could be anywhere, so bring it back to the top-left menus first
        left, up = key_for("UI_Left"), key_for("UI_Up")
        if left and up:
            out += [dict(left, times=2, gap_ms=250, hold_ms=MIN_HOLD_MS), {"type": "wait", "ms": 300},
                    dict(up, times=1, hold_ms=2000), {"type": "wait", "ms": 300}]
    for raw in (steps_text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        cmd, args = parts[0].lower(), parts[1:]
        if skip_wait and cmd in ("wait", "waitmap"):
            skip_wait = False
            continue
        skip_wait = False
        if cmd == "bind" and args and args[0] in _MAP_BINDS.values():
            if focus == GALAXY_MAP:
                skip_wait = True                  # already open: don't press it (that would close it)
                continue
            if focus in _PANELS:
                back = binds.get("UI_Back") or {"type": "key", "key": DEFAULT_KEYS["UI_Back"], "mods": [],
                                                "hold_ms": 60}
                out += [dict(back, times=1, hold_ms=MIN_HOLD_MS), {"type": "wait", "ms": 500}]
            own = _MAP_BINDS.get(vehicle, "GalaxyMapOpen")
            if args[0] == "GalaxyMapOpen" and own != "GalaxyMapOpen" and own in binds:
                args = [own] + args[1:]
        try:
            if cmd == "wait":
                out.append({"type": "wait", "ms": int(float(args[0]) * 1000)})
            elif cmd == "waitmap":
                ms = int(float(args[0]) * 1000) if args else 15000
                settle = int(float(args[1]) * 1000) if len(args) > 1 else MAP_SETTLE_MS
                out.append({"type": "waitfor", "what": "the galaxy map", "ms": ms, "settle_ms": settle,
                            "fallback_ms": 3000, "abort": True,
                            "check": (lambda: None if (f := map_check()) is None else f == GALAXY_MAP)
                            if map_check else None})
            elif cmd == "paste":
                out.append({"type": "key", "key": "V", "mods": ["LeftCtrl"], "hold_ms": 100})
            elif cmd == "key":
                out.append({"type": "key", "key": args[0], "mods": [], "hold_ms": MIN_HOLD_MS})
            elif cmd in ("bind", "bind?", "hold"):
                name = args[0]
                a = key_for(name)
                if a is None:
                    if cmd != "bind?":
                        problems.append(f"{name} has no key in your Elite controls, so plotting can't press it.")
                    elif name == "CamZoomIn":
                        problems.append("Galaxy map zoom in (CamZoomIn) has no key in your Elite controls. Plotting "
                                        "is more reliable with one: VoxPilot uses it to hand the controls back to "
                                        "the map before it plots.")
                    continue
                a = dict(a, times=1)
                if cmd == "hold":
                    a["hold_ms"] = int(float(args[1]) * 1000) if len(args) > 1 else 1000
                else:
                    a["hold_ms"] = max(int(a.get("hold_ms", 60) or 60), MIN_HOLD_MS)
                out.append(a)
            else:
                problems.append(f'Unknown step "{line}".')
        except (IndexError, ValueError):
            problems.append(f'Couldn\'t read step "{line}".')
    return out, list(dict.fromkeys(problems))
