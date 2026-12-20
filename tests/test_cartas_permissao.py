# -*- coding: utf-8 -*-
"""Cartas de permissão: uma vez / sempre / recusar, chat+widget."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MYRA_PERMISSIONS"] = str(
    Path(tempfile.mkdtemp()) / "permissions.json")
os.environ["MYRA_CONTEXT_CONSENT"] = str(
    Path(tempfile.mkdtemp()) / "context.json")

from tasks import context_sources, permissions  # noqa: E402
from tasks.intent_router import direct_intent, is_capability_query  # noqa: E402


def test_pedido_tela_vira_carta_nao_texto():
    assert direct_intent("você pode ver minha tela?")[0] == "screen_context"
    assert not is_capability_query("você pode ver minha tela?")


def test_uma_vez_nao_persiste():
    card = permissions.request("tela", {"type": "screen_context",
                                        "pergunta": "oi"}, origem="chat")
    decided = permissions.decide(card["id"], "uma_vez")
    assert decided["status"] == "executando"
    assert not permissions.allowed_always("tela")
    permissions.finish(card["id"], "vi a tela")
    assert permissions.get_request(card["id"])["status"] == "concluida"
    # Decidir de novo (outro lado) não executa em dobro.
    again = permissions.decide(card["id"], "sempre")
    assert again["already_decided"] and not permissions.allowed_always("tela")


def test_sempre_persiste_e_revoga():
    card = permissions.request("tela", {"type": "screen_context",
                                        "pergunta": "de novo"})
    permissions.decide(card["id"], "sempre")
    assert permissions.allowed_always("tela")
    assert context_sources.allowed("tela")  # permissão real aplicada
    permissions.finish(card["id"], "ok")
    permissions.revoke("tela")
    assert not permissions.allowed_always("tela")
    assert not context_sources.allowed("tela")


def test_recusar_nao_concede():
    card = permissions.request("microfone", {}, origem="widget")
    decided = permissions.decide(card["id"], "recusar")
    assert decided["status"] == "recusada"
    assert not permissions.allowed_always("microfone")


def test_dedupe_pendente_e_status():
    a = permissions.request("documentos", {"type": "x"})
    b = permissions.request("documentos", {"type": "x"})
    assert a["id"] == b["id"]
    st = permissions.status()
    assert any(p["id"] == "tela" for p in st["permissions"])
    assert any(c["id"] == a["id"] for c in st["pending"])
    permissions.decide(a["id"], "recusar")


def test_ui_chat_widget_configuracoes():
    root = Path(__file__).resolve().parents[1]
    desktop = (root / "src/desktop.js").read_text(encoding="utf-8")
    execution = (root / "src/execution.js").read_text(encoding="utf-8")
    panels = (root / "src/panels.js").read_text(encoding="utf-8")
    for text in (desktop, execution):
        assert "Permitir uma vez" in text and "Permitir sempre" in text
        assert "Recusar" in text and "/permissions/" in text
    assert "Revogar" in panels and "/set" in panels
