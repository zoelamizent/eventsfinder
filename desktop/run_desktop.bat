@echo off
REM Runs Ami Events Finder from the source files (needs Python 3.10+ on PATH).
cd /d "%~dp0\.."
python -m pip install --quiet -r desktop\requirements-desktop.txt
python desktop\desktop.py
if errorlevel 1 pause
