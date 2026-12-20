# -*- coding: utf-8 -*-
"""Ferramentas de sistema pro planner: arquivos, codigo, email, PC, utilitarias.

Chamadas HTTP pro proprio agent.py (localhost:8000). Seguro contra import circular.
"""
from __future__ import annotations

import json
import urllib.request

from tasks.local_auth import auth_headers


API_URL = "http://127.0.0.1:8000"


def _get(rota: str) -> dict:
    try:
        req = urllib.request.Request(API_URL + rota, headers=auth_headers(), method="GET")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


def _post(rota: str, payload: dict) -> dict:
    """POST pro proprio agent.py."""
    try:
        req = urllib.request.Request(
            API_URL + rota,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **auth_headers()},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


# ============================================================
# ARQUIVOS
# ============================================================

def write_file(caminho: str, conteudo: str) -> dict:
    """Cria ou sobrescreve um arquivo no workspace."""
    return _post("/write_file", {"caminho": caminho, "conteudo": conteudo})


def read_file(caminho: str) -> dict:
    """Le um arquivo do workspace."""
    return _post("/read_file", {"caminho": caminho})


def list_dir(caminho: str = ".") -> dict:
    """Lista arquivos/pastas."""
    return _post("/list_dir", {"caminho": caminho})


def delete_file(caminho: str) -> dict:
    """Apaga um arquivo."""
    return _post("/delete_file", {"caminho": caminho})


def create_dir(caminho: str) -> dict:
    """Cria uma pasta."""
    return _post("/create_dir", {"caminho": caminho})


def move_file(origem: str, destino: str) -> dict:
    """Move/renomeia um arquivo."""
    return _post("/move_file", {"origem": origem, "destino": destino})


def edit_file(caminho: str, trecho_antigo: str, trecho_novo: str = "",
              hash_esperado: str = "") -> dict:
    """Substitui um trecho unico de um arquivo (sem reescrever tudo)."""
    return _post("/edit_file", {"caminho": caminho,
                                "trecho_antigo": trecho_antigo,
                                "trecho_novo": trecho_novo,
                                "hash_esperado": hash_esperado})


def glob_files(padrao: str, limite: int = 100) -> dict:
    """Lista arquivos do workspace por padrao glob (ex.: **/*.html)."""
    return _post("/glob_files", {"padrao": padrao, "limite": limite})


def todo_write(itens=None) -> dict:
    """Mantem a lista de tarefas da tarefa atual (lista inteira)."""
    from tasks import todo_list
    return todo_list.todo_write(itens)


def search_in_files(termo: str, extensao: str = ".txt") -> dict:
    """Busca texto em arquivos do workspace."""
    return _post("/search_in_files", {"termo": termo, "extensao": extensao})


# ============================================================
# CODIGO
# ============================================================

def code_run(codigo: str) -> dict:
    """Executa codigo Python e retorna stdout/stderr/exit code."""
    return _post("/code_run", {"codigo": codigo})


def run_python(codigo: str) -> dict:
    """Alias de code_run (mantido pra compatibilidade)."""
    return _post("/run_python", {"codigo": codigo})


# ============================================================
# EMAIL
# ============================================================

def email_list(quantidade: int = 5) -> dict:
    """Lista os ultimos emails da caixa de entrada."""
    return _post("/email_list", {"quantidade": quantidade})


def email_read(indice: int = 0) -> dict:
    """Le um email pelo indice."""
    return _post("/email_read", {"indice": indice})


def email_send(para: str, assunto: str, corpo: str) -> dict:
    """Envia um email."""
    return _post("/email_send", {"para": para, "assunto": assunto, "corpo": corpo})


def email_search(termo: str, quantidade: int = 10) -> dict:
    """Busca emails por termo."""
    return _post("/email_search", {"termo": termo, "pasta": "INBOX", "quantidade": quantidade})


def email_reply(indice: int = 0, corpo: str = "") -> dict:
    """Responde um email."""
    return _post("/email_reply", {"indice": indice, "pasta": "INBOX", "corpo": corpo})


# ============================================================
# PC (mouse, teclado, janelas)
# ============================================================

def pc_move_mouse(x: int, y: int) -> dict:
    """Move o mouse pra (x, y)."""
    return _post("/pc_move_mouse", {"x": x, "y": y, "duration": 0.3})


def pc_click(x: int = None, y: int = None, button: str = "left") -> dict:
    """Clica em (x, y). Se x/y nao passados, clica na posicao atual."""
    payload = {"button": button}
    if x is not None:
        payload["x"] = x
    if y is not None:
        payload["y"] = y
    return _post("/pc_click", payload)


def pc_type_text(text: str) -> dict:
    """Digita texto via teclado do PC."""
    return _post("/pc_type_text", {"text": text, "interval": 0.02})


def pc_press_key(key: str) -> dict:
    """Pressiona uma tecla. Ex: 'enter', 'tab', 'esc'."""
    return _post("/pc_press_key", {"key": key})


def pc_hotkey(keys: list) -> dict:
    """Combinacao de teclas. Ex: ['ctrl', 'c']."""
    return _post("/pc_hotkey", {"keys": keys})


def pc_screenshot() -> dict:
    """Tira screenshot da tela do PC."""
    return _post("/pc_screenshot", {"salvar": True})


def pc_get_windows() -> dict:
    """Lista janelas abertas."""
    return _post("/pc_get_windows", {})


def pc_get_active_window() -> dict:
    """Retorna a janela ativa."""
    return _post("/pc_get_active_window", {})


def pc_focus_window(titulo: str) -> dict:
    """Foca uma janela pelo titulo."""
    return _post("/pc_focus_window", {"titulo": titulo})


# ============================================================
# UTILITARIAS
# ============================================================

def get_current_time() -> dict:
    """Data e hora atual."""
    return _post("/get_current_time", {})


def get_weather(cidade: str = "") -> dict:
    """Clima de uma cidade."""
    return _post("/get_weather", {"cidade": cidade})


def save_note(texto: str) -> dict:
    """Salva uma nota."""
    return _post("/save_note", {"texto": texto})


def read_notes() -> dict:
    """Le todas as notas."""
    return _post("/read_notes", {})


# ============================================================
# FUNÇÕES QUE EXISTIAM COMO ROTA MAS NÃO NO PLANNER
# (auditoria funcional: sem registro, a Myra dizia não ter a função)
# ============================================================

def email_delete(indice: int = 0, pasta: str = "INBOX") -> dict:
    return _post("/email_delete", {"indice": indice, "pasta": pasta})

def email_delete_by_search(termo: str, pasta: str = "INBOX", limite: int = 50) -> dict:
    return _post("/email_delete_by_search", {"termo": termo, "pasta": pasta, "limite": limite})

def email_mark_read(indice: int = 0, pasta: str = "INBOX") -> dict:
    return _post("/email_mark_read", {"indice": indice, "pasta": pasta})

def email_mark_unread(indice: int = 0, pasta: str = "INBOX") -> dict:
    return _post("/email_mark_unread", {"indice": indice, "pasta": pasta})

def email_move(indice: int = 0, pasta_origem: str = "INBOX", pasta_destino: str = "[Gmail]/Trash") -> dict:
    return _post("/email_move", {"indice": indice, "pasta_origem": pasta_origem, "pasta_destino": pasta_destino})

def pc_double_click(x: int = None, y: int = None) -> dict:
    payload = {}
    if x is not None: payload["x"] = x
    if y is not None: payload["y"] = y
    return _post("/pc_double_click", payload)

def pc_right_click(x: int = None, y: int = None) -> dict:
    payload = {}
    if x is not None: payload["x"] = x
    if y is not None: payload["y"] = y
    return _post("/pc_right_click", payload)

def pc_scroll(amount: int = -500) -> dict:
    return _post("/pc_scroll", {"amount": amount})

def pc_get_chats(quantidade: int = 20) -> dict:
    return _post("/pc_get_chats", {"quantidade": quantidade})

def pc_remove_chat(indice: int = 0, chat_id: str = None) -> dict:
    return _post("/pc_remove_chat", {"indice": indice, "chat_id": chat_id})

def pc_remove_chats_by_search(termo: str, limite: int = 20) -> dict:
    return _post("/pc_remove_chats_by_search", {"termo": termo, "limite": limite})

def pc_remove_all_chats(confirmar: bool = False) -> dict:
    return _post("/pc_remove_all_chats", {"confirmar": confirmar})

def pc_rename_chat(novo_titulo: str, indice: int = 0, chat_id: str = None) -> dict:
    return _post("/pc_rename_chat", {"indice": indice, "chat_id": chat_id, "novo_titulo": novo_titulo})

def see(pergunta: str = "Descreva em portugues o que voce ve nesta imagem, em 2 frases.") -> dict:
    return _post("/see", {"pergunta": pergunta})

def click_by_description(descricao: str) -> dict:
    return _post("/click_by_description", {"text": descricao})

def youtube_list() -> dict:
    return _post("/youtube_list", {})

def youtube_read(video_id: str, max_chars: int = 5000) -> dict:
    return _post("/youtube_read", {"video_id": video_id, "max_chars": max_chars})

def youtube_summarize(url: str, max_pontos: int = 5) -> dict:
    return _post("/youtube_summarize", {"url": url, "max_pontos": max_pontos})

def youtube_ask(url: str, pergunta: str) -> dict:
    return _post("/youtube_ask", {"url": url, "pergunta": pergunta})

def youtube_save(url: str, nome: str = "") -> dict:
    return _post("/youtube_save", {"url": url, "nome": nome})

def memory_search(query: str = "", kind: str = None, limit: int = 20) -> dict:
    return _post("/memory/search", {"query": query, "kind": kind, "limit": limit})

def memory_remember(content: str, title: str = "", kind: str = "nota") -> dict:
    return _post("/memory/remember", {"kind": kind, "title": title, "content": content, "source": "planner"})

def telegram_start() -> dict:
    return _post("/telegram/start", {})

def telegram_stop() -> dict:
    return _post("/telegram/stop", {})

def telegram_status() -> dict:
    return _get("/telegram/status")

def _code_tool(rota, **payload):
    return _post(rota, payload)

def code_analyze(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_analyze", codigo=codigo, contexto=contexto)
def code_explain(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_explain", codigo=codigo, contexto=contexto)
def code_review(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_review", codigo=codigo, contexto=contexto)
def code_refactor(codigo: str, objetivo: str = "melhorar legibilidade") -> dict: return _code_tool("/code_refactor", codigo=codigo, objetivo=objetivo)
def code_generate(descricao: str, linguagem: str = "python") -> dict: return _code_tool("/code_generate", descricao=descricao, linguagem=linguagem)
def code_test(codigo: str, framework: str = "pytest") -> dict: return _code_tool("/code_test", codigo=codigo, framework=framework)
def code_lint(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_lint", codigo=codigo, contexto=contexto)
def code_diff(codigo_antigo: str, codigo_novo: str) -> dict: return _code_tool("/code_diff", codigo_antigo=codigo_antigo, codigo_novo=codigo_novo)
def code_document(codigo: str, formato: str = "google") -> dict: return _code_tool("/code_document", codigo=codigo, formato=formato)
def code_readme(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_readme", codigo=codigo, contexto=contexto)
def code_convert(codigo: str, linguagem_destino: str, linguagem_origem: str = "python") -> dict: return _code_tool("/code_convert", codigo=codigo, linguagem_origem=linguagem_origem, linguagem_destino=linguagem_destino)
def code_optimize(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_optimize", codigo=codigo, contexto=contexto)
def code_metrics(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_metrics", codigo=codigo, contexto=contexto)
def code_dependencies(codigo: str, contexto: str = "") -> dict: return _code_tool("/code_dependencies", codigo=codigo, contexto=contexto)
def code_regex(descricao: str) -> dict: return _code_tool("/code_regex", descricao=descricao)
def code_sql(descricao: str, dialeto: str = "postgresql") -> dict: return _code_tool("/code_sql", descricao=descricao, dialeto=dialeto)
def code_snippet(descricao: str, linguagem: str = "python") -> dict: return _code_tool("/code_snippet", descricao=descricao, linguagem=linguagem)
def code_scaffold(tipo: str, nome: str = "meu_projeto") -> dict: return _code_tool("/code_scaffold", tipo=tipo, nome=nome)
def code_benchmark(codigo: str, repeticoes: int = 100) -> dict: return _code_tool("/code_benchmark", codigo=codigo, repeticoes=repeticoes)
def code_run_file(caminho: str, args: list = None, timeout: int = 30) -> dict: return _code_tool("/code_run_file", caminho=caminho, args=args or [], timeout=timeout)


# ============================================================
# REGISTRO NO PLANNER
# ============================================================

# --- Novas funções (rotinas, aprovações, conhecimento, etc.) ---
def routines_list() -> dict:
    return _get("/routines")

def routines_create(title: str, objective: str, schedule: str) -> dict:
    return _post("/routines", {"title": title, "objective": objective, "schedule": schedule})

def approvals_list() -> dict:
    return _get("/approvals")

def undo_last() -> dict:
    return _post("/undo", {})

def knowledge_search(query: str, limit: int = 10) -> dict:
    return _post("/knowledge/search", {"query": query, "limit": limit})

def notifications_list() -> dict:
    return _get("/notifications")

def daily_summary() -> dict:
    return _post("/daily_summary", {})

def meeting_notes(transcript: str, save: bool = False) -> dict:
    return _post("/meeting/notes", {"transcript": transcript, "save": save})

def clipboard_transform(text: str, action: str = "resumir") -> dict:
    return _post("/clipboard/transform", {"text": text, "action": action})

def screen_context(pergunta: str = "O que estou vendo?") -> dict:
    # Sem permissão permanente, o backend cria a carta de aprovação
    # no chat/widget em vez de olhar a tela por conta própria.
    return _post("/screen_context", {"pergunta": pergunta})

def registrar_todas(registrar_ferramenta):
    """Registra todas as ferramentas do planner."""

    # --- ARQUIVOS ---
    registrar_ferramenta("write_file", write_file,
        "Cria ou sobrescreve um arquivo no workspace. Obrigatorio: caminho, conteudo.")
    registrar_ferramenta("read_file", read_file,
        "Le um arquivo do workspace. Obrigatorio: caminho.")
    registrar_ferramenta("list_dir", list_dir,
        "Lista arquivos e pastas. Opcional: caminho (default '.').")
    registrar_ferramenta("delete_file", delete_file,
        "Apaga um arquivo do workspace. Obrigatorio: caminho.")
    registrar_ferramenta("create_dir", create_dir,
        "Cria uma pasta. Obrigatorio: caminho.")
    registrar_ferramenta("move_file", move_file,
        "Move ou renomeia um arquivo. Obrigatorio: origem, destino.")
    registrar_ferramenta("edit_file", edit_file,
        "Edita um trecho UNICO de um arquivo existente sem reescrever tudo. "
        "Obrigatorio: caminho, trecho_antigo (exato, unico), trecho_novo. "
        "Prefira isto a write_file para corrigir/ajustar arquivos ja criados.")
    registrar_ferramenta("glob_files", glob_files,
        "Localiza arquivos por padrao glob no workspace (ex.: **/*.html, "
        "site/*.css). Obrigatorio: padrao. Opcional: limite.")
    registrar_ferramenta("todo_write", todo_write,
        "Mantem a lista de tarefas desta tarefa (reescreva a lista inteira). "
        "Obrigatorio: itens=[{titulo, status}] com status "
        "pendente|em_progresso|concluido, no maximo um em_progresso. "
        "Use no inicio de tarefas com varios passos/arquivos e atualize a cada passo.")
    registrar_ferramenta("search_in_files", search_in_files,
        "Busca texto em arquivos. Obrigatorio: termo. Opcional: extensao (default .txt).")

    # --- CODIGO ---
    registrar_ferramenta("code_run", code_run,
        "Executa codigo Python e retorna stdout/stderr/exit code. Obrigatorio: codigo.")
    registrar_ferramenta("run_python", run_python,
        "Executa codigo Python (alias de code_run). Obrigatorio: codigo.")

    # --- EMAIL ---
    registrar_ferramenta("email_list", email_list,
        "Lista os ultimos emails. Opcional: quantidade (default 5).")
    registrar_ferramenta("email_read", email_read,
        "Le um email pelo indice (0 = mais recente).")
    registrar_ferramenta("email_send", email_send,
        "Envia um email. Obrigatorio: para, assunto, corpo.")
    registrar_ferramenta("email_search", email_search,
        "Busca emails por termo. Obrigatorio: termo. Opcional: quantidade.")
    registrar_ferramenta("email_reply", email_reply,
        "Responde um email. Obrigatorio: corpo. Opcional: indice.")

    # --- PC ---
    registrar_ferramenta("pc_move_mouse", pc_move_mouse,
        "Move o mouse pra (x, y). Obrigatorio: x, y.")
    registrar_ferramenta("pc_click", pc_click,
        "Clica em (x, y). Opcional: x, y, button.")
    registrar_ferramenta("pc_type_text", pc_type_text,
        "Digita texto via teclado do PC. Obrigatorio: text.")
    registrar_ferramenta("pc_press_key", pc_press_key,
        "Pressiona uma tecla. Obrigatorio: key.")
    registrar_ferramenta("pc_hotkey", pc_hotkey,
        "Combinacao de teclas (ex: ['ctrl','c']). Obrigatorio: keys.")
    registrar_ferramenta("pc_screenshot", pc_screenshot,
        "Tira screenshot da tela do PC.")
    registrar_ferramenta("pc_get_windows", pc_get_windows,
        "Lista janelas abertas.")
    registrar_ferramenta("pc_get_active_window", pc_get_active_window,
        "Retorna a janela ativa.")
    registrar_ferramenta("pc_focus_window", pc_focus_window,
        "Foca uma janela pelo titulo. Obrigatorio: titulo.")

    # --- UTILITARIAS ---
    registrar_ferramenta("get_current_time", get_current_time,
        "Retorna data e hora atual.")
    registrar_ferramenta("get_weather", get_weather,
        "Clima de uma cidade. Opcional: cidade.")
    registrar_ferramenta("save_note", save_note,
        "Salva uma nota. Obrigatorio: texto.")
    registrar_ferramenta("read_notes", read_notes,
        "Le todas as notas salvas.")

    # --- Auditoria funcional: rotas existentes agora acessíveis ao planner ---
    for _nome, _fn, _desc in [
        ("email_delete", email_delete, "Apaga um email pelo indice. Opcional: indice, pasta."),
        ("email_delete_by_search", email_delete_by_search, "Apaga emails que casam com termo. Obrigatorio: termo."),
        ("email_mark_read", email_mark_read, "Marca email como lido. Opcional: indice, pasta."),
        ("email_mark_unread", email_mark_unread, "Marca email como nao lido. Opcional: indice, pasta."),
        ("email_move", email_move, "Move email de pasta. Opcional: indice, pasta_origem, pasta_destino."),
        ("pc_double_click", pc_double_click, "Duplo clique no PC. Opcional: x, y."),
        ("pc_right_click", pc_right_click, "Clique direito no PC. Opcional: x, y."),
        ("pc_scroll", pc_scroll, "Rola a tela do PC. Opcional: amount (negativo desce)."),
        ("pc_get_chats", pc_get_chats, "Lista chats detectados na tela. Opcional: quantidade."),
        ("pc_remove_chat", pc_remove_chat, "Remove um chat. Opcional: indice, chat_id."),
        ("pc_remove_chats_by_search", pc_remove_chats_by_search, "Remove chats por termo. Obrigatorio: termo."),
        ("pc_remove_all_chats", pc_remove_all_chats, "Remove todos os chats; exige confirmar=true explicito do usuario."),
        ("pc_rename_chat", pc_rename_chat, "Renomeia chat. Obrigatorio: novo_titulo."),
        ("see", see, "Descreve o que esta na tela/imagem atual. Opcional: pergunta."),
        ("click_by_description", click_by_description, "Clica num elemento da tela descrito em linguagem natural. Obrigatorio: descricao."),
        ("youtube_list", youtube_list, "Lista transcricoes de YouTube ja salvas."),
        ("youtube_read", youtube_read, "Le transcricao salva. Obrigatorio: video_id."),
        ("youtube_summarize", youtube_summarize, "Resume video do YouTube. Obrigatorio: url."),
        ("youtube_ask", youtube_ask, "Pergunta sobre video do YouTube. Obrigatorio: url, pergunta."),
        ("youtube_save", youtube_save, "Salva transcricao do YouTube. Obrigatorio: url."),
        ("memory_search", memory_search, "Busca na memoria estruturada da Myra. Opcional: query, kind, limit."),
        ("memory_remember", memory_remember, "Guarda fato/preferencia/decisao na memoria. Obrigatorio: content."),
        ("telegram_start", telegram_start, "Inicia o bot do Telegram."),
        ("telegram_stop", telegram_stop, "Para o bot do Telegram."),
        ("telegram_status", telegram_status, "Estado do bot do Telegram."),
        ("code_analyze", code_analyze, "Analisa codigo. Obrigatorio: codigo."),
        ("code_explain", code_explain, "Explica codigo. Obrigatorio: codigo."),
        ("code_review", code_review, "Revisa codigo. Obrigatorio: codigo."),
        ("code_refactor", code_refactor, "Refatora codigo. Obrigatorio: codigo."),
        ("code_generate", code_generate, "Gera codigo a partir de descricao. Obrigatorio: descricao."),
        ("code_test", code_test, "Gera/roda testes de codigo. Obrigatorio: codigo."),
        ("code_lint", code_lint, "Lint de codigo. Obrigatorio: codigo."),
        ("code_diff", code_diff, "Diff entre codigos. Obrigatorio: codigo_antigo, codigo_novo."),
        ("code_document", code_document, "Documenta codigo. Obrigatorio: codigo."),
        ("code_readme", code_readme, "Gera README de codigo/projeto. Obrigatorio: codigo."),
        ("code_convert", code_convert, "Converte codigo entre linguagens. Obrigatorio: codigo, linguagem_destino."),
        ("code_optimize", code_optimize, "Otimiza codigo. Obrigatorio: codigo."),
        ("code_metrics", code_metrics, "Metricas de codigo. Obrigatorio: codigo."),
        ("code_dependencies", code_dependencies, "Dependencias de codigo. Obrigatorio: codigo."),
        ("code_regex", code_regex, "Cria regex a partir de descricao. Obrigatorio: descricao."),
        ("code_sql", code_sql, "Cria SQL a partir de descricao. Obrigatorio: descricao."),
        ("code_snippet", code_snippet, "Cria snippet. Obrigatorio: descricao."),
        ("code_scaffold", code_scaffold, "Cria scaffold de projeto. Obrigatorio: tipo."),
        ("code_benchmark", code_benchmark, "Benchmark de codigo. Obrigatorio: codigo."),
        ("code_run_file", code_run_file, "Executa arquivo de codigo do workspace. Obrigatorio: caminho."),
    ]:
        registrar_ferramenta(_nome, _fn, _desc)

    for _nome, _fn, _desc in [
        ("routines_list", routines_list, "Lista rotinas/lembretes agendados e vencidos."),
        ("routines_create", routines_create, "Cria rotina recorrente. Obrigatorio: title, objective, schedule (daily HH:MM, weekly D HH:MM, every Nm/Nh)."),
        ("approvals_list", approvals_list, "Lista caixa de aprovacoes pendentes."),
        ("undo_last", undo_last, "Desfaz a ultima operacao reversivel registrada."),
        ("knowledge_search", knowledge_search, "Busca nos documentos locais com fontes. Obrigatorio: query."),
        ("notifications_list", notifications_list, "Lista notificacoes da Myra."),
        ("daily_summary", daily_summary, "Resumo do dia: notificacoes, rotinas, aprovacoes e tarefas."),
        ("meeting_notes", meeting_notes, "Extrai resumo e acoes de transcricao de reuniao. Obrigatorio: transcript."),
        ("clipboard_transform", clipboard_transform, "Resume/corrige/traduz texto. Obrigatorio: text. Opcional: action."),
        ("screen_context", screen_context, "Descreve o que esta na tela agora (contexto sob demanda). Opcional: pergunta."),
    ]:
        registrar_ferramenta(_nome, _fn, _desc)
