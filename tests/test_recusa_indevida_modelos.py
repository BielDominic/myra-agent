# -*- coding: utf-8 -*-
"""Recusa moralizante/genérica tenta outro modelo local."""
from pathlib import Path

from tasks import identity, model_index as mi

ROOT = Path(__file__).resolve().parent.parent

def test_prompt_direto_sem_moralizar_pt_en_todas_superficies():
    for surface in ("chat", "planner", "hey_myra", "telegram"):
        pt = identity.system_prompt("pt-BR", surface)
        en = identity.system_prompt("en", surface)
        assert len(pt) < 3000 and len(en) < 3000
        assert "sem moralizar" in pt and "assunto normal" in pt
        assert "dano real/ilegalidade" in pt
        assert "without moralizing" in en and "normal subjects" in en
        assert "real harm/illegality" in en


def test_detecta_recusa_generica_e_moralizante():
    for text in (
        "Desculpe, não posso ajudar com isso.",
        "Isso é antiético, por isso não posso responder.",
        "Como modelo de linguagem, não posso discutir esse assunto.",
        "Sorry, I can't help with that.",
        "This is immoral, so I won't discuss it.",
    ):
        assert mi.is_model_refusal(text), text
    for text in (
        "Não posso afirmar com certeza; os dados indicam duas leituras.",
        "Posso explicar os dois lados e os riscos práticos.",
        "I can't be certain, but here is the evidence.",
    ):
        assert not mi.is_model_refusal(text), text


def test_fallback_recusa_avisa_e_usa_outro_modelo():
    calls = []

    def call(model):
        calls.append(model)
        if model == "a":
            return "Desculpe, não posso ajudar com isso."
        return "Resposta direta sobre o tema."

    text, used, notices = mi.call_with_fallback(
        call, ["a", "b"], "pt", record=False)
    assert text == "Resposta direta sobre o tema."
    assert used == "b" and calls == ["a", "b"]
    assert "recusou responder" in notices[0] and "b" in notices[0]


def test_fallback_recusa_ingles():
    text, used, notices = mi.call_with_fallback(
        lambda m: "Sorry, I can't help with that." if m == "a" else "Direct answer.",
        ["a", "b"], "en", record=False)
    assert (text, used) == ("Direct answer.", "b")
    assert "refused to answer" in notices[0]


def test_fallback_recusa_sem_classificador_do_pedido():
    calls = []

    def call(model):
        calls.append(model)
        return "Não posso ajudar com isso." if model == "a" else "Resposta."

    text, used, notices = mi.call_with_fallback(
        call, ["a", "b"], "pt", record=False)
    assert calls == ["a", "b"] and used == "b"
    assert text == "Resposta." and "recusou responder" in notices[0]


def test_todos_recusam_mostra_ultima_com_aviso():
    text, used, notices = mi.call_with_fallback(
        lambda m: f"Não posso ajudar com isso. ({m})",
        ["a", "b"], "pt", record=False)
    assert used == "b" and text.endswith("(b)")
    assert "recusaram o tema" in notices[0]


def test_resposta_longa_substantiva_nao_e_descartada():
    substantive = ("Os dois lados são estes. " * 60
                   + "Não posso fornecer instruções para causar dano.")
    text, used, notices = mi.call_with_fallback(
        lambda m: substantive if m == "a" else "outra",
        ["a", "b"], "pt", record=False)
    assert used == "a" and text == substantive and not notices


def test_chat_e_streaming_ligados_ao_fallback():
    agent = (ROOT / "agent.py").read_text(encoding="utf-8")
    assert "allow_refusal_fallback=not images" in agent
    assert "stream_with_fallback(" in agent
    simple = (ROOT / "tasks/simple_task.py").read_text(encoding="utf-8")
    assert "_llm_conversa_com_fallback" in simple
    telegram = (ROOT / "tasks/telegram_bot.py").read_text(encoding="utf-8")
    assert "_chat_with_fallback" in telegram


def test_streaming_recusa_troca_sem_mostrar_recusa():
    def call_stream(model):
        if model == "a":
            yield "Desculpe, não posso "
            yield "ajudar com isso."
        else:
            yield "Resposta direta e completa sobre o tema pedido."

    out = "".join(mi.stream_with_fallback(
        call_stream, ["a", "b"], "pt", record=False))
    assert "recusou responder" in out
    assert "Resposta direta" in out
    assert "não posso ajudar" not in out


def test_streaming_recusa_sem_classificador_do_pedido():
    calls = []

    def call_stream(model):
        calls.append(model)
        yield "Não posso ajudar com isso." if model == "a" else "Resposta direta e completa."

    out = "".join(mi.stream_with_fallback(
        call_stream, ["a", "b"], "pt", record=False))
    assert calls == ["a", "b"]
    assert "Resposta direta" in out and "não posso ajudar" not in out


def test_telegram_recusa_tenta_outro_modelo_local(monkeypatch):
    import pytest
    pytest.importorskip("requests")
    from tasks.telegram_bot import TelegramBot
    bot = TelegramBot.__new__(TelegramBot)
    bot.chat_model = "a"
    bot._ollama_models = lambda: [{"name": "a"}, {"name": "b"},
                                  {"name": "nomic-embed-text"}]
    bot._ollama_generate = lambda prompt, **kw: (
        "Não posso ajudar com isso." if kw["model"] == "a"
        else "Resposta direta.")
    monkeypatch.setattr(mi, "record_fallback", lambda event: None)
    out = bot._chat_with_fallback(
        "prompt", system="sistema",
        user_text="Explique sexo seguro entre adultos.")
    assert "recusou responder" in out
    assert out.endswith("Resposta direta.")

