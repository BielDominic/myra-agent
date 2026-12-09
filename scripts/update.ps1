# Atualizacao com rollback: guarda o commit atual antes do pull.
# (O botao de atualizacao na interface faz o mesmo fluxo com progresso;
# este script e o caminho manual equivalente.)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$before = git rev-parse HEAD
$before | Set-Content (Join-Path $env:LOCALAPPDATA "MYRA\rollback-commit.txt") -ErrorAction SilentlyContinue
git pull --ff-only
.\venv\Scripts\python.exe -m pip install -r requirements/requirements-core.txt
Write-Host "Atualizado. Rollback: git reset --hard $before (e reinstale requirements/requirements-core.txt)."
