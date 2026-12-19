# -*- coding: utf-8 -*-
"""0.26.42: índice por modelo + fallback automático com aviso."""
from tasks import model_index as mi

MODELS = [
    {"name": "qwen2.5-coder:7b", "fonte": "ollama", "disponivel": True,
     "chat": True, "visao": False, "parameter_size": "7B",
     "quantization_level": "Q4_K_M", "tamanho_bytes": 4_700_000_000,
     "context_length": 32768},
    {"name": "llama3.2:3b-instruct-q8_0", "fonte": "ollama",
     "disponivel": True, "chat": True, "visao": False,
     "parameter_size": "3B", "quantization_level": "Q8_0",
     "tamanho_bytes": 3_400_000_000, "context_length": 131072},
    {"name": "llava:13b", "fonte": "ollama", "disponivel": True,
     "chat": True, "visao": True, "parameter_size": "13B",
     "quantization_level": "Q4_0", "tamanho_bytes": 8_000_000_000},
    {"name": "nomic-embed-text", "fonte": "ollama", "disponivel": True,
     "chat": False, "tipo": "embedding", "visao": False},
    {"name": "modelo-misterioso", "fonte": "gguf", "disponivel": False,
     "chat": True, "visao": False},
]


def _enriched():
    models = [dict(m) for m in MODELS]
    result = mi.enrich(models, {"qwen2.5-coder:7b":
                                {"quality": 1.0, "avg_latency_ms": 900}})
    return models, result


def test_indice_transparente_sem_inventar():
    models, _ = _enriched()
    coder = models[0]["indice"]
    assert coder["nota_geral"] is not None and coder["benchmark_local"]
    assert "benchmark_local" in coder["fontes"]
    assert coder["habilidades"]["codigo"] > coder["habilidades"]["visao"]
    mystery = models[4]["indice"]
    assert mystery["nota_geral"] is None  # sem dados, sem número fingido
    assert mystery["confianca"] == "baixa"
    embed = models[3]["indice"]
    assert embed["nota_geral"] is None and "Não conversa" in embed["fraquezas_pt"]


def test_menos_contexto_pode_vencer_em_codigo():
    models, result = _enriched()
    # llama tem 4x contexto, mas o coder ganha em código.
    assert result["recomendacoes"]["codigo"] == "qwen2.5-coder:7b"
    assert result["recomendacoes"]["contexto_longo"] == "llama3.2:3b-instruct-q8_0"
    assert result["recomendacoes"]["visao"] == "llava:13b"


def test_fallback_chain_selecionado_primeiro_compativel():
    models, _ = _enriched()
    chain = mi.fallback_chain(models, "conversa", "llama3.2:3b-instruct-q8_0")
    assert chain[0] == "llama3.2:3b-instruct-q8_0"
    assert "nomic-embed-text" not in chain
    assert "modelo-misterioso" not in chain  # indisponível fora
    vision = mi.fallback_chain(models, "visao", "qwen2.5-coder:7b")
    assert vision == ["llava:13b"]  # selecionado incompatível não entra


def test_fallback_avisa_e_nao_repete_acao():
    calls = []
    def call(model):
        calls.append(model)
        if model == "a":
            raise TimeoutError("sem resposta")
        return "resposta de " + model
    text, used, notices = mi.call_with_fallback(call, ["a", "b"], "pt")
    assert text == "resposta de b" and used == "b"
    assert notices and "não respondeu" in notices[0] and "b" in notices[0]
    assert calls == ["a", "b"]  # cada modelo uma vez, sem repetir


def test_fallback_vazio_e_ingles():
    text, used, notices = mi.call_with_fallback(
        lambda m: "" if m == "a" else "hello", ["a", "b"], "en")
    assert used == "b" and "did not respond" in notices[0]
    text, used, _ = mi.call_with_fallback(lambda m: "", ["a"], "pt")
    assert text == "" and used is None


def test_benchmark_todos_cache_selo_e_criterios(tmp_path, monkeypatch):
    from tasks import benchmarks as bench
    monkeypatch.setenv("MYRA_BENCHMARKS_DB", str(tmp_path / "b.sqlite3"))
    answers = {"42": "42", "bom dia": "good morning", "soma(a,b)": "def soma(a,b):\n return a+b",
               "len(": "3", "JSON": '{"ferramenta":"abrir","alvo":"google"}',
               "ferramenta certa": "tocar_musica", "secreta": "girassol-azul",
               "cor dominante": "vermelho"}
    def runner(target, case):
        text = next(v for k, v in answers.items() if k in case["input"])
        return {"text": text, "usage": {}}
    models = [dict(m) for m in MODELS]
    out = bench.test_all_downloaded(models=models, runner=runner)
    tested = {r["model"] for r in out["results"]}
    assert tested == {"qwen2.5-coder:7b", "llama3.2:3b-instruct-q8_0", "llava:13b"}
    skipped = {s["model"]: s["motivo_pt"] for s in out["skipped"]}
    assert "Embedding" in skipped["nomic-embed-text"]
    assert "motor fechado" in skipped["modelo-misterioso"]
    vision = next(r for r in out["results"] if r["model"] == "llava:13b")
    assert vision["categorias"]["visao"] == 1.0 and vision["suite"] == bench.SUITE_VERSION
    coder = next(r for r in out["results"] if r["model"] == "qwen2.5-coder:7b")
    assert "visao" not in coder["categorias"]  # sem visão, sem teste fingido
    # cache: segunda vez não chama o runner
    out2 = bench.test_all_downloaded(models=models, runner=lambda t, c: (_ for _ in ()).throw(AssertionError("cache")))
    assert all(r.get("cache") for r in out2["results"])
    # selo testado + habilidade testada substitui estimativa; critérios visíveis
    enriched, _ = None, None
    models2 = [dict(m) for m in MODELS]
    mi.enrich(models2, bench.latest_by_model())
    idx = models2[0]["indice"]
    assert idx["selo"] == "testado" and idx["habilidades"]["codigo"] == 100
    assert idx["criterios_pt"] and "mesma bateria" in idx["criterios_pt"][0]
    assert models2[4]["indice"]["selo"] == "estimado"


def test_roteamento_por_tarefa_e_modos():
    models, _ = _enriched()
    code = mi.route(models, "corrige este bug em python", mode="qualidade")
    assert code["tarefa"] == "codigo" and code["escolhido"] == "qwen2.5-coder:7b"
    vision = mi.route(models, "o que é isto?", has_image=True)
    assert vision["escolhido"] == "llava:13b"
    manual = mi.route(models, "corrige este bug", auto=False,
                      selected="llama3.2:3b-instruct-q8_0")
    assert manual["cadeia"][0] == "llama3.2:3b-instruct-q8_0"
    fast = mi.route(models, "oi", mode="velocidade")
    assert fast["modo"] == "velocidade" and fast["cadeia"]


def test_aviso_memoria_e_modelo_pesado_cai():
    big = {"name": "huge:70b", "disponivel": True, "chat": True,
           "parameter_size": "70B", "tamanho_bytes": 40_000_000_000}
    warn = mi.memory_warning(big, ram_gb=16)
    assert warn["nivel"] == "nao_cabe" and "16" in warn["pt"]
    models, _ = _enriched(); models.append(dict(big))
    mi.enrich(models, {})
    routed = mi.route(models, "oi", ram_gb=16)
    assert routed["cadeia"][-1] == "huge:70b"


def test_historico_fallback_regista():
    import tempfile, pathlib
    path = pathlib.Path(tempfile.mkdtemp()) / "hist.json"
    mi.record_fallback({"de": "a", "para": "b", "tarefa": "codigo"}, path)
    hist = mi.fallback_history(path)
    assert hist["total"] == 1
    assert hist["por_modelo"]["a"]["falhou"] == 1
    assert hist["por_modelo"]["b"]["assumiu"] == 1
