# -*- coding: utf-8 -*-
"""Login local da Myra: bloqueio com PIN ou senha, logout e biometria
opcional do sistema operacional.

- O segredo nunca é guardado: só PBKDF2-HMAC-SHA256 com salt aleatório,
  na pasta de dados (fora do repositório, sobrevive à atualização).
- Sessão local única: bloquear (logout) trava a API inteira (423) até
  desbloquear; rotas /lock/* e /health continuam acessíveis.
- Tentativas erradas têm espera crescente; bloqueio automático por
  inatividade é opcional (0 = nunca).
- Biometria é opcional e usa o verificador do próprio sistema
  (Windows Hello, Touch ID, fprintd); sem ele, estado honesto.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import shutil
import subprocess
import sys
import threading
import time

_ITERATIONS = 240_000
_lock = threading.Lock()
_state = {"unlocked": True, "last_activity": time.time(),
          "failures": 0, "blocked_until": 0.0}


def _path():
    from tasks import user_data
    return user_data.data_dir() / "local_lock.json"


def _load() -> dict:
    try:
        raw = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _save(cfg: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)


def _hash(secret: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"),
                               salt, iterations)


def _validate(kind: str, secret: str) -> None:
    if kind == "pin":
        if not (secret.isdigit() and 4 <= len(secret) <= 8):
            raise ValueError("PIN deve ter de 4 a 8 dígitos")
    elif kind == "password":
        if len(secret) < 6:
            raise ValueError("senha deve ter pelo menos 6 caracteres")
    else:
        raise ValueError("tipo deve ser pin ou password")


def biometric_method() -> str | None:
    if sys.platform == "win32":
        return "windows-hello"
    if sys.platform == "darwin":
        return "touch-id" if shutil.which("swift") else None
    return "fprintd" if shutil.which("fprintd-verify") else None


def status() -> dict:
    cfg = _load()
    enabled = bool(cfg.get("enabled"))
    with _lock:
        _maybe_auto_lock(cfg)
        unlocked = _state["unlocked"] or not enabled
        wait = max(0, int(_state["blocked_until"] - time.time()))
    return {
        "status": "ok", "enabled": enabled, "locked": enabled and not unlocked,
        "kind": cfg.get("kind"), "auto_lock_minutes":
            int(cfg.get("auto_lock_minutes") or 0),
        "biometric_enabled": bool(cfg.get("biometric_enabled")),
        "biometric_method": biometric_method(),
        "retry_after_seconds": wait,
    }


def _maybe_auto_lock(cfg: dict) -> None:
    minutes = int(cfg.get("auto_lock_minutes") or 0)
    if (cfg.get("enabled") and minutes > 0 and _state["unlocked"]
            and time.time() - _state["last_activity"] > minutes * 60):
        _state["unlocked"] = False


def touch() -> None:
    with _lock:
        _state["last_activity"] = time.time()


def is_locked() -> bool:
    cfg = _load()
    if not cfg.get("enabled"):
        return False
    with _lock:
        _maybe_auto_lock(cfg)
        return not _state["unlocked"]


def setup(kind: str, secret: str, current: str = "",
          auto_lock_minutes: int = 0,
          biometric_enabled: bool = False) -> dict:
    _validate(kind, secret or "")
    cfg = _load()
    if cfg.get("enabled") and not _verify(cfg, current or ""):
        raise PermissionError("confirme o PIN/senha atual para trocar")
    salt = secrets.token_bytes(16)
    _save({
        "enabled": True, "kind": kind,
        "salt": salt.hex(),
        "hash": _hash(secret, salt, _ITERATIONS).hex(),
        "iterations": _ITERATIONS,
        "auto_lock_minutes": max(0, min(1440, int(auto_lock_minutes or 0))),
        "biometric_enabled": bool(biometric_enabled)
        and biometric_method() is not None,
    })
    with _lock:
        _state.update(unlocked=True, failures=0, blocked_until=0.0,
                      last_activity=time.time())
    return status()


def _verify(cfg: dict, secret: str) -> bool:
    try:
        salt = bytes.fromhex(cfg["salt"])
        expected = bytes.fromhex(cfg["hash"])
        iterations = int(cfg.get("iterations") or _ITERATIONS)
    except (KeyError, ValueError):
        return False
    return hmac.compare_digest(_hash(secret, salt, iterations), expected)


def unlock(secret: str) -> dict:
    cfg = _load()
    if not cfg.get("enabled"):
        return status()
    with _lock:
        wait = _state["blocked_until"] - time.time()
    if wait > 0:
        raise PermissionError(
            f"muitas tentativas; aguarde {int(wait) + 1} segundos")
    if not _verify(cfg, secret or ""):
        with _lock:
            _state["failures"] += 1
            if _state["failures"] >= 5:
                _state["blocked_until"] = time.time() + min(
                    300, 15 * (2 ** (_state["failures"] - 5)))
        raise PermissionError("PIN/senha incorreto")
    with _lock:
        _state.update(unlocked=True, failures=0, blocked_until=0.0,
                      last_activity=time.time())
    return status()


def lock() -> dict:
    """Logout local: trava até desbloquear de novo."""
    with _lock:
        _state["unlocked"] = False
    return status()


def remove(current: str) -> dict:
    cfg = _load()
    if cfg.get("enabled") and not _verify(cfg, current or ""):
        raise PermissionError("confirme o PIN/senha atual para remover")
    try:
        _path().unlink()
    except OSError:
        pass
    with _lock:
        _state.update(unlocked=True, failures=0, blocked_until=0.0)
    return status()


def update_settings(current: str, auto_lock_minutes=None,
                    biometric_enabled=None) -> dict:
    cfg = _load()
    if not cfg.get("enabled"):
        raise ValueError("bloqueio local não está ativado")
    if not _verify(cfg, current or ""):
        raise PermissionError("confirme o PIN/senha atual")
    if auto_lock_minutes is not None:
        cfg["auto_lock_minutes"] = max(
            0, min(1440, int(auto_lock_minutes)))
    if biometric_enabled is not None:
        cfg["biometric_enabled"] = bool(biometric_enabled) \
            and biometric_method() is not None
    _save(cfg)
    return status()


def _verify_biometric_os() -> bool:
    """Prompt real do sistema operacional; True só se o SO confirmar."""
    method = biometric_method()
    try:
        if method == "windows-hello":
            script = (
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime;"
                "$null=[Windows.Security.Credentials.UI."
                "UserConsentVerifier,Windows.Security.Credentials.UI,"
                "ContentType=WindowsRuntime];"
                "$op=[Windows.Security.Credentials.UI."
                "UserConsentVerifier]::RequestVerificationAsync("
                "'Desbloquear a Myra');"
                "$task=[System.WindowsRuntimeSystemExtensions]::"
                "AsTask($op);$task.Wait();"
                "if($task.Result -eq 'Verified'){exit 0}else{exit 1}")
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True, timeout=120)
            return result.returncode == 0
        if method == "touch-id":
            swift = (
                "import LocalAuthentication\n"
                "let ctx=LAContext();var err:NSError?\n"
                "guard ctx.canEvaluatePolicy("
                ".deviceOwnerAuthenticationWithBiometrics,error:&err)"
                " else{exit(1)}\n"
                "let sem=DispatchSemaphore(value:0);var ok=false\n"
                "ctx.evaluatePolicy("
                ".deviceOwnerAuthenticationWithBiometrics,"
                "localizedReason:\"Desbloquear a Myra\"){s,_ in "
                "ok=s;sem.signal()}\n"
                "sem.wait();exit(ok ? 0 : 1)\n")
            result = subprocess.run(["swift", "-"], input=swift,
                                    capture_output=True, text=True,
                                    timeout=120)
            return result.returncode == 0
        if method == "fprintd":
            result = subprocess.run(["fprintd-verify"],
                                    capture_output=True, timeout=120)
            return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
    return False


def unlock_biometric() -> dict:
    cfg = _load()
    if not cfg.get("enabled"):
        return status()
    if not cfg.get("biometric_enabled"):
        raise PermissionError("biometria não está ativada nas configurações")
    if biometric_method() is None:
        raise PermissionError(
            "este computador não tem verificador biométrico disponível")
    if not _verify_biometric_os():
        raise PermissionError("biometria não confirmada")
    with _lock:
        _state.update(unlocked=True, failures=0, blocked_until=0.0,
                      last_activity=time.time())
    return status()
