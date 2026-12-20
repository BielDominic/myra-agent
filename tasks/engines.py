# -*- coding: utf-8 -*-
"""Motores locais de modelo (bloco 0.26.39): além do Ollama, de verdade.

Motores reais e detetáveis, todos locais e gratuitos:
- ``ollama``     — API própria (já existia; reutiliza local_models).
- ``lmstudio``   — OpenAI-compatível em 127.0.0.1:1234 (já existia).
- ``llamacpp``   — llama.cpp ``llama-server`` OpenAI-compatível
  (``MYRA_LLAMACPP_HOST``, omissão 127.0.0.1:8080): deteta via
  ``/v1/models``; sem servidor a responder, aparece como não a correr.
- ``openai-compat`` — qualquer servidor OpenAI-compatível LOCAL que o
  utilizador configure (``MYRA_OPENAI_COMPAT_HOST``). Só loopback é
  aceite: a Myra é local/free e não manda conversas para fora por
  esta via.

Nada é inventado: modelo só aparece se o motor responder (ou, no
Ollama, se estiver baixado nos manifests, marcado indisponível).
"""
from __future__ import annotations

import ipaddress
import json
import os
import urllib.parse
import urllib.request

from tasks import local_models as _models


def keep_alive(config=None):
    """Quanto tempo o Ollama mantém o modelo carregado.

    Sem isto vale o padrão do Ollama (5 min): voltar à Myra depois
    de uma pausa pagava o cold start inteiro (recarregar vários GB)
    antes do primeiro token. 30m por omissão, configurável por
    pedido (config) ou MYRA_KEEP_ALIVE; "0" desliga.
    """
    config = config or {}
    if "keep_alive" in config:
        return config["keep_alive"]
    return os.environ.get("MYRA_KEEP_ALIVE", "").strip() or "30m"


def _loopback_base(value, default):
    raw = str(value or "").strip().rstrip("/") or default
    if "://" not in raw:
        raw = "http://" + raw
    host = urllib.parse.urlparse(raw).hostname or ""
    if host in ("localhost",):
        return raw
    try:
        if ipaddress.ip_address(host).is_loopback:
            return raw
    except ValueError:
        pass
    raise ValueError(
        f"motor local tem de ser loopback (127.0.0.1/localhost), não {host!r}")


def llamacpp_base():
    return _loopback_base(os.environ.get("MYRA_LLAMACPP_HOST"),
                          "http://127.0.0.1:8080")


def openai_compat_base():
    configured = os.environ.get("MYRA_OPENAI_COMPAT_HOST", "").strip()
    if not configured:
        return None
    return _loopback_base(configured, "")


def _get_json(url, timeout=2):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _openai_models(base, fonte, getter=None):
    get = getter or _get_json
    try:
        data = get(base + "/v1/models")
    except Exception:
        return [], False
    models = [_models._classify({
        "name": item.get("id", ""), "fonte": fonte, "disponivel": True,
        "parameter_size": "", "quantization_level": ""})
        for item in data.get("data") or [] if item.get("id")]
    return models, True


def detect_engines(start_service=False, getter=None) -> dict:
    """Estado real de cada motor + modelos que cada um serve agora."""
    detected = _models.detect(start_service=start_service)
    by_source = {}
    for model in detected["models"]:
        by_source.setdefault(model.get("fonte", "?"), []).append(model)

    engines = [
        {"id": "ollama", "title": "Ollama", "base": _models.ollama_base(),
         "installed": detected["ollama_installed"],
         "running": detected["ollama_running"],
         "models": by_source.get("ollama", [])},
        {"id": "lmstudio", "title": "LM Studio",
         "base": _models.lmstudio_base(),
         "installed": detected["lmstudio_installed"],
         "running": detected["lmstudio_running"],
         "models": by_source.get("lmstudio", [])},
    ]
    llama_models, llama_running = _openai_models(
        llamacpp_base(), "llamacpp", getter=getter)
    engines.append({
        "id": "llamacpp", "title": "llama.cpp (llama-server)",
        "base": llamacpp_base(), "installed": llama_running,
        "running": llama_running, "models": llama_models,
        "note_pt": None if llama_running else
        "Sem llama-server a responder. Arranque-o com um GGUF "
        "(llama-server -m modelo.gguf) e atualize.",
        "note_en": None if llama_running else
        "No llama-server responding. Start one with a GGUF "
        "(llama-server -m model.gguf) and refresh."})
    compat_base = None
    compat_error = None
    try:
        compat_base = openai_compat_base()
    except ValueError as exc:
        compat_error = str(exc)
    if compat_base:
        compat_models, compat_running = _openai_models(
            compat_base, "openai-compat", getter=getter)
        engines.append({
            "id": "openai-compat", "title": "OpenAI-compatível local",
            "base": compat_base, "installed": True,
            "running": compat_running, "models": compat_models})
    elif compat_error:
        engines.append({
            "id": "openai-compat", "title": "OpenAI-compatível local",
            "base": None, "installed": False, "running": False,
            "models": [], "error": compat_error})
    gguf = by_source.get("gguf", [])
    return {"status": "ok", "engines": engines, "gguf_files": gguf,
            "available_models": [
                {"name": m["name"], "engine": e["id"]}
                for e in engines for m in e["models"] if m.get("disponivel")],
            "message": detected["message"]}


def chat(engine, model, messages, timeout=180, config=None, poster=None) -> dict:
    """Uma conversa real com o motor local. Devolve texto + usage se houver.

    Sem ``poster`` agrega o streaming real: ``timeout`` e de
    inatividade por leitura, nao total (geracoes longas nao morrem
    aos 120s). Com ``poster`` mantem o caminho sincrono dos testes.
    """
    config = config or {}
    if poster is None and engine in ("ollama", "lmstudio", "llamacpp",
                                     "openai-compat",
                                     "remote-openai-compatible"):
        text = "".join(chat_stream(engine, model, messages,
                                   timeout=timeout, config=config)).strip()
        return {"text": text,
                "usage": {"prompt_tokens": None, "completion_tokens": None},
                "engine": engine, "model": model}
    if engine == "remote-openai-compatible":
        from tasks import model_provider
        return model_provider.generate_chat(
            messages, model, timeout=timeout, config=config, poster=poster)
    if engine == "ollama":
        body = {"model": model, "messages": messages, "stream": False,
                "keep_alive": keep_alive(config)}
        options = {k: config[k] for k in
                   ("temperature", "num_predict", "num_ctx", "top_p")
                   if k in config}
        if options:
            body["options"] = options
        data = _post(_models.ollama_base() + "/api/chat", body, timeout, poster)
        text = ((data.get("message") or {}).get("content") or "")
        usage = {"prompt_tokens": data.get("prompt_eval_count"),
                 "completion_tokens": data.get("eval_count")}
    elif engine in ("lmstudio", "llamacpp", "openai-compat"):
        base = {"lmstudio": _models.lmstudio_base(),
                "llamacpp": llamacpp_base(),
                "openai-compat": openai_compat_base()}[engine]
        if not base:
            raise ValueError("motor openai-compat não configurado "
                             "(MYRA_OPENAI_COMPAT_HOST)")
        msgs=[({"role":m.get("role"),"content":[{"type":"text","text":m.get("content") or ""}]+[{"type":"image_url","image_url":{"url":"data:image/png;base64,"+i}} for i in (m.get("images") or [])]} if m.get("images") else m) for m in messages]
        body = {"model": model, "messages": msgs}
        if "max_tokens" not in config and "num_predict" in config:
            config = {**config, "max_tokens": config["num_predict"]}
        for key in ("temperature", "max_tokens", "top_p"):
            if key in config:
                body[key] = config[key]
        data = _post(base + "/v1/chat/completions", body, timeout, poster)
        choices = data.get("choices") or [{}]
        text = ((choices[0].get("message") or {}).get("content") or "")
        raw_usage = data.get("usage") or {}
        usage = {"prompt_tokens": raw_usage.get("prompt_tokens"),
                 "completion_tokens": raw_usage.get("completion_tokens")}
    else:
        raise ValueError(f"motor desconhecido: {engine}")
    return {"text": text, "usage": usage, "engine": engine, "model": model}


def _post(url, body, timeout, poster=None):
    if poster is not None:
        return poster(url, body, timeout)
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def chat_stream(engine, model, messages, timeout=180, config=None, opener=None):
    """Streaming com continuação automática se truncar no limite.

    Se o motor parar por limite de tokens (done_reason/finish_reason
    = "length") a meio da palavra, pede a continuação exata ao mesmo
    modelo (até 3x) em vez de entregar a resposta cortada.
    """
    msgs = list(messages or [])
    for _tentativa in range(4):
        estado = {}
        partes = []
        for texto in _chat_stream_once(engine, model, msgs, timeout=timeout,
                                       config=config, opener=opener,
                                       estado=estado):
            partes.append(texto)
            yield texto
        if estado.get("finish") != "length" or not "".join(partes).strip():
            return
        msgs = msgs + [
            {"role": "assistant", "content": "".join(partes)},
            {"role": "user", "content":
             "Continue exatamente de onde parou, sem repetir nada do "
             "que já escreveu e sem recomeçar a frase."}]


def _chat_stream_once(engine, model, messages, timeout=180, config=None,
                      opener=None, estado=None):
    """Streaming real de tokens do motor local (yields de texto).

    ``timeout`` e de INATIVIDADE por leitura, nao total: com um modelo
    local tipico (qwen2.5:7b/qwen3:8b) uma landing page pode demorar
    mais de 120s a gerar sem estar presa -- sem streaming morria no
    timeout total do backend enquanto o frontend esperava 180s
    (evidencia 0.26.44). Decoding sempre UTF-8 explicito.
    """
    config = config or {}
    if engine == "remote-openai-compatible":
        from tasks import model_provider
        yield from model_provider.generate_chat_stream(
            messages, model, timeout=timeout, config=config, opener=opener)
        return
    from tasks import model_provider as _mp
    if engine == "ollama":
        body = {"model": model, "messages": messages, "stream": True,
                "keep_alive": keep_alive(config)}
        options = {k: config[k] for k in
                   ("temperature", "num_predict", "num_ctx", "top_p")
                   if k in config}
        if options:
            body["options"] = options
        url = _models.ollama_base() + "/api/chat"
        parse = "ollama"
    elif engine in ("lmstudio", "llamacpp", "openai-compat"):
        base = {"lmstudio": _models.lmstudio_base(),
                "llamacpp": llamacpp_base(),
                "openai-compat": openai_compat_base()}[engine]
        if not base:
            raise ValueError("motor openai-compat não configurado "
                             "(MYRA_OPENAI_COMPAT_HOST)")
        msgs = [({"role": m.get("role"),
                  "content": [{"type": "text", "text": m.get("content") or ""}]
                  + [{"type": "image_url",
                      "image_url": {"url": "data:image/png;base64," + i}}
                     for i in (m.get("images") or [])]}
                 if m.get("images") else m) for m in messages]
        body = {"model": model, "messages": msgs, "stream": True}
        if "max_tokens" not in config and "num_predict" in config:
            config = {**config, "max_tokens": config["num_predict"]}
        for key in ("temperature", "max_tokens", "top_p"):
            if key in config:
                body[key] = config[key]
        url = base + "/v1/chat/completions"
        parse = "sse"
    else:
        raise ValueError(f"motor desconhecido: {engine}")
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"})
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=max(1, int(timeout))) as resp:
        for line in _mp._iter_lines(resp):
            if parse == "sse":
                if estado is not None and '"finish_reason"' in line:
                    try:
                        dados = json.loads(line.split("data:", 1)[-1])
                        fim = ((dados.get("choices") or [{}])[0]
                               .get("finish_reason"))
                        if fim:
                            estado["finish"] = fim
                    except (ValueError, IndexError, AttributeError):
                        pass
                text = _mp._sse_delta_text(line)
                if text:
                    yield text
                continue
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if data.get("error"):
                raise RuntimeError("Ollama: " + str(data["error"])[:300])
            if estado is not None and data.get("done_reason"):
                estado["finish"] = data["done_reason"]
            text = ((data.get("message") or {}).get("content") or "")
            if text:
                yield text
