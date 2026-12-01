@echo off
rem LyricsWidget with a console window: errors are shown here.
rem Close the widget first (right click - Exit), otherwise this only opens its settings.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run Start.bat first - it installs everything.
    pause
    exit /b 1
)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" "%~dp0widget.py"
pause
