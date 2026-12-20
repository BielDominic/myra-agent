# -*- coding: utf-8 -*-
"""Latência + custo zero: orçamentos, modelo por tarefa, streaming.

Regressões do delay absurdo: system prompt com catálogo completo
(9,3 mil chars) em cada pedido, histórico sem orçamento (até
~27 mil tokens), planner com 107+ ferramentas a estourar o
num_ctx=4096, conversa simples no modelo de 8B, sem keep_alive
(cold start a cada pausa) e chamadas sequenciais desnecessárias
(planner para intenção óbvia, observer LLM para evidência
determinística, síntese para reler a hora).
"""
import os
import time
from unittest import mock

from tasks import (conversation_context as cc, engines, identity,
                   latency, local_models, model_index, simple_task)


# ------------------------------------------------ orçamento de contexto
def test_system_prompt_enxuto_mas_com_identidade():
    for lang in ("pt-BR", "en"):
        for surface in ("chat", "planner", "hey_myra", "telegram"):
            prompt = identity.system_prompt(lang, surface)
            assert len(prompt) < 3000, (lang, surface, len(prompt))
    assert "Você é a Myra" in identity.system_prompt("pt-BR", "chat")
    assert "local-first" in identity.system_prompt("pt-BR", "chat")
    # Catálogo completo continua disponível para a resposta
    # determinística de capacidades (não vai no prompt).
    assert len(identity.capabilities_text("pt-BR")) > 6000
    assert "Funções reais" in identity.capabilities_text("pt-BR")


def test_prompt_history_respeita_orcamento():
    hist = [{"role": "user" if i % 2 == 0 else "assistant",
             "content": "x" * 3900} for i in range(24)]
    out = cc.prompt_history(hist)
    assert sum(len(m["content"]) for m in out) <= cc.PROMPT_HISTORY_BUDGET_CHARS
    assert len(out) <= cc.PROMPT_HISTORY_MAX_TURNS
    # Pedido atual (último) nunca desaparece.
    hist.append({"role": "user", "content": "pergunta atual"})
    assert cc.prompt_history(hist)[-1]["content"] == "pergunta atual"


def test_context_messages_com_teto():
    msgs = cc.context_messages("r" * 3000,
                               [{"title": "t", "content": "m" * 500}] * 5)
    total = sum(len(m["content"]) for m in msgs)
    assert total <= cc.PROMPT_SUMMARY_MAX_CHARS + cc.PROMPT_MEMORIES_MAX_CHARS + 200


def test_prompt_chat_tipico_abaixo_de_1000_tokens():
    system = identity.system_prompt("pt-BR", "chat")
    hist = cc.prompt_history(
        [{"role": "user", "content": "como vai voce hoje?"}] * 6)
    total_chars = len(system) + sum(len(m["content"]) for m in hist)
    assert total_chars // 4 < 1000, total_chars


# ------------------------------------------------ modelo por tarefa
def _models():
    models = [
        {"name": "qwen2.5:3b-instruct-q5_K_M", "fonte": "ollama",
         "disponivel": True, "chat": True, "parameter_size": "3.1B",
         "quantization_level": "Q5_K_M", "tamanho_bytes": 2_300_000_000},
        {"name": "qwen3:8b", "fonte": "ollama", "disponivel": True,
         "chat": True, "parameter_size": "8.2B",
         "quantization_level": "Q4_K_M", "tamanho_bytes": 5_200_000_000},
    ]
    model_index.enrich(models, {})
    return models


def test_conversa_simples_usa_modelo_rapido_no_equilibrio():
    routed = model_index.route(_models(), "como vai voce hoje?",
                               mode="equilibrio", selected="qwen3:8b",
                               auto=True, ram_gb=16)
    assert routed["escolhido"] == "qwen2.5:3b-instruct-q5_K_M"
    assert "qwen3:8b" in routed["cadeia"]  # fallback continua lá


def test_qualidade_e_codigo_mantem_modelo_maior():
    models = _models()
    assert model_index.route(models, "como vai?", mode="qualidade",
                             auto=True, ram_gb=16)["escolhido"] == "qwen3:8b"
    assert model_index.route(
        models, "escreve uma funcao python que ordena uma lista",
        mode="equilibrio", auto=True, ram_gb=16)["escolhido"] == "qwen3:8b"
    # Automático desligado: a escolha do utilizador manda.
    assert model_index.route(models, "como vai?", mode="equilibrio",
                             selected="qwen3:8b", auto=False,
                             ram_gb=16)["escolhido"] == "qwen3:8b"


# ------------------------------------------------ keep_alive / streaming
def test_keep_alive_no_pedido_ollama():
    bodies = []

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def __iter__(self):
            return iter([b'{"message":{"content":"oi"}}\n'])

    def opener(req, timeout=None):
        import json
        bodies.append(json.loads(req.data.decode("utf-8")))
        return FakeResp()

    assert list(engines.chat_stream(
        "ollama", "qwen2.5:3b", [{"role": "user", "content": "oi"}],
        config={"num_ctx": 4096, "num_predict": 700},
        opener=opener)) == ["oi"]
    assert bodies[0]["keep_alive"] == "30m"
    assert bodies[0]["options"]["num_ctx"] == 4096
    assert engines.keep_alive({"keep_alive": "0"}) == "0"


def test_primeiro_token_streaming_sem_esperar_resposta_inteira():
    # Mock fiel: primeiro token aos 50ms, resto aos 500ms. O
    # consumidor tem de ver o primeiro token muito antes do fim.
    def gen():
        yield "Primeira frase pronta. "
        time.sleep(0.45)
        yield "Resto demorado."

    start = time.perf_counter()
    it = latency.sentences_from_chunks(gen())
    first = next(it)
    elapsed = time.perf_counter() - start
    assert first == "Primeira frase pronta."
    assert elapsed < 0.3, elapsed  # frase audível sem esperar o resto
    assert list(it) == ["Resto demorado."]


def test_split_sentences_nao_parte_decimais():
    complete, rest = latency.split_sentences("Sao 3.5 graus. E sol")
    assert complete == ["Sao 3.5 graus."]
    assert rest == "E sol"


# ------------------------------------------------ sem chamadas sequenciais
def test_intencao_direta_nao_chama_planner_llm():
    simple_task.registrar_ferramenta(
        "get_weather", lambda **k: {"status": "ok"}, "clima")
    with mock.patch.object(
            simple_task, "_llm",
            side_effect=AssertionError("LLM não devia ser chamado")):
        decisao = simple_task._decidir_proximo_passo(
            "como esta o clima em Lisboa?", [])
    assert decisao["ferramenta"] == "get_weather"


def test_observer_deterministico_sem_llm():
    obs = simple_task._observar("cria arquivo", "write_file", {},
                                {"status": "ok", "result": "criado"}, None)
    assert obs["sucesso"] is True
    assert obs["objetivo_atingido"] is None  # planner decide o resto


def test_sintese_direta_leitura_simples():
    historico = [{"ferramenta": "get_weather", "ok": True,
                  "resultado": {"status": "ok", "result": "Lisboa: 22C"}}]
    with mock.patch.object(
            simple_task, "_llm",
            side_effect=AssertionError("LLM não devia ser chamado")):
        assert simple_task._sintetizar("clima", historico) == "Lisboa: 22C"


def test_planner_prompt_dentro_do_num_ctx():
    from tasks import browser_bridge, rea_tools, structured_tools, system_tools
    for registrar in (structured_tools.registrar_todas,
                      browser_bridge.registrar_ferramentas,
                      system_tools.registrar_todas,
                      rea_tools.registrar_todas):
        registrar(simple_task.registrar_ferramenta)
    assert len(simple_task.FERRAMENTAS_DISPONIVEIS) > 80
    captured = {}

    def fake_llm(prompt, system="", **kw):
        captured.update(prompt=prompt, system=system)
        return '{"acao": "finalizar", "motivo": "x"}'

    with mock.patch.object(simple_task, "_llm", fake_llm):
        simple_task._decidir_proximo_passo(
            "cria um arquivo notas.txt com um resumo do dia", [])
    total_tokens = (len(captured["system"]) + len(captured["prompt"])) // 4
    assert total_tokens < 4096, total_tokens
    # Só um subconjunto relevante de ferramentas vai no prompt.
    seccao = captured["prompt"].split("FERRAMENTAS DISPONIVEIS:")[1]
    seccao = seccao.split("\n\n")[0]
    assert seccao.count("\n- ") + 1 <= 30


# ------------------------------------------------ cache de deteção
def test_detect_cache_no_caminho_quente():
    local_models._DETECT_CACHE.update(quando=0.0, resultado=None)
    calls = {"n": 0}
    real = local_models._detect_sem_cache

    def counting(start_service=True):
        calls["n"] += 1
        return real(start_service)

    with mock.patch.object(local_models, "_detect_sem_cache", counting):
        local_models.detect(start_service=False)
        local_models.detect(start_service=False)
        assert calls["n"] == 1
        local_models.detect(start_service=False, force=True)
        assert calls["n"] == 2
    local_models._DETECT_CACHE.update(quando=0.0, resultado=None)


# ------------------------------------------------ custo zero (padrão)
def test_padrao_e_local_e_gratis_sem_chave():
    from tasks import model_provider, user_data
    with mock.patch.dict(os.environ, {}, clear=True), \
            mock.patch.object(user_data, "load_settings", return_value={}):
        config = model_provider.runtime_config()
    assert config["provider"] in ("ollama", "local")
    assert not config.get("api_key")
    # local_only força local mesmo com provider remoto guardado.
    with mock.patch.dict(os.environ, {}, clear=True), \
            mock.patch.object(user_data, "load_settings", return_value={
                "llm_provider": "deepseek", "local_only": True}):
        assert model_provider.runtime_config()["provider"] == "ollama"


def test_instrumentacao_desligada_por_omissao():
    with mock.patch.dict(os.environ, {}, clear=True):
        latency.reset_enabled_cache()
        assert latency.enabled() is False
        timer = latency.TurnTimer("teste")
        timer.mark("primeiro_token_ms")
        assert timer.report()["total_ms"] >= 0
    latency.reset_enabled_cache()
