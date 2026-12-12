# -*- coding: utf-8 -*-
"""Gera docs/WELCOME.md e docs/WELCOME.en.md do registro de capacidades.

Uso: python scripts/generate_welcome.py [--check]
--check falha (exit 1) se os documentos estiverem desatualizados.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tasks.identity import welcome_markdown  # noqa: E402
from tasks.version import VERSION  # noqa: E402


def _changelog_excerpt() -> str:
    path = ROOT / "docs" / "CHANGELOG.md"
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    # Só a secção da versão atual: notas internas antigas ([Unreleased])
    # nunca aparecem nas boas-vindas do utilizador.
    start = text.find(f"## {VERSION}")
    if start < 0:
        return ""
    rest = text[start:]
    nxt = rest.find("\n## ", 10)
    excerpt = rest if nxt < 0 else rest[:nxt]
    return excerpt.strip()[:4000]


def render() -> dict:
    excerpt = _changelog_excerpt()
    return {
        ROOT / "docs" / "WELCOME.md": welcome_markdown("pt-BR", excerpt),
        ROOT / "docs" / "WELCOME.en.md": welcome_markdown("en", excerpt),
    }


def main() -> int:
    check = "--check" in sys.argv
    stale = []
    for path, content in render().items():
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.write_text(content, encoding="utf-8")
            print(f"gerado: {path.relative_to(ROOT)}")
    if stale:
        print("desatualizado (rode scripts/generate_welcome.py):", ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
