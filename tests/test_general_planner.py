# -*- coding: utf-8 -*-
"""Planejador geral (tasks/general_planner.py): sem rede, sem modelo real.

Cobre decomposição pt-BR/en + decider injetável, execução com
checkpoint confinado e evidência por passo, steering em ponto seguro
(adicionar/substituir/invalidar/nota não fingida), interrupção
reconhecida e retomada sem repetir verificado, pausar/cancelar reais
persistidos (durante execute via outra instância, fora de execução,
cancelada terminal, origem registada), aprovação pendente/
aprovada/rejeitada (semântica multiagent_executor), falha de
verificação, escopo/rede/código arbitrário recusados e ferramenta
ainda não registada (aguardando_executor).
"""
import tempfile
import unittest
from pathlib import Path

from tasks.general_planner import (
    ErroPlanejador, GeneralPlanner, PlanoInvalido, decompor_objetivo)


class FakeApprovals:
    """Caixa de aprovações em memória, mesma interface da real."""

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


class PlannerTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name) / "workspace"
        self.ws.mkdir()
        self.calls = []
        self.approvals = FakeApprovals()
        self.registry = self._registry()

    def tearDown(self):
        self._tmp.cleanup()

    def _registry(self):
        ws, calls = self.ws, self.calls

        def read_file(caminho):
            calls.append(("read_file", caminho))
            alvo = ws / caminho
            if not alvo.is_file():
                return {"status": "erro",
                        "result": f"Arquivo nao encontrado: {caminho}"}
            return {"status": "ok",
                    "result": alvo.read_text(encoding="utf-8-sig")}

        def write_file(caminho, conteudo):
            calls.append(("write_file", caminho))
            alvo = ws / caminho
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_text(conteudo, encoding="utf-8")
            return {"status": "ok", "result": f"Arquivo salvo: {caminho}"}

        def list_dir(caminho="."):
            calls.append(("list_dir", caminho))
            alvo = ws / caminho
            if not alvo.is_dir():
                return {"status": "erro", "result": "Caminho nao encontrado"}
            itens = sorted(p.name for p in alvo.iterdir())
            return {"status": "ok",
                    "result": "\n".join(itens) or "(pasta vazia)"}

        def create_dir(caminho):
            calls.append(("create_dir", caminho))
            (ws / caminho).mkdir(parents=True, exist_ok=True)
            return {"status": "ok", "result": f"Pasta criada: {caminho}"}

        def delete_file(caminho):
            calls.append(("delete_file", caminho))
            (ws / caminho).unlink()
            return {"status": "ok", "result": f"Apagado: {caminho}"}

        def search_in_files(termo, extensao=".txt"):
            calls.append(("search_in_files", termo))
            achados = [p.name for p in ws.rglob("*" + extensao)
                       if p.is_file() and termo in p.read_text(
                           encoding="utf-8", errors="ignore")]
            if not achados:
                return {"status": "ok",
                        "result": f"Nenhuma ocorrencia de {termo!r} "
                                  "encontrada."}
            return {"status": "ok",
                    "result": f"{len(achados)} ocorrencia(s):\n"
                              + "\n".join(achados)}

        def get_current_time():
            calls.append(("get_current_time", None))
            return {"status": "ok", "result": "2026-12-09 21:00"}

        return {"read_file": read_file, "write_file": write_file,
                "list_dir": list_dir, "create_dir": create_dir,
                "delete_file": delete_file,
                "search_in_files": search_in_files,
                "get_current_time": get_current_time}

    def planner(self, **kw):
        kw.setdefault("registry", self.registry)
        kw.setdefault("approval_request", self.approvals.request)
        kw.setdefault("approval_status", self.approvals.status)
        return GeneralPlanner(self.ws, **kw)

    def escrever(self, nome, conteudo):
        alvo = self.ws / nome
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(conteudo, encoding="utf-8")


class DecomposicaoTest(PlannerTestBase):
    def test_heuristica_pt_dependencias_e_verificacao(self):
        plano = decompor_objetivo(
            "ler o arquivo notas.txt; depois escrever o arquivo copia.txt")
        self.assertEqual(plano["fonte"], "heuristica")
        self.assertEqual(plano["idioma"], "pt-BR")
        passos = plano["passos"]
        self.assertEqual([p["ferramenta"] for p in passos],
                         ["read_file", "write_file"])
        self.assertEqual(passos[0]["papel"], "pesquisa")
        self.assertEqual(passos[1]["papel"], "codigo")
        self.assertEqual(passos[1]["depende_de"], ["passo-1"])
        self.assertEqual(passos[1]["args"]["conteudo"],
                         {"$resultado_de": "passo-1"})
        self.assertTrue(all(p["verificacao"] for p in passos))

    def test_heuristica_en_e_conteudo_citado(self):
        plano = decompor_objetivo(
            'create folder docs; then write file docs/x.txt '
            'with content "hello world"')
        self.assertEqual(plano["idioma"], "en")
        self.assertEqual([p["ferramenta"] for p in plano["passos"]],
                         ["create_dir", "write_file"])
        self.assertEqual(plano["passos"][1]["args"]["conteudo"],
                         "hello world")
        tipos = [c["tipo"] for c in plano["passos"][1]["verificacao"]]
        self.assertIn("arquivo_contem", tipos)

    def test_clausula_desconhecida_nao_inventa_passo(self):
        planner = self.planner()
        with self.assertRaises(PlanoInvalido) as ctx:
            planner.plan("fazer uma coisa qualquer muito complexa")
        self.assertIn("não reconhecida", str(ctx.exception))
        # Nada persistido, nada fingido.
        self.assertEqual(planner.state()["status"], "sem_plano")

    def test_rede_recusada_por_padrao_e_liberada_explicitamente(self):
        with self.assertRaises(PlanoInvalido) as ctx:
            decompor_objetivo("pesquisar na web por gatos")
        self.assertIn("rede", str(ctx.exception))
        plano = decompor_objetivo("pesquisar na web por gatos",
                                  allow_network=True)
        self.assertEqual(plano["passos"][0]["ferramenta"],
                         "web_search_structured")

    def test_decider_injetavel_e_validacao(self):
        vistos = {}

        def decider(objetivo, contexto):
            vistos.update(contexto)
            return [
                {"titulo": "ler a", "role": "pesquisa", "tool": "read_file",
                 "args": {"caminho": "a.txt"}, "depends_on": [],
                 "verificacao": {"tipo": "resultado_contem",
                                 "texto": "alfa"}},
                {"titulo": "ler b", "papel": "pesquisa",
                 "ferramenta": "read_file", "args": {"caminho": "b.txt"},
                 "depende_de": [],
                 "verificacao": {"tipo": "resultado_nao_vazio"}},
            ]

        plano = decompor_objetivo("comparar a e b", decider=decider)
        self.assertEqual(plano["fonte"], "decider")
        self.assertEqual([p["depende_de"] for p in plano["passos"]],
                         [[], []])  # paralelo explícito respeitado
        # Contexto do decider já vem filtrado: sem rede nem código.
        ferramentas = {t for lista in
                       vistos["ferramentas_por_papel"].values()
                       for t in lista}
        self.assertNotIn("web_search_structured", ferramentas)
        self.assertNotIn("code_run", ferramentas)

    def test_decider_invalido_escopo_codigo_e_caminho(self):
        casos = [
            # ferramenta inventada / fora do escopo do papel
            [{"papel": "pesquisa", "ferramenta": "write_file",
              "args": {"caminho": "x.txt", "conteudo": "y"},
              "verificacao": {"tipo": "resultado_nao_vazio"}}],
            # código arbitrário, mesmo no papel certo
            [{"papel": "codigo", "ferramenta": "code_run",
              "args": {"codigo": "print(1)"},
              "verificacao": {"tipo": "resultado_nao_vazio"}}],
            # caminho fora do workspace confinado
            [{"papel": "codigo", "ferramenta": "write_file",
              "args": {"caminho": "../fora.txt", "conteudo": "y"},
              "verificacao": {"tipo": "resultado_nao_vazio"}}],
            # sem critério de verificação
            [{"papel": "pesquisa", "ferramenta": "read_file",
              "args": {"caminho": "a.txt"}}],
            # dependência em ciclo
            [{"id": "a", "papel": "pesquisa", "ferramenta": "read_file",
              "args": {"caminho": "a.txt"}, "depende_de": ["b"],
              "verificacao": {"tipo": "resultado_nao_vazio"}},
             {"id": "b", "papel": "pesquisa", "ferramenta": "read_file",
              "args": {"caminho": "b.txt"}, "depende_de": ["a"],
              "verificacao": {"tipo": "resultado_nao_vazio"}}],
        ]
        for passos in casos:
            with self.subTest(passos=passos):
                with self.assertRaises(PlanoInvalido):
                    decompor_objetivo("x", decider=lambda o, c: passos)

    def test_decider_que_falha_nao_tem_fallback_silencioso(self):
        def decider(objetivo, contexto):
            raise RuntimeError("modelo indisponível")

        with self.assertRaises(PlanoInvalido):
            decompor_objetivo("ler o arquivo a.txt", decider=decider)


class ExecucaoTest(PlannerTestBase):
    def test_execucao_com_evidencia_e_checkpoint(self):
        self.escrever("notas.txt", "conteúdo importante")
        planner = self.planner()
        estado = planner.plan(
            "ler o arquivo notas.txt; depois escrever o arquivo copia.txt")
        self.assertEqual(estado["status"], "pendente")
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertTrue(estado["concluida"])
        self.assertEqual(estado["progresso"],
                         {"verificados": 2, "total": 2, "percentual": 100.0})
        self.assertEqual((self.ws / "copia.txt").read_text(
            encoding="utf-8"), "conteúdo importante")
        # Evidência de verificação por passo, não só "ok".
        self.assertEqual(len(estado["evidencia"]), 2)
        for item in estado["evidencia"]:
            self.assertTrue(item["evidencia"]["ok"])
            self.assertTrue(item["evidencia"]["criterios"])
        # Checkpoint persistido e legível por outra instância.
        self.assertTrue(Path(estado["checkpoint"]).is_file())
        outro = self.planner(plan_id=estado["plan_id"])
        self.assertEqual(outro.state()["status"], "concluida")
        # Reexecutar concluída não repete passos verificados.
        self.calls.clear()
        self.assertEqual(outro.execute()["status"], "concluida")
        self.assertEqual(self.calls, [])

    def test_limite_passos_pausa_e_retoma_sem_repetir(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        planner.plan("ler o arquivo a.txt; depois listar arquivos")
        estado = planner.execute(limite_passos=1)
        self.assertEqual(estado["status"], "pausada")
        self.assertEqual(estado["progresso"]["verificados"], 1)
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertEqual(self.calls.count(("read_file", "a.txt")), 1)

    def test_falha_de_ferramenta_bloqueia_dependente(self):
        planner = self.planner(max_tentativas=1)
        planner.plan("ler o arquivo nao-existe.txt; "
                     "depois escrever o arquivo copia.txt")
        estado = planner.execute()
        self.assertEqual(estado["status"], "falhou")
        self.assertFalse(estado["concluida"])
        self.assertEqual(estado["passos"][1]["estado"], "pendente")
        self.assertNotIn(("write_file", "copia.txt"), self.calls)

    def test_ferramenta_nao_registada_aguarda_e_depois_executa(self):
        self.escrever("a.txt", "alfa")
        sem_registo = self.planner(registry={})
        estado = sem_registo.plan("ler o arquivo a.txt")
        self.assertTrue(estado["avisos"])  # aviso honesto no plano
        estado = sem_registo.execute()
        self.assertEqual(estado["status"], "aguardando_executor")
        self.assertEqual(estado["passos"][0]["estado"],
                         "aguardando_executor")
        # Quando a ferramenta entra no registo, retoma e conclui.
        com_registo = self.planner(plan_id=estado["plan_id"])
        self.assertEqual(com_registo.execute()["status"], "concluida")

    def test_workspace_amplo_recusado(self):
        with self.assertRaises(ErroPlanejador):
            GeneralPlanner("/", registry={})


class SteeringTest(PlannerTestBase):
    def test_steering_durante_execucao_adiciona_passo(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()

        def apos_passo(evento):
            if evento["passo"] == "passo-1":
                planner.steer("adicionar passo: listar arquivos")

        planner.hooks["apos_passo"] = apos_passo
        planner.plan("ler o arquivo a.txt")
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertEqual([p["ferramenta"] for p in estado["passos"]],
                         ["read_file", "list_dir"])
        self.assertTrue(all(p["estado"] == "verificado"
                            for p in estado["passos"]))
        aplicadas = estado["orientacoes_aplicadas"]
        self.assertEqual(len(aplicadas), 1)
        self.assertTrue(aplicadas[0]["aplicada"])

    def test_substituir_args_invalida_verificado_e_dependente(self):
        self.escrever("a.txt", "versão A")
        self.escrever("b.txt", "versão B")
        planner = self.planner()
        planner.plan("ler o arquivo a.txt; "
                     "depois escrever o arquivo copia.txt")
        self.assertEqual(planner.execute()["status"], "concluida")
        self.assertEqual((self.ws / "copia.txt").read_text(
            encoding="utf-8"), "versão A")
        planner.steer({"substituir_args": {
            "passo": "passo-1", "args": {"caminho": "b.txt"}}})
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        # Ambos refeitos com a nova entrada; evidência antiga não valeu.
        self.assertEqual((self.ws / "copia.txt").read_text(
            encoding="utf-8"), "versão B")
        self.assertEqual(self.calls.count(("read_file", "b.txt")), 1)
        self.assertEqual(self.calls.count(("write_file", "copia.txt")), 2)
        detalhe = estado["orientacoes_aplicadas"][-1]["detalhe"]
        self.assertIn("passo-1", detalhe)
        self.assertIn("passo-2", detalhe)

    def test_nota_sem_padrao_registada_nao_aplicada(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        planner.plan("ler o arquivo a.txt")
        planner.steer("faz isto com mais carinho, por favor")
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        registo = estado["orientacoes_aplicadas"][0]
        self.assertFalse(registo["aplicada"])
        self.assertTrue(registo["erros"])


class InterrupcaoTest(PlannerTestBase):
    def test_interromper_e_retomar_sem_repetir_verificado(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        planner.hooks["apos_passo"] = lambda evento: planner.interrupt(
            "pausa pedida pelo utilizador")
        planner.plan("ler o arquivo a.txt; depois listar arquivos")
        estado = planner.execute()
        self.assertEqual(estado["status"], "interrompida")
        self.assertIn("Interrupção reconhecida", estado["aviso"])
        self.assertEqual(estado["progresso"]["verificados"], 1)
        self.assertNotIn(("list_dir", "."), self.calls)
        # Nova instância (outro processo) retoma do checkpoint.
        retomado = self.planner(plan_id=estado["plan_id"])
        estado = retomado.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertIn("Fui interrompida", estado["aviso"])
        self.assertIn("sem repetir", estado["aviso"])
        self.assertEqual(self.calls.count(("read_file", "a.txt")), 1)
        self.assertTrue(estado["interrupcao"]["reconhecida_na_retomada"])


class PausaCancelamentoTest(PlannerTestBase):
    def test_pausar_durante_execute_outra_instancia_e_retomar(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        estado = planner.plan("ler o arquivo a.txt; depois listar arquivos")
        pedidos = []

        def apos_passo(evento):
            if evento["passo"] == "passo-1":
                # Outro processo/instância pede a pausa a meio.
                outro = self.planner(plan_id=estado["plan_id"])
                pedidos.append(outro.pause(origem="telegram"))

        planner.hooks["apos_passo"] = apos_passo
        estado = planner.execute()
        # O pedido foi persistido sem fingir: ainda em_execucao na
        # resposta, pausada só no ponto seguro do executor.
        self.assertEqual(pedidos[0]["status"], "em_execucao")
        self.assertEqual(pedidos[0]["pausa_solicitada"]["origem"],
                         "telegram")
        self.assertEqual(estado["status"], "pausada")
        self.assertEqual(estado["progresso"]["verificados"], 1)
        self.assertEqual(estado["pausa"]["origem"], "telegram")
        self.assertTrue(estado["pausa"]["reconhecida"])
        self.assertNotIn(("list_dir", "."), self.calls)
        # Outra instância vê a pausa persistida e retoma sem repetir.
        retomado = self.planner(plan_id=estado["plan_id"])
        self.assertEqual(retomado.state()["status"], "pausada")
        estado = retomado.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertIn("pausada", estado["aviso"])
        self.assertIn("sem repetir", estado["aviso"])
        self.assertEqual(self.calls.count(("read_file", "a.txt")), 1)

    def test_pausar_sem_executar_marca_pausada_e_retoma(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        planner.plan("ler o arquivo a.txt; depois listar arquivos")
        estado = planner.pausar(origem="voz")  # alias pt-BR
        self.assertEqual(estado["status"], "pausada")
        self.assertEqual(estado["pausa"]["origem"], "voz")
        self.assertEqual(self.calls, [])
        # Idempotente enquanto pausada; execute retoma e conclui.
        self.assertEqual(planner.pause(origem="chat")["status"], "pausada")
        self.assertEqual(planner.execute()["status"], "concluida")
        self.assertEqual(self.calls.count(("read_file", "a.txt")), 1)

    def test_cancelar_durante_execute_terminal_e_plano_novo(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        estado = planner.plan("ler o arquivo a.txt; depois listar arquivos")
        plan_id = estado["plan_id"]
        pedidos = []

        def apos_passo(evento):
            if evento["passo"] == "passo-1":
                outro = self.planner(plan_id=plan_id)
                pedidos.append(outro.cancel(origem="widget"))

        planner.hooks["apos_passo"] = apos_passo
        estado = planner.execute()
        self.assertEqual(pedidos[0]["status"], "em_execucao")
        self.assertEqual(
            pedidos[0]["cancelamento_solicitado"]["origem"], "widget")
        self.assertEqual(estado["status"], "cancelada")
        self.assertTrue(estado["cancelada"])
        self.assertEqual([p["estado"] for p in estado["passos"]],
                         ["verificado", "cancelado"])
        self.assertEqual(estado["cancelamento"]["origem"], "widget")
        self.assertEqual(estado["cancelamento"]["passos_cancelados"],
                         ["passo-2"])
        self.assertNotIn(("list_dir", "."), self.calls)
        # Execute posterior NÃO executa: resumo cancelada, sem chamadas.
        chamadas = list(self.calls)
        estado = self.planner(plan_id=plan_id).execute()
        self.assertEqual(estado["status"], "cancelada")
        self.assertIn("não executa", estado["aviso"])
        self.assertEqual(self.calls, chamadas)
        # Orientar/interromper não revivem o terminal.
        with self.assertRaises(ErroPlanejador):
            planner.steer("adicionar passo: listar arquivos")
        # Plano novo substitui; o antigo continua cancelada.
        novo = planner.plan("ler o arquivo a.txt")
        self.assertNotEqual(novo["plan_id"], plan_id)
        self.assertEqual(planner.execute()["status"], "concluida")
        self.assertEqual(self.planner(plan_id=plan_id).state()["status"],
                         "cancelada")

    def test_cancelar_sem_executar_e_idempotente(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        planner.plan("ler o arquivo a.txt; depois listar arquivos")
        estado = planner.cancelar(origem="chat")  # alias pt-BR
        self.assertEqual(estado["status"], "cancelada")
        self.assertEqual([p["estado"] for p in estado["passos"]],
                         ["cancelado", "cancelado"])
        self.assertEqual(planner.cancel(origem="voz")["status"],
                         "cancelada")
        self.assertEqual(planner.execute()["status"], "cancelada")
        self.assertEqual(self.calls, [])

    def test_cancelar_aguardando_aprovacao_nunca_executa(self):
        self.escrever("lixo.txt", "manter")
        planner = self.planner()
        planner.plan("apagar o arquivo lixo.txt")
        estado = planner.execute()
        self.assertEqual(estado["status"], "aguardando_aprovacao")
        aid = estado["passos"][0]["approval_id"]
        estado = planner.cancel(origem="chat")
        self.assertEqual(estado["status"], "cancelada")
        self.assertEqual(estado["passos"][0]["estado"], "cancelado")
        self.assertIsNone(estado["passos"][0]["approval_id"])
        # Mesmo aprovando depois, o terminal não executa.
        self.approvals.decide(aid, True)
        self.assertEqual(planner.execute()["status"], "cancelada")
        self.assertTrue((self.ws / "lixo.txt").exists())
        self.assertNotIn(("delete_file", "lixo.txt"), self.calls)

    def test_pausar_cancelar_concluida_e_origem_invalida(self):
        self.escrever("a.txt", "alfa")
        planner = self.planner()
        with self.assertRaises(ErroPlanejador):
            planner.pause(origem="chat")
        with self.assertRaises(ErroPlanejador):
            planner.cancel(origem="chat")
        planner.plan("ler o arquivo a.txt")
        with self.assertRaises(ErroPlanejador):
            planner.pause(origem="pombo-correio")
        self.assertEqual(planner.execute()["status"], "concluida")
        with self.assertRaises(ErroPlanejador) as ctx:
            planner.cancel(origem="chat")
        self.assertIn("concluído", str(ctx.exception))
        with self.assertRaises(ErroPlanejador):
            planner.pause(origem="chat")
        # Os erros não mexeram no estado concluído.
        self.assertEqual(planner.state()["status"], "concluida")


class AprovacaoTest(PlannerTestBase):
    def test_sensivel_aguarda_aprovacao_e_executa_a_aprovada(self):
        self.escrever("lixo.txt", "apagar")
        planner = self.planner()
        planner.plan("apagar o arquivo lixo.txt")
        estado = planner.execute()
        self.assertEqual(estado["status"], "aguardando_aprovacao")
        self.assertTrue((self.ws / "lixo.txt").exists())
        self.assertEqual(len(self.approvals.rows), 1)
        aid = estado["passos"][0]["approval_id"]
        self.assertIsNotNone(aid)
        # Retomar sem decidir: continua aguardando, sem duplicar pedido
        # nem executar.
        estado = planner.execute()
        self.assertEqual(estado["status"], "aguardando_aprovacao")
        self.assertEqual(len(self.approvals.rows), 1)
        self.assertTrue((self.ws / "lixo.txt").exists())
        # Aprovado: executa exatamente a ação aprovada e verifica ausência.
        self.approvals.decide(aid, True)
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertFalse((self.ws / "lixo.txt").exists())
        self.assertEqual(self.calls.count(("delete_file", "lixo.txt")), 1)
        self.assertTrue(estado["evidencia"][0]["evidencia"]["ok"])

    def test_aprovacao_rejeitada_nunca_executa(self):
        self.escrever("lixo.txt", "manter")
        planner = self.planner()
        planner.plan("apagar o arquivo lixo.txt")
        estado = planner.execute()
        self.approvals.decide(estado["passos"][0]["approval_id"], False)
        estado = planner.execute()
        self.assertEqual(estado["status"], "sem_permissao")
        self.assertTrue((self.ws / "lixo.txt").exists())
        self.assertNotIn(("delete_file", "lixo.txt"), self.calls)


class VerificacaoTest(PlannerTestBase):
    def test_falha_de_verificacao_nao_conclui_e_steering_corrige(self):
        self.escrever("a.txt", "alfa beta")
        planner = self.planner(
            max_tentativas=1,
            decider=lambda objetivo, contexto: [{
                "titulo": "ler a", "papel": "pesquisa",
                "ferramenta": "read_file", "args": {"caminho": "a.txt"},
                "verificacao": {"tipo": "resultado_contem",
                                "texto": "gama"}}])
        planner.plan("ler a e confirmar gama")
        estado = planner.execute()
        self.assertEqual(estado["status"], "verificacao_falhou")
        self.assertFalse(estado["concluida"])
        passo = estado["passos"][0]
        self.assertEqual(passo["estado"], "verificacao_falhou")
        self.assertFalse(passo["evidencia"]["ok"])
        self.assertEqual(estado["evidencia"], [])  # nada verificado
        # Steering corrige o critério em ponto seguro; retoma e conclui.
        planner.steer({"substituir_verificacao": {
            "passo": "passo-1",
            "verificacao": {"tipo": "resultado_contem", "texto": "beta"}}})
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertTrue(estado["passos"][0]["evidencia"]["ok"])

    def test_evidencia_de_arquivo_alterado_invalida_na_retomada(self):
        planner = self.planner()
        planner.plan('escrever o arquivo saida.txt '
                     'com conteúdo "original"')
        self.assertEqual(planner.execute()["status"], "concluida")
        # Alguém altera o arquivo: a evidência deixa de conferir e o
        # passo é refeito em vez de saltado como verificado.
        self.escrever("saida.txt", "adulterado")
        estado = planner.execute()
        self.assertEqual(estado["status"], "concluida")
        self.assertEqual((self.ws / "saida.txt").read_text(
            encoding="utf-8"), "original")
        self.assertEqual(self.calls.count(("write_file", "saida.txt")), 2)


if __name__ == "__main__":
    unittest.main()
