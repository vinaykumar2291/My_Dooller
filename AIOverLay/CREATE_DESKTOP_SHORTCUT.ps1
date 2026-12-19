<# 
.SYNOPSIS
    Creates a desktop shortcut for AIOverLay Interview Proctor
.DESCRIPTION
    Run this once to create a desktop shortcut with AIOverLay icon.
    Then just double-click the shortcut to start your interview!
#>

$ErrorActionPreference = "Stop"

# Load required assemblies
Add-Type -AssemblyName System.Windows.Forms

# Configuration
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$projectDir = "C:\Users\vinay\OneDrive\Desktop\project\AIOverLay"

# Verify project exists
if (-not (Test-Path (Join-Path $projectDir "package.json"))) {
    Write-Host "ERROR: AIOverLay not found at: $projectDir" -ForegroundColor Red
    Write-Host "Please update the script with the correct path." -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "AIOverLay - Interview Proctor.lnk"
$targetScript = Join-Path $projectDir "START_INTERVIEW.ps1"
$iconPath = Join-Path $projectDir "assets\icons\icon.ico"

# Check if shortcut already exists
if (Test-Path $shortcutPath) {
    $result = [System.Windows.Forms.MessageBox]::Show(
        "Shortcut already exists on Desktop.`n`nDo you want to recreate it?",
        "AIOverLay Shortcut",
        "YesNo",
        "Question"
    )
    if ($result -eq "No") { exit 0 }
    Remove-Item $shortcutPath -Force
}

# Create shortcut
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)

$shortcut.TargetPath = "powershell.exe"
$shortcut.Arguments = "-ExecutionPolicy Bypass -File `"$targetScript`""
$shortcut.WorkingDirectory = $projectDir
$shortcut.Description = "AIOverLay - Real-Time AI Interview Companion"
$shortcut.IconLocation = if (Test-Path $iconPath) { $iconPath } else { "powershell.exe,0" }
$shortcut.Save()

Write-Host "✅ Shortcut created successfully!" -ForegroundColor Green
Write-Host "Location: $shortcutPath" -ForegroundColor Cyan
Write-Host ""
Write-Host "You can now double-click 'AIOverLay - Interview Proctor' on your Desktop" -ForegroundColor Green
Write-Host "to start your interview session without any PowerShell commands!" -ForegroundColor Green

[System.Windows.Forms.MessageBox]::Show(
    "Desktop shortcut created!`n`n" +
    "Name: AIOverLay - Interview Proctor`n" +
    "Location: Desktop`n`n" +
    "Just double-click it to start your interview session.",
    "AIOverLay Shortcut Created",
    "OK",
    "Information"
)
