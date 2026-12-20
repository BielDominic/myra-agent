"""Autenticação local da API da Myra.

O token principal é gerado automaticamente fora do repositório. Clientes
locais leem o mesmo arquivo; clientes em Docker recebem o valor por variável
de ambiente. Tokens opcionais por escopo permitem dar a um cliente apenas
leitura, escrita, execução ou controle de PC, sem mudar rotas nem payloads.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import sys
from pathlib import Path

logger = logging.getLogger("myra.local_auth")

ALL_SCOPES = frozenset({"read", "write", "execute", "pc"})
_EXEMPT_PREFIXES = ("/remote/v1/",)
# Só YouTube por hora: nenhum callback OAuth de música é isento.
_EXEMPT_PATHS = frozenset({"/agenda/google/callback"})  # state+PKCE
_READ_POSTS = frozenset({
    "/get_current_url", "/read_page", "/read_page_structured", "/search_in_page",
    "/email_list", "/email_read", "/email_search", "/read_notes", "/list_dir",
    "/read_file", "/search_in_files", "/youtube_list", "/youtube_read",
    "/youtube_transcript", "/get_current_time", "/get_weather", "/memory/search",
    "/knowledge/search", "/files/read", "/files/ask", "/files/formats", "/backup/export", "/models/status", "/gps/route", "/gps/suggest",
    "/connectors/rss", "/connectors/wikipedia", "/connectors/osm",
})
_PC_PREFIXES = ("/pc_", "/vision_click", "/vision_type", "/vision_locate", "/see", "/screenshot", "/click_by_description", "/screen_context")
_EXECUTE_POSTS = frozenset({
    "/task_simple", "/task_resume", "/task_cancel", "/task_pause", "/confirm_and_execute", "/run_python",
    "/code_run", "/code_run_file", "/code_test", "/code_benchmark",
    "/open_url", "/browser/open", "/browser/profile-mode", "/click_element", "/type_text", "/press_key", "/go_back",
    "/telegram/start", "/telegram/stop", "/v1/chat/completions", "/remira/turn", "/remira/stream", "/hey-myra/turn", "/hey-myra/stream",
    "/update/apply", "/lock/setup", "/lock/remove", "/email_send",
    "/delete_file", "/write_file", "/user_data/reset", "/voice/install",
    "/ollama/pull", "/plugins/install", "/plugins/import", "/task_start",
    "/setup/ollama", "/setup/model", "/setup/vision", "/github/sync",
    "/plugins/create", "/plugins/validate", "/images/generate",
    "/images/edit", "/voice/transcribe", "/voice/speak",
    "/integrations/apis/test",
    # Provider de modelos: guardar/testar pode enviar a chave guardada
    # a um host externo; token só-write não pode exfiltrá-la via "testar".
    "/model-provider", "/model-provider/test",
    # Laboratório: executar código/presets, corrigir instalação,
    # importar/ativar skills e correr benchmarks são execução.
    "/lab/presets/run", "/lab/doctor/fix", "/lab/benchmarks/run", "/models/benchmark-all",
    "/lab/skills/import", "/lab/skills/enable", "/lab/optimize/run",
})


def auth_mode() -> str:
    mode = os.environ.get("MYRA_AUTH_MODE", "enforce").strip().lower()
    return mode if mode in {"off", "warn", "enforce"} else "enforce"


def default_token_file() -> Path:
    configured = os.environ.get("MYRA_LOCAL_TOKEN_FILE", "").strip()
    if configured:
        return Path(configured).expanduser()
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / "Myra" / "local_token"
    if sys.platform == "darwin":
        return (Path.home() / "Library" / "Application Support" / "MYRA"
                / "local_token")
    return Path.home() / ".local" / "share" / "myra" / "local_token"


def get_or_create_local_token() -> str:
    configured = os.environ.get("MYRA_LOCAL_TOKEN", "").strip()
    if configured:
        return configured
    path = default_token_file()
    try:
        existing = path.read_text(encoding="utf-8").strip()
        if len(existing) >= 32:
            return existing
    except OSError:
        pass
    token = secrets.token_urlsafe(48)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        existing = path.read_text(encoding="utf-8").strip()
        if len(existing) >= 32:
            return existing
        # Arquivo vazio/corrompido: substitui atomicamente.
        tmp = path.with_suffix(".tmp")
        tmp.write_text(token + "\n", encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        tmp.replace(path)
        return token
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return token


def read_local_token() -> str:
    configured = os.environ.get("MYRA_LOCAL_TOKEN", "").strip()
    if configured:
        return configured
    try:
        return default_token_file().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def auth_headers() -> dict[str, str]:
    token = get_or_create_local_token()
    return {"Authorization": f"Bearer {token}"} if token else {}


def _scoped_tokens() -> list[tuple[str, frozenset[str]]]:
    tokens: list[tuple[str, frozenset[str]]] = []
    primary = get_or_create_local_token()
    if primary:
        tokens.append((primary, ALL_SCOPES))
    for env_name, scope in (
        ("MYRA_READ_TOKEN", "read"),
        ("MYRA_WRITE_TOKEN", "write"),
        ("MYRA_EXECUTE_TOKEN", "execute"),
        ("MYRA_PC_TOKEN", "pc"),
    ):
        value = os.environ.get(env_name, "").strip()
        if value:
            # Escopos maiores incluem leitura para o cliente conseguir
            # consultar estado sem receber o token principal.
            tokens.append((value, frozenset({"read", scope})))
    return tokens


def required_scope(method: str, path: str) -> str:
    # Callbacks/auth OAuth de música gravam tokens/estado: nunca são
    # leitura, mesmo sendo GET (token só-read não pode conectar conta).
    if path.startswith("/music/") and (
            path.endswith("/callback") or path.endswith("/auth")):
        return "write"
    # Google Calendar: conectar/sincronizar/desconectar mexe na conta
    # do utilizador (execute); estado tem e-mail da conta (write).
    if path in ("/agenda/google/auth", "/agenda/google/sync",
                "/agenda/google/disconnect", "/agenda/google/callback"):
        return "execute" if path != "/agenda/google/callback" else "write"
    if path == "/agenda/google/status":
        return "write"
    # Configuracao de plugin pode guardar segredo local: ler estado
    # (sem segredo) e write; guardar/testar e execute.
    if path.startswith("/plugins/") and path.endswith("/config"):
        return "write" if method.upper() == "GET" else "execute"
    if path.startswith("/plugins/") and path.endswith("/test"):
        return "execute"
    # Novas superfícies sensíveis: consentimento, envio de e-mail como o
    # usuário e leitura da caixa de entrada exigem execute; briefing e
    # dados pessoais (localização/contatos/links) não são leitura pura.
    if path in ("/daily-briefing/settings", "/agenda/import-email-invites") \
            or (path.startswith("/agenda/meetings/") and path.endswith("/send-invite")):
        return "execute" if method.upper() != "GET" else "write"
    if path == "/browser/live":
        return "pc"
    if path == "/browser/status":
        return "write"
    if path in ("/daily-briefing", "/daily_summary", "/agenda/history",
                "/agenda/month", "/media-library", "/media-library/download"):
        return "write"
    if method.upper() == "GET":
        return "read"
    if path.startswith(_PC_PREFIXES):
        return "pc"
    if path in _EXECUTE_POSTS or path.startswith("/tasks/") or path.startswith("/telegram/setup/") or \
            path.startswith("/github/account") or path.startswith("/integrations/gmail") or \
            path.endswith("/install-oneclick") or path.startswith("/runtime/service/") or path in (
                "/monitors/check",
                "/plugins/instagram-autopost/publicar",
                "/plugins/video-foto/processar",
                "/plugins/youtube-transcricao/transcrever"):
        return "execute"
    if path in _READ_POSTS:
        return "read"
    return "write"


def _is_exempt(method: str, path: str) -> bool:
    return (
        method.upper() == "OPTIONS"
        or (method.upper() == "GET" and path == "/")
        or path.startswith(_EXEMPT_PREFIXES)
        or (method.upper() == "GET" and path in _EXEMPT_PATHS)
    )


def _bearer_token(headers: list[tuple[bytes, bytes]]) -> str:
    for name, value in headers:
        if name.lower() == b"authorization":
            text = value.decode("latin-1").strip()
            if text.lower().startswith("bearer "):
                return text[7:].strip()
    return ""


def _scopes_for(token: str) -> frozenset[str] | None:
    if not token:
        return None
    matched: frozenset[str] | None = None
    for candidate, scopes in _scoped_tokens():
        if hmac.compare_digest(token, candidate):
            matched = scopes
    return matched


class LocalAuthMiddleware:
    """Middleware ASGI puro; preserva streaming/SSE e contratos existentes."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        mode = auth_mode()
        if mode == "off" or _is_exempt(method, path):
            await self.app(scope, receive, send)
            return
        scopes = _scopes_for(_bearer_token(scope.get("headers") or []))
        needed = required_scope(method, path)
        if scopes is not None and needed in scopes:
            # Login local: bloqueado trava a API (logout), menos as
            # rotas de desbloqueio e saude.
            if not path.startswith("/lock/") and path != "/health":
                try:
                    from tasks import local_lock as _ll
                    if _ll.is_locked():
                        body = json.dumps(
                            {"status": "bloqueado",
                             "result": "Myra bloqueada; desbloqueie com "
                                       "PIN, senha ou biometria"},
                            ensure_ascii=False).encode("utf-8")
                        await send({
                            "type": "http.response.start", "status": 423,
                            "headers": [
                                (b"content-type",
                                 b"application/json; charset=utf-8"),
                                (b"content-length",
                                 str(len(body)).encode("ascii"))]})
                        await send({"type": "http.response.body",
                                    "body": body})
                        return
                    _ll.touch()
                except Exception:
                    pass
            await self.app(scope, receive, send)
            return
        if mode == "warn":
            logger.warning(
                "MYRA_AUTH_MODE=warn: requisição sem escopo válido aceita method=%s path=%s needed=%s authenticated=%s",
                method, path, needed, scopes is not None,
            )
            await self.app(scope, receive, send)
            return
        status = 401 if scopes is None else 403
        body = json.dumps(
            {"status": "erro", "result": "não autorizado" if status == 401 else "escopo insuficiente"},
            ensure_ascii=False,
        ).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"www-authenticate", b"Bearer"),
            ],
        })
        await send({"type": "http.response.body", "body": body})
