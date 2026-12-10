# -*- coding: utf-8 -*-
from tasks import music


def test_status_estado_real_sem_fingir_login(monkeypatch, tmp_path):
    monkeypatch.setattr(music.user_data, "data_dir", lambda: tmp_path)
    monkeypatch.delenv("MYRA_SPOTIFY_CLIENT_ID", raising=False)
    status = music.status()
    assert status["spotify"]["conectado"] is False
    assert "Premium" in status["spotify"]["nota"]
    assert status["youtube"]["conectado"] is True
    assert status["open_spotify_librespot"]["instalado"] is False


def test_spotify_sem_client_id_erro_claro(monkeypatch):
    monkeypatch.delenv("MYRA_SPOTIFY_CLIENT_ID", raising=False)
    assert music.spotify_auth_url("http://127.0.0.1:8000/cb")["status"] == "erro"
    assert music.spotify_control("play")["status"] == "erro"


def test_youtube_embed_oficial():
    resultado = music.youtube_embed("https://youtu.be/dQw4w9WgXcQ")
    assert resultado["status"] == "ok"
    assert resultado["embed_url"].startswith(
        "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ")
    assert music.youtube_embed("https://example.com/x")["status"] == "erro"


def test_fila_unificada():
    music._fila.clear()
    music.fila_adicionar({"titulo": "a", "fonte": "youtube"})
    music.fila_adicionar({"titulo": "b", "fonte": "spotify"})
    assert music.fila_proxima()["proxima"]["titulo"] == "a"
    assert len(music.fila_listar()["fila"]) == 1
    music._fila.clear()


def test_rotas_music():
    import agent
    from tasks.routes_media import router as _media_router
    rotas = {getattr(r, "path", "") for r in agent.app.routes}
    rotas |= {getattr(r, "path", "") for r in _media_router.routes}
    assert {"/music/status", "/music/youtube/embed",
            "/music/queue"} <= rotas


def test_login_sem_app_desenvolvedor_para_usuario(tmp_path, monkeypatch):
    """Usuário comum só entra com a conta; app é do projeto, uma vez."""
    from tasks import music
    monkeypatch.setattr(music, "_tokens_file", lambda: tmp_path / "t.json")
    monkeypatch.delenv("MYRA_SPOTIFY_CLIENT_ID", raising=False)
    monkeypatch.delenv("MYRA_DEEZER_APP_ID", raising=False)
    monkeypatch.delenv("MYRA_DEEZER_SECRET", raising=False)
    monkeypatch.setattr(music, "_config_projeto", lambda: {})
    for fn in (music.spotify_auth_url, music.deezer_auth_url):
        r = fn("http://127.0.0.1:8000/music/x/callback")
        assert r["status"] == "erro" and r["precisa_proprietario"] is True
        assert "Você não precisa criar app" in r["result"]
    st = music.status()
    assert st["spotify"]["login_disponivel"] is False
    assert st["spotify"]["configuracao_origem"] == "ausente"
    # App do projeto configurado uma vez -> login direto (PKCE, sem segredo)
    monkeypatch.setattr(music, "_config_projeto",
                        lambda: {"spotify": {"client_id": "id-do-projeto"}})
    r = music.spotify_auth_url("http://127.0.0.1:8000/music/spotify/callback")
    assert r["status"] == "ok" and "client_id=id-do-projeto" in r["url"]
    assert "code_challenge_method=S256" in r["url"]
    assert music.status()["spotify"]["configuracao_origem"] == "projeto"
    html = (music.Path(__file__).resolve().parent.parent
            / "src/desktop.html").read_text(encoding="utf-8")
    # Só YouTube por hora: nada de Spotify/Deezer na interface.
    assert "Conectar Spotify" not in html and "Conectar Deezer" not in html
    assert "Primeira vez? Passo a passo" not in html
