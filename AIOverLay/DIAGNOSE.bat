@echo off
title AIOverLay - DIAGNOSTIC MODE
color 0E

echo ============================================
echo  AIOverLay DIAGNOSTIC - Read This Output!
echo ============================================
echo.

:: Get directory
set "SCRIPT_DIR=%~dp0"
echo [1] Script location: %SCRIPT_DIR%

cd /d "%SCRIPT_DIR%"
echo [2] Working directory: %CD%

:: Check files
echo.
echo [3] Checking required files...
if exist "package.json" (echo [OK] package.json found) else (echo [MISSING] package.json)
if exist "node_modules" (echo [OK] node_modules found) else (echo [MISSING] node_modules)
if exist "src\main\main.js" (echo [OK] main.js found) else (echo [MISSING] main.js)
if exist "src\renderer\index.html" (echo [OK] index.html found) else (echo [MISSING] index.html)

:: Check Node
echo.
echo [4] Checking Node.js...
where node >nul 2>nul && echo [OK] Node.js in PATH || echo [MISSING] Node.js NOT in PATH
node --version 2>nul && echo [OK] Node version: || echo [FAIL] Node version check failed

:: Check npm
echo.
echo [5] Checking npm...
where npm >nul 2>nul && echo [OK] npm in PATH || echo [MISSING] npm NOT in PATH
npm --version 2>nul && echo [OK] npm version: || echo [FAIL] npm version check failed

echo.
echo ============================================
echo  DIAGNOSTIC COMPLETE - Read Above Output!
echo ============================================
echo.
echo If you see [MISSING] or [FAIL] above, that's your problem.
echo.
pause