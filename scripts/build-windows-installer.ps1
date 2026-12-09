# Gera o instalador Windows da Myra (equivalente ao .app/.dmg do Mac).
# Sem custo: Inno Setup se estiver instalado; senão gera Myra-windows.zip
# com bootstrap (setup.ps1 baixa/instala dependências na 1ª execução,
# usuário leigo não instala Python/pacotes à mão além do instalador).
# Uso: powershell -ExecutionPolicy Bypass -File scripts\build-windows-installer.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$Out = "dist"
$MyraVersion = (Select-String -Path "tasks\version.py" -Pattern '^VERSION = "([^"]+)"').Matches[0].Groups[1].Value
New-Item -ItemType Directory -Force $Out | Out-Null
$Stage = Join-Path $Out "Myra-windows"
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force $Stage | Out-Null
foreach ($item in @("agent.py","tasks","src","clients","docs","requirements",
                    "requirements.txt","setup.ps1","start.ps1","scripts")) {
  Copy-Item -Recurse -Force $item (Join-Path $Stage $item)
}
# Launcher de 1ª execução: bootstrap automático com progresso e erro claro.
@'
@echo off
title Myra
if not exist ".venv\Scripts\python.exe" (
  echo Preparando a Myra pela primeira vez: baixando dependencias...
  powershell -ExecutionPolicy Bypass -File setup.ps1
  if errorlevel 1 (
    echo Nao consegui preparar as dependencias. Veja a mensagem acima.
    pause
    exit /b 1
  )
)
powershell -ExecutionPolicy Bypass -File start.ps1
'@ | Set-Content -Encoding ASCII (Join-Path $Stage "Myra.bat")

$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if ($iscc) {
  $iss = Join-Path $Out "myra.iss"
  @"
[Setup]
AppName=Myra
AppVersion=$MyraVersion
DefaultDirName={localappdata}\Myra
DisableProgramGroupPage=yes
OutputDir=.
OutputBaseFilename=Myra-Setup
Compression=lzma
[Files]
Source: "Myra-windows\*"; DestDir: "{app}"; Flags: recursesubdirs
[Icons]
Name: "{userdesktop}\Myra"; Filename: "{app}\Myra.bat"
[Run]
Filename: "{app}\Myra.bat"; Description: "Abrir a Myra"; Flags: postinstall nowait
"@ | Set-Content -Encoding ASCII $iss
  & $iscc.Source $iss
  Write-Host "Instalador: $Out\Myra-Setup.exe"
} else {
  Compress-Archive -Force -Path $Stage -DestinationPath "$Out\Myra-windows.zip"
  Write-Host "Inno Setup nao encontrado: gerado $Out\Myra-windows.zip (bootstrap no Myra.bat)."
}
Get-ChildItem $Out -File | ForEach-Object {
  $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
  "$hash  $($_.Name)" | Out-File -Append -Encoding ASCII "$Out\SHA256SUMS.txt"
}
