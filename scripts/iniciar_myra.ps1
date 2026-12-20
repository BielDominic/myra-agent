# MYRA - backend OCULTO (sem terminal visivel): pythonw/MyraBackend
# em segundo plano, logs em %LOCALAPPDATA%\MYRA. Nunca python em primeiro plano
# em primeiro plano (abriria um terminal preso ao backend).
$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$port = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($port) { Stop-Process -Id $port.OwningProcess -Force -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2 }
$pythonw = $null
foreach ($c in @("$root\venv\Scripts\pythonw.exe", "$root\.venv\Scripts\pythonw.exe")) {
    if (Test-Path $c) { $pythonw = $c; break }
}
if (-not $pythonw) { throw "pythonw.exe nao encontrado no venv; rode ATUALIZAR-E-ABRIR.bat." }
$backendExe = Join-Path (Split-Path $pythonw -Parent) "MyraBackend.exe"
if (-not (Test-Path $backendExe)) { Copy-Item $pythonw $backendExe -Force }
# Embute o icone oficial (recopiar pythonw traria o icone Python de volta)
& $pythonw (Join-Path $root "scripts\embed_icon.py") $backendExe (Join-Path $root "src-tauri\icons\icon.ico") | Out-Null
$logDir = Join-Path $env:LOCALAPPDATA "MYRA"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
Start-Process $backendExe -ArgumentList "agent.py" -WorkingDirectory $root `
    -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir "backend.log") `
    -RedirectStandardError (Join-Path $logDir "backend-erro.log")
