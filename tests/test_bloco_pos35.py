# -*- coding: utf-8 -*-
"""Marquee calmo, volume fonte única, clipe estável, layout responsivo."""
from pathlib import Path
ROOT = Path(__file__).parent.parent
def rd(p): return (ROOT / p).read_text(encoding="utf-8")

def test_marquee_calmo_sem_repaint():
    js = rd("src/music.js")
    assert "scrollWidth / 2 / 5" in js and "Math.max(18" in js
    assert "marqueeTexto" in js

def test_volume_fonte_unica_sistema():
    js = rd("src/music.js")
    assert "audio.volume = 1" in js
    assert "audio.volume = vol / 100" not in js
    assert "GetMasterVolumeLevelScalar falhou" in rd("tasks/system_volume.py")

def test_clipe_e_layout():
    assert "clipeAberto" in rd("src/music.js")
    css = rd("src/style.css")
    assert "#widget-extras{position:static" in css
    assert "@media (max-width:460px)" in css
    assert "aspect-ratio:16/9" in css

def test_boas_vindas_redesenho():
    js, css = rd("src/desktop-welcome.js"), rd("src/desktop-polish.css")
    assert "welcome-hero" in js and "welcome-card" in js
    assert "welcome-chip" in js
    assert "@media (max-width:640px)" in css
    assert "position:sticky" in css


def test_esconder_player_clique_no_svg_e_janela_encolhe():
    js = rd("src/music.js")
    assert "ev.target.closest('[data-music]')" in js
    assert "playerOculto=true" in js  # ocultar reversivel, sem mudar o modo
    assert "myra-music-player-hidden" in js
    main = rd("src/main.js")
    assert 'addEventListener("myra-music-visibility"' in main
    css = rd("src/style.css")
    assert '[data-music-player-visible="off"] .music-miniplayer{display:none!important}' in css


def test_icones_player_svg_premium_sem_emoji():
    html, js, plat = rd("src/index.html"), rd("src/music.js"), rd("src/desktop-platform.js")
    for entidade in ("&#128269;", "&#9198;", "&#9197;", "&#128266;", "&#9654; Clipe"):
        assert entidade not in html, entidade
    assert html.count('class="music-icon"') >= 10
    assert "MUSIC_ICONS" in plat
    assert 'class="music-icon"' in js
    assert ".music-icon{" in rd("src/style.css")
    assert ".music-icon{" in rd("src/desktop-platform.css")


def test_extras_descobrivel_botao_menu_configuracoes():
    html, main, extras = rd("src/index.html"), rd("src/main.js"), rd("src/widget-extras.js")
    assert 'id="btn-extras"' in html and 'id="btn-open-extras"' in html
    assert "Extras do widget" in html
    assert 'extras.textContent = "Extras…"' in main
    assert "myraWidgetExtras.abrir()" in main
    assert "myra-extras-open" in extras and "myra-extras-open" in main
    assert "btn-open-extras" in extras and "btn-extras" in extras
    # menu direito no compacto expande antes de mostrar (56x56 cortava)
    assert 'document.body.dataset.compact === "on"' in main.split("Extras…")[1][:1200]

def test_drag_drop_tauri_arquivo_texto_link():
    import json
    conf = json.loads(rd("src-tauri/tauri.conf.json"))
    janelas = {w["label"]: w for w in conf["app"]["windows"]}
    assert janelas["main"]["dragDropEnabled"] is False
    assert janelas["desktop"]["dragDropEnabled"] is False
    main = rd("src/main.js")
    assert 'getData("text/uri-list")' in main
    assert "Abrir link" in main and "Ler imagem" in main
    assert 'dropEffect = "copy"' in main


def test_configuracoes_widget_sobrevivem_atualizacao(tmp_path=None):
    # Backend: espelho na pasta de dados (updater nao toca), allowlist,
    # merge e remocao; arquivo fora da arvore de codigo.
    import os, tempfile
    from pathlib import Path as _P
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["MYRA_DATA_DIR"] = tmp
        try:
            from tasks import widget_local_settings as rp
            assert rp.load() == {}
            salvo = rp.save({
                "myra-theme": "light", "myra-compact": "on",
                "myra-music-compacto-modo": "nunca",
                "chave-estranha": "x", "myra-lang": 123})
            assert salvo == {"myra-theme": "light", "myra-compact": "on",
                             "myra-music-compacto-modo": "nunca"}
            # "Atualizacao": codigo trocado, pasta de dados intacta ->
            # reler devolve tudo; merge parcial nao apaga o resto.
            rp.save({"myra-theme": "dark"})
            relido = rp.load()
            assert relido["myra-theme"] == "dark"
            assert relido["myra-compact"] == "on"
            rp.save({"myra-compact": None})
            assert "myra-compact" not in rp.load()
            assert _P(tmp, "widget_local_settings.json").exists()
        finally:
            os.environ.pop("MYRA_DATA_DIR", None)
    # Frontend: migracao + restauracao + interceptacao de mudancas.
    sync = rd("src/widget-settings-sync.js")
    assert "Migracao" in sync and "location.reload()" in sync
    assert "localStorage.setItem = function" in sync
    assert "widget-settings-sync.js" in rd("src/index.html")
    assert "_widget_local.load()" in rd("tasks/routes_phases.py")


def test_atualizacao_release_baixa_substitui_preserva_dados():
    import io, os, tempfile, zipfile
    from pathlib import Path as _P
    with tempfile.TemporaryDirectory() as tmp:
        root = _P(tmp) / "instalacao"; dados = _P(tmp) / "dados"
        (root / "workspace").mkdir(parents=True)
        (root / "config").mkdir(); (root / "logs").mkdir()
        (root / "clients" / "webui-custom").mkdir(parents=True)
        (root / "agent.py").write_text("# velho")
        (root / ".env").write_text("CHAVE_DO_DONO=1")
        (root / "workspace" / "projeto.txt").write_text("meu projeto")
        (root / "config" / "oauth_apps.json").write_text('{"local": true}')
        (root / "logs" / "myra.log").write_text("log")
        (root / "clients" / "webui-custom" / "x.py").write_text("obsoleto")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("myra-0.26.99/agent.py", "# novo")
            z.writestr("myra-0.26.99/tasks/version.py",
                       'VERSION = "0.26.99"\n')
            z.writestr("myra-0.26.99/config/oauth_apps.json",
                       '{"local": false}')
        pacote = buf.getvalue()
        os.environ["MYRA_DATA_DIR"] = str(dados)
        try:
            from tasks import updater
            def fake_fetch(url):
                if "releases/latest" in url:
                    return {"tag_name": "v0.26.99", "name": "Myra 0.26.99",
                            "html_url": "https://example.invalid/r",
                            "zipball_url": "https://example.invalid/zipball",
                            "assets": [{"name": "outro.zip",
                                        "browser_download_url": "https://example.invalid/o"},
                                       {"name": "myra-0.26.99.zip",
                                        "browser_download_url": "https://example.invalid/myra",
                                        "digest": "sha256:" + __import__("hashlib").sha256(pacote).hexdigest()}],
                            "body": "novidades"}
                raise RuntimeError("sem branch neste teste")
            def fake_download(url, dest):
                assert url.endswith("/myra"), url  # asset da Myra
                _P(dest).write_bytes(pacote)
                import hashlib
                return hashlib.sha256(pacote).hexdigest()
            info = updater.check(fetch_json=fake_fetch, root=root)
            assert info["update_available"] and info["latest"]["kind"] == "release", info
            resultado = updater.apply(True, fetch_json=fake_fetch,
                                      download=fake_download, root=root)
            assert resultado["state"] == "applied", resultado
        finally:
            os.environ.pop("MYRA_DATA_DIR", None)
        assert (root / "agent.py").read_text() == "# novo"
        assert '0.26.99' in (root / "tasks" / "version.py").read_text()
        # Dados e configuracao do dono intactos; obsoleto removido.
        assert (root / ".env").read_text() == "CHAVE_DO_DONO=1"
        assert (root / "workspace" / "projeto.txt").read_text() == "meu projeto"
        assert (root / "config" / "oauth_apps.json").read_text() == '{"local": true}'
        assert (root / "logs" / "myra.log").read_text() == "log"
        assert not (root / "clients").exists()
        assert list((dados / "update-backup").iterdir())  # backup p/ rollback
