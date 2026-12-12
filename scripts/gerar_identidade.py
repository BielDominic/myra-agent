#!/usr/bin/env python3
"""Compatibilidade: a identidade oficial tem UM gerador central.

Delega para scripts/gerar_icones.py (fonte unica versionada em
assets/brand/, hash conferido). Nao gerar icone por outro caminho.
"""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("gerar_icones.py")),
                   run_name="__main__")
