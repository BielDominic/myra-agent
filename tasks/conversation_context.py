"""Contexto contínuo local: recente + resumo + memória relevante.

Uma conversa principal por dono atravessa plataforma/widget/voz/Telegram;
conversas explícitas e usuários diferentes nunca se misturam. O resumo é
extrativo e local (sem inventar fatos): guarda trechos dos turnos antigos
quando a conversa passa do limite, mantendo os turnos recentes integrais.
"""
from __future__ import annotations

RECENT_TURNS = 24
COMPACT_AFTER = 48
SUMMARY_MAX_CHARS = 3000
SHARED_SURFACES = {"widget", "voz", "voice", "telegram", "hey_myra", "hey-myra"}


# Orçamento do prompt (latência): o histórico guardado pode ser
# longo, mas o que vai ao modelo em cada turno tem teto em
# caracteres. Antes iam até 24 mensagens × 3900 + resumo 3000 +
# memórias 2000 ≈ 27 mil tokens num num_ctx de 8192 — prefill
# gigante e truncagem silenciosa a cada resposta.
PROMPT_HISTORY_BUDGET_CHARS = 6000
PROMPT_HISTORY_MAX_TURNS = 12
PROMPT_MESSAGE_MAX_CHARS = 1500
PROMPT_SUMMARY_MAX_CHARS = 1200
PROMPT_MEMORIES_MAX_CHARS = 800


def conversation_key(user_id="local-user", chat_id=None, surface="chat",
                     shared=False):
    user = str(user_id or "local-user").strip() or "local-user"
    if shared or (not chat_id and str(surface).lower() in SHARED_SURFACES):
        return f"{user}:principal"
    if chat_id:
        return f"{user}:{chat_id}"
    return None


def _line(turn):
    role = "Usuário" if turn.get("role") == "user" else "MYRA"
    text = " ".join(str(turn.get("content") or "").split())[:240]
    return f"- {role}: {text}" if text else ""


def compact(turns, summary="", keep=RECENT_TURNS, after=COMPACT_AFTER):
    clean = [dict(t) for t in (turns or [])
             if isinstance(t, dict) and t.get("role") in {"user", "assistant"}
             and str(t.get("content") or "").strip()]
    summary = str(summary or "").strip()
    if len(clean) <= after:
        return summary, clean
    old, recent = clean[:-keep], clean[-keep:]
    lines = [ln for ln in (_line(t) for t in old) if ln]
    merged = "\n".join(([summary] if summary else []) + lines)
    # Mantém o fim (mais recente do resumo) sem cortar a meio de linha.
    if len(merged) > SUMMARY_MAX_CHARS:
        merged = merged[-SUMMARY_MAX_CHARS:]
        merged = merged.split("\n", 1)[-1] if "\n" in merged else merged
    return merged, recent


def context_messages(summary="", memories=None, lang="pt-BR"):
    out = []
    if str(summary or "").strip():
        title = ("Summary of earlier conversation (local extract):"
                 if str(lang).lower().startswith("en")
                 else "Resumo da conversa anterior (extrato local):")
        out.append({"role": "system", "content": title + "\n" + str(summary)[:PROMPT_SUMMARY_MAX_CHARS]})
    items = [m for m in (memories or []) if isinstance(m, dict)]
    if items:
        title = ("Relevant saved memories (corrections replace older ones):"
                 if str(lang).lower().startswith("en")
                 else "Memórias salvas relevantes (correções substituem as antigas):")
        body = "; ".join(f"{m.get('title')}: {m.get('content')}" for m in items[:5])
        out.append({"role": "system", "content": title + " " + body[:PROMPT_MEMORIES_MAX_CHARS]})
    return out



def prompt_history(turns, budget_chars=PROMPT_HISTORY_BUDGET_CHARS,
                   max_turns=PROMPT_HISTORY_MAX_TURNS,
                   per_message=PROMPT_MESSAGE_MAX_CHARS):
    """Turnos recentes dentro do orçamento (o mais recente manda).

    A última mensagem (pedido atual) nunca é cortada abaixo de
    ``per_message``; as antigas saem primeiro. Determinístico.
    """
    clean = [{"role": t["role"],
              "content": str(t.get("content") or "")[:per_message]}
             for t in (turns or [])
             if isinstance(t, dict) and t.get("role") in {"user", "assistant"}
             and str(t.get("content") or "").strip()]
    clean = clean[-max_turns:]
    total = sum(len(m["content"]) for m in clean)
    while len(clean) > 1 and total > budget_chars:
        total -= len(clean[0]["content"])
        clean.pop(0)
    return clean
