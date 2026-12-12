# Bloco 0.26.37: termos primeiro, perfil, player, historico, separacao.
import os, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def rd(p): return (ROOT/p).read_text(encoding='utf-8')

def test_termos_propriedade_consentimentos_pt_en():
    from tasks import terms
    en=terms.terms('en'); pt=terms.terms('pt-BR')
    assert 'GABRIEL ENRIQUE S.C.' in en['ownership'] and '© 2026' in en['ownership']
    assert 'FUNDADOR' in pt['ownership'] and 'Todos os direitos são reservados' in pt['ownership']
    assert [c['required'] for c in en['consents']]==[True,False,False]  # consolidado
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['MYRA_DATA_DIR']=tmp
        try:
            assert terms.accept_terms(terms.TERMS_VERSION, {})['status']=='erro'
            assert terms.accept_terms(terms.TERMS_VERSION, {'learning':True})['status']=='erro'
            req={c['id']:True for c in terms.CONSENTS if c['required']}
            ok=terms.accept_terms(terms.TERMS_VERSION, req, 'en')
            assert ok['status']=='ok' and ok['accepted_language']=='en'
            assert ok['consents']['learning'] is False
        finally: os.environ.pop('MYRA_DATA_DIR',None)

def test_fluxo_termos_antes_setup_login_boasvindas():
    fluxo=rd('src/install-flow.js')
    ordem=[fluxo.index(x) for x in ('function passoTermos','function passoSetup','function passoLogin','function passoBoasVindas')]
    assert ordem==sorted(ordem)
    assert 'install-age' in fluxo and 'data-required' in fluxo
    assert 'Pular (só local)' not in fluxo

def test_perfil_nome_idade_persistencia_e_adequacao():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['MYRA_DATA_DIR']=tmp
        try:
            from tasks import user_data
            for bad in [('',30),('Ana',2),('Ana',121),('Ana','x')]:
                try:
                    user_data.validate_profile(*bad); raise AssertionError(bad)
                except ValueError: pass
            user_data.save_profile('Ana',15)
            assert user_data.profile()=={'user_name':'Ana','user_age':15,'language':'pt-BR'}
            prompt=user_data.personalization_prompt('pt-BR')
            assert 'Ana' in prompt and 'menor de idade' in prompt
            user_data.save_settings({'user_name':None,'user_age':None})
            assert user_data.profile()['user_name'] is None
        finally: os.environ.pop('MYRA_DATA_DIR',None)

def test_player_clipe_ocultar_sem_sobreposicao():
    html=rd('src/index.html'); js=rd('src/music.js'); css=rd('src/style.css')
    # 0.26.38: barra unica de controles; a antiga fileira duplicada
    # (music-player-actions) foi removida de proposito.
    assert 'music-player-actions' not in html and 'music-clip-wrap' in html
    for acao in ('anterior','pause','proxima','assistir','ocultar-player','encerrar'):
        assert html.count(f'data-music="{acao}"') == 1, acao
    assert 'data-music="ocultar-player"' in html and 'id="music-show-player"' in html
    assert 'Mostrar no compacto' not in html and 'Minimizar compacto' not in html
    assert "playerOculto" in js and "fechar-clipe" in js
    assert 'frame.src =' in js  # tocar; abrir/fechar clipe nao troca src
    assert '.music-tabs{display:grid' in css and 'aspect-ratio:16/9' in css

def test_sem_atividades_historico_automacao_widget():
    desktop=rd('src/desktop.html'); js=rd('src/desktop.js'); widget=rd('src/index.html')
    assert 'data-view="activity"' not in desktop
    assert 'id="automation-history"' in desktop and 'Histórico / Execuções' in desktop
    assert 'automation-history-filter' in desktop and '/tasks/history' in js
    assert 'name==="activity"' in js and 'automation-history' in js
    assert 'id="request-history"' in widget and 'panel-aprovacoes' in widget

def test_separacao_widget_desktop():
    desktop=rd('src/desktop.html'); widget=rd('src/index.html'); extras=rd('src/extras-vida.js')
    assert 'extras-vida.js' not in desktop and 'Vida diária' not in desktop
    assert 'Abrir configurações do widget' in desktop
    assert 'desktop-avatar' not in desktop and 'widget-opacity' not in desktop
    assert "settings-content[data-settings-scope='widget']" in extras
    assert '🎙' not in extras and '📋' not in extras
    assert 'data-settings-scope="plataforma"' not in widget
    assert 'profile-settings.js' in desktop
