# RECUPERAR-MYRA.ps1 - saida unica de versao antiga (ex.: 0.26.24) cujo
# botao de atualizar abortava por alteracoes locais nao commitadas.
# Nao exige commit/stash manual: preserva tudo automaticamente em stash
# nomeado + branch de backup, aplica a main oficial, verifica a versao
# e abre a Myra atualizada. Dados/configuracoes (fora do codigo) ficam.
# Uso: salve este arquivo em C:\computer-agent e rode:
#   powershell -ExecutionPolicy Bypass -File .\RECUPERAR-MYRA.ps1
param([string]$Pasta = "")
$ErrorActionPreference = "Stop"
if (-not $Pasta) {
    foreach ($c in @($PSScriptRoot, "C:\computer-agent", (Get-Location).Path)) {
        if ($c -and (Test-Path (Join-Path $c ".git"))) { $Pasta = $c; break }
    }
}
if (-not $Pasta -or -not (Test-Path (Join-Path $Pasta ".git"))) {
    Write-Host "ERRO: nao achei a pasta da Myra com .git. Rode com -Pasta C:\computer-agent" -ForegroundColor Red; exit 1
}
Set-Location $Pasta
$carimbo = Get-Date -Format "yyyyMMdd-HHmmss"
Write-Host "==> Recuperando a Myra em $Pasta (nada sera apagado)" -ForegroundColor Cyan
$sujo = git status --porcelain
if ($sujo) {
    $rotulo = "myra-recuperacao-$carimbo"
    git stash push --include-untracked -m $rotulo | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Host "ERRO ao preservar alteracoes; nada foi alterado." -ForegroundColor Red; exit 1 }
    Write-Host "  Alteracoes locais preservadas no stash '$rotulo' (git stash list)."
}
$backupBranch = "myra-backup-$carimbo"
git branch $backupBranch HEAD 2>$null | Out-Null
Write-Host "  Historico local preservado na branch '$backupBranch'."
git fetch origin main
if ($LASTEXITCODE -ne 0) { Write-Host "ERRO: sem internet/GitHub. Tente de novo; nada foi perdido." -ForegroundColor Red; exit 1 }
git checkout main
if ($LASTEXITCODE -ne 0) { git checkout -b main origin/main }
$alvoSha = (git rev-parse origin/main).Trim()
Write-Host "  Commit alvo fixo: $alvoSha"
git reset --hard $alvoSha
if ($LASTEXITCODE -ne 0) { Write-Host "ERRO ao aplicar a main oficial." -ForegroundColor Red; exit 1 }
$versao = (Select-String -Path "tasks\version.py" -Pattern 'VERSION\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
Write-Host "  Codigo oficial aplicado. Versao no disco: $versao" -ForegroundColor Green
Write-Host "==> Abrindo a Myra atualizada (recompila se preciso)..."
& powershell.exe -ExecutionPolicy Bypass -File (Join-Path $Pasta "scripts\atualizar_e_abrir.ps1") -SemPull
if ($LASTEXITCODE -ne 0) { Write-Host "Codigo atualizado para $versao, mas abrir falhou. Rode ATUALIZAR-E-ABRIR.bat." -ForegroundColor Yellow; exit 1 }
Write-Host "MYRA RECUPERADA E ABERTA na versao $versao. Backup: stash myra-recuperacao-$carimbo / branch $backupBranch." -ForegroundColor Green
