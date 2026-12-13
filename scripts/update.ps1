# Atualizacao manual equivalente ao botao da interface: delega no
# updater total (tasks/updater.py) — SHA fixo verificado, substituicao
# de 100% do codigo com manifest/hash, dados/config/segredos
# preservados, dependencias, cache invalidado, rebuild verificado e
# rollback real se qualquer passo falhar. Nada de pull parcial aqui:
# era assim que codigo novo ficava misturado com interface velha.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$python = $null
foreach ($candidato in @("$root\venv\Scripts\python.exe",
                         "$root\.venv\Scripts\python.exe")) {
    if (Test-Path $candidato) { $python = $candidato; break }
}
if (-not $python) {
    Write-Host "ERRO: venv nao encontrado. Rode ATUALIZAR-E-ABRIR.bat uma vez (cria o ambiente e atualiza)." -ForegroundColor Red
    exit 1
}
& $python -c "import json; from tasks import updater; print(json.dumps(updater.apply(True), ensure_ascii=False, indent=2))"
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERRO: updater falhou; veja a mensagem acima (rollback incluido)." -ForegroundColor Red
    exit 1
}
Write-Host "Atualizacao processada pelo updater total (estado acima; 'rebuilding' conclui no finalizador e reabre sozinha)."
