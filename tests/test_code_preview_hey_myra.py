# -*- coding: utf-8 -*-
from tasks import code_preview


def test_painel_sem_preview_diz_o_motivo(tmp_path):
    task = {"task_id": "t1", "objetivo": "loja local", "fase": "executando",
            "historico": [{"passo": 1, "ferramenta": "write_file",
                           "ok": True, "resultado": "index criado"}],
            "controles": ["orientar", "pausar"]}
    painel = code_preview.painel(task, tmp_path)
    assert painel["preview"] is None
    assert "preview aparece" in painel["preview_motivo"]
    assert painel["passos"][0]["ferramenta"] == "write_file"
    assert painel["editor_expandido"] is True


def test_preview_interativo_quando_index_existe(tmp_path):
    (tmp_path / "index.html").write_text(
        "<h1>Loja de celulares</h1><button>Comprar</button>",
        encoding="utf-8")
    task = {"task_id": "t1", "objetivo": "loja", "fase": "concluida",
            "historico": []}
    painel = code_preview.painel(task, tmp_path)
    assert painel["preview"]["interativo"] is True
    assert "Loja de celulares" in code_preview.preview_html(tmp_path)
    assert "sandbox" in code_preview.painel_html(task, tmp_path)


def test_hey_myra_aliases_e_nome():
    import agent
    from tasks.routes_media import router as _media_router
    rotas = {getattr(r, "path", "") for r in agent.app.routes}
    rotas |= {getattr(r, "path", "") for r in _media_router.routes}
    assert {"/hey-myra/status", "/hey-myra/turn", "/hey-myra/stream",
            "/remira/status", "/code/panel", "/code/preview",
            "/task_steer"} <= rotas
    status = agent.remira_status()
    assert status["nome"] == "Hey Myra" and status["hey_myra"] is True
