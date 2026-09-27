@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Install this update into your existing project with install_update.ps1 first.
 pause
 exit /b 1
)
set "ASHER_SHARED_VOICE=1"
set "ASHER_IMMERSIVE_ORB=1"
set "ASHER_CHARACTER_RENDERER=anime"
set "ASHER_WAKE_SILENCE_MS=350"
echo ASHER shared microphone: anyone nearby can use supported local commands.
echo Speaker identity is NOT checked. Sensitive actions still need local approval.
".venv\Scripts\python.exe" -B main.py --ui --live
if errorlevel 1 pause
endlocal
