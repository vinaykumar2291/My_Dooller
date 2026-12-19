<#
.SYNOPSIS
    Cross-platform launcher setup for AI Answer Overlay with Demo Mode support.
    Creates Desktop shortcut, optional PATH shim/symlink, and initializes credit system.

.DESCRIPTION
    This script works on Windows (PowerShell 5.1+/7+) and macOS (via pwsh).
    It creates:
      - Windows: Desktop .lnk shortcut, optional user-level .cmd shim in %USERPROFILE%\bin (added to User PATH)
      - macOS:   Desktop .command launcher (clickable), optional symlink in ~/.local/bin (added to ~/.zshrc PATH)
    Also initializes the 10-credit demo mode state file in the user app data directory.

.PARAMETER ProjectPath
    Path to the project directory (default: current directory).
.PARAMETER Mode
    Installation mode: "Shortcut" (default), "Symlink", or "Both".
    - Shortcut: Creates Desktop shortcut/.command launcher
    - Symlink:  Creates CLI shim in user PATH directory
    - Both:     Creates both
.PARAMETER DryRun
    Show what would be done without making changes.
.PARAMETER Force
    Overwrite existing shortcuts/shims without prompting.
.PARAMETER CreditReset
    Reset demo credits to 10 (for testing).

.EXAMPLE
    # Windows (PowerShell 5.1+ or 7+)
    .\setup_ps_link.ps1

    # Windows with custom project path and symlink
    .\setup_ps_link.ps1 -ProjectPath "C:\MyProject" -Mode Both

    # macOS (via pwsh)
    pwsh ./setup_ps_link.ps1

    # Dry run to preview changes
    .\setup_ps_link.ps1 -DryRun

    # Reset demo credits
    .\setup_ps_link.ps1 -CreditReset
#>

[CmdletBinding()]
param (
    [Parameter(Position = 0)]
    [string] $ProjectPath = (Get-Location).Path,

    [ValidateSet('Shortcut', 'Symlink', 'Both')]
    [string] $Mode = 'Shortcut',

    [switch] $DryRun,
    [switch] $Force,
    [switch] $CreditReset
)

# ─── Helpers ──────────────────────────────────────────────────────────────
function Write-Log {
    param([string]$Message, [ValidateSet('Info','Warn','Error')][string]$Level = 'Info')
    $prefix = switch ($Level) { 'Info' { '✅' } 'Warn' { '⚠️' } 'Error' { '❌' } }
    Write-Host "[$Level] $prefix $Message"
}

function Get-OS {
    if ($IsWindows) { return 'Windows' }
    if ($IsMacOS)   { return 'macOS' }
    if ($IsLinux)   { return 'Linux' }
    # Fallback for Windows PowerShell 5.1
    if ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform([System.Runtime.InteropServices.OSPlatform]::Windows)) { return 'Windows' }
    if ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform([System.Runtime.InteropServices.OSPlatform]::OSX)) { return 'macOS' }
    if ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform([System.Runtime.InteropServices.OSPlatform]::Linux)) { return 'Linux' }
    return 'Unknown'
}

function Get-ProjectRoot {
    param([string]$Path)
    $root = Resolve-Path $Path -ErrorAction Stop
    if (-not (Test-Path (Join-Path $root.Path 'main.py'))) {
        Write-Log "main.py not found in $($root.Path). Is this the correct project directory?" -Level Error
        exit 1
    }
    return $root.Path
}

function Get-AppDataDir {
    param([string]$AppName = 'AIAnswerOverlay')
    $os = Get-OS
    if ($os -eq 'Windows') {
        $base = $env:LOCALAPPDATA
        if (-not $base) { $base = $env:APPDATA }
        if (-not $base) { $base = "$env:USERPROFILE\AppData\Local" }
        return Join-Path $base $AppName
    }
    elseif ($os -eq 'macOS') {
        return Join-Path $HOME "Library/Application Support" $AppName
    }
    else {
        $xdg = $env:XDG_DATA_HOME
        if (-not $xdg) { $xdg = "$HOME/.local/share" }
        return Join-Path $xdg $AppName
    }
}

function Get-DesktopDir {
    $os = Get-OS
    if ($os -eq 'Windows') {
        return [Environment]::GetFolderPath('DesktopDirectory')
    }
    elseif ($os -eq 'macOS') {
        return Join-Path $HOME 'Desktop'
    }
    else {
        return Join-Path $HOME 'Desktop'
    }
}

function Get-UserBinDir {
    $os = Get-OS
    if ($os -eq 'Windows') {
        return Join-Path $env:USERPROFILE 'bin'
    }
    else {
        return Join-Path $HOME '.local/bin'
    }
}

function Ensure-Dir {
    param([string]$Path)
    if (-not (Test-Path $Path)) {
        if (-not $DryRun) { New-Item -ItemType Directory -Path $Path -Force | Out-Null }
        Write-Log "Create directory: $Path"
    }
}

# ─── Credit System Initialization ────────────────────────────────────────
function Initialize-CreditSystem {
    param([string]$AppDataDir, [switch]$Reset)
    $creditsFile = Join-Path $AppDataDir 'credits.json'
    Ensure-Dir $AppDataDir

    if ($Reset -or -not (Test-Path $creditsFile)) {
        $state = @{
            total_credits   = 10
            used_credits    = 0
            remaining       = 10
            last_updated    = (Get-Date).ToString('o')
            history         = @()
        }
        if (-not $DryRun) {
            $state | ConvertTo-Json -Depth 4 | Set-Content -Path $creditsFile -Encoding UTF8
        }
        Write-Log "Initialized demo credits: 10/10 at $creditsFile"
    }
    else {
        $existing = Get-Content $creditsFile -Raw | ConvertFrom-Json
        Write-Log "Existing credits found: $($existing.remaining)/$($existing.total_credits) remaining"
        if ($Reset) {
            $existing.used_credits = 0
            $existing.remaining = $existing.total_credits
            $existing.last_updated = (Get-Date).ToString('o')
            $existing.history = @()
            if (-not $DryRun) { $existing | ConvertTo-Json -Depth 4 | Set-Content -Path $creditsFile -Encoding UTF8 }
            Write-Log "Demo credits RESET to 10/10"
        }
    }
}

# ─── Windows Shortcut ────────────────────────────────────────────────────
function New-WindowsShortcut {
    param(
        [string]$ProjectRoot,
        [string]$DesktopDir,
        [switch]$Force
    )
    $shortcutPath = Join-Path $DesktopDir 'AI Answer Overlay.lnk'
    $psExe = (Get-Command pwsh.exe -ErrorAction SilentlyContinue)
    if (-not $psExe) { $psExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue) }
    if (-not $psExe) {
        Write-Log "PowerShell not found (pwsh.exe or powershell.exe)" -Level Error
        return
    }

    $targetArgs = "-NoProfile -ExecutionPolicy Bypass -Command `"cd '$ProjectRoot'; .\run_app.ps1`""
    if ((Test-Path $shortcutPath) -and (-not $Force)) {
        Write-Log "Shortcut exists (use -Force to overwrite): $shortcutPath" -Level Warn
        return
    }
    if ($DryRun) { Write-Log "[DryRun] Would create shortcut: $shortcutPath"; return }

    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $psExe.Source
    $shortcut.Arguments = $targetArgs
    $shortcut.WorkingDirectory = $ProjectRoot
    $shortcut.Description = 'AI Answer Overlay (Demo Mode: 10 credits)'
    $iconPath = Join-Path $ProjectRoot 'assets/icon.ico'
    if (Test-Path $iconPath) { $shortcut.IconLocation = $iconPath }
    $shortcut.Save()
    Write-Log "Created Desktop shortcut: $shortcutPath"
}

# ─── Windows CMD Shim ────────────────────────────────────────────────────
function New-WindowsShim {
    param(
        [string]$ProjectRoot,
        [string]$UserBinDir,
        [switch]$Force
    )
    Ensure-Dir $UserBinDir
    $shimPath = Join-Path $UserBinDir 'ai-overlay.cmd'
    if ((Test-Path $shimPath) -and (-not $Force)) {
        Write-Log "Shim exists (use -Force to overwrite): $shimPath" -Level Warn
        return
    }
    if ($DryRun) { Write-Log "[DryRun] Would create shim: $shimPath"; return }

    $content = @"
@echo off
cd /d "%~dp0\..\$ProjectRoot"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& { .\run_app.ps1 }"
"@
    Set-Content -Path $shimPath -Value $content -Encoding ASCII
    Write-Log "Created CMD shim: $shimPath"

    # Add to User PATH if not already present
    $userPath = [Environment]::GetEnvironmentVariable('PATH', 'User')
    if ($userPath -notlike "*$UserBinDir*") {
        if (-not $DryRun) {
            [Environment]::SetEnvironmentVariable('PATH', "$userPath;$UserBinDir", 'User')
        }
        Write-Log "Added $UserBinDir to User PATH (restart shell to take effect)"
    }
}

# ─── macOS .command Launcher ─────────────────────────────────────────────
function New-MacOSCommandLauncher {
    param(
        [string]$ProjectRoot,
        [string]$DesktopDir,
        [switch]$Force
    )
    $launcherPath = Join-Path $DesktopDir 'AI Answer Overlay.command'
    if (Test-Path $launcherPath -and -not $Force) {
        Write-Log "Launcher exists (use -Force to overwrite): $launcherPath" -Level Warn
        return
    }
    if ($DryRun) { Write-Log "[DryRun] Would create .command launcher: $launcherPath"; return }

    $content = @"
#!/bin/bash
# AI Answer Overlay Launcher (macOS)
cd "$ProjectRoot"
if command -v pwsh &> /dev/null; then
    exec pwsh -NoProfile -ExecutionPolicy Bypass -Command "& { ./run_app.ps1 }"
else
    echo "PowerShell (pwsh) not found."
    echo "Install with: brew install --cask powershell"
    read -p "Press Enter to exit..."
    exit 1
fi
"@
    Set-Content -Path $launcherPath -Value $content -Encoding UTF8
    if (-not $DryRun) { chmod +x $launcherPath }
    Write-Log "Created Desktop .command launcher: $launcherPath"
}

# ─── macOS Symlink ───────────────────────────────────────────────────────
function New-MacOSSymlink {
    param(
        [string]$ProjectRoot,
        [string]$UserBinDir,
        [switch]$Force
    )
    Ensure-Dir $UserBinDir
    $symlinkPath = Join-Path $UserBinDir 'ai-overlay'
    $targetScript = Join-Path $ProjectRoot 'run_app.ps1'

    if (Test-Path $symlinkPath -and -not $Force) {
        Write-Log "Symlink exists (use -Force to overwrite): $symlinkPath" -Level Warn
        return
    }
    if ($DryRun) { Write-Log "[DryRun] Would create symlink: $symlinkPath -> $targetScript"; return }

    # Create a wrapper script that calls pwsh
    $wrapperContent = @"
#!/bin/bash
# AI Answer Overlay CLI wrapper
cd "$ProjectRoot"
exec pwsh -NoProfile -ExecutionPolicy Bypass -Command "& { ./run_app.ps1 }"
"@
    $wrapperPath = Join-Path $UserBinDir 'ai-overlay'
    Set-Content -Path $wrapperPath -Value $wrapperContent -Encoding UTF8
    if (-not $DryRun) { chmod +x $wrapperPath }
    Write-Log "Created CLI wrapper: $wrapperPath"

    # Add to ~/.zshrc PATH if not present
    $zshrc = Join-Path $HOME '.zshrc'
    $pathLine = 'export PATH="$HOME/.local/bin:$PATH"'
    if (Test-Path $zshrc) {
        $content = Get-Content $zshrc -Raw
        if ($content -notlike "*$UserBinDir*") {
            if (-not $DryRun) { Add-Content -Path $zshrc -Value "`n$pathLine" }
            Write-Log "Added $UserBinDir to PATH in ~/.zshrc (run 'source ~/.zshrc')"
        }
    }
}

# ─── Main ────────────────────────────────────────────────────────────────
$os = Get-OS
Write-Log "Detected OS: $os"
Write-Log "Project root: $ProjectPath"

$projectRoot = Get-ProjectRoot $ProjectPath
$appDataDir = Get-AppDataDir
$desktopDir = Get-DesktopDir
$userBinDir = Get-UserBinDir

Write-Log "App data dir: $appDataDir"
Write-Log "Desktop dir:  $desktopDir"
Write-Log "User bin dir: $userBinDir"

# Initialize credit system
Initialize-CreditSystem -AppDataDir $appDataDir -Reset:$CreditReset

# Platform-specific actions
switch ($os) {
    'Windows' {
        if ($Mode -in @('Shortcut', 'Both')) {
            New-WindowsShortcut -ProjectRoot $projectRoot -DesktopDir $desktopDir -Force:$Force
        }
        if ($Mode -in @('Symlink', 'Both')) {
            New-WindowsShim -ProjectRoot $projectRoot -UserBinDir $userBinDir -Force:$Force
        }
    }
    'macOS' {
        if ($Mode -in @('Shortcut', 'Both')) {
            New-MacOSCommandLauncher -ProjectRoot $projectRoot -DesktopDir $desktopDir -Force:$Force
        }
        if ($Mode -in @('Symlink', 'Both')) {
            New-MacOSSymlink -ProjectRoot $projectRoot -UserBinDir $userBinDir -Force:$Force
        }
    }
    default {
        Write-Log "Unsupported OS: $os" -Level Error
        exit 1
    }
}

Write-Log "Setup complete!"
if ($os -eq 'Windows' -and $Mode -in @('Symlink', 'Both')) {
    Write-Log "Note: Restart your terminal/PowerShell for PATH changes to take effect."
}
if ($os -eq 'macOS' -and $Mode -in @('Symlink', 'Both')) {
    Write-Log "Note: Run 'source ~/.zshrc' or restart Terminal for PATH changes to take effect."
}