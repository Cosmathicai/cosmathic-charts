@echo off
setlocal
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    python -m venv venv
    if errorlevel 1 goto failed
)
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
"venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
echo Setup complete. Run RUN_LOCALHOST.bat next.
pause
exit /b 0
:failed
echo Setup failed. Review the error above.
pause
exit /b 1
