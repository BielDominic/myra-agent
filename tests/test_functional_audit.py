# -*- coding: utf-8 -*-
"""Auditoria funcional 2026-12-09: regressões do relato de Gabriel.

"mando mensagem pela interface e ela fala que não tem a função ou
responde errado" — causas corrigidas e travadas aqui:
1. Roteamento do chat só acionava ferramentas para navegador/pesquisa.
2. Funções existentes como rota não estavam registradas no planner.
3. Retry repetia ações destrutivas; status não-ok contava como sucesso.
4. MCP respondia erro a notificações JSON-RPC sem id.
"""
import unittest
from unittest import mock

from tasks import intent_router, mcp_server, simple_task, system_tools


class RoteamentoPtBrTests(unittest.TestCase):
    ACOES = [
        "Que horas são?", "Como está o clima em Dublin?",
        "Verifique meus e-mails", "Envie um e-mail para mim",
        "Me mostra meus emails recentes", "Apaga os emails de spam",
        "Marca o primeiro email como lido",
        "Liste os arquivos da pasta", "Leia o arquivo notas.txt",
        "Apague o arquivo teste.txt", "Procura nos arquivos por contrato",
        "Tire uma screenshot", "O que está na minha tela?",
        "Clique no botão OK", "Fecha essa janela", "Digita olá na tela",
        "Transcreva esse vídeo do YouTube",
        "Resume esse vídeo https://youtube.com/watch?v=x",
        "Execute esse código Python", "Revisa meu código",
        "Roda os testes do projeto",
        "Lembre que prefiro português", "O que você lembra de mim?",
        "Inicie o Telegram", "Pesquise notícias de hoje",
        "Abra o Google", "Cria uma nota com isso", "Salva isso nas notas",
        "Quero saber a previsão do tempo",
    ]
    CONVERSA = [
        "Como funciona o Google?", "Explique o que é um e-mail",
        "O que é automação?", "Oi, tudo bem?", "Me conta uma piada",
        "Qual a diferença entre RAM e SSD?",
    ]

    def test_pedidos_naturais_vao_para_ferramentas(self):
        for prompt in self.ACOES:
            with self.subTest(prompt=prompt):
                self.assertTrue(intent_router.is_explicit_action(prompt))

    def test_perguntas_conceituais_ficam_na_conversa(self):
        for prompt in self.CONVERSA:
            with self.subTest(prompt=prompt):
                self.assertFalse(intent_router.is_explicit_action(prompt))

    def test_pergunta_de_capacidade_responde_catalogo(self):
        for prompt in ("O que você sabe fazer?", "Quais são suas funções?",
                       "Você consegue acessar meu e-mail?"):
            with self.subTest(prompt=prompt):
                self.assertTrue(intent_router.is_capability_query(prompt))
        self.assertIn("e-mails", intent_router.CAPABILITIES)

    def test_intencoes_diretas(self):
        self.assertEqual(intent_router.direct_intent("Que horas são?"),
                         ("get_current_time", {}))
        self.assertEqual(
            intent_router.direct_intent("Como está o clima em Dublin?"),
            ("get_weather", {"cidade": "Dublin"}))
        self.assertEqual(
            intent_router.direct_intent("Me mostra meus emails recentes")[0],
            "email_list")


class RegistroPlannerTests(unittest.TestCase):
    def test_rotas_existentes_registradas_no_planner(self):
        registradas = {}
        system_tools.registrar_todas(
            lambda nome, fn, desc="": registradas.__setitem__(nome, fn))
        esperadas = {
            "email_delete", "email_delete_by_search", "email_mark_read",
            "email_mark_unread", "email_move", "pc_double_click",
            "pc_right_click", "pc_scroll", "pc_get_chats", "pc_remove_chat",
            "pc_rename_chat", "see", "click_by_description", "youtube_list",
            "youtube_read", "youtube_summarize", "youtube_ask",
            "youtube_save", "memory_search", "memory_remember",
            "telegram_start", "telegram_stop", "telegram_status",
            "code_analyze", "code_review", "code_generate", "code_test",
            "code_run_file",
        }
        self.assertTrue(esperadas.issubset(registradas),
                        esperadas - set(registradas))

    def test_click_by_description_usa_campo_text(self):
        with mock.patch.object(system_tools, "_post",
                               return_value={"status": "ok"}) as post:
            system_tools.click_by_description("botão Entrar")
        post.assert_called_once_with("/click_by_description",
                                     {"text": "botão Entrar"})


class ExecucaoSeguraTests(unittest.TestCase):
    def _registrar(self, nome, fn):
        original = simple_task.FERRAMENTAS_DISPONIVEIS.get(nome)
        simple_task.FERRAMENTAS_DISPONIVEIS[nome] = fn
        def restaurar():
            if original is None:
                simple_task.FERRAMENTAS_DISPONIVEIS.pop(nome, None)
            else:
                simple_task.FERRAMENTAS_DISPONIVEIS[nome] = original
        self.addCleanup(restaurar)

    def test_acao_destrutiva_nao_repete_em_erro(self):
        chamadas = []
        def falha(**kw):
            chamadas.append(1)
            return {"status": "erro", "result": "timeout"}
        self._registrar("email_send", falha)
        resultado = simple_task._executar_passo("email_send", {})
        self.assertFalse(resultado["ok"])
        self.assertEqual(len(chamadas), 1)

    def test_leitura_repete_uma_vez(self):
        chamadas = []
        def instavel(**kw):
            chamadas.append(1)
            if len(chamadas) == 1:
                return {"status": "erro", "result": "transitório"}
            return {"status": "ok", "result": "feito"}
        self._registrar("email_list", instavel)
        with mock.patch.object(simple_task.time, "sleep", lambda *_: None):
            resultado = simple_task._executar_passo("email_list", {})
        self.assertTrue(resultado["ok"])
        self.assertEqual(len(chamadas), 2)

    def test_status_nao_ok_nao_e_sucesso(self):
        for resultado in ({"status": "bloqueado", "result": "x"},
                          {"status": "aviso", "result": "captcha"},
                          {"status": "ok", "encontrado": False}):
            self.assertIsNotNone(simple_task._resultado_falhou(resultado))
        self.assertIsNone(simple_task._resultado_falhou({"status": "ok"}))


class McpTests(unittest.TestCase):
    def test_notificacao_sem_id_nao_responde(self):
        self.assertIsNone(mcp_server.handle(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_memory_search_exige_query(self):
        tool = next(t for t in mcp_server.TOOLS
                    if t["name"] == "myra_memory_search")
        self.assertEqual(tool["inputSchema"].get("required"), ["query"])


class PlannerFallbackTests(unittest.TestCase):
    def test_modelo_finalizando_sem_ferramenta_e_corrigido(self):
        # Modelo 3B "finaliza" sem executar: intenção clara força a ferramenta.
        original = simple_task.FERRAMENTAS_DISPONIVEIS.get("email_list")
        simple_task.FERRAMENTAS_DISPONIVEIS["email_list"] = lambda **kw: {"status": "ok"}
        def restaurar():
            if original is None:
                simple_task.FERRAMENTAS_DISPONIVEIS.pop("email_list", None)
            else:
                simple_task.FERRAMENTAS_DISPONIVEIS["email_list"] = original
        self.addCleanup(restaurar)
        with mock.patch.object(simple_task, "_llm",
                               return_value='{"acao":"finalizar","motivo":"nao tenho essa funcao"}'):
            decisao = simple_task._decidir_proximo_passo("Veja meus e-mails recentes", [])
        self.assertEqual(decisao["acao"], "chamar")
        self.assertEqual(decisao["ferramenta"], "email_list")

    def test_args_inventados_sao_sanitizados(self):
        def ferramenta(query, max_resultados=5):
            return {"status": "ok", "result": query}
        limpos = simple_task._sanitizar_args(
            ferramenta, {"termo": "robótica", "inventado": 1})
        self.assertEqual(limpos, {"query": "robótica"})


class MemoriaEWidgetTests(unittest.TestCase):
    def test_busca_memoria_sem_acento_multi_palavra(self):
        import os, tempfile
        from pathlib import Path
        from tasks import structured_memory
        with tempfile.TemporaryDirectory() as tmp:
            env = {"MYRA_STRUCTURED_MEMORY_DB": str(Path(tmp) / "m.sqlite3")}
            with mock.patch.dict(os.environ, env):
                structured_memory.remember(
                    "preferencia", "Idioma", "Português do Brasil", "teste")
                self.assertEqual(
                    len(structured_memory.search("portugues brasil")), 1)

    def test_hey_myra_guard_duplo_turno_e_historico(self):
        from pathlib import Path
        js = (Path(__file__).resolve().parents[1] / "src" / "main.js").read_text(
            encoding="utf-8")
        self.assertIn("_lastTurnText", js)
        self.assertIn("priorHistory", js)


if __name__ == "__main__":
    unittest.main()


class AuditoriaProfundaTests(unittest.TestCase):
    def test_telegram_usa_mesmo_roteador(self):
        from tasks.telegram_bot import TelegramBot
        self.assertTrue(TelegramBot._is_explicit_computer_action("lê meus e-mails"))
        self.assertFalse(TelegramBot._is_explicit_computer_action("como funciona e-mail?"))

    def test_objetivo_composto_nao_auto_confirma(self):
        from tasks import autonomy
        historico = [{"ferramenta": "email_list", "ok": True,
                      "resultado": {"status": "ok", "result": "3 e-mails"}}]
        resultado = autonomy.verificar("lê meus e-mails e responde o primeiro", historico)
        self.assertFalse(resultado["atingido"])
