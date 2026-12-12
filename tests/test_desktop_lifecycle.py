"""Ciclo de vida MYRA Desktop + widget (spec Gabriel 2026-12-09).

Widget é janela secundária Tauri ("main") do mesmo processo que o Desktop
("desktop") — não é processo independente. Estes testes travam as causas
concretas encontradas: fechar o Desktop só escondia a janela (widget órfão),
sem instância única, backend spawnado sem gestão/com terminal e atalho
apontando para .bat.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = (ROOT / "src-tauri/src/lib.rs").read_text(encoding="utf-8")
MAIN = (ROOT / "src-tauri/src/main.rs").read_text(encoding="utf-8")
INSTALLER = (ROOT / "scripts/build-windows-installer.ps1").read_text(encoding="utf-8")
REPAIR = (ROOT / "scripts/reparar-atalhos-windows.ps1").read_text(encoding="utf-8")


def test_sem_terminal_release():
    assert 'windows_subsystem = "windows"' in MAIN
    assert "CREATE_NO_WINDOW" in LIB or "0x0800_0000" in LIB
    assert "powershell" not in LIB.lower()  # status/cancel via HTTP directo
    assert '"cmd"' not in LIB


def test_fechar_desktop_fecha_widget_e_sai():
    assert '"desktop" => { api.prevent_close(); shutdown_app' in LIB
    assert "stop_managed_backend" in LIB
    assert "app.exit(0)" in LIB
    # regressão: fechar NÃO pode voltar a só esconder e deixar widget vivo
    assert "recolhe para o widget" not in LIB


def test_minimizar_restaurar_coerente():
    assert "is_minimized" in LIB and "DESKTOP_MINIMIZED" in LIB
    assert "apply_widget_visibility" in LIB


def test_instancia_unica():
    assert "47831" in LIB
    assert "unminimize" in LIB  # 2ª abertura traz a janela existente à frente


def test_backend_automatico_sem_duplicar_so_gerenciado():
    assert "backend_healthy" in LIB
    assert "BACKEND_CHILD" in LIB
    assert "pythonw" in LIB
    assert "thread::spawn(|| { let _ = ensure_backend(); })" in LIB
    # só mata o filho que nós iniciámos
    assert "slot.take()" in LIB


def test_atalhos_executavel_gui_icone_oficial():
    assert "Myra.bat" not in INSTALLER
    assert "{userdesktop}\\MYRA Desktop" in INSTALLER
    assert "{userprograms}\\MYRA Desktop" in INSTALLER
    assert "IconFilename" in INSTALLER and "icon.ico" in INSTALLER
    assert "Programs\\MYRA" in INSTALLER  # actualiza a instalação existente
    assert "TaskBar" in REPAIR and "WScript.Shell" in REPAIR
    assert "ie4uinit" in REPAIR  # cache de ícones sem apagar dados


def test_versao_unica():
    import json, re
    v = re.search(r'VERSION = "([^"]+)"', (ROOT / "tasks/version.py").read_text()).group(1)
    conf = json.loads((ROOT / "src-tauri/tauri.conf.json").read_text())
    assert conf["version"] == v
    assert conf["identifier"] == "com.myra.widget"  # mesmo app, sem duplicar
    labels = [w["label"] for w in conf["app"]["windows"]]
    assert labels[:2] == ["desktop", "main"]


def test_logo_oficial_sem_generico():
    html = (ROOT / "src/desktop.html").read_text(encoding="utf-8")
    assert "myra-logo.svg" not in html  # nunca M generico
    assert '<div class="avatar">M</div>' not in html
    assert not (ROOT / "src/assets/myra-logo.svg").exists()
    logo = ROOT / "src/assets/myra-logo.png"
    if not logo.exists():  # checkout limpo: gerar da fonte oficial
        import subprocess, sys
        subprocess.run([sys.executable,
                        str(ROOT / "scripts" / "gerar_icones.py")],
                       check=True, capture_output=True, timeout=120)
    assert logo.exists()  # oficial gerado da fonte


def test_widget_abre_junto_e_dentro_da_tela():
    assert "current_monitor" in LIB and "set_position" in LIB
    assert "DESKTOP_MINIMIZED" in LIB
    idx = (ROOT / "src/index.html").read_text(encoding="utf-8")
    assert "orb-fallback-mascot" in idx  # orb nunca some: fallback é mascote, não M


def test_musica_so_youtube_sem_conectar():
    # Decisao do usuario: por hora so YouTube; nada de conectar
    # Spotify/Deezer visivel (backend dormente, dados preservados).
    html = (ROOT / "src/desktop.html").read_text(encoding="utf-8")
    assert 'id="music-connect"' not in html
    assert "Spotify" not in html and "Deezer" not in html
    assert "music-toolbar" in html and "YouTube" in html
