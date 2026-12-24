@echo off
if /i "%~1"=="--preview" (
    setlocal
    pushd "%~dp0" || exit /b 1
    set "GIT_CONFIG_COUNT=1"
    set "GIT_CONFIG_KEY_0=safe.directory"
    set "GIT_CONFIG_VALUE_0=%~dp0."
    ".venv-harness\Scripts\python.exe" -B scripts\development\check-browser.py --preview
    if errorlevel 1 (
        popd
        pause
        exit /b 1
    )
    popd
    exit /b 0
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-local.ps1" %*
if errorlevel 1 pause
