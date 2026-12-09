# -*- coding: utf-8 -*-
"""Steering em tempo real, consciência de interrupção e autonomia longa."""
from tasks import steering
from tasks.execution import ExecutionHub, controles_validos


def setup_function():
    steering.limpar()


def test_orientacao_consumida_uma_vez_como_diretriz():
    steering.orientar("t1", "muda o foco para tablets", origem="chat")
    assert len(steering.pendentes("t1")) == 1
    diretriz = steering.diretriz("t1")
    assert "tablets" in diretriz and "tempo" in diretriz
    assert steering.diretriz("t1") == ""  # não reaplica
    assert steering.pendentes("t1") == []


def test_hub_orientar_sem_parar_e_controle_valido():
    hub = ExecutionHub()
    task = hub.registrar("loja local de celulares", origem="chat")
    hub.atualizar(task["task_id"], fase="executando")
    assert "orientar" in controles_validos(hub.obter(task["task_id"]))
    depois = hub.orientar(task["task_id"], "inclui tablets também")
    assert depois["fase"] == "executando"  # não parou
    assert depois["orientacoes"][0]["mensagem"] == "inclui tablets também"


def test_interrupcao_reconhecida_e_retomada_honesta():
    hub = ExecutionHub()
    task = hub.registrar("tarefa longa", origem="chat")
    hub.atualizar(task["task_id"], fase="executando")
    pausada = hub.registrar_interrupcao(task["task_id"], "reinício do app")
    assert pausada["fase"] == "pausada"
    retomada = hub.retomar_apos_interrupcao(task["task_id"])
    assert retomada["fase"] == "executando"
    aviso = steering.reconhecer_e_retomar(task["task_id"])
    assert aviso == ""  # já reconhecida uma vez, não finge de novo


def test_aviso_de_interrupcao_diz_o_que_aconteceu():
    steering.registrar_interrupcao("t9", "crash do processo")
    aviso = steering.reconhecer_e_retomar("t9")
    assert "Fui interrompida" in aviso
    assert "crash do processo" in aviso
    assert "retomo de onde parei" in aviso


def test_tarefa_longa_simulada_loja_local_com_steering_e_falha():
    """Muitas ações, steering no meio, falha e retomada — sem publicar nada."""
    hub = ExecutionHub()
    task = hub.registrar(
        "loja local sem publicar na internet, vender celulares e tablets",
        origem="chat", passo_total=40)
    tid = task["task_id"]
    hub.atualizar(tid, fase="planejando")
    feitos = []
    for passo in range(1, 41):
        if passo == 10:
            hub.orientar(tid, "prioriza tablets no catálogo")
        if passo == 20:
            hub.registrar_interrupcao(tid, "falha simulada de rede local")
            assert hub.obter(tid)["fase"] == "pausada"
            hub.retomar_apos_interrupcao(tid)
        diretriz = steering.diretriz(tid)
        if passo == 10:
            assert "tablets" in diretriz
        hub.atualizar(tid, fase="executando", passo_num=passo,
                      ferramenta=f"passo_{passo}")
        feitos.append(passo)
    fim = hub.atualizar(tid, fase="concluida", resultado="loja local pronta")
    assert fim["progresso"] == 100
    assert feitos == list(range(1, 41))
    assert fim["interrupcoes"], "interrupção registada, não escondida"
