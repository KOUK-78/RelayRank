@echo off
setlocal
cd /d "%~dp0"
title RelayRank Studio
if exist ".venv-w4\Scripts\python.exe" (
    set "PYTHON_EXE=.venv-w4\Scripts\python.exe"
) else if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)
"%PYTHON_EXE%" deploy.py --probe >nul 2>&1
if not errorlevel 1 (
    echo RelayRank is already running.
    start "" "http://127.0.0.1:8794/"
    exit /b 0
)
echo RelayRank Studio will open at http://127.0.0.1:8794/
echo Keep this window open. Press Ctrl+C here to stop the server.
"%PYTHON_EXE%" deploy.py --open
if errorlevel 1 (
    echo See docs\guides\WEEK4.md for installation and port checks.
    pause
)
