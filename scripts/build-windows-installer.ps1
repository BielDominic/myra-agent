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
Get-ChildItem -Recurse -Directory -Filter __pycache__ $Stage | Remove-Item -Recurse -Force
# Executavel GUI do MESMO MYRA Desktop (sem terminal, icone oficial).
# Compile antes: cd src-tauri; cargo build --release
$Exe = "src-tauri\target\release\myra-widget.exe"
if (-not (Test-Path $Exe)) {
  throw "Falta $Exe - compile primeiro: cd src-tauri; cargo build --release"
}
Copy-Item $Exe (Join-Path $Stage "myra-widget.exe")
# Logo fixa versionada: usa o icon.ico fixo do repo, sem gerar nada.
if (-not (Test-Path "src-tauri\icons\icon.ico")) { throw "Icone fixo da logo oficial ausente (src-tauri\icons\icon.ico); instalador abortado." }
Copy-Item "src-tauri\icons\icon.ico" (Join-Path $Stage "icon.ico")

$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if ($iscc) {
  $iss = Join-Path $Out "myra.iss"
  @"
[Setup]
AppName=Myra
AppVersion=$MyraVersion
DefaultDirName={localappdata}\Programs\MYRA
AppId=com.myra.widget
UninstallDisplayIcon={app}\icon.ico
DisableProgramGroupPage=yes
OutputDir=.
OutputBaseFilename=Myra-Setup
Compression=lzma
[Files]
Source: "Myra-windows\*"; DestDir: "{app}"; Flags: recursesubdirs
[Icons]
Name: "{userdesktop}\MYRA Desktop"; Filename: "{app}\myra-widget.exe"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{userprograms}\MYRA Desktop"; Filename: "{app}\myra-widget.exe"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
[Run]
Filename: "powershell.exe"; Parameters: "-WindowStyle Hidden -ExecutionPolicy Bypass -File ""{app}\setup.ps1"""; Flags: runhidden waituntilterminated; StatusMsg: "Preparando dependencias..."
Filename: "{app}\myra-widget.exe"; Description: "Abrir o MYRA Desktop"; Flags: postinstall nowait
"@ | Set-Content -Encoding ASCII $iss
  & $iscc.Source $iss
  Write-Host "Instalador: $Out\Myra-Setup.exe"
} else {
  Compress-Archive -Force -Path $Stage -DestinationPath "$Out\Myra-windows.zip"
  Write-Host "Inno Setup nao encontrado: gerado $Out\Myra-windows.zip (executavel GUI myra-widget.exe incluido)."
}
Get-ChildItem $Out -File | ForEach-Object {
  $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
  "$hash  $($_.Name)" | Out-File -Append -Encoding ASCII "$Out\SHA256SUMS.txt"
}
