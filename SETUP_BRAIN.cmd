@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Missing project environment. Install this update into D:\VOICE AI first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -B setup_brain.py
pause
