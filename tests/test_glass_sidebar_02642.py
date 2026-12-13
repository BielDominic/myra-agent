from pathlib import Path
R=Path(__file__).parents[1]
def test_sidebar_a_vidro_flutuante_ligada_por_ultimo():
    h=(R/'src/desktop.html').read_text(encoding='utf-8')
    assert 'desktop-glass.css' in h and h.index('desktop-glass.css')>h.index('lab.css')
    assert 'desktop-editorial.css' not in h
    assert not (R/'src/desktop-editorial.css').exists()
    c=(R/'src/desktop-glass.css').read_text(encoding='utf-8')
    for k in ['backdrop-filter:blur(22px)','border-radius:22px','border-radius:34px',
              '.nav-item.active{background:var(--gl-pill)','data-theme="light"',
              'sidebar-collapsed','prefers-reduced-motion','#send-button']:
        assert k in c, k
    assert 'Boa noite' not in h

def test_logo_oficial_sem_m_generico():
    for f in ('src/desktop.html','src/index.html','src/desktop-welcome.js','src/myra-modal.js','src/local-lock.js','src/install-flow.js'):
        s=(R/f).read_text(encoding='utf-8')
        assert 'myra-logo.svg' not in s and 'myra-logo.png' in s, f
    assert not (R/'src/assets/myra-logo.svg').exists()
    assert 'myra-logo-official.jpg.b64' in (R/'assets/brand/manifest.json').read_text()

def test_claro_degrade_continuo_e_logo_fixa_unica():
    c=(R/'src/desktop-glass.css').read_text(encoding='utf-8')
    assert 'body[data-theme="light"] .app-shell' in c
    assert 'body[data-theme="light"] .topbar{background:transparent' in c
    # Logo fixa unica do Gabriel: sem variante invertida/clara, sem gerador
    assert 'myra-logo-light' not in c
    assert not (R/'scripts/gerar_icones.py').exists()
    assert (R/'src/assets/myra-logo.png').exists()

def test_home_igual_referencia_gabriel():
    h=(R/'src/desktop.html').read_text(encoding='utf-8')
    c=(R/'src/desktop-glass.css').read_text(encoding='utf-8')
    assert 'O que vamos criar hoje?' in h and 'id="welcome-subtitle"' in h
    assert 'Pergunta ou pede uma tarefa...' in h
    assert 'welcome-quick' not in h and 'Biblioteca de plugins</button>' not in h
    for k in ['welcome::after{content:none','#view-chat.view-chat.active>.composer-wrap',
              'max-width:640px','data-view="plugins"] .nav-icon']:
        assert k in c,k
    for tool in ['attach-files-main','prompt-tools-toggle','composer-model','voice-live-toggle','composer-call','send-button']:
        assert tool in h,tool
    js=(R/'src/desktop.js').read_text(encoding='utf-8')
    assert 'is-stop' in js and 'stopCurrentTask' in js
