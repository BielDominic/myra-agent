# -*- coding: utf-8 -*-
"""Presets/agentes prontos (bloco 0.26.39), reusando o que já existe.

- ``pesquisa-profunda``: perguntas derivadas do tema, fontes reais
  (Wikipedia/notas locais via conectores livres), resposta com
  citações numeradas. Sem fontes, diz que não encontrou — não inventa.
- ``resumo-diario-falado``: resumo real (notificações/rotinas/
  aprovações) + voz local Piper quando instalada; sem Piper, entrega
  o texto e diz como ativar a voz.
- ``monitor-continuo``: cria monitor proativo real (preço/site/
  lembrete) com intervalo mínimo e teto diário já existentes.
- ``codeact``: código Python em sandbox com aprovação explícita —
  subprocesso isolado, pasta temporária, timeout, imports em lista
  permitida (cálculo/dados), sem rede/ficheiros/processos. Não é uma
  sandbox de kernel; os limites são ditos com honestidade.
- ``orquestrador``: plano multiagente real (tasks.multiagent) com
  papéis e dependências; execução pelo executor existente.
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile

PRESETS = [
    {"id": "pesquisa-profunda", "title_pt": "Pesquisa profunda com citações",
     "title_en": "Deep research with citations", "needs_approval": False,
     "input_pt": "tema", "input_en": "topic",
     "description_pt": "Consulta fontes públicas e responde só com o que "
                       "elas dizem, com citações [n] e links.",
     "description_en": "Checks public sources and answers only from "
                       "them, with [n] citations and links."},
    {"id": "resumo-diario-falado", "title_pt": "Resumo diário falado",
     "title_en": "Spoken daily summary", "needs_approval": False,
     "input_pt": "(sem entrada)", "input_en": "(no input)",
     "description_pt": "Notificações, rotinas e aprovações em texto curto; "
                       "com Piper instalado, também em áudio local.",
     "description_en": "Notifications, routines and approvals in short "
                       "text; with Piper installed, also as local audio."},
    {"id": "monitor-continuo", "title_pt": "Monitor contínuo",
     "title_en": "Continuous monitor", "needs_approval": True,
     "input_pt": "tipo (preco/site/lembrete) + alvo + intervalo",
     "input_en": "kind (preco/site/lembrete) + target + interval",
     "description_pt": "Vigia preço/site/lembrete e avisa só quando muda, "
                       "com teto diário de notificações.",
     "description_en": "Watches a price/site/reminder and only notifies "
                       "on change, with a daily notification cap."},
    {"id": "codeact", "title_pt": "CodeAct (código em sandbox)",
     "title_en": "CodeAct (sandboxed code)", "needs_approval": True,
     "input_pt": "código Python de cálculo/dados",
     "input_en": "Python calculation/data code",
     "description_pt": "Executa Python isolado (timeout, sem rede nem "
                       "ficheiros) só após a sua aprovação.",
     "description_en": "Runs isolated Python (timeout, no network or "
                       "files) only after your approval."},
    {"id": "orquestrador", "title_pt": "Orquestrador multiagente",
     "title_en": "Multi-agent orchestrator", "needs_approval": False,
     "input_pt": "objetivo", "input_en": "objective",
     "description_pt": "Divide o objetivo em papéis com dependências e "
                       "executa pelo executor multiagente existente.",
     "description_en": "Splits the objective into roles with dependencies "
                       "and runs it through the existing multi-agent executor."},
]


def list_presets() -> list[dict]:
    return [dict(p) for p in PRESETS]


# ---------------------------------------------------------- pesquisa profunda
def deep_research(topic, searcher=None, lang="pt") -> dict:
    topic = str(topic or "").strip()
    if not topic:
        raise ValueError("tema obrigatório / topic required")
    search = searcher or _default_search
    questions = [topic, f"{topic} história", f"{topic} como funciona"]
    sources, seen = [], set()
    for question in questions:
        for hit in search(question) or []:
            url = str(hit.get("url") or "")
            key = url or str(hit.get("title") or "")
            if key and key not in seen and str(hit.get("text") or "").strip():
                seen.add(key)
                sources.append({"title": str(hit.get("title") or question),
                                "url": url,
                                "text": str(hit["text"]).strip()[:600]})
    if not sources:
        return {"preset": "pesquisa-profunda", "topic": topic, "sources": [],
                "answer_pt": f"Não encontrei fontes públicas sobre "
                             f"“{topic}”. Não vou inventar uma resposta.",
                "answer_en": f"I found no public sources about "
                             f"“{topic}”. I will not invent an answer."}
    lines = [f"Pesquisa: {topic}", ""]
    for index, source in enumerate(sources, start=1):
        lines.append(f"{source['text']} [{index}]")
    lines += ["", "Fontes:"]
    lines += [f"[{i}] {s['title']} — {s['url']}"
              for i, s in enumerate(sources, start=1)]
    return {"preset": "pesquisa-profunda", "topic": topic,
            "questions": questions, "sources": sources,
            "answer": "\n".join(lines)}


def _default_search(query):
    from tasks import connectors_free as connectors
    hits = []
    try:
        result = connectors.wikipedia_summary(query)
        if result.get("resumo"):
            hits.append({"title": result.get("titulo") or query,
                         "url": result.get("url") or "",
                         "text": result["resumo"]})
    except Exception:
        pass  # sem fonte para esta pergunta; nunca inventar
    return hits


# --------------------------------------------------------- resumo diário falado
def spoken_daily_summary(speak=False, synthesizer=None) -> dict:
    from tasks import daily_briefing, voice_local
    text = daily_briefing.build()["texto"]
    result = {"preset": "resumo-diario-falado", "text": text,
              "audio": None, "voice": voice_local.status()["tts"]}
    if speak:
        synth = synthesizer or voice_local.sintetizar
        try:
            result["audio"] = synth(text)
        except Exception as exc:
            result["audio_error_pt"] = (
                f"Sem áudio: {exc} O texto acima está completo.")
            result["audio_error_en"] = (
                f"No audio: {exc} The text above is complete.")
    return result


# ------------------------------------------------------------- monitor contínuo
def continuous_monitor(kind, target, interval_seconds=3600, approved=False) -> dict:
    if not approved:
        return {"preset": "monitor-continuo", "created": False,
                "needs_approval": True,
                "note_pt": "Confirme para a Myra vigiar isto continuamente.",
                "note_en": "Confirm to let Myra watch this continuously."}
    from tasks import proactive
    monitor = proactive.add_monitor(kind, target, interval_seconds)
    return {"preset": "monitor-continuo", "created": True, "monitor": monitor,
            "daily_cap": proactive.DAILY_NOTIFICATION_CAP}


# --------------------------------------------------------------------- CodeAct
_ALLOWED_IMPORTS = {"math", "statistics", "json", "re", "datetime",
                    "collections", "itertools", "fractions", "decimal"}
_BLOCKED_NAMES = {"open", "eval", "exec", "compile", "__import__",
                  "input", "globals", "locals", "vars", "getattr",
                  "setattr", "delattr", "breakpoint"}


def _check_code(code: str) -> None:
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in _ALLOWED_IMPORTS:
                    raise ValueError(
                        f"import não permitido na sandbox: {alias.name} "
                        f"(permitidos: {sorted(_ALLOWED_IMPORTS)})")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in _ALLOWED_IMPORTS:
                raise ValueError(
                    f"import não permitido na sandbox: {node.module}")
        elif isinstance(node, ast.Name) and node.id in _BLOCKED_NAMES:
            raise ValueError(f"nome não permitido na sandbox: {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError("acesso a atributos internos não permitido")


def codeact(code, approved=False, timeout=10) -> dict:
    code = str(code or "")
    if not code.strip():
        raise ValueError("código vazio / empty code")
    _check_code(code)
    if not approved:
        return {"preset": "codeact", "executed": False,
                "needs_approval": True, "code": code,
                "note_pt": "Reveja o código e aprove para executar na "
                           "sandbox (isolado, sem rede/ficheiros, "
                           f"timeout {timeout}s).",
                "note_en": "Review the code and approve to run it in the "
                           "sandbox (isolated, no network/files, "
                           f"{timeout}s timeout)."}
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONHASHSEED": "0"}
    if sys.platform.startswith("win"):
        env["SystemRoot"] = os.environ.get("SystemRoot", r"C:\Windows")
    with tempfile.TemporaryDirectory(prefix="myra-codeact-") as folder:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", code], cwd=folder, env=env,
                capture_output=True, text=True, timeout=max(1, min(timeout, 30)))
            return {"preset": "codeact", "executed": True,
                    "returncode": proc.returncode,
                    "stdout": proc.stdout[:4000], "stderr": proc.stderr[:2000],
                    "limits_pt": "Subprocesso isolado, pasta temporária, "
                                 "imports de cálculo/dados; não é sandbox "
                                 "de kernel.",
                    "limits_en": "Isolated subprocess, temp folder, "
                                 "calculation/data imports; not a kernel sandbox."}
        except subprocess.TimeoutExpired:
            return {"preset": "codeact", "executed": True, "returncode": None,
                    "stdout": "", "stderr": f"timeout ({timeout}s)"}


# ---------------------------------------------------------------- orquestrador
def orchestrator(objective, run=False, executor=None) -> dict:
    from tasks import multiagent
    plan = multiagent.create_plan(objective)
    result = {"preset": "orquestrador", "plan": plan, "ran": False}
    if run:
        result["plan"] = multiagent.run_all(plan["id"], executor=executor)
        result["ran"] = True
    return result


def run_preset(preset_id, payload=None) -> dict:
    payload = payload or {}
    if preset_id == "pesquisa-profunda":
        return deep_research(payload.get("topic") or payload.get("input"))
    if preset_id == "resumo-diario-falado":
        return spoken_daily_summary(speak=bool(payload.get("speak")))
    if preset_id == "monitor-continuo":
        return continuous_monitor(
            payload.get("kind") or "site", payload.get("target") or "",
            int(payload.get("interval_seconds") or 3600),
            approved=bool(payload.get("approved")))
    if preset_id == "codeact":
        return codeact(payload.get("code") or payload.get("input") or "",
                       approved=bool(payload.get("approved")))
    if preset_id == "orquestrador":
        return orchestrator(payload.get("objective") or payload.get("input") or "",
                            run=bool(payload.get("run")))
    raise ValueError(f"preset desconhecido: {preset_id}")
