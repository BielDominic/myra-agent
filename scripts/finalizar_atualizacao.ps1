# Myra - finalizador de atualizacao (Windows, oculto, sem terminal).
#
# Chamado pelo updater (tasks/updater.py) DEPOIS de o codigo novo estar
# aplicado e verificado por hash. O estado da atualizacao fica
# "rebuilding" ate este script escrever o marcador de resultado:
#   1. fecha widget/backend (exe em uso nao pode ser substituido);
#   2. invalida cache WebView/interface (nada de UI velha);
#   3. recompila o widget Tauri (interface embutida no .exe);
#   4. verifica exe presente/regenerado + hash da interface;
#   5. escreve update-result.json (applied) e reabre backend+widget.
# Se qualquer passo falhar: rollback real (script standalone de
# rollback + git reset ao commit anterior), marcador de erro e
# reabertura da versao anterior. Nunca declara aplicado sem verificar.
param(
    [Parameter(Mandatory = $true)][string]$PendingFile
)
$ErrorActionPreference = "Stop"
$pending = Get-Content $PendingFile -Raw | ConvertFrom-Json
$root = [string]$pending.root
$dataDir = [string]$pending.data_dir
$resultFile = [string]$pending.result_file
$exe = Join-Path $root ([string]$pending.exe_rel -replace "/", "\")
$log = Join-Path $dataDir "finalizar-atualizacao.log"
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

function Registar($texto) {
    $linha = (Get-Date).ToString("o") + " " + $texto
    Add-Content -Path $log -Value $linha -Encoding UTF8
}
function Escrever-Json($caminho, $objeto) {
    $json = $objeto | ConvertTo-Json -Depth 6
    [IO.File]::WriteAllText($caminho, $json,
        [Text.UTF8Encoding]::new($false))
}
function Escrever-Resultado($estado, $erro, $exeHash) {
    Escrever-Json $resultFile @{
        state = $estado
        error = $erro
        manifest_hash = [string]$pending.manifest_hash
        frontend_hash = [string]$pending.frontend_hash
        version = [string]$pending.version
        sha = [string]$pending.sha
        exe_path = $exe
        exe_sha256 = $exeHash
        finished_at = (Get-Date).ToString("o")
    }
}
function Parar-Myra {
    Get-Process myra-widget -ErrorAction SilentlyContinue |
        Stop-Process -Force
    $ocupante = Get-NetTCPConnection -LocalPort 8000 -State Listen `
        -ErrorAction SilentlyContinue
    if ($ocupante) {
        foreach ($procId in ($ocupante.OwningProcess | Select-Object -Unique)) {
            $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
            if ($proc -and $proc.ProcessName -match "python|MyraBackend") {
                Stop-Process -Id $procId -Force
            }
        }
    }
    Start-Sleep -Seconds 2
}
function Limpar-Cache {
    $bases = @($dataDir, (Join-Path $env:LOCALAPPDATA "com.myra.widget"),
               (Join-Path $env:LOCALAPPDATA "MYRA"))
    foreach ($base in $bases) {
        foreach ($webview in @((Join-Path $base "EBWebView"), $base)) {
            $default = Join-Path $webview "Default"
            foreach ($nome in @("Cache", "Code Cache", "GPUCache",
                                "ShaderCache", "GrShaderCache", "DawnCache")) {
                $alvo = Join-Path $default $nome
                if (Test-Path $alvo) {
                    Remove-Item $alvo -Recurse -Force -ErrorAction SilentlyContinue
                }
            }
            $sw = Join-Path $default "Service Worker\CacheStorage"
            if (Test-Path $sw) {
                Remove-Item $sw -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    }
    Get-ChildItem $root -Recurse -Directory -Filter "__pycache__" `
        -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notmatch "\\(venv|\.venv|\.git)\\" } |
        ForEach-Object {
            Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
        }
}
function Abrir-Myra {
    try {
        $pythonDir = Split-Path ([string]$pending.python) -Parent
        $backendExe = Join-Path $pythonDir "MyraBackend.exe"
        if (-not (Test-Path $backendExe)) {
            $backendExe = Join-Path $pythonDir "pythonw.exe"
        }
        if (Test-Path $backendExe) {
            Start-Process $backendExe -ArgumentList "agent.py" `
                -WorkingDirectory $root -WindowStyle Hidden `
                -RedirectStandardOutput (Join-Path $dataDir "backend.log") `
                -RedirectStandardError (Join-Path $dataDir "backend-erro.log")
            foreach ($tentativa in 1..30) {
                Start-Sleep -Seconds 1
                try {
                    $null = Invoke-RestMethod -Uri "http://127.0.0.1:8000/" `
                        -Method Get -TimeoutSec 2
                    break
                } catch { }
            }
        }
        $autostart = $true
        try {
            $settings = Get-Content (Join-Path $dataDir "settings.json") `
                -Raw | ConvertFrom-Json
            if ($settings.PSObject.Properties.Name -contains "widget_autostart") {
                $autostart = [bool]$settings.widget_autostart
            }
        } catch { }
        if ($autostart -and (Test-Path $exe)) {
            Start-Process $exe
        }
    } catch {
        Registar "reabertura falhou: $($_.Exception.Message)"
    }
}

# Copia do rollback fora da arvore: um git reset ao commit antigo pode
# apagar o script novo da raiz, mas a copia continua utilizavel.
$rollbackScript = Join-Path $dataDir "rollback_atualizacao.py"
Copy-Item (Join-Path $root "scripts\rollback_atualizacao.py") `
    $rollbackScript -Force

try {
    Registar "finalizar atualizacao $($pending.version) sha=$($pending.sha)"
    Start-Sleep -Seconds 3
    Parar-Myra
    Limpar-Cache
    if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
        throw "cargo (Rust) nao encontrado; sem rebuild a interface velha continuaria"
    }
    Push-Location (Join-Path $root "src-tauri")
    try {
        & cmd.exe /c "cargo build >> `"$log`" 2>&1"
        if ($LASTEXITCODE -ne 0) { throw "cargo build falhou (ver $log)" }
    } finally { Pop-Location }
    if (-not (Test-Path $exe)) {
        throw "build terminou mas $exe nao existe"
    }
    $exeUnix = [DateTimeOffset]::new(
        (Get-Item $exe).LastWriteTimeUtc).ToUnixTimeSeconds()
    if ($exeUnix -lt ([int64]$pending.started_at - 5)) {
        throw "binario nao foi regenerado nesta atualizacao"
    }
    if ($pending.desktop_html_sha256) {
        $desktopHash = (Get-FileHash (Join-Path $root "src\desktop.html") `
            -Algorithm SHA256).Hash.ToLower()
        if ($desktopHash -ne [string]$pending.desktop_html_sha256) {
            throw "hash da interface em disco difere do alvo verificado"
        }
    }
    $exeHash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
    Escrever-Json (Join-Path $dataDir "frontend-build.json") @{
        frontend_hash = [string]$pending.frontend_hash
        manifest_hash = [string]$pending.manifest_hash
        exe = $exe
        exe_sha256 = $exeHash
        built_at = (Get-Date).ToString("o")
    }
    Escrever-Resultado "applied" $null $exeHash
    Registar "aplicado e verificado: exe sha256=$exeHash"
    Abrir-Myra
} catch {
    $erro = $_.Exception.Message
    Registar "FALHA: $erro - a fazer rollback"
    $notaRollback = "rollback concluido"
    try {
        Parar-Myra
        & cmd.exe /c "`"$($pending.python)`" `"$rollbackScript`" --pending `"$PendingFile`" >> `"$log`" 2>&1"
        if ($LASTEXITCODE -ne 0) { throw "script de rollback falhou" }
        if ($pending.before_sha -and (Test-Path (Join-Path $root ".git"))) {
            & cmd.exe /c "git -C `"$root`" reset --hard $($pending.before_sha) >> `"$log`" 2>&1"
            # Repoem sujo/untracked preservado no backup por cima do reset.
            & cmd.exe /c "`"$($pending.python)`" `"$rollbackScript`" --pending `"$PendingFile`" >> `"$log`" 2>&1"
            if ($LASTEXITCODE -ne 0) { throw "rollback apos reset falhou" }
        }
    } catch {
        $notaRollback = "ROLLBACK FALHOU: $($_.Exception.Message); backup em $($pending.backup)"
        Registar $notaRollback
    }
    Escrever-Resultado "error" "$erro ($notaRollback)" $null
    Abrir-Myra
    exit 1
}
