@echo off
setlocal
cd /d "%~dp0"
set "DASHBOARD_PYTHON=%LOCALAPPDATA%\SCC252-IDS\venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "DASHBOARD_PYTHON=.venv\Scripts\python.exe"
if not exist "%DASHBOARD_PYTHON%" (
    echo Please complete the Python setup in README.md first.
    pause
    exit /b 1
)
echo Opening the dashboard at http://127.0.0.1:5052/
echo Keep this window open during the demo.
"%DASHBOARD_PYTHON%" -B app.py --open-browser
if errorlevel 1 pause
