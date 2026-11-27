@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [Sakura Bridge] Python 3 is not installed or not in PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

python -c "import PyQt6, PyQt6.QtWebSockets" >nul 2>nul
if %errorlevel% neq 0 (
    echo [Sakura Bridge] Installing PyQt6...
    python -m pip install -r requirements.txt
)

echo Launching Sakura Bridge...
start "" pythonw sakura_app.py
if %errorlevel% neq 0 (
    python sakura_app.py
)
