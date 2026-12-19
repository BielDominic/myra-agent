"""Resultados YouTube no widget expandido visíveis (foto Gabriel 0.26.41).

Causa: alturaIdle media só o rect já cortado pela janela antiga e
mostrarResultados nunca pedia resize — resultados ficavam abaixo do
limite, invisíveis. Correção: scrollHeight na medição, teto 640 com
scroll interno da lista, observer na lista e resize ao mostrar.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
MUSIC = (ROOT / "src/music.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/style.css").read_text(encoding="utf-8") + (ROOT / "src/widget-design.css").read_text(encoding="utf-8")


def test_altura_mede_conteudo_fora_da_janela():
    assert "parte.scrollHeight" in MAIN
    assert 'musicOpen === "on" ? 640 : 760' in MAIN


def test_lista_observada_para_crescer_janela():
    assert 'getElementById("music-results")' in MAIN
    assert "childList: true" in MAIN


def test_mostrar_resultados_pede_resize():
    assert "sincronizarAlturaResultados" in MUSIC
    # sucesso + erro + vazio: todos os caminhos sincronizam
    assert MUSIC.count("sincronizarAlturaResultados();") >= 3
    assert "results.scrollTop = 0" in MUSIC


def test_scroll_interno_sem_corte_so_expandido():
    bloco = CSS.split("Resultados YouTube no expandido")[-1]
    assert 'body[data-music-open="on"]:not([data-compact="on"]) .music-results' in bloco
    assert "overflow-y:auto" in bloco and "max-height:none" in bloco
    assert "overscroll-behavior:contain" in bloco
    # compacto não é afetado por estas regras
    assert '[data-compact="on"] .music-results' not in bloco
