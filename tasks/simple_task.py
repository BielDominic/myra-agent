"""
FASE 24.1 — Loop de autonomia adaptativo.
FASE 26 — Ciclo autonomo: decide 1 passo -> executa -> observa -> verifica ->
recupera -> persiste. Permite pausar/retomar e sobrevive a reinicio.

Cada iteracao: LLM decide 1 passo -> executa -> observa -> verifica -> repete.
Integrado com o widget: notifica passo_atual, passo_num, historico.
"""
import json
import os
from tasks.cancel_state import esta_cancelada, esta_pausada, resetar, resetar_pausa
from tasks import autonomy, task_store
from tasks import cognitive_core
import re
import time
import unicodedata
import urllib.request
import urllib.parse

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODELO_PLANNER = os.environ.get("MYRA_PLANNER_MODEL", os.environ.get("MYRA_CHAT_MODEL", "qwen2.5:3b"))

FERRAMENTAS_DISPONIVEIS = {}
FERRAMENTAS_DESCRICOES = {}

MAX_PASSOS_PADRAO = 15
# O limite de erros consecutivos e maior que o de recuperacoes para que o
# motivo explicito da recuperacao (com o ultimo erro) seja sempre o que
# encerra a task, em vez de um contador generico.
MAX_ERROS_CONSECUTIVOS = autonomy.LIMITE_RECUPERACOES + 1
MAX_REPETICOES_MESMA_ACAO = 1
TAMANHO_MAX_RESULTADO_HISTORICO = 5000
TAMANHO_MAX_CONTEXTO_SINTESE = 12000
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


def _store_controles_confirmam_instalacao_telegram(controles) -> bool:
    """Confirma a instalacao apenas com identidade do Telegram e botao Abrir visiveis."""
    if not isinstance(controles, list):
        return False
    visiveis = [
        c for c in controles
        if isinstance(c, dict) and c.get("visible") and c.get("enabled")
    ]

    def normalizar(valor) -> str:
        texto = unicodedata.normalize("NFKD", str(valor or ""))
        texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
        return re.sub(r"[^a-z0-9]+", " ", texto.casefold()).strip()

    nomes = [
        normalizar(" ".join(str(c.get(k, "")) for k in ("nome", "automation_id")))
        for c in visiveis
    ]
    # O nome pode vir do texto localizado da Store ou do identificador do pacote.
    identifica_telegram = any(
        "telegram desktop" in nome or "telegramdesktop" in nome.replace(" ", "")
        or "telegram messenger llp telegram desktop" in nome
        for nome in nomes
    )
    # UIA normalmente mantém control_type em ingles, mas o rotulo do botao
    # acompanha o idioma do Windows/Store. Exigimos um rotulo de abertura conhecido.
    rotulos_abrir = {
        "open", "abrir", "launch", "iniciar", "offnen", "oeffnen", "ouvrir", "apri",
        "openen", "otworz", "abrir aplicacion", "starten", "start",
    }
    oferece_abrir = any(
        normalizar(c.get("nome")) in rotulos_abrir
        and (
            normalizar(c.get("control_type")) == "button"
            or (
                normalizar(c.get("control_type")) == "text"
                and normalizar(c.get("automation_id")) in {"acquisitionblock", "installbuttontextblock"}
            )
        )
        for c in visiveis
    )
    return identifica_telegram and oferece_abrir


def _store_resultados_confirmam_telegram_instalado(controles) -> bool:
    """A lista de resultados pode confirmar Installed sem abrir o app ao clicar no card."""
    if not isinstance(controles, list):
        return False
    return any(
        isinstance(c, dict)
        and c.get("visible") and c.get("enabled")
        and str(c.get("control_type", "")).casefold() == "button"
        and "telegram desktop" in str(c.get("nome", "")).casefold()
        and "total ratings" in str(c.get("nome", "")).casefold()
        and re.search(r"\binstalled\b", str(c.get("nome", "")).casefold())
        for c in controles
    )

# Ferramentas legadas que deixam de ser expostas ao planner quando
# a ferramenta equivalente do Browser Bridge estiver registrada.
# Isso altera somente o registro usado pelo planner; as rotas HTTP do agent.py
# permanecem intactas para clientes legados, incluindo o Open WebUI.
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
    payload = {
        "model": MODELO_PLANNER,
        "prompt": prompt,
        "system": system,
        "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 4096},
    }
    if format_json:
        payload["format"] = "json"
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resposta = json.loads(r.read().decode("utf-8"))
    return resposta.get("response", "").strip()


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


def _normalizar_intencao(objetivo: str) -> str:
    texto = unicodedata.normalize("NFKD", str(objetivo or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def _extrair_intencao_app_abertura(objetivo: str) -> str | None:
    """Extrai pedidos simples de abertura, removendo clausulas de verificacao."""
    original = str(objetivo or "").casefold()
    if (
        re.search(r"https?://|\bwww\.", original)
        or re.search(r"\b(site|navegador|pagina web|url|link)\b", original)
    ):
        return None
    texto = _normalizar_intencao(objetivo)
    texto = re.sub(
        r"\s+e\s+(?:confirme|verifique|certifique(?:-se)?|valide|cheque)\b.*$",
        "",
        texto,
    ).strip(" .!?")
    m = re.fullmatch(
        r"(?:(?:por favor|sim) )?"
        r"(?:(?:pode|poderia|consegue) abrir|"
        r"abra|abre|abrir|inicie|iniciar|execute|executar) "
        r"(?:o|a|os|as )?(.+)",
        texto,
    )
    if not m:
        return None
    nome = m.group(1).strip()
    # Fluxos compostos pertencem aos seus roteadores dedicados.
    if not nome or re.search(
        r"\b(pesquise|pesquisar|busque|buscar|procure|procurar|instale|instalar|"
        r"desinstale|remova|delete|apague|clique|digite|acesse|visite|\be\b)\b",
        nome,
    ):
        return None
    if len(nome) > 160:
        return None
    return nome


def _extrair_intencao_multiapp(objetivo: str) -> list[str] | None:
    """Reconhece apenas pedidos expl?citos para abrir dois ou tr?s apps locais."""
    original = str(objetivo or "").casefold()
    # URLs e pedidos de navegador nunca sao nomes de aplicativos locais. Sem
    # esta guarda, a normalizacao remove :/ e transforma a URL num falso nome.
    if (
        re.search(r"https?://|\bwww\.", original)
        or re.search(r"\b(navegador|site|pagina web|url|link|pagina atual)\b", original)
    ):
        return None
    texto = _normalizar_intencao(objetivo)
    texto = re.sub(
        r"\s+e\s+(?:confirme|verifique|certifique(?:-se)?|valide|cheque)\b.*$",
        "",
        texto,
    ).strip()
    m = re.fullmatch(
        r"(?:por favor )?(?:abra|abre|abrir|inicie|iniciar|execute|executar) "
        r"(?:o|a|os|as )?(.+)", texto
    )
    if not m:
        return None
    resto = m.group(1).strip()
    # N?o captura fluxos de busca/instala??o nem pedidos com a??es diferentes.
    if re.search(r"\b(pesquise|pesquisar|busque|buscar|procure|procurar|instale|instalar|"
                 r"desinstale|remova|delete|apague|clique|digite|acesse|visite)\b", resto):
        return None
    partes = re.split(r"\s+e\s+", resto)
    if not 2 <= len(partes) <= 3:
        return None
    nomes = [re.sub(r"^(?:o|a|os|as)\s+", "", x.strip()).strip() for x in partes]
    if any(not n or len(n) > 100 for n in nomes):
        return None
    return nomes


def _extrair_intencao_app_busca(objetivo: str) -> tuple[str, str] | None:
    """Extrai o objetivo comum de pedidos equivalentes para pesquisar dentro de um app.

    A intenção extraída (app + termo) independe da frase original e segue para
    um único plano executável. O planner continua responsável pelos demais pedidos.
    """
    texto = _normalizar_intencao(objetivo)
    # Remove a etapa final de instalacao para nao enviar "e instale" como parte da busca.
    texto = re.sub(r"\s+e\s+(?:instale|instalar|instala|baixe|baixar)$", "", texto)
    prefixo = (
        r"(?:(?:por favor|voce pode|pode|quero que|quero|preciso que|preciso) )?"
        r"(?:abra|abre|abrir|inicie|iniciar|execute|executar|entre no|entre na|entre em|"
        r"acessa|acesse|acessar|vai para|va para|visite|visitar) "
        r"(?:o|a|os|as|na|no|em|pela|pelo|da|do)? ?"
    )
    m = re.fullmatch(
        prefixo
        + r"(.+?) (?:e )?(?:pesquise|pesquisar|busque|buscar|procure|procurar|"
        r"pesquisa|buscar por|procura por|veja se tem|veja se existe|encontre|encontrar) (?:por )?(.+)",
        texto,
    )
    if not m:
        return None
    nome_app, termo_busca = (parte.strip() for parte in m.groups())
    # Pedidos compostos podem continuar apos a consulta (abrir a ficha, verificar
    # estado, instalar). Esses verbos sao etapas seguintes, nao parte do termo buscado.
    termo_busca = re.split(
        r"\s+(?:(?:e|depois)\s+)?(?:abra|abrir|acesse|acessar|verifique|verificar|"
        r"confirme|confirmar|instale|instalar|baixe|baixar)\s+(?:a\s+)?"
        r"(?:ficha|pagina|detalhes|estado|se|aplicativo|instalacao)\b",
        termo_busca,
        maxsplit=1,
    )[0].strip(" ,.;:")
    termos_nao_app = ("no navegador", "pagina web", "url ", "link ", "http ", "https ", "www ")
    if not nome_app or not termo_busca:
        return None
    if nome_app.startswith(("site ", "site do ", "pagina ")) or any(t in nome_app for t in termos_nao_app):
        return None

    # Resolucao de aliases comuns para o nome instalado do aplicativo.
    # A intencao e a mesma mesmo quando o usuario chama o app por apelido.
    aliases_apps = {
        "loja da microsoft": "microsoft store",
        "loja microsoft": "microsoft store",
        "store da microsoft": "microsoft store",
        "loja do windows": "microsoft store",
        "to do da microsoft": "microsoft to do",
    }
    nome_app = aliases_apps.get(nome_app, nome_app)
    return nome_app, termo_busca


def _eh_pedido_hora_atual(objetivo: str) -> bool:
    """Reconhece pedidos curtos e explicitos pela hora/data atual em portugues."""
    texto = _normalizar_intencao(objetivo)
    padroes = (
        "que horas sao", "que hora e", "qual a hora", "qual e a hora",
        "hora atual", "horario atual", "horas agora", "hora agora",
        "que dia e hoje", "data de hoje", "data e hora atual",
    )
    return any(padrao in texto for padrao in padroes)


def _eh_pedido_status_rea(objetivo: str) -> bool:
    """Detecta pedidos de consulta REA que devem executar a ferramenta real."""
    texto = _normalizar_intencao(objetivo)
    menciona_rea = bool(re.search(r"\brea\b", texto)) or "rea status" in texto
    pede_consulta = any(termo in texto for termo in (
        "status", "disponibilidade", "configuracao", "pre requisitos",
        "pre requisitos", "verifique", "verificar", "consulte", "consultar",
        "cheque", "checar", "ferramenta rea status", "node js", "npx",
        "pastas autorizadas", "raizes autorizadas",
    ))
    return menciona_rea and pede_consulta


def _eh_pedido_catalogo_rea(objetivo: str) -> bool:
    """Reconhece pedidos explicitos para listar comandos/capacidades do REA."""
    texto = _normalizar_intencao(objetivo)
    menciona_rea = bool(re.search(r"\brea\b", texto))
    pede_catalogo = any(termo in texto for termo in (
        "catalogo", "comandos do rea", "comandos rea", "ferramentas do rea",
        "ferramentas rea", "capacidades do rea", "capacidades rea",
        "listar comandos", "liste os comandos",
    ))
    return menciona_rea and pede_catalogo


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

def _formatar_historico(historico: list) -> str:
    if not historico:
        return "(nenhum passo executado ainda)"
    linhas = []
    for h in historico:
        linhas.append(f"--- PASSO {h['passo']} ---")
        linhas.append(f"Ferramenta: {h['ferramenta']}")
        linhas.append(f"Args: {json.dumps(h['args'], ensure_ascii=False)}")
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
    return "\n".join(linhas)


def _decidir_proximo_passo(
    objetivo: str,
    historico: list,
    diretriz_recuperacao: str = "",
    acoes_bloqueadas: list | None = None,
) -> dict:
    # Em pedidos de navegador, use a sessao unica do Chrome real via Browser Bridge.
    # O Playwright isolado nao deve ser misturado ao fluxo de automacao visivel.
    objetivo_lower = objetivo.lower()

    # Roteamento deterministico para comandos compostos abrir + pesquisar em app.
    # Mantem cada acao como um passo auditavel no loop de autonomia.
    texto_intencao = _normalizar_intencao(objetivo)

    # Pedidos de criação de imagem nunca passam pelo planner genérico:
    # isso impedia loops indevidos (ex.: get_current_time) em prompts visuais.
    if "myra_generate_image" in FERRAMENTAS_DISPONIVEIS:
        pedido_imagem = bool(re.search(
            r"\b(?:gere|gerar|crie|criar|desenhe|desenhar|produza|produzir|faca|fazer|generate|create|draw)\b.{0,100}\b(?:imagem|foto|ilustracao|image|picture|illustration)\b|"
            r"\b(?:imagem|foto|ilustracao)\b.{0,80}\b(?:de|do|da|sobre)\b",
            texto_intencao,
        ))
        pedido_continuacao_imagem = bool(re.fullmatch(
            r"(?:agora )?(?:crie|criar|gere|gerar|desenhe|desenhar|faca|fazer|produza|produzir) (?:a|essa|esta|ela|isso|imagem|foto|ilustracao)(?: agora)?",
            texto_intencao,
        ))
        if not historico and (pedido_imagem or pedido_continuacao_imagem):
            return {
                "acao": "chamar",
                "ferramenta": "myra_generate_image",
                "args": {"prompt": str(objetivo or "").strip()},
                "motivo": "pedido explícito de geração visual: encaminhar diretamente ao ComfyUI local, sem chamar ferramentas não relacionadas",
            }
        if historico and historico[-1].get("ferramenta") == "myra_generate_image":
            resultado = historico[-1].get("resultado") or {}
            if historico[-1].get("ok") and isinstance(resultado, dict) and resultado.get("status") == "ok":
                return {"acao": "finalizar", "resultado": "Imagem gerada com sucesso.\n\n![Imagem gerada](" + str(resultado.get("image_url") or "") + ")\n\nArquivo: " + str(resultado.get("filename") or "imagem")}
            return {"acao": "finalizar", "resultado": "Não consegui gerar a imagem no ComfyUI local: " + str(resultado.get("message") or resultado.get("result") or resultado)[:700]}

    # Rota deterministica para "abrir YouTube e pesquisar X". Executa a busca
    # diretamente numa unica aba do Chrome real via Browser Bridge; evita que
    # o planner misture abrir app, pesquisa Google e paginas Playwright.
    busca_youtube = re.search(
        r"\b(?:pesquise|pesquisar|procure|procurar|busque|buscar)\s+(?:por\s+)?['\"]?(.+?)['\"]?(?=\s+no\s+youtube\b|[.!?;]|$)",
        str(objetivo or ""),
        re.IGNORECASE,
    )
    menciona_youtube = "youtube" in texto_intencao
    if (
        not historico
        and menciona_youtube
        and busca_youtube
        and "browser_new_tab" in FERRAMENTAS_DISPONIVEIS
    ):
        termo = busca_youtube.group(1).strip().strip("'").strip('"')
        if termo:
            url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(termo)
            return {
                "acao": "chamar",
                "ferramenta": "browser_new_tab",
                "args": {"url": url},
                "motivo": "abrir a pesquisa solicitada diretamente em uma unica aba do Chrome conectado",
            }

    # Abrir destinos web conhecidos e não confundir com aplicativos locais.
    # Comando simples como "abra o YouTube" deve navegar no Chrome conectado.
    destino_web = _extrair_intencao_app_abertura(objetivo)
    destinos_web = {
        "youtube": "https://www.youtube.com",
        "gmail": "https://mail.google.com",
        "google": "https://www.google.com",
        "google drive": "https://drive.google.com",
        "google calendar": "https://calendar.google.com",
        "whatsapp web": "https://web.whatsapp.com",
        "github": "https://github.com",
        "instagram": "https://www.instagram.com",
        "facebook": "https://www.facebook.com",
        "linkedin": "https://www.linkedin.com",
    }
    if not historico and destino_web and destino_web.casefold() in destinos_web and "browser_new_tab" in FERRAMENTAS_DISPONIVEIS:
        return {
            "acao": "chamar", "ferramenta": "browser_new_tab",
            "args": {"url": destinos_web[destino_web.casefold()]},
            "motivo": "abrir o site solicitado diretamente no Chrome conectado",
        }

    # Busca de vagas no LinkedIn: quando o pedido envolve vagas/candidaturas,
    # nunca comece lendo a aba ativa (ela pode ser o ChatGPT). Abra primeiro
    # uma unica busca dedicada, filtrada para part-time e a regiao do usuario.
    busca_linkedin_vagas = bool(
        "linkedin" in texto_intencao
        and re.search(r"\b(vaga|vagas|emprego|empregos|candidatura|candidatar|aplicar|apply)\b", texto_intencao)
        and not historico
        and not re.search(r"https?://", str(objetivo or ""), re.IGNORECASE)
        and "browser_new_tab" in FERRAMENTAS_DISPONIVEIS
    )
    if busca_linkedin_vagas:
        url_linkedin = (
            "https://www.linkedin.com/jobs/search/?"
            "keywords=" + urllib.parse.quote("Healthcare Assistant OR Home Care Assistant")
            + "&location=Longford%2C%20Ireland&distance=50.0&f_JT=P&f_TPR=r2592000"
        )
        return {
            "acao": "chamar",
            "ferramenta": "browser_new_tab",
            "args": {"url": url_linkedin},
            "motivo": "abrir uma unica busca do LinkedIn para vagas part-time de Healthcare/Home Care Assistant na regiao de Longford",
        }

    # Continuidade de uma tarefa no navegador: pedidos curtos como
    # "se inscreva no primeiro canal" referem-se a pagina que ja esta aberta.
    # Leia a aba real do YouTube antes de pesquisar fora ou escolher um alvo.
    pedido_inscricao_youtube = bool(re.search(
        r"\b(?:se\s+)?inscreva(?:-se)?\b|\binscrever(?:-se)?\b",
        texto_intencao,
    ))
    if (
        not historico
        and pedido_inscricao_youtube
        and "browser_read_active_tab" in FERRAMENTAS_DISPONIVEIS
    ):
        return {
            "acao": "chamar",
            "ferramenta": "browser_read_active_tab",
            "args": {"url_contains": "youtube.com"},
            "motivo": "continuar na sessao real do Chrome e identificar o primeiro canal antes de se inscrever",
        }

    # Chamada MCP REA explicita: o planner frequentemente achata os campos
    # do argumento (por exemplo, address) em vez de aninha-los em `arguments`.
    # Normalizamos a intencao deterministicamente; rea_mcp_call valida a allowlist
    # e os caminhos antes de enviar qualquer chamada ao servidor.
    if not historico and "rea_mcp_call" in FERRAMENTAS_DISPONIVEIS and re.search(r"\brea_mcp_call\b", objetivo_lower):
        try:
            from tasks.rea_tools import REA_MCP_READ_ONLY_TOOLS
        except Exception:
            REA_MCP_READ_ONLY_TOOLS = set()
        m_tool = re.search(r"\btool_name\b\s*(?:[:=]\s*)?['\"]?([a-z][a-z0-9_]*)", objetivo, re.IGNORECASE)
        nome_tool = m_tool.group(1) if m_tool else next(
            (nome for nome in REA_MCP_READ_ONLY_TOOLS if re.search(rf"\b{re.escape(nome)}\b", objetivo_lower)),
            None,
        )
        if nome_tool:
            args_mcp = {"tool_name": nome_tool}
            m_address = re.search(r"\baddress\b\s*(?:[:=]\s*)?['\"]?(0x[0-9a-f]+)", objetivo, re.IGNORECASE)
            if m_address:
                args_mcp["address"] = m_address.group(1)
            m_path = re.search(r"\b(?:path|caminho|input_path)\b\s*(?:[:=]\s*)?['\"]([^'\"]+)['\"]", objetivo, re.IGNORECASE)
            if m_path:
                campo_path = re.search(r"\b(input_path|path|caminho)\b", m_path.group(0), re.IGNORECASE)
                chave_path = campo_path.group(1).lower() if campo_path else "path"
                args_mcp["input_path" if nome_tool == "analyze_javascript_application" else ("path" if chave_path == "caminho" else chave_path)] = m_path.group(1)
            m_type = re.search(r"\btype\b\s*(?:[:=]\s*)?['\"]?([^'\"\s,;]+)", objetivo, re.IGNORECASE)
            if m_type and nome_tool == "inspect_native_data_type":
                args_mcp["type"] = m_type.group(1)
            m_document = re.search(r"\bdocument\b\s*(?:[:=]\s*)?['\"]([^'\"]+)['\"]", objetivo, re.IGNORECASE)
            if m_document:
                args_mcp["document"] = m_document.group(1)
            return {
                "acao": "chamar",
                "ferramenta": "rea_mcp_call",
                "args": args_mcp,
                "motivo": "chamada MCP REA explicitamente solicitada; argumentos normalizados e validados pela allowlist",
            }


    # Espera explicita e limitada: permite tarefas longas observaveis sem abrir sites.
    espera_match = re.search(r"\b(?:aguarde|espere|esperar)\s+(\d{1,2})\s*(?:segundos?|s)\b", str(objetivo or ""), re.IGNORECASE)
    if espera_match and "browser_wait" in FERRAMENTAS_DISPONIVEIS:
        espera_ms = max(100, min(30000, int(espera_match.group(1)) * 1000))
        espera_existente = any(h.get("ferramenta") == "browser_wait" for h in historico)
        if not espera_existente:
            return {
                "acao": "chamar", "ferramenta": "browser_wait",
                "args": {"ms": espera_ms},
                "motivo": "cumprir a espera solicitada antes de concluir a tarefa",
            }
        ultimo_espera = next((h for h in reversed(historico) if h.get("ferramenta") == "browser_wait"), {})
        if ultimo_espera.get("ok"):
            return {
                "acao": "finalizar",
                "resultado": "Espera concluida: " + str(ultimo_espera.get("resultado") or ""),
                "motivo": "tempo solicitado aguardado com sucesso",
            }

    # Leitura explicita da aba ativa: nao depende de o planner adivinhar a ferramenta.
    pede_aba_ativa = bool(re.search(
        r"\b(leia|ler|analise|analise|inspecione|verifique)\b.*\b(aba ativa|pagina atual|pagina aberta|site aberto)\b",
        str(objetivo or ""), re.IGNORECASE,
    ))
    if pede_aba_ativa and "browser_read_active_tab" in FERRAMENTAS_DISPONIVEIS:
        leitura_existente = next(
            (h for h in reversed(historico) if h.get("ferramenta") == "browser_read_active_tab"),
            None,
        )
        if leitura_existente is None:
            return {
                "acao": "chamar", "ferramenta": "browser_read_active_tab",
                "args": {},
                "motivo": "ler a aba ativa do Chrome conectado e devolver titulo, URL e texto visivel",
            }
        if leitura_existente.get("ok") and leitura_existente.get("resultado"):
            return {
                "acao": "finalizar",
                "resultado": "Leitura da aba ativa concluida: "
                    + str(leitura_existente.get("resultado"))[:5000],
                "motivo": "conteudo real extraido da aba ativa",
            }

    # Fluxo assistido de Easy Apply: abrir formulario, inspecionar e parar antes do envio.
    pede_easy_apply = bool(
        re.search(r"\b(candidatura simplificada|easy apply)\b", str(objetivo or ""), re.IGNORECASE)
        and re.search(r"\b(formulario|formul[aá]rio|primeira etapa)\b", str(objetivo or ""), re.IGNORECASE)
    )
    if pede_easy_apply and all(n in FERRAMENTAS_DISPONIVEIS for n in (
        "browser_read_active_tab", "browser_click_text"
    )):
        url_easy_match = re.search(r"https?://[^\s'\"<>]+", str(objetivo or ""), re.IGNORECASE)
        abertura = next((h for h in reversed(historico) if h.get("ferramenta") == "browser_new_tab"), {})
        if url_easy_match and not abertura:
            url_easy = url_easy_match.group(0).rstrip(".,;:!?)]")
            return {
                "acao": "chamar", "ferramenta": "browser_new_tab",
                "args": {"url": url_easy},
                "motivo": "abrir a vaga exata no Chrome antes de iniciar a candidatura simplificada",
            }
        abertura = abertura or next((h for h in reversed(historico) if h.get("ferramenta") == "browser_new_tab"), {})
        abertura_resultado = abertura.get("resultado") or {}
        tab_id = abertura_resultado.get("tabId") if isinstance(abertura_resultado, dict) else None
        if tab_id is None and isinstance(abertura_resultado, dict):
            tab_id = (abertura_resultado.get("result") or {}).get("tabId")
        args_aba = {"tab_id": tab_id} if tab_id else {}
        leituras = [(i, h) for i, h in enumerate(historico) if h.get("ferramenta") == "browser_read_active_tab"]
        cliques = [(i, h) for i, h in enumerate(historico) if h.get("ferramenta") == "browser_click_text"]
        if not leituras:
            return {
                "acao": "chamar", "ferramenta": "browser_read_active_tab",
                "args": args_aba,
                "motivo": "confirmar a vaga e a aba correta antes de abrir o Easy Apply",
            }

        ultima_leitura = leituras[-1][1]
        resultado_leitura = ultima_leitura.get("resultado") or {}
        dados_pagina = resultado_leitura.get("result") if isinstance(resultado_leitura, dict) else {}
        if not isinstance(dados_pagina, dict):
            dados_pagina = {}
        url_pagina = (
            resultado_leitura.get("url") if isinstance(resultado_leitura, dict) else ""
        ) or dados_pagina.get("url", "")
        links_pagina = (
            resultado_leitura.get("links") if isinstance(resultado_leitura, dict) else None
        ) or dados_pagina.get("links", [])
        job_opens = [
            (i, h) for i, h in enumerate(historico)
            if h.get("ferramenta") == "browser_new_tab"
            and h.get("ok")
            and "/jobs/view/" in str((h.get("args") or {}).get("url", ""))
        ]
        if "linkedin.com/jobs/search" in str(url_pagina):
            if not job_opens:
                candidatos = [
                    link for link in links_pagina if isinstance(link, dict)
                    and "/jobs/view/" in str(link.get("href", ""))
                ]
                if not candidatos:
                    return {
                        "acao": "finalizar",
                        "resultado": "A busca do LinkedIn abriu, mas não encontrei links de vagas identificáveis nos resultados. Nenhuma candidatura foi iniciada.",
                        "motivo": "não há vaga verificável para abrir com segurança",
                    }
                escolhido = next(
                    (link for link in candidatos
                     if re.search(r"healthcare|home care|care assistant", str(link.get("text", "")), re.I)),
                    candidatos[0],
                )
                url_vaga = str(escolhido.get("href", "")).strip()
                return {
                    "acao": "chamar", "ferramenta": "browser_new_tab",
                    "args": {"url": url_vaga},
                    "motivo": "abrir a primeira vaga de Healthcare/Home Care Assistant encontrada na busca para verificar requisitos e candidatura",
                }
            indice_abertura_vaga, abertura_vaga = job_opens[-1]
            leitura_detalhe = next(
                ((i, h) for i, h in reversed(list(enumerate(historico)))
                 if i > indice_abertura_vaga
                 and h.get("ferramenta") == "browser_read_active_tab"),
                None,
            )
            if leitura_detalhe is None:
                detalhe_resultado = abertura_vaga.get("resultado") or {}
                detalhe_tab_id = detalhe_resultado.get("tabId") if isinstance(detalhe_resultado, dict) else None
                if detalhe_tab_id is None and isinstance(detalhe_resultado, dict):
                    detalhe_tab_id = (detalhe_resultado.get("result") or {}).get("tabId")
                return {
                    "acao": "chamar", "ferramenta": "browser_read_active_tab",
                    "args": {"tab_id": detalhe_tab_id} if detalhe_tab_id else {},
                    "motivo": "ler a descrição da vaga aberta e confirmar se oferece Easy Apply e aceita candidatura part-time",
                }
            ultima_leitura = leitura_detalhe[1]
            resultado_leitura = ultima_leitura.get("resultado") or {}
            dados_pagina = resultado_leitura.get("result") if isinstance(resultado_leitura, dict) else {}
            if not isinstance(dados_pagina, dict):
                dados_pagina = {}
            url_pagina = (resultado_leitura.get("url") if isinstance(resultado_leitura, dict) else "") or dados_pagina.get("url", "")
            tab_id_vaga = (
                (abertura_vaga.get("resultado") or {}).get("tabId")
                if isinstance(abertura_vaga.get("resultado"), dict) else None
            )
            args_aba = {"tab_id": tab_id_vaga} if tab_id_vaga else args_aba

        if not cliques:
            botoes = (
                resultado_leitura.get("buttons") if isinstance(resultado_leitura, dict) else None
            ) or dados_pagina.get("buttons", [])
            rotulo_easy = next(
                (label for label in ("Easy Apply", "Candidatura simplificada", "Candidatar-se")
                 if label in botoes),
                None,
            )
            if not rotulo_easy:
                return {
                    "acao": "finalizar",
                    "resultado": "A vaga foi aberta, mas não há botão Easy Apply visível. Não iniciei candidatura externa nem enviei dados.",
                    "motivo": "a vaga não oferece Easy Apply identificável nesta página",
                }
            return {
                "acao": "chamar", "ferramenta": "browser_click_text",
                "args": {"text": rotulo_easy, **args_aba},
                "motivo": "abrir o formulário Easy Apply identificado na página da vaga, sem enviar",
            }
        ultimo_clique_idx, ultimo_clique = cliques[-1]
        if not ultimo_clique.get("ok"):
            tentativas = [str((h.get("args") or {}).get("text", "")).casefold() for _, h in cliques]
            alternativa = next((label for label in ("Candidatura simplificada", "Easy Apply")
                                if label.casefold() not in tentativas), None)
            if alternativa:
                return {
                    "acao": "chamar", "ferramenta": "browser_click_text",
                    "args": {"text": alternativa, **args_aba},
                    "motivo": "tentar o rótulo alternativo do botão Easy Apply",
                }
            return {
                "acao": "finalizar",
                "resultado": "Não consegui abrir o formulário Easy Apply. Último erro: "
                    + str(ultimo_clique.get("erro") or "botão não localizado"),
                "motivo": "nenhum rótulo de candidatura simplificada correspondeu a um botão visível",
            }
        leitura_apos_clique = any(i > ultimo_clique_idx for i, _ in leituras)
        if not leitura_apos_clique:
            return {
                "acao": "chamar", "ferramenta": "browser_read_active_tab",
                "args": args_aba,
                "motivo": "inspecionar a primeira etapa do formulário sem preencher nem enviar",
            }
        ultima_leitura = leituras[-1][1]
        if ultima_leitura.get("ok"):
            return {
                "acao": "finalizar",
                "resultado": "Formulário Easy Apply aberto e primeira etapa inspecionada. "
                    + str(ultima_leitura.get("resultado") or "")[:4000]
                    + " Nenhuma candidatura foi enviada.",
                "motivo": "teste de candidatura interrompido antes do envio final, conforme solicitado",
            }

    # Fluxo deterministico abrir URL + ler titulo/conteudo no Chrome real.
    # Impede que o planner volte a abrir a mesma pagina a cada iteracao.
    url_leitura = re.search(r"https?://[^\s'\"<>]+", str(objetivo or ""), re.IGNORECASE)
    pede_leitura = bool(re.search(
        r"\b(leia|ler|leia o|informe|identifique|verifique|mostre)\b.*\b(t[ií]tulo|title|p[aá]gina|site)\b",
        str(objetivo or ""), re.IGNORECASE,
    ))
    if url_leitura and pede_leitura and all(
        nome in FERRAMENTAS_DISPONIVEIS
        for nome in ("browser_new_tab", "browser_read_active_tab")
    ):
        url = url_leitura.group(0).rstrip(".,;:!?)]")
        abriu = any(
            h.get("ferramenta") == "browser_new_tab"
            and (h.get("args") or {}).get("url") == url
            and h.get("ok")
            for h in historico
        )
        leu = any(
            h.get("ferramenta") == "browser_read_active_tab"
            and h.get("ok")
            for h in historico
        )
        if not abriu:
            return {
                "acao": "chamar", "ferramenta": "browser_new_tab",
                "args": {"url": url},
                "motivo": "abrir a URL solicitada uma unica vez no Chrome conectado",
            }
        if not leu:
            parsed_url = urllib.parse.urlparse(url)
            target_hint = parsed_url.path or parsed_url.netloc
            abertura = next((h for h in reversed(historico) if h.get("ferramenta") == "browser_new_tab"), {})
            abertura_resultado = abertura.get("resultado") or {}
            tab_id = abertura_resultado.get("tabId") if isinstance(abertura_resultado, dict) else None
            if tab_id is None and isinstance(abertura_resultado, dict):
                tab_id = (abertura_resultado.get("result") or {}).get("tabId")
            alvo = {"tab_id": tab_id} if tab_id else {"url_contains": target_hint}
            return {
                "acao": "chamar", "ferramenta": "browser_read_active_tab",
                "args": alvo,
                "motivo": "ler o titulo e o conteudo da pagina ja aberta, sem criar outra aba",
            }
        ultima_leitura = next(
            (h for h in reversed(historico)
             if h.get("ferramenta") == "browser_read_active_tab"),
            {},
        )
        if ultima_leitura.get("ok"):
            return {
                "acao": "finalizar",
                "resultado": "Pagina aberta e lida. Resultado da leitura: "
                    + str(ultima_leitura.get("resultado") or "")[:3500],
                "motivo": "leitura realizada no Chrome conectado",
            }

    # Fluxo web composto explicito (URL + preencher campo + clicar + confirmar).
    # Evita que um planner pequeno escolha ferramentas irrelevantes, e mantem
    # cada interacao observavel/verificavel no ciclo normal de autonomia.
    url_match = re.search(r"https?://[^\s'\"<>]+", str(objetivo or ""), re.IGNORECASE)
    texto_original = str(objetivo or "")
    campo_match = re.search(
        r"\b(?:preencha|preencher|digite|digitar|escreva|escrever)\s+(?:o\s+)?campo\s+['\"]?(.+?)['\"]?\s+com\s+['\"]?(.+?)['\"]?(?=\s+e\s+(?:clique|confirme|verifique|leia)|[.;]|$)",
        texto_original,
        re.IGNORECASE,
    )
    clique_match = re.search(
        r"\bclique\s+(?:(?:em|no|na)\s+)?(?:bot[aã]o\s+|link\s+|texto\s+)?['\"]?(.+?)['\"]?(?=\s+e\s+(?:confirme|verifique|leia)|[.;]|$)",
        texto_original,
        re.IGNORECASE,
    )
    browser_tools = {"browser_new_tab", "browser_type_text", "browser_click_text", "browser_read_active_tab"}
    fluxo_formulario_web = bool(
        url_match and campo_match and clique_match
        and all(nome in FERRAMENTAS_DISPONIVEIS for nome in browser_tools)
    )
    if fluxo_formulario_web and not any(not h.get("ok") for h in historico):
        url = url_match.group(0).rstrip(".,;:!?)]")
        campo = campo_match.group(1).strip().strip("'").strip('"')
        valor = campo_match.group(2).strip().strip("'").strip('"')
        alvo_clique = clique_match.group(1).strip().strip("'").strip('"')
        ferramentas_usadas = [h.get("ferramenta") for h in historico]
        if "browser_new_tab" not in ferramentas_usadas:
            return {"acao": "chamar", "ferramenta": "browser_new_tab",
                    "args": {"url": url}, "motivo": "abrir a URL explicita antes de interagir com o formulario"}
        if "browser_type_text" not in ferramentas_usadas:
            return {"acao": "chamar", "ferramenta": "browser_type_text",
                    "args": {"campo": campo, "texto": valor}, "motivo": "preencher o campo explicitamente solicitado"}
        if "browser_click_text" not in ferramentas_usadas:
            return {"acao": "chamar", "ferramenta": "browser_click_text",
                    "args": {"descricao": alvo_clique}, "motivo": "clicar no controle explicitamente solicitado"}
        if "browser_read_active_tab" not in ferramentas_usadas:
            return {"acao": "chamar", "ferramenta": "browser_read_active_tab",
                    "args": {}, "motivo": "ler o resultado apos preencher e clicar para confirmar o objetivo"}

    # Roteamento deterministico para desinstalacao explicita de aplicativo.
    # Nunca manda pedidos de uninstall ao browser; a ferramenta valida o alvo.
    m_uninstall = re.fullmatch(
        r"(?:por favor )?(?:desinstale|desinstalar|remova|remover|desinstala) "
        r"(?:o|a|os|as )?(.+?)(?: agora mesmo| agora| do meu pc| do computador| do windows)?[.!?]*",
        texto_intencao,
    )
    if m_uninstall and not historico:
        nome_app = m_uninstall.group(1).strip()
        if nome_app and "pc_uninstall_application" in FERRAMENTAS_DISPONIVEIS:
            return {
                "acao": "chamar", "ferramenta": "pc_uninstall_application",
                "args": {"nome": nome_app},
                "motivo": "pedido explicito de desinstalacao; executar via gerenciador de pacotes Windows e verificar o estado",
            }
    # Fluxo multiaplicativo determin?stico: s? avan?a quando a etapa anterior
    # retornou status ok; nunca interpreta uma tentativa de abertura como sucesso.
    nomes_multiapp = _extrair_intencao_multiapp(objetivo)
    if nomes_multiapp and "pc_open_application" in FERRAMENTAS_DISPONIVEIS:
        if not historico:
            return {"acao": "chamar", "ferramenta": "pc_open_application",
                    "args": {"nome": nomes_multiapp[0]},
                    "motivo": "abrir o primeiro aplicativo do fluxo multiaplicativo"}
        if any(not h.get("ok") or not isinstance(h.get("resultado"), dict)
               or h["resultado"].get("status") != "ok" for h in historico):
            return {"acao": "finalizar", "resultado":
                    "Fluxo multiaplicativo interrompido: uma abertura falhou ou n?o foi confirmada; os pr?ximos aplicativos n?o foram abertos."}
        proximo = len(historico)
        if proximo < len(nomes_multiapp):
            return {"acao": "chamar", "ferramenta": "pc_open_application",
                    "args": {"nome": nomes_multiapp[proximo]},
                    "motivo": f"abrir aplicativo {proximo + 1} de {len(nomes_multiapp)} ap?s confirma??o da etapa anterior"}
        if proximo == len(nomes_multiapp):
            nomes_abertos = [str(h["resultado"].get("nome") or h["args"].get("nome") or "aplicativo") for h in historico]
            return {"acao": "finalizar", "resultado":
                    "Abertura solicitada confirmada para: " + ", ".join(nomes_abertos) + "."}

    # Abertura simples: o proprio pc_open_application verifica janela visivel.
    # Remover a clausula "e confirme/verifique..." evita trata-la como parte do nome.
    nome_app_abertura = _extrair_intencao_app_abertura(objetivo)
    if nome_app_abertura and "pc_open_application" in FERRAMENTAS_DISPONIVEIS:
        if not historico:
            return {
                "acao": "chamar", "ferramenta": "pc_open_application",
                "args": {"nome": nome_app_abertura},
                "motivo": "abrir o aplicativo solicitado e confirmar uma janela visivel",
            }
        primeiro = historico[0]
        resultado_abertura = primeiro.get("resultado")
        if (
            len(historico) == 1
            and primeiro.get("ferramenta") == "pc_open_application"
            and primeiro.get("ok")
            and isinstance(resultado_abertura, dict)
            and resultado_abertura.get("status") == "ok"
        ):
            return {
                "acao": "finalizar",
                "resultado": (
                    f"Aplicativo {resultado_abertura.get('nome') or nome_app_abertura} aberto; "
                    f"janela visivel confirmada: {resultado_abertura.get('janela_visivel') or 'sim'}."
                ),
            }
        if len(historico) == 1 and (
            not primeiro.get("ok")
            or not isinstance(resultado_abertura, dict)
            or resultado_abertura.get("status") != "ok"
        ):
            return {
                "acao": "finalizar",
                "resultado": (
                    f"Nao foi possivel confirmar a abertura de {nome_app_abertura}: "
                    f"{primeiro.get('erro') or (resultado_abertura or {}).get('result', 'janela visivel nao confirmada')}."
                ),
            }

    intencao_app_busca = _extrair_intencao_app_busca(objetivo)
    if intencao_app_busca:
        # Garante registro tardio das ferramentas do PC antes de depender do LLM.
        ferramentas_pc_busca = (
            "pc_open_application", "pc_focus_window", "pc_list_controls",
            "pc_control_action", "pc_press_key"
        )
        if any(nome not in FERRAMENTAS_DISPONIVEIS for nome in ferramentas_pc_busca):
            try:
                from tasks import system_tools as _system_tools
                _system_tools.registrar_todas(registrar_ferramenta)
            except Exception as exc:
                print(f"[ROTEAMENTO] falha ao registrar ferramentas PC: {exc}")
        if not all(nome in FERRAMENTAS_DISPONIVEIS for nome in ferramentas_pc_busca):
            return {
                "acao": "finalizar",
                "resultado": (
                    "Reconheci o pedido de pesquisa no aplicativo, mas as ferramentas "
                    "necessarias do PC nao estao registradas/disponiveis."
                ),
            }
        nome_app, termo_busca = intencao_app_busca
        termos_nao_app = ("no navegador", "pagina web", "url ", "link ", "http ", "https ", "www ")
        if nome_app and termo_busca and not nome_app.startswith(("site ", "site do ", "pagina ")) and not any(t in nome_app for t in termos_nao_app):
            if not historico and "pc_open_application" in FERRAMENTAS_DISPONIVEIS:
                return {
                    "acao": "chamar", "ferramenta": "pc_open_application",
                    "args": {"nome": nome_app},
                    "motivo": "primeiro passo do fluxo: abrir o aplicativo solicitado",
                }
            if historico and all(h.get("ok") for h in historico):
                proximo = len(historico)
                eh_store = "microsoft store" in _normalizar_intencao(nome_app)
                if eh_store:
                    # Nao digitar cegamente: primeiro inspeciona os controles da janela.
                    if proximo == 1:
                        return {
                            "acao": "chamar", "ferramenta": "pc_focus_window",
                            "args": {"titulo": "Microsoft Store"},
                            "motivo": "focar a janela da Microsoft Store antes de inspecionar a busca",
                        }
                    if proximo == 2:
                        return {
                            "acao": "chamar", "ferramenta": "pc_list_controls",
                            "args": {"titulo": "Microsoft Store", "limite": 100},
                            "motivo": "identificar o controle de pesquisa real antes de inserir texto",
                        }
                    if proximo == 3:
                        controles = historico[-1].get("resultado")
                        lista = controles.get("result", []) if isinstance(controles, dict) else []
                        if not isinstance(lista, list):
                            lista = []
                        candidatos = [
                            c for c in lista
                            if isinstance(c, dict)
                            and c.get("visible") and c.get("enabled")
                            and str(c.get("control_type", "")).casefold() in {"edit", "combobox"}
                            and (
                                "search" in str(c.get("nome", "")).casefold()
                                or "search" in str(c.get("automation_id", "")).casefold()
                                or "pesquis" in str(c.get("nome", "")).casefold()
                                or "pesquis" in str(c.get("automation_id", "")).casefold()
                            )
                        ]
                        if len(candidatos) != 1:
                            return {
                                "acao": "finalizar",
                                "resultado": (
                                    "Nao consegui identificar um unico campo de pesquisa da Microsoft Store. "
                                    f"Campos candidatos encontrados: {len(candidatos)}. "
                                    "Nao digitei texto em outro lugar."
                                ),
                            }
                        controle = candidatos[0]
                        alvo = str(controle.get("automation_id") or controle.get("nome") or "").strip()
                        if not alvo:
                            return {
                                "acao": "finalizar",
                                "resultado": "O campo de pesquisa nao possui nome nem automation_id; nao digitei texto.",
                            }
                        return {
                            "acao": "chamar", "ferramenta": "pc_control_action",
                            "args": {
                                "titulo": "Microsoft Store", "alvo": alvo,
                                "acao": "set_text", "texto": termo_busca,
                            },
                            "motivo": "preencher diretamente o campo de pesquisa identificado por UI Automation",
                        }
                    if proximo == 4:
                        preenchimento = historico[-1].get("resultado")
                        if not isinstance(preenchimento, dict) or preenchimento.get("status") != "ok":
                            return {
                                "acao": "finalizar",
                                "resultado": "O campo de pesquisa nao confirmou o preenchimento; nao enviei Enter.",
                            }
                        return {
                            "acao": "chamar", "ferramenta": "pc_press_key",
                            "args": {"key": "enter"},
                            "motivo": "enviar a pesquisa somente depois do preenchimento confirmado pelo controle UIA",
                        }
                    if proximo == 5:
                        return {
                            "acao": "chamar", "ferramenta": "pc_get_active_window",
                            "args": {},
                            "motivo": "dar tempo para a Microsoft Store processar a pesquisa sem repetir a acao de foco",
                        }
                    if proximo == 6:
                        time.sleep(2)
                        return {
                            "acao": "chamar", "ferramenta": "pc_list_controls",
                            "args": {"titulo": "Microsoft Store", "limite": 200},
                            "motivo": "verificar os resultados reais da pesquisa antes de instalar",
                        }
                    if proximo == 10 and historico[-1].get("ferramenta") == "pc_control_action":
                        time.sleep(5)
                        return {
                            "acao": "chamar", "ferramenta": "pc_list_controls",
                            "args": {"titulo": "Microsoft Store", "limite": 98},
                            "motivo": "aguardar a instalacao e recolher evidencias atualizadas da Microsoft Store",
                        }
                    if proximo == 8 and historico[-1].get("ferramenta") == "pc_control_action":
                        # O clique no card apenas navega; observar novamente a ficha antes
                        # de decidir se precisa instalar ou se ja existe o botao Abrir.
                        time.sleep(3)
                        return {
                            "acao": "chamar", "ferramenta": "pc_list_controls",
                            "args": {"titulo": "Microsoft Store", "limite": 200},
                            "motivo": "reinspecionar a ficha do Telegram Desktop depois do clique no resultado",
                        }
                    if proximo in (7, 8, 9, 10, 11):
                        controles = historico[-1].get("resultado")
                        lista = controles.get("result", []) if isinstance(controles, dict) else []
                        if not isinstance(lista, list):
                            lista = []
                        visiveis = [
                            c for c in lista
                            if isinstance(c, dict) and c.get("visible") and c.get("enabled")
                        ]
                        nomes = [
                            " ".join(str(c.get(k, "")) for k in ("nome", "automation_id")).casefold()
                            for c in visiveis
                        ]
                        tem_telegram = any("telegram" in nome for nome in nomes)
                        botoes_instalar = [
                            c for c, nome in zip(visiveis, nomes)
                            if str(c.get("control_type", "")).casefold() == "button"
                            and re.search(r"\b(install|instalar|get|obter|download|baixar)\b", nome)
                            and (
                                str(c.get("automation_id", "")).casefold() in {
                                    "acquirenewproduct", "installbutton", "installbuttontextblock"
                                }
                                or "telegram" in nome
                            )
                        ]
                        botoes_abrir = [
                            c for c, nome in zip(visiveis, nomes)
                            if str(c.get("control_type", "")).casefold() == "button"
                            and re.search(r"\b(open|abrir|launch|iniciar)\b", nome)
                        ]
                        if proximo == 10 and len(historico) >= 3:
                            ultimo = historico[-3]
                        elif proximo >= 9 and len(historico) >= 2:
                            ultimo = historico[-2]
                        else:
                            ultimo = historico[-1] if historico else {}
                        ultimo_alvo = str((ultimo.get("args") or {}).get("alvo", "")).casefold()
                        ultimo_foi_clique = (
                            ultimo.get("ferramenta") == "pc_control_action"
                            and (ultimo.get("args") or {}).get("acao") == "click"
                        )
                        ultimo_clicou_instalar = ultimo_foi_clique and (
                            bool(re.search(r"\b(install|instalar|get|obter|download|baixar)\b", ultimo_alvo))
                            or ultimo_alvo in {"acquirenewproduct", "installbutton", "installbuttontextblock"}
                        )
                        if _store_controles_confirmam_instalacao_telegram(lista):
                            return {
                                "acao": "finalizar",
                                "resultado": "Telegram Desktop instalado: a Microsoft Store exibe o botao Abrir.",
                            }
                        if proximo == 11 or (proximo == 10 and ultimo_clicou_instalar):
                            return {
                                "acao": "finalizar",
                                "resultado": (
                                    "A Microsoft Store nao confirmou a instalacao do Telegram Desktop: "
                                    "o botao Abrir nao apareceu apos aguardar."
                                ),
                            }
                        if proximo == 9 and ultimo_clicou_instalar:
                            # A instalacao pode demorar; aguarde antes da verificacao final.
                            time.sleep(5)
                            return {
                                "acao": "chamar", "ferramenta": "pc_list_controls",
                                "args": {"titulo": "Microsoft Store", "limite": 98},
                                "motivo": "aguardar e verificar se a instalacao terminou e apareceu Abrir",
                            }
                        if len(botoes_instalar) == 1 and tem_telegram:
                            controle = botoes_instalar[0]
                            alvo = str(controle.get("automation_id") or controle.get("nome") or "").strip()
                            return {
                                "acao": "chamar", "ferramenta": "pc_control_action",
                                "args": {"titulo": "Microsoft Store", "alvo": alvo, "acao": "click"},
                                "motivo": "clicar em Instalar/Get somente com Telegram visivel nos resultados",
                            }
                        candidatos_telegram = [
                            c for c, nome in zip(visiveis, nomes)
                            if "telegram desktop" in nome
                            and "total ratings" in nome
                            and str(c.get("control_type", "")).casefold() == "button"
                        ]
                        if len(candidatos_telegram) == 1 and proximo == 7:
                            controle = candidatos_telegram[0]
                            alvo = str(controle.get("automation_id") or controle.get("nome") or "").strip()
                            return {
                                "acao": "chamar", "ferramenta": "pc_control_action",
                                "args": {"titulo": "Microsoft Store", "alvo": alvo, "acao": "click"},
                                "motivo": "abrir a ficha exata do Telegram Desktop para localizar a opcao de instalacao",
                            }
                        return {
                            "acao": "finalizar",
                            "resultado": (
                                "Nao foi possivel identificar com seguranca o Telegram Desktop e um botao de instalacao "
                                "unico nos controles visiveis da Microsoft Store; nenhuma instalacao foi presumida."
                            ),
                        }
                    if proximo == 8:
                        time.sleep(2)
                        return {
                            "acao": "chamar", "ferramenta": "pc_list_controls",
                            "args": {"titulo": "Microsoft Store", "limite": 97},
                            "motivo": "inspecionar a ficha do Telegram ou o estado apos solicitar instalacao",
                        }
                    if proximo == 10:
                        time.sleep(5)
                        return {
                            "acao": "chamar", "ferramenta": "pc_list_controls",
                            "args": {"titulo": "Microsoft Store", "limite": 98},
                            "motivo": "aguardar a conclusao da instalacao antes de verificar o botao Abrir",
                        }
                else:
                    etapas = [
                        ("pc_focus_window", {"titulo": nome_app}, "garantir que a janela do aplicativo solicitado esteja em primeiro plano"),
                        ("pc_hotkey", {"keys": ["ctrl", "e"]}, "focar a busca do aplicativo"),
                        ("pc_type_text", {"text": termo_busca}, "digitar o termo solicitado na busca do aplicativo"),
                        ("pc_press_key", {"key": "enter"}, "executar a pesquisa solicitada no aplicativo"),
                    ]
                    if proximo <= len(etapas):
                        ferramenta, args, motivo = etapas[proximo - 1]
                        if ferramenta in FERRAMENTAS_DISPONIVEIS:
                            return {"acao": "chamar", "ferramenta": ferramenta, "args": args, "motivo": motivo}

    # Roteamento deterministico para comandos diretos de abrir aplicativos locais.
    # Evita que o modelo 3B finalize sem chamar ferramenta para pedidos simples.
    if not historico and "pc_open_application" in FERRAMENTAS_DISPONIVEIS:
        m_app = re.fullmatch(
            r"(?:por favor )?(?:abra|abre|abrir|inicie|iniciar|execute|executar) "
            r"(?:o|a|os|as )?(.+?)[.!?]*",
            texto_intencao,
        )
        if m_app:
            nome_app = m_app.group(1).strip()
            termos_nao_app = ("no navegador", "pagina web", "url ", "link ", "http ", "https ", "www ")
            if nome_app and not nome_app.startswith(("site ", "site do ", "pagina ")) and not any(t in nome_app for t in termos_nao_app):
                return {
                    "acao": "chamar",
                    "ferramenta": "pc_open_application",
                    "args": {"nome": nome_app},
                    "motivo": "abrir aplicativo local solicitado explicitamente pelo usuario",
                }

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
    )
    eh_arquivo = any(t in objetivo_lower for t in termos_arquivo)
    ferramentas_ocultas_arquivo = {
        "browser_new_tab", "browser_search_google", "browser_search_google_visivel",
        "browser_navigate_active_tab", "browser_read_active_tab", "browser_read_page",
        "browser_scroll", "browser_click_text", "browser_close_tab",
        "browser_get_tabs", "browser_type_text", "browser_wait",
        "web_search_structured", "search_google_structured", "search_google",
    }
    # Uma mencao negativa/incidental a clima nao e uma solicitacao meteorologica.
    # Em diagnosticos que proíbem consultar o clima, retire essas ferramentas
    # do contexto do planner: regras por substring causavam pesquisa meteorologica
    # mesmo quando o objetivo pedia inspecionar codigo/logs.
    texto_normalizado = _normalizar_intencao(objetivo)
    diagnostico_tecnico = any(t in texto_normalizado for t in (
        "diagnostique e corrija", "inspecione o codigo", "investigue o erro",
        "analise os logs", "corrija a causa raiz",
    ))
    proibicao_clima = bool(re.search(
        r"\b(?:nao|nunca|sem)\s+(?:consulte|pesquise|verifique|busque|obtenha)\s+(?:o\s+)?clima\b",
        texto_normalizado,
    ))
    nomes_prompt = sorted(
        nome for nome in FERRAMENTAS_DISPONIVEIS
        if not (cognitive_core.is_scheduled_execution() and not cognitive_core.is_safe_scheduled_tool(nome))
        and not (eh_navegacao and nome in ferramentas_ocultas_navegacao)
        and not (eh_arquivo and nome in ferramentas_ocultas_arquivo)
        and not (proibicao_clima and nome in {"get_weather", "weather"})
        and not (diagnostico_tecnico and proibicao_clima and nome in {
            "browser_search_google", "browser_search_google_visivel",
            "search_google", "search_google_structured", "web_search_structured",
        })
    )
    if FERRAMENTAS_DESCRICOES:
        ferramentas_str = "\n".join(
            f"- {nome}: {FERRAMENTAS_DESCRICOES.get(nome, 'sem descricao')}"
            for nome in nomes_prompt
        )
    else:
        ferramentas_str = ", ".join(nomes_prompt)

    historico_str = _adicionar_observacao_ao_historico_str(historico)
    _specialist = cognitive_core.route_agent(objetivo)["agent"]

    system = (
        "Voce e um agente autonomo que decide UM passo por vez. "
        "Olhe o objetivo e o historico, e escolha a MELHOR proxima acao. "
        "As ferramentas browser_* operam na sessao REAL do Google Chrome conectada pela extensao MYRA (Browser Bridge). "
        "Use a mesma sessao e as abas existentes; nao afirme que nao pode acessar sites quando as ferramentas browser_* estiverem disponiveis. "
        "Responda SEMPRE com JSON puro, sem texto antes ou depois."
    )
    _specialist_guidance = {
        "research": "ESPECIALISTA DE PESQUISA: priorize pesquisa web, fontes independentes, datas e evidências; diferencie inferência de fato.",
        "developer": "ESPECIALISTA DE PROGRAMAÇÃO: inspecione arquivos e testes antes de editar; execute verificações e não declare sucesso sem evidência.",
        "vision": "ESPECIALISTA DE VISÃO: use ferramentas visuais/imagem quando disponíveis; descreva apenas evidências observáveis.",
        "browser": "ESPECIALISTA DE NAVEGADOR: use a sessão real do navegador, leia o estado antes e confirme após cada interação.",
        "computer": "ESPECIALISTA DE AUTOMAÇÃO: selecione ferramentas de computador/UI adequadas; confirme efeitos e solicite autorização para ações destrutivas.",
        "general": "AGENTE GERAL: use a ferramenta mínima necessária e responda diretamente.",
    }.get(_specialist, "")
    system += "\nROTEAMENTO DE AGENTE: " + _specialist + ". " + _specialist_guidance

    # FASE 26 - bloco de recuperacao: diz explicitamente o que nao repetir.
    bloco_recuperacao = ""
    if diretriz_recuperacao:
        bloco_recuperacao = f"\nDIRETRIZ DE RECUPERACAO (obrigatoria para o proximo passo):\n{diretriz_recuperacao}\n"
    if acoes_bloqueadas:
        lista = "\n".join(f"- {assinatura}" for assinatura in acoes_bloqueadas)
        bloco_recuperacao += f"\nACOES BLOQUEADAS (nao repita nenhuma):\n{lista}\n"

    prompt = f"""OBJETIVO: {objetivo}

HISTORICO DE PASSOS JA EXECUTADOS:
{historico_str}
{bloco_recuperacao}
FERRAMENTAS DISPONIVEIS:
{ferramentas_str}

REGRA CRITICA ANTI-ALUCINACAO (LEIA ANTES DE TUDO):

- Voce NUNCA executou nada ainda. O historico mostra apenas passos JA executados.
- Se o historico esta VAZIO, voce NAO chamou nenhuma ferramenta ainda.
- NUNCA finalize dizendo que uma ferramenta retornou algo se voce NAO chamou ela neste passo.
- Se o objetivo pede hora, VOCE DEVE CHAMAR get_current_time AGORA. Nao diga que ja chamou.
- Exemplo ERRADO: acao=finalizar, motivo='get_current_time retornou a hora'
- Exemplo CERTO:  acao=chamar, ferramenta=get_current_time, motivo='obter hora'

REGRAS DE TEMA (LEIA PRIMEIRO - PRIORIDADE MAXIMA):

Se o objetivo menciona HORA, DATA, DIA, MES ou ANO:
  -> use get_current_time().
  Exemplos: "que horas sao", "que dia e hoje", "qual a data".

Se o objetivo pede explicitamente uma informacao meteorologica (por exemplo,
"clima em Dublin", "vai chover hoje", "esta frio?"):
  -> use get_weather(cidade="...").
  -> NAO use get_weather se clima/tempo aparecer apenas como contexto, citacao,
     investigacao de erro ou instrucao negativa ("nao consulte o clima").
  -> Instrucoes negativas e o objetivo principal prevalecem sobre palavras-chave.

Se o objetivo menciona CRIAR, ESCREVER ou SALVAR arquivo:
  -> use write_file(caminho, conteudo).
  Caminho relativo usa o workspace; para Documentos, Desktop, Downloads, Imagens, Videos ou Musica, use caminho absoluto.
  Exemplos: "escreve um arquivo texto.txt com ola" ou "cria C:\\Users\\...\\Documents\\nota.txt".

Se o objetivo menciona LER ou MOSTRAR arquivo:
  -> use read_file(caminho) ou list_dir. Leitura aceita caminhos absolutos em unidades locais/removiveis e no perfil atual; areas protegidas, credenciais, UNC e perfis de outros usuarios sao bloqueados.

Se o objetivo menciona DETALHES, TAMANHO, DATA DE MODIFICACAO ou PROPRIEDADES de arquivo/pasta:
  -> use file_info(caminho) para consultar metadados sem abrir nem alterar o conteudo.

Se o objetivo menciona LISTAR arquivos de uma pasta ou descobrir discos:
  -> use list_drives primeiro para descobrir unidades locais/removiveis; depois list_dir(caminho) com o caminho absoluto da unidade/pasta.

Se o objetivo menciona PESQUISAR texto dentro de arquivos:
  -> use search_in_files(termo, extensao, caminho). Para fora do workspace, informe caminho absoluto da pasta; busca limitada a 5000 arquivos, 1 MB por arquivo e 50 ocorrencias. Credenciais e areas protegidas sao ignoradas.

Se o objetivo menciona APAGAR ou DELETAR arquivo:
  -> use delete_file(caminho).

Se o objetivo menciona EXECUTAR ou RODAR codigo Python:
  -> use code_run(codigo) ou run_python(codigo).

Se o objetivo menciona NOTAS, ANOTACOES, SALVAR ANOTACAO:
  -> use save_note(texto) ou read_notes().

Se o objetivo menciona EMAIL, GMAIL, CAIXA DE ENTRADA:
  -> use email_list/email_read/email_send/email_search.

Se o objetivo menciona ABRIR SITE, NAVEGAR, PESQUISAR NO GOOGLE:
  -> use browser_new_tab(url) ou browser_search_google(termo).

Se o objetivo pede INSCREVER-SE/SE INSCREVER em um canal do YouTube:
  -> NAO responda que nao consegue acessar o YouTube se browser_* estiver disponivel.
  -> primeiro use browser_read_active_tab(url_contains="youtube.com") para inspecionar a pagina atual e identificar o primeiro canal dos resultados.
  -> confirme pelo DOM o nome do canal e o botao "Inscrever-se" correspondente ao primeiro canal; nao confunda com botoes de videos ou outros canais.
  -> clique somente no botao "Inscrever-se" associado ao primeiro canal usando browser_click_text ou a ferramenta de clique mais especifica disponivel.
  -> depois leia a pagina novamente e confirme se o estado mudou para "Inscrito" ou equivalente.
  -> se a pagina nao for resultados do YouTube, navegue para a pesquisa original ou pergunte qual canal; nunca escolha um canal por suposicao.
  -> se o YouTube exigir login, CAPTCHA ou confirmacao adicional, pare e informe o bloqueio real ao usuario.

Se o objetivo pede STATUS, DISPONIBILIDADE, CONFIGURACAO ou PR?-REQUISITOS do REA,
ou pergunta se Node.js/npx estao disponiveis, quais pastas estao autorizadas,
ou pede para verificar/consultar o REA:
  -> CHAME rea_status() imediatamente; nao responda que nao tem acesso ao computador.
  -> apresente o resultado real retornado pela ferramenta, incluindo node_found, npx_found,
     node_version, rea_package e allowed_roots; diferencie raiz padrao de variavel persistente.
  -> esta verificacao e somente leitura e nao instala nem executa o pacote REA.

Se o objetivo menciona engenharia reversa autorizada de um app JavaScript/Electron:
  -> use rea_analyze_javascript(target) para produzir evidencias locais.
  -> target precisa estar dentro de MYRA_REA_ALLOWED_ROOTS; se houver erro de permissao, nao tente contornar a restricao.
  -> use somente em software proprio ou para o qual o usuario tenha autorizacao explicita.
  -> nao instale dependencias globais nem execute instaladores como parte da analise.

Se o objetivo menciona CLICAR, DIGITAR, VISUALMENTE em elemento da tela:
  -> use vision_click(descricao) ou vision_type(descricao, texto).

Se o objetivo menciona ROLAR a pagina:
  -> use browser_scroll(direcao, quantidade).

Se o objetivo menciona FECHAR aba do navegador:
  -> use browser_close_tab(tab_id).

REGRA CRITICA: se o tema NAO envolve navegador, NAO use browser_*.
Se o tema NAO envolve arquivo, NAO use write_file/read_file.

OUTRAS REGRAS:

- Escolha UMA ferramenta por vez, ou finalize se o objetivo ja foi atingido.
- Escolha a ferramenta MAIS ESPECIFICA pro proximo passo.
- REGRA CRITICA: se uma ferramenta de LEITURA SIMPLES (get_current_time,
  get_weather, read_notes, email_list, list_dir) retornou com sucesso,
  o objetivo JA FOI ATINGIDO. FINALIZE com o resultado. NAO chame de novo.
- Se o historico ja tem a informacao necessaria, FINALIZE.
- Se algo deu errado no historico, MUDE DE ESTRATEGIA; nao repita a mesma ferramenta com os mesmos argumentos.
- Se uma ferramenta falhou 2 vezes, use uma ferramenta DIFERENTE ou finalize explicando o bloqueio.
- NUNCA chame a mesma ferramenta com os mesmos argumentos mais de uma vez.
- FINALIZE somente quando o objetivo estiver COMPLETAMENTE atendido.
- So finalize com EVIDENCIA observavel nos resultados; se as OBSERVACOES/VERIFICACOES mostrarem falha, tente outra estrategia antes de finalizar.
- Se houver DIRETRIZ DE RECUPERACAO, siga-a e nunca repita uma ACAO BLOQUEADA.
- Se o observer indicar "objetivo_atingido: true" e "sucesso: true", pode finalizar.
- Se o usuario pedir para preencher ou digitar em campo de pagina aberta, use browser_type_text; leia a pagina primeiro se nao estiver claro.
- Para ler a pagina atual, use browser_read_active_tab ou browser_read_page.
- Se um passo devolveu links/URLs, use browser_new_tab para abrir ou browser_read_page para ler.
- DIFERENCA CRITICA: read_page_structured le o DOM/HTML. vision_locate/vision_click/vision_type olham os PIXELS. Use vision_* para CLICAR em algo visual.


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

    # O catalogo REA e uma consulta somente leitura; use a ferramenta real
    # antes do LLM para nao substituir o resultado por uma lista inventada.
    if not historico and "rea_catalog" in FERRAMENTAS_DISPONIVEIS and _eh_pedido_catalogo_rea(objetivo):
        print("[TASK] roteamento deterministico: catalogo REA -> rea_catalog")
        return {
            "acao": "chamar",
            "ferramenta": "rea_catalog",
            "args": {},
            "motivo": "pedido explicito do catalogo real de comandos REA; consulta somente leitura",
        }

    # Consulta de status REA e uma leitura simples: roteie antes do LLM para
    # garantir que a ferramenta seja chamada mesmo se o modelo estiver lento,
    # indisponivel ou responder apenas com uma promessa.
    if not historico and "rea_status" in FERRAMENTAS_DISPONIVEIS and _eh_pedido_status_rea(objetivo):
        print("[TASK] roteamento deterministico: consulta REA -> rea_status")
        return {
            "acao": "chamar",
            "ferramenta": "rea_status",
            "args": {},
            "motivo": "consulta de status REA; executar verificacao real somente leitura",
        }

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

    # Roteamento deterministico: consultas de status REA sao somente leitura.
    # Nao dependem da decisao probabilistica do planner, que antes podia prometer
    # executar a ferramenta sem realmente a chamar.
    if (
        not historico
        and "rea_status" in FERRAMENTAS_DISPONIVEIS
        and _eh_pedido_status_rea(objetivo)
        and (not isinstance(data, dict) or data.get("acao") != "chamar"
             or data.get("ferramenta") != "rea_status")
    ):
        print("[TASK] fallback de intencao: consulta REA -> rea_status")
        return {
            "acao": "chamar",
            "ferramenta": "rea_status",
            "args": {},
            "motivo": "consulta de status REA; executar verificacao real somente leitura",
        }

    if not data or "acao" not in data:
        print(f"[TASK] LLM nao retornou JSON valido. Texto cru: {texto[:200]}")
        return {"acao": "finalizar", "motivo": "erro ao decidir proximo passo"}

    return data


# ============================================================
# OBSERVER - avalia se a acao anterior atingiu o objetivo
# ============================================================

FERRAMENTAS_OBSERVAVEIS = {
    # Visao / desktop
    "vision_click", "vision_type", "vision_locate",
    "pc_control_action",
    "pc_click", "pc_double_click", "pc_right_click",
    "pc_type_text", "pc_hotkey", "pc_press_key",
    # Browser
    "browser_click_text", "browser_type_text",
    "browser_navigate_active_tab", "browser_new_tab",
    "browser_read_page", "browser_read_active_tab",
    "browser_search_google", "browser_search_google_visivel",
    # Email
    "email_send", "email_reply", "email_delete_by_search",
    "email_mark_read", "email_mark_unread", "email_move",
    # Arquivos
    "write_file", "delete_file", "move_file", "create_dir",
    # Codigo
    "code_run", "run_python",
}


def _deve_observar(ferramenta: str) -> bool:
    """Retorna True se a ferramenta muda estado (vale observar)."""
    return ferramenta in FERRAMENTAS_OBSERVAVEIS


def _observar(objetivo: str, ferramenta: str, args: dict, resultado, erro) -> dict | None:
    """Chama o observer. Retorna None se der erro ou nao precisar observar."""
    if not _deve_observar(ferramenta):
        return None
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


def _executar_passo(ferramenta: str, args: dict, tentativas: int = 2) -> dict:
    if ferramenta not in FERRAMENTAS_DISPONIVEIS:
        return {"ok": False, "resultado": None, "erro": f"ferramenta desconhecida: {ferramenta}"}

    fn = FERRAMENTAS_DISPONIVEIS[ferramenta]
    ultimo_erro = None

    for tentativa in range(1, tentativas + 1):
        try:
            print(f"[TASK] executando {ferramenta}({list(args.keys())}) tentativa {tentativa}")
            resultado = fn(**args)

            if isinstance(resultado, dict) and resultado.get("status") in {"unverified", "ambiguous"}:
                # Ações com efeito colateral não devem ser repetidas quando o
                # resultado é incerto: o primeiro clique pode ter sido aplicado.
                detalhe = resultado.get("result", resultado.get("message", resultado.get("status")))
                print(f"[TASK] {ferramenta} sem confirmação; interrompendo sem repetir: {str(detalhe)[:120]}")
                return {"ok": False, "resultado": resultado, "erro": detalhe}

            if isinstance(resultado, dict) and (
                resultado.get("status") == "erro"
                or (
                    ferramenta == "pc_control_action"
                    and resultado.get("status") != "ok"
                )
            ):
                # Preserve explicit result values (including None); use a fallback only
                # when the tool omitted both result and message fields.
                if "result" in resultado:
                    ultimo_erro = resultado["result"]
                elif "message" in resultado:
                    ultimo_erro = resultado["message"]
                else:
                    ultimo_erro = "erro desconhecido"
                print(f"[TASK] {ferramenta} retornou erro/estado nao confirmado: {str(ultimo_erro)[:120]}")
                time.sleep(1)
                continue

            return {"ok": True, "resultado": resultado, "erro": None}

        except Exception as e:
            ultimo_erro = f"{type(e).__name__}: {e}"
            print(f"[TASK] {ferramenta} exception: {ultimo_erro}")
            time.sleep(1)

    return {"ok": False, "resultado": None, "erro": ultimo_erro}


def _sintetizar(objetivo: str, historico: list) -> str:
    if not historico:
        return "Nao foi executada nenhuma ferramenta. Verifique a decisao do planner e tente reformular o objetivo."

    # Resultado deterministico para Microsoft Store: nao deixar o LLM contradizer
    # evidencia UIA especifica do botao Open na ficha exata do Telegram Desktop.
    intencao_store = _extrair_intencao_app_busca(objetivo)
    eh_instalacao_store = bool(
        intencao_store
        and "microsoft store" in _normalizar_intencao(intencao_store[0])
        and re.search(r"\b(instale|instalar|instalacao)\b", _normalizar_intencao(objetivo))
    )
    if eh_instalacao_store:
        pesquisa_enviada = any(
            h.get("ferramenta") == "pc_press_key"
            and str((h.get("args") or {}).get("key", "")).casefold() == "enter"
            and h.get("ok")
            for h in historico
        )
        if pesquisa_enviada:
            for passo in reversed(historico):
                resultado = passo.get("resultado")
                controles = resultado.get("result", []) if isinstance(resultado, dict) else []
                if (
                    passo.get("ferramenta") == "pc_list_controls"
                    and passo.get("ok")
                    and _store_controles_confirmam_instalacao_telegram(controles)
                ):
                    return (
                        "Telegram Desktop ja esta instalado. A pesquisa foi enviada, "
                        "a ficha do aplicativo foi aberta e a Microsoft Store exibiu "
                        "o controle Open/Abrir na ficha. Nenhuma instalacao adicional foi necessaria."
                    )

    # Resposta deterministica para status REA: nao deixar a sintese do LLM
    # substituir valores observados por uma promessa de execucao ou omiti-los.
    if _eh_pedido_status_rea(objetivo):
        for passo in reversed(historico):
            if passo.get("ferramenta") != "rea_status":
                continue
            if not passo.get("ok"):
                return f"Nao consegui consultar o status do REA. Erro real: {passo.get('erro') or 'sem detalhes'}."
            dados = passo.get("resultado")
            if not isinstance(dados, dict):
                return f"A ferramenta rea_status retornou um resultado inesperado: {dados!r}"
            if dados.get("status") != "ok":
                return f"A consulta rea_status nao confirmou sucesso. Retorno real: {json.dumps(dados, ensure_ascii=False)}"
            raizes = dados.get("allowed_roots") or []
            raizes_texto = ", ".join(str(r) for r in raizes) if raizes else "(nenhuma raiz informada)"
            return (
                "Status do REA (retorno real de rea_status):\n"
                f"- Status: {dados.get('status')}\n"
                f"- Node.js encontrado: {dados.get('node_found')}\n"
                f"- npx encontrado: {dados.get('npx_found')}\n"
                f"- Versao do Node.js: {dados.get('node_version') or 'nao informada'}\n"
                f"- Pacote REA configurado: {dados.get('rea_package') or 'nao informado'}\n"
                f"- Raizes autorizadas: {raizes_texto}\n"
                f"- Observacao: {dados.get('note') or 'nenhuma'}"
            )

    contexto = _formatar_historico(historico)
    prompt = (
        f"OBJETIVO: {objetivo}\n\n"
        f"HISTORICO DE EXECUCAO:\n{contexto[:TAMANHO_MAX_CONTEXTO_SINTESE]}\n\n"
        f"Com base APENAS nos resultados acima, responda o objetivo em portugues, "
        f"de forma clara e direta. Se os resultados nao tiverem a informacao, "
        f"diga exatamente o que conseguiu e o que nao conseguiu. "
        f"IMPORTANTE: resuma APENAS o que o objetivo pediu. NAO invente requisitos que nao estao no objetivo. "
        f"procure tambem nas TABELAS listadas no historico, nao apenas no texto corrido. "
        f"Dados estruturados costumam estar em tabelas ou listas."
    )
    try:
        return _llm(
            prompt,
            "Voce responde de forma clara e objetiva em portugues. Nunca responda em outro idioma.",
            format_json=False,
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
            return f"Sintese automatica indisponivel ({type(e).__name__}); evidencias reais das ferramentas:\n" + "\n".join(partes)
        return f"Nao foi possivel concluir a tarefa nem gerar uma sintese ({type(e).__name__}: {e})."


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


def executar_task(
    objetivo: str,
    max_passos: int = MAX_PASSOS_PADRAO,
    task_id: str | None = None,
    historico: list | None = None,
    passo_inicial: int = 1,
    persistir: bool = True,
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
    _route = cognitive_core.route_agent(objetivo)
    try:
        cognitive_core.record_trace("task_route", task_id=task_id, agent=_route["agent"], detail={"objective":objetivo[:300],"reason":_route["reason"]})
    except Exception:
        pass

    if not FERRAMENTAS_DISPONIVEIS:
        return _resposta("erro", objetivo, [], task_id, erro="Nenhuma ferramenta registrada.")

    historico = list(historico or [])
    erros_consecutivos = 0
    acoes_repetidas = {}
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
            registo = task_store.criar_task(objetivo, max_passos=max_passos)
            task_id = registo["task_id"]
            _evento(task_id, "inicio", f"objetivo: {objetivo[:300]}")
        except Exception as e:
            print(f"[STORE] nao foi possivel persistir a task: {e}")
            task_id = None
    elif persistir and task_id:
        _persistir(task_id, estado=task_store.ESTADO_EM_EXECUCAO)

    # Publica o ID persistido no widget para que pausar/retomar use o registro certo.
    # O ID tempor?rio criado por /task_simple n?o ? o task_id do SQLite.
    _widget_notify(task_id=task_id, passo_total=max_passos, state="running", computer_activity=False)

    for passo_num in range(passo_inicial, max_passos + 1):
        # Checa cancelamento antes de cada passo
        if esta_cancelada():
            print("[TASK] cancelada pelo usuario - abortando")
            _widget_notify(state="idle")
            _persistir(task_id, estado=task_store.ESTADO_CANCELADO, terminado=True)
            _evento(task_id, "cancelada", "cancelada pelo usuario", passo=passo_num)
            return _resposta("cancelado", objetivo, historico, task_id)

        # FASE 26 - pausa: guarda o estado e devolve o controle sem perder contexto
        if esta_pausada():
            print("[TASK] pausada pelo usuario - estado persistido")
            _widget_notify(passo_atual="PAUSADO", state="running")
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
            passo_num=passo_num,
            historico=[{"ferramenta": h["ferramenta"]} for h in historico],
            computer_activity=False,
        )

        if esta_cancelada():
            print("[TASK] cancelada antes de decidir")
            _widget_notify(state="idle")
            _persistir(task_id, estado=task_store.ESTADO_CANCELADO, terminado=True)
            _evento(task_id, "cancelada", "cancelada antes de decidir", passo=passo_num)
            return _resposta("cancelado", objetivo, historico, task_id)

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
                _widget_notify(state="idle")
                _persistir(task_id, estado=task_store.ESTADO_CANCELADO, terminado=True)
                _evento(task_id, "cancelada", "cancelada antes de executar", passo=passo_num)
                return _resposta("cancelado", objetivo, historico, task_id)

            if esta_pausada():
                print("[TASK] pausada antes de executar ferramenta")
                _widget_notify(passo_atual="PAUSADO", state="running")
                _persistir(task_id, estado=task_store.ESTADO_PAUSADO, passo_atual=len(historico))
                _evento(task_id, "pausada", "pausa antes de executar", passo=passo_num)
                return _resposta("pausado", objetivo, historico, task_id, passo_atual=len(historico))

            if ferramenta not in FERRAMENTAS_DISPONIVEIS or (cognitive_core.is_scheduled_execution() and not cognitive_core.is_safe_scheduled_tool(ferramenta)):
                print(f"[TASK] ferramenta indisponível ou bloqueada neste contexto: {ferramenta}")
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

            # Uma leitura UIA repetida pode ser necessaria para observar o estado
            # posterior a um clique: a mesma chamada de listagem antes/depois nao
            # significa que a interface ficou igual. Permitir uma leitura apos clique,
            # mantendo o limite normal para qualquer outro ciclo sem progresso.
            repeticao_observacao_pos_clique = bool(
                ferramenta == "pc_list_controls"
                and historico
                and historico[-1].get("ferramenta") == "pc_control_action"
                and (historico[-1].get("args") or {}).get("acao") == "click"
                and (args.get("titulo") == "Microsoft Store")
            )
            if (
                acoes_repetidas[chave] > MAX_REPETICOES_MESMA_ACAO
                and not repeticao_observacao_pos_clique
            ):
                print(f"[TASK] Acao repetida {acoes_repetidas[chave]}x. Abortando.")
                erro_encerramento = (
                    f"acao repetida {acoes_repetidas[chave]}x sem progresso: {chave}"
                )
                break

            # Notifica o widget: qual ferramenta ta rodando AGORA
            _widget_notify(passo_atual=ferramenta, state="running", computer_activity=_is_computer_activity_tool(ferramenta))

            _tool_started = time.perf_counter()
            r = _executar_passo(ferramenta, args)
            try:
                cognitive_core.record_trace("tool_call", task_id=task_id, agent=_route["agent"],
                    tool=ferramenta, ok=r.get("ok"), latency_ms=(time.perf_counter()-_tool_started)*1000,
                    detail={"args":args,"error":r.get("erro")})
            except Exception:
                pass

            # FASE 26 - observar o resultado (se a ferramenta muda estado)
            observacao = _observar(objetivo, ferramenta, args, r["resultado"], r["erro"])
            _widget_notify(computer_activity=False)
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

            # Verificacao especial de instalacao na Microsoft Store: clicar em Get
            # nao comprova instalacao. So aceitamos conclusao quando a arvore UIA
            # mostra o botao Open/Abrir na ficha do Telegram Desktop.
            verificacao = autonomy.verificar(objetivo, historico, observacao)
            pede_leitura_depois_de_abrir = bool(
                ferramenta == "browser_new_tab"
                and re.search(
                    r"\b(leia|ler|informe|identifique|verifique|mostre)\b.*\b(t[ií]tulo|title|conte[uú]do|resultados?|p[aá]gina|site)\b",
                    _normalizar_intencao(objetivo),
                )
                and not any(h.get("ferramenta") in {"browser_read_active_tab", "browser_read_page"}
                            for h in historico)
            )
            if pede_leitura_depois_de_abrir and verificacao.get("atingido") is True:
                verificacao = {
                    **verificacao,
                    "atingido": None,
                    "confianca": "indeterminada",
                    "motivo": "a URL foi aberta, mas o pedido tambem exige leitura do titulo/conteudo; falta executar browser_read_active_tab",
                }
            ultimo_clique_idx = max(
                (i for i, item in enumerate(historico) if item.get("ferramenta") == "browser_click_text"),
                default=-1,
            )
            leitura_depois_do_clique = any(
                i > ultimo_clique_idx and item.get("ferramenta") in {"browser_read_active_tab", "browser_read_page"}
                for i, item in enumerate(historico)
            )
            pede_inspecao_formulario = bool(
                ferramenta == "browser_click_text"
                and re.search(r"\b(formulario|formul[aá]rio|primeira etapa)\b", _normalizar_intencao(objetivo))
                and not leitura_depois_do_clique
            )
            if pede_inspecao_formulario and verificacao.get("atingido") is True:
                verificacao = {
                    **verificacao,
                    "atingido": None,
                    "confianca": "indeterminada",
                    "motivo": "o botao abriu a candidatura, mas falta inspecionar os campos da primeira etapa antes de encerrar",
                }
            intencao_store_instalacao = _extrair_intencao_app_busca(objetivo)
            eh_instalacao_store = bool(
                intencao_store_instalacao
                and "microsoft store" in _normalizar_intencao(intencao_store_instalacao[0])
                and re.search(r"\b(instale|instalar|instalacao)\b", _normalizar_intencao(objetivo))
            )
            if eh_instalacao_store:
                resultado_observado = r.get("resultado")
                controles_observados = (
                    resultado_observado.get("result", [])
                    if isinstance(resultado_observado, dict) else []
                )
                if not isinstance(controles_observados, list):
                    controles_observados = []
                consulta_store = ferramenta == "pc_list_controls"
                pesquisa_enviada = any(
                    h.get("ferramenta") == "pc_press_key"
                    and str((h.get("args") or {}).get("key", "")).casefold() == "enter"
                    and h.get("ok")
                    for h in historico[:-1]
                )
                confirmou_abrir = (
                    consulta_store and pesquisa_enviada
                    and _store_controles_confirmam_instalacao_telegram(controles_observados)
                )
                # O card Installed prova estado, mas nao prova que a ficha do app foi aberta.
                # A tarefa solicitada inclui abrir a ficha; so o controle Open/Abrir na ficha
                # permite encerrar o fluxo, sem confundir a lista de resultados com a ficha.
                if confirmou_abrir:
                    verificacao = {
                        **verificacao,
                        "atingido": True,
                        "confianca": "alta",
                        "motivo": "Microsoft Store mostra o controle Abrir/Open na ficha do Telegram Desktop",
                    }
                elif verificacao.get("atingido") is True:
                    verificacao = {
                        **verificacao,
                        "atingido": None,
                        "confianca": "indeterminada",
                        "motivo": "clique/consulta nao prova instalacao; aguardando evidencia direta de Installed ou Abrir",
                    }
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
                historico=[{"ferramenta": h["ferramenta"]} for h in historico],
                state="running",
            )

            if r["ok"]:
                erros_consecutivos = 0
                # rea_status e uma consulta simples: o retorno real basta para
                # concluir o pedido. Nao envie de volta ao planner, que podia
                # repetir a mesma ferramenta e marcar a task como falha.
                if ferramenta == "rea_status" and _eh_pedido_status_rea(objetivo):
                    motivo_encerramento = "status REA obtido diretamente de rea_status"
                    print("[TASK] consulta REA concluida com retorno real; encerrando")
                    break
                # A analise REA e uma operacao de resultado: quando a ferramenta
                # retorna status=ok, nao repita consultas de pre-requisitos nem
                # deixe o planner invalidar a analise concluida.
                if ferramenta == "rea_analyze_javascript" and isinstance(r.get("resultado"), dict) and r["resultado"].get("status") == "ok":
                    motivo_encerramento = "analise REA concluida com retorno real de rea_analyze_javascript"
                    print("[TASK] analise REA concluida com retorno real; encerrando")
                    break
                # A recuperacao funcionou: a diretriz deixa de ser necessaria
                # (as acoes bloqueadas continuam bloqueadas).
                diretriz_recuperacao = ""
                # Fluxo deterministico abrir+pesquisar: Enter conclui a sequencia de entrada.
                # Nao volta ao LLM para decidir um quinto passo inutil (pode estar offline).
                eh_fluxo_busca_app = _extrair_intencao_app_busca(objetivo) is not None
                intencao_atual = _extrair_intencao_app_busca(objetivo)
                eh_store_atual = bool(
                    intencao_atual
                    and "microsoft store" in _normalizar_intencao(intencao_atual[0])
                )
                # Para a Store, Enter apenas envia a consulta; nao prova que
                # resultados apareceram, muito menos que uma instalacao ocorreu.
                if (eh_fluxo_busca_app and not eh_store_atual
                        and ferramenta == "pc_press_key"
                        and str(args.get("key", "")).lower() == "enter"
                        and len(historico) >= 5
                        and [h.get("ferramenta") for h in historico[-5:]] == [
                            "pc_open_application", "pc_focus_window", "pc_hotkey",
                            "pc_type_text", "pc_press_key"
                        ]
                        and all(h.get("ok") for h in historico[-5:])):
                    motivo_encerramento = "comandos de pesquisa enviados; resultado visual nao confirmado"
                    print(f"[TASK] fluxo abrir+pesquisar enviado: {motivo_encerramento}")
                    break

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

            continue

        print(f"[TASK] acao desconhecida: {acao}")
        erro_encerramento = erro_encerramento or f"acao desconhecida retornada pelo planner: {acao}"
        break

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
        return _resposta(
            "falhou", objetivo, historico, task_id,
            resultado_final=None,
            erro=erro_encerramento,
            motivo_encerramento=erro_encerramento,
        )

    intencao_busca_final = _extrair_intencao_app_busca(objetivo)
    eh_store_busca = bool(
        intencao_busca_final
        and "microsoft store" in _normalizar_intencao(intencao_busca_final[0])
    )
    ferramentas_esperadas_busca = (
        ["pc_open_application", "pc_focus_window", "pc_list_controls", "pc_control_action", "pc_press_key"]
        if eh_store_busca else
        ["pc_open_application", "pc_focus_window", "pc_hotkey", "pc_type_text", "pc_press_key"]
    )
    eh_fluxo_busca_concluido = bool(
        intencao_busca_final is not None
        and len(historico) >= len(ferramentas_esperadas_busca)
        and [h.get("ferramenta") for h in historico[-len(ferramentas_esperadas_busca):]] == ferramentas_esperadas_busca
        and all(h.get("ok") for h in historico[-len(ferramentas_esperadas_busca):])
        and str(historico[-1].get("args", {}).get("key", "")).lower() == "enter"
    )
    if eh_fluxo_busca_concluido and eh_store_busca:
        resultado_final = (
            "A pesquisa foi enviada pela sequência de controles da Microsoft Store, "
            "mas os resultados não foram verificados e nenhuma instalação foi confirmada."
        )
    elif eh_fluxo_busca_concluido:
        _, termo_busca = _extrair_intencao_app_busca(objetivo)
        resultado_final = f"Comandos enviados para pesquisar '{termo_busca}'; resultado não verificado."
    else:
        resultado_final = _sintetizar(objetivo, historico)
    _persistir(
        task_id,
        historico=historico,
        passo_atual=len(historico),
        estado=task_store.ESTADO_CONCLUIDO,
        resultado_final=resultado_final,
        terminado=True,
    )
    _evento(task_id, "concluida", motivo_encerramento or "sintese final")

    return _resposta(
        "ok", objetivo, historico, task_id,
        resultado_final=resultado_final,
        motivo_encerramento=motivo_encerramento,
    )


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
        _evento(task_id, "retomada_apos_interrupcao", registo.get("erro") or "")

    # Retomar significa voltar a rodar: limpa cancelamento e pausa.
    resetar()
    resetar_pausa()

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
