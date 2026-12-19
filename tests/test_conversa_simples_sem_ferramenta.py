"""Conversa simples sem ferramenta; acao sem ferramenta nao conclui."""
from unittest import mock
from tasks import simple_task

def _rodar(objetivo, decisao=None, llm="Olá! Tudo bem?"):
    with mock.patch.dict(simple_task.FERRAMENTAS_DISPONIVEIS,
                         {"get_current_time": lambda: {"status": "ok", "result": "12:00"}}, clear=True), \
         mock.patch.object(simple_task, "_llm_stream",
                           side_effect=lambda *a, **k: llm) as m, \
         mock.patch.object(simple_task, "_decidir_proximo_passo",
                           return_value=decisao or {"acao": "finalizar", "motivo": "pronto"}), \
         mock.patch.object(simple_task, "_widget_notify"):
        return simple_task.executar_task(objetivo, persistir=False), m

def test_saudacao_responde_direto_sem_ferramenta():
    r, m = _rodar("oi, tudo bem?")
    assert r["status"] == "ok" and r["resultado_final"] == "Olá! Tudo bem?"
    assert r["historico"] == [] and m.call_count == 1

def test_pergunta_conhecimento_sem_ferramenta():
    r, _ = _rodar("como funciona a fotossíntese?", llm="É o processo...")
    assert r["status"] == "ok" and "processo" in r["resultado_final"]

def test_modelo_falha_erro_honesto_nao_concluido():
    with mock.patch.object(simple_task, "_llm_stream", side_effect=ConnectionError("ollama fora")), \
         mock.patch.object(simple_task, "_widget_notify"):
        r = simple_task.executar_task("oi", persistir=False)
    assert r["status"] == "falhou" and "Não consegui responder" in r["erro"]
    assert r["resultado_final"] is None

def test_acao_finalizar_sem_ferramenta_nao_conclui():
    r, _ = _rodar("abra o google e pesquise gatos")
    assert r["status"] == "falhou"
    assert "nenhuma ferramenta foi acionada" in r["erro"]
    assert r["resultado_final"] is None

def test_mensagens_com_acentos_sem_reformular():
    assert "reformular" not in simple_task._sintetizar("x", [])
    assert "Não foi executada" in simple_task._sintetizar("x", [])

def test_criar_ficheiro_com_extensao_e_acao_nao_conversa():
    # Regressao: "criar x.txt" caia em conversa e o LLM declarava
    # sucesso sem ferramenta (finalizacao sem evidencia no Windows,
    # onde o Ollama responde; no Linux o teste passava por acidente).
    from tasks.intent_router import is_explicit_action
    assert is_explicit_action("criar x.txt")
    assert is_explicit_action("escrever notas.md")
    assert is_explicit_action("apagar relatorio.pdf")
    assert not is_explicit_action("escreve um poema sobre o mar")
