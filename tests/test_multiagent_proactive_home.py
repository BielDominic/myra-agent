# -*- coding: utf-8 -*-
"""Multiagentes, monitoramento proativo e Home Assistant (sem rede)."""
import os
import tempfile
import unittest
from pathlib import Path

from tasks import home_assistant, multiagent, proactive


class MultiagentTest(unittest.TestCase):
    def test_decompose_and_run_with_dependencies(self):
        plan = multiagent.create_plan("criar uma loja local de celulares")
        roles = [s["role"] for s in plan["subtasks"]]
        self.assertEqual(roles[0], "pesquisa")
        self.assertIn("codigo", roles)
        self.assertEqual(roles[-1], "revisao")
        # Sem executor: nada fingido.
        out = multiagent.run_next(plan["id"])
        self.assertEqual(out["status"], "aguardando_executor")
        seen = []
        for _ in range(len(plan["subtasks"])):
            out = multiagent.run_next(
                plan["id"], executor=lambda s: seen.append(s["role"]) or "ok")
        self.assertEqual(out["status"], "concluido")
        self.assertEqual(seen[-1], "revisao")
        self.assertTrue(out["plan"]["timeline"])

    def test_failure_pause_resume_cancel(self):
        plan = multiagent.create_plan("pesquisar preços")
        out = multiagent.run_next(plan["id"],
                                  executor=lambda s: (_ for _ in ()).throw(
                                      RuntimeError("boom")))
        self.assertEqual(out["status"], "falhou")
        multiagent.control(plan["id"], "pausar")
        self.assertEqual(multiagent.run_next(plan["id"])["status"], "pausado")
        multiagent.control(plan["id"], "continuar")  # falha volta a pendente
        out = multiagent.run_next(plan["id"], executor=lambda s: "ok")
        self.assertIn(out["status"], ("ativo", "concluido"))
        plan2 = multiagent.create_plan("outra coisa")
        self.assertEqual(multiagent.control(plan2["id"], "cancelar")["state"],
                         "cancelado")
        with self.assertRaises(ValueError):
            multiagent.create_plan("x", [{"role": "inexistente", "title": "t"}])


class ProactiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["MYRA_PROACTIVE_DB"] = str(Path(self.tmp.name) / "p.sqlite3")

    def tearDown(self):
        os.environ.pop("MYRA_PROACTIVE_DB", None)
        self.tmp.cleanup()

    def test_interval_floor_change_only_and_pause(self):
        monitor = proactive.add_monitor("preco", "celular X", interval_seconds=5)
        self.assertEqual(monitor["interval_seconds"],
                         proactive.MIN_INTERVAL_SECONDS)
        # Sem verificador: honesto.
        self.assertEqual(proactive.check_due(now=1000)["status"],
                         "sem_verificador")
        values = iter(["100", "100", "90"])
        checker = lambda m: next(values)  # noqa: E731
        self.assertEqual(proactive.check_due(checker, now=1000)["notifications"], [])
        self.assertEqual(proactive.check_due(checker, now=2000)["notifications"], [])
        out = proactive.check_due(checker, now=3000)
        self.assertEqual(len(out["notifications"]), 1)
        self.assertIn("100 → 90", out["notifications"][0])
        proactive.set_paused(True)
        self.assertEqual(proactive.check_due(checker, now=9000)["status"],
                         "pausado")
        with self.assertRaises(ValueError):
            proactive.add_monitor("invalido", "x")


class HomeAssistantTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["MYRA_HOME_ASSISTANT_CONFIG"] = str(
            Path(self.tmp.name) / "ha.json")

    def tearDown(self):
        os.environ.pop("MYRA_HOME_ASSISTANT_CONFIG", None)
        self.tmp.cleanup()

    def test_disconnected_honest_and_token_never_returned(self):
        self.assertFalse(home_assistant.status()["connected"])
        with self.assertRaises(ValueError):
            home_assistant.list_entities(client=lambda *a: [])
        status = home_assistant.configure("http://homeassistant.local:8123",
                                          "token-secreto")
        self.assertTrue(status["connected"])
        self.assertNotIn("token-secreto", str(status))

    def test_entities_and_sensitive_requires_confirm(self):
        home_assistant.configure("http://ha.local:8123", "tok")
        calls = []

        def client(method, url, headers, payload):
            calls.append((method, url, payload))
            if url.endswith("/api/states"):
                return [{"entity_id": "light.sala", "state": "on",
                         "attributes": {"friendly_name": "Sala"}}]
            return []

        entities = home_assistant.list_entities(client=client)
        self.assertEqual(entities[0]["name"], "Sala")
        with self.assertRaises(ValueError):
            home_assistant.call_service("lock", "unlock", "lock.porta",
                                        client=client)
        out = home_assistant.call_service("light", "turn_off", "light.sala",
                                          client=client)
        self.assertEqual(out["status"], "ok")
        home_assistant.disconnect()
        self.assertFalse(home_assistant.status()["connected"])


if __name__ == "__main__":
    unittest.main()
