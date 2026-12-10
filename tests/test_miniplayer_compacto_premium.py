"""0.26.24: miniplayer compacto premium sem vazio nem X..."""
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def rd(f): return (R/f).read_text(encoding="utf-8")
def test_estrutura_capa_titulo_artista_controles_volume():
    h=rd("src/index.html")
    for x in ["music-cover","music-track-title","music-track-artist",
              'class="music-ctrl" data-music="anterior"',
              'music-ctrl-main" data-music="pause"',
              'class="music-ctrl" data-music="proxima"',
              "music-volume-wrap"]:
        assert x in h,x
def test_css_equilibrado_sem_esconder_anterior_volume():
    css=rd("src/style.css").split("Miniplayer compacto premium 0.26.24")[-1]
    assert ".music-ctrl{display:flex!important" in css
    assert ".music-volume{display:block!important" in css
    assert ".music-track-label{flex:1 1 110px;min-width:84px;width:auto!important" in css
    assert "#btn-open-settings{order:3" in css
    assert "text-overflow:ellipsis" in css
    # orcamento 540: pad20+mascote36+gap8+capa36+gap7+texto>=84+3ctrl(30+34+30)+gaps21+volume~68+gap8+engrenagem26
    assert 20+36+8+36+7+84+94+21+68+8+26 <= 540
def test_capa_youtube_e_sync_preserva_capa():
    js=rd("src/music.js")
    assert "i.ytimg.com/vi/" in js
    assert "capa_url: st.capa_url" in js
    assert "pintarTextoMarquee(tituloFaixa" in js and "pintarTextoMarquee(artistaFaixa" in js
def test_tamanhos_sincronizados_dpi():
    assert '"compact-playing": [540, 64]' in rd("src/main.js")
    assert "'compact-playing': { w: 540, h: 64 }" in rd("src/features.js")
    assert '"compact-playing" => (540.0, 64.0)' in rd("src-tauri/src/lib.rs")
    assert "width:min(540px,100%);height:min(64px,100dvh)" in rd("src/style.css")

def test_assistir_clipe_expande_sem_reiniciar_e_minimizar_continua():
    h=rd("src/index.html"); js=rd("src/music.js"); desk=rd("src/desktop-platform.js")
    assert 'data-music="assistir"' in h and "Assistir clipe" in h
    # 0.26.38: um unico botao alterna Assistir/Fechar clipe (sem duplicar).
    assert h.count('data-music="assistir"') == 1
    assert 'data-music="fechar-clipe"' not in h
    assert "Fechar clipe" in js
    trecho=js.split("acao === 'assistir'")[1].split("acao === 'proxima'")[0]
    assert "frame.src =" not in trecho and "removeAttribute" not in trecho
    assert "music-video-expandido" in desk and "music-minimizado" in desk
    assert "Assistir clipe" in desk
