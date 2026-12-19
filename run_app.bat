@echo off
cd /d "%~dp0"
rem Run the AI Overlay Application using pythonw (no console window)
start "" "%~dp0\.venv311\Scripts\pythonw.exe" "%~dp0\main.py"