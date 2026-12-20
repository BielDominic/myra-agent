"""0.26.38: player unico sem corte, extras no lugar, termos
consultaveis e atualizacao automatica."""
import pathlib, re
ROOT = pathlib.Path(__file__).resolve().parent.parent
def read(p): return (ROOT/p).read_text(encoding='utf-8')

def test_versao_02638():
    # Versão atual vem da fonte única; não hardcodar (quebra a cada bump).
    from tasks.version import VERSION
    assert f'VERSION = "{VERSION}"' in read('tasks/version.py')

def test_um_unico_conjunto_controles():
    html = read('src/index.html')
    for acao in ('anterior','pause','proxima','assistir','ocultar-player','encerrar'):
        assert html.count(f'data-music="{acao}"') == 1, acao
    assert 'music-player-actions' not in html

def test_barra_so_com_faixa_e_altura_conteudo():
    css = read('src/style.css')
    assert 'body[data-music-track="on"]:not([data-music-player-hidden="on"]) .music-compact-bar{display:flex!important' in css
    assert '--idle-h' in css
    main = read('src/main.js')
    assert 'function alturaIdle()' in main and 'alturaIdle()' in main
    assert 'myraSyncWidgetSize' in read('src/features.js')

def test_extras_no_fluxo_e_sem_desktop():
    extras = read('src/widget-extras.js')
    assert "querySelector('.view-idle')" in extras
    assert 'myraWidgetExtras' in extras and 'acao' in extras
    desktop = read('src/desktop.html')
    assert 'extras-vida' not in desktop and 'widget-extras' not in desktop
    assert 'open-widget-settings' in desktop
    assert 'extras-vida.js' not in desktop

def test_drop_ilha_e_menu_direito():
    main = read('src/main.js')
    assert 'islandDrop.addEventListener("drop"' in main
    for rotulo in ('Perguntar à Myra','Capturar área da tela','Chamada de voz','Configurações do widget'):
        assert rotulo in main

def test_mic_so_pelo_botao_de_ligar_e_clipboard_real():
    # Decisão do Gabriel: segurar o mascote NÃO ativa o microfone;
    # voz só pelo botão de ligar (telefone) do cabeçalho.
    vida = read('src/extras-vida.js')
    assert 'ev-hold' not in vida
    assert 'mascote.addEventListener("pointerdown"' not in vida
    assert 'btn-hey-myra' not in vida
    assert 'navigator.clipboard.readText' in vida
    assert '/clipboard/transform' in vida

def test_termos_consultaveis():
    desktop = read('src/desktop.html')
    assert 'data-settings-tab="terms"' in desktop
    assert 'terms-settings.js' in desktop
    js = read('src/terms-settings.js')
    assert '/terms?lang=' in js and 'recorded_consents' in js
    assert 'terms-export' in js and 'terms-copy' in js
    routes = read('tasks/routes_identity.py')
    assert 'recorded_consents' in routes

def test_atualizacao_automatica(tmp_path, monkeypatch):
    monkeypatch.setenv('MYRA_DATA_DIR', str(tmp_path))
    from tasks import updater
    assert updater.status()['auto_update'] is False
    assert updater.set_auto_update(True)['auto_update'] is True
    assert updater.status()['auto_update'] is True
    assert updater.set_auto_update(False)['auto_update'] is False
    footer = read('src/update-footer.js')
    assert 'maybeAutoApply' in footer and '/update/auto' in footer
    assert 'auto-update-setting' in read('src/desktop.html')
    assert '/update/auto' in read('tasks/routes_identity.py')

def test_clipe_vira_player_principal_e_predominante_manda():
    css = read("src/style.css"); js = read("src/music.js")
    # Clipe aberto: busca/abas/resultados/capa somem, video e a area
    # principal, sobra UM conjunto de controles (barra unica).
    for sel in ("#music-search-form", ".music-tabs", ".music-results",
                ".music-cover", ".music-track-label"):
        assert f'body[data-music-clip="on"]:not([data-compact="on"]) {sel}' in css
    assert "aspect-ratio:16/9" in css
    # Fechar clipe nao toca no src do iframe (nao reinicia a faixa).
    assert "Fechar clipe" in js and "expandir(false); return;" in js
    fechar = js.split("acao === 'assistir' && clipeAberto")[1][:200]
    assert "frame.src" not in fechar and "removeAttribute" not in fechar
    # Só YouTube por hora: busca forcada, sem abas/conectar/predominante
    # Spotify/Deezer visiveis (backend dormente, dados preservados).
    assert "const fonte = 'youtube'" in js
    for f in ("src/index.html", "src/desktop.html"):
        html = read(f)
        assert "Spotify" not in html and "Deezer" not in html, f
        assert "music-fonte-predominante" not in html
        assert "data-music-connect" not in html
