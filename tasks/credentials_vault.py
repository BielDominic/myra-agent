# -*- coding: utf-8 -*-
"""Cofre local de credenciais (credentials-vault.json na pasta de dados).

Fonte única para GitHub/Gmail/etc.: fora do repositório, arquivo 0600
desde a criação (escrita atômica), segredo nunca devolvido pela API —
só metadados. Formato: lista de {service, label, username, secret,
updated_at}, o mesmo que /credentials já expunha.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from tasks.user_data import data_dir

_LOCK = threading.RLock()


def vault_path() -> Path:
    return data_dir() / "credentials-vault.json"


def load() -> list:
    try:
        data = json.loads(vault_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _save(items: list) -> None:
    path = vault_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(items, ensure_ascii=False, indent=2))
    tmp.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def get(service: str) -> dict | None:
    for item in load():
        if isinstance(item, dict) and item.get("service") == service:
            return item
    return None


def put(service: str, secret: str, username: str = "",
        label: str = "") -> dict:
    with _LOCK:
        items = [c for c in load()
                 if not (isinstance(c, dict) and c.get("service") == service)]
        entry = {"service": service, "label": label or service,
                 "username": username or "", "secret": secret,
                 "updated_at": int(time.time())}
        items.append(entry)
        _save(items)
        return {k: v for k, v in entry.items() if k != "secret"}


def remove(service: str) -> bool:
    with _LOCK:
        items = load()
        kept = [c for c in items
                if not (isinstance(c, dict) and c.get("service") == service)]
        if len(kept) != len(items):
            _save(kept)
            return True
        return False


def public_list() -> list:
    """Metadados apenas — nunca o segredo."""
    return [{k: v for k, v in c.items() if k != "secret"}
            for c in load() if isinstance(c, dict)]
