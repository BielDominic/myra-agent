# -*- coding: utf-8 -*-
"""Paridade da extração identidade/update para tasks/routes_identity.py."""
import agent
from tasks import routes_identity
from unittest.mock import patch

ROUTES=[("GET","/identity"),("GET","/welcome"),("POST","/settings"),
("GET","/welcome/popup"),("POST","/welcome/popup/seen"),("GET","/terms"),
("POST","/terms/accept"),("GET","/onboarding/status"),
("POST","/onboarding/complete"),("POST","/user_data/export"),
("POST","/user_data/reset"),("GET","/update/status"),
("POST","/update/check"),("POST","/update/apply")]

def _expanded(routes):
    out=[]
    for r in routes:
        orig=getattr(r,"original_router",None)
        if orig is not None:
            out.extend(_expanded(orig.routes)); continue
        for m in sorted(getattr(r,"methods",None) or []):
            out.append((m,r.path))
    return out

def test_paths_methods_order_and_neighbours():
    routes=_expanded(agent.app.routes)
    assert [r for r in routes if r in ROUTES]==ROUTES
    paths=[p for _,p in routes]
    assert paths[paths.index("/identity")-1].startswith("/plugins") or paths[paths.index("/identity")-1].startswith("/monitors") or paths[paths.index("/identity")-1].startswith("/ollama")
    assert len(routes)==len(set(routes))

def test_aliases_are_router_objects():
    for n in ("identity_info","welcome","settings_save","welcome_popup","welcome_popup_seen","terms_text","terms_accept","onboarding_status","onboarding_complete","user_data_export","user_data_reset","update_status","update_check","update_apply"):
        assert getattr(agent,n) is getattr(routes_identity,n),n

def test_model_provider_routes_are_registered():
    routes = _expanded(agent.app.routes)
    assert ("GET", "/model-provider") in routes
    assert ("POST", "/model-provider") in routes
    assert ("POST", "/model-provider/test") in routes


def test_provider_save_stores_key_in_vault_not_response():
    with patch.object(routes_identity._model_provider, "_clean_base_url"), \
         patch.object(routes_identity._credentials_vault, "put") as save_key, \
         patch.object(routes_identity._model_provider, "runtime_config",
                      return_value={"api_key": "test-key"}), \
         patch.object(routes_identity._user_data, "save_settings",
                      return_value={"llm_provider": "deepseek",
                                    "llm_base_url": "https://api.deepseek.com/v1",
                                    "llm_model": "deepseek-chat"}):
        result = routes_identity.model_provider_save({
            "provider": "deepseek", "api_key": "test-key"})
    # A chave fica amarrada a provider+host no campo username do cofre.
    save_key.assert_called_once_with(
        "myra_llm_provider", "test-key",
        username="deepseek|https://api.deepseek.com:443",
        label="MYRA model provider")
    assert result["status"] == "ok"
    assert result["has_api_key"] is True
    assert "api_key" not in result


def test_welcome_reads_docs_file_both_languages():
    for lang in ("pt-BR","en"):
        r=routes_identity.welcome(lang)
        assert r["status"]=="ok" and "Myra" in r["markdown"]

def test_destructive_routes_require_confirm():
    assert routes_identity.user_data_reset({}).status_code==422
    assert routes_identity.update_apply({}).status_code==422
