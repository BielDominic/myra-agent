# -*- coding: utf-8 -*-
"""Conector Home Assistant (conta/instância do próprio utilizador).

Sem configuração, o estado é honestamente ``desconectado``. O token de
longa duração fica só no ficheiro local (0600) e nunca é devolvido.
Ações sensíveis (fechaduras, alarmes) exigem confirmação explícita.
Cliente HTTP injetável para testes sem rede.
"""
from __future__ import annotations

import json
import os
import stat
import urllib.request
from pathlib import Path

SENSITIVE_DOMAINS = ("lock", "alarm_control_panel")


def _config_path() -> Path:
    configured = os.environ.get("MYRA_HOME_ASSISTANT_CONFIG", "").strip()
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) / "Myra" if base else Path.home() / ".local" / "share" / "myra"
    return root / "home_assistant.json"


def _load() -> dict:
    try:
        return json.loads(_config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def configure(base_url: str, token: str) -> dict:
    url = str(base_url or "").strip().rstrip("/")
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("URL do Home Assistant inválida (http/https)")
    if not str(token or "").strip():
        raise ValueError("token obrigatório (crie um token de longa duração "
                         "no seu perfil do Home Assistant)")
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"base_url": url, "token": str(token).strip()}),
                    encoding="utf-8")
    try:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    return status()


def disconnect() -> dict:
    try:
        _config_path().unlink()
    except OSError:
        pass
    return status()


def status() -> dict:
    config = _load()
    connected = bool(config.get("base_url") and config.get("token"))
    return {"connected": connected,
            "state": "configurado" if connected else "desconectado",
            "base_url": config.get("base_url") if connected else None,
            "note": (None if connected else
                     "Configure a URL local e um token de longa duração "
                     "da sua instância Home Assistant.")}


def _request(method: str, path: str, payload=None, client=None):
    config = _load()
    if not (config.get("base_url") and config.get("token")):
        raise ValueError("Home Assistant desconectado: configure primeiro.")
    url = config["base_url"] + path
    headers = {"Authorization": f"Bearer {config['token']}",
               "Content-Type": "application/json"}
    if client is not None:
        return client(method, url, headers, payload)
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method)
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read().decode("utf-8", "replace")
        return json.loads(body) if body.strip() else {}


def list_entities(client=None) -> list[dict]:
    states = _request("GET", "/api/states", client=client)
    return [{"entity_id": s.get("entity_id"), "state": s.get("state"),
             "name": (s.get("attributes") or {}).get("friendly_name")}
            for s in states if isinstance(s, dict)]


def call_service(domain: str, service: str, entity_id: str,
                 confirm: bool = False, client=None) -> dict:
    domain = str(domain).strip().lower()
    if domain in SENSITIVE_DOMAINS and not confirm:
        raise ValueError(
            f"Ação sensível ({domain}) exige confirmação explícita.")
    result = _request("POST", f"/api/services/{domain}/{service}",
                      {"entity_id": str(entity_id)}, client=client)
    return {"status": "ok", "domain": domain, "service": service,
            "entity_id": str(entity_id), "result": result}
