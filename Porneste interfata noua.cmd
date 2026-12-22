@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m beam_calculator.desktop %*
) else (
  python -m beam_calculator.desktop %*
)
if errorlevel 1 pause
