# -*- coding: utf-8 -*-
"""Roteamento determinístico de intenções em português (pt-BR).

Motivo de existir (auditoria funcional 2026-12-09): o chat só enviava ao
planner comandos de navegador ("abra...", "pesquise na web..."). Todo o
resto caía num LLM de conversa sem ferramentas e sem catálogo de
capacidades, que respondia que não tinha a função — mesmo a função
existindo (e-mail, arquivos, PC, YouTube, notas...). O planner, por sua
vez, dependia só do modelo 3B para o primeiro passo.

Este módulo é puro (sem rede, sem imports pesados) para ser testável em
qualquer ambiente e compartilhado por chat, planner e hey_myra.
"""
from __future__ import annotations

import re
import unicodedata

try:
    from tasks.identity import capabilities_text as _capabilities_text
except Exception:  # import direto do módulo (sem pacote)
    from identity import capabilities_text as _capabilities_text  # type: ignore

# Catálogo real, gerado do registro canônico (tasks/identity.py).
CAPABILITIES = _capabilities_text("pt-BR")
CAPABILITIES_EN = _capabilities_text("en")


def normalize(text) -> str:
    value = unicodedata.normalize("NFKD", str(text or "").lower())
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", value).strip()


def _has(value: str, *patterns: str) -> bool:
    return any(re.search(p, value) for p in patterns)


# Perguntas de conhecimento puro: NÃO são ação (preserva comportamento antigo).
_KNOWLEDGE_QUESTION = re.compile(
    r"^(como funciona|como e|como fazer|como criar|como montar|como construir|"
    r"o que e|o que sao|quem e|quem foi|qual e a diferenca|"
    r"por que|porque|quando foi|onde fica|explique|explica|me explica|"
    r"how does|what is|who is|why|explain)\b"
)

_CAPABILITY = re.compile(
    r"\b(o que voce (sabe|consegue|pode) fazer|quais (sao )?(suas|as suas) funcoes|"
    r"voce consegue|voce pode|voce sabe|tem a funcao|tem funcao de|"
    r"what can you do|what are your (functions|capabilities|features)|can you)\b"
)


def is_capability_query(text) -> bool:
    """'O que você sabe fazer?' / 'Você consegue ler e-mail?'"""
    value = normalize(text).rstrip("?.! ")
    if _CAPABILITY.search(value):
        # "você consegue abrir o Google" é pedido de ação, não pergunta.
        if _has(value, r"\b(abre|abra|abrir|pesquisa|pesquise|manda|envia|cria|apaga|lista|veja|mostra)\b.*\b(agora|pra mim|para mim)\b"):
            return False
        return True
    return False


# Domínios de ação: (regex de domínio, regex de verbo/pedido)
_DOMAIN_RULES = (
    # e-mail
    (r"\b(e-?mails?|gmail|caixa de entrada|inbox)\b",
     r"\b(veja|ver|verifica|verifique|verificar|lista|listar|mostra|mostrar|leia|ler|le|ve|abre|abrir|manda|mandar|envia|enviar|marca|marque|marcar|"
     r"responde|responder|apaga|apagar|exclui|excluir|busca|buscar|procura|procurar|quais|quantos|chegaram|novos|recentes|ultimos)\b"),
    # arquivos/pastas/notas
    (r"\b(arquivos?|pastas?|diretorios?|documentos?)\b",
     r"\b(cria|criar|escreve|escrever|salva|salvar|lista|listar|mostra|mostrar|leia|ler|abre|abrir|"
     r"apaga|apagar|deleta|deletar|exclui|excluir|move|mover|renomeia|renomear|busca|buscar|procura|procurar|quais)\b"),
    (r"\b(notas?|anotacoes?|anotacao)\b",
     r"\b(salva|salvar|guarda|guardar|anota|anotar|leia|ler|mostra|mostrar|lista|listar|quais|minhas)\b"),
    # memória
    (r"\b(memoria|lembra|lembre|esquece)\b",
     r"\b(guarda|guardar|salva|salvar|lembra|lembre|o que|quais|mostra|busca|procura)\b"),
    # PC / visão
    (r"\b(tela|print|screenshot|captura|janelas?|mouse|teclado)\b",
     r"\b(tira|tire|tirar|faz|faca|fazer|lista|listar|mostra|mostrar|quais|qual|o que|foca|focar|abre|abrir|fecha|fechar|veja|ver|olha|olhar|descreve|descrever)\b"),
    (r"\b(botao|campo|menu|icone|link)\b",
     r"\b(clica|clicar|clique|digita|digitar|preenche|preencher|pressiona|pressionar|acha|achar|encontra|encontrar)\b"),
    # YouTube
    (r"\b(youtube|video|videos)\b",
     r"\b(busca|buscar|procura|procurar|pesquisa|pesquisar|lista|listar|resume|resuma|resumir|resumo|"
     r"transcreve|transcreva|transcrever|transcricao|abre|abrir|mostra|ultimos|recentes|salva|salvar|pergunta)\b"),
    # artefatos de código/site: "faça uma landing page para venda de
    # celular" tem de entrar no loop de ferramentas (todo_write +
    # write_file/edit_file por ficheiro). Sem esta regra caía no chat de
    # uma só chamada e gerava a página inteira numa resposta -> timeout.
    (r"\b(landing page|landing|site|pagina web|website|web app|aplicativo|app|jogo|programa|script|bot|api|dashboard|portfolio|loja virtual|e-?commerce)\b",
     r"\b(faz|faca|fazer|cria|crie|criar|monta|monte|montar|desenvolve|desenvolva|desenvolver|gera|gere|gerar|constroi|construir|programa|programar|codifica|codificar|build|create|make)\b"),
    # código
    (r"\b(codigo|python|script|programa)\b",
     r"\b(executa|executar|roda|rodar|analisa|analisar|revisa|revisar|refatora|refatorar|"
     r"explica|explicar|gera|gerar|cria|criar|testa|testar|corrige|corrigir)\b"),
    # telegram / notícias / testes do projeto
    (r"\b(telegram)\b",
     r"\b(inicia|inicie|iniciar|liga|ligar|para|pare|parar|desliga|desligar|status|estado|manda|envia)\b"),
    (r"\b(noticias|noticia)\b",
     r"\b(pesquisa|pesquise|pesquisar|busca|busque|buscar|procura|procure|procurar|quais|ultimas|hoje)\b"),
    (r"\b(testes?|projeto|repositorio)\b",
     r"\b(roda|rode|rodar|executa|execute|executar|verifica|verifique|analisa|revisa|corrige)\b"),
    # clima
    (r"\b(clima|temperatura|chuva|chover|previsao do tempo|frio|calor)\b",
     r"\b(como|qual|vai|esta|ta|faz|amanha|hoje|agora|me diz|me fala)\b"),
    # novas funções
    (r"\b(rotinas?|lembretes?|agendamento|agenda)\b",
     r"\b(cria|criar|lista|listar|mostra|mostrar|quais|lembra|lembre|agenda|agendar|todo dia|toda semana)\b"),
    (r"\b(aprovacoes|aprovacao|notificacoes|notificacao|resumo do dia)\b",
     r"\b(lista|listar|mostra|mostrar|quais|veja|ver|me da|me mostra)\b"),
    (r"\b(desfazer|desfaz|undo)\b", r".*"),
    (r"\b(documentos|conhecimento|meus arquivos)\b",
     r"\b(busca|buscar|procura|procurar|encontra|encontrar|pesquisa|pesquisar)\b"),
    (r"\b(reuniao|transcricao)\b",
     r"\b(resume|resumir|notas|acoes|extrai|extrair|organiza|organizar)\b"),
    (r"\b(o que estou vendo|o que esta na tela|contexto da tela)\b", r".*"),
    # plataforma / widget / idioma / Code Studio / multiagentes / música
    (r"\b(widget|plataforma|code studio|multiagentes|multi-agentes|biblioteca de plugins|plugins?)\b",
     r"\b(abre|abra|abrir|oculta|oculte|ocultar|mostra|mostrar|ativa|ativar|desativa|desativar|instala|instale|instalar|cria|crie|criar|executa|executar|pausa|pausar|cancela|cancelar|como|onde)\b"),
    (r"\b(idioma|linguagem|language|ingles|portugues)\b",
     r"\b(troca|troque|trocar|muda|mudar|altera|alterar|switch|change|como)\b"),
    (r"\b(musica|spotify|deezer|youtube music)\b",
     r"\b(toca|toque|tocar|pausa|pausar|busca|buscar|procura|procurar|proxima|anterior|play)\b"),
    (r"\b(pdf|apresentacao|planilha|documento)\b",
     r"\b(gera|gere|gerar|cria|crie|criar|leia|ler|resume|resumir|exporta|exportar)\b"),
    # Criar um artefacto de software e tarefa real (executor escreve
    # ficheiros), nao conversa: "faca um landing page para venda de
    # celular" caia no chat sem streaming e morria no timeout de 120s
    # do modelo (evidencia 0.26.44). Perguntas de conhecimento
    # ("como fazer um site?") continuam conversa: sao filtradas antes.
    (r"\b(landing page|pagina web|site|website|aplicativo|app|programa|script|software)\b",
     r"\b(faz|faca|fazer|cria|crie|criar|monta|monte|montar|constroi|construa|construir|desenvolve|desenvolva|desenvolver|programa|programe|programar|gera|gere|gerar|build|make|create)\b"),
    (r"\b(diagnostico|suporte|modo leve|pc fraco)\b",
     r"\b(gera|gere|gerar|faz|faca|fazer|ativa|ative|ativar|abre|abrir|como)\b"),
    # planejador geral (chat/voz/telegram/widget: mesmo controle real)
    (r"\b(planejador|planner|plano|plan|tarefa longa|tarefa complexa|long task)\b",
     r"\b(pausa|pausar|pause|cancela|cancelar|cancel|retoma|retomar|continua|continuar|executa|executar|estado|status|orienta|orientar|interrompe|interromper|planeja|planejar|cria|criar)\b"),
)

_IMPERATIVE_STARTERS = re.compile(
    r"^(por favor,?\s*)?(myra,?\s*)?"
    r"(toca|toque|tocar|play|abra|abrir|abre|acessa|acesse|acessar|entre no|entra no|vai para|va para|visite|navegue|"
    r"clique|clica|clicar|digite|digita|digitar|pressiona|pressione|rola|role|fecha|feche|"
    r"pesquise|pesquisa|pesquisar|busque|busca|buscar|procure|procura|procurar|"
    r"veja|ver|mostra|mostre|mostrar|lista|liste|listar|leia|ler|"
    r"manda|mande|mandar|envia|envie|enviar|responde|responda|responder|"
    r"cria|crie|criar|escreve|escreva|escrever|salva|salve|salvar|anota|anote|anotar|"
    r"apaga|apague|apagar|deleta|delete|deletar|exclui|exclua|excluir|move|mova|mover|renomeia|renomear|"
    r"tira|tire|tirar|executa|execute|executar|roda|rode|rodar|resume|resuma|resumir|"
    r"transcreve|transcrever|foca|foque|focar|olha|olhe|olhar|lembra|lembre|guarda|guarde|"
    r"open|launch|visit|go to|navigate to|click|type|search|show|list|read|send|create|delete|run)\b"
)

_WEB_SEARCH = re.compile(
    r"\b(pesquisa|pesquise|pesquisar|busca|busque|buscar|procura|procure|procurar)\b.*"
    r"\b(na web|na internet|no google|online)\b"
    r"|\b(search the web|search google|look .* up online)\b"
)

_URL = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(com|com\.br|org|net|io|dev|app)\b")


def is_explicit_action(text) -> bool:
    """True quando a mensagem pede uma ação/função real da Myra.

    Preserva o comportamento antigo para perguntas de conhecimento
    ("Como funciona o Google?" -> conversa) e comandos de navegador,
    e amplia para todos os domínios com ferramenta registrada.
    """
    value = normalize(text)
    if not value:
        return False
    if is_capability_query(value):
        return False
    # Hora/data e clima são consultas a ferramenta, mesmo em forma de pergunta.
    if direct_intent(value) is not None:
        return True
    if _KNOWLEDGE_QUESTION.match(value):
        return False
    if _WEB_SEARCH.search(value):
        return True
    if _URL.search(value) and _has(value, r"\b(abre|abra|abrir|acessa|acesse|entra|entre|vai|visita|leia|ler|resume|resumir|transcreve)\b"):
        return True
    for domain, verb in _DOMAIN_RULES:
        if re.search(domain, value) and re.search(verb, value):
            return True
    # Clique/digitar/pressionar/rolar são ações de PC mesmo sem nomear
    # o domínio ("clicar em Entrar", "digita meu nome").
    if re.match(r"^(por favor,?\s*)?(myra,?\s*)?"
                r"(clique|clica|clicar|digite|digita|digitar|pressiona|"
                r"pressione|pressionar|rola|role|rolar|click|type|press)\b",
                value):
        return True
    if _IMPERATIVE_STARTERS.match(value):
        # Imperativo genérico só vira ação com objeto de domínio conhecido
        # ou alvo de navegador; "escreve um poema" continua conversa/criação.
        if _has(value, r"\b(google|github|gitlab|linkedin|instagram|facebook|reddit|twitter|site|pagina|website|browser|navegador|chrome|youtube|e-?mail|gmail|arquivo|pasta|nota|tela|janela|botao|campo|codigo|python|video|web|internet)\b"):
            return True
        # Nome de ficheiro com extensao e objeto de dominio: "criar x.txt"
        # / "escrever notas.md" pedem ferramenta de ficheiros. Sem isto
        # caiam em conversa e o LLM declarava sucesso sem executar nada
        # (finalizacao sem evidencia, auditoria Windows 2026-12-12).
        if _has(value, r"\b[\w.-]+\.(txt|md|py|js|ts|json|csv|html|css|xml|ya?ml|toml|ini|log|docx?|xlsx?|pptx?|pdf|png|jpe?g|gif|mp3|mp4|zip)\b"):
            return True
    return False


def _extract_after(value: str, markers) -> str:
    for marker in markers:
        idx = value.find(marker)
        if idx >= 0:
            rest = value[idx + len(marker):].strip(" :,-")
            if rest:
                return rest
    return ""


def direct_intent(text):
    """Intenção clara e segura -> (ferramenta, args) para o 1º passo.

    Só cobre pedidos inequívocos (leitura/consulta e ações simples com
    argumento explícito). O resto continua com o planner LLM.
    Retorna None quando não há certeza.
    """
    value = normalize(text)
    if not value or is_capability_query(value):
        return None

    # Planejador geral: pausar/cancelar/retomar/estado (chat, Hey Myra
    # e Telegram partilham este roteador; o widget usa POST /planner).
    if _has(value, r"\b(planejador|planner|plano|plan|tarefa longa|tarefa complexa|long task)\b"):
        for acao, padrao in (
                ("pause", r"\b(pausa|pausar|pause)\b"),
                ("cancel", r"\b(cancela|cancelar|cancel)\b"),
                ("execute", r"\b(retoma|retomar|continua|continuar|executa|executar|resume)\b"),
                ("interrupt", r"\b(interrompe|interromper|interrupt)\b"),
                ("state", r"\b(estado|status|como esta|progresso)\b")):
            if _has(value, padrao):
                return ("planner_control", {"acao": acao})

    # Navegação direta para sites conhecidos: pedidos simples como "abra o LinkedIn"
    # não devem depender do planner LLM decidir se chama uma ferramenta.
    sites = (
        (r"\b(linkedin)\b", "https://www.linkedin.com"),
        (r"\b(github)\b", "https://github.com"),
        (r"\b(youtube)\b", "https://www.youtube.com"),
        (r"\b(instagram)\b", "https://www.instagram.com"),
        (r"\b(facebook)\b", "https://www.facebook.com"),
        (r"\b(reddit)\b", "https://www.reddit.com"),
        (r"\b(twitter|x)\b", "https://x.com"),
    )
    if _has(value, r"\b(abra|abrir|abre|acessa|acesse|acessar|entre|entra|visite|visitar|navegue|navegar|open|launch|visit|go to)\b"):
        for padrao, url in sites:
            if _has(value, padrao):
                return ("browser_new_tab", {"url": url})

    # Hora / data
    if _has(value, r"\b(que horas sao|que hora e|qual a hora|qual e a hora|hora atual|horario atual|"
                   r"que dia e hoje|data de hoje|data e hora|what time is it|current time)\b"):
        return ("get_current_time", {})

    # Clima
    if _has(value, r"\b(clima|temperatura|vai chover|previsao do tempo|como esta o tempo|ta frio|esta frio|ta calor|esta calor)\b"):
        cidade = _extract_after(value, (" em ", " de ", " para "))
        cidade = re.split(r"\b(hoje|amanha|agora|por favor)\b", cidade)[0].strip(" ?.!")
        return ("get_weather", {"cidade": cidade.title()} if cidade else {})

    # E-mail: listar / buscar (enviar/responder/apagar ficam com o planner,
    # que confirma destinatário e conteúdo antes de agir)
    if _has(value, r"\b(e-?mails?|gmail|caixa de entrada|inbox)\b"):
        if _has(value, r"\b(busca|buscar|procura|procurar|encontra|encontrar)\b"):
            termo = _extract_after(value, (" sobre ", " de ", " por ", " com "))
            if termo:
                return ("email_search", {"termo": termo.strip(" ?.!" )})
        if _has(value, r"\b(veja|ver|lista|listar|mostra|mostrar|quais|quantos|chegaram|novos|recentes|ultimos|leia|ler|le|ve)\b") \
                and not _has(value, r"\b(manda|mandar|envia|enviar|responde|responder|apaga|apagar|exclui|excluir)\b"):
            return ("email_list", {"quantidade": 10})

    # Notas
    if _has(value, r"\b(minhas notas|ler notas|leia as notas|mostra as notas|quais notas|ver notas)\b"):
        return ("read_notes", {})
    if _has(value, r"^(salva|salve|guarda|guarde|anota|anote)\b.*\b(nota|anotacao)\b") or value.startswith("anota:"):
        texto = _extract_after(str(text), (":",)) or _extract_after(value, ("nota", "anotacao"))
        if texto:
            return ("save_note", {"texto": texto.strip()})

    # Arquivos: listar
    if _has(value, r"\b(lista|listar|mostra|mostrar|quais)\b.*\b(arquivos|pastas)\b"):
        return ("list_dir", {"caminho": "."})

    # Pergunta sobre a tela: captura + visão responde a pergunta
    # (não é só tirar print nem conversa sem enxergar).
    if _has(value, r"\b(o que (esta|tem|aparece|voce ve|voce esta vendo)|"
                   r"o que estou vendo|qual (o |e o )?(erro|texto|titulo|app|programa|site).{0,30}\btela\b|"
                   r"descreve (a |minha )?tela|olha (a |minha )?tela|veja (a |minha )?tela|"
                   r"leia (a |minha )?tela|what('s| is) on (my )?screen|describe (my )?screen)\b"):
        return ("screen_context", {"pergunta": str(text).strip()})
    # PC: screenshot / janelas
    if _has(value, r"\b(tira|tire|tirar|faz|faca|fazer)\b.*\b(print|screenshot|captura)\b") or value in {"screenshot", "print da tela"}:
        return ("pc_screenshot", {})
    if _has(value, r"\b(quais|lista|listar|mostra|mostrar)\b.*\bjanelas\b"):
        return ("pc_get_windows", {})
    if _has(value, r"\b(janela ativa|janela atual|qual janela)\b"):
        return ("pc_get_active_window", {})

    # YouTube: busca
    if "youtube" in value and _has(value, r"\b(busca|buscar|procura|procurar|pesquisa|pesquisar|lista|listar|mostra)\b") \
            and not _URL.search(value):
        query = _extract_after(value, (" sobre ", " de ", " por "))
        query = re.sub(r"\s+(no|na|em)\s+youtube\s*$", "", query).strip(" ?.!") if query else ""
        if query:
            return ("youtube_search", {"query": query})

    return None
