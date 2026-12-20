# -*- coding: utf-8 -*-
"""Executor real por papel multiagente (sem rede, sem modelo real).

Cobre: escopo por papel (sem permissão), aprovação pendente/aprovada/
rejeitada vinculada a ferramenta+args, execução real de ferramenta
segura em tmp, falha honesta, dependências e persistência opt-in.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

from tasks import multiagent
from tasks.multiagent_executor import (
    ROLE_SCOPES, SENSITIVE_TOOLS, RoleExecutor, needs_approval,
    tool_allowed)


class FakeApprovals:
    """Caixa de aprovações em memória com a mesma interface da real."""

    def __init__(self):
        self.rows = {}
        self._next = 1

    def request(self, title, payload):
        aid = self._next
        self._next += 1
        self.rows[aid] = {"title": title, "payload": payload,
                          "status": "pendente"}
        return aid

    def status(self, approval_id):
        row = self.rows.get(approval_id)
        if row is None:
            return None, {}
        return row["status"], row["payload"]

    def decide(self, approval_id, approved):
        self.rows[approval_id]["status"] = \
            "aprovado" if approved else "rejeitado"


def _executor(registry, approvals=None, **kw):
    approvals = approvals or FakeApprovals()
    return RoleExecutor(registry=registry,
                        approval_request=approvals.request,
                        approval_status=approvals.status, **kw), approvals


class ScopeTest(unittest.TestCase):
    def test_scopes_are_role_separated(self):
        self.assertTrue(tool_allowed("pesquisa", "web_search_structured"))
        self.assertFalse(tool_allowed("pesquisa", "write_file"))
        self.assertFalse(tool_allowed("pesquisa", "pc_click"))
        self.assertTrue(tool_allowed("codigo", "write_file"))
        self.assertFalse(tool_allowed("codigo", "pc_click"))
        self.assertTrue(tool_allowed("desktop", "pc_click"))
        self.assertFalse(tool_allowed("desktop", "delete_file"))
        self.assertTrue(tool_allowed("revisao", "code_review"))
        self.assertFalse(tool_allowed("revisao", "write_file"))
        self.assertFalse(tool_allowed("revisao", "code_run"))
        # Default-deny: desconhecida e email não estão em nenhum papel.
        for role in ROLE_SCOPES:
            self.assertFalse(tool_allowed(role, "ferramenta_inventada"))
            self.assertFalse(tool_allowed(role, "email_send"))
        self.assertTrue(needs_approval("delete_file"))
        self.assertTrue(needs_approval("code_run"))
        self.assertTrue(needs_approval("pc_click"))
        self.assertFalse(needs_approval("read_file"))
        self.assertIn("rea_analyze_javascript", SENSITIVE_TOOLS)

    def test_role_without_permission_never_executes(self):
        calls = []
        registry = {"delete_file": lambda caminho: calls.append(caminho)
                    or {"status": "ok", "result": "apagado"}}
        executor, approvals = _executor(registry)
        plan = multiagent.create_plan("x", [
            {"role": "pesquisa", "title": "apagar", "tool": "delete_file",
             "args": {"caminho": "a.txt"}}])
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "sem_permissao")
        self.assertEqual(out["subtask"]["state"], "sem_permissao")
        self.assertIn("fora do escopo", out["subtask"]["waiting_reason"])
        self.assertEqual(calls, [])               # nunca executou
        self.assertEqual(approvals.rows, {})      # nem pediu aprovação


class ApprovalTest(unittest.TestCase):
    def _plan_delete(self):
        return multiagent.create_plan("limpar", [
            {"role": "codigo", "title": "apagar tmp", "tool": "delete_file",
             "args": {"caminho": "tmp.txt"}}])

    def test_sensitive_waits_then_executes_exact_approved_action(self):
        calls = []
        registry = {"delete_file": lambda caminho: calls.append(caminho)
                    or {"status": "ok", "result": f"apagado {caminho}"}}
        executor, approvals = _executor(registry)
        plan = self._plan_delete()

        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "aguardando_aprovacao")
        self.assertEqual(calls, [])
        aid = out["subtask"]["approval_id"]
        self.assertIsNotNone(aid)
        self.assertEqual(out["subtask"]["pending_action"]["tool"],
                         "delete_file")
        # Payload da aprovação vincula ferramenta+args (hash).
        payload = approvals.rows[aid]["payload"]
        self.assertEqual(payload["args"], {"caminho": "tmp.txt"})
        self.assertEqual(payload["args_hash"],
                         out["subtask"]["pending_action"]["args_hash"])

        # Retomar sem decidir: continua aguardando, sem duplicar pedido.
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "aguardando_aprovacao")
        self.assertEqual(len(approvals.rows), 1)
        self.assertEqual(calls, [])

        approvals.decide(aid, True)
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "concluido")
        self.assertEqual(calls, ["tmp.txt"])
        self.assertIn("apagado tmp.txt", out["subtask"]["result"])
        self.assertIsNone(out["subtask"]["pending_action"])

    def test_rejected_approval_is_sem_permissao_and_never_executes(self):
        calls = []
        registry = {"code_run": lambda codigo: calls.append(codigo)
                    or {"status": "ok", "result": "rodou"}}
        executor, approvals = _executor(registry)
        plan = multiagent.create_plan("rodar", [
            {"role": "codigo", "title": "rodar", "tool": "code_run",
             "args": {"codigo": "print(1)"}}])
        out = multiagent.run_next(plan["id"], executor=executor)
        approvals.decide(out["subtask"]["approval_id"], False)
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "sem_permissao")
        self.assertIn("rejeitada", out["subtask"]["waiting_reason"])
        self.assertEqual(calls, [])

    def test_approval_box_unavailable_waits_honestly(self):
        def broken_request(title, payload):
            raise OSError("db indisponível")
        executor = RoleExecutor(
            registry={"delete_file": lambda caminho: {"status": "ok"}},
            approval_request=broken_request,
            approval_status=lambda aid: (None, {}))
        plan = self._plan_delete()
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "aguardando_aprovacao")
        self.assertIn("indisponível", out["subtask"]["waiting_reason"])


class RealToolExecutionTest(unittest.TestCase):
    def test_safe_tool_executes_for_real_in_tmp(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nota.txt"
            target.write_text("conteúdo real", encoding="utf-8")

            def read_file(caminho):
                # Ferramenta real (mesmo contrato das do planner).
                return {"status": "ok",
                        "result": Path(caminho).read_text(encoding="utf-8")}

            executor, _ = _executor({"read_file": read_file})
            plan = multiagent.create_plan("ler", [
                {"role": "revisao", "title": "ler nota", "tool": "read_file",
                 "args": {"caminho": str(target)}}])
            out = multiagent.run_next(plan["id"], executor=executor)
            self.assertEqual(out["status"], "concluido")
            self.assertIn("conteúdo real", out["subtask"]["result"])
            self.assertEqual(out["subtask"]["steps"][0]["tool"], "read_file")
            self.assertTrue(out["subtask"]["steps"][0]["ok"])

    def test_unregistered_tool_and_missing_model_wait(self):
        executor, _ = _executor({})  # registo vazio: nada registado
        plan = multiagent.create_plan("ler", [
            {"role": "pesquisa", "title": "ler", "tool": "read_file",
             "args": {"caminho": "x"}}])
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "aguardando_executor")
        self.assertIn("não registada", out["subtask"]["waiting_reason"])

        # Sem tool explícita e sem decisor/modelo: aguardando, não finge.
        plan2 = multiagent.create_plan("pesquisar preços")
        out = multiagent.run_next(plan2["id"], executor=executor)
        self.assertEqual(out["status"], "aguardando_executor")
        self.assertIn("sem modelo", out["subtask"]["waiting_reason"])

    def test_tool_failure_and_error_status_are_falhou(self):
        def boom(caminho):
            raise RuntimeError("disco cheio")
        executor, _ = _executor({"read_file": boom})
        plan = multiagent.create_plan("ler", [
            {"role": "pesquisa", "title": "ler", "tool": "read_file",
             "args": {"caminho": "x"}}])
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "falhou")
        self.assertIn("disco cheio", out["subtask"]["error"])
        self.assertFalse(out["subtask"]["steps"][0]["ok"])

        executor2, _ = _executor(
            {"read_file": lambda caminho: {"status": "erro",
                                           "result": "não existe"}})
        plan2 = multiagent.create_plan("ler", [
            {"role": "pesquisa", "title": "ler", "tool": "read_file",
             "args": {"caminho": "y"}}])
        out = multiagent.run_next(plan2["id"], executor=executor2)
        self.assertEqual(out["status"], "falhou")
        self.assertIn("não existe", out["subtask"]["error"])


class DependenciesAndDeciderTest(unittest.TestCase):
    def test_dependencies_order_and_context(self):
        seen = []

        def search(query):
            seen.append(("pesquisa", query))
            return {"status": "ok", "result": "preço: 10"}

        def review(codigo):
            seen.append(("revisao", codigo))
            return {"status": "ok", "result": "revisto"}

        executor, _ = _executor({"web_search_structured": search,
                                 "code_review": review})
        plan = multiagent.create_plan("comparar", [
            {"role": "pesquisa", "title": "buscar",
             "tool": "web_search_structured", "args": {"query": "celular"}},
            {"role": "revisao", "title": "rever", "tool": "code_review",
             "args": {"codigo": "x=1"}, "depends_on": [0]},
        ])
        out = multiagent.run_all(plan["id"], executor=executor)
        self.assertEqual(out["status"], "concluido")
        self.assertEqual([s[0] for s in seen], ["pesquisa", "revisao"])

    def test_failed_dependency_blocks_dependent(self):
        executor, _ = _executor(
            {"read_file": lambda caminho: {"status": "erro",
                                           "result": "falhou"}})
        plan = multiagent.create_plan("x", [
            {"role": "pesquisa", "title": "ler", "tool": "read_file",
             "args": {"caminho": "x"}},
            {"role": "revisao", "title": "rever", "tool": "read_file",
             "args": {"caminho": "x"}, "depends_on": [0]},
        ])
        out = multiagent.run_all(plan["id"], executor=executor)
        self.assertEqual(out["status"], "falhou")
        states = [s["state"] for s in out["plan"]["subtasks"]]
        self.assertEqual(states, ["falhou", "pendente"])

    def test_decider_steps_respect_scope_and_need_evidence(self):
        calls = []
        registry = {
            "web_search_structured": lambda query: calls.append(query) or
                {"status": "ok", "result": "achado"},
            "delete_file": lambda caminho: calls.append(caminho) or
                {"status": "ok", "result": "apagado"},
        }
        decisions = iter([
            {"acao": "chamar", "ferramenta": "web_search_structured",
             "args": {"query": "loja"}},
            {"acao": "finalizar", "motivo": "feito"},
        ])
        executor, _ = _executor(
            registry, decider=lambda objetivo, hist: next(decisions))
        plan = multiagent.create_plan("pesquisar", [
            {"role": "pesquisa", "title": "pesquisar loja"}])
        out = multiagent.run_next(plan["id"], executor=executor)
        self.assertEqual(out["status"], "concluido")
        self.assertEqual(calls, ["loja"])
        self.assertIn("achado", out["subtask"]["result"])

        # Modelo tenta ferramenta fora do escopo: sem_permissao.
        executor2, _ = _executor(
            registry,
            decider=lambda o, h: {"acao": "chamar",
                                  "ferramenta": "delete_file",
                                  "args": {"caminho": "x"}})
        plan2 = multiagent.create_plan("pesquisar", [
            {"role": "pesquisa", "title": "pesquisar"}])
        out = multiagent.run_next(plan2["id"], executor=executor2)
        self.assertEqual(out["status"], "sem_permissao")
        self.assertEqual(calls, ["loja"])  # delete nunca chamou

        # Modelo finaliza sem executar nada: aguardando, não sucesso.
        executor3, _ = _executor(
            registry,
            decider=lambda o, h: {"acao": "finalizar", "motivo": "pronto"})
        plan3 = multiagent.create_plan("pesquisar", [
            {"role": "pesquisa", "title": "pesquisar"}])
        out = multiagent.run_next(plan3["id"], executor=executor3)
        self.assertEqual(out["status"], "aguardando_executor")


class PersistenceTest(unittest.TestCase):
    def tearDown(self):
        multiagent.disable_persistence()
        os.environ.pop("MYRA_MULTIAGENT_PATH", None)

    def test_plans_persist_and_reload_via_env_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plans.json"
            multiagent.configure_persistence(path)
            plan = multiagent.create_plan("persistir", [
                {"role": "pesquisa", "title": "ler", "tool": "read_file",
                 "args": {"caminho": "x"}}])
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn(plan["id"], saved)
            # Simula reinício: limpa memória e recarrega do ficheiro.
            multiagent._plans.pop(plan["id"])
            multiagent.configure_persistence(path)
            loaded = multiagent.get_plan(plan["id"])
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["subtasks"][0]["tool"], "read_file")


if __name__ == "__main__":
    unittest.main()
