# -*- coding: utf-8 -*-
"""Código/preview ao vivo na conversa (estilo Codex/Manus).

O usuário pediu: pedir código na conversa e ver a Myra codando em tempo
real ali mesmo, preview interativo direto na conversa (sem ir a outra
aba), com opção de abrir editor expandido para personalizar.

Este módulo monta, a partir do estado real da tarefa (hub de
execução), o painel ao vivo: passos, arquivos/diffs registados no
histórico, terminal/testes resumidos e o preview HTML interativo do
projeto quando existe um index.html no workspace da tarefa. Nada é
animação falsa: sem passos/preview reais, o painel diz isso.
"""
from __future__ import annotations

import html
import re
import unicodedata
from pathlib import Path

MAX_PREVIEW_BYTES = 512_000


def _passos(task: dict) -> list[dict]:
    passos = []
    for item in task.get("historico") or []:
        if not isinstance(item, dict):
            continue
        passos.append({
            "passo": item.get("passo"),
            "ferramenta": item.get("ferramenta"),
            "ok": item.get("ok"),
            "resumo": str(item.get("resultado") or item.get("erro")
                          or item.get("motivo") or "")[:300],
        })
    return passos


def encontrar_preview(raiz) -> Path | None:
    """index.html mais recente sob a raiz (projeto gerado), ou None."""
    raiz = Path(raiz)
    if not raiz.is_dir():
        return None
    candidatos = [p for p in raiz.rglob("index.html")
                  if ".git" not in p.parts and p.stat().st_size <= MAX_PREVIEW_BYTES]
    if not candidatos:
        return None
    return max(candidatos, key=lambda p: p.stat().st_mtime)


# "Codigo ao vivo" SO aparece enquanto ela esta a programar de facto
# (regra reforcada do utilizador, 2026-12-13): fase "executando" E passos
# reais de codigo ja registados (conteudo ao vivo). Nunca antes de
# comecar, em planeamento, so a pensar, pausada, aguardando, depois de
# terminar ou apos erro/timeout -- e nunca uma barra vazia: um pedido
# de codigo ainda nao iniciado (so o objetivo) nao mostra painel.
# Passos/preview antigos persistem apos terminar e nao podem manter o
# painel visivel.
FASES_ATIVAS = frozenset({
    "recebida", "planejando", "executando",
    "aguardando_aprovacao", "aguardando_resposta", "pausada",
})
FASES_TERMINAIS = frozenset({"concluida", "falhou", "cancelada"})
_FERRAMENTAS_CODIGO = frozenset({
    "write_file", "read_file", "edit_file", "create_dir", "list_dir",
    "move_file", "delete_file", "search_in_files",
    "run_python", "code_run", "code_run_file", "code_test",
    "code_lint", "code_metrics", "code_diff", "code_analyze",
    "code_explain", "code_review", "code_refactor", "code_generate",
    "code_document", "code_readme", "code_convert", "code_optimize",
    "code_dependencies", "code_regex", "code_sql", "code_snippet",
    "code_scaffold", "code_benchmark", "rea_analyze_javascript",
})
_OBJETIVO_CODIGO = re.compile(
    r"\b(codigo|programa(r|cao)?|desenvolv(er|imento)|implementa(r|cao)|"
    r"refatora(r|cao)|script|site|website|aplicativo|app|software|"
    r"pagina web|landing page|frontend|backend|api|bug|debug|"
    r"html|css|javascript|typescript|python|java|rust|sql|"
    r"code studio|repositorio|github)\b"
    r"|\b[\w.-]+\.(py|js|ts|tsx|jsx|html|css|rs|java|c|cpp|go|rb|php)\b")


def _sem_acentos(texto) -> str:
    valor = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in valor if not unicodedata.combining(c))


def _evidencia_codigo(task: dict) -> bool:
    """Passo real de codigo ja registado no historico da tarefa.

    O objetivo sozinho NAO e evidencia (pedido de codigo ainda nao
    iniciado / planeamento nao e programar), tal como preview
    existente nao e: pode ser de uma tarefa antiga. Sem passos de
    codigo nao ha conteudo ao vivo para mostrar -- nunca barra vazia.
    """
    for item in task.get("historico") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("ferramenta") or "") in _FERRAMENTAS_CODIGO:
            return True
        for chave in ("papel", "role", "agente"):
            if _sem_acentos(item.get(chave)) in ("codigo", "code"):
                return True
    return False


def programando(task: dict) -> bool:
    """True so a executar codigo de facto, com passos ao vivo.

    Recebida/planejando/aguardando/pausada e fases terminais
    (concluida/falhou/cancelada) sao sempre False.
    """
    if not task:
        return False
    fase = str(task.get("fase") or "").strip().lower()
    if fase != "executando":
        return False
    return _evidencia_codigo(task)


def painel(task: dict, raiz=None) -> dict:
    """Estado do painel ao vivo para a conversa/widget.

    ``programando``/``visivel`` dizem ao frontend se o painel "Codigo
    ao vivo" deve aparecer agora; passos/preview continuam no payload
    para o resultado/Code Studio mesmo depois de terminar.
    """
    task = task or {}
    preview = encontrar_preview(raiz) if raiz else None
    a_programar = programando(task)
    return {
        "task_id": task.get("task_id"),
        "objetivo": task.get("objetivo"),
        "fase": task.get("fase"),
        "programando": a_programar,
        "visivel": a_programar,
        "progresso": task.get("progresso"),
        "passos": _passos(task),
        "orientacoes": task.get("orientacoes") or [],
        "interrupcoes": task.get("interrupcoes") or [],
        "controles": task.get("controles") or [],
        "preview": ({"arquivo": str(preview),
                     "interativo": True} if preview else None),
        "preview_motivo": (None if preview else
                           "Ainda não há index.html do projeto para mostrar; "
                           "o preview aparece aqui assim que existir."),
        "editor_expandido": True,
    }


def preview_html(raiz) -> str | None:
    """HTML do preview para iframe sandbox na conversa (ou None)."""
    caminho = encontrar_preview(raiz)
    if caminho is None:
        return None
    try:
        return caminho.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def painel_html(task: dict, raiz=None) -> str:
    """Fragmento HTML do painel (conversa/widget), claro/escuro via CSS vars."""
    dados = painel(task, raiz)
    itens = "".join(
        f"<li>{'✓' if p['ok'] else '•'} "
        f"{html.escape(str(p['ferramenta'] or 'passo'))} — "
        f"{html.escape(p['resumo'])}</li>"
        for p in dados["passos"]) or "<li>Ainda sem passos registados.</li>"
    preview = (
        '<iframe class="myra-code-preview" sandbox="allow-scripts" '
        'title="Preview do projeto"></iframe>'
        if dados["preview"] else
        f"<p>{html.escape(dados['preview_motivo'])}</p>")
    return (
        '<section class="myra-code-live" aria-live="polite">'
        f"<h3>{html.escape(str(dados['objetivo'] or 'Código'))}</h3>"
        f"<p>Fase: {html.escape(str(dados['fase'] or '—'))}</p>"
        f"<ol>{itens}</ol>{preview}"
        '<button type="button" data-acao="editor-expandido">'
        "Personalizar / editar</button></section>")
