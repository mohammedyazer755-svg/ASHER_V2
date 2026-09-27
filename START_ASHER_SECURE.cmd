@echo off
setlocal
cd /d "%~dp0"
set "ASHER_SHARED_VOICE=0"
set "ASHER_IMMERSIVE_ORB=1"
set "ASHER_CHARACTER_RENDERER=anime"
".venv\Scripts\python.exe" -B main.py --ui --live
if errorlevel 1 pause
endlocal
