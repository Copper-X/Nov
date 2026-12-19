@echo off
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "main.py" %*
    exit /b 0
)

where pythonw.exe >nul 2>nul
if errorlevel 1 (
    echo Python not found. Please install Python 3.10 or later, then run InstallDeps.bat first.
    pause
    exit /b 1
)
start "" pythonw.exe "main.py" %*
