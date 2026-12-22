# VoxPilot

Free, offline voice commands for games, with Elite Dangerous support built in.
Say a phrase, and VoxPilot presses the keys for you.

- **Free speech recognition, your choice of engine.** Vosk (default), Windows Speech Recognition (built in) or Whisper (most accurate). All run entirely on your PC with no account or license, and you can switch between them in Settings.
- **Multiple activation words per profile.** For example, "Computer" can handle ship systems, "Navigator" maps and panels, "Tactical" combat, and "Fighter" your ship-launched fighter. Each command can be tied to one or more of these words.
- **A crew that talks back.** Each activation word has its own ElevenLabs voice and personality: a ship's AI, a navigator, a gruff tactical officer and a fighter pilot. They reply to commands ("Deploying hardpoints, sir!"), prompt you if you pause ("Sir?"), and sign off when they stop listening.
- **Imports your Elite keybinds.** Point it at your `.binds` file and every command uses *your* keys.
- **One window, one look.** Every program is a page of the same Elite-styled window: Home, Voice commands, Crew board, Station finder and HUD color. A navigation bar switches between them, and the listener status in its corner shows listening is running on every page.
- **Station finder.** Say **"Navigator, find the nearest station with a 4A gimballed multi-cannon"** and you get a list of stations near you. **"Take me to the first one"** opens the galaxy map with its system copied, ready to paste into the search.
- **Ship HUD color.** VoxPilot's own live HUD mod (themes fade in as you switch ships, light on frame rate), or Elite's own color setting as a fallback. 16 premade themes, your own themes and a different theme per ship, with a preview on your own screenshot.
- **Private.** Your voice is never recorded, saved or sent anywhere. See [Privacy](#privacy).
- **Updates itself, uninstalls cleanly.** It checks GitHub on startup (and from **Settings → Check for updates**) and installs new versions without touching your profiles. Its uninstaller removes everything and puts back what it changed in Elite. See [Uninstalling](#uninstalling).
- **Windows and Steam Deck.** The same VoxPilot runs on the Steam Deck, in Desktop Mode with all its windows and in Game Mode alongside Elite. Both get every new feature and update at the same time. See [Steam Deck](#steam-deck).

## Setup (Windows, one time)

On a Steam Deck? See [Steam Deck](#steam-deck).


1. Install **Python 3.10 or newer** from python.org. During setup, tick **"Add python.exe to PATH"**.
2. Unzip VoxPilot anywhere, for example `Documents\VoxPilot`.
3. Double-click **`setup.bat`**. It installs the speech engine into a private folder (`.venv`) and downloads the free English model (~40 MB). It then offers to install **vJoy**, a free virtual joystick that lets voice commands press joystick buttons. Say **Y** if you fly with a HOTAS; Windows will ask permission to install the driver.
   - For better accuracy, run `setup.bat --large` instead. This model is about 130 MB and uses more RAM, and VoxPilot will use it automatically.
4. Double-click **`run.bat`** to start. VoxPilot opens on its **Home** page; use the navigation bar along the top to move between programs. (Run `VoxPilot.pyw --classic` for the old voice-commands-only window.)

## Steam Deck

The Steam Deck edition is the same VoxPilot (same features, same updates, same profiles), set up the Linux way.

**Install (once, in Desktop Mode).** Open **Konsole** and paste:

```
curl -fsSL https://raw.githubusercontent.com/crocomiredev/VoxPilot/main/steamdeck/get.sh | bash
```

It puts VoxPilot in `~/VoxPilot` with its own Python, the speech engine, the free voice and the speech model, so nothing is installed on SteamOS itself and system updates never break it. It adds **VoxPilot** to the app menu and the desktop. It also asks once to let VoxPilot press keys (a small system rule; it needs your Deck password, which you can set with `passwd` in Konsole if you never have). Run `~/VoxPilot/steamdeck/install.sh` again any time to repair it.

**Desktop Mode.** Open VoxPilot from the app menu. Everything works as on Windows: commands, crew, voices, station finder, commander pages. Elite's journal, keybinds and graphics settings are found inside its Proton folder automatically (Steam or Frontier-store installs, internal drive or SD card).

**Game Mode.** In Steam, open **Elite Dangerous > Properties > Launch options** and paste:

```
/home/deck/VoxPilot/steamdeck/voxpilot-game.sh %command%
```

(**Settings > Steam Deck** in VoxPilot shows your exact line with a **Copy** button.) When you start Elite, VoxPilot starts with it without a window, checks for an update, and **beeps when it's listening**. Commands, the crew's replies and voices, station searches (spoken results) and journal tracking all work. It stops when you quit the game. Set up your commands and crew in Desktop Mode first: Game Mode uses the same profile.

**Good to know**
- The Deck's built-in microphone works, and so does a headset. Activation words are the way to talk to VoxPilot on the Deck (push-to-talk is Windows only).
- VoxPilot presses **keyboard** keys, so give each command a keyboard key in Elite's controls (as a secondary binding next to your Deck controls), then import your keybinds in VoxPilot.
- The free voice is **eSpeak NG** (bundled). ElevenLabs crew voices work the same as on Windows.
- Windows-only parts are hidden on the Deck: the live HUD mod (Proton draws Elite through Vulkan, so the **Classic** HUD color method is used), vJoy and Windows Speech Recognition. The in-game overlay is for Desktop Mode, where it shows as a dark see-through strip (Linux can't make its background fully invisible); Game Mode can't show it. The VR screen works on any Linux PC running Elite through SteamVR; the Deck itself can't run PC VR.
- In Game Mode there's no clipboard to paste into, so **Open galaxy map** just opens the map.

## Five-minute tour

1. **Import your controls.** Click **⇩ Import Elite keybinds**. VoxPilot finds your active Elite preset by itself, and every command then uses your keys, mouse buttons or vJoy buttons. With **Keep in sync** on (the default), later changes you make in Elite are picked up automatically. See [Elite controls & joysticks](#elite-controls--joysticks).
2. **Click ▶ Start listening.**
3. Optional: open **Voices & replies**, paste your ElevenLabs API key and click **Save & connect**, then **Generate voice lines**.
4. Switch to Elite and say **"Computer, deploy landing gear."** You can say it as one sentence; no need to wait after "Computer". The crew only answers the activation word on its own if you stop after it. You can also say **"Navigator"** on its own, wait for the beep, then say **"galaxy map"**, **"comms panel"** and so on. The listening window stays open while you keep giving commands. Say **"that's all"**, **"dismissed"** or **"stand down"** to close it early.
5. **Test without the game:** click **TEST** in the navigation bar (or tick **🧪 Test mode** on the Voice commands page) and talk to your crew. Commands fire, the crew replies and the board animates, but nothing is pressed: the log shows what *would* be pressed. Elite doesn't need to be running. It turns off again when you restart VoxPilot.
6. Before going in-game, you can type a phrase into **Try a phrase** at the bottom. It tells you exactly what would happen, without pressing anything.

## Activation words

Activation words are set per profile, under **Activation words & listening**.

| You say | What happens |
|---|---|
| "Computer, landing gear" | Runs the command straight away, if it's allowed for "Computer" |
| "Computer" … "landing gear" | The first word opens a listening window (6 s by default). Commands are then accepted without repeating the word |
| "Navigator, landing gear" | Ignored, because landing gear belongs to "Computer". The log says which word it needs |
| "landing gear" with no word | Ignored, unless the command is set to *Works without an activation word* |
| "Computer, landing gear" then "lights" | The crew member stops listening once a command fires, so "lights" needs "Computer" again (or tick *Keep listening after a command*) |
| "Navigator" … *(silence)* | After 3 s the navigator asks "Sir? Where to?". When the window ends, they sign off ("Navigator standing by.") |
| "Fighter, attack my target" | Orders your ship-launched fighter (import your Elite keybinds first, so the fighter order keys are known) |

**Stop phrases:** list several, separated by commas, e.g. `that's all, dismissed, stand down`.
**Pause prompt:** set how long to wait before asking "Sir?" (0 turns it off), and whether to sign off when the window ends.

In the **Commands** tab, tick which activation word(s) unlock each command. If no word is ticked, the command responds to *any* of the profile's words. The filter above the list shows the commands for one word at a time.

Other listening modes:

- **Always listening:** every command works immediately, with no activation word.
- **Push-to-talk:** hold a key or mouse button (Mouse 4 by default) while you speak.

## Writing phrases

One phrase per line. Use brackets to cover different ways of saying the same thing:

```
[deploy|lower|retract] landing gear     → "deploy landing gear", "lower landing gear", …
[deploy|] cargo scoop                   → "deploy cargo scoop" or just "cargo scoop"
4 pips to engines                       → digits are fine; they're read as "four"
```

The editor shows every phrasing it will accept. It also warns you about duplicates and about words the speech model doesn't know.

## Speech engines

**VoxPilot Smart** (the default) is VoxPilot's own engine. It runs the free Vosk recognizer two ways at once: one writes down what you said, the other only knows your commands. VoxPilot's intent matcher then decides what you meant and won't guess when unsure. All engines know common mishearings of Elite words ("material traitor" → material trader, "gimble" → gimballed), Whisper gets a list of Elite terms as a hint, and Windows Speech matches station searches against 500+ fixed Elite names.


Pick one in **Settings → Speech engine**. You can switch at any time, even while listening.

| Engine | Best for | Notes |
|---|---|---|
| **VoxPilot Smart** (default) | Natural phrasing, fewest wrong commands | Uses the same model as Vosk. It writes down what you said, then works out which command you meant, so "open the left panel" works even if your phrase is just "left panel". If it isn't sure, it presses nothing and tells you why. |
| **Vosk (strict)** | Lowest CPU use | Only listens for your exact command phrases. Saying a command differently can trigger the nearest phrase instead. Needs the ~40 MB model from `setup.bat`. |
| **Windows Speech Recognition** | Zero setup | Built into Windows (it's what VoiceAttack uses). Can also use Windows' offline dictation (on by default) to understand natural phrasing. Uses the Windows default microphone and needs an English speech pack (Windows Settings → Time & language → Speech). |
| **Whisper** (faster-whisper) | Best accuracy, accents, noisy rooms | Click **Install** next to it (about 150 MB of components). The model downloads the first time you listen: Tiny 75 MB, Base 145 MB (recommended), Small 480 MB. Uses your NVIDIA GPU after you click **Install GPU support** (about 1 GB); otherwise it runs on the CPU automatically. Whisper transcribes freely, so VoxPilot snaps what it hears onto your closest command and discards the raw text. |

## Elite controls & joysticks

**⇩ Import Elite keybinds** reads your active preset from `%LOCALAPPDATA%\Frontier Developments\Elite Dangerous\Options\Bindings`, using the newest version of its file.

- **Your binds replace the defaults:** every Elite command uses your keyboard key (with modifiers), mouse button or vJoy button.
- **Nothing wrong gets pressed:** commands with nothing VoxPilot can press are switched off and lose their default key.
- **All your other binds (optional):** a command is added for every other action you've bound, switched off until you turn it on.
- **Results window:** shows every change (old → new key) and what's only on your HOTAS.
- **Keep in sync:** re-imports automatically when you change controls in Elite.

**Joystick buttons.** Windows can't fake your physical HOTAS, but VoxPilot can press buttons on **vJoy**, a free virtual joystick that Elite treats like a real one.
1. Install vJoy: say **Y** when `setup.bat` offers it, or click **Settings → Virtual joystick → Install / set up vJoy**. It downloads the latest signed release from [github.com/BrunnerInnovation/vJoy](https://github.com/BrunnerInnovation/vJoy/releases), runs the installer and gives device 1 128 buttons. If the automatic setup can't configure the device, *Configure vJoy* opens with instructions.
2. **Quit Elite**, then run the import with **Give vJoy buttons…** ticked. Actions with no keyboard, mouse or vJoy bind get a vJoy button in an *empty* slot of your controls file. Your own binds are never replaced, and a backup goes to `data\backups\elite_controls`.
3. Start Elite. Voice commands for those actions now press the vJoy buttons.

If Elite doesn't react, it may name vJoy differently on your PC. Use **Teach Elite my vJoy device**: bind any spare action to the button VoxPilot presses, save, then import again.

You can also add **🕹 Joystick** actions to any command by hand.

## Crew board

Click **▣ Crew board** for a separate window, styled like Elite's cockpit menus, showing each activation word and its commands. Put it on a second monitor, or over the game.

- **Say an activation word:** that crew member's card zooms in. It shows every command they handle, other ways to say each one, and its key, plus a countdown for the listening window.
- **A command fires:** its row flashes, then the board zooms back out. It also zooms back out when the listening window ends.
- **The game keeps working:** the board never takes keyboard focus, so key presses still go to the game.
- **On top of the game:** it can stay above games in *borderless* or *windowed* mode. Exclusive fullscreen hides other windows, so in that case use a second monitor.
- **Options:** right-click it for always on top and opacity. It remembers its size and position, and reopens if you left it open.

## The VoxPilot window

Everything lives in one window, styled like Elite's panels (HUD orange on black, Bahnschrift lettering).

- **In-game overlay** (**Settings > In-game overlay**), with Elite in Borderless or Windowed mode (exclusive Fullscreen draws over it). **HUD text:** see-through text showing whether VoxPilot is listening (who's awake, or your push-to-talk key), the command it just ran and what the crew said, fading after a few seconds, and while you're sampling a species for exobiology, how far you are from your last sample against the distance it needs (from your first scan until the third, or until you leave the planet); clicks go straight through it, and by default it only shows while Elite is in front. **Helpers:** press **Ctrl+F11** from anywhere, Elite included, and VoxPilot comes up over the game as a panel with every tool in it, ready for the mouse. Drag its orange bar to move it and the bottom-right corner to resize it; while it's up, drag the HUD text where you want it too. **Ctrl+F11** again puts it away and hands the game back the controls. The tab sets what the HUD text shows, its corner, size, opacity and timing, and the panel's opacity. **Settings > Overlay info** picks the live information it keeps on show, as many as you like: exobiology sample distance, biological signals here, unsold exobiology data, net profit this session, credits per hour, credit balance, vouchers to hand in, kills, rebuy, bodies scanned in this system, jumps this session, jumps left on your route (and whether the next star is scoopable), where you are, fuel, cargo, colonization progress, mining, and your fleet carrier's jump countdown. Each line only shows when it has something to say; warnings are red.
- **In VR** (**Settings > In-game overlay > In VR**): playing Elite in VR through SteamVR, the same HUD text and Overlay info float on a screen in the cockpit. Say "Computer, **move the screen**" (or press **Ctrl+Shift+F11**, or click **Place it where I'm looking**): the screen follows your gaze, and when you hold still for a moment it stays there. It sits in Elite's seated space, so it stays put in the cockpit and moves with it when you re-center. Fine-tune it with "Computer, **screen closer** / **further** / **bigger** / **smaller**", "…**hide** / **show the screen**" and "…**reset the screen**" (or the buttons). By default it only shows while Elite is the game running in SteamVR. VoxPilot never starts SteamVR itself. If Elite runs straight on the Oculus/Meta runtime, SteamVR overlays can't show: start Elite through SteamVR instead. The helpers panel (Ctrl+F11) stays on the desktop.
- **Your ship's colors:** VoxPilot's orange follows the HUD color you see in game: Elite's own HUD color setting (the Classic method, `GraphicsConfigurationOverride.xml`) and then the theme VoxPilot's HUD mod uses for the ship you're flying, changing live as you switch ships. Green, yellow, red and blue keep their meaning, and colors too dark to read are lightened. Switch it off under **Settings > General > Colors**; the in-game overlay has its own switch on **Settings > In-game overlay**.
- **Community data** (**Settings > Community data**): while VoxPilot is running it sends your exploration and station data to EDDN, the relay Spansh, EDSM and Inara get their data from, like ED Market Connector does: jumps, FSS and probe scans, body signals, Codex entries, settlements and dockings, from the journal lines Elite writes from then on. Untick it to stop. If you also run ED Market Connector or EDDiscovery with EDDN on, turn one off so nothing goes twice. The tab shows how many messages have gone this session.
- **Hotkeys** (**Settings > Hotkeys**): **Ctrl+F12** starts or stops listening and **Ctrl+F11** brings the in-game overlay's helpers up over the game and puts them away, and **Ctrl+Shift+F11** places the VR screen, from anywhere, Elite included (change it, or turn it off, on that tab; either Ctrl/Shift/Alt counts). The tab also shows your push-to-talk key, VoxPilot's window shortcuts, and the keys VoxPilot presses itself for the HUD mod (F13–F22, F24: leave them unbound in Elite).
- **Navigation bar:** tabs only for what you need quickly, **HOME · VOICE · CREW BOARD · STATIONS · SETTINGS** by default (Ctrl+1 onwards, in order). Make it yours under **Settings > Navigation bar**: add any page (a commander tool, HUD color…), remove the ones you don't use and change the order, up to 9 tabs. SETTINGS always stays. Everything else opens from a Home tile. In a narrow window the bar shortens names, then leaves out tabs from the end. **‹ BACK** (or **Alt+Left**) steps back through the pages you've visited, like a web browser. VoxPilot reopens on the page you last used. On **Home** itself the tabs are hidden and the bar shows only BACK and the listener.
- **Listener (top-right corner):** shows whether VoxPilot is listening, which crew member is awake and your mic level, with a **LISTEN/STOP** button. Underneath, a ticker scrolls the last few things you said: new words type in from the right and older ones scroll off to the left, so you can see what VoxPilot heard. It's on screen only (see [Privacy](#privacy)), and you can turn it off in **Settings → Privacy**. It's visible on every page, and listening carries on whichever page you're on. Click **◰** to pop it out as a small always-on-top widget in the screen corner. It shows over Elite in borderless mode; drag to move it, click to bring VoxPilot back.
- **Home:** launch tiles (VoxPilot's pages, including **Ship loadout**).
  - **VoxPilot:** Voice commands (your commands and phrases), Crew board, Station finder, **Settings** and **Elite controls** (import your keybinds).
- **Settings page** (SETTINGS tab or the Home tile): four main tabs. **General** has the speech engine, microphone, privacy, updates, vJoy and the rest. **Activation words & listening** has how VoxPilot listens, the listening window, strictness, your activation words and the game-window check. **Voices & replies** has ElevenLabs, each role's voices and its reply lines. **Voice lines** has every line VoxPilot can say, in one place. These used to be tabs of Voice commands, which now only edits your commands.
  - **Commander tools:** Ship loadout, Engineering, Trade, Mining, Exploration, Exobiology, Xeno, Combat, Earnings, Fleet carrier, Colonization and Ship HUD color.
- **Help everywhere:** every tool has a **? HELP** button next to its title. It opens two tabs: how to use the tool, and how to get started with that activity in Elite (for example, how to start mining, from the ship and modules to selling).
  - **Elite Dangerous**, via Steam, or EDLaunch for Frontier and Epic installs.
  - Companion apps it finds on your PC: ED Market Connector, EDDiscovery, EDEngineer and EDCoPilot.
  - Inara, Spansh, EDSM and Coriolis.
  - **Add an app**, for any program, file, folder or website. Right-click your own tiles to edit or remove them.
- **Crew board page:** the same animated board as before. Say **"Computer, open the crew board"** to switch to this tab (VoxPilot comes back up if it's minimized, without taking keyboard focus from Elite), and **"Computer, close the crew board"** to go back to the tab you were on. Right-click it, or use **Pop out crew board** on the Voice commands page, to open it in its own always-on-top window for a second monitor or over the game.
- Closing the window quits VoxPilot.

## Station finder

Ask your crew, or type into the **Station finder** tile:

- "Navigator, **find** the nearest station with **5A frame shift drives**" / "…**huge gimballed multi-cannons**"
- "Navigator, **where can I buy** a Python" / "…**where can I sell** tritium"
- "Navigator, **find** a raw material trader / guardian tech broker / interstellar factors"
- "Navigator, **find** low temperature diamonds **within 50 light years**"
- "Navigator, **I'm looking for** a 5A fuel scoop" / "…**I need** interstellar factors" / "…**is there** a shipyard with an Anaconda nearby" / "…**who sells** gold" / "…**nearest** material trader"
- "Navigator, **take me to** the nearest material trader" searches *and* opens the galaxy map with the nearest result's system copied, in one go
- "Navigator, **where can I buy** a Taipan" / "…**find** a Condor" / "…a GU-97" / "…guardian fighters" / "…a Scorpion SRV" / "…a Scarab": fighters and SRVs for your vehicle bay (see below)

**Every module:** the finder knows every module Elite sells (about 160, from the community-kept EDCD list that Spansh itself uses), including the newer ones: the **SCO frame shift drive** ("5A SCO FSD", "supercruise overcharge") and the **Mk II Supercharge Optimised FSD** ("mark two supercharge overdrive FSD", size 8 only), the Law & Disorder modules, Guardian and Thargoid-tech weapons, every armor and every limpet controller. It also knows which sizes, grades and mounts each one really comes in, so asking for a size or grade that doesn't exist (a 5F FSD, a size 3 SCO Mk II) searches the nearest real one and says so. Armor is per ship: "military grade composite for my Anaconda" only lists stations selling the Anaconda's.

**Autofill:** as you type in the search box, suggestions drop down underneath (modules, ships, fighters and SRVs, services, commodities and filters). Each module shows the sizes and grades it comes in ("sizes 2–8 · grades A–E"). Picking a module, or typing a size, grade or mount with it, lists the real versions: "sco" offers "Frame Shift Drive (SCO)" and then "2A…8A Frame Shift Drive (SCO)", "5 sco" offers 5A to 5E, and "3c gimballed multi" offers "3C Gimballed Multi-Cannon". What you've already typed at the start is kept, so "where can I sell pai" offers "…Painite". Everyday names work too ("gat" offers Multi-Cannon, "afm" the AFMU). Use Up/Down and Enter, Tab for the first suggestion, a click, or Escape to close. Enter with nothing picked searches as normal.

The module list lives in `voxpilot/modules.json`. When Frontier adds modules, `python tools/build_modules.py` rebuilds it from EDCD's list (an update brings the new file too).

**Fighters and SRVs:** station data doesn't list them, because Elite sells them by rule, so the finder looks for stations that match the rule and have the hangar in outfitting:
- **GU-97** at Empire stations, **F63 Condor** at Federation stations, **Taipan** at Independent and Alliance stations.
- **Guardian fighters** (XG7 Trident, XG8 Javelin, XG9 Lance), once unlocked, at stations with a Guardian tech broker.
- **Scorpion SRV** (Odyssey) at stations with a military economy (and Jameson Memorial); the **Scarab** comes with any planetary vehicle hangar.
- **Rhino** (the 2026 mining SRV) and **Nomad** (the ship-launched vessel) aren't sold at stations yet: they come from the Elite store. Searching for them finds the nearest stations selling the hangar they launch from: a **Large Planetary Vehicle Hangar** (or Mk II) for the Rhino, a **Vessel Hangar** (or Mk II) for the Nomad. You can also search for those hangars by name.
The navigator says which rule it used. Saying "fighter hangar" or "vehicle hangar" still finds the module itself.

**Law & Disorder (December 2026):**
- "Navigator, **find** a record cleaner" (or "…**clear my notoriety**", "…**clean my record**") and "…a **syndicate administrator**": the new ways to clear your record. Record cleaners are in Criminal systems.
- "Navigator, **where can I buy** a scanner scrambler / an FSD destabilizer", plus the Copperhead's Manifest Scan Neutraliser and Emissions Sink Stabilizer (they only fit the Copperhead).
- "Navigator, **where can I buy** a Copperhead / an Anaconda Mk II": both are ARX early access for now, so the navigator says shipyards may not sell them yet (and searches anyway). The Type-11 Prospector, Kestrel Mk II and Lynx Highliner are sold for credits.
- Spansh's names for the new contacts weren't published when this was written, so VoxPilot searches several spellings. Module names come from the EDCD list Spansh uses (the destabilizer is the "FSD Destabiliser Mine Launcher", sizes 1–3).

Pausing mid-sentence is fine. If you stop after "find the nearest station with…", the navigator waits for the rest, and you don't need to repeat the activation word. It only asks what to look for once you've gone quiet.

It understands sizes ("size 4", "class 5", "huge", "five slot"), ratings ("4A", "rated A"), mounts (fixed, gimballed, turreted), everyday names ("gatling guns" → multi-cannons, "FSD", "AFMU") and landing pads. If you ask for a size that doesn't exist (weapons stop at size 4), it searches the nearest size and says so.

- **Near you:** your current system and ship come from Elite's journal. Stations whose pads are too small for your ship are left out, and so are fleet carriers unless you ask for them.
- **The crew answers:** the navigator reads out the nearest result, and the finder window opens with the full list: distance, arrival distance, pads, what they stock and when the data was last updated.
- **Open the galaxy map:** say "Navigator, **take me to the nearest station**". Other forms work too: "…the closest result", "…the second closest one", "…the farthest one", "…result number 3", or a station or system name from the list ("…to Jameson Memorial", "…to Wolf 359"). "Plot a course to…", "set a course for…" and "navigate to…" work as well. Or double-click a result, or click **OPEN GALAXY MAP**. VoxPilot copies the system name and opens Elite's galaxy map with *your* key: click the map's search box, press Ctrl+V and plot the route yourself. (VoxPilot no longer clicks through the map to plot it for you.) Elite must be the active window. VoxPilot reads Elite's status file, so it:
  - only copies the name if the map is already open (pressing the key again would close it),
  - closes an open cockpit panel first, and uses the on-foot or SRV galaxy map key when you're out of the ship.

  If the galaxy map is only bound to your HOTAS, give it a keyboard key as its secondary binding. **Copy system name** always works on its own.
- **Already in that system?** Then there's no route to plot: the station is in your navigation panel, and the navigator says so.
- **Last results:** the most recent search stays on the Station finder page, even after a restart. Say "Navigator, **show the search results**" to bring it up, or "Navigator, **clear the search results**" (or click **CLEAR RESULTS**) to wipe it. Only the search's meaning and the stations are saved (in `data\finder_last.json`), never your words.
- **Data:** [Spansh](https://spansh.co.uk), which collects players' game data, so stock can be a few days old. Voice searches work with the Smart, Windows and Whisper engines. With Windows Speech, free dictation only listens after an opener like "find…", "where can I buy…" or "take me to…", so it never interferes with your commands. Plain Vosk only knows your fixed phrases, so use the finder window with that one.

## Road to Riches

The **ROAD TO RICHES** tab of the Exploration tool plans an exploration money route: a loop of nearby systems with valuable planets (Earth-likes, water worlds, terraformables) to scan with the FSS and map with the detailed surface scanner. Sell the data at Universal Cartographics afterwards.

- **Planner:** starts from your current system and uses your ship's jump range, both read from Elite's journal. You can change the start, add a destination, and set the search radius, number of systems, minimum body value and maximum distance from the arrival star. Tick mapping value (much more money with the detailed surface scanner), loop back and avoid Thargoids. Click **PLOT ROUTE**: Spansh plans it, which takes up to a minute.
- **The route** lists each stop with its bodies, their type, distance from the star, value and terraformable flag, plus the total value and jumps.
- **Progress** comes from your journal. Stops you reach are ticked off, bodies are marked scanned or mapped, and the next stop is highlighted. When you arrive at a stop, the navigator tells you what's there and what it's worth.
- **Galaxy map: next stop** (or double-click any stop) opens Elite's galaxy map with that system copied: paste it into the search and plot the route.
- **Voice:** "Navigator, **plot a road to riches**" · "Navigator, **next riches system**" (or "where to next") · "Navigator, **show the road to riches**" · "Navigator, **clear the road to riches**".
- The route is kept between sessions. Spansh only receives your start (and optional destination) system, jump range and planner choices.

## Ship loadout

Plan a ship's outfitting before you fly to buy it (the **Ship loadout** tile on Home). It isn't linked to any voice commands.

- **Pick a ship:** **STOCK** starts from the ship as sold, **EMPTY** strips it down to the cheapest core modules. All 47 ships are there, including the Mandalay, Corsair, Cobra Mk V, Python Mk II, Panther Clipper, Type-11 and Caspian.
- **Fit modules:** click a slot to see everything that fits it, with power draw, mass and price, then double-click (or **FIT MODULE**). Slots are grouped as **core internals** (armor, power plant, thrusters, FSD, life support, power distributor, sensors, fuel tank and the cargo hatch), **hardpoints**, **utility mounts** and **optional internals**. The game's fitting rules apply: smaller modules in bigger slots, military slots only take reinforcements and shield cell banks, fighter hangars only on ships with a bay, luxury cabins only on liners, and the Type-11's mining hardpoints only take mining tools. It warns if you fit two of something Elite only allows once, like a fuel scoop. Use **FILTER** to narrow the list.
- **Average cost:** a running tally of hull, armor, modules, total and rebuy (5%), at standard list prices. Some stations sell for less. A stock build adds up to the ship's shop price.
- **Power:** power plant output against what's drawn with hardpoints **retracted** and **deployed** (weapons only draw power when deployed), as bars split by **priority group**, like Elite's modules panel. Set each module's priority with **◀ ▶** and switch it on or off with **POWER**, as in the game. If you're over capacity, the modules Elite would switch off (whole groups, from priority 5 down) turn red.
- **Engineering:** pick a slot, then a blueprint, grade and roll (0–100% of the grade's range) and click **APPLY**. It shows which engineers offer that grade and the materials per roll. Effects on power, mass, power plant output, FSD range, shields, boosters, armor and hull reinforcement are counted; experimental effects aren't. Pre-engineered modules can't take another blueprint.
- **Performance:** jump range with an empty hold, a full hold and the longest single jump (Guardian FSD boosters included), shield strength (generator, boosters and Guardian shield reinforcements), armor, cargo, fuel and mass.
- **Where to buy:** **WHERE TO BUY** searches the nearest outfitters and ranks them by how many of the build's modules they stock (a station with everything comes first; otherwise it shows what's missing). Results open on the Stations page, ready to plot a course.
- **Import from game:** pick any of your ships seen in Elite's journal. VoxPilot reads its modules, priorities, on/off settings and engineering (blueprint, grade, and the exact engineered values from the journal, marked ✦). Your controls and journal are only read, never changed.
- **Builds:** type a name and click **SAVE**, pick one to load, or **DELETE** it. Builds are kept in `data\loadouts.json`.

Ship and module data comes from the community dataset behind [Coriolis](https://coriolis.io) (EDCD; game data © Frontier Developments). `tools\build_outfitting.py` rebuilds it from a newer copy.

## Engineering

The **Engineering** tile has two tabs. **MATERIALS** shows what your planned engineering needs, against what you have. **TRADERS & BROKERS** finds the nearest raw, manufactured or encoded material trader, Guardian or human technology broker, outfitting or shipyard.

- **Your materials** come from Elite's journal: the full list Elite writes when you load the game, then every pickup, trade, discard and craft as it happens. Filter by raw, manufactured or encoded.
- **Blueprints you want:** pick a module type, blueprint and grade (each grade from 1 up to the one you pick counts), and how many rolls per grade. **ADD FROM MY LOADOUT** adds the engineering planned on the Ship loadout page.
- **What you need:** every material, how many the list needs, how many you have, and how many you're short, short ones first. The list is kept in `data\engineering.json`.

## Trade

The **Trade** tile has two tabs. **COMMODITY FINDER** finds where to buy any commodity cheapest or sell it for the most nearby; double-click something in your hold to find the best place to sell it. **ROUTE PLANNER** plans a multi-hop trade route with [Spansh](https://spansh.co.uk/trade)'s free trade router:

- **Start** from where you're docked (filled in from the journal, along with your cargo space and credits), or type a system and station.
- **Options:** hops, light years per hop, cargo, starting capital, distance from the star, how old prices may be, and whether to use large pads only, planetary ports, fleet carriers, prohibited goods, permit systems or repeat stations.
- **The route:** each hop shows where to buy, what (tonnes and prices), where to sell, the distance and the profit, with a running total. When you dock at a hop's destination it's ticked off and the next one is highlighted.
- **Galaxy map:** open it with the next stop or the selected one copied, or **copy the system name**.
- Spansh's trade router is slow: a route can take a minute or two. The route is kept between sessions (`data\trade_route.json`). Only the planner settings are sent to Spansh.

## Mining

The **Mining** tile counts your mining session from the journal (since you loaded the game, or since **RESET SESSION**).

- **Totals:** tonnes refined, tonnes per hour, asteroids prospected, prospector and collector limpets launched, and what's in your hold.
- **Refined:** per commodity, with the average share of it in the asteroids you prospected.
- **Prospected asteroids:** newest first, with material content, the top materials and any motherlode (core) material.
- **FIND BEST PRICE** searches nearby markets that buy the selected commodity and lists the best price first, on the Stations page.
- **GUIDE** (third tab): which ring type and mining method usually suit each commodity, and the gear for laser and core mining.
- **Find resources to mine** (second tab): pick a commodity (Platinum, Painite, Low Temperature Diamonds, Void Opals, Tritium, Monazite and more), optionally a ring type, reserve level and minimum number of hotspots, and **SEARCH NEARBY** lists rings with hotspots of it, nearest first, with the other hotspots in each ring. Double-click (or **OPEN GALAXY MAP**) to open the galaxy map with its system copied. It also says which ring type and mining method usually suit each commodity, and lists the rings you've scanned in the system you're in with their hotspots. Hotspot data comes from Spansh.

## Exploration

The **Exploration** tile has four tabs:

- **THIS SYSTEM:** the bodies you've scanned in the system you're in: type, distance, whether they were already discovered or mapped, landable, terraformable, and which are worth mapping (Earth-like, water and ammonia worlds, and terraformables). It also shows your trip so far: jumps, distance and first discoveries. **NEAREST UNIVERSAL CARTOGRAPHICS** finds where to sell your data.
- **FIND:** the nearest known Earth-like, water or ammonia worlds, gas giants with life, black holes, neutron stars, white dwarfs or Wolf-Rayet stars, or planets with Guardian, Thargoid, geological or biological signals (from Spansh). Double-click to open the galaxy map with its system copied.
- **NEUTRON ROUTE:** plans a route along the neutron highway with Spansh's neutron plotter. Flying through a neutron star's jet cone supercharges your FSD for one jump: four times the range, six with an SCO drive. Type a start, destination and jump range (filled in from your ship); each stop ticks off as you arrive, and **GALAXY MAP: NEXT STOP** opens the galaxy map with it copied.
- **ROAD TO RICHES:** the Road to Riches planner (below). "Navigator, plan road to riches" and the other Road to Riches voice commands open this tab.

## Combat

The **Combat** tile has three tabs:

- **THIS SESSION:** kills, bounties and combat bonds since you loaded the game, vouchers still to hand in (by faction), your rebuy, interdictions and deaths.
- **FIND COMBAT:** the nearest systems at war (conflict zones), under pirate attack, with low security (good bounty hunting) or in anarchy, from Spansh's system data.
- **SERVICES:** the nearest Interstellar Factors, rearm, repair, refuel or black market.

## Exobiology

The **Exobiology** tile, for sampling alien life on foot (Odyssey). The **FIND SPECIES** tab finds the nearest bodies where players have logged a species (most valuable first in the list). **HOW TO GET STARTED** opens a step-by-step guide: the gear to buy, finding and mapping planets with life, taking three samples, the colony range for each genus, and selling.

Find species leaves out bodies where you've already analyzed that species (all three samples, from your journals). Other species on the same body still show. Type a radius in **Within … ly** to only search that far from your current system (blank means any distance); it's remembered.

Tick **Only planets without a first footfall that suit this species** to find planets where the first footfall should still be free. It runs a Spansh bodies search built on a Stratum Tectonicas search: planets nobody has sent in data on since before Odyssey (so nobody has landed there with a tool that reports it), up to 0.45 g, within 2000 ly (or your **Within … ly** radius), nearest first. Only the planet types and atmospheres change, to the ones the species you picked grows on (a species that never grows at 0.45 g or less gets the gravity it needs). Each planet is then checked against the species' full environment: planets that suit it come first, then ones that miss on one thing (it says which). Planets you've already scanned yourself (FSS, probes or nav beacon, from your journals), and ones your journals say someone has set foot on, are left out. Someone who shares no data could still have been there.

- **Biological signals** in the system you're in, from your FSS scans: every signal on each planet gets its own row, with its genus once you map the planet with probes (and the species of that genus that suit the planet), the species once you've scanned it, your samples of it (0–3, ✓ when analyzed) and what it pays. Signals not mapped yet show as unknown.
- **Sampling:** the species you're sampling and how many of its three samples you have, with a live distance from your previous samples (from Elite's Status.json). It turns green when you're past the genus's colony range (500 m for Bacterium, 800 m for Osseus, and so on).
- **Unsold data** and its value at Vista Genomics' standard rates (being the first to log a species pays up to five times more). Unsold data is lost if you die, so the page reminds you. It also shows what you've sold this session.
- **FIND VISTA GENOMICS** and **FIND PIONEER SUPPLIES** search the nearest stations on the Stations page.

Species payouts come from the EDMC-BioScan plugin's tables; colony ranges are the in-game Codex's. `tools\build_exobio.py` rebuilds the data. Where each species grows (`exoenv.json`) is the Elite community's research (Canonn), from the same plugin's rulesets; `tools\build_exoenv.py` rebuilds it.

## Xeno

The **Xeno** tile has a **GUARDIAN** tab and a **THARGOID** tab. Every search finds the nearest planets where players have logged that kind of site in the Codex (from Spansh), with what's there and how many. Double-click one to open the galaxy map with its system copied. **Within … ly** limits the searches to that distance from you (blank means any distance).

- **Guardian:** ruins (relic towers and obelisks), structures (data terminals with blueprints), beacons, codex obelisks, pylons, sentinels, brain trees, or any Guardian site. **NEAREST GUARDIAN TECH BROKER** finds where to unlock Guardian modules.
- **Thargoid > Structures:** surface sites, barnacles, spires, shipwrecks, devices, caustic generators, pods, and scavengers and banshees.
- **Thargoid > Thargoid ships:** systems with Thargoid surface sites, barnacles or wrecks, one row per system (their Non-Human Signal Sources are where scouts and interceptors turn up), known Thargoid systems to plot to, and what each threat level means.
- **Thargoid > Signals you've seen:** every system where your journals show a Non-Human Signal Source, with its threat levels and when you last saw one.

## Earnings

The **Earnings** tile adds up credits in and out since you loaded the game (or since **RESET SESSION**): sales, missions, redeemed bounties and bonds, exploration and exobiology data on one side; purchases, fuel, repairs, ammo, rebuys and fines on the other. It shows net credits, credits per hour, earnings by activity, unredeemed bounties and combat bonds, and a log of every entry.

The **SESSION LOG** tab keeps every game session's earnings, built from all your journals (each game load is a session, so older sessions are there too). Pick a session to see its earnings by activity and every event, and filter the events by activity. The log is saved in VoxPilot's data, so it stays even if old journals are deleted.

## Fleet carrier

The **Fleet carrier** tile shows your carrier from the journal: location, tritium in the fuel store (out of 1,000 t), the scheduled jump with a countdown, balance, reserve and available funds, tax rates, capacity and free space, and your market buy and sell orders. Open the carrier's management screen in Elite once so VoxPilot can read its details; jumps, fuel, orders and transfers then update as they happen. **OPEN GALAXY MAP** (with the carrier's system copied) and **COPY SYSTEM NAME** are there too.

## Colonization

The **Colonization** tile shows your colonies and their construction sites, read from all your journals (claims can be months old, so it never loses them):
- **Your colonies:** each system you've claimed, when, the sites still being built there with their progress, how many are finished, and the stations there you've docked at. Click one to show its site.
- **Construction site:** the one you're docked at, or the newest one still being built (yours first, marked ★); pick any other from the list. Progress, and for each commodity how much is required, delivered and still needed, how much of it is in your hold right now (from Elite's Cargo.json, so it's always current), what the site pays per tonne, and trips left at your cargo size. Deliveries update as you make them.
- **WHERE TO BUY** finds the nearest market selling the selected commodity, and **OPEN GALAXY MAP** opens the map with the site's system copied.
- **Earnings:** sites pay for what you deliver, at the price on their list. The Earnings page and the overlay's net profit count it under **Colonization**, with the profit over what you paid in "of which trade profit".
- **Overlay:** Settings > Overlay info > **Colonization progress** keeps the site's progress, tonnes still needed and what you're carrying for it over the game.

## Ship HUD color

The **Ship HUD color** tile has two tabs, sharing your themes (per-ship themes are on the mod tab only). A third tab, **Skybox detail**, sharpens the background (see below).

**VOXPILOT MOD · LIVE** (the main way) is VoxPilot's own HUD mod, written from scratch. Colors change in game straight away, and switching ships fades the HUD to that ship's theme.

- **Install:** find your game folder (Steam, Epic or Frontier), close Elite and click **Install the mod**. VoxPilot downloads the free, open-source [3DMigoto](https://github.com/bo3b/3Dmigoto) engine (version 1.3.16, about 5 MB) from its official GitHub release, checks it, and adds `d3d11.dll`, `d3dcompiler_46.dll` and its own `d3dx.ini` to the game folder. **Uninstall** removes exactly what it added. If EDHM is installed, the button becomes **Move EDHM aside and install**: EDHM's files go to a backup folder (nothing is deleted), and Uninstall offers to put EDHM back. ReShade's `d3d11.dll` isn't moved: uninstall ReShade first.
- **How it works:** instead of shipping edited copies of Elite's shaders (which break when a game update changes them), VoxPilot gives 3DMigoto a few lines of pattern. As Elite loads its shaders, every HUD shader that scales its color by Elite's HUD constant gets 7 instructions that run the color through your theme. Everything else in the game is untouched.
- **Panels and menus:** starport services, ship panels and other 2D menus are recolored too (switch it off with **Recolor panels and menus too**). Portraits and other pictures keep their colors: Elite's UI shaders know whether a pixel comes from a flat fill, text or a picture, and a picture is only recolored when Elite tints it with a HUD color (like a white icon shown in orange). The window takes the theme's color, and text in Elite's orange takes the **accent** color (pick it on the Themes tab, per theme; **Default** uses a lighter shade of the theme).
- **Cockpit light:** the light around your cockpit takes the theme's colors too (as EDHM's "XML" cabin lighting does): lights right by you go through the theme, lights outside the ship stay as they are.
- **One theme for everything:** the HUD, holograms, menus (text in the theme's accent color) and the cockpit light all take their colors from the selected theme, so switching theme, or switching to a ship with its own theme, changes all of it together.
- **Holograms:** your ship's and your target's holograms are recolored too. Their shaders also draw stars, lights and ships, so the mod only acts while one of the known hologram shaders is drawing (3DMigoto picks them out by fingerprint) and leaves every other draw as it was.
- **Frame rate:** 7 instructions on HUD pixels only, no logging or debug features, and patched shaders are cached so loading is as fast as before after the first run.
- **Instant switching:** the themes your ships use (up to 10) sit on keys no keyboard has (F13–F22). VoxPilot "presses" one and the HUD fades to it in half a second, with no reload. Other colors load with a quick settings reload (F24). Don't bind F13–F24 in Elite.
- **Shader check:** after a game update, turn on the check, play for a minute and see which HUD shaders the mod recolors on your PC and which it misses. The report stays on your PC. Exporting shaders slows loading, so the check turns itself off when Elite closes and keeps its results.
- **No stutter in normal play:** each shader is checked once, the first time Elite loads it, and the result is cached. The first session after installing (or after a VoxPilot update that changes the patterns) can hitch briefly while that cache fills; after that it loads as fast as without the mod. Switching between themes on instant keys has no hitch. Other changes need a settings reload, a brief hitch; several changes in a row are merged into one reload.

**CLASSIC · AFTER A RESTART** is the fallback, used when the mod isn't installed (or you turn off **Use the VoxPilot mod for my ships**). It uses Elite's own color setting (`GraphicsConfigurationOverride.xml`): nothing in the game folder and no effect on frame rate, but Elite only reads it when the game starts. When you use the mod, set Elite's own color back to standard on the mod tab, or both will change the colors.

Both tabs have:

- **Themes:** 16 premade themes (ice blue, blue with red enemies and green friends, purple, gold, military green, night amber and more), **Pick a color…**, **Save as theme…** for your own, and **Reset to default** for standard orange.
- **Preview:** a cockpit mock laid out like Elite's HUD, or **My screenshot**. Take a screenshot in Elite (F10), and VoxPilot recolors the HUD in it with the same maths Elite uses, so you see your real cockpit in the new colors. You can also **Choose screenshot…** with one saved from the web, such as a Sidewinder cockpit. Set **taken with** to the colors that screenshot shows. VoxPilot picks "Standard orange" for pictures from outside Elite's screenshot folder.
- **Per ship (mod only):** the mod's Ships tab lists ships from your journal. Give each one a theme, and VoxPilot detects when you switch ships. The Classic tab has one color for every ship and never changes it on a ship switch.

### Skybox detail

Elite draws the Milky Way, background nebulae and dust clouds into one texture, 2048 pixels on its High preset, so they look blurry or blocky on big screens. The **Skybox detail** tab raises that to **4096** or **8192** (8192 needs about 8 GB of video memory or more). It changes only that one setting in Elite's `GraphicsConfigurationOverride.xml`, backs the file up first, and **Elite's default** removes it again. It applies to the High galaxy background quality, which the High and Ultra presets use. Restart Elite to see it.

**Nebula detail** on the same tab fixes nebulae that look blocky or striped from a distance. Elite draws them as 3D clouds: the nearest one in full detail (256 per side) and the rest at 64 per side. **Sharp** draws distant ones at 256 and three in full detail; **Very sharp** also doubles the nearest ones' detail (512, more video memory). These go on the galaxy map's High preset, which also drives the nebulae you see in flight. If you've set those values yourself, VoxPilot leaves them alone unless you pick a level.

## Voices & replies

The starter profile's roles:

| Activation word | Personality | ElevenLabs voice |
|---|---|---|
| Computer | Ship's AI: "Acknowledged.", "Landing gear deploying." | Sigma Centauri – AI Robot (backup: River) |
| Navigator | Calm British navigator: "Aye, sir.", "Opening galaxy map." | Daniel |
| Tactical | Gruff commander: "Copy that!", "Heat sink away!" | Jerry B. – Military Commander |
| Fighter | Energetic pilot: "Wilco!", "Engaging your target!" | Charlie |

In **Voices & replies**, pick each role's voice (from your own ElevenLabs voices) and edit its lines: acknowledgments, what it says when woken, the pause prompt and the sign-off.

**Sigma Centauri** is a Voice Library voice. If ElevenLabs says it isn't available, add it to *My Voices* on elevenlabs.io (Voice Library → search "Sigma Centauri" → Add). Until then, Computer uses its backup voice. Sigma sounds best with the **v3** model, which you can choose in the Model list.

Each command has a reply setting:
- **Random acknowledgment:** uses the role's lines ("Yes, sir.", "On it, sir.").
- **Custom lines:** your own lines, picked at random. To match what you said, start a line with words and `=>`:
  ```
  deploy|lower => Deploying landing gear, sir.
  retract|raise => Retracting landing gear, sir.
  Landing gear, sir.
  ```
- **Silent.**

**▶ Hear it** plays a reply. **Generate voice lines** makes every line in one go (the full starter set is about 2,000 characters, well inside ElevenLabs' free monthly allowance). Clips are saved in `data\voice_cache` and replayed from there, so replies are instant and offline. Without an API key, replies use Windows' built-in voice.

### Voice lines

**Settings > Voice lines** has every line VoxPilot can say in one list, so you can change any of them:

- **Crew roles:** each role's acknowledgments, what it says when woken, the pause prompt and the sign-off (the same lines as on Voices & replies).
- **Command replies:** each command's reply (random acknowledgment, your own lines, or silent), grouped by category (the same setting as on the Commands tab).
- **Station search, Galaxy map, Road to Riches:** VoxPilot's own lines, such as "Galaxy map's open, sir. {system} is on the clipboard." and "Nearest is {station} in {system}, {distance}.". Words in `{braces}` are filled in each time; the list under the box shows which ones each line can use. Untick **Say this line** (or empty the box) to make one silent, and **Reset to default** puts the original back.

Each line can have several versions, one per row, and one is picked at random. **▶ Preview** says it with example values. **Search** filters the list by name or by the words in a line.

**Also speak for actions that aren't voice commands** (on the same tab) decides whether VoxPilot talks when you didn't ask by voice: clicking **Open galaxy map** on the Station finder, Commander or Road to Riches pages ("Galaxy map's open…"), or arriving at a Road to Riches stop. Turn it off and only things you say get a spoken answer. Each line says which kind it is.

### Free voices

Each role also has a **Free voice**: one of Windows' built-in voices (David, Zira…) or eSpeak NG, a free, open-source voice with a classic robotic sound. **Get eSpeak NG (free)** installs it. They're offline, involve no AI and cost no credits.

- The **station finder** (search results, "galaxy map's open…") always uses the free voice, never ElevenLabs.
- Tick **Use the free voice for all of this role's lines** to take a role off ElevenLabs completely.
- With no ElevenLabs key, every line uses the free voices.

## Actions

Each command can run a sequence of actions:

- **⌨ Key press:** click the box and press the key or combination. You can set a hold time (use 500 ms or more for Elite's "hold" bindings) and a repeat count.
- **⏱ Wait:** pauses between steps.
- **🗣 Spoken reply:** uses Windows' built-in voices.
- **♪ Sound:** plays a `.wav` file.

**Test in 3 s** runs the actions after a short delay, so you can switch to the game first.

Keys are sent as hardware scan codes, which DirectInput games like Elite pick up. The **Only press keys while this window is active** setting (on by default for "Elite - Dangerous") stops keys from going to the wrong window.

## Privacy

- Every speech engine runs offline on your PC. VoxPilot only goes online for:
  - the one-time model downloads (Vosk in `setup.bat`, Whisper on first use)
  - the update check, which is a single request to GitHub
  - ElevenLabs, if you add a key
  - station searches: Spansh receives only what you asked for (e.g. "Multi-Cannon, size 4") and your current system
  - Road to Riches: Spansh receives your start/destination system, jump range and planner choices
  - the HUD mod's engine, downloaded once from 3DMigoto's GitHub release when you click Install
  - community data (EDDN), on unless you switch it off in **Settings > Community data**: the game data Elite writes in its journal while VoxPilot is running (jumps, FSS and probe scans, body signals, Codex entries, settlements, dockings), with what EDDN's rules forbid removed, and your commander name as the uploader ID (EDDN hides it before passing data on). Never your voice or anything you say.
- The free voices (Windows voices, eSpeak NG) run entirely on your PC. Station-finder lines only ever use these.
- ElevenLabs only ever receives the *reply text* ("Deploying hardpoints, sir."), once per line, to make a clip. Your microphone audio is never sent. The code that talks to ElevenLabs can't access the microphone (a test enforces this).
- Your ElevenLabs API key is stored encrypted with Windows DPAPI, so only your Windows account can read it.
- While the crew is talking (and for a moment after), VoxPilot ignores the mic, so through speakers the crew can't hear itself and answer twice. Untick this in Settings → Privacy if you use headphones and want to talk over them.
- Microphone audio sits in memory for a fraction of a second while it's being recognized, then it's discarded. Nothing records it, saves it to disk or sends it anywhere.
- When you ask your crew to **find** something, the words after "find" are passed (in memory) to the station finder. Everything else you say is still matched and discarded.
- VoxPilot *reads* Elite's journal (to know your ship and system) and, if you choose one, a screenshot for the HUD preview. Neither is uploaded or saved.
- **The listener's ticker** shows the last few things you said, so you can check what was heard. Those words exist in memory only: they're never written to the activity log, a file or anywhere online, and they're cleared when you stop listening. Untick **Show the words I say in the listener** in Settings → Privacy, and the engines stop passing them along at all.
- Vosk and Windows Speech run in *grammar mode*: they only know your command phrases, so anything else you say comes out as "unknown" and your conversations are never turned into text. Whisper does transcribe, but only in memory. Its text is immediately matched to a command and discarded, and never shown, logged or saved.
- The activity log is kept in memory only (the last 300 lines) and disappears when you close the app.
- Only your profiles, settings and generated reply clips are saved, all in `data\`.
- **Nothing from `data\` or any voice audio is ever published.** The repository ignores `data\` and every audio format, a pre-commit check refuses to commit them anyway, and a test fails if one is ever tracked. If you work on VoxPilot's code, turn the check on once in your clone with `git config core.hooksPath tools/git-hooks`.
- `tests\test_logic.py` includes a check that fails if any part of the app ever imports audio-file, logging or networking libraries, or writes files other than profiles and settings.

## Updates

VoxPilot checks [github.com/crocomiredev/VoxPilot](https://github.com/crocomiredev/VoxPilot) for a newer version each time it starts. You can turn that off in **Settings**, which also has a **Check for updates** button.

Windows and the Steam Deck update from the same place at the same time. On the Deck, Desktop Mode checks when VoxPilot opens, and the Game Mode listener checks (and installs) each time you start Elite.

When you update:
- Your `data` folder (profiles, settings, voice clips), `models`, `.venv` and, on the Deck, `.python` are kept.
- The current version is backed up to `data\backups\<version>` first.
- New packages are installed if needed, and VoxPilot restarts.

Choosing "No" in the update prompt skips that version.

## Uninstalling

**Settings > Uninstall VoxPilot…**, or run **`uninstall.bat`** (Windows) or **`steamdeck/uninstall.sh`** (Steam Deck, in Konsole). VoxPilot closes and the uninstaller asks before each step. It removes:

- The VoxPilot folder: the program, its Python packages (and on the Deck its own Python), the speech models, your profiles, settings, crew voice clips and ElevenLabs key.
- Everything it changed in Elite, put back without touching your own settings:
  - VoxPilot's HUD mod in the game folder, and any EDHM or other mod it moved aside goes back where it was.
  - Its HUD color, skybox and nebula settings in Elite's graphics file.
  - Only the vJoy buttons it added to empty slots in your controls.
- If you say yes: pip's download cache (shared with other Python projects, which would just download again) and, on Windows, vJoy.
- Steam Deck: the app menu and desktop shortcuts, and the key-press rule (it asks for your password). It also takes VoxPilot out of Elite's launch options; Steam closes for a moment to allow that and then starts again.

Quit Elite before uninstalling. Python itself (on Windows, installed from python.org) is left alone.

## Troubleshooting

- **"Speech model not found":** run `setup.bat`, or put any Vosk model folder in `models\`.
- **Commands are heard but nothing happens in-game:**
  - Check the key in Elite's controls.
  - Make sure the "Only press keys while…" title matches your game window (or clear it).
  - If the game runs as administrator, VoxPilot must too.
- **Commands fire by accident:** raise *Strictness*, use Activation word mode, or pick longer phrases.
- **You have to repeat yourself:** lower *Strictness*, choose your headset in **Microphone & privacy**, or install the large model.
- **A word isn't recognized:** the editor flags words missing from the model's vocabulary. Rephrase using common words. For example, spell out "e c m" or use "electronic countermeasures".
- **Seeing errors:** start with `run_with_console.bat` to see them.

## Files

```
VoxPilot.pyw          app entry point
voxpilot\             source (matcher.py = activation words, keys.py = SendInput, updater.py)
voxpilot\hub.py       command hub; finder.py / finderwin.py = station finder; hudcolor.py / hudmod.py / hudeditor.py = HUD colour;
                      loadout.py / loadoutwin.py / outfitting.json = ship loadout builder;
                      commander.py / commanderwin.py = engineering, mining, exobiology, earnings, carrier,
                      colonisation; exobio.json = exobiology species data;
                      trade.py / tradewin.py = trade; routes.py = neutron routes; helpwin.py = help
voxpilot\engines\     speech engines: vosk_engine.py, windows_engine.py, whisper_engine.py
data\profiles\        your profiles (JSON)
models\               speech model(s)
tests\test_logic.py   python tests\test_logic.py
```

Compared to VoiceAttack, VoxPilot is deliberately simpler: it has no variables, conditions or plugins. In exchange, it's free, offline and quick to set up.
