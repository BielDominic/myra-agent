# -*- coding: utf-8 -*-
"""Cofre local de credenciais (credentials-vault.json na pasta de dados).

Fonte única para GitHub/Gmail/etc.: fora do repositório, arquivo 0600
desde a criação (escrita atômica), segredo nunca devolvido pela API —
só metadados. Formato: lista de {service, label, username, secret,
updated_at}, o mesmo que /credentials já expunha.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import threading
import time
from pathlib import Path

from tasks.user_data import data_dir

_LOCK = threading.RLock()


def _is_windows() -> bool:
    return sys.platform == "win32"


def _dpapi_transform(secret: str, protect: bool) -> str:
    """Protege segredos com DPAPI no Windows (escopo do usuário atual)."""
    if not _is_windows():
        return secret
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32),
                    ("pbData", ctypes.POINTER(ctypes.c_ubyte))]
    raw = secret.encode("utf-8") if protect else base64.b64decode(secret)
    source = ctypes.create_string_buffer(raw)
    in_blob = DATA_BLOB(len(raw), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    out_blob = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_ptr = ctypes.POINTER(DATA_BLOB)
    crypt32.CryptProtectData.argtypes = [
        blob_ptr, ctypes.c_wchar_p, blob_ptr, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_uint32, blob_ptr]
    crypt32.CryptProtectData.restype = ctypes.c_int
    crypt32.CryptUnprotectData.argtypes = [
        blob_ptr, ctypes.POINTER(ctypes.c_wchar_p), blob_ptr,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, blob_ptr]
    crypt32.CryptUnprotectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if protect:
        ok = crypt32.CryptProtectData(ctypes.byref(in_blob), None, None, None, None,
                                      0x1, ctypes.byref(out_blob))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None,
                                        0x1, ctypes.byref(out_blob))
    if not ok:
        raise OSError("Windows DPAPI não conseguiu proteger/desproteger a credencial")
    try:
        result = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)
    return base64.b64encode(result).decode("ascii") if protect else result.decode("utf-8")


def _encode_secret(secret: str) -> tuple[str, str | None]:
    if _is_windows():
        return _dpapi_transform(secret, True), "dpapi"
    return secret, None


def _decode_entry(item: dict) -> dict:
    result = dict(item)
    if result.get("secret_protection") == "dpapi":
        result["secret"] = _dpapi_transform(result.get("secret", ""), False)
    return result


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
            return _decode_entry(item)
    return None


def put(service: str, secret: str, username: str = "",
        label: str = "") -> dict:
    with _LOCK:
        items = [c for c in load()
                 if not (isinstance(c, dict) and c.get("service") == service)]
        stored_secret, protection = _encode_secret(secret)
        entry = {"service": service, "label": label or service,
                 "username": username or "", "secret": stored_secret,
                 "updated_at": int(time.time())}
        if protection:
            entry["secret_protection"] = protection
        items.append(entry)
        _save(items)
        return {k: v for k, v in entry.items()
                if k not in ("secret", "secret_protection")}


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
    return [{k: v for k, v in c.items()
             if k not in ("secret", "secret_protection")}
            for c in load() if isinstance(c, dict)]
