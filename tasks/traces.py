# -*- coding: utf-8 -*-
"""Traces locais consentidos + otimização avaliada (bloco 0.26.39).

Inspirado no que agentes locais modernos fazem (registar execuções e
melhorar prompt/ferramenta/skill/modelo a partir delas), implementado
do zero para a Myra, sem código de terceiros:

- Consentimento EXPLÍCITO e DESLIGADO por omissão. Sem consentimento,
  ``record_trace`` não grava nada (devolve ``recorded: False``).
- Tudo fica num SQLite na pasta de dados do utilizador
  (``MYRA_TRACES_DB`` ou ``<data_dir>/traces.sqlite3``). Nada sai da
  máquina. Segredos prováveis são removidos com ``support.redact``.
- O utilizador pode ver, corrigir (resultado/nota/avaliação), apagar
  (um ou todos) e exportar (JSON) os traces.
- Otimização: candidatos de prompt/ferramenta/skill/modelo são
  AVALIADOS num conjunto de casos antes/depois; só substituem a
  configuração ativa se não piorarem (ou com força explícita do
  utilizador). Cada ativação fica no histórico e pode ser revertida
  (rollback). A configuração ativa é visível e corrigível.
- LoRA/DSPy: gancho honesto. ``training_hook_status`` deteta se as
  bibliotecas existem, mas a Myra NÃO treina LoRA nem corre DSPy
  automaticamente — isso exigiria dataset revisto, GPU/tempo e
  aprovação explícita. Não prometemos o que não fazemos.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import time
from pathlib import Path

from tasks import support as _support
from tasks import user_data as _user_data

KINDS = ("prompt", "tool", "skill", "model")
_MAX_FIELD = 8000


def _path() -> Path:
    configured = os.environ.get("MYRA_TRACES_DB", "").strip()
    if configured:
        path = Path(configured).expanduser()
        if path.is_dir() or configured.endswith(("/", os.sep)):
            return path / "traces.sqlite3"
        return path
    return _user_data.data_dir() / "traces.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS traces(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL, input TEXT NOT NULL, output TEXT NOT NULL,
            tool TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
            ok INTEGER NOT NULL DEFAULT 1, latency_ms REAL,
            rating INTEGER, note TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS configs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL, name TEXT NOT NULL, content TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 0, score REAL,
            created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS evaluations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL, candidate_id INTEGER, baseline_id INTEGER,
            candidate_score REAL, baseline_score REAL, cases INTEGER NOT NULL,
            detail_json TEXT NOT NULL, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS config_history(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL, from_id INTEGER, to_id INTEGER,
            reason TEXT NOT NULL, created_at REAL NOT NULL);
        """
    )
    return conn


def _clean(value) -> str:
    return _support.redact(str(value or ""))[:_MAX_FIELD]


# ------------------------------------------------------------- consentimento
def consent() -> dict:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT value, updated_at FROM settings WHERE key='traces_consent'"
        ).fetchone()
    finally:
        conn.close()
    return {"enabled": bool(row and row["value"] == "1"),
            "default": False,
            "updated_at": row["updated_at"] if row else None,
            "storage": str(_path()),
            "note_pt": "Desligado por omissão. Ligado, guarda execuções "
                       "só neste computador; pode ver, corrigir, apagar "
                       "e exportar a qualquer momento.",
            "note_en": "Off by default. When on, runs are stored only on "
                       "this computer; you can view, correct, delete and "
                       "export them at any time."}


def set_consent(enabled: bool) -> dict:
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO settings(key,value,updated_at) VALUES('traces_consent',?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
            "updated_at=excluded.updated_at",
            ("1" if enabled else "0", time.time()))
        conn.commit()
    finally:
        conn.close()
    return consent()


# ------------------------------------------------------------------- traces
def record_trace(kind, input_text, output_text, tool="", model="",
                 ok=True, latency_ms=None) -> dict:
    """Grava um trace SÓ com consentimento; sem ele, não grava nada."""
    if not consent()["enabled"]:
        return {"recorded": False, "reason": "consent_off",
                "note_pt": "Traces desligados: nada foi gravado.",
                "note_en": "Traces are off: nothing was recorded."}
    now = time.time()
    conn = _connect()
    try:
        cur = conn.execute(
            "INSERT INTO traces(kind,input,output,tool,model,ok,latency_ms,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (str(kind or "chat")[:40], _clean(input_text), _clean(output_text),
             str(tool or "")[:80], str(model or "")[:120],
             1 if ok else 0,
             float(latency_ms) if latency_ms is not None else None, now, now))
        conn.commit()
        trace_id = cur.lastrowid
    finally:
        conn.close()
    return {"recorded": True, "trace": get_trace(trace_id)}


def _view(row) -> dict:
    data = dict(row)
    data["ok"] = bool(data["ok"])
    return data


def list_traces(limit=50) -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM traces ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 500)),)).fetchall()
    finally:
        conn.close()
    return [_view(r) for r in rows]


def get_trace(trace_id) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM traces WHERE id=?",
                           (int(trace_id),)).fetchone()
    finally:
        conn.close()
    return _view(row) if row else None


def correct_trace(trace_id, output=None, note=None, rating=None, ok=None) -> dict:
    """Correção do utilizador: resultado, nota, avaliação (1-5) ou ok."""
    current = get_trace(trace_id)
    if current is None:
        raise LookupError("trace não encontrado / trace not found")
    if rating is not None and not (1 <= int(rating) <= 5):
        raise ValueError("rating deve ser 1..5 / rating must be 1..5")
    conn = _connect()
    try:
        conn.execute(
            "UPDATE traces SET output=?, note=?, rating=?, ok=?, updated_at=? "
            "WHERE id=?",
            (_clean(output) if output is not None else current["output"],
             _clean(note) if note is not None else current["note"],
             int(rating) if rating is not None else current["rating"],
             (1 if ok else 0) if ok is not None else (1 if current["ok"] else 0),
             time.time(), int(trace_id)))
        conn.commit()
    finally:
        conn.close()
    return get_trace(trace_id)


def delete_trace(trace_id) -> dict:
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM traces WHERE id=?", (int(trace_id),))
        conn.commit()
        removed = cur.rowcount
    finally:
        conn.close()
    return {"deleted": bool(removed), "id": int(trace_id)}


def delete_all_traces() -> dict:
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM traces")
        conn.commit()
        removed = cur.rowcount
    finally:
        conn.close()
    return {"deleted": removed}


def export_traces() -> dict:
    return {"format": "myra-traces/1", "exported_at": time.time(),
            "consent": consent()["enabled"],
            "traces": list_traces(limit=500)}


def traces_summary() -> dict:
    traces = list_traces(limit=500)
    rated = [t["rating"] for t in traces if t["rating"]]
    return {"consent": consent(), "total": len(traces),
            "ok": sum(1 for t in traces if t["ok"]),
            "failed": sum(1 for t in traces if not t["ok"]),
            "avg_rating": (sum(rated) / len(rated)) if rated else None,
            "by_tool": _count_by(traces, "tool"),
            "by_model": _count_by(traces, "model")}


def _count_by(traces, key):
    out = {}
    for trace in traces:
        name = trace.get(key) or "(sem)"
        out[name] = out.get(name, 0) + 1
    return out


# ------------------------------------------------------- otimização avaliada
def _config_view(row) -> dict:
    data = dict(row)
    data["active"] = bool(data["active"])
    return data


def list_configs(kind=None) -> list[dict]:
    conn = _connect()
    try:
        if kind:
            rows = conn.execute(
                "SELECT * FROM configs WHERE kind=? ORDER BY id DESC",
                (str(kind),)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM configs ORDER BY kind, id DESC").fetchall()
    finally:
        conn.close()
    return [_config_view(r) for r in rows]


def active_config(kind) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM configs WHERE kind=? AND active=1 ORDER BY id DESC",
            (str(kind),)).fetchone()
    finally:
        conn.close()
    return _config_view(row) if row else None


def create_candidate(kind, name, content) -> dict:
    if kind not in KINDS:
        raise ValueError(f"kind deve ser um de {KINDS} / kind must be one of {KINDS}")
    if not str(name or "").strip() or not str(content or "").strip():
        raise ValueError("nome e conteúdo são obrigatórios / name and content required")
    now = time.time()
    conn = _connect()
    try:
        cur = conn.execute(
            "INSERT INTO configs(kind,name,content,active,created_at,updated_at) "
            "VALUES(?,?,?,0,?,?)",
            (kind, str(name).strip()[:120], str(content)[:_MAX_FIELD], now, now))
        conn.commit()
        cid = cur.lastrowid
        row = conn.execute("SELECT * FROM configs WHERE id=?", (cid,)).fetchone()
    finally:
        conn.close()
    return _config_view(row)


def _get_config(config_id) -> dict:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM configs WHERE id=?",
                           (int(config_id),)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise LookupError("configuração não encontrada / config not found")
    return _config_view(row)


def correct_config(config_id, name=None, content=None) -> dict:
    current = _get_config(config_id)
    conn = _connect()
    try:
        conn.execute(
            "UPDATE configs SET name=?, content=?, updated_at=? WHERE id=?",
            (str(name).strip()[:120] if name else current["name"],
             str(content)[:_MAX_FIELD] if content else current["content"],
             time.time(), int(config_id)))
        conn.commit()
    finally:
        conn.close()
    return _get_config(config_id)


def _score_output(output: str, case: dict) -> float:
    """1.0 se contém todos os esperados (ou igual), fração caso contrário."""
    expected = case.get("expected_contains") or case.get("expected") or []
    if isinstance(expected, str):
        expected = [expected]
    if not expected:
        return 1.0 if str(output or "").strip() else 0.0
    haystack = str(output or "").lower()
    hits = sum(1 for item in expected if str(item).lower() in haystack)
    return hits / len(expected)


def _default_runner(config: dict, case: dict) -> str:
    """Execução determinística local quando não há modelo envolvido.

    - prompt/skill: o conteúdo é um template com ``{input}`` (ou prefixo).
    - tool: o conteúdo é JSON palavra-chave -> ferramenta; devolve a
      ferramenta escolhida para a entrada (roteamento real e testável).
    - model: sem motor local a responder não há avaliação honesta —
      levanta erro em vez de inventar nota.
    """
    kind, content = config["kind"], config["content"]
    text = str(case.get("input") or "")
    if kind == "tool":
        try:
            mapping = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError("conteúdo 'tool' deve ser JSON "
                             "{palavra: ferramenta}") from exc
        lowered = text.lower()
        for keyword, tool in mapping.items():
            if str(keyword).lower() in lowered:
                return str(tool)
        return str(mapping.get("default", ""))
    if kind == "model":
        raise RuntimeError(
            "avaliar modelo exige um motor local a responder "
            "(Ollama/LM Studio/llama.cpp); nenhum foi fornecido")
    # Template: só o que o candidato produz conta. Sem {input}, a
    # saída é o próprio conteúdo (nunca ecoamos a entrada, senão a
    # nota seria inflacionada pelo esperado estar no pedido).
    return content.replace("{input}", text)


def evaluate_config(config_id, cases, runner=None) -> dict:
    """Avalia um candidato num conjunto de casos (nota média 0..1)."""
    config = _get_config(config_id)
    cases = list(cases or [])
    if not cases:
        raise ValueError("conjunto de casos vazio / empty case set")
    run = runner or (lambda cfg, case: _default_runner(cfg, case))
    details, total = [], 0.0
    for case in cases:
        try:
            output = run(config, case)
            score = _score_output(output, case)
            error = None
        except Exception as exc:  # erro conta como 0, nunca como sucesso
            output, score, error = "", 0.0, f"{type(exc).__name__}: {exc}"
        total += score
        details.append({"input": str(case.get("input") or "")[:300],
                        "output": str(output)[:500], "score": score,
                        "error": error})
    result = {"config_id": config["id"], "kind": config["kind"],
              "score": total / len(cases), "cases": len(cases),
              "details": details}
    conn = _connect()
    try:
        conn.execute("UPDATE configs SET score=?, updated_at=? WHERE id=?",
                     (result["score"], time.time(), config["id"]))
        conn.commit()
    finally:
        conn.close()
    return result


def optimize(candidate_id, cases, runner=None, force=False) -> dict:
    """Antes/depois: ativa o candidato só se não piorar (ou force).

    Devolve as duas notas e a decisão; a troca fica no histórico para
    rollback. Sem configuração ativa anterior, o candidato é avaliado
    e ativado (linha de base = nenhuma).
    """
    candidate = _get_config(candidate_id)
    baseline = active_config(candidate["kind"])
    cand_eval = evaluate_config(candidate_id, cases, runner=runner)
    base_eval = None
    if baseline and baseline["id"] != candidate["id"]:
        base_eval = evaluate_config(baseline["id"], cases, runner=runner)
    base_score = base_eval["score"] if base_eval else None
    improved = base_score is None or cand_eval["score"] >= base_score
    activated = bool(improved or force)
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO evaluations(kind,candidate_id,baseline_id,"
            "candidate_score,baseline_score,cases,detail_json,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (candidate["kind"], candidate["id"],
             baseline["id"] if baseline else None,
             cand_eval["score"], base_score, len(list(cases)),
             json.dumps(cand_eval["details"], ensure_ascii=False), time.time()))
        if activated:
            conn.execute("UPDATE configs SET active=0 WHERE kind=?",
                         (candidate["kind"],))
            conn.execute("UPDATE configs SET active=1, updated_at=? WHERE id=?",
                         (time.time(), candidate["id"]))
            conn.execute(
                "INSERT INTO config_history(kind,from_id,to_id,reason,created_at) "
                "VALUES(?,?,?,?,?)",
                (candidate["kind"], baseline["id"] if baseline else None,
                 candidate["id"],
                 "force" if (force and not improved) else "avaliacao",
                 time.time()))
        conn.commit()
    finally:
        conn.close()
    return {"kind": candidate["kind"], "activated": activated,
            "candidate": {"id": candidate["id"], "name": candidate["name"],
                          "score": cand_eval["score"]},
            "baseline": ({"id": baseline["id"], "name": baseline["name"],
                          "score": base_score} if baseline else None),
            "cases": cand_eval["cases"],
            "note_pt": ("Candidato ativado (não piorou nos casos)."
                        if activated and improved else
                        "Candidato ativado por força explícita, apesar de pior."
                        if activated else
                        "Candidato NÃO ativado: piorou nos casos. A "
                        "configuração anterior continua ativa."),
            "note_en": ("Candidate activated (did not regress on the cases)."
                        if activated and improved else
                        "Candidate force-activated despite scoring worse."
                        if activated else
                        "Candidate NOT activated: it regressed on the cases. "
                        "The previous config stays active.")}


def rollback(kind) -> dict:
    """Reverte para a configuração ativa anterior registada no histórico."""
    if kind not in KINDS:
        raise ValueError(f"kind deve ser um de {KINDS}")
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM config_history WHERE kind=? AND from_id IS NOT NULL "
            "ORDER BY id DESC", (kind,)).fetchone()
        if row is None:
            return {"rolled_back": False, "kind": kind,
                    "note_pt": "Sem configuração anterior para reverter.",
                    "note_en": "No previous config to roll back to."}
        current = active_config(kind)
        conn.execute("UPDATE configs SET active=0 WHERE kind=?", (kind,))
        conn.execute("UPDATE configs SET active=1, updated_at=? WHERE id=?",
                     (time.time(), row["from_id"]))
        conn.execute(
            "INSERT INTO config_history(kind,from_id,to_id,reason,created_at) "
            "VALUES(?,?,?,?,?)",
            (kind, current["id"] if current else None, row["from_id"],
             "rollback", time.time()))
        conn.commit()
    finally:
        conn.close()
    return {"rolled_back": True, "kind": kind,
            "active": active_config(kind)}


def config_history(kind=None, limit=30) -> list[dict]:
    conn = _connect()
    try:
        if kind:
            rows = conn.execute(
                "SELECT * FROM config_history WHERE kind=? ORDER BY id DESC LIMIT ?",
                (kind, int(limit))).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM config_history ORDER BY id DESC LIMIT ?",
                (int(limit),)).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def training_hook_status() -> dict:
    """LoRA/DSPy: deteta bibliotecas, nunca promete treino automático."""
    found = {}
    for name in ("dspy", "peft", "trl", "torch"):
        try:
            found[name] = importlib.util.find_spec(name) is not None
        except Exception:
            found[name] = False
    return {"libraries": found, "automatic_training": False,
            "note_pt": "A Myra não treina LoRA nem corre DSPy sozinha: "
                       "isso exige dataset revisto por você, tempo/GPU e "
                       "aprovação explícita. O caminho real hoje é a "
                       "otimização avaliada de prompt/ferramenta/skill/"
                       "modelo acima, com rollback.",
            "note_en": "Myra does not train LoRA or run DSPy on her own: "
                       "that needs a dataset you reviewed, time/GPU and "
                       "explicit approval. The real path today is the "
                       "evaluated prompt/tool/skill/model optimization "
                       "above, with rollback."}
