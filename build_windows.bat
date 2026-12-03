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
    python -m venv .venv
)

".venv\Scripts\pip.exe" install --upgrade pip
".venv\Scripts\pip.exe" install -r requirements.txt pyinstaller

echo Sborka YTDownloader.exe...
".venv\Scripts\pyinstaller.exe" ^
    --noconfirm ^
    --onefile ^
    --windowed ^
    --name "YTDownloader" ^
    --collect-all customtkinter ^
    --collect-all imageio_ffmpeg ^
    main.py

echo.
echo Gotovo! Isponyaemyy fayl: dist\YTDownloader.exe
pause
