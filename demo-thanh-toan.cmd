@echo off
setlocal
pushd "%~dp0" || exit /b 1
".venv-harness\Scripts\python.exe" -B -I scripts\development\payment_demo.py %*
if errorlevel 1 (
    popd
    pause
    exit /b 1
)
popd
