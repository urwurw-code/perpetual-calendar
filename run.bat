@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw calendar_app.py
) else (
    python calendar_app.py
)
