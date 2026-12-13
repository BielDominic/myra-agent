# -*- coding: utf-8 -*-
"""Rotas de identidade/boas-vindas/termos/onboarding/dados/update,
extraídas de agent.py (modularização segura, paridade total).

Mesmos caminhos/métodos/ordem de registo/respostas; autenticação
continua no middleware global de agent.py. Sem estado nem configure():
só módulos singleton já existentes.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from tasks import identity as _identity
from tasks import model_provider as _model_provider
from tasks import credentials_vault as _credentials_vault
from tasks import new_features as _features
from tasks import structured_memory as _structured_memory
from tasks import updater as _updater
from tasks import user_data as _user_data

router = APIRouter()


# ============================================================
# FASE 0 — identidade, primeira execução, boas-vindas, dados, atualização
# ============================================================

@router.get("/identity")
def identity_info(lang: str = "pt-BR"):
    lang = _identity.normalize_lang(lang)
    return {"status": "ok", "name": _identity.NAME, "version": _identity.VERSION,
            "language": lang, "introduction": _identity.introduction(lang),
            "capabilities": [{"id": c["id"],
                              "name": c["en" if lang == "en" else "pt"][0],
                              "description": c["en" if lang == "en" else "pt"][1],
                              "requires": c.get("requires")}
                             for c in _identity.CAPABILITY_REGISTRY],
            "limits": _identity.limits_text(lang),
            "privacy": _identity.privacy_text(lang)}


@router.get("/welcome")
def welcome(lang: str = "pt-BR"):
    lang = _identity.normalize_lang(lang)
    name = "WELCOME.en.md" if lang == "en" else "WELCOME.md"
    path = Path(__file__).parent.parent / "docs" / name
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        content = _identity.welcome_markdown(lang)
    return {"status": "ok", "language": lang, "version": _identity.VERSION,
            "markdown": content}


@router.post("/settings")
def settings_save(payload: dict = None):
    return {"status": "ok", "settings": _user_data.save_settings(payload or {})}


@router.get("/model-provider")
def model_provider_get():
    settings = _user_data.load_settings()
    runtime = _model_provider.runtime_config()
    return {"status": "ok",
            "provider": settings.get("llm_provider") or "ollama",
            "base_url": settings.get("llm_base_url") or "",
            "model": settings.get("llm_model") or "",
            "has_api_key": bool(runtime.get("api_key"))}


@router.post("/model-provider")
def model_provider_save(payload: dict = None):
    payload = payload or {}
    provider = str(payload.get("provider") or "ollama").strip().lower()
    if provider not in ("ollama", "deepseek", "openai", "openai-compatible"):
        return JSONResponse({"status": "erro", "detail": "Provider não suportado."}, status_code=422)
    base_url = str(payload.get("base_url") or "").strip()
    model = str(payload.get("model") or "").strip()
    if provider == "deepseek":
        base_url = base_url or "https://api.deepseek.com/v1"
        model = model or "deepseek-chat"
    if provider in ("deepseek", "openai", "openai-compatible"):
        if not base_url or not model:
            return JSONResponse({"status": "erro",
                                 "detail": "Informe o endpoint e o nome do modelo."},
                                status_code=422)
        try:
            _model_provider._clean_base_url(base_url)
        except ValueError as exc:
            return JSONResponse({"status": "erro", "detail": str(exc)}, status_code=422)
    if len(model) > 160 or len(base_url) > 500:
        return JSONResponse({"status": "erro", "detail": "Configuração demasiado longa."}, status_code=422)
    key = str(payload.get("api_key") or "")
    if len(key) > 4096:
        return JSONResponse({"status": "erro", "detail": "A chave excede o limite permitido."}, status_code=422)
    if key.strip():
        _credentials_vault.put("myra_llm_provider", key.strip(),
                               label="MYRA model provider")
    elif payload.get("clear_api_key"):
        _credentials_vault.remove("myra_llm_provider")
    saved = _user_data.save_settings({
        "llm_provider": provider,
        "llm_base_url": base_url,
        "llm_model": model,
    })
    return {"status": "ok", "provider": saved.get("llm_provider"),
            "base_url": saved.get("llm_base_url"), "model": saved.get("llm_model"),
            "has_api_key": bool(_model_provider.runtime_config().get("api_key"))}


@router.post("/model-provider/test")
def model_provider_test():
    config = _model_provider.runtime_config()
    if config["provider"] == "ollama":
        return {"status": "ok", "message": "Ollama continua selecionado como provider local."}
    model = str(config.get("model") or "").strip()
    if not model or not config.get("base_url"):
        return JSONResponse({"status": "erro", "detail": "Salve o endpoint e o modelo antes do teste."}, status_code=422)
    try:
        result = _model_provider.generate_chat(
            [{"role": "user", "content": "Responda apenas MYRA_OK."}],
            model, timeout=30)
        return {"status": "ok", "message": "Conexão validada.", "model": model,
                "preview": result.get("text", "")[:120]}
    except Exception as exc:
        return JSONResponse({"status": "erro", "detail": str(exc)[:500]}, status_code=502)


@router.get("/welcome/popup")
def welcome_popup(lang: str = "pt-BR"):
    from tasks import terms as _terms
    return _terms.welcome_popup(lang)


@router.post("/welcome/popup/seen")
def welcome_popup_seen():
    from tasks import terms as _terms
    return _terms.mark_welcome_seen()


@router.get("/terms")
def terms_text(lang: str = "pt-BR"):
    from tasks import terms as _terms
    status = _terms.consent_status()
    recorded = status.pop("consents", {})
    return {"status": "ok", **_terms.terms(lang), **status,
            "recorded_consents": recorded}


@router.post("/terms/accept")
def terms_accept(payload: dict = None):
    from tasks import terms as _terms
    payload = payload or {}
    return _terms.accept_terms(payload.get("version"), payload.get("consents"), payload.get("language") or "pt-BR")


@router.get("/onboarding/status")
def onboarding_status():
    return {"status": "ok", **_user_data.onboarding_status(),
            "introduction": _identity.introduction(
                _user_data.onboarding_status().get("language", "pt-BR"))}


@router.get("/profile")
def profile_get():
    return {"status": "ok", "profile": _user_data.profile()}


@router.post("/profile")
def profile_save(payload: dict = None):
    payload = payload or {}
    try:
        return {"status": "ok", "profile": _user_data.save_profile(
            payload.get("user_name"), payload.get("user_age"), payload.get("language"))}
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)


@router.post("/onboarding/complete")
def onboarding_complete(payload: dict = None):
    # Fluxo de instalacao: termos antes do setup, sem pular.
    from tasks import terms as _terms
    if _terms.consent_status().get("needs_acceptance"):
        return {"status": "erro",
                "result": "aceite os termos antes de concluir a "
                          "configuracao inicial"}
    try:
        return {"status": "ok", **_user_data.complete_onboarding(payload or {})}
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)


@router.post("/user_data/export")
def user_data_export():
    return {"status": "ok", **_user_data.export_user_data(),
            "backup": _features.export_backup(
                settings=_user_data.load_settings(),
                memories=_structured_memory.search("", limit=200)
                if hasattr(_structured_memory, "search") else [])}


@router.post("/user_data/reset")
def user_data_reset(payload: dict = None):
    try:
        return {"status": "ok",
                **_user_data.reset_user_data((payload or {}).get("confirm"))}
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)


@router.get("/update/status")
def update_status():
    return {"status": "ok", **_updater.status()}


@router.post("/update/check")
def update_check():
    return {"status": "ok", **_updater.check()}


@router.post("/update/auto")
def update_auto(payload: dict = None):
    return {"status": "ok",
            **_updater.set_auto_update(bool((payload or {}).get("enabled")))}


@router.post("/update/apply")
def update_apply(payload: dict = None):
    try:
        return {"status": "ok",
                **_updater.apply((payload or {}).get("confirm"))}
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)


@router.get("/reliability/status")
def reliability_status():
    from tasks import reliability as _rel
    settings = _user_data.load_settings()
    return {"status": "ok",
            "light_mode": _rel.light_mode_profile(
                bool(settings.get("light_mode"))),
            "widget_autostart": settings.get("widget_autostart", True),
            "language": settings.get("language", "pt-BR")}


@router.post("/reliability/plain-error")
def reliability_plain_error(payload: dict = None):
    from tasks import reliability as _rel
    payload = payload or {}
    return {"status": "ok", **_rel.plain_error(
        payload.get("error", ""), payload.get("lang", "pt-BR"))}
