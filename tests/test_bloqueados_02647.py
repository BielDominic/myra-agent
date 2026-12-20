# -*- coding: utf-8 -*-
"""Bloqueados do bloco local: ponte, WhatsApp, resumo, ComfyUI, Ollama."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_ponte_revogar_e_poll():
    from tasks.device_bridge import DeviceBridge
    b = DeviceBridge(persistir=False)
    codigo = b.gerar_codigo("MacBook", ["clipboard"])["codigo"]
    par = b.parear(codigo)
    assert par["ok"]
    assert b.enviar_para(par["device_id"],
                         {"tipo": "clipboard_text", "texto": "oi"})["ok"]
    assert not b.enviar_para(par["device_id"], {"tipo": "key"})["ok"]
    busca = b.buscar(par["device_id"], par["token"])
    assert busca["ok"] and len(busca["eventos"]) == 1
    assert b.revogar(par["device_id"])
    assert not b.buscar(par["device_id"], par["token"])["ok"]


def test_resumo_disparo_automatico_na_plataforma():
    js = open("src/daily-briefing.js", encoding="utf-8").read()
    assert "checkDue(false)" in js and "60000" in js
    assert "if (isWidget) return" in js  # widget nunca


def test_ollama_url_da_engrenagem_no_chat(monkeypatch):
    monkeypatch.setenv("MYRA_OLLAMA_URL", "http://192.168.1.50:11434")
    from tasks import simple_task
    assert simple_task._ollama_url() == \
        "http://192.168.1.50:11434/api/generate"


def test_comfy_workflow_real_sem_503_fixo():
    fonte = open("tasks/routes_platform.py", encoding="utf-8").read()
    assert "nenhum workflow de geração está" not in fonte
    assert "CheckpointLoaderSimple" in fonte and "/prompt" in fonte
    assert "VAEEncode" in fonte  # edição img2img


def test_plugin_testar_sonda_real():
    fonte = open("tasks/plugin_installer.py", encoding="utf-8").read()
    assert "sondas" in fonte and "wikipedia_summary" in fonte


def test_whatsapp_contatos_guardados_e_ui():
    rotas = open("tasks/routes_voice_devices.py", encoding="utf-8").read()
    assert "/whatsapp-voice/contacts" in rotas
    assert "contatos_guardados()" in rotas
    assert os.path.exists("src/voice-devices.js")
    assert os.path.exists("scripts/myra-device-agent.py")
