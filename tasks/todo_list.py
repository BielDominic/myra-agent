# -*- coding: utf-8 -*-
"""Lista de tarefas da sessão (``todo_write``) para o loop do planner.

Conceito adaptado do ``tool-todo`` do DeepSeek Harness
(https://github.com/deepseek-ai/deepseek-harness, MIT) — reimplementado
no estilo da Myra, sem código copiado: o modelo mantém a lista inteira
(reescreve-a a cada atualização), no máximo um item ``em_progresso``, e
o loop lembra-o de reconciliar uma lista parada com itens por concluir
(``lembrete_se_parado``). Sem isto, uma tarefa multi-ficheiro (ex.:
landing page) dependia só do histórico bruto e o modelo perdia o fio.

Estado em memória por tarefa (chave = task_id corrente); a retoma
reconstrói a lista do histórico persistido (``restaurar_de_historico``),
por isso não há uma segunda fonte de verdade em disco.
"""
from __future__ import annotations

import threading

from tasks.cancel_state import tarefa_corrente

__all__ = ["todo_write", "obter", "limpar", "registrar_passo",
           "lembrete_se_parado", "restaurar_de_historico", "renderizar"]

MAX_ITENS = 20
MAX_TITULO = 200
PASSOS_ATE_LEMBRETE = 3
_STATUS = {
    "pendente": "pendente", "pending": "pendente", "todo": "pendente",
    "em_progresso": "em_progresso", "in_progress": "em_progresso",
    "doing": "em_progresso", "a_fazer_agora": "em_progresso",
    "concluido": "concluido", "concluida": "concluido",
    "completed": "concluido", "done": "concluido", "feito": "concluido",
}
_MARCAS = {"pendente": "[ ]", "em_progresso": "[~]", "concluido": "[x]"}

_lock = threading.Lock()
_listas: dict[str, dict] = {}


def _chave(chave=None) -> str:
    return str(chave or tarefa_corrente() or "sem-tarefa")


def _normalizar(itens) -> tuple[list[dict], list[str]]:
    avisos: list[str] = []
    if isinstance(itens, str):
        itens = [linha for linha in itens.splitlines() if linha.strip()]
    if not isinstance(itens, (list, tuple)):
        return [], ["itens tem de ser uma lista de títulos ou {titulo, status}"]
    normalizados: list[dict] = []
    em_progresso = 0
    for bruto in list(itens)[:MAX_ITENS]:
        if isinstance(bruto, dict):
            titulo = str(bruto.get("titulo") or bruto.get("title")
                         or bruto.get("texto") or "").strip()
            status = _STATUS.get(str(bruto.get("status") or "pendente")
                                 .strip().lower(), "pendente")
        else:
            titulo, status = str(bruto or "").strip(), "pendente"
        if not titulo:
            continue
        if status == "em_progresso":
            em_progresso += 1
            if em_progresso > 1:
                status = "pendente"
                avisos.append("só um item pode estar em_progresso; "
                              f"{titulo[:60]!r} voltou a pendente")
        normalizados.append({"titulo": titulo[:MAX_TITULO], "status": status})
    if len(itens) > MAX_ITENS:
        avisos.append(f"lista limitada a {MAX_ITENS} itens")
    return normalizados, avisos


def renderizar(itens: list[dict]) -> str:
    if not itens:
        return "(lista de tarefas vazia)"
    return "\n".join(f"{_MARCAS[i['status']]} {i['titulo']}" for i in itens)


def todo_write(itens=None, *, chave=None) -> dict:
    """Substitui a lista de tarefas da tarefa corrente (lista inteira)."""
    normalizados, avisos = _normalizar(itens)
    if not normalizados:
        return {"status": "erro",
                "result": "todo_write sem itens válidos: passe itens=[{titulo, "
                          "status}] com status pendente|em_progresso|concluido."}
    with _lock:
        _listas[_chave(chave)] = {"itens": normalizados, "passos_sem_atualizar": 0}
        while len(_listas) > 50:  # memória limitada: sai a mais antiga
            _listas.pop(next(iter(_listas)))
    feitos = sum(1 for i in normalizados if i["status"] == "concluido")
    texto = (f"Lista de tarefas ({feitos}/{len(normalizados)} concluídos):\n"
             + renderizar(normalizados))
    if avisos:
        texto += "\nAvisos: " + "; ".join(avisos)
    return {"status": "ok", "result": texto, "itens": normalizados}


def obter(chave=None) -> list[dict]:
    with _lock:
        registo = _listas.get(_chave(chave))
        return [dict(i) for i in registo["itens"]] if registo else []


def limpar(chave=None) -> None:
    with _lock:
        _listas.pop(_chave(chave), None)


def registrar_passo(chave=None) -> None:
    """Conta um passo executado sem atualizar a lista."""
    with _lock:
        registo = _listas.get(_chave(chave))
        if registo:
            registo["passos_sem_atualizar"] += 1


def lembrete_se_parado(chave=None, limite: int = PASSOS_ATE_LEMBRETE) -> str:
    """Lembrete (uma vez por janela) se a lista está parada e inacabada."""
    with _lock:
        registo = _listas.get(_chave(chave))
        if not registo or registo["passos_sem_atualizar"] < limite:
            return ""
        por_fazer = [i for i in registo["itens"] if i["status"] != "concluido"]
        if not por_fazer:
            return ""
        registo["passos_sem_atualizar"] = 0
        lista = renderizar(registo["itens"])
    return ("A sua lista de tarefas está parada há vários passos com itens "
            "por concluir. Reconcile-a com todo_write (marque o que já fez, "
            "ponha o próximo em em_progresso) e continue pelo item atual:\n"
            + lista)


def restaurar_de_historico(historico, chave=None) -> list[dict]:
    """Reconstrói a lista do último ``todo_write`` bem-sucedido do histórico."""
    for entrada in reversed(list(historico or [])):
        if entrada.get("ferramenta") != "todo_write" or not entrada.get("ok"):
            continue
        itens = (entrada.get("args") or {}).get("itens")
        normalizados, _ = _normalizar(itens)
        if normalizados:
            with _lock:
                _listas[_chave(chave)] = {"itens": normalizados,
                                          "passos_sem_atualizar": 0}
            return normalizados
    return []
