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
