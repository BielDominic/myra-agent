# -*- coding: utf-8 -*-
"""Dados do usuário e primeira execução (clean-install).

Cada usuário tem a própria pasta de dados (MYRA_DATA_DIR, ou
%LOCALAPPDATA%\\MYRA no Windows, ~/Library/Application Support/MYRA
no macOS, ou ~/.local/share/myra no Linux). Nada de outra
pessoa vem no repositório: memória/histórico começam vazios, conectores
começam desconectados e só funcionam com as credenciais do próprio
usuário. Configurações salvas aqui nunca incluem segredos (whitelist).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from tasks.identity import normalize_lang
from tasks.version import VERSION

# Só chaves não-secretas podem ser persistidas pelo assistente/interface.
ALLOWED_SETTINGS = {
    "language", "chat_model", "model_mode", "model_routing_auto", "model_fallback", "remira_model", "user_name", "user_age", "city",
    "permissions", "connectors_opt_in", "local_only", "widget_autostart", "light_mode", "auto_update", "obsidian_vault",
    "llm_provider", "llm_base_url", "llm_model", "browser_profile_mode",
}
_SECRET = re.compile(r"token|password|senha|secret|api[_-]?key|credential", re.I)

# Arquivos de estado conhecidos dentro da pasta de dados (export/reset).
_STATE_FILES = (
    "settings.json", "onboarding.json", "myra_chat_memory.json",
    "myra_conversations.json", "myra_openwebui_chat_memory.json",  # legado: só export, nunca apagado na migração
    "features.sqlite3", "structured_memory.sqlite3", "myra_tasks.sqlite3",
    "telegram_chat_memory.json", "telegram_chat_first_messages.json",
    "telegram_chat_model", "browser_bridge.sqlite3", "update_state.json", "consent.json", "local_lock.json",
    "goals.sqlite3", "learning.sqlite3", "proactive.sqlite3",
    "home_assistant.json", "context_consent.json",
)


def data_dir() -> Path:
    configured = os.environ.get("MYRA_DATA_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    if sys.platform == "win32":
        # Estavel por utilizador, independente de LOCALAPPDATA herdado
        # por lancadores diferentes (aceite nao pode "sumir" entre
        # entradas porque cada lancador aponta para outra pasta).
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local_app_data) if local_app_data else \
            Path.home() / "AppData" / "Local"
        return base / "MYRA"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "MYRA"
    return Path.home() / ".local" / "share" / "myra"


def workspace_dir() -> Path:
    """Workspace do agente: env > instalação legada existente > pasta do usuário.

    A instalação legada (C:\\computer-agent) só é usada se já existir na
    máquina — usuário novo nunca herda caminho de outra pessoa.
    """
    configured = os.environ.get("MYRA_WORKSPACE", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    legacy = Path(r"C:\computer-agent\workspace")
    try:
        if legacy.is_dir():
            return legacy
    except OSError:
        pass
    return data_dir() / "workspace"


def _read_json(path: Path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, type(default)) else default
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def settings_path() -> Path:
    return data_dir() / "settings.json"


def load_settings() -> dict:
    raw = _read_json(settings_path(), {})
    return {k: v for k, v in raw.items() if k in ALLOWED_SETTINGS and not _SECRET.search(k)}


def save_settings(values: dict) -> dict:
    current = load_settings()
    for key, value in (values or {}).items():
        if key in ALLOWED_SETTINGS and not _SECRET.search(str(key)):
            current[key] = value
    if "language" in current:
        current["language"] = normalize_lang(current["language"])
    if values and ("user_name" in values or "user_age" in values):
        if values.get("user_name") is None and values.get("user_age") is None:
            current.pop("user_name", None); current.pop("user_age", None)
        else:
            name, age = validate_profile(current.get("user_name"), current.get("user_age"), current.get("language", "pt-BR"))
            current["user_name"], current["user_age"] = name, age
    _write_json(settings_path(), current)
    return current


def validate_profile(name, age, lang="pt-BR"):
    en = normalize_lang(lang) == "en"
    clean_name = " ".join(str(name or "").split())[:80]
    if not clean_name:
        raise ValueError("Tell Myra what to call you." if en else "Diga como a Myra deve chamar você.")
    try:
        clean_age = int(age)
    except (TypeError, ValueError):
        raise ValueError("Enter your age in years." if en else "Informe sua idade em anos.")
    if isinstance(age, bool) or clean_age < 3 or clean_age > 120:
        raise ValueError("Age must be between 3 and 120." if en else "A idade deve estar entre 3 e 120 anos.")
    return clean_name, clean_age


def profile() -> dict:
    settings = load_settings()
    return {"user_name": settings.get("user_name"), "user_age": settings.get("user_age"),
            "language": settings.get("language") or "pt-BR"}


def save_profile(name, age, lang=None) -> dict:
    current = profile()
    clean_name, clean_age = validate_profile(
        current["user_name"] if name is None else name,
        current["user_age"] if age is None else age,
        lang or current["language"])
    save_settings({"user_name": clean_name, "user_age": clean_age})
    return profile()


def age_guidance(age, lang="pt-BR") -> str:
    en = normalize_lang(lang) == "en"
    try: age = int(age)
    except (TypeError, ValueError): return ""
    if age < 13:
        return ("The user is under 13: use simple, safe, age-appropriate language; avoid adult, violent, sexual, gambling, alcohol or dangerous content; suggest a trusted adult for sensitive topics."
                if en else "O usuário tem menos de 13 anos: use linguagem simples, segura e adequada à idade; evite conteúdo adulto, violento, sexual, apostas, álcool ou perigoso; sugira um adulto de confiança em temas sensíveis.")
    if age < 18:
        return ("The user is a minor: keep content and recommendations age-appropriate, avoid adult/gambling/alcohol/dangerous content, and encourage a trusted adult for sensitive decisions."
                if en else "O usuário é menor de idade: mantenha conteúdo e recomendações adequados à idade, evite conteúdo adulto/apostas/álcool/perigoso e incentive um adulto de confiança em decisões sensíveis.")
    if age >= 65:
        return ("Prefer clear steps, readable pacing and practical relevance; do not assume limitations from age."
                if en else "Prefira passos claros, ritmo legível e relevância prática; não presuma limitações por causa da idade.")
    return ("Use age only for relevance and content suitability, never for sensitive inferences."
            if en else "Use a idade só para relevância e adequação de conteúdo, nunca para inferências sensíveis.")


def personalization_prompt(lang="pt-BR") -> str:
    p = profile(); en = normalize_lang(lang) == "en"; parts=[]
    if p.get("user_name"):
        parts.append((f"Call the user {p['user_name']} naturally in greetings and when it helps; do not repeat the name in every sentence."
                      if en else f"Chame o usuário de {p['user_name']} naturalmente em saudações e quando ajudar; não repita o nome em toda frase."))
    guidance=age_guidance(p.get("user_age"), lang)
    if guidance: parts.append(guidance)
    return " ".join(parts)


def onboarding_status() -> dict:
    state = _read_json(data_dir() / "onboarding.json", {})
    settings = load_settings()
    return {
        "completed": bool(state.get("completed")),
        "skipped": bool(state.get("skipped")),
        "language": settings.get("language") or state.get("language") or "pt-BR",
        "version": VERSION,
        "data_dir": str(data_dir()),
        "workspace_dir": str(workspace_dir()),
        "settings": settings, "profile": profile(),
        "profile_complete": bool(settings.get("user_name") and settings.get("user_age")),
    }


def complete_onboarding(payload: dict) -> dict:
    payload = payload or {}
    skipped = bool(payload.get("skip"))
    name, age = validate_profile(payload.get("user_name"), payload.get("user_age"), payload.get("language") or "pt-BR")
    settings = save_settings({
        "language": normalize_lang(payload.get("language") or "pt-BR"),
        "chat_model": str(payload.get("chat_model") or "").strip()[:200] or None,
        "user_name": name, "user_age": age,
        "city": str(payload.get("city") or "").strip()[:120] or None,
        "permissions": payload.get("permissions") if isinstance(payload.get("permissions"), dict) else {},
        "connectors_opt_in": [str(c)[:60] for c in (payload.get("connectors") or [])][:30],
        "local_only": bool(payload.get("local_only") or skipped),
    })
    settings = {k: v for k, v in settings.items() if v is not None}
    _write_json(settings_path(), settings)
    _write_json(data_dir() / "onboarding.json", {
        "completed": True, "skipped": skipped,
        "language": settings.get("language", "pt-BR"),
        "completed_at": time.time(), "version": VERSION,
    })
    return onboarding_status()


def export_user_data() -> dict:
    """Exporta configurações (sem segredos) e inventário dos dados locais."""
    files = []
    for name in _STATE_FILES:
        path = data_dir() / name
        if path.is_file():
            files.append({"name": name, "bytes": path.stat().st_size})
    return {
        "version": VERSION, "exported_at": time.time(),
        "data_dir": str(data_dir()), "settings": load_settings(),
        "onboarding": _read_json(data_dir() / "onboarding.json", {}),
        "files": files,
        "note": "Segredos/chaves nunca entram na exportação.",
    }


def reset_user_data(confirm: bool) -> dict:
    """Apaga os dados locais do próprio usuário (não apaga o código)."""
    if confirm is not True:
        raise ValueError("reset exige confirm=true")
    removed = []
    base = data_dir()
    for name in _STATE_FILES:
        path = base / name
        if path.is_file():
            path.unlink()
            removed.append(name)
    plugins = base / "plugins"
    if plugins.is_dir():
        shutil.rmtree(plugins)
        removed.append("plugins/")
    return {"removed": removed, "data_dir": str(base),
            "note": "Memória, histórico e configurações apagados; código e chaves do ambiente intactos."}
