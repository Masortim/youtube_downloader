@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10+ ne nayden. Ustanovite Python s https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Sozdanie virtualnogo okruzheniya...
    python -m venv .venv
)

echo Ustanovka/obnovlenie zavisimostey...
".venv\Scripts\pip.exe" install --upgrade pip >nul
".venv\Scripts\pip.exe" install -r requirements.txt

echo Zapusk YT Downloader...
start "" ".venv\Scripts\pythonw.exe" main.py
