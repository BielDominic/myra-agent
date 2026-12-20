# -*- coding: utf-8 -*-
"""Bloco local pós-0.26.39 (não publicado): confiabilidade/segurança."""
import importlib.util
import os
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def _prepare_release():
    spec = importlib.util.spec_from_file_location(
        "prepare_release", ROOT / "scripts" / "prepare_release.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_prepare_release_reporta_instalador_sem_versao_derivada(tmp_path):
    """Regressão: problems era usado antes de existir (NameError) e
    depois reiniciado, descartando o problema do instalador."""
    for rel in ("src-tauri/tauri.conf.json", "src-tauri/Cargo.toml",
                "README.md", "scripts/build-macos-app.sh",
                "scripts/build-windows-installer.ps1"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("sem versao derivada\n", encoding="utf-8")
    problems = _prepare_release().version_mismatches(tmp_path)
    assert any("build-macos-app" in p for p in problems)
    assert any("build-windows-installer" in p for p in problems)


def test_callbacks_spotify_deezer_nao_sao_isentos_de_auth():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from tasks.local_auth import LocalAuthMiddleware

    app = FastAPI()
    app.add_middleware(LocalAuthMiddleware)

    @app.get("/music/spotify/callback")
    def cb1():
        return {"status": "ok"}

    @app.get("/music/deezer/callback")
    def cb2():
        return {"status": "ok"}

    with mock.patch.dict(os.environ, {"MYRA_AUTH_MODE": "enforce",
                                      "MYRA_LOCAL_TOKEN": "t" * 40}):
        client = TestClient(app)
        assert client.get("/music/spotify/callback").status_code == 401
        assert client.get("/music/deezer/callback").status_code == 401


def test_plataforma_sem_codigo_dormente_spotify_deezer():
    js = (ROOT / "src" / "desktop-platform.js").read_text(encoding="utf-8")
    assert "spotify" not in js.lower()
    assert "deezer" not in js.lower()
    assert "data-music-connect" not in js


def test_autonomia_longa_interrompe_retoma_e_verifica(tmp_path):
    from tasks.long_task import TarefaLongaLojaLocal

    workspace = tmp_path / "loja"
    holder = {}

    def apos_passo(evento):
        if evento["passo"] == "catalogo":
            holder["tarefa"].interromper("pausa de teste")

    tarefa = TarefaLongaLojaLocal(workspace, hooks={"apos_passo": apos_passo})
    holder["tarefa"] = tarefa
    assert tarefa.executar()["status"] == "interrompida"
    retomada = TarefaLongaLojaLocal(workspace).executar()
    assert retomada["status"] == "concluida"
    assert retomada["evidencia"]["ok"] is True
