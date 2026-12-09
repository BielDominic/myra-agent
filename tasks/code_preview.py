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


def painel(task: dict, raiz=None) -> dict:
    """Estado do painel ao vivo para a conversa/widget."""
    preview = encontrar_preview(raiz) if raiz else None
    return {
        "task_id": task.get("task_id"),
        "objetivo": task.get("objetivo"),
        "fase": task.get("fase"),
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
