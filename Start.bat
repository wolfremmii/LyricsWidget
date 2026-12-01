@echo off
rem LyricsWidget: run in one click. First run installs everything (setup.ps1).
rem Messages here are ASCII on purpose: cmd.exe breaks non-ASCII text.
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    fc /b "requirements.txt" ".venv\installed-requirements.txt" >nul 2>nul && goto run
)

echo LyricsWidget: first start, installing (a few minutes)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
if errorlevel 1 (
    echo.
    echo Setup failed, see the messages above.
    pause
    exit /b 1
)

:run
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0widget.py"
endlocal
