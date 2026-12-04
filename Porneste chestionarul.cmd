@echo off
cd /d "%~dp0"
python -m beam_calculator.chestionar
if errorlevel 1 pause
