"""venv/.venv, logo real, sem guia dev na UI, miniplayer sem corte, dança."""
from pathlib import Path
R = Path(__file__).resolve().parents[1]
def rd(f): return (R/f).read_text(encoding='utf-8')

def test_backend_descobre_venv_e_dotvenv():
    rust = rd('src-tauri/src/lib.rs')
    for trecho in ['venv/Scripts/pythonw.exe', '.venv/Scripts/pythonw.exe',
                   'venv/bin/python', '.venv/bin/python',
                   'widget abre mesmo com backend recuperando']:
        assert trecho in rust, trecho
    assert 'criando venv automaticamente' in rd('scripts/atualizar_e_abrir.ps1')
    assert 'criando venv automaticamente' in rd('scripts/atualizar_e_abrir.sh')

def test_sem_guia_desenvolvedor_na_ui_comum():
    html = rd('src/desktop.html')
    for proibido in ['developer.spotify.com', 'developers.deezer.com',
                     'Client ID', 'App ID', 'music-connect-guide',
                     'deezer-secret', 'spotify-client-id']:
        assert proibido not in html, proibido
    assert 'Spotify' not in html and 'Deezer' not in html  # só YouTube por hora
    assert 'data-music-config' not in rd('src/desktop-platform.js')

def test_miniplayer_compacto_sem_corte_tamanhos_sincronizados():
    assert '"compact-playing": [356, 58]' in rd('src/main.js')
    assert "'compact-playing': { w: 356, h: 58 }" in rd('src/features.js')
    assert '"compact-playing" => (356.0, 58.0)' in rd('src-tauri/src/lib.rs')
    css = rd('src/style.css')
    assert 'width:min(540px,100%)' in css
    assert '.music-compact-bar .music-cover' in css
    assert 'class="music-cover"' in rd('src/index.html')
    # orçamento: padding20+mascote36+gap6+capa32+gap6+faixa>=48+3*28+2*6+volume52+gap6+engrenagem<=36
    assert 20+36+6+32+6+48+84+12+52+6+36 <= 540

def test_topo_expandido_controles_direita():
    assert 'body:not([data-compact="on"]) .idle-row #btn-hey-myra{margin-left:auto}' in rd('src/style.css')

def test_mascote_danca_ocioso_musica_trabalho_prioridade():
    css = rd('src/style.css')
    assert '@keyframes myra-danca' in css
    assert 'body[data-music-playing="on"] .island.idle .mascot{animation:myra-danca' in css
    assert 'prefers-reduced-motion: reduce' in css.split('myra-danca')[-1]

def test_logo_real_fita_dobrada():
    # Logo oficial do Gabriel: PNG gerado da fonte, nunca SVG redesenhado.
    assert 'myra-logo.svg' not in rd('src/desktop.html')
    assert 'assets/myra-logo.png' in rd('src/desktop.html')
    assert 'myra-logo-official' in rd('assets/brand/manifest.json')
