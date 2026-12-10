from pathlib import Path
R = Path(__file__).parents[1]

def test_abas_vidro_ligadas_depois_do_glass():
    h = (R / 'src/desktop.html').read_text(encoding='utf-8')
    assert 'tabs-glass.css' in h
    assert h.index('tabs-glass.css') > h.index('desktop-glass.css')

def test_todas_as_abas_no_padrao_vidro():
    c = (R / 'src/tabs-glass.css').read_text(encoding='utf-8')
    for view in ('#view-code', '#view-lab'):
        assert view in c, view
    for cls in ('.page-view', '.project-grid', '.integration-card', '.plugin-grid',
                '.music-search-big', '.workbench', '.file-rail', '.editor-pane',
                '.preview-pane', '.activity-step', '.cognitive-grid',
                '.lab-tabs', '.lab-ov-card', '.settings-nav', '.setting-row',
                '.model-row', '.search-field', '.primary-button', '.soft-button'):
        assert cls in c, cls
    assert 'backdrop-filter:blur(20px)' in c
    assert 'body[data-theme="light"]' in c
    assert 'prefers-reduced-motion' in c

def test_abas_nao_tocam_sidebar_home_prompt():
    c = (R / 'src/tabs-glass.css').read_text(encoding='utf-8')
    for forbidden in ('.sidebar', '#view-chat', '.composer', '.welcome', '.nav-item'):
        assert forbidden not in c, forbidden

def test_sem_spotify_deezer_nas_abas():
    c = (R / 'src/tabs-glass.css').read_text(encoding='utf-8').lower()
    assert 'spotify' not in c and 'deezer' not in c
