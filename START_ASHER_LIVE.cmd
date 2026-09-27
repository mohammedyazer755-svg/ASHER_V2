@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_release.ps1 first. See START_HERE.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -B main.py --ui --live
if errorlevel 1 pause
