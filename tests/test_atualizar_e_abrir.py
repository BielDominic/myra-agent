# -*- coding: utf-8 -*-
"""Fluxo um-clique atualizar+abrir: salvaguardas dos scripts.

Regressão do problema real: pull + start.ps1 não abria a interface
atualizada porque o widget Tauri embute src/ no .exe compilado e o
abrir_tudo abria o binário antigo sem recompilar.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PS1 = (ROOT / "scripts" / "atualizar_e_abrir.ps1").read_text(encoding="utf-8")
SH = (ROOT / "scripts" / "atualizar_e_abrir.sh").read_text(encoding="utf-8")
ABRIR = (ROOT / "scripts" / "abrir_tudo.ps1").read_text(encoding="utf-8")
START = (ROOT / "start.ps1").read_text(encoding="utf-8")
BAT = (ROOT / "ATUALIZAR-E-ABRIR.bat").read_text(encoding="utf-8")


def test_windows_guarda_alteracoes_e_pull_seguro():
    assert "git stash push --include-untracked" in PS1
    assert "git pull --ff-only origin main" in PS1
    # Windows: alteracoes ficam preservadas no stash (nao reaplicadas
    # por cima da versao nova, ao contrario do .sh); nada se perde e o
    # script diz onde recuperar.
    assert "nao reaplicadas" in PS1
    assert "git stash list" in PS1
    # reset --hard so apos backup (branch + stash): nada se perde.
    assert PS1.index("git branch $backup") < PS1.index("git reset --hard")


def test_windows_recompila_widget_quando_interface_muda():
    assert "myra-widget.exe" in PS1
    assert "LastWriteTime" in PS1  # compara src/ com o .exe
    assert "cargo build" in PS1
    assert "rustup.rs" in PS1  # diagnóstico claro sem Rust


def test_windows_nao_mata_todo_python_e_espera_backend():
    assert "Get-Process python" not in PS1  # só quem ocupa a 8000
    assert "Get-NetTCPConnection -LocalPort 8000" in PS1
    assert "127.0.0.1:8000" in PS1
    assert "backend-erro.log" in PS1


def test_abrir_tudo_e_start_usam_fluxo_novo():
    assert "atualizar_e_abrir.ps1" in ABRIR and "-SemPull" in ABRIR
    assert "target\\debug\\myra-widget.exe" not in ABRIR  # não abre .exe cru
    assert "atualizar_e_abrir.ps1" in START  # start.ps1 também abre widget
    assert "atualizar_e_abrir.ps1" in BAT


def test_mac_equivalente_e_sintaxe_bash():
    for trecho in ("git stash push --include-untracked",
                   "git pull --ff-only origin main", "cargo build",
                   "-newer", "127.0.0.1:8000"):
        assert trecho in SH
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash ausente neste ambiente")
    resultado = subprocess.run(
        [bash, "-n", str(ROOT / "scripts" / "atualizar_e_abrir.sh")],
        capture_output=True, text=True)
    if resultado.returncode != 0 and "execvpe(/bin/bash)" in resultado.stderr:
        # Windows: bash.exe e o relay WSL sem distro//bin/bash.
        pytest.skip("bash/WSL nao funcional nesta maquina Windows")
    assert resultado.returncode == 0, resultado.stderr
