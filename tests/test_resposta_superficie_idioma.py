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
