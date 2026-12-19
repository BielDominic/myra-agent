# -*- coding: utf-8 -*-
"""Aprendizagem com consentimento + skills (tasks/learning.py)."""
import pytest

from tasks import learning, structured_memory


@pytest.fixture(autouse=True)
def _dbs_isoladas(tmp_path, monkeypatch):
    monkeypatch.setenv("MYRA_LEARNING_DB", str(tmp_path / "learning.sqlite3"))
    monkeypatch.setenv("MYRA_STRUCTURED_MEMORY_DB", str(tmp_path / "mem.sqlite3"))


@pytest.fixture
def com_consentimento():
    learning.definir_consentimento(True)


# ---------------------------------------------------------------- consentimento

def test_consentimento_desligado_por_omissao():
    estado = learning.estado_consentimento()
    assert estado == {"consentimento": False, "definido": False,
                      "atualizado_em": None}
    assert learning.consentimento() is False


def test_aprender_sem_consentimento_recusa_e_nao_grava_nada():
    with pytest.raises(learning.ConsentimentoNecessarioError) as exc:
        learning.aprender("Idioma", "Português do Brasil")
    mensagem = str(exc.value)
    assert "Aprendizagem desligada" in mensagem
    assert "Learning is off" in mensagem
    # Nada gravado em lado nenhum.
    assert structured_memory.search("Português") == []
    assert learning.listar_preferencias() == []
    assert learning.listar_pendentes() == []


def test_consentimento_persiste_e_desligar_volta_a_recusar():
    learning.definir_consentimento(True)
    assert learning.consentimento() is True
    assert learning.estado_consentimento()["definido"] is True
    assert learning.estado_consentimento()["atualizado_em"]
    learning.aprender("Idioma", "Português do Brasil")

    learning.definir_consentimento(False)
    assert learning.consentimento() is False
    with pytest.raises(learning.ConsentimentoNecessarioError):
        learning.aprender("Tema", "escuro")
    # Desligar não apaga o que já foi aprendido.
    assert [p["titulo"] for p in learning.listar_preferencias()] == ["Idioma"]


def test_definir_consentimento_exige_bool():
    with pytest.raises(ValueError):
        learning.definir_consentimento("sim")


# ---------------------------------------------------------------- aprender

def test_aprender_grava_na_memoria_estruturada_com_fonte_e_confianca(com_consentimento):
    resultado = learning.aprender("Idioma", "Português do Brasil",
                                  fonte="conversa", confianca=0.9)
    assert resultado["status"] == "confirmada"
    assert resultado["resultado"] == "aprendida"
    assert resultado["fonte"] == "conversa"
    assert resultado["confianca"] == 0.9
    assert resultado["aprendida"] is True
    assert resultado["criado_em"]
    # Visível para a pesquisa/contexto existentes.
    assert len(structured_memory.search("portugues brasil")) == 1
    assert structured_memory.context_for("responder em português")


def test_aprender_valida_titulo_conteudo_e_confianca(com_consentimento):
    with pytest.raises(ValueError):
        learning.aprender("", "x")
    with pytest.raises(ValueError):
        learning.aprender("Idioma", "  ")
    for confianca in (-0.1, 1.5, float("nan"), float("inf"), "alta", True):
        with pytest.raises(ValueError):
            learning.aprender("Idioma", "pt", confianca=confianca)
    # Fronteiras válidas.
    assert learning.aprender("A", "1", confianca=0)["confianca"] == 0
    assert learning.aprender("B", "2", confianca=1)["confianca"] == 1


def test_aprender_mesmo_titulo_e_conteudo_e_idempotente(com_consentimento):
    primeira = learning.aprender("Idioma", "Português", confianca=0.5)
    segunda = learning.aprender("idioma", "português", fonte="correção",
                                confianca=0.95)
    assert segunda["id"] == primeira["id"]
    assert segunda["resultado"] == "ja_existia"
    assert segunda["confianca"] == 0.95
    assert segunda["fonte"] == "correção"
    assert len(learning.listar_preferencias()) == 1


def test_conflito_nao_sobrescreve_e_fica_pendente(com_consentimento):
    original = learning.aprender("Idioma", "Português do Brasil")
    resultado = learning.aprender("Idioma", "Inglês", fonte="conversa",
                                  confianca=0.8)
    assert resultado["status"] == "pendente_confirmacao"
    assert resultado["conflito_com"]["id"] == original["id"]
    assert resultado["conflito_com"]["conteudo"] == "Português do Brasil"
    assert resultado["proposta"]["conteudo"] == "Inglês"
    # A preferência vigente continua a antiga, sem duplicados.
    prefs = learning.listar_preferencias()
    assert [(p["titulo"], p["conteudo"]) for p in prefs] == [
        ("Idioma", "Português do Brasil")]
    assert [p["pendente_id"] for p in learning.listar_pendentes()] == [
        resultado["pendente_id"]]


def test_conflito_com_preferencia_manual_preexistente(com_consentimento):
    # Gravada fora da aprendizagem (ex.: rota manual da memória).
    structured_memory.remember("preferencia", "Tema", "claro", "manual")
    resultado = learning.aprender("tema", "escuro")
    assert resultado["status"] == "pendente_confirmacao"
    assert learning.listar_preferencias()[0]["conteudo"] == "claro"


def test_confirmar_pendente_substitui_a_antiga(com_consentimento):
    original = learning.aprender("Idioma", "Português do Brasil")
    pendente = learning.aprender("Idioma", "Inglês", confianca=0.8)
    confirmada = learning.confirmar_pendente(pendente["pendente_id"])
    assert confirmada["conteudo"] == "Inglês"
    assert confirmada["confianca"] == 0.8
    assert confirmada["substituiu_id"] == original["id"]
    prefs = learning.listar_preferencias()
    assert [(p["titulo"], p["conteudo"]) for p in prefs] == [("Idioma", "Inglês")]
    assert structured_memory.get(original["id"]) is None
    assert learning.listar_pendentes() == []
    # Resolver duas vezes é erro, não no-op silencioso.
    with pytest.raises(ValueError):
        learning.confirmar_pendente(pendente["pendente_id"])
    with pytest.raises(ValueError):
        learning.rejeitar_pendente(pendente["pendente_id"])


def test_rejeitar_pendente_mantem_a_antiga(com_consentimento):
    learning.aprender("Idioma", "Português do Brasil")
    pendente = learning.aprender("Idioma", "Inglês")
    rejeitada = learning.rejeitar_pendente(pendente["pendente_id"])
    assert rejeitada["status"] == "rejeitada"
    assert learning.listar_preferencias()[0]["conteudo"] == "Português do Brasil"
    assert learning.listar_pendentes() == []


def test_nova_proposta_substitui_pendente_anterior_do_mesmo_titulo(com_consentimento):
    learning.aprender("Idioma", "Português")
    primeira = learning.aprender("Idioma", "Inglês")
    segunda = learning.aprender("Idioma", "Espanhol")
    pendentes = learning.listar_pendentes()
    assert [p["pendente_id"] for p in pendentes] == [segunda["pendente_id"]]
    with pytest.raises(ValueError):  # a substituída já não se confirma
        learning.confirmar_pendente(primeira["pendente_id"])
    assert learning.confirmar_pendente(segunda["pendente_id"])["conteudo"] == "Espanhol"


def test_confirmar_e_acao_explicita_mesmo_com_consentimento_desligado(com_consentimento):
    learning.aprender("Idioma", "Português")
    pendente = learning.aprender("Idioma", "Inglês")
    learning.definir_consentimento(False)
    assert learning.confirmar_pendente(pendente["pendente_id"])["conteudo"] == "Inglês"


def test_pendente_inexistente():
    with pytest.raises(learning.NaoEncontradoError):
        learning.confirmar_pendente(999)
    with pytest.raises(learning.NaoEncontradoError):
        learning.rejeitar_pendente(999)


# ---------------------------------------------------------------- esquecer / explicar

def test_esquecer_apaga_mesmo_da_pesquisa(com_consentimento):
    aprendida = learning.aprender("Idioma", "Português do Brasil")
    resultado = learning.esquecer(aprendida["id"])
    assert resultado == {"id": aprendida["id"], "titulo": "Idioma",
                         "apagada": True}
    assert structured_memory.get(aprendida["id"]) is None
    assert structured_memory.search("Português") == []
    assert learning.listar_preferencias() == []
    with pytest.raises(learning.NaoEncontradoError):
        learning.esquecer(aprendida["id"])


def test_esquecer_memoria_manual_e_id_invalido():
    manual = structured_memory.remember("nota", "Reunião", "amanhã", "manual")
    assert learning.esquecer(manual["id"])["apagada"] is True
    with pytest.raises(learning.NaoEncontradoError):
        learning.esquecer("não-é-id")


def test_explicar_aprendida_traz_fonte_data_e_confianca(com_consentimento):
    aprendida = learning.aprender("Idioma", "Português do Brasil",
                                  fonte="conversa de boas-vindas", confianca=0.9)
    explicacao = learning.explicar(aprendida["id"])
    assert explicacao["fonte"] == "conversa de boas-vindas"
    assert explicacao["confianca"] == 0.9
    assert explicacao["criado_em"]
    assert "conversa de boas-vindas" in explicacao["explicacao"]
    assert "90%" in explicacao["explicacao"]
    en = learning.explicar(aprendida["id"], idioma="en")
    assert "90% confidence" in en["explicacao"]


def test_explicar_manual_nao_inventa_confianca():
    manual = structured_memory.remember("preferencia", "Tema", "escuro", "manual")
    explicacao = learning.explicar(manual["id"])
    assert explicacao["confianca"] is None
    assert explicacao["aprendida"] is False
    assert "manualmente" in explicacao["explicacao"]
    with pytest.raises(learning.NaoEncontradoError):
        learning.explicar(999)


def test_listar_preferencias_inclui_manuais(com_consentimento):
    structured_memory.remember("preferencia", "Tema", "escuro", "manual")
    learning.aprender("Idioma", "Português")
    prefs = {p["titulo"]: p for p in learning.listar_preferencias()}
    assert prefs["Tema"]["aprendida"] is False
    assert prefs["Tema"]["confianca"] is None
    assert prefs["Idioma"]["aprendida"] is True


# ---------------------------------------------------------------- skills

PERMITIDAS = ["pesquisar_web", "ler_ficheiro", "escrever_ficheiro"]


def _criar_skill_valida():
    return learning.criar_skill(
        "Resumo diário", "Resume as novidades do dia",
        ["Pesquisar novidades", "Ler as fontes", "Escrever o resumo"],
        ["pesquisar_web", "ler_ficheiro"],
        ferramentas_permitidas=PERMITIDAS)


def test_criar_e_listar_skill():
    skill = _criar_skill_valida()
    assert skill["nome"] == "Resumo diário"
    assert skill["passos"] == ["Pesquisar novidades", "Ler as fontes",
                               "Escrever o resumo"]
    assert skill["ferramentas"] == ["pesquisar_web", "ler_ficheiro"]
    assert skill["ferramentas_permitidas"] == PERMITIDAS
    assert [s["nome"] for s in learning.listar_skills()] == ["Resumo diário"]
    # Obter por id e por nome (sem caixa/acentos).
    assert learning.obter_skill(skill["id"])["nome"] == "Resumo diário"
    assert learning.obter_skill("resumo diario")["id"] == skill["id"]


def test_skill_nome_unico_sem_caixa_nem_acentos():
    _criar_skill_valida()
    with pytest.raises(learning.SkillDuplicadaError):
        learning.criar_skill("RESUMO DIARIO", "outra", ["passo"], [])
    assert len(learning.listar_skills()) == 1


def test_skill_validacao_de_campos():
    with pytest.raises(ValueError):
        learning.criar_skill("", "desc", ["passo"], [])
    with pytest.raises(ValueError):
        learning.criar_skill("Nome", " ", ["passo"], [])
    with pytest.raises(ValueError):  # passos vazios
        learning.criar_skill("Nome", "desc", [], [])
    with pytest.raises(ValueError):  # passo em branco
        learning.criar_skill("Nome", "desc", ["ok", "  "], [])
    with pytest.raises(ValueError):  # passos não é lista
        learning.criar_skill("Nome", "desc", "um passo só", [])
    assert learning.listar_skills() == []


def test_skill_ferramenta_desconhecida_recusada_com_lista_permitida():
    with pytest.raises(ValueError) as exc:
        learning.criar_skill("Perigosa", "desc", ["passo"],
                             ["pesquisar_web", "apagar_disco"],
                             ferramentas_permitidas=PERMITIDAS)
    assert "apagar_disco" in str(exc.value)
    assert learning.listar_skills() == []


def test_skill_ferramentas_canonizadas_e_sem_duplicados():
    skill = learning.criar_skill(
        "Canónica", "desc", ["passo"],
        ["Pesquisar_Web", "pesquisar_web"],
        ferramentas_permitidas=PERMITIDAS)
    assert skill["ferramentas"] == ["pesquisar_web"]


def test_skill_sem_ferramentas_e_sem_lista_permitida():
    skill = learning.criar_skill("Só texto", "desc", ["Pensar", "Responder"], [])
    assert skill["ferramentas"] == []
    assert skill["ferramentas_permitidas"] is None
    assert learning.validar_skill("Só texto")["valida"] is True


def test_validar_skill_contra_lista_nova_deteta_ferramenta_removida():
    _criar_skill_valida()
    assert learning.validar_skill("Resumo diário")["valida"] is True
    # A ferramenta deixou de existir na lista atual.
    resultado = learning.validar_skill(
        "Resumo diário", ferramentas_permitidas=["pesquisar_web"])
    assert resultado["valida"] is False
    assert any("ler_ficheiro" in e for e in resultado["erros"])


def test_validar_skill_avisa_sem_lista_para_conferir():
    learning.criar_skill("Livre", "desc", ["passo"], ["qualquer_coisa"])
    resultado = learning.validar_skill("Livre")
    assert resultado["valida"] is True
    assert resultado["avisos"]


def test_dry_run_valida_sem_executar_nada():
    _criar_skill_valida()
    resultado = learning.testar_skill("Resumo diário")
    assert resultado["status"] == "ok"
    assert resultado["dry_run"] is True
    assert resultado["executado"] is False
    assert resultado["erros"] == []
    assert [p["ordem"] for p in resultado["passos"]] == [1, 2, 3]
    assert all(p["executado"] is False for p in resultado["passos"])
    assert resultado["ferramentas_verificadas"] == ["pesquisar_web", "ler_ficheiro"]


def test_dry_run_falha_com_ferramenta_desconhecida():
    _criar_skill_valida()
    resultado = learning.testar_skill(
        "Resumo diário", ferramentas_permitidas=["pesquisar_web"])
    assert resultado["status"] == "falhou"
    assert any("ler_ficheiro" in e for e in resultado["erros"])
    assert resultado["executado"] is False


def test_dry_run_de_definicao_nao_gravada():
    ok = learning.testar_skill(
        {"nome": "Rascunho", "descricao": "desc", "passos": ["um", "dois"],
         "ferramentas": ["pesquisar_web"]},
        ferramentas_permitidas=PERMITIDAS)
    assert ok["status"] == "ok"
    mau = learning.testar_skill(
        {"nome": "Rascunho", "descricao": "desc", "passos": [],
         "ferramentas": ["inexistente"]},
        ferramentas_permitidas=PERMITIDAS)
    assert mau["status"] == "falhou"
    assert len(mau["erros"]) >= 2
    # Dry-run nunca grava a skill.
    assert learning.listar_skills() == []


def test_remover_skill():
    skill = _criar_skill_valida()
    assert learning.remover_skill("resumo diario") == {
        "id": skill["id"], "nome": "Resumo diário", "removida": True}
    assert learning.listar_skills() == []
    with pytest.raises(learning.NaoEncontradoError):
        learning.obter_skill(skill["id"])
    with pytest.raises(learning.NaoEncontradoError):
        learning.remover_skill("Resumo diário")
    # Depois de remover, o nome fica livre.
    assert _criar_skill_valida()["nome"] == "Resumo diário"
