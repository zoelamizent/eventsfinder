@echo off
REM Builds dist\AmiEventsFinder.exe (one file, no Python needed on the computers that run it).
cd /d "%~dp0\.."
python -m pip install -r desktop\requirements-desktop.txt || goto :fail
python -m PyInstaller --noconfirm --clean --onefile --windowed --name AmiEventsFinder ^
  --icon desktop\ami-events.ico --add-data "web;web" ^
  --collect-data tzdata --hidden-import anthropic --hidden-import webview --collect-all webview ^
  desktop\desktop.py || goto :fail
echo.
echo Done. Your app is dist\AmiEventsFinder.exe
pause
exit /b 0
:fail
echo Build failed. See the messages above.
pause
exit /b 1
