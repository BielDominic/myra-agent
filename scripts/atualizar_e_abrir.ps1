# Myra - atualizar e abrir a interface ATUALIZADA (Windows, um clique).
#
# Por que este script existe: a interface do widget fica EMBUTIDA no
# executavel Tauri (src-tauri/target/debug/myra-widget.exe). So dar
# "git pull" e abrir o .exe antigo mostra a interface VELHA. Este fluxo:
#   1. guarda alteracoes locais (git stash) - nada se perde;
#   2. baixa a main (git pull --ff-only); alteracoes ficam no stash;
#   3. instala/atualiza dependencias Python;
#   4. RECOMPILA o widget se src/ ou src-tauri/ mudaram depois do .exe;
#   5. para backend/widget antigos, sobe os novos e espera o backend
#      responder, mostrando o commit aberto para conferir.
#
# Uso: duplo clique em ATUALIZAR-E-ABRIR.bat (raiz) ou:
#   powershell -ExecutionPolicy Bypass -File scripts\atualizar_e_abrir.ps1
# Opcoes: -SemPull (so abrir) -ForcarRebuild -SemWidget
param(
    [switch]$SemPull,
    [switch]$ForcarRebuild,
    [switch]$SemWidget
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

function Passo($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Falha($texto) {
    Write-Host "`nERRO: $texto" -ForegroundColor Red
    Write-Host "Nada foi apagado. Corrija o ponto acima e rode de novo." -ForegroundColor Yellow
    exit 1
}

# ---------- 1. Atualizar codigo sem perder alteracoes locais ----------
$stashFeito = $false
if (-not $SemPull) {
    Passo "Atualizando o codigo (main) sem perder suas alteracoes locais"
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Falha "git nao encontrado. Instale em https://git-scm.com e rode de novo."
    }
    $branchAntes = (git rev-parse --abbrev-ref HEAD).Trim()
    $sujo = git status --porcelain
    if ($sujo) {
        $rotulo = "myra-auto-" + (Get-Date -Format "yyyyMMdd-HHmmss")
        git stash push --include-untracked -m $rotulo | Out-Null
        if ($LASTEXITCODE -ne 0) { Falha "nao consegui guardar suas alteracoes (git stash). Nada foi alterado." }
        $stashFeito = $true
        Write-Host "  Suas alteracoes locais foram preservadas no stash '$rotulo' (nao reaplicadas por cima da versao nova)."
    }
    git fetch origin
    if ($LASTEXITCODE -ne 0) { Falha "git fetch falhou (sem internet?). Suas alteracoes estao guardadas no stash." }
    git checkout main
    if ($LASTEXITCODE -ne 0) { Falha "nao consegui mudar para a branch main." }
    git pull --ff-only origin main
    if ($LASTEXITCODE -ne 0) {
        # Historico divergiu: preserva em branch de backup e aplica a
        # main oficial. Nunca aborta pedindo commit/stash manual.
        $backup = "myra-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss")
        git branch $backup HEAD 2>$null | Out-Null
        Write-Host "  Historico local preservado na branch '$backup'; aplicando a main oficial."
        git reset --hard origin/main
        if ($LASTEXITCODE -ne 0) { Falha "nao consegui aplicar a main oficial. Backup em '$backup' e no stash." }
    }
    # Stash NAO e reaplicado: reaplicar arquivos gerados (icones,
    # Cargo.lock) por cima da versao nova era o que revertia o update.
    if ($stashFeito) { Write-Host "  Backup das alteracoes locais: git stash list (rotulo myra-auto-*)." }
    $commit = (git rev-parse --short HEAD).Trim()
    Write-Host "  Codigo na main, commit $commit." -ForegroundColor Green
}

# ---------- 2. Dependencias Python ----------
Passo "Conferindo dependencias Python"
$python = $null
foreach ($candidato in @("$root\venv\Scripts\python.exe", "$root\.venv\Scripts\python.exe")) {
    if (Test-Path $candidato) { $python = $candidato; break }
}
if (-not $python) {
    # Auto-reparo: cria o ambiente sozinho em vez de falhar.
    Write-Host "  Ambiente venv/.venv nao encontrado; criando venv automaticamente..."
    $pyBase = Get-Command py -ErrorAction SilentlyContinue
    if ($pyBase) { & py -3 -m venv "$root\venv" } else { & python -m venv "$root\venv" }
    if (Test-Path "$root\venv\Scripts\python.exe") { $python = "$root\venv\Scripts\python.exe" }
    else { Falha "nao consegui criar o ambiente Python. Instale o Python e tente de novo." }
}
& $python -m pip install -q -r "$root\requirements\requirements-core.txt"
if ($LASTEXITCODE -ne 0) { Falha "pip install falhou. Veja o erro acima (internet?)." }
Write-Host "  Dependencias OK ($python)." -ForegroundColor Green

# ---------- 3. Recompilar widget se a interface mudou ----------
$widgetExe = "$root\src-tauri\target\debug\myra-widget.exe"
if (-not $SemWidget) {
    Passo "Conferindo se o widget precisa recompilar (interface embutida no .exe)"
    # Logo fixa versionada (assets/brand/): nada e gerado aqui; os
    # icones em src-tauri\icons entram na deteccao de rebuild abaixo.
    $precisaRebuild = $ForcarRebuild -or (-not (Test-Path $widgetExe))
    if (-not $precisaRebuild) {
        $exeData = (Get-Item $widgetExe).LastWriteTime
        $maisNovo = Get-ChildItem "$root\src", "$root\src-tauri\src", "$root\src-tauri\tauri.conf.json", "$root\src-tauri\icons" -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -gt $exeData } | Select-Object -First 1
        if ($maisNovo) {
            Write-Host "  Interface mudou depois do .exe ($($maisNovo.Name)). Recompilando..."
            $precisaRebuild = $true
        } else {
            Write-Host "  Widget ja esta atualizado (nenhum arquivo de interface mais novo que o .exe)."
        }
    }
    if ($precisaRebuild) {
        if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
            Falha "cargo (Rust) nao encontrado e o widget precisa recompilar para mostrar a interface nova. Instale em https://rustup.rs e rode de novo. Sem isso, abrir o .exe antigo mostraria a interface VELHA."
        }
        # Icone oficial M prateado/preto em todos os tamanhos, gerado
        # localmente (binarios nao publicam pelo conector).
        # Fecha o widget antes: .exe em uso nao pode ser substituido.
        Get-Process myra-widget -ErrorAction SilentlyContinue | Stop-Process -Force
        Start-Sleep -Seconds 1
        Push-Location "$root\src-tauri"
        try {
            cargo build
            if ($LASTEXITCODE -ne 0) { Falha "cargo build falhou. Veja o erro acima; o widget antigo NAO foi aberto." }
        } finally { Pop-Location }
        if (-not (Test-Path $widgetExe)) { Falha "build terminou mas $widgetExe nao existe." }
        $hashFrontend = (Get-FileHash "$root\src\desktop.html" -Algorithm SHA256).Hash
        $estadoDir = Join-Path $env:LOCALAPPDATA "MYRA"
        New-Item -ItemType Directory -Force -Path $estadoDir | Out-Null
        @{ frontend_hash = $hashFrontend; exe = $widgetExe; built_at = (Get-Date).ToString("o") } |
            ConvertTo-Json | Set-Content (Join-Path $estadoDir "frontend-build.json") -Encoding UTF8
        Write-Host "  Widget recompilado com a interface atual (hash $hashFrontend)." -ForegroundColor Green
    }
}

# ---------- 3b. Invalidar cache de interface/bytecode ----------
# Sem isto o WebView pode servir a UI velha mesmo com codigo/exe novos.
Passo "Invalidando cache da interface (WebView) e bytecode"
foreach ($base in @((Join-Path $env:LOCALAPPDATA "com.myra.widget"),
                    (Join-Path $env:LOCALAPPDATA "MYRA"))) {
    foreach ($webview in @((Join-Path $base "EBWebView"), $base)) {
        $default = Join-Path $webview "Default"
        foreach ($nome in @("Cache", "Code Cache", "GPUCache", "ShaderCache")) {
            $alvo = Join-Path $default $nome
            if (Test-Path $alvo) { Remove-Item $alvo -Recurse -Force -ErrorAction SilentlyContinue }
        }
        $sw = Join-Path $default "Service Worker\CacheStorage"
        if (Test-Path $sw) { Remove-Item $sw -Recurse -Force -ErrorAction SilentlyContinue }
    }
}
Get-ChildItem $root -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch "\\(venv|\.venv|\.git)\\" } |
    ForEach-Object { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }

# ---------- 4. Parar antigos e subir backend + widget ----------
Passo "Parando Myra antiga e subindo a nova"
Get-Process myra-widget -ErrorAction SilentlyContinue | Stop-Process -Force
$ocupante = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($ocupante) {
    foreach ($procId in ($ocupante.OwningProcess | Select-Object -Unique)) {
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc -and $proc.ProcessName -match "python|MyraBackend") {
            Stop-Process -Id $procId -Force
            Write-Host "  Backend antigo parado (porta 8000)."
        } elseif ($proc) {
            Falha "a porta 8000 esta ocupada por '$($proc.ProcessName)', que nao e o backend da Myra. Feche esse programa e rode de novo."
        }
    }
    Start-Sleep -Seconds 2
}

$logDir = Join-Path $env:LOCALAPPDATA "MYRA"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logBackend = Join-Path $logDir "backend.log"
# Backend com identidade MYRA (nunca icone/nome Python na barra de tarefas):
# copia do pythonw do venv como MyraBackend.exe, refrescada a cada update.
$backendExe = Join-Path (Split-Path $python -Parent) "MyraBackend.exe"
$pythonw = Join-Path (Split-Path $python -Parent) "pythonw.exe"
if ((Test-Path $pythonw) -and -not (Test-Path $backendExe)) { Copy-Item $pythonw $backendExe -Force }
if (Test-Path $backendExe) { & $pythonw (Join-Path $Root "scripts\embed_icon.py") $backendExe (Join-Path $Root "src-tauri\icons\icon.ico") | Out-Null } else { Falha "pythonw.exe nao encontrado: sem ele o backend abriria um terminal visivel." }
Start-Process $backendExe -ArgumentList "agent.py" -WorkingDirectory $root `
    -WindowStyle Hidden -RedirectStandardOutput $logBackend `
    -RedirectStandardError (Join-Path $logDir "backend-erro.log")

$backendOk = $false
foreach ($tentativa in 1..30) {
    Start-Sleep -Seconds 1
    try {
        $null = Invoke-RestMethod -Uri "http://127.0.0.1:8000/" -Method Get -TimeoutSec 2
        $backendOk = $true; break
    } catch { }
}
if (-not $backendOk) {
    Falha "o backend nao respondeu em 30s. Veja o log em $logBackend e o erro em $(Join-Path $logDir 'backend-erro.log')."
}
Write-Host "  Backend respondendo em http://127.0.0.1:8000" -ForegroundColor Green

# Widget abre automaticamente por padrao; configuravel nas
# Configuracoes do widget (settings.json widget_autostart=false).
# MYRA_WIDGET=1 forca abrir; -SemWidget forca nao abrir.
$autostartWidget = $true
try {
    $settingsPath = Join-Path $env:LOCALAPPDATA "MYRA\settings.json"
    if ($env:MYRA_DATA_DIR) { $settingsPath = Join-Path $env:MYRA_DATA_DIR "settings.json" }
    if (Test-Path $settingsPath) {
        $cfg = Get-Content $settingsPath -Raw | ConvertFrom-Json
        if ($cfg.PSObject.Properties.Name -contains "widget_autostart") {
            $autostartWidget = [bool]$cfg.widget_autostart
        }
    }
} catch { }
if ($env:MYRA_WIDGET -eq "1") { $autostartWidget = $true }
if (-not $SemWidget -and $autostartWidget) {
    Start-Process $widgetExe
    Start-Sleep -Seconds 2
    if (-not (Get-Process myra-widget -ErrorAction SilentlyContinue)) {
        Falha "o widget abriu e fechou. Rode $widgetExe pelo terminal para ver o erro."
    }
    Write-Host "  Widget aberto automaticamente (interface recompilada/atual)." -ForegroundColor Green
} elseif (-not $SemWidget) {
    Write-Host "  Widget nao aberto: abertura automatica desligada nas Configuracoes. Para abrir agora: `$env:MYRA_WIDGET='1'; .\ATUALIZAR-E-ABRIR.bat" -ForegroundColor Yellow
}

$commitFinal = ""
try { $commitFinal = (git rev-parse --short HEAD).Trim() } catch { }
& "$PSScriptRoot\reparar-atalhos-windows.ps1" -LimparCacheIcones | Out-Null
Write-Host "`nMYRA ATUALIZADA E ABERTA (commit $commitFinal). Se a interface parecer antiga, feche tudo e rode este script de novo." -ForegroundColor Green
