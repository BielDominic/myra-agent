"""0.26.25: mascote (não M) no miniplayer, página limpa, chat válido."""
from pathlib import Path

R = Path(__file__).resolve().parents[1]
def rd(f): return (R / f).read_text(encoding="utf-8")


def test_miniplayer_mascote_real_sem_logo_fallback():
    h, js, css = rd("src/index.html"), rd("src/music.js"), rd("src/style.css")
    # esquerda: mascote de verdade; fallback também é mascote, sem M
    assert 'class="mascot idle" id="mascot"' in h
    assert "orb-fallback-mascot" in h and "orb-fallback-logo" not in h
    assert ".orb-fallback-mascot{" in css
    # dança ocioso com música continua
    assert 'body[data-music-playing="on"] .island.idle .mascot{animation:myra-danca' in css
    # capa: sem src inicial de logo; sem capa real, some (nunca M)
    assert '<img class="music-cover" alt="Capa da faixa" hidden>' in h
    assert "assets/myra-logo.svg" not in js
    assert "capaCompacta.hidden = true" in js
    assert ".music-cover[hidden]{display:none!important}" in css
    # capa real: capa_url e miniatura oficial do YouTube
    assert "faixaAtual.capa_url" in js and "i.ytimg.com/vi/" in js


def test_pagina_principal_uma_marca_so():
    h, css = rd("src/desktop.html"), rd("src/desktop-polish.css")
    # Design atual (0.26.42+): logo oficial na sidebar e no welcome,
    # sem topbar-logo nem avatar M generico repetido.
    assert "welcome-logo-official" in h and "topbar-logo" not in h
    assert 'class="avatar"><img' not in h
    # Identidade oficial: PNG derivado da fonte unica.
    assert h.count('src="assets/myra-logo.png"') == 2
    assert 'src="assets/myra-logo.svg"' not in h
    assert "#view-chat .welcome::before{content:none!important" in css
    # hierarquia calma + sugestões discretas + cards sem corte
    assert "#view-chat .suggestion{min-height:0!important" in css
    assert "padding-bottom:248px!important" in css
    assert "@media (max-height:620px)" in css
    # topo sem duplicar modelo/LOCAL/configurações
    assert ".topbar .model-quick,.topbar .local-chip,#settings-button{display:none!important}" in css


def test_embedding_nao_e_modelo_de_chat():
    from tasks import local_models as lm
    assert lm.is_embedding_model("nomic-embed-text:latest")
    assert lm.is_embedding_model("mxbai-embed-large")
    assert lm.is_embedding_model("all-minilm")
    assert not lm.is_embedding_model("qwen2.5:7b")
    assert not lm.is_embedding_model("llama3.2:3b")
    m = lm._classify({"name": "nomic-embed-text", "disponivel": True})
    assert m["tipo"] == "embedding" and m["chat"] is False
    assert "não é modelo de conversa" in m["nota"]
    c = lm._classify({"name": "qwen2.5:7b", "disponivel": True})
    assert c["tipo"] == "chat" and c["chat"] is True


def test_seletores_e_backend_so_chat():
    js, routes = rd("src/desktop.js"), rd("tasks/routes_platform.py")
    assert "EMBEDDING_MODEL_RE" in js and "isChatModel" in js
    assert "const models=(allModels||[]).filter(isChatModel)" in js
    assert 'btn.textContent=!isChat?"Memória"' in js
    assert 'm.get("chat", True)' in routes
    assert "is_embedding_model(model)" in routes
