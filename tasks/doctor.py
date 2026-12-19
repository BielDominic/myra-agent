# -*- coding: utf-8 -*-
"""Doctor/diagnóstico + instalação de um clique (bloco 0.26.39).

Verifica de verdade: Python, módulos core, pasta de dados (escrita e
permissões), espaço em disco, motores/modelos locais e identidade
oficial. Correções só com aprovação explícita, uma a uma reportadas:
criar/restringir a pasta de dados, arrancar o Ollama instalado e
instalar módulos Python em falta (pip, lista fechada). O que não dá
para corrigir sozinha (instalar Ollama, baixar modelo, permissões do
sistema) vem com instrução clara — nunca sucesso fingido.
"""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from tasks import engines as _engines
from tasks import user_data as _user_data
from tasks.version import VERSION

# módulo importável -> pacote pip (lista fechada; nada fora daqui instala)
CORE_MODULES = {
    "fastapi": "fastapi", "uvicorn": "uvicorn", "pydantic": "pydantic",
    "requests": "requests", "PIL": "Pillow", "psutil": "psutil",
    "yaml": "PyYAML", "jinja2": "Jinja2", "yt_dlp": "yt-dlp",
}


def _check(check_id, ok, detail_pt, detail_en, fix=None):
    return {"id": check_id, "ok": bool(ok), "detail_pt": detail_pt,
            "detail_en": detail_en, "fix": fix}


def diagnose(check_engines=True) -> dict:
    checks = []
    python_ok = sys.version_info >= (3, 11)
    checks.append(_check(
        "python", python_ok,
        f"Python {platform.python_version()} ({sys.executable})",
        f"Python {platform.python_version()} ({sys.executable})",
        None if python_ok else "install-python"))
    missing = [name for name in CORE_MODULES
               if importlib.util.find_spec(name) is None]
    checks.append(_check(
        "modules", not missing,
        "Módulos core todos presentes." if not missing
        else f"Faltam módulos: {', '.join(missing)}.",
        "All core modules present." if not missing
        else f"Missing modules: {', '.join(missing)}.",
        "install-modules" if missing else None))
    data_dir = _user_data.data_dir()
    writable = data_dir.is_dir() and os.access(data_dir, os.W_OK)
    checks.append(_check(
        "data-dir", writable,
        f"Pasta de dados {'gravável' if writable else 'em falta/sem escrita'}: {data_dir}",
        f"Data folder {'writable' if writable else 'missing/not writable'}: {data_dir}",
        None if writable else "create-data-dir"))
    if data_dir.is_dir() and not sys.platform.startswith("win"):
        mode = stat.S_IMODE(data_dir.stat().st_mode)
        private = mode & 0o077 == 0
        checks.append(_check(
            "data-permissions", private,
            "Pasta de dados privada (só você)." if private
            else "Pasta de dados legível por outros utilizadores.",
            "Data folder is private (only you)." if private
            else "Data folder is readable by other users.",
            None if private else "restrict-data-dir"))
    try:
        free_gb = shutil.disk_usage(
            data_dir if data_dir.exists() else Path.home()).free / 1e9
    except OSError:
        free_gb = None
    checks.append(_check(
        "disk", free_gb is None or free_gb >= 2,
        f"Espaço livre: {free_gb:.1f} GB." if free_gb is not None
        else "Espaço livre não mensurável.",
        f"Free space: {free_gb:.1f} GB." if free_gb is not None
        else "Free space not measurable."))
    brand = (Path(__file__).resolve().parent.parent
             / "assets" / "brand" / "manifest.json")
    checks.append(_check(
        "identity", brand.is_file(),
        "Identidade oficial (M prateado) presente." if brand.is_file()
        else "Fonte da identidade oficial em falta — atualize a Myra.",
        "Official identity (silver M) present." if brand.is_file()
        else "Official identity source missing — update Myra."))
    engines_info = None
    if check_engines:
        engines_info = _engines.detect_engines(start_service=False)
        available = engines_info["available_models"]
        ollama = next(e for e in engines_info["engines"]
                      if e["id"] == "ollama")
        fix = None
        if not available:
            fix = "start-ollama" if ollama["installed"] and not ollama["running"] \
                else "install-model"
        checks.append(_check(
            "models", bool(available),
            f"{len(available)} modelo(s) local(is) a responder."
            if available else
            "Nenhum modelo local a responder (abra o Ollama/LM Studio/"
            "llama-server ou baixe um modelo).",
            f"{len(available)} local model(s) responding."
            if available else
            "No local model responding (open Ollama/LM Studio/"
            "llama-server or download a model).",
            fix))
    ready = all(c["ok"] for c in checks)
    return {"version": VERSION, "platform": platform.system(),
            "ready": ready, "checks": checks,
            "missing_modules": missing,
            "engines": engines_info,
            "fixes_available": [c["fix"] for c in checks if c["fix"]]}


def _fix_create_data_dir():
    path = _user_data.data_dir()
    path.mkdir(parents=True, exist_ok=True)
    return os.access(path, os.W_OK)


def _fix_restrict_data_dir():
    path = _user_data.data_dir()
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        return True  # %LOCALAPPDATA% já é por utilizador
    path.chmod(0o700)
    return stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def _fix_install_modules(runner=None):
    missing = [CORE_MODULES[name] for name in CORE_MODULES
               if importlib.util.find_spec(name) is None]
    if not missing:
        return True
    run = runner or (lambda cmd: subprocess.run(
        cmd, capture_output=True, text=True, timeout=600))
    proc = run([sys.executable, "-m", "pip", "install", *missing])
    return getattr(proc, "returncode", 1) == 0


def _fix_start_ollama():
    from tasks import local_models
    if local_models.detect(start_service=False)["ollama_running"]:
        return True
    return bool(local_models._start_ollama())


_FIXES = {
    "create-data-dir": _fix_create_data_dir,
    "restrict-data-dir": _fix_restrict_data_dir,
    "install-modules": _fix_install_modules,
    "start-ollama": _fix_start_ollama,
}
_MANUAL = {
    "install-python": ("Instale Python 3.11+ (python.org) e reabra a Myra.",
                       "Install Python 3.11+ (python.org) and reopen Myra."),
    "install-model": ("Instale o Ollama (ollama.com) ou LM Studio, baixe um "
                      "modelo e volte ao Doctor.",
                      "Install Ollama (ollama.com) or LM Studio, download a "
                      "model and return to Doctor."),
}


def fix(fix_id, approved=False, runner=None) -> dict:
    """Uma correção, só com aprovação. Manuais devolvem instrução."""
    if fix_id in _MANUAL:
        pt, en = _MANUAL[fix_id]
        return {"fix": fix_id, "applied": False, "manual": True,
                "instruction_pt": pt, "instruction_en": en}
    if fix_id not in _FIXES:
        raise ValueError(f"correção desconhecida: {fix_id}")
    if not approved:
        return {"fix": fix_id, "applied": False, "needs_approval": True,
                "note_pt": "Confirme para a Myra aplicar esta correção.",
                "note_en": "Confirm to let Myra apply this fix."}
    try:
        if fix_id == "install-modules":
            ok = _fix_install_modules(runner=runner)
        else:
            ok = _FIXES[fix_id]()
    except Exception as exc:
        return {"fix": fix_id, "applied": False,
                "error": f"{type(exc).__name__}: {exc}"}
    return {"fix": fix_id, "applied": bool(ok)}


def one_click_install(approved=False, runner=None) -> dict:
    """Um clique: diagnostica e aplica, com aprovação, o que dá para corrigir."""
    before = diagnose()
    if not approved:
        return {"applied": False, "needs_approval": True,
                "fixes_available": before["fixes_available"],
                "diagnosis": before,
                "note_pt": "Confirme para instalar/corrigir o que falta.",
                "note_en": "Confirm to install/fix what is missing."}
    results = [fix(fix_id, approved=True, runner=runner)
               for fix_id in before["fixes_available"]]
    after = diagnose()
    return {"applied": True, "results": results, "ready": after["ready"],
            "diagnosis": after}
