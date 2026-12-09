# -*- coding: utf-8 -*-
"""Hardening Telegram/iOS: bot do próprio usuário, allowlist só do dono,
terceiros ignorados, token nunca em log/resposta, pareamento com expiração
e limite de tentativas, token remoto com escopo mínimo.

Sem contas reais: HTTP falso, dados em diretório temporário.
"""
import json
import os
import re
import time
from pathlib import Path
from unittest import mock

import pytest
import requests

from tasks import remote_access, telegram_setup
from tasks.telegram_bot import TelegramBot

TOKEN = "123456789:AAEexemploDeTokenDoBotFather123456"
REPO = Path(__file__).resolve().parent.parent


@pytest.fixture()
def dados(tmp_path, monkeypatch):
    monkeypatch.setenv("MYRA_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("MYRA_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("MYRA_TELEGRAM_ALLOWED_CHAT_IDS", raising=False)
    return tmp_path


def _salvar():
    resultado = telegram_setup.salvar_token(TOKEN, lambda t: "minha_myra_bot")
    assert resultado["status"] == "ok"
    return resultado


def _errado(codigo):
    return "000000" if codigo != "000000" else "111111"


# ---------------------------------------------------------------- pareamento

def test_codigo_expirado_nao_pareia_e_e_descartado(dados):
    codigo = _salvar()["codigo_pareamento"]
    arquivo = telegram_setup._path()
    data = json.loads(arquivo.read_text())
    data["pair"]["expira_em"] = time.time() - 1
    arquivo.write_text(json.dumps(data))
    assert telegram_setup.tentar_parear("111", codigo) is False
    assert telegram_setup.status()["pareamento_pendente"] is False
    assert "pair" not in json.loads(arquivo.read_text())


def test_brute_force_queima_codigo_apos_limite(dados):
    codigo = _salvar()["codigo_pareamento"]
    for _ in range(telegram_setup.PAIR_MAX_TENTATIVAS):
        assert telegram_setup.tentar_parear("999", _errado(codigo)) is False
    # Mesmo o código certo não vale mais; dono precisa gerar outro.
    assert telegram_setup.tentar_parear("111", codigo) is False
    assert telegram_setup.config()["allowed_chat_ids"] == set()
    novo = telegram_setup.novo_codigo_pareamento()["codigo_pareamento"]
    assert telegram_setup.tentar_parear("111", novo) is True


def test_texto_comum_de_terceiro_nao_queima_tentativas(dados):
    codigo = _salvar()["codigo_pareamento"]
    for texto in ("oi", "/help", "/start", "quero usar", "12345", "1234567"):
        assert telegram_setup.tentar_parear("999", texto) is False
    assert telegram_setup.tentar_parear("111", codigo) is True


def test_pareamento_em_grupo_e_recusado(dados):
    codigo = _salvar()["codigo_pareamento"]
    assert telegram_setup.tentar_parear("-100123456", codigo) is False
    assert telegram_setup.config()["allowed_chat_ids"] == set()
    # Código continua válido para a conta privada do dono.
    assert telegram_setup.tentar_parear("111", codigo) is True


def test_codigo_guardado_so_como_hash(dados):
    codigo = _salvar()["codigo_pareamento"]
    bruto = telegram_setup._path().read_text()
    assert codigo not in bruto
    assert json.loads(bruto)["pair"]["hash"]


# ------------------------------------------------------- token local / env

def test_allowlist_de_ambiente_nao_vale_para_bot_local(dados, monkeypatch):
    monkeypatch.setenv("MYRA_TELEGRAM_ALLOWED_CHAT_IDS", "999")
    _salvar()  # token local, ainda sem pareamento
    cfg = telegram_setup.config()
    assert cfg["fonte"] == "local"
    assert cfg["allowed_chat_ids"] == set()  # ninguém entra antes de parear


def test_revogar_bloqueia_token_legado_de_ambiente(dados, monkeypatch):
    monkeypatch.setenv("MYRA_TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("MYRA_TELEGRAM_ALLOWED_CHAT_IDS", "111")
    assert telegram_setup.config()["allowed_chat_ids"] == {"111"}
    telegram_setup.revogar()
    cfg = telegram_setup.config()
    assert cfg["token"] == "" and cfg["allowed_chat_ids"] == set()
    assert telegram_setup.status()["configurado"] is False
    # Salvar de novo pelo assistente reativa normalmente.
    _salvar()
    assert telegram_setup.status()["configurado"] is True


def test_token_nunca_em_status_ou_respostas(dados):
    resultado = _salvar()
    assert TOKEN not in str(resultado)
    assert TOKEN not in str(telegram_setup.status())
    assert TOKEN not in str(telegram_setup.novo_codigo_pareamento())
    assert TOKEN not in str(telegram_setup.revogar())


# ---------------------------------------------------------------- bot

class _Resp:
    def __init__(self, payload=None, erro=None):
        self._payload = payload or {"ok": True, "result": {"username": "bot"}}
        self._erro = erro

    def raise_for_status(self):
        if self._erro:
            raise self._erro

    def json(self):
        return self._payload


class _HTTP:
    def __init__(self, erro=None):
        self.calls = []
        self.erro = erro

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        return _Resp(erro=self.erro)

    def post(self, url, json=None, data=None, files=None, timeout=None):
        self.calls.append(url)
        return _Resp(erro=self.erro)


def _update(chat, texto, remetente=None):
    msg = {"chat": chat, "text": texto}
    if remetente is not None:
        msg["from"] = {"id": remetente}
    return {"message": msg}


def test_grupo_e_remetente_divergente_ignorados_mesmo_na_allowlist():
    http = _HTTP()
    bot = TelegramBot(token=TOKEN, allowed_chat_ids={"111", "-100"}, http=http)
    bot.handle_update(_update({"id": -100, "type": "supergroup"}, "/help", 111))
    bot.handle_update(_update({"id": 111, "type": "private"}, "/help", 999))
    bot.handle_update({"callback_query": {
        "id": "1", "data": "model:x", "from": {"id": 999},
        "message": {"chat": {"id": 111, "type": "private"}}}})
    assert http.calls == []


def test_edited_message_nao_reexecuta_comando():
    http = _HTTP()
    bot = TelegramBot(token=TOKEN, allowed_chat_ids={"111"}, http=http)
    bot.handle_update({"edited_message": {
        "chat": {"id": 111, "type": "private"}, "text": "/help"}})
    assert http.calls == []


def test_terceiro_sem_codigo_nao_recebe_resposta(dados):
    _salvar()
    http = _HTTP()
    bot = TelegramBot(token=TOKEN, allowed_chat_ids=set(), http=http)
    for texto in ("/help", "/task apaga tudo", "oi", "000000"):
        bot.handle_update(_update({"id": 999, "type": "private"}, texto, 999))
    assert http.calls == []
    assert bot.allowed_chat_ids == set()


def test_erro_http_nao_vaza_token_na_excecao_nem_no_status():
    resposta = mock.Mock(status_code=401)
    erro = requests.exceptions.HTTPError(
        f"401 Client Error for url: https://api.telegram.org/bot{TOKEN}/getMe",
        response=resposta)
    bot = TelegramBot(token=TOKEN, allowed_chat_ids={"111"}, http=_HTTP(erro))
    with pytest.raises(RuntimeError) as exc:
        bot.test_connection()
    assert TOKEN not in str(exc.value)
    bot._last_error = f"polling: falhou com {TOKEN}"
    assert TOKEN not in str(bot.status())


def test_test_connection_nao_troca_token_em_uso():
    http = _HTTP()
    bot = TelegramBot(token=TOKEN, allowed_chat_ids=set(), http=http)
    outro = "987654321:BBFoutroTokenDoBotFather1234567890"
    assert bot.test_connection(outro) == "bot"
    assert bot.token == TOKEN
    assert outro in http.calls[0]  # candidato só na chamada de teste


def test_urls_remotas_exigem_https_ou_loopback():
    bot = TelegramBot(token=TOKEN, allowed_chat_ids=set(), http=_HTTP(),
                      agent_url="http://192.168.1.10:8000",
                      api_base="http://api.telegram.org")
    assert bot.agent_url == "http://127.0.0.1:8000"
    assert bot.api_base == "https://api.telegram.org"
    ok = TelegramBot(token=TOKEN, allowed_chat_ids=set(), http=_HTTP(),
                     agent_url="https://pc.tailnet.ts.net",
                     api_base="https://api.telegram.org")
    assert ok.agent_url == "https://pc.tailnet.ts.net"


# ------------------------------------------------------------ remote / iOS

def test_tailscale_nao_expoe_nome_sem_conexao_nem_peers(monkeypatch):
    monkeypatch.setattr(remote_access.shutil, "which", lambda _n: "tailscale")
    payload = {"BackendState": "NeedsLogin<script>",
               "Self": {"HostName": "pc-do-dono", "TailscaleIPs": []},
               "Peer": {"k": {"HostName": "outro", "TailscaleIPs": ["100.1.1.1"]}}}
    monkeypatch.setattr(remote_access.subprocess, "run", lambda *a, **k:
                        mock.Mock(returncode=0, stdout=json.dumps(payload)))
    resultado = remote_access.tailscale_status()
    assert resultado["connected"] is False
    assert resultado["device_name"] is None
    assert "pc-do-dono" not in str(resultado)
    assert "outro" not in str(resultado)
    assert "<" not in resultado["message"]
    assert resultado["api_exposed"] is False


def test_token_remoto_escopo_minimo_e_comparacao_constante(monkeypatch):
    from fastapi import HTTPException
    from tasks.remote_api_auth import validar_token_remoto

    monkeypatch.delenv("MYRA_REMOTE_API_TOKEN", raising=False)
    with pytest.raises(HTTPException) as exc:  # sem token configurado: 503
        validar_token_remoto("Bearer qualquer")
    assert exc.value.status_code == 503

    monkeypatch.setenv("MYRA_REMOTE_API_TOKEN", "segredo-de-teste")
    assert validar_token_remoto("Bearer segredo-de-teste") is True
    for header in (None, "", "segredo-de-teste", "Bearer errado",
                   "Basic segredo-de-teste"):
        with pytest.raises(HTTPException) as exc:
            validar_token_remoto(header)
        assert exc.value.status_code == 401
        assert "segredo-de-teste" not in str(exc.value.detail)

    fonte = (REPO / "tasks" / "remote_api_auth.py").read_text()
    assert "hmac.compare_digest" in fonte
    # Escopo: só status/task/cancel sob /remote/v1, todos autenticados.
    agent = (REPO / "agent.py").read_text()
    rotas = re.findall(r'@app\.(?:get|post)\("(/remote/v1/[^"]+)"\)', agent)
    assert sorted(rotas) == ["/remote/v1/cancel", "/remote/v1/status",
                             "/remote/v1/task"]
    assert agent.count("Depends(_require_remote_api)") >= 3


def test_ios_token_keychain_https_e_revogacao():
    swift = (REPO / "clients/mobile-ios/MyraMobile/RemoteAPI.swift").read_text()
    assert "kSecAttrAccessibleWhenUnlockedThisDeviceOnly" in swift
    assert "kSecAttrSynchronizable" in swift  # não sincroniza via iCloud
    assert "components.user == nil" in swift  # sem credencial embutida na URL
    assert "components.password == nil" in swift
    assert "insecureRemoteURL" in swift  # HTTP só loopback
    assert "func disconnect()" in swift and "SecItemDelete" in swift
    assert "NoRedirectDelegate" in swift  # Bearer não segue redirect
    assert "UserDefaults" in swift and "bearer-token" in swift
    # Token nunca vai para UserDefaults nem para query string.
    assert not re.search(r"UserDefaults[^\n]*token", swift, re.I)
    assert "?token" not in swift and "token=" not in swift
    view = (REPO / "clients/mobile-ios/MyraMobile/ContentView.swift").read_text()
    assert "SecureField" in view and "disconnect()" in view
