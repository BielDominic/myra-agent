# -*- coding: utf-8 -*-
"""Marquee calmo, volume fonte única, clipe estável, layout responsivo."""
from pathlib import Path
ROOT = Path(__file__).parent.parent
def rd(p): return (ROOT / p).read_text(encoding="utf-8")

def test_marquee_calmo_sem_repaint():
    js = rd("src/music.js")
    assert "scrollWidth / 2 / 5" in js and "Math.max(18" in js
    assert "marqueeTexto" in js

def test_volume_fonte_unica_sistema():
    js = rd("src/music.js")
    assert "audio.volume = 1" in js
    assert "audio.volume = vol / 100" not in js
    assert "GetMasterVolumeLevelScalar falhou" in rd("tasks/system_volume.py")

def test_clipe_e_layout():
    assert "clipeAberto" in rd("src/music.js")
    css = rd("src/style.css")
    assert "#widget-extras{position:static" in css
    assert "@media (max-width:460px)" in css
    assert "aspect-ratio:16/9" in css

def test_boas_vindas_redesenho():
    js, css = rd("src/desktop-welcome.js"), rd("src/desktop-polish.css")
    assert "welcome-hero" in js and "welcome-card" in js
    assert "welcome-chip" in js
    assert "@media (max-width:640px)" in css
    assert "position:sticky" in css


def test_esconder_player_clique_no_svg_e_janela_encolhe():
    js = rd("src/music.js")
    assert "ev.target.closest('[data-music]')" in js
    assert "definirCompactoModo('nunca')" in js
    main = rd("src/main.js")
    assert 'addEventListener("myra-music-visibility"' in main
    css = rd("src/style.css")
    assert '[data-music-player-visible="off"] .music-miniplayer{display:none!important}' in css


def test_icones_player_svg_premium_sem_emoji():
    html, js, plat = rd("src/index.html"), rd("src/music.js"), rd("src/desktop-platform.js")
    for entidade in ("&#128269;", "&#9198;", "&#9197;", "&#128266;", "&#9654; Clipe"):
        assert entidade not in html, entidade
    assert html.count('class="music-icon"') >= 10
    assert "MUSIC_ICONS" in plat
    assert 'class="music-icon"' in js
    assert ".music-icon{" in rd("src/style.css")
    assert ".music-icon{" in rd("src/desktop-platform.css")


def test_extras_descobrivel_botao_menu_configuracoes():
    html, main, extras = rd("src/index.html"), rd("src/main.js"), rd("src/widget-extras.js")
    assert 'id="btn-extras"' in html and 'id="btn-open-extras"' in html
    assert "Extras do widget" in html
    assert 'extras.textContent = "Extras…"' in main
    assert "myraWidgetExtras.abrir()" in main
    assert "myra-extras-open" in extras and "myra-extras-open" in main
    assert "btn-open-extras" in extras and "btn-extras" in extras
    # menu direito no compacto expande antes de mostrar (56x56 cortava)
    assert 'document.body.dataset.compact === "on"' in main.split("Extras…")[1][:1200]

def test_drag_drop_tauri_arquivo_texto_link():
    import json
    conf = json.loads(rd("src-tauri/tauri.conf.json"))
    janelas = {w["label"]: w for w in conf["app"]["windows"]}
    assert janelas["main"]["dragDropEnabled"] is False
    assert janelas["desktop"]["dragDropEnabled"] is False
    main = rd("src/main.js")
    assert 'getData("text/uri-list")' in main
    assert "Abrir link" in main and "Ler imagem" in main
    assert 'dropEffect = "copy"' in main
