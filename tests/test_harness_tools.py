# -*- coding: utf-8 -*-
"""Capacidades adaptadas do DeepSeek Harness (conceitos, sem código copiado):
edit_file/glob_files (tool-fs/tool-fs-search + guarda de versão),
todo_write com lembrete de lista parada (tool-todo), poda do histórico
no prompt (compaction-tool-result-pruner/spill) e lembrete anti-repetição
antes de abortar (guard/repeat-tool-reminder).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import file_tools, simple_task, todo_list
from tasks.multiagent_executor import ROLE_SCOPES


class FileToolsTests(unittest.TestCase):
    def setUp(self):
        self.ws = Path(tempfile.mkdtemp(prefix="myra_harness_"))

    def tearDown(self):
        shutil.rmtree(self.ws, ignore_errors=True)

    def test_edit_file_trecho_unico_e_hash(self):
        (self.ws / "index.html").write_text(
            "<h1>Celular X</h1>\n<p>preço antigo</p>\n", encoding="utf-8")
        r = file_tools.edit_file(self.ws, "index.html",
                                 "preço antigo", "R$ 1.999")
        self.assertEqual(r["status"], "ok")
        self.assertIn("R$ 1.999", (self.ws / "index.html").read_text("utf-8"))
        self.assertTrue(r["hash"])

    def test_edit_file_ambiguo_inexistente_e_fora_do_workspace(self):
        (self.ws / "a.txt").write_text("oi\noi\n", encoding="utf-8")
        self.assertIn("ambíguo", file_tools.edit_file(
            self.ws, "a.txt", "oi", "olá")["result"])
        self.assertIn("não encontrado", file_tools.edit_file(
            self.ws, "a.txt", "xau", "olá")["result"])
        self.assertEqual((self.ws / "a.txt").read_text("utf-8"), "oi\noi\n")
        self.assertEqual(file_tools.edit_file(
            self.ws, "../fora.txt", "a", "b")["status"], "erro")
        self.assertEqual(file_tools.edit_file(
            self.ws, "novo.txt", "a", "b")["status"], "erro")

    def test_edit_file_guarda_de_versao(self):
        (self.ws / "a.txt").write_text("v1\n", encoding="utf-8")
        hash_v1 = file_tools.hash_conteudo("v1\n")
        (self.ws / "a.txt").write_text("v2\n", encoding="utf-8")
        r = file_tools.edit_file(self.ws, "a.txt", "v2", "v3",
                                 hash_esperado=hash_v1)
        self.assertEqual(r["status"], "erro")
        self.assertIn("mudou desde a leitura", r["result"])
        self.assertEqual((self.ws / "a.txt").read_text("utf-8"), "v2\n")

    def test_glob_files_confinado_e_limitado(self):
        (self.ws / "site").mkdir()
        (self.ws / "site" / "index.html").write_text("x", encoding="utf-8")
        (self.ws / "site" / "style.css").write_text("x", encoding="utf-8")
        (self.ws / "notas.txt").write_text("x", encoding="utf-8")
        r = file_tools.glob_files(self.ws, "**/*.html")
        self.assertEqual(r["arquivos"], ["site/index.html"])
        self.assertEqual(file_tools.glob_files(self.ws, "../*.txt")["status"],
                         "erro")
        self.assertEqual(len(file_tools.glob_files(
            self.ws, "**/*", limite=2)["arquivos"]), 2)


class TodoListTests(unittest.TestCase):
    def tearDown(self):
        todo_list.limpar(chave="teste")

    def test_um_em_progresso_e_render(self):
        r = todo_list.todo_write([
            {"titulo": "estrutura", "status": "em_progresso"},
            {"titulo": "estilo", "status": "em_progresso"},
            {"titulo": "verificar", "status": "pendente"},
        ], chave="teste")
        self.assertEqual(r["status"], "ok")
        self.assertEqual([i["status"] for i in r["itens"]],
                         ["em_progresso", "pendente", "pendente"])
        self.assertIn("[~] estrutura", r["result"])

    def test_lembrete_de_lista_parada_e_restauracao(self):
        todo_list.todo_write([{"titulo": "a", "status": "concluido"},
                              {"titulo": "b", "status": "em_progresso"}],
                             chave="teste")
        for _ in range(todo_list.PASSOS_ATE_LEMBRETE):
            todo_list.registrar_passo(chave="teste")
        self.assertIn("parada", todo_list.lembrete_se_parado(chave="teste"))
        self.assertEqual(todo_list.lembrete_se_parado(chave="teste"), "")
        historico = [{"ferramenta": "todo_write", "ok": True,
                      "args": {"itens": [{"titulo": "c",
                                          "status": "pendente"}]}}]
        self.assertEqual(todo_list.restaurar_de_historico(
            historico, chave="teste")[0]["titulo"], "c")


class HistoricoPodadoTests(unittest.TestCase):
    def test_html_inteiro_nao_e_repetido_no_prompt(self):
        html = "<html>" + ("<p>celular</p>" * 2000) + "</html>"
        historico = [{"passo": 1, "ferramenta": "write_file",
                      "args": {"caminho": "index.html", "conteudo": html},
                      "ok": True, "resultado": {"status": "ok",
                                                "result": "salvo"}}]
        texto = simple_task._formatar_historico(historico)
        self.assertNotIn(html, texto)
        self.assertIn("truncado", texto)
        self.assertLess(len(texto), 2000)

    def test_orcamento_poda_resultados_antigos(self):
        historico = [{"passo": i, "ferramenta": "read_file",
                      "args": {"caminho": f"f{i}.txt"}, "ok": True,
                      "resultado": {"status": "ok", "result": "x" * 5000}}
                     for i in range(1, 9)]
        texto = simple_task._formatar_historico(historico)
        self.assertIn("resultado antigo podado", texto)
        self.assertLess(len(texto),
                        simple_task.TAMANHO_MAX_HISTORICO_PROMPT + 20000)


class LoopHarnessTests(unittest.TestCase):
    """Loop real com planner falso: landing page ponta a ponta + repetição."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="myra_harness_loop_"))
        self._db = os.environ.get("MYRA_TASK_DB")
        os.environ["MYRA_TASK_DB"] = str(self.tmp / "tasks.sqlite3")
        self._ferramentas = dict(simple_task.FERRAMENTAS_DISPONIVEIS)
        self._descricoes = dict(simple_task.FERRAMENTAS_DESCRICOES)
        simple_task.FERRAMENTAS_DISPONIVEIS.clear()
        simple_task.FERRAMENTAS_DESCRICOES.clear()
        mock.patch("tasks.simple_task.time.sleep", lambda *_: None).start()
        mock.patch("tasks.simple_task._sintetizar",
                   lambda o, h, on_parcial=None: "síntese").start()
        from tasks import cancel_state
        cancel_state.resetar()
        cancel_state.resetar_pausa()

    def tearDown(self):
        mock.patch.stopall()
        simple_task.FERRAMENTAS_DISPONIVEIS.clear()
        simple_task.FERRAMENTAS_DISPONIVEIS.update(self._ferramentas)
        simple_task.FERRAMENTAS_DESCRICOES.clear()
        simple_task.FERRAMENTAS_DESCRICOES.update(self._descricoes)
        if self._db is None:
            os.environ.pop("MYRA_TASK_DB", None)
        else:
            os.environ["MYRA_TASK_DB"] = self._db
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _planner(self, decisoes):
        fila = list(decisoes)
        chamadas = []

        def decidir(objetivo, historico, diretriz_recuperacao="",
                    acoes_bloqueadas=None):
            chamadas.append(diretriz_recuperacao)
            return fila.pop(0) if len(fila) > 1 else fila[0]
        return decidir, chamadas

    def test_landing_page_ponta_a_ponta(self):
        ws = self.tmp / "ws"
        ws.mkdir()
        ferramentas = {
            "todo_write": lambda itens=None: todo_list.todo_write(itens),
            "write_file": lambda caminho, conteudo: (
                (ws / caminho).write_text(conteudo, encoding="utf-8"),
                {"status": "ok", "result": f"salvo {caminho}"})[1],
            "edit_file": lambda caminho, trecho_antigo, trecho_novo="": (
                file_tools.edit_file(ws, caminho, trecho_antigo, trecho_novo)),
            "glob_files": lambda padrao, limite=100: (
                file_tools.glob_files(ws, padrao, limite)),
        }
        simple_task.FERRAMENTAS_DISPONIVEIS.update(ferramentas)
        decisoes = [
            {"acao": "chamar", "ferramenta": "todo_write", "args": {"itens": [
                {"titulo": "index.html", "status": "em_progresso"},
                {"titulo": "style.css", "status": "pendente"},
                {"titulo": "verificar", "status": "pendente"}]}},
            {"acao": "chamar", "ferramenta": "write_file", "args": {
                "caminho": "index.html",
                "conteudo": "<h1>Celular</h1><p>preço</p>"}},
            {"acao": "chamar", "ferramenta": "write_file", "args": {
                "caminho": "style.css", "conteudo": "h1{color:red}"}},
            {"acao": "chamar", "ferramenta": "edit_file", "args": {
                "caminho": "index.html", "trecho_antigo": "preço",
                "trecho_novo": "R$ 1.999"}},
            {"acao": "chamar", "ferramenta": "glob_files",
             "args": {"padrao": "**/*.*"}},
            {"acao": "finalizar", "motivo": "landing criada e verificada"},
        ]
        decidir, _ = self._planner(decisoes)
        with mock.patch.object(simple_task, "_decidir_proximo_passo", decidir), \
                mock.patch.object(simple_task, "_observar", lambda *a, **k: None):
            r = simple_task.executar_task(
                "faça uma landing page para venda de celular", max_passos=10)
        self.assertEqual(r["status"], "ok", r)
        self.assertIn("R$ 1.999", (ws / "index.html").read_text("utf-8"))
        self.assertTrue((ws / "style.css").exists())

    def test_repeticao_avisa_antes_de_abortar(self):
        chamadas = []
        simple_task.FERRAMENTAS_DISPONIVEIS["list_dir"] = lambda caminho=".": (
            chamadas.append(caminho), {"status": "ok", "result": "a.txt"})[1]
        repetida = {"acao": "chamar", "ferramenta": "list_dir",
                    "args": {"caminho": "."}}
        decisoes = [repetida, dict(repetida),
                    {"acao": "finalizar", "motivo": "já listei"}]
        decidir, diretrizes = self._planner(decisoes)
        with mock.patch.object(simple_task, "_decidir_proximo_passo", decidir), \
                mock.patch.object(simple_task, "_observar", lambda *a, **k: None), \
                mock.patch.object(simple_task.autonomy, "verificar",
                                  lambda *a, **k: {"atingido": None,
                                                   "confianca": "baixa",
                                                   "motivo": "teste"}):
            r = simple_task.executar_task("listar arquivos da pasta",
                                          max_passos=10)
        self.assertEqual(chamadas, ["."])  # repetição não executou
        self.assertTrue(any("repetiu a mesma chamada" in d
                            for d in diretrizes))
        self.assertEqual(r["status"], "ok", r)


class RoteamentoArtefatoTests(unittest.TestCase):
    def test_landing_page_e_acao_explicita(self):
        from tasks import intent_router
        for pedido in ("faça uma landing page para venda de celular",
                       "crie um site para minha loja",
                       "monta um jogo da velha"):
            self.assertTrue(intent_router.is_explicit_action(pedido), pedido)
        for conversa in ("faz um poema sobre o mar",
                         "como funciona um site",
                         "escreve um texto sobre celulares"):
            self.assertFalse(intent_router.is_explicit_action(conversa),
                             conversa)


class RegistoEEscoposTests(unittest.TestCase):
    def test_ferramentas_registadas_e_nos_escopos(self):
        from tasks import system_tools
        registadas = {}
        system_tools.registrar_todas(
            lambda nome, fn, desc="": registadas.__setitem__(nome, fn))
        for nome in ("edit_file", "glob_files", "todo_write"):
            self.assertIn(nome, registadas)
        self.assertTrue({"edit_file", "glob_files", "todo_write"}
                        <= ROLE_SCOPES["codigo"])
        self.assertIn("glob_files", ROLE_SCOPES["pesquisa"])
        # edit_file escreve: nunca repetido automaticamente
        self.assertIn("edit_file", simple_task._FERRAMENTAS_NAO_REPETIVEIS)
        self.assertIn("glob_files", simple_task._FERRAMENTAS_REPETIVEIS)


if __name__ == "__main__":
    unittest.main()
