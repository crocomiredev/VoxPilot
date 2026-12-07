"""Elite Dangerous command templates, roles (voices + personalities) and profile upgrades.

Each template is tied to an Elite binding name, so the .binds importer can fill
in your real keys. The default keys are only a starting point. Use
"Import Elite keybinds" in the app to match your own setup.

Activation words / roles:
    computer  - ship systems         ("Computer, deploy landing gear")   voice: Sigma Centauri (AI)
    navigator - navigation & panels  ("Navigator, open galaxy map")      voice: Daniel
    tactical  - combat               ("Tactical, deploy heat sink")      voice: Jerry B.
    fighter   - ship-launched fighter orders ("Fighter, attack my target") voice: Charlie
"""
from __future__ import annotations

from .profiles import new_id
from .replies import fix_role

PROFILE_VERSION = 3

# Voices picked from the ElevenLabs library (premade / workspace voices). Change them in the Voices tab.
ROLES = {
    "computer": {  # speaks like a ship's AI: terse, factual, no "sir"
        "voice_id": "bAq8AI9QURijOtmeFFqT", "voice_name": "Sigma Centauri (AI ship computer)",
        "fallback_voice_id": "SAz9YHcvj6GT2YYXdXww",  # used if Sigma isn't in your ElevenLabs voices
        "fallback_voice_name": "River (calm, neutral)",
        "acks": ["Acknowledged.", "Affirmative.", "Executing.", "Command confirmed.", "Processing. Complete."],
        "wake": ["Online. Awaiting input.", "Ship computer ready.", "Listening, Commander."],
        "prompt": ["Awaiting command input.", "Please state your command.", "Input required, Commander."],
        "timeout": ["No input detected. Returning to standby.", "Standby mode engaged."],
    },
    "navigator": {
        "voice_id": "onwK4e9ZLuTAKqWW03F9", "voice_name": "Daniel (steady British navigator)",
        "acks": ["Aye, sir.", "Understood, Commander.", "Right away, sir.", "Copy that, sir."],
        "wake": ["Navigator here.", "Go ahead, Commander.", "Navigation, listening."],
        "prompt": ["Sir? Where to?", "Awaiting your heading, sir.", "Commander?"],
        "timeout": ["Navigator standing by.", "Very good, sir."],
    },
    "tactical": {
        "voice_id": "TxWZERZ5Hc6h9dGxVmXa", "voice_name": "Jerry B. (gruff military commander)",
        "acks": ["Yes, sir!", "On it!", "Copy that!", "Affirmative, sir!", "Roger!"],
        "wake": ["Tactical, standing by!", "Weapons ready. Orders?", "Tactical. Go!"],
        "prompt": ["Sir? Orders?", "Waiting on your call, Commander!"],
        "timeout": ["Standing down.", "Holding, sir."],
    },
    "fighter": {
        "voice_id": "IKne3meq5aSn9XLyUdCD", "voice_name": "Charlie (energetic fighter pilot)",
        "acks": ["Wilco!", "Copy that, boss.", "Roger that, sir.", "You got it!", "On it, Commander!"],
        "wake": ["Fighter here, go ahead.", "Standing by, boss.", "Fighter, reading you."],
        "prompt": ["Boss? You there?", "Waiting on orders, Commander."],
        "timeout": ["Copy, I'll hang tight.", "Fighter out."],
    },
}

# (elite bind name, category, activation word, phrases, default key, default mods, reply lines, extra)
# Reply lines: picked at random. "word|word => line" is only used when you said one of those words.
TEMPLATES = [
    # --- ship systems: "computer"
    ("LandingGearToggle", "Ship", "computer", ["[deploy|lower|retract|raise|toggle] landing gear", "landing gear"], "L", [],
     ["deploy|lower => Landing gear deploying.", "retract|raise => Landing gear retracting.", "Landing gear cycling."], {}),
    ("ToggleCargoScoop", "Ship", "computer", ["[deploy|retract|open|close|toggle] cargo scoop", "cargo scoop"], "Home", [],
     ["deploy|open => Cargo scoop deploying.", "retract|close => Cargo scoop retracting.", "Cargo scoop toggled."], {}),
    ("ShipSpotLightToggle", "Ship", "computer", ["[lights|lights on|lights off|toggle lights]"], "Insert", [],
     ["on => External lights on.", "off => External lights off.", "External lights toggled."], {}),
    ("NightVisionToggle", "Ship", "computer", ["night vision", "[toggle|] night vision"], None, [],
     ["Night vision toggled.", "Optical enhancement toggled."], {}),
    ("ToggleFlightAssist", "Ship", "computer", ["flight assist [off|on|]", "toggle flight assist"], "Z", [],
     ["off => Flight assist disengaged. Manual control active.", "on => Flight assist engaged.", "Flight assist toggled."], {}),
    ("HyperSuperCombination", "Ship", "computer", ["[engage|charge|] frame shift drive", "[punch it|engage]"], "J", [],
     ["Frame shift drive charging.", "Frame shift drive engaged. Stand by."], {}),
    ("Supercruise", "Ship", "computer", ["[engage|enter|drop into] supercruise"], None, [],
     ["Supercruise engaged.", "Entering supercruise."], {}),
    ("Hyperspace", "Ship", "computer", ["[engage|] hyperspace [jump|]", "jump"], None, [],
     ["Hyperspace jump initiated.", "Jump sequence initiated."], {}),
    ("UseBoostJuice", "Ship", "computer", ["boost", "engage boost"], "Tab", [],
     ["Boost engaged.", "Thrusters at maximum."], {}),
    ("SetSpeedZero", "Ship", "computer", ["[all stop|full stop|zero throttle|throttle zero]"], "X", [],
     ["Throttle set to zero.", "All stop."], {}),
    ("SetSpeed50", "Ship", "computer", ["[half throttle|throttle fifty|fifty percent throttle]"], None, [],
     ["Throttle at fifty percent."], {}),
    ("SetSpeed75", "Ship", "computer", ["[throttle seventy five|optimal approach speed]"], None, [],
     ["Throttle at seventy five percent."], {}),
    ("SetSpeed100", "Ship", "computer", ["[full throttle|maximum throttle|throttle max]"], None, [],
     ["Throttle at maximum."], {}),
    ("IncreaseEnginesPower", "Power", "computer", ["[power|pips] to engines", "[two|2] pips to engines"], "Up", [],
     ["Power redirected to engines."], {}),
    ("IncreaseWeaponsPower", "Power", "computer", ["[power|pips] to weapons"], "Right", [],
     ["Power redirected to weapons."], {}),
    ("IncreaseSystemsPower", "Power", "computer", ["[power|pips] to systems", "[power|pips] to shields"], "Left", [],
     ["shields => Power redirected to shields.", "Power redirected to systems."], {}),
    ("ResetPowerDistribution", "Power", "computer", ["[balance|reset|equalize] power"], "Down", [],
     ["Power distribution balanced."], {}),
    ("ToggleButtonUpInput", "Ship", "computer", ["[engage|disengage|toggle] silent running", "silent running"], None, [],
     ["disengage => Silent running disengaged.", "Silent running engaged. Heat levels rising."], {}),
    ("PhotoCameraToggle", "Ship", "computer", ["[camera mode|toggle camera|external camera]"], None, [], [], {}),
    ("PlayerHUDModeToggle", "Ship", "computer", ["[switch|toggle|change] [hud|hud mode]", "[analysis|combat] mode"], None, [],
     ["analysis => Analysis mode active.", "combat => Combat mode active.", "HUD mode switched."], {}),
    ("ExplorationFSSEnter", "Ship", "computer", ["[open|start|enter] [f s s|full spectrum scanner]", "scan system"], None, [],
     ["Full spectrum scanner online.", "Initiating system scan."], {}),
    ("RecallDismissShip", "Ship", "computer", ["[recall|dismiss] ship"], None, [],
     ["recall => Recalling ship.", "dismiss => Ship dismissed."], {}),
    # --- navigation & panels: "navigator"
    ("GalaxyMapOpen", "Navigation", "navigator", ["[open|show|close] galaxy map", "galaxy map"], None, [],
     ["open|show => Opening galaxy map.", "close => Closing galaxy map.", "Galaxy map, sir."], {}),
    ("SystemMapOpen", "Navigation", "navigator", ["[open|show|close] system map", "system map"], None, [],
     ["open|show => Opening system map.", "close => Closing system map.", "System map, sir."], {}),
    ("TargetNextRouteSystem", "Navigation", "navigator", ["[next system|target next system|next jump|plot next jump]"], None, [],
     ["Targeting the next system on your route, sir.", "Next jump locked in."], {}),
    ("FocusLeftPanel", "Panels", "navigator", ["[open|show|focus|] [the|] [navigation panel|nav panel|left panel|target panel]"], "1", [],
     ["Navigation panel.", "Opening the nav panel, sir."], {}),
    ("FocusCommsPanel", "Panels", "navigator", ["[open|show|focus|] [the|] [comms panel|communications panel|comms]"], "2", [],
     ["Comms panel.", "Opening comms, sir."], {}),
    ("FocusRadarPanel", "Panels", "navigator", ["[open|show|focus|] [the|] [role panel|bottom panel]"], "3", [],
     ["Role panel.", "Opening the role panel, sir."], {}),
    ("FocusRightPanel", "Panels", "navigator", ["[open|show|focus|] [the|] [systems panel|right panel|ship panel]"], "4", [],
     ["Systems panel.", "Opening the systems panel, sir."], {}),
    ("QuickCommsPanel", "Panels", "navigator", ["[open|show|] [quick comms|chat]"], None, [], [], {}),
    # --- combat: "tactical"
    ("DeployHardpointToggle", "Combat", "tactical", ["[deploy|retract|toggle] hardpoints", "hardpoints", "weapons [hot|cold]"], "U", [],
     ["deploy|hot => Deploying hardpoints, sir!", "retract|cold => Retracting hardpoints, sir.",
      "Hardpoints, aye!"], {}),
    ("DeployHeatSink", "Combat", "tactical", ["[deploy|launch|fire] heat sink", "heat sink"], "V", [],
     ["Heat sink away!", "Deploying heat sink, sir!"], {}),
    ("FireChaffLauncher", "Combat", "tactical", ["[deploy|launch|fire] chaff", "chaff"], "C", [],
     ["Chaff away!", "Deploying chaff, sir!"], {}),
    ("UseShieldCell", "Combat", "tactical", ["[use|fire|activate] shield cell", "shield cell"], "B", [],
     ["Shield cell firing!", "Using shield cell, sir!"], {}),
    ("ChargeECM", "Combat", "tactical", ["[fire|charge|activate] e c m", "e c m"], None, [],
     ["Charging E C M!", "E C M away, sir!"], {}),
    ("SelectTarget", "Combat", "tactical", ["[target ahead|select target|lock target]"], "T", [],
     ["Target locked!", "Locking target, sir."], {}),
    ("SelectHighestThreat", "Combat", "tactical", ["[highest threat|target highest threat|biggest threat]"], "H", [],
     ["Targeting the highest threat!", "Highest threat locked, sir!"], {}),
    ("CycleNextTarget", "Combat", "tactical", ["[next target|cycle target]"], "G", [], ["Next target.", "Cycling targets."], {}),
    ("CyclePreviousTarget", "Combat", "tactical", ["[previous target|last target]"], None, [], ["Previous target."], {}),
    ("CycleFireGroupNext", "Combat", "tactical", ["next fire group"], None, [], ["Next fire group."], {}),
    ("CycleFireGroupPrevious", "Combat", "tactical", ["previous fire group"], None, [], ["Previous fire group."], {}),
    ("CycleNextSubsystem", "Combat", "tactical", ["[next subsystem|cycle subsystem]"], None, [], ["Next subsystem."], {}),
    ("TargetWingman0", "Wing", "tactical", ["[target|select] wingman one"], None, [], ["Wingman one."], {}),
    ("TargetWingman1", "Wing", "tactical", ["[target|select] wingman two"], None, [], ["Wingman two."], {}),
    ("TargetWingman2", "Wing", "tactical", ["[target|select] wingman three"], None, [], ["Wingman three."], {}),
    ("WingNavLock", "Wing", "tactical", ["[wing nav lock|nav lock|follow wingman]"], None, [], ["Nav lock engaged."], {}),
    # --- more Elite actions (added when they're bound in your controls)
    ("SetSpeed25", "Ship", "computer", ["[quarter throttle|throttle twenty five]"], None, [],
     ["Throttle at twenty five percent."], {}),
    ("SetSpeedMinus100", "Ship", "computer", ["[full reverse|reverse full throttle]"], None, [],
     ["Full reverse."], {}),
    ("ToggleReverseThrottleInput", "Ship", "computer", ["[toggle reverse|reverse thrust|reverse throttle]"], None, [],
     ["Reverse thrust toggled."], {}),
    ("EjectAllCargo", "Ship", "computer", ["[eject|jettison|dump] all cargo"], None, [],
     ["Ejecting all cargo."], {}),
    ("OrbitLinesToggle", "Ship", "computer", ["[toggle|show|hide] orbit lines"], None, [], ["Orbit lines toggled."], {}),
    ("HeadLookToggle", "Ship", "computer", ["[toggle|] head look"], None, [], ["Head look toggled."], {}),
    ("HMDReset", "Ship", "computer", ["[reset|recenter] [headset|view]"], None, [], ["View reset."], {}),
    ("MicrophoneMute", "Ship", "computer", ["[mute|unmute] [microphone|mic]"], None, [], ["Microphone toggled."], {}),
    ("OpenCodexGoToDiscovery", "Navigation", "navigator", ["[open|show|] [the|] codex"], None, [], ["Opening the codex."], {}),
    ("FriendsMenu", "Panels", "navigator", ["[open|show|] friends [menu|list|]"], None, [], ["Friends menu."], {}),
    ("CycleNextHostileTarget", "Combat", "tactical", ["next hostile [target|]"], None, [], ["Next hostile."], {}),
    ("CyclePreviousHostileTarget", "Combat", "tactical", ["previous hostile [target|]"], None, [], ["Previous hostile."], {}),
    ("CyclePreviousSubsystem", "Combat", "tactical", ["previous subsystem"], None, [], ["Previous subsystem."], {}),
    ("SelectTargetsTarget", "Wing", "tactical", ["[target|select] [wingman's|wingmans] target", "target their target"], None, [],
     ["Targeting their target."], {}),
    ("TriggerFieldNeutraliser", "Combat", "tactical", ["[activate|fire|trigger] [field|] neutralizer"], None, [],
     ["Neutralizer active!"], {}),
    # --- ship-launched fighter: "fighter"
    ("OrderAggressiveBehaviour", "Fighter", "fighter", ["[engage at will|attack at will|go aggressive|aggressive|weapons free]"], None, [],
     ["Weapons free, engaging at will!", "Going aggressive, boss!", "Engaging at will!"], {}),
    ("OrderDefensiveBehaviour", "Fighter", "fighter", ["[defend the ship|protect the ship|go defensive|defensive]"], None, [],
     ["Defending the ship!", "Copy, going defensive.", "Sticking close, Commander."], {}),
    ("OrderFocusTarget", "Fighter", "fighter", ["[attack my target|engage my target|focus my target|attack target]"], None, [],
     ["Engaging your target!", "On your target, boss!", "Target acquired, moving in!"], {}),
    ("OrderHoldFire", "Fighter", "fighter", ["[hold fire|cease fire]"], None, [],
     ["Holding fire.", "Weapons cold, holding fire."], {}),
    ("OrderHoldPosition", "Fighter", "fighter", ["[hold position|stay here|hold]"], None, [],
     ["Holding position.", "Staying put, boss."], {}),
    ("OrderFollow", "Fighter", "fighter", ["[follow me|form up|on me]"], None, [],
     ["Forming up on you!", "Right behind you, Commander."], {}),
    ("OrderRequestDock", "Fighter", "fighter", ["[return to ship|come home|come back|dock|return]"], None, [],
     ["Returning to the ship.", "Heading home, Commander.", "Coming in to dock."], {}),
    ("OpenOrders", "Fighter", "fighter", ["[open orders|orders menu]"], None, [], ["Orders menu."], {}),
]


# phrase lists as shipped before 1.2.0 (used to upgrade untouched commands)
OLD_PHRASES_V2 = {
    "FocusLeftPanel": ["[navigation panel|nav panel|left panel|target panel]"],
    "FocusCommsPanel": ["[comms panel|communications panel|comms]"],
    "FocusRadarPanel": ["[role panel|bottom panel]"],
    "FocusRightPanel": ["[systems panel|right panel|ship panel]"],
    "QuickCommsPanel": ["[quick comms|chat]"],
    "OrderRequestDock": ["[return to ship|come home|dock|return]"],
}


def make_command(tpl, key=None, mods=None) -> dict:
    bind, cat, wake, phrases, dkey, dmods, lines, extra = tpl
    key = key or dkey
    acts = []
    if key:
        acts.append({"type": "key", "key": key, "mods": list(mods if mods is not None else dmods),
                     "hold_ms": 60, "times": 1, "gap_ms": 80})
    reply = {"mode": "custom", "lines": list(lines)} if lines else {"mode": "ack", "lines": []}
    return {"id": new_id(), "phrases": list(phrases), "category": cat, "enabled": bool(key),
            "activation": [wake], "no_activation": False, "actions": acts, "reply": reply,
            "ed_bind": bind, **extra}


def default_roles(words) -> dict:
    import copy
    from .replies import new_role
    return {w: fix_role(copy.deepcopy(ROLES[w])) if w in ROLES else new_role(w) for w in words}


def elite_profile() -> dict:
    cmds = [make_command(t) for t in TEMPLATES if t[4] or t[2] == "fighter"]
    cmds.append(four_pips_command())
    words = ["computer", "navigator", "tactical", "fighter"]
    return {"name": "Elite Dangerous", "version": PROFILE_VERSION, "activation_words": words,
            "roles": default_roles(words), "target_window": "Elite - Dangerous", "commands": cmds}


def four_pips_command() -> dict:
    # a multi-step example: 4 pips to engines (Down resets to 2-2-2, then Up twice -> 1-4-1)
    return {
        "id": new_id(), "phrases": ["[four|max|maximum] pips to engines", "[full|max] power to engines"],
        "category": "Power", "enabled": True, "activation": ["computer"], "no_activation": False,
        "ed_combo": "four_pips_engines",
        "reply": {"mode": "custom", "lines": ["Maximum power to engines.", "Engine capacitors at maximum."]},
        "actions": [
            {"type": "key", "key": "Down", "mods": [], "hold_ms": 50, "times": 1, "gap_ms": 80},
            {"type": "wait", "ms": 80},
            {"type": "key", "key": "Up", "mods": [], "hold_ms": 50, "times": 2, "gap_ms": 90},
        ]}


def upgrade_profile(p: dict) -> bool:
    """Bring a saved profile up to date. Returns True if anything changed."""
    import copy
    changed = False
    p.setdefault("roles", {})
    for w in p.get("activation_words", []):
        if w not in p["roles"]:
            p["roles"][w] = default_roles([w])[w]
            changed = True
        fix_role(p["roles"][w])
    for c in p.get("commands", []):
        if "reply" not in c:
            c["reply"] = {"mode": "ack", "lines": []}
            changed = True
    v = p.get("version", 1)
    if v >= PROFILE_VERSION:
        return changed
    is_elite = any(c.get("ed_bind") for c in p.get("commands", []))
    if is_elite and v < 3:
        # 1.2.0: panels also accept "open/show/focus (the) …"; fighter "come back"
        tpl_by_bind = {t[0]: t for t in TEMPLATES}
        for c in p["commands"]:
            b = c.get("ed_bind")
            if b in OLD_PHRASES_V2:
                old_list = [x.replace("|fighter panel", "") for x in OLD_PHRASES_V2[b]]
                cur = [x.replace("|fighter panel", "") for x in c["phrases"]]
                if cur == old_list:
                    c["phrases"] = list(tpl_by_bind[b][3])
                else:
                    for ph in tpl_by_bind[b][3]:
                        if ph not in c["phrases"]:
                            c["phrases"].append(ph)
    if is_elite and v < 2:
        by_bind = {c.get("ed_bind"): c for c in p["commands"] if c.get("ed_bind")}
        tpl_by_bind = {t[0]: t for t in TEMPLATES}
        # add reply lines to existing Elite commands; drop the old single spoken action
        for bind, c in by_bind.items():
            t = tpl_by_bind.get(bind)
            if not t:
                continue
            if t[6] and c["reply"].get("mode") == "ack" and not c["reply"].get("lines"):
                c["reply"] = {"mode": "custom", "lines": list(t[6])}
            c["actions"] = [a for a in c["actions"]
                            if not (a.get("type") == "say" and a.get("text") == "Frame shift drive charging")]
            if bind == "FocusRadarPanel":  # "fighter" is now an activation word
                c["phrases"] = [x.replace("|fighter panel", "") for x in c["phrases"]]
        for c in p["commands"]:
            if c.get("ed_combo") == "four_pips_engines" and c["reply"].get("mode") == "ack":
                c["reply"] = copy.deepcopy(four_pips_command()["reply"])
        # fighter word + its commands (they light up once Elite keybinds are imported)
        if "fighter" not in p["activation_words"]:
            p["activation_words"].append("fighter")
            p["roles"]["fighter"] = default_roles(["fighter"])["fighter"]
        for t in TEMPLATES:
            if t[2] == "fighter" and t[0] not in by_bind:
                p["commands"].append(make_command(t))
        # give the standard roles their ElevenLabs voices if they had none
        for w, role in p["roles"].items():
            if w in ROLES and not role.get("voice_id"):
                role.update({k: copy.deepcopy(v) for k, v in ROLES[w].items()})
    p["version"] = PROFILE_VERSION
    return True
