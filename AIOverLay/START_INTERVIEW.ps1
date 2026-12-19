<# 
.SYNOPSIS
    AIOverLay Interview Proctor Launcher
.DESCRIPTION
    Double-click this script to start AIOverLay for your interview.
    No PowerShell knowledge needed - just double-click!
#>

# Hide console window for cleaner experience
Add-Type -TypeDefinition @"
using System.Runtime.InteropServices;
public class ConsoleHelper {
    [DllImport("kernel32.dll")]
    public static extern bool FreeConsole();
}
"@

[ConsoleHelper]::FreeConsole() | Out-Null

# Configuration
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$projectDir = Join-Path $scriptDir "AIOverLay"

# Auto-detect project directory
if (-not (Test-Path (Join-Path $projectDir "package.json"))) {
    if (Test-Path (Join-Path $scriptDir "package.json")) {
        $projectDir = $scriptDir
    } else {
        # Try common locations
        $possiblePaths = @(
            "C:\Users\vinay\OneDrive\Desktop\project\AIOverLay",
            "$env:USERPROFILE\OneDrive\Desktop\project\AIOverLay",
            "$env:USERPROFILE\Desktop\AIOverLay",
            "$env:USERPROFILE\AIOverLay"
        )
        
        foreach ($path in $possiblePaths) {
            if (Test-Path (Join-Path $path "package.json")) {
                $projectDir = $path
                break
            }
        }
    }
}

# Verify project found
if (-not (Test-Path (Join-Path $projectDir "package.json"))) {
    [System.Windows.Forms.MessageBox]::Show(
        "AIOverLay not found!`n`nPlease place this script in the AIOverLay folder or create a shortcut pointing to:`nC:\Users\vinay\OneDrive\Desktop\project\AIOverLay",
        "AIOverLay Launcher - Error",
        "OK",
        "Error"
    )
    exit 1
}

# Change to project directory
Set-Location $projectDir

# Check if dependencies installed
if (-not (Test-Path (Join-Path $projectDir "node_modules"))) {
    $result = [System.Windows.Forms.MessageBox]::Show(
        "First run detected - dependencies need to be installed.`n`nThis will take 1-2 minutes. Continue?",
        "AIOverLay Setup",
        "YesNo",
        "Question"
    )
    
    if ($result -eq "No") { exit 1 }
    
    # Run npm install in a new window so user can see progress
    Start-Process "cmd.exe" -ArgumentList "/c npm install" -Wait -WindowStyle Normal
    
    if (-not (Test-Path (Join-Path $projectDir "node_modules"))) {
        [System.Windows.Forms.MessageBox]::Show(
            "Failed to install dependencies. Please run 'npm install' manually in PowerShell.",
            "AIOverLay Error",
            "OK",
            "Error"
        )
        exit 1
    }
}

# Show startup notification
[System.Windows.Forms.MessageBox]::Show(
    "AIOverLay is starting!`n`n" +
    "The dashboard will open at: http://localhost:5173`n" +
    "Electron window will appear automatically.`n`n" +
    "After dashboard opens:`n" +
    "1. Click 'Start New Interview'`n" +
    "2. Fill in company, role, upload resume`n" +
    "3. Press 'Start Interview'`n" +
    "4. Click 'Open Floating Overlay' for live AI help",
    "AIOverLay Started",
    "OK",
    "Information"
)

# Start AIOverLay in a new window
Start-Process "cmd.exe" -ArgumentList "/k npm run dev" -WindowStyle Normal
