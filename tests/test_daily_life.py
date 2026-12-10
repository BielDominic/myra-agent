# -*- coding: utf-8 -*-
"""Extras de vida diária + aprendizagem com consentimento/corrigir/esquecer."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import daily_life as dl


class DailyLifeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        env = {"MYRA_DATA_DIR": self.tmp.name,
               "MYRA_LEARNING_DB": str(Path(self.tmp.name) / "l.sqlite3"),
               "MYRA_MEMORY_DB": str(Path(self.tmp.name) / "m.sqlite3")}
        self.patch = mock.patch.dict(os.environ, env)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_personalidade_reuniao_posicao_contexto(self):
        self.assertEqual(dl.definir_personalidade("direta")["personalidade"],
                         "direta")
        with self.assertRaises(ValueError):
            dl.definir_personalidade("inexistente")
        self.assertTrue(dl.modo_reuniao(True)["avisos_segurados"])
        self.assertFalse(dl.modo_reuniao(False)["ativo"])
        dl.posicao_tela("1920x1080", 100, 200)
        self.assertEqual(dl.posicao_tela("1920x1080")["posicao"]["x"], 100)
        self.assertEqual(dl.reagir_contexto("estou em reunião no Zoom")
                         ["sugestao"], "reuniao")

    def test_clipboard_opt_in_e_apaga_ao_desligar(self):
        self.assertFalse(dl.clipboard_registrar("segredo")["guardado"])
        dl.clipboard_definir(True)
        self.assertTrue(dl.clipboard_registrar("nota")["guardado"])
        dl.clipboard_definir(False)
        self.assertEqual(dl.status()["clipboard_total"], 0)

    def test_retorno_e_dormir_resumo(self):
        dl.registrar_evento("tarefa", "Tarefa X concluída")
        self.assertIn("Tarefa X", dl.retorno_ausencia(0)["resumo"])
        self.assertIn("Resumo do dia", dl.dormir_resumo()["resumo"])
        self.assertFalse(dl.acordar()["dormindo"])

    def test_aprendizagem_consentimento_corrigir_esquecer(self):
        from tasks import learning
        with self.assertRaises(PermissionError):
            dl.aprender_comportamento("Horário", "trabalha de manhã")
        learning.definir_consentimento(True)
        aprendido = dl.aprender_comportamento("Horário",
                                              "trabalha de manhã")
        status = dl.status()
        self.assertTrue(status["aprendizagem"]["visivel"])
        self.assertTrue(status["aprendizagem"]["comportamentos"])
        memory_id = (aprendido.get("memory_id") or aprendido.get("id") or
                     status["aprendizagem"]["comportamentos"][0]
                     .get("memory_id"))
        corrigido = dl.corrigir_comportamento(memory_id, "Horário",
                                              "trabalha à noite")
        novo_id = (corrigido.get("memory_id") or corrigido.get("id") or
                   dl.status()["aprendizagem"]["comportamentos"][0]
                   .get("memory_id"))
        dl.esquecer_comportamento(novo_id)
        self.assertFalse(dl.status()["aprendizagem"]["comportamentos"])


if __name__ == "__main__":
    unittest.main()
