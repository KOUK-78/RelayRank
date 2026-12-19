@echo off
setlocal
cd /d "%~dp0"
title RelayRank Studio
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)
echo RelayRank Studio will open at http://127.0.0.1:8790/
echo Keep this window open. Press Ctrl+C here to stop the server.
"%PYTHON_EXE%" studio.py --port 8790 --open
if errorlevel 1 (
    echo See WEEK1.md for the Python setup instructions.
    pause
)
