# -*- coding: utf-8 -*-
"""Player de música unificado: Spotify, Deezer e YouTube (oficiais).

Regras (usuário concordou com os termos do Spotify):
- Só a conta do próprio usuário, via OAuth oficial de cada serviço.
  Nenhuma chave de outra pessoa, nenhum contorno de Premium, anúncios,
  DRM ou limites. Controle de reprodução do Spotify exige Premium
  (regra do Spotify, mostrada honestamente quando a API recusa).
- YouTube: incorporação oficial (iframe do youtube-nocookie + IFrame
  Player API) dentro da plataforma/chat/widget, sem sair e sem
  contornar anúncios. Só vídeos incorporáveis tocam; o resto dá erro
  claro do próprio player.
- "Open Spotify" (librespot, MIT): cliente open source opcional para a
  conta do próprio usuário. Não é incluído por padrão: exige Premium
  para reproduzir, pode quebrar quando o Spotify muda o protocolo e o
  uso fica sujeito aos termos do Spotify. Documentado, não fingido.
- Estado real: conectado/desconectado por serviço, sem fingir login.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import urllib.parse
import urllib.request
from pathlib import Path

from tasks import user_data

SPOTIFY_SCOPES = ("user-read-playback-state user-modify-playback-state "
                  "user-read-currently-playing playlist-read-private")
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _tokens_file() -> Path:
    return user_data.data_dir() / "music_tokens.json"


def _tokens() -> dict:
    try:
        return json.loads(_tokens_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_tokens(tokens: dict) -> None:
    path = _tokens_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tokens), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def status() -> dict:
    tokens = _tokens()
    return {
        "spotify": {
            "conectado": bool(tokens.get("spotify", {}).get("access_token")),
            "client_id_configurado": bool(os.getenv("MYRA_SPOTIFY_CLIENT_ID")),
            "nota": "OAuth oficial da sua conta; controlar reprodução "
                    "exige Spotify Premium (regra do Spotify).",
        },
        "deezer": {
            "conectado": bool(tokens.get("deezer", {}).get("access_token")),
            "app_id_configurado": bool(os.getenv("MYRA_DEEZER_APP_ID")),
            "nota": "OAuth oficial da sua conta Deezer; reprodução "
                    "completa depende do plano/conta.",
        },
        "youtube": {
            "conectado": True,
            "nota": "Player incorporado oficial (youtube-nocookie), "
                    "anúncios e regras do YouTube valem normalmente.",
        },
        "open_spotify_librespot": {
            "instalado": False,
            "nota": "Opcional, MIT, só conta própria e Premium; pode "
                    "quebrar com mudanças do Spotify. Não incluído "
                    "por padrão; termos do Spotify continuam valendo.",
        },
    }


# --- OAuth oficial (PKCE no Spotify, sem segredo no código) -------------
def spotify_auth_url(redirect_uri: str) -> dict:
    client_id = os.getenv("MYRA_SPOTIFY_CLIENT_ID", "")
    if not client_id:
        return {"status": "erro", "result":
                "Configure MYRA_SPOTIFY_CLIENT_ID (app gratuito em "
                "developer.spotify.com) para conectar sua conta."}
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    tokens = _tokens()
    tokens.setdefault("spotify", {})["code_verifier"] = verifier
    _save_tokens(tokens)
    params = urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code",
        "redirect_uri": redirect_uri, "scope": SPOTIFY_SCOPES,
        "code_challenge_method": "S256", "code_challenge": challenge})
    return {"status": "ok",
            "url": f"https://accounts.spotify.com/authorize?{params}"}


def deezer_auth_url(redirect_uri: str) -> dict:
    app_id = os.getenv("MYRA_DEEZER_APP_ID", "")
    if not app_id:
        return {"status": "erro", "result":
                "Configure MYRA_DEEZER_APP_ID (app gratuito em "
                "developers.deezer.com) para conectar sua conta."}
    params = urllib.parse.urlencode({
        "app_id": app_id, "redirect_uri": redirect_uri,
        "perms": "basic_access,manage_library,listening_history"})
    return {"status": "ok",
            "url": f"https://connect.deezer.com/oauth/auth.php?{params}"}


def desconectar(servico: str) -> dict:
    tokens = _tokens()
    tokens.pop(servico, None)
    _save_tokens(tokens)
    return {"status": "ok", "result": f"{servico} desconectado."}


# --- Spotify Web API (conta do usuário) ---------------------------------
def _spotify(method: str, path: str, body=None, params=None):
    token = _tokens().get("spotify", {}).get("access_token")
    if not token:
        return {"status": "erro", "result":
                "Spotify não conectado. Conecte sua conta em Conectores."}
    url = "https://api.spotify.com/v1" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            texto = resp.read().decode()
            return {"status": "ok",
                    "result": json.loads(texto) if texto else {}}
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            return {"status": "erro", "result":
                    "O Spotify recusou (403): controlar a reprodução "
                    "exige Premium e um aparelho ativo na sua conta."}
        if exc.code == 404:
            return {"status": "erro", "result":
                    "Nenhum aparelho Spotify ativo. Abra o Spotify num "
                    "aparelho e tente de novo."}
        return {"status": "erro", "result": f"Spotify HTTP {exc.code}"}
    except Exception as exc:  # rede etc.
        return {"status": "erro", "result": f"Spotify: {exc}"}


def spotify_buscar(query: str, limit: int = 10) -> dict:
    return _spotify("GET", "/search",
                    params={"q": query, "type": "track", "limit": limit})


def spotify_control(acao: str, uri: str = None, volume: int = None,
                    device_id: str = None) -> dict:
    """play/pause/proxima/anterior/volume/fila/aparelhos/estado."""
    params = {"device_id": device_id} if device_id else None
    if acao == "play":
        body = {"uris": [uri]} if uri else None
        return _spotify("PUT", "/me/player/play", body, params)
    if acao == "pause":
        return _spotify("PUT", "/me/player/pause", None, params)
    if acao == "proxima":
        return _spotify("POST", "/me/player/next", None, params)
    if acao == "anterior":
        return _spotify("POST", "/me/player/previous", None, params)
    if acao == "volume":
        nivel = max(0, min(100, int(volume or 50)))
        return _spotify("PUT", "/me/player/volume", None,
                        {**(params or {}), "volume_percent": nivel})
    if acao == "fila" and uri:
        return _spotify("POST", "/me/player/queue", None,
                        {**(params or {}), "uri": uri})
    if acao == "aparelhos":
        return _spotify("GET", "/me/player/devices")
    if acao == "estado":
        return _spotify("GET", "/me/player")
    return {"status": "erro", "result": f"ação desconhecida: {acao}"}


# --- YouTube incorporado oficial -----------------------------------------
def youtube_video_id(url_ou_id: str) -> str | None:
    texto = (url_ou_id or "").strip()
    if _YT_ID.match(texto):
        return texto
    parsed = urllib.parse.urlparse(texto)
    if parsed.netloc.endswith("youtu.be"):
        candidato = parsed.path.strip("/").split("/")[0]
    elif "youtube" in parsed.netloc:
        candidato = urllib.parse.parse_qs(parsed.query).get("v", [""])[0]
        if not candidato and "/shorts/" in parsed.path:
            candidato = parsed.path.split("/shorts/")[1].split("/")[0]
    else:
        return None
    return candidato if _YT_ID.match(candidato or "") else None


def youtube_embed(url_ou_id: str, autoplay: bool = False) -> dict:
    video_id = youtube_video_id(url_ou_id)
    if not video_id:
        return {"status": "erro", "result":
                "Link/ID do YouTube não reconhecido."}
    params = urllib.parse.urlencode({
        "enablejsapi": 1, "rel": 0,
        "autoplay": 1 if autoplay else 0})
    return {"status": "ok", "video_id": video_id,
            "embed_url":
                f"https://www.youtube-nocookie.com/embed/{video_id}?{params}",
            "nota": "Player oficial incorporado; anúncios/regras do "
                    "YouTube valem, vídeos não incorporáveis dão erro "
                    "do próprio YouTube."}


# --- Fila local unificada (chat/voz/widget) ------------------------------
_fila: list[dict] = []


def fila_adicionar(item: dict) -> dict:
    _fila.append(item)
    return {"status": "ok", "fila": list(_fila)}


def fila_listar() -> dict:
    return {"status": "ok", "fila": list(_fila)}


def fila_proxima() -> dict:
    proxima = _fila.pop(0) if _fila else None
    return {"status": "ok", "proxima": proxima, "fila": list(_fila)}
