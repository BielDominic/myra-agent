from pathlib import Path
R=Path(__file__).resolve().parents[1]
def rd(p): return (R/p).read_text(encoding="utf-8")
def test_volume_real_tempo_real_e_dentro_curva():
    m=rd("src/music.js"); css=rd("src/widget-design.css")
    assert "aplicarVolumeSistema" in m and "addEventListener('input'" in m
    assert "'/system/volume'" in m and "muted: vol === 0" in m
    assert "width:min(540px,100%)" in css and "padding:0 18px" in css
    assert "[540, 64]" in rd("src/main.js")
    assert "(540.0, 64.0)" in rd("src-tauri/src/lib.rs")
    sv=rd("tasks/system_volume.py")
    assert "SetMasterVolumeLevelScalar" in sv and "set volume output volume" in sv
