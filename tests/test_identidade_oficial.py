"""Identidade visual definitiva: fonte unica versionada + hash,
gerador central, build bloqueia icone velho/generico."""
import base64, hashlib, json, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
def read(p): return (ROOT/p).read_text(encoding='utf-8')

def test_fonte_unica_hash_confere():
    m = json.loads(read('assets/brand/manifest.json'))
    data = base64.b64decode(''.join(read(m['source_file']).split()))
    assert hashlib.sha256(data).hexdigest() == m['sha256']
    assert data[:2] == b'\xff\xd8'  # JPEG da foto enviada

def test_gerador_deriva_sem_redesenhar_e_falha_claro():
    g = read('scripts/gerar_icones.py')
    assert 'desenhar' not in g and 'ImageDraw' not in g
    assert 'hash da logo divergente' in g and 'SystemExit(1)' in g
    for alvo in ('icon.ico','icon.icns','myra-logo.png','favicon.png'):
        assert alvo in g
    assert 'gerar_icones' in read('scripts/gerar_identidade.py')

def test_build_bloqueia_icone_velho():
    b = read('src-tauri/build.rs')
    assert '.myra-brand.json' in b and 'panic!' in b
    assert 'gerar_icones.py' in b
    conf = json.loads(read('src-tauri/tauri.conf.json'))
    assert 'icons/icon.ico' in conf['bundle']['icon']
    assert 'icons/icon.icns' in conf['bundle']['icon']

def test_fluxos_geram_antes_de_compilar():
    assert 'gerar_icones.py' in read('scripts/atualizar_e_abrir.ps1')
    sh = read('scripts/atualizar_e_abrir.sh')
    assert 'gerar_icones.py' in sh and 'gerar_icones.py || true' not in sh
    assert 'gerar_icones' in read('scripts/build-windows-installer.ps1')
    assert 'gerar_icones' in read('scripts/build-macos-app.sh')
    assert 'gerar_icones.py' in read('.github/workflows/tests.yml')
    assert 'gerar_icones.py' in read('tasks/updater.py')

def test_frontend_usa_png_oficial_sem_logo_duplicada():
    for f in ('src/desktop.html','src/index.html'):
        assert 'assets/myra-logo.png' in read(f)
        assert 'assets/favicon.png' in read(f)
    # Mascote continua no widget/miniplayer (logo nao substitui)
    assert 'myra-orb' in read('src/index.html')
