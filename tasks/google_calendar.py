# -*- coding: utf-8 -*-
"""Google Calendar do próprio utilizador, sincronizado para a Agenda.

Fonte única: os eventos do Google entram na Agenda interna da Myra
(``tasks.agenda``, origem ``google_calendar`` + ``external_id``), por
isso Agenda, resumo diário, widget e prompt leem todos do mesmo
sítio — sem calendário paralelo nem duplicados (upsert por
external_id; evento igual já criado à mão não é duplicado).

OAuth honesto: o app do projeto é configurado UMA vez pelo
proprietário (client_id público em config/oauth_apps.json ou
MYRA_GOOGLE_CLIENT_ID; o segredo do cliente desktop vem só do
ambiente MYRA_GOOGLE_CLIENT_SECRET, nunca do repositório). Sem essa
configuração o botão diz isso claramente em vez de fingir. Com ela,
cada utilizador entra só com a própria conta Google (PKCE + state,
scope só de leitura do calendário); tokens ficam locais (0600) até
o utilizador desconectar explicitamente.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from tasks import user_data

REDIRECT_URI = "http://127.0.0.1:8000/agenda/google/callback"
SCOPE = "openid email https://www.googleapis.com/auth/calendar.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
EVENTS_URL = ("https://www.googleapis.com/calendar/v3/calendars/"
              "primary/events")
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
SYNC_THROTTLE_S = 300


def _path() -> Path:
    return user_data.data_dir() / "google_calendar.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)


def _config() -> dict:
    cfg = {}
    try:
        projeto = json.loads(
            (Path(__file__).resolve().parent.parent / "config"
             / "oauth_apps.json").read_text(encoding="utf-8"))
        cfg.update(projeto.get("google_calendar") or {})
    except Exception:
        pass
    if os.environ.get("MYRA_GOOGLE_CLIENT_ID"):
        cfg["client_id"] = os.environ["MYRA_GOOGLE_CLIENT_ID"]
    if os.environ.get("MYRA_GOOGLE_CLIENT_SECRET"):
        cfg["client_secret"] = os.environ["MYRA_GOOGLE_CLIENT_SECRET"]
    # Segredo nunca vem do repositório: se alguém o pôs no JSON do
    # projeto, ignora (só ambiente do proprietário).
    if not os.environ.get("MYRA_GOOGLE_CLIENT_SECRET"):
        cfg.pop("client_secret", None)
    return cfg


def configurado() -> bool:
    cfg = _config()
    return bool(cfg.get("client_id") and cfg.get("client_secret"))


def status() -> dict:
    dados = _load()
    conectado = bool(dados.get("refresh_token")
                     or dados.get("access_token"))
    if conectado:
        motivo = "conectado com a sua conta Google; sincroniza para a Agenda da Myra"
    elif configurado():
        motivo = "desconectado — toque em Conectar Google Calendar e entre com a sua conta"
    else:
        motivo = ("ainda não ativado nesta instalação: o proprietário "
                  "configura o app Google da Myra uma única vez e depois "
                  "você só entra com a sua conta (sem criar app nem chaves)")
    return {"conectado": conectado, "configurado": configurado(),
            "conta": dados.get("conta", "") if conectado else "",
            "ultimo_sync": dados.get("ultimo_sync", ""),
            "motivo": motivo}


def auth_url() -> dict:
    cfg = _config()
    if not configurado():
        return {"status": "erro", "precisa_proprietario": True,
                "result": status()["motivo"] + "."}
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    dados = _load()
    dados.update({"oauth_state": state, "oauth_state_ts": time.time(),
                  "code_verifier": verifier})
    _save(dados)
    params = urllib.parse.urlencode({
        "client_id": cfg["client_id"], "response_type": "code",
        "redirect_uri": REDIRECT_URI, "scope": SCOPE,
        "access_type": "offline", "prompt": "consent",
        "code_challenge_method": "S256", "code_challenge": challenge,
        "state": state})
    return {"status": "ok", "url": f"{AUTH_URL}?{params}"}


def _post_token(body: dict) -> dict:
    req = urllib.request.Request(
        TOKEN_URL, data=urllib.parse.urlencode(body).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_json(url: str, token: str) -> dict:
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def callback(code: str, state: str) -> dict:
    dados = _load()
    ok = bool(state) and secrets.compare_digest(
        str(dados.get("oauth_state") or ""), str(state)) and \
        time.time() - float(dados.get("oauth_state_ts") or 0) < 900
    if not ok or not code:
        return {"status": "erro",
                "result": "Link de conexão expirado. Volte à Myra e "
                          "toque em Conectar Google Calendar de novo."}
    cfg = _config()
    try:
        tokens = _post_token({
            "grant_type": "authorization_code", "code": code,
            "redirect_uri": REDIRECT_URI,
            "client_id": cfg.get("client_id", ""),
            "client_secret": cfg.get("client_secret", ""),
            "code_verifier": dados.get("code_verifier", "")})
    except Exception:
        return {"status": "erro",
                "result": "O Google recusou a conexão. Tente de novo; "
                          "se continuar, o proprietário da Myra precisa "
                          "rever a configuração do app."}
    if not tokens.get("access_token"):
        return {"status": "erro",
                "result": "O Google não devolveu o acesso. Tente conectar de novo."}
    conta = ""
    try:
        conta = _get_json(USERINFO_URL, tokens["access_token"]).get("email", "")
    except Exception:
        pass
    _save({"access_token": tokens["access_token"],
           "refresh_token": tokens.get("refresh_token", ""),
           "expires_at": time.time() + int(tokens.get("expires_in") or 3600),
           "conta": conta,
           "conectado_em": datetime.datetime.now().isoformat(timespec="seconds")})
    # Conectar é a autorização explícita: a secção Calendário do
    # resumo fica ligada/autorizada até o utilizador desativar.
    try:
        from tasks import daily_briefing
        daily_briefing.save_settings({
            "secoes": {"calendario": True},
            "consentimento": {"calendario": True}})
    except Exception:
        pass
    sync_result = sync(force=True)
    return {"status": "ok", "conta": conta, "sync": sync_result,
            "result": "Google Calendar conectado! Os eventos entram na "
                      "Agenda da Myra e no resumo diário. Volte à Myra."}


def _access_token() -> str:
    dados = _load()
    token = dados.get("access_token") or ""
    if token and float(dados.get("expires_at") or 0) > time.time() + 60:
        return token
    refresh = dados.get("refresh_token") or ""
    cfg = _config()
    if not refresh or not configurado():
        return token
    try:
        novo = _post_token({
            "grant_type": "refresh_token", "refresh_token": refresh,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"]})
    except Exception:
        return token
    if novo.get("access_token"):
        dados["access_token"] = novo["access_token"]
        dados["expires_at"] = time.time() + int(novo.get("expires_in") or 3600)
        _save(dados)
        return novo["access_token"]
    return token


def _evento_para_item(ev: dict) -> dict | None:
    if ev.get("status") == "cancelled":
        return None
    inicio = ev.get("start") or {}
    bruto = inicio.get("dateTime") or inicio.get("date") or ""
    if not bruto:
        return None
    data, hora = bruto[:10], ""
    if "T" in bruto:
        try:
            dt = datetime.datetime.fromisoformat(
                bruto.replace("Z", "+00:00")).astimezone()
            data, hora = dt.date().isoformat(), dt.strftime("%H:%M")
        except ValueError:
            hora = bruto[11:16]
    link = ev.get("hangoutLink") or ""
    if not link:
        for ep in (ev.get("conferenceData") or {}).get("entryPoints") or []:
            if ep.get("entryPointType") == "video" and ep.get("uri"):
                link = ep["uri"]
                break
    return {"titulo": (ev.get("summary") or "Evento Google").strip()[:200],
            "tipo": "agendamento", "responsavel": "usuario",
            "data": data, "hora": hora,
            "local": str(ev.get("location") or "")[:200],
            "notas": str(ev.get("description") or "")[:500],
            "link": link if link.startswith("https://") else "",
            "origem": "google_calendar",
            "external_id": str(ev.get("id") or "")}


def sync(force: bool = False, hoje: datetime.date | None = None) -> dict:
    """Sincroniza -7..+60 dias para a Agenda interna (upsert, sem duplicar)."""
    if not status()["conectado"]:
        return {"status": "erro", "conectado": False,
                "result": status()["motivo"]}
    dados = _load()
    if not force and dados.get("ultimo_sync_ts") and \
            time.time() - float(dados["ultimo_sync_ts"]) < SYNC_THROTTLE_S:
        return {"status": "ok", "conectado": True, "cache": True,
                "ultimo_sync": dados.get("ultimo_sync", "")}
    hoje = hoje or datetime.date.today()
    inicio = hoje - datetime.timedelta(days=7)
    fim = hoje + datetime.timedelta(days=60)
    token = _access_token()
    if not token:
        return {"status": "erro", "conectado": False,
                "result": "Sessão Google expirada — conecte de novo."}
    itens, page = [], ""
    try:
        while True:
            params = {"timeMin": inicio.isoformat() + "T00:00:00Z",
                      "timeMax": fim.isoformat() + "T23:59:59Z",
                      "singleEvents": "true", "orderBy": "startTime",
                      "maxResults": "250"}
            if page:
                params["pageToken"] = page
            dados_ev = _get_json(
                EVENTS_URL + "?" + urllib.parse.urlencode(params), token)
            for ev in dados_ev.get("items") or []:
                item = _evento_para_item(ev)
                if item and item["external_id"]:
                    itens.append(item)
            page = dados_ev.get("nextPageToken") or ""
            if not page:
                break
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"status": "erro", "conectado": False,
                    "result": "O Google recusou o acesso (sessão expirada "
                              "ou permissão retirada) — conecte de novo."}
        return {"status": "erro", "conectado": True,
                "result": f"Google Calendar indisponível agora (HTTP {exc.code})."}
    except Exception as exc:
        return {"status": "erro", "conectado": True,
                "result": f"Não consegui sincronizar agora ({type(exc).__name__})."}
    from tasks import agenda
    resultado = agenda.upsert_external(
        itens, origem="google_calendar",
        janela=(inicio.isoformat(), fim.isoformat()))
    dados = _load()
    dados["ultimo_sync"] = datetime.datetime.now().isoformat(timespec="seconds")
    dados["ultimo_sync_ts"] = time.time()
    _save(dados)
    return {"status": "ok", "conectado": True,
            "ultimo_sync": dados["ultimo_sync"], **resultado}


def disconnect() -> dict:
    """Só por ação explícita do utilizador. Itens já na Agenda ficam."""
    try:
        _path().unlink()
    except OSError:
        pass
    return {"status": "ok",
            "result": "Google Calendar desconectado. Os eventos já "
                      "sincronizados ficam na Agenda da Myra; a "
                      "sincronização para até conectar de novo."}
