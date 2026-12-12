#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prepara uma release GitHub da Myra sem publicar nada.

Verifica sincronia de versão (tasks/version.py, Tauri, Cargo, README),
extrai as notas de docs/CHANGELOG.md ([Unreleased]) e gera manifest.json
com SHA-256 dos artefatos encontrados. Publicar continua manual/CI:
este script nunca faz upload nem cria tag.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tasks.version import VERSION  # noqa: E402


def version_mismatches(root: Path = ROOT) -> list[str]:
    problems = []
    checks = {
        "src-tauri/tauri.conf.json": r'"version"\s*:\s*"([^"]+)"',
        "src-tauri/Cargo.toml": r'(?m)^version\s*=\s*"([^"]+)"',
        "README.md": r"versão \*\*([0-9]+\.[0-9]+\.[0-9]+)\*\*",
        "docs/WELCOME.md": r"# Boas-vindas à Myra ([0-9]+\.[0-9]+\.[0-9]+)",
        "docs/WELCOME.en.md": r"# Welcome to Myra ([0-9]+\.[0-9]+\.[0-9]+)",
    }
    # README tem 3 menções (badge, estado, versão atual): todas sincronizadas.
    readme = root / "README.md"
    if readme.exists():
        for found in re.findall(r"0\.26\.\d+", readme.read_text(encoding="utf-8")):
            if found != VERSION:
                problems.append(f"README.md: menção {found} != {VERSION}")
    # Instaladores derivam a versão de tasks/version.py (fonte única);
    # versão hardcoded neles é dessincronia.
    for rel in ("scripts/build-macos-app.sh",
                "scripts/build-windows-installer.ps1"):
        path = root / rel
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        if "tasks/version.py" not in text and "tasks\\version.py" not in text:
            problems.append(f"{rel}: não deriva versão de tasks/version.py")
    for rel, pattern in checks.items():
        path = root / rel
        match = re.search(pattern, path.read_text(encoding="utf-8")) \
            if path.exists() else None
        if not match:
            problems.append(f"{rel}: versão não encontrada")
        elif match.group(1) != VERSION:
            problems.append(f"{rel}: {match.group(1)} != {VERSION}")
    return problems


def release_notes(root: Path = ROOT) -> str:
    """Notas SO da versao atual: seccao ``## VERSION`` do changelog.

    Fallback para ``## [Unreleased]`` apenas se a versao atual ainda
    nao tiver seccao propria (pre-release). Nunca misturar versoes
    antigas nas notas da atual.
    """
    text = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    for cabecalho in (f"## {VERSION}", "## [Unreleased]"):
        start = text.find(cabecalho)
        if start < 0:
            continue
        rest = text[start + len(cabecalho):]
        # Descarta o resto da linha do cabecalho (titulo da seccao).
        rest = rest.split("\n", 1)[1] if "\n" in rest else ""
        nxt = rest.find("\n## ")
        body = (rest if nxt < 0 else rest[:nxt]).strip()
        if body:
            return f"# Myra {VERSION}\n\n{body}\n"
    return f"# Myra {VERSION}\n"


def artifact_manifest(artifacts_dir: Path) -> list[dict]:
    items = []
    if not artifacts_dir.is_dir():
        return items
    for path in sorted(p for p in artifacts_dir.rglob("*") if p.is_file()):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        items.append({"file": str(path.relative_to(artifacts_dir)),
                      "bytes": path.stat().st_size, "sha256": digest})
    return items


def prepare(out_dir: Path, artifacts_dir: Path | None = None,
            root: Path = ROOT) -> dict:
    problems = version_mismatches(root)
    if problems:
        raise ValueError("versões dessincronizadas: " + "; ".join(problems))
    artifacts = artifact_manifest(artifacts_dir) if artifacts_dir else []
    if artifacts_dir and not artifacts:
        raise ValueError("pasta de artefatos vazia: nada para publicar")
    out_dir.mkdir(parents=True, exist_ok=True)
    notes = release_notes(root)
    (out_dir / "RELEASE-NOTES.md").write_text(notes, encoding="utf-8")
    manifest = {"name": "Myra", "version": VERSION,
                "tag": f"v{VERSION}",
                "artifacts": artifacts,
                "published": False,
                "note": "Preparado localmente; publicar é passo manual/CI."}
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    sums = "".join(f"{a['sha256']}  {a['file']}\n"
                   for a in manifest["artifacts"])
    (out_dir / "SHA256SUMS.txt").write_text(sums, encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="dist/release")
    parser.add_argument("--artifacts", default=None,
                        help="pasta com .dmg/.exe/.zip já construídos")
    args = parser.parse_args()
    try:
        manifest = prepare(Path(args.out),
                           Path(args.artifacts) if args.artifacts else None)
    except ValueError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
