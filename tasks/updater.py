# -*- coding: utf-8 -*-
"""Atualização da Myra pela interface, sem fingir — 100% do código alvo.

Regra central (defeito real da 0.26.44: versão nova com interface velha
misturada): depois de atualizar, TODOS os ficheiros de código são iguais
aos do alvo, verificável por hash contra um manifest do alvo. Ficheiros
obsoletos/apagados/untracked fora da allowlist de dados/config/segredos
são removidos — não só diretórios de uma lista fixa, também ficheiros de
raiz e untracked no caminho git. Só se preserva a allowlist explícita
(_is_user_path): dados, configurações locais e segredos do utilizador,
logo/ícones fixos versionados verificados
pelo selo da marca) e o ambiente venv (dependências verificadas à parte).

Canais (MYRA_UPDATE_CHANNEL=auto|release|branch):
1. branch: resolvida para um commit SHA fixo (ls-remote/API); versão lida
   nesse SHA; download do zip desse SHA (codeload .../zip/<sha>, pasta
   raiz do zip conferida contra o SHA) ou git fetch + merge --ff-only
   desse SHA, com HEAD conferido. Branch móvel sem verificação: nunca.
2. release: asset .zip só com digest SHA-256 da API conferido; sem
   digest, zipball do commit da tag resolvido para SHA. Sem digest nem
   SHA: erro honesto, nada aplicado.

Mesma versão mas ficheiros divergentes do manifest (alterados, ausentes,
obsoletos, binário/interface velhos) = reparação oferecida e aplicada,
nunca "versão mais recente" fingido. Empate release/branch não esconde
commits da branch.

Transação: backup do código atual antes de tocar; qualquer passo que
falhe (aplicar, dependências, ícones, cache, rebuild, verificação)
faz rollback real para o estado anterior. Estado "applied" só depois de
verificar manifest + versão + ficheiros-chave + binário/interface
reconstruídos e presentes. No Windows o rebuild/swap/reabertura corre
num finalizador oculto (scripts/finalizar_atualizacao.ps1) que escreve
um marcador de resultado; até lá o estado é "rebuilding", nunca
"applied" agendado. Cache WebView/interface é invalidado após atualizar
para não servir UI velha.

Sem rede/sem canal: estado honesto + caminho de configuração
(MYRA_UPDATE_REPO / MYRA_UPDATE_BRANCH / MYRA_UPDATE_CHANNEL).
Nunca apaga .env, venv, .git, workspace, notas ou a pasta de dados.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from tasks.console import sem_janela
from tasks.user_data import data_dir, load_settings, save_settings
from tasks.version import DEFAULT_UPDATE_BRANCH, DEFAULT_UPDATE_REPO, VERSION

ROOT = Path(__file__).resolve().parent.parent

# --- Allowlist explícita: SÓ isto sobrevive a uma atualização -----------
# Dados/configurações/segredos do utilizador dentro da pasta de
# instalação. Tudo o resto que não estiver no manifest do alvo é código
# obsoleto e sai. (Os dados principais vivem fora do repo, em data_dir.)
_PRESERVE_TOP = {
    ".git", "venv", ".venv",            # repo e ambiente (deps à parte)
    "workspace", "notes.txt",           # trabalho/notas do utilizador
    "chrome_profile", "chromium_profile", "screenshots",
    "logs", "data", ".myra", "backups", "llm-eyes",
    "recovery-backups", "_backups", "diff-local-myra.patch",
    "searxng", "searxng_config", ".vscode", ".idea",
}
# Compat: nome antigo usado por testes/ferramentas.
_PRESERVE = set(_PRESERVE_TOP) | {"__pycache__", "diff-local-myra.patch"}
# A logo e FIXA e versionada (decisao do utilizador: sem gerador de
# logotipo no repo): logo/favicon/icones sao ficheiros do manifest,
# instalados byte a byte e verificados por hash como todo o codigo.
# Nenhum artefacto gerado fica fora do manifest.
_GENERATED = set()
_GENERATED_DIRS = {"__pycache__", ".pytest_cache", "node_modules"}
_SECRET_NAME = re.compile(
    r"(^\.env($|\.)|local_token$|token\.(txt|json|key)$|^\.token|^\.telegram_|\.(key|pem|sqlite3?|db)$"
    r"|secret|api[_-]?key|apikey)", re.I)
_UA = {"User-Agent": "MyraAgent-Updater/1.0",
       "Accept": "application/vnd.github+json", "Cache-Control": "no-cache"}
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_KEY_FILES = ("agent.py", "tasks/version.py", "tasks/updater.py",
              "src/desktop.html", "src/index.html")


def _is_user_path(rel: str) -> bool:
    """Dados/config/segredos do utilizador: nunca apagados/sobrescritos."""
    parts = PurePosixPath(rel).parts
    if not parts:
        return True
    if parts[0] in _PRESERVE_TOP:
        return True
    if rel == ".env.example":
        return False  # template versionado é código
    # Configuração local registada nesta máquina (ex.: IDs OAuth):
    # o pacote nunca a sobrescreve; se não existir local, instala a do alvo.
    if len(parts) == 2 and parts[0] == "config" and parts[1].endswith(".json"):
        return True
    return bool(_SECRET_NAME.search(parts[-1]))


def _is_generated_path(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    if rel in _GENERATED:
        return True
    if any(p in _GENERATED_DIRS for p in parts):
        return True
    if parts[:2] == ("src-tauri", "target") or parts[:2] == ("src-tauri", "gen"):
        return True
    return rel.endswith((".pyc", ".pyo"))


def _is_code_path(rel: str) -> bool:
    return not _is_user_path(rel) and not _is_generated_path(rel)


def _repo() -> str:
    return os.environ.get("MYRA_UPDATE_REPO", "").strip() or DEFAULT_UPDATE_REPO


def _branch() -> str:
    return os.environ.get("MYRA_UPDATE_BRANCH", "").strip() or DEFAULT_UPDATE_BRANCH


def _channel() -> str:
    value = os.environ.get("MYRA_UPDATE_CHANNEL", "auto").strip().lower()
    return value if value in {"auto", "release", "branch"} else "auto"


def _state_path() -> Path:
    return data_dir() / "update_state.json"


def _manifest_path() -> Path:
    return data_dir() / "update-manifest.json"


def _result_path() -> Path:
    return data_dir() / "update-result.json"


def _pending_path() -> Path:
    return data_dir() / "update-pending.json"


def _save_state(state: dict) -> dict:
    state = {**state, "version": VERSION, "updated_at": time.time()}
    try:
        _state_path().parent.mkdir(parents=True, exist_ok=True)
        _state_path().write_text(json.dumps(state, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
    except OSError:
        pass
    return state


def _read_state() -> dict:
    try:
        return json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def status() -> dict:
    state = _reconcile_pending(_read_state())
    return {
        "current_version": VERSION,
        "repo": _repo(), "branch": _branch(), "channel": _channel(),
        "state": state.get("state", "idle"),
        "progress": state.get("progress"),
        "message": state.get("message", ""),
        "latest": state.get("latest"),
        "update_available": bool(state.get("update_available")),
        "restart_required": bool(state.get("restart_required")),
        "repair": bool(state.get("repair")),
        "divergence": state.get("divergence"),
        "manifest_hash": state.get("manifest_hash"),
        "frontend_hash": state.get("frontend_hash"),
        "frontend_rebuild": state.get("frontend_rebuild"),
        "auto_update": bool(load_settings().get("auto_update", False)),
        "config_hint": ("Configure MYRA_UPDATE_REPO (dono/repo), MYRA_UPDATE_BRANCH e "
                        "MYRA_UPDATE_CHANNEL=auto|release|branch no ambiente."),
    }


def _version_tuple(value):
    parts = []
    for chunk in str(value or "").strip().lstrip("v").split("."):
        digits = "".join(c for c in chunk if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple((parts + [0, 0, 0])[:3])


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


# --- Manifest / hash -----------------------------------------------------

def _normalized_bytes(data: bytes) -> bytes:
    # Git no Windows pode materializar CRLF; manifest/alvo vem LF.
    # Texto equivalente nao e divergencia. Binario (NUL) fica byte a byte.
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(_normalized_bytes(Path(path).read_bytes())).hexdigest()


def _git_blob_hash(path: Path) -> str:
    data = _normalized_bytes(path.read_bytes())
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _walk_code_files(root: Path, include_generated_files: bool = False):
    """Ficheiros de código sob root (rel posix), sem descer em dados,
    venv, .git, target de build nem caches. Logo/ícones gerados só
    entram quando o alvo os traz versionados (logo fixo no repo):
    nesse caso são código do manifest, byte a byte."""
    root = Path(root)
    if not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        keep = []
        for name in dirnames:
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if _is_user_path(rel) or _is_generated_path(rel):
                continue
            keep.append(name)
        dirnames[:] = keep
        for name in filenames:
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if _is_code_path(rel) or (include_generated_files
                                      and rel in _GENERATED):
                yield rel


def _manifest_from_tree(source: Path) -> dict:
    """Manifest {rel: ('sha256', hash)} de uma árvore de código alvo."""
    return {rel: ("sha256", _sha256_file(Path(source) / rel))
            for rel in sorted(_walk_code_files(
                Path(source), include_generated_files=True))}


def _manifest_from_git(root: Path, sha: str) -> dict:
    """Manifest {rel: ('git', blob_sha)} do commit alvo, sem checkout."""
    out = subprocess.run(["git", "-C", str(root), "ls-tree", "-r", "-z", sha],
                         capture_output=True, timeout=60, **sem_janela())
    if out.returncode != 0:
        raise RuntimeError(f"não consegui ler a árvore do commit {sha[:12]}")
    manifest = {}
    for entry in out.stdout.split(b"\0"):
        if not entry or b"\t" not in entry:
            continue
        meta, path = entry.split(b"\t", 1)
        fields = meta.split()
        if len(fields) < 3 or fields[1] != b"blob":
            continue
        rel = path.decode("utf-8", "replace")
        if _is_code_path(rel) or rel in _GENERATED:
            manifest[rel] = ("git", fields[2].decode())
    return manifest


def _manifest_hash(manifest: dict) -> str:
    digest = hashlib.sha256()
    for rel in sorted(manifest):
        algo, value = manifest[rel]
        digest.update(f"{rel}\0{algo}:{value}\n".encode())
    return digest.hexdigest()


def _verify_manifest(root: Path, manifest: dict) -> dict:
    """Divergência da árvore instalada face ao manifest do alvo."""
    root = Path(root)
    alterados, ausentes = [], []
    for rel, (algo, value) in sorted(manifest.items()):
        target = root / rel
        if not target.is_file():
            ausentes.append(rel)
            continue
        actual = _git_blob_hash(target) if algo == "git" else _sha256_file(target)
        if actual != value:
            alterados.append(rel)
    obsoletos = sorted(set(_walk_code_files(root)) - set(manifest))
    return {"alterados": alterados, "ausentes": ausentes, "obsoletos": obsoletos}


def _divergence_total(div: dict | None) -> int:
    if not div:
        return 0
    return sum(len(div.get(k) or []) for k in
               ("alterados", "ausentes", "obsoletos", "interface", "gerados"))


def _divergence_summary(div: dict | None) -> dict:
    div = div or {}
    return {k: {"total": len(div.get(k) or []),
                "exemplos": list(div.get(k) or [])[:20]}
            for k in ("alterados", "ausentes", "obsoletos", "interface", "gerados")
            if div.get(k)}


def _stored_manifest() -> dict:
    try:
        data = json.loads(_manifest_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_manifest(root: Path, manifest: dict, *, version, sha,
                   requirements_hash=None, exe_info=None) -> dict:
    """Guarda o manifest sha256 do que ficou instalado (prova p/ a
    próxima verificação/reparação, incl. instalações sem .git)."""
    files = {}
    for rel in sorted(manifest):
        target = Path(root) / rel
        if target.is_file():
            files[rel] = _sha256_file(target)
    stored = {
        "version": version, "sha": sha, "applied_at": time.time(),
        "files": files,
        "manifest_hash": _manifest_hash(
            {rel: ("sha256", h) for rel, h in files.items()}),
        "frontend_hash": _frontend_hash(root),
        "requirements_hash": requirements_hash,
        "exe": exe_info or {},
    }
    try:
        _manifest_path().parent.mkdir(parents=True, exist_ok=True)
        _manifest_path().write_text(
            json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return stored


def _exe_candidates(root: Path):
    base = Path(root) / "src-tauri" / "target" / "debug"
    return [base / "myra-widget.exe", base / "myra-widget"]


def _exe_path(root: Path):
    existing = [p for p in _exe_candidates(root) if p.is_file()]
    if existing:
        return max(existing, key=lambda p: p.stat().st_mtime)
    return _exe_candidates(root)[0 if os.name == "nt" else 1]


def _frontend_hash(root: Path) -> str:
    """Hash dos assets embutidos no Tauri (prova da interface nova)."""
    digest = hashlib.sha256()
    for nome in ("src/desktop.html", "src/index.html", "src/desktop.js",
                 "src/main.js", "src/style.css", "src/widget-design.css",
                 "src/update-footer.js", "src/brand-logo.js"):
        f = Path(root) / nome
        digest.update(nome.encode())
        digest.update(f.read_bytes() if f.exists() else b"<missing>")
    return digest.hexdigest()


def _interface_divergence(root: Path, stored: dict) -> dict:
    """Binário/interface velhos ou logo gerada divergente = divergência,
    mesmo com a versão certa (o defeito real da instalada)."""
    root = Path(root)
    interface, gerados = [], []
    if (root / "assets" / "brand" / "manifest.json").is_file():
        # Logo fixa versionada: tem de existir no disco; nunca e gerada.
        if not (root / "src" / "assets" / "myra-logo.png").is_file() \
                and not (root / "src" / "brand-logo.js").is_file():
            gerados.append("logo oficial ausente")
    if (root / "src-tauri" / "Cargo.toml").is_file():
        exe = _exe_path(root)
        if not exe.is_file():
            interface.append("binário do widget ausente "
                             "(src-tauri/target/debug/myra-widget)")
        else:
            exe_mtime = exe.stat().st_mtime
            newest = 0.0
            for base in (root / "src", root / "src-tauri" / "src",
                         root / "src-tauri" / "icons"):
                if base.is_dir():
                    for path in base.rglob("*"):
                        if path.is_file():
                            newest = max(newest, path.stat().st_mtime)
            for extra in ("src-tauri/tauri.conf.json", "src-tauri/Cargo.toml",
                          "src-tauri/Cargo.lock"):
                path = root / extra
                if path.is_file():
                    newest = max(newest, path.stat().st_mtime)
            if exe_mtime < newest:
                interface.append("binário do widget anterior à interface "
                                 "em disco (interface velha embutida)")
            elif (stored.get("frontend_hash")
                  and stored["frontend_hash"] != _frontend_hash(root)
                  and exe_mtime <= float(stored.get("applied_at") or 0)):
                interface.append("hash da interface difere do binário "
                                 "registado na última atualização")
    return {"interface": interface, "gerados": gerados}


def _local_divergence(root: Path) -> dict:
    """Divergência da instalação face ao que devia estar instalado:
    manifest guardado da última atualização ou árvore do HEAD local,
    mais binário/interface/gerados."""
    root = Path(root)
    stored = _stored_manifest()
    local_sha = _local_commit(root)
    manifest = None
    if stored.get("files") and (not local_sha
                                 or stored.get("sha") == local_sha
                                 or stored.get("version") == VERSION):
        manifest = {rel: ("sha256", h)
                    for rel, h in stored["files"].items()}
    elif local_sha:
        try:
            manifest = _manifest_from_git(root, local_sha)
        except Exception:
            manifest = None
    div = (_verify_manifest(root, manifest) if manifest
           else {"alterados": [], "ausentes": [], "obsoletos": []})
    div.update(_interface_divergence(root, stored))
    div["sem_manifest"] = manifest is None
    return div


# --- Resolução do alvo (SHA fixo) ----------------------------------------

def _remote_version_at(repo, ref, fetch_text):
    """Versão declarada num ref fixo (SHA/tag), nunca branch móvel."""
    if fetch_text is None:
        return None
    text = None
    for url in (f"https://raw.githubusercontent.com/{repo}/{ref}"
                f"/tasks/version.py?v={int(time.time())}",
                f"https://github.com/{repo}/raw/{ref}/tasks/version.py"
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


# Compat: nome antigo (branch) delega para ref fixo.
def _remote_branch_version(repo, branch, fetch_text):
    return _remote_version_at(repo, branch, fetch_text)


def _remote_branch_sha(repo, branch):
    try:
        out = subprocess.run(
            ["git", "ls-remote", f"https://github.com/{repo}.git",
             f"refs/heads/{branch}"],
            capture_output=True, text=True, timeout=30, **sem_janela())
        sha = (out.stdout or "").split()[0] if out.stdout.strip() else ""
        return sha if _SHA_RE.match(sha) else ""
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return ""


def _local_commit(root: Path):
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=15,
                             **sem_janela())
        sha = out.stdout.strip()
        return sha if out.returncode == 0 and _SHA_RE.match(sha) else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _resolve_tag_sha(repo, tag, fetch):
    """Tag de release -> commit SHA fixo (annotated tags desembrulhadas)."""
    try:
        ref = fetch(f"https://api.github.com/repos/{repo}/git/ref/tags/{tag}")
        obj = ref.get("object") or {}
        sha = str(obj.get("sha") or "")
        if obj.get("type") == "tag" and _SHA_RE.match(sha):
            tag_obj = fetch(
                f"https://api.github.com/repos/{repo}/git/tags/{sha}")
            sha = str((tag_obj.get("object") or {}).get("sha") or "")
        return sha if _SHA_RE.match(sha) else ""
    except Exception:
        return ""


def check(fetch_json=None, root: Path | None = None, fetch_text=None) -> dict:
    """Disponibilidade real ou estado honesto.

    Compara release E branch no canal auto; empate de versão não esconde
    commits da branch; mesma versão com ficheiros/binário divergentes do
    manifest oferece reparação. Nunca oferece downgrade.
    """
    pending = _read_state()
    if pending.get("state") in {"rebuilding", "restarting"}:
        reconciled = _reconcile_pending(pending)
        if reconciled.get("state") in {"rebuilding", "restarting"}:
            return {**reconciled, "current_version": VERSION}
    fetch = fetch_json or _get_json
    text_fetch = fetch_text if fetch_text is not None else (
        _get_text if fetch_json is None else None)
    root = Path(root or ROOT)
    repo, branch, channel = _repo(), _branch(), _channel()
    base = {"current_version": VERSION, "repo": repo, "branch": branch,
            "channel": channel, "diagnostico": {
                "repo": repo, "branch": branch, "canal": channel,
                "versao_embutida": VERSION},
            "update_available": False, "latest": None, "repair": False,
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
                sha = _resolve_tag_sha(repo, rel.get("tag_name") or tag, fetch)
                release = {"kind": "release", "version": tag,
                           "name": rel.get("name") or tag,
                           "url": rel.get("html_url"), "sha": sha,
                           "zipball_url": (f"https://codeload.github.com/{repo}"
                                           f"/zip/{sha}" if sha
                                           else rel.get("zipball_url")),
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
        # Sem api.github.com quando possível: a API pública sem chave
        # limita a 60 req/h. SHA vem do git ls-remote; versão e zip são
        # pedidos nesse SHA fixo, nunca na branch móvel.
        try:
            remote_sha = _remote_branch_sha(repo, branch)
            if fetch_json is not None and not remote_sha:
                info = fetch(
                    f"https://api.github.com/repos/{repo}/branches/{branch}")
                remote_sha = str((info.get("commit") or {}).get("sha") or "")
            if not _SHA_RE.match(remote_sha or ""):
                raise ValueError("branch sem SHA resolvível")
            remote_version = _remote_version_at(repo, remote_sha, text_fetch)
            branch_info = {
                "kind": "branch", "branch": branch, "sha": remote_sha,
                "local_sha": _local_commit(root), "version": remote_version,
                "zipball_url": f"https://codeload.github.com/{repo}/zip/{remote_sha}",
                "notes": ""}
        except Exception as exc:
            errors.append(f"branch: {type(exc).__name__}")
    if release is None and branch_info is None:
        return _save_state({**base, "state": "unavailable",
                            "message": ("Não consegui consultar o GitHub agora. "
                                        "Verifique sua internet e toque em "
                                        "Verificar atualização de novo.")})
    divergence = _local_divergence(root)
    div_total = _divergence_total(divergence)
    stored = _stored_manifest()

    def candidate_state(info):
        """(é_novo, é_reparação) de um candidato face à instalação."""
        if not info:
            return False, False
        version = info.get("version")
        if version and _is_newer(version):
            return True, False
        if version and _version_tuple(version) < _version_tuple(VERSION):
            return False, False  # local à frente: nunca downgrade
        # Mesma versão (ou versão ilegível): SHA diferente do instalado
        # é atualização escondida pelo empate; SHA igual/guardado com
        # ficheiros divergentes é reparação.
        sha = info.get("sha") or ""
        local_sha = _local_commit(root)
        if sha and local_sha and sha != local_sha:
            return True, False
        if sha and not local_sha and stored.get("sha") and sha != stored["sha"]:
            return True, False
        if div_total:
            return False, True
        if divergence.get("sem_manifest") and not local_sha:
            # Sem .git e sem manifest guardado não dá para provar que os
            # ficheiros são os do alvo: oferecer verificação/reparação
            # honesta em vez de declarar "mais recente" sem prova.
            return False, True
        if sha and not local_sha and not stored.get("sha"):
            return False, True
        return False, False

    release_newer, release_repair = candidate_state(release)
    branch_newer, branch_repair = candidate_state(branch_info)
    # Candidato mais novo; em empate de versão a branch (SHA fixo mais
    # recente) vence a release — a release nunca esconde commits novos.
    chosen, repair = None, False
    if branch_newer and (not release_newer or _version_tuple(
            branch_info.get("version") or VERSION)
            >= _version_tuple(release.get("version") or VERSION)):
        chosen = branch_info
    elif release_newer:
        chosen = release
    elif branch_newer:
        chosen = branch_info
    elif branch_repair:
        chosen, repair = branch_info, True
    elif release_repair:
        chosen, repair = release, True
    if chosen:
        version = chosen.get("version")
        chosen = {**chosen, "repair": repair}
        if repair:
            message = (f"Reparação disponível: a versão {VERSION} está "
                       f"instalada mas {div_total} ficheiro(s)/item(ns) "
                       "divergem do código alvo (alterados, ausentes, "
                       "obsoletos ou interface velha). Atualizar repõe "
                       "100% do código preservando dados e configurações."
                       if div_total else
                       "Verificação/reparação disponível: sem manifest "
                       "guardado não dá para provar que todos os ficheiros "
                       "são os do alvo. Atualizar repõe e verifica 100% "
                       "do código preservando dados e configurações.")
        else:
            message = (f"Nova versão {version} disponível."
                       if version and _is_newer(version)
                       else "Nova atualização disponível.")
        return _save_state({**base, "state": "update_available",
                            "update_available": True, "latest": chosen,
                            "repair": repair,
                            "divergence": _divergence_summary(divergence),
                            "notes": chosen.get("notes", ""),
                            "message": message})
    latest = branch_info or release
    return _save_state({**base, "state": "up_to_date",
                        "update_available": False, "latest": latest,
                        "divergence": _divergence_summary(divergence),
                        "notes": (latest or {}).get("notes", ""),
                        "message": "Você já está na versão mais recente "
                                   "(ficheiros conferidos contra o manifest)."})


# --- Download / pacote ---------------------------------------------------

def _download(url, dest: Path, timeout=300):
    req = urllib.request.Request(url, headers=_UA)
    digest = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=timeout) as response, \
            open(dest, "wb") as fh:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
            fh.write(chunk)
    return digest.hexdigest()


def _extract_zip(zip_path: Path, staging: Path) -> Path:
    """Extrai com anti zip-slip/symlink e devolve a raiz do código."""
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as zf:
        raiz = staging.resolve()
        for member in zf.infolist():
            target = (staging / member.filename).resolve()
            try:
                target.relative_to(raiz)
            except ValueError:
                raise ValueError("zip com caminho fora do destino") from None
            # Symlink dentro do zip apontaria para fora na cópia seguinte.
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("zip com symlink não é aceite")
        zf.extractall(staging)
    entries = [p for p in staging.iterdir()]
    source = entries[0] if len(entries) == 1 and entries[0].is_dir() else staging
    if not (source / "agent.py").is_file():
        raise ValueError("pacote de atualização sem agent.py; nada foi aplicado")
    return source


def _verify_zip_sha(source: Path, staging: Path, sha: str) -> None:
    """Zip do codeload por SHA tem pasta raiz '<repo>-<sha>': conferir
    prova que o download é do commit fixo pedido, não de outro."""
    if not sha:
        return
    if source == staging:
        raise ValueError("pacote sem pasta raiz do commit; download "
                         "não conferido contra o SHA alvo")
    if not source.name.endswith("-" + sha):
        raise ValueError(
            f"download não confere com o SHA alvo {sha[:12]} "
            f"(pasta do pacote: {source.name}); nada foi aplicado")


# --- Backup / rollback / substituição total ------------------------------

def _config_snapshot(root: Path) -> dict:
    config_dir = Path(root) / "config"
    snapshot = {}
    if config_dir.is_dir():
        for f in config_dir.glob("*.json"):
            try:
                snapshot[f.name] = f.read_bytes()
            except OSError:
                pass
    return snapshot


def _restore_config(root: Path, snapshot: dict) -> None:
    for nome, conteudo in snapshot.items():
        destino = Path(root) / "config" / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)


def _backup_code(root: Path) -> Path:
    """Backup de todo o código atual (sem dados/venv/target/caches) +
    binário do widget e gerados, p/ rollback real de qualquer passo."""
    root = Path(root)
    base = data_dir() / "update-backup" / time.strftime("%Y%m%d-%H%M%S")
    backup, contador = base, 1
    while backup.exists():
        contador += 1
        backup = base.with_name(f"{base.name}-{contador}")
    backup.mkdir(parents=True)
    for rel in _walk_code_files(root):
        target = backup / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, target)
    meta_dir = backup / ".myra-rollback"
    meta_dir.mkdir()
    exe = _exe_path(root)
    meta = {"exe_rel": None, "gerados": [], "config": sorted(
        _config_snapshot(root))}
    if exe.is_file():
        shutil.copy2(exe, meta_dir / exe.name)
        meta["exe_rel"] = exe.relative_to(root).as_posix()
        meta["exe_mtime"] = exe.stat().st_mtime
    for rel in sorted(_GENERATED):
        source = root / rel
        if source.is_file():
            target = meta_dir / "gerados" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            meta["gerados"].append(rel)
    (meta_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return backup


def _remove_code_tree(root: Path) -> None:
    """Apaga todo o código (não dados/config/segredos/gerados-preservados
    à parte) e diretórios vazios que sobrarem."""
    root = Path(root)
    for rel in list(_walk_code_files(root)):
        try:
            (root / rel).unlink()
        except OSError:
            pass
    for dirpath, dirnames, _ in os.walk(root, topdown=False):
        rel = Path(dirpath).relative_to(root).as_posix()
        if rel == "." or _is_user_path(rel):
            continue
        try:
            Path(dirpath).rmdir()  # só sai se ficou vazio
        except OSError:
            pass


def _restore_code(root: Path, backup: Path) -> None:
    """Rollback: código volta byte a byte ao backup; binário, gerados e
    config voltam ao estado anterior; dados/segredos nunca foram tocados."""
    root, backup = Path(root), Path(backup)
    meta = {}
    try:
        meta = json.loads((backup / ".myra-rollback" / "meta.json")
                          .read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        meta = {}
    _remove_code_tree(root)
    for dirpath, dirnames, filenames in os.walk(backup):
        rel_dir = Path(dirpath).relative_to(backup).as_posix()
        if rel_dir == ".myra-rollback" or rel_dir.startswith(".myra-rollback/"):
            dirnames[:] = []
            continue
        for name in filenames:
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(dirpath) / name, target)
    # Gerados: repõe os que existiam, apaga os criados pela atualização.
    for rel in _GENERATED:
        saved = backup / ".myra-rollback" / "gerados" / rel
        target = root / rel
        if saved.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, target)
        elif target.is_file():
            target.unlink()
    # Config instalada pelo pacote onde não havia config local: sai.
    config_dir = root / "config"
    if config_dir.is_dir():
        for f in config_dir.glob("*.json"):
            if f.name not in (meta.get("config") or []):
                f.unlink()
    # Binário anterior volta (ou sai, se não existia).
    for candidate in _exe_candidates(root):
        if candidate.is_file():
            candidate.unlink()
    if meta.get("exe_rel"):
        saved = backup / ".myra-rollback" / Path(meta["exe_rel"]).name
        if saved.is_file():
            target = root / meta["exe_rel"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, target)
            if meta.get("exe_mtime"):
                os.utime(target, (meta["exe_mtime"], meta["exe_mtime"]))


def _apply_tree(source: Path, root: Path, manifest: dict) -> None:
    """Substituição total: apaga todo o código atual fora da allowlist
    (obsoletos de raiz incluídos), instala só o manifest do alvo e
    verifica hash a hash. Config local existente nunca é sobrescrita."""
    root, source = Path(root), Path(source)
    config_local = _config_snapshot(root)
    _remove_code_tree(root)
    for rel in _GENERATED:  # gerados velhos saem; regenerados do alvo
        alvo = root / rel
        if alvo.is_file():
            alvo.unlink()
    # Caches/build velhos também saem: nada de interface/bytecode velho.
    for rel in ("src-tauri/target", "src-tauri/gen", ".pytest_cache"):
        alvo = root / rel
        if alvo.is_dir():
            shutil.rmtree(alvo, ignore_errors=True)
    for rel in sorted(manifest):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / rel, target)
    # Config do alvo só onde não há config local registada.
    source_config = source / "config"
    if source_config.is_dir():
        for f in source_config.glob("*.json"):
            if f.name not in config_local:
                destino = root / "config" / f.name
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, destino)
    _restore_config(root, config_local)
    div = _verify_manifest(root, manifest)
    if _divergence_total(div):
        raise RuntimeError(
            "verificação pós-substituição falhou: "
            + json.dumps(_divergence_summary(div), ensure_ascii=False))


def _apply_zip(zip_path: Path, root: Path, sha: str = "") -> dict:
    """Aplica um zip já descarregado com substituição total verificada.
    Devolve o manifest aplicado. (Backup/rollback é do chamador.)"""
    staging = data_dir() / "update-staging"
    source = _extract_zip(Path(zip_path), staging)
    try:
        _verify_zip_sha(source, staging, sha)
        manifest = _manifest_from_tree(source)
        if "agent.py" not in manifest:
            raise ValueError("pacote de atualização sem agent.py; "
                             "nada foi aplicado")
        _apply_tree(source, Path(root), manifest)
        return manifest
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _git(root, *args, timeout=60):
    return subprocess.run(["git", "-C", str(root), *args],
                          capture_output=True, text=True, timeout=timeout,
                          **sem_janela())


def _preserve_dirty(root: Path):
    """Alterações locais (rastreadas e untracked de código) NÃO bloqueiam
    nem são apagadas: patch + stash nomeado antes de aplicar o alvo.
    Dados/config/segredos e gerados não entram no stash."""
    estado = _git(root, "status", "--porcelain", timeout=30)
    if estado.returncode != 0:
        raise RuntimeError("não consegui verificar o estado do "
                           "repositório local; nada foi aplicado")
    files = []
    for line in estado.stdout.splitlines():
        path = line[3:].strip().strip('"')
        if " -> " in path:
            path = path.split(" -> ")[-1]
        if path and not _is_user_path(path) and not _is_generated_path(path):
            files.append(path)
    if not files:
        return None
    nome = "myra-update-backup-" + time.strftime("%Y%m%d-%H%M%S")
    patch = data_dir() / (nome + ".patch")
    try:
        patch.parent.mkdir(parents=True, exist_ok=True)
        diff = subprocess.run(["git", "-C", str(root), "diff", "--binary",
                               "HEAD"], capture_output=True, timeout=60,
                              **sem_janela())
        patch.write_bytes(diff.stdout or b"")
    except OSError:
        patch = None
    # Pathspec só de código: --include-untracked sem pathspec levaria
    # .env/dados untracked se o .gitignore estiver incompleto.
    stash = _git(root, "stash", "push", "--include-untracked", "-m", nome,
                 "--", *files, timeout=180)
    if stash.returncode != 0:
        raise RuntimeError("não consegui preservar as alterações locais "
                           "antes de atualizar; nada foi aplicado: " +
                           (stash.stderr or "")[:200])
    return {"stash": nome, "patch": str(patch) if patch else None,
            "files": files}


def _installed_version(root: Path):
    try:
        text = (Path(root) / "tasks" / "version.py").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', text, re.M)
    return m.group(1) if m else None


def _clean_obsolete(root: Path, manifest: dict) -> None:
    """Caminho git: untracked/obsoletos fora da allowlist saem (o merge
    sozinho deixava-os — código velho misturado)."""
    root = Path(root)
    for rel in sorted(set(_walk_code_files(root)) - set(manifest)):
        (root / rel).unlink()
    for rel in _GENERATED:
        alvo = root / rel
        if alvo.is_file():
            alvo.unlink()
    for rel in ("src-tauri/target", "src-tauri/gen", ".pytest_cache"):
        alvo = root / rel
        if alvo.is_dir():
            shutil.rmtree(alvo, ignore_errors=True)
    for dirpath, dirnames, _ in os.walk(root, topdown=False):
        rel = Path(dirpath).relative_to(root).as_posix()
        if rel == "." or _is_user_path(rel):
            continue
        try:
            Path(dirpath).rmdir()
        except OSError:
            pass


# --- Dependências / cache / ícones ---------------------------------------

def _requirements_hash(root: Path):
    digest = hashlib.sha256()
    found = False
    for rel in ("requirements/requirements-core.txt", "requirements.txt",
                "requirements/requirements-documents.txt"):
        path = Path(root) / rel
        if path.is_file():
            found = True
            digest.update(rel.encode())
            digest.update(path.read_bytes())
    return digest.hexdigest() if found else None


def _venv_python(root: Path):
    for candidate in (Path(root) / "venv" / "Scripts" / "python.exe",
                      Path(root) / ".venv" / "Scripts" / "python.exe",
                      Path(root) / "venv" / "bin" / "python",
                      Path(root) / ".venv" / "bin" / "python"):
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _update_dependencies(root: Path, before_hash, pip_runner=None) -> dict:
    """Requirements mudaram (ou nunca foram registados): pip install do
    core e verificação. Sem mudança registada: verificado sem reinstalar."""
    root = Path(root)
    after_hash = _requirements_hash(root)
    if after_hash is None:
        return {"dependencies": "skipped-no-requirements",
                "requirements_hash": None}
    stored = _stored_manifest()
    if after_hash == before_hash and stored.get("requirements_hash") == after_hash:
        return {"dependencies": "verified-unchanged",
                "requirements_hash": after_hash}
    reqs = [root / "requirements" / "requirements-core.txt",
            root / "requirements" / "requirements-documents.txt"]
    reqs = [r for r in reqs if r.is_file()] or [root / "requirements.txt"]
    python = _venv_python(root)
    run = pip_runner or (lambda cmd: subprocess.run(
        cmd, capture_output=True, text=True, timeout=1800, **sem_janela()))
    for req in reqs:
        result = run([python, "-m", "pip", "install", "-r", str(req)])
        if getattr(result, "returncode", 1) != 0:
            raise RuntimeError(
                f"dependências não atualizaram (pip install {req.name} "
                "falhou): " + str(getattr(result, "stderr", ""))[-300:])
    # pip check é global ao venv (pacotes opcionais antigos podem já
    # estar inconsistentes): fica registado no estado, não reverte um
    # update cujas dependências core instalaram e resolveram bem.
    check_result = run([python, "-m", "pip", "check"])
    return {"dependencies": "installed-verified",
            "dependencies_check": ("ok" if getattr(check_result, "returncode", 1) == 0
                                   else str(getattr(check_result, "stdout", ""))[-300:]),
            "requirements_hash": after_hash}


def _cache_dirs(root: Path):
    """Caches de interface/WebView a invalidar (nunca Local Storage,
    IndexedDB, settings ou dados do utilizador)."""
    bases = [data_dir(), data_dir().parent / "com.myra.widget",
             Path(root) / ".myra"]
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        bases += [Path(local_app_data) / "com.myra.widget",
                  Path(local_app_data) / "MYRA"]
    cache_names = ("Cache", "Code Cache", "GPUCache", "ShaderCache",
                   "GrShaderCache", "DawnCache")
    found = []
    for base in bases:
        for webview in (base / "EBWebView", base):
            default = webview / "Default"
            for name in cache_names:
                if (default / name).is_dir():
                    found.append(default / name)
            sw_cache = default / "Service Worker" / "CacheStorage"
            if sw_cache.is_dir():
                found.append(sw_cache)
            if (webview / "Cache").is_dir() and webview != base:
                found.append(webview / "Cache")
    return sorted(set(found))


def _invalidate_ui_cache(root: Path, manifest_hash: str) -> dict:
    """Invalida cache WebView/interface + bytecode para não servir UI
    velha; grava marcador com o manifest novo. Falhas (ficheiros em uso
    no Windows) ficam registadas p/ o finalizador repetir após fechar."""
    removed, failed = [], []
    for cache in _cache_dirs(root):
        try:
            shutil.rmtree(cache)
            removed.append(str(cache))
        except OSError as exc:
            failed.append(f"{cache}: {exc}")
    for dirpath, dirnames, _ in os.walk(root):
        if "__pycache__" in dirnames:
            alvo = Path(dirpath) / "__pycache__"
            shutil.rmtree(alvo, ignore_errors=True)
            removed.append(str(alvo))
            dirnames.remove("__pycache__")
        # Não descer em venv/.git/dados à procura de bytecode.
        dirnames[:] = [d for d in dirnames
                       if d not in _PRESERVE_TOP]
    marker = {"manifest_hash": manifest_hash, "version": _installed_version(root),
              "invalidated_at": time.time(), "removed": removed,
              "failed": failed}
    try:
        path = data_dir() / "ui-cache-invalidated.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(marker, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    except OSError:
        pass
    return {"cache_invalidated": removed, "cache_failed": failed}


def _regenerate_icons(root: Path, manifest: dict) -> dict:
    """Logo FIXA versionada: ja instalada byte a byte pelo manifest e
    verificada por hash. Nada e gerado aqui (sem gerador de logotipo
    no repo). Se o alvo declara identidade oficial mas a logo fixa
    nao veio no pacote, erro honesto em vez de "aplicado" generico."""
    root = Path(root)
    if "src/assets/myra-logo.png" in manifest:
        if not (root / "src" / "assets" / "myra-logo.png").is_file():
            raise RuntimeError("logo fixa oficial nao veio no pacote")
        return {"icons": "fixed-logo-in-manifest"}
    if "assets/brand/manifest.json" in manifest:
        # Logo oficial viaja embutida em texto (binario nao publica):
        # brand-logo.js com data URI e a fonte verificada por hash.
        embutida = root / "src" / "brand-logo.js"
        if "src/brand-logo.js" in manifest and embutida.is_file() and \
                "data:image" in embutida.read_text(encoding="utf-8", errors="ignore"):
            return {"icons": "official-logo-embedded"}
        raise RuntimeError(
            "alvo declara identidade oficial mas a logo oficial "
            "(embutida em src/brand-logo.js) nao veio no pacote")
    return {"icons": "skipped-no-brand"}


# --- Rebuild verificado ---------------------------------------------------

def _exe_info(root: Path) -> dict:
    exe = _exe_path(root)
    if not exe.is_file():
        return {}
    return {"path": str(exe), "sha256": _sha256_file(exe),
            "mtime": exe.stat().st_mtime, "bytes": exe.stat().st_size}


def _rebuild_frontend(root: Path, manifest: dict, *, manifest_hash: str,
                      backup: Path, before_sha, latest: dict,
                      platform_name=None, rebuild_runner=None,
                      schedule_runner=None) -> dict:
    """Binário/interface reconstruídos e verificados antes de "applied".

    Sem Tauri no alvo: skipped. Exe já provado deste manifest: verified.
    Fora do Windows: cargo build síncrono + verificação do exe.
    Windows: finalizador oculto fecha widget/backend, limpa cache,
    recompila, verifica exe/hash, reabre e escreve o resultado — até
    esse marcador confirmar, o estado é "rebuilding", nunca "applied".
    Se o finalizador falhar, ele próprio faz rollback (script standalone
    de rollback) e o marcador diz erro.
    """
    root = Path(root)
    frontend_hash = _frontend_hash(root)
    if "src-tauri/Cargo.toml" not in manifest:
        return {"frontend_rebuild": "skipped-no-tauri",
                "frontend_hash": frontend_hash, "exe": {}}
    stored = _stored_manifest()
    exe = _exe_path(root)
    if (exe.is_file() and stored.get("manifest_hash") == manifest_hash
            and stored.get("frontend_hash") == frontend_hash
            and (stored.get("exe") or {}).get("sha256") == _sha256_file(exe)
            and not _interface_divergence(root, stored)["interface"]):
        return {"frontend_rebuild": "verified-existing",
                "frontend_hash": frontend_hash, "exe": _exe_info(root)}
    windows = (platform_name or os.name) == "nt"
    if rebuild_runner is not None:
        result = rebuild_runner(root)
        if isinstance(result, dict) and result.get("frontend_rebuild") == "error":
            raise RuntimeError("rebuild da interface falhou: "
                               + str(result.get("error") or ""))
        if not _exe_path(root).is_file():
            raise RuntimeError("rebuild terminou sem binário do widget; "
                               "não vou dizer aplicado com interface velha")
        return {"frontend_rebuild": "built-verified",
                "frontend_hash": frontend_hash, "exe": _exe_info(root)}
    if windows:
        script = root / "scripts" / "finalizar_atualizacao.ps1"
        if not script.is_file():
            raise RuntimeError("script finalizador de rebuild ausente no alvo")
        pending = {
            "root": str(root), "backup": str(backup),
            "before_sha": before_sha, "version": latest.get("version"),
            "sha": latest.get("sha"), "manifest_hash": manifest_hash,
            "frontend_hash": frontend_hash,
            "desktop_html_sha256": (_sha256_file(root / "src" / "desktop.html")
                                    if (root / "src" / "desktop.html").is_file()
                                    else None),
            "exe_rel": "src-tauri/target/debug/myra-widget.exe",
            "result_file": str(_result_path()),
            "data_dir": str(data_dir()),
            "python": _venv_python(root),
            "started_at": time.time(),
        }
        _pending_path().parent.mkdir(parents=True, exist_ok=True)
        _pending_path().write_text(json.dumps(pending, ensure_ascii=False,
                                              indent=2), encoding="utf-8")
        try:
            _result_path().unlink()
        except OSError:
            pass
        command = ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
                   "-ExecutionPolicy", "Bypass", "-File", str(script),
                   "-PendingFile", str(_pending_path())]
        if schedule_runner is not None:
            schedule_runner(command)
        else:
            subprocess.Popen(
                command, cwd=str(root),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"frontend_rebuild": "rebuilding-finalizer",
                "frontend_hash": frontend_hash, "exe": {},
                "pending_file": str(_pending_path())}
    if not shutil.which("cargo"):
        raise RuntimeError("cargo não encontrado para recompilar a "
                           "interface embutida; sem rebuild a UI velha "
                           "continuaria — atualização revertida")
    started = time.time()
    result = subprocess.run(
        ["cargo", "build", "--manifest-path",
         str(root / "src-tauri" / "Cargo.toml")],
        capture_output=True, text=True, timeout=1800, **sem_janela())
    exe = _exe_path(root)
    if result.returncode != 0 or not exe.is_file() \
            or exe.stat().st_mtime < started - 1:
        raise RuntimeError("rebuild da interface falhou ou binário não "
                           "foi regenerado: " + (result.stderr or "")[-300:])
    return {"frontend_rebuild": "built-verified",
            "frontend_hash": frontend_hash, "exe": _exe_info(root)}


# Compat: nome antigo.
def _schedule_frontend_rebuild(root: Path) -> dict:
    return {"frontend_rebuild": "use-_rebuild_frontend",
            "frontend_hash": _frontend_hash(root)}


def _reconcile_pending(state: dict) -> dict:
    """Estado rebuilding/restarting só vira applied/erro com o marcador
    do finalizador conferido (manifest + exe presente com o hash)."""
    if state.get("state") not in {"rebuilding", "restarting"}:
        return state
    try:
        result = json.loads(_result_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return state
    if result.get("manifest_hash") != state.get("manifest_hash"):
        return state
    if result.get("state") == "applied":
        exe = Path(result.get("exe_path") or "")
        if not exe.is_file() or _sha256_file(exe) != result.get("exe_sha256"):
            return _save_state({
                **state, "state": "error", "progress": None,
                "update_available": True, "restart_required": False,
                "message": "Finalizador disse aplicado mas o binário "
                           "não confere; toque em Tentar de novo."})
        limpeza = cleanup_after_update(
            ROOT, keep_backup=Path(state["backup"]) if state.get("backup") else None)
        return _save_state({
            **state, **limpeza, "state": "applied", "progress": 100,
            "update_available": False, "restart_required": True,
            "frontend_rebuild": "built-verified-finalizer",
            "exe": {"path": str(exe), "sha256": result.get("exe_sha256")},
            "message": "Atualização aplicada e verificada: código, "
                       "interface e binário novos conferidos por hash."})
    if result.get("state") == "error":
        return _save_state({
            **state, "state": "error", "progress": None,
            "update_available": True, "restart_required": False,
            "message": "Atualização falhou no rebuild e foi revertida: "
                       + str(result.get("error") or "erro do finalizador")})
    return state


# --- Aplicar (transação com rollback real) --------------------------------

def apply(confirm: bool, fetch_json=None, download=None,
          root: Path | None = None, runner=None, fetch_text=None,
          pip_runner=None, rebuild_runner=None, schedule_runner=None,
          platform_name=None) -> dict:
    if confirm is not True:
        raise ValueError("atualização exige confirm=true")
    root = Path(root or ROOT)
    info = check(fetch_json=fetch_json, root=root, fetch_text=fetch_text)
    if not info.get("update_available"):
        return info
    latest = info["latest"]
    expected_version = latest.get("version")
    expected_sha = latest.get("sha") or ""
    _save_state({**info, "state": "applying", "progress": 10,
                 "message": "Baixando e aplicando a atualização…"})
    backup = None
    mutated = False
    before_sha = _local_commit(root)
    config_local = _config_snapshot(root)
    requirements_before = _requirements_hash(root)
    deps_installed = False
    manifest = None
    preserved = None
    try:
        # 1) Preparar pacote (download+verificação) antes de tocar no
        #    código sempre que o caminho é zip.
        zip_plan = None  # (zip_path, sha_a_conferir)
        git_plan = bool(latest["kind"] == "branch" and before_sha
                        and _SHA_RE.match(expected_sha or ""))
        if not git_plan:
            zip_plan = _prepare_zip(latest, download)
        # 2) Backup completo do código atual: rollback de qualquer passo.
        backup = _backup_code(root)
        mutated = True
        if git_plan:
            manifest, preserved = _apply_git(
                root, latest, runner=runner, download=download, info=info)
            if manifest is None:  # git impossível: zip do SHA fixo
                zip_plan = _prepare_zip(latest, download)
        if manifest is None:
            zip_path, zip_sha = zip_plan
            _save_state({**info, "state": "applying", "progress": 60,
                         "message": "Pacote verificado; substituindo "
                                    "100% do código…"})
            manifest = _apply_zip(zip_path, root, sha=zip_sha)
            if latest["kind"] == "branch" and before_sha and expected_sha:
                _align_git_head(root, expected_sha)
        _restore_config(root, config_local)
        # 3) Ícones/logo do alvo + dependências + cache.
        icons = _regenerate_icons(root, manifest)
        _restore_config(root, config_local)
        deps = _update_dependencies(root, requirements_before,
                                    pip_runner=pip_runner)
        deps_installed = deps.get("dependencies") == "installed-verified"
        manifest_hash = _manifest_hash(manifest)
        cache = _invalidate_ui_cache(root, manifest_hash)
        # 4) Verificação pós-atualização completa.
        div = _verify_manifest(root, manifest)
        if _divergence_total(div):
            raise RuntimeError("ficheiros não conferem com o alvo após "
                               "atualizar: " + json.dumps(
                                   _divergence_summary(div),
                                   ensure_ascii=False))
        instalada = _installed_version(root)
        if expected_version and instalada != expected_version:
            raise RuntimeError(
                f"versão no disco é {instalada}, esperado "
                f"{expected_version}; não vou dizer aplicado")
        for key in _KEY_FILES:
            if key in manifest and not (root / key).is_file():
                raise RuntimeError(f"ficheiro-chave ausente após "
                                   f"atualizar: {key}")
        # Atalhos/identidade Windows: best-effort registado, nunca
        # sucesso fingido — falha aqui não invalida código verificado.
        shortcuts = _repair_shortcuts(root, platform_name)
        # 5) Rebuild verificado (Windows: finalizador + marcador).
        rebuild = _rebuild_frontend(
            root, manifest, manifest_hash=manifest_hash, backup=backup,
            before_sha=before_sha, latest=latest,
            platform_name=platform_name, rebuild_runner=rebuild_runner,
            schedule_runner=schedule_runner)
        stored = _save_manifest(
            root, manifest, version=instalada or expected_version,
            sha=expected_sha or None,
            requirements_hash=deps.get("requirements_hash"),
            exe_info=rebuild.get("exe") or {})
        extra = {**icons, **deps, **cache, **shortcuts, **rebuild,
                 "manifest_hash": stored["manifest_hash"],
                 "manifest_files": len(manifest), "backup": str(backup)}
        if preserved:
            extra["preserved_local_changes"] = preserved
        if rebuild.get("frontend_rebuild") == "rebuilding-finalizer":
            return _save_state({
                **info, **extra, "state": "rebuilding", "progress": 90,
                "update_available": False, "restart_required": False,
                "message": "Código novo aplicado e verificado por hash. "
                           "A Myra vai fechar, recompilar a interface, "
                           "verificar o binário e reabrir sozinha; só "
                           "depois disso a atualização conta como aplicada."})
        limpeza = cleanup_after_update(root, keep_backup=backup)
        extra.update(limpeza)
        return _save_state({
            **info, **extra, "state": "applied", "progress": 100,
            "update_available": False, "restart_required": True,
            "message": ("Atualização aplicada e verificada: 100% do "
                        "código confere com o alvo por hash, dados e "
                        "configurações preservados."
                        + (f" Alterações locais preservadas no stash "
                           f"{preserved['stash']}." if preserved else ""))})
    except Exception as exc:
        rollback_note = "nada foi aplicado"
        if mutated and backup is not None:
            try:
                _restore_code(root, backup)
                _restore_config(root, config_local)
                if before_sha and _local_commit(root) not in (None, before_sha):
                    if runner is not None:
                        runner(["git", "-C", str(root), "reset", "--hard",
                                before_sha])
                    else:
                        _git(root, "reset", "--hard", before_sha, timeout=120)
                    _restore_code(root, backup)
                    _restore_config(root, config_local)
                if deps_installed:
                    _rollback_dependencies(root, backup, pip_runner)
                rollback_note = "revertida para o estado anterior"
            except Exception as rollback_exc:  # nunca fingir rollback
                rollback_note = (f"ROLLBACK FALHOU ({rollback_exc}); backup "
                                 f"manual em {backup}")
        return _save_state({
            **info, "state": "error", "progress": None,
            "update_available": True, "restart_required": False,
            "message": f"Atualização falhou ({rollback_note}): {exc}"})


def _path_size(path: Path) -> int:
    try:
        if path.is_file() or path.is_symlink():
            return path.lstat().st_size
        return sum(f.lstat().st_size for f in path.rglob("*")
                   if f.is_file() or f.is_symlink())
    except OSError:
        return 0


def _fmt_bytes(n: int) -> str:
    for unidade, limite in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= limite:
            return f"{n / limite:.1f} {unidade}".replace(".", ",")
    return f"{n} B"


def cleanup_after_update(root: Path, keep_backup: Path | None = None,
                         data_base: Path | None = None) -> dict:
    """Limpeza pos-validacao: versoes/backups antigos, staging, zip,
    caches e builds antigos. Allowlist estrita; nunca dados, config,
    chaves, workspace nem o rollback mais recente (keep_backup)."""
    root = Path(root); base = Path(data_base or data_dir())
    removed, freed = [], 0
    def apagar(alvo: Path):
        nonlocal freed
        try:
            alvo_resolvido = alvo.resolve()
        except OSError:
            return
        # Guardas: nunca raiz, nunca segredo, nunca preservar dados.
        if alvo_resolvido in (root.resolve(), base.resolve(), Path.home()):
            return
        if any(_SECRET_NAME.search(parte) for parte in alvo.parts):
            return
        if not (alvo.exists() or alvo.is_symlink()):
            return
        tamanho = _path_size(alvo)
        try:
            if alvo.is_dir() and not alvo.is_symlink():
                shutil.rmtree(alvo)
            else:
                alvo.unlink()
        except OSError:
            return
        freed += tamanho; removed.append(str(alvo))
    # Backups antigos: fica so o rollback mais recente.
    backups_dir = base / "update-backup"
    if backups_dir.is_dir():
        backups = sorted((p for p in backups_dir.iterdir() if p.is_dir()),
                         key=lambda p: p.stat().st_mtime, reverse=True)
        manter = Path(keep_backup).resolve() if keep_backup else (
            backups[0].resolve() if backups else None)
        for old in backups:
            if manter is None or old.resolve() != manter:
                apagar(old)
    for nome in ("update-staging", "update-staging-check",
                 "update-download.zip"):
        apagar(base / nome)
    for cache in _cache_dirs(root):
        apagar(cache)
    # Bytecode/caches de teste fora das pastas preservadas.
    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _PRESERVE_TOP]
        for nome in ("__pycache__", ".pytest_cache"):
            if nome in dirnames:
                apagar(Path(dirpath) / nome); dirnames.remove(nome)
    # Builds antigos: debug e incremental; o exe release atual fica.
    for rel in ("src-tauri/target/debug/incremental", "src-tauri/target/release/incremental",
                "src-tauri/target/release/.fingerprint"):
        apagar(root / rel)
    resultado = {"cleanup_freed_bytes": freed,
            "cleanup_freed": _fmt_bytes(freed),
            "cleanup_removed": removed,
            "cleanup_kept_rollback": str(keep_backup or "")}
    try:  # log interno de diagnostico; nunca mostrado ao utilizador
        log = base / "update-cleanup.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": time.time(), **resultado},
                                ensure_ascii=False) + "\n")
    except OSError:
        pass
    return resultado


def _prune_backups(keep: int = 3, exclude: Path | None = None) -> None:
    """Backups de update não crescem sem limite (o atual fica sempre)."""
    try:
        base = data_dir() / "update-backup"
        backups = sorted((p for p in base.iterdir() if p.is_dir()),
                         key=lambda p: p.stat().st_mtime, reverse=True)
        for old in backups[keep:]:
            if exclude is not None and old.resolve() == Path(exclude).resolve():
                continue
            shutil.rmtree(old, ignore_errors=True)
    except OSError:
        pass


def _prepare_zip(latest: dict, download) -> tuple:
    """Descarrega o pacote do alvo fixo e confere digest/SHA antes de
    tocar no código. Devolve (zip_path, sha_da_pasta_a_conferir)."""
    if latest["kind"] == "release":
        assets = sorted(
            [a for a in latest.get("assets") or []
             if str(a.get("name") or "").endswith(".zip") and a.get("url")],
            key=lambda a: 0 if "myra" in str(a.get("name")).lower() else 1)
        asset = assets[0] if assets else None
        digest = str((asset or {}).get("digest") or "")
        if asset and digest.startswith("sha256:"):
            url, expected_digest, zip_sha = asset["url"], digest[7:], ""
        elif latest.get("sha"):
            url = latest.get("zipball_url")
            expected_digest, zip_sha = "", latest["sha"]
        else:
            raise RuntimeError(
                "release sem digest SHA-256 nem commit resolvível; "
                "recuso aplicar pacote sem verificação")
    else:
        sha = latest.get("sha") or ""
        if not _SHA_RE.match(sha):
            raise RuntimeError("branch sem SHA fixo resolvido; recuso "
                               "baixar branch móvel sem verificação")
        url = latest.get("zipball_url") or (
            f"https://codeload.github.com/{_repo()}/zip/{sha}")
        expected_digest, zip_sha = "", sha
    if not url:
        raise RuntimeError("alvo sem pacote para baixar")
    dest = data_dir() / "update-download.zip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    sha256 = (download or _download)(url, dest)
    if expected_digest and sha256 != expected_digest:
        raise RuntimeError("integridade falhou: SHA-256 do pacote não "
                           "confere com o digest da release; nada aplicado")
    # Valida estrutura/SHA da pasta antes de qualquer mutação.
    staging = data_dir() / "update-staging-check"
    try:
        source = _extract_zip(dest, staging)
        _verify_zip_sha(source, staging, zip_sha)
        manifest = _manifest_from_tree(source)
        expected_version = latest.get("version")
        if expected_version:
            version_file = source / "tasks" / "version.py"
            text = version_file.read_text(encoding="utf-8") \
                if version_file.is_file() else ""
            m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', text, re.M)
            if not m or m.group(1) != expected_version:
                raise RuntimeError(
                    "pacote descarregado não é da versão alvo "
                    f"{expected_version}; nada aplicado")
        if "agent.py" not in manifest:
            raise RuntimeError("pacote sem agent.py; nada aplicado")
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return dest, zip_sha


def _apply_git(root: Path, latest: dict, *, runner, download, info):
    """Caminho git: stash do sujo, fetch, merge --ff-only do SHA fixo,
    HEAD conferido, obsoletos/untracked removidos, manifest verificado.
    Devolve (manifest, preserved) ou (None, preserved) p/ fallback zip."""
    root = Path(root)
    sha = latest["sha"]
    run = runner or (lambda cmd: subprocess.run(
        cmd, capture_output=True, text=True, timeout=600, **sem_janela()))
    preserved = _preserve_dirty(root)
    before = _local_commit(root)
    if sha == before:
        # Reparação na mesma versão/commit: o alvo já está no repo,
        # basta repor a árvore e remover obsoletos — sem rede.
        manifest = _manifest_from_git(root, sha)
        _clean_obsolete(root, manifest)
        div = _verify_manifest(root, manifest)
        if _divergence_total(div):
            raise RuntimeError("reparação não repôs a árvore do commit "
                               "alvo: " + json.dumps(
                                   _divergence_summary(div),
                                   ensure_ascii=False))
        return manifest, preserved
    fetched = run(["git", "-C", str(root), "fetch", "origin",
                   latest["branch"]])
    if getattr(fetched, "returncode", 1) != 0:
        fetched = run(["git", "-C", str(root), "fetch",
                       f"https://github.com/{_repo()}.git",
                       latest["branch"] + ":refs/remotes/origin/"
                       + latest["branch"]])
    if getattr(fetched, "returncode", 1) != 0:
        return None, preserved
    _save_state({**info, "state": "applying", "progress": 60,
                 "message": "Aplicando o commit alvo (fast-forward)…"})
    pulled = run(["git", "-C", str(root), "merge", "--ff-only", sha])
    if getattr(pulled, "returncode", 1) != 0:
        # Divergiu ou SHA inalcançável por ff: volta e usa o zip do
        # mesmo SHA fixo (histórico local fica no .git/stash/backup).
        if before:
            run(["git", "-C", str(root), "reset", "--hard", before])
        return None, preserved
    if _local_commit(root) != sha:
        raise RuntimeError("HEAD não ficou no commit alvo após o merge; "
                           "atualização revertida")
    manifest = _manifest_from_git(root, sha)
    _clean_obsolete(root, manifest)
    div = _verify_manifest(root, manifest)
    if _divergence_total(div):
        raise RuntimeError("árvore git não confere com o manifest do "
                           "commit alvo: " + json.dumps(
                               _divergence_summary(div), ensure_ascii=False))
    return manifest, preserved


def _align_git_head(root: Path, sha: str) -> None:
    """Após fallback zip sobre repo divergente: tenta alinhar HEAD ao
    commit alvo (a árvore já é a do alvo) para o .git não fingir outra
    versão. Best-effort: o manifest guardado é a prova se falhar."""
    try:
        fetched = _git(root, "fetch", "origin", sha, timeout=60)
        if fetched.returncode == 0:
            _git(root, "reset", "--soft", sha, timeout=60)
    except Exception:
        pass


def _repair_shortcuts(root: Path, platform_name=None) -> dict:
    if (platform_name or os.name) != "nt":
        return {"shortcuts": "skipped"}
    script = Path(root) / "scripts" / "reparar-atalhos-windows.ps1"
    if not script.is_file():
        return {"shortcuts": "skipped-no-script"}
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
             "-ExecutionPolicy", "Bypass", "-File", str(script)],
            capture_output=True, timeout=180,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"shortcuts": "repaired" if result.returncode == 0
                else f"failed:{result.returncode}"}
    except Exception as exc:
        return {"shortcuts": f"failed:{exc}"}


def _rollback_dependencies(root: Path, backup: Path, pip_runner) -> None:
    """Best-effort: requirements antigos do backup voltam ao venv."""
    req = Path(backup) / "requirements" / "requirements-core.txt"
    if not req.is_file():
        req = Path(backup) / "requirements.txt"
    if not req.is_file():
        return
    run = pip_runner or (lambda cmd: subprocess.run(
        cmd, capture_output=True, text=True, timeout=1800, **sem_janela()))
    try:
        run([_venv_python(root), "-m", "pip", "install", "-r", str(req)])
    except Exception:
        pass


def set_auto_update(enabled: bool) -> dict:
    """Atualização automática (toggle do usuário, persistido local).

    Ligado: a interface verifica, baixa e aplica sozinha (preservando
    dados/configurações/alterações locais, com rollback) e reinicia.
    Desligado: só avisa que há versão nova."""
    save_settings({"auto_update": bool(enabled)})
    return status()
