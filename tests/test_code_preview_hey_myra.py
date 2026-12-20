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
            "/hey-myra/status", "/code/panel", "/code/preview",
            "/task_steer"} <= rotas
    status = agent.hey_myra_status()
    assert status["nome"] == "Hey Myra" and status["hey_myra"] is True


# Codigo ao vivo so quando esta a programar (pedido do utilizador).
def test_painel_oculto_ocioso_e_sem_tarefa(tmp_path):
    (tmp_path / "index.html").write_text("<h1>antigo</h1>", encoding="utf-8")
    for task in ({}, {"task_id": None, "fase": None, "historico": []}):
        painel = code_preview.painel(task, tmp_path)
        assert painel["programando"] is False
        assert painel["visivel"] is False


def test_painel_oculto_tarefa_nao_codigo(tmp_path):
    task = {"task_id": "t2", "objetivo": "tocar musica relaxante",
            "fase": "executando",
            "historico": [{"passo": 1, "ferramenta": "youtube_search",
                           "ok": True, "resultado": "a tocar"}]}
    painel = code_preview.painel(task, tmp_path)
    assert painel["programando"] is False
    assert painel["visivel"] is False


def test_painel_visivel_a_programar(tmp_path):
    # Evidencia por ferramenta de ficheiro/codigo nos passos.
    task = {"task_id": "t3", "objetivo": "loja local", "fase": "executando",
            "historico": [{"passo": 1, "ferramenta": "write_file",
                           "ok": True, "resultado": "index criado"}]}
    painel = code_preview.painel(task, tmp_path)
    assert painel["programando"] is True
    assert painel["visivel"] is True
    # Regra reforcada 0.26.45: objetivo/planeamento sem passos NAO
    # mostra (pedido ainda nao iniciado); pausada tambem nao -- so
    # enquanto estiver codando de facto, com conteudo ao vivo.
    task2 = {"task_id": "t4", "objetivo": "criar um site em html",
             "fase": "planejando", "historico": []}
    assert code_preview.painel(task2, tmp_path)["visivel"] is False
    task3 = dict(task, fase="pausada")
    assert code_preview.painel(task3, tmp_path)["visivel"] is False


def test_painel_oculto_apos_terminar_mesmo_com_preview(tmp_path):
    (tmp_path / "index.html").write_text("<h1>Loja</h1>", encoding="utf-8")
    for fase in ("concluida", "falhou", "cancelada"):
        task = {"task_id": "t5", "objetivo": "criar um site",
                "fase": fase,
                "historico": [{"passo": 1, "ferramenta": "write_file",
                               "ok": True, "resultado": "index criado"}]}
        painel = code_preview.painel(task, tmp_path)
        assert painel["programando"] is False, fase
        assert painel["visivel"] is False, fase
        # Passos/preview continuam no payload (resultado/Code Studio).
        assert painel["passos"] and painel["preview"]["interativo"] is True
