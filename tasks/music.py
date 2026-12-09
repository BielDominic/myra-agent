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
            "busca_sem_conta": True,
            "nota": "Busca pública sem conta; tocar aqui é só o preview "
                    "oficial de 30s (reprodução completa na sua conta "
                    "Deezer, via OAuth oficial).",
        },
        "youtube": {
            "conectado": True,
            "nota": "Player incorporado oficial (youtube-nocookie), "
                    "anúncios e regras do YouTube valem normalmente.",
        },
        "fonte_predominante": fonte_predominante(),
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


# --- Fonte predominante + busca unificada por nome/artista ---------------
# O player NÃO pede link: busca-se pelo nome da música/artista. Link do
# YouTube continua possível, mas só como opção avançada na interface.
# - YouTube: ytsearch do yt-dlp (já dependência do projeto) só para
#   metadados (título/canal/duração/capa); tocar é sempre pelo embed
#   oficial youtube-nocookie. Nada é baixado nem anúncio contornado.
# - Spotify: busca da conta conectada (spotify_buscar). Desconectado é
#   estado honesto; em "auto" cai para o YouTube com aviso claro.
# - Deezer: API pública api.deezer.com/search (sem token para buscar);
#   tocar aqui é o preview oficial de 30s quando existe — nunca fingir
#   reprodução completa sem conta/plano.
FONTES = ("spotify", "deezer", "youtube")
FONTE_PADRAO = "youtube"  # funciona sem conta nenhuma


def fonte_predominante() -> str:
    """Lê settings.json (user_data) sem depender da whitelist de lá."""
    try:
        raw = json.loads(user_data.settings_path().read_text(
            encoding="utf-8"))
    except Exception:
        raw = {}
    fonte = str((raw or {}).get("music_fonte_predominante") or "").lower()
    return fonte if fonte in FONTES else FONTE_PADRAO


def preferencias() -> dict:
    fonte = fonte_predominante()
    return {"status": "ok", "music_fonte_predominante": fonte,
            "fonte_predominante": fonte, "fontes": list(FONTES),
            "padrao": FONTE_PADRAO}


def definir_preferencias(fonte: str) -> dict:
    fonte = str(fonte or "").strip().lower()
    if fonte not in FONTES:
        return {"status": "erro",
                "result": "Fonte inválida: use spotify, deezer ou youtube."}
    path = user_data.settings_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raw = {}
    except Exception:
        raw = {}
    raw["music_fonte_predominante"] = fonte
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(path)
    return preferencias()


def _resultado(fonte, id_, titulo, artista, duracao_seg, capa_url,
               uri=None, video_id=None, preview_url=None, link=None):
    return {"fonte": fonte, "id": str(id_ or ""), "titulo": titulo or "",
            "artista": artista or "",
            "duracao_seg": (int(duracao_seg)
                            if isinstance(duracao_seg, (int, float))
                            and duracao_seg else None),
            "capa_url": capa_url or "", "uri": uri or "",
            "video_id": video_id or "", "preview_url": preview_url or "",
            "link": link or ""}


def normalizar_spotify(payload: dict) -> list[dict]:
    itens = ((payload or {}).get("tracks") or {}).get("items") or []
    resultados = []
    for item in itens:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        imagens = ((item.get("album") or {}).get("images") or [])
        resultados.append(_resultado(
            "spotify", item["id"], item.get("name"),
            ", ".join(a.get("name", "") for a in item.get("artists") or []
                      if isinstance(a, dict)),
            (item.get("duration_ms") or 0) / 1000,
            imagens[0].get("url") if imagens else "",
            uri=item.get("uri") or f"spotify:track:{item['id']}",
            preview_url=item.get("preview_url") or "",
            link=((item.get("external_urls") or {}).get("spotify")
                  or "")))
    return resultados


def normalizar_deezer(payload: dict) -> list[dict]:
    resultados = []
    for item in (payload or {}).get("data") or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        album = item.get("album") or {}
        resultados.append(_resultado(
            "deezer", item["id"], item.get("title"),
            (item.get("artist") or {}).get("name"),
            item.get("duration"),
            album.get("cover_medium") or album.get("cover") or "",
            uri=f"deezer:track:{item['id']}",
            preview_url=item.get("preview") or "",
            link=item.get("link") or ""))
    return resultados


def normalizar_youtube(entries) -> list[dict]:
    resultados = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        video_id = entry.get("id") or youtube_video_id(
            entry.get("url") or "")
        if not video_id or not _YT_ID.match(str(video_id)):
            continue
        thumbs = entry.get("thumbnails") or []
        capa = (thumbs[-1].get("url") if thumbs and
                isinstance(thumbs[-1], dict) else "") or (
            f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg")
        resultados.append(_resultado(
            "youtube", video_id, entry.get("title"),
            entry.get("uploader") or entry.get("channel"),
            entry.get("duration"), capa,
            uri=f"https://www.youtube.com/watch?v={video_id}",
            video_id=video_id,
            link=f"https://www.youtube.com/watch?v={video_id}"))
    return resultados


def _estado_fonte(fonte: str) -> dict:
    info = status().get(fonte) or {}
    return {"fonte": fonte, "conectado": bool(info.get("conectado")),
            "nota": info.get("nota", "")}


def _busca_erro(fonte, mensagem, q=""):
    return {"status": "erro", "result": mensagem, "erro": mensagem,
            "q": q, "fonte": fonte, "resultados": [],
            "estado_fonte": _estado_fonte(fonte),
            "fontes": {f: _estado_fonte(f) for f in FONTES}}


def buscar_youtube(q: str, limit: int = 10) -> dict:
    """Busca por nome/artista via ytsearch (só metadados, sem baixar)."""
    try:
        import yt_dlp
    except Exception as exc:
        return _busca_erro("youtube",
                           f"YouTube indisponível: yt-dlp não carregou "
                           f"({exc}).", q)
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True,
            "skip_download": True, "noplaylist": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{limit}:{q}",
                                    download=False)
    except Exception as exc:
        return _busca_erro("youtube",
                           "Não consegui buscar no YouTube agora "
                           f"(rede/yt-dlp): {exc}", q)
    resultados = normalizar_youtube((info or {}).get("entries"))
    return {"status": "ok", "q": q, "fonte": "youtube",
            "resultados": resultados,
            "estado_fonte": _estado_fonte("youtube"),
            "fontes": {f: _estado_fonte(f) for f in FONTES},
            "aviso": "" if resultados else
            "Nenhum resultado no YouTube para essa busca."}


def buscar_deezer(q: str, limit: int = 10) -> dict:
    """Busca pública do Deezer (sem token); tocar = preview oficial 30s."""
    url = "https://api.deezer.com/search?" + urllib.parse.urlencode(
        {"q": q, "limit": limit})
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Myra/1.0 (player local)"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode())
    except Exception as exc:
        return _busca_erro("deezer",
                           f"Não consegui buscar no Deezer agora: {exc}", q)
    if isinstance(payload, dict) and payload.get("error"):
        erro = payload["error"]
        mensagem = (erro.get("message") if isinstance(erro, dict)
                    else str(erro))
        return _busca_erro("deezer",
                           f"Deezer recusou a busca: {mensagem}", q)
    conectado = _estado_fonte("deezer")["conectado"]
    return {"status": "ok", "q": q, "fonte": "deezer",
            "resultados": normalizar_deezer(payload),
            "estado_fonte": _estado_fonte("deezer"),
            "fontes": {f: _estado_fonte(f) for f in FONTES},
            "aviso": ("Deezer conectado: aqui toca o preview oficial de "
                      "30s; a faixa completa toca na sua conta."
                      if conectado else
                      "Deezer desconectado: busca pública liberada e "
                      "aqui toca só o preview oficial de 30s.")}


def buscar_spotify(q: str, limit: int = 10) -> dict:
    if not _estado_fonte("spotify")["conectado"]:
        return _busca_erro(
            "spotify",
            "Spotify desconectado: conecte sua conta em Conectores "
            "para buscar e tocar pelo Spotify.", q)
    resposta = spotify_buscar(q, limit)
    if resposta.get("status") != "ok":
        return _busca_erro("spotify",
                           resposta.get("result")
                           or "Spotify indisponível agora.", q)
    return {"status": "ok", "q": q, "fonte": "spotify",
            "resultados": normalizar_spotify(resposta.get("result") or {}),
            "estado_fonte": _estado_fonte("spotify"),
            "fontes": {f: _estado_fonte(f) for f in FONTES}, "aviso": ""}


_BUSCADORES = {"spotify": buscar_spotify, "deezer": buscar_deezer,
               "youtube": buscar_youtube}


def buscar(q: str, fonte: str = "auto", limit: int = 10) -> dict:
    """Busca unificada. ``auto`` usa a fonte predominante das
    configurações do widget; se ela estiver desconectada/indisponível,
    cai para o YouTube (sem conta) avisando — nunca em silêncio."""
    q = str(q or "").strip()
    fonte = str(fonte or "auto").strip().lower()
    try:
        limit = max(1, min(25, int(limit or 10)))
    except (TypeError, ValueError):
        limit = 10
    predominante = fonte_predominante()
    if not q:
        return {**_busca_erro(predominante,
                              "Digite o nome da música ou do artista."),
                "fonte_solicitada": fonte,
                "fonte_predominante": predominante, "fallback": False}
    if fonte != "auto" and fonte not in FONTES:
        return {**_busca_erro(predominante,
                              "Fonte inválida: use spotify, deezer, "
                              "youtube ou auto.", q),
                "fonte_solicitada": fonte,
                "fonte_predominante": predominante, "fallback": False}
    alvo = predominante if fonte == "auto" else fonte
    resposta = _BUSCADORES[alvo](q, limit)
    resposta.update({"fonte_solicitada": fonte,
                     "fonte_predominante": predominante,
                     "fallback": False})
    if (fonte == "auto" and alvo != "youtube"
            and resposta.get("status") != "ok"):
        motivo = resposta.get("result") or f"{alvo} indisponível"
        reserva = buscar_youtube(q, limit)
        reserva.update({"fonte_solicitada": "auto",
                        "fonte_predominante": predominante,
                        "fallback": True, "fallback_de": alvo,
                        "aviso": f"{motivo} Mostrando resultados do "
                                 "YouTube (funciona sem conta)."})
        if reserva.get("status") != "ok":
            reserva["result"] = (f"{motivo} E o YouTube também "
                                 f"falhou: {reserva.get('result')}")
            reserva["erro"] = reserva["result"]
        return reserva
    return resposta
