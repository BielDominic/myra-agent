# -*- coding: utf-8 -*-
"""Fonte única de execução: fases, origens, controles, progresso honesto,
múltiplas tarefas, histórico consistente e replay (queda/reconexão)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tasks import task_store  # noqa: E402
from tasks.execution import ExecutionHub, controles_validos, normalizar_origem  # noqa: E402


class HubBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {
            "MYRA_TASK_DB": os.path.join(self.tmp.name, "tasks.db")})
        patcher.start(); self.addCleanup(patcher.stop)
        self.hub = ExecutionHub(store=task_store)


class TestFasesEOrigens(HubBase):
    def test_conclusao_real_so_terminal_e_100(self):
        t = self.hub.registrar("organizar arquivos", origem="telegram")
        self.assertEqual(t["origem"], "telegram")
        self.assertEqual(t["fase"], "recebida")
        self.assertIsNone(t["progresso"])  # sem total: indeterminado
        self.hub.atualizar(t["task_id"], fase="planejando")
        self.hub.atualizar(t["task_id"], fase="executando", ferramenta="files",
                           passo_num=1, passo_total=4)
        meio = self.hub.obter(t["task_id"])
        self.assertEqual(meio["progresso"], 25)
        self.assertLess(meio["progresso"], 100)
        self.hub.atualizar(t["task_id"], fase="concluida", resultado="pronto")
        fim = self.hub.obter(t["task_id"])
        self.assertEqual(fim["progresso"], 100)
        self.assertEqual(fim["state"], "done")
        self.assertEqual(self.hub.obter(t["task_id"])["fase"], "concluida")

    def test_falha_e_cancelamento_nao_fingem_100(self):
        a = self.hub.registrar("a", origem="chat")
        self.hub.atualizar(a["task_id"], fase="executando", passo_num=3, passo_total=4)
        self.hub.atualizar(a["task_id"], fase="falhou", erro="quebrou")
        self.assertNotEqual(self.hub.obter(a["task_id"])["progresso"], 100)
        b = self.hub.registrar("b", origem="voz")
        self.hub.atualizar(b["task_id"], fase="cancelada")
        snap = self.hub.snapshot()
        self.assertEqual(snap["state"], "idle")  # nada ativo inventado

    def test_terminal_nao_volta(self):
        t = self.hub.registrar("x")
        self.hub.atualizar(t["task_id"], fase="concluida", resultado="ok")
        self.hub.atualizar(t["task_id"], fase="executando")
        self.assertEqual(self.hub.obter(t["task_id"])["fase"], "concluida")

    def test_pausa_continua_e_multiplas(self):
        a = self.hub.registrar("a", origem="widget")
        b = self.hub.registrar("b", origem="telegram")
        self.hub.atualizar(a["task_id"], fase="pausada", detalhe="ponto seguro")
        self.hub.atualizar(b["task_id"], fase="executando", passo_num=1, passo_total=2)
        snap = self.hub.snapshot()
        self.assertEqual(len(snap["tarefas"]), 2)
        self.assertEqual(snap["task_id"], b["task_id"])  # ativa em destaque
        self.assertIn("continuar", controles_validos(self.hub.obter(a["task_id"])))
        self.assertIn("pausar", controles_validos(self.hub.obter(b["task_id"])))
        self.hub.atualizar(a["task_id"], fase="executando")
        self.assertEqual(self.hub.obter(a["task_id"])["fase"], "executando")

    def test_origens_normalizadas(self):
        self.assertEqual(normalizar_origem("Telegram"), "telegram")
        self.assertEqual(normalizar_origem("remira"), "voz")
        self.assertEqual(normalizar_origem("openwebui"), "chat")
        self.assertEqual(normalizar_origem("???"), "sistema")

    def test_aprovacao_e_pergunta(self):
        t = self.hub.registrar("apagar", origem="chat")
        self.hub.atualizar(t["task_id"], fase="aguardando_aprovacao",
                           approval_id="abc", detalhe="Apagar pasta?")
        controles = controles_validos(self.hub.obter(t["task_id"]))
        self.assertIn("aprovar", controles)
        self.assertIn("recusar", controles)
        self.assertNotIn("pausar", controles)
        q = self.hub.registrar("pergunta", origem="widget")
        self.hub.atualizar(q["task_id"], fase="aguardando_resposta",
                           pergunta="Qual arquivo?")
        self.assertIn("responder", controles_validos(self.hub.obter(q["task_id"])))
        self.assertIsNotNone(self.hub.responder(q["task_id"], "o relatório"))
        self.assertEqual(self.hub.aguardar_resposta(q["task_id"], timeout=0),
                         "o relatório")
        self.assertEqual(self.hub.obter(q["task_id"])["fase"], "executando")

    def test_historico_e_replay_reconexao(self):
        t = self.hub.registrar("hist", origem="telegram")
        self.hub.atualizar(t["task_id"], fase="concluida", resultado="ok")
        hist = self.hub.historico()
        self.assertTrue(any(h["task_id"] == t["task_id"] and h["origem"] == "telegram"
                            for h in hist))
        # Reconexão: replay só do que passou do último seq visto
        seq0 = self.hub.snapshot()["seq"]
        t2 = self.hub.registrar("depois", origem="chat")
        replay = self.hub.eventos_desde(seq0)
        self.assertTrue(replay)
        self.assertTrue(all(e["seq"] > seq0 for e in replay))
        self.assertEqual(replay[-1]["task_id"], t2["task_id"])
        self.assertEqual(replay[-1]["origem"], "chat")

    def test_dispensar_terminal_nao_cancela(self):
        t = self.hub.registrar("x")
        self.hub.atualizar(t["task_id"], fase="concluida", resultado="ok")
        self.hub.dispensar(t["task_id"])
        self.assertEqual(self.hub.snapshot()["state"], "idle")
        self.assertEqual(self.hub.obter(t["task_id"])["fase"], "concluida")


if __name__ == "__main__":
    unittest.main()
