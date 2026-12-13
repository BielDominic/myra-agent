"""Adaptadores leves de LLM para o planner da MYRA.

Ollama continua sendo o padrão. O provider OpenAI-compatible é opt-in e
suporta gateways locais/remotos (incluindo DeepSeek API) sem dependências
adicionais. Nenhuma ferramenta/ação é executada aqui: este módulo só gera texto.
"""
from __future__ import annotations

import json
import os
from ipaddress import ip_address
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def _clean_base_url(value: str) -> str:
    base = str(value or "").strip().rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("MYRA_LLM_BASE_URL deve ser uma URL http:// ou https:// válida")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("MYRA_LLM_BASE_URL não pode conter credenciais, query ou fragmento")
    hostname = (parsed.hostname or "").lower()
    loopback = hostname == "localhost"
    try:
        loopback = loopback or ip_address(hostname).is_loopback
    except ValueError:
        pass
    if parsed.scheme == "http" and not loopback:
        raise ValueError("Endpoints HTTP remotos não são permitidos; use HTTPS")
    return base


def _openai_endpoint(base_url: str) -> str:
    base = _clean_base_url(base_url)
    if base.endswith("/chat/completions"):
        return base
    return base + ("" if base.endswith("/v1") else "/v1") + "/chat/completions"


def _content_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        ).strip()
    return ""


def runtime_config() -> dict:
    """Lê preferências não secretas e chave do cofre; env tem precedência."""
    try:
        from tasks import user_data
        saved = user_data.load_settings()
    except Exception:
        saved = {}
    try:
        from tasks import credentials_vault
        credential = credentials_vault.get("myra_llm_provider") or {}
        saved_key = credential.get("secret") or ""
    except Exception:
        saved_key = ""
    return {
        "provider": os.environ.get("MYRA_LLM_PROVIDER") or saved.get("llm_provider") or "ollama",
        "base_url": os.environ.get("MYRA_LLM_BASE_URL") or saved.get("llm_base_url") or "",
        "model": os.environ.get("MYRA_LLM_MODEL") or saved.get("llm_model") or "",
        "api_key": os.environ.get("MYRA_LLM_API_KEY") or saved_key,
    }


def generate_chat(messages, model: str, timeout: int = 120, config=None, *, poster=None) -> dict:
    """Gera uma resposta de chat OpenAI-compatible sem serializar a conversa.

    Só é usado quando MYRA_LLM_PROVIDER seleciona explicitamente um provider
    remoto/compatível. Imagens não são aceitas aqui: a camada de chat mantém
    pedidos com imagem no motor local, evitando envio multimodal implícito.
    """
    selected = runtime_config()
    provider = str(selected["provider"]).strip().lower()
    if provider not in ("openai", "openai-compatible", "deepseek"):
        raise ValueError("Provider remoto não está selecionado")
    base_url = str(selected["base_url"]).strip()
    if not base_url:
        raise ValueError("Configure MYRA_LLM_BASE_URL para usar o provider remoto")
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
    request = Request(_openai_endpoint(base_url),
                      data=json.dumps(payload).encode("utf-8"),
                      headers=headers, method="POST")
    if poster is not None:
        data = poster(request.full_url, payload, timeout)
    else:
        with urlopen(request, timeout=max(1, int(timeout))) as response:
            data = json.loads(response.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise RuntimeError("Provider OpenAI-compatible não retornou choices")
    message = choices[0].get("message") or {}
    answer = _content_text(message.get("content"))
    if not answer:
        raise RuntimeError("Provider OpenAI-compatible retornou conteúdo vazio")
    usage = data.get("usage") or {}
    return {"text": answer,
            "usage": {"prompt_tokens": usage.get("prompt_tokens"),
                      "completion_tokens": usage.get("completion_tokens")},
            "engine": "remote-openai-compatible", "model": model}


def generate(
    prompt: str,
    system: str = "",
    timeout: int = 120,
    format_json: bool = True,
    *,
    default_model: str,
    ollama_url: str,
) -> str:
    """Gera texto pelo provider selecionado nas variáveis MYRA_LLM_*.

    MYRA_LLM_PROVIDER=ollama (padrão) ou openai-compatible.
    Para OpenAI-compatible: MYRA_LLM_BASE_URL, MYRA_LLM_MODEL e, se
    necessário, MYRA_LLM_API_KEY. A chave nunca é persistida nem registrada.
    """
    selected = runtime_config()
    provider = str(selected["provider"]).strip().lower()
    env_model = os.environ.get("MYRA_LLM_MODEL", "").strip()
    model = env_model or (
        str(selected["model"]).strip()
        if provider not in ("ollama", "local") else default_model)
    timeout = max(1, int(timeout))

    if provider in ("ollama", "local"):
        payload = {
            "model": model,
            "prompt": str(prompt),
            "system": str(system),
            "stream": False,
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
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        text = str(data.get("response", "") or "").strip()
        if not text:
            raise RuntimeError("Ollama retornou uma resposta vazia")
        return text

    if provider not in ("openai", "openai-compatible", "deepseek"):
        raise ValueError(
            "MYRA_LLM_PROVIDER inválido; use 'ollama' ou 'openai-compatible'"
        )

    base_url = str(selected["base_url"]).strip()
    if not base_url:
        raise ValueError(
            "Configure MYRA_LLM_BASE_URL para usar um provider OpenAI-compatible"
        )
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
    with urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise RuntimeError("Provider OpenAI-compatible não retornou choices")
    message = choices[0].get("message") or {}
    text = _content_text(message.get("content"))
    if not text:
        raise RuntimeError("Provider OpenAI-compatible retornou conteúdo vazio")
    return text
