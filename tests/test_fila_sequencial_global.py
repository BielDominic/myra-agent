# -*- coding: utf-8 -*-
"""Fila sequencial real em todos os caminhos (foto 0.26.51).

Regressao: segunda mensagem com a primeira ja enviada caia em
"Ja existe uma tarefa em execucao" (steering com campo errado) e o
status "Interrompendo a resposta atual..." ficava preso.
"""
import asyncio
import threading
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tasks.turn_queue import SequentialTurnQueue
from tasks.execution import ExecutionHub, EXECUTANDO, RECEBIDA

ROOT = Path(__file__).resolve().parents[1]
AGENT = (ROOT / "agent.py").read_text(encoding="utf-8")
ROUTES = (ROOT / "tasks/routes_platform.py").read_text(encoding="utf-8")
DESKTOP = (ROOT / "src/desktop.js").read_text(encoding="utf-8")


def test_fifo_um_de_cada_vez_ordem_de_chegada():
    q = SequentialTurnQueue()
    ordem, dentro, maximo = [], [], [0]

    def turno(nome, espera):
        with q.turn(nome):
            dentro.append(nome)
            maximo[0] = max(maximo[0], len(dentro))
            time.sleep(espera)
            ordem.append(nome)
            dentro.remove(nome)

    threads = [threading.Thread(target=turno, args=("primeira", 0.15))]
    threads[0].start()
    time.sleep(0.03)  # primeira ja e dona
    for nome in ("segunda", "terceira"):
        t = threading.Thread(target=turno, args=(nome, 0.01))
        t.start()
        threads.append(t)
        time.sleep(0.03)  # ordem de chegada deterministica
    for t in threads:
        t.join(timeout=5)
    assert ordem == ["primeira", "segunda", "terceira"]
    assert maximo[0] == 1
    assert q.snapshot() == {"executando": None, "aguardando": []}


def test_bypass_token_interno_sem_deadlock():
    q = SequentialTurnQueue()
    with q.turn("chat") as token:
        # chat -> /task_simple por HTTP: mesmo turno, nao espera a si mesmo
        with q.turn("tarefa", bypass_token=token) as interno:
            assert interno == token
        # reentrancia no mesmo contexto
        with q.turn("aninhado"):
            pass
    assert q.snapshot()["executando"] is None


def test_async_espera_e_cancelar_espera_nao_vaza_dono():
    async def cenario():
        q = SequentialTurnQueue()
        ordem = []

        async def turno(nome, espera):
            async with q.async_turn(nome):
                ordem.append(nome)
                await asyncio.sleep(espera)

        primeira = asyncio.create_task(turno("primeira", 0.12))
        await asyncio.sleep(0.02)
        segunda = asyncio.create_task(turno("segunda", 0.01))
        terceira = asyncio.create_task(turno("terceira", 0.01))
        await asyncio.sleep(0.02)
        terceira.cancel()
        await asyncio.gather(primeira, segunda)
        try:
            await terceira
        except asyncio.CancelledError:
            pass
        assert ordem == ["primeira", "segunda"]
        assert q.snapshot() == {"executando": None, "aguardando": []}

    asyncio.run(cenario())


def test_hub_enfileirada_nao_esconde_executando():
    hub = ExecutionHub()
    a = hub.registrar("primeira", origem="chat")
    hub.atualizar(a["task_id"], fase="planejando", tipo="planejando")
    hub.atualizar(a["task_id"], fase=EXECUTANDO, tipo="executando")
    b = hub.registrar("segunda", origem="widget")
    assert hub.obter(b["task_id"])["fase"] == RECEBIDA
    assert hub.snapshot()["task_id"] == a["task_id"]


def test_backend_todos_caminhos_na_fila_sem_ja_existe():
    assert "Já existe uma tarefa em execução" not in AGENT
    assert '"orientacao": user_msg' not in AGENT
    # chat/voz async, task_simple, retomar, remoto aceita e enfileira
    assert "async_sequential_turn" in AGENT
    assert 'sequential_turn(\n            "tarefa:"' in AGENT
    assert 'sequential_turn("retomar:"' in AGENT
    assert "queue_token" in AGENT and "current_turn_token()" in AGENT
    assert "enfileirada pela MYRA" in AGENT
    # controle (cancelar/pausar/status) nao espera atras do turno
    assert "_eh_controle" in AGENT and "if not _eh_controle:" in AGENT
    # task_start e imagens na mesma fila
    assert 'sequential_turn("tarefa:" + origem)' in ROUTES
    assert 'sequential_turn("imagem:gerar")' in ROUTES
    assert 'sequential_turn("imagem:editar")' in ROUTES
    assert '"state": "queued"' in ROUTES


def test_frontend_enviar_com_texto_enfileira_nao_interrompe():
    assert "Enviar para a fila" in DESKTOP
    assert "const isStop=busy&&!hasText" in DESKTOP
    assert "if(v.trim())sendMessage(v);else if(busy)stopCurrentTask()" in DESKTOP
    # imagem nao descarta mensagem nem fura a fila
    assert "if(imageGenerationBusy||imageEditBusy)return" not in DESKTOP
    assert 'kind:"image-generate"' in DESKTOP
    assert 'kind:"image-edit"' in DESKTOP
    assert "runGenerateImage(queued)" in DESKTOP
    assert "runEditImage(queued)" in DESKTOP
    # espera a tarefa certa e limpa status de interrupcao preso
    assert "waitForTaskCompletion(data.task_id)" in DESKTOP
    assert "Interrompendo|Solicitando interrupção" in DESKTOP
    # melhorar prompt nao fura a fila
    assert "Aguarde a fila terminar para melhorar o prompt" in DESKTOP


if __name__ == "__main__":
    test_fifo_um_de_cada_vez_ordem_de_chegada()
    test_bypass_token_interno_sem_deadlock()
    test_async_espera_e_cancelar_espera_nao_vaza_dono()
    test_hub_enfileirada_nao_esconde_executando()
    test_backend_todos_caminhos_na_fila_sem_ja_existe()
    test_frontend_enviar_com_texto_enfileira_nao_interrompe()
    print("6/6 OK")
