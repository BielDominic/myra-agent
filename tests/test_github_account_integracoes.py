# -*- coding: utf-8 -*-
"""Conta GitHub real + integrações guiadas (GitHub/Gmail mockados).

Sem token real e sem rede: opener/IMAP falsos. Cobre conectado com
repos, sem token, 401, rate-limit 403, lista vazia, paginação,
scope em falta, desconectar, e o contrato da UI de Integrações.
"""
import json
import os
import stat
from pathlib import Path
from unittest import mock

import pytest

from tasks import credentials_vault, github_account, gmail_account

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TOKEN = "ghp_token-de-teste-nao-real"


@pytest.fixture(autouse=True)
def data_dir_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("MYRA_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("GMAIL_USER", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    yield tmp_path


def opener_factory(user_status=200, repos_pages=None, scopes="repo, read:user",
                   user_headers=None, repos_status=200):
    pages = repos_pages if repos_pages is not None else [[
        {"name": "meu-projeto", "full_name": "dono/meu-projeto",
         "private": True, "language": "Python",
         "updated_at": "2026-12-01T10:00:00Z",
         "html_url": "https://github.com/dono/meu-projeto",
         "default_branch": "main"},
        {"name": "site", "full_name": "dono/site", "private": False,
         "language": "HTML", "updated_at": "2026-11-01T10:00:00Z",
         "html_url": "https://github.com/dono/site"},
    ]]
    calls = []

    def opener(url, headers, timeout):
        calls.append(url)
        assert headers["Authorization"] == "Bearer " + TOKEN
        if url.endswith("/user"):
            body = {"login": "dono", "name": "Dono",
                    "html_url": "https://github.com/dono"}
            hdrs = {"x-oauth-scopes": scopes, **(user_headers or {})}
            return user_status, hdrs, json.dumps(body).encode()
        page = 0
        if "page=2" in url:
            page = 1
        hdrs = {}
        if page + 1 < len(pages):
            hdrs["Link"] = ('<https://api.github.com/user/repos?'
                            'per_page=100&sort=updated&page=2>; rel="next"')
        return repos_status, hdrs, json.dumps(pages[page]).encode()

    opener.calls = calls
    return opener


def test_connect_valida_guarda_no_cofre_e_lista_repos(data_dir_tmp):
    result = github_account.connect(TOKEN, opener=opener_factory())
    assert result["connected"] is True
    assert result["account"]["login"] == "dono"
    assert result["repository_count"] == 2
    assert result["repositories"][0]["private"] is True
    assert result["repositories"][0]["language"] == "Python"
    assert TOKEN not in json.dumps(result)
    # Guardado fora do Git, no cofre, 0600 onde suportado.
    vault = data_dir_tmp / "credentials-vault.json"
    assert vault.is_file()
    if os.name == "posix":
        assert stat.S_IMODE(vault.stat().st_mode) == 0o600
    status = github_account.status()
    assert status["connected"] is True and status["login"] == "dono"
    assert TOKEN not in json.dumps(status)
    assert TOKEN not in json.dumps(credentials_vault.public_list())


def test_sem_token_erro_especifico():
    for fn in (lambda: github_account.connect(""),
               github_account.test, github_account.repositories):
        with pytest.raises(github_account.GitHubError) as exc:
            fn()
        assert exc.value.code == "no_token"
        assert "passo 1" in exc.value.pt and "step 1" in exc.value.en
    assert github_account.status()["connected"] is False


def test_token_invalido_401_nao_guarda():
    with pytest.raises(github_account.GitHubError) as exc:
        github_account.connect(TOKEN, opener=opener_factory(user_status=401))
    assert exc.value.code == "invalid_token"
    assert exc.value.http_status == 401
    assert github_account.status()["connected"] is False


def test_rate_limit_403_com_reset():
    opener = opener_factory(user_status=403, user_headers={
        "x-ratelimit-remaining": "0", "x-ratelimit-reset": "1767225600"})
    with pytest.raises(github_account.GitHubError) as exc:
        github_account.connect(TOKEN, opener=opener)
    assert exc.value.code == "rate_limited"
    assert exc.value.http_status == 429
    assert exc.value.reset_at.startswith("2026-01-01")
    assert exc.value.reset_at in exc.value.pt


def test_sem_scope_repo_recusa_com_acao():
    with pytest.raises(github_account.GitHubError) as exc:
        github_account.connect(
            TOKEN, opener=opener_factory(scopes="read:user"))
    assert exc.value.code == "missing_scope"
    assert "repo" in exc.value.pt
    assert github_account.status()["connected"] is False


def test_lista_vazia_e_paginacao():
    empty = github_account.connect(
        TOKEN, opener=opener_factory(repos_pages=[[]]))
    assert empty["repository_count"] == 0 and empty["repositories"] == []

    page1 = [{"name": f"r{i}", "full_name": f"dono/r{i}"} for i in range(100)]
    page2 = [{"name": "ultimo", "full_name": "dono/ultimo"}]
    opener = opener_factory(repos_pages=[page1, page2])
    result = github_account.test(opener=opener)
    assert result["repository_count"] == 101
    assert result["repositories"][-1]["name"] == "ultimo"
    assert any("page=2" in url for url in opener.calls)


def test_rede_e_desconectar():
    def offline(url, headers, timeout):
        raise OSError("sem rede")
    with pytest.raises(github_account.GitHubError) as exc:
        github_account.connect(TOKEN, opener=offline)
    assert exc.value.code == "network"

    github_account.connect(TOKEN, opener=opener_factory())
    assert github_account.disconnect()["connected"] is False
    assert github_account.status()["connected"] is False
    assert credentials_vault.get("github") is None


def test_rotas_github_e_gmail(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from tasks import routes_platform
    monkeypatch.setattr(github_account, "_default_opener", opener_factory())
    app = FastAPI()
    app.include_router(routes_platform.router)
    client = TestClient(app, raise_server_exceptions=False)

    assert client.get("/github/account").json()["connected"] is False
    r = client.post("/github/account/connect", json={"token": TOKEN})
    assert r.status_code == 200, r.text
    assert r.json()["repository_count"] == 2
    assert TOKEN not in r.text
    assert client.get("/github/account/repos").json()["repository_count"] == 2
    assert client.post("/github/account/test").json()["connected"] is True
    assert client.delete("/github/account").json()["connected"] is False
    r = client.post("/github/account/test")
    assert r.status_code == 422 and r.json()["code"] == "no_token"

    class FakeIMAP:
        def login(self, user, password):
            assert user == "voce@gmail.com" and password == "abcdefghijklmnop"
        def logout(self):
            pass
    monkeypatch.setattr(gmail_account.imaplib, "IMAP4_SSL",
                        lambda *a, **k: FakeIMAP())
    r = client.post("/integrations/gmail/connect", json={
        "email": "voce@gmail.com", "app_password": "abcd efgh ijkl mnop"})
    assert r.status_code == 200 and r.json()["connected"] is True
    assert client.get("/integrations/gmail").json()["email"] == "voce@gmail.com"
    assert client.delete("/integrations/gmail").json()["connected"] is False


def test_gmail_invalido_e_routes_email_le_cofre(monkeypatch):
    import imaplib
    class BadIMAP:
        def login(self, user, password):
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        def logout(self):
            pass
    with pytest.raises(gmail_account.GmailError) as exc:
        gmail_account.connect("voce@gmail.com", "xxxx",
                              imap_factory=lambda: BadIMAP())
    assert exc.value.code == "invalid_credentials"
    assert gmail_account.status()["connected"] is False

    class GoodIMAP:
        def login(self, user, password):
            pass
        def logout(self):
            pass
    gmail_account.connect("voce@gmail.com", "senha-de-app",
                          imap_factory=lambda: GoodIMAP())
    from tasks import routes_email
    # configure() altera estado global do modulo: guardar e repor os
    # getters anteriores (os de agent.py) para nao poluir testes
    # seguintes que dependem de monkeypatch em agent.GMAIL_*.
    previous = dict(routes_email._deps)
    routes_email.configure("", "")
    try:
        assert routes_email._gmail_user() == "voce@gmail.com"
        assert routes_email._gmail_app_password() == "senha-de-app"
    finally:
        routes_email.configure(previous["gmail_user"],
                               previous["gmail_app_password"])


def test_connectors_status_honesto_sem_conta():
    from tasks import connectors_free
    with mock.patch.object(connectors_free, "ollama_models",
                           side_effect=OSError("off")), \
            mock.patch.object(connectors_free, "docker_status",
                              return_value={"conectado": False}):
        status = connectors_free.connectors_status()
    assert status["github"]["conectado"] is False
    assert "setup_pt" in status["github"]
    assert status["gmail"]["conectado"] is False
    assert "GMAIL_USER" not in status["gmail"]["setup_pt"]


def test_local_auth_escopos_contas():
    from tasks.local_auth import required_scope
    assert required_scope("POST", "/github/account/connect") == "execute"
    assert required_scope("DELETE", "/github/account") == "execute"
    assert required_scope("POST", "/integrations/gmail/connect") == "execute"
    assert required_scope("GET", "/github/account/repos") == "read"


def test_ui_integracoes_guiadas():
    html = (SRC / "desktop.html").read_text(encoding="utf-8")
    js = (SRC / "integrations.js").read_text(encoding="utf-8")
    cred = (SRC / "credentials-ui.js").read_text(encoding="utf-8")
    i18n = (SRC / "i18n.js").read_text(encoding="utf-8")
    # GitHub: painel guiado com link de scopes, password, repos, ações.
    assert "settings/tokens/new?scopes=repo,read:user" in html
    for element_id in ("github-account-panel", "github-token",
                       "github-connect", "github-test", "github-disconnect",
                       "github-repos", "gmail-connect", "telegram-connect"):
        assert f'id="{element_id}"' in html, element_id
    assert 'id="github-token" type="password"' in html
    assert "PROJETO GIT LOCAL (NESTA MÁQUINA)" in html
    assert "myaccount.google.com/apppasswords" in html
    assert "t.me/BotFather" in html
    assert "PRONTO · SEM CONTA" in html  # YouTube honesto
    assert "Falta registo OAuth do dono" in html  # Google honesto
    for endpoint in ("/github/account/connect", "/github/account/test",
                     "/integrations/gmail/connect", "/telegram/setup/token",
                     "/telegram/setup/revoke"):
        assert endpoint in js, endpoint
    assert 'method: "POST"' in cred and 'method: "PUT"' not in cred
    assert "CONTA GITHUB" in i18n and "GITHUB ACCOUNT" in i18n
    assert "integrations.js" in html
