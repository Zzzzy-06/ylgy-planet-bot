@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.11+ and add it to PATH.
    pause
    exit /b 1
)

python autoplay.py %1
set RC=%ERRORLEVEL%
echo.
if not "%RC%"=="0" echo [exit %RC%]
echo Press any key to close this window.
pause >nul
