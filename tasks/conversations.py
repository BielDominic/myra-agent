# -*- coding: utf-8 -*-
"""Conversas da interface própria MYRA Desktop (sem OpenWebUI).

A plataforma sincroniza as conversas para este arquivo local; as
ferramentas pc_get_chats/pc_remove_chat/pc_rename_chat operam aqui.
Dados antigos nunca são apagados pela migração.
"""
from __future__ import annotations

import json
import threading
import time

from tasks import user_data

_LOCK = threading.RLock()


def _path():
    return user_data.data_dir() / "myra_conversations.json"


def _read() -> list:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write(items: list) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items[:200], ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _clean(item) -> dict | None:
    if not isinstance(item, dict) or not item.get("id"):
        return None
    msgs = []
    for m in (item.get("messages") or [])[-200:]:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant", "system"):
            content = m.get("content")
            msgs.append({"role": m["role"],
                         "content": content if isinstance(content, str) else str(content or "")[:8000],
                         "createdAt": m.get("createdAt")})
    return {"id": str(item["id"])[:200],
            "title": str(item.get("title") or "Nova conversa")[:200],
            "messages": msgs,
            "updatedAt": item.get("updatedAt") or int(time.time() * 1000)}


def sync(items) -> dict:
    cleaned = [c for c in (_clean(i) for i in (items or [])) if c]
    with _LOCK:
        _write(cleaned)
    return {"status": "ok", "total": len(cleaned)}


def list_chats(quantidade: int = 20) -> list:
    with _LOCK:
        return _read()[:max(0, int(quantidade))]


def _resolve(items, indice, chat_id):
    if chat_id:
        return next((i for i, c in enumerate(items) if c.get("id") == chat_id), None)
    return indice if 0 <= int(indice) < len(items) else None


def remove(indice: int = 0, chat_id: str = None) -> dict:
    with _LOCK:
        items = _read()
        pos = _resolve(items, indice, chat_id)
        if pos is None:
            return {"status": "erro", "result": "Conversa não encontrada na interface MYRA."}
        removed = items.pop(pos)
        _write(items)
    return {"status": "ok", "result": f"Conversa apagada: {removed.get('title', '')[:60]}"}


def remove_by_search(termo: str, limite: int = 20) -> dict:
    with _LOCK:
        items = _read()
        alvo = [c for c in items if termo.lower() in str(c.get("title", "")).lower()][:limite]
        ids = {c["id"] for c in alvo}
        _write([c for c in items if c["id"] not in ids])
    return {"status": "ok", "result": f"{len(alvo)} conversa(s) apagada(s) (busca: {termo!r})"}


def remove_all(confirmar: bool) -> dict:
    if not confirmar:
        return {"status": "erro",
                "result": "ATENCAO: para apagar TODAS as conversas, chame de novo com confirmar=true"}
    with _LOCK:
        total = len(_read())
        _write([])
    return {"status": "ok", "result": f"{total} conversa(s) apagada(s) (TODAS)"}


def rename(novo_titulo: str, indice: int = 0, chat_id: str = None) -> dict:
    with _LOCK:
        items = _read()
        pos = _resolve(items, indice, chat_id)
        if pos is None:
            return {"status": "erro", "result": "Conversa não encontrada na interface MYRA."}
        items[pos]["title"] = str(novo_titulo)[:200]
        _write(items)
    return {"status": "ok", "result": f"Conversa renomeada para {novo_titulo!r}"}
