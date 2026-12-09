# -*- coding: utf-8 -*-
"""Busca unificada do player: nome/artista, sem pedir link.

Rede e yt-dlp sempre mockados: nenhum teste toca a internet.
"""
import io
import json
import sys
import types
from pathlib import Path

import pytest

from tasks import music

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _dados_tmp(monkeypatch, tmp_path):
    monkeypatch.setattr(music.user_data, "data_dir", lambda: tmp_path)
    return tmp_path


def _yt_dlp_falso(monkeypatch, entries=None, erro=None):
    modulo = types.ModuleType("yt_dlp")
    chamadas = []

    class YoutubeDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, alvo, download=False):
            chamadas.append((alvo, download, self.opts))
            if erro:
                raise erro
            return {"entries": entries or []}

    modulo.YoutubeDL = YoutubeDL
    monkeypatch.setitem(sys.modules, "yt_dlp", modulo)
    return chamadas


_ENTRIES_YT = [
    {"id": "dQw4w9WgXcQ", "title": "Never Gonna Give You Up",
     "uploader": "Rick Astley", "duration": 213,
     "thumbnails": [{"url": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hq.jpg"}]},
    {"id": "curto", "title": "inválido"}, None,
]


def test_youtube_busca_por_nome_sem_link(monkeypatch):
    chamadas = _yt_dlp_falso(monkeypatch, _ENTRIES_YT)
    r = music.buscar("rick astley", "youtube")
    assert chamadas[0][0] == "ytsearch10:rick astley"
    assert chamadas[0][1] is False  # nunca baixa
    assert chamadas[0][2]["skip_download"] is True
    assert r["status"] == "ok" and r["fonte"] == "youtube"
    (item,) = r["resultados"]
    assert item == {
        "fonte": "youtube", "id": "dQw4w9WgXcQ",
        "titulo": "Never Gonna Give You Up", "artista": "Rick Astley",
        "duracao_seg": 213,
        "capa_url": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hq.jpg",
        "uri": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "video_id": "dQw4w9WgXcQ", "preview_url": "",
        "link": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
    assert r["estado_fonte"]["conectado"] is True


def test_youtube_falha_erro_claro(monkeypatch):
    _yt_dlp_falso(monkeypatch, erro=RuntimeError("sem rede"))
    r = music.buscar("x", "youtube")
    assert r["status"] == "erro" and r["resultados"] == []
    assert "YouTube" in r["result"] and "sem rede" in r["result"]


def _deezer_falso(monkeypatch, payload):
    urls = []

    class Resposta(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def urlopen(req, timeout=None):
        urls.append(req.full_url)
        return Resposta(json.dumps(payload).encode())

    monkeypatch.setattr(music.urllib.request, "urlopen", urlopen)
    return urls


def test_deezer_busca_publica_normaliza_e_preview(monkeypatch):
    urls = _deezer_falso(monkeypatch, {"data": [{
        "id": 3135556, "title": "Harder, Better, Faster, Stronger",
        "duration": 224, "preview": "https://cdns-preview.dzcdn.net/x.mp3",
        "link": "https://www.deezer.com/track/3135556",
        "artist": {"name": "Daft Punk"},
        "album": {"cover_medium": "https://e-cdns-images.dzcdn.net/c.jpg"}}]})
    r = music.buscar("daft punk", "deezer")
    assert urls[0].startswith("https://api.deezer.com/search?")
    assert "q=daft+punk" in urls[0]
    assert r["status"] == "ok"
    (item,) = r["resultados"]
    assert item["fonte"] == "deezer" and item["id"] == "3135556"
    assert item["artista"] == "Daft Punk" and item["duracao_seg"] == 224
    assert item["preview_url"].endswith("x.mp3")
    assert item["capa_url"].endswith("c.jpg")
    # Desconectado é honesto: preview 30s, sem fingir faixa completa.
    assert r["estado_fonte"]["conectado"] is False
    assert "preview oficial de 30s" in r["aviso"]


def test_deezer_erro_da_api(monkeypatch):
    _deezer_falso(monkeypatch, {"error": {"message": "quota"}})
    r = music.buscar("x", "deezer")
    assert r["status"] == "erro" and "quota" in r["result"]


def _spotify_conectado(monkeypatch, payload):
    music._save_tokens({"spotify": {"access_token": "tok-teste"}})
    monkeypatch.setattr(music, "spotify_buscar",
                        lambda q, limit=10: {"status": "ok",
                                             "result": payload})


def test_spotify_normaliza(monkeypatch):
    _spotify_conectado(monkeypatch, {"tracks": {"items": [{
        "id": "abc123", "name": "Música", "duration_ms": 201000,
        "uri": "spotify:track:abc123",
        "artists": [{"name": "Artista"}, {"name": "Convidado"}],
        "album": {"images": [{"url": "https://i.scdn.co/image/capa.jpg"}]},
        "external_urls": {"spotify": "https://open.spotify.com/track/abc123"},
    }]}})
    r = music.buscar("musica", "spotify")
    (item,) = r["resultados"]
    assert item["fonte"] == "spotify" and item["uri"] == "spotify:track:abc123"
    assert item["artista"] == "Artista, Convidado"
    assert item["duracao_seg"] == 201
    assert item["capa_url"].endswith("capa.jpg")
    assert r["estado_fonte"]["conectado"] is True


def test_spotify_desconectado_explicito_erro_honesto():
    r = music.buscar("musica", "spotify")
    assert r["status"] == "erro" and r["resultados"] == []
    assert "desconectado" in r["result"]
    assert r["fallback"] is False  # aba escolhida não troca em silêncio


def test_auto_padrao_youtube_funciona_sem_conta(monkeypatch):
    _yt_dlp_falso(monkeypatch, _ENTRIES_YT)
    assert music.fonte_predominante() == "youtube"
    r = music.buscar("rick astley", "auto")
    assert r["status"] == "ok" and r["fonte"] == "youtube"
    assert r["fonte_predominante"] == "youtube" and r["fallback"] is False


def test_auto_spotify_desconectado_cai_youtube_com_aviso(monkeypatch):
    _yt_dlp_falso(monkeypatch, _ENTRIES_YT)
    assert music.definir_preferencias("spotify")["status"] == "ok"
    r = music.buscar("rick astley", "auto")
    assert r["status"] == "ok" and r["fonte"] == "youtube"
    assert r["fallback"] is True and r["fallback_de"] == "spotify"
    assert "desconectado" in r["aviso"] and "YouTube" in r["aviso"]
    assert r["resultados"]


def test_auto_deezer_ok_nao_cai(monkeypatch):
    _deezer_falso(monkeypatch, {"data": []})
    music.definir_preferencias("deezer")
    r = music.buscar("x", "auto")
    assert r["fonte"] == "deezer" and r["fallback"] is False


def test_predominante_persiste_em_settings(_dados_tmp):
    (_dados_tmp / "settings.json").write_text(
        json.dumps({"language": "pt-BR"}), encoding="utf-8")
    r = music.definir_preferencias("deezer")
    assert r["music_fonte_predominante"] == "deezer"
    salvo = json.loads((_dados_tmp / "settings.json").read_text())
    assert salvo["music_fonte_predominante"] == "deezer"
    assert salvo["language"] == "pt-BR"  # não apaga o resto
    assert music.preferencias()["fonte_predominante"] == "deezer"
    assert music.definir_preferencias("tidal")["status"] == "erro"
    assert music.fonte_predominante() == "deezer"


def test_busca_vazia_e_fonte_invalida():
    assert music.buscar("  ", "auto")["status"] == "erro"
    assert "nome da música" in music.buscar("", "auto")["result"]
    assert music.buscar("x", "tidal")["status"] == "erro"


def test_rotas_search_e_preferences():
    from tasks.routes_media import router
    rotas = {(getattr(r, "path", ""), m)
             for r in router.routes for m in (r.methods or set())}
    assert ("/music/search", "GET") in rotas
    assert ("/music/preferences", "GET") in rotas
    assert ("/music/preferences", "POST") in rotas


def test_ui_busca_por_nome_abas_e_link_opcional():
    html = (RAIZ / "src/index.html").read_text(encoding="utf-8")
    js = (RAIZ / "src/music.js").read_text(encoding="utf-8")
    css = (RAIZ / "src/style.css").read_text(encoding="utf-8")
    # Campo principal é busca por nome/artista, nunca pede link.
    assert 'placeholder="Buscar música ou artista…"' in html
    assert "Link do YouTube ou busca" not in html
    # Link só avançado recolhido.
    assert '<details class="music-advanced">' in html
    assert "Link do YouTube (opcional)" in html
    # Abas separadas com estado conectado/desconectado.
    for fonte in ("spotify", "deezer", "youtube"):
        assert f'class="music-tab" data-fonte="{fonte}"' in html
    assert "music-tab-state" in html and "desconectado" in js
    # Resultados clicáveis capa/título/artista/duração; tocar por fonte.
    assert 'id="music-results"' in html
    assert "capa_url" in js and "duracao_seg" in js
    assert "/music/search?" in js and "youtube/embed" in js
    assert "preview_url" in js and "spotify/control" in js
    # Fonte predominante nas configurações do WIDGET, persistida.
    trecho = html.split('id="music-fonte-predominante"')[0]
    assert trecho.rfind('data-scope="widget"') > trecho.rfind(
        'data-scope="plataforma"')
    assert "myra-music-fonte-predominante" in js
    assert "/music/preferences" in js
    # Compacto intocado; expandido rola dentro da ilha opaca.
    assert 'body[data-compact="on"] .music-extra' in css
    assert "overflow-y:auto" in css
    assert 'body[data-music-open="on"]:not([data-compact="on"]) ' \
           '.island.idle{height:min(480px,100dvh)}' in css
