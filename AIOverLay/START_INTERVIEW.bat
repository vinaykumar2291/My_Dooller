@echo off
title AIOverLay - Interview Proctor
color 0D

:: AIOverLay Quick Launcher
:: Double-click this file to start your interview session

echo.
echo  ╔══════════════════════════════════════════════════════════════╗
echo  ║                                                              ║
echo  ║    █████╗  ██████╗ ██╗   ██╗███████╗███████╗██████╗          ║
echo  ║   ██╔══██╗██╔══██╗██║   ██║██╔════╝██╔════╝██╔══██╗         ║
echo  ║   ███████║██████╔╝██║   ██║███████╗█████╗  ██████╔╝         ║
echo  ║   ██╔══██║██╔══██╗██║   ██║╚════██║██╔══╝  ██╔══██╗         ║
echo  ║   ██║  ██║██║  ██║╚██████╔╝███████║███████╗██║  ██║         ║
echo  ║   ╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚══════╝╚═╝  ╚═╝         ║
echo  ║                                                              ║
echo  ║           REAL-TIME AI INTERVIEW COMPANION                  ║
echo  ║                                                              ║
echo  ╚══════════════════════════════════════════════════════════════╝
echo.

:: Check if we're in the right directory
if not exist "package.json" (
    echo [ERROR] AIOverLay not found in current directory
    echo Please place this file in: C:\Users\vinay\OneDrive\Desktop\project\AIOverLay\
    echo.
    pause
    exit /b 1
)

:: Check if node_modules exists (dependencies installed)
if not exist "node_modules" (
    echo [INFO] First run detected - installing dependencies...
    echo This may take 1-2 minutes. Please wait...
    echo.
    npm install
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies
        echo Please run 'npm install' manually in PowerShell
        pause
        exit /b 1
    )
    echo [SUCCESS] Dependencies installed!
    echo.
)

:: Start AIOverLay
echo [INFO] Starting AIOverLay Interview Proctor...
echo.
echo [INFO] Dashboard will open at: http://localhost:5173
echo [INFO] Electron window will appear automatically
echo.
echo [TIP] After dashboard opens:
echo        1. Click "Start New Interview"
echo        2. Fill in company, role, upload resume
echo        3. Press "Start Interview"
echo        4. Click "Open Floating Overlay" for live AI help
echo.
echo [INFO] Press Ctrl+C to stop the server when done
echo.

npm run dev

:: Keep window open if there's an error
if errorlevel 1 (
    echo.
    echo [ERROR] AIOverLay stopped unexpectedly
    echo Check the output above for details
    pause
)