# -*- coding: utf-8 -*-
"""Multiagentes locais coordenados (determinístico, sem LLM).

Papéis especializados (pesquisa, código, desktop, revisão) executam
subtarefas com dependências e timeline única. O executor é injetável:
sem executor registado, nada é fingido — a subtarefa fica
``aguardando_executor``. Para execução real com as ferramentas do
planner (escopos por papel + caixa de aprovações), ver
``tasks/multiagent_executor.py`` e ``run_next_real``/``run_all`` abaixo.

Estados de subtarefa: ``pendente``, ``executando``, ``concluida``,
``falhou``, ``aguardando_executor`` (sem executor/modelo/ferramenta),
``aguardando_aprovacao`` (ação sensível à espera na caixa de
aprovações) e ``sem_permissao`` (fora do escopo do papel ou aprovação
rejeitada). Nenhum destes estados é sucesso fingido.

Persistência: opt-in, para não mudar o comportamento atual. Ativa com
``configure_persistence()`` (ficheiro em ``data_dir()``) ou com a
variável de ambiente ``MYRA_MULTIAGENT_PATH``. Sem isso, os planos
vivem só em memória, como antes.
"""
from __future__ import annotations

import copy
import json
import os
import threading
import time
import uuid
from pathlib import Path

ROLES = ("pesquisa", "codigo", "desktop", "revisao")
MAX_SUBTASKS = 50

# Estados em que uma subtarefa pode ser (re)tentada por run_next.
_RUNNABLE = ("pendente", "aguardando_executor", "aguardando_aprovacao")

_lock = threading.RLock()
_plans: dict[str, dict] = {}
_persist_path: Path | None = None
_persist_checked_env = False


class WaitingExecutor(Exception):
    """Sem executor/modelo/ferramenta disponível: aguardar, não fingir."""

    def __init__(self, reason, steps=None):
        super().__init__(str(reason))
        self.reason = str(reason)
        self.steps = steps


class WaitingApproval(Exception):
    """Ação sensível/destrutiva à espera de aprovação humana.

    ``pending_action`` = {"tool", "args", "approval_id", "args_hash"}
    é guardado na subtarefa para retomar exatamente a ação aprovada.
    """

    def __init__(self, reason, approval_id=None, pending_action=None,
                 steps=None):
        super().__init__(str(reason))
        self.reason = str(reason)
        self.approval_id = approval_id
        self.pending_action = pending_action
        self.steps = steps


class PermissionDenied(Exception):
    """Fora do escopo do papel ou aprovação rejeitada."""

    def __init__(self, reason, steps=None):
        super().__init__(str(reason))
        self.reason = str(reason)
        self.steps = steps


# ------------------------------------------------------------ persistência
def _default_persist_path() -> Path:
    from tasks.user_data import data_dir
    return data_dir() / "multiagent_plans.json"


def configure_persistence(path=None) -> str:
    """Ativa persistência em JSON e carrega planos guardados.

    ``path=None`` usa ``data_dir()/multiagent_plans.json``. Subtarefas
    que estavam ``executando`` ao fechar voltam como
    ``aguardando_executor`` (interrompidas, não concluídas).
    """
    global _persist_path, _persist_checked_env
    target = Path(path).expanduser() if path else _default_persist_path()
    with _lock:
        _persist_path = target
        _persist_checked_env = True
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        if isinstance(raw, dict):
            for plan_id, plan in raw.items():
                if not isinstance(plan, dict) or plan_id in _plans:
                    continue
                for sub in plan.get("subtasks", []):
                    if isinstance(sub, dict) and sub.get("state") == "executando":
                        sub["state"] = "aguardando_executor"
                        sub["waiting_reason"] = "interrompida por reinício"
                _plans[plan_id] = plan
    return str(target)


def disable_persistence() -> None:
    """Volta a só-memória (testes/isolamento). Não apaga o ficheiro."""
    global _persist_path, _persist_checked_env
    with _lock:
        _persist_path = None
        _persist_checked_env = True


def _ensure_persistence_from_env():
    global _persist_checked_env
    if _persist_checked_env:
        return
    configured = os.environ.get("MYRA_MULTIAGENT_PATH", "").strip()
    if configured:
        configure_persistence(configured)
    else:
        _persist_checked_env = True


def _save():
    """Grava planos se a persistência estiver ativa; nunca derruba o fluxo."""
    if _persist_path is None:
        return
    try:
        _persist_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = _persist_path.with_suffix(_persist_path.suffix + ".tmp")
        tmp.write_text(json.dumps(_plans, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(_persist_path)
    except (OSError, TypeError, ValueError):
        pass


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
    """Cria plano. Cada subtarefa aceita opcionalmente ``tool``/``args``:
    ação determinística executada pelo executor real sem modelo. Sem
    ``tool``, o executor real pede o próximo passo ao planner (modelo
    local); sem modelo, fica ``aguardando_executor``."""
    _ensure_persistence_from_env()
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
        tool = step.get("tool")
        tool = str(tool).strip() if tool else None
        args = step.get("args") or {}
        if not isinstance(args, dict):
            raise ValueError("args da subtarefa deve ser um objeto/dict")
        items.append({"index": i, "role": role,
                      "title": str(step.get("title", "")).strip() or f"Passo {i + 1}",
                      "depends_on": deps, "state": "pendente",
                      "tool": tool, "args": dict(args),
                      "steps": [], "pending_action": None,
                      "approval_id": None, "waiting_reason": None,
                      "result": None, "error": None})
    plan = {"id": plan_id, "objective": str(objective).strip(),
            "state": "ativo", "subtasks": items, "timeline": [],
            "created_at": time.time()}
    with _lock:
        _plans[plan_id] = plan
        _event(plan, "plano_criado", f"{len(items)} subtarefas")
        _save()
    return _public(plan)


def _public(plan):
    return copy.deepcopy(plan)


def get_plan(plan_id: str) -> dict | None:
    _ensure_persistence_from_env()
    with _lock:
        plan = _plans.get(str(plan_id))
        return _public(plan) if plan else None


def list_plans() -> list[dict]:
    _ensure_persistence_from_env()
    with _lock:
        return [_public(p) for p in _plans.values()]


def _ready(plan, item):
    return all(plan["subtasks"][d]["state"] == "concluida"
               for d in item["depends_on"])


def _executor_context(plan, item):
    """Cópia da subtarefa + contexto para o executor (não muta o plano)."""
    ctx = copy.deepcopy(item)
    ctx["_plan_id"] = plan["id"]
    ctx["_objective"] = plan["objective"]
    ctx["_dependencies"] = [
        {"index": d, "role": plan["subtasks"][d]["role"],
         "title": plan["subtasks"][d]["title"],
         "result": plan["subtasks"][d].get("result")}
        for d in item["depends_on"]]
    return ctx


def run_next(plan_id: str, executor=None) -> dict:
    """Executa a próxima subtarefa pronta (sequencial e seguro).

    ``executor=None`` mantém o comportamento histórico: nada é fingido,
    a subtarefa fica ``aguardando_executor``. Para execução real usar
    ``run_next_real`` ou passar ``multiagent_executor.default_executor()``.
    O executor pode devolver str ou ``{"result": str, "steps": [...]}``
    e pode levantar ``WaitingExecutor``/``WaitingApproval``/
    ``PermissionDenied`` para estados honestos de espera/permissão.
    """
    _ensure_persistence_from_env()
    with _lock:
        plan = _plans.get(str(plan_id))
        if not plan:
            raise ValueError("plano não encontrado")
        if plan["state"] != "ativo":
            return {"status": plan["state"], "plan": _public(plan)}
        item = next((s for s in plan["subtasks"]
                     if s["state"] in _RUNNABLE and _ready(plan, s)), None)
        if item is None:
            done = all(s["state"] == "concluida" for s in plan["subtasks"])
            plan["state"] = "concluido" if done else "bloqueado"
            _event(plan, plan["state"])
            _save()
            return {"status": plan["state"], "plan": _public(plan)}
        if executor is None:
            item["state"] = "aguardando_executor"
            item["waiting_reason"] = "nenhum executor registado"
            _event(plan, "aguardando_executor", item["title"])
            _save()
            return {"status": "aguardando_executor",
                    "subtask": copy.deepcopy(item), "plan": _public(plan)}
        item["state"] = "executando"
        item["waiting_reason"] = None
        _event(plan, "inicio", f"[{item['role']}] {item['title']}")
        _save()
        ctx = _executor_context(plan, item)
    try:
        result = executor(ctx)
    except (WaitingExecutor, WaitingApproval, PermissionDenied) as exc:
        state = {WaitingExecutor: "aguardando_executor",
                 WaitingApproval: "aguardando_aprovacao",
                 PermissionDenied: "sem_permissao"}[type(exc)]
        with _lock:
            item["state"] = state
            item["waiting_reason"] = exc.reason[:500]
            if getattr(exc, "steps", None) is not None:
                item["steps"] = exc.steps
            if isinstance(exc, WaitingApproval):
                item["pending_action"] = exc.pending_action
                item["approval_id"] = exc.approval_id
            _event(plan, state, f"{item['title']}: {exc.reason}"[:500])
            _save()
            return {"status": state, "subtask": copy.deepcopy(item),
                    "plan": _public(plan)}
    except Exception as exc:  # erro real fica registado, não é sucesso
        with _lock:
            item["state"] = "falhou"
            item["error"] = str(exc)[:500]
            if getattr(exc, "steps", None) is not None:
                item["steps"] = exc.steps
            item["pending_action"] = None
            item["approval_id"] = None
            _event(plan, "falha", item["error"])
            _save()
            return {"status": "falhou", "subtask": copy.deepcopy(item),
                    "plan": _public(plan)}
    with _lock:
        if isinstance(result, dict):
            if result.get("steps") is not None:
                item["steps"] = result["steps"]
            result = result.get("result")
        item["state"] = "concluida"
        item["result"] = str(result)[:2000] if result is not None else ""
        item["error"] = None
        item["pending_action"] = None
        item["approval_id"] = None
        _event(plan, "concluida", item["title"])
        if all(s["state"] == "concluida" for s in plan["subtasks"]):
            plan["state"] = "concluido"
            _event(plan, "concluido")
        _save()
        return {"status": plan["state"], "subtask": copy.deepcopy(item),
                "plan": _public(plan)}


def run_next_real(plan_id: str, executor=None) -> dict:
    """Como ``run_next``, mas o padrão é o executor real do planner.

    Sem ferramentas registadas/modelo/aprovação, o resultado é um
    estado ``aguardando_*`` honesto — nunca sucesso fingido.
    """
    if executor is None:
        from tasks.multiagent_executor import default_executor
        executor = default_executor()
    return run_next(plan_id, executor=executor)


def run_all(plan_id: str, executor=None, max_rounds: int | None = None) -> dict:
    """Avança subtarefas prontas até concluir/bloquear/aguardar/falhar.

    Para na primeira espera (executor/aprovação), falha ou falta de
    permissão: retomar é chamar de novo (ex.: após aprovar na caixa).
    """
    rounds = max_rounds if max_rounds is not None else MAX_SUBTASKS + 1
    out = None
    for _ in range(max(1, rounds)):
        out = run_next_real(plan_id, executor=executor)
        if out["status"] not in ("ativo",):
            return out
    return out


def control(plan_id: str, action: str) -> dict:
    _ensure_persistence_from_env()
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
                if s["state"] in ("falhou", "sem_permissao"):
                    # Retoma explícita do utilizador: falha/permissão
                    # volta a pendente (aprovação será pedida de novo).
                    s["state"] = "pendente"
                    s["error"] = None
                    s["waiting_reason"] = None
                    s["pending_action"] = None
                    s["approval_id"] = None
        elif action == "cancelar" and plan["state"] not in ("concluido", "cancelado"):
            plan["state"] = "cancelado"
        else:
            raise ValueError(f"ação inválida para o estado {plan['state']}: {action}")
        _event(plan, action)
        _save()
        return _public(plan)
