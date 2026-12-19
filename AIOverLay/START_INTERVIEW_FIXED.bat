@echo off
title AIOverLay - Interview Proctor (Fixed)
color 0D

:: AIOverLay Launcher - Fixed version that stays open on ANY error
:: Double-click this file to start your interview session

echo.
echo  ╔═══════════════════════════════════════════════════════════════╗
echo  ║                     AIOverLay Launcher                       ║
echo  ║              Real-Time AI Interview Companion                ║
echo  ╚═══════════════════════════════════════════════════════════════╝
echo.

:: CRITICAL: Get the directory where THIS batch file is located
set "SCRIPT_DIR=%~dp0"
echo [DEBUG] Script folder: %SCRIPT_DIR%

:: CRITICAL: Change to that directory
cd /d "%SCRIPT_DIR%"
echo [DEBUG] Working dir: %CD%

:: Check we're in the right place
if not exist "package.json" (
    echo.
    echo [FATAL ERROR] package.json NOT FOUND!
    echo [INFO] This file must be in the AIOverLay folder:
    echo [INFO] C:\Users\vinay\OneDrive\Desktop\project\AIOverLay\
    echo.
    echo [DEBUG] Current folder contents:
    dir /b
    echo.
    pause
    exit /b 1
)

echo [OK] Found AIOverLay project
echo.

:: Check dependencies
if not exist "node_modules" (
    echo [INFO] First run - installing dependencies (1-2 min)...
    echo.
    npm install
    if errorlevel 1 (
        echo.
        echo [FATAL ERROR] npm install FAILED!
        echo [INFO] Exit code: %errorlevel%
        echo [INFO] Try running: npm install
        echo [INFO] In PowerShell at: %CD%
        echo.
        pause
        exit /b 1
    )
    echo.
    echo [OK] Dependencies installed!
    echo.
) else (
    echo [OK] Dependencies found
    echo.
)

:: Verify Node.js
where node >nul 2>nul
if errorlevel 1 (
    echo [FATAL ERROR] Node.js not in PATH!
    echo [INFO] Install from: https://nodejs.org/
    echo.
    pause
    exit /b 1
)
echo [OK] Node.js: %CD%
node --version

:: Verify npm
where npm >nul 2>nul
if errorlevel 1 (
    echo [FATAL ERROR] npm not in PATH!
    echo.
    pause
    exit /b 1
)
echo [OK] npm available
npm --version

:: Start AIOverLay
echo.
echo [INFO] Starting AIOverLay...
echo [INFO] Dashboard: http://localhost:5173
echo [INFO] Electron window will open...
echo.
echo [TIP] Workflow: Start New Interview > Fill details > Start Interview > Open Floating Overlay
echo.

:: THE KEY FIX: cmd /c keeps the window open if npm run dev fails
cmd /c npm run dev

:: If we reach here, capture the exit code
set EXIT_CODE=%errorlevel%
echo.
echo [INFO] AIOverLay exited with code: %EXIT_CODE%
if %EXIT_CODE% neq 0 (
    echo [ERROR] Something went wrong (code %EXIT_CODE%)
    echo [INFO] Common fixes:
    echo [INFO]  1. Run 'npm install' in this folder
    echo [INFO]  2. Check Node.js is installed
    echo [INFO]  3. Try: npm run dev  in PowerShell here
) else (
    echo [INFO] Closed normally
)
echo.
pause