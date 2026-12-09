# -*- coding: utf-8 -*-
"""Multiagentes locais coordenados (determinístico, sem LLM).

Papéis especializados (pesquisa, código, desktop, revisão) executam
subtarefas com dependências e timeline única. O executor é injetável:
sem executor registado, nada é fingido — a subtarefa fica
``aguardando_executor``. Escopos/aprovações continuam os do planner:
ações sensíveis devem passar pela caixa de aprovações existente.
"""
from __future__ import annotations

import threading
import time
import uuid

ROLES = ("pesquisa", "codigo", "desktop", "revisao")
MAX_SUBTASKS = 50

_lock = threading.RLock()
_plans: dict[str, dict] = {}


def _event(plan, kind, detail=""):
    plan["timeline"].append(
        {"at": time.time(), "kind": kind, "detail": str(detail)[:500]})


def decompose(objective: str) -> list[dict]:
    """Decompõe por regras simples e documentadas (não é IA)."""
    text = str(objective or "").strip()
    if not text:
        raise ValueError("objetivo obrigatório")
    steps = [{"role": "pesquisa", "title": f"Pesquisar contexto: {text}",
              "depends_on": []}]
    low = text.lower()
    if any(w in low for w in ("código", "codigo", "programa", "site", "loja",
                              "app", "script", "função", "funcao")):
        steps.append({"role": "codigo", "title": f"Implementar: {text}",
                      "depends_on": [0]})
    if any(w in low for w in ("tela", "computador", "pc", "clicar", "janela")):
        steps.append({"role": "desktop", "title": f"Executar no PC: {text}",
                      "depends_on": [0]})
    steps.append({"role": "revisao", "title": f"Rever resultado: {text}",
                  "depends_on": list(range(len(steps)))})
    return steps


def create_plan(objective: str, subtasks: list[dict] | None = None) -> dict:
    steps = subtasks if subtasks is not None else decompose(objective)
    if not steps or len(steps) > MAX_SUBTASKS:
        raise ValueError(f"subtarefas: 1 a {MAX_SUBTASKS}")
    plan_id = uuid.uuid4().hex[:12]
    items = []
    for i, step in enumerate(steps):
        role = str(step.get("role", "")).strip().lower()
        if role not in ROLES:
            raise ValueError(f"papel inválido: {role} (válidos: {', '.join(ROLES)})")
        deps = [int(d) for d in step.get("depends_on", [])]
        if any(d < 0 or d >= i for d in deps):
            raise ValueError("dependência deve apontar para subtarefa anterior")
        items.append({"index": i, "role": role,
                      "title": str(step.get("title", "")).strip() or f"Passo {i + 1}",
                      "depends_on": deps, "state": "pendente",
                      "result": None, "error": None})
    plan = {"id": plan_id, "objective": str(objective).strip(),
            "state": "ativo", "subtasks": items, "timeline": [],
            "created_at": time.time()}
    with _lock:
        _plans[plan_id] = plan
    _event(plan, "plano_criado", f"{len(items)} subtarefas")
    return _public(plan)


def _public(plan):
    return {**plan, "subtasks": [dict(s) for s in plan["subtasks"]],
            "timeline": list(plan["timeline"])}


def get_plan(plan_id: str) -> dict | None:
    with _lock:
        plan = _plans.get(str(plan_id))
        return _public(plan) if plan else None


def list_plans() -> list[dict]:
    with _lock:
        return [_public(p) for p in _plans.values()]


def _ready(plan, item):
    return all(plan["subtasks"][d]["state"] == "concluida"
               for d in item["depends_on"])


def run_next(plan_id: str, executor=None) -> dict:
    """Executa a próxima subtarefa pronta (sequencial e seguro)."""
    with _lock:
        plan = _plans.get(str(plan_id))
        if not plan:
            raise ValueError("plano não encontrado")
        if plan["state"] != "ativo":
            return {"status": plan["state"], "plan": _public(plan)}
        item = next((s for s in plan["subtasks"]
                     if s["state"] in ("pendente", "aguardando_executor")
                     and _ready(plan, s)), None)
        if item is None:
            done = all(s["state"] == "concluida" for s in plan["subtasks"])
            plan["state"] = "concluido" if done else "bloqueado"
            _event(plan, plan["state"])
            return {"status": plan["state"], "plan": _public(plan)}
        if executor is None:
            item["state"] = "aguardando_executor"
            _event(plan, "aguardando_executor", item["title"])
            return {"status": "aguardando_executor",
                    "subtask": dict(item), "plan": _public(plan)}
        item["state"] = "executando"
        _event(plan, "inicio", f"[{item['role']}] {item['title']}")
    try:
        result = executor(dict(item))
    except Exception as exc:  # erro real fica registado, não é sucesso
        with _lock:
            item["state"] = "falhou"
            item["error"] = str(exc)[:500]
            _event(plan, "falha", item["error"])
            return {"status": "falhou", "subtask": dict(item),
                    "plan": _public(plan)}
    with _lock:
        item["state"] = "concluida"
        item["result"] = str(result)[:2000] if result is not None else ""
        _event(plan, "concluida", item["title"])
        if all(s["state"] == "concluida" for s in plan["subtasks"]):
            plan["state"] = "concluido"
            _event(plan, "concluido")
        return {"status": plan["state"], "subtask": dict(item),
                "plan": _public(plan)}


def control(plan_id: str, action: str) -> dict:
    with _lock:
        plan = _plans.get(str(plan_id))
        if not plan:
            raise ValueError("plano não encontrado")
        action = str(action).strip().lower()
        if action == "pausar" and plan["state"] == "ativo":
            plan["state"] = "pausado"
        elif action == "continuar" and plan["state"] in ("pausado", "bloqueado"):
            plan["state"] = "ativo"
            for s in plan["subtasks"]:
                if s["state"] == "falhou":
                    s["state"] = "pendente"
                    s["error"] = None
        elif action == "cancelar" and plan["state"] not in ("concluido", "cancelado"):
            plan["state"] = "cancelado"
        else:
            raise ValueError(f"ação inválida para o estado {plan['state']}: {action}")
        _event(plan, action)
        return _public(plan)
