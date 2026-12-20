# -*- coding: utf-8 -*-
"""Regressões do updater: temporários pytest ocultos e rollback Windows."""
import importlib.util
import json
import tempfile
from pathlib import Path

from tasks import updater


def _load_standalone_rollback():
    path = Path(__file__).resolve().parents[1] / "scripts" / "rollback_atualizacao.py"
    spec = importlib.util.spec_from_file_location("myra_standalone_rollback", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_updater_ignora_diretorios_temporarios_de_teste():
    for rel in (
        ".pytest-hey-myra-validation",
        ".pytest-hey-myra-validation/test_case",
        ".pytest-hey-myra-validation2/test_case",
        "Tempmyra-browser-bridge-check",
    ):
        assert updater._is_generated_path(rel), rel


def test_rollback_independente_ignora_diretorios_temporarios_de_teste():
    rollback = _load_standalone_rollback()
    assert rollback.is_generated_path(".pytest-hey-myra-validation")
    assert rollback.is_generated_path(
        ".pytest-hey-myra-validation/test_case/output.txt"
    )
    assert rollback.is_generated_path("Tempmyra-browser-bridge-check")


def test_restore_code_nao_tenta_substituir_exe_identico_que_pode_estar_em_uso(
    monkeypatch,
):
    with tempfile.TemporaryDirectory(prefix="myra-updater-rollback-") as tmp:
        base = Path(tmp)
        root = base / "install"
        backup = base / "backup"
        exe_rel = "src-tauri/target/debug/myra-widget.exe"
        target = root / exe_rel
        saved = backup / ".myra-rollback" / "myra-widget.exe"
        target.parent.mkdir(parents=True)
        saved.parent.mkdir(parents=True)
        target.write_bytes(b"previous-widget-binary")
        saved.write_bytes(b"previous-widget-binary")
        (backup / ".myra-rollback" / "meta.json").write_text(
            json.dumps({"exe_rel": exe_rel}), encoding="utf-8"
        )
        (backup / "agent.py").write_text("# previous code\n", encoding="utf-8")
        (root / "agent.py").write_text(
            "# partially updated code\n", encoding="utf-8"
        )

        original_unlink = Path.unlink

        def deny_locked_exe_unlink(self, *args, **kwargs):
            if self == target:
                raise PermissionError("simulated Windows sharing violation")
            return original_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", deny_locked_exe_unlink)
        updater._restore_code(root, backup)

        assert target.read_bytes() == b"previous-widget-binary"
        assert (root / "agent.py").read_text(encoding="utf-8") == "# previous code\n"


def test_rollback_independente_preserva_exe_identico_em_uso(monkeypatch):
    rollback = _load_standalone_rollback()
    with tempfile.TemporaryDirectory(prefix="myra-standalone-rollback-") as tmp:
        base = Path(tmp)
        root = base / "install"
        backup = base / "backup"
        exe_rel = "src-tauri/target/debug/myra-widget.exe"
        target = root / exe_rel
        saved = backup / ".myra-rollback" / "myra-widget.exe"
        target.parent.mkdir(parents=True)
        saved.parent.mkdir(parents=True)
        target.write_bytes(b"old-widget")
        saved.write_bytes(b"old-widget")
        (backup / ".myra-rollback" / "meta.json").write_text(
            json.dumps({"exe_rel": exe_rel}), encoding="utf-8"
        )
        (backup / "agent.py").write_text("# previous\n", encoding="utf-8")
        (root / "agent.py").write_text("# current\n", encoding="utf-8")

        original_unlink = Path.unlink

        def deny_locked_exe_unlink(self, *args, **kwargs):
            if self == target:
                raise PermissionError("simulated Windows sharing violation")
            return original_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", deny_locked_exe_unlink)
        rollback.rollback(root, backup)

        assert target.read_bytes() == b"old-widget"
        assert (root / "agent.py").read_text(encoding="utf-8") == "# previous\n"
