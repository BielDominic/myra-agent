# Setup robusto da Myra (Windows). Uso: .\setup.ps1 [-Vision]
param([switch]$Vision)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Python não encontrado no PATH." }
if (-not (Test-Path .\venv\Scripts\python.exe)) { python -m venv venv }
$req = if ($Vision) { "requirements/requirements-vision.txt" } else { "requirements/requirements-core.txt" }
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r $req
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Write-Warning "Ollama não encontrado: instale e baixe o modelo configurado." }
Write-Host "Setup concluído. Inicie com .\scripts\iniciar_myra.ps1 e abra o widget; a hey_myra fica no botão hey_myra."
