# -*- coding: utf-8 -*-
"""Ciclo plataforma<->widget, PT/EN sincronizado e polish premium."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUST = (ROOT / "src-tauri/src/lib.rs").read_text(encoding="utf-8")
DESKTOP_JS = (ROOT / "src/desktop.js").read_text(encoding="utf-8")
DESKTOP_HTML = (ROOT / "src/desktop.html").read_text(encoding="utf-8")
PLATFORM_JS = (ROOT / "src/desktop-platform.js").read_text(encoding="utf-8")
I18N = (ROOT / "src/i18n.js").read_text(encoding="utf-8")
INDEX = (ROOT / "src/index.html").read_text(encoding="utf-8")
FEATURES = (ROOT / "src/features.js").read_text(encoding="utf-8")


def test_open_platform_shows_widget_by_default():
    assert "widget_autostart_enabled" in RUST
    assert "apply_widget_visibility(app.handle())" in RUST
    assert "true // padrão ligado" in RUST


def test_close_platform_recollects_to_widget_and_reopen_restores():
    assert "CloseRequested" in RUST and "prevent_close" in RUST
    assert "fn open_desktop" in RUST and "open_desktop," in RUST
    assert 'id="btn-open-platform"' not in INDEX  # widget intacto


def test_persisted_hidden_does_not_stick():
    # Abrir a plataforma restaura conforme autostart, não o localStorage.
    assert "widget_autostart!==false" in DESKTOP_JS
    assert 'localStorage.getItem("myra-widget-visible")!=="false"' \
        not in DESKTOP_JS


def test_language_button_platform_and_widget_synced():
    assert 'id="lang-toggle"' in DESKTOP_HTML
    assert 'src="i18n.js"' in DESKTOP_HTML
    assert 'id="btn-language"' in INDEX
    assert "MyraI18n.setLanguage" in PLATFORM_JS
    assert 'addEventListener("storage"' in I18N
    assert 'addEventListener("storage"' in PLATFORM_JS
    for text in ("Think beyond. Create with", "Hide widget",
                 "What shall we build today?"):
        assert text in I18N


def test_polish_premium_focus_responsive():
    assert 'href="desktop-polish.css"' in DESKTOP_HTML
    css = (ROOT / "src/desktop-polish.css").read_text(encoding="utf-8")
    for marker in ("focus-visible", "prefers-reduced-motion",
                   "max-width:640px", "min-width:2200px", "#lang-toggle"):
        assert marker in css


def test_auth_token_retry_and_logo_topbar():
    assert "response.status === 401" in PLATFORM_JS
    assert "localToken(true)" in PLATFORM_JS
    assert "tokenPromise = null" in PLATFORM_JS
    assert "topbar-logo" not in DESKTOP_HTML  # marca unica na sidebar
    assert "Library/Application Support/MYRA/local_token" in RUST


def test_code_studio_and_preview_same_tab():
    assert 'data-view="preview"' not in DESKTOP_HTML
    assert 'id="view-preview"' not in DESKTOP_HTML
    assert 'id="preview-frame"' in DESKTOP_HTML
    assert "preview-expanded" in DESKTOP_JS


def test_platform_backend_auth_and_models_real():
    import agent
    from fastapi.testclient import TestClient
    from tasks.local_auth import get_or_create_local_token
    client = TestClient(agent.app, raise_server_exceptions=False)
    headers = {"Authorization": "Bearer " + get_or_create_local_token()}
    assert client.get("/identity").status_code == 401
    assert client.get("/identity", headers=headers).status_code == 200
    r = client.get("/models/local", headers=headers)
    assert r.status_code == 200
    assert "models" in r.json() and "selected" in r.json()
