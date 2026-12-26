<#
.SYNOPSIS
    Fast standalone launcher for AI Answer Overlay (Windows).
    Downloads the single pre-built AIAnswerOverlay.exe from GitHub Releases
    (no Python, no virtual environment, no source folder needed) and launches it.
#>

$ErrorActionPreference = 'Stop'

# Ensure TLS 1.2 for older Windows PowerShell 5.1 setups
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$repo = 'vinaykumar2291/My_Dooller'
$assetName = 'AIAnswerOverlay.exe'
$releaseApiUrl = "https://api.github.com/repos/$repo/releases/latest"
$directDownloadUrl = "https://github.com/$repo/releases/latest/download/$assetName"

$installDir = Join-Path $env:LOCALAPPDATA 'AIAnswerOverlay'
$exePath = Join-Path $installDir $assetName
$versionFile = Join-Path $installDir 'release_tag.txt'

if (-not (Test-Path $installDir)) {
    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
}

$localTag = ''
if (Test-Path $versionFile) {
    $localTag = (Get-Content -Path $versionFile -Raw -ErrorAction SilentlyContinue).Trim()
}

$remoteTag = ''
$downloadUrl = $directDownloadUrl
try {
    $rel = Invoke-RestMethod -Uri $releaseApiUrl -Headers @{ 'User-Agent' = 'AIAnswerOverlay-Launcher' } -TimeoutSec 5
    if ($rel -and $rel.tag_name) {
        $remoteTag = [string]$rel.tag_name
    }
    if ($rel -and $rel.assets) {
        $asset = $rel.assets | Where-Object { $_.name -eq $assetName } | Select-Object -First 1
        if ($asset -and $asset.browser_download_url) {
            $downloadUrl = [string]$asset.browser_download_url
        }
    }
}
catch {
    # Offline or GitHub API rate-limited: fall back to cached EXE or direct download URL.
}

$needsDownload = (-not (Test-Path $exePath)) -or ($remoteTag -and $remoteTag -ne $localTag)

if ($needsDownload) {
    # If an older copy is already running, stop it before replacing the EXE.
    $running = Get-Process -Name 'AIAnswerOverlay' -ErrorAction SilentlyContinue
    if ($running) {
        $running | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 400
    }

    $tmpPath = "$exePath.download"
    Write-Host "Downloading $assetName..." -ForegroundColor Cyan
    try {
        $prevProgress = $ProgressPreference
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -Uri $downloadUrl -OutFile $tmpPath -UseBasicParsing -ErrorAction Stop
        $ProgressPreference = $prevProgress

        if (-not (Test-Path $tmpPath) -or (Get-Item $tmpPath).Length -lt 1048576) {
            throw "Downloaded file is missing or unexpectedly small."
        }
        Move-Item -Path $tmpPath -Destination $exePath -Force
        if ($remoteTag) {
            Set-Content -Path $versionFile -Value $remoteTag -NoNewline -Encoding UTF8
        }
        Write-Host "Ready ($exePath)." -ForegroundColor Green
    }
    catch {
        if (Test-Path $tmpPath) { Remove-Item -Path $tmpPath -Force -ErrorAction SilentlyContinue }
        if (Test-Path $exePath) {
            Write-Warning "Update check failed ($_). Launching cached version."
        }
        else {
            Write-Error "Failed to download $assetName from $downloadUrl.`nMake sure a GitHub Release with '$assetName' is published on https://github.com/$repo/releases"
            exit 1
        }
    }
}

Start-Process -FilePath $exePath -WorkingDirectory $installDir
Write-Host "Launched AIAnswerOverlay." -ForegroundColor Green
