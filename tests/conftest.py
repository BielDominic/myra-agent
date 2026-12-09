# -*- coding: utf-8 -*-
"""Isolamento de estado global entre testes.

Pausa/cancelamento (tasks.cancel_state) e o hub de execução são estado
global de processo. Sem limpar entre testes, uma tarefa pausada num
teste contaminava os seguintes conforme a ordem (3 falhas
intermitentes reproduzidas na suíte completa de 2026-12-09).
"""
import sys

import pytest

from tasks import cancel_state


def _limpar():
    cancel_state.limpar_tudo()
    agent = sys.modules.get("agent")
    hub = getattr(agent, "_hub", None) if agent is not None else None
    if hub is not None:
        hub.limpar()


@pytest.fixture(autouse=True)
def _isolar_estado_global():
    _limpar()
    yield
    _limpar()
