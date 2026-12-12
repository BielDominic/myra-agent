# -*- coding: utf-8 -*-
"""E2E do executor determinístico de tarefa longa local (tasks/long_task.py).

Cobre: sucesso com evidência verificada, steering a meio em ponto
seguro, interrupção reconhecida + retomada sem repetir concluídos,
verificação falhada que não conclui, recuperação limitada de falha
transitória e recusa de sobrescrever ficheiro alheio. Tudo em tmp,
sem rede e sem tocar fora do workspace da tarefa.
"""
import json

from tasks.long_task import (
    CATALOGO,
    PASSOS,
    TarefaLongaLojaLocal,
    executar_loja_local,
    verificar_loja,
)


def _passos(resultado):
    return {p["id"]: p for p in resultado["passos"]}


def test_sucesso_e2e_com_evidencia_verificada(tmp_path):
    workspace = tmp_path / "loja"
    resultado = executar_loja_local(workspace, nome_loja="Loja do Bairro")

    assert resultado["status"] == "concluida"
    assert resultado["concluida"] is True
    assert [p["id"] for p in resultado["passos"]] == PASSOS
    assert all(p["estado"] == "concluido" and p["execucoes"] == 1
               for p in resultado["passos"])

    # Ficheiros reais da loja local estática.
    for relativo in ("index.html", "celulares.html", "tablets.html",
                     "dados/catalogo.json", "assets/estilo.css",
                     "assets/loja.js", "relatorio-verificacao.json"):
        assert (workspace / relativo).is_file(), relativo
    for produto in CATALOGO:
        pagina = workspace / f"produto-{produto['id']}.html"
        assert pagina.is_file()
        assert produto["nome"] in pagina.read_text(encoding="utf-8")

    index = (workspace / "index.html").read_text(encoding="utf-8")
    assert "Loja do Bairro" in index
    assert "http://" not in index and "https://" not in index

    # Conclusão assenta em evidência relida do disco.
    evidencia = resultado["evidencia"]
    assert evidencia["ok"] is True
    assert all(c["ok"] for c in evidencia["verificacoes"])
    assert evidencia["total_produtos"] == len(CATALOGO)
    assert evidencia["total_links_internos"] > 0
    assert "index.html" in evidencia["arquivos"]

    # Checkpoint persistido e verificação independente concordam.
    checkpoint = json.loads(
        (workspace / ".myra-long-task" / "checkpoint.json")
        .read_text(encoding="utf-8"))
    assert checkpoint["status"] == "concluida"
    assert verificar_loja(workspace, config=checkpoint["config"])["ok"]

    # Reexecutar não repete passos já concluídos e verificados.
    de_novo = executar_loja_local(workspace)
    assert de_novo["status"] == "concluida"
    assert all(p["execucoes"] == 1 for p in de_novo["passos"])


def test_steering_a_meio_em_ponto_seguro(tmp_path):
    workspace = tmp_path / "loja"
    holder = {}

    orientou = {"feito": False}

    def apos_passo(evento):
        # Orienta a meio da execução (após a página inicial já gerada):
        # só pode valer no ponto seguro seguinte, invalidando o que a
        # orientação afeta em vez de deixar a loja inconsistente.
        if evento["passo"] == "pagina_inicial" and not orientou["feito"]:
            orientou["feito"] = True
            holder["tarefa"].orientar(
                {"nome_loja": "Loja Renomeada", "destaque_categoria": "tablets"},
                origem="teste")

    tarefa = TarefaLongaLojaLocal(workspace, hooks={"apos_passo": apos_passo})
    holder["tarefa"] = tarefa
    resultado = tarefa.executar()

    assert resultado["status"] == "concluida"
    aplicadas = resultado["orientacoes_aplicadas"]
    assert len(aplicadas) == 1
    assert aplicadas[0]["aplicado"] == {
        "nome_loja": "Loja Renomeada", "destaque_categoria": "tablets"}
    assert aplicadas[0]["erros"] == []

    index = (workspace / "index.html").read_text(encoding="utf-8")
    assert "Loja Renomeada" in index
    assert "Loja Local Myra" not in index
    assert "Destaques em tablets" in index
    # Página inicial foi refeita por causa do steering; catálogo também
    # (leva o nome da loja). A verificação final passou com o nome novo.
    passos = _passos(resultado)
    assert passos["pagina_inicial"]["execucoes"] == 2
    assert resultado["evidencia"]["ok"] is True

    # Orientação em texto livre reconhecida; desconhecida não é fingida.
    tarefa2 = TarefaLongaLojaLocal(workspace)
    tarefa2.orientar("destacar celulares")
    tarefa2.orientar("faz uma coisa qualquer sem padrão")
    resultado2 = tarefa2.executar()
    assert resultado2["status"] == "concluida"
    registos = resultado2["orientacoes_aplicadas"]
    assert registos[0]["aplicado"] == {"destaque_categoria": "celulares"}
    assert registos[1]["aplicado"] == {}
    assert registos[1]["erros"]  # registado como não reconhecido


def test_interrupcao_reconhecida_e_retomada_sem_repetir(tmp_path):
    workspace = tmp_path / "loja"
    holder = {}
    executados_primeira = []

    def apos_passo(evento):
        executados_primeira.append(evento["passo"])
        if evento["passo"] == "pagina_inicial":
            holder["tarefa"].interromper("pausa pedida pelo utilizador")

    tarefa = TarefaLongaLojaLocal(workspace, hooks={"apos_passo": apos_passo})
    holder["tarefa"] = tarefa
    interrompido = tarefa.executar()

    assert interrompido["status"] == "interrompida"
    assert interrompido["concluida"] is False
    assert "Interrupção reconhecida" in interrompido["aviso"]
    assert "pausa pedida pelo utilizador" in interrompido["aviso"]
    assert executados_primeira == ["catalogo", "pagina_inicial"]
    passos = _passos(interrompido)
    assert passos["catalogo"]["estado"] == "concluido"
    assert passos["pagina_celulares"]["estado"] == "pendente"
    assert (workspace / ".myra-long-task" / "checkpoint.json").is_file()

    # Retomada numa instância nova (como após reiniciar o processo).
    executados_retomada = []
    retomada = TarefaLongaLojaLocal(
        workspace,
        hooks={"apos_passo": lambda e: executados_retomada.append(e["passo"])},
    ).executar()

    assert retomada["status"] == "concluida"
    assert "Fui interrompida" in retomada["aviso"]
    assert "sem repetir" in retomada["aviso"]
    # Nenhum passo concluído antes da interrupção foi repetido.
    assert executados_retomada == [
        "pagina_celulares", "pagina_tablets", "paginas_produto",
        "assets", "verificacao",
    ]
    passos = _passos(retomada)
    assert passos["catalogo"]["execucoes"] == 1
    assert passos["pagina_inicial"]["execucoes"] == 1
    assert retomada["interrupcao"]["reconhecida_na_retomada"] is True
    assert retomada["evidencia"]["ok"] is True


def test_verificacao_falhada_nao_conclui(tmp_path):
    workspace = tmp_path / "loja"

    def sabotar(evento):
        # Quebra um link interno antes de cada verificação: mesmo com
        # reparos limitados a regenerar, a sabotagem volta a acontecer.
        index = workspace / "index.html"
        if index.is_file():
            texto = index.read_text(encoding="utf-8")
            index.write_text(
                texto.replace('href="celulares.html"',
                              'href="pagina-que-nao-existe.html"'),
                encoding="utf-8")

    tarefa = TarefaLongaLojaLocal(
        workspace, max_reparos=2, hooks={"antes_verificacao": sabotar})
    resultado = tarefa.executar()

    assert resultado["status"] == "verificacao_falhou"
    assert resultado["concluida"] is False
    assert "NÃO está concluída" in resultado["aviso"]
    evidencia = resultado["evidencia"]
    assert evidencia["ok"] is False
    falhadas = [c["nome"] for c in evidencia["verificacoes"] if not c["ok"]]
    assert "links_internos" in falhadas
    passos = _passos(resultado)
    assert passos["verificacao"]["estado"] != "concluido"
    # Reparos limitados: a página inicial foi regenerada, mas não infinitamente.
    assert 1 < passos["pagina_inicial"]["execucoes"] <= 3

    checkpoint = json.loads(
        (workspace / ".myra-long-task" / "checkpoint.json")
        .read_text(encoding="utf-8"))
    assert checkpoint["status"] == "verificacao_falhou"

    # Sem a sabotagem, uma nova execução repara e só então conclui.
    recuperado = TarefaLongaLojaLocal(workspace).executar()
    assert recuperado["status"] == "concluida"
    assert recuperado["evidencia"]["ok"] is True


def test_falha_transitoria_recupera_com_limite(tmp_path):
    workspace = tmp_path / "loja"
    falhas = {"restantes": 1}

    def antes_passo(evento):
        if evento["passo"] == "assets" and falhas["restantes"]:
            falhas["restantes"] -= 1
            raise OSError("falha transitória simulada")

    resultado = TarefaLongaLojaLocal(
        workspace, max_tentativas=2,
        hooks={"antes_passo": antes_passo}).executar()
    assert resultado["status"] == "concluida"
    assert _passos(resultado)["assets"]["tentativas"] == 2
    assert _passos(resultado)["assets"]["execucoes"] == 1

    # Falha permanente esgota as tentativas e não conclui.
    workspace2 = tmp_path / "loja2"

    def sempre_falha(evento):
        if evento["passo"] == "catalogo":
            raise OSError("disco indisponível simulado")

    falhado = TarefaLongaLojaLocal(
        workspace2, max_tentativas=2,
        hooks={"antes_passo": sempre_falha}).executar()
    assert falhado["status"] == "falhou"
    assert falhado["concluida"] is False
    assert _passos(falhado)["catalogo"]["tentativas"] == 2


def test_nao_sobrescreve_ficheiro_alheio_nem_sai_do_workspace(tmp_path):
    workspace = tmp_path / "loja"
    workspace.mkdir()
    alheio = workspace / "index.html"
    alheio.write_text("<p>conteúdo do utilizador</p>\n", encoding="utf-8")

    resultado = TarefaLongaLojaLocal(workspace).executar()
    assert resultado["status"] == "falhou"
    assert resultado["concluida"] is False
    assert "recuso sobrescrevê-lo" in resultado["aviso"]
    # O ficheiro alheio ficou intacto e nada foi criado fora do workspace.
    assert alheio.read_text(encoding="utf-8") == "<p>conteúdo do utilizador</p>\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["loja"]


def test_pausa_por_limite_de_passos_e_retomada(tmp_path):
    workspace = tmp_path / "loja"
    tarefa = TarefaLongaLojaLocal(workspace)
    parcial = tarefa.executar(limite_passos=3)
    assert parcial["status"] == "pausada"
    assert parcial["concluida"] is False
    assert [p["estado"] for p in parcial["passos"][:3]] == ["concluido"] * 3

    final = TarefaLongaLojaLocal(workspace).executar()
    assert final["status"] == "concluida"
    assert all(p["execucoes"] == 1 for p in final["passos"])
