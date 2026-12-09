# Atualização com rollback: guarda o commit atual antes do pull.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$before = git rev-parse HEAD
$before | Set-Content .myra-rollback-commit
git pull --ff-only
.\venv\Scripts\python.exe -m pip install -r requirements-core.txt
Write-Host "Atualizado. Rollback: git reset --hard $before (e reinstale requirements-core.txt)."
