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
    assert {"/music/status", "/music/spotify/search",
            "/music/spotify/control", "/music/youtube/embed",
            "/music/queue"} <= rotas
