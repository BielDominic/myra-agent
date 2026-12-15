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
import threading
import time
import unicodedata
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
            "login_disponivel": bool(_config("spotify").get("client_id")),
            "app_projeto_configurado": bool(_config("spotify").get("client_id")),
            "configuracao_origem": _config_origem("spotify"),
            "client_id_configurado": bool(_config("spotify").get("client_id")),
            "redirect_uri": "http://127.0.0.1:8000/music/spotify/callback",
            "nota": "Entre só com a sua conta Spotify; não precisa criar "
                    "app de desenvolvedor. Controlar reprodução exige "
                    "Spotify Premium (regra do Spotify).",
        },
        "deezer": {
            "conectado": bool(tokens.get("deezer", {}).get("access_token")),
            "login_disponivel": bool(_config("deezer").get("app_id")
                                      and _config("deezer").get("secret")),
            "app_projeto_configurado": bool(_config("deezer").get("app_id")),
            "configuracao_origem": _config_origem("deezer"),
            "app_id_configurado": bool(_config("deezer").get("app_id")),
            "redirect_uri": "http://127.0.0.1:8000/music/deezer/callback",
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
        "tocando_agora": estado_reproducao(),
        "now_playing": estado_reproducao(),
        "open_spotify_librespot": {
            "instalado": False,
            "nota": "Opcional, MIT, só conta própria e Premium; pode "
                    "quebrar com mudanças do Spotify. Não incluído "
                    "por padrão; termos do Spotify continuam valendo.",
        },
    }



def _config_projeto():
    """IDs públicos dos apps do projeto (configurados uma vez pelo dono).

    Spotify: só Client ID público + PKCE, sem segredo. Deezer: só App ID
    público aqui; o segredo nunca vai no repositório/app distribuído
    (vem de variável de ambiente do proprietário ou da config local dele).
    """
    try:
        return json.loads((Path(__file__).resolve().parent.parent
                           / "config" / "oauth_apps.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _config(servico):
    cfg = {}
    projeto = (_config_projeto().get(servico) or {})
    for campo in ("client_id", "app_id"):
        if projeto.get(campo):
            cfg[campo] = projeto[campo]
    if servico == "spotify" and os.getenv("MYRA_SPOTIFY_CLIENT_ID"):
        cfg["client_id"] = os.getenv("MYRA_SPOTIFY_CLIENT_ID")
    if servico == "deezer":
        if os.getenv("MYRA_DEEZER_APP_ID"):
            cfg["app_id"] = os.getenv("MYRA_DEEZER_APP_ID")
        if os.getenv("MYRA_DEEZER_SECRET"):
            cfg["secret"] = os.getenv("MYRA_DEEZER_SECRET")
    # Config local do proprietário (guardada fora do repo) tem prioridade,
    # para quem já configurou o seu app continuar a funcionar.
    cfg.update((_tokens().get("config") or {}).get(servico) or {})
    return cfg


def _config_origem(servico):
    local = ((_tokens().get("config") or {}).get(servico) or {})
    campo = "client_id" if servico == "spotify" else "app_id"
    if local.get(campo):
        return "proprietario"
    env = "MYRA_SPOTIFY_CLIENT_ID" if servico == "spotify" else "MYRA_DEEZER_APP_ID"
    if os.getenv(env):
        return "ambiente"
    if (_config_projeto().get(servico) or {}).get(campo):
        return "projeto"
    return "ausente"


def salvar_config(servico, dados):
    """Config do PROPRIETÁRIO/desenvolvedor (uma vez), fora do repo (0600).

    Usuário comum nunca chama isto: só entra com a própria conta.
    """
    if servico not in ("spotify", "deezer"):
        return {"status": "erro", "result": "Serviço inválido."}
    campos = ("client_id",) if servico == "spotify" else ("app_id", "secret")
    tokens = _tokens()
    cfg = tokens.setdefault("config", {}).setdefault(servico, {})
    for campo in campos:
        valor = str((dados or {}).get(campo) or "").strip()
        if valor:
            cfg[campo] = valor
    _save_tokens(tokens)
    pronto = bool(_config(servico).get(campos[0])) and \
        (servico == "spotify" or bool(_config(servico).get("secret")))
    return {"status": "ok", "configurado": pronto,
            "result": "App do projeto guardado neste computador. Agora qualquer "
                      "usuário só entra com a própria conta." if pronto
                      else "Ainda falta completar a configuração do proprietário."}


def _novo_state(servico):
    state = secrets.token_urlsafe(24)
    tokens = _tokens()
    tokens.setdefault(servico, {})["oauth_state"] = state
    tokens[servico]["oauth_state_ts"] = time.time()
    _save_tokens(tokens)
    return state


def _state_valido(servico, state):
    dados = _tokens().get(servico) or {}
    ok = bool(state) and secrets.compare_digest(str(dados.get("oauth_state") or ""), str(state)) \
        and time.time() - float(dados.get("oauth_state_ts") or 0) < 900
    if ok:
        tokens = _tokens(); tokens[servico].pop("oauth_state", None); _save_tokens(tokens)
    return ok


def spotify_callback(code, state, redirect_uri="http://127.0.0.1:8000/music/spotify/callback"):
    if not _state_valido("spotify", state):
        return {"status": "erro", "result": "Link de conexão expirado. Volte à Myra e toque em Conectar Spotify de novo."}
    cfg = _config("spotify")
    verifier = (_tokens().get("spotify") or {}).get("code_verifier") or ""
    if not cfg.get("client_id") or not verifier or not code:
        return {"status": "erro", "result": "A conexão não foi concluída. Volte à Myra e toque em Conectar Spotify de novo."}
    body = urllib.parse.urlencode({
        "grant_type": "authorization_code", "code": code,
        "redirect_uri": redirect_uri, "client_id": cfg["client_id"],
        "code_verifier": verifier}).encode()
    req = urllib.request.Request("https://accounts.spotify.com/api/token", data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            dados = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"status": "erro", "result": "O Spotify recusou a conexão. Se a sua conta ainda não foi liberada para este app, peça ao proprietário da Myra para adicioná-la; depois tente de novo."}
    if not dados.get("access_token"):
        return {"status": "erro", "result": "O Spotify não devolveu o acesso. Tente conectar de novo."}
    tokens = _tokens()
    tokens["spotify"] = {"access_token": dados["access_token"],
                         "refresh_token": dados.get("refresh_token", ""),
                         "expires_at": time.time() + int(dados.get("expires_in") or 3600)}
    _save_tokens(tokens)
    return {"status": "ok", "result": "Spotify conectado! Volte à Myra, aba Música."}


def deezer_callback(code, state):
    if not _state_valido("deezer", state):
        return {"status": "erro", "result": "Link de conexão expirado. Volte à Myra e toque em Conectar Deezer de novo."}
    cfg = _config("deezer")
    if not cfg.get("app_id") or not cfg.get("secret") or not code:
        return {"status": "erro", "result": "A conexão não foi concluída. Volte à Myra e toque em Conectar Deezer de novo."}
    params = urllib.parse.urlencode({"app_id": cfg["app_id"], "secret": cfg["secret"],
                                     "code": code, "output": "json"})
    try:
        with urllib.request.urlopen(
                "https://connect.deezer.com/oauth/access_token.php?" + params, timeout=20) as resp:
            dados = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"status": "erro", "result": "O Deezer recusou a conexão. Tente de novo; se continuar, o proprietário da Myra precisa rever a configuração do app."}
    if not dados.get("access_token"):
        return {"status": "erro", "result": "O Deezer não devolveu o acesso. Tente conectar de novo."}
    tokens = _tokens()
    tokens["deezer"] = {"access_token": dados["access_token"],
                        "expires_at": time.time() + int(dados.get("expires") or 0)}
    _save_tokens(tokens)
    return {"status": "ok", "result": "Deezer conectado! Volte à Myra, aba Música."}


def testar_conexao(servico):
    token = (_tokens().get(servico) or {}).get("access_token")
    if not token:
        return {"status": "erro", "conectado": False,
                "result": f"{servico.capitalize()} ainda não conectado. Toque em Conectar {servico.capitalize()}."}
    url = ("https://api.spotify.com/v1/me" if servico == "spotify"
           else "https://api.deezer.com/user/me?access_token=" + urllib.parse.quote(token))
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            dados = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"status": "erro", "conectado": False,
                "result": f"A conexão com o {servico.capitalize()} falhou ({type(exc).__name__}). Desconecte e conecte de novo."}
    nome = dados.get("display_name") or dados.get("name") or "sua conta"
    return {"status": "ok", "conectado": True,
            "result": f"{servico.capitalize()} conectado como {nome}."}

# --- OAuth oficial (PKCE no Spotify, sem segredo no código) -------------
def spotify_auth_url(redirect_uri: str) -> dict:
    client_id = _config("spotify").get("client_id", "")
    if not client_id:
        return {"status": "erro", "precisa_proprietario": True, "result":
                "O login com Spotify ainda não foi ativado nesta versão da "
                "Myra. Você não precisa criar app nem chaves: o proprietário "
                "do projeto configura o app da Myra uma única vez e depois "
                "você só entra com a sua conta."}
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    tokens = _tokens()
    tokens.setdefault("spotify", {})["code_verifier"] = verifier
    _save_tokens(tokens)
    params = urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code",
        "redirect_uri": redirect_uri, "scope": SPOTIFY_SCOPES,
        "code_challenge_method": "S256", "code_challenge": challenge,
        "state": _novo_state("spotify")})
    return {"status": "ok",
            "url": f"https://accounts.spotify.com/authorize?{params}"}


def deezer_auth_url(redirect_uri: str) -> dict:
    app_id = _config("deezer").get("app_id", "")
    if not app_id or not _config("deezer").get("secret"):
        return {"status": "erro", "precisa_proprietario": True, "result":
                "O login com Deezer ainda não foi ativado nesta versão da "
                "Myra. Você não precisa criar app nem chaves: o proprietário "
                "do projeto configura o app da Myra uma única vez e depois "
                "você só entra com a sua conta. A busca e o preview já funcionam."}
    params = urllib.parse.urlencode({
        "app_id": app_id, "redirect_uri": redirect_uri,
        "perms": "basic_access,manage_library,listening_history",
        "state": _novo_state("deezer")})
    return {"status": "ok",
            "url": f"https://connect.deezer.com/oauth/auth.php?{params}"}


def desconectar(servico: str) -> dict:
    tokens = _tokens()
    tokens.pop(servico, None)
    _save_tokens(tokens)
    return {"status": "ok", "result": f"{servico} desconectado."}



def _spotify_token_valido():
    dados = _tokens().get("spotify") or {}
    token = dados.get("access_token")
    if not token:
        return None
    if float(dados.get("expires_at") or 0) > time.time() + 60:
        return token
    refresh = dados.get("refresh_token")
    client_id = _config("spotify").get("client_id")
    if not refresh or not client_id:
        return token
    body = urllib.parse.urlencode({"grant_type": "refresh_token",
        "refresh_token": refresh, "client_id": client_id}).encode()
    req = urllib.request.Request("https://accounts.spotify.com/api/token", data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            novo = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return token
    if novo.get("access_token"):
        tokens = _tokens()
        tokens["spotify"]["access_token"] = novo["access_token"]
        tokens["spotify"]["expires_at"] = time.time() + int(novo.get("expires_in") or 3600)
        if novo.get("refresh_token"):
            tokens["spotify"]["refresh_token"] = novo["refresh_token"]
        _save_tokens(tokens)
        return novo["access_token"]
    return token

# --- Spotify Web API (conta do usuário) ---------------------------------
def _spotify(method: str, path: str, body=None, params=None):
    token = _spotify_token_valido()
    if not token:
        return {"status": "erro", "result":
                "Spotify não conectado. Toque em Conectar Spotify na aba Música."}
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


def _spotify_control_api(acao: str, uri: str = None, volume: int = None,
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


def spotify_control(acao: str, uri: str = None, volume: int = None,
                    device_id: str = None, titulo: str = "",
                    artista: str = "", origem: str = "backend") -> dict:
    resultado = _spotify_control_api(acao, uri, volume, device_id)
    if resultado.get("status") == "ok" and acao in (
            "play", "pause", "proxima", "anterior"):
        definir_estado_reproducao({
            "playing": acao != "pause", "fonte": "spotify",
            "uri": uri or estado_reproducao().get("uri", ""),
            "titulo": titulo or estado_reproducao().get("titulo", ""),
            "artista": artista or estado_reproducao().get("artista", ""),
            "origem": origem})
        resultado = {**resultado,
                     "tocando_agora": estado_reproducao()}
    return resultado


# --- YouTube incorporado oficial -----------------------------------------
def youtube_video_id(url_ou_id: str) -> str | None:
    texto = (url_ou_id or "").strip()
    if _YT_ID.match(texto):
        return texto
    if texto and "://" not in texto and (
            "youtube" in texto or "youtu.be" in texto):
        texto = "https://" + texto
    parsed = urllib.parse.urlparse(texto)
    host = (parsed.netloc or "").lower()
    if host.endswith("youtu.be"):
        candidato = parsed.path.strip("/").split("/")[0]
    elif "youtube" in host:  # www/m/music/nocookie
        candidato = urllib.parse.parse_qs(parsed.query).get("v", [""])[0]
        if not candidato:
            for marcador in ("/shorts/", "/live/", "/embed/", "/v/", "/clip/"):
                if marcador in parsed.path:
                    candidato = parsed.path.split(marcador)[1].split("/")[0]
                    break
    else:
        return None
    return candidato if _YT_ID.match(candidato or "") else None


def youtube_playlist_id(url: str) -> str | None:
    texto = (url or "").strip()
    if "://" not in texto and "youtube" in texto:
        texto = "https://" + texto
    parsed = urllib.parse.urlparse(texto)
    if "youtube" not in (parsed.netloc or ""):
        return None
    lista = urllib.parse.parse_qs(parsed.query).get("list", [""])[0]
    return lista if re.fullmatch(r"[\w-]{10,}", lista or "") else None


def youtube_embed(url_ou_id: str, autoplay: bool = False,
                  start: int = 0) -> dict:
    video_id = youtube_video_id(url_ou_id)
    playlist = youtube_playlist_id(url_ou_id)
    try:
        start = max(0, min(86400, int(start or 0)))
    except (TypeError, ValueError):
        start = 0
    params = urllib.parse.urlencode({
        "enablejsapi": 1, "rel": 0,
        "autoplay": 1 if autoplay else 0,
        **({"start": start} if start else {})})
    if video_id:
        extra = f"&list={playlist}" if playlist else ""
        return {"status": "ok", "video_id": video_id,
                "playlist_id": playlist,
                "embed_url": f"https://www.youtube-nocookie.com/embed/{video_id}?{params}{extra}",
                "nota": "Player oficial incorporado; anúncios/regras do YouTube valem."}
    if playlist:
        return {"status": "ok", "video_id": None, "playlist_id": playlist,
                "embed_url": f"https://www.youtube-nocookie.com/embed/videoseries?list={playlist}&{params}",
                "nota": "Playlist oficial incorporada."}
    texto = (url_ou_id or "").strip()
    if not texto:
        erro = "Cole um link do YouTube ou busque pelo nome da música."
    elif "youtube" in texto or "youtu.be" in texto:
        erro = ("Esse link do YouTube não tem um vídeo/playlist reconhecível. "
                "Use watch?v=…, youtu.be/…, /shorts/…, music.youtube.com ou playlist?list=…")
    else:
        erro = "Isso não parece um link do YouTube. Cole um link do YouTube ou busque pelo nome."
    return {"status": "erro", "result": erro}


# --- Estado de reprodução compartilhado (fonte única) -------------------
# Plataforma e widget são janelas separadas: sem isto, tocar numa não
# aparecia na outra (bug reportado). Quem toca é o "dono" (origem);
# a outra janela reflete faixa/fonte/play-pause e envia comandos, que o
# dono consome e confirma reportando o novo estado. Nada é animado sem
# confirmação do dono/backend.
_estado_lock = threading.RLock()
_estado_reproducao = {
    "playing": False, "fonte": "", "titulo": "", "artista": "",
    "capa_url": "", "uri": "", "video_id": "", "preview_url": "",
    "duracao_seg": None, "origem": "", "atualizado_em": 0.0, "seq": 0,
    # Uma só reprodução ativa: onde toca (origem), em que posição,
    # com que fila/autoplay — para transferir widget<->plataforma
    # continuando de onde parou, sem duplicar áudio.
    "posicao_seg": 0, "fila": [], "fila_indice": -1,
    "autoplay": True, "transferencia_para": "",
}
_comandos: list[dict] = []
_comando_seq = 0


def estado_reproducao() -> dict:
    with _estado_lock:
        return dict(_estado_reproducao)


def definir_estado_reproducao(payload: dict) -> dict:
    payload = payload or {}
    fonte = str(payload.get("fonte") or "").strip().lower()
    if fonte and fonte not in FONTES:
        return {"status": "erro", "result": "fonte de música inválida"}
    with _estado_lock:
        for chave in ("titulo", "artista", "capa_url", "uri", "video_id",
                      "preview_url", "origem"):
            if chave in payload:
                _estado_reproducao[chave] = str(payload.get(chave) or "")[:500]
        if fonte:
            _estado_reproducao["fonte"] = fonte
        if "playing" in payload:
            _estado_reproducao["playing"] = bool(payload.get("playing"))
        if "duracao_seg" in payload:
            dur = payload.get("duracao_seg")
            _estado_reproducao["duracao_seg"] = (
                max(0, min(int(dur), 86400))
                if isinstance(dur, (int, float)) and dur else None)
        if "posicao_seg" in payload:
            pos = payload.get("posicao_seg")
            _estado_reproducao["posicao_seg"] = (
                max(0, min(int(pos), 86400))
                if isinstance(pos, (int, float)) else 0)
        if "fila" in payload and isinstance(payload.get("fila"), list):
            fila_limpa = []
            for item in payload["fila"][:24]:
                if not isinstance(item, dict):
                    continue
                fila_limpa.append({
                    chave: str(item.get(chave) or "")[:500]
                    for chave in ("fonte", "id", "titulo", "artista",
                                  "capa_url", "uri", "video_id",
                                  "preview_url", "link")})
                dur = item.get("duracao_seg")
                fila_limpa[-1]["duracao_seg"] = (
                    max(0, min(int(dur), 86400))
                    if isinstance(dur, (int, float)) and dur else None)
            _estado_reproducao["fila"] = fila_limpa
        if "fila_indice" in payload:
            try:
                _estado_reproducao["fila_indice"] = max(
                    -1, min(23, int(payload.get("fila_indice"))))
            except (TypeError, ValueError):
                pass
        if "autoplay" in payload:
            _estado_reproducao["autoplay"] = bool(payload.get("autoplay"))
        if "transferencia_para" in payload:
            destino = str(payload.get("transferencia_para") or "").strip()
            _estado_reproducao["transferencia_para"] = (
                destino if destino in ("widget", "plataforma") else "")
        _estado_reproducao["atualizado_em"] = time.time()
        _estado_reproducao["seq"] += 1
        return {"status": "ok", "tocando_agora": dict(_estado_reproducao),
                "now_playing": dict(_estado_reproducao)}


def enviar_comando_reproducao(payload: dict) -> dict:
    global _comando_seq
    payload = payload or {}
    acao = str(payload.get("acao") or "").strip().lower()
    if acao not in ("play", "pause", "proxima", "anterior", "volume",
                    "encerrar", "tocar", "timer", "assistir", "minimizar",
                    "transferir", "abrir-youtube"):
        return {"status": "erro", "result": "ação de música inválida"}
    with _estado_lock:
        destino = str(payload.get("destino") or
                      _estado_reproducao.get("origem") or
                      ("widget" if acao in ("tocar", "timer") else "")).strip()
        if not destino:
            return {"status": "erro",
                    "result": "Nenhuma música ativa para controlar."}
        _comando_seq += 1
        comando = {"seq": _comando_seq, "acao": acao, "destino": destino,
                   "para": str(payload.get("para") or "")[:30],
                   "volume": payload.get("volume"), "termo": str(payload.get("termo") or "")[:200],
                   "origem": str(payload.get("origem") or ""),
                   "criado_em": time.time()}
        _comandos.append(comando)
        del _comandos[:-20]
        return {"status": "ok", "comando": comando,
                "tocando_agora": dict(_estado_reproducao)}


def comandos_reproducao(destino: str, desde: int = 0) -> dict:
    with _estado_lock:
        pendentes = [dict(c) for c in _comandos
                      if c["destino"] == destino and c["seq"] > int(desde or 0)
                      and time.time() - float(c.get("criado_em") or 0) < 120]
        return {"status": "ok", "comandos": pendentes,
                "tocando_agora": dict(_estado_reproducao),
                "now_playing": dict(_estado_reproducao)}


def limpar_estado_reproducao() -> None:
    """Testes/isolamento."""
    global _comando_seq
    with _estado_lock:
        _estado_reproducao.update({
            "playing": False, "fonte": "", "titulo": "", "artista": "",
            "capa_url": "", "uri": "", "video_id": "", "preview_url": "",
            "duracao_seg": None, "origem": "", "atualizado_em": 0.0, "seq": 0,
            "posicao_seg": 0, "fila": [], "fila_indice": -1,
            "autoplay": True, "transferencia_para": ""})
        _comandos.clear()
        _comando_seq = 0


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
            "Spotify desconectado: toque em Conectar Spotify na aba Música "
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


def handle_music_prompt(texto):
    """Pedido de música no chat da plataforma/voz: manda o widget
    pesquisar no YouTube dele e tocar no miniplayer (padrão utilizador).
    Pedido explícito de navegador não é roubado. Devolve (item, texto)."""
    bruto = str(texto or "").strip()
    t = unicodedata.normalize("NFKD", bruto.lower()).encode(
        "ascii", "ignore").decode()
    if re.search(r"\b(no|pelo|na|abrir? no) navegador\b|\bbrowser\b", t):
        return None
    for padrao, acao in ((r"^(pausa|pausar|para|parar) (a )?(musica|som)\b", "pause"),
                         (r"^(continua|continuar|retoma) (a )?(musica|som)\b", "play"),
                         (r"^(proxima|seguinte|pula) (a )?(musica|faixa)?\b", "proxima"),
                         (r"^(anterior|volta) (a )?(musica|faixa)\b", "anterior"),
                         (r"^(encerra|encerrar|desliga|fecha) (a )?(musica|som|player)\b", "encerrar")):
        if re.search(padrao, t):
            r = enviar_comando_reproducao({"acao": acao, "destino": "widget",
                                           "origem": "chat"})
            if r.get("status") != "ok":
                return None, r.get("result") or "Nenhuma música ativa."
            return r, "Pronto, mandei o comando para o player do widget."
    m = re.match(r"^(?:myra[, ]*)?(?:toca|toque|tocar|play|poe|coloca|bota|"
                 r"quero ouvir|ouvir)\s+(.+)$", t)
    if not m:
        return None
    q = re.sub(r"^(a musica|uma musica|musica|a cancao|cancao|o som|som)"
               r"(\s+(de|do|da|dos|das))?\s+", "", m.group(1))
    q = re.sub(r"\s+(no|na|pelo|pela)\s+(youtube|widget)\s*$", "", q)
    q = q.strip(" .!?")
    if not q or re.match(r"^(o |a |um |uma )?(alarme|campainha|telefone|interfone|despertador|timer|cronometro|cronômetro|volume|lembrete|arquivo)\b", q):
        return None
    r = enviar_comando_reproducao({"acao": "tocar", "destino": "widget",
                                   "origem": "chat", "termo": q})
    return r, f"Pesquisando “{q}” no YouTube do widget para tocar lá."


# --- Navegar no YouTube sem pesquisar -----------------------------------
# Página inicial navegável: tendências e
# categorias/géneros para explorar sem escrever nada, tocar ao
# clicar e relacionados do que está a tocar. Fonte: yt-dlp
# (metadados, custo zero, sem chave de API); tocar continua pelo
# embed oficial. Cache curto por categoria para não martelar a rede
# a cada abertura da aba; erro de rede é estado honesto, sem fingir.
CATEGORIAS_YOUTUBE = (
    {"id": "tendencias", "rotulo": "Em alta",
     "termo": "músicas em alta agora mais tocadas"},
    {"id": "lofi", "rotulo": "Lo-fi",
     "termo": "lofi hip hop radio beats to relax study"},
    {"id": "pop", "rotulo": "Pop", "termo": "pop hits mais tocados"},
    {"id": "rock", "rotulo": "Rock", "termo": "rock clássicos mais tocados"},
    {"id": "sertanejo", "rotulo": "Sertanejo",
     "termo": "sertanejo mais tocadas agora"},
    {"id": "funk", "rotulo": "Funk", "termo": "funk mais tocadas agora"},
    {"id": "jazz", "rotulo": "Jazz", "termo": "jazz instrumental relaxante"},
    {"id": "classica", "rotulo": "Clássica",
     "termo": "música clássica piano relaxante"},
    {"id": "noticias", "rotulo": "Notícias",
     "termo": "notícias hoje jornal ao vivo"},
    {"id": "gaming", "rotulo": "Gaming",
     "termo": "gameplay mais assistidos agora"},
    {"id": "podcasts", "rotulo": "Podcasts",
     "termo": "podcast episódios mais ouvidos"},
    {"id": "treino", "rotulo": "Treino",
     "termo": "música para treino academia motivação"},
)
_CATEGORIA_POR_ID = {c["id"]: c for c in CATEGORIAS_YOUTUBE}
_browse_cache: dict = {}
_BROWSE_CACHE_TTL = 600  # 10 min


def categorias_youtube() -> list[dict]:
    return [{"id": c["id"], "rotulo": c["rotulo"]}
            for c in CATEGORIAS_YOUTUBE]


def navegar_youtube(categoria: str = "tendencias", limit: int = 12,
                    relacionado: str = "") -> dict:
    """Explorar sem pesquisar: categoria ou relacionados do que toca."""
    try:
        limit = max(1, min(24, int(limit or 12)))
    except (TypeError, ValueError):
        limit = 12
    relacionado = str(relacionado or "").strip()[:200]
    if relacionado:
        chave = ("relacionados", relacionado.lower(), limit)
        termo = relacionado
        rotulo = "Relacionados"
        categoria_id = "relacionados"
    else:
        cat = _CATEGORIA_POR_ID.get(str(categoria or "").strip().lower())
        if cat is None:
            return {"status": "erro",
                    "result": "Categoria desconhecida. Escolha uma das "
                              "categorias para navegar.",
                    "categorias": categorias_youtube(), "resultados": []}
        chave = (cat["id"], limit)
        termo = cat["termo"]
        rotulo = cat["rotulo"]
        categoria_id = cat["id"]
    agora = time.time()
    em_cache = _browse_cache.get(chave)
    if em_cache and agora - em_cache[0] < _BROWSE_CACHE_TTL:
        return {**em_cache[1], "cache": True}
    resposta = buscar_youtube(termo, limit)
    resultado = {
        "status": resposta.get("status", "erro"),
        "result": resposta.get("result", ""),
        "categoria": categoria_id,
        "rotulo": rotulo,
        "categorias": categorias_youtube(),
        "resultados": resposta.get("resultados", []),
        "aviso": resposta.get("aviso", ""),
        "cache": False,
    }
    if resultado["status"] == "ok" and resultado["resultados"]:
        _browse_cache[chave] = (agora, resultado)
    return resultado
