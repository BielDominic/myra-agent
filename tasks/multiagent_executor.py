# -*- coding: utf-8 -*-
"""Executor real por papel para os multiagentes (tasks/multiagent.py).

Liga cada papel (pesquisa/codigo/desktop/revisao) às ferramentas já
registadas no planner (``tasks.simple_task.FERRAMENTAS_DISPONIVEIS``,
populado pelo agent.py a partir de structured_tools, system_tools,
rea_tools e browser_bridge), com:

- **Escopo por papel** (allowlist, default-deny): ferramenta fora do
  escopo do papel — ou desconhecida — nunca executa, mesmo registada.
- **Aprovação humana** para ferramentas sensíveis/destrutivas, via
  caixa de aprovações existente (``tasks.new_features``). A aprovação
  fica vinculada a ferramenta+args exatos (hash); ao retomar, executa
  exatamente a ação aprovada, sem voltar a perguntar ao modelo.
- **Estados honestos**: sem ferramenta registada, sem modelo para
  decidir o passo, ou com aprovação pendente, levanta
  ``WaitingExecutor``/``WaitingApproval`` — nada é fingido.

Uma subtarefa com ``tool``/``args`` explícitos executa essa ação
(determinístico, sem modelo). Sem ``tool``, pede passos ao planner
(``simple_task._decidir_proximo_passo``, modelo local) até
``max_steps``, executando cada passo dentro do escopo/aprovação;
"finalizar" sem nenhuma ferramenta executada não conta como sucesso.

Injetável para testes: ``registry`` (dict nome->fn), ``decider``
(callable(objetivo, historico)->dict no formato do planner),
``approval_request``/``approval_status`` e ``scopes``/``sensitive``.
O padrão (``default_executor()`` / ``RoleExecutor()``) usa o registo
real do planner e a caixa de aprovações real.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import time

from tasks.multiagent import PermissionDenied, WaitingApproval, WaitingExecutor

__all__ = [
    "ROLE_SCOPES", "SENSITIVE_TOOLS", "DESTRUCTIVE_TOOLS",
    "RoleExecutor", "default_executor", "tool_allowed", "needs_approval",
    "WaitingExecutor", "WaitingApproval", "PermissionDenied",
]

# ------------------------------------------------------------------ escopos
# Allowlist por papel. Ferramentas de email/telegram/undo/rotinas não
# estão em nenhum papel por omissão (sensíveis/externas): só entram
# por override explícito de ``scopes`` no construtor.
_PESQUISA = {
    "web_search", "web_search_structured", "search_google_structured",
    "youtube_search", "youtube_channel_latest", "youtube_transcript",
    "youtube_list", "youtube_read", "youtube_summarize", "youtube_ask",
    "browser_read_page", "browser_read_active_tab", "browser_get_tabs",
    "browser_search_google", "get_current_url", "read_page_structured",
    "knowledge_search", "memory_search", "read_file", "list_dir",
    "search_in_files", "glob_files", "todo_write", "read_notes",
    "get_current_time", "get_weather",
}
_CODIGO = {
    "read_file", "list_dir", "search_in_files", "write_file",
    "edit_file", "glob_files", "todo_write",
    "create_dir", "move_file", "delete_file",
    "code_analyze", "code_explain", "code_review", "code_refactor",
    "code_generate", "code_test", "code_lint", "code_diff",
    "code_document", "code_readme", "code_convert", "code_optimize",
    "code_metrics", "code_dependencies", "code_regex", "code_sql",
    "code_snippet", "code_scaffold", "code_benchmark",
    "code_run", "run_python", "code_run_file",
    "rea_status", "rea_analyze_javascript",
    "knowledge_search", "memory_search", "get_current_time",
}
_DESKTOP = {
    "pc_get_windows", "pc_get_active_window", "browser_get_tabs",
    "browser_read_active_tab", "browser_read_page", "browser_wait",
    "browser_search_google", "get_current_url", "read_page_structured",
    "pc_screenshot", "see", "screen_context", "vision_locate",
    "pc_get_chats", "pc_move_mouse", "pc_click", "pc_double_click",
    "pc_right_click", "pc_type_text", "pc_press_key", "pc_hotkey",
    "pc_scroll", "pc_focus_window", "pc_rename_chat",
    "pc_remove_chat", "pc_remove_chats_by_search", "pc_remove_all_chats",
    "click_by_description", "vision_click", "vision_type",
    "browser_navigate_active_tab", "browser_new_tab", "browser_close_tab",
    "browser_type_text", "browser_click_text", "browser_scroll",
    "browser_search_google_visivel",
}
_REVISAO = {
    "read_file", "list_dir", "search_in_files", "glob_files",
    "code_review", "code_analyze", "code_lint", "code_metrics",
    "code_dependencies", "code_diff", "rea_status",
    "approvals_list", "notifications_list", "daily_summary",
    "routines_list", "telegram_status",
    "memory_search", "knowledge_search", "read_notes",
    "get_current_time", "youtube_list", "youtube_read",
}

ROLE_SCOPES = {
    "pesquisa": frozenset(_PESQUISA),
    "codigo": frozenset(_CODIGO),
    "desktop": frozenset(_DESKTOP),
    "revisao": frozenset(_REVISAO),
}

# Sensível/destrutivo => aprovação humana antes de executar, mesmo
# dentro do escopo. Inclui execução de código, escrita destrutiva,
# controlo do PC/navegador, leitura de tela/chats e ações externas.
DESTRUCTIVE_TOOLS = frozenset({
    "delete_file", "move_file", "email_delete", "email_delete_by_search",
    "pc_remove_chat", "pc_remove_chats_by_search", "pc_remove_all_chats",
    "browser_close_tab", "undo_last",
})
SENSITIVE_TOOLS = DESTRUCTIVE_TOOLS | frozenset({
    "code_run", "run_python", "code_run_file", "code_test",
    "code_benchmark", "code_scaffold", "rea_analyze_javascript",
    "email_send", "email_reply", "email_move",
    "telegram_start", "telegram_stop",
    "pc_screenshot", "see", "screen_context", "vision_locate",
    "pc_get_chats", "pc_move_mouse", "pc_click", "pc_double_click",
    "pc_right_click", "pc_type_text", "pc_press_key", "pc_hotkey",
    "pc_scroll", "pc_focus_window", "pc_rename_chat",
    "click_by_description", "vision_click", "vision_type",
    "browser_navigate_active_tab", "browser_new_tab",
    "browser_type_text", "browser_click_text", "browser_scroll",
    "browser_search_google_visivel",
})

_STATUS_FALHA = {"erro", "bloqueado", "aviso"}


def tool_allowed(role: str, tool: str, scopes=None) -> bool:
    scopes = ROLE_SCOPES if scopes is None else scopes
    return str(tool) in scopes.get(str(role), frozenset())


def needs_approval(tool: str, sensitive=None) -> bool:
    sensitive = SENSITIVE_TOOLS if sensitive is None else sensitive
    return str(tool) in sensitive


def _args_hash(tool: str, args: dict) -> str:
    raw = json.dumps({"tool": tool, "args": args}, ensure_ascii=False,
                     sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _result_text(result) -> str:
    if isinstance(result, dict):
        value = result.get("result")
        if value is not None:
            return str(value)
        return json.dumps(result, ensure_ascii=False, default=str)
    return "" if result is None else str(result)


def _failure_of(result) -> str | None:
    """Mesma semântica do planner: status não-ok não é sucesso."""
    if not isinstance(result, dict):
        return None
    status = str(result.get("status") or "").lower()
    if status in _STATUS_FALHA:
        return str(result.get("result") or result.get("erro")
                   or "erro desconhecido")
    if result.get("encontrado") is False:
        return str(result.get("result") or "elemento não encontrado")
    return None


def _sanitize_args(fn, args: dict) -> dict:
    """Remove kwargs que a ferramenta não aceita (como o planner faz)."""
    if not isinstance(args, dict):
        return {}
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return dict(args)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return dict(args)
    return {k: v for k, v in args.items() if k in params}


# ------------------------------------------------- aprovações (padrão real)
def _default_approval_request(title: str, payload: dict):
    from tasks import new_features
    row = new_features.request_approval(title, payload)
    return row["id"]


def _default_approval_status(approval_id):
    """'pendente'|'aprovado'|'rejeitado'|None (não existe), com payload."""
    from tasks import new_features
    for row in new_features.list_approvals():
        if str(row.get("id")) == str(approval_id):
            try:
                payload = json.loads(row.get("payload") or "{}")
            except (TypeError, ValueError):
                payload = {}
            return row.get("status"), payload
    return None, {}


class RoleExecutor:
    """Executor chamável compatível com ``multiagent.run_next``."""

    def __init__(self, registry=None, decider=None, approval_request=None,
                 approval_status=None, scopes=None, sensitive=None,
                 max_steps: int = 5):
        # registry=None => registo real do planner (lazy, ver _registry).
        self._registry = registry
        self._decider = decider
        self._approval_request = approval_request or _default_approval_request
        self._approval_status = approval_status or _default_approval_status
        self.scopes = scopes if scopes is not None else ROLE_SCOPES
        self.sensitive = sensitive if sensitive is not None else SENSITIVE_TOOLS
        self.max_steps = max(1, int(max_steps))

    # ---------------------------------------------------------- internos
    def _registry_and_runner(self):
        """(registo, runner|None). Runner real = _executar_passo do
        planner (sanitiza args, retry só do repetível, falha honesta)."""
        if self._registry is not None:
            return self._registry, None
        from tasks import simple_task
        return simple_task.FERRAMENTAS_DISPONIVEIS, simple_task._executar_passo

    def _decide(self, objetivo: str, historico: list) -> dict:
        if self._decider is not None:
            return self._decider(objetivo, historico)
        if self._registry is not None:
            raise WaitingExecutor(
                "subtarefa sem ferramenta explícita e sem modelo/decisor "
                "injetado")
        from tasks import simple_task
        try:
            return simple_task._decidir_proximo_passo(objetivo, historico)
        except WaitingExecutor:
            raise
        except Exception as exc:  # modelo local indisponível, etc.
            raise WaitingExecutor(
                f"modelo do planner indisponível "
                f"({type(exc).__name__}: {exc})") from exc

    def _check_approval(self, subtask, tool, args, steps):
        """Garante aprovação para ação sensível ou levanta espera/negação."""
        if not needs_approval(tool, self.sensitive):
            return
        digest = _args_hash(tool, args)
        pending = subtask.get("pending_action") or {}
        approval_id = pending.get("approval_id") \
            if pending.get("args_hash") == digest else None
        if approval_id is not None:
            try:
                status, payload = self._approval_status(approval_id)
            except Exception as exc:
                raise WaitingApproval(
                    f"caixa de aprovações indisponível "
                    f"({type(exc).__name__}: {exc})",
                    approval_id=approval_id,
                    pending_action={"tool": tool, "args": args,
                                    "approval_id": approval_id,
                                    "args_hash": digest},
                    steps=steps) from exc
            if status == "aprovado" and payload.get("args_hash") == digest:
                return
            if status == "rejeitado":
                raise PermissionDenied(
                    f"aprovação rejeitada para {tool}", steps=steps)
            if status == "pendente":
                raise WaitingApproval(
                    f"aguardando aprovação #{approval_id} para {tool}",
                    approval_id=approval_id,
                    pending_action={"tool": tool, "args": args,
                                    "approval_id": approval_id,
                                    "args_hash": digest},
                    steps=steps)
            # status None/desconhecido ou payload não bate: pedir de novo.
        kind = "destrutiva" if tool in DESTRUCTIVE_TOOLS else "sensível"
        title = (f"Multiagente [{subtask.get('role')}] ação {kind}: "
                 f"{tool} — {subtask.get('title', '')}")[:200]
        payload = {"origem": "multiagent", "plan_id": subtask.get("_plan_id"),
                   "subtask_index": subtask.get("index"),
                   "role": subtask.get("role"), "tool": tool, "args": args,
                   "args_hash": digest}
        try:
            approval_id = self._approval_request(title, payload)
        except Exception as exc:
            raise WaitingApproval(
                f"caixa de aprovações indisponível "
                f"({type(exc).__name__}: {exc})",
                steps=steps) from exc
        raise WaitingApproval(
            f"aguardando aprovação #{approval_id} para {tool}",
            approval_id=approval_id,
            pending_action={"tool": tool, "args": args,
                            "approval_id": approval_id,
                            "args_hash": digest},
            steps=steps)

    def _execute_action(self, subtask, tool, args, steps) -> dict:
        """Executa uma ação dentro do escopo/aprovação; devolve o passo."""
        role = str(subtask.get("role", ""))
        tool = str(tool or "").strip()
        args = dict(args) if isinstance(args, dict) else {}
        if not tool_allowed(role, tool, self.scopes):
            raise PermissionDenied(
                f"ferramenta '{tool}' fora do escopo do papel '{role}'",
                steps=steps)
        registry, runner = self._registry_and_runner()
        if tool not in registry:
            raise WaitingExecutor(
                f"ferramenta '{tool}' não registada no planner "
                f"(registo com {len(registry)} ferramentas)",
                steps=steps)
        self._check_approval(subtask, tool, args, steps)
        step = {"tool": tool, "args": args, "ok": False,
                "result": None, "error": None, "at": time.time()}
        try:
            if runner is not None:
                outcome = runner(tool, args)
                if not outcome.get("ok"):
                    step["error"] = str(outcome.get("erro")
                                        or "ferramenta falhou")[:1000]
                    steps.append(step)
                    raise _StepFailed(step["error"], steps)
                result = outcome.get("resultado")
            else:
                result = registry[tool](**_sanitize_args(registry[tool], args))
        except _StepFailed:
            raise
        except Exception as exc:
            step["error"] = f"{type(exc).__name__}: {exc}"[:1000]
            steps.append(step)
            raise _StepFailed(step["error"], steps) from exc
        if isinstance(result, dict) and \
                str(result.get("status") or "").lower() == "aguardando":
            # A própria ferramenta pede aprovação (convenção do planner).
            raise WaitingApproval(
                str(result.get("result") or f"{tool} aguardando aprovação"),
                pending_action={"tool": tool, "args": args,
                                "approval_id": None,
                                "args_hash": _args_hash(tool, args)},
                steps=steps)
        failure = _failure_of(result)
        if failure is not None:
            step["error"] = failure[:1000]
            steps.append(step)
            raise _StepFailed(step["error"], steps)
        step["ok"] = True
        step["result"] = _result_text(result)[:2000]
        steps.append(step)
        return step

    # ------------------------------------------------------------ chamada
    def __call__(self, subtask: dict) -> dict:
        steps = [dict(s) for s in (subtask.get("steps") or [])]
        try:
            pending = subtask.get("pending_action")
            if pending and pending.get("tool"):
                # Retomar exatamente a ação que foi a aprovação.
                self._execute_action(subtask, pending["tool"],
                                     pending.get("args") or {}, steps)
                subtask = {**subtask, "pending_action": None}
                if subtask.get("tool"):
                    return self._finish(steps)
            elif subtask.get("tool"):
                self._execute_action(subtask, subtask["tool"],
                                     subtask.get("args") or {}, steps)
                return self._finish(steps)
            # Sem ferramenta explícita: passos decididos pelo planner.
            objetivo = self._objective_text(subtask)
            while len([s for s in steps if s.get("ok")]) < self.max_steps:
                historico = [{
                    "passo": i + 1, "ferramenta": s["tool"],
                    "args": s.get("args") or {}, "ok": bool(s.get("ok")),
                    "resultado": s.get("result"), "erro": s.get("error"),
                } for i, s in enumerate(steps)]
                decision = self._decide(objetivo, historico)
                if not isinstance(decision, dict) or \
                        decision.get("acao") != "chamar" or \
                        not decision.get("ferramenta"):
                    if any(s.get("ok") for s in steps):
                        break
                    motivo = (decision or {}).get("motivo", "") \
                        if isinstance(decision, dict) else ""
                    raise WaitingExecutor(
                        "modelo não escolheu ferramenta executável"
                        + (f" ({motivo})" if motivo else "")
                        + "; nada foi executado",
                        steps=steps)
                self._execute_action(subtask, decision["ferramenta"],
                                     decision.get("args") or {}, steps)
            return self._finish(steps)
        except (WaitingExecutor, WaitingApproval, PermissionDenied) as exc:
            if getattr(exc, "steps", None) is None:
                exc.steps = steps
            raise
        except _StepFailed as exc:
            err = RuntimeError(str(exc))
            err.steps = exc.steps
            raise err from exc

    @staticmethod
    def _objective_text(subtask) -> str:
        parts = [f"[{subtask.get('role')}] {subtask.get('title', '')}"]
        if subtask.get("_objective"):
            parts.append(f"Objetivo do plano: {subtask['_objective']}")
        for dep in subtask.get("_dependencies") or []:
            if dep.get("result"):
                parts.append(f"Resultado de [{dep.get('role')}] "
                             f"{dep.get('title')}: {str(dep['result'])[:800]}")
        return "\n".join(parts)

    @staticmethod
    def _finish(steps) -> dict:
        ok = [s for s in steps if s.get("ok")]
        if not ok:
            raise WaitingExecutor("nenhuma ferramenta executada", steps=steps)
        summary = "\n".join(
            f"{s['tool']}: {str(s.get('result') or '')[:600]}" for s in ok)
        return {"result": summary[:2000], "steps": steps}


class _StepFailed(Exception):
    def __init__(self, message, steps):
        super().__init__(message)
        self.steps = steps


def default_executor(**kwargs) -> RoleExecutor:
    """Executor real: registo do planner + caixa de aprovações real."""
    return RoleExecutor(**kwargs)
