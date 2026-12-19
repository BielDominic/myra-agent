"""Responsividade plataforma+widget janela estreita/DPI."""
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def rd(f): return (R/f).read_text(encoding="utf-8")
def test_plataforma_barras_recolhem_e_grades():
    css=rd("src/desktop-responsive-fix.css").split("Responsividade real 0.26.24")[-1]
    for x in ["@media (max-width:760px)","flex:0 0 64px!important",
              "@media (max-width:540px)","grid-template-columns:minmax(0,1fr)!important",
              ".breadcrumbs{display:none!important}","overflow-x:auto"]:
        assert x in css,x
def test_widget_estreito_sem_corte():
    css=rd("src/style.css").split("Widget estreito/DPI alto")[-1]
    assert "@media (max-width:440px)" in css
    assert "@media (max-width:360px)" in css
    assert "music-volume-wrap{display:none!important}" in css
