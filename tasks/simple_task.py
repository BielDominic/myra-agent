"""
FASE 24.1 — Loop de autonomia adaptativo.
FASE 26 — Ciclo autonomo: decide 1 passo -> executa -> observa -> verifica ->
recupera -> persiste. Permite pausar/retomar e sobrevive a reinicio.

Cada iteracao: LLM decide 1 passo -> executa -> observa -> verifica -> repete.
Integrado com o widget: notifica passo_atual, passo_num, historico.
"""
import json
from tasks.cancel_state import (definir_tarefa_corrente, esta_cancelada,
                               esta_pausada, resetar, resetar_pausa,
                               restaurar_tarefa_corrente)
from tasks import autonomy, steering, task_store, todo_list
from tasks import structured_memory
from tasks import intent_router
from tasks import identity as _identity
import re
import time
import unicodedata
import os
import urllib.request
from tasks import model_provider as _model_provider

def _ollama_url() -> str:
    # Engrenagem do plugin grava MYRA_OLLAMA_URL; chat/planner leem
    # na hora (nunca URL fixa ignorando a configuração do utilizador).
    base = (os.environ.get("MYRA_OLLAMA_URL")
            or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434")
    if "://" not in base:
        base = "http://" + base
    return base.replace("0.0.0.0", "127.0.0.1").rstrip("/") + "/api/generate"
MODELO_PLANNER = "qwen2.5:3b-instruct-q5_K_M"

FERRAMENTAS_DISPONIVEIS = {}
FERRAMENTAS_DESCRICOES = {}

MAX_PASSOS_PADRAO = 15
# O limite de erros consecutivos e maior que o de recuperacoes para que o
# motivo explicito da recuperacao (com o ultimo erro) seja sempre o que
# encerra a task, em vez de um contador generico.
MAX_ERROS_CONSECUTIVOS = autonomy.LIMITE_RECUPERACOES + 1
# 1a repetição idêntica: lembrete ao modelo (não executa, não aborta);
# repetir depois do lembrete aborta. Conceito: guard/repeat-tool-reminder
# do DeepSeek Harness (MIT), reimplementado — antes abortava logo.
MAX_REPETICOES_MESMA_ACAO = 1
TAMANHO_MAX_RESULTADO_HISTORICO = 2500
# Poda do histórico no prompt (conceito compaction-tool-result-pruner/
# spill do harness): args longos (ex.: o HTML inteiro de um write_file)
# NÃO são repetidos em cada decisão — era o que inchava o prompt até ao
# timeout em tarefas de código. Fica prévia + tamanho + hash.
TAMANHO_MAX_ARG_HISTORICO = 600
TAMANHO_MAX_HISTORICO_PROMPT = 8000
TAMANHO_MAX_CONTEXTO_SINTESE = 6000
MAX_FINALIZACOES_RECUSADAS = 2      # vezes que recusamos "finalizar" sem evidencia
MAX_RECUPERACOES = autonomy.LIMITE_RECUPERACOES
PASSOS_EXTRA_AO_RETOMAR = 5         # folga de passos ao retomar uma task pausada


# Referencia global injetada pelo agent.py no startup
_widget_set_injetado = None


def _widget_notify(**kwargs):
    """Notifica o widget (usa a funcao injetada pelo agent.py)."""
    global _widget_set_injetado
    if _widget_set_injetado is None:
        return
    try:
        _widget_set_injetado(**kwargs)
    except Exception as e:
        print(f"[WIDGET-NOTIFY] erro: {e}")


_COMPUTER_ACTIVITY_PREFIXES = ("browser_", "pc_", "vision_", "computer_", "mouse_", "keyboard_", "desktop_")
_COMPUTER_ACTIVITY_TOOLS = {
    "open_url", "read_page", "click_element", "type_text",
    "search_google", "search_google_visivel", "press_key",
}


def _is_computer_activity_tool(name: str) -> bool:
    """True somente para ferramentas que interagem com navegador/desktop."""
    tool = str(name or "").strip().lower()
    return tool in _COMPUTER_ACTIVITY_TOOLS or tool.startswith(_COMPUTER_ACTIVITY_PREFIXES)

# Ferramentas legadas que deixam de ser expostas ao planner quando
# a ferramenta equivalente do Browser Bridge estiver registrada.
# Isso altera somente o registro usado pelo planner; as rotas HTTP do agent.py
# permanecem intactas para clientes legados, incluindo clientes locais.
_FERRAMENTAS_LEGADAS_COM_BRIDGE = {
    "open_url": {"browser_new_tab", "browser_navigate_active_tab"},
    "read_page": {"browser_read_page", "browser_read_active_tab"},
    "click_element": {"browser_click_text"},
    "type_text": {"browser_type_text"},
    "search_google": {"browser_search_google", "browser_search_google_visivel"},
    "wait": {"browser_wait"},
}


def registrar_ferramenta(nome: str, fn, descricao: str = ""):
    # Se o Bridge já foi registrado antes de uma ferramenta legada, não a
    # reinsira no registro do planner.
    equivalentes = _FERRAMENTAS_LEGADAS_COM_BRIDGE.get(nome)
    if equivalentes and any(eq in FERRAMENTAS_DISPONIVEIS for eq in equivalentes):
        FERRAMENTAS_DISPONIVEIS.pop(nome, None)
        FERRAMENTAS_DESCRICOES.pop(nome, None)
        return

    FERRAMENTAS_DISPONIVEIS[nome] = fn
    if descricao:
        FERRAMENTAS_DESCRICOES[nome] = descricao

    # Quando uma ferramenta Bridge é registrada, retire apenas seu alias
    # legado do planner. Rotas HTTP não dependem deste dicionário.
    for legado, nomes_bridge in _FERRAMENTAS_LEGADAS_COM_BRIDGE.items():
        if nome in nomes_bridge:
            FERRAMENTAS_DISPONIVEIS.pop(legado, None)
            FERRAMENTAS_DESCRICOES.pop(legado, None)


def _llm(prompt: str, system: str = "", timeout: int = 120, format_json: bool = True) -> str:
    """Gera texto com Ollama (padrão) ou provider compatível configurado."""
    return _model_provider.generate(
        prompt,
        system=system,
        timeout=timeout,
        format_json=format_json,
        default_model=MODELO_PLANNER,
        ollama_url=_ollama_url(),
    )


def _llm_stream(prompt: str, system: str = "", timeout: int = 120,
                on_parcial=None) -> str:
    """Resposta em streaming: cada chunk vai para ``on_parcial``
    (texto acumulado) assim que chega — o widget mostra a primeira
    palavra sem esperar a resposta inteira. Sem callback, agrega."""
    partes = []
    for chunk in _model_provider.generate_stream(
            prompt, system=system, timeout=timeout,
            default_model=MODELO_PLANNER, ollama_url=_ollama_url()):
        partes.append(chunk)
        if on_parcial is not None:
            try:
                on_parcial("".join(partes))
            except Exception:
                pass  # UI nunca derruba a geração
    return "".join(partes)


def _llm_conversa_com_fallback(prompt: str, system: str = "",
                               timeout: int = 120, on_parcial=None) -> str:
    """Conversa direta (widget/tarefa) com fallback entre modelos.

    Erro/vazio ou recusa genérica a tema permitido tenta o próximo
    modelo local e avisa no texto. Provider remoto opt-in continua
    primeiro; os locais são o fallback. Só gera texto, sem ação.
    """
    from tasks import engines, local_models, model_index, user_data
    settings = user_data.load_settings() or {}
    try:
        models = local_models.detect(start_service=False)["models"]
        model_index.enrich(models, {})
        routed = model_index.route(
            models, prompt, mode=settings.get("model_mode") or "equilibrio",
            selected=settings.get("chat_model") or "",
            auto=settings.get("model_routing_auto", True))
        chain = list(routed["cadeia"])
        if not settings.get("model_fallback_enabled", False):
            chain = chain[:1]
        by_name = {m["name"]: m for m in models}
    except Exception:
        chain, by_name = [], {}
        routed = {"tarefa": "conversa", "modo": "equilibrio"}
    if not chain:
        chain = [MODELO_PLANNER]
    provider = str((_model_provider.runtime_config() or {}).get("provider")
                   or "ollama").strip().lower()
    remote_label = None
    if provider not in ("ollama", "local") and not settings.get("local_only"):
        remote_label = str((_model_provider.runtime_config() or {}).get("model")
                           or "modelo configurado")
        chain = [remote_label] + [name for name in chain if name != remote_label]
    if not settings.get("model_fallback_enabled", False):
        chain = chain[:1]
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": str(prompt)}]

    def call_stream(model):
        if remote_label and model == remote_label:
            return _model_provider.generate_stream(
                prompt, system=system, timeout=timeout,
                default_model=MODELO_PLANNER, ollama_url=_ollama_url())
        fonte = (by_name.get(model) or {}).get("fonte") or "ollama"
        engine = {"ollama": "ollama", "lmstudio": "lmstudio",
                  "gguf": "llamacpp"}.get(fonte, "ollama")
        return engines.chat_stream(engine, model, messages, timeout=timeout,
                                   config={"temperature": 0.2})

    partes = []
    for chunk in model_index.stream_with_fallback(
            call_stream, chain,
            lang=_identity.detect_language(prompt),
            task=routed.get("tarefa") or "conversa",
            mode=routed.get("modo") or "equilibrio"):
        partes.append(chunk)
        if on_parcial is not None:
            try:
                on_parcial("".join(partes))
            except Exception:
                pass
    return "".join(partes)


def _extrair_json(texto: str):
    try:
        return json.loads(texto)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", texto, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass
    inicio = texto.find("{")
    fim = texto.rfind("}")
    if inicio >= 0 and fim > inicio:
        try:
            return json.loads(texto[inicio:fim + 1])
        except Exception:
            pass
    return None


def _eh_pedido_hora_atual(objetivo: str) -> bool:
    """Reconhece pedidos curtos e explicitos pela hora/data atual em portugues."""
    texto = unicodedata.normalize("NFKD", str(objetivo or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-z0-9]+", " ", texto).strip()
    padroes = (
        "que horas sao",
        "que hora e",
        "qual a hora",
        "qual e a hora",
        "hora atual",
        "horario atual",
        "horas agora",
        "hora agora",
        "que dia e hoje",
        "data de hoje",
        "data e hora atual",
    )
    return any(padrao in texto for padrao in padroes)


def _formatar_resultado(res: dict) -> str:
    """Formata resultados do navegador priorizando texto e tabelas estruturadas."""
    partes = []
    if res.get("title"):
        partes.append(f"Title: {res['title']}")
    if res.get("url"):
        partes.append(f"URL: {res['url']}")
    if res.get("text"):
        partes.append(f"\nTexto visivel:\n{str(res['text'])[:2500]}")
    if res.get("tables"):
        partes.append("\n=== TABELAS ===")
        for i, tabela in enumerate(res["tables"][:3], 1):
            caption = tabela.get("caption") or f"tabela {i}"
            partes.append(f"\n--- {caption} ---")
            for row in tabela.get("rows", [])[:30]:
                celulas = [str(c).strip() for c in row if c is not None]
                if len(celulas) == 2:
                    partes.append(f"{celulas[0]}: {celulas[1]}")
                elif celulas:
                    partes.append(" | ".join(celulas))
    if res.get("links"):
        partes.append("\n=== LINKS ===")
        for link in res["links"][:10]:
            partes.append(f"{link.get('text', '')}: {link.get('href', '')}")
    if res.get("buttons"):
        partes.append(f"\nBotoes: {', '.join(str(b) for b in res['buttons'][:15])}")
    if res.get("inputs"):
        partes.append(f"\nCampos: {len(res['inputs'])} inputs")
    return "\n".join(partes)




def _adicionar_observacao_ao_historico_str(historico: list) -> str:
    """Versao melhorada de _formatar_historico que inclui observacao,
    verificacao do objetivo e recuperacoes tentadas (FASE 26)."""
    base = _formatar_historico(historico)
    extras = []
    for h in historico:
        obs = h.get("observacao")
        if obs and obs.get("status") == "ok":
            extras.append(
                f"  - Passo {h.get('passo')}: obs -> sucesso={obs.get('sucesso')} "
                f"objetivo_atingido={obs.get('objetivo_atingido')} "
                f"motivo={str(obs.get('motivo', ''))[:150]}"
            )
        ver = h.get("verificacao")
        if ver:
            extras.append(
                f"  - Passo {h.get('passo')}: verificacao -> atingido={ver.get('atingido')} "
                f"confianca={ver.get('confianca')} motivo={str(ver.get('motivo', ''))[:150]}"
            )
        rec = h.get("recuperacao")
        if rec:
            extras.append(
                f"  - Passo {h.get('passo')}: recuperacao -> recuperar={rec.get('recuperar')} "
                f"desistir={rec.get('desistir')} motivo={str(rec.get('motivo', ''))[:150]}"
            )
    if extras:
        base += "\n\nOBSERVACOES / VERIFICACOES:\n" + "\n".join(extras)
    return base

def _resumir_arg(valor, _profundidade=0):
    """Pré-visualização limitada de um arg para o prompt do planner."""
    if isinstance(valor, str) and len(valor) > TAMANHO_MAX_ARG_HISTORICO:
        import hashlib
        resumo = hashlib.sha256(valor.encode("utf-8")).hexdigest()[:8]
        return (valor[:300] + f"...[truncado: {len(valor)} caracteres, "
                f"sha256:{resumo}; o conteudo completo ja foi executado, "
                "nao o repita]")
    if isinstance(valor, dict) and _profundidade < 3:
        return {k: _resumir_arg(v, _profundidade + 1)
                for k, v in list(valor.items())[:20]}
    if isinstance(valor, (list, tuple)) and _profundidade < 3:
        return [_resumir_arg(v, _profundidade + 1) for v in list(valor)[:20]]
    return valor


def _formatar_historico(historico: list) -> str:
    if not historico:
        return "(nenhum passo executado ainda)"
    blocos = []
    for h in historico:
        linhas = []
        linhas.append(f"--- PASSO {h['passo']} ---")
        linhas.append(f"Ferramenta: {h['ferramenta']}")
        linhas.append("Args: " + json.dumps(
            _resumir_arg(h.get("args") or {}), ensure_ascii=False))
        if h["ok"]:
            res = h["resultado"]
            if isinstance(res, dict):
                if "tables" in res or "text" in res:
                    res_str = _formatar_resultado(res)
                elif any(chave not in {"status", "result"} for chave in res):
                    # Preserva metadados estruturados (ex.: title, url, count e results)
                    # para que a síntese não ignore evidências devolvidas pela ferramenta.
                    res_str = json.dumps(res, ensure_ascii=False)
                else:
                    res_str = res.get("result", json.dumps(res, ensure_ascii=False))
            else:
                res_str = str(res)
            if len(res_str) > TAMANHO_MAX_RESULTADO_HISTORICO:
                res_str = res_str[:TAMANHO_MAX_RESULTADO_HISTORICO] + "...(truncado)"
            linhas.append(f"Resultado: {res_str}")
        else:
            linhas.append(f"ERRO: {h['erro']}")
        linhas.append("")
        blocos.append(linhas)
    # Orçamento total: poda resultados antigos primeiro (os 3 passos mais
    # recentes ficam integrais) para o prompt não crescer sem limite.
    total = sum(len(linha) + 1 for bloco in blocos for linha in bloco)
    for bloco in blocos[:-3]:
        if total <= TAMANHO_MAX_HISTORICO_PROMPT:
            break
        for i, linha in enumerate(bloco):
            if linha.startswith("Resultado: ") and len(linha) > 320:
                podada = linha[:320] + "...(resultado antigo podado)"
                total -= len(linha) - len(podada)
                bloco[i] = podada
    return "\n".join(linha for bloco in blocos for linha in bloco)


# Latência do planner: o bloco com TODAS as ferramentas (107+
# descrições ≈ 2,6 mil tokens) ia em cada passo e, somado ao
# system prompt e às regras, estourava o num_ctx=4096 — truncagem
# e reprocessamento a cada decisão. Agora vão só as relevantes
# para o objetivo/histórico (máx. 28, descrição curta); a seleção
# é refeita a cada passo, por isso um passo seguinte de outro
# domínio volta a ver as ferramentas desse domínio.
_FERRAMENTAS_CORE = {
    "get_current_time", "get_weather", "todo_write", "read_file",
    "write_file", "edit_file", "list_dir", "glob_files",
    "search_in_files", "run_python", "save_note", "read_notes",
    "memory_search", "browser_new_tab", "browser_search_google",
    "browser_read_page", "web_search_structured", "email_list",
    "pc_screenshot", "screen_context", "gps_map",
}
_MAX_FERRAMENTAS_PROMPT = 28
_MAX_DESCRICAO_FERRAMENTA = 120


def _ferramentas_relevantes(objetivo, historico, nomes):
    """Subconjunto relevante de ``nomes`` para este passo do planner."""
    if len(nomes) <= _MAX_FERRAMENTAS_PROMPT:
        return list(nomes)
    texto = intent_router.normalize(objetivo or "")
    if historico:
        ultimo = historico[-1]
        texto += " " + intent_router.normalize(
            str(ultimo.get("ferramenta") or "") + " " +
            str(ultimo.get("resultado") or "")[:600])
    palavras = {w for w in re.split(r"[^a-z0-9]+", texto) if len(w) > 3}
    usadas = {str(h.get("ferramenta") or "") for h in (historico or [])}
    pontuadas = []
    for nome in nomes:
        descricao = intent_router.normalize(
            FERRAMENTAS_DESCRICOES.get(nome, ""))
        alvo = set(re.split(r"[^a-z0-9]+", nome + " " + descricao))
        pontos = len(palavras & alvo)
        if nome in _FERRAMENTAS_CORE:
            pontos += 2
        if nome in usadas:
            pontos += 5
        pontuadas.append((-pontos, nome))
    pontuadas.sort()
    escolhidas = {nome for _p, nome in pontuadas[:_MAX_FERRAMENTAS_PROMPT]}
    escolhidas |= (usadas & set(nomes))
    return sorted(escolhidas & set(nomes))

def _decidir_proximo_passo(
    objetivo: str,
    historico: list,
    diretriz_recuperacao: str = "",
    acoes_bloqueadas: list | None = None,
) -> dict:
    # Em pedidos de navegação, priorize o navegador Playwright local isolado.
    # Mantemos as ferramentas de pesquisa disponíveis para outros tipos de objetivo.
    # Latência: intenção clara e segura (hora, clima, e-mails,
    # notas, YouTube...) não precisa de uma chamada ao planner só
    # para ele escolher a ferramenta óbvia — antes o LLM era
    # chamado primeiro e o fallback determinístico só corrigia
    # decisões inválidas, ou seja, pagava-se a chamada sempre.
    if not historico and not diretriz_recuperacao and not acoes_bloqueadas:
        intencao = intent_router.direct_intent(objetivo)
        if intencao and intencao[0] in FERRAMENTAS_DISPONIVEIS:
            return {"acao": "chamar", "ferramenta": intencao[0],
                    "args": intencao[1],
                    "motivo": "intencao clara detectada; consultar a ferramenta real"}
    objetivo_lower = intent_router.normalize(objetivo)
    termos_navegacao = ("abre", "abra", "abrir", "navega", "visita", "acesse", "acessa", "vai para", "entre no site", "entre em", "no navegador", "chrome", "pesquise")
    eh_navegacao = any(t in objetivo_lower for t in termos_navegacao)
    ferramentas_ocultas_navegacao = {
        "web_search_structured", "youtube_search", "youtube_summarize",
        "youtube_ask", "youtube_transcript", "youtube_channel_latest",
        "search_google", "search_google_structured", "get_current_time",
    }
    # Se o objetivo e sobre ARQUIVO/local, esconde TODAS as ferramentas de browser.
    # Sem isto, o 3b chama browser_new_tab pra "pesquisar como criar arquivo".
    termos_arquivo = (
        "escreve", "escrever", "salvar arquivo", "criar arquivo", "criar pasta",
        "arquivo", "pasta", "diretorio", "ler arquivo", "apagar arquivo",
        "deletar arquivo", "mover arquivo", "renomear arquivo", "listar arquivos",
        "criar diretorio", "apagar pasta",
        "landing", "criar site", "criar pagina", "criar app",
        "site para", "pagina para", "fazer um site", "faca um site",
        "faca uma pagina", "fazer uma pagina",
    )
    eh_arquivo = any(t in objetivo_lower for t in termos_arquivo)
    ferramentas_ocultas_arquivo = {
        "browser_new_tab", "browser_search_google", "browser_search_google_visivel",
        "browser_navigate_active_tab", "browser_read_active_tab", "browser_read_page",
        "browser_scroll", "browser_click_text", "browser_close_tab",
        "browser_get_tabs", "browser_type_text", "browser_wait",
        "web_search_structured", "search_google_structured", "search_google",
    }
    # Conflito de domínios: nunca esconder o navegador se há navegação
    # explícita, nem esconder YouTube se o pedido é sobre YouTube.
    if eh_navegacao:
        eh_arquivo = False
    if "youtube" in objetivo_lower:
        ferramentas_ocultas_navegacao = ferramentas_ocultas_navegacao - {
            "youtube_search", "youtube_summarize", "youtube_ask",
            "youtube_transcript", "youtube_channel_latest"}
    nomes_prompt = sorted(
        nome for nome in FERRAMENTAS_DISPONIVEIS
        if not (eh_navegacao and nome in ferramentas_ocultas_navegacao)
        and not (eh_arquivo and nome in ferramentas_ocultas_arquivo)
    )
    nomes_prompt = _ferramentas_relevantes(objetivo, historico, nomes_prompt)
    if FERRAMENTAS_DESCRICOES:
        ferramentas_str = "\n".join(
            f"- {nome}: {str(FERRAMENTAS_DESCRICOES.get(nome, 'sem descricao'))[:_MAX_DESCRICAO_FERRAMENTA]}"
            for nome in nomes_prompt
        )
    else:
        ferramentas_str = ", ".join(nomes_prompt)

    historico_str = _adicionar_observacao_ao_historico_str(historico)

    system = (
        _identity.system_prompt(_identity.detect_language(objetivo), "planner") + " "
        "Voce e um agente autonomo que decide UM passo por vez. "
        "Olhe o objetivo e o historico, e escolha a MELHOR proxima acao. "
        "As ferramentas browser_* do registro MYRA operam no Playwright local isolado, nunca na sessão real do Chrome. "
        "Responda SEMPRE com JSON puro, sem texto antes ou depois."
    )

    # FASE 26 - bloco de recuperacao: diz explicitamente o que nao repetir.
    bloco_recuperacao = ""
    if diretriz_recuperacao:
        bloco_recuperacao = f"\nDIRETRIZ DE RECUPERACAO (obrigatoria para o proximo passo):\n{diretriz_recuperacao}\n"
    if acoes_bloqueadas:
        lista = "\n".join(f"- {assinatura}" for assinatura in acoes_bloqueadas)
        bloco_recuperacao += f"\nACOES BLOQUEADAS (nao repita nenhuma):\n{lista}\n"

    try:
        _memorias = structured_memory.context_for(objetivo, limit=3)
    except Exception:
        _memorias = []
    bloco_memoria = ""
    if _memorias:
        bloco_memoria = "\nMEMÓRIA ESTRUTURADA RELEVANTE:\n" + "\n".join(
            f"- [{m['kind']}] {m['title']}: {m['content']} (fonte: {m['source']})" for m in _memorias) + "\n"
    prompt = f"""OBJETIVO: {objetivo}
{bloco_memoria}
HISTORICO DE PASSOS JA EXECUTADOS:
{historico_str}
{bloco_recuperacao}
FERRAMENTAS DISPONIVEIS:
{ferramentas_str}

REGRA CRITICA ANTI-ALUCINACAO: o historico mostra apenas passos JA executados; se esta VAZIO, voce NAO chamou ferramenta nenhuma. NUNCA finalize dizendo que uma ferramenta retornou algo sem a ter chamado. Ex. ERRADO: finalizar com motivo 'get_current_time retornou a hora'; CERTO: chamar get_current_time.

REGRAS DE TEMA (prioridade maxima):
- HORA/DATA -> get_current_time(); CLIMA/TEMPERATURA/CHUVA -> get_weather(cidade="...")
- CRIAR/ESCREVER/SALVAR arquivo -> write_file(caminho, conteudo); LER/MOSTRAR -> read_file/list_dir; APAGAR -> delete_file(caminho)
- CRIAR SITE/PAGINA/LANDING/APP ou varios arquivos: PRIMEIRO todo_write com os passos (um em_progresso, atualize a cada arquivo); um write_file por arquivo (index.html, style.css, script.js separados quando fizer sentido) com conteudo completo; CORRIGIR arquivo ja criado -> edit_file(caminho, trecho_antigo, trecho_novo) exato e unico, NAO reescreva o arquivo inteiro; localizar -> glob_files(padrao); confira com read_file/glob_files antes de finalizar
- EXECUTAR/RODAR Python -> code_run(codigo) ou run_python(codigo); NOTAS -> save_note(texto)/read_notes()
- EMAIL/GMAIL -> email_list/email_read/email_send/email_search
- ABRIR SITE/NAVEGAR/PESQUISAR GOOGLE -> browser_new_tab(url)/browser_search_google(termo); ROLAR -> browser_scroll(direcao, quantidade); FECHAR aba -> browser_close_tab(tab_id)
- CLICAR/DIGITAR visualmente na tela -> vision_click(descricao)/vision_type(descricao, texto)
- Engenharia reversa autorizada JS/Electron -> rea_analyze_javascript(target) dentro de MYRA_REA_ALLOWED_ROOTS, so software proprio/autorizado, sem contornar permissoes nem instalar dependencias globais/instaladores
- Tema sem navegador: NAO use browser_*; tema sem arquivo: NAO use write_file/read_file

OUTRAS REGRAS:
- UMA ferramenta por vez (a mais especifica), ou finalize se o objetivo ja foi atingido.
- Leitura simples com sucesso (get_current_time, get_weather, read_notes, email_list, list_dir) = objetivo atingido: FINALIZE, nao chame de novo.
- Se o historico ja tem a informacao, FINALIZE; so com EVIDENCIA observavel nos resultados. Observacoes/verificacoes com falha: tente outra estrategia antes de finalizar.
- Erro no historico: MUDE DE ESTRATEGIA; nunca repita a mesma ferramenta com os mesmos argumentos (falhou 2x: ferramenta diferente ou finalize explicando o bloqueio).
- DIRETRIZ DE RECUPERACAO e obrigatoria; nunca repita ACAO BLOQUEADA. Observer com objetivo_atingido+sucesso true: pode finalizar.
- Preencher/digitar em pagina aberta: browser_type_text (leia a pagina antes se nao estiver claro); ler pagina: browser_read_active_tab/browser_read_page; links no resultado: browser_new_tab/browser_read_page.
- read_page_structured le o DOM; vision_locate/vision_click/vision_type olham os PIXELS (use vision_* para clicar em algo visual).

FORMATO DA RESPOSTA (JSON puro):

Para chamar ferramenta:
{{
  "acao": "chamar",
  "ferramenta": "nome_da_ferramenta",
  "args": {{"chave": "valor"}},
  "motivo": "por que esse passo"
}}

Para finalizar:
{{
  "acao": "finalizar",
  "motivo": "por que considerar concluido"
}}
"""

    texto = _llm(prompt, system)
    data = _extrair_json(texto)

    # Guarda de confiabilidade: pedidos diretos pela hora atual nao podem ser
    # encerrados sem executar a ferramenta que fornece o horario real.
    # O modelo continua sendo consultado normalmente; isto so corrige uma
    # decisao prematura/invalida antes do primeiro passo.
    if (
        not historico
        and "get_current_time" in FERRAMENTAS_DISPONIVEIS
        and _eh_pedido_hora_atual(objetivo)
        and (not isinstance(data, dict) or data.get("acao") != "chamar"
             or data.get("ferramenta") != "get_current_time")
    ):
        print("[TASK] fallback de intencao: pedido de hora -> get_current_time")
        return {
            "acao": "chamar",
            "ferramenta": "get_current_time",
            "args": {},
            "motivo": "pedido explicito pela hora atual; consultar a ferramenta de horario real",
        }

    # Fallback determinístico generalizado: intenção clara (e-mail, clima,
    # notas, arquivos, tela, YouTube...) não pode morrer porque o modelo 3B
    # finalizou sem chamar ferramenta, inventou ferramenta ou errou o JSON.
    if not historico:
        intencao = intent_router.direct_intent(objetivo)
        if intencao and intencao[0] in FERRAMENTAS_DISPONIVEIS:
            decisao_valida = (
                isinstance(data, dict) and data.get("acao") == "chamar"
                and data.get("ferramenta") in FERRAMENTAS_DISPONIVEIS
            )
            if not decisao_valida:
                print(f"[TASK] fallback de intencao: {objetivo!r} -> {intencao[0]}")
                return {"acao": "chamar", "ferramenta": intencao[0],
                        "args": intencao[1],
                        "motivo": "intencao clara detectada; consultar a ferramenta real"}

    if not data or "acao" not in data:
        print(f"[TASK] LLM nao retornou JSON valido. Texto cru: {texto[:200]}")
        return {"acao": "finalizar", "motivo": "erro ao decidir o próximo passo"}

    return data


# ============================================================
# OBSERVER - avalia se a acao anterior atingiu o objetivo
# ============================================================

FERRAMENTAS_OBSERVAVEIS = {
    # Visao / desktop
    "vision_click", "vision_type", "vision_locate",
    "pc_click", "pc_double_click", "pc_right_click",
    "pc_type_text", "pc_hotkey", "pc_press_key",
    # Browser
    "browser_click_text", "browser_type_text",
    "browser_navigate_active_tab", "browser_new_tab",
    "browser_search_google", "browser_search_google_visivel",
    # Email
    "email_send", "email_reply", "email_delete_by_search",
    "email_mark_read", "email_mark_unread", "email_move",
    # Arquivos
    "write_file", "edit_file", "delete_file", "move_file", "create_dir",
    # Codigo
    "code_run", "run_python",
}


def _deve_observar(ferramenta: str) -> bool:
    """Retorna True se a ferramenta muda estado (vale observar)."""
    return ferramenta in FERRAMENTAS_OBSERVAVEIS


# Ferramentas cujo sucesso é evidência determinística (resultado
# estruturado ok): observar com LLM+ screenshot era uma chamada
# sequencial extra por passo sem informação nova. Só ações
# visuais/de navegador/PC precisam do observer.
_FERRAMENTAS_EVIDENCIA_DETERMINISTICA = {
    "write_file", "edit_file", "delete_file", "move_file",
    "create_dir", "code_run", "run_python", "email_send",
    "email_reply", "email_delete", "email_delete_by_search",
    "email_mark_read", "email_mark_unread", "email_move",
}


def _observar(objetivo: str, ferramenta: str, args: dict, resultado, erro) -> dict | None:
    """Chama o observer. Retorna None se der erro ou nao precisar observar."""
    if not _deve_observar(ferramenta):
        return None
    if ferramenta in _FERRAMENTAS_EVIDENCIA_DETERMINISTICA and not erro:
        if not (isinstance(resultado, dict)
                and str(resultado.get("status") or "").lower() in _STATUS_FALHA):
            return {"status": "ok", "sucesso": True,
                    "objetivo_atingido": None,
                    "motivo": f"{ferramenta} retornou sucesso (evidência determinística)",
                    "proximo_passo_sugerido": ""}
    try:
        from computer.observer import observar
        obs = observar(objetivo, {
            "ferramenta": ferramenta,
            "args": args,
            "resultado": resultado,
            "erro": erro,
        })
        if obs.get("status") == "ok":
            return obs
    except Exception as e:
        print(f"[OBSERVER] erro: {e}")
    return None


# Ferramentas seguras para repetir automaticamente (leitura/idempotentes).
# Ações que mudam estado (enviar e-mail, apagar, clicar, digitar...) NUNCA
# são repetidas: se a resposta se perdeu, repetir duplicaria a ação.
_FERRAMENTAS_NAO_REPETIVEIS = {
    "email_send", "email_reply", "email_delete", "email_delete_by_search",
    "email_mark_read", "email_mark_unread", "email_move", "write_file",
    "edit_file",
    "delete_file", "move_file", "create_dir", "save_note", "memory_remember",
    "pc_click", "pc_double_click", "pc_right_click", "pc_type_text",
    "pc_press_key", "pc_hotkey", "pc_move_mouse", "pc_scroll",
    "pc_focus_window", "pc_remove_chat", "pc_remove_chats_by_search",
    "pc_remove_all_chats", "pc_rename_chat", "browser_click_text",
    "browser_type_text", "browser_navigate_active_tab", "browser_new_tab",
    "browser_close_tab", "browser_scroll", "vision_click", "vision_type",
    "click_by_description", "code_run", "run_python", "code_run_file",
    "youtube_save", "telegram_start", "telegram_stop",
}
_FERRAMENTAS_REPETIVEIS = {
    "get_current_time", "get_weather", "glob_files",
    "email_list", "email_read",
    "email_search", "list_dir", "read_file", "read_notes", "search_in_files",
    "pc_screenshot", "pc_get_windows", "pc_get_active_window", "pc_get_chats",
    "browser_get_tabs", "browser_read_active_tab", "browser_read_page",
    "read_page", "read_page_structured", "get_current_url",
    "search_google", "search_google_structured", "web_search",
    "web_search_structured", "youtube_search", "youtube_channel_latest",
    "youtube_transcript", "youtube_list", "youtube_read",
    "memory_search", "telegram_status", "rea_status", "vision_locate",
    "see", "browser_wait", "responder",
}

_STATUS_FALHA = {"erro", "bloqueado", "aviso", "aguardando"}


def _resultado_falhou(resultado) -> str | None:
    """Mensagem de falha ou None. Status não-ok não é sucesso."""
    if not isinstance(resultado, dict):
        return None
    status = str(resultado.get("status") or "").lower()
    if status in _STATUS_FALHA:
        if resultado.get("result") is not None:
            return resultado["result"]
        return resultado.get("erro") or "erro desconhecido"
    if resultado.get("encontrado") is False:
        return str(resultado.get("result") or "elemento não encontrado")
    return None


_SINONIMOS_ARGS = {
    "query": ("termo", "busca", "search", "q"),
    "termo": ("query", "busca", "search", "q"),
    "texto": ("text", "conteudo", "content"),
    "text": ("texto", "conteudo", "content"),
    "caminho": ("path", "arquivo", "file", "nome"),
    "trecho_antigo": ("old_text", "antigo", "buscar", "trecho"),
    "trecho_novo": ("new_text", "novo", "substituir_por"),
    "padrao": ("pattern", "glob", "mascara"),
    "itens": ("items", "tarefas", "lista", "todos"),
    "descricao": ("description", "elemento", "alvo", "text", "texto"),
    "url": ("link", "endereco", "site"),
    "cidade": ("city", "local"),
    "codigo": ("code", "script"),
    "para": ("destinatario", "to", "email"),
    "assunto": ("subject", "titulo"),
    "corpo": ("body", "mensagem", "conteudo", "texto"),
}


def _sanitizar_args(fn, args: dict) -> dict:
    """Remove/renomeia kwargs que o LLM inventou (TypeError evitável)."""
    import inspect
    if not isinstance(args, dict):
        return {}
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return dict(args)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return dict(args)
    limpos = {k: v for k, v in args.items() if k in params}
    for nome in params:
        if nome in limpos:
            continue
        for sinonimo in _SINONIMOS_ARGS.get(nome, ()):
            if sinonimo in args:
                limpos[nome] = args[sinonimo]
                break
    return limpos

def _executar_passo(ferramenta: str, args: dict, tentativas: int = 2) -> dict:
    if ferramenta not in FERRAMENTAS_DISPONIVEIS:
        return {"ok": False, "resultado": None, "erro": f"ferramenta desconhecida: {ferramenta}"}

    fn = FERRAMENTAS_DISPONIVEIS[ferramenta]
    args = _sanitizar_args(fn, args)
    if tentativas is None or int(tentativas) <= 0:
        return {"ok": False, "resultado": None, "erro": None}
    if ferramenta in _FERRAMENTAS_NAO_REPETIVEIS:
        tentativas = 1
    ultimo_erro = None
    ultimo_resultado = None

    for tentativa in range(1, tentativas + 1):
        try:
            print(f"[TASK] executando {ferramenta}({list(args.keys())}) tentativa {tentativa}")
            resultado = fn(**args)
            ultimo_resultado = resultado
            falha = _resultado_falhou(resultado)
            if falha is not None:
                ultimo_erro = falha
                print(f"[TASK] {ferramenta} retornou falha: {str(ultimo_erro)[:120]}")
                time.sleep(1)
                continue
            return {"ok": True, "resultado": resultado, "erro": None}

        except Exception as e:
            ultimo_erro = f"{type(e).__name__}: {e}"
            print(f"[TASK] {ferramenta} exception: {ultimo_erro}")
            time.sleep(1)

    return {"ok": False, "resultado": None, "erro": ultimo_erro}


_FERRAMENTAS_SINTESE_DIRETA = {
    "get_current_time", "get_weather", "read_notes", "list_dir",
    "get_current_url", "pc_get_windows", "pc_get_active_window",
}


def _sintetizar(objetivo: str, historico: list, on_parcial=None) -> str:
    # Latência: um único passo de leitura simples com resultado
    # curto já É a resposta; sintetizar era outra chamada completa
    # ao modelo para reescrever a hora/clima/lista.
    if len(historico or []) == 1 and historico[0].get("ok") \
            and historico[0].get("ferramenta") in _FERRAMENTAS_SINTESE_DIRETA:
        resultado = historico[0].get("resultado")
        texto = (resultado.get("result") if isinstance(resultado, dict)
                 else resultado)
        if isinstance(texto, str) and texto.strip() and len(texto) <= 1500:
            return texto.strip()
    if not historico:
        return "Não foi executada nenhuma ferramenta, então não considero o pedido concluído. Tente de novo."
    contexto = _formatar_historico(historico)
    prompt = (
        f"OBJETIVO: {objetivo}\n\n"
        f"HISTORICO DE EXECUCAO:\n{contexto[:TAMANHO_MAX_CONTEXTO_SINTESE]}\n\n"
        f"Com base APENAS nos resultados acima, responda o objetivo no idioma do objetivo, "
        f"de forma clara e direta. Se os resultados nao tiverem a informacao, "
        f"diga exatamente o que conseguiu e o que nao conseguiu. "
        f"IMPORTANTE: resuma APENAS o que o objetivo pediu. NAO invente requisitos que nao estao no objetivo. "
        f"procure tambem nas TABELAS listadas no historico, nao apenas no texto corrido. "
        f"Dados estruturados costumam estar em tabelas ou listas."
    )
    try:
        return _llm_stream(
            prompt,
            _identity.system_prompt(_identity.detect_language(objetivo), "planner"),
            on_parcial=on_parcial,
        )
    except Exception as e:
        # Fallback deterministico: preserva os resultados obtidos mesmo se o LLM falhar.
        partes = []
        for h in historico:
            ferramenta = h.get("ferramenta", "ferramenta")
            if h.get("ok"):
                resultado = h.get("resultado")
                if isinstance(resultado, dict):
                    resultado = resultado.get("result", json.dumps(resultado, ensure_ascii=False))
                if resultado not in (None, ""):
                    partes.append(f"{ferramenta}: {str(resultado)[:1200]}")
            else:
                partes.append(f"{ferramenta}: falhou — {h.get('erro') or 'erro sem detalhes'}")
        if partes:
            return "Não consegui gerar uma síntese pelo modelo. Resultados obtidos:\n" + "\n".join(partes)
        return f"Não foi possível concluir a tarefa nem gerar uma síntese ({type(e).__name__}: {e})."


def _resposta(status: str, objetivo: str, historico: list, task_id: str | None = None, **extra) -> dict:
    """Monta a resposta padrao de uma task (mesmo formato de antes + task_id)."""
    dados = {
        "status": status,
        "objetivo": objetivo,
        "task_id": task_id,
        "plano": [{"ferramenta": h.get("ferramenta"), "args": h.get("args")} for h in historico],
        "historico": historico,
        "resultado_final": None,
        "erro": None,
    }
    dados.update(extra)
    return dados


def _persistir(task_id: str | None, **kwargs) -> None:
    """Salva o estado da task no SQLite. Nunca derruba a execucao da task."""
    if not task_id:
        return
    try:
        task_store.salvar_task(task_id, **kwargs)
    except Exception as e:
        print(f"[STORE] erro ao salvar task {task_id}: {e}")


def _evento(task_id: str | None, tipo: str, detalhe: str = "", passo: int | None = None) -> None:
    if not task_id:
        return
    try:
        task_store.registrar_evento(task_id, tipo, detalhe=detalhe, passo=passo)
    except Exception as e:
        print(f"[STORE] erro ao registrar evento: {e}")


def _bloquear_acao(acoes_bloqueadas: list, assinaturas: list) -> None:
    for assinatura in assinaturas or []:
        if assinatura not in acoes_bloqueadas:
            acoes_bloqueadas.append(assinatura)


def _executar_task_impl(
    objetivo: str,
    max_passos: int = MAX_PASSOS_PADRAO,
    task_id: str | None = None,
    historico: list | None = None,
    passo_inicial: int = 1,
    persistir: bool = True,
    origem: str = "sistema",
    on_parcial=None,
) -> dict:
    """Loop adaptativo completo: decide -> executa -> observa -> verifica ->
    recupera -> persiste.

    Args:
        objetivo: objetivo da task.
        max_passos: limite de passos desta execucao.
        task_id: id de uma task existente (retomada). Se None, cria uma nova.
        historico: historico ja executado (usado ao retomar).
        passo_inicial: numero do proximo passo ao retomar.
        persistir: desliga a persistencia (usado em testes/execucoes avulsas).
    """
    print(f"[TASK] iniciando (adaptativo): {objetivo}")
    _ident = _identity.identity_answer(objetivo)
    if _ident:
        return _resposta("ok", objetivo, [], task_id, resultado_final=_ident)

    # Conversa simples (saudação, pergunta de conhecimento, criação de
    # texto) NÃO é tarefa de ferramenta: responde direto pelo modelo,
    # sem planner e sem exigir ferramenta. Só ação explícita entra no
    # loop de ferramentas. Retomada com histórico continua no planner.
    if not historico and not esta_cancelada() and not esta_pausada() \
            and not intent_router.is_explicit_action(objetivo):
        try:
            resposta = _llm_conversa_com_fallback(
                str(objetivo),
                _identity.system_prompt(_identity.detect_language(objetivo), "chat"),
                on_parcial=on_parcial,
            ).strip()
        except Exception as e:
            return _resposta(
                "falhou", objetivo, [], task_id,
                erro=(f"Não consegui responder agora: o modelo local não respondeu "
                      f"({type(e).__name__}: {e}). Confira se o Ollama está aberto "
                      f"e tente de novo."),
            )
        if not resposta:
            return _resposta(
                "falhou", objetivo, [], task_id,
                erro="Não consegui responder agora: o modelo local devolveu uma resposta vazia. Tente de novo.",
            )
        return _resposta("ok", objetivo, [], task_id, resultado_final=resposta)

    if not FERRAMENTAS_DISPONIVEIS:
        return _resposta("erro", objetivo, [], task_id, erro="Nenhuma ferramenta registrada.")

    historico = list(historico or [])
    erros_consecutivos = 0
    acoes_repetidas = {}
    repeticoes_avisadas = set()
    todo_list.restaurar_de_historico(historico, chave=task_id)
    acoes_bloqueadas: list = []
    recuperacoes_usadas = 0
    finalizacoes_recusadas = 0
    diretriz_recuperacao = ""
    motivo_encerramento = ""
    erro_encerramento = ""

    # Reconstroi o estado do ciclo a partir do historico retomado: guarda
    # anti-repeticao, acoes bloqueadas pela recuperacao e recuperacoes usadas.
    # Sem isto, retomar uma task perderia o contexto de recuperacao (FASE 26).
    for h in historico:
        chave_antiga = autonomy.assinatura_acao(h.get("ferramenta", ""), h.get("args"))
        acoes_repetidas[chave_antiga] = acoes_repetidas.get(chave_antiga, 0) + 1
        rec = h.get("recuperacao")
        if isinstance(rec, dict):
            _bloquear_acao(acoes_bloqueadas, rec.get("acoes_bloqueadas"))
            if rec.get("recuperar"):
                recuperacoes_usadas += 1

    # Cria (ou reaproveita) o registo persistido da task.
    if persistir and not task_id:
        try:
            registo = task_store.criar_task(objetivo, max_passos=max_passos,
                                            origem=origem)
            task_id = registo["task_id"]
            _evento(task_id, "inicio", f"objetivo: {objetivo[:300]}")
        except Exception as e:
            print(f"[STORE] nao foi possivel persistir a task: {e}")
            task_id = None
    elif persistir and task_id:
        _persistir(task_id, estado=task_store.ESTADO_EM_EXECUCAO)

    # Publica o ID persistido no widget para que pausar/retomar use o registro certo.
    # O ID tempor?rio criado por /task_simple n?o ? o task_id do SQLite.
    definir_tarefa_corrente(task_id)
    _widget_notify(task_id=task_id, passo_total=max_passos, state="running",
                   fase="planejando", origem=origem, objetivo=objetivo,
                   computer_activity=False)

    for passo_num in range(passo_inicial, max_passos + 1):
        # Checa cancelamento antes de cada passo
        if esta_cancelada():
            print("[TASK] cancelada pelo usuario - abortando")
            _widget_notify(task_id=task_id, fase="cancelada", state="idle")
            _persistir(task_id, estado=task_store.ESTADO_CANCELADO, terminado=True)
            _evento(task_id, "cancelada", "cancelada pelo usuario", passo=passo_num)
            return _resposta("cancelado", objetivo, historico, task_id)

        # FASE 26 - pausa: guarda o estado e devolve o controle sem perder contexto
        if esta_pausada():
            print("[TASK] pausada pelo usuario - estado persistido")
            _widget_notify(task_id=task_id, passo_atual="PAUSADO", fase="pausada", state="running")
            _persistir(task_id, estado=task_store.ESTADO_PAUSADO, passo_atual=len(historico))
            _evento(task_id, "pausada", "pausa solicitada pelo usuario", passo=passo_num)
            return _resposta(
                "pausado", objetivo, historico, task_id,
                erro=None,
                passo_atual=len(historico),
            )

        print(f"\n[TASK] === PASSO {passo_num}/{max_passos} ===")

        # Notifica o widget: novo passo
        _widget_notify(
            task_id=task_id, fase="planejando",
            passo_num=passo_num,
            historico=[{"ferramenta": h["ferramenta"], "ok": h.get("ok")} for h in historico],
            computer_activity=False,
        )

        if esta_cancelada():
            print("[TASK] cancelada antes de decidir")
            _widget_notify(task_id=task_id, fase="cancelada", state="idle")
            _persistir(task_id, estado=task_store.ESTADO_CANCELADO, terminado=True)
            _evento(task_id, "cancelada", "cancelada antes de decidir", passo=passo_num)
            return _resposta("cancelado", objetivo, historico, task_id)

        # Steering em tempo real: correcao do usuario sem parar a tarefa.
        _diretriz_steering = steering.diretriz(task_id) if task_id else ""
        if _diretriz_steering:
            historico.append({
                "passo": passo_num, "ferramenta": "orientacao_usuario",
                "args": {}, "motivo": _diretriz_steering[:500], "ok": True,
                "resultado": "orientacao aplicada ao rumo da tarefa",
                "erro": None, "timestamp": time.time(),
            })
            _evento(task_id, "orientacao_aplicada",
                    _diretriz_steering[:300], passo=passo_num)
            diretriz_recuperacao = (
                (diretriz_recuperacao + "\n" + _diretriz_steering).strip())
        try:
            decisao = _decidir_proximo_passo(
                objetivo,
                historico,
                diretriz_recuperacao=diretriz_recuperacao,
                acoes_bloqueadas=acoes_bloqueadas,
            )
        except Exception as e:
            print(f"[TASK] Erro ao decidir: {e}")
            motivo_encerramento = f"erro ao decidir o proximo passo: {type(e).__name__}: {e}"
            break

        acao = decisao.get("acao", "")

        # Compatibilidade com chamadas de ferramenta emitidas diretamente pelo LLM
        # (ex.: {"acao":"browser_read_active_tab","args":[]}), além do formato
        # canônico {"acao":"chamar","ferramenta":"...","args":{...}}.
        if acao in FERRAMENTAS_DISPONIVEIS:
            decisao = {
                **decisao,
                "ferramenta": acao,
                "acao": "chamar",
            }
            acao = "chamar"

        if acao == "finalizar":
            motivo_final = str(decisao.get("motivo", ""))[:200]
            verificacao = autonomy.verificar(objetivo, historico)
            if historico:
                historico[-1]["verificacao"] = verificacao

            # FASE 26 - nao aceita "finalizar" quando existe evidencia forte de falha.
            evidencia_de_falha = (
                verificacao.get("atingido") is False
                and verificacao.get("confianca") == "alta"
                and bool(historico)
            )
            if evidencia_de_falha and finalizacoes_recusadas < MAX_FINALIZACOES_RECUSADAS:
                finalizacoes_recusadas += 1
                ultimo = historico[-1]
                rec = autonomy.recuperar(
                    ultimo.get("ferramenta", ""),
                    ultimo.get("args", {}),
                    ultimo.get("erro") or verificacao.get("motivo"),
                    historico,
                    recuperacoes_usadas=recuperacoes_usadas,
                )
                recuperacoes_usadas += 1
                ultimo["recuperacao"] = rec
                _bloquear_acao(acoes_bloqueadas, rec.get("acoes_bloqueadas"))
                _persistir(task_id, historico=historico, passo_atual=len(historico))
                _evento(
                    task_id, "finalizacao_recusada",
                    f"{verificacao.get('motivo')} | {rec.get('motivo')}", passo=passo_num,
                )
                print(f"[VERIFICAR] finalizacao recusada: {verificacao.get('motivo')}")
                if rec.get("desistir"):
                    erro_encerramento = rec.get("motivo", "recuperacao esgotada")
                    break
                diretriz_recuperacao = rec.get("diretriz", "")
                continue

            if evidencia_de_falha:
                # O planner insiste em declarar sucesso, mas a evidencia observada
                # diz o contrario: encerra como falha em vez de mentir sucesso.
                erro_encerramento = (
                    "o planner declarou o objetivo concluido, mas a evidencia observada "
                    f"indica falha: {verificacao.get('motivo')}"
                )
                _evento(task_id, "sucesso_sem_evidencia", erro_encerramento, passo=passo_num)
                print(f"[VERIFICAR] encerrando sem sucesso: {erro_encerramento}")
                break

            if not historico:
                # Ação pedida e nenhuma ferramenta executada: isto NÃO é
                # conclusão. Erro honesto, com acentos, sem "reformule".
                erro_encerramento = (
                    "Não consegui executar esse pedido: nenhuma ferramenta foi "
                    "acionada. Tente de novo; se continuar, confira se o modelo "
                    "local está respondendo."
                )
                _evento(task_id, "sem_ferramenta", erro_encerramento, passo=passo_num)
                break
            print(f"[TASK] LLM decidiu finalizar: {motivo_final}")
            motivo_encerramento = motivo_final
            break

        if acao == "chamar":
            ferramenta = decisao.get("ferramenta", "")
            args = decisao.get("args", {}) or {}
            motivo = decisao.get("motivo", "")

            # Alguns modelos retornam argumentos posicionais como lista. Converte
            # para kwargs usando a assinatura registrada da ferramenta.
            if isinstance(args, list):
                import inspect
                parametros = [
                    p for p in inspect.signature(FERRAMENTAS_DISPONIVEIS[ferramenta]).parameters.values()
                    if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                    and p.default is inspect.Parameter.empty
                ] if ferramenta in FERRAMENTAS_DISPONIVEIS else []
                args = {p.name: valor for p, valor in zip(parametros, args)}
            elif not isinstance(args, dict):
                args = {}

            if esta_cancelada():
                print("[TASK] cancelada antes de executar ferramenta")
                _widget_notify(task_id=task_id, fase="cancelada", state="idle")
                _persistir(task_id, estado=task_store.ESTADO_CANCELADO, terminado=True)
                _evento(task_id, "cancelada", "cancelada antes de executar", passo=passo_num)
                return _resposta("cancelado", objetivo, historico, task_id)

            if esta_pausada():
                print("[TASK] pausada antes de executar ferramenta")
                _widget_notify(task_id=task_id, passo_atual="PAUSADO", fase="pausada", state="running")
                _persistir(task_id, estado=task_store.ESTADO_PAUSADO, passo_atual=len(historico))
                _evento(task_id, "pausada", "pausa antes de executar", passo=passo_num)
                return _resposta("pausado", objetivo, historico, task_id, passo_atual=len(historico))

            if ferramenta not in FERRAMENTAS_DISPONIVEIS:
                print(f"[TASK] ferramenta invalida: {ferramenta}")
                erros_consecutivos += 1
                historico.append({
                    "passo": passo_num,
                    "ferramenta": ferramenta,
                    "args": args,
                    "motivo": motivo,
                    "ok": False,
                    "resultado": None,
                    "erro": f"ferramenta desconhecida: {ferramenta}",
                    "timestamp": time.time(),
                })
                _persistir(task_id, historico=historico, passo_atual=passo_num)
                if erros_consecutivos >= MAX_ERROS_CONSECUTIVOS:
                    print("[TASK] muitos erros consecutivos. Abortando.")
                    erro_encerramento = f"{erros_consecutivos} erros consecutivos (ferramenta desconhecida)"
                    break
                continue

            chave = autonomy.assinatura_acao(ferramenta, args)
            acoes_repetidas[chave] = acoes_repetidas.get(chave, 0) + 1

            # FASE 26 - guarda de recuperacao: nunca reexecuta uma acao ja bloqueada
            # (verificado antes do guarda de repeticao para dar um motivo explicito).
            if chave in acoes_bloqueadas:
                print(f"[RECUPERAR] acao bloqueada recusada: {chave}")
                erros_consecutivos += 1
                historico.append({
                    "passo": passo_num,
                    "ferramenta": ferramenta,
                    "args": args,
                    "motivo": motivo,
                    "ok": False,
                    "resultado": None,
                    "erro": "acao bloqueada apos falhas repetidas (recuperacao)",
                    "timestamp": time.time(),
                })
                _evento(task_id, "acao_bloqueada", chave, passo=passo_num)
                _persistir(task_id, historico=historico, passo_atual=passo_num)
                if erros_consecutivos >= MAX_ERROS_CONSECUTIVOS:
                    erro_encerramento = (
                        f"o planner insistiu em acoes bloqueadas apos falhas; "
                        f"ultima acao recusada: {chave}"
                    )
                    break
                continue

            if acoes_repetidas[chave] > MAX_REPETICOES_MESMA_ACAO:
                if chave not in repeticoes_avisadas:
                    # Lembrete antes de abortar: não executa a repetição,
                    # diz ao modelo para mudar de abordagem ou finalizar.
                    repeticoes_avisadas.add(chave)
                    lembrete = (
                        f"Você repetiu a mesma chamada ({ferramenta} com os "
                        "mesmos argumentos) e ela NÃO foi executada de novo. "
                        "Mude de abordagem: use outra ferramenta/argumentos "
                        "(ex.: edit_file em vez de reescrever, glob_files/"
                        "read_file para verificar) ou finalize se o objetivo "
                        "já foi atingido. Repetir outra vez encerra a tarefa.")
                    historico.append({
                        "passo": passo_num, "ferramenta": ferramenta,
                        "args": args, "motivo": motivo, "ok": False,
                        "resultado": None,
                        "erro": "repeticao detectada: chamada identica nao "
                                "executada (lembrete anti-repeticao)",
                        "timestamp": time.time(),
                    })
                    diretriz_recuperacao = lembrete
                    _evento(task_id, "repeticao_avisada", chave, passo=passo_num)
                    _persistir(task_id, historico=historico, passo_atual=passo_num)
                    continue
                print(f"[TASK] Acao repetida {acoes_repetidas[chave]}x. Abortando.")
                erro_encerramento = (
                    f"acao repetida {acoes_repetidas[chave]}x sem progresso: {chave}"
                )
                break

            # Notifica o widget: qual ferramenta ta rodando AGORA
            _widget_notify(task_id=task_id, passo_atual=ferramenta, ferramenta=ferramenta,
                           fase="executando", passo_num=passo_num, state="running",
                           computer_activity=_is_computer_activity_tool(ferramenta))

            r = _executar_passo(ferramenta, args)
            _res = r.get("resultado") if isinstance(r.get("resultado"), dict) else {}
            if str(_res.get("status") or "").lower() == "aguardando":
                _widget_notify(task_id=task_id, fase="aguardando_aprovacao",
                               pergunta=str(_res.get("result") or "Aguardando sua aprovação"),
                               state="question")
            elif str(_res.get("status") or "").lower() in ("pergunta", "question"):
                _widget_notify(task_id=task_id, fase="aguardando_resposta",
                               pergunta=str(_res.get("pergunta") or _res.get("result") or ""),
                               state="question")

            # FASE 26 - observar o resultado (se a ferramenta muda estado)
            observacao = _observar(objetivo, ferramenta, args, r["resultado"], r["erro"])
            _widget_notify(task_id=task_id, computer_activity=False)
            if observacao:
                print(f"[OBSERVER] sucesso={observacao.get('sucesso')} "
                      f"objetivo_atingido={observacao.get('objetivo_atingido')} "
                      f"motivo={str(observacao.get('motivo', ''))[:80]}")

            entrada = {
                "passo": passo_num,
                "ferramenta": ferramenta,
                "args": args,
                "motivo": motivo,
                "ok": r["ok"],
                "resultado": r["resultado"],
                "erro": r["erro"],
                "observacao": observacao,
                "timestamp": time.time(),
            }
            historico.append(entrada)

            # FASE 26 - verificar o objetivo com evidencia observavel
            verificacao = autonomy.verificar(objetivo, historico, observacao)
            entrada["verificacao"] = verificacao
            print(f"[VERIFICAR] atingido={verificacao.get('atingido')} "
                  f"confianca={verificacao.get('confianca')} "
                  f"motivo={str(verificacao.get('motivo', ''))[:100]}")

            # FASE 26 - recuperar de falhas com nova estrategia e limite explicito
            if not r["ok"]:
                rec = autonomy.recuperar(
                    ferramenta,
                    args,
                    r["erro"],
                    historico,
                    recuperacoes_usadas=recuperacoes_usadas,
                )
                recuperacoes_usadas += 1
                entrada["recuperacao"] = rec
                _bloquear_acao(acoes_bloqueadas, rec.get("acoes_bloqueadas"))
                _evento(task_id, "recuperacao", rec.get("motivo", ""), passo=passo_num)
                print(f"[RECUPERAR] desistir={rec.get('desistir')} "
                      f"motivo={str(rec.get('motivo', ''))[:100]}")
                if rec.get("desistir"):
                    erro_encerramento = rec.get("motivo", "recuperacao esgotada")
                    _persistir(task_id, historico=historico, passo_atual=passo_num)
                    break
                diretriz_recuperacao = rec.get("diretriz", "")

            # FASE 26 - persistir o passo (pausa/retomada e retomada apos crash)
            _persistir(
                task_id,
                historico=historico,
                passo_atual=passo_num,
                estado=task_store.ESTADO_EM_EXECUCAO,
            )
            _evento(task_id, "passo", f"{ferramenta} ok={r['ok']}", passo=passo_num)

            # Notifica o widget: historico atualizado
            _widget_notify(
                task_id=task_id, fase="executando",
                historico=[{"ferramenta": h["ferramenta"], "ok": h.get("ok")} for h in historico],
                state="running",
            )

            if r["ok"]:
                erros_consecutivos = 0
                # A recuperacao funcionou: a diretriz deixa de ser necessaria
                # (as acoes bloqueadas continuam bloqueadas).
                diretriz_recuperacao = ""
                # Objetivo confirmado pelo observer: encerra com evidencia, sem esperar o planner.
                if verificacao.get("atingido") is True:
                    motivo_encerramento = f"objetivo verificado: {verificacao.get('motivo')}"
                    print(f"[VERIFICAR] objetivo atingido - encerrando: {motivo_encerramento}")
                    break
            else:
                erros_consecutivos += 1
                if erros_consecutivos >= MAX_ERROS_CONSECUTIVOS:
                    print("[TASK] muitos erros consecutivos. Abortando.")
                    erro_encerramento = f"{erros_consecutivos} erros consecutivos sem recuperacao"
                    break

            # Lista de tarefas parada: lembrar de reconciliar (todo_write
            # em si não conta como passo sem atualizar).
            if ferramenta != "todo_write":
                todo_list.registrar_passo(chave=task_id)
                _lembrete_todo = todo_list.lembrete_se_parado(chave=task_id)
                if _lembrete_todo:
                    diretriz_recuperacao = (
                        (diretriz_recuperacao + "\n" + _lembrete_todo).strip())
                    _evento(task_id, "todo_parado", _lembrete_todo[:200],
                            passo=passo_num)

            continue

        print(f"[TASK] acao desconhecida: {acao}")
        erro_encerramento = erro_encerramento or f"acao desconhecida retornada pelo planner: {acao}"
        break

    if not motivo_encerramento and not erro_encerramento:
        # Esgotou max_passos sem finalizar/verificar: não é "concluído".
        erro_encerramento = ("limite de passos atingido sem concluir o objetivo; "
                             "pode retomar a tarefa para continuar")
    print(f"\n[TASK] finalizando com {len(historico)} passos executados")

    if erro_encerramento and not motivo_encerramento:
        print(f"[TASK] encerrada com falha: {erro_encerramento}")
        _persistir(
            task_id,
            historico=historico,
            passo_atual=len(historico),
            estado=task_store.ESTADO_FALHOU,
            erro=erro_encerramento,
            terminado=True,
        )
        _evento(task_id, "falhou", erro_encerramento)
        _widget_notify(task_id=task_id, fase="falhou", state="error",
                       erro=erro_encerramento)
        return _resposta(
            "falhou", objetivo, historico, task_id,
            resultado_final=None,
            erro=erro_encerramento,
            motivo_encerramento=erro_encerramento,
        )

    resultado_final = _sintetizar(objetivo, historico, on_parcial=on_parcial)
    _persistir(
        task_id,
        historico=historico,
        passo_atual=len(historico),
        estado=task_store.ESTADO_CONCLUIDO,
        resultado_final=resultado_final,
        terminado=True,
    )
    _evento(task_id, "concluida", motivo_encerramento or "sintese final")
    _widget_notify(task_id=task_id, fase="concluida", state="done",
                   resultado=resultado_final)

    return _resposta(
        "ok", objetivo, historico, task_id,
        resultado_final=resultado_final,
        motivo_encerramento=motivo_encerramento,
    )


def executar_task(*args, **kwargs) -> dict:
    """Executa restaurando a tarefa corrente anterior ao sair.

    O loop define a tarefa corrente no contexto; sem restaurar, ela
    vazava para o chamador (mesma thread) e a pausa/cancelamento da
    tarefa seguinte eram avaliados contra o id errado.
    """
    token = definir_tarefa_corrente(kwargs.get("task_id"))
    try:
        return _executar_task_impl(*args, **kwargs)
    finally:
        restaurar_tarefa_corrente(token)


# ============================================================
# FASE 26 - retomada de tasks persistidas
# ============================================================

def listar_tasks_pendentes(limite: int = 20) -> list:
    """Tasks que podem ser retomadas (pausadas, em execucao ou interrompidas)."""
    try:
        return task_store.tasks_retomaveis(limite=limite)
    except Exception as e:
        print(f"[STORE] erro ao listar tasks: {e}")
        return []


def retomar_task(task_id: str, max_passos: int | None = None) -> dict:
    """Retoma uma task persistida (pausa, reinicio do processo ou crash).

    Preserva objetivo, historico, observacoes, verificacoes e recuperacoes ja
    feitas: o planner recebe o historico completo e continua do passo seguinte.
    """
    try:
        registo = task_store.carregar_task(task_id)
    except Exception as e:
        return _resposta("erro", "", [], task_id, erro=f"erro ao carregar task: {e}")

    if not registo:
        return _resposta("erro", "", [], task_id, erro=f"task nao encontrada: {task_id}")

    estado = registo.get("estado")
    if estado not in task_store.ESTADOS_RETOMAVEIS:
        return _resposta(
            "erro",
            registo.get("objetivo", ""),
            registo.get("historico") or [],
            task_id,
            erro=f"task nao pode ser retomada (estado={estado})",
        )

    if estado == task_store.ESTADO_INTERROMPIDO:
        motivo = registo.get("erro") or "processo interrompido (crash ou reinicio)"
        steering.registrar_interrupcao(task_id, motivo, origem="sistema")
        aviso = steering.reconhecer_e_retomar(task_id)
        _evento(task_id, "retomada_apos_interrupcao", aviso)
        print(f"[TASK] {aviso}")

    # Retomar significa voltar a rodar: limpa cancelamento e pausa
    # só desta tarefa (outras tarefas não são afetadas).
    resetar(task_id)
    resetar_pausa(task_id)

    historico = registo.get("historico") or []
    total = max_passos or registo.get("max_passos") or MAX_PASSOS_PADRAO
    total = max(int(total), len(historico) + PASSOS_EXTRA_AO_RETOMAR)

    _evento(task_id, "retomada", f"retomando do passo {len(historico) + 1}", passo=len(historico))

    return executar_task(
        registo.get("objetivo", ""),
        max_passos=total,
        task_id=task_id,
        historico=historico,
        passo_inicial=len(historico) + 1,
    )

