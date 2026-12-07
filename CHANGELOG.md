# Changelog

## 1.3.0
- **Crew board:** a separate, animated window showing every activation word and its commands. Open it with the **▣ Crew board** button.
  - Say an activation word and that crew member's card zooms to fill the board, with their commands sliding in and a countdown bar for the listening window.
  - The card pulses when they prompt you ("Sir?"). When a command fires, its row flashes and the board zooms back out. It also zooms back out when the window ends.
  - It stays on top of borderless or windowed games without taking keyboard focus. Right-click it for always-on-top and opacity. It reopens where you left it.

## 1.2.0
- **New VoxPilot Smart engine (now the default):** Vosk writes down what you actually said, a strict recogniser checks it against your commands, and a new intent matcher works out which command you meant. "Navigator, open the left panel" opens the left panel instead of whatever phrase was nearest. When it isn't sure, it presses nothing and tells you why.
- **Intent matcher:** ignores filler words, weights distinctive words (like "left" or "galaxy") over common ones (like "open" or "panel"), tolerates small mis-hearings and allows for a mis-heard activation word. Whisper now uses it too.
- **Windows Speech fixes:** it waits longer at pauses, so it no longer cuts you off after "open". Optional offline dictation sends anything that isn't an exact phrase through the intent matcher, and near-ties between two commands are rejected instead of guessed.
- **Explains instead of mis-firing:** if you say a command that isn't set up yet (for example Galaxy Map with no keyboard key in Elite), the log says so instead of pressing something else.
- **Crew stop listening once a command fires:** say the activation word again for the next command. To keep the old behaviour, tick "Keep listening after a command".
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
