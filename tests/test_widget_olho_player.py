# -*- coding: utf-8 -*-
"""Olho de esconder/mostrar o player ao lado da engrenagem
(compacto e expandido), sem parar a música nem perder estado."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def rd(p): return (ROOT / p).read_text(encoding="utf-8")

def test_olho_ao_lado_da_engrenagem():
    html = rd("src/index.html")
    assert html.index('id="btn-eye-player"') < html.index('id="btn-open-settings"')
    assert 'data-music="alternar-player"' in html
    assert 'class="eye-open"' in html and 'class="eye-closed"' in html
    # running tambem: olho antes da engrenagem
    assert html.index('data-running-head="btn-eye-player"') < \
        html.index('data-running-head="btn-open-settings"')

def test_alternar_sem_parar_nem_perder_estado():
    js = rd("src/music.js")
    assert "acao === 'alternar-player'" in js
    assert "definirPlayerOculto(!playerOculto)" in js
    # preferencia guardada e clipe restaurado ao mostrar
    assert "myra-music-player-hidden" in js
    assert "clipeAntesDeOcultar" in js
    # esconder nunca pausa/encerra nem mexe no src do iframe
    trecho = js.split("const definirPlayerOculto")[1][:700]
    assert "pause" not in trecho and "removeAttribute('src')" not in trecho
    # estado do olho pintado (aria-pressed + titulo)
    assert "btn-eye-player" in js and "aria-pressed" in js

def test_css_olho_e_player_escondido():
    css = rd("src/widget-design.css")
    assert ".btn-eye-player" in css
    assert 'body[data-music-player-hidden="on"] .btn-eye-player .eye-closed' in css
    # escondido fora do fluxo mas no vivo 1x1 (sem display:none)
    assert 'body[data-music-player-hidden="on"] .music-miniplayer{position:absolute!important;width:1px!important' in css
    # compacto com player cresce p/ olho+engrenagem sem cortar
    assert "width:min(386px,100%)" in css
    assert '"compact-playing": [386, 58]' in rd("src/main.js")
    assert '"compact-playing" => (386.0, 58.0)' in rd("src-tauri/src/lib.rs")
    # largura compacta medida inclui o olho
    assert 'visivel(document.getElementById("btn-eye-player"))' in rd("src/main.js")

def test_player_escondido_relogio_no_meio():
    css = rd("src/widget-design.css")
    # so com o player escondido: relogio/timer centrado no widget
    assert 'body[data-compact="on"][data-music-player-hidden="on"] .idle-row .widget-clock' in css
    assert 'body:not([data-compact="on"])[data-music-player-hidden="on"] .idle-row .widget-clock' in css
    assert "left:50%!important;top:50%!important;transform:translate(-50%,-50%)!important" in css
    # timer ativo: grupo relogio+botoes centrado, sem sobreposicao
    assert '[data-music-player-hidden="on"][data-timer="on"] .idle-row .widget-timer-btns' in css
    # compacto: grupo da direita continua encostado a direita
    assert 'body[data-compact="on"][data-music-player-hidden="on"] .idle-row #btn-remira{margin-left:auto!important}' in css

def test_espaco_enter_nao_reativam_por_foco_residual():
    js = rd("src/widget-design.js")
    # clicar num controlo nao deixa o foco preso nele
    assert "__focoPorClique" in js
    assert "e.detail === 0" in js  # teclado (Tab+Espaco) intacto
    assert "document.activeElement === botao) botao.blur()" in js
    # Espaco/Enter no botao focado por clique: nao ativa, desfoca
    assert 'e.key !== " " && e.key !== "Enter"' in js
    assert "botao === __focoPorClique" in js
