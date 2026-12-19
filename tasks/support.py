# -*- coding: utf-8 -*-
"""Suporte via GitHub sem custo: diagnóstico consentido e sem segredos.

Gera um relatório de diagnóstico (versão, plataforma, estado de
conectores em termos genéricos) que o utilizador REVÊ antes de enviar.
Nunca inclui tokens, senhas, e-mails, caminhos pessoais ou conteúdo de
memória/conversas. A abertura da issue é feita pelo utilizador (link
pré-preenchido); nada é enviado automaticamente — sem telemetria.
"""
from __future__ import annotations

import platform
import re
import urllib.parse

from tasks.version import VERSION

# Padrões removidos de qualquer texto livre incluído no diagnóstico.
_SECRET_PATTERNS = (
    re.compile(r"(?i)(token|senha|password|secret|api[_-]?key)\s*[:=]\s*\S+"),
    re.compile(r"\b[A-Za-z0-9_\-]{32,}\b"),  # possíveis tokens longos
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),  # e-mails
    re.compile(r"(?:/home/|/Users/|[A-Z]:\\Users\\)[^\s\"']+"),  # caminhos pessoais
)


def redact(text: str) -> str:
    """Remove segredos/dados pessoais prováveis de texto livre."""
    out = str(text or "")
    for pattern in _SECRET_PATTERNS:
        out = pattern.sub("[removido]", out)
    return out


def diagnostic_report(description: str = "", lang: str = "pt-BR") -> dict:
    """Relatório para o utilizador rever. Não envia nada."""
    en = str(lang).lower().startswith("en")
    desc = redact(description).strip()
    lines = [
        "## " + ("Myra diagnostic" if en else "Diagnóstico da Myra"),
        "",
        f"- {'Version' if en else 'Versão'}: {VERSION}",
        f"- {'System' if en else 'Sistema'}: {platform.system()} {platform.release()}",
        f"- Python: {platform.python_version()}",
        "",
        "### " + ("What happened" if en else "O que aconteceu"),
        desc or ("(describe here)" if en else "(descreva aqui)"),
        "",
        "### " + ("Expected" if en else "Esperado"),
        "(...)" ,
        "",
        "> " + (
            "Generated locally by Myra. Review before sending: it contains "
            "no tokens, passwords, emails or conversation content."
            if en else
            "Gerado localmente pela Myra. Reveja antes de enviar: não contém "
            "tokens, senhas, e-mails nem conteúdo de conversas."),
    ]
    return {"status": "ok", "version": VERSION, "markdown": "\n".join(lines),
            "sent": False,
            "note": ("Nothing was sent. Review and open the issue yourself."
                     if en else
                     "Nada foi enviado. Reveja e abra a issue você mesmo.")}


def issue_url(repo: str, title: str, body: str) -> str:
    """Link pré-preenchido para nova issue (o utilizador confirma no GitHub)."""
    repo = str(repo or "").strip().strip("/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError("repo inválido (esperado dono/nome)")
    query = urllib.parse.urlencode(
        {"title": redact(title)[:200], "body": redact(body)[:6000]})
    return f"https://github.com/{repo}/issues/new?{query}"
