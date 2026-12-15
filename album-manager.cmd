@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m scripts.album_manager
) else (
  python -m scripts.album_manager
)
if errorlevel 1 pause
