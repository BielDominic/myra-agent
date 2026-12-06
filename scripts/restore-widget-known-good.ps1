[CmdletBinding()]
param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\MYRA'),
    [switch]$SkipLaunch
)

$ErrorActionPreference = 'Stop'
$SnapshotRoot = Join-Path $ProjectRoot 'recovery\widget-known-good-2026-12-06'
$Files = @(
    'src\index.html',
    'src\main.js',
    'src\style.css',
    'src\components\ui\myra-ui.css',
    'src\components\ui\myra-ui.js',
    'src\tauri-widget.js',
    'src\features.js',
    'src\features-vida.js',
    'src\widget-transparency-fix.css',
    'src\overlay.html',
    'src\overlay.css',
    'src\overlay.js',
    'src\assets\myra-mark.svg',
    'src-tauri\tauri.conf.json',
    'src-tauri\src\lib.rs',
    'src-tauri\Cargo.toml',
    'src-tauri\Cargo.lock',
    'src-tauri\build.rs'
)
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$LocalBackup = Join-Path $ProjectRoot "_restore-backups\widget-before-restore-$Stamp"
$BuiltExe = Join-Path $ProjectRoot 'src-tauri\target\release\myra-widget.exe'
$InstalledExe = Join-Path $InstallDir 'myra-widget.exe'
$IconSnapshot = Join-Path $SnapshotRoot 'src\assets\myra-app-icon.png.base64'
$IconTarget = Join-Path $ProjectRoot 'src\assets\myra-app-icon.png'

if (-not (Test-Path $ProjectRoot)) { throw "Project folder not found: $ProjectRoot" }
foreach ($Relative in $Files) {
    $SnapshotFile = Join-Path $SnapshotRoot $Relative
    if (-not (Test-Path $SnapshotFile)) { throw "Snapshot file missing: $SnapshotFile" }
}
if (-not (Test-Path $IconSnapshot)) { throw "Snapshot icon missing: $IconSnapshot" }
if (-not (Test-Path (Split-Path -Parent $InstalledExe))) {
    throw "MYRA install folder not found: $InstallDir. Pass -InstallDir with the correct folder."
}

New-Item -ItemType Directory -Force -Path $LocalBackup | Out-Null
$Restored = @()
$ExeReplaced = $false
try {
    foreach ($Relative in $Files) {
        $Target = Join-Path $ProjectRoot $Relative
        $SnapshotFile = Join-Path $SnapshotRoot $Relative
        $BackupFile = Join-Path $LocalBackup $Relative
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $BackupFile) | Out-Null
        if (Test-Path $Target) { Copy-Item -LiteralPath $Target -Destination $BackupFile -Force }
        Copy-Item -LiteralPath $SnapshotFile -Destination $Target -Force
        $Restored += $Relative
    }

    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $IconTarget) | Out-Null
    if (Test-Path $IconTarget) {
        Copy-Item -LiteralPath $IconTarget -Destination (Join-Path $LocalBackup 'src\assets\myra-app-icon.png') -Force
    }
    $IconBytes = [Convert]::FromBase64String((Get-Content -LiteralPath $IconSnapshot -Raw).Trim())
    [IO.File]::WriteAllBytes($IconTarget, $IconBytes)

    Push-Location (Join-Path $ProjectRoot 'src-tauri')
    try {
        cargo build --release
        if ($LASTEXITCODE -ne 0) { throw "cargo build --release failed with exit code $LASTEXITCODE" }
    }
    finally { Pop-Location }

    if (-not (Test-Path $BuiltExe)) { throw "Build completed but executable was not found: $BuiltExe" }

    if (Test-Path $InstalledExe) {
        Copy-Item -LiteralPath $InstalledExe -Destination (Join-Path $LocalBackup 'myra-widget.exe') -Force
    }
    Get-Process -Name 'myra-widget' -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 2
    Copy-Item -LiteralPath $BuiltExe -Destination $InstalledExe -Force
    $ExeReplaced = $true

    if (-not $SkipLaunch) {
        Start-Process -FilePath $InstalledExe | Out-Null
        Start-Sleep -Seconds 3
        $Widget = Get-Process -Name 'myra-widget' -ErrorAction SilentlyContinue |
            Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
        if (-not $Widget) { throw 'The restored executable was copied, but the widget did not expose a window after launch.' }
        Write-Host "MYRA widget restored and running. PID=$($Widget.Id)" -ForegroundColor Green
    }
    else {
        Write-Host 'MYRA widget restored. Launch was skipped as requested.' -ForegroundColor Green
    }
    Write-Host "Pre-restore files and executable backup: $LocalBackup"
}
catch {
    foreach ($Relative in $Restored) {
        $Target = Join-Path $ProjectRoot $Relative
        $BackupFile = Join-Path $LocalBackup $Relative
        if (Test-Path $BackupFile) { Copy-Item -LiteralPath $BackupFile -Destination $Target -Force }
    }
    $OldIcon = Join-Path $LocalBackup 'src\assets\myra-app-icon.png'
    if (Test-Path $OldIcon) { Copy-Item -LiteralPath $OldIcon -Destination $IconTarget -Force }
    $OldExe = Join-Path $LocalBackup 'myra-widget.exe'
    if ($ExeReplaced -and (Test-Path $OldExe)) {
        Copy-Item -LiteralPath $OldExe -Destination $InstalledExe -Force
    }
    throw
}
