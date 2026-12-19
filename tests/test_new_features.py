# -*- coding: utf-8 -*-
"""Novas funções locais: rotinas, aprovações/undo, conhecimento,
notificações, backup, plugins, reunião, clipboard, multi-modelo."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tasks import new_features as nf


class NewFeaturesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"MYRA_FEATURES_DB": str(Path(self.tmp.name) / "features.sqlite3")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_rotina_diaria_e_vencida(self):
        routine = nf.create_routine("Água", "lembrar de beber água", "every 1m")
        self.assertEqual(len(nf.list_routines()), 1)
        self.assertEqual(nf.due_routines(now=time.time() + 120)[0]["id"], routine["id"])
        done = nf.complete_routine(routine["id"], now=time.time() + 120)
        self.assertGreater(done["next_run"], time.time() + 120)
        with self.assertRaises(ValueError):
            nf.create_routine("x", "y", "quando der")

    def test_aprovacao_e_undo_arquivo(self):
        approval = nf.request_approval("Apagar arquivo", {"caminho": "a.txt"})
        self.assertEqual(nf.decide_approval(approval["id"], True)["status"], "aprovado")
        workspace = Path(self.tmp.name)
        target = workspace / "nota.txt"
        target.write_text("novo", encoding="utf-8")
        nf.register_undo("file_write", {"caminho": "nota.txt", "conteudo_anterior": "antigo"})
        self.assertEqual(nf.undo_last(workspace)["status"], "ok")
        self.assertEqual(target.read_text(encoding="utf-8"), "antigo")
        self.assertEqual(nf.undo_last(workspace)["status"], "erro")

    def test_conhecimento_com_fonte_sem_acento(self):
        workspace = Path(self.tmp.name)
        (workspace / "contrato.md").write_text(
            "Contrato de locação em Dublin, valor mensal.", encoding="utf-8")
        results = nf.knowledge_search("locacao dublin", workspace)
        self.assertEqual(results[0]["fonte"], "contrato.md")
        self.assertIn("Dublin", results[0]["trecho"])

    def test_notificacoes_resumo_e_backup_sem_segredo(self):
        nf.notify("Oi", "corpo")
        nf.create_routine("R", "objetivo", "every 1m")
        summary = nf.daily_summary(pending_tasks=2)
        self.assertIn("Resumo do dia", summary)
        backup = nf.export_backup({"MYRA_LOCAL_TOKEN": "segredo", "MYRA_MODELS": "m1"})
        self.assertNotIn("MYRA_LOCAL_TOKEN", backup["settings"])
        self.assertEqual(backup["settings"]["MYRA_MODELS"], "m1")
        imported = nf.import_backup(backup)
        self.assertEqual(imported["routines"], 1)

    def test_plugin_escopos(self):
        nf.register_plugin({"name": "demo", "entrypoint": "demo.py", "scopes": ["read"]})
        with self.assertRaises(PermissionError):
            nf.set_plugin_enabled("demo", True, ["write"])
        self.assertTrue(nf.set_plugin_enabled("demo", True, ["read"])["enabled"])
        with self.assertRaises(ValueError):
            nf.register_plugin({"name": "x", "entrypoint": "x.py", "scopes": ["root"]})

    def test_reuniao_e_clipboard(self):
        notes = nf.meeting_notes(
            "Falamos do lançamento. Preciso enviar o relatório amanhã. "
            "Vamos revisar o orçamento na sexta.")
        self.assertTrue(any("relatório" in a for a in notes["acoes"]))
        self.assertEqual(
            nf.clipboard_transform("ola   mundo", "corrigir")["resultado"], "Ola mundo.")
        self.assertEqual(
            nf.clipboard_transform("texto", "traduzir")["status"], "erro")

    def test_multi_modelo_escolhe_mais_rapido(self):
        nf.record_model_result("lento", 10.0, quality=1.0)
        nf.record_model_result("rapido", 1.0, quality=1.0)
        self.assertEqual(nf.choose_model(["lento", "rapido"]), "rapido")
        self.assertIn("rapido", [s["model"] for s in nf.model_status()["stats"]])


if __name__ == "__main__":
    unittest.main()
