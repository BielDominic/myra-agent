# -*- coding: utf-8 -*-
"""Fallback automático ligável/desligável por modelo (2026-12-20).

Desativado nunca troca: erro, vazio ou recusa do modelo escolhido
não manda para outro, em chat, streaming, roteamento e Telegram
(todos passam por call/stream_with_fallback). A escolha persiste
nas configurações do usuário.
"""
import os

import pytest

from tasks import model_index as mi
from tasks import user_data


@pytest.fixture()
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("MYRA_DATA_DIR", str(tmp_path))
    return tmp_path


def _models():
    return [
        {"name": "modelo-a", "chat": True, "disponivel": True,
         "parameter_size": "8B"},
        {"name": "modelo-b", "chat": True, "disponivel": True,
         "parameter_size": "7B"},
    ]


def test_padrao_ligado_e_persiste(data_dir):
    assert mi.fallback_enabled("modelo-a") is True
    mi.set_fallback_enabled("modelo-a", False)
    assert mi.fallback_enabled("modelo-a") is False
    assert mi.fallback_enabled("modelo-b") is True
    # Persistido nas configurações, não só em memória.
    assert user_data.load_settings()["model_fallback"] == {"modelo-a": False}
    mi.set_fallback_enabled("modelo-a", True)
    assert mi.fallback_enabled("modelo-a") is True


def test_desativado_nunca_troca_por_erro_vazio_ou_recusa(data_dir):
    mi.set_fallback_enabled("modelo-a", False)
    called = []

    def fail(model):
        called.append(model)
        raise RuntimeError("sem resposta")

    text, used, _ = mi.call_with_fallback(fail, ["modelo-a", "modelo-b"],
                                          record=False)
    assert (text, used) == ("", None)
    assert called == ["modelo-a"]

    called.clear()

    def refuse(model):
        called.append(model)
        return "Desculpe, não posso ajudar com isso."

    text, used, _ = mi.call_with_fallback(refuse, ["modelo-a", "modelo-b"],
                                          record=False)
    assert used == "modelo-a" and "não posso" in text
    assert called == ["modelo-a"]


def test_desativado_nunca_troca_no_streaming(data_dir):
    mi.set_fallback_enabled("modelo-a", False)
    called = []

    def stream(model):
        called.append(model)
        yield "Desculpe, não posso ajudar com isso, de verdade mesmo."

    out = "".join(mi.stream_with_fallback(stream, ["modelo-a", "modelo-b"],
                                          record=False))
    assert "não posso" in out
    assert called == ["modelo-a"]


def test_ligado_continua_trocando(data_dir):
    def fail_then_ok(model):
        if model == "modelo-a":
            raise RuntimeError("sem resposta")
        return "resposta do b"

    text, used, notices = mi.call_with_fallback(
        fail_then_ok, ["modelo-a", "modelo-b"], record=False)
    assert (text, used) == ("resposta do b", "modelo-b")
    assert notices  # avisa a troca


def test_cadeia_para_no_modelo_desativado(data_dir):
    mi.set_fallback_enabled("modelo-b", False)
    assert mi.effective_chain(["modelo-a", "modelo-b", "modelo-c"]) == [
        "modelo-a", "modelo-b"]


def test_roteamento_respeita_modelo_escolhido_desativado(data_dir):
    models = _models()
    mi.enrich(models, {})
    mi.set_fallback_enabled("modelo-b", False)
    routed = mi.route(models, "escreve um código", selected="modelo-b",
                      auto=True)
    assert routed["cadeia"] == ["modelo-b"]
    assert mi.fallback_chain(models, "geral", "modelo-b") == ["modelo-b"]


def test_enrich_expoe_interruptor_por_modelo(data_dir):
    mi.set_fallback_enabled("modelo-a", False)
    models = _models()
    data = mi.enrich(models, {})
    by_name = {m["name"]: m for m in models}
    assert by_name["modelo-a"]["fallback_automatico"] is False
    assert by_name["modelo-b"]["fallback_automatico"] is True
    assert data["fallback_por_modelo"] == {"modelo-a": False}


def test_ui_tem_botao_nas_configuracoes_e_por_modelo():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(root, "src/desktop.html"), encoding="utf-8").read()
    js = open(os.path.join(root, "src/desktop.js"), encoding="utf-8").read()
    assert 'id="settings-model-fallback"' in html
    assert "Fallback automático do modelo selecionado" in html
    assert "/models/fallback" in js
    assert "fallback_automatico" in js
