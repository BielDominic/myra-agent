# -*- coding: utf-8 -*-
"""Contexto (tela/reunião/documentos) só com permissão explícita.

Registo de consentimento por fonte, com expiração: nenhuma fonte é
lida sem permissão ativa concedida pelo utilizador. Este módulo não
captura nada por si — apenas governa a permissão que as ferramentas
existentes (``/screen_context``, notas de reunião, busca em
documentos) devem verificar antes de ler.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

SOURCES = ("tela", "reuniao", "documentos", "microfone")
MAX_GRANT_SECONDS = 24 * 3600


def _path() -> Path:
    configured = os.environ.get("MYRA_CONTEXT_CONSENT", "").strip()
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) / "Myra" if base else Path.home() / ".local" / "share" / "myra"
    return root / "context_consent.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _check_source(source: str) -> str:
    source = str(source).strip().lower()
    if source not in SOURCES:
        raise ValueError(f"fonte inválida: {source} (válidas: {', '.join(SOURCES)})")
    return source


def grant(source: str, seconds: int = 3600) -> dict:
    source = _check_source(source)
    seconds = max(60, min(int(seconds), MAX_GRANT_SECONDS))
    data = _load()
    data[source] = {"granted_at": time.time(),
                    "expires_at": time.time() + seconds}
    _save(data)
    return status()


def revoke(source: str) -> dict:
    source = _check_source(source)
    data = _load()
    data.pop(source, None)
    _save(data)
    return status()


def allowed(source: str) -> bool:
    source = _check_source(source)
    # Carta de permissão "sempre" (chat/widget) vale permanentemente
    # até revogar nas configurações; concessão temporária antiga segue.
    try:
        from tasks import permissions as _permissions
        if _permissions.allowed_always(source):
            return True
    except Exception:
        pass
    entry = _load().get(source) or {}
    return float(entry.get("expires_at", 0)) > time.time()


def require(source: str) -> None:
    if not allowed(source):
        raise PermissionError(
            f"Sem permissão ativa para contexto de '{source}'. "
            "Permita na carta de aprovação no chat/widget ou nas configurações.")


def status() -> dict:
    now = time.time()
    data = _load()
    return {"sources": {
        source: {"allowed": float((data.get(source) or {}).get(
            "expires_at", 0)) > now,
            "expires_at": (data.get(source) or {}).get("expires_at")}
        for source in SOURCES}}
