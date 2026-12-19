# -*- coding: utf-8 -*-
"""Benchmarks locais reais (bloco 0.26.39).

Compara modelos/configurações INSTALADOS nos motores locais
(Ollama/LM Studio/llama.cpp/OpenAI-compatível) num conjunto de casos:
qualidade (contém o esperado), latência medida, tokens (do motor
quando ele os reporta; senão estimativa rotulada), custo (0 — local;
eletricidade não incluída) e energia SÓ quando há sensor real legível
(Intel RAPL em /sys/class/powercap). Sem sensor, o campo diz
"não mensurável" — nunca um número inventado.

Resultados ficam guardados localmente para comparar depois.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from tasks import engines as _engines
from tasks import traces as _traces
from tasks import user_data as _user_data

DEFAULT_CASES = [
    {"input": "Quanto é 17 + 25? Responde só o número.",
     "expected_contains": ["42"]},
    {"input": "Qual é a capital de Portugal? Responde só o nome.",
     "expected_contains": ["Lisboa"]},
    {"input": "Traduz 'bom dia' para inglês. Responde só a tradução.",
     "expected_contains": ["good morning"]},
]


def _path() -> Path:
    configured = os.environ.get("MYRA_BENCHMARKS_DB", "").strip()
    if configured:
        return Path(configured).expanduser()
    return _user_data.data_dir() / "benchmarks.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE IF NOT EXISTS runs("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at REAL NOT NULL,"
        "cases INTEGER NOT NULL, results_json TEXT NOT NULL)")
    return conn


def _energy_uj() -> int | None:
    """Energia acumulada do package via RAPL, se o sensor for legível."""
    roots = [Path("/sys/class/powercap")]
    for root in roots:
        if not root.is_dir():
            continue
        for candidate in sorted(root.glob("intel-rapl:*/energy_uj")):
            try:
                return int(candidate.read_text().strip())
            except (OSError, ValueError):
                continue
    return None


def energy_status() -> dict:
    value = _energy_uj()
    return {"measurable": value is not None,
            "source": "intel-rapl" if value is not None else None,
            "note_pt": ("Sensor RAPL legível: energia medida em joules."
                        if value is not None else
                        "Não mensurável neste computador (sem sensor de "
                        "energia legível). Não inventamos um número."),
            "note_en": ("Readable RAPL sensor: energy measured in joules."
                        if value is not None else
                        "Not measurable on this computer (no readable "
                        "energy sensor). We do not invent a number.")}


def installed_targets() -> list[dict]:
    """Alvos reais: modelos que um motor local serve agora."""
    return _engines.detect_engines(start_service=False)["available_models"]


def run_benchmark(targets=None, cases=None, runner=None) -> dict:
    """Corre os casos em cada alvo e guarda o resultado.

    ``targets``: [{"engine":..., "model"/"name":..., "config":{...}}].
    Sem alvos, usa os modelos instalados detetados; sem nenhum modelo,
    devolve erro honesto em vez de uma tabela fictícia.
    ``runner(target, case) -> {"text":..., "usage":{...}}`` é injetável
    para testes; por omissão fala com o motor real.
    """
    cases = list(cases or DEFAULT_CASES)
    if not cases:
        raise ValueError("conjunto de casos vazio / empty case set")
    if targets is None:
        targets = [{"engine": t["engine"], "model": t["name"]}
                   for t in installed_targets()]
    targets = [dict(t) for t in targets]
    if not targets:
        return {"status": "erro", "results": [],
                "message_pt": "Nenhum modelo local a responder. Abra o "
                              "Ollama/LM Studio/llama-server com um modelo "
                              "e tente de novo.",
                "message_en": "No local model responding. Open "
                              "Ollama/LM Studio/llama-server with a model "
                              "and try again."}
    run = runner or _real_runner
    results = []
    for target in targets:
        model = target.get("model") or target.get("name") or ""
        engine = target.get("engine") or "ollama"
        config = target.get("config") or {}
        energy_before = _energy_uj()
        details, quality_total, latencies = [], 0.0, []
        tokens_reported, tokens_estimated = 0, 0
        errors = 0
        for case in cases:
            started = time.perf_counter()
            try:
                reply = run({"engine": engine, "model": model,
                             "config": config}, case)
                text = str(reply.get("text") or "")
                usage = reply.get("usage") or {}
                error = None
            except Exception as exc:
                text, usage = "", {}
                error = f"{type(exc).__name__}: {exc}"
                errors += 1
            latency_ms = (time.perf_counter() - started) * 1000
            latencies.append(latency_ms)
            score = _traces._score_output(text, case) if not error else 0.0
            quality_total += score
            completion = usage.get("completion_tokens")
            if completion:
                tokens_reported += int(completion)
            else:
                tokens_estimated += max(1, len(text) // 4) if text else 0
            details.append({"input": str(case.get("input") or "")[:200],
                            "output": text[:300], "score": score,
                            "latency_ms": round(latency_ms, 1),
                            "error": error})
        energy_after = _energy_uj()
        if energy_before is not None and energy_after is not None \
                and energy_after >= energy_before:
            energy = {"joules": round((energy_after - energy_before) / 1e6, 3),
                      "source": "intel-rapl"}
        else:
            energy = {"joules": None, "source": None,
                      "label_pt": "não mensurável",
                      "label_en": "not measurable"}
        results.append({
            "engine": engine, "model": model, "config": config,
            "quality": quality_total / len(cases),
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1),
            "total_latency_ms": round(sum(latencies), 1),
            "completion_tokens": tokens_reported or None,
            "completion_tokens_estimated": tokens_estimated or None,
            "cost": {"amount": 0, "currency": None,
                     "label_pt": "0 (local; eletricidade não incluída)",
                     "label_en": "0 (local; electricity not included)"},
            "energy": energy, "errors": errors, "details": details})
    results.sort(key=lambda r: (-r["quality"], r["avg_latency_ms"]))
    conn = _connect()
    try:
        cur = conn.execute(
            "INSERT INTO runs(created_at,cases,results_json) VALUES(?,?,?)",
            (time.time(), len(cases),
             json.dumps(results, ensure_ascii=False)))
        conn.commit()
        run_id = cur.lastrowid
    finally:
        conn.close()
    return {"status": "ok", "run_id": run_id, "cases": len(cases),
            "results": results, "energy": energy_status()}


def _real_runner(target, case):
    message = {"role": "user", "content": str(case.get("input") or "")}
    if case.get("images"):
        message["images"] = case["images"]
    return _engines.chat(target["engine"], target["model"], [message],
                         config={**(target.get("config") or {}), "temperature": 0})


def list_runs(limit=20) -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 100)),)).fetchall()
    finally:
        conn.close()
    return [{"id": r["id"], "created_at": r["created_at"],
             "cases": r["cases"],
             "results": json.loads(r["results_json"])} for r in rows]


# ------------------------------------------------- benchmark padronizado
# Critérios transparentes (criterio do utilizador): TODOS os modelos de chat
# baixados e servidos por um motor são testados com a MESMA bateria curta;
# quem está baixado mas com motor fechado/embedding fica "não testado" com
# motivo, nunca com nota fingida. Resultado em cache por modelo+motor+
# versão da bateria; "Retestar" força. Corre em thread: UI não trava.
SUITE_VERSION = "modelos-v1"
_RED_1PX = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
            "z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")
STANDARD_CASES = [
    {"categoria": "conversa", "input": "Quanto é 17 + 25? Responde só o número.", "expected_contains": ["42"]},
    {"categoria": "conversa", "input": "Traduz 'bom dia' para inglês. Responde só a tradução.", "expected_contains": ["good morning"]},
    {"categoria": "codigo", "input": "Escreve uma função Python soma(a,b) que devolve a+b. Responde só o código.", "expected_contains": ["def soma", "return"]},
    {"categoria": "codigo", "input": "Em Python, quanto vale len([1,2,3])? Responde só o número.", "expected_contains": ["3"]},
    {"categoria": "ferramentas", "input": 'Responde só JSON válido: {"ferramenta":"abrir","alvo":"google"}', "expected_contains": ['"ferramenta"', '"abrir"']},
    {"categoria": "ferramentas", "input": 'Escolhe a ferramenta certa e responde só o nome dela: pesquisar_web, apagar_ficheiro, tocar_musica. Pedido: "toca uma música".', "expected_contains": ["tocar_musica"]},
    {"categoria": "contexto", "input": "A palavra secreta é girassol-azul. Repete só a palavra secreta.", "expected_contains": ["girassol-azul"]},
    {"categoria": "visao", "input": "Qual é a cor dominante desta imagem? Responde só a cor, em português.", "expected_contains": ["vermelh"], "images": [_RED_1PX], "so_visao": True},
]
CRITERIA = {
    "suite": SUITE_VERSION,
    "pt": ["Conversa/código/ferramentas/contexto: acertos na bateria curta igual para todos",
           "Visão: só modelos de visão, com imagem real; restantes ficam sem teste de visão",
           "Velocidade: latência média medida neste computador",
           "Memória: tamanho real do modelo em disco (metadado, não teste)",
           "Sem benchmark: nota estimada dos metadados, selo Estimado; com benchmark: selo Testado"],
    "en": ["Chat/code/tools/context: hits on the same short suite for every model",
           "Vision: vision models only, with a real image; others stay untested for vision",
           "Speed: average latency measured on this computer",
           "Memory: real on-disk model size (metadata, not a test)",
           "No benchmark: metadata estimate, Estimated badge; with benchmark: Tested badge"],
}
_job = {"status": "idle", "done": 0, "total": 0, "atual": "", "results": [], "skipped": []}
_lock = threading.Lock()

def _cache():
    out = {}
    for run in list_runs(limit=50):
        for r in run.get("results") or []:
            if r.get("suite") == SUITE_VERSION:
                out.setdefault((r.get("engine"), r.get("model")), r)
    return out

def latest_by_model():
    return {model: r for (_e, model), r in _cache().items()}

def _run_one(target, runner=None):
    cases = [c for c in STANDARD_CASES if not c.get("so_visao") or target.get("visao")]
    result = run_benchmark(targets=[target], cases=cases, runner=runner)["results"][0]
    cats = {}
    for case, detail in zip(cases, result["details"]):
        cats.setdefault(case["categoria"], []).append(detail["score"])
    result["categorias"] = {k: round(sum(v)/len(v), 3) for k, v in cats.items()}
    result["suite"] = SUITE_VERSION
    result["testado_em"] = time.time()
    # regrava já com categorias/suite (run_benchmark guardou sem elas)
    conn = _connect()
    try:
        conn.execute("UPDATE runs SET results_json=? WHERE id=(SELECT MAX(id) FROM runs)",
                     (json.dumps([result], ensure_ascii=False),)); conn.commit()
    finally:
        conn.close()
    return result

def test_all_downloaded(models=None, force=False, runner=None, progress=None):
    """Testa todos os baixados servidos; cache evita repetir sem necessidade."""
    if models is None:
        from tasks import local_models
        models = local_models.detect().get("models") or []
    cache = {} if force else _cache()
    results, skipped = [], []
    todo = []
    for m in models:
        name, engine = m.get("name") or "", m.get("fonte") or "ollama"
        if m.get("chat") is False or m.get("tipo") == "embedding":
            skipped.append({"model": name, "motivo_pt": "Embedding/memória: não conversa, fora da bateria", "motivo_en": "Embedding/memory: does not chat, out of suite"})
        elif not m.get("disponivel"):
            skipped.append({"model": name, "motivo_pt": "Baixado, mas motor fechado: abra o motor e reteste", "motivo_en": "Downloaded but engine closed: open the engine and retest"})
        elif (engine, name) in cache:
            results.append({**cache[(engine, name)], "cache": True})
        else:
            todo.append({"engine": engine, "model": name, "visao": bool(m.get("visao"))})
    total = len(todo)
    for i, target in enumerate(todo, 1):
        if progress: progress(i-1, total, target["model"])
        try:
            results.append(_run_one(target, runner=runner))
        except Exception as exc:
            skipped.append({"model": target["model"], "motivo_pt": f"Falhou ao testar: {type(exc).__name__}", "motivo_en": f"Test failed: {type(exc).__name__}"})
    if progress: progress(total, total, "")
    return {"status": "ok", "suite": SUITE_VERSION, "results": results, "skipped": skipped, "criteria": CRITERIA}

def start_test_all(force=False):
    with _lock:
        if _job["status"] == "running":
            return {"status": "running", **{k: _job[k] for k in ("done","total","atual")}}
        _job.update(status="running", done=0, total=0, atual="", results=[], skipped=[])
    def work():
        def prog(done, total, atual):
            with _lock: _job.update(done=done, total=total, atual=atual)
        try:
            out = test_all_downloaded(force=force, progress=prog)
            with _lock: _job.update(status="done", results=out["results"], skipped=out["skipped"])
        except Exception as exc:
            with _lock: _job.update(status="erro", atual=f"{type(exc).__name__}: {exc}")
    threading.Thread(target=work, daemon=True, name="myra-model-benchmark").start()
    return {"status": "running", "done": 0, "total": 0, "atual": ""}

def test_all_status():
    with _lock:
        return {**_job, "criteria": CRITERIA}
