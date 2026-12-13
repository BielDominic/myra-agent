"""Botao Entendido nunca cortado: altura pelo conteudo + padding."""
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def rd(f): return (R/f).read_text(encoding="utf-8")
def test_altura_mede_dom_com_padding_seguro():
    js=rd("src/main.js")
    assert "scrollHeight" in js  # altura intrínseca, sem medição circular
    assert "Math.max(190, Math.min(520, total))" in js
def test_ilha_resposta_acompanha_janela_rodape_visivel():
    css=rd("src/style.css").split("ilha acompanha a janela")[-1]
    assert ".island.done,.island.error{width:min(340px,100vw);height:100dvh" in css
    assert ".result-footer{flex:none;padding-bottom:18px}" in css
    assert "overflow-y:auto" in css
