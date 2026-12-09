# -*- coding: utf-8 -*-
"""Telegram por usuário: cada pessoa cria o próprio bot no BotFather.

O token fica só na pasta de dados local do usuário (arquivo 0600, fora
do repositório, nunca devolvido pela API). Pareamento por código de uso
único com validade curta: só a conta que enviar o código entra na
allowlist; qualquer outra pessoa é ignorada/recusada. Revogar apaga
token e allowlist locais (e orienta revogar também no BotFather).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path

from tasks.user_data import data_dir

_TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{20,}$")
PAIR_TTL_SECONDS = 600


def _path() -> Path:
    return data_dir() / "telegram.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def config() -> dict:
    """Config efetiva: arquivo local do usuário, com env como legado."""
    data = _load()
    token = str(data.get("token") or
                os.environ.get("MYRA_TELEGRAM_BOT_TOKEN", "")).strip()
    allowed = {str(c) for c in data.get("allowed_chat_ids") or []}
    if not allowed:
        allowed = {c.strip() for c in
                   os.environ.get("MYRA_TELEGRAM_ALLOWED_CHAT_IDS", "").split(",")
                   if c.strip()}
    return {"token": token, "allowed_chat_ids": allowed,
            "bot_username": data.get("bot_username") or None,
            "fonte": "local" if data.get("token") else
                     ("ambiente" if token else None)}


def status() -> dict:
    cfg = config()
    data = _load()
    pair = data.get("pair") or {}
    return {
        "status": "ok",
        "configurado": bool(cfg["token"]),
        "pareado": bool(cfg["allowed_chat_ids"]),
        "bot_username": cfg["bot_username"],
        "allowed_chat_count": len(cfg["allowed_chat_ids"]),
        "fonte": cfg["fonte"],
        "pareamento_pendente": bool(pair.get("hash")) and
        float(pair.get("expira_em") or 0) > time.time(),
        "guia": {
            "pt": ["Abra o Telegram e fale com @BotFather.",
                   "Envie /newbot e siga as perguntas (nome e @usuario do bot).",
                   "Copie o token que o BotFather mostrar e cole aqui.",
                   "A Myra mostra um código: envie esse código ao seu bot no Telegram para parear só a sua conta."],
            "en": ["Open Telegram and talk to @BotFather.",
                   "Send /newbot and follow the questions (bot name and @username).",
                   "Copy the token BotFather shows and paste it here.",
                   "Myra shows a code: send that code to your bot on Telegram to pair only your account."],
        },
    }


def _novo_codigo() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _guardar_codigo(data: dict) -> str:
    codigo = _novo_codigo()
    data["pair"] = {
        "hash": hashlib.sha256(codigo.encode()).hexdigest(),
        "expira_em": time.time() + PAIR_TTL_SECONDS,
    }
    return codigo


def salvar_token(token: str, testar) -> dict:
    """Valida formato, testa getMe (via `testar(token)->username`) e só
    então guarda localmente. Devolve código de pareamento."""
    token = str(token or "").strip()
    if not _TOKEN_RE.match(token):
        return {"status": "erro", "erro_pt": "Esse token não parece do BotFather. Confira e cole de novo.",
                "erro_en": "That token does not look like a BotFather token. Check and paste again."}
    try:
        username = testar(token)
    except Exception:
        return {"status": "erro",
                "erro_pt": "Não consegui falar com o Telegram com esse token. Confira o token e a internet.",
                "erro_en": "Could not reach Telegram with that token. Check the token and your connection."}
    data = _load()
    # Trocar de bot: allowlist antiga não vale para o bot novo.
    if data.get("token") and data.get("token") != token:
        data["allowed_chat_ids"] = []
    data["token"] = token
    data["bot_username"] = username
    codigo = _guardar_codigo(data)
    _save(data)
    return {"status": "ok", "bot_username": username,
            "codigo_pareamento": codigo,
            "expira_em_segundos": PAIR_TTL_SECONDS}


def novo_codigo_pareamento() -> dict:
    data = _load()
    if not data.get("token"):
        return {"status": "erro", "erro_pt": "Cole primeiro o token do seu bot.",
                "erro_en": "Paste your bot token first."}
    codigo = _guardar_codigo(data)
    _save(data)
    return {"status": "ok", "codigo_pareamento": codigo,
            "expira_em_segundos": PAIR_TTL_SECONDS}


def tentar_parear(chat_id: str, texto: str) -> bool:
    """True só se o texto for o código vigente (uso único)."""
    data = _load()
    pair = data.get("pair") or {}
    if not pair.get("hash") or float(pair.get("expira_em") or 0) < time.time():
        return False
    candidato = str(texto or "").strip()
    candidato = re.sub(r"^/pair\s+", "", candidato, flags=re.I).strip()
    if hashlib.sha256(candidato.encode()).hexdigest() != pair["hash"]:
        return False
    allowed = {str(c) for c in data.get("allowed_chat_ids") or []}
    allowed.add(str(chat_id))
    data["allowed_chat_ids"] = sorted(allowed)
    data.pop("pair", None)
    _save(data)
    return True


def revogar() -> dict:
    try:
        _path().unlink()
    except OSError:
        pass
    return {"status": "ok",
            "result_pt": "Token e pareamento apagados deste computador. Para revogar de vez, fale com @BotFather e use /revoke no seu bot.",
            "result_en": "Token and pairing deleted from this computer. To fully revoke, talk to @BotFather and use /revoke on your bot."}
