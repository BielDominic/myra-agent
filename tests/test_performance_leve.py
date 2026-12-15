from pathlib import Path
R=Path(__file__).resolve().parents[1]
def read(p): return (R/p).read_text(encoding='utf-8')
def test_polling_ocioso_adaptativo():
    assert 'setInterval(pollGlobalCursor, 120)' in read('src/main.js')
    assert 'faixaAtual ? 2000 : 6000' in read('src/music.js')
    assert 'if (!faixaAtual || document.hidden) return;' in read('src/music.js')
    assert 'view-gps' in read('src/gps-skill.js')
    assert 'busy==="on"?1500:6000' in read('src/desktop.js')
def test_scripts_defer_e_logo_leve():
    for f in ('src/index.html','src/desktop.html'):
        s=read(f); assert '<script src=' not in s and '<script defer src=' in s
    assert len(read('src/brand-logo.js')) < 12000
    assert 'aplicar(n.parentNode' not in read('src/brand-logo.js')
def test_blur_com_teto():
    import re
    for f in ('src/desktop-glass.css','src/tabs-glass.css','src/widget-design.css'):
        assert max(map(int,re.findall(r'blur\((\d+)px\)',read(f)))) <= 14
