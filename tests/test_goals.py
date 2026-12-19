# -*- coding: utf-8 -*-
"""Objetivos persistentes multi-dia (tasks/goals.py): criar, checkpoints
com evidência, retomada após reabrir o banco, conclusão só com evidência,
bloqueios, relatório pt-BR/en e isolamento por MYRA_GOALS_DB."""
import importlib
import math

import pytest

from tasks import goals

DIA = 86400
T0 = 1_700_000_000.0  # relógio injetável: simulação multi-dia determinística


@pytest.fixture(autouse=True)
def _banco_isolado(tmp_path, monkeypatch):
    monkeypatch.setenv("MYRA_GOALS_DB", str(tmp_path / "goals.sqlite3"))


def _criar(**kwargs):
    kwargs.setdefault("agora", T0)
    return goals.criar_objetivo("Loja local de celulares", **kwargs)


# ---------------------------------------------------------------
# Criação / leitura / validação
# ---------------------------------------------------------------

def test_criar_objetivo_completo_e_obter():
    objetivo = _criar(
        descricao="Catálogo, estoque e preços, sem publicar na internet",
        criterios_sucesso=["catálogo pronto", "estoque conferido"],
        prazo=T0 + 7 * DIA, task_ids=["task-1", "task-2", "task-1"])
    assert objetivo["estado"] == "ativo"
    assert objetivo["progresso_atual"] == 0
    assert objetivo["bloqueado"] is False
    assert objetivo["criterios_sucesso"] == ["catálogo pronto",
                                             "estoque conferido"]
    assert objetivo["task_ids"] == ["task-1", "task-2"]  # dedupe
    assert objetivo["checkpoints"] == []
    relido = goals.obter_objetivo(objetivo["id"])
    assert relido["titulo"] == "Loja local de celulares"
    assert relido["prazo"] == T0 + 7 * DIA


def test_criar_criterio_unico_como_texto_e_sem_prazo():
    objetivo = _criar(criterios_sucesso="funcionar offline")
    assert objetivo["criterios_sucesso"] == ["funcionar offline"]
    assert objetivo["prazo"] is None
    assert objetivo["descricao"] == ""


def test_criar_prazo_data_iso_e_datetime_iso():
    por_data = _criar(prazo="2027-01-31")
    por_datetime = _criar(prazo="2027-01-31T12:00:00+00:00")
    assert por_datetime["prazo"] > 0
    # data solta = fim desse dia local, depois do meio-dia UTC desse dia
    # em qualquer fuso razoável do usuário (diferença < 1 dia).
    assert abs(por_data["prazo"] - por_datetime["prazo"]) < DIA


@pytest.mark.parametrize("kwargs", [
    {"titulo": ""}, {"titulo": "   "}, {"titulo": None}, {"titulo": 42},
    {"titulo": "x" * 201},
    {"titulo": "ok", "criterios_sucesso": ["válido", ""]},
    {"titulo": "ok", "criterios_sucesso": [123]},
    {"titulo": "ok", "prazo": "amanhã"},
    {"titulo": "ok", "prazo": -5},
    {"titulo": "ok", "prazo": math.inf},
    {"titulo": "ok", "task_ids": [""]},
    {"titulo": "ok", "task_ids": 7},
])
def test_criar_entrada_invalida_falha_sem_gravar(kwargs):
    with pytest.raises(ValueError):
        goals.criar_objetivo(agora=T0, **kwargs)
    assert goals.listar_objetivos() == []


def test_listar_filtra_por_estado_e_valida():
    a = _criar()
    b = goals.criar_objetivo("Outro objetivo", agora=T0 + DIA)
    goals.pausar_objetivo(b["id"], agora=T0 + DIA)
    assert [o["id"] for o in goals.listar_objetivos()] == [b["id"], a["id"]]
    assert [o["id"] for o in goals.listar_objetivos(estado="ativo")] == [a["id"]]
    assert [o["id"] for o in goals.listar_objetivos(estado="pausado")] == [b["id"]]
    assert goals.listar_objetivos(estado="concluido") == []
    with pytest.raises(ValueError):
        goals.listar_objetivos(estado="voando")


def test_obter_inexistente_e_id_invalido():
    assert goals.obter_objetivo(999) is None
    for invalido in (0, -1, "abc", None, True, 1.5):
        with pytest.raises(ValueError):
            goals.obter_objetivo(invalido)
    with pytest.raises(goals.ObjetivoNaoEncontrado):
        goals.registrar_checkpoint(999, 10, "evidência")


# ---------------------------------------------------------------
# Checkpoints
# ---------------------------------------------------------------

def test_checkpoint_regista_progresso_evidencia_e_proximo_passo():
    objetivo = _criar()
    cp = goals.registrar_checkpoint(
        objetivo["id"], 40, "catálogo com 30 produtos fotografados",
        proximo_passo="conferir estoque", agora=T0 + 2 * DIA)
    assert cp["progresso"] == 40
    assert cp["criado_em"] == T0 + 2 * DIA
    relido = goals.obter_objetivo(objetivo["id"])
    assert relido["progresso_atual"] == 40
    assert relido["proximo_passo"] == "conferir estoque"
    assert relido["ultima_evidencia"] == "catálogo com 30 produtos fotografados"
    assert relido["total_checkpoints"] == 1
    # Regressão honesta é registada, não escondida.
    goals.registrar_checkpoint(objetivo["id"], 35, "10 fotos refeitas",
                               agora=T0 + 3 * DIA)
    assert goals.obter_objetivo(objetivo["id"])["progresso_atual"] == 35


@pytest.mark.parametrize("progresso,evidencia", [
    (-1, "evidência"), (101, "evidência"), (math.nan, "evidência"),
    (True, "evidência"), ("50", "evidência"),
    (50, ""), (50, "   "), (50, None),
])
def test_checkpoint_invalido_falha(progresso, evidencia):
    objetivo = _criar()
    with pytest.raises(ValueError):
        goals.registrar_checkpoint(objetivo["id"], progresso, evidencia)
    assert goals.obter_objetivo(objetivo["id"])["total_checkpoints"] == 0


def test_checkpoint_em_objetivo_final_falha():
    objetivo = _criar()
    goals.cancelar_objetivo(objetivo["id"], "mudou o plano", agora=T0 + DIA)
    with pytest.raises(ValueError):
        goals.registrar_checkpoint(objetivo["id"], 10, "tarde demais")


# ---------------------------------------------------------------
# Retomada após reabrir o banco (multi-dia)
# ---------------------------------------------------------------

def test_retomada_apos_reabrir_banco_varios_dias_depois():
    objetivo = _criar(criterios_sucesso=["loja pronta"], prazo=T0 + 10 * DIA)
    goals.registrar_checkpoint(objetivo["id"], 25, "dia 1: estrutura criada",
                               proximo_passo="catálogo", agora=T0 + DIA)
    goals.bloquear_objetivo(objetivo["id"], "à espera das fotos",
                            agora=T0 + 2 * DIA)

    # Simula fechar e reabrir a Myra dias depois: módulo recarregado,
    # sem estado em memória — tudo vem do SQLite.
    recarregado = importlib.reload(goals)
    retomado = recarregado.obter_objetivo(objetivo["id"])
    assert retomado["estado"] == "ativo"
    assert retomado["progresso_atual"] == 25
    assert retomado["proximo_passo"] == "catálogo"
    assert retomado["bloqueado"] is True
    assert retomado["bloqueio_motivo"] == "à espera das fotos"
    assert len(retomado["checkpoints"]) == 1

    recarregado.desbloquear_objetivo(objetivo["id"], agora=T0 + 5 * DIA)
    recarregado.registrar_checkpoint(objetivo["id"], 60, "fotos recebidas",
                                     proximo_passo="preços",
                                     agora=T0 + 5 * DIA)
    relatorio = recarregado.relatorio_progresso(
        objetivo["id"], agora=T0 + 6 * DIA)
    assert relatorio["tempo_decorrido_segundos"] == 6 * DIA
    assert relatorio["progresso_atual"] == 60
    assert relatorio["total_checkpoints"] == 2


# ---------------------------------------------------------------
# Estados, bloqueio e conclusão com evidência
# ---------------------------------------------------------------

def test_pausar_retomar_e_transicoes_invalidas():
    objetivo = _criar()
    with pytest.raises(ValueError):
        goals.retomar_objetivo(objetivo["id"])  # já está ativo
    assert goals.pausar_objetivo(objetivo["id"])["estado"] == "pausado"
    with pytest.raises(ValueError):
        goals.pausar_objetivo(objetivo["id"])
    assert goals.retomar_objetivo(objetivo["id"])["estado"] == "ativo"


def test_cancelar_com_motivo_e_nao_cancelar_concluido():
    objetivo = _criar()
    cancelado = goals.cancelar_objetivo(objetivo["id"], "prioridade mudou",
                                        agora=T0 + DIA)
    assert cancelado["estado"] == "cancelado"
    assert cancelado["motivo_encerramento"] == "prioridade mudou"
    assert cancelado["cancelado_em"] == T0 + DIA
    with pytest.raises(ValueError):
        goals.cancelar_objetivo(objetivo["id"])
    with pytest.raises(ValueError):
        goals.concluir_objetivo(objetivo["id"], "evidência")


def test_bloquear_exige_motivo_e_desbloquear_regista_historico():
    objetivo = _criar()
    with pytest.raises(ValueError):
        goals.bloquear_objetivo(objetivo["id"], "")
    with pytest.raises(ValueError):
        goals.desbloquear_objetivo(objetivo["id"])  # não está bloqueado
    bloqueado = goals.bloquear_objetivo(objetivo["id"], "sem internet",
                                        agora=T0 + DIA)
    assert bloqueado["bloqueado"] is True
    with pytest.raises(ValueError):
        goals.bloquear_objetivo(objetivo["id"], "outro motivo")
    desbloqueado = goals.desbloquear_objetivo(objetivo["id"],
                                              agora=T0 + 3 * DIA)
    assert desbloqueado["bloqueado"] is False
    assert desbloqueado["bloqueio_motivo"] is None
    (historico,) = desbloqueado["bloqueios"]
    assert historico["motivo"] == "sem internet"
    assert historico["bloqueado_em"] == T0 + DIA
    assert historico["desbloqueado_em"] == T0 + 3 * DIA


def test_concluir_sem_evidencia_falha_e_nada_muda():
    objetivo = _criar()
    with pytest.raises(ValueError, match="evidência"):
        goals.concluir_objetivo(objetivo["id"])
    goals.registrar_checkpoint(objetivo["id"], 90, "quase lá",
                               agora=T0 + DIA)
    with pytest.raises(ValueError, match="evidência"):
        goals.concluir_objetivo(objetivo["id"])  # 90% não é checkpoint final
    with pytest.raises(ValueError, match="evidência"):
        goals.concluir_objetivo(objetivo["id"], "   ")
    relido = goals.obter_objetivo(objetivo["id"])
    assert relido["estado"] == "ativo"
    assert relido["progresso_atual"] == 90


def test_concluir_com_checkpoint_final_100_sem_texto():
    objetivo = _criar()
    goals.registrar_checkpoint(objetivo["id"], 100,
                               "loja aberta e testada com venda simulada",
                               agora=T0 + 4 * DIA)
    concluido = goals.concluir_objetivo(objetivo["id"], agora=T0 + 4 * DIA)
    assert concluido["estado"] == "concluido"
    assert concluido["concluido_em"] == T0 + 4 * DIA
    assert concluido["evidencia_conclusao"] == \
        "loja aberta e testada com venda simulada"
    with pytest.raises(ValueError):
        goals.concluir_objetivo(objetivo["id"], "outra vez")


def test_concluir_com_evidencia_textual_cria_checkpoint_final():
    objetivo = _criar()
    goals.registrar_checkpoint(objetivo["id"], 70, "catálogo pronto",
                               agora=T0 + DIA)
    goals.bloquear_objetivo(objetivo["id"], "à espera de aprovação",
                            agora=T0 + 2 * DIA)
    concluido = goals.concluir_objetivo(
        objetivo["id"], "aprovado e publicado localmente", agora=T0 + 3 * DIA)
    assert concluido["estado"] == "concluido"
    assert concluido["progresso_atual"] == 100
    assert concluido["bloqueado"] is False  # bloqueio aberto foi fechado
    final = concluido["checkpoints"][-1]
    assert final["progresso"] == 100
    assert final["evidencia"] == "aprovado e publicado localmente"
    assert concluido["bloqueios"][0]["desbloqueado_em"] == T0 + 3 * DIA


# ---------------------------------------------------------------
# Vínculo com task_ids
# ---------------------------------------------------------------

def test_vincular_e_desvincular_task_idempotente():
    objetivo = _criar(task_ids=["task-1"])
    vinculado = goals.vincular_task(objetivo["id"], "task-2", agora=T0 + DIA)
    assert vinculado["task_ids"] == ["task-1", "task-2"]
    de_novo = goals.vincular_task(objetivo["id"], "task-2", agora=T0 + DIA)
    assert de_novo["task_ids"] == ["task-1", "task-2"]
    removido = goals.desvincular_task(objetivo["id"], "task-1")
    assert removido["task_ids"] == ["task-2"]
    removido = goals.desvincular_task(objetivo["id"], "task-inexistente")
    assert removido["task_ids"] == ["task-2"]
    with pytest.raises(ValueError):
        goals.vincular_task(objetivo["id"], "  ")
    with pytest.raises(goals.ObjetivoNaoEncontrado):
        goals.vincular_task(999, "task-1")


# ---------------------------------------------------------------
# Relatório de progresso pt-BR/en
# ---------------------------------------------------------------

def _objetivo_para_relatorio():
    objetivo = _criar(prazo=T0 + 10 * DIA, task_ids=["task-9"])
    goals.registrar_checkpoint(objetivo["id"], 40, "catálogo parcial",
                               proximo_passo="estoque", agora=T0 + 2 * DIA)
    goals.bloquear_objetivo(objetivo["id"], "fornecedor atrasado",
                            agora=T0 + 3 * DIA)
    goals.desbloquear_objetivo(objetivo["id"], agora=T0 + 4 * DIA)
    goals.bloquear_objetivo(objetivo["id"], "sem fotos dos tablets",
                            agora=T0 + 5 * DIA)
    return objetivo


def test_relatorio_pt_deterministico():
    objetivo = _objetivo_para_relatorio()
    relatorio = goals.relatorio_progresso(objetivo["id"], agora=T0 + 6 * DIA)
    assert relatorio["tempo_decorrido_segundos"] == 6 * DIA
    assert relatorio["tempo_restante_segundos"] == 4 * DIA
    assert relatorio["vencido"] is False
    assert relatorio["bloqueado"] is True
    assert len(relatorio["bloqueios"]) == 2
    resumo = relatorio["resumo"]
    assert "Objetivo: Loja local de celulares" in resumo
    assert "Estado: ativo" in resumo
    assert "Progresso: 40% (1 checkpoint(s))" in resumo
    assert "Tempo decorrido: 6d 0h" in resumo
    assert "Prazo: restam 4d 0h" in resumo
    assert "Bloqueado: sem fotos dos tablets" in resumo
    assert "2 bloqueio(s) registado(s)" in resumo
    assert "Próximo passo: estoque" in resumo
    assert "Última evidência: catálogo parcial" in resumo
    assert "Tasks vinculadas: task-9" in resumo
    # Determinístico: mesmo relógio, mesmo texto.
    assert goals.relatorio_progresso(
        objetivo["id"], agora=T0 + 6 * DIA)["resumo"] == resumo


def test_relatorio_en_e_prazo_vencido():
    objetivo = _objetivo_para_relatorio()
    relatorio = goals.relatorio_progresso(objetivo["id"], lang="en",
                                          agora=T0 + 12 * DIA)
    assert relatorio["vencido"] is True
    assert relatorio["tempo_restante_segundos"] == -2 * DIA
    resumo = relatorio["resumo"]
    assert "Goal: Loja local de celulares" in resumo
    assert "Status: active" in resumo
    assert "Progress: 40% (1 checkpoint(s))" in resumo
    assert "Elapsed: 12d 0h" in resumo
    assert "Deadline: overdue by 2d 0h" in resumo
    assert "Blocked: sem fotos dos tablets" in resumo
    assert "Next step: estoque" in resumo


def test_relatorio_sem_prazo_sem_checkpoint_e_inexistente():
    objetivo = _criar()
    relatorio = goals.relatorio_progresso(objetivo["id"], agora=T0 + 3600)
    assert relatorio["prazo"] is None
    assert relatorio["tempo_restante_segundos"] is None
    assert "Prazo: sem prazo" in relatorio["resumo"]
    assert "Tempo decorrido: 1h 0m" in relatorio["resumo"]
    assert "Última evidência: nenhum" in relatorio["resumo"]
    # lang desconhecida cai para pt-BR (padrão do normalize_lang do repo)
    assert goals.relatorio_progresso(
        objetivo["id"], lang="fr", agora=T0)["lang"] == "pt-BR"
    with pytest.raises(goals.ObjetivoNaoEncontrado):
        goals.relatorio_progresso(999)


# ---------------------------------------------------------------
# Isolamento por env e caminho padrão
# ---------------------------------------------------------------

def test_isolamento_por_env(tmp_path, monkeypatch):
    primeiro = _criar()
    monkeypatch.setenv("MYRA_GOALS_DB", str(tmp_path / "outro.sqlite3"))
    assert goals.listar_objetivos() == []
    assert goals.obter_objetivo(primeiro["id"]) is None
    goals.criar_objetivo("Objetivo do outro banco", agora=T0)
    monkeypatch.setenv("MYRA_GOALS_DB", str(tmp_path / "goals.sqlite3"))
    assert [o["id"] for o in goals.listar_objetivos()] == [primeiro["id"]]


def test_caminho_padrao_segue_structured_memory(tmp_path, monkeypatch):
    monkeypatch.delenv("MYRA_GOALS_DB", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert goals.db_path() == str(tmp_path / "Myra" / "goals.sqlite3")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Path.home() no Windows
    assert goals.db_path() == str(
        tmp_path / ".local" / "share" / "myra" / "goals.sqlite3")
