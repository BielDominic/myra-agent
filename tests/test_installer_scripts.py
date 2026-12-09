# -*- coding: utf-8 -*-
"""Instaladores Mac (sem licença Apple) e Windows: estrutura e docs."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_build_macos_dry_run_e_bootstrap():
    script = (ROOT / "scripts/build-macos-app.sh").read_text(encoding="utf-8")
    assert "sem licença Apple" in script
    assert "myra-launcher" in script and "setup.sh" in script
    assert "hdiutil" in script and "sha256" in script.lower()
    env = {**os.environ, "MYRA_BUILD_DRY_RUN": "1"}
    result = subprocess.run(
        ["bash", "scripts/build-macos-app.sh", "/tmp/myra-dist-test"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "Gatekeeper" in result.stdout


def test_gatekeeper_documentado_pt_en():
    pt = (ROOT / "docs/MACOS.md").read_text(encoding="utf-8")
    en = (ROOT / "docs/MACOS.en.md").read_text(encoding="utf-8")
    assert "botão direito" in pt and "não pagar a licença" in pt
    assert "right-click" in en and "not signed or" in en


def test_build_windows_bootstrap_e_checksum():
    script = (ROOT / "scripts/build-windows-installer.ps1").read_text(
        encoding="utf-8")
    assert "Myra.bat" in script and "setup.ps1" in script
    assert "SHA256" in script and "Inno Setup" in script
