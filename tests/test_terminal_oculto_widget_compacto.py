"""Backend sem terminal visivel; widget abre compacto com mascote."""
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def rd(f): return (R/f).read_text(encoding="utf-8")
def test_lancadores_ocultos():
    for f in ["ATUALIZAR-E-ABRIR.bat","scripts/abrir_tudo.bat","scripts/parar_tudo.bat"]:
        s=rd(f); assert "-WindowStyle Hidden" in s and "-NoExit" not in s, f
    ini=rd("scripts/iniciar_myra.ps1")
    assert "python agent.py" not in ini.replace('"agent.py"','')
    assert "MyraBackend.exe" in ini and "-WindowStyle Hidden" in ini
    assert 'else { $backendExe = $python }' not in rd("scripts/atualizar_e_abrir.ps1")
def test_filhos_backend_sem_console():
    assert "CREATE_NO_WINDOW" in rd("tasks/console.py")
    assert "ocultar_consoles_filhos()" in rd("tasks/console.py")
def test_widget_abre_compacto_nunca_configuracoes():
    fr=rd("src/first-run.js")
    assert 'btn-open-settings")?.click()' not in fr
    assert "myraVoltarCompacto" in fr
    main=rd("src/main.js")
    assert 'document.body.dataset.compact = "on";\n    localStorage.setItem("myra-compact", "on");\n    document.getElementById("island")?.classList.remove("settings");' in main
