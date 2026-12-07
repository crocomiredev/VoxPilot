@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo VoxPilot isn't set up yet. Running setup first...
  call setup.bat || exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" VoxPilot.pyw
