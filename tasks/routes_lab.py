# -*- coding: utf-8 -*-
"""Rotas do Laboratório (bloco 0.26.39): traces, otimização, benchmarks,
skills importáveis, presets, doctor, motores e spec modular.

Tudo local; erros honestos (422 com detalhe) em vez de sucesso fingido.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from tasks import benchmarks as _benchmarks
from tasks import doctor as _doctor
from tasks import engines as _engines
from tasks import presets as _presets
from tasks import skills_import as _skills
from tasks import spec as _spec
from tasks import traces as _traces

router = APIRouter()


def _err(message, status=422):
    return JSONResponse({"status": "erro", "detail": str(message)},
                        status_code=status)


async def _payload(request: Request) -> dict:
    try:
        data = await request.json()
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _guard(fn):
    try:
        return fn()
    except LookupError as exc:
        return _err(exc, status=404)
    except (ValueError, RuntimeError) as exc:
        return _err(exc)


# ------------------------------------------------------------------- traces
@router.get("/lab/traces")
def lab_traces():
    return {"status": "ok", "summary": _traces.traces_summary(),
            "traces": _traces.list_traces()}


@router.post("/lab/traces/consent")
async def lab_traces_consent(request: Request):
    payload = await _payload(request)
    return {"status": "ok",
            "consent": _traces.set_consent(bool(payload.get("enabled")))}


@router.post("/lab/traces/record")
async def lab_traces_record(request: Request):
    payload = await _payload(request)
    return {"status": "ok", **_traces.record_trace(
        payload.get("kind") or "chat", payload.get("input") or "",
        payload.get("output") or "", tool=payload.get("tool") or "",
        model=payload.get("model") or "",
        ok=payload.get("ok", True), latency_ms=payload.get("latency_ms"))}


@router.post("/lab/traces/correct")
async def lab_traces_correct(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok", "trace": _traces.correct_trace(
        payload.get("id"), output=payload.get("output"),
        note=payload.get("note"), rating=payload.get("rating"),
        ok=payload.get("ok"))})


@router.post("/lab/traces/delete")
async def lab_traces_delete(request: Request):
    payload = await _payload(request)
    if payload.get("all"):
        return {"status": "ok", **_traces.delete_all_traces()}
    return _guard(lambda: {"status": "ok",
                           **_traces.delete_trace(payload.get("id"))})


@router.get("/lab/traces/export")
def lab_traces_export():
    return _traces.export_traces()


# --------------------------------------------------------------- otimização
@router.get("/lab/optimize")
def lab_optimize_status():
    return {"status": "ok", "configs": _traces.list_configs(),
            "active": {kind: _traces.active_config(kind)
                       for kind in _traces.KINDS},
            "history": _traces.config_history(),
            "training_hook": _traces.training_hook_status()}


@router.post("/lab/optimize/candidate")
async def lab_optimize_candidate(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok", "candidate": _traces.create_candidate(
        payload.get("kind") or "prompt", payload.get("name") or "",
        payload.get("content") or "")})


@router.post("/lab/optimize/run")
async def lab_optimize_run(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok", **_traces.optimize(
        payload.get("candidate_id"), payload.get("cases") or [],
        force=bool(payload.get("force")))})


@router.post("/lab/optimize/rollback")
async def lab_optimize_rollback(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok",
                           **_traces.rollback(payload.get("kind") or "prompt")})


# --------------------------------------------------------------- benchmarks
@router.get("/lab/benchmarks")
def lab_benchmarks():
    return {"status": "ok", "runs": _benchmarks.list_runs(),
            "targets": _benchmarks.installed_targets(),
            "energy": _benchmarks.energy_status(),
            "default_cases": _benchmarks.DEFAULT_CASES}


@router.post("/lab/benchmarks/run")
async def lab_benchmarks_run(request: Request):
    payload = await _payload(request)
    return _guard(lambda: _benchmarks.run_benchmark(
        targets=payload.get("targets"), cases=payload.get("cases")))


# ------------------------------------------------------------------- skills
@router.get("/lab/skills")
def lab_skills():
    return {"status": "ok", "catalog": _skills.catalog(),
            "imported": _skills.list_imported(),
            "allowed_permissions": list(_skills.ALLOWED_PERMISSIONS)}


@router.post("/lab/skills/import")
async def lab_skills_import(request: Request):
    payload = await _payload(request)
    if payload.get("bundled"):
        return _guard(lambda: {"status": "ok",
                               "skill": _skills.import_bundled(payload["bundled"])})
    if payload.get("github_url"):
        return _guard(lambda: {"status": "ok",
                               "skill": _skills.import_github(payload["github_url"])})
    return _guard(lambda: {"status": "ok",
                           "skill": _skills.import_local(payload.get("path") or "")})


@router.post("/lab/skills/enable")
async def lab_skills_enable(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok", "skill": _skills.set_enabled(
        payload.get("name") or "", bool(payload.get("enabled")),
        granted_permissions=payload.get("granted_permissions"))})


@router.post("/lab/skills/test")
async def lab_skills_test(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok",
                           **_skills.test_skill(payload.get("name") or "")})


@router.post("/lab/skills/remove")
async def lab_skills_remove(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok",
                           **_skills.remove_skill(payload.get("name") or "")})


# ------------------------------------------------------------------ presets
@router.get("/lab/presets")
def lab_presets():
    return {"status": "ok", "presets": _presets.list_presets()}


@router.post("/lab/presets/run")
async def lab_presets_run(request: Request):
    payload = await _payload(request)
    return _guard(lambda: {"status": "ok", **_presets.run_preset(
        payload.get("preset") or "", payload)})


# ------------------------------------------------------------ doctor/motores
@router.get("/lab/doctor")
def lab_doctor():
    return {"status": "ok", **_doctor.diagnose()}


@router.post("/lab/doctor/fix")
async def lab_doctor_fix(request: Request):
    payload = await _payload(request)
    if payload.get("one_click"):
        return _guard(lambda: {"status": "ok", **_doctor.one_click_install(
            approved=bool(payload.get("approved")))})
    return _guard(lambda: {"status": "ok", **_doctor.fix(
        payload.get("fix") or "", approved=bool(payload.get("approved")))})


@router.get("/lab/engines")
def lab_engines():
    return _engines.detect_engines(start_service=False)


@router.get("/lab/spec")
def lab_spec():
    return {"status": "ok", **_spec.modular_spec()}


@router.get("/lab/status")
def lab_status():
    """Resumo de uma olhada para a secção Laboratório do Desktop."""
    return {"status": "ok",
            "traces": _traces.traces_summary(),
            "training_hook": _traces.training_hook_status(),
            "benchmark_runs": len(_benchmarks.list_runs()),
            "energy": _benchmarks.energy_status(),
            "skills_catalog": len(_skills.catalog()),
            "skills_imported": len(_skills.list_imported()),
            "presets": [p["id"] for p in _presets.list_presets()],
            "spec": _spec.modular_spec()}
