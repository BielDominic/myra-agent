#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rollback standalone de uma atualização da Myra (só stdlib).

Chamado pelo finalizador Windows (scripts/finalizar_atualizacao.ps1)
quando o rebuild/verificação do binário falha depois de o código novo
já estar no disco. Não importa nada de tasks/: mesmo que o código novo
esteja partido, este script repõe o backup byte a byte, o binário
anterior, os gerados e a config — sem tocar em dados/config/segredos
do utilizador (mesma allowlist de tasks/updater.py).

Uso: python scripts/rollback_atualizacao.py --pending <update-pending.json>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path, PurePosixPath

PRESERVE_TOP = {
    ".git", "venv", ".venv", "workspace", "notes.txt",
    "chrome_profile", "chromium_profile", "screenshots",
    "logs", "data", ".myra", "backups", "llm-eyes",
    "recovery-backups", "_backups", "diff-local-myra.patch",
    "searxng", "searxng_config", ".vscode", ".idea",
}
GENERATED = {
    "src/assets/myra-logo.png", "src/assets/myra-logo-light.png",
    "src/assets/favicon.png", "src/assets/favicon.ico",
    "docs/assets/myra-logo.png", "src-tauri/icons/.myra-brand.json",
}
GENERATED_DIRS = {"__pycache__", ".pytest_cache", "node_modules"}
GENERATED_DIR_RE = re.compile(
    r"^(?:\.pytest-.*|pytest-tmp|pytest-.*|test_.*_tmp|tmp_?test.*|tempmyra-.*)$", re.I)
SECRET_NAME = re.compile(
    r"(^\.env($|\.)|local_token$|token\.(txt|json|key)$|^\.token|^\.telegram_|\.(key|pem|sqlite3?|db)$"
    r"|secret|api[_-]?key|apikey)", re.I)


def is_user_path(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    if not parts:
        return True
    if parts[0] in PRESERVE_TOP:
        return True
    if rel == ".env.example":
        return False
    if len(parts) == 2 and parts[0] == "config" and parts[1].endswith(".json"):
        return True
    return bool(SECRET_NAME.search(parts[-1]))


def is_generated_path(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    if (rel in GENERATED
            or any(p in GENERATED_DIRS or GENERATED_DIR_RE.match(p)
                   for p in parts)):
        return True
    if parts[:2] in (("src-tauri", "target"), ("src-tauri", "gen")):
        return True
    return rel.endswith((".pyc", ".pyo"))


def walk_code_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        dirnames[:] = [
            name for name in dirnames
            if not is_user_path(name if rel_dir == "." else f"{rel_dir}/{name}")
            and not is_generated_path(
                name if rel_dir == "." else f"{rel_dir}/{name}")]
        for name in filenames:
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if not is_user_path(rel) and not is_generated_path(rel):
                yield rel


def rollback(root: Path, backup: Path) -> None:
    root, backup = Path(root), Path(backup)
    if not backup.is_dir():
        raise SystemExit(f"backup de rollback ausente: {backup}")
    meta = {}
    try:
        meta = json.loads((backup / ".myra-rollback" / "meta.json")
                          .read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        meta = {}
    for rel in list(walk_code_files(root)):
        try:
            (root / rel).unlink()
        except OSError:
            pass
    for dirpath, _dirnames, filenames in os.walk(backup):
        rel_dir = Path(dirpath).relative_to(backup).as_posix()
        if rel_dir == ".myra-rollback" or rel_dir.startswith(".myra-rollback/"):
            continue
        for name in filenames:
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(dirpath) / name, target)
    for rel in GENERATED:
        saved = backup / ".myra-rollback" / "gerados" / rel
        target = root / rel
        if saved.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, target)
        elif target.is_file():
            target.unlink()
    config_dir = root / "config"
    if config_dir.is_dir():
        for f in config_dir.glob("*.json"):
            if f.name not in (meta.get("config") or []):
                f.unlink()
    base = root / "src-tauri" / "target" / "debug"
    exe_rel = meta.get("exe_rel")
    saved = (backup / ".myra-rollback" / Path(exe_rel).name
             if exe_rel else None)
    for candidate in (base / "myra-widget.exe", base / "myra-widget"):
        if not candidate.is_file():
            continue
        if (saved and saved.is_file() and exe_rel and candidate == root / exe_rel
                and hashlib.sha256(candidate.read_bytes()).digest()
                == hashlib.sha256(saved.read_bytes()).digest()):
            continue
        candidate.unlink()
    if exe_rel:
        if not saved or not saved.is_file():
            raise RuntimeError("Executável anterior ausente no backup de rollback")
        target = root / exe_rel
        if (not target.is_file()
                or hashlib.sha256(target.read_bytes()).digest()
                != hashlib.sha256(saved.read_bytes()).digest()):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, target)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pending", required=True,
                        help="update-pending.json do updater")
    args = parser.parse_args(argv)
    pending = json.loads(Path(args.pending).read_text(encoding="utf-8"))
    rollback(Path(pending["root"]), Path(pending["backup"]))
    print(f"Rollback concluído: código reposto de {pending['backup']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
