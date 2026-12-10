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
# Icone oficial embutido no backend (copia do pythonw = icone Python).
foreach ($backend in @((Join-Path $Root "venv\Scripts\MyraBackend.exe"),
                       (Join-Path $Root ".venv\Scripts\MyraBackend.exe"))) {
  if (Test-Path $backend) {
    python (Join-Path $Root "scripts\embed_icon.py") $backend (Join-Path $Root "src-tauri\icons\icon.ico")
  }
}
$Icon = Join-Path $Root "src-tauri\icons\icon.ico"
if (-not (Test-Path $Icon)) { $Icon = "$ExePath,0" }

# AppUserModelID no atalho: mesmo ID do app (Myra.Desktop.1), senao a
# barra de tarefas agrupa pelo exe/Python e o icone volta ao generico.
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class MyraShortcutAppId {
  [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
  private class ShellLink {}
  [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown),
   Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
  private interface IPropertyStore {
    int GetCount(out uint c);
    int GetAt(uint i, out PropertyKey key);
    int GetValue(ref PropertyKey key, out PropVariant pv);
    int SetValue(ref PropertyKey key, ref PropVariant pv);
    int Commit();
  }
  [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown),
   Guid("0000010b-0000-0000-C000-000000000046")]
  private interface IPersistFile {
    void GetClassID(out Guid id);
    [PreserveSig] int IsDirty();
    void Load([MarshalAs(UnmanagedType.LPWStr)] string name, uint mode);
    void Save([MarshalAs(UnmanagedType.LPWStr)] string name, bool remember);
    void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string name);
    void GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string name);
  }
  [StructLayout(LayoutKind.Sequential)]
  private struct PropertyKey { public Guid fmtid; public uint pid; }
  [StructLayout(LayoutKind.Explicit)]
  private struct PropVariant {
    [FieldOffset(0)] public ushort vt;
    [FieldOffset(8)] public IntPtr ptr;
  }
  public static void Set(string lnkPath, string appId) {
    var link = new ShellLink();
    ((IPersistFile)link).Load(lnkPath, 0);
    var store = (IPropertyStore)link;
    var key = new PropertyKey {
      fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
    var pv = new PropVariant { vt = 31, ptr = Marshal.StringToCoTaskMemUni(appId) };
    store.SetValue(ref key, ref pv);
    store.Commit();
    ((IPersistFile)link).Save(lnkPath, true);
    Marshal.FreeCoTaskMem(pv.ptr);
  }
}
"@
function Set-AppId($path) {
  try { [MyraShortcutAppId]::Set($path, "Myra.Desktop.1") } catch {}
}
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
    Set-AppId $_.FullName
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
    Set-AppId $path
    $fixed++; Write-Host "Atalho criado: $path"
  }
}
# Cache de icones SEMPRE refrescado: sem isto o Explorer continua a
# mostrar o icone antigo (Python) mesmo com atalho/exe corrigidos.
& "$env:SystemRoot\System32\ie4uinit.exe" -show
Write-Host "Cache de icones refrescado (ie4uinit -show)."
Write-Host "Concluido: $fixed atalho(s) a abrir $ExePath sem terminal."
Write-Host "Nota: fixar na barra de tarefas continua a ser escolha do utilizador (botao direito > Fixar); o atalho fixado existente foi corrigido acima."
