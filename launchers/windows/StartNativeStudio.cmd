@echo off
setlocal
cd /d "%~dp0..\.."
set "STUDIO_NATIVE_EXE=%CD%\launchers\windows\native\ZgyWorkflowStudio.exe"
if not exist "%STUDIO_NATIVE_EXE%" (
  echo Native Studio EXE is missing. Use the verified Windows native CI artifact.
  pause
  exit /b 1
)
powershell.exe -NoProfile -NonInteractive -Command "$v=[Diagnostics.FileVersionInfo]::GetVersionInfo($env:STUDIO_NATIVE_EXE); if ([version]::new($v.FileMajorPart,$v.FileMinorPart,$v.FileBuildPart) -lt [version]'0.1.51') { exit 1 }"
if errorlevel 1 (
  echo The native EXE is the old offline preview, not the project-authoring shell.
  echo Download the verified newer native EXE. See docs\NATIVE_DESKTOP.md.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  if exist ".venv" (
    echo Existing .venv is incomplete. Repair it manually; it was not changed.
    pause
    exit /b 1
  )
  where py.exe >nul 2>nul
  if errorlevel 1 (
    echo Python 3.8+ is needed. Create a local .venv using a trusted Python.
    echo Example: python -m venv --without-pip .venv
    pause
    exit /b 1
  )
  py -3 -m venv --without-pip .venv
  if errorlevel 1 (
    echo Local Python environment could not be prepared.
    pause
    exit /b 1
  )
)
start "" "%STUDIO_NATIVE_EXE%" --project-authoring
