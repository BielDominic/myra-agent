# -*- coding: utf-8 -*-
"""Rotas da biblioteca de plugins, conectores gratuitos, monitores e
Ollama, extraídas de agent.py (modularização segura).

Paridade: mesmos caminhos/métodos/ordem de registo/respostas e mesmos
escopos (``granted_scopes`` repassados sem alteração); autenticação
continua no middleware global de agent.py. Dependências que vivem em
agent.py (hub de execução e contenção de caminhos no workspace, que lê
o WORKSPACE_DIR de agent.py) são injetadas por ``configure``.
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from tasks import connectors_free as _connectors
from tasks import new_features as _features
from tasks import plugin_installer as _plugin_installer
from tasks import plugin_config as _plugin_config
from tasks import plugin_library as _plugin_library

router = APIRouter()
_deps = {"hub": None, "caminho_no_workspace": None}


def configure(hub, caminho_no_workspace):
    _deps["hub"] = hub
    _deps["caminho_no_workspace"] = caminho_no_workspace


def _feature_error(exc):
    return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)


@router.get("/plugins/catalog")
def plugins_catalog(q: str = "", category: str = ""):
    return {"status": "ok", "catalog": _plugin_library.catalog(q, category or None)}


def _plugin_entry(name):
    return next((e for e in _plugin_library.CATALOG
                 if e["name"] == name), None)


@router.post("/plugins/install")
def plugins_install(payload: dict):
    """Um clique: detecta, baixa/configura, testa; só pronto se funcionar."""
    entry = _plugin_entry(payload.get("name") or "")
    if entry is None:
        return _feature_error(ValueError(
            f"plugin não está no catálogo: {payload.get('name')}"))
    job = _plugin_installer.instalar(
        entry, payload.get("granted_scopes") or [],
        config=payload.get("config") or {}, hub=_deps["hub"],
        origem=payload.get("origem") or "widget")
    if job["estado"] != "pronto":
        return JSONResponse(
            {"status": "erro", "result": (job.get("erro") or {}).get("pt"),
             "job": job}, status_code=422)
    return {"status": "ok", "job": job, "plugin": {
        "name": entry["name"], "installed": True, "enabled": True,
        "pronto": True}}


@router.post("/plugins/{name}/install-oneclick")
def plugins_install_oneclick(name: str, payload: dict = None):
    """Instalação em segundo plano com progresso (widget acompanha)."""
    entry = _plugin_entry(name)
    if entry is None:
        return JSONResponse({"status": "erro",
                             "result": f"plugin não está no catálogo: {name}"},
                            status_code=404)
    payload = payload or {}
    job = _plugin_installer.instalar_async(
        entry, payload.get("granted_scopes") or entry.get("scopes") or [],
        config=payload.get("config") or {}, hub=_deps["hub"],
        origem=payload.get("origem") or "widget")
    return {"status": "ok", "job": job}


@router.get("/plugins/install-jobs/{job_id}")
def plugins_install_job(job_id: str):
    job = _plugin_installer.job_status(job_id)
    if job is None:
        return JSONResponse({"status": "erro", "result": "instalação não encontrada"},
                            status_code=404)
    return {"status": "ok", "job": job}


@router.get("/plugins/{name}/health")
def plugins_health(name: str):
    entry = _plugin_entry(name)
    if entry is None:
        return JSONResponse({"status": "erro", "result": "plugin não encontrado"},
                            status_code=404)
    return {"status": "ok", "health": _plugin_installer.healthcheck(entry)}


@router.get("/plugins/{name}/config")
def plugins_config_get(name: str):
    entry = _plugin_entry(name)
    if entry is None:
        return JSONResponse({"status": "erro", "result": "plugin não encontrado"},
                            status_code=404)
    _plugin_config.aplicar_ambiente()
    return {"status": "ok", "config": _plugin_config.obter(name, entry)}


@router.post("/plugins/{name}/config")
def plugins_config_save(name: str, payload: dict = None):
    entry = _plugin_entry(name)
    if entry is None:
        return JSONResponse({"status": "erro", "result": "plugin não encontrado"},
                            status_code=404)
    try:
        config = _plugin_config.guardar(name, entry, payload or {})
    except ValueError as exc:
        return _feature_error(exc)
    return {"status": "ok", "config": config,
            "result": "Configuração guardada neste computador."}


@router.post("/plugins/{name}/test")
def plugins_test(name: str, payload: dict = None):
    """Teste real com resultado imediato p/ o cartão (progresso na UI)."""
    import time as _time
    entry = _plugin_entry(name)
    if entry is None:
        return JSONResponse({"status": "erro", "result": "plugin não encontrado"},
                            status_code=404)
    _plugin_config.aplicar_ambiente()
    inicio = _time.time()
    health = _plugin_installer.healthcheck(entry)
    catalogo = next((i for i in _plugin_library.catalog()
                     if i["name"] == name), {})
    return {"status": "ok", "health": health,
            "estado": catalogo.get("estado"),
            "deteccao": catalogo.get("deteccao"),
            "duracao_ms": int((_time.time() - inicio) * 1000),
            "result": ("Funcionando ✓ " + (health.get("detalhe") or "")
                       if health.get("ok") else
                       "Não pronto — " + ((health.get("motivo") or {})
                                           .get("pt") or "verifique a configuração"))}


@router.post("/plugins/youtube-transcricao/transcrever")
def plugins_youtube(payload: dict):
    try:
        return {"status": "ok", **_connectors.youtube_transcript(
            payload.get("url") or "", payload.get("lang") or "pt")}
    except Exception as exc:
        return JSONResponse({"status": "erro",
                             "result": f"{type(exc).__name__}: {exc}"},
                            status_code=422)


@router.post("/plugins/video-foto/processar")
def plugins_media(payload: dict):
    try:
        caminho = _deps["caminho_no_workspace"](payload.get("caminho") or "")
        return {"status": "ok", **_connectors.media_process(
            caminho, payload.get("acao") or "miniatura",
            payload.get("largura") or 640)}
    except Exception as exc:
        return JSONResponse({"status": "erro",
                             "result": f"{type(exc).__name__}: {exc}"},
                            status_code=422)


@router.get("/monitors")
def monitors_list():
    return {"status": "ok", "monitores": _connectors.monitor_list()}


@router.post("/monitors")
def monitors_create(payload: dict):
    try:
        return {"status": "ok", "monitor": _connectors.monitor_create(
            payload.get("tipo") or "preco", payload.get("titulo") or "",
            payload.get("url") or "", payload.get("preco_alvo"))}
    except ValueError as exc:
        return _feature_error(exc)


@router.post("/monitors/check")
def monitors_check(payload: dict = None):
    try:
        resultados = _connectors.monitor_check((payload or {}).get("id"))
        for item in resultados:
            if item.get("atingiu_alvo"):
                _features.notify(
                    "Preço atingiu o alvo",
                    f"{item['titulo']}: {item['ultimo_preco']}")
        return {"status": "ok", "monitores": resultados}
    except Exception as exc:
        return JSONResponse({"status": "erro",
                             "result": f"{type(exc).__name__}: {exc}"},
                            status_code=502)


@router.post("/plugins/instagram-autopost/publicar")
def plugins_instagram_publish(payload: dict):
    try:
        return {"status": "ok", **_connectors.instagram_publish(
            payload.get("image_url") or "", payload.get("legenda") or "",
            confirmado=bool(payload.get("confirmado")))}
    except Exception as exc:
        return JSONResponse({"status": "erro",
                             "result": f"{type(exc).__name__}: {exc}"},
                            status_code=422)


@router.post("/plugins/{name}/uninstall")
def plugins_uninstall(name: str, payload: dict = None):
    try:
        plugin = _plugin_library.uninstall(
            name, apagar_dados=bool((payload or {}).get("apagar_dados")))
    except ValueError as exc:
        return _feature_error(exc)
    return {"status": "ok", "plugin": plugin}


@router.post("/plugins/import")
def plugins_import(payload: dict):
    try:
        return {"status": "ok", "plugin": _plugin_library.import_local(
            payload.get("path") or "", payload.get("granted_scopes") or [])}
    except PermissionError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=403)
    except (ValueError, OSError) as exc:
        return _feature_error(exc)


@router.post("/plugins/{name}/rollback")
def plugins_rollback(name: str):
    return _plugin_library.rollback(name)


@router.get("/connectors/status")
def connectors_status():
    return {"status": "ok", "connectors": _connectors.connectors_status()}


@router.post("/connectors/rss")
def connectors_rss(payload: dict):
    try:
        return {"status": "ok", "items": _connectors.rss_read(
            payload.get("url") or "", payload.get("limit") or 10)}
    except Exception as exc:
        return JSONResponse({"status": "erro", "result": f"{type(exc).__name__}: {exc}"},
                            status_code=502)


@router.post("/connectors/wikipedia")
def connectors_wikipedia(payload: dict):
    try:
        return {"status": "ok", **_connectors.wikipedia_summary(
            payload.get("title") or "", payload.get("lang") or "pt")}
    except Exception as exc:
        return JSONResponse({"status": "erro", "result": f"{type(exc).__name__}: {exc}"},
                            status_code=502)


@router.post("/connectors/osm")
def connectors_osm(payload: dict):
    try:
        return {"status": "ok", "results": _connectors.osm_geocode(payload.get("query") or "")}
    except Exception as exc:
        return JSONResponse({"status": "erro", "result": f"{type(exc).__name__}: {exc}"},
                            status_code=502)


@router.get("/ollama/models")
def ollama_models():
    try:
        return {"status": "ok", "models": _connectors.ollama_models()}
    except Exception as exc:
        return JSONResponse({"status": "erro", "result": f"Ollama indisponível ({type(exc).__name__})"},
                            status_code=503)


@router.post("/ollama/pull")
def ollama_pull(payload: dict):
    try:
        return {"status": "ok", **_connectors.ollama_pull(payload.get("model") or "")}
    except Exception as exc:
        return JSONResponse({"status": "erro", "result": f"{type(exc).__name__}: {exc}"},
                            status_code=502)
