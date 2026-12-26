@echo off
cd /d "%~dp0"
taskkill /f /im AIAnswerOverlay.exe >nul 2>&1
".venv311\Scripts\python.exe" -m PyInstaller --version >nul 2>&1
if errorlevel 1 ".venv311\Scripts\python.exe" -m pip install pyinstaller
".venv311\Scripts\python.exe" -m PyInstaller --noconfirm AIAnswerOverlay.spec
echo.
echo Done. New exe is in the dist folder: dist\AIAnswerOverlay.exe
pause
