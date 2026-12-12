# -*- coding: utf-8 -*-
"""Skills importáveis em formato aberto (bloco 0.26.39).

Formato: ``SKILL.md`` com frontmatter (``name``, ``description``,
``permissions``/``allowed-tools``) ou ``manifest.json`` equivalente —
o padrão aberto usado por vários agentes. Origens reais:
- catálogo embutido da Myra (skills de exemplo versionadas no repo);
- pasta/ficheiro/zip local escolhido pelo utilizador;
- URL do GitHub (repo, pasta ou ficheiro raw) — descarrega só o
  SKILL.md/manifest, com limite de tamanho.

Segurança: importar NUNCA executa código. Scripts que venham na skill
ficam listados e bloqueados; a skill entra inativa, com hash SHA-256
do conteúdo, e só é ativada com permissões concedidas explicitamente
(subconjunto do que ela pede). Testar = dry-run de validação (parse,
hash, permissões), sem executar nada. Remover apaga a pasta importada.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path

from tasks import user_data as _user_data

ALLOWED_PERMISSIONS = ("read", "write", "execute", "network")
_MAX_BYTES = 2 * 1024 * 1024
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
_REPO_ROOT = Path(__file__).resolve().parent.parent
_BUNDLED = _REPO_ROOT / "assets" / "skills"


def skills_dir() -> Path:
    configured = os.environ.get("MYRA_SKILLS_DIR", "").strip()
    root = Path(configured).expanduser() if configured \
        else _user_data.data_dir() / "skills_imported"
    root.mkdir(parents=True, exist_ok=True)
    return root


# ------------------------------------------------------------------- parsing
def parse_skill_md(text: str) -> dict:
    """Frontmatter simples (chave: valor; listas com vírgulas ou [a, b])."""
    text = str(text or "")
    meta, body = {}, text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            header, body = text[3:end], text[end + 4:]
            for line in header.splitlines():
                if ":" not in line or line.startswith((" ", "\t", "-")):
                    continue
                key, value = line.split(":", 1)
                meta[key.strip().lower()] = value.strip().strip("\"'")
    permissions = _parse_list(
        meta.get("permissions") or meta.get("allowed-tools")
        or meta.get("allowed_tools") or "")
    # allowed-tools pode trazer nomes de ferramentas; só permissões
    # conhecidas contam como permissão, o resto fica como ferramenta.
    tools = [p for p in permissions if p not in ALLOWED_PERMISSIONS]
    return {"name": meta.get("name", ""), "description": meta.get("description", ""),
            "version": meta.get("version", "0.1.0"),
            "license": meta.get("license", ""),
            "permissions": [p for p in permissions if p in ALLOWED_PERMISSIONS],
            "tools": tools, "body": body.strip()}


def _parse_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip().lower() for v in value if str(v).strip()]
    raw = str(value or "").strip().strip("[]")
    return [p.strip().strip("\"'").lower() for p in re.split(r"[,\s]+", raw)
            if p.strip()]


def _validate(manifest: dict) -> dict:
    name = str(manifest.get("name") or "").strip().lower()
    if not _NAME_RE.match(name):
        raise ValueError("skill sem nome válido (minúsculas, números, -._) "
                         "/ skill needs a valid name")
    if not str(manifest.get("description") or "").strip():
        raise ValueError("skill sem descrição / skill needs a description")
    permissions = _parse_list(manifest.get("permissions") or [])
    unknown = [p for p in permissions if p not in ALLOWED_PERMISSIONS]
    if unknown:
        raise ValueError(f"permissões desconhecidas: {unknown} "
                         f"(permitidas: {list(ALLOWED_PERMISSIONS)})")
    return {"name": name,
            "description": str(manifest["description"]).strip()[:500],
            "version": str(manifest.get("version") or "0.1.0")[:40],
            "license": str(manifest.get("license") or "")[:80],
            "permissions": permissions,
            "tools": [str(t)[:60] for t in manifest.get("tools") or []]}


def _hash_files(files: dict[str, bytes]) -> str:
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(files[name])
        digest.update(b"\0")
    return digest.hexdigest()


# ------------------------------------------------------------------- catálogo
def catalog() -> list[dict]:
    """Skills embutidas (ficheiros reais no repo) + como importar do GitHub."""
    entries = []
    if _BUNDLED.is_dir():
        for folder in sorted(_BUNDLED.iterdir()):
            skill_file = folder / "SKILL.md"
            if not skill_file.is_file():
                continue
            parsed = parse_skill_md(skill_file.read_text(encoding="utf-8"))
            try:
                manifest = _validate(parsed)
            except ValueError:
                continue
            entries.append({**manifest, "source": "embutida",
                            "path": str(folder),
                            "hash": _hash_files(
                                {"SKILL.md": skill_file.read_bytes()})})
    return entries


# ------------------------------------------------------------------ importação
def _store(manifest, files: dict[str, bytes], source: str) -> dict:
    manifest = _validate(manifest)
    scripts = sorted(name for name in files
                     if name.lower().endswith((".py", ".js", ".sh", ".ps1",
                                               ".bat", ".exe")))
    target = skills_dir() / manifest["name"]
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for name, data in files.items():
        destination = (target / name).resolve()
        if not str(destination).startswith(str(target.resolve())):
            shutil.rmtree(target, ignore_errors=True)
            raise ValueError(f"caminho inseguro na skill: {name}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    record = {**manifest, "source": source, "hash": _hash_files(files),
              "files": sorted(files), "scripts": scripts,
              "scripts_blocked": bool(scripts),
              "enabled": False, "granted_permissions": []}
    (target / "myra-skill.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return record


def import_local(path) -> dict:
    source = Path(str(path or "")).expanduser()
    if not source.exists():
        raise ValueError("caminho não encontrado / path not found")
    files: dict[str, bytes] = {}
    if source.is_dir():
        for item in sorted(source.rglob("*")):
            if item.is_file() and item.name != "myra-skill.json":
                if item.stat().st_size > _MAX_BYTES:
                    raise ValueError(f"ficheiro grande demais: {item.name}")
                files[str(item.relative_to(source))] = item.read_bytes()
    elif source.suffix.lower() == ".zip":
        with zipfile.ZipFile(io.BytesIO(source.read_bytes())) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                if info.file_size > _MAX_BYTES:
                    raise ValueError(f"ficheiro grande demais: {info.filename}")
                files[info.filename] = archive.read(info)
    elif source.name == "SKILL.md":
        files["SKILL.md"] = source.read_bytes()
    else:
        raise ValueError("importe uma pasta com SKILL.md, um SKILL.md ou um .zip")
    return _import_files(files, source=f"local:{source}")


def _import_files(files, source):
    total = sum(len(data) for data in files.values())
    if total > _MAX_BYTES * 4:
        raise ValueError("skill grande demais / skill too large")
    if "SKILL.md" in files:
        parsed = parse_skill_md(files["SKILL.md"].decode("utf-8", "replace"))
        return _store(parsed, files, source)
    if "manifest.json" in files:
        manifest = json.loads(files["manifest.json"].decode("utf-8", "replace"))
        return _store(manifest, files, source)
    # Pasta dentro do zip com SKILL.md um nível abaixo.
    for name in list(files):
        if name.endswith("/SKILL.md"):
            prefix = name[: -len("SKILL.md")]
            inner = {k[len(prefix):]: v for k, v in files.items()
                     if k.startswith(prefix)}
            parsed = parse_skill_md(inner["SKILL.md"].decode("utf-8", "replace"))
            return _store(parsed, inner, source)
    raise ValueError("sem SKILL.md nem manifest.json / no SKILL.md or manifest.json")


def github_raw_urls(url: str) -> list[str]:
    """URLs raw candidatas para um link GitHub (repo/pasta/ficheiro)."""
    raw = str(url or "").strip()
    if raw.startswith("https://raw.githubusercontent.com/"):
        return [raw]
    match = re.fullmatch(
        r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?"
        r"(?:/(?:tree|blob)/([^/]+)(?:/(.*))?)?/?", raw)
    if not match:
        raise ValueError("URL GitHub inválida (esperado "
                         "https://github.com/dono/repo[/tree/branch/pasta])")
    owner, repo, branch, subpath = match.groups()
    branch = branch or "main"
    subpath = (subpath or "").strip("/")
    base = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}"
    if subpath.endswith(("SKILL.md", "manifest.json")):
        return [f"{base}/{subpath}"]
    prefix = f"{base}/{subpath}" if subpath else base
    return [f"{prefix}/SKILL.md", f"{prefix}/manifest.json"]


def import_github(url, fetcher=None) -> dict:
    """Descarrega só SKILL.md/manifest do GitHub; nunca executa código."""
    fetch = fetcher or _fetch
    errors = []
    for candidate in github_raw_urls(url):
        try:
            data = fetch(candidate)
        except Exception as exc:
            errors.append(f"{candidate}: {type(exc).__name__}")
            continue
        if len(data) > _MAX_BYTES:
            raise ValueError("ficheiro grande demais / file too large")
        name = candidate.rsplit("/", 1)[-1]
        return _import_files({name: data}, source=f"github:{url}")
    raise ValueError("não encontrei SKILL.md/manifest.json nesse link: "
                     + "; ".join(errors))


def _fetch(url) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Myra"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read(_MAX_BYTES + 1)


def import_bundled(name) -> dict:
    for entry in catalog():
        if entry["name"] == str(name or "").strip().lower():
            return import_local(entry["path"])
    raise LookupError("skill embutida não encontrada / bundled skill not found")


# -------------------------------------------------------------------- gestão
def _record_path(name) -> Path:
    if not _NAME_RE.match(str(name or "")):
        raise ValueError("nome de skill inválido")
    return skills_dir() / str(name) / "myra-skill.json"


def list_imported() -> list[dict]:
    out = []
    for record_file in sorted(skills_dir().glob("*/myra-skill.json")):
        try:
            out.append(json.loads(record_file.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def get_imported(name) -> dict:
    path = _record_path(name)
    if not path.is_file():
        raise LookupError("skill não importada / skill not imported")
    return json.loads(path.read_text(encoding="utf-8"))


def _save_record(record) -> dict:
    _record_path(record["name"]).write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return record


def set_enabled(name, enabled, granted_permissions=None) -> dict:
    """Ativar exige conceder permissões (subconjunto do pedido)."""
    record = get_imported(name)
    if enabled:
        granted = _parse_list(granted_permissions or [])
        extra = [p for p in granted if p not in record["permissions"]]
        if extra:
            raise ValueError(f"permissões não pedidas pela skill: {extra}")
        missing = [p for p in record["permissions"] if p not in granted]
        if missing:
            raise ValueError(
                f"a skill pede {record['permissions']}; conceda "
                f"explicitamente ou não ative (faltam {missing})")
        record["granted_permissions"] = granted
        record["enabled"] = True
    else:
        record["enabled"] = False
    return _save_record(record)


def test_skill(name) -> dict:
    """Dry-run: parse + hash + permissões. Não executa código nenhum."""
    record = get_imported(name)
    folder = skills_dir() / record["name"]
    files = {}
    for relative in record["files"]:
        path = folder / relative
        if path.is_file():
            files[relative] = path.read_bytes()
    hash_ok = _hash_files(files) == record["hash"]
    checks = {"hash_ok": hash_ok,
              "permissions_known": all(
                  p in ALLOWED_PERMISSIONS for p in record["permissions"]),
              "scripts_blocked": record["scripts_blocked"],
              "enabled": record["enabled"]}
    return {"name": record["name"], "ok": bool(hash_ok and checks["permissions_known"]),
            "checks": checks, "executed": False,
            "note_pt": "Teste seco: nada foi executado. Scripts da skill "
                       "continuam bloqueados.",
            "note_en": "Dry run: nothing was executed. Skill scripts "
                       "stay blocked."}


def remove_skill(name) -> dict:
    record = get_imported(name)
    shutil.rmtree(skills_dir() / record["name"])
    return {"removed": True, "name": record["name"]}
