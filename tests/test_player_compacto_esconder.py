# -*- coding: utf-8 -*-
"""Esconder player no compacto (só mascote) + encerrar música."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def rd(p): return (ROOT / p).read_text(encoding="utf-8")

def test_opcao_e_botao_esconder():
    html, js = rd("src/index.html"), rd("src/music.js")
    assert 'id="music-compacto-modo"' in html
    for v in ("sempre", "tocando", "nunca"):
        assert f'value="{v}"' in html
    assert 'data-music="ocultar-player"' in html
    assert 'id="music-show-player"' in html
    assert "myra-music-compacto-modo" in js
    assert "musicPlayerVisible" in js
    assert "compactoModo === 'tocando' && tocando" in js

def test_janela_encolhe_sem_player():
    assert 'dataset.musicPlayerVisible === "on"' in rd("src/main.js")
    assert '"compact-playing"' in rd("src/main.js")
    assert "musicPlayerVisible === 'on'" in rd("src/features.js")
    css = rd("src/style.css")
    assert '[data-music-player-visible="off"] .music-miniplayer{display:none!important}' in css

def test_encerrar_some_ate_tocar_outra():
    js, plat = rd("src/music.js"), rd("src/desktop-platform.js")
    assert 'data-music="encerrar"' in rd("src/index.html")
    assert "faixaAtual = null" in js and "Música encerrada" in js
    assert '["assistir",MUSIC_ICONS.clipe + " Assistir clipe"]' in plat
    assert '["encerrar",MUSIC_ICONS.encerrar + " Encerrar"]' in plat
    assert "player.replaceChildren()" in plat

def test_clipe_pequeno_abaixo_dos_controles():
    html = rd("src/desktop.html")
    assert html.index('id="music-now-playing"') < html.index('id="music-player"')
    assert "max-width:min(560px,100%)" in rd("src/desktop-platform.css")

def test_topo_widget_mascote_nao_m():
    html = rd("src/index.html")
    for view in ("view-done", "view-error"):
        trecho = html.split(view, 1)[1][:600]
        assert "brand-logo" not in trecho, view
        assert "myra-orb" in trecho, view
    assert "settings-mascot" in html

def test_pergunta_tela_visao_responde():
    from tasks.intent_router import direct_intent
    for q in ("O que está na minha tela?", "Qual erro aparece na tela?",
              "Descreve a tela", "O que você está vendo?"):
        intent = direct_intent(q)
        assert intent and intent[0] == "screen_context", q
        assert intent[1]["pergunta"] == q
    agent = rd("agent.py")
    assert 'direct_intent(user_msg) or (None,))[0] == "screen_context"' in agent
    assert "_myra_resolve_models()" in agent.split("def see(")[1][:4000]

def test_conversa_paralela_nao_bloqueia_tarefa():
    js = rd("src/desktop.js")
    assert "processParallelChat" in js
    assert "const parallel=busy&&!item.taskMode" in js
    assert "parallel_chat:true" in js
    assert "converse aqui, ações vão para a fila" in js

def test_compacto_so_mascote_balao_hover():
    html, js, css = rd("src/index.html"), rd("src/main.js"), rd("src/style.css")
    assert 'id="mascot-balloon"' in html
    assert "setupMascotBalloon" in js
    # Sem hover (decisao do utilizador): balao so por evento real.
    assert "mouseenter" not in js and "myraBalloonShow" in js
    assert "compact-hover" in js and "compact-hover" in rd("src-tauri/src/lib.rs")
    assert '#btn-open-settings{display:none}' in css
    assert "Aguardando sua aprovação" in js

def test_historico_pedidos_expandido():
    html, js = rd("src/index.html"), rd("src/main.js")
    assert 'id="request-history"' in html and "Pedidos recentes" in html
    assert "myra-request-history" in js and "recordRequest(objetivo)" in js
    assert 'body:not([data-compact="on"]) .request-history{display:block' in rd("src/style.css")

def test_cards_sincronizados_widget_interface():
    widget, desk = rd("src/execution.js"), rd("src/desktop.js")
    assert "running-answer-form" in rd("src/index.html")
    assert '["exec-answer-form", "running-answer-form"]' in widget
    assert "refreshPendingCard" in desk and "/tasks/snapshot" in desk
    assert "existing?.remove()" in desk  # some ao resolver no outro lado
    assert 'control("aprovar")' in desk and 'control("responder"' in desk
