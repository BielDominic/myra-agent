# Repara os atalhos EXISTENTES do MYRA Desktop (sem duplicar, sem outra
# instalacao): area de trabalho, Menu Iniciar e barra de tarefas passam a
# abrir directamente o executavel GUI actual, com o icone oficial.
# Uso: powershell -ExecutionPolicy Bypass -File scripts\reparar-atalhos-windows.ps1
#      [-ExePath C:\computer-agent\src-tauri\target\release\myra-widget.exe]
#      [-LimparCacheIcones]
param(
  [string]$ExePath = "",
  [switch]$LimparCacheIcones
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
if (-not $ExePath) {
  foreach ($cand in @(
      (Join-Path $Root "src-tauri\target\release\myra-widget.exe"),
      (Join-Path $env:LOCALAPPDATA "Programs\MYRA\myra-widget.exe"),
      (Join-Path $Root "src-tauri\target\debug\myra-widget.exe"))) {
    if (Test-Path $cand) { $ExePath = $cand; break }
  }
}
if (-not $ExePath -or -not (Test-Path $ExePath)) {
  throw "Executavel do MYRA Desktop nao encontrado. Compile com: cd src-tauri; cargo build --release"
}
$ExePath = (Resolve-Path $ExePath).Path
$WorkDir = Split-Path $ExePath -Parent
# project_root() do app procura agent.py subindo pastas; se o exe estiver em
# target\release, a pasta de trabalho correcta e a raiz do projeto.
if (Test-Path (Join-Path $Root "agent.py")) { $WorkDir = $Root }
python (Join-Path $Root "scripts\gerar_icones.py")
$Icon = Join-Path $Root "src-tauri\icons\icon.ico"
if (-not (Test-Path $Icon)) { $Icon = "$ExePath,0" }

$shell = New-Object -ComObject WScript.Shell
$places = @(
  [Environment]::GetFolderPath("Desktop"),
  (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"),
  (Join-Path $env:APPDATA "Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar")
)
$fixed = 0
foreach ($dir in $places) {
  if (-not (Test-Path $dir)) { continue }
  # Corrige atalhos MYRA existentes (apontavam para .bat/.ps1 = terminal +
  # icone generico) e remove duplicados com o mesmo destino.
  $seen = @{}
  Get-ChildItem $dir -Filter "*.lnk" -ErrorAction SilentlyContinue | ForEach-Object {
    $lnk = $shell.CreateShortcut($_.FullName)
    $isMyra = ($_.BaseName -match '^(MYRA|Myra)( Desktop)?$') -or
              ($lnk.TargetPath -match 'myra|computer-agent') -or
              ($lnk.Arguments -match 'myra|computer-agent')
    if (-not $isMyra) { return }
    if ($seen.ContainsKey($ExePath)) {
      Remove-Item $_.FullName -Force  # duplicado do mesmo app
      Write-Host "Duplicado removido: $($_.FullName)"
      return
    }
    $seen[$ExePath] = $true
    $lnk.TargetPath = $ExePath
    $lnk.Arguments = ""
    $lnk.WorkingDirectory = $WorkDir
    $lnk.IconLocation = $Icon
    $lnk.Description = "MYRA Desktop"
    $lnk.Save()
    $fixed++
    Write-Host "Atalho corrigido: $($_.FullName) -> $ExePath"
  }
}
# Garante um atalho no Menu Iniciar e na area de trabalho se nao existirem.
foreach ($dir in @($places[0], $places[1])) {
  $path = Join-Path $dir "MYRA Desktop.lnk"
  if (-not (Test-Path $path)) {
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = $ExePath; $lnk.WorkingDirectory = $WorkDir
    $lnk.IconLocation = $Icon; $lnk.Description = "MYRA Desktop"; $lnk.Save()
    $fixed++; Write-Host "Atalho criado: $path"
  }
}
if ($LimparCacheIcones) {
  # Seguro: so refresca o cache de icones do Explorer, nao apaga dados.
  & "$env:SystemRoot\System32\ie4uinit.exe" -show
  Write-Host "Cache de icones refrescado (ie4uinit -show)."
}
Write-Host "Concluido: $fixed atalho(s) a abrir $ExePath sem terminal."
Write-Host "Nota: fixar na barra de tarefas continua a ser escolha do utilizador (botao direito > Fixar); o atalho fixado existente foi corrigido acima."
