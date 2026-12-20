# -*- coding: utf-8 -*-
"""Navegador da Myra via CDP, sem extensão.

A Myra lança o Chrome/Chromium com a porta de depuração presa ao
127.0.0.1 e conecta pelo Chrome DevTools Protocol
(``connect_over_cdp``). Por padrão usa um perfil próprio persistente
da Myra: o usuário faz login uma vez nessa janela e os cookies ficam
salvos só nesse perfil, sem misturar com o Chrome pessoal.

O perfil pessoal do usuário é opcional nas configurações. Limitação
honesta: o Chrome atual pode recusar a porta de depuração no perfil
principal, principalmente se ele já estiver aberto sem essa porta.
Nesse caso devolvemos erro claro; nunca trocamos silenciosamente para
o perfil da Myra fingindo que é o perfil do usuário.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from tasks import user_data

MODE_MYRA = "myra"
MODE_USER = "user"
MODES = (MODE_MYRA, MODE_USER)

USER_MODE_LIMITATION = (
    "O Chrome pode recusar o controle no seu perfil principal, "
    "principalmente se ele já estiver aberto. Se isso acontecer, feche "
    "o Chrome e tente de novo, ou volte para o perfil da Myra."
)


class BrowserCDPError(RuntimeError):
    """Erro honesto de abertura/conexão do navegador via CDP."""


def profile_mode() -> str:
    configured = os.environ.get("MYRA_BROWSER_PROFILE_MODE", "").strip().lower()
    if configured in MODES:
        return configured
    saved = str(user_data.load_settings().get("browser_profile_mode") or "").strip().lower()
    return saved if saved in MODES else MODE_MYRA


def set_profile_mode(mode: str) -> str:
    mode = str(mode or "").strip().lower()
    if mode not in MODES:
        raise ValueError("Modo de perfil inválido: use 'myra' ou 'user'.")
    user_data.save_settings({"browser_profile_mode": mode})
    return mode


def myra_profile_dir() -> Path:
    configured = (
        os.environ.get("MYRA_BROWSER_PROFILE", "").strip()
        or os.environ.get("MYRA_CHROME_PROFILE", "").strip()
    )
    if configured:
        return Path(configured).expanduser()
    novo = user_data.data_dir() / "browser_profile"
    if novo.exists():
        return novo
    # Preserva logins do perfil dedicado que versões anteriores já
    # criaram ao lado do workspace legado; usuário novo usa a pasta
    # de dados dele e não herda caminho de ninguém.
    legado = user_data.workspace_dir().parent / "chrome_profile"
    try:
        if legado.is_dir() and any(legado.iterdir()):
            return legado
    except OSError:
        pass
    return novo


def user_profile_dir() -> Path:
    configured = os.environ.get("MYRA_USER_CHROME_PROFILE", "").strip()
    if configured:
        return Path(configured).expanduser()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local) if local else Path.home() / "AppData" / "Local"
        return base / "Google" / "Chrome" / "User Data"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    return Path.home() / ".config" / "google-chrome"


def profile_dir(mode: str | None = None) -> Path:
    return user_profile_dir() if (mode or profile_mode()) == MODE_USER else myra_profile_dir()


def _candidate_executables(playwright=None) -> list[Path]:
    configured = os.environ.get("MYRA_CHROME_EXECUTABLE", "").strip()
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured).expanduser())
    if sys.platform == "win32":
        roots = [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        for root in roots:
            if root:
                candidates.append(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe")
                candidates.append(Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    elif sys.platform == "darwin":
        candidates.extend([
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ])
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    if playwright is not None:
        try:
            bundled = playwright.chromium.executable_path
        except Exception:
            bundled = ""
        if bundled:
            candidates.append(Path(bundled))
    seen: set[str] = set()
    unique: list[Path] = []
    for candidate in candidates:
        key = str(candidate)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def find_executable(playwright=None) -> Path | None:
    for candidate in _candidate_executables(playwright):
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def launch_args(executable: Path, profile: Path) -> list[str]:
    return [
        str(executable),
        "--remote-debugging-address=127.0.0.1",
        "--remote-debugging-port=0",
        f"--user-data-dir={profile}",
        "--profile-directory=Default",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-features=IsolateOrigins,site-per-process",
        "about:blank",
    ]


def _endpoint_from_profile(profile: Path) -> str | None:
    try:
        lines = (profile / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()
        port = int(lines[0].strip())
    except (OSError, ValueError, IndexError):
        return None
    if not 1 <= port <= 65535:
        return None
    return f"http://127.0.0.1:{port}"


def _endpoint_alive(endpoint: str | None) -> bool:
    if not endpoint:
        return False
    try:
        with urllib.request.urlopen(endpoint + "/json/version", timeout=1.5) as response:
            data = json.loads(response.read().decode("utf-8"))
        return bool(data.get("webSocketDebuggerUrl") or data.get("Browser"))
    except Exception:
        return False


def status(connected: bool = False) -> dict:
    mode = profile_mode()
    profile = profile_dir(mode)
    endpoint = _endpoint_from_profile(profile)
    return {
        "status": "ok",
        "mode": mode,
        "profile_mode": mode,
        "profile_label": "Perfil da Myra" if mode == MODE_MYRA else "Meu perfil do Chrome",
        "profile_dir": str(profile),
        "extension_required": False,
        "transport": "cdp",
        "connected": bool(connected or _endpoint_alive(endpoint)),
        "limitation": USER_MODE_LIMITATION if mode == MODE_USER else "",
        "login_hint": (
            "Faça login uma vez na janela do navegador da Myra; fica salvo só no perfil dela."
            if mode == MODE_MYRA else USER_MODE_LIMITATION
        ),
    }


def connect(playwright, *, timeout_seconds: float = 20.0) -> dict:
    """Lança/anexa ao Chrome via CDP e devolve browser/context/page.

    Não usa extensão nem fila de polling. Se já houver um Chrome do
    perfil escolhido escutando em 127.0.0.1, anexa nele e preserva as
    abas/logins. Processo lançado por nós volta em ``process`` para o
    chamador encerrar só o que ele mesmo abriu.
    """
    mode = profile_mode()
    profile = profile_dir(mode)
    profile.mkdir(parents=True, exist_ok=True)

    endpoint = _endpoint_from_profile(profile)
    process = None
    attached_existing = _endpoint_alive(endpoint)
    if not attached_existing:
        executable = find_executable(playwright)
        if executable is None:
            raise BrowserCDPError(
                "Não encontrei Chrome, Edge ou Chromium neste computador. "
                "Instale o Google Chrome para a Myra usar o navegador sem extensão."
            )
        # Um DevToolsActivePort velho apontaria para uma porta morta.
        try:
            (profile / "DevToolsActivePort").unlink()
        except OSError:
            pass
        try:
            process = subprocess.Popen(
                launch_args(executable, profile),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise BrowserCDPError(f"Não consegui abrir o navegador via CDP: {exc}") from exc
        deadline = time.monotonic() + max(3.0, float(timeout_seconds))
        endpoint = None
        while time.monotonic() < deadline:
            candidate = _endpoint_from_profile(profile)
            if _endpoint_alive(candidate):
                endpoint = candidate
                break
            if process.poll() is not None:
                break
            time.sleep(0.2)
        if not endpoint:
            if process.poll() is None:
                process.terminate()
            if mode == MODE_USER:
                raise BrowserCDPError(
                    "Não consegui controlar o seu perfil do Chrome via CDP. "
                    + USER_MODE_LIMITATION
                )
            raise BrowserCDPError(
                "O navegador abriu, mas não respondeu na porta local de controle (CDP). "
                "Feche a janela do navegador da Myra e tente de novo."
            )

    try:
        browser = playwright.chromium.connect_over_cdp(endpoint)
    except Exception as exc:
        if process is not None and process.poll() is None:
            process.terminate()
        raise BrowserCDPError(f"Falha ao conectar no navegador via CDP: {exc}") from exc

    contexts = list(browser.contexts)
    context = contexts[0] if contexts else browser.new_context()
    pages = list(context.pages)
    page = pages[0] if pages else context.new_page()
    return {
        "browser": browser,
        "context": context,
        "page": page,
        "process": process,
        "endpoint": endpoint,
        "mode": mode,
        "profile_dir": str(profile),
        "attached_existing": attached_existing,
        "transport": "cdp",
        "extension_required": False,
    }
