# -*- coding: utf-8 -*-
"""Confiabilidade: erro em linguagem simples, modo leve, usuário novo.

Sem rede e sem segredos: traduz falhas técnicas para ação clara com
retry quando faz sentido, define o perfil de PC fraco e verifica que
uma instalação limpa não carrega chaves/dados de outra pessoa.
"""
from __future__ import annotations

import re
from pathlib import Path

_SECRET = re.compile(
    r"(api[_-]?key|token|password|senha|secret)\s*[:=]\s*\S+", re.I)
_PERSONAL = re.compile(r"(C:\\\\Users\\\\|/Users/|/home/)[^\\/\s]+", re.I)


def plain_error(error, lang: str = "pt-BR") -> dict:
    """Erro técnico -> mensagem simples + ação + retry seguro."""
    text = _SECRET.sub(r"\1=[oculto]", str(error or ""))
    en = str(lang).lower().startswith("en")
    low = text.lower()
    if any(k in low for k in ("connection", "timeout", "offline",
                              "unreachable", "refused", "rede")):
        msg = ("The local service did not answer. Check it is running "
               "and try again." if en else
               "O serviço local não respondeu. Confira se ele está "
               "aberto e tente de novo.")
        return {"message": msg, "action": "retry", "retryable": True,
                "detail": text[:300]}
    if any(k in low for k in ("401", "403", "unauthorized", "permiss")):
        msg = ("Permission is missing. Connect your own account or "
               "grant permission, then retry." if en else
               "Falta permissão. Conecte a sua própria conta ou "
               "autorize o acesso e tente de novo.")
        return {"message": msg, "action": "connect_or_grant",
                "retryable": True, "detail": text[:300]}
    if any(k in low for k in ("not found", "no such file", "404")):
        msg = ("I could not find that item. Check the name/path and "
               "try again." if en else
               "Não encontrei esse item. Confira o nome/caminho e "
               "tente de novo.")
        return {"message": msg, "action": "check_and_retry",
                "retryable": True, "detail": text[:300]}
    msg = ("Something went wrong. Nothing was sent anywhere; you can "
           "retry or generate a secret-free diagnostic." if en else
           "Algo deu errado. Nada foi enviado para fora; você pode "
           "tentar de novo ou gerar um diagnóstico sem segredos.")
    return {"message": msg, "action": "retry_or_diagnostic",
            "retryable": True, "detail": text[:300]}


def light_mode_profile(enabled: bool) -> dict:
    """PC fraco: menos animação/polling e modelo leve sugerido."""
    if not enabled:
        return {"enabled": False, "animations": True,
                "poll_interval_s": 2, "suggested_model": None}
    return {"enabled": True, "animations": False,
            "poll_interval_s": 8, "suggested_model": "qwen2.5:1.5b",
            "note": "Modo leve: sem animações, verificações mais "
                    "espaçadas e modelo pequeno sugerido."}


def new_user_check(root: Path) -> dict:
    """Instalação limpa: sem segredos nem caminhos pessoais no repo."""
    root = Path(root)
    problems = []
    for name in (".env",):
        if (root / name).exists():
            problems.append(f"{name} presente na instalação")
    example = root / ".env.example"
    if example.exists():
        for line in example.read_text(encoding="utf-8",
                                      errors="ignore").splitlines():
            if "=" in line and line.split("=", 1)[1].strip():
                problems.append(".env.example com valor preenchido")
                break
    return {"ok": not problems, "problems": problems,
            "personal_paths_in_docs": bool(_PERSONAL.search(
                (root / "README.md").read_text(
                    encoding="utf-8", errors="ignore")
                if (root / "README.md").exists() else ""))}
