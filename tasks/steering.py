# -*- coding: utf-8 -*-
"""Steering durante execução + consciência de interrupção.

O usuário pediu: conversar/modificar em tempo real enquanto a Myra
trabalha, sem parar a tarefa; e, se ela for interrompida, identificar
e avisar o que aconteceu e retomar de onde parou sem fingir que nada
houve.

Este módulo é a fila de orientações por tarefa (thread-safe). O loop
do planner (tasks/simple_task.py) consome as orientações no próximo
ponto seguro (antes de decidir o passo seguinte) e as injeta como
diretriz obrigatória — a correção vale para o trabalho em andamento,
não só para a próxima tarefa. Interrupções ficam registradas com
motivo/origem para a retomada poder reconhecê-las explicitamente.
"""
from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_orientacoes: dict[str, list[dict]] = {}
_interrupcoes: dict[str, list[dict]] = {}


def orientar(task_id, mensagem, origem="chat") -> dict | None:
    texto = str(mensagem or "").strip()
    if not task_id or not texto:
        return None
    item = {"mensagem": texto[:2000], "origem": str(origem or "chat"),
            "ts": time.time(), "aplicada": False}
    with _lock:
        _orientacoes.setdefault(str(task_id), []).append(item)
    return dict(item)


def pendentes(task_id) -> list[dict]:
    with _lock:
        return [dict(i) for i in _orientacoes.get(str(task_id), [])
                if not i["aplicada"]]


def consumir(task_id) -> list[dict]:
    """Marca e devolve as orientações ainda não aplicadas (ponto seguro)."""
    with _lock:
        itens = [i for i in _orientacoes.get(str(task_id), [])
                 if not i["aplicada"]]
        for item in itens:
            item["aplicada"] = True
            item["aplicada_em"] = time.time()
        return [dict(i) for i in itens]


def diretriz(task_id) -> str:
    """Texto de diretriz para o planner a partir das orientações novas."""
    itens = consumir(task_id)
    if not itens:
        return ""
    linhas = "\n".join(f"- {i['mensagem']}" for i in itens)
    return ("ORIENTACAO DO USUARIO DURANTE A EXECUCAO (correcao em tempo "
            "real, obrigatoria a partir de agora; nao pare a tarefa, "
            f"ajuste o rumo):\n{linhas}")


def registrar_interrupcao(task_id, motivo, origem="sistema") -> dict:
    item = {"motivo": str(motivo or "interrupção sem motivo registado")[:500],
            "origem": str(origem or "sistema"), "ts": time.time(),
            "reconhecida": False, "retomada_em": None}
    with _lock:
        _interrupcoes.setdefault(str(task_id), []).append(item)
    return dict(item)


def interrupcoes(task_id) -> list[dict]:
    with _lock:
        return [dict(i) for i in _interrupcoes.get(str(task_id), [])]


def reconhecer_e_retomar(task_id) -> str:
    """Reconhece a última interrupção e devolve o aviso honesto.

    Sem fingir que nada houve: a mensagem diz que foi interrompida,
    porquê (se registado) e que retoma de onde parou.
    """
    with _lock:
        itens = _interrupcoes.get(str(task_id), [])
        pendente = next((i for i in reversed(itens)
                         if i["retomada_em"] is None), None)
        if pendente is None:
            return ""
        pendente["reconhecida"] = True
        pendente["retomada_em"] = time.time()
        motivo = pendente["motivo"]
    return (f"Fui interrompida ({motivo}). Reconheço a interrupção e "
            "retomo de onde parei, sem repetir o que já estava feito.")


def limpar(task_id=None) -> None:
    with _lock:
        if task_id:
            _orientacoes.pop(str(task_id), None)
            _interrupcoes.pop(str(task_id), None)
        else:
            _orientacoes.clear()
            _interrupcoes.clear()
