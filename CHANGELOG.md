# Changelog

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
