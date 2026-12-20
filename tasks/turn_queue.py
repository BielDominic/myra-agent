# -*- coding: utf-8 -*-
"""Fila sequencial única de turnos da Myra.

Chat, widget, voz, Telegram, remoto e tarefas disputavam o mesmo
modelo/executor sem uma fila comum: a segunda mensagem podia correr em
paralelo ou cair no ramo "já existe uma tarefa". Esta fila FIFO garante
um turno de cada vez em todos os caminhos, na ordem de chegada.

Controles que precisam agir sobre o turno atual (cancelar/pausar/
status/aprovar/responder) NÃO entram aqui — quem chama decide o bypass.
Um turno pode chamar outro caminho interno (ex.: chat -> /task_simple
por HTTP) passando o token do dono, sem deadlock nem furar a fila.
"""
from __future__ import annotations

import asyncio
import contextvars
import threading
import uuid
from collections import deque
from contextlib import asynccontextmanager, contextmanager


class _Ticket:
    __slots__ = ("token", "label", "event", "granted", "cancelled")

    def __init__(self, label: str):
        self.token = uuid.uuid4().hex
        self.label = str(label or "turno")[:120]
        self.event = threading.Event()
        self.granted = False
        self.cancelled = False


class SequentialTurnQueue:
    """FIFO thread-safe, reentrante no mesmo contexto."""

    def __init__(self):
        self._lock = threading.Lock()
        self._waiting: deque[_Ticket] = deque()
        self._owner: _Ticket | None = None
        self._current: contextvars.ContextVar = contextvars.ContextVar(
            "myra_turn_queue_token", default=None)

    # ---------------------------------------------------------- estado
    def snapshot(self) -> dict:
        with self._lock:
            return {
                "executando": self._owner.label if self._owner else None,
                "aguardando": [t.label for t in self._waiting],
            }

    def current_token(self):
        return self._current.get()

    def is_owner(self, token) -> bool:
        with self._lock:
            return bool(token) and self._owner is not None \
                and self._owner.token == token

    # ---------------------------------------------------------- núcleo
    def _enqueue(self, label: str) -> _Ticket:
        ticket = _Ticket(label)
        with self._lock:
            self._waiting.append(ticket)
            self._grant_next_locked()
        return ticket

    def _grant_next_locked(self):
        while self._owner is None and self._waiting:
            nxt = self._waiting.popleft()
            if nxt.cancelled:
                continue
            nxt.granted = True
            self._owner = nxt
            nxt.event.set()

    def _cancel(self, ticket: _Ticket):
        with self._lock:
            ticket.cancelled = True
            try:
                self._waiting.remove(ticket)
            except ValueError:
                pass
            if self._owner is ticket:
                self._owner = None
                self._grant_next_locked()

    def release(self, token) -> None:
        with self._lock:
            if self._owner is not None and self._owner.token == token:
                self._owner = None
                self._grant_next_locked()

    # ---------------------------------------------------------- sync
    @contextmanager
    def turn(self, label: str = "turno", bypass_token=None):
        # Chamada interna do próprio turno (HTTP chat -> task_simple):
        # já é o dono, executa dentro do mesmo turno.
        if bypass_token and self.is_owner(bypass_token):
            yield bypass_token
            return
        # Reentrância no mesmo contexto/thread lógico.
        current = self._current.get()
        if current and self.is_owner(current):
            yield current
            return
        ticket = self._enqueue(label)
        try:
            ticket.event.wait()
            if ticket.cancelled:
                raise RuntimeError("turno cancelado na fila")
            reset = self._current.set(ticket.token)
            try:
                yield ticket.token
            finally:
                self._current.reset(reset)
        finally:
            self._cancel(ticket) if ticket.cancelled else self.release(ticket.token)

    # ---------------------------------------------------------- async
    @asynccontextmanager
    async def async_turn(self, label: str = "turno", bypass_token=None):
        if bypass_token and self.is_owner(bypass_token):
            yield bypass_token
            return
        current = self._current.get()
        if current and self.is_owner(current):
            yield current
            return
        ticket = self._enqueue(label)
        try:
            # Poll curto: cancelamento async remove o ticket da fila em
            # vez de deixar uma thread esperando e vazando o dono.
            while not ticket.event.is_set():
                await asyncio.sleep(0.02)
            if ticket.cancelled:
                raise RuntimeError("turno cancelado na fila")
            reset = self._current.set(ticket.token)
            try:
                yield ticket.token
            finally:
                self._current.reset(reset)
        except BaseException:
            self._cancel(ticket)
            raise
        else:
            self.release(ticket.token)


QUEUE = SequentialTurnQueue()


def sequential_turn(label: str = "turno", bypass_token=None):
    return QUEUE.turn(label, bypass_token=bypass_token)


def async_sequential_turn(label: str = "turno", bypass_token=None):
    return QUEUE.async_turn(label, bypass_token=bypass_token)


def current_turn_token():
    return QUEUE.current_token()


def queue_snapshot() -> dict:
    return QUEUE.snapshot()
