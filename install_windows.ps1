#Requires -Version 5.1
<#
.SYNOPSIS
    Install viral-product-mashup skill on Windows for Antigravity, Codex, or Claude Code.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Target all
#>
param(
    [ValidateSet("antigravity", "codex", "claude", "all")]
    [string]$Target = "antigravity"
)

$ErrorActionPreference = "Stop"
$SourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path

$Targets = @{
    "antigravity" = Join-Path $env:USERPROFILE ".gemini\config\skills\viral-product-mashup"
    "codex"       = Join-Path $env:USERPROFILE ".codex\skills\viral-product-mashup"
    "claude"      = Join-Path $env:USERPROFILE ".claude\skills\viral-product-mashup"
}

$Selected = if ($Target -eq "all") { @("antigravity", "codex", "claude") } else { @($Target) }

foreach ($name in $Selected) {
    $dest = $Targets[$name]
    if (-not (Test-Path $dest)) {
        New-Item -ItemType Directory -Path $dest -Force | Out-Null
    }
    Copy-Item -Path (Join-Path $SourceDir "SKILL.md") -Destination (Join-Path $dest "SKILL.md") -Force
    Copy-Item -Path (Join-Path $SourceDir "README.md") -Destination (Join-Path $dest "README.md") -Force
    $destScripts = Join-Path $dest "scripts"
    if (Test-Path $destScripts) {
        Remove-Item -Path $destScripts -Recurse -Force
    }
    Copy-Item -Path (Join-Path $SourceDir "scripts") -Destination $destScripts -Recurse -Force
    Write-Host "[OK] Installed viral-product-mashup for $name -> $dest" -ForegroundColor Green
}

Write-Host "`n--- Checking Windows Environment ---" -ForegroundColor Cyan

$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) { $pyCmd = Get-Command py -ErrorAction SilentlyContinue }
if ($pyCmd) {
    Write-Host "[OK] Python found: $($pyCmd.Source)" -ForegroundColor Green
} else {
    Write-Host "[WARN] Python 3 not found. Install via: winget install Python.Python.3.12" -ForegroundColor Yellow
}

$ffmpegCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
if ($ffmpegCmd) {
    Write-Host "[OK] ffmpeg found: $($ffmpegCmd.Source)" -ForegroundColor Green
} else {
    Write-Host "[WARN] ffmpeg not found. Install via: winget install Gyan.FFmpeg" -ForegroundColor Yellow
    Write-Host "       (Restart terminal / AI client after installing ffmpeg so PATH updates.)" -ForegroundColor Yellow
}

$capcutCmd = Get-Command capcut -ErrorAction SilentlyContinue
if ($capcutCmd) {
    Write-Host "[OK] capcut-cli found: $($capcutCmd.Source)" -ForegroundColor Green
} else {
    Write-Host "[INFO] Optional: install capcut-cli (`npm install -g capcut-cli`) for extra JianYing/CapCut CLI editing." -ForegroundColor Gray
}
