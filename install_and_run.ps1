<# 
.SYNOPSIS
    Zero-install bootstrap for My_Dooller (AI Answer Overlay).
    Downloads the latest release, sets up a local venv, installs dependencies, and launches the app.
.DESCRIPTION
    Installs to $env:LOCALAPPDATA\My_Dooller preserving any existing .venv and user config/resume data.
    Re-runs safely without deleting your virtual environment or settings.
#>

$ErrorActionPreference = 'Stop'

$installDir = Join-Path $env:LOCALAPPDATA 'My_Dooller'
$venvPy = Join-Path $installDir '.venv\Scripts\pythonw.exe'
$mainPy = Join-Path $installDir 'main.py'

if ((Test-Path $venvPy) -and (Test-Path $mainPy)) {
    Start-Process -FilePath $venvPy -ArgumentList 'main.py' -WorkingDirectory $installDir -WindowStyle Hidden
    Write-Host "Launched My_Dooller instantly." -ForegroundColor Green
    exit 0
}
$repoZipUrl = 'https://github.com/vinaykumar2291/My_Dooller/archive/refs/heads/main.zip'
$zipPath = Join-Path $env:TEMP 'My_Dooller_main.zip'
$extractRoot = Join-Path $env:TEMP 'My_Dooller_extract'

Write-Host "== My_Dooller Installer ==" -ForegroundColor Cyan
Write-Host "Install directory: $installDir"

# 1) Create install directory
if (-not (Test-Path $installDir)) {
    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    Write-Host "Created install directory."
}

# 2) Download repo zip
Write-Host "Downloading latest source..."
try {
    Invoke-WebRequest -Uri $repoZipUrl -OutFile $zipPath -ErrorAction Stop
}
catch {
    Write-Error "Failed to download: $_"
    exit 1
}

# 3) Extract to temp
if (Test-Path $extractRoot) { Remove-Item -Recurse -Force $extractRoot -ErrorAction SilentlyContinue }
Expand-Archive -Path $zipPath -DestinationPath $extractRoot -Force
$srcDir = Get-ChildItem $extractRoot -Directory | Select-Object -First 1
if (-not $srcDir) {
    Write-Error "Could not find extracted source folder."
    exit 1
}
Write-Host "Extracted to: $($srcDir.FullName)"

# 4) Sync files: copy everything except .venv, .pytest_cache, __pycache__, build, dist, *.egg-info, .git
Write-Host "Syncing project files (preserving .venv and user data)..."
$excludePatterns = @(
    '.venv*', '.pytest_cache', '__pycache__', 'build', 'dist', '*.egg-info', '.git',
    '*.pyc', '*.pyo', '*.pyd', '.coverage', 'htmlcov', '.tox', '.mypy_cache',
    'node_modules', '.vs', '*.log', '*.tmp', '*.temp'
)

$files = Get-ChildItem $srcDir.FullName -Recurse -File | Where-Object {
    $rel = $_.FullName.Substring($srcDir.FullName.Length + 1)
    -not ($excludePatterns | Where-Object { $rel -like $_ })
}

foreach ($file in $files) {
    $rel = $file.FullName.Substring($srcDir.FullName.Length + 1)
    $dest = Join-Path $installDir $rel
    $destDir = Split-Path $dest -Parent
    if (-not (Test-Path $destDir)) { New-Item -ItemType Directory -Path $destDir -Force | Out-Null }
    Copy-Item $file.FullName -Destination $dest -Force -ErrorAction SilentlyContinue
}
Write-Host "Project files updated."

# 5) Ensure .venv exists and dependencies installed
$venvPy = Join-Path $installDir '.venv\Scripts\pythonw.exe'
$venvPip = Join-Path $installDir '.venv\Scripts\pip.exe'
$reqFile = Join-Path $installDir 'requirements.txt'

if (-not (Test-Path $venvPy)) {
    Write-Host "Creating virtual environment..."
    $sysPy = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $sysPy) {
        $sysPy = Get-Command python3.exe -ErrorAction SilentlyContinue
    }
    if (-not $sysPy) {
        Write-Error "Python not found on PATH. Install Python 3.10+ and ensure 'python' is available."
        exit 1
    }
    & $sysPy.Source -m venv "$installDir\.venv"
    Write-Host "Virtual environment created."
}

if (Test-Path $reqFile) {
    Write-Host "Installing/updating dependencies..."
    & $venvPip install --quiet -r $reqFile
    Write-Host "Dependencies ready."
}

# 6) Launch app silently in background
Write-Host "Launching AI Answer Overlay..."
$proc = Start-Process -FilePath $venvPy -ArgumentList "main.py" -WorkingDirectory $installDir -WindowStyle Hidden -PassThru
Write-Host "Started (PID $($proc.Id)). The app runs in the system tray."
Write-Host "Press Alt+1 to capture and solve MCQs."

# Cleanup temp
Remove-Item -Recurse -Force $zipPath, $extractRoot -ErrorAction SilentlyContinue