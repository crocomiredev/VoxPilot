@echo off
rem Same as run.bat but keeps a console window open, which helps when troubleshooting.
cd /d "%~dp0"
".venv\Scripts\python.exe" VoxPilot.pyw
pause
