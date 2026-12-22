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

PROFILE_VERSION = 8

# Voices picked from the ElevenLabs library (premade / workspace voices). Change them in the Voices tab.
ROLES = {
    "computer": {  # speaks like a ship's AI: terse, factual, no "sir"
        "tts_voice": "win:Microsoft Zira Desktop",   # free voice: searches, courses (or all lines if chosen)
        "voice_id": "bAq8AI9QURijOtmeFFqT", "voice_name": "Sigma Centauri (AI ship computer)",
        "fallback_voice_id": "SAz9YHcvj6GT2YYXdXww",  # used if Sigma isn't in your ElevenLabs voices
        "fallback_voice_name": "River (calm, neutral)",
        "acks": ["Acknowledged.", "Affirmative.", "Executing.", "Command confirmed.", "Processing. Complete."],
        "wake": ["Online. Awaiting input.", "Ship computer ready.", "Listening, Commander."],
        "prompt": ["Awaiting command input.", "Please state your command.", "Input required, Commander."],
        "timeout": ["No input detected. Returning to standby.", "Standby mode engaged."],
    },
    "navigator": {
        "tts_voice": "win:Microsoft David Desktop",   # free voice: searches, courses (or all lines if chosen)
        "voice_id": "onwK4e9ZLuTAKqWW03F9", "voice_name": "Daniel (steady British navigator)",
        "acks": ["Aye, sir.", "Understood, Commander.", "Right away, sir.", "Copy that, sir."],
        "wake": ["Navigator here.", "Go ahead, Commander.", "Navigation, listening."],
        "prompt": ["Sir? Where to?", "Awaiting your heading, sir.", "Commander?"],
        "timeout": ["Navigator standing by.", "Very good, sir."],
    },
    "tactical": {
        "tts_voice": "win:Microsoft David Desktop",   # free voice: searches, courses (or all lines if chosen)
        "voice_id": "TxWZERZ5Hc6h9dGxVmXa", "voice_name": "Jerry B. (gruff military commander)",
        "acks": ["Yes, sir!", "On it!", "Copy that!", "Affirmative, sir!", "Roger!"],
        "wake": ["Tactical, standing by!", "Weapons ready. Orders?", "Tactical. Go!"],
        "prompt": ["Sir? Orders?", "Waiting on your call, Commander!"],
        "timeout": ["Standing down.", "Holding, sir."],
    },
    "fighter": {
        "tts_voice": "",   # free voice: searches, courses (or all lines if chosen)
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


# 1.5.0: more (and more natural) ways to say each command. New profiles get them built in;
# saved Elite profiles get any that are missing added once (your own phrases are never removed).
EXTRA_PHRASES = {
    # computer
    "LandingGearToggle": ["[put|drop|get|bring] [the|] [landing gear|gear] [down|up]", "gear [down|up]",
                          "[deploy|lower|raise|retract] [the|] gear", "prepare for landing"],
    "ToggleCargoScoop": ["[open|close|deploy|retract] [the|] [cargo hatch|hatch|cargo scoop]",
                         "cargo scoop [open|closed|out|in]", "get ready to scoop [cargo|]"],
    "ShipSpotLightToggle": ["[turn|switch] [the|] lights [on|off]", "[turn|switch] [on|off] [the|] lights",
                            "[headlights|spotlights|spotlight] [on|off|]"],
    "NightVisionToggle": ["[turn|switch] [on|off] night vision", "night vision [on|off]", "i can't see"],
    "ToggleFlightAssist": ["[turn|switch] flight assist [on|off]", "[turn|switch] [on|off] flight assist",
                           "[disable|enable|kill] flight assist", "f a [off|on]", "manual flight"],
    "HyperSuperCombination": ["get us out of here", "let's get out of here", "[spool up|charge] [the|] [f s d|frame shift]",
                              "[engage|charge|start] [the|] f s d", "make the jump"],
    "Supercruise": ["[go|drop|jump] to supercruise", "take us into supercruise", "supercruise [now|]"],
    "Hyperspace": ["jump to the next system", "[engage|start] [the|] jump", "hyperspace [now|]"],
    "UseBoostJuice": ["[hit|punch|use] [the|] boost", "boost [it|now]", "full boost"],
    "SetSpeedZero": ["stop the ship", "[cut|kill] [the|] [throttle|engines]", "[throttle|speed] to zero", "stop"],
    "SetSpeed25": ["[throttle|speed] to twenty five [percent|]", "quarter speed", "slow down"],
    "SetSpeed50": ["[throttle|speed] to [fifty|half] [percent|]", "half speed"],
    "SetSpeed75": ["[throttle|speed] to seventy five [percent|]", "three quarter [throttle|speed]",
                   "[blue zone|optimal speed]"],
    "SetSpeed100": ["[throttle|speed] to [max|maximum|full|one hundred] [percent|]", "full speed [ahead|]",
                    "[max|top] speed"],
    "SetSpeedMinus100": ["back [us|it|] up", "[go|reverse] backwards"],
    "IncreaseEnginesPower": ["[divert|route|transfer|send|more] power to [the|] engines", "engines priority"],
    "IncreaseWeaponsPower": ["[divert|route|transfer|send|more] power to [the|] [weapons|guns]", "weapons priority"],
    "IncreaseSystemsPower": ["[divert|route|transfer|send|more] power to [the|] [systems|shields]",
                             "[reinforce|shore up] [the|] shields", "shields priority"],
    "ResetPowerDistribution": ["[balance|reset|even out|equalise] [the|] [pips|power distribution|distributor]",
                               "[balanced|even] power"],
    "ToggleButtonUpInput": ["go [dark|quiet|silent]", "rig for silent running", "silent running [on|off]",
                            "[turn|switch] [on|off] silent running"],
    "PhotoCameraToggle": ["[open|close|enter|exit] camera [mode|]", "photo mode"],
    "PlayerHUDModeToggle": ["switch to [analysis|combat] mode", "[analysis|combat] [hud|] please"],
    "ExplorationFSSEnter": ["[open|start|use|enter] [the|] [f s s|scanner]", "scan [the|this] system",
                            "let's scan [the|this] system"],
    "RecallDismissShip": ["[call|bring] [the|my] ship [back|in|down]", "[send|dismiss] [the|my] ship away",
                          "[dismiss|send away] [the|my] ship"],
    "EjectAllCargo": ["[jettison|dump] [the|our|my] cargo"],
    "OrbitLinesToggle": ["orbit lines [on|off]"],
    "HeadLookToggle": ["[enable|disable] head [look|tracking]"],
    "HMDReset": ["[recenter|re center|reset] [my|the] [vr|headset|view|seat]", "center [my|the] view"],
    "MicrophoneMute": ["[mute|unmute] [me|my mic|my microphone]"],
    # navigator
    "GalaxyMapOpen": ["[bring up|pull up|show me] [the|] [galaxy map|gal map|galaxy]", "[exit|leave] [the|] galaxy map",
                      "let's [see|look at] the galaxy [map|]"],
    "SystemMapOpen": ["[bring up|pull up|show me] [the|] [system map|sys map]", "[exit|leave] [the|] system map",
                      "let's [see|look at] the system map"],
    "TargetNextRouteSystem": ["[target|select|lock] [the|] next [system|jump|star] [on the route|]",
                              "where's [the|our] next jump", "next [stop|waypoint]"],
    "FocusLeftPanel": ["[bring up|pull up|show me] [the|] [left panel|navigation panel|nav panel|target panel]",
                       "[show me|list] [the|] [destinations|contacts]"],
    "FocusCommsPanel": ["[bring up|pull up|show me] [the|] [comms|comms panel|messages|inbox]",
                        "[check|open] [my|the] [messages|inbox]"],
    "FocusRadarPanel": ["[bring up|pull up|show me] [the|] [role panel|bottom panel|crew panel]"],
    "FocusRightPanel": ["[bring up|pull up|show me] [the|] [right panel|systems panel|ship panel]",
                        "[show me|check] [the|] [modules|inventory|ship status]"],
    "QuickCommsPanel": ["[open|bring up] [the|] chat [box|window]", "[send|write] a message"],
    "OpenCodexGoToDiscovery": ["[bring up|pull up] [the|] codex"],
    "FriendsMenu": ["[show|check] [my|the] friends [list|]"],
    # tactical
    "DeployHardpointToggle": ["[deploy|extend|retract|stow|put away] [the|our] [weapons|guns|hard points]",
                              "[weapons|guns] [out|away|up]", "[arm|disarm] [the|] weapons", "battle stations"],
    "DeployHeatSink": ["[pop|drop|dump|use] [a|the] heat sink", "[we're|i'm|we are] overheating",
                       "cool [us|it] down"],
    "FireChaffLauncher": ["[pop|drop|use|launch|throw] [some|the] chaff"],
    "UseShieldCell": ["[pop|use|fire] [a|the] [shield cell|cell|s c b]", "[recharge|restore] [the|our] shields",
                      "[our|the] shields are down"],
    "ChargeECM": ["[pop|use|fire] [the|] e c m", "[jam|shake] [the|those] missiles", "countermeasures"],
    "SelectTarget": ["[lock on|lock it|target that|lock that]", "[target|lock] [that ship|him|them]"],
    "SelectHighestThreat": ["[target|lock] [the|] [biggest|highest|main] threat", "who's shooting at [us|me]"],
    "CycleNextTarget": ["[target|select] [the|] next [one|ship|contact]", "next [one|contact]"],
    "CyclePreviousTarget": ["[target|select] [the|] [previous|last] [one|ship|contact]"],
    "CycleFireGroupNext": ["[switch|change|cycle] [to the|] next fire group", "[switch|change|cycle] fire groups"],
    "CycleFireGroupPrevious": ["[switch|change|go back] [to the|] previous fire group"],
    "CycleNextSubsystem": ["[target|select] [the|] next subsystem", "next [sub system|module]"],
    "CyclePreviousSubsystem": ["[target|select] [the|] previous subsystem"],
    "CycleNextHostileTarget": ["[target|select] [the|] next [hostile|enemy]", "next enemy"],
    "CyclePreviousHostileTarget": ["[target|select] [the|] previous [hostile|enemy]", "previous enemy"],
    "TargetWingman0": ["[target|select] [wingmate|wing mate] one", "[target|select] [the|] first wingman"],
    "TargetWingman1": ["[target|select] [wingmate|wing mate] two", "[target|select] [the|] second wingman"],
    "TargetWingman2": ["[target|select] [wingmate|wing mate] three", "[target|select] [the|] third wingman"],
    "WingNavLock": ["[lock on to|follow] [my|the] wingman", "[engage|toggle] [wing|] nav lock"],
    "SelectTargetsTarget": ["[target|lock] [whoever|what] [they're|he's|she's] [targeting|shooting]"],
    "TriggerFieldNeutraliser": ["[use|fire|pop] [the|] [neutraliser|neutralizer|shutdown field neutralizer]"],
    # fighter
    "OrderAggressiveBehaviour": ["[go|get] [get|] them", "go get [them|em]", "[take them out|have at them|free fire]",
                                 "[attack|engage] [everything|all hostiles]"],
    "OrderDefensiveBehaviour": ["[watch|cover|guard] [my|our] [back|six|ship]", "[stay|keep] close",
                                "[protect|defend] me"],
    "OrderFocusTarget": ["[go after|take out|hit] [my|that|the] target", "[take|knock] [it|him|that] out",
                         "[engage|attack] that [ship|one]"],
    "OrderHoldFire": ["[stop|quit] [firing|shooting]", "weapons tight", "[don't|do not] [shoot|fire]"],
    "OrderHoldPosition": ["[stay|wait] [there|right there|put]", "[hold|stay at] [your|this] position"],
    "OrderFollow": ["[follow|stay with|stick with] me", "[form|fall] [up|in] [on me|]"],
    "OrderRequestDock": ["[return|come back|head back|get back] to [the|] ship", "[r t b|return to base]",
                         "[come|get] [back|home] [aboard|now]", "[land|dock] now"],
    "OpenOrders": ["[show|bring up] [the|] [orders|fighter orders]"],
}
TEMPLATES = [(t[0], t[1], t[2], list(t[3]) + [p for p in EXTRA_PHRASES.get(t[0], []) if p not in t[3]], *t[4:])
             for t in TEMPLATES]
EXTRA_FOUR_PIPS = ["[all|everything|every pip] to engines", "[all|maximum] power to [the|] engines"]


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


# The overlay's floating screen in VR (1.38.0)
_VR_SCREEN = "[overlay|screen|vr screen|vr overlay]"
VR_COMMANDS = [
    ("vr_place", "computer",
     [f"[move|place|position|put|reposition] [the|my] {_VR_SCREEN}", f"[put|place] [the|my] {_VR_SCREEN} here",
      f"[move|put] [the|my] {_VR_SCREEN} where I'm looking"],
     ["Look where you want it, commander.", "Placing the screen."]),
    ("vr_closer", "computer",
     [f"[bring|move] [the|my] {_VR_SCREEN} [closer|nearer]", f"pull [the|my] {_VR_SCREEN} [in|closer]",
      f"{_VR_SCREEN} closer"],
     ["Closer.", "Moving it in."]),
    ("vr_further", "computer",
     [f"[move|push] [the|my] {_VR_SCREEN} [further|farther] [away|]", f"push [the|my] {_VR_SCREEN} [back|away]",
      f"move [the|my] {_VR_SCREEN} away",
      f"{_VR_SCREEN} [further|farther] [away|]"],
     ["Further away.", "Moving it back."]),
    ("vr_bigger", "computer",
     [f"make [the|my] {_VR_SCREEN} [bigger|larger]", f"[bigger|larger] {_VR_SCREEN}",
      f"{_VR_SCREEN} [bigger|larger]"],
     ["Bigger.", "Enlarging the screen."]),
    ("vr_smaller", "computer",
     [f"make [the|my] {_VR_SCREEN} smaller", f"smaller {_VR_SCREEN}", f"{_VR_SCREEN} smaller"],
     ["Smaller.", "Shrinking the screen."]),
    ("vr_show", "computer",
     [f"[show|open|bring up] [the|my] {_VR_SCREEN}", f"{_VR_SCREEN} on"],
     ["Screen on.", "Overlay up."]),
    ("vr_hide", "computer",
     [f"[hide|close|put away] [the|my] {_VR_SCREEN}", f"{_VR_SCREEN} off"],
     ["Screen off.", "Overlay hidden."]),
    ("vr_reset", "computer",
     [f"reset [the|my] {_VR_SCREEN} [position|]", f"[put|move] [the|my] {_VR_SCREEN} back"],
     ["Screen reset.", "Back where it started."]),
]

# Commands that act on VoxPilot itself (no Elite key needed)
APP_COMMANDS = [
    ("crew_board_open", "computer",
     ["[open|show|reopen|bring up|display|pull up] [the|] crew board", "crew board [on screen|up|]",
      "[show me|let me see] [the|my] crew"],
     ["Crew board on screen.", "Displaying crew board."]),   # switches VoxPilot to its Crew board tab
    ("crew_board_close", "computer",
     ["[close|hide|dismiss|put away] [the|] crew board", "crew board [off|away|down]"],
     ["Crew board closed.", "Hiding crew board."]),
    ("finder_open", "navigator",
     ["[show|open|bring up|pull up] [me|] the [search results|results|station finder]",
      "[show|open|bring up|pull up] [my|the] last [search|search results]",
      "[show|bring up] [the|my] [latest|previous] [search|results]",
      "[display|show] [the|my] [search|station search]", "[back to|go to] [the|] [station finder|search results]"],
     ["Here are the results, sir.", "Station finder, sir."]),
    ("riches_open", "navigator",
     ["[show|open|bring up|pull up|display] [me|] the road to riches",
      "[show|open|bring up|pull up] [the|my|our] [riches route|exploration route|riches planner]"],
     ["Road to riches, sir.", "Here's the route, sir."]),
    ("riches_plot", "navigator",
     ["[plot|plan|find|get|make] [me|us|] a road to riches",
      "[plot|plan|find|get|make] [a|the|a new] [riches route|exploration route|road to riches route]",
      "[plot|plan|start|find] [another|a new] road to riches", "[start|build|create] [a|the] [road to riches|riches route]",
      "let's go exploring", "let's make some money exploring"],
     []),
    ("riches_next", "navigator",
     ["[plot a course to|take me to|take us to|set course for] the next [riches|exploration|route] [system|stop]",
      "[go to|head to|on to] the next [riches|exploration] [system|stop]",
      "[plot a course to|take me to|set course for] the next road to riches [system|stop]",
      "next [riches|exploration] [system|stop]", "where to next", "what's our next stop"],
     []),
    ("riches_clear", "navigator",
     ["[clear|delete|wipe|cancel|reset] [the|my|our] [road to riches|riches route|exploration route]"],
     ["Route cleared, sir.", "Cleared, sir."]),
    ("finder_clear", "navigator",
     ["[clear|delete|wipe|reset] [the|my|our] [search|search results|results|station search]"],
     ["Search results cleared, sir.", "Cleared, sir."]),
] + VR_COMMANDS


def make_app_command(spec) -> dict:
    action, wake, phrases, lines = spec
    return {"id": new_id(), "phrases": list(phrases), "category": "VoxPilot", "enabled": True,
            "activation": [wake], "no_activation": False, "app_action": action,
            "actions": [{"type": "app", "action": action}],
            "reply": {"mode": "custom", "lines": list(lines)} if lines else {"mode": "none", "lines": []}}


def default_roles(words) -> dict:
    import copy
    from .replies import new_role
    return {w: fix_role(copy.deepcopy(ROLES[w])) if w in ROLES else new_role(w) for w in words}


def elite_profile() -> dict:
    cmds = [make_command(t) for t in TEMPLATES if t[4] or t[2] == "fighter"]
    cmds.append(four_pips_command())
    cmds += [make_app_command(a) for a in APP_COMMANDS]
    words = ["computer", "navigator", "tactical", "fighter"]
    return {"name": "Elite Dangerous", "version": PROFILE_VERSION, "activation_words": words,
            "roles": default_roles(words), "target_window": "Elite - Dangerous", "commands": cmds}


def four_pips_command() -> dict:
    # a multi-step example: 4 pips to engines (Down resets to 2-2-2, then Up twice -> 1-4-1)
    return {
        "id": new_id(), "phrases": ["[four|max|maximum] pips to engines", "[full|max] power to engines"] + EXTRA_FOUR_PIPS,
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
    for w, role in p["roles"].items():           # free voice for roles saved before 1.5.7
        if "tts_voice" not in role:
            role["tts_voice"] = ROLES.get(w, {}).get("tts_voice", "")
            changed = True
    for c in p.get("commands", []):
        if "reply" not in c:
            c["reply"] = {"mode": "ack", "lines": []}
            changed = True
    v = p.get("version", 1)
    if v >= PROFILE_VERSION:
        return changed
    is_elite = any(c.get("ed_bind") for c in p.get("commands", []))
    if is_elite and 7 <= v < 8:
        # 1.38.0: the overlay's floating screen in VR
        have = {c.get("app_action") for c in p["commands"]}
        words = p.get("activation_words", [])
        p["commands"] += [make_app_command(a) for a in VR_COMMANDS if a[0] not in have and a[1] in words]
    if is_elite and v < 7:
        # 1.5.9: crew board; 1.5.11: search results; 1.6.0: road to riches
        have = {c.get("app_action") for c in p["commands"]}
        words = p.get("activation_words", [])
        p["commands"] += [make_app_command(a) for a in APP_COMMANDS if a[0] not in have and a[1] in words]
    if is_elite and v < 4:
        # 1.5.0: more natural phrases (only adds; your own phrases stay)
        for c in p["commands"]:
            extra = EXTRA_PHRASES.get(c.get("ed_bind"), []) + (EXTRA_FOUR_PIPS if c.get("ed_combo") ==
                                                                "four_pips_engines" else [])
            for ph in extra:
                if ph not in c["phrases"]:
                    c["phrases"].append(ph)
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
