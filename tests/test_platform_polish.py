# -*- coding: utf-8 -*-
"""Nav enxuta, contraste claro, i18n completo, plugins e conectar música."""
import html as html_mod
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "src/desktop.html").read_text(encoding="utf-8")
I18N = (ROOT / "src/i18n.js").read_text(encoding="utf-8")
POLISH = (ROOT / "src/desktop-polish.css").read_text(encoding="utf-8")


def _lum(hexcolor):
    c = [int(hexcolor[i:i+2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_nav_enxuta_sem_perder_funcoes():
    nav = re.findall(r'class="nav-item[^"]*" data-view="(\w+)"', HTML)
    assert nav == ["chat", "activity", "projects", "code", "music",
                   "integrations", "plugins", "autonomy", "settings"]
    for view in ("tools", "credentials", "runtime", "models", "setup"):
        assert f'id="view-{view}"' in HTML          # view preservada
        assert f'data-view="{view}"' in HTML        # alcançável via Integrações


def test_contraste_claro_minimo_aa():
    for fg in ("#111827", "#374151", "#4b5563", "#1d4ed8"):
        assert _contrast(fg, "#ffffff") >= 4.5, fg
        assert _contrast(fg, "#f4f6fa") >= 4.5, fg
    assert _contrast("#ffffff", "#111827") >= 4.5
    assert 'body[data-theme="light"] ::placeholder' in POLISH
    assert 'button:disabled' in POLISH


def test_i18n_todos_textos_estaticos_traduzidos():
    keys = set()
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"\s*:', I18N):
        try:
            keys.add(json.loads('"' + m.group(1) + '"'))
        except Exception:
            pass
    texts = set()
    for m in re.findall(r'>([^<]+)<', HTML):
        t = html_mod.unescape(m).strip()
        if t and re.search(r'[A-Za-zÀ-ÿ]', t):
            texts.add(t)
    for m in re.findall(r'(?:title|aria-label|placeholder)="([^"]+)"', HTML):
        t = html_mod.unescape(m).strip()
        if re.search(r'[A-Za-zÀ-ÿ]', t):
            texts.add(t)
    missing = sorted(t for t in texts if t not in keys)
    assert missing == [], f"textos sem tradução PT/EN: {missing[:20]}"


def test_botoes_conectar_spotify_deezer_visiveis():
    assert HTML.count('data-music-connect="spotify"') >= 2  # Música + Integrações
    assert HTML.count('data-music-connect="deezer"') >= 2
    assert "Conectar Spotify" in HTML and "Conectar Deezer" in HTML
    assert 'data-music-test="spotify"' in HTML
    assert 'data-music-disconnect="deezer"' in HTML


def test_plugin_instala_pelo_id_nao_pelo_titulo():
    js = (ROOT / "src/desktop.js").read_text(encoding="utf-8")
    assert 'encodeURIComponent(plugin.id||plugin.name)+"/install-oneclick"' in js
    assert "/plugins/install-jobs/" in js  # acompanha job até pronto/erro


def test_plugin_deteccao_estados(monkeypatch):
    from tasks import plugin_installer as pi
    entry = {"name": "x", "dependencias": [{"tipo": "python", "pacote": "json", "modulo": "json"}]}
    assert pi.detectar(entry, True, True)["estado"] == "pronto"
    assert pi.detectar(entry, False, False)["estado"] == "configurado"
    conta = {"name": "y", "dependencias": [{"tipo": "conta", "campos": [
        {"id": "t", "env": "MYRA_TESTE_INEXISTENTE_XYZ"}]}]}
    monkeypatch.delenv("MYRA_TESTE_INEXISTENTE_XYZ", raising=False)
    assert pi.detectar(conta, False, False)["estado"] == "precisa_voce"


def test_plugin_ja_pronto_nao_reinstala(monkeypatch):
    from tasks import plugin_installer as pi
    entry = {"name": "rss-reader", "title": "Leitor RSS", "scopes": ["read"],
             "dependencias": [], "entrypoint": "tasks.connectors_free:rss_read"}
    monkeypatch.setattr(pi.new_features, "list_plugins",
                        lambda: [{"name": "rss-reader", "enabled": True}])
    monkeypatch.setattr(pi, "healthcheck", lambda e: {"ok": True})
    job = pi.instalar(entry, ["read"])
    assert job["estado"] == "pronto" and job.get("ja_estava_pronto")


def test_music_oauth_config_e_state(tmp_path, monkeypatch):
    from tasks import music
    monkeypatch.setattr(music, "_tokens_file", lambda: tmp_path / "t.json")
    monkeypatch.delenv("MYRA_SPOTIFY_CLIENT_ID", raising=False)
    assert music.spotify_auth_url("http://127.0.0.1:8000/music/spotify/callback")["status"] == "erro"
    assert music.salvar_config("spotify", {"client_id": "abc"})["configurado"]
    d = music.spotify_auth_url("http://127.0.0.1:8000/music/spotify/callback")
    assert d["status"] == "ok" and "state=" in d["url"]
    assert music.spotify_callback("code", "state-errado")["status"] == "erro"
    assert music.testar_conexao("spotify")["conectado"] is False
    assert music.desconectar("spotify")["status"] == "ok"
