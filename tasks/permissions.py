# -*- coding: utf-8 -*-
"""Cartas de permissão da Myra: permitir uma vez, sempre ou recusar.

Fonte única para chat e widget. O pedido pendente e a concessão
permanente ficam persistidos localmente; decidir num lado resolve
nos dois. ``sempre`` só é concedido por clique explícito e pode ser
revogado nas configurações. ``uma_vez`` vale só para a ação da carta.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

CATALOG = {
    "tela": {
        "titulo": "Ver sua tela",
        "descricao": "A Myra quer capturar e olhar sua tela para responder a este pedido.",
    },
    "microfone": {
        "titulo": "Usar o microfone",
        "descricao": "A Myra quer ouvir pelo microfone neste computador.",
    },
    "documentos": {
        "titulo": "Ler seus documentos",
        "descricao": "A Myra quer procurar e ler documentos locais para responder.",
    },
    "reuniao": {
        "titulo": "Acompanhar reunião",
        "descricao": "A Myra quer usar o contexto da reunião para resumir e anotar ações.",
    },
    "controle_pc": {
        "titulo": "Controlar o computador",
        "descricao": "A Myra quer usar mouse e teclado neste computador.",
    },
    "localizacao": {
        "titulo": "Usar sua localização",
        "descricao": "A Myra quer usar sua localização para trânsito, clima e rotas.",
    },
}
DECISIONS = ("uma_vez", "sempre", "recusar")
_LOCK = threading.Lock()


def _path() -> Path:
    configured = os.environ.get("MYRA_PERMISSIONS", "").strip()
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) / "Myra" if base else Path.home() / ".local" / "share" / "myra"
    return root / "permissions.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("grants", {})
    data.setdefault("requests", [])
    return data


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _check(permission: str) -> str:
    permission = str(permission or "").strip().lower()
    if permission not in CATALOG:
        raise ValueError(f"permissão inválida: {permission}")
    return permission


def _public_request(req: dict) -> dict:
    return {k: req.get(k) for k in (
        "id", "permission", "titulo", "descricao", "origem", "status",
        "decision", "result", "created_at", "decided_at")}


def status() -> dict:
    with _LOCK:
        data = _load()
        grants = data.get("grants") or {}
        return {
            "permissions": [
                {"id": pid, **meta,
                 "mode": (grants.get(pid) or {}).get("mode", "perguntar"),
                 "granted_at": (grants.get(pid) or {}).get("granted_at")}
                for pid, meta in CATALOG.items()],
            "pending": [_public_request(r) for r in data.get("requests", [])
                        if r.get("status") in ("pendente", "executando")],
            "recent": [_public_request(r) for r in
                       list(reversed(data.get("requests", [])))[:10]],
        }


def allowed_always(permission: str) -> bool:
    permission = _check(permission)
    with _LOCK:
        return ((_load().get("grants") or {}).get(permission) or {}).get(
            "mode") == "sempre"


def request(permission: str, action: dict | None = None,
            origem: str = "chat", descricao: str = "") -> dict:
    """Cria (ou reaproveita) a carta pendente para esta ação."""
    permission = _check(permission)
    action = dict(action or {})
    with _LOCK:
        data = _load()
        for req in data["requests"]:
            if (req.get("status") == "pendente"
                    and req.get("permission") == permission
                    and req.get("action") == action):
                return _public_request(req)
        req = {
            "id": uuid.uuid4().hex[:16],
            "permission": permission,
            "titulo": CATALOG[permission]["titulo"],
            "descricao": descricao or CATALOG[permission]["descricao"],
            "action": action,
            "origem": str(origem or "chat"),
            "status": "pendente",
            "decision": None,
            "result": None,
            "created_at": time.time(),
            "decided_at": None,
        }
        data["requests"] = (data["requests"] + [req])[-50:]
        _save(data)
        return _public_request(req)


def get_request(request_id: str) -> dict | None:
    with _LOCK:
        for req in _load()["requests"]:
            if req.get("id") == str(request_id):
                return dict(req)
    return None


def decide(request_id: str, decision: str) -> dict:
    """Registra a decisão uma única vez; a segunda chamada devolve o
    estado já decidido (chat e widget não executam em dobro)."""
    decision = str(decision or "").strip().lower()
    if decision not in DECISIONS:
        raise ValueError("decisão inválida: use uma_vez, sempre ou recusar")
    with _LOCK:
        data = _load()
        for req in data["requests"]:
            if req.get("id") != str(request_id):
                continue
            if req.get("status") != "pendente":
                return {**_public_request(req), "already_decided": True,
                        "action": req.get("action") or {}}
            req["decision"] = decision
            req["decided_at"] = time.time()
            if decision == "recusar":
                req["status"] = "recusada"
                req["result"] = "Permissão recusada. Não fiz nada."
            else:
                req["status"] = "executando"
                if decision == "sempre":
                    data["grants"][req["permission"]] = {
                        "mode": "sempre", "granted_at": time.time()}
            _save(data)
            return {**_public_request(req), "already_decided": False,
                    "action": req.get("action") or {}}
    raise ValueError("carta de permissão não encontrada")


def finish(request_id: str, result: str, ok: bool = True) -> dict:
    with _LOCK:
        data = _load()
        for req in data["requests"]:
            if req.get("id") == str(request_id):
                req["status"] = "concluida" if ok else "erro"
                req["result"] = str(result or "")
                _save(data)
                return _public_request(req)
    raise ValueError("carta de permissão não encontrada")


def set_always(permission: str, enabled: bool) -> dict:
    permission = _check(permission)
    with _LOCK:
        data = _load()
        if enabled:
            data["grants"][permission] = {"mode": "sempre",
                                          "granted_at": time.time()}
        else:
            data["grants"].pop(permission, None)
        _save(data)
    return status()


def revoke(permission: str) -> dict:
    return set_always(permission, False)
