# -*- coding: utf-8 -*-
"""Consolidação automática de memória com consentimento (tasks/learning.py)."""
import pytest

from tasks import learning, structured_memory


@pytest.fixture(autouse=True)
def _dbs_isoladas(tmp_path, monkeypatch):
    monkeypatch.setenv("MYRA_LEARNING_DB", str(tmp_path / "learning.sqlite3"))
    monkeypatch.setenv("MYRA_STRUCTURED_MEMORY_DB", str(tmp_path / "mem.sqlite3"))


@pytest.fixture
def com_consentimento():
    learning.definir_consentimento(True)


def _memorias():
    return structured_memory.search("", limit=100)


def test_duplicata_exata_funde_preservando_fontes_e_confianca(com_consentimento):
    a = structured_memory.remember("preferencia", "Idioma",
                                   "Português do Brasil", "conversa")
    b = structured_memory.remember("preferencia", "idioma",
                                   "português do brasil", "importacao")
    # Metadado de confiança só na duplicata mais nova.
    conn = learning._connect()
    conn.execute(
        "INSERT INTO preference_meta(memory_id,titulo_norm,fonte,confianca,"
        "created_at,updated_at) VALUES(?,?,?,?,?,?)",
        (b["id"], "idioma", "importacao", 0.7, b["created_at"], b["updated_at"]))
    conn.commit()
    conn.close()

    relatorio = learning.consolidar_memoria()

    assert relatorio["status"] == "aplicada"
    assert relatorio["executado"] is True
    assert relatorio["grupos_consolidados"] == 1
    assert relatorio["memorias_removidas"] == 1
    restantes = _memorias()
    assert [m["id"] for m in restantes] == [a["id"]]  # canónica: a mais antiga
    assert restantes[0]["source"] == "conversa; importacao"
    grupo = relatorio["grupos"][0]
    assert grupo["motivo"] == "duplicata_exata"
    assert grupo["removidas_ids"] == [b["id"]]
    assert grupo["fontes_preservadas"] == ["conversa", "importacao"]
    assert grupo["confianca_resultante"] == 0.7
    assert [m["id"] for m in grupo["membros"]] == [a["id"], b["id"]]
    # Relatório auditável relido da base.
    gravado = learning.relatorio_consolidacao(relatorio["consolidacao_id"])
    assert gravado["estado"] == "aplicada"
    assert gravado["grupos"][0]["canonica_id"] == a["id"]


def test_quase_duplicata_e_preferencia_repetida(com_consentimento):
    structured_memory.remember(
        "nota", "Estilo de resposta",
        "Responder em português do Brasil, de forma direta", "conversa")
    structured_memory.remember(
        "nota", "Estilo de resposta",
        "Responder em português brasileiro, de forma direta", "conversa")
    structured_memory.remember("preferencia", "Tema", "escuro", "manual")
    structured_memory.remember("preferencia", "Tema preferido", "escuro",
                               "conversa")

    relatorio = learning.consolidar_memoria()

    assert relatorio["grupos_consolidados"] == 2
    assert relatorio["memorias_removidas"] == 2
    assert len(_memorias()) == 2
    assert {g["motivo"] for g in relatorio["grupos"]} == {
        "quase_duplicata", "preferencia_repetida"}


def test_conflito_nunca_funde_e_vira_pendente(com_consentimento):
    a = structured_memory.remember("preferencia", "Idioma",
                                   "Português do Brasil", "conversa")
    b = structured_memory.remember("preferencia", "Idioma", "Inglês",
                                   "conversa")

    relatorio = learning.consolidar_memoria()

    assert relatorio["memorias_removidas"] == 0
    assert relatorio["conflitos_novos"] == 1
    # Ambas continuam vivas, sem resolução silenciosa.
    assert {m["id"] for m in _memorias()} == {a["id"], b["id"]}
    pendentes = learning.listar_conflitos_consolidacao()
    assert len(pendentes) == 1
    assert pendentes[0]["memoria_a"]["conteudo"] == "Português do Brasil"
    assert pendentes[0]["memoria_b"]["conteudo"] == "Inglês"
    assert pendentes[0]["status"] == "pendente"

    # Decisão humana explícita resolve — e também é desfazível.
    resolucao = learning.resolver_conflito_consolidacao(
        pendentes[0]["conflito_id"], "manter_a")
    assert [m["id"] for m in _memorias()] == [a["id"]]
    assert learning.listar_conflitos_consolidacao() == []
    learning.desfazer_consolidacao(resolucao["consolidacao_id"])
    assert {m["id"] for m in _memorias()} == {a["id"], b["id"]}
    assert len(learning.listar_conflitos_consolidacao()) == 1


def test_sem_consentimento_e_no_op_honesto():
    structured_memory.remember("preferencia", "Idioma", "Português", "manual")
    structured_memory.remember("preferencia", "Idioma", "Português", "manual")
    structured_memory.remember("preferencia", "Tema", "escuro", "manual")
    structured_memory.remember("preferencia", "Tema", "claro", "manual")

    for kwargs in ({}, {"dry_run": True}):
        relatorio = learning.consolidar_memoria(**kwargs)
        assert relatorio["status"] == "sem_consentimento"
        assert relatorio["executado"] is False
        assert relatorio["consolidacao_id"] is None
        assert "nada foi analisado" in relatorio["mensagem"]
    assert len(_memorias()) == 4
    assert learning.listar_conflitos_consolidacao() == []
    assert learning.listar_consolidacoes() == []


def test_desfazer_restaura_ids_fontes_e_pendentes(com_consentimento):
    a = structured_memory.remember("preferencia", "Idioma", "Português",
                                   "conversa")
    b = structured_memory.remember("preferencia", "Idioma", "Português",
                                   "importacao")
    structured_memory.remember("preferencia", "Tema", "escuro", "manual")
    structured_memory.remember("preferencia", "Tema", "claro", "manual")
    antes = sorted((m["id"], m["title"], m["content"], m["source"])
                   for m in _memorias())

    relatorio = learning.consolidar_memoria()
    assert relatorio["memorias_removidas"] == 1
    assert relatorio["conflitos_novos"] == 1
    assert len(_memorias()) == 3

    # Desfazer funciona mesmo depois de desligar o consentimento.
    learning.definir_consentimento(False)
    desfeito = learning.desfazer_consolidacao(relatorio["consolidacao_id"])
    assert desfeito["status"] == "desfeita"
    depois = sorted((m["id"], m["title"], m["content"], m["source"])
                    for m in _memorias())
    assert depois == antes
    assert structured_memory.get(b["id"])["source"] == "importacao"
    assert structured_memory.get(a["id"])["source"] == "conversa"
    # O pendente criado por essa execução foi retirado.
    assert learning.listar_conflitos_consolidacao() == []
    # Desfazer outra vez é idempotente, não erro nem nova alteração.
    outra = learning.desfazer_consolidacao(relatorio["consolidacao_id"])
    assert outra["status"] == "ja_desfeita"
    assert outra["executado"] is False


def test_idempotencia_sem_duplicar_pendentes(com_consentimento):
    structured_memory.remember("preferencia", "Idioma", "Português", "manual")
    structured_memory.remember("preferencia", "Idioma", "Português", "manual")
    structured_memory.remember("preferencia", "Tema", "escuro", "manual")
    structured_memory.remember("preferencia", "Tema", "claro", "manual")

    primeira = learning.consolidar_memoria()
    assert primeira["status"] == "aplicada"
    estado = sorted(m["id"] for m in _memorias())

    segunda = learning.consolidar_memoria()
    assert segunda["status"] == "sem_alteracoes"
    assert segunda["executado"] is False
    assert segunda["consolidacao_id"] is None
    assert segunda["conflitos_novos"] == 0
    assert segunda["conflitos_existentes"] == 1
    assert sorted(m["id"] for m in _memorias()) == estado
    assert len(learning.listar_conflitos_consolidacao()) == 1
    assert len(learning.listar_consolidacoes()) == 1


def test_dry_run_com_consentimento_nao_grava(com_consentimento):
    structured_memory.remember("nota", "Projeto", "lançar em maio", "manual")
    structured_memory.remember("nota", "Projeto", "lançar em maio", "manual")

    relatorio = learning.consolidar_memoria(dry_run=True)

    assert relatorio["status"] == "simulacao"
    assert relatorio["grupos_consolidados"] == 1
    assert len(_memorias()) == 2
    assert learning.listar_consolidacoes() == []


def test_limiar_invalido_e_consolidacao_inexistente(com_consentimento):
    for limiar in (0.2, 1.5, "alto", True):
        with pytest.raises(ValueError):
            learning.consolidar_memoria(limiar_similaridade=limiar)
    with pytest.raises(learning.NaoEncontradoError):
        learning.desfazer_consolidacao(999)
    with pytest.raises(ValueError):
        learning.resolver_conflito_consolidacao(1, "apagar_tudo")
