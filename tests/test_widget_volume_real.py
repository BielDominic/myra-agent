from pathlib import Path
R=Path(__file__).resolve().parents[1]
def rd(p): return (R/p).read_text(encoding="utf-8")
def test_volume_real_tempo_real_e_dentro_curva():
    m=rd("src/music.js"); css=rd("src/widget-design.css")
    assert "aplicarVolumeSistema" in m and "addEventListener('input'" in m
    assert "'/system/volume'" in m and "muted: vol === 0" in m
    assert "width:min(540px,100%)" in css and "padding:0 18px" in css
    assert '"compact-playing": [356, 58]' in rd("src/main.js")
    assert '"compact-playing" => (356.0, 58.0)' in rd("src-tauri/src/lib.rs")
    sv=rd("tasks/system_volume.py")
    assert "SetMasterVolumeLevelScalar" in sv and "set volume output volume" in sv

def test_indices_com_volume_corretos_sem_access_violation():
    # Regressao: scalar era 9/10 (canal) em vez de 7/9 -> access
    # violation nativa no Windows ao ler o volume real.
    from tasks import system_volume as sv
    assert sv._IDX_SET_SCALAR == 7
    assert sv._IDX_GET_SCALAR == 9
    assert sv._IDX_SET_MUTE == 14
    assert sv._IDX_GET_MUTE == 15
    estado = sv.get_volume()  # nunca crash; honesto sem suporte
    assert "suportado" in estado and "muted" in estado
