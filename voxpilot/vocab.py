"""Elite Dangerous vocabulary, to help speech recognition with the game's words.

* SOUNDS_LIKE fixes common mis-hearings ("material traitor" -> "material trader", "gimble" -> "gimballed")
  before VoxPilot matches commands or reads a station search. Every engine benefits.
* ELITE_TERMS is a vocabulary hint for Whisper (it biases transcription towards these words).
* Windows Speech gets the finder's item names as fixed phrases (see finder.sapi_item_phrases).
"""
from __future__ import annotations

import re

# (pattern, replacement) on normalised lower-case text. Keep these specific: each one should only ever
# turn a mis-hearing into the Elite word, never change something you might really have said.
SOUNDS_LIKE = [
    (r"\bmaterial traitors?\b", "material trader"),
    (r"\bmaterials? traders?\b", "material trader"),
    (r"\btech(nology)? brokers?\b", "technology broker"),
    (r"\binter ?stellar\b", "interstellar"),
    (r"\bgimb(?:le|led|el|aled|alled)\b", "gimballed"),
    (r"\bgimbal led\b", "gimballed"),
    (r"\bmulti ?(?:canon|canons|cannons)\b", "multi cannon"),
    (r"\bheat (?:sync|syncs|think|thinks)\b", "heat sink"),
    (r"\bfr?ame shift (?:dry|drives|dive|drift)\b", "frame shift drive"),
    (r"\bsuper ?cruz\b", "supercruise"),
    (r"\bsuper cruise\b", "supercruise"),
    (r"\bshaft launcher\b", "chaff launcher"),
    (r"\b(?:pop|drop|launch|fire|deploy) (?:the |some )?shaft\b", lambda m: m.group(0).replace("shaft", "chaff")),
    (r"\btry ?tium\b|\btritiun\b|\btritian\b", "tritium"),
    (r"\bpain ?(?:night|ite)\b", "painite"),
    (r"\bvoid (?:opel|oppel|apples?)\b", "void opal"),
    (r"\blow temp\b", "low temperature"),
    (r"\bshin ?(?:rata|rarta|raata|rada)\b", "shinrarta"),
    (r"\bdez ?(?:ra|hra)\b", "dezhra"),
    (r"\bthargoids?\b|\btharg oids?\b|\btar goids?\b", "thargoid"),
    (r"\bbi ?weave\b|\bby weave\b|\bbuy weave\b", "bi weave"),
    (r"\bprism attic\b", "prismatic"),
    (r"\bfer de lance\b|\bfair de lance\b|\bfur de lance\b", "fer de lance"),
    (r"\bcrate (?:mark|phantom)\b", lambda m: m.group(0).replace("crate", "krait")),
    (r"\bkrate\b", "krait"),
    (r"\bdiamond back\b", "diamondback"),
    (r"\bkeel back\b", "keelback"),
    (r"\bcoriolis\b|\bcory ?olis\b", "coriolis"),
    (r"\bfleet carriers?\b", "fleet carrier"),
    (r"\bhard ?point\b", "hardpoint"),
    (r"\blimpits?\b|\blimp its?\b", "limpet"),
]
_COMPILED = [(re.compile(p), r) for p, r in SOUNDS_LIKE]


def elite_fix(text: str) -> str:
    """Correct common mis-hearings of Elite words in a transcript (lower-case, normalised)."""
    t = (text or "").lower()
    for rx, rep in _COMPILED:
        t = rx.sub(rep, t)
    return t


ELITE_TERMS = [
    # ships (often mis-heard, and not in your command phrases)
    "Anaconda", "Python", "Krait", "Federal Corvette", "Imperial Cutter", "Fer-de-Lance", "Mamba", "Chieftain",
    "Asp Explorer", "Cobra", "Viper", "Sidewinder", "Type-9", "Type-10", "Beluga", "Orca", "Dolphin",
    "Diamondback", "Keelback", "Vulture", "Mandalay", "Corsair", "Panther Clipper", "Caspian", "Type-11",
    "Prospector", "Kestrel", "Lynx Highliner", "Copperhead",
    # Law & Disorder
    "record cleaner", "syndicate administrator", "scanner scrambler", "destabiliser", "notoriety",
    # fighters and SRVs
    "Taipan", "Condor", "GU-97", "Trident", "Javelin", "Lance", "Scarab", "Scorpion", "Rhino", "Nomad", "SRV",
    # station finder
    "material trader", "technology broker", "interstellar factors", "universal cartographics", "outfitting",
    "shipyard", "tritium", "painite", "low temperature diamonds", "void opal", "platinum", "palladium",
    "multi-cannon", "gimballed", "turreted", "plasma accelerator", "rail gun", "beam laser", "burst laser",
    "pulse laser", "fragment cannon", "seeker missiles", "torpedo", "mining laser", "abrasion blaster",
    "fuel scoop", "shield generator", "bi-weave", "prismatic", "shield booster", "hull reinforcement", "AFMU",
    "limpet", "refinery", "fleet carrier",
    # places and the rest (most are already in your command phrases)
    "Sol", "Shinrarta Dezhra", "Jameson Memorial", "Colonia", "Sagittarius A", "thargoid", "neutron",
    "hardpoints", "supercruise", "frame shift drive", "FSD", "FSS", "heat sink", "chaff", "ECM", "shield cell",
    "landing gear", "cargo scoop", "flight assist", "silent running", "galaxy map", "system map", "pips",
]
