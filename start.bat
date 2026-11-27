@echo off
setlocal
cd /d "%~dp0"

set "PYCMD="
set "PYWCMD="

where python >nul 2>nul
if %errorlevel% equ 0 (
    set "PYCMD=python"
    set "PYWCMD=pythonw"
) else (
    where py >nul 2>nul
    if %errorlevel% equ 0 (
        set "PYCMD=py"
        set "PYWCMD=pyw"
    )
)

if "%PYCMD%"=="" (
    echo [Sakura Bridge] Python 3 is not installed or not in PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

%PYCMD% -c "import PyQt6, PyQt6.QtWebSockets" >nul 2>nul
if %errorlevel% neq 0 (
    echo [Sakura Bridge] Installing PyQt6...
    %PYCMD% -m pip install -r requirements.txt
)

echo Launching Sakura Bridge...
start "" %PYWCMD% sakura_app.py
if %errorlevel% neq 0 (
    %PYCMD% sakura_app.py
)
