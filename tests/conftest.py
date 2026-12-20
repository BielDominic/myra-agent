# -*- coding: utf-8 -*-
"""Isolamento de estado global entre testes.

Pausa/cancelamento (tasks.cancel_state) e o hub de execução são estado
global de processo. Sem limpar entre testes, uma tarefa pausada num
teste contaminava os seguintes conforme a ordem (3 falhas
intermitentes reproduzidas na suíte completa de 2026-12-09).

Ambiente: vários testes (sobretudo funções planas, que só o pytest
corre — o unittest ignora-as) alteram/apagam variáveis MYRA_* sem
restaurar o valor anterior. Exemplo real (auditoria Windows
2026-12-12): test_bloqueio_fluxo_instalacao apagava MYRA_LOCAL_TOKEN
no fim; todos os testes seguintes que usam o token de teste passavam
a receber 401 (337 falhas no pytest completo, suite unittest quase
verde porque não corre funções planas). O mesmo padrão apagava
MYRA_DATA_DIR e partia o daily briefing. Por isso cada teste corre
com um snapshot do ambiente restaurado no fim, seja qual for a ordem.
"""
import os
import sys

import pytest

from tasks import cancel_state

# Mesmo padrão de tests/__init__.py, garantido também quando o pytest
# importa os módulos sem passar pelo pacote tests primeiro.
os.environ.setdefault("MYRA_AUTH_MODE", "enforce")
os.environ.setdefault("MYRA_LOCAL_TOKEN", "test-local-token-for-unittest-only")


def _limpar():
    cancel_state.limpar_tudo()
    agent = sys.modules.get("agent")
    hub = getattr(agent, "_hub", None) if agent is not None else None
    if hub is not None:
        hub.limpar()


@pytest.fixture(autouse=True)
def _isolar_estado_global():
    ambiente = dict(os.environ)
    _limpar()
    yield
    _limpar()
    # Restaura o ambiente exatamente como estava antes do teste
    # (setUpClass corre antes desta fixture, por isso o ambiente de
    # classe é preservado entre testes da mesma classe).
    for chave in list(os.environ):
        if chave not in ambiente:
            del os.environ[chave]
    os.environ.update(ambiente)
