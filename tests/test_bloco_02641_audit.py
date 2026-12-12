# -*- coding: utf-8 -*-
"""0.26.41 auditoria pré-publicação: sintaxe JS, sincronia de versão,
escopo de auth dos callbacks e release notes só da versão atual."""
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


def test_todos_js_com_sintaxe_valida():
    node = shutil.which("node")
    if not node:
        pytest.skip("node ausente neste ambiente")
    falhas = []
    for js in sorted((ROOT / "src").rglob("*.js")):
        r = subprocess.run([node, "--check", str(js)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            falhas.append(f"{js.relative_to(ROOT)}: {r.stderr.strip()[:200]}")
    assert falhas == []


def test_versao_sincronizada_todo_lado():
    sys.path.insert(0, str(ROOT / "scripts"))
    import prepare_release
    assert prepare_release.version_mismatches() == []
    from tasks.version import VERSION
    assert f"MYRA · {VERSION}" in read("src/lab.js")
    assert VERSION in read("docs/CHANGELOG.md").split("## 0.26.40")[0]


def test_welcome_atualizado_e_so_versao_atual():
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_welcome
    for path, content in generate_welcome.render().items():
        assert path.read_text(encoding="utf-8") == content, path
    welcome = read("docs/WELCOME.md")
    assert "## 0.26.40" not in welcome  # novidades só da versão atual


def test_release_notes_so_versao_atual():
    sys.path.insert(0, str(ROOT / "scripts"))
    import prepare_release
    notes = prepare_release.release_notes()
    from tasks.version import VERSION
    assert notes.startswith(f"# Myra {VERSION}")
    # So a versao atual: nada de seccoes antigas (sugestoes foi 0.26.41).
    assert "## 0.26.40" not in notes and "## 0.26.41" not in notes
    assert len(notes.strip().splitlines()) > 3


def test_callbacks_oauth_exigem_write_nao_read():
    from tasks.local_auth import required_scope
    for path in ("/music/spotify/callback", "/music/deezer/callback",
                 "/music/spotify/auth", "/music/deezer/auth"):
        assert required_scope("GET", path) == "write", path
    assert required_scope("GET", "/music/status") == "read"
    assert required_scope("GET", "/health") == "read"


def test_sem_spotify_deezer_visivel_widget_plataforma():
    for html in ("src/index.html", "src/desktop.html"):
        texto = read(html)
        assert "Spotify" not in texto and "Deezer" not in texto, html
    assert "music-fonte-predominante" not in read("src/index.html")


def test_extras_so_widget_sem_painel_desktop():
    desktop = read("src/desktop.html")
    assert "extras-vida" not in desktop and "widget-extras" not in desktop
    assert "open-widget-settings" in desktop


def test_sugestoes_com_campo_livre_pt_en():
    js = read("src/reply-suggestions.js")
    assert "Ou escreva seu comentário" in js
    assert "Or write your own comment" in js
    assert "reply-free-comment" in read("src/reply-suggestions.css")
