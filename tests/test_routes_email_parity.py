# -*- coding: utf-8 -*-
"""Paridade da extração das rotas de e-mail para tasks/routes_email.py.

Sem rede: credenciais limpas ou IMAP falso. Garante caminhos/métodos/
ordem de registo, modelos, aliases em agent.py (confirm_and_execute),
getters de credenciais que leem agent.GMAIL_* atuais (monkeypatch) e
middleware de autenticação global intacto.
"""
from __future__ import annotations

import time

import agent
from tasks import routes_email

EMAIL_ROUTES = [
    ("POST", "/email_list"),
    ("POST", "/email_read"),
    ("POST", "/email_send"),
    ("POST", "/email_mark_read"),
    ("POST", "/email_mark_unread"),
    ("POST", "/email_move"),
    ("POST", "/email_delete"),
    ("POST", "/email_search"),
    ("POST", "/email_reply"),
    ("POST", "/email_delete_by_search"),
]


def _expanded_routes(routes):
    expanded = []
    for route in routes:
        original = getattr(route, "original_router", None)
        if original is not None:  # FastAPI novo: include_router preguiçoso
            expanded.extend(_expanded_routes(original.routes))
            continue
        for method in sorted(getattr(route, "methods", None) or []):
            expanded.append((method, route.path))
    return expanded


def test_email_routes_paths_methods_and_order():
    routes = _expanded_routes(agent.app.routes)
    assert [r for r in routes if r[1].startswith("/email_")] == EMAIL_ROUTES
    # Vizinhos originais: bloco principal e rota tardia nas mesmas posições.
    paths = [path for _, path in routes]
    assert paths[paths.index("/email_list") - 1] == "/confirm_and_execute"
    assert paths[paths.index("/email_reply") + 1] == "/get_current_time"
    assert paths[paths.index("/email_delete_by_search") - 1] == "/search_in_files"
    assert paths[paths.index("/email_delete_by_search") + 1] == "/pc_move_mouse"
    # Sem duplicados método+caminho.
    assert len(routes) == len(set(routes))


def test_aliases_in_agent_are_the_router_objects():
    for name in ("email_list", "email_read", "email_send", "email_mark_read",
                 "email_mark_unread", "email_move", "email_delete",
                 "email_search", "email_reply", "email_delete_by_search",
                 "_conectar_imap", "_get_trash_folder", "_decodificar",
                 "EmailList", "EmailRead", "EmailSend", "EmailMark",
                 "EmailMove", "EmailDelete", "EmailSearch",
                 "EmailDeleteBySearch", "EmailReply"):
        assert getattr(agent, name) is getattr(routes_email, name), name


def test_email_models_defaults_and_required():
    assert agent.EmailList().model_dump() == {"quantidade": 5, "pasta": "INBOX"}
    assert agent.EmailRead().model_dump() == {"indice": 0, "pasta": "INBOX"}
    assert agent.EmailMark().model_dump() == {"indice": 0, "pasta": "INBOX"}
    assert agent.EmailMove().model_dump() == {
        "indice": 0, "pasta_origem": "INBOX", "pasta_destino": "[Gmail]/Trash"}
    assert agent.EmailDelete().model_dump() == {"indice": 0, "pasta": "INBOX"}
    assert agent.EmailSearch(termo="x").model_dump() == {
        "termo": "x", "pasta": "INBOX", "quantidade": 10}
    assert agent.EmailDeleteBySearch(termo="x").model_dump() == {
        "termo": "x", "pasta": "INBOX", "limite": 50}
    assert agent.EmailReply(corpo="oi").model_dump() == {
        "indice": 0, "pasta": "INBOX", "corpo": "oi"}
    assert agent.EmailSend(para="a@b.c", assunto="s", corpo="c").model_dump() == {
        "para": "a@b.c", "assunto": "s", "corpo": "c"}


def test_no_credentials_same_error(monkeypatch):
    monkeypatch.setattr(agent, "GMAIL_USER", "")
    monkeypatch.setattr(agent, "GMAIL_APP_PASSWORD", "")
    result = agent.email_list(agent.EmailList())
    assert result == {
        "status": "erro",
        "result": "Erro: Exception: GMAIL_USER ou GMAIL_APP_PASSWORD "
                  "nao configurados",
    }


def test_credentials_read_current_agent_values(monkeypatch):
    # Monkeypatch em agent.GMAIL_* tem de valer sem novo configure().
    monkeypatch.setattr(agent, "GMAIL_USER", "utilizador@exemplo.invalid")
    monkeypatch.setattr(agent, "GMAIL_APP_PASSWORD", "senha-de-teste")
    captured = {}

    class FakeIMAP:
        def __init__(self, host, port):
            captured["host_port"] = (host, port)

        def login(self, user, password):
            captured["login"] = (user, password)

    monkeypatch.setattr(routes_email.imaplib, "IMAP4_SSL", FakeIMAP)
    mail = routes_email._conectar_imap()
    assert isinstance(mail, FakeIMAP)
    assert captured == {
        "host_port": ("imap.gmail.com", 993),
        "login": ("utilizador@exemplo.invalid", "senha-de-teste"),
    }


def test_confirm_and_execute_still_calls_email_functions(monkeypatch):
    calls = []
    monkeypatch.setattr(
        agent, "email_send",
        lambda data: calls.append(data) or {"status": "ok", "result": "fake"})
    monkeypatch.setattr(agent, "pending_confirmation", {
        "acao": "email_send", "detalhes": "", "timestamp": time.time(),
        "confirmada": True, "acao_pendente": "email_send",
        "parametros": {"para": "a@b.c", "assunto": "s", "corpo": "c"},
    })
    assert agent.confirm_and_execute() == {"status": "ok", "result": "fake"}
    assert len(calls) == 1
    assert isinstance(calls[0], routes_email.EmailSend)
    assert calls[0].para == "a@b.c"
    assert agent.pending_confirmation is None


def test_global_auth_middleware_intact():
    names = [m.cls.__name__ for m in agent.app.user_middleware]
    assert "LocalAuthMiddleware" in names
