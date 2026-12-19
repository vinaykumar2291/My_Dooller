@echo off
cd /d "%~dp0"
taskkill /f /im AIAnswerOverlay.exe >nul 2>&1
".venv311\Scripts\python.exe" -m pip install pyinstaller
".venv311\Scripts\pyinstaller.exe" --noconfirm AIAnswerOverlay.spec
echo.
echo Done. New exe is in the dist folder.
pause
