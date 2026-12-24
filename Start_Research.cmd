@echo off
setlocal
cd /d "%~dp0"
set "RR_PYTHON=python"
if exist ".venv\Scripts\python.exe" set "RR_PYTHON=.venv\Scripts\python.exe"
if exist ".venv-w4\Scripts\python.exe" set "RR_PYTHON=.venv-w4\Scripts\python.exe"
"%RR_PYTHON%" open_journal.py %*
if errorlevel 1 (
    echo Check the project dependencies in RESEARCH_LOG.md.
    if not "%~1"=="--check" pause
    exit /b 1
)
