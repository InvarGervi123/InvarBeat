@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m scripts.studio
) else (
  python -m scripts.studio
)
if errorlevel 1 pause
