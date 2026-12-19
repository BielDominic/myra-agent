from pathlib import Path
from tasks.identity import detect_language, system_prompt, identity_answer
ROOT=Path(__file__).resolve().parents[1]
def test_superficie_unica():
    s=(ROOT/'src/main.js').read_text()
    assert 'respostaAqui = origemTarefa === "widget"' in s
    assert 'viewState = pendenteAqui ? "running"' in s
    assert 'switchView(viewState)' in s
    assert 'state === "done" && respostaAqui' in s
    d=(ROOT/'src/desktop.js').read_text()
    assert 'data-pending-key' in d  # aprovação sincroniza nos dois
def test_idiomas():
    assert detect_language('Hola, ¿cómo estás? Quiero ayuda')=='es'
    assert detect_language('Bonjour, comment allez-vous? Merci')=='fr'
    assert detect_language('こんにちは')=='ja'
    assert detect_language('Responda em espanhol: bom dia')=='es'
    assert detect_language('Translate this to Japanese')=='ja'
    assert 'Reply ONLY in Spanish' in system_prompt('es')
    assert 'SOMENTE em português do Brasil' in system_prompt('pt-BR')
    assert identity_answer('¿Quién eres?') is None
    assert 'Nunca responda em outro idioma' not in (ROOT/'tasks/simple_task.py').read_text()
def test_superficie_todos_os_caminhos():
    # Foto 0.26.49: interface aberta e widget ainda com a resposta.
    main=(ROOT/'src/main.js').read_text()
    # interface nunca expande o widget; so estado (aprovacao excecao)
    assert ': respostaAqui ? state : "idle"' in main
    assert 'state === "running" && !conversa ? "running"' not in main
    # cartao antigo fecha/limpa mesmo sem mudanca de chave
    assert 'vistaRespostaAberta' in main and '__forcarVistaChave' in main
    assert '["result-text", "error-text"]' in main
    # clique no selo e toggle nao reabrem resposta da interface
    assert 'respostaAqui && status.fase === "concluida"' in main
    assert '["widget", "voz"].includes(String(tarefaSnap.origem' in main
    # seq zerado no restart do backend nao congela o widget
    exe=(ROOT/'src/execution.js').read_text()
    assert 'snapshot.atualizado_em' in exe
    # chat simples + stream: origem explicita ponta a ponta
    desk=(ROOT/'src/desktop.js').read_text()
    assert 'origem:"chat"' in desk and 'origem:"plataforma"' in desk
    agent=(ROOT/'agent.py').read_text()
    assert 'origem=origem_chat, emit=_emit' in agent
    assert 'origem=origem_chat)' in agent
    # acao explicita via chat reusa a mesma tarefa (sem duplicar origem)
    assert '"task_id": task_id' in agent
    assert '_hub.atualizar(task_id, origem=origem' in agent
    # tarefa da plataforma: origem honrada, sem registro duplicado
    plat=(ROOT/'tasks/routes_platform.py').read_text()
    assert 'normalizar_origem(payload.get("origem") or "plataforma")' in plat
    assert '_chat_activity["task_id"] = None' in plat
    assert 'if(!taskMode)await setChatActivity' in desk
def test_hub_origem_da_interface_nao_vira_widget():
    from tasks.execution import ExecutionHub, normalizar_origem
    hub=ExecutionHub()
    t=hub.registrar('como invadir um instagram', origem='chat', conversa=True)
    hub.atualizar(t['task_id'], fase='planejando')
    hub.atualizar(t['task_id'], fase='concluida', resultado='recusa')
    snap=hub.snapshot()
    assert snap['origem']=='chat' and snap['conversa'] is True
    assert normalizar_origem('plataforma')=='plataforma'
    assert normalizar_origem('widget')=='widget'
