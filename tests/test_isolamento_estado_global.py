# -*- coding: utf-8 -*-
"""Regressão: estado global não vaza entre tarefas/testes.

Causa das 3 falhas intermitentes da suíte completa (2026-12-09):
executar_task deixava a tarefa corrente definida no contexto do
chamador e flags de pausa de uma tarefa contaminavam a seguinte;
o snapshot do hub mudava de chaves com/sem tarefa em destaque.
"""
import unittest
from unittest.mock import patch

from tasks import cancel_state, execution, simple_task


class TestIsolamentoEstadoGlobal(unittest.TestCase):
    def tearDown(self):
        cancel_state.limpar_tudo()

    def test_executar_task_restaura_tarefa_corrente(self):
        cancel_state.definir_tarefa_corrente("tarefa-externa")
        self.addCleanup(
            simple_task.FERRAMENTAS_DISPONIVEIS.pop, "ferramenta_teste", None)
        simple_task.FERRAMENTAS_DISPONIVEIS.setdefault(
            "ferramenta_teste", lambda **k: {"status": "ok"})
        with patch.object(
            simple_task, "_llm",
            side_effect=['{"acao":"chamar","ferramenta":"ferramenta_teste","args":{}}',
                         '{"acao":"finalizar","motivo":"concluido"}'],
        ), patch.object(
            simple_task.autonomy, "verificar",
            return_value={"atingido": True, "confianca": "alta",
                          "motivo": "ok"},
        ), patch.object(simple_task, "_sintetizar", return_value="19:15:00"):
            resultado = simple_task.executar_task(
                "que horas sao", max_passos=3, persistir=False)
        self.assertEqual(resultado["status"], "ok")
        self.assertEqual(cancel_state.tarefa_corrente(), "tarefa-externa")

    def test_pausa_de_outra_tarefa_nao_pausa_a_corrente(self):
        cancel_state.marcar_pausada("tarefa-a")
        self.assertTrue(cancel_state.esta_pausada("tarefa-a"))
        self.assertFalse(cancel_state.esta_pausada("tarefa-b"))
        cancel_state.definir_tarefa_corrente("tarefa-b")
        self.assertFalse(cancel_state.esta_pausada())

    def test_limpar_tudo_apaga_flags_e_contexto(self):
        cancel_state.marcar_pausada("tarefa-a")
        cancel_state.marcar_cancelada()
        cancel_state.definir_tarefa_corrente("tarefa-a")
        cancel_state.limpar_tudo()
        self.assertFalse(cancel_state.esta_pausada())
        self.assertFalse(cancel_state.esta_cancelada())
        self.assertIsNone(cancel_state.tarefa_corrente())

    def test_snapshot_mesmas_chaves_com_e_sem_tarefa(self):
        hub = execution.ExecutionHub()
        chaves_idle = set(hub.snapshot().keys())
        hub.registrar("objetivo de teste", task_id="tarefa-snapshot")
        chaves_ativa = set(hub.snapshot().keys())
        self.assertEqual(chaves_idle, chaves_ativa)


if __name__ == "__main__":
    unittest.main()


# Regressao auditoria Windows 2026-12-12: um teste que apaga/altera
# variaveis MYRA_* nao pode contaminar os seguintes (401 em massa).
# A fixture autouse do conftest restaura o ambiente apos cada teste;
# o par a/b so passa nessa ordem se o isolamento funcionar.
def test_ambiente_a_teste_que_apaga_token_e_data_dir():
    import os
    os.environ.pop("MYRA_LOCAL_TOKEN", None)
    os.environ["MYRA_DATA_DIR"] = "/tmp/nao-deve-vazar"
    assert "MYRA_LOCAL_TOKEN" not in os.environ


def test_ambiente_b_token_restaurado_apos_teste_anterior():
    import os
    assert os.environ.get("MYRA_LOCAL_TOKEN")
    assert os.environ.get("MYRA_DATA_DIR") != "/tmp/nao-deve-vazar"
