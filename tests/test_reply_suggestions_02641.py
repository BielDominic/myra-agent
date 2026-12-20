# -*- coding: utf-8 -*-
"""0.26.41 local: sugestões de resposta clicáveis (plataforma + widget)."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _suggest(text, lang="pt-BR"):
    script = (
        "global.window={};"
        f"require({json.dumps(str(ROOT / 'src/reply-suggestions.js'))});"
        f"console.log(JSON.stringify(window.MyraReplySuggestions.suggestionsFor({json.dumps(text)},{json.dumps(lang)})))"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def labels(text, lang="pt-BR"):
    return [s["label"] for s in _suggest(text, lang)]


def test_opcoes_explicitas_da_propria_mensagem():
    txt = "Como quer seguir?\n- Publicar agora\n- Ajustar antes\n- Cancelar"
    assert labels(txt) == ["Publicar agora", "Ajustar antes", "Cancelar"]


def test_escolha_entre_alternativas():
    assert labels("Prefere o modo claro ou o modo escuro?") == ["Modo claro", "Modo escuro"]


def test_sim_nao_e_aprovacao():
    assert labels("Quer que eu abra o Google?") == ["Sim", "Não"]
    assert labels("Posso prosseguir com a exclusão?") == [
        "Aprovar", "Não aprovar", "Mostrar detalhes antes"]


def test_pergunta_aberta_preenche_sem_enviar():
    sug = _suggest("Qual é o seu nome?")
    assert sug and sug[0]["action"] == "edit" and sug[0]["value"].endswith(" ")


def test_erro_e_proximo_passo_contextual():
    assert "Tentar de novo" in labels("Erro: não consegui abrir o arquivo.")
    assert "Pausar a música" in labels("Pronto, tocando a música que você pediu.")


def test_sem_pergunta_sem_sugestao_generica():
    assert _suggest("O céu está limpo hoje em Dublin.") == []
    assert _suggest("") == []


def test_ingles():
    assert labels("Would you like me to open it?", "en") == ["Yes", "No"]
    assert labels("It failed with an error.", "en")[0] == "Try again"


def test_ligado_na_plataforma_e_no_widget_expandido():
    desktop = (ROOT / "src/desktop.html").read_text(encoding="utf-8")
    widget = (ROOT / "src/index.html").read_text(encoding="utf-8")
    assert "reply-suggestions.js" in desktop and "reply-suggestions.css" in desktop
    assert "reply-suggestions.js" in widget and "widget-reply-suggestions" in widget
    main = (ROOT / "src/main.js").read_text(encoding="utf-8")
    assert "runMyraObjective(v)" in main  # clicar envia pelo caminho real
    desk = (ROOT / "src/desktop.js").read_text(encoding="utf-8")
    assert "onSend:v=>sendMessage(v)" in desk and "onEdit" in desk
    # Digitar NÃO apaga as sugestões (dá para combinar chip + comentário).
    assert 'if($("message-input").value)document.querySelectorAll("#messages .reply-suggestions")' not in desk
    exec_js = (ROOT / "src/execution.js").read_text(encoding="utf-8")
    assert "running-reply-suggestions" in exec_js and '"responder"' in exec_js


def test_acessibilidade_e_versao():
    js = (ROOT / "src/reply-suggestions.js").read_text(encoding="utf-8")
    assert 'setAttribute("role", "group")' in js and "aria-label" in js
    css = (ROOT / "src/reply-suggestions.css").read_text(encoding="utf-8")
    assert ":focus-visible" in css and "prefers-reduced-motion" in css
    from tasks.version import VERSION
    assert f'VERSION = "{VERSION}"' in (ROOT / "tasks/version.py").read_text(encoding="utf-8")


def _node(expr):
    script = (
        "global.window={};"
        f"require({json.dumps(str(ROOT / 'src/reply-suggestions.js'))});"
        f"console.log(JSON.stringify({expr}))"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_comentario_livre_junto_as_sugestoes():
    js = (ROOT / "src/reply-suggestions.js").read_text(encoding="utf-8")
    # Campo livre criado pelo componente partilhado (plataforma + widget),
    # com placeholder PT/EN, botão de enviar e envio pelo onSend real.
    assert "reply-free-comment" in js and "reply-free-input" in js
    assert "Ou escreva seu comentário…" in js
    assert "Or write your own comment…" in js
    assert _node("window.MyraReplySuggestions.freeCommentLabels('pt')")["send"] == "Enviar"
    assert _node("window.MyraReplySuggestions.freeCommentLabels('en')")["send"] == "Send"
    css = (ROOT / "src/reply-suggestions.css").read_text(encoding="utf-8")
    assert ".reply-free-input" in css and ".reply-free-send" in css
    assert "flex-direction:column" in css  # chips em cima, campo livre embaixo


def test_combinar_chip_com_comentario_sem_perder_nada():
    combine = "window.MyraReplySuggestions.combineReply"
    assert _node(f"{combine}('Aprovar','mas só depois do backup')") == \
        "Aprovar — mas só depois do backup"
    assert _node(f"{combine}('Aprovar','')") == "Aprovar"
    # Não duplica se o comentário já contém a sugestão.
    assert _node(f"{combine}('Aprovar','Aprovar, pode ir')") == "Aprovar, pode ir"
    js = (ROOT / "src/reply-suggestions.js").read_text(encoding="utf-8")
    # Com texto escrito, o chip combina e foca para rever — não envia já
    # nem esconde o campo; sem texto, envia como antes.
    assert "combineReply(item.value, draft)" in js


def test_pergunta_pendente_reutiliza_campo_livre_sem_duplicar():
    exec_js = (ROOT / "src/execution.js").read_text(encoding="utf-8")
    assert "externalInput" in exec_js and "running-answer" in exec_js
    # Digitar a resposta livre não esconde mais as sugestões no widget.
    assert 'sug.hidden = true' not in exec_js


def test_pergunta_aberta_especifica_sem_sim_nao_generico():
    rotulos = labels(
        "Claro, posso ajudar com várias coisas. Você gostaria de "
        "fazer algo específico hoje?", "pt-BR")
    assert rotulos == ["Sim, quero…", "Só conversar por agora",
                       "Mostra o que sabes fazer"]


def test_personalizado_e_pilula_que_expande():
    js = (ROOT / "src/reply-suggestions.js").read_text(encoding="utf-8")
    assert "reply-free-pill" in js and "Escrever o meu…" in js
    assert "form.hidden = true" in js
