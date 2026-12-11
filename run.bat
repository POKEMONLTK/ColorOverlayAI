@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1 && (set "PY=py -3") || (set "PY=python")
    %PY% -m venv .venv || (
        echo Python 3.10+ is required: https://www.python.org/downloads/
        pause
        exit /b 1
    )
)

if not exist ".venv\.ready" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (
        pause
        exit /b 1
    )
    type nul > ".venv\.ready"
)

start "" ".venv\Scripts\pythonw.exe" main.py
