@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if exist "venv\Scripts\pythonw.exe" (
    start "" "venv\Scripts\pythonw.exe" "run_vorion_chat.py"
    exit /b
)

if exist "..\V.O.R.I.O.N\venv\Scripts\pythonw.exe" (
    start "" "..\V.O.R.I.O.N\venv\Scripts\pythonw.exe" "run_vorion_chat.py"
    exit /b
)

if exist "..\Vorion\venv\Scripts\pythonw.exe" (
    start "" "..\Vorion\venv\Scripts\pythonw.exe" "run_vorion_chat.py"
    exit /b
)

start "" pythonw "run_vorion_chat.py"
