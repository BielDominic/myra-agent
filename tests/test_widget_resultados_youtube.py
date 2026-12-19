"""Resultados YouTube no widget expandido visíveis (foto Gabriel 0.26.41).

Causa: alturaIdle media só o rect já cortado pela janela antiga e
mostrarResultados nunca pedia resize — resultados ficavam abaixo do
limite, invisíveis. Correção: scrollHeight na medição, teto 760 com
scroll interno da lista, observer na lista e resize ao mostrar.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
MUSIC = (ROOT / "src/music.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/style.css").read_text(encoding="utf-8") + (ROOT / "src/widget-design.css").read_text(encoding="utf-8")


def test_altura_mede_conteudo_fora_da_janela():
    assert "parte.scrollHeight" in MAIN
    assert "const teto = 760;" in MAIN  # estrutura completa + busca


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


def test_busca_expandida_sem_corte_nem_sobreposicao():
    # Foto: Abrir o YouTube sobreposto/cortado, resultados cortados
    # a direita no widget expandido.
    bloco = CSS.split("Busca expandida sem corte/sobreposicao")[-1]
    escopo = 'body[data-music-open="on"]:not([data-compact="on"])'
    # Estrutura completa FICA (ordem: "do jeito que ta, arrume o
    # erro"): busca aberta NAO esconde Hoje/chips/prompt/pedidos
    # recentes; eles so travam flex:none p/ nao espremer.
    for sel in (".widget-hoje", ".widget-quick-chips", ".quick-ask",
                ".request-history"):
        assert escopo + " " + sel in bloco
        assert escopo + " " + sel + "{display:none" not in bloco
    assert "display:none" not in bloco
    # nem regra antiga fora do bloco esconde Hoje/chips na busca
    assert '[data-music-open="on"]:not([data-music-track="on"]) .widget-hoje' not in CSS
    assert '[data-music-open="on"]:not([data-music-track="on"]) .widget-quick-chips{display:none' not in CSS
    assert ".request-history{flex:none!important" in bloco
    # botao com altura propria, nao os 26px genericos
    assert escopo + " .music-open-youtube" in bloco
    assert "min-height:38px" in bloco and "flex:none" in bloco
    # resultados nunca vazam a direita; texto ellipsis dentro
    assert "overflow-x:hidden" in bloco
    assert escopo + " .music-result-text" in bloco
    assert "text-overflow:ellipsis" in bloco
    # compacto aprovado intocado por esta trava
    assert '[data-compact="on"] .music-open-youtube' not in bloco
    # altura mede botao + link opcional, nao so a lista
    assert "medir TODOS os filhos" in MAIN
    assert "n * 56" in MAIN
