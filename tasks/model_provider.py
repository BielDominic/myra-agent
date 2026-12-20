"""Adaptadores leves de LLM para o planner e o chat da MYRA.

Ollama continua sendo o padrão. O provider OpenAI-compatible é opt-in e
suporta gateways locais/remotos (incluindo DeepSeek API) sem dependências
adicionais. Nenhuma ferramenta/ação é executada aqui: este módulo só gera texto.

Segurança (revisão PR #54):
- A chave guardada no cofre fica amarrada a provider+host (campo
  ``username`` da credencial); mudar provider/endpoint sem nova chave
  nunca reutiliza silenciosamente a chave antiga.
- Variáveis ``MYRA_LLM_*`` são tudo-ou-nada: só contam quando
  ``MYRA_LLM_PROVIDER`` está definido, e nesse caso nenhum campo vem
  das preferências/cofre (sem configuração mista).
- Redirects nunca são seguidos (um 3xx é erro), para o header
  ``Authorization`` não vazar para outro host; IPs não-globais
  (privados, link-local, CGNAT, reservados) são recusados, exceto
  loopback explícito (gateway local).
- Respostas têm limite de tamanho e parse defensivo; o timeout do
  planner é um prazo total partilhado entre remoto e fallback local.
- ``local_only`` nas preferências força Ollama, mesmo com provider
  remoto configurado. Com provider remoto ativo, os prompts do
  planner (não só o chat) são enviados ao serviço escolhido.
"""
from __future__ import annotations

import json
import logging
import os
import time
from ipaddress import ip_address
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

logger = logging.getLogger("myra.model_provider")

REMOTE_PROVIDERS = ("openai", "openai-compatible", "deepseek")
PROVIDER_DEFAULTS = {
    "deepseek": {"base_url": "https://api.deepseek.com/v1",
                 "model": "deepseek-chat"},
    "openai": {"base_url": "https://api.openai.com/v1",
               "model": "gpt-4o-mini"},
}
# Teto de leitura da resposta do provider: um endpoint hostil/quebrado
# não pode encher a memória nem prender o planner com JSON infinito.
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_METADATA_HOSTNAMES = frozenset({"metadata.google.internal", "metadata.goog"})


class _NoRedirectHandler(HTTPRedirectHandler):
    """Nunca segue redirects: devolver None faz o urllib levantar
    HTTPError com o 3xx, em vez de reenviar Authorization a outro host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirectHandler())


def urlopen(request, timeout=None):
    """urlopen sem redirects (nome mantido para os testes poderem mockar)."""
    return _OPENER.open(request, timeout=timeout)


def _is_loopback_host(hostname: str) -> bool:
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return True
    try:
        return ip_address(hostname).is_loopback
    except ValueError:
        return False


def _clean_base_url(value: str) -> str:
    base = str(value or "").strip().rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("MYRA_LLM_BASE_URL deve ser uma URL http:// ou https:// válida")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("MYRA_LLM_BASE_URL não pode conter credenciais, query ou fragmento")
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise ValueError("MYRA_LLM_BASE_URL deve ser uma URL http:// ou https:// válida")
    loopback = _is_loopback_host(hostname)
    if hostname in _METADATA_HOSTNAMES:
        raise ValueError("Endpoint de metadados da nuvem não é permitido como provider")
    try:
        address = ip_address(hostname)
    except ValueError:
        address = None
    # SSRF: IP literal não-global (privado/link-local/CGNAT/reservado)
    # é recusado mesmo via HTTPS; só loopback explícito é aceite
    # (gateway local tipo LM Studio). Hostnames públicos que resolvam
    # para IPs privados continuam possíveis (DNS rebinding) — o
    # redirect bloqueado e a chave amarrada ao host limitam o dano.
    if address is not None and not loopback and not address.is_global:
        raise ValueError(
            "Endpoints para IPs privados/reservados não são permitidos; "
            "use um host público via HTTPS ou um gateway em loopback")
    if parsed.scheme == "http" and not loopback:
        raise ValueError("Endpoints HTTP remotos não são permitidos; use HTTPS")
    return base


def _openai_endpoint(base_url: str) -> str:
    base = _clean_base_url(base_url)
    if base.endswith("/chat/completions"):
        return base
    return base + ("" if base.endswith("/v1") else "/v1") + "/chat/completions"


def key_binding(provider: str, base_url: str) -> str:
    """Identidade provider+host a que uma chave guardada pertence."""
    provider = str(provider or "").strip().lower()
    parsed = urlsplit(str(base_url or "").strip())
    host = (parsed.hostname or "").lower()
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return f"{provider}|{parsed.scheme}://{host}:{port}"


def _content_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        ).strip()
    return ""


def _read_json(response, what: str) -> dict:
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise RuntimeError(f"{what} devolveu uma resposta demasiado grande "
                           f"(>{MAX_RESPONSE_BYTES} bytes); recusada")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"{what} devolveu uma resposta que não é JSON válido") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{what} devolveu um formato inesperado (esperado objeto JSON)")
    return data


def _provider_error_message(data) -> str:
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or error.get("code") or "").strip()[:300]
    if isinstance(error, str):
        return error.strip()[:300]
    return ""


def _request_json(request: Request, timeout: float, what: str) -> dict:
    """Pedido único, sem redirects/retries, com erro honesto e limitado."""
    try:
        with urlopen(request, timeout=max(0.1, float(timeout))) as response:
            data = _read_json(response, what)
    except HTTPError as exc:
        detail = ""
        try:
            detail = _provider_error_message(_read_json(exc, what))
        except Exception:
            detail = ""
        if 300 <= exc.code < 400:
            raise RuntimeError(
                f"{what} respondeu com redirect HTTP {exc.code}; redirects "
                "não são seguidos para não vazar a chave API") from exc
        raise RuntimeError(
            f"{what} respondeu HTTP {exc.code}" + (f": {detail}" if detail else "")
        ) from exc
    except URLError as exc:
        raise RuntimeError(f"Não foi possível ligar a {what}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError(f"{what} não respondeu dentro do prazo") from exc
    message = _provider_error_message(data)
    if message and not data.get("choices") and "response" not in data:
        raise RuntimeError(f"{what} devolveu um erro: {message}")
    return data


def runtime_config() -> dict:
    """Configuração efetiva do provider.

    Env é tudo-ou-nada: com ``MYRA_LLM_PROVIDER`` definido, base/modelo/
    chave vêm só do ambiente; sem ele, variáveis ``MYRA_LLM_*`` soltas
    são ignoradas e valem preferências + chave do cofre amarrada ao
    provider+host guardados. ``local_only`` força Ollama em qualquer caso.
    """
    try:
        from tasks import user_data
        saved = user_data.load_settings() or {}
    except Exception:
        saved = {}
    local_only = bool(saved.get("local_only"))

    env_provider = os.environ.get("MYRA_LLM_PROVIDER", "").strip().lower()
    if env_provider:
        provider = env_provider
        base_url = os.environ.get("MYRA_LLM_BASE_URL", "").strip()
        model = os.environ.get("MYRA_LLM_MODEL", "").strip()
        api_key = os.environ.get("MYRA_LLM_API_KEY", "").strip()
        source = "env"
        key_bound = bool(api_key)
    else:
        provider = str(saved.get("llm_provider") or "ollama").strip().lower()
        base_url = str(saved.get("llm_base_url") or "").strip()
        model = str(saved.get("llm_model") or "").strip()
        source = "settings"
        api_key = ""
        key_bound = False
        if provider in REMOTE_PROVIDERS:
            defaults = PROVIDER_DEFAULTS.get(provider, {})
            effective_base = base_url or defaults.get("base_url", "")
            try:
                from tasks import credentials_vault
                credential = credentials_vault.get("myra_llm_provider") or {}
            except Exception:
                credential = {}
            bound_to = str(credential.get("username") or "")
            if credential.get("secret") and effective_base and \
                    bound_to == key_binding(provider, effective_base):
                api_key = str(credential["secret"]).strip()
                key_bound = bool(api_key)
            elif credential.get("secret"):
                logger.warning(
                    "Chave do provider guardada não corresponde a %s; "
                    "não será reutilizada (guarde uma chave nova).",
                    key_binding(provider, effective_base) if effective_base else provider)

    defaults = PROVIDER_DEFAULTS.get(provider, {})
    base_url = base_url or defaults.get("base_url", "")
    model = model or defaults.get("model", "")

    configured_provider = provider
    if local_only and provider in REMOTE_PROVIDERS:
        provider = "ollama"
    return {
        "provider": provider,
        "configured_provider": configured_provider,
        "base_url": base_url,
        "model": model,
        "api_key": api_key if provider in REMOTE_PROVIDERS else "",
        "key_bound": key_bound,
        "source": source,
        "local_only": local_only,
    }


def _remote_chat_text(data: dict) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or \
            not isinstance(choices[0], dict):
        raise RuntimeError("Provider OpenAI-compatible não retornou choices")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise RuntimeError("Provider OpenAI-compatible retornou formato inesperado")
    text = _content_text(message.get("content"))
    if not text:
        raise RuntimeError("Provider OpenAI-compatible retornou conteúdo vazio")
    return text


def _validate_remote(selected: dict, model: str) -> tuple[str, str, str]:
    """Valida configuração remota ANTES de qualquer rede (fail-closed)."""
    provider = str(selected["provider"]).strip().lower()
    if provider not in REMOTE_PROVIDERS:
        raise ValueError("Provider remoto não está selecionado")
    base_url = str(selected.get("base_url") or "").strip()
    if not base_url:
        raise ValueError("Configure MYRA_LLM_BASE_URL para usar o provider remoto")
    _clean_base_url(base_url)
    model = str(model or selected.get("model") or "").strip()
    if not model:
        raise ValueError(
            "Modelo remoto vazio: informe o nome do modelo do provider "
            "(MYRA_LLM_MODEL ou Configurações → Modelos)")
    return provider, base_url, model


def generate_chat(messages, model: str, timeout: int = 120, config=None, *, poster=None) -> dict:
    """Gera uma resposta de chat OpenAI-compatible sem serializar a conversa.

    Só é usado quando um provider remoto está explicitamente selecionado
    (e ``local_only`` desligado). Imagens não são aceitas aqui: a camada
    de chat mantém pedidos com imagem no motor local, evitando envio
    multimodal implícito.
    """
    selected = runtime_config()
    _provider, base_url, model = _validate_remote(selected, model)
    if any(isinstance(m, dict) and m.get("images") for m in (messages or [])):
        raise ValueError("O provider remoto não recebe imagens; use um modelo local de visão")
    api_key = str(selected["api_key"]).strip()
    payload = {"model": model, "messages": [
        {"role": str(m.get("role") or "user"),
         "content": _content_text(m.get("content"))}
        for m in (messages or []) if isinstance(m, dict)
    ], "stream": False}
    config = config or {}
    for key in ("temperature", "max_tokens", "top_p"):
        if key in config:
            payload[key] = config[key]
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    endpoint = _openai_endpoint(base_url)
    if poster is not None:
        data = poster(endpoint, payload, timeout)
        if not isinstance(data, dict):
            raise RuntimeError("Provider OpenAI-compatible retornou formato inesperado")
        answer = _remote_chat_text(data)
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    else:
        request = Request(endpoint,
                          data=json.dumps(payload).encode("utf-8"),
                          headers=headers, method="POST")
        # Streaming agregado: timeout de inatividade, nao total -- uma
        # geracao longa que continua a produzir tokens nao e cortada.
        answer = "".join(generate_chat_stream(
            messages, model, timeout=timeout, config=config)).strip()
        if not answer:
            raise RuntimeError(
                "Provider OpenAI-compatible não retornou conteúdo")
        usage = {}
    return {"text": answer,
            "usage": {"prompt_tokens": usage.get("prompt_tokens"),
                      "completion_tokens": usage.get("completion_tokens")},
            "engine": "remote-openai-compatible", "model": model}


def _stream_ollama(prompt, system, timeout, format_json, model, ollama_url):
    """Chunks de texto do Ollama local, token a token (NDJSON)."""
    payload = {
        "model": model,
        "prompt": str(prompt),
        "system": str(system),
        # Streaming agregado: timeout de inatividade por leitura;
        # gerar uma landing page inteira num passo do planner pode
        # passar de 120s no total sem estar preso (evidencia 0.26.44).
        "stream": True,
        # keep_alive: planner e chat partilham o modelo carregado;
        # sem isto cada pausa >5min pagava cold start no 1o passo.
        "keep_alive": os.environ.get("MYRA_KEEP_ALIVE", "").strip() or "30m",
        "options": {"temperature": 0.1, "num_ctx": 4096},
    }
    if format_json:
        payload["format"] = "json"
    request = Request(
        ollama_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    total = 0
    try:
        with urlopen(request, timeout=max(0.1, float(timeout))) as response:
            for line in _iter_lines(response):
                total += len(line)
                if total > MAX_RESPONSE_BYTES:
                    raise RuntimeError(
                        "O Ollama local devolveu uma resposta demasiado "
                        f"grande (>{MAX_RESPONSE_BYTES} bytes); recusada")
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(data, dict):
                    continue
                if data.get("error"):
                    raise RuntimeError("Ollama: " + str(data["error"])[:300])
                chunk = str(data.get("response", "") or "")
                if chunk:
                    yield chunk
    except HTTPError as exc:
        raise RuntimeError(f"O Ollama local respondeu HTTP {exc.code}") from exc
    except URLError as exc:
        raise RuntimeError(f"Não foi possível ligar a O Ollama local: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError("O Ollama local não respondeu dentro do prazo") from exc
def _generate_ollama(prompt, system, timeout, format_json, model, ollama_url) -> str:
    text = "".join(_stream_ollama(
        prompt, system, timeout, format_json, model, ollama_url)).strip()
    if not text:
        raise RuntimeError("Ollama retornou uma resposta vazia")
    return text


def generate(
    prompt: str,
    system: str = "",
    timeout: int = 120,
    format_json: bool = True,
    *,
    default_model: str,
    ollama_url: str,
) -> str:
    """Gera texto pelo provider selecionado (planner).

    Ollama é o padrão. Com provider remoto ativo, o prompt do planner é
    enviado ao serviço escolhido; se o remoto falhar (rede/HTTP/parse),
    cai para o Ollama local dentro do MESMO prazo total ``timeout``.
    Erros de configuração (provider/endpoint/modelo inválidos, host
    privado) falham fechados, sem rede e sem fallback silencioso.
    """
    selected = runtime_config()
    provider = str(selected["provider"]).strip().lower()
    timeout = max(1, int(timeout))

    if provider in ("ollama", "local"):
        return _generate_ollama(prompt, system, timeout, format_json,
                                default_model, ollama_url)

    if provider not in REMOTE_PROVIDERS:
        raise ValueError(
            "MYRA_LLM_PROVIDER inválido; use 'ollama' ou 'openai-compatible'"
        )
    _provider, base_url, model = _validate_remote(selected, "")
    api_key = str(selected["api_key"]).strip()
    messages = []
    if system:
        messages.append({"role": "system", "content": str(system)})
    messages.append({"role": "user", "content": str(prompt)})
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "stream": False,
    }
    if format_json:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = Request(
        _openai_endpoint(base_url),
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    # Prazo total único: reserva uma fatia para o fallback local em vez
    # de somar timeout remoto + timeout local.
    deadline = time.monotonic() + timeout
    reserve = min(30.0, timeout / 3.0) if timeout > 10 else 0.0
    remote_budget = max(1.0, timeout - reserve)
    try:
        data = _request_json(request, remote_budget, "O provider remoto")
        return _remote_chat_text(data)
    except Exception as remote_exc:
        from tasks import model_index as _mi
        if not _mi.fallback_enabled(model):
            raise RuntimeError(
                f"Provider remoto falhou e o fallback automático está "
                f"desativado para {model}: {remote_exc}") from remote_exc
        remaining = deadline - time.monotonic()
        if remaining < 1.0:
            raise RuntimeError(
                f"Provider remoto falhou e não restou prazo para o "
                f"fallback local: {remote_exc}") from remote_exc
        logger.warning("Planner: provider remoto falhou (%s); "
                       "fallback para Ollama local.", remote_exc)
        try:
            return _generate_ollama(prompt, system, remaining, format_json,
                                    default_model, ollama_url)
        except Exception as local_exc:
            raise RuntimeError(
                f"Provider remoto falhou ({remote_exc}) e o fallback "
                f"local também falhou ({local_exc})") from local_exc


def generate_stream(
    prompt: str,
    system: str = "",
    timeout: int = 120,
    *,
    default_model: str,
    ollama_url: str,
):
    """Streaming token a token da resposta (conversa/síntese).

    Mesmo provider selecionado de ``generate``: Ollama local por
    padrão; remoto só se explicitamente configurado. Se o remoto
    falhar ANTES do primeiro chunk, cai para o Ollama local; depois
    de já ter emitido texto, o erro propaga (a UI mostra o parcial
    + erro, nunca recomeça a resposta em silêncio).
    """
    selected = runtime_config()
    provider = str(selected["provider"]).strip().lower()
    timeout = max(1, int(timeout))
    if provider in ("ollama", "local"):
        yield from _stream_ollama(prompt, system, timeout, False,
                                  default_model, ollama_url)
        return
    if provider not in REMOTE_PROVIDERS:
        raise ValueError(
            "MYRA_LLM_PROVIDER inválido; use 'ollama' ou 'openai-compatible'"
        )
    messages = []
    if system:
        messages.append({"role": "system", "content": str(system)})
    messages.append({"role": "user", "content": str(prompt)})
    deadline = time.monotonic() + timeout
    reserve = min(30.0, timeout / 3.0) if timeout > 10 else 0.0
    emitted = False
    try:
        for chunk in generate_chat_stream(
                messages, "", timeout=max(1.0, timeout - reserve),
                config={"temperature": 0.1}):
            emitted = True
            yield chunk
    except Exception as remote_exc:
        if emitted:
            raise
        from tasks import model_index as _mi
        remote_model = str(selected.get("model") or "")
        if not _mi.fallback_enabled(remote_model):
            raise RuntimeError(
                f"Provider remoto falhou e o fallback automático está "
                f"desativado para {remote_model}: {remote_exc}") from remote_exc
        remaining = deadline - time.monotonic()
        if remaining < 1.0:
            raise RuntimeError(
                "Provider remoto falhou e não restou prazo para o "
                f"fallback local: {remote_exc}") from remote_exc
        logger.warning("Streaming: provider remoto falhou (%s); "
                       "fallback para Ollama local.", remote_exc)
        yield from _stream_ollama(prompt, system, remaining, False,
                                  default_model, ollama_url)


def test_ollama(timeout: int = 5) -> dict:
    """Testa mesmo a ligação ao Ollama local (GET /api/tags)."""
    from tasks import local_models
    base = local_models.ollama_base()
    request = Request(base + "/api/tags", method="GET")
    data = _request_json(request, timeout, "O Ollama local")
    models = data.get("models")
    names = [str(m.get("name")) for m in models
             if isinstance(m, dict) and m.get("name")] \
        if isinstance(models, list) else []
    return {"base_url": base, "models": names}


def _iter_lines(response):
    """Linhas UTF-8 de uma resposta HTTP em streaming (NDJSON/SSE).

    Aceita tambem respostas sem iteracao (mocks/testes): le o corpo
    inteiro e divide em linhas. Decoding sempre UTF-8 explicito --
    mensagens pt-BR nunca viram "N?o".
    """
    try:
        iterator = iter(response)
    except TypeError:
        raw = response.read()
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        yield from text.splitlines()
        return
    for line in iterator:
        yield line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)


def _sse_delta_text(line: str) -> str:
    """Texto de uma linha SSE OpenAI-compatible ('' se nao houver)."""
    line = line.strip()
    if line.startswith("data:"):
        data = line[5:].strip()
    elif line.startswith("{"):
        data = line
    else:
        return ""
    if not data or data == "[DONE]":
        return ""
    try:
        payload = json.loads(data)
    except ValueError:
        return ""
    message = _provider_error_message(payload)
    if message and not payload.get("choices"):
        raise RuntimeError(f"O provider remoto devolveu um erro: {message}")
    choices = payload.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return ""
    delta = choices[0].get("delta") or choices[0].get("message") or {}
    return _content_text(delta.get("content")) if delta.get("content") else ""


def generate_chat_stream(messages, model: str, timeout: int = 180,
                         config=None, *, opener=None):
    """Streaming real do provider remoto: yields de texto por token.

    ``timeout`` e de INATIVIDADE (timeout do socket por leitura), nao
    total: uma resposta longa que continua a gerar nao morre aos
    120s como acontecia sem streaming (evidencia 0.26.44).
    """
    selected = runtime_config()
    # Mesma validacao fail-closed do caminho nao-stream: provider,
    # host publico/loopback, modelo nao vazio; chave so a amarrada
    # a este provider+host (runtime_config ja filtra).
    _provider, base_url, model = _validate_remote(selected, model)
    if any(isinstance(m, dict) and m.get("images") for m in (messages or [])):
        raise ValueError("O provider remoto não recebe imagens; use um modelo local de visão")
    api_key = str(selected["api_key"] or "").strip()
    payload = {"model": model, "messages": [
        {"role": str(m.get("role") or "user"),
         "content": _content_text(m.get("content"))}
        for m in (messages or []) if isinstance(m, dict)
    ], "stream": True}
    config = config or {}
    for key in ("temperature", "max_tokens", "top_p"):
        if key in config:
            payload[key] = config[key]
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = Request(_openai_endpoint(base_url),
                      data=json.dumps(payload).encode("utf-8"),
                      headers=headers, method="POST")
    # urlopen do modulo = opener sem redirects: Authorization nunca
    # e reenviado a outro host via 3xx.
    open_fn = opener or urlopen
    total = 0
    try:
        with open_fn(request, timeout=max(1, int(timeout))) as response:
            for line in _iter_lines(response):
                total += len(line)
                if total > MAX_RESPONSE_BYTES:
                    raise RuntimeError(
                        "O provider remoto devolveu uma resposta demasiado "
                        f"grande (>{MAX_RESPONSE_BYTES} bytes); recusada")
                text = _sse_delta_text(line)
                if text:
                    yield text
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise RuntimeError(
                f"O provider remoto respondeu com redirect HTTP {exc.code}; "
                "redirects não são seguidos para não vazar a chave API") from exc
        raise RuntimeError(f"O provider remoto respondeu HTTP {exc.code}") from exc
    except URLError as exc:
        raise RuntimeError(
            f"Não foi possível ligar a O provider remoto: {exc.reason}") from exc
