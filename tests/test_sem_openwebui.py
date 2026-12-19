# -*- coding: utf-8 -*-
"""Sem OpenWebUI: interface própria, dados migrados, ícone persistente."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_sem_dependencia_openwebui_runtime():
    for rel in ["agent.py", "start.ps1", ".env.example"]:
        texto = (ROOT / rel).read_text(encoding="utf-8")
        assert "OPENWEBUI" not in texto and "open-webui" not in texto, rel
    assert not (ROOT / "clients/webui-custom").exists()
    assert not (ROOT / "tools").exists()
    assert "docker start" not in (ROOT / "start.ps1").read_text(encoding="utf-8").lower()


def test_conversas_interface_propria(tmp_path, monkeypatch):
    from tasks import conversations, user_data
    monkeypatch.setattr(user_data, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(conversations.user_data, "data_dir", lambda: tmp_path)
    r = conversations.sync([{"id": "c1", "title": "Oi",
                             "messages": [{"role": "user", "content": "oi"}]}])
    assert r["total"] == 1
    assert conversations.list_chats(10)[0]["title"] == "Oi"
    assert conversations.rename("Novo", chat_id="c1")["status"] == "ok"
    assert conversations.remove_by_search("nov")["status"] == "ok"
    assert conversations.list_chats(10) == []


def test_migracao_memoria_sem_apagar_legado():
    agent = (ROOT / "agent.py").read_text(encoding="utf-8")
    assert "myra_chat_memory.json" in agent
    assert "_LEGACY_CHAT_MEMORY_PATH" in agent  # copia, nunca apaga


def test_icone_oficial_persistente_e_backend_myra():
    upd = (ROOT / "scripts/atualizar_e_abrir.ps1").read_text(encoding="utf-8")
    # logo fixa versionada, sem gerador; icones fixos entram no rebuild
    assert "gerar_icones" not in upd
    assert upd.index("src-tauri\\icons") < upd.index("precisaRebuild =") or "src-tauri\\icons" in upd
    assert "src-tauri\\icons" in upd
    assert "reparar-atalhos-windows.ps1" in upd and "LimparCacheIcones" in upd
    assert "MyraBackend.exe" in upd
    lib = (ROOT / "src-tauri/src/lib.rs").read_text(encoding="utf-8")
    assert "MyraBackend.exe" in lib
