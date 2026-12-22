# Changelog

## 1.38.0
- **The overlay in VR.** Playing Elite in VR through SteamVR, the in-game overlay's HUD text and Overlay info now float on a screen you place in the cockpit (Settings > In-game overlay > In VR). Say "Computer, move the screen" (or Ctrl+Shift+F11, or the button), look where you want it and hold still, and it stays there, in Elite's seated space so it moves with the cockpit when you re-center. "Computer, screen closer / further / bigger / smaller", "…hide / show the screen" and "…reset the screen" fine-tune it. It only shows while Elite is the VR game (switchable), and VoxPilot never starts SteamVR itself. Needs Elite running through SteamVR, not the Oculus/Meta runtime. Works on Windows and on Linux PCs with SteamVR. Existing Elite profiles get the new voice commands.

## 1.37.0
- **Uninstaller.** Settings > Updates > **Uninstall VoxPilot…** (or run `uninstall.bat` on Windows, `steamdeck/uninstall.sh` on the Deck) removes VoxPilot completely: the program folder with its Python packages, speech models and voices; the HUD mod (any EDHM you had is put back); VoxPilot's HUD color and skybox settings (your other graphics settings stay); the vJoy buttons it added to your binds (your own binds stay); the pip download cache; temporary files. On Windows it offers to uninstall vJoy too. On the Deck it also removes the Game Mode launch option from Elite (closing and reopening Steam if needed), the app-menu shortcuts and the virtual-keyboard rule.
- **Station finder knows every module.** About 160 modules from the EDCD list that Spansh uses, including the SCO frame shift drive and the Mk II Supercharge Optimised FSD ("supercharge overdrive"), with the real sizes, grades and mounts of each. A size or grade that doesn't exist is corrected and the navigator says so. Armor can be searched for a named ship. Fixed: the FSD destabilizer and manifest scanner used names Spansh doesn't know, "repair limpet controller" searched for repair shops, and grade H hangars couldn't be asked for.
- **Autofill shows size and grade.** Module suggestions show the sizes and grades they come in, and picking one (or typing "5 sco", "3c gimballed multi") lists its real versions, like "5A Frame Shift Drive (SCO)".

## 1.36.0
- **VoxPilot for Steam Deck.** The same VoxPilot now runs on the Steam Deck, with every feature and update arriving on Windows and the Deck at the same time (one codebase, one GitHub repo, one version number).
  - **Install** in Desktop Mode with one line in Konsole (`curl -fsSL https://raw.githubusercontent.com/crocomiredev/VoxPilot/main/steamdeck/get.sh | bash`). It brings its own Python, speech engine, free voice and speech model into `~/VoxPilot`, so nothing is installed on SteamOS and system updates can't break it, and it adds VoxPilot to the app menu.
  - **Desktop Mode:** the full app with all its pages. **Game Mode:** paste the line from Settings > Steam Deck into Elite's launch options; VoxPilot starts with the game without a window, beeps when it's listening, updates itself, and stops when you quit.
  - Key presses go through a virtual keyboard (uinput), which Elite in Proton reads like a real one; the installer asks once to allow it. Elite's journal, keybinds and graphics settings are found inside its Proton folder (Steam or Frontier-store installs, internal drive or SD card). The mic works through PipeWire, and the free voice is eSpeak NG, bundled.
  - Windows-only parts are hidden on the Deck rather than broken: the live HUD mod (the Classic method is used), vJoy, Windows Speech Recognition and push-to-talk.
- **Updates:** the updater keeps the Deck's own Python and keeps its scripts runnable, and the Game Mode listener checks for and installs updates each time Elite starts.

## 1.35.1
- **Updates show up straight away.** The update check read the version from a GitHub file that's cached for up to 5 minutes after each release, so a new version could be missed right after it came out. It now asks GitHub for the newest commit and reads (and downloads) that exact version.

## 1.35.0
- **Colonization page sees your colony.** Your claimed systems and every construction site are now read from all your journals, not just the last 12, so colonies claimed weeks ago show up (and stay). A new **YOUR COLONIES** list shows each claimed system, when you claimed it, the sites still being built with their progress, how many are finished, and the stations there you've docked at. The site list puts yours first (★) and follows the site you're docked at. Starting the game while docked at a site now counts too, and so does your System Colonisation Ship before its list loads.
- **Colonization page sees your cargo hold.** Elite only lists the hold in the journal when the game loads; after that it's only in Cargo.json. VoxPilot now reads Cargo.json whenever it changes and tracks every purchase, sale, delivery, scoop and refine in between, so IN YOUR HOLD is always current. Commodities are matched on Elite's own names, so ones whose readable name differs (Agri-Medicines, for example) are counted too. The page also shows what each site pays per tonne.
- **Earnings count colony deliveries.** Delivering to a construction site pays at the site's price, and that's now counted (under **Colonization**) in the session totals, credits per hour, the session log and the overlay, with the profit over what you paid for the goods in "of which trade profit". Before, buying the goods counted as spending and the delivery counted as nothing, so hauling for a colony looked like a loss.
- **Other earnings fixes:** moving credits between you and your fleet carrier is no longer counted as spending or earning (it's your money either way); selling your old ship or module when you buy a new one in its place counts as income; module storage and retrieval, on-foot suits, weapons and goods, Apex taxis and dropships, Powerplay pay, legacy fines, exploration and trade data and buying a carrier are now counted; unredeemed vouchers are cleared when you die. Your session log is read again once so older sessions get these fixes too.
- **Plot course is gone: OPEN GALAXY MAP instead.** VoxPilot no longer clicks through Elite's galaxy map to plot routes. Every Plot course button is now **OPEN GALAXY MAP** (or **GALAXY MAP: NEXT STOP / SELECTED**): it copies the system name and opens the map with your key, so you paste it into the search (Ctrl+V) and plot the route yourself. "Navigator, take me to the nearest one" (and "plot a course to…") does the same. The Plot steps editor and its settings are removed. If the map's already open, only the name is copied.
- **Settings > Overlay info: Colonization progress.** Keeps the site you're docked at (or your newest one still being built) on the overlay: percent built, tonnes still to go, what you're carrying for it and trips left.
- **American English** throughout the app, help and README (colonization, color, armor, analyzed, center…). Elite's own names where VoxPilot has to match them (journal fields, Spansh module and commodity names) are unchanged. The overlay's corner setting moves from "centre" to "center" by itself.

## 1.34.0
- **VoxPilot in your ship's colors:** the app's HUD orange now follows the HUD color you see in game. It reads Elite's own HUD color setting (the Classic method, GraphicsConfigurationOverride.xml) and the theme VoxPilot's HUD mod uses for the ship you're flying, and changes live when you switch ships or change a theme. Green, yellow, red and blue keep their meaning, and colors that would be hard to read are lightened. Switch: Settings > General > Colors.
- **The in-game overlay** follows your HUD color too (its own switch on Settings > In-game overlay).
- The Aliens helper is now called **Xeno**.

## 1.33.0
- **Settings > Overlay info:** choose what live information the in-game overlay keeps on show, as many as you like: the exobiology sample distance, biological signals in this system, unsold exobiology data, net profit this session, credits per hour, credit balance, vouchers to hand in, kills this session, rebuy, bodies scanned in this system, jumps this session, jumps left on your route (and whether the next star can be scooped), where you are, fuel, cargo, mining, and your fleet carrier's jump countdown. Each line only shows when it has something to say, warnings (low fuel, a rebuy you can't afford, an unscoopable star next) are red, and the tab previews what it would show right now.

## 1.32.0
- **New Aliens helper** (home screen tile and page), with a Guardian tab and a Thargoid tab.
  - Guardian: find the nearest Guardian ruins, structures (blueprint data terminals), beacons, codex obelisks, pylons, sentinels, brain trees or any Guardian site, and the nearest Guardian technology broker.
  - Thargoid structures: find the nearest Thargoid surface sites, barnacles, spires, shipwrecks, devices, caustic generators, pods, scavengers and banshees.
  - Thargoid ships: systems with Thargoid sites (where non-human signal sources and their ships gather), known Thargoid systems, a threat-level guide, and a list of every Non-Human Signal Source in your journals with its threat level.

## 1.31.0
- **In-game overlay: exobiology sample distance.** From your first scan of a species, the overlay shows it, your samples (1/3, 2/3) and how far you are from your nearest earlier sample against the distance it needs, like the Sampling page: red until you're far enough, then a ✓. It goes away when you take the third sample or leave the planet. Switch it off on Settings > In-game overlay.
- Exobiology: leaving the planet (or jumping) now ends the species you were sampling on the Sampling page too, as in the game, where unfinished samples don't come with you.

## 1.30.0
- **Every helper in the in-game overlay.** Press **Ctrl+F11** (from anywhere, Elite included) and VoxPilot itself comes up over the game as a borderless, always-on-top panel with all its tools (station finder, exploration and Road to Riches, exobiology, trade, loadouts, commander tools, the crew board, settings…), ready for the mouse. Drag its orange bar to move it and the bottom-right corner to resize it; it remembers where. **Ctrl+F11** again (or the ✕) puts the window back as it was and gives the game the controls back.
- **Move the HUD text by dragging it.** While the helpers are up, the overlay's HUD text takes the mouse: drag it anywhere and it stays there (the settings tab follows). The rest of the time clicks go through it as before.
- Settings > In-game overlay has the helpers panel's opacity and an **Open the overlay now** button.

## 1.29.0
- **In-game overlay.** See-through HUD-style text over Elite: whether VoxPilot is listening (who's awake, or "HOLD <key> TO TALK" / "LISTENING · PUSH-TO-TALK"), the command it just ran and what the crew said back, fading after a few seconds. Clicks go straight through to the game and it never takes focus or shows in the taskbar; by default it only shows while Elite is the window in front. **Settings > In-game overlay** chooses what it shows, the corner, text size, opacity, how long lines stay and the distance from the edge. **Ctrl+F11** shows or hides it (change it on the Hotkeys tab). Elite has to be in Borderless or Windowed mode: exclusive Fullscreen draws over it.

## 1.28.3
- **Fixed: push-to-talk often did nothing.** With the Smart and Vosk engines, the speech recognizer closes a phrase at every pause, including the moment after you finish speaking but before you let go of the key, and that phrase was thrown away, so only what came after the pause (usually nothing) was used. Everything you say while the key is held is now kept and joined. With Windows Speech, switching to push-to-talk while already listening now works too.
- **The listener shows push-to-talk:** while listening in push-to-talk it says "HOLD <key> TO TALK", and while the key is held it lights up as "LISTENING · PUSH-TO-TALK" with the mic level (top right, the home page and the pop-out listener).

## 1.28.2
- **Fixed: "certificate has expired" when searching.** On PCs whose root certificates are out of date, secure connections to Spansh (and GitHub, ElevenLabs, EDDN) failed. VoxPilot now also trusts its own up-to-date certificate list (certifi, installed with the update). If a connection still fails over the certificate, the message says why: it checks whether the PC's clock is wrong (and says what to fix in Windows' Date & time settings), otherwise it points to antivirus HTTPS scanning, a firewall or a school/work network.

## 1.28.1
- **Exobiology: the first footfall search leaves out planets you've already scanned** (with the FSS, probes or a nav beacon, from your journals), and the result line says how many. Your journals are read once more on the first search after updating, to learn which planets you've scanned.

## 1.28.0
- **Community data: VoxPilot sends your exploration and station data to EDDN while it's running**, like ED Market Connector, so Spansh, EDSM, Inara and the rest get your discoveries. Jumps, FSS and probe scans, body signals, Codex entries, settlements and dockings go from the journal lines Elite writes from then on, following EDDN's rules: what it forbids is taken out (fines, fuel, your position on a planet, anything "_Localised"), a line about a different system than the one you're in is dropped, nothing goes from the legacy galaxy, refused messages are never resent and unreachable ones wait at least a minute. Your commander name goes as the uploader ID (EDDN hides it). Never your voice or anything you say. **Settings > Community data** switches it off and shows how many messages have gone. If you also run ED Market Connector or EDDiscovery with EDDN on, turn one of them off so nothing is sent twice.

## 1.27.0
- **Exobiology: the first footfall search is rebuilt.** One checkbox, **Only planets without a first footfall that suit this species**, and no more options under it (the database cross-check, the Odyssey method and its include box are gone). It runs a Spansh bodies search built on a Stratum Tectonicas search: planets nobody has sent in data on since before Odyssey, up to 0.45 g, within 2000 ly (or your radius), nearest first, with no biological-signal filter. Only the planet types and atmospheres change, to the ones the species you picked grows on. Each planet is then checked against the species' full environment, so ones that suit it come first, then ones that miss on one thing. Planets your journals say someone has set foot on are still left out.

## 1.26.1
- **Exobiology: the first footfall search leaves out planets someone has mapped with probes.** Most planets it listed already had a footfall that none of the databases showed. The most reliable sign turned out to be in Spansh's own data: it knows a planet's genuses only if someone has mapped it with probes (which lists genuses since Odyssey), and exobiologists who map a planet nearly always land on it. Those planets are now left out with both footfall checks, and the result line says how many. It reads deeper into Spansh's results to make up the numbers.

## 1.26.0
- **Settings > Voice lines: edit every line VoxPilot says.** One list with each crew role's lines, each command's reply, and VoxPilot's own lines that were fixed until now: station searches ("Searching, sir.", "Nearest is…"), plotting a course ("Plotting a course to {system}, sir.", "Course plotted. 3 jumps.", "I couldn't confirm the route…", "We're already in…") and Road to Riches (route ready, next stop, arriving at a stop…). Pick a line to change its words, give it several versions (one is picked at random), make it silent, preview it with example values or reset it. Words in {braces}, such as {system} or {jumps_text}, are filled in each time, and each line lists the ones it can use. A search box filters the list. Role and command lines are the same ones as on Voices & replies and the Commands tab, so edits show on both. VoxPilot's own lines still always use the free voice, never ElevenLabs.
- **Exobiology: first footfall cross-checked across databases.** The "Only planets without a first footfall" search has a new **First footfall check**: **Cross-check databases** (the default) asks Canonn and EDSM about the 40 nearest candidate systems. Planets where Canonn has an organic scan, a Codex report with a surface position or a commander's surface point of interest are left out (someone walked there), and the rest are ranked by how many commanders EDSM says have visited the system, quietest first. Each row says what the databases found. **No report since Odyssey** is still there as its own option and works as before, with its **Include planets reported since Odyssey** box. Your choice is remembered.
- **Switch off speech for actions that aren't voice commands.** Untick **Also speak for actions that aren't voice commands** on the Voice lines tab and VoxPilot stays quiet when you click Plot course (Station finder, Commander and Road to Riches pages) and when you arrive at a Road to Riches stop. Anything you ask for by voice is still answered. Each line on the tab says whether it's said after voice commands, after clicks too, or on its own.

## 1.25.0
- **Exobiology: every signal gets its own row.** The Sampling list now shows each biological signal on a planet separately instead of one line per planet: its genus once you've mapped the planet, the species of that genus that suit the planet (from its atmosphere, gravity, temperature and so on), the species once you've scanned it, your samples (0–3, ✓ when analyzed) and what it pays. Signals you haven't mapped yet show as unknown.

## 1.24.1
- **Exobiology: fewer planets that already have a first footfall.** The footfall search now only lists planets nobody has reported since Odyssey (or that your own scan said were untouched). Planets reported since may well have been landed on, so they're left out unless you tick **Include planets reported since Odyssey (less sure)**. Any Codex site on a planet, geology included, now counts as someone having been down there. It reads deeper into Spansh's results to make up the numbers. Planets you find already footfalled drop out on their own: your scan of them goes into your journal, and the next search leaves them out.

## 1.24.0
- **Exobiology: search for planets without a first footfall** (instead of "unlogged"). No shared data records footfall itself (Elite only writes it in your journal; it never reaches EDDN or Spansh), so VoxPilot uses what does show it: nobody has logged biology there in the Codex, the planet hasn't been reported since Odyssey (surest, listed first), and your own journals: planets a scan of yours said had a footfall, or where you've walked, are left out, and ones your scan said nobody had landed on come first. Still ranked by how well each suits the species you picked. Your journals are read once more on the first search after updating, to learn the footfalls.

## 1.23.1
- **Exobiology: far more exact matches for unlogged planets.** The search used to take the nearest 200 planets with biological signals and the right atmosphere, then check the rest itself, so a picky species (Fonticulua Fluctus needs an icy planet with thin oxygen, 0.23–0.28 g and 143–200 K) could end up with one match in 1000 ly. It now asks Spansh for each of the species' environments directly (planet type, atmosphere, gravity, temperature, and no volcanism where it needs none) and reads several pages deep. If Spansh won't take a filter, or there still aren't enough, it loosens to atmosphere only, then to any planet with biological signals, for near misses. The result line says how many candidates were checked.

## 1.23.0
- **Exobiology: search radius.** Type how many light years from where you are to search in **Within … ly** next to the species (blank means any distance). It's remembered, and applies to both the logged-species search and the unlogged-planets search.

## 1.22.0
- **Hotkey to toggle listening:** Ctrl+F12 starts or stops listening from anywhere, Elite included. Either Ctrl key works.
- **Settings > Hotkeys:** a new tab where you can change that hotkey (click the box and press a combination), turn it off or put the default back. It also has your push-to-talk key, VoxPilot's window shortcuts (Ctrl+S, Ctrl+1–9, Alt+Left) and the keys VoxPilot presses itself for the HUD mod (F13–F22, F24), which should stay unbound in Elite.

## 1.21.1
- **Fixed: voice commands stopped pressing keys** ("Action failed ... expected LP_INPUT instance instead of pointer to INPUT"). The HUD mod's theme keys made a second key sender, which re-declared Windows' SendInput and broke the first one. VoxPilot now makes one sender, on its own handle to Windows, and shares it.

## 1.21.0
- **HUD mod: square nebulae fixed for good, and less work for the game.** The mod was still changing world shaders that only end like the HUD: dust and particle clouds, sky reflections, the scene seen through refraction, planets, and about 60 big shared 3D shaders that only needed the hologram patch for 3 of them. Every changed shader is rebuilt by 3DMigoto, so those are now left exactly as Elite made them: the HUD patch skips shaders with particle buffers, sprite arrays, cube maps, 3D textures, scene color or planet data (none of EDHM's HUD shaders use any of them), and the hologram patch only goes into hologram shaders. Restart Elite once after updating so the old patches go away.
- **HUD mod: the cockpit side panels' main lines take the theme**, as in EDHM: their glowing lines are recolored only while the side panel's own line texture is drawn (EDHM's texture filter), so nothing else in the cockpit changes.
- **Exobiology: the "not sold yet" search uses the species you pick.** Unlogged planets are ranked by how well they suit that species' preferred environment (planet type, atmosphere, gravity, temperature, pressure, volcanism): planets that suit it first, nearest first, then ones that miss on one thing, with what misses. The hint under the species list shows where it grows.

## 1.20.1
- **Menus: the window's main color is back.** 1.20.0 also recolored flat shapes that Elite uses as layers and tints again when it builds a window, which left the main color almost black. Those are left alone again.
- **Menus: orange icons take the theme.** Icons and images drawn in strong HUD orange (mission board icons, faction logos, your ship's picture) now change with the theme. Portraits and photos aren't that saturated, so they keep their colors.
- **Cockpit light:** every light right by you now goes through the theme (as EDHM's "XML" cabin lighting does), not just orange ones, so ships whose cabin glow isn't the classic orange (such as the Mandalay) change too.
- Everything the mod changes takes its colors from the selected theme, so switching theme or ship changes all of it together.

## 1.20.0
- **HUD mod: the cockpit light matches the HUD.** The orange light the HUD casts around your cockpit now takes the theme's color. Like EDHM, only lights right by you (your cockpit) that are HUD orange change, so white cabin lights and lights outside stay as they are.
- **Menus: flat panels and highlights take the theme.** The main menu's highlighted buttons, panel backgrounds and bars in starport services and other menus are drawn by a flat-color shader the mod didn't recognize. It now does (with Panels and menus on), so every menu follows the current ship's theme.

## 1.19.5
- Hologram shaders a shader check learned on your PC no longer override VoxPilot's own settings for the same shaders (so the 1.19.4 hologram fix applies everywhere).

## 1.19.4
- **HUD mod: in-cockpit holograms.** The hologram hull shaders now take the theme for all they draw (they only draw holograms, in the HUD's colors, as Elite's own color setting treats them), not just their pure-red parts.
- **Shader check keeps more:** copies of menu shaders the mod doesn't recognize yet, HUD-like ones it misses, and cockpit-lighting candidates, to extend the mod to the main menu, starport services and the light the HUD casts in the cockpit.

## 1.19.3
- **HUD mod: blocky nebulae fixed.** A shader check showed the nebulae are drawn by a shader that ends exactly like a HUD shader, so the HUD part recolored it and rebuilt it, which made the nebulae blocky. Shaders that read a 3D texture (as nebulae do) are now never patched; no HUD shader uses one. With every part of the mod back on, the nebulae should look as they do without it.

## 1.19.2
- **Classic HUD color: no more per-ship themes.** The Classic tab now sets one color for every ship, and VoxPilot never changes Elite's own color setting when you switch ships. Per-ship themes stay on the VoxPilot mod tab.
- **Elite's own color setting goes back to standard orange** (once, the next time VoxPilot starts while Elite is closed). Earlier versions changed it per ship, and it mixes with the mod's colors. The old file is backed up, and the Classic tab can still set a color on purpose.

## 1.19.1
- Shader check keeps copies of every shader the mod would patch (as well as the hologram candidates) in `data\hudmod\check-shaders`, to track down shaders the HUD patterns catch by mistake (such as the blocky nebulae).

## 1.19.0
- **Customize the navigation bar.** A new **Navigation bar** tab in Settings lets you choose which pages get a tab across the top (any page, such as Exobiology or HUD color), remove the ones you don't use, and change their order, up to 9 tabs. Ctrl+1 to Ctrl+9 follow your order. SETTINGS always stays so you can change it back, and **Default** restores HOME · VOICE · CREW BOARD · STATIONS · SETTINGS. In a narrow window the bar shortens names, then leaves out tabs from the end (never the page you're on).

## 1.18.2
- **Troubleshoot needs an Elite restart.** 3DMigoto can add patches while the game runs but can't take one back out until it restarts, so unticking a part seemed to do nothing. The tab and help now say to restart Elite after changing them, and suggest unticking all three first.

## 1.18.1
- **HUD mod: Troubleshoot.** New checkboxes on the mod tab switch the mod's parts (the HUD, holograms, panels and menus) off one at a time, live, to find which one is behind a graphics problem (such as blocky nebulae). A part that's off leaves those shaders exactly as the game made them; with all three off, 3DMigoto runs with no changes to the game at all.

## 1.18.0
- **Exobiology: find planets whose bio data hasn't been sold yet.** A new checkbox in FIND SPECIES lists planets with biological signals where nobody has logged any of the biology (so nobody has sold it, and the first-logged bonus should be there), leaving out planets where you've analyzed anything. What grows there isn't known until someone scans it, so the species picked isn't used for this. It goes by players' shared data (Spansh), so a commander who shares nothing could have been there first.

## 1.17.3
- **Earnings: sessions end when you close the game.** Before, THIS SESSION carried on counting time after you quit, so credits per hour kept dropping. Now it stops at the moment the game closed and says so; the next session starts when you load in. If Elite crashes or is killed without saying it's closing, VoxPilot notices the game is gone (after 5 quiet minutes) and ends the session at the last thing that happened.
- The session log never joins a closed session onto the next one, even when the next journal starts without a game load.

## 1.17.2
- **Ship hologram recolored again after the December game update.** The update gave the hologram shaders new fingerprints; the mod now knows the new ones (found with a shader check).
- **The shader check now finds hologram shaders itself.** It recognizes them by their structure, not only by fingerprint. Any it finds are remembered on your PC and switched on in the mod straight away, so the next game update that changes them only needs a shader check, not a VoxPilot update.

## 1.17.1
- **Nebula detail** on the Skybox detail tab: fixes nebulae that look blocky or striped until you get close. Elite only draws the nearest nebula in full detail and the rest at a quarter of the resolution. **Sharp** draws distant ones in full detail and three at the highest level; **Very sharp** also doubles the nearest ones' detail. Your own nebula values in the file stay unless you pick a level.

## 1.17.0
- **Sharper skybox.** A new **Skybox detail** tab in Ship HUD color fixes the low-resolution background (blurry or blocky Milky Way, nebulae and dust clouds). It raises the texture Elite draws them into from 2048 to 4096 or 8192 pixels. It only changes that one setting in Elite's graphics settings file (backed up first), and **Elite's default** puts it back. Restart Elite to see it.

## 1.16.4
- **Shader check finds possible hologram shaders.** When a check finishes, VoxPilot lists the shaders that could draw holograms (marking the ones it already knows) and keeps copies of them in `data\hudmod\check-shaders`. This makes it possible to add new hologram shaders after a game update changes them.

## 1.16.3
- **HUD mod: holograms recolor again, and stars and lights don't.** The game draws holograms with the same shaders it uses for stars, lights and ships, so telling them apart by color wasn't reliable. Now the mod only touches those shaders while the game is drawing a known hologram shader (picked out by its fingerprint), and then applies that hologram's own color test: HUD red for your ship's hull, orange for the target hologram, all of it for the outline. Every other draw passes through those shaders unchanged, at no extra cost.
- If a future game update changes a hologram shader, that hologram just stops changing color; nothing else gets recolored by mistake.

## 1.16.2
- **HUD mod: the hologram fix no longer recolors other things.** Before, the shared 3D shaders that draw the holograms recolored any pixel with no blue in it. That caught orange, red and yellow lights, glows and surfaces as well as the hologram. Now they only recolor the exact color Elite draws HUD elements in (pure red before its color matrix), the same test EDHM uses there.

## 1.16.1
- **Course plotting gets into the galaxy map search box.** New default steps, based on a sequence known to work in the current galaxy map:
  - After the map opens, VoxPilot waits 2.5 s more for it to finish loading. It reports open before it takes input, which is why the presses were lost.
  - It presses up twice to reach the search box, since the first press only wakes the map's menus.
  - Key taps are longer (150 ms); the map missed very short ones.
  - After the search, it selects the first result, hands control back to the map (galaxy map zoom in) and holds select to plot.
- If the map is already open, VoxPilot first moves its cursor back to the top left. Plotting to a station in your own system closes the map before opening the navigation panel.
- If a control the steps need is only on your joystick/HOTAS (which VoxPilot can't press), the log now says so and how to fix it.
- New step **bind?** (skipped if the control has no key). **waitmap** takes an optional settle time.

## 1.16.0
- **Smarter course plotting.** VoxPilot now reads Elite's status file when it plots a course:
  - If the galaxy map is already open, it doesn't press the map key (that closed it before) and goes straight to the search.
  - An open cockpit panel is closed first. On foot or in the SRV, it uses that galaxy map key.
  - It waits until the map has actually opened (up to 10 s) instead of a fixed 3 s, then goes on. If the map never opens, it stops, so the system name and Enter don't land in another screen.
  - Once Elite has plotted the route, it tells you: "Course plotted. 3 jumps." If no route turns up (out of range, or the map didn't open), it says so.
- New plot step **waitmap <seconds>** for your own plot steps. Without Elite's status file it waits 3 s, as before.

## 1.15.2
- **HUD mod: the shader check turns itself off.** Exporting shaders slows loading and can cause stutters, so a check now runs for one game session: when Elite closes, VoxPilot keeps the results and switches the export off. **Show results** still shows them afterwards.
- **Fewer settings reloads:** several changes in a row (theme, fade, panels, accent) now send one reload instead of one each, so the game hitches at most once.
- Help: what to expect for smoothness (one-time shader caching after installing or updating, no hitch when switching themes on instant keys).

## 1.15.1
- VoxPilot's GitHub home moved to **github.com/crocomiredev/VoxPilot** (the old address redirects). Updates, links and the app's web identifier now use the new address.

## 1.15.0
- **Ship hologram recolored.** Your ship's and your target's holograms now take your HUD theme. They're drawn by shared shaders that also draw other things, so the mod changes only HUD-colored pixels there (Elite's HUD colors have a blue channel of exactly 0) and leaves the rest alone. The flat HUD shaders are matched exactly as before.
- **Starport services window in your theme, text in an accent color.** The window and panels take the theme's main color, and text in Elite's orange takes a new **accent** color. Pick it per theme on the Themes tab (**Pick accent…**), or **Default** for a lighter shade of the theme. Instant theme keys carry each theme's accent. White text and portraits are unchanged.
- Fixed: editing a theme that sits on an instant key now rewrites the keys (before, the key could keep the old colors).

## 1.14.0
- **Earnings: session log.** A new **SESSION LOG** tab lists every game session's earnings (date, length, earned, spent, net, per hour), built from all your journals, including sessions from before this update. Pick one to see its earnings by activity and every event, and filter the events by activity. The log is saved in VoxPilot's data, so it survives old journals being deleted; each journal is read once.
- **Exobiology: no repeat visits.** Find species leaves out bodies where you've already analyzed that species (all three samples), from your journals. Other species on the same body still show, and the hint says how many bodies were left out.

## 1.13.0
For Elite's **Law & Disorder** update (9 December 2026):
- **Station finder:** new contacts **Record Cleaner** ("clear my notoriety", "clean my record") and **Syndicate Administrator**; new modules **Scanner Scrambler** and **FSD Destabilizer**, plus the Copperhead's **Manifest Scan Neutraliser** and **Emissions Sink Stabilizer**. Spansh's names for these aren't published yet, so VoxPilot searches several spellings.
- **New ships:** the **Copperhead** and **Anaconda Mk II** (both ARX early access: the finder says so, and still searches in case they're on sale for credits), plus the **Type-11 Prospector**, **Kestrel Mk II** and **Lynx Highliner**, which VoxPilot didn't know yet. They're named correctly, need the right landing pad, and can be searched for.
- **Future ships name themselves:** VoxPilot now uses the ship name Elite writes in the journal for any ship newer than its own list.
- "Type 11 Prospector" no longer finds the Prospector Limpet Controller.
- HUD mod help: after a game update, run a Shader check; the docked menu may keep old colors until it redraws.

## 1.12.0
- **The HUD mod now recolors panels and menus**: starport services, ship panels and other 2D menus take your theme too. **Portraits and other pictures keep their own colors**: Elite's UI shaders already know whether a pixel comes from a flat fill, text or a picture, so the mod recolors fills, text and lines, and only recolors a picture when Elite tints it with a HUD color (like a white icon shown in orange). An untinted portrait is never touched.
- **Recolor panels and menus too** on the mod tab switches this on or off live.
- The shader check now reports panel/menu shaders as well as HUD shaders.

## 1.11.2
- **Fixed: "A required privilege is not held" when moving EDHM aside.** EDHM-UI puts EDHM-ini and ShaderFixes in the game folder as links to its own data folder. VoxPilot now removes just those links (EDHM-UI's data stays where it is) and recreates them when you put EDHM back, which needs no admin rights. If moving EDHM aside ever fails, everything goes back and the message says your game folder is unchanged.

## 1.11.1
- **EDHM no longer blocks the HUD mod.** If EDHM (or another 3DMigoto mod) is in your game folder, the button now reads **Move EDHM aside and install**: VoxPilot moves EDHM's files to a backup folder (nothing is deleted) and installs its mod. **Uninstall** offers to put EDHM back exactly as it was. If anything fails partway, EDHM is put back automatically.
- Grayed-out buttons on the mod tab no longer look clickable.

## 1.11.0
- **VoxPilot's own live HUD mod.** The Ship HUD color page now has its own HUD mod, written from scratch on the open-source 3DMigoto engine. Colors change in game straight away, and switching ships fades the HUD to that ship's theme in half a second. **Install the mod** downloads the engine once from its official GitHub release; **Uninstall** removes exactly what it added. It won't overwrite another mod (EDHM, ReShade).
- **Built to last and to stay light.** No copies of Elite's shaders: a few lines of pattern add 7 instructions to the HUD's shaders as the game loads them, so game updates are less likely to break it. Nothing outside the HUD is touched, logging and debug are off, and patched shaders are cached.
- **Instant theme keys.** The themes your ships use sit on F13–F22 (keys no keyboard has), so switching needs no reload.
- **Shader check** shows which of Elite's HUD shaders the mod recolors on your PC, with a local report.
- **The old method is the fallback.** Elite's own color setting moved to a **Classic** tab, used automatically when the mod isn't installed (or when you turn off **Use the VoxPilot mod for my ships**).

## 1.10.4
- **Per-ship HUD colors are more reliable.** When Elite quits, VoxPilot waits until the game has fully closed, then saves the current ship's theme again. So if the game writes its own settings back on the way out, your ship's colors still show next launch.
- **Clearer message:** switching ships says plainly that Elite only reads HUD colors when it starts, so the new colors appear after you restart Elite. The HUD color page shows that too.

## 1.10.3
- **Back button** in the navigation bar (and **Alt+Left**): steps back through the pages you've visited, like a web browser, all the way to Home. It's dimmed when there's nowhere to go back to. "Close the crew board" goes back the same way.

## 1.10.2
- **Station finder: the Rhino and the Nomad.** "Where can I buy a Rhino" and "find a Nomad" now work. Both come from the Elite store rather than stations for now, so the finder says so and lists the nearest stations selling the hangar they need:
  - **Rhino:** Large Planetary Vehicle Hangar or its Mk II.
  - **Nomad:** Vessel Hangar or its Mk II.
- **Hangars by name:** you can search for these hangars directly. "Mk II" is no longer mistaken for a size.

## 1.10.1
- **Popups open on VoxPilot's monitor:** help windows, the command editors, the plot-steps editor and the add-app dialog now open centered over VoxPilot's window, in front, instead of wherever Windows put new windows (usually the main monitor). This works for monitors to the left of or above the main one too: one dialog used to be pushed off those.
- **Pop-out windows:** the first time you pop out the crew board or the mini listener, it opens over VoxPilot's window rather than on the main monitor. After that they remember where you left them, as before.

## 1.10.0
- **Help on every tool:** a **? HELP** button next to each tool's title opens two tabs.
  - **How to use the tool.**
  - **Getting started with the activity in Elite:** mining, engineering, trading, exploration, exobiology, combat, outfitting, fleet carriers, colonization, making credits, HUD colors, voice control and recognition.
- **Exploration** (new tool; Road to Riches is now one of its tabs):
  - **THIS SYSTEM:** bodies worth mapping, plus your trip so far.
  - **FIND:** the nearest Earth-like worlds, black holes, neutron stars, Guardian or Thargoid sites and more.
  - **NEUTRON ROUTE:** a neutron highway plotter. Stops tick off as you arrive, with plot-course buttons.
- **Combat** (new tool):
  - **THIS SESSION:** kills, bounties, bonds and vouchers to hand in by faction, plus your rebuy.
  - **FIND COMBAT:** conflict zones, pirate attacks, low-security and anarchy systems.
  - **SERVICES:** the nearest Interstellar Factors, rearm, repair, refuel and black market.
- **New tabs in existing tools:**
  - **Engineering:** TRADERS & BROKERS.
  - **Trade** (renamed from Trade routes): COMMODITY FINDER (cheapest to buy, best to sell, and selling what's in your hold).
  - **Mining:** GUIDE.
  - **Exobiology:** FIND SPECIES (the nearest logged sites of any species).

## 1.9.0
- **Exobiology** (new Commander tools tile):
  - **Systems:** planets with biological signals in the system you're in, with their genuses once mapped and what each genus's species pay.
  - **Sampling:** the species you're sampling (1/3, 2/3), with a live distance from your previous samples that turns green once you're past that genus's colony range.
  - **Data:** unsold data and its value (lost if you die), and what you've sold this session.
  - **Buttons:** HOW TO GET STARTED (a step-by-step guide, with colony ranges), FIND VISTA GENOMICS and FIND PIONEER SUPPLIES.
  - **Data sources:** species payouts from the EDMC-BioScan tables; colony ranges from the in-game Codex.
- **Mining: find resources to mine** (new tab):
  - **Search:** rings with hotspots of what you want to mine (Platinum, Painite, Low Temperature Diamonds, Void Opals, Tritium and the rest), nearest first. Filter by ring type, reserves and number of hotspots; it also lists the other hotspots in each ring. Plot a course or copy the system.
  - **Your system:** rings you've scanned, with their type, reserves and hotspots.
  - **Tips:** which ring type and mining method suit each commodity.

## 1.8.2
- **All settings on the Settings page**, in three tabs: **General**, **Activation words & listening** and **Voices & replies**. The last two used to be tabs of Voice commands, which is now just your commands.
- **Navigation bar:** **HOME · VOICE · CREW BOARD · STATIONS · SETTINGS** (Ctrl+1 to Ctrl+5). VOICE is back, and SETTINGS is new.
- The classic single window (`--classic`) is unchanged.

## 1.8.1
- **Settings** became a page of their own, opened from a **Settings** tile on Home (they used to be a tab inside Voice commands).

## 1.8.0
- **Navigation bar** now has tabs only for what you need quickly: **HOME · CREW BOARD · STATIONS** (Ctrl+1 to Ctrl+3). Everything else opens from a Home tile, under **VoxPilot** or the new **Commander tools** section.
- **Ship loadout:**
  - **Engineering:** blueprint, grade and roll for each module and the armor, with the engineers who offer it and the materials per roll. Effects on power, mass, power plant, FSD, shields, boosters, armor and hull reinforcement are counted.
  - **Jump range** (empty hold, full hold, longest jump), **shield strength**, armor, cargo and fuel in the tally.
  - **Where to buy:** ranks the nearest outfitters by how much of the build they stock, and shows what's missing.
  - **Import from game** reads each module's engineering too.
- **Engineering materials** (new): your materials from the journal, a wish list of blueprints (or straight from your loadout), and a shopping list of what you're short.
- **Trade routes** (new): multi-hop routes from Spansh's trade router, starting from where you're docked. Hops tick off as you dock, with plot-course buttons.
- **Mining** (new): tonnes refined and per hour, prospected asteroids with motherlodes, limpets used, what's in the hold, and a best-price search for what you mined.
- **Earnings** (new): credits in and out this session by activity, per hour, unredeemed bounties and bonds, and a full log.
- **Fleet carrier** (new): location, tritium, jump countdown, finances, capacity and market orders, from the journal.
- **Colonization** (new): construction site progress, what's still needed, what's in your hold, trips left, and where to buy each commodity.
- None of the new tools is voice-controlled. They only read Elite's journal; nothing in the game's files is changed.

## 1.7.0
- **Ship loadout builder** (new **LOADOUT** tab and Home tile, Ctrl+7):
  - **Fitting:** all 47 ships, stock or empty. Fit armor, core internals, hardpoints, utility mounts and optional internals, following Elite's fitting rules (sizes, military and planetary-approach slots, fighter bays, luxury cabins, Type-11 mining hardpoints, only-one-per-ship modules).
  - **Average cost:** hull, armor, modules, total and 5% rebuy at list prices. Stock builds match the shop price.
  - **Power draw:** output against retracted and deployed draw, as bars by priority group. Per-module priority and power on/off. Modules Elite would switch off when you're over capacity are shown in red.
  - **Mass:** hull plus modules.
  - **Import from game:** load any of your ships from the journal, with priorities, on/off settings and engineered power, capacity and mass. Nothing in the game files is changed.
  - **Builds:** save and load named builds (`data\loadouts.json`).
  - **Not voice-controlled**, by design.
  - **Data:** the Coriolis community dataset (EDCD; game data © Frontier), rebuilt with `tools/build_outfitting.py`.
- **Home** hides the navigation tabs and shows only the listener. The tiles open every page.
- **Narrow windows:** the navigation bar switches to short tab names so the listener keeps its room.

## 1.6.1
- **Station finder: fighters and SRVs for your vehicle bay.** "Navigator, where can I buy a Taipan", "…find a Condor", "…a GU-97", "…guardian fighters", "…a Scorpion SRV", "…a Scarab". Elite sells these by rule rather than by stock, so the finder searches for stations with the right hangar in outfitting plus the matching allegiance (fighters), Guardian tech broker (Guardian fighters) or military economy (Scorpion), and says which rule it used. Windows Speech and Whisper know the names.
- **Search autofill:** suggestions drop down under the search box as you type: modules, ships, fighters and SRVs, services, commodities and filters, including everyday names ("gat" → Multi-Cannon). What you typed first ("5A ", "where can I sell ") is kept. Up/Down, Enter, Tab, click or Escape.
- "sell painite" on its own now searches for buyers.
- **Taskbar icon:** VoxPilot now also sets the icon directly on the Windows window in both sizes (the taskbar uses the large one, which Tk doesn't always set), and the activity log says why if the icon can't be applied.

## 1.6.0
- **Road to Riches route planner** (new **ROAD TO RICHES** tab and home tile): plans an exploration money route of nearby systems with valuable planets (Earth-likes, water worlds, terraformables…), using Spansh's free planner.
  - **Planner:** starts from where you are and uses your ship's jump range from the journal. You can set a destination, search radius, number of systems, minimum body value and maximum distance from the star, and choose mapping value (detailed surface scanner), looping back to the start and avoiding Thargoid space.
  - **The route:** each stop with its bodies, type, distance, credit value and terraformable flag, plus the totals.
  - **Progress from your journal:** systems you reach are ticked off, bodies show as scanned or mapped, and the next stop is highlighted. When you arrive at a stop, the navigator tells you what to scan and what it's worth.
  - **Plot course to next stop** or to a selected stop uses the same galaxy-map steps as the station finder. **Copy system name** and **Clear route** are there too.
  - **Voice:** "Navigator, plot a road to riches", "Navigator, next riches system" ("where to next"), "Navigator, show the road to riches" and "Navigator, clear the road to riches". These lines use the free voice.
  - The route is kept between sessions (`data\riches_route.json`).
- **Taskbar icon:** VoxPilot has its own icon (an Elite-orange "V" with sound waves) on every window and the taskbar. On Windows it also shows as VoxPilot rather than Python.
- Navigation tabs: HOME · VOICE · CREW BOARD · STATIONS · ROAD TO RICHES · HUD COLOR (Ctrl+1 to Ctrl+6).
- Fixed: a few long VoxPilot command phrasings (e.g. "show me my last search results") had more variants than the phrase limit and weren't all recognized. They're split up now, and a test checks every phrase fits.

## 1.5.11
- **Elite vocabulary for better recognition:**
  - **All engines:** common mishearings of Elite words are fixed before matching, e.g. "material traitor" → material trader, "gimble" → gimballed, "multi canon" → multi-cannon, "heat sync" → heat sink, "shin rata dez ra" → Shinrarta Dezhra, "crate mark two" → Krait Mk II.
  - **Whisper:** gets a hint list of Elite terms (ship names, modules, commodities, services, places).
  - **Windows Speech:** station searches now match fixed phrases for every module, ship, commodity and service the finder knows (500+), with sizes, ratings and mounts ("find a five a frame shift drive"). That's far more accurate than free dictation, which remains only as a fallback.
  - The finder also understands plurals ("railguns", "life supports").
- **Your search text is shown:** when the navigator starts a search by voice, VoxPilot switches to the Station finder page straight away, with what you said in the search box while it searches.
- **Last results are remembered:** they're shown again whenever you come back to the Station finder, even after restarting VoxPilot. Only the search's meaning (e.g. "4A gimballed Multi-Cannon") and the stations are saved, never your words. **"Navigator, show the search results"** brings them up.
- **Clear results:** a **CLEAR RESULTS** button, or **"Navigator, clear the search results"**.

## 1.5.10
- **"Computer, open the crew board" now switches to the Crew board tab** in VoxPilot's window instead of opening a separate window. If VoxPilot is minimized it comes back up, and if Elite had keyboard focus it's handed straight back, so your next commands still reach the game. **"Computer, close the crew board"** returns to the tab you were on before (and closes the pop-out window if that's open). The pop-out window is still there: right-click the board.

## 1.5.9
- **"Computer, open the crew board":** reopens the crew board in its own always-on-top window, so you can bring it back over the game by voice. Other phrasings work too: "show/reopen/bring up the crew board" and "show me my crew". **"Computer, close the crew board"** hides it. Existing profiles get both commands added.
- **VoxPilot actions:** commands can now act on VoxPilot itself (open or close the crew board, show the station finder, turn test mode on or off). Add one to any command with the new **◢ VoxPilot** button.
- **Fixed:** the navigation bar's listener kept showing the crew member's name (e.g. "LISTENING · COMPUTER") after the listening window had ended. It now reads who's actually listening, so the name clears as soon as the window closes, however it ends.

## 1.5.8
- **Voice clips can never be published:** ElevenLabs clips (`data\voice_cache`) and all audio formats are ignored by git everywhere in the project. A pre-commit check (`tools/git-hooks`) refuses to commit them or anything from `data\`, and a test fails if one is ever tracked. No clip has ever been committed.
- **Fixed: Windows voices never played** (station searches, courses and any role on its free voice). VoxPilot spoke through the pyttsx3 library, which shares one Windows speech engine across the app. Listing your installed voices on the Voices page used that engine from another thread and stopped it, which Windows' speech component doesn't tolerate, so every later line was silently dropped. Windows voices now play through a small dedicated speech helper (Windows' own System.Speech) in a separate process. Nothing else in VoxPilot can upset it, it starts each line straight away, and it restarts itself if it ever stops. If a line still can't be spoken, the log now says why.

## 1.5.7
- **Free voices for the station finder:** search results, "plotting a course…" and the finder's questions are always spoken with a free, offline, non-AI voice. They never use ElevenLabs or spend credits.
- **Free voice per role:** under **Voices & replies**, each crew role has a **Free voice**:
  - Windows' built-in voices (David, Zira and any others installed).
  - eSpeak NG, a free, open-source voice with a classic robotic computer sound. **Get eSpeak NG (free)** installs it from its official GitHub releases.
  - **▶ Test** plays a sample.
  - **Use the free voice for all of this role's lines** switches that role off ElevenLabs entirely.
  - Defaults: Zira for the Computer, David for the navigator and tactical, and Windows' default voice for the fighter. If a chosen voice isn't on your PC, Windows' default voice is used.

## 1.5.6
- **Plotting to a station in your current system:** if you're already in the system the station is in, VoxPilot doesn't open the galaxy map (Elite can't plot a route to the system you're in). It copies the station's name, opens your navigation panel where the station is listed, and the navigator tells you how far it is from the star: "We're already in Wolf 359, sir. Big Port is 80 light seconds from the star. I've opened the navigation panel so you can select it." If you're docked at that station, it just says so. Elite has no keyboard search for stations inside a system, so the last click (select it and lock it as your destination) is yours. The in-system steps can be edited under **Plot steps…**.
- **No more double voices:** through speakers, the mic could hear the crew's own replies. Right after station results, when the crew listens without an activation word, that could start another search, so two replies played. VoxPilot now ignores the mic while the crew is talking and for a moment after. With the Smart, Vosk and Whisper engines, the audio is dropped before recognition. If you use headphones and want to talk over the crew, untick **Ignore the mic while the crew is talking** in Settings → Privacy.

## 1.5.5
- **Test mode:** try VoxPilot without the game. Click **TEST** in the navigation bar's listener, or tick **🧪 Test mode (no key presses)** on the Voice commands page.
  - Commands fire as normal: the crew replies, the crew board animates, and searches and "plot a course" work.
  - Nothing is pressed (no keys, mouse buttons or vJoy buttons), and the log shows what would have been pressed ("🧪 Test mode: would press L").
  - Elite doesn't need to be open or the active window.
  - While it's on, the listener turns blue and reads "TEST MODE". It's never saved, so VoxPilot always starts with it off.

## 1.5.4
- **Windows Speech is more accurate:** the "also understand natural phrasing" option ran Windows' free dictation alongside your commands. Dictation is far less accurate than your command list, and it often won with a misheard sentence. It's now off by default, and turned off once for everyone upgrading. Commands don't need it any more: the starter profile has over 1,300 built-in phrasings, including natural ones.
- **Station finder on Windows Speech without dictation getting in the way:** searches and course requests have their own grammars. Free dictation is only allowed *after* an opener such as "find…", "where can I buy…", "I need…", "take me to the nearest…" or "plot a course to…", so it can't compete with ordinary commands. While the navigator waits for the rest of a search, plain dictation switches on for just those few seconds.
- The option is still there, renamed "Also try free dictation for everything", if you want it.
- "I'll take number two" and "go with result three" now plot a course too.

## 1.5.3
- **Full-sentence commands, no waiting:** say "Computer, deploy landing gear" in one go. When you pause briefly after the activation word, the speech engine often ends the sentence there. Before this version, the crew then answered "Online. Awaiting input." straight away, talking over the rest of your sentence and making you wait for it. Now the crew only says its "listening" line once you've actually stopped after the activation word. If the command follows, you just hear the command's reply. Saying the activation word on its own and waiting still works as before.
- New setting `wake_ack_delay` (seconds, default 0.9): how long the crew waits after an activation word before answering. 0 means at once, as before.

## 1.5.2
- **Listener ticker:** the listener in the navigation bar now has a scrolling ticker of the last few things you said. New words type in from the right and older ones scroll off to the left, so you can see exactly what VoxPilot heard. With the Smart engine it updates live as you speak. The pop-out mini listener shows it too.
- **Privacy:** the ticker is on screen only. The words are never logged, saved or sent anywhere, and they're cleared when you stop listening. Turn it off with **Settings → Privacy → Show the words I say in the listener**, and the speech engines stop passing the words along entirely. A test checks the words never reach the activity log.
- Navigation tabs are a little more compact, to make room for the ticker.

## 1.5.1
- **Station searches no longer cut you off:**
  - If you pause mid-sentence ("Navigator, find the nearest station with… five slot gatling guns"), VoxPilot waits and joins the two halves. The rest needs no activation word.
  - The navigator only asks "What should I look for, sir?" once you've actually gone quiet, never while you're still speaking.
- **More natural ways to search:**
  - "Could you find me…", "I'm looking for…", "I need…", "Is there a… nearby", "Who sells…" and "nearest material trader".
  - "Where can we offload/sell/buy…", "Where can I sell my exploration data" (Universal Cartographics) and "I need to pay off my bounty" (Interstellar Factors).
- **Search and go in one step:** "Navigator, take me to the nearest material trader" (or "plot a course to the nearest interstellar factors") searches and plots a course to the nearest result.
- **More ways to plot:**
  - "Set course for…", "lay in a course to…", "route me to…", "plot it", "that one", "let's go with the third one" and "I'll take the second one".
  - For 15 seconds after the results, you can just say "the second one" or "number three".
- A test checks that none of the starter profile's 1,357 command phrasings are mistaken for a search or a course request.

## 1.5.0
- **One window with a navigation bar:** Home, Voice commands, Crew board, Station finder and HUD color are pages of the same window (Ctrl+1 to Ctrl+5).
  - The listener status (listening, awake crew member, mic level, Listen/Stop) sits in the navigation bar's corner on every page, and pops out as an always-on-top mini widget.
  - Listening keeps running on every page.
- **Consistent styling:** every page now uses the same Elite palette and Bahnschrift lettering, including the voice-commands settings.
- **Home page:** launch tiles for VoxPilot's pages, Elite, the companion apps it finds (ED Market Connector, EDDiscovery, EDEngineer, EDCoPilot), Inara, Spansh, EDSM, Coriolis and your own apps.
- **Crew board:** now a page of the main window, and still pops out as its own always-on-top window.
- **Station finder:**
  - **Voice:** "Navigator, find the nearest station with 5A frame shift drives" searches Spansh from your current system (read from your journal). The navigator reads out the nearest result, and a list opens.
  - **Understands everyday wording:** sizes, ratings, mounts and nicknames ("gatling guns" → multi-cannons), ships for sale, commodities to buy or sell, material traders, tech brokers, services and distance limits.
  - **Filtered for you:** leaves out stations your ship can't land at and fleet carriers. Results are double-checked locally.
- **Plot a course:** "Navigator, plot a course to the nearest station". It also understands "the second closest one", "the farthest result", "result number 3" or a station or system name from the list, plus "set a course for", "take me to" and "navigate to". A double-click in the finder works too. It opens the galaxy map, pastes the system name and plots the route using your Elite keys. The steps can be edited, and copying the system name is the fallback.
- **Ship HUD color:**
  - Uses Elite's own color setting (no injection, so no frame-rate cost).
  - 16 premade themes, your own saved themes, Reset to default and an advanced color matrix.
  - Per-ship themes with automatic ship-change detection.
  - Preview on an Elite-style cockpit mock, or recolored on your own screenshot or one from the web ("taken with" says which colors that screenshot shows).
- **Many more phrases:** every Elite command in the starter profile has natural ways to say it, such as "Computer, drop the gear", "get us out of here", "cut the engines", "Tactical, we're overheating", "pop some chaff", "who's shooting at us", "Fighter, watch my six" and "come back to the ship". Fillers like "could you … please" are ignored. Saved profiles get the new phrases added, and your own phrases are kept. A test checks that none of the 1,357 phrase variants reaches the wrong command.
- Requires Pillow (installed by `setup.bat`) for the screenshot preview.

## 1.4.1
- **vJoy in setup:** `setup.bat` now offers to install vJoy. It downloads the latest signed release from GitHub, runs the installer, and sets up device 1 with 128 buttons, checking the result with the vJoy driver. If vJoy is already set up, the step is skipped.
- **Settings → Virtual joystick:** shows vJoy's status, has an **Install / set up vJoy** button, and lets you choose the vJoy device number.

## 1.4.0
- **Elite controls import, rebuilt:** it finds your active preset automatically, using the newest version of its file. Every Elite command then uses your key, mouse button or vJoy button, replacing VoxPilot's defaults. Commands with nothing bound are switched off and lose their default key, so a wrong key is never pressed. A results window shows each change (old → new) and anything that's only on your HOTAS.
- **Stays in sync:** VoxPilot re-imports automatically when you change your controls in Elite, including when Elite saves a new version of your preset.
- **All your binds:** optionally adds a command for every other action you've bound (switched off until you turn them on). Flight axes and other held controls are skipped.
- **Mouse buttons:** commands can press mouse buttons (left, right, middle, back, forward), and Elite mouse binds are imported.
- **Joystick buttons via vJoy:** commands can press buttons on the free vJoy virtual joystick, and vJoy binds in Elite are imported. The import can also give vJoy buttons to Elite actions that have no keyboard, mouse or vJoy bind. It fills empty slots only, never replaces your binds, and backs up your controls file first. A "Teach Elite my vJoy device" helper covers setups where Elite names the device differently.
- **More Elite commands:** quarter throttle, full reverse, reverse thrust, eject all cargo, orbit lines, head look, VR re-center, mic mute, codex, friends menu, hostile-target cycling, previous subsystem, wingman's target and the field neutralizer.
- **Crew board in Elite style:** HUD orange on black, panels with cut corners, solid title tabs, condensed upper-case lettering, segmented countdown, corner brackets and scan lines. A fired command lights up as a full orange bar, like a selected menu item.

## 1.3.0
- **Crew board:** a separate, animated window showing every activation word and its commands. Open it with the **▣ Crew board** button.
  - Say an activation word and that crew member's card zooms to fill the board, with their commands sliding in and a countdown bar for the listening window.
  - The card pulses when they prompt you ("Sir?"). When a command fires, its row flashes and the board zooms back out. It also zooms back out when the window ends.
  - It stays on top of borderless or windowed games without taking keyboard focus. Right-click it for always-on-top and opacity. It reopens where you left it.

## 1.2.0
- **New VoxPilot Smart engine (now the default):** Vosk writes down what you actually said, a strict recognizer checks it against your commands, and a new intent matcher works out which command you meant. "Navigator, open the left panel" opens the left panel instead of whatever phrase was nearest. When it isn't sure, it presses nothing and tells you why.
- **Intent matcher:** ignores filler words, weights distinctive words (like "left" or "galaxy") over common ones (like "open" or "panel"), tolerates small mis-hearings and allows for a mis-heard activation word. Whisper now uses it too.
- **Windows Speech fixes:** it waits longer at pauses, so it no longer cuts you off after "open". Optional offline dictation sends anything that isn't an exact phrase through the intent matcher, and near-ties between two commands are rejected instead of guessed.
- **Explains instead of mis-firing:** if you say a command that isn't set up yet (for example Galaxy Map with no keyboard key in Elite), the log says so instead of pressing something else.
- **Crew stop listening once a command fires:** say the activation word again for the next command. To keep the old behavior, tick "Keep listening after a command".
- **Phrases:** panels also accept "open/show/focus (the) …", and the fighter accepts "come back". Existing profiles are upgraded, and edited phrases are kept.
- **Try a phrase** shows how your words are understood.

## 1.1.2
- **Whisper GPU fallback:** Whisper tests your NVIDIA GPU when it loads. If the CUDA libraries are missing (the "cublas64_12.dll is not found" error), it switches to the CPU automatically and tells you, instead of failing.
- **Install GPU support:** a new button under Whisper in Settings installs NVIDIA's cuBLAS and cuDNN (about 1 GB) as packages, so Whisper can use the GPU without the full CUDA Toolkit.

## 1.1.1
- **Whisper install fix:** when PyAV has no ready-made build for your Python version (the "Failed to build 'av'" error), Whisper now installs without it. VoxPilot passes live audio, so PyAV isn't needed. The log shows your Python version, and says clearly if Whisper's core can't install.

## 1.1.0
- **Speech engines:** switch between Vosk, Windows Speech Recognition and Whisper (faster-whisper) in Settings. Whisper installs with one click.
- **Automatic updates:** VoxPilot checks GitHub on startup and has a Check for updates button in Settings. Your data is kept and the old version is backed up.
- **Crew voices:** ElevenLabs voices for each activation word (Computer as a ship AI, Navigator, Tactical, Fighter), with replies, pause prompts and sign-offs.
- **Fighter:** new activation word for fighter orders.
- **Stop phrases:** several, separated by commas.

## 1.0.0
- First version: offline voice commands, multiple activation words, Elite Dangerous keybind import.
