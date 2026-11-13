@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_asher_live.ps1" -Online
if errorlevel 1 pause
