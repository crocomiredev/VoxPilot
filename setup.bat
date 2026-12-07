@echo off
setlocal
cd /d "%~dp0"
title VoxPilot setup
echo.
echo  === VoxPilot setup ===
echo  Installs the free offline speech engine (Vosk), downloads the English model (~40 MB)
echo  and, if you like, the vJoy virtual joystick.
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo  Python 3 was not found. Install it from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during setup, then run this again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo  Creating a private Python environment...
  %PY% -m venv .venv || goto :fail
)
echo  Installing components...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet || goto :fail

echo  Getting the speech model...
".venv\Scripts\python.exe" tools\download_model.py %* || goto :fail

".venv\Scripts\python.exe" tools\install_vjoy.py --check >nul 2>nul
if not errorlevel 1 (
  echo  vJoy virtual joystick: already set up.
  goto :vjoy_done
)
echo.
echo  Optional: vJoy is a free virtual joystick. With it, voice commands can press
echo  joystick buttons, and VoxPilot can voice-enable actions that are only on your HOTAS.
choice /C YN /N /M "  Install and set up vJoy now? [Y/N] "
if errorlevel 2 goto :vjoy_done
".venv\Scripts\python.exe" tools\install_vjoy.py --no-pause
:vjoy_done

echo.
echo  All set. Start VoxPilot with run.bat
echo.
pause
exit /b 0

:fail
echo.
echo  Setup failed. Scroll up to see the error.
pause
exit /b 1
