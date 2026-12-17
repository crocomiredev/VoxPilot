# VoxPilot: notes for working on this repo

VoxPilot is a free, offline voice command app for Elite Dangerous (Python + Tk, Vosk speech).

## Two editions, one codebase: Windows and Steam Deck

There is ONE codebase for both editions. Every feature, fix and change ships to both at the same time:

- **Windows**: `setup.bat`, `run.bat`. Keys via SendInput, Windows voices, the live HUD mod, vJoy, push-to-talk.
- **Steam Deck / Linux**: `steamdeck/install.sh` (own Python in `.python/`, packages in `.venv/`),
  `steamdeck/voxpilot.sh` (Desktop Mode window), `steamdeck/voxpilot-game.sh %command%` (Game Mode: Elite's
  launch options run VoxPilot without a window, `voxpilot/headless.py`). Platform code lives in
  `voxpilot/linux.py`: uinput virtual keyboard, Elite's folders inside its Proton prefix, PipeWire mic and
  playback, bundled eSpeak NG voice, clipboard.

Rules for every change:
1. Build it for both editions. Anything that touches keys, files/folders, audio, voices, windows or processes
   needs its Linux path too (see `linux.py`, `keys.IS_LINUX`, `audio.sounddevice()`, `binds_import.local_appdata()`,
   `journal.journal_dir()`). Never hard-code Windows paths, `%LOCALAPPDATA%`, `winsound`, `ctypes.windll` or
   `os.startfile` without a Linux branch.
2. Remember Game Mode has no windows: a feature that needs the GUI must not break `headless.py`, and anything the
   user must hear about there should be spoken (free voice) or beeped.
3. Something truly Windows-only (the live HUD mod/3DMigoto, vJoy, Windows Speech, push-to-talk) is hidden or
   explained on Linux, never left broken.
4. Both editions update from this repo's `main` (`voxpilot/updater.py`; no GitHub releases). Bump
   `voxpilot/__version__` once per release; the Deck's Game Mode listener installs updates on launch.
   Updates must keep `data/`, `models/`, `.venv/`, `.python/`, and leave `steamdeck/*.sh` executable.
5. New dependencies go in `requirements.txt` with a platform marker if they're platform-specific, and must have
   wheels for Windows and manylinux x86_64 (SteamOS can't compile packages).
6. Run the tests (`python -m pytest tests`): `tests/test_steamdeck.py` checks the Linux edition on any OS.
7. Anything new that VoxPilot writes or installs OUTSIDE its own folder (in Elite's folders, the system, Steam,
   shortcuts, caches) must be undone by the uninstaller, `tools/uninstall.py` (run by `uninstall.bat` and
   `steamdeck/uninstall.sh`), with a test in `tests/test_uninstall.py`.
8. Update README.md (both editions) and CHANGELOG.md.

## Standing project rules
- Never log or save the user's voice or transcripts (`test_privacy_no_audio_or_transcript_writing`).
- Station-search / galaxy-map lines use only the free, non-AI voice, never ElevenLabs.
- ElevenLabs voice clips must never be committed (see `.gitignore`).
- App text uses American English. Elite's own names that VoxPilot must match (journal fields, Spansh module
  and commodity names) keep the game's spelling.
- No automatic course plotting: buttons open the galaxy map with the system name copied.
