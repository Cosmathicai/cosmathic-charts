@echo off
setlocal
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo Run SETUP_VENV.bat first.
    pause
    exit /b 1
)
set "COSMATHIC_HTTPS=0"
set "COSMATHIC_COOKIE_NAME=cosmathic_local_dev_session"
set "COSMATHIC_OPEN_BROWSER=1"
set "COSMATHIC_ENABLE_LIVE_ORDERS=0"
"venv\Scripts\python.exe" cosmathic_app.py --host 127.0.0.1 --port 8001
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
