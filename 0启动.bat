@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "launch.py"
    exit /b
)
where pythonw.exe >nul 2>nul
if errorlevel 1 (
    echo Python was not found. Follow the setup instructions in README.md.
    pause
    exit /b 1
)
start "" pythonw.exe "launch.py"
