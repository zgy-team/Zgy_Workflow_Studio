@echo off
setlocal
set "OFFLINE="
set "INTERACTIVE="
set "FOUND_PY="
set "MODE="
cd /d "%~dp0..\.."
rem Never ask the Python launcher/Store alias to install a runtime.
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
chcp 65001 >nul
set "ACT=%~1"
if not defined ACT (
  set "ACT=check"
  set "INTERACTIVE=1"
)
if /I "%ACT%"=="check" (
  if not "%~2"=="" goto usage
  set "MODE=check"
  goto choose_python
)
if /I "%ACT%"=="run" (
  if not "%~2"=="" goto usage
  set "MODE=run"
  goto choose_python
)
if /I "%ACT%"=="build" (
  if not "%~3"=="" goto usage
  if /I "%~2"=="offline" set "OFFLINE=--offline"
  if not "%~2"=="" if not defined OFFLINE goto usage
  set "MODE=build"
  goto choose_python
)
goto usage

:choose_python
rem Use a real already installed interpreter, never ask py.exe or the Store
rem to choose/install a runtime. Python 3.11+ is required for build metadata.
for /f "delims=" %%P in ('where python.exe 2^>nul') do (
  set "FOUND_PY=%%P"
  goto system_check
)
goto local_python
:system_check
echo "%FOUND_PY%" | findstr /i /c:"WindowsApps" >nul
if errorlevel 1 goto invoke
:local_python
if exist ".venv\Scripts\python.exe" (
  set "FOUND_PY=%CD%\.venv\Scripts\python.exe"
  goto invoke
)
goto no_python
:invoke
"%FOUND_PY%" -I -B tools\owner_dev_launcher.py "%MODE%" %OFFLINE%
set "RC=%errorlevel%"
if defined INTERACTIVE (
  echo.
  echo StartDevOwner.cmd build ^| build offline ^| run
  pause
)
exit /b %RC%
:no_python
echo Real installed Python 3.11+ on PATH (or local compatible .venv) required; no runtime was installed.
if defined INTERACTIVE pause
exit /b 2
:usage
echo StartDevOwner.cmd check ^| build [offline] ^| run
echo Check is the default; build is explicit, run never downloads.
exit /b 2
