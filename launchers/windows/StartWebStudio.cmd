@echo off
cd /d "%~dp0..\.."
where python.exe >nul 2>nul
if errorlevel 1 (
  echo Python 3.8+ is required for the Web preview local static server.
  pause
  exit /b 1
)
python.exe -B launch_web_studio.py --authoring
if errorlevel 1 pause
