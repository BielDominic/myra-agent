# -*- coding: utf-8 -*-
"""Estado de cancelamento/pausa de tasks — global (legado) e por tarefa.

Compartilhado entre agent.py e simple_task.py. O cancelamento aborta a
task; a pausa apenas interrompe o loop, deixando o estado persistido em
tasks/task_store.py para retomar depois sem perder contexto (FASE 26).

Com várias tarefas registradas, cancelar/pausar uma não pode derrubar as
outras: cada tarefa tem suas próprias flags. As funções sem ``task_id``
mantêm o comportamento antigo (flag global + tarefa corrente da thread),
para não quebrar rotas e testes existentes.
"""
from __future__ import annotations

import contextvars
import threading

_lock = threading.Lock()
_cancelada = False
_pausada = False
_canceladas: set[str] = set()
_pausadas: set[str] = set()
_tarefa_corrente: contextvars.ContextVar = contextvars.ContextVar(
    "myra_tarefa_corrente", default=None)


def definir_tarefa_corrente(task_id):
    """Marca a tarefa que esta thread/contexto está executando."""
    return _tarefa_corrente.set(str(task_id) if task_id else None)


def tarefa_corrente():
    return _tarefa_corrente.get()


def _alvo(task_id):
    return str(task_id) if task_id else _tarefa_corrente.get()


def marcar_cancelada(task_id=None) -> None:
    global _cancelada
    with _lock:
        alvo = _alvo(task_id)
        if alvo:
            _canceladas.add(alvo)
        else:
            _cancelada = True


def resetar(task_id=None) -> None:
    global _cancelada
    with _lock:
        alvo = _alvo(task_id)
        if alvo:
            _canceladas.discard(alvo)
        else:
            _cancelada = False
            _canceladas.clear()


def esta_cancelada(task_id=None) -> bool:
    with _lock:
        alvo = _alvo(task_id)
        if alvo:
            return bool(_cancelada or alvo in _canceladas)
        return bool(_cancelada or _canceladas)  # legado: alguma cancelada


def marcar_pausada(task_id=None) -> None:
    global _pausada
    with _lock:
        alvo = _alvo(task_id)
        if alvo:
            _pausadas.add(alvo)
        else:
            _pausada = True


def resetar_pausa(task_id=None) -> None:
    global _pausada
    with _lock:
        alvo = _alvo(task_id)
        if alvo:
            _pausadas.discard(alvo)
        else:
            _pausada = False
            _pausadas.clear()


def esta_pausada(task_id=None) -> bool:
    with _lock:
        alvo = _alvo(task_id)
        if alvo:
            return bool(_pausada or alvo in _pausadas)
        return bool(_pausada or _pausadas)  # legado: alguma pausada
