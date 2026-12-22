"""Help for each tool: how to use the tool, and how to get started with that activity in Elite."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .crewboard import ED, mix
from .theme import UF

# key -> {"name", "tool": [(heading, text)], "start_title", "start": [(heading, text)]}
HELP: dict[str, dict] = {}

HELP["loadout"] = {
    "name": "Ship loadout",
    "tool": [
        ("PICK A SHIP", "Choose a ship and press STOCK (as sold) or EMPTY (cheapest core modules only). "
                        "IMPORT FROM GAME loads any ship you've flown, straight from Elite's journal, engineering "
                        "included."),
        ("FIT MODULES", "Click a slot on the left. Everything that fits it appears below, with its power draw, mass "
                        "and price. Double-click one, or select it and press FIT MODULE. EMPTY SLOT removes it (core "
                        "slots can't be empty). FILTER narrows the list."),
        ("POWER", "Each module has a priority (1 to 5, set with ◀ ▶) and can be switched off with POWER, like the "
                  "game's modules panel. The bars on the right show what's drawn with hardpoints retracted and "
                  "deployed, against your power plant's output. Weapons only draw power while deployed. If you're "
                  "over, the modules Elite would switch off turn red: whole groups go, priority 5 first."),
        ("ENGINEERING", "Select a module, pick a blueprint, grade and roll (100% = a full roll), and press APPLY. "
                        "Below it you'll see which engineers offer that grade and the materials for each roll. The "
                        "tally updates: power, mass, jump range, shields and armor."),
        ("THE TALLY", "Average cost (list prices: hull, armor, modules, rebuy), power, jump range (empty hold, full "
                      "hold, longest single jump), shields, armor, cargo, fuel and mass."),
        ("WHERE TO BUY", "Ranks the nearest outfitters by how many of the build's modules they stock, and lists what "
                         "each is missing. Results open on the Stations page, ready to open in the galaxy map."),
        ("BUILDS", "Type a name in BUILD and press SAVE. Pick one from the list to load it."),
    ],
    "start_title": "GETTING STARTED WITH OUTFITTING",
    "start": [
        ("RATINGS", "Modules come in classes (sizes 1 to 8) and ratings. A is the best performance, D is the "
                    "lightest, E is the cheapest. Explorers love D-rated (light) modules for jump range; fighters "
                    "want A-rated power plants, distributors and shields."),
        ("WHAT MATTERS MOST", "Frame shift drive: jump range. Power plant: enough power for everything. Power "
                              "distributor: how long your weapons, shields and boost last. Shield generator and "
                              "hull: how much punishment you can take. Thrusters: speed and handling."),
        ("POWER", "If you're short of power, set non-essential modules (cargo scoop, fuel scoop, FSD interdictor) to a "
                  "high priority number like 5, so they switch off first when you deploy weapons."),
        ("REBUY", "If your ship is destroyed you pay 5% of its value to get it back. Always keep at least that much: "
                  "the tally shows your rebuy."),
        ("ENGINEERING", "Once you've unlocked engineers, upgrades like Increased Range on the FSD or Dirty Drives on "
                        "thrusters make a huge difference. Plan it here and send the shopping list to the "
                        "Engineering page with ADD FROM MY LOADOUT."),
    ],
}

HELP["materials"] = {
    "name": "Engineering",
    "tool": [
        ("YOUR MATERIALS", "Read from Elite's journal: the full list Elite writes when you load the game, then every "
                           "pickup, trade, discard and craft. Filter by raw, manufactured or encoded."),
        ("BLUEPRINTS YOU WANT", "Pick the module type, blueprint and grade, and how many rolls per grade, then ADD. "
                                "Each blueprint counts every grade from 1 up to the one you pick. ADD FROM MY LOADOUT "
                                "adds everything planned on the Ship loadout page."),
        ("WHAT YOU NEED", "Every material your list needs, how many you have, and how many you're short. Short ones "
                          "come first, in red."),
        ("TRADERS & BROKERS", "Buttons that find the nearest raw, manufactured or encoded material trader, and "
                              "Guardian or human technology broker. Results open on the Stations page."),
    ],
    "start_title": "GETTING STARTED WITH ENGINEERING",
    "start": [
        ("WHAT IT IS", "Engineers upgrade your modules: more jump range, stronger shields, faster ships, harder-"
                       "hitting weapons. Each engineer works on certain modules, up to a certain grade (1 to 5)."),
        ("UNLOCK ENGINEERS", "Each engineer needs an invitation (usually a reputation, rank or a task), then a "
                             "contribution, before they'll work for you. Felicity Farseer (FSD), Elvira Martuuk "
                             "(FSD, shields) and the Dweller (power distributors) are common first picks. Odyssey "
                             "players can also start with the Colonia engineers."),
        ("GATHER MATERIALS", "Raw materials: from planet surfaces in the SRV, and from mining. Manufactured: from "
                             "destroyed ships and signal sources. Encoded: from scanning ships, wakes and data points. "
                             "Use a material trader to swap a surplus for what you're short of."),
        ("ROLLING", "Each roll at a grade fills its progress bar. When the bar is full you can move up a grade. Pin a "
                    "blueprint at an engineer to roll it later at any engineer's remote workshop (for that grade)."),
        ("EXPERIMENTAL EFFECTS", "Once you're at a high grade you can add an experimental effect (one per module), "
                                 "such as Mass Manager on the FSD."),
    ],
}

HELP["trade"] = {
    "name": "Trade",
    "tool": [
        ("ROUTE PLANNER", "Start from where you're docked (USE WHERE I'M DOCKED, filled in from the journal along "
                          "with your cargo space and credits), set hops, distance and filters, and press PLAN "
                          "ROUTE. Spansh can take a minute or two."),
        ("THE ROUTE", "Each hop says where to buy, what (tonnes and prices), where to sell, the distance and the "
                      "profit, with a running total. When you dock at a hop's destination it's ticked off and the "
                      "next one is highlighted. Open the galaxy map with the next stop or the selected one copied."),
        ("COMMODITY FINDER", "Pick a commodity and find where to buy it cheapest or sell it for the most, nearby. "
                             "Double-click something in your hold to find the best place to sell it."),
    ],
    "start_title": "GETTING STARTED WITH TRADING",
    "start": [
        ("THE IDEA", "Buy goods where they're cheap (high supply) and sell where they're wanted (high demand). "
                     "Profit per tonne times cargo space is your profit per trip, so cargo space is everything."),
        ("A FIRST SHIP", "A Cobra Mk III or Type-6 with cargo racks in every optional slot is a good start. Later, "
                         "a Python or Type-7, then a Type-9, Cutter or Panther Clipper. Check the pad size: large "
                         "ships can't dock at outposts."),
        ("PLANNING", "Plan multi-hop routes so you never fly empty. Shorter hops and stations close to the star "
                     "mean more trips per hour. Prices change as players trade, so check before you buy."),
        ("SAFETY", "Pirates interdict traders. Keep a shield and some spare credits for rebuy, and submit to "
                   "interdictions only if you can't escape (submitting gives a quicker FSD cooldown)."),
    ],
}

HELP["mining"] = {
    "name": "Mining",
    "tool": [
        ("THIS SESSION", "Tonnes refined and per hour, asteroids prospected (with what they hold and any "
                         "motherlode), limpets launched and what's in your hold. FIND BEST PRICE searches nearby "
                         "buyers of the selected commodity, best price first."),
        ("FIND RESOURCES TO MINE", "Pick a commodity, optionally a ring type, reserves and minimum hotspots, and "
                                   "press SEARCH NEARBY. You get rings with hotspots of it, nearest first, and the "
                                   "other hotspots in each ring. Double-click to open the galaxy map with it copied. Below are the rings "
                                   "you've scanned in your current system."),
        ("GUIDE", "Which ring type and mining method usually suit each commodity."),
    ],
    "start_title": "GETTING STARTED WITH MINING",
    "start": [
        ("A MINING SHIP", "Something with plenty of optional slots: a Cobra Mk III to start; a Python, Krait Mk II or "
                          "Type-7 later. Fit a refinery, a prospector limpet controller, a collector limpet "
                          "controller, cargo racks, and mining lasers on the hardpoints. Buy limpets at the "
                          "station (Advanced Maintenance)."),
        ("FIND A HOTSPOT", "Use FIND RESOURCES TO MINE, or scan a ring yourself: honk, use the FSS, then map the ring "
                           "with probes to reveal its hotspots. Pristine reserves hold the most."),
        ("LASER MINING", "In a hotspot, fire a prospector limpet at an asteroid to see what it holds. If it's rich in "
                         "what you want, laser it: fragments drift off and your collector limpets bring them in, "
                         "and the refinery turns them into tonnes. Platinum and Tritium are classic laser targets."),
        ("CORE MINING", "For Low Temperature Diamonds, Void Opals and other gems. Fit a pulse wave analyzer to spot "
                        "motherlode asteroids, seismic charge launchers to crack them, and abrasion blasters for "
                        "surface deposits. Prospectors confirm a motherlode before you start."),
        ("SELLING", "Prices swing a lot between stations: FIND BEST PRICE finds the best nearby. Big loads can "
                    "flood a station's demand, so check how much it wants."),
    ],
}

HELP["exploration"] = {
    "name": "Exploration",
    "tool": [
        ("THIS SYSTEM", "Bodies you've scanned in the system you're in: type, distance, whether they were already "
                        "discovered or mapped, landable, terraformable, and whether they're worth mapping (Earth-like, "
                        "water and ammonia worlds, and terraformables). Plus your trip so far: jumps, distance, first "
                        "discoveries."),
        ("FIND", "The nearest known bodies of a type (Earth-like worlds, black holes, neutron stars and more), or "
                 "planets with Guardian, Thargoid, geological or biological signals. Double-click to open the galaxy map with it copied."),
        ("NEUTRON ROUTE", "Type a start, destination and your jump range, then press PLOT NEUTRON ROUTE. Each stop "
                          "is a neutron star to fly through; the jumps column says how many jumps to reach it. "
                          "Stops tick off as you arrive. One click opens the galaxy map with the next stop copied."),
        ("ROAD TO RICHES", "VoxPilot's Road to Riches planner: a route of nearby planets worth scanning (and "
                           "mapping) for money. Plan it, then follow it stop by stop."),
    ],
    "start_title": "GETTING STARTED WITH EXPLORATION",
    "start": [
        ("A SHIP", "Jump range comes first: a light ship with a good FSD (engineered for range, if you can), a fuel "
                   "scoop (vital), a detailed surface scanner for mapping, and an AFMU to repair modules. An Asp "
                   "Explorer, Diamondback Explorer, Krait Phantom or Mandalay are popular."),
        ("SCAN A SYSTEM", "Jump in, honk (the discovery scanner) to reveal bodies, then open the Full Spectrum "
                          "Scanner to identify them. Scanning pays a little; mapping pays much more."),
        ("MAP THE VALUABLE ONES", "Earth-like, water and ammonia worlds and terraformable planets are worth mapping "
                                  "with probes (fly close, fire probes until it's covered). Being first to discover "
                                  "and first to map pays the most."),
        ("NEUTRON STARS", "Flying through a neutron star's jet cone supercharges your FSD for one jump (four times "
                          "the range, six with an SCO drive). It wears the FSD a little each time, so carry an AFMU. "
                          "The NEUTRON ROUTE tab plans a chain of them."),
        ("SELLING", "Sell data at Universal Cartographics, found at most stations. It's lost if you die, so sell "
                    "it now and then on long trips."),
    ],
}

HELP["exobio"] = {
    "name": "Exobiology",
    "tool": [
        ("SAMPLING", "Every biological signal on each planet in your system (from your FSS scans), one row each: its "
                     "genus once you map the planet (with the species of that genus that suit the planet), the "
                     "species once you scan it, your samples of it and what it pays. Signals you haven't mapped yet "
                     "show as unknown. While you sample, the "
                     "big numbers show the species, how many samples you have, and your live distance from the "
                     "previous ones. It turns green once you're far enough away for the next sample."),
        ("UNSOLD DATA", "Species you've finished but not sold, and their value. They're lost if you die."),
        ("FIND SPECIES", "Pick a species (most valuable first) and find the nearest bodies where players have logged "
                         "it, leaving out bodies where you've already analyzed that species (from your journals). "
                         "Type a number in WITHIN … LY to only search that far from where you are (blank: any "
                         "distance); it's remembered and applies to both searches. Double-click to open the galaxy map with it copied."),
        ("FIRST FOOTFALL", "Tick ONLY PLANETS WITHOUT A FIRST FOOTFALL THAT SUIT THIS SPECIES to find planets where "
                           "the first footfall should still be yours. It's a Spansh bodies search built on a Stratum "
                           "Tectonicas search: planets nobody has sent in data on since before Odyssey (so nobody has "
                           "landed there with a tool that reports it), up to 0.45 g, within 2000 ly (or your WITHIN … "
                           "LY), nearest first. Only the planet types and atmospheres change, to the ones the species "
                           "picked grows on. Each planet is then checked against the species' full environment "
                           "(gravity, temperature, pressure, volcanism): ones that suit it come first, then ones that "
                           "miss on one thing (it says which). Planets you've already scanned yourself, and ones your "
                           "journals say someone has set foot on, are left out. Someone who shares no data could still have been there."),
        ("BUTTONS", "FIND VISTA GENOMICS (where to sell) and FIND PIONEER SUPPLIES (where to buy the sampler and "
                    "suits) open on the Stations page."),
    ],
    "start_title": "GETTING STARTED WITH EXOBIOLOGY",
    "start": [],                                   # filled from commanderwin's guide
}

HELP["combat"] = {
    "name": "Combat",
    "tool": [
        ("THIS SESSION", "Kills, bounties and combat bonds earned since you loaded the game, vouchers still to hand "
                         "in (by faction), your ship's rebuy, interdictions and deaths."),
        ("FIND COMBAT", "Pick an activity (conflict zones, pirate attacks, low-security bounty hunting or anarchy "
                        "systems) and find the nearest systems for it. Double-click to open the galaxy map with it copied."),
        ("SERVICES", "Find the nearest Interstellar Factors (hand in vouchers from other factions, clear fines), "
                     "rearm, repair, refuel or black market."),
    ],
    "start_title": "GETTING STARTED WITH COMBAT",
    "start": [
        ("A SHIP", "A Viper Mk III or Cobra Mk III to start, then a Vulture, Krait Mk II, Fer-de-Lance or Python. "
                   "A-rated shields, power distributor and power plant matter most. Fit a kill warrant scanner to "
                   "earn bounties from other jurisdictions too."),
        ("BOUNTY HUNTING", "Go to a Resource Extraction Site (RES) or a nav beacon in a populated system. Scan ships: "
                           "attack only those marked WANTED, or the police join in against you. Low and normal "
                           "intensity RES are good places to learn."),
        ("CONFLICT ZONES", "In systems at war, drop into a Conflict Zone and choose a side in the functions panel. "
                           "You earn combat bonds for each enemy ship. Low intensity zones are the gentlest start."),
        ("STAY ALIVE", "Manage power: pips to SYS for shields, to WEP for weapons. Leave (boost away and jump) when "
                       "shields are down and your hull is falling. Always keep enough credits for rebuy."),
        ("GET PAID", "Hand in bounty vouchers and combat bonds at a station of the faction that issued them, or at "
                     "Interstellar Factors. Vouchers are lost if you die."),
    ],
}

HELP["aliens"] = {
    "name": "Xeno",
    "tool": [
        ("GUARDIAN", "Find the nearest Guardian ruins (relic towers and obelisks), Guardian structures (data "
                     "terminals with blueprints), beacons, codex obelisks, pylons, sentinels or brain trees, or any "
                     "Guardian site. One row per planet: what's been logged there and how many. Double-click to open "
                     "the galaxy map with it copied. NEAREST GUARDIAN TECH BROKER finds where to unlock Guardian modules."),
        ("THARGOID STRUCTURES", "Find the nearest Thargoid surface sites, barnacles, spires, shipwrecks, devices, "
                                "caustic generators, pods, or scavengers and banshees."),
        ("THARGOID SHIPS", "Systems with Thargoid surface sites, barnacles or wrecks, nearest first: their "
                           "non-human signal sources are where scouts and interceptors turn up. Also known Thargoid "
                           "systems to plot to, and what each threat level means."),
        ("SIGNALS YOU'VE SEEN", "READ MY JOURNALS lists every system where you've seen a Non-Human Signal Source, "
                                "with its threat levels and when you last saw one. Threat 6 and up shows in red."),
        ("WITHIN … LY", "Limits every search on the page to that many light years from you. Leave it blank for any "
                        "distance."),
        ("WHERE THE DATA COMES FROM", "Sites come from Codex entries players have sent in (Spansh). Only planets "
                                      "someone has logged show up, so new finds can be missing."),
    ],
    "start_title": "GETTING STARTED WITH XENO",
    "start": [
        ("GUARDIAN BLUEPRINTS", "Guardian structures have data terminals: power them up with the SRV to get a "
                                "blueprint, then take it, plus materials, to a Guardian technology broker to unlock "
                                "Guardian modules, weapons and fighters."),
        ("GUARDIAN SENTINELS", "Most Guardian structures are guarded by sentinels. Keep your SRV's shields up and "
                               "your ship close for a quick getaway."),
        ("THARGOID SCOUTS", "Drop into Non-Human Signal Sources at threat 4 or 5 to find scouts. Anti-xeno (AX) "
                            "weapons do far more damage to them than ordinary ones."),
        ("INTERCEPTORS", "Threat 6 and up can bring interceptors. Don't fight them without AX weapons, a shutdown "
                         "field neutraliser and a ship built for it. Low-wake out if your modules start shutting "
                         "down."),
    ],
}

HELP["earnings"] = {
    "name": "Earnings",
    "tool": [
        ("WHAT IT COUNTS", "Every credit in and out since you loaded the game, from Elite's journal: sales, missions, "
                           "vouchers, exploration and exobiology data; purchases, fuel, repairs, ammo, rebuys and "
                           "fines. RESET SESSION starts counting from now. The session ends when you close the game "
                           "(its time and credits per hour stop there) and a new one starts when you load in."),
        ("NUMBERS", "Earned, spent, net and credits per hour; earnings by activity; unredeemed bounties and combat "
                    "bonds; and a log of every entry."),
        ("SESSION LOG", "Every game session's earnings, from all your journals (each time the game loads is a "
                        "session). Pick a session to see its earnings by activity and every event; the drop-down "
                        "shows one activity only. The log is kept in VoxPilot's data, so it stays even if old "
                        "journals are deleted. REFRESH reads anything new (it also updates by itself while you play)."),
    ],
    "start_title": "GETTING STARTED MAKING CREDITS",
    "start": [
        ("EARLY ON", "Missions from the station board are the easiest start: deliveries, data couriers and "
                     "passenger trips. Stack several going to the same place."),
        ("REGULAR INCOME", "Trading (see the Trade tool), mining (Mining), exploration (Exploration) and exobiology "
                           "(Exobiology) all pay well once you have the right ship. Exobiology and core mining pay "
                           "the most for the time spent."),
        ("SPEND WISELY", "Keep enough for your rebuy, buy a good ship for the job, and upgrade the modules that earn "
                         "you money first (cargo, refinery, FSD)."),
    ],
}

HELP["carrier"] = {
    "name": "Fleet carrier",
    "tool": [
        ("WHAT IT SHOWS", "Your carrier's location, tritium in the fuel store, the scheduled jump with a countdown, "
                          "finances (balance, reserve, available, taxes), capacity and free space, and your market "
                          "orders. All from Elite's journal."),
        ("FIRST TIME", "Open the carrier's management screen in Elite once, so VoxPilot can read its details. After "
                       "that, jumps, fuel, orders and transfers update as they happen."),
        ("BUTTONS", "OPEN GALAXY MAP (with the carrier's system copied) and COPY SYSTEM NAME."),
    ],
    "start_title": "GETTING STARTED WITH FLEET CARRIERS",
    "start": [
        ("WHAT IT IS", "A fleet carrier is a giant mobile station you own: it stores your ships and modules, can have "
                       "its own market and services, and jumps up to 500 ly at a time."),
        ("BUYING ONE", "Carriers cost about 5 billion credits, from a station with Fleet Carrier Administration. "
                       "They also have a weekly upkeep, more with each service you add, taken from the carrier's "
                       "balance."),
        ("FUEL", "Jumps burn tritium from the fuel store (up to 1,000 t). Mine tritium in icy rings (the Mining tool "
                 "finds hotspots) or buy it, then transfer it to the fuel store."),
        ("JUMPING", "Pick a destination in the carrier's galaxy map. The jump is scheduled about 15 minutes ahead and "
                    "there's a cooldown afterwards. Ships docked on it travel with it."),
    ],
}

HELP["colony"] = {
    "name": "Colonization",
    "tool": [
        ("YOUR COLONIES", "Every system you've claimed (from all your journals, however old), when you claimed it, "
                          "the sites still being built there with their progress, how many are finished, and the "
                          "stations there you've docked at. Click one to show its construction site below."),
        ("CONSTRUCTION SITE", "The site you're docked at, or the newest one still being built (yours first, marked "
                              "★); pick another from the list. Overall progress, and for each commodity how much is "
                              "required, delivered and still needed, how much of it is in your hold right now, and "
                              "what the site pays per tonne. Trips left uses your cargo size."),
        ("BUTTONS", "WHERE TO BUY finds the nearest market selling the selected commodity. OPEN GALAXY MAP opens "
                    "Elite's galaxy map with the site's system copied (Ctrl+V in the search)."),
        ("EARNINGS", "Sites pay for what you deliver, at the price on their list. The Earnings page counts it under "
                     "Colonization, with the profit over what you paid in \"of which trade profit\"."),
        ("IN THE GAME", "Settings > Overlay info > Colonization progress keeps the site's progress, the tonnes "
                        "still needed and what you're carrying for it over the game."),
    ],
    "start_title": "GETTING STARTED WITH COLONIZATION",
    "start": [
        ("WHAT IT IS", "You can claim an uncolonized system near inhabited space and build stations and settlements "
                       "there with deliveries of construction materials."),
        ("CLAIMING", "Talk to the System Colonization contact at a station, pick an unclaimed system close enough to "
                     "a colonized one, then fly there and deploy your claim within the time allowed."),
        ("BUILDING", "Your first construction site appears in the system. Deliver the listed commodities (steel, "
                     "aluminum, CMM composite and so on) before the deadline. A big cargo ship (Type-9, Cutter, "
                     "Panther Clipper) or a fleet carrier makes it far quicker; friends can help deliver."),
        ("NEXT", "Once the first port is built you can plan more facilities. Each one needs its own deliveries."),
    ],
}

HELP["finder"] = {
    "name": "Station finder",
    "tool": [
        ("SEARCH", "Type what you're after (\"5A frame shift drive\", \"material trader\", \"where can I sell "
                   "painite\", \"a Taipan\") and press Enter. Suggestions drop down as you type."),
        ("RESULTS", "The nearest matching stations, with distance, arrival distance, pad size and what matched. "
                    "OPEN GALAXY MAP opens Elite's galaxy map with the station's system copied: click the map's "
                    "search box, press Ctrl+V and plot the route."),
        ("BY VOICE", "\"Navigator, find the nearest station with a 5A frame shift drive\", then \"take me to the "
                     "nearest one\" opens the galaxy map with its system copied."),
        ("THE GALAXY MAP", "VoxPilot checks what's on screen first: if the galaxy map is already open it only copies "
                           "the name, an open cockpit panel is closed first, and on foot or in the SRV it uses that "
                           "map key. If the station is in the system you're in, it's in your navigation panel."),
        ("LAW & DISORDER", "Search for a record cleaner (\"clear my notoriety\") or a syndicate administrator to "
                           "clear your record, and the new modules: scanner scrambler and FSD destabilizer. The "
                           "Copperhead and Anaconda Mk II are ARX early access, so shipyards may not sell them yet."),
    ],
    "start_title": "FINDING THINGS IN ELITE",
    "start": [
        ("OUTFITTING", "Big stations (Coriolis, Orbis, Ocellus) usually stock the most modules. High-tech and "
                       "military economies sell different ships and modules than agricultural ones."),
        ("SERVICES", "Material traders, technology brokers, Interstellar Factors, Vista Genomics and Universal "
                     "Cartographics aren't everywhere: search for them by name."),
        ("PADS", "Small ships dock anywhere; large ships need a large pad (not at outposts). The finder only shows "
                 "stations your ship can dock at."),
    ],
}


HELP["hud"] = {
    "name": "Ship HUD color",
    "tool": [
        ("TWO TABS", "VOXPILOT MOD · LIVE is VoxPilot's own HUD mod: colors change in game straight away. CLASSIC "
                     "· AFTER A RESTART is the fallback: Elite's own color setting, which shows the next time Elite "
                     "starts. Both share your themes and ships."),
        ("SKYBOX DETAIL", "The third tab sharpens the Milky Way and dust clouds (a bigger skybox texture: 4096 or "
                          "8192 instead of 2048) and nebulae (Elite draws all but the nearest at a quarter of the "
                          "resolution, which looks blocky from a distance). It only changes those settings in "
                          "Elite's graphics settings file. Restart Elite to see it."),
        ("INSTALL THE MOD", "On the VoxPilot mod tab, FIND IT locates your game folder (or CHOOSE FOLDER and pick the "
                            "one with EliteDangerous64.exe in it). Close Elite, then INSTALL THE MOD. It downloads "
                            "the free, open-source 3DMigoto engine once (about 5 MB) and adds three files to the game "
                            "folder. UNINSTALL removes exactly those. If EDHM is installed, the button reads MOVE EDHM "
                            "ASIDE AND INSTALL: EDHM's files go to a backup folder and UNINSTALL offers to put EDHM "
                            "back."),
        ("PICK A LOOK", "Choose a theme on the Themes tab, or pick any color with PICK A COLOR. The preview shows a "
                        "cockpit in the new colors (or your own screenshot: MY SCREENSHOT, then CHOOSE "
                        "SCREENSHOT). SAVE AS THEME keeps your own."),
        ("APPLY", "APPLY NOW (mod) or APPLY TO ELITE (Classic). RESET TO DEFAULT puts Elite's orange back; UNDO "
                  "CHANGES goes back to what you had."),
        ("PER SHIP", "On the mod's Ships tab, give each ship its own theme and turn on switching automatically: the "
                     "HUD fades to the new ship's theme as you switch. (The Classic tab has one color for every "
                     "ship.) The themes your ships use (up to "
                     "10) sit on instant keys; others load with a quick settings reload."),
        ("PANELS AND MENUS", "RECOLOR PANELS AND MENUS TOO also themes starport services, ship panels and other "
                             "menus: the window takes the theme's color and text in Elite's orange takes the "
                             "ACCENT color (on the Themes tab; DEFAULT picks a lighter shade of the theme). "
                             "Portraits and other pictures keep their own colors."),
        ("COCKPIT LIGHT", "The light around your cockpit follows the theme too (as EDHM's XML cabin lighting): "
                          "lights right by you go through the theme's colors, lights outside stay as they are."),
        ("ONE THEME, EVERYTHING", "Everything the mod changes (HUD, holograms, menus, menu text in the accent color, "
                                  "cockpit light) takes its colors from the selected theme, so switching theme or "
                                  "ship changes all of it together."),
        ("HOLOGRAMS", "Your ship's and your target's holograms take the theme too. Their shaders also draw stars "
                      "and lights, so the mod only acts while a known hologram is drawing."),
        ("LEFT ALONE", "World shaders that end like the HUD (dust and particle clouds, nebulae, sky reflections, "
                       "refraction, planets) are never touched, and the hologram patch only goes into hologram "
                       "shaders, so the game rebuilds as few shaders as possible. The cockpit side panels' lines "
                       "change only while their own texture is drawn, as in EDHM."),
        ("SHADER CHECK", "After a game update, START A CHECK, play for a minute, then SHOW RESULTS: it lists which of "
                         "Elite's HUD shaders the mod recolors on your PC and which it missed. The check slows "
                         "loading, so it turns itself off when Elite closes (the results are kept)."),
        ("TROUBLESHOOT", "If something in the game looks wrong with the mod on, untick its parts (the HUD, "
                         "holograms, panels and menus) on the mod tab and restart Elite to look again: 3DMigoto "
                         "can't take a patch back out while the game runs. Untick all three first; if that fixes "
                         "it, tick them back one at a time. A part that's off leaves those shaders as the game "
                         "made them."),
        ("SMOOTH PLAY", "The mod adds a few instructions to HUD and menu pixels only. The first time Elite loads "
                        "each shader (first session after installing or updating), the mod checks it once and "
                        "caches the result, so expect a few hitches that session and none after. Themes on "
                        "instant keys switch with no hitch; other changes need a quick settings reload."),
        ("KEYS", "The mod switches themes with F13 to F24, keys no keyboard has. Don't bind those in Elite."),
        ("DOCKED MENU", "Elite draws the starport services menu once and only redraws it when something changes, so "
                        "after a live theme switch it may keep the old colors until you move around the menu."),
    ],
    "start_title": "ABOUT ELITE'S HUD COLORS",
    "start": [
        ("HOW THE MOD WORKS", "Elite draws the HUD with small GPU programs (shaders). The 3DMigoto engine lets "
                              "VoxPilot add a few instructions to just the HUD's shaders as the game loads them, "
                              "running each HUD color through your theme. Nothing else in the game is changed. "
                              "Like any graphics mod, it isn't made by Frontier: use it at your own risk."),
        ("ELITE'S OWN SETTING", "Without mods, Elite lets you remix the HUD's colors with a small settings file "
                                "(GraphicsConfigurationOverride.xml), read when the game starts. The Classic tab "
                                "edits only that file. When you use the mod, set it back to standard on the mod "
                                "tab, or both will change the colors."),
        ("TIPS", "Keep shields, hostile and friendly markers easy to tell apart: some colors make red hostiles look "
                 "like friends. The preview shows them, so check before you apply."),
    ],
}

HELP["riches"] = {
    "name": "Road to Riches",
    "tool": HELP["exploration"]["tool"][-1:] + [
        ("PLAN", "Fill in your start system, jump range, search radius and minimum value, then PLOT ROUTE. Spansh "
                 "finds nearby planets worth scanning (and mapping) and orders them into a route."),
        ("FOLLOW", "GALAXY MAP: NEXT STOP opens Elite's galaxy map with the next system copied. Planets tick off "
                   "as you scan and map them. You can also ask the navigator: \"next stop\"."),
    ],
    "start_title": HELP["exploration"]["start_title"],
    "start": HELP["exploration"]["start"],
}


HELP["voice"] = {
    "name": "Voice commands",
    "tool": [
        ("YOUR COMMANDS", "Each command has an activation word (the crew member: computer, navigator, tactical…), the "
                          "phrases that trigger it, and what it does: key presses, a reply, or a VoxPilot action. "
                          "Add, edit, test or delete commands here; changes save straight away."),
        ("PROFILES", "A profile is a whole set of commands. Switch or make new ones with the Profile menu. IMPORT "
                     "ELITE KEYBINDS reads your own Elite controls so commands press the keys you use."),
        ("TRY IT", "Turn on TEST in the bar at the top to run commands without pressing any keys: handy without the "
                   "game open. START LISTENING (or LISTEN in the bar) and say a command."),
    ],
    "start_title": "GETTING STARTED WITH VOICE CONTROL",
    "start": [
        ("1. YOUR CONTROLS", "Press IMPORT ELITE KEYBINDS first, so VoxPilot presses the keys your game actually uses."),
        ("2. SAY IT LIKE THIS", "Activation word, then the command, in one go: \"Computer, deploy landing gear\", "
                                "\"Navigator, find the nearest material trader\". You can also say the word, wait "
                                "for the reply, then the command."),
        ("3. SETTINGS", "On the Settings page pick the speech engine, your microphone, how strictly commands must "
                        "match, and each crew member's voice."),
        ("4. KEEP ELITE FOCUSED", "Key presses go to the active window. Click back into Elite after using VoxPilot."),
    ],
}

HELP["settings"] = {
    "name": "Settings",
    "tool": [
        ("GENERAL", "Speech engine, microphone, privacy, updates, vJoy, test mode and the rest. Changes save as you go."),
        ("UNINSTALL", "General > Updates > Uninstall VoxPilot… removes VoxPilot and its downloads completely and puts "
                      "back what it changed in Elite (it asks before each step). Or run uninstall.bat (Windows) "
                      "or steamdeck/uninstall.sh (Steam Deck)."),
        ("STEAM DECK", "On the Deck, General has a Steam Deck card: the line to paste into Elite's launch options "
                       "so VoxPilot listens in Game Mode (no window; it beeps when it's ready and stops when you "
                       "quit), with a Copy button, and whether VoxPilot can press keys and has found Elite's "
                       "folders. Push-to-talk, vJoy, Windows Speech and the live HUD mod are Windows only."),
        ("ACTIVATION WORDS & LISTENING", "How VoxPilot listens (activation word, push to talk or always), how long "
                                         "it listens after the word, stop phrases, strictness, your activation words, "
                                         "and which window must be active before keys are pressed."),
        ("VOICES & REPLIES", "Each crew member's voice (ElevenLabs, or free Windows and eSpeak voices) and the lines "
                             "they say."),
        ("VOICE LINES", "Every line VoxPilot can say, in one list: each crew role's lines, each command's reply, "
                        "and VoxPilot's own lines for station searches, the galaxy map and Road to Riches. Pick "
                        "one to change its words (one version per row, picked at random; {braces} are filled in), "
                        "make it silent, preview it or reset it. ALSO SPEAK FOR ACTIONS THAT AREN'T VOICE COMMANDS "
                        "switches off the lines for clicks (Open galaxy map buttons) and game events (arriving at a "
                        "Road to Riches stop), so only what you ask for by voice is answered."),
        ("IN-GAME OVERLAY", "Two parts, over Elite in Borderless or Windowed mode (exclusive Fullscreen covers them). "
                            "The HUD text: see-through text showing whether VoxPilot is listening (who's awake, or "
                            "your push-to-talk key), the command it just ran and what the crew said, fading after a "
                            "few seconds; and while you're sampling a species for exobiology, how far you are from "
                            "your last sample against the distance it needs (red until you're far enough, from your "
                            "first scan until the third or until you leave the planet). Clicks go through it. The helpers: press Ctrl+F11 anywhere, Elite included, "
                            "and VoxPilot itself comes up over the game as a panel with every tool in it, ready for "
                            "the mouse. Drag its orange bar to move it and the bottom-right corner to resize it (it "
                            "remembers); while it's up you can drag the HUD text where you want it too. Ctrl+F11 again "
                            "(or the ✕) puts it away and hands the game back the controls. On the IN-GAME OVERLAY tab "
                            "choose what the HUD text shows, its corner, size, opacity and timing, and the panel's "
                            "opacity."),
        ("IN VR", "Playing Elite in VR through SteamVR, the HUD text and Overlay info float on a screen in the "
                  "cockpit. PLACE IT WHERE I'M LOOKING (or Ctrl+Shift+F11, or \"Computer, move the screen\"): the screen "
                  "follows your gaze; look where you want it and hold still for a moment and it stays there. It "
                  "lives in Elite's seated space, so it moves with the cockpit when you re-center the view. CLOSER, "
                  "FURTHER, BIGGER, SMALLER fine-tune it (by voice too: \"…screen closer\"), RESET puts it back "
                  "below and to the right of your view, BACKDROP sets how dark the panel behind the text is. ONLY "
                  "WHILE ELITE IS THE VR GAME keeps it out of other VR games. VoxPilot never starts SteamVR, and "
                  "when Elite runs on the Oculus/Meta runtime instead of SteamVR the screen can't show. The "
                  "helpers panel stays on the desktop."),
        ("COLORS", "MATCH VOXPILOT'S COLORS TO YOUR SHIP'S HUD (General tab) gives VoxPilot the HUD color you see "
                    "in game: Elite's own color setting (the Classic method) and then the HUD mod's theme for the "
                    "ship you're flying. It changes as you switch ships. Green, yellow, red and blue keep their "
                    "meaning. The in-game overlay's text follows it too, with its own switch on the IN-GAME "
                    "OVERLAY tab."),
        ("OVERLAY INFO", "Live information the HUD text keeps on show, as many as you tick: exobiology (sample "
                         "distance, biological signals in the system, unsold data), earnings (net profit this "
                         "session, credits per hour, credit balance), combat (vouchers to hand in, kills, rebuy), "
                         "exploration (bodies scanned and worth mapping, jumps this session), navigation (jumps "
                         "left on your route and whether the next star can be scooped, where you are), your ship "
                         "(fuel, cargo), colonization progress (the site's progress, tonnes to go and what you're "
                         "carrying for it), mining (tonnes refined, per hour) and your fleet carrier's jump countdown. "
                         "Each line only shows when there's something to say; warnings (low fuel, a rebuy you can't "
                         "afford, an unscoopable star next) are red. SHOWING NOW previews what it would show."),
        ("COMMUNITY DATA", "SEND EXPLORATION AND STATION DATA TO EDDN sends what Elite writes in its journal while "
                           "VoxPilot is running (jumps, FSS and probe scans, body signals, Codex entries, settlements, "
                           "dockings) to EDDN, the relay Spansh, EDSM and Inara get their data from, like ED Market "
                           "Connector. What EDDN's rules forbid is taken out (fines, fuel, where you are on a planet); "
                           "your commander name goes as the uploader and EDDN hides it. Your voice and what you say are "
                           "never sent, and nothing from before VoxPilot started. Untick it to stop. If ED Market "
                           "Connector or EDDiscovery also sends to EDDN, turn one off. The tab shows how many messages "
                           "have gone and any problem."),
        ("HOTKEYS", "Keys that work anywhere, Elite included. TOGGLE LISTENING (Ctrl+F12 to start with) starts or "
                    "stops listening, IN-GAME OVERLAY (Ctrl+F11) brings VoxPilot's helpers up over the game and puts them away: click the box and press the combination you want, TURN OFF switches it off, "
                    "DEFAULT puts back Ctrl+F12. Either Ctrl, Shift or Alt counts. The key still reaches the game, so "
                    "pick one you haven't bound in Elite. The tab also has your push-to-talk key, VoxPilot's window "
                    "shortcuts, and the keys VoxPilot presses itself for the HUD mod (leave those unbound)."),
        ("NAVIGATION BAR", "Which pages get a tab in the bar across the top, and their order: add, remove and move "
                           "them (up to 9; Ctrl+1 to Ctrl+9 follow the order). SETTINGS always stays. DEFAULT puts "
                           "back HOME · VOICE · CREW BOARD · STATIONS · SETTINGS."),
    ],
    "start_title": "GETTING THE BEST RECOGNITION",
    "start": [
        ("MICROPHONE", "A headset mic close to your mouth works far better than a desk mic. Pick it on the General tab."),
        ("ENGINE", "Try the engines on the General tab: some are faster, some more accurate. VoxPilot's own engine "
                   "knows Elite's ship and module names."),
        ("STRICTNESS", "If commands fire by accident, raise strictness; if you have to repeat yourself, lower it."),
        ("WORDS", "Activation words with two or more syllables that you wouldn't say in a sentence work best."),
    ],
}


def show_help(parent, key: str, tab: int = 0, font=UF):
    """The help window for a tool: tab 0 = how to use it, tab 1 = getting started in Elite."""
    h = HELP.get(key)
    if not h:
        return None
    top = tk.Toplevel(parent)
    top.title(f"Help: {h['name']}")
    top.configure(bg=ED["bg"])
    tk.Label(top, text=f"HELP: {h['name'].upper()}", bg=ED["bg"], fg=ED["orange"], font=font(16, True),
             anchor="w").pack(fill="x", padx=18, pady=(14, 4))
    bar = tk.Frame(top, bg=ED["bg"])
    bar.pack(fill="x", padx=18)
    tk.Frame(top, bg=ED["orange"], height=2).pack(fill="x", padx=18)
    fr = tk.Frame(top, bg=ED["bg"])
    fr.pack(fill="both", expand=True, padx=18, pady=10)
    txt = tk.Text(fr, bg=ED["bg"], fg=ED["orange"], relief="flat", wrap="word", font=font(11), padx=4,
                  highlightthickness=0, cursor="arrow")
    sb = ttk.Scrollbar(fr, orient="vertical", command=txt.yview)
    txt.configure(yscrollcommand=sb.set)
    txt.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    txt.tag_configure("h", foreground=ED["bright"], font=font(12, True), spacing1=10, spacing3=4)
    txt.tag_configure("p", spacing3=6)
    tabs = [("HOW TO USE THIS TOOL", h["tool"]), (h["start_title"], h["start"])]
    btns = []

    def pick(i):
        for j, b in enumerate(btns):
            b.configure(bg=ED["orange"] if j == i else ED["panel"], fg=ED["ink"] if j == i else ED["orange"])
        txt.configure(state="normal")
        txt.delete("1.0", "end")
        for head, para in tabs[i][1]:
            txt.insert("end", head + "\n", "h")
            txt.insert("end", para + "\n", "p")
        if key == "exobio" and i == 1:
            from . import commander as C
            txt.insert("end", "COLONY RANGES (MINIMUM DISTANCE BETWEEN SAMPLES)\n", "h")
            txt.insert("end", "   ".join(f"{g} {m:,} m" for g, m in sorted(C.exo_data()["range"].items())) + "\n", "p")
        txt.configure(state="disabled")
        txt.yview_moveto(0)
    for i, (label, _items) in enumerate(tabs):
        b = tk.Label(bar, text=label, font=font(10, True), padx=14, pady=6, cursor="hand2")
        b.pack(side="left", padx=(0, 4), pady=(4, 0))
        b.bind("<Button-1>", lambda e, i=i: pick(i))
        btns.append(b)
    close = tk.Label(top, text="CLOSE", bg=ED["orange"], fg=ED["ink"], font=font(10, True), padx=14, pady=6,
                     cursor="hand2")
    close.bind("<Button-1>", lambda e: top.destroy())
    close.bind("<Enter>", lambda e: close.configure(bg=mix(ED["orange"], "#ffffff", 0.18)))
    close.bind("<Leave>", lambda e: close.configure(bg=ED["orange"]))
    close.pack(pady=(0, 14))
    pick(tab)
    from .popups import popup
    popup(top, parent, 780, 660)
    return top


def help_button(parent, key: str, font=UF, bg=None):
    """A small HELP button for a tool's title bar."""
    b = tk.Label(parent, text="?  HELP", bg=bg or ED["panel"], fg=ED["orange"], font=font(10, True), padx=12, pady=4,
                 cursor="hand2")
    b.bind("<Enter>", lambda e: b.configure(bg=ED["faint"]))
    b.bind("<Leave>", lambda e: b.configure(bg=bg or ED["panel"]))
    b.bind("<Button-1>", lambda e: show_help(parent.winfo_toplevel(), key, font=font))
    return b
