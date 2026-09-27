@echo off
cd /d "%~dp0"
echo Close ASHER before installing. Your current code will be backed up.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_update.ps1" -Target "D:\VOICE AI"
if errorlevel 1 (
 echo Update failed. Read the error above.
 pause
 exit /b 1
)
echo Now open D:\VOICE AI and run SETUP_BRAIN.cmd, then START_ASHER_SHARED.cmd.
pause
