param(
    [switch]$Restart
)

$ErrorActionPreference = "Stop"

$llama = "C:\Users\Administrator\AppData\Local\Microsoft\WinGet\Packages\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-server.exe"
$modelo = "C:\computer-agent\llm-eyes\models\Qwen3.5-0.8B-UD-Q4_K_XL.gguf"
$mmproj = "C:\computer-agent\llm-eyes\models\mmproj-F16.gguf"
$porta = 8081

Write-Host "`n[1/3] Verificando arquivos..." -ForegroundColor Cyan
foreach ($arquivo in @($llama, $modelo, $mmproj)) {
    if (-not (Test-Path $arquivo -PathType Leaf)) {
        throw "Arquivo necessario nao encontrado: $arquivo"
    }
}
Write-Host "  OK - llama-server, modelo e mmproj presentes" -ForegroundColor Green

Write-Host "`n[2/3] Verificando porta $porta..." -ForegroundColor Cyan
$listener = Get-NetTCPConnection -LocalPort $porta -State Listen -ErrorAction SilentlyContinue |
    Select-Object -First 1

if ($listener) {
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    $isMyraVision = $owner.Name -eq "llama-server.exe" -and
        $owner.CommandLine -like "*Qwen3.5-0.8B-UD-Q4_K_XL.gguf*" -and
        $owner.CommandLine -like "*mmproj-F16.gguf*"

    if (-not $isMyraVision) {
        throw "A porta $porta esta ocupada por outro processo. Nada foi encerrado."
    }

    if (-not $Restart) {
        Write-Host "  O servidor de visao da MYRA ja esta ativo em 127.0.0.1:$porta." -ForegroundColor Green
        Write-Host "  Use -Restart somente se quiser reiniciar esse servidor." -ForegroundColor Yellow
        exit 0
    }

    Write-Host "  Reiniciando apenas o llama-server da MYRA (PID $($listener.OwningProcess))..." -ForegroundColor Yellow
    Stop-Process -Id $listener.OwningProcess -Force
    Start-Sleep -Seconds 2
}

Write-Host "`n[3/3] Iniciando MYRA Vision..." -ForegroundColor Cyan
Write-Host "  Endpoint: http://127.0.0.1:$porta" -ForegroundColor Green
Write-Host "  Contexto: 4096 | Image tokens: minimo 1024 | Reasoning: max 128 tokens | GPU layers: 99" -ForegroundColor Green
Write-Host "  Ctrl+C para parar" -ForegroundColor Yellow

& $llama -m $modelo --mmproj $mmproj -ngl 99 --host 127.0.0.1 --port $porta --ctx-size 4096 --parallel 1 --image-min-tokens 1024 --reasoning-budget 128 --no-webui
