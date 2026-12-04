@echo off
cd /d "%~dp0"
python -m beam_calculator.chestionar --mod continua
if errorlevel 1 pause
