@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0..\.."
set "MODE="
if not "%~2"=="" goto usage
if "%~1"=="" goto choose_python
if /i "%~1"=="check" (
    set "MODE=check"
    goto choose_python
)
if /i "%~1"=="build" (
    set "MODE=build"
    goto choose_python
)
if /i "%~1"=="run" (
    set "MODE=run"
    goto choose_python
)
if /i "%~1"=="panel" (
    set "MODE=panel"
    goto choose_python
)
goto usage

:choose_python
rem No automatic install or venv creation. No pairing input is accepted here.
if exist ".venv\Scripts\python.exe" goto local_python
rem Use only a real pre-existing Python executable, not a py installer manager.
where python.exe >nul 2>nul
if errorlevel 1 goto no_python
for /f "delims=" %%P in ('where python.exe') do (
    set "FOUND_PYTHON=%%P"
    goto system_python
)
goto no_python

:local_python
".venv\Scripts\python.exe" -I -B tools\host_view_companion_launcher.py %MODE%
exit /b %errorlevel%

:system_python
rem Reject the Microsoft Store alias: do not accidentally trigger an install.
if /i not "%FOUND_PYTHON:\WindowsApps\=%"=="%FOUND_PYTHON%" goto no_python
"%FOUND_PYTHON%" -I -B tools\host_view_companion_launcher.py %MODE%
exit /b %errorlevel%

:no_python
echo A locally installed Python is required. No dependency was installed.
if "%MODE%"=="" pause
exit /b 2

:usage
echo Usage: StartHostViewCompanion.cmd [check^|build^|run^|panel]
echo Default: check. Build is explicit and offline only.
exit /b 2
