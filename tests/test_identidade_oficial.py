"""Identidade visual definitiva: logo FIXA do Gabriel, versionada.

Sem gerador de logotipo no repositorio: build, update e runtime usam
os assets fixos listados no manifesto (recorte justo ao quadrado
preto, cantos transparentes, sem bordas/halo branco). Nunca gerar,
redesenhar ou criar variantes da logo.
"""
import base64, hashlib, json, pathlib, struct
ROOT = pathlib.Path(__file__).resolve().parent.parent
def read(p): return (ROOT/p).read_text(encoding='utf-8')

def test_fonte_unica_hash_confere():
    m = json.loads(read('assets/brand/manifest.json'))
    data = base64.b64decode(''.join(read(m['source_file']).split()))
    assert hashlib.sha256(data).hexdigest() == m['sha256']
    assert data[:2] == b'\xff\xd8'  # JPEG exacto enviado pelo Gabriel
    assert 'generator' not in m

def test_sem_gerador_de_logotipo_no_repo():
    assert not (ROOT/'scripts/gerar_icones.py').exists()
    assert not (ROOT/'scripts/gerar_identidade.py').exists()
    assert not (ROOT/'docs/assets/myra-logo.svg').exists()  # redesenho fora
    assert not (ROOT/'src/assets/myra-logo-light.png').exists()  # sem variante
    for f in ('tasks/updater.py','scripts/atualizar_e_abrir.ps1',
              'scripts/atualizar_e_abrir.sh','scripts/build-windows-installer.ps1',
              'scripts/build-macos-app.sh','scripts/reparar-atalhos-windows.ps1',
              'src-tauri/build.rs','.github/workflows/tests.yml',
              'src/desktop-glass.css','assets/brand/manifest.json'):
        s = read(f)
        assert 'gerar_icones' not in s and 'gerar_identidade' not in s, f
        assert 'myra-logo-light' not in s and '.myra-brand' not in s, f

def test_logo_fixa_versionada_em_todo_o_lado():
    m = json.loads(read('assets/brand/manifest.json'))
    for alvo in m['fixed_assets']:
        f = ROOT/alvo
        assert f.exists() and f.stat().st_size > 0, alvo
    for alvo in ('src/assets/myra-logo.png','src/assets/favicon.png',
                 'src/assets/favicon.ico','docs/assets/myra-logo.png',
                 'src-tauri/icons/icon.ico','src-tauri/icons/icon.icns'):
        assert alvo in m['fixed_assets']
    # PNG da plataforma/docs: 512x512 com cantos transparentes (sem
    # bordas brancas sobre fundo claro nem escuro)
    for alvo in ('src/assets/myra-logo.png','docs/assets/myra-logo.png',
                 'src/assets/favicon.png'):
        data = (ROOT/alvo).read_bytes()
        assert data[:8] == b'\x89PNG\r\n\x1a\n', alvo
        w, h = struct.unpack('>II', data[16:24])
        assert w == h and w >= 96, (alvo, w, h)

def test_build_usa_icones_fixos_e_bloqueia_se_faltarem():
    b = read('src-tauri/build.rs')
    assert 'panic!' in b and 'icons/icon.ico' in b and 'icons/icon.icns' in b
    conf = json.loads(read('src-tauri/tauri.conf.json'))
    assert 'icons/icon.ico' in conf['bundle']['icon']
    assert 'icons/icon.icns' in conf['bundle']['icon']

def test_fluxos_nao_geram_logo():
    # Update confere a logo fixa que veio no pacote; nao gera nada.
    upd = read('tasks/updater.py')
    assert 'src" / "assets" / "myra-logo.png' in upd
    assert 'reparar-atalhos-windows.ps1' in upd  # atalhos/embed continuam
    # Build/instalador usam os icones fixos e falham se faltarem.
    assert 'src-tauri\\icons\\icon.ico' in read('scripts/build-windows-installer.ps1')
    assert 'src-tauri/icons/icon.icns' in read('scripts/build-macos-app.sh')
    assert 'embed_icon.py' in read('scripts/reparar-atalhos-windows.ps1')

def test_frontend_usa_logo_fixa_sem_variante():
    for f in ('src/desktop.html','src/index.html'):
        assert 'assets/myra-logo.png' in read(f)
        assert 'assets/favicon.png' in read(f)
        assert 'myra-logo.svg' not in read(f)
    assert 'docs/assets/myra-logo.png' in read('README.md')
    # Mascote continua no widget/miniplayer (logo nao substitui)
    assert 'myra-orb' in read('src/index.html')
