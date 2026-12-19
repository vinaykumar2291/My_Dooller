#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Launcher script for AI Answer Overlay (Demo Mode).
    Runs the application using pythonw from the project's virtual environment.
#>

$ErrorActionPreference = 'Stop'

# Get the directory of this script
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$projectDir = $scriptDir

# Find pythonw in the virtual environment
$pythonw = Join-Path $projectDir '.venv311\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) {
    # Fallback to python.exe if pythonw not found
    $pythonw = Join-Path $projectDir '.venv311\Scripts\python.exe'
}
if (-not (Test-Path $pythonw)) {
    # Fallback to system python
    $pythonw = 'pythonw.exe'
}

$mainPy = Join-Path $projectDir 'main.py'

# Launch the application
if ($IsWindows) {
    # On Windows, use Start-Process to run in background
    Start-Process -FilePath $pythonw -ArgumentList "`"$mainPy`"" -WorkingDirectory $projectDir -WindowStyle Hidden
}
else {
    # On macOS/Linux, run in background with &
    Start-Process -FilePath $pythonw -ArgumentList "`"$mainPy`"" -WorkingDirectory $projectDir
}

Write-Host "AI Answer Overlay started (Demo Mode: 10 credits)"