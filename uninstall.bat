@echo off
setlocal
rem Uninstall VoxPilot completely: everything it added to Elite and Windows (tools\uninstall.py), then this
rem whole folder. Add --yes to answer every question with its default.
if /i not "%~1"=="--from-temp" (
  copy /y "%~f0" "%TEMP%\vp-uninstall.bat" >nul || (echo  Couldn't start the uninstaller. & pause & exit /b 1)
  "%TEMP%\vp-uninstall.bat" --from-temp "%~dp0." %1
)
title Uninstall VoxPilot
set "APP=%~f2"
set "YESFLAG=%~3"
cd /d "%TEMP%"
if not exist "%APP%\VoxPilot.pyw" (
  echo  "%APP%" doesn't look like a VoxPilot folder, so nothing was removed.
  goto :end
)
set "PY="
if exist "%APP%\.venv\Scripts\python.exe" set "PY="%APP%\.venv\Scripts\python.exe""
if not defined PY (
  where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopython
%PY% "%APP%\tools\uninstall.py" %YESFLAG%
if errorlevel 1 (
  echo.
  echo  VoxPilot's folder was kept.
  goto :end
)
goto :delete

:nopython
echo.
echo  Python wasn't found, so VoxPilot's changes to Elite ^(its HUD mod and settings^) can't be undone
echo  automatically. The VoxPilot folder can still be deleted.
choice /C YN /N /M "  Delete the VoxPilot folder? [Y/N] "
if errorlevel 2 goto :end

:delete
echo.
echo  Deleting %APP% ...
rmdir /s /q "%APP%" 2>nul
if exist "%APP%" (
  timeout /t 2 /nobreak >nul
  rmdir /s /q "%APP%" 2>nul
)
if exist "%APP%" (
  echo  Some files are still in use, so part of the folder is left: close any open VoxPilot window and
  echo  delete "%APP%" yourself.
) else (
  echo  VoxPilot is uninstalled. Python itself was installed separately ^(python.org^) and is left as it was.
)
:end
echo.
pause
(goto) 2>nul & del "%~f0"
