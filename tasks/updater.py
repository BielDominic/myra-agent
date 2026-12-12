# -*- coding: utf-8 -*-
"""Atualização da Myra pela interface, sem fingir.

Canais reais, nesta ordem (MYRA_UPDATE_CHANNEL=auto|release|branch):
1. release: última release do GitHub (API pública, sem chave). Aplica o
   zipball/asset .zip com verificação de integridade (digest SHA-256 da
   API quando presente), backup do código atual, troca preservando dados
   do usuário (que vivem fora do repo) e rollback se algo falhar.
2. branch: quando não há release publicada, compara o commit local com o
   HEAD da branch configurada e aplica com `git pull --ff-only`, com
   rollback para o commit anterior se falhar. (Publicar workflows via
   app do GitHub retorna 403 neste projeto, então o canal não depende de
   GitHub Actions nem de release automatizada.)

Sem rede, sem repo válido ou sem canal: estado honesto + caminho de
configuração (MYRA_UPDATE_REPO / MYRA_UPDATE_BRANCH / MYRA_UPDATE_CHANNEL).
Nunca apaga .env, venv, .git, workspace, notas ou a pasta de dados.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import re
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

from tasks.console import sem_janela
from tasks.user_data import data_dir, load_settings, save_settings
from tasks.version import DEFAULT_UPDATE_BRANCH, DEFAULT_UPDATE_REPO, VERSION

ROOT = Path(__file__).resolve().parent.parent
_PRESERVE = {".git", ".env", "venv", ".venv", "workspace", "notes.txt",
             "chrome_profile", "chromium_profile", "screenshots",
             "__pycache__", "logs", "data", ".myra", "backups",
             "diff-local-myra.patch"}
# Diretorios de codigo conhecidos: se a versao nova nao os traz, sao
# restos da versao antiga e saem na substituicao (dados nao entram).
_CODE_DIRS = {"src", "tasks", "scripts", "docs", "tests", "clients",
              "platform", "tools", "src-tauri", "assets", "extensions"}
_UA = {"User-Agent": "MyraAgent-Updater/1.0", "Accept": "application/vnd.github+json",
       "Cache-Control": "no-cache"}


def _repo() -> str:
    return os.environ.get("MYRA_UPDATE_REPO", "").strip() or DEFAULT_UPDATE_REPO


def _branch() -> str:
    return os.environ.get("MYRA_UPDATE_BRANCH", "").strip() or DEFAULT_UPDATE_BRANCH


def _channel() -> str:
    value = os.environ.get("MYRA_UPDATE_CHANNEL", "auto").strip().lower()
    return value if value in {"auto", "release", "branch"} else "auto"


def _state_path() -> Path:
    return data_dir() / "update_state.json"


def _save_state(state: dict) -> dict:
    state = {**state, "version": VERSION, "updated_at": time.time()}
    try:
        _state_path().parent.mkdir(parents=True, exist_ok=True)
        _state_path().write_text(json.dumps(state, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
    except OSError:
        pass
    return state


def status() -> dict:
    state = {}
    try:
        state = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
    return {
        "current_version": VERSION,
        "repo": _repo(), "branch": _branch(), "channel": _channel(),
        "state": state.get("state", "idle"),
        "progress": state.get("progress"),
        "message": state.get("message", ""),
        "latest": state.get("latest"),
        "update_available": bool(state.get("update_available")),
        "restart_required": bool(state.get("restart_required")),
        "auto_update": bool(load_settings().get("auto_update", False)),
        "config_hint": ("Configure MYRA_UPDATE_REPO (dono/repo), MYRA_UPDATE_BRANCH e "
                        "MYRA_UPDATE_CHANNEL=auto|release|branch no ambiente."),
    }


def _version_tuple(value):
    parts=[]
    for chunk in str(value or "").strip().lstrip("v").split("."):
        digits="".join(c for c in chunk if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple((parts+[0,0,0])[:3])


def _is_newer(candidate, current=None):
    return _version_tuple(candidate) > _version_tuple(current or VERSION)


def _get_json(url, timeout=20):
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _get_text(url, timeout=20):
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def _remote_branch_version(repo, branch, fetch_text):
    """Versão declarada na branch (tasks/version.py), p/ mostrar
    'nova versão X' mesmo sem release publicada. Falha = None."""
    if fetch_text is None:
        return None
    text = None
    for url in (
            f"https://raw.githubusercontent.com/{repo}/{branch}/tasks/version.py"
            f"?v={int(time.time())}",
            f"https://github.com/{repo}/raw/{branch}/tasks/version.py"
            f"?v={int(time.time())}"):
        try:
            text = fetch_text(url)
            if text and "VERSION" in text:
                break
        except Exception:
            text = None
    if not text:
        return None
    match = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', text or "", re.M)
    return match.group(1) if match else None


def _remote_branch_sha(repo, branch):
    try:
        out = subprocess.run(
            ["git", "ls-remote", f"https://github.com/{repo}.git",
             f"refs/heads/{branch}"],
            capture_output=True, text=True, timeout=30, **sem_janela())
        sha = (out.stdout or "").split()[0] if out.stdout.strip() else ""
        return sha if len(sha) == 40 else ""
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return ""


def _local_commit(root: Path):
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=15, **sem_janela())
        return out.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def check(fetch_json=None, root: Path | None = None, fetch_text=None) -> dict:
    """Consulta o GitHub; retorna disponibilidade real ou estado honesto.

    Canal auto compara release E branch: uma release antiga nunca pode
    esconder commits/versão mais novos na branch (bug: 0.26.19 dizia
    "mais recente" com a main em 0.26.22). Nunca oferece downgrade.
    """
    fetch = fetch_json or _get_json
    text_fetch = fetch_text if fetch_text is not None else (
        _get_text if fetch_json is None else None)
    root = root or ROOT
    repo, branch, channel = _repo(), _branch(), _channel()
    base = {"current_version": VERSION, "repo": repo, "branch": branch,
            "channel": channel, "diagnostico": {
                "repo": repo, "branch": branch, "canal": channel,
                "versao_embutida": VERSION},
            "update_available": False, "latest": None,
            "notes": "", "state": "up_to_date", "message": ""}
    if "/" not in repo:
        return _save_state({**base, "state": "not_configured",
                            "message": "MYRA_UPDATE_REPO inválido; use o formato dono/repo."})
    errors, release, branch_info = [], None, None
    if channel in {"auto", "release"}:
        try:
            rel = fetch(f"https://api.github.com/repos/{repo}/releases/latest")
            tag = str(rel.get("tag_name") or "").lstrip("v")
            if tag:
                release = {"kind": "release", "version": tag,
                           "name": rel.get("name") or tag,
                           "url": rel.get("html_url"),
                           "zipball_url": rel.get("zipball_url"),
                           "assets": [{"name": a.get("name"),
                                       "url": a.get("browser_download_url"),
                                       "digest": a.get("digest")}
                                      for a in rel.get("assets") or []],
                           "notes": str(rel.get("body") or "")[:4000]}
        except Exception as exc:  # 404 = nenhuma release publicada ainda
            errors.append(f"release: {type(exc).__name__}")
            if channel == "release":
                return _save_state({**base, "state": "no_release",
                                    "message": ("Nenhuma release válida encontrada no GitHub. "
                                                "Publique uma release ou use "
                                                "MYRA_UPDATE_CHANNEL=branch.")})
    if channel in {"auto", "branch"}:
        # Sem api.github.com: a API pública sem chave limita a 60 req/h
        # e devolvia HTTPError (403), travando o update. Versão vem do
        # raw, SHA do git ls-remote e o zip do codeload — sem limite.
        try:
            remote_version = _remote_branch_version(repo, branch, text_fetch)
            remote_sha = _remote_branch_sha(repo, branch)
            if fetch_json is not None and not remote_sha:
                info = fetch(f"https://api.github.com/repos/{repo}/branches/{branch}")
                remote_sha = str((info.get("commit") or {}).get("sha") or "")
            if not remote_version and not remote_sha:
                raise ValueError("branch inacessível")
            branch_info = {
                "kind": "branch", "branch": branch, "sha": remote_sha,
                "local_sha": _local_commit(root), "version": remote_version,
                "zipball_url": f"https://codeload.github.com/{repo}/zip/refs/heads/{branch}",
                "notes": ""}
        except Exception as exc:
            errors.append(f"branch: {type(exc).__name__}")
    if release is None and branch_info is None:
        return _save_state({**base, "state": "unavailable",
                            "message": ("Não consegui consultar o GitHub agora. "
                                        "Verifique sua internet e toque em "
                                        "Verificar atualização de novo.")})
    release_newer = bool(release and _is_newer(release["version"]))
    branch_newer = False
    if branch_info:
        rv = branch_info["version"]
        if rv and _is_newer(rv):
            branch_newer = True
        elif rv and _version_tuple(rv) < _version_tuple(VERSION):
            branch_newer = False  # local à frente: nunca downgrade
        elif branch_info["local_sha"] and branch_info["local_sha"] != branch_info["sha"]:
            branch_newer = True
    # Escolhe o candidato mais novo; empate prefere a release (pacote
    # oficial do instalador, baixado e substituido preservando dados).
    # A branch so vence se estiver numa versao maior que a release.
    chosen = None
    if branch_newer and (not release_newer or _version_tuple(
            branch_info["version"] or VERSION) > _version_tuple(release["version"])):
        chosen = branch_info
    elif release_newer:
        chosen = release
    elif branch_newer:
        chosen = branch_info
    if chosen:
        version = chosen.get("version")
        return _save_state({**base, "state": "update_available",
                            "update_available": True, "latest": chosen,
                            "notes": chosen.get("notes", ""),
                            "message": (f"Nova versão {version} disponível."
                                        if version and _is_newer(version)
                                        else "Nova atualização disponível.")})
    latest = branch_info or release
    if branch_info and not branch_info["local_sha"] and not branch_info["version"]:
        message = ("Instalação sem .git e sem versão remota legível: não dá "
                   "para comparar/aplicar pela branch; use uma release ou "
                   "clone o repositório.")
    else:
        message = "Você já está na versão mais recente."
    return _save_state({**base, "state": "up_to_date",
                        "update_available": False, "latest": latest,
                        "notes": (latest or {}).get("notes", ""),
                        "message": message})


def _download(url, dest: Path, timeout=300):
    req = urllib.request.Request(url, headers=_UA)
    digest = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=timeout) as response, open(dest, "wb") as fh:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
            fh.write(chunk)
    return digest.hexdigest()


def _backup_code(root: Path) -> Path:
    # Único mesmo em atualizações no mesmo segundo (senão copytree colide
    # com o backup anterior e a atualização falha sem aplicar nada).
    base = data_dir() / "update-backup" / time.strftime("%Y%m%d-%H%M%S")
    backup, contador = base, 1
    while backup.exists():
        contador += 1
        backup = base.with_name(f"{base.name}-{contador}")
    backup.mkdir(parents=True)
    for item in root.iterdir():
        if item.name in _PRESERVE:
            continue
        target = backup / item.name
        if item.is_dir():
            shutil.copytree(item, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(item, target)
    return backup


def _restore_code(root: Path, backup: Path) -> None:
    for item in list(root.iterdir()):
        if item.name in _PRESERVE:
            continue
        shutil.rmtree(item) if item.is_dir() else item.unlink()
    for item in backup.iterdir():
        target = root / item.name
        shutil.copytree(item, target) if item.is_dir() else shutil.copy2(item, target)


def _apply_zip(zip_path: Path, root: Path) -> None:
    staging = data_dir() / "update-staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as zf:
        raiz = staging.resolve()
        for member in zf.namelist():  # anti zip-slip
            target = (staging / member).resolve()
            # relative_to, não startswith: "../update-staging-evil/x"
            # tem o prefixo textual do staging mas está fora dele.
            try:
                target.relative_to(raiz)
            except ValueError:
                raise ValueError("zip com caminho fora do destino") from None
        zf.extractall(staging)
    entries = [p for p in staging.iterdir()]
    source = entries[0] if len(entries) == 1 and entries[0].is_dir() else staging
    if not (source / "agent.py").exists():
        raise ValueError("pacote de atualização sem agent.py; nada foi aplicado")
    # Configuracao local do dono (ex.: config/oauth_apps.json com os
    # IDs registrados nesta maquina) nunca e sobrescrita pelo pacote.
    config_local = {}
    config_dir = root / "config"
    if config_dir.is_dir():
        for f in config_dir.glob("*.json"):
            try:
                config_local[f.name] = f.read_bytes()
            except OSError:
                pass
    novos = {item.name for item in source.iterdir()}
    for item in source.iterdir():
        if item.name in _PRESERVE:
            continue
        target = root / item.name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
        shutil.copytree(item, target) if item.is_dir() else shutil.copy2(item, target)
    # Substituicao de verdade: diretorio de codigo que a versao nova
    # nao traz e resto da antiga (ex.: Open WebUI removido) e sai.
    for nome in _CODE_DIRS - novos:
        alvo = root / nome
        if alvo.is_dir():
            shutil.rmtree(alvo, ignore_errors=True)
    for nome, conteudo in config_local.items():
        destino = root / "config" / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)
    shutil.rmtree(staging, ignore_errors=True)


def _git(root, *args, timeout=60):
    return subprocess.run(["git", "-C", str(root), *args],
                          capture_output=True, text=True, timeout=timeout,
                          **sem_janela())


def _preserve_dirty(root: Path):
    """Alterações locais rastreadas (ícones gerados, Cargo.lock, ajustes
    do outro agente) NÃO podem bloquear a atualização — era a causa do
    "não foi possível atualizar (revertido)" na 0.26.24: a árvore do
    Windows está sempre suja depois de compilar/gerar ícones.
    Salva patch + stash nomeado (nada é apagado) e limpa p/ o ff."""
    estado = _git(root, "status", "--porcelain", "--untracked-files=no",
                  timeout=30)
    if estado.returncode != 0:
        raise RuntimeError("não consegui verificar o estado do "
                           "repositório local; nada foi aplicado")
    if not estado.stdout.strip():
        return None
    nome = "myra-update-backup-" + time.strftime("%Y%m%d-%H%M%S")
    patch = data_dir() / (nome + ".patch")
    try:
        patch.parent.mkdir(parents=True, exist_ok=True)
        diff = subprocess.run(["git", "-C", str(root), "diff", "--binary",
                               "HEAD"], capture_output=True, timeout=60, **sem_janela())
        patch.write_bytes(diff.stdout or b"")
    except OSError:
        patch = None
    stash = _git(root, "stash", "push", "-m", nome, timeout=120)
    if stash.returncode != 0:
        raise RuntimeError("não consegui preservar as alterações locais "
                           "antes de atualizar; nada foi aplicado: " +
                           (stash.stderr or "")[:200])
    return {"stash": nome, "patch": str(patch) if patch else None,
            "files": [l[3:] for l in estado.stdout.splitlines()]}


def _installed_version(root: Path):
    try:
        text = (root / "tasks" / "version.py").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', text, re.M)
    return m.group(1) if m else None


def _apply_zip_url(url, root, download, info):
    dest = data_dir() / "update-download.zip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    (download or _download)(url, dest)
    _save_state({**info, "state": "applying", "progress": 60,
                 "message": "Pacote baixado; fazendo backup e aplicando…"})
    backup = _backup_code(root)
    try:
        _apply_zip(dest, root)
    except Exception:
        _restore_code(root, backup)
        raise
    return backup


def _frontend_hash(root: Path) -> str:
    """Hash dos assets embutidos no Tauri (prova da interface nova)."""
    digest = hashlib.sha256()
    for nome in ("src/desktop.html", "src/index.html",
                 "src/widget-design.css", "src/desktop-design.css",
                 "src/assets/myra-logo.png"):
        f = root / nome
        digest.update(nome.encode())
        digest.update(f.read_bytes() if f.exists() else b"<missing>")
    return digest.hexdigest()


def _schedule_frontend_rebuild(root: Path) -> dict:
    """Frontend fica embutido no .exe Tauri: sem rebuild a interface
    antiga continua (defeito da 0.26.41). No Windows agenda o script
    oficial oculto (sem terminal): ele fecha widget/backend, regenera
    logo oficial, recompila, valida hash e reabre. Fora do Windows,
    cargo build direto quando disponivel."""
    if not (root / "src-tauri" / "Cargo.toml").exists():
        return {"frontend_rebuild": "skipped-no-tauri",
                "frontend_hash": _frontend_hash(root)}
    if os.name == "nt":
        script = root / "scripts" / "atualizar_e_abrir.ps1"
        if not script.exists():
            return {"frontend_rebuild": "error",
                    "frontend_hash": _frontend_hash(root),
                    "error": "script de rebuild ausente"}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
             "-ExecutionPolicy", "Bypass", "-Command",
             f"Start-Sleep -Seconds 3; & '{script}' -SemPull -ForcarRebuild"],
            cwd=str(root), creationflags=flags,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"frontend_rebuild": "scheduled-hidden",
                "frontend_hash": _frontend_hash(root),
                "auto_restart": True}
    import shutil as _sh
    if _sh.which("cargo"):
        r = subprocess.run(
            ["cargo", "build", "--manifest-path",
             str(root / "src-tauri" / "Cargo.toml")],
            capture_output=True, text=True, timeout=1800, **sem_janela())
        return {"frontend_rebuild": "built" if r.returncode == 0 else "error",
                "frontend_hash": _frontend_hash(root),
                "error": (r.stderr or "")[-300:] if r.returncode else ""}
    return {"frontend_rebuild": "error",
            "frontend_hash": _frontend_hash(root),
            "error": "cargo nao encontrado para recompilar o frontend"}


def apply(confirm: bool, fetch_json=None, download=None, root: Path | None = None,
          runner=None) -> dict:
    if confirm is not True:
        raise ValueError("atualização exige confirm=true")
    root = root or ROOT
    info = check(fetch_json=fetch_json, root=root)
    if not info.get("update_available"):
        return info
    latest = info["latest"]
    _save_state({**info, "state": "applying", "progress": 10,
                 "message": "Baixando e aplicando a atualização…"})
    try:
        if latest["kind"] == "branch" and not _local_commit(root):
            # Instalação sem .git: aplica o zip da branch com backup/rollback.
            url = latest.get("zipball_url")
            if not url:
                raise RuntimeError("branch sem pacote para baixar")
            dest = data_dir() / "update-download.zip"
            dest.parent.mkdir(parents=True, exist_ok=True)
            (download or _download)(url, dest)
            _save_state({**info, "state": "applying", "progress": 60,
                         "message": "Pacote baixado; fazendo backup e aplicando…"})
            backup = _backup_code(root)
            try:
                _apply_zip(dest, root)
            except Exception:
                _restore_code(root, backup)
                raise
        elif latest["kind"] == "branch":
            run = runner or (lambda cmd: subprocess.run(
                cmd, capture_output=True, text=True, timeout=600, **sem_janela()))
            preserved = _preserve_dirty(root)
            if preserved:
                info = {**info, "preserved_local_changes": preserved}
            before = _local_commit(root)
            fetched = run(["git", "-C", str(root), "fetch", "origin", latest["branch"]])
            if getattr(fetched, "returncode", 1) != 0:
                fetched = run(["git", "-C", str(root), "fetch",
                               f"https://github.com/{_repo()}.git",
                               latest["branch"] + ":refs/remotes/origin/" + latest["branch"]])
            if getattr(fetched, "returncode", 1) != 0:
                # Sem git alcançável: zip da branch com backup/rollback.
                if not latest.get("zipball_url"):
                    raise RuntimeError("não consegui baixar a atualização do GitHub; "
                                       "verifique a internet e tente de novo")
                _apply_zip_url(latest["zipball_url"], root, download, info)
            else:
                _save_state({**info, "state": "applying", "progress": 60,
                             "message": "Aplicando commits (fast-forward)…"})
                pulled = run(["git", "-C", str(root), "merge", "--ff-only",
                              f"origin/{latest['branch']}"])
                if getattr(pulled, "returncode", 1) != 0:
                    # Divergiu (commits locais): não desiste — aplica o
                    # zip oficial por cima com backup/rollback. O
                    # histórico local continua no .git/stash preservado.
                    if before:
                        run(["git", "-C", str(root), "reset", "--hard", before])
                    if not latest.get("zipball_url"):
                        raise RuntimeError("merge fast-forward falhou; rollback feito. " +
                                           str(getattr(pulled, "stderr", ""))[:300])
                    _apply_zip_url(latest["zipball_url"], root, download, info)
        else:
            assets = sorted(
                [a for a in latest.get("assets") or []
                 if str(a.get("name") or "").endswith(".zip") and a.get("url")],
                key=lambda a: 0 if "myra" in str(a.get("name")).lower() else 1)
            url = assets[0]["url"] if assets else latest.get("zipball_url")
            if not url:
                raise RuntimeError("release sem pacote .zip para baixar")
            dest = data_dir() / "update-download.zip"
            dest.parent.mkdir(parents=True, exist_ok=True)
            sha = (download or _download)(url, dest)
            expected = str((assets[0].get("digest") if assets else "") or "")
            if expected.startswith("sha256:") and expected[7:] != sha:
                raise RuntimeError("integridade falhou: SHA-256 não confere; nada aplicado")
            _save_state({**info, "state": "applying", "progress": 60,
                         "message": "Pacote verificado; fazendo backup e aplicando…"})
            backup = _backup_code(root)
            try:
                _apply_zip(dest, root)
            except Exception:
                _restore_code(root, backup)
                raise
    except Exception as exc:
        return _save_state({**info, "state": "error", "progress": None,
                            "update_available": True,
                            "message": f"Atualização falhou e foi revertida: {exc}"})
    # Prova ponta a ponta: a versão no disco tem de ser a nova. Se não
    # for, é erro honesto (não "aplicado" falso) e o botão volta a
    # oferecer tentar de novo.
    esperada = (info.get("latest") or {}).get("version")
    instalada = _installed_version(root)
    if esperada and instalada and _version_tuple(instalada) < _version_tuple(esperada):
        return _save_state({**info, "state": "error", "progress": None,
                            "update_available": True,
                            "message": (f"Baixei a atualização mas o disco continua na "
                                        f"{instalada} (esperado {esperada}). Toque em "
                                        f"Tentar de novo; se repetir, rode "
                                        f"ATUALIZAR-E-ABRIR.bat uma vez.")})
    # Identidade após atualizar: regenera ícones oficiais, embute no
    # backend e repara atalhos/AppUserModelID/cache — senão o ícone
    # volta a ser o do Python/genérico depois do update.
    try:
        import sys as _sys
        _py = next((str(c) for c in (root / "venv" / "Scripts" / "pythonw.exe",
                                     root / ".venv" / "Scripts" / "pythonw.exe",
                                     root / "venv" / "bin" / "python",
                                     root / ".venv" / "bin" / "python")
                    if c.exists()), _sys.executable)
        _icones = subprocess.run(
            [_py, str(root / "scripts" / "gerar_icones.py")],
            capture_output=True, text=True, timeout=120, **sem_janela())
        if (root / "scripts" / "gerar_icones.py").exists() and (
                _icones.returncode != 0 or not (
                    root / "src" / "assets" / "myra-logo.png").exists()):
            return _save_state({**info, "state": "error", "progress": None,
                                "update_available": True,
                                "message": ("Codigo atualizado mas a logo "
                                            "oficial nao foi gerada; nao vou "
                                            "dizer aplicado com M generico. "
                                            + (_icones.stderr or "")[-200:])})
        if os.name == "nt":
            subprocess.run(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
                 "-ExecutionPolicy", "Bypass", "-File",
                 str(root / "scripts" / "reparar-atalhos-windows.ps1")],
                capture_output=True, timeout=180,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:
        return _save_state({**info, "state": "error", "progress": None,
                            "update_available": True,
                            "message": f"Identidade pos-update falhou: {exc}"})
    rebuild = _schedule_frontend_rebuild(root)
    if rebuild.get("frontend_rebuild") == "error":
        return _save_state({**info, **rebuild, "state": "error",
                            "progress": None, "update_available": True,
                            "message": ("Codigo novo no disco, mas o "
                                        "frontend embutido nao foi "
                                        "reconstruido: "
                                        + str(rebuild.get("error") or ""))})
    return _save_state({**info, **rebuild, "state": "applied", "progress": 100,
                        "update_available": False, "restart_required": True,
                        "message": ("Atualização aplicada preservando dados e configurações. "
                                    "A Myra vai fechar, recompilar a interface nova e "
                                    "reabrir sozinha, sem terminal."
                                    + (f" Alterações locais preservadas no stash "
                                       f"{info['preserved_local_changes']['stash']}."
                                       if info.get("preserved_local_changes") else ""))})


def set_auto_update(enabled: bool) -> dict:
    """Atualização automática (toggle do usuário, persistido local).

    Ligado: a interface verifica, baixa e aplica sozinha (preservando
    dados/configurações/alterações locais, com rollback) e reinicia.
    Desligado: só avisa que há versão nova."""
    save_settings({"auto_update": bool(enabled)})
    return status()
