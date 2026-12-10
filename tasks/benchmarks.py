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
    return _engines.chat(
        target["engine"], target["model"],
        [{"role": "user", "content": str(case.get("input") or "")}],
        config=target.get("config") or {})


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
