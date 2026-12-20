import asyncio
from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import os
import sys
from pathlib import Path
import subprocess
import tempfile
import datetime
import time
import threading
# Import com efeito: no Windows, todo subprocesso filho (git, pip,
# powershell, cargo...) nasce sem janela de terminal. Sem isto o
# backend oculto (pythonw) abria 3-4 terminais durante a atualizacao.
from tasks import console as _console  # noqa: F401
from tasks.cancel_state import marcar_cancelada, marcar_pausada, resetar, resetar_pausa
from tasks import execution as _execution
from tasks import task_store as _task_store
import json
import hashlib
import urllib.request
import urllib.parse
import urllib.error
import re as _re
from tasks.simple_task import executar_task, listar_tasks_pendentes, registrar_ferramenta
from tasks import structured_tools as st
from tasks import browser_cdp as browser_cdp
from tasks import rea_tools as rea_tools
from tasks import remote_access as remote_access
from tasks.telegram_bot import criar_bot_do_ambiente
from tasks.remote_api_auth import validar_token_remoto
from tasks.local_auth import LocalAuthMiddleware, auth_headers, auth_mode
from tasks import intent_router as _intent_router
from tasks import identity as _identity
from tasks import conversation_context as _conv_ctx
from tasks import user_data as _user_data
from tasks import updater as _updater
from tasks import file_reader as _file_reader
from tasks import file_tools as _file_tools
from tasks import daily_briefing as _daily_briefing
try:
    from tasks import plugin_config as _plugin_config_boot
    _plugin_config_boot.aplicar_ambiente()  # config guardada vale desde o arranque
except Exception:
    pass
from tasks import agenda as _agenda
from tasks import gps as _gps
from tasks import music as _music_mod
from tasks import prompt_direct as _prompt_direct
from tasks import turn_queue as _turn_queue

def _music_prompt(texto):
    try:
        return _music_mod.handle_music_prompt(texto)
    except Exception:
        return None

def _direct_prompt(texto):
    try:
        return _prompt_direct.handle_direct_prompt(texto)
    except Exception:
        return None

def _deterministic_prompt(texto):
    """Mesmo roteiro direto em chat, widget/tarefa e voz."""
    saud = _saudacao(texto)
    if saud:
        return None, saud
    return (_music_prompt(texto)
            or _agenda.handle_event_suggestion_reply(texto)
            or _direct_prompt(texto)
            or _gps.handle_gps_prompt(texto)
            or _agenda.handle_agenda_prompt(texto)
            or _agenda.detect_event_suggestion(texto))

def _saudacao(texto):
    """Saudação curta responde direto, sem depender do modelo local."""
    t = _re.sub(r"[^a-zà-ÿ ]", "", str(texto or "").strip().lower()).strip()
    if t in ("oi", "olá", "ola", "hey", "hello", "hi", "e aí", "e ai"):
        return "Oi! Como posso ajudar?"
    if t in ("bom dia", "boa tarde", "boa noite", "good morning",
             "good afternoon", "good evening"):
        return t.capitalize() + "! Como posso ajudar?"
    if t in ("obrigado", "obrigada", "valeu", "thanks", "thank you"):
        return "De nada! Precisa de mais alguma coisa?"
    return None

# A consola do Windows costuma usar cp1252: um print com emoji (ex.: um nome de
# ficheiro vindo do planner/utilizador) levantava UnicodeEncodeError e derrubava
# a rota com HTTP 500. Forca UTF-8 com substituicao para nunca falhar por print.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

telegram_bot = criar_bot_do_ambiente()


def _warmup_modelo_local():
    """Pre-carrega o modelo de conversa no Ollama (fundo, local).

    O primeiro pedido depois de abrir a Myra pagava o cold start
    inteiro (carregar GBs) antes do primeiro token. Isto corre em
    thread, so com Ollama ja a responder e modelo instalado, sem
    rede externa e sem custo; MYRA_WARMUP=0 desliga. Falha em
    silencio: aquecer nunca pode partir o arranque.
    """
    if os.environ.get("MYRA_WARMUP", "").strip() in ("0", "false", "nao"):
        return
    try:
        from tasks import local_models as _lm
        from tasks import model_index as _mi
        from tasks import user_data as _ud
        detected = _lm.detect(start_service=False)
        if not detected.get("ollama_running"):
            return
        models = [m for m in detected["models"]
                  if m.get("fonte") == "ollama" and m.get("disponivel")
                  and m.get("chat", True)]
        if not models:
            return
        _mi.enrich(models, {})
        settings = _ud.load_settings() or {}
        routed = _mi.route(models, "ola", mode=settings.get("model_mode") or "equilibrio",
                           selected=settings.get("chat_model") or "",
                           auto=settings.get("model_routing_auto", True))
        model = routed.get("escolhido")
        if not model:
            return
        body = json.dumps({"model": model, "prompt": "oi", "stream": False,
                           "keep_alive": os.environ.get("MYRA_KEEP_ALIVE", "").strip() or "30m",
                           "options": {"num_predict": 1, "num_ctx": 4096}}).encode("utf-8")
        req = urllib.request.Request(
            _lm.ollama_base() + "/api/generate", data=body,
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=180) as resp:
            resp.read()
        print(f"[WARMUP] modelo {model} carregado e quente (keep_alive)")
    except Exception as exc:
        print(f"[WARMUP] nao foi possivel pre-carregar: {type(exc).__name__}")


@asynccontextmanager
async def _lifespan(_app):
    # Bot do próprio usuário: com token local, escuta (pareamento/allowlist
    # decidem quem pode usar; terceiros são ignorados).
    if telegram_bot.token:
        resultado = telegram_bot.start()
        print("[TELEGRAM] bot habilitado por configuracao de ambiente" if resultado.get("status") == "ok"
              else "[TELEGRAM] configuracao encontrada, mas o bot nao iniciou")
    threading.Thread(target=_warmup_modelo_local, daemon=True,
                     name="myra-warmup").start()
    try:
        yield
    finally:
        telegram_bot.stop()


app = FastAPI(lifespan=_lifespan)

# Autenticação local obrigatória por padrão. remote/v1 mantém o
# esquemas próprios. MYRA_AUTH_MODE=warn/off existe apenas para transição e
# rollback controlado; o padrão seguro é enforce.
app.add_middleware(LocalAuthMiddleware)

# CORS restrito às origens locais reais. Clientes não-navegador não dependem
# de CORS. MYRA_CORS_ORIGINS aceita lista separada por vírgulas para ajustes.
_default_cors_origins = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
]
_cors_origins = [
    origin.strip()
    for origin in os.environ.get("MYRA_CORS_ORIGINS", "").split(",")
    if origin.strip()
] or _default_cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

browser = None
context = None
page = None
playwright = None
browser_process = None
browser_info = {}

# Clean-install: caminhos do próprio usuário (MYRA_DATA_DIR/%LOCALAPPDATA%\MYRA
# ou ~/.local/share/myra). Instalação legada existente continua sendo usada
# via _user_data.workspace_dir(); usuário novo não herda caminho de ninguém.
_DATA_DIR = _user_data.data_dir()
WORKSPACE_DIR = str(_user_data.workspace_dir())
_LEGACY_BASE = Path(WORKSPACE_DIR).parent if WORKSPACE_DIR.endswith("workspace") else _DATA_DIR
PERFIL_DIR = str(browser_cdp.myra_profile_dir())
NOTES_FILE = os.environ.get("MYRA_NOTES_FILE", str(_LEGACY_BASE / "notes.txt"))


def caminho_no_workspace(caminho: str, base: str | None = None) -> str:
    """Resolve um caminho dentro da base e rejeita escapes, incluindo symlinks.

    O commonpath sozinho evita prefixos irmãos, mas não impede que um symlink
    dentro do workspace aponte para fora dele. Path.resolve(strict=False)
    normaliza componentes existentes e inexistentes antes da comparação.
    """
    raiz = Path(base or WORKSPACE_DIR).expanduser().resolve(strict=False)
    destino = (raiz / (caminho or "")).resolve(strict=False)
    try:
        destino.relative_to(raiz)
    except ValueError:
        raise ValueError(f"caminho fora do workspace: {caminho!r}") from None
    return str(destino)


SCREENSHOTS_DIR = os.environ.get("MYRA_SCREENSHOTS_DIR", str(Path(WORKSPACE_DIR) / "midias"))  # aparece em Mídias e Documentos
LLM_EYES_URL = "http://127.0.0.1:8081/v1/chat/completions"


GMAIL_USER = os.environ.get("GMAIL_USER", "")
GMAIL_APP_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD", "")

# Sem cidade pessoal no código: MYRA_CITY ou a cidade salva na primeira execução.
CIDADE_PADRAO = os.environ.get("MYRA_CITY", "")

pending_confirmation = None
CONFIRMATION_TIMEOUT = 300

_chat_cache = {"data": None, "timestamp": 0}
CHAT_CACHE_TTL = 5

# ============================================================
# WIDGET ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Sistema de status em tempo real
# ============================================================

# Fonte única de execução (tasks/execution.py): várias tarefas, fases
# reais, origem, eventos numerados e controles válidos. _widget_set é o
# adaptador legado: traduz as chamadas antigas para o hub, sem quebrar
# Tauri/overlay/chat que leem os campos clássicos do snapshot.
_hub = _execution.ExecutionHub(store=_task_store)
_widget_listeners = []  # legado; assinantes reais vivem no hub


def _widget_snapshot():
    return _hub.snapshot()


class _WidgetStatusView(dict):
    """Leitura legada de _widget_status sempre a partir do hub."""

    def get(self, chave, padrao=None):
        return _hub.snapshot().get(chave, padrao)

    def __getitem__(self, chave):
        return _hub.snapshot()[chave]


_widget_status = _WidgetStatusView()

# FASE 26 - executor serializado das tasks (uma task por vez). Usado pelas
# rotas que rodam em background, como /task_resume.
_task_pool = None


def _get_task_pool():
    global _task_pool
    if _task_pool is None:
        import concurrent.futures
        _task_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="myra-task"
        )
    return _task_pool


def _widget_set(**kwargs):
    """Adaptador legado -> hub de execução (fonte única)."""
    task_id = kwargs.pop("task_id", None)
    state = kwargs.pop("state", None)
    fase = kwargs.pop("fase", None)
    objetivo = kwargs.get("objetivo")
    origem = kwargs.pop("origem", None)
    if kwargs.get("passo_atual") and "PAUSADO" not in str(kwargs["passo_atual"]):
        kwargs.setdefault("ferramenta", kwargs["passo_atual"])
    kwargs.pop("passo_atual", None)
    campos = {k: v for k, v in kwargs.items() if k in {
        "objetivo", "ferramenta", "passo_num", "passo_total", "historico",
        "resultado", "erro", "pergunta", "computer_activity", "overlay",
        "target_x", "target_y", "target_label", "iniciado_em",
        "terminado_em", "pode_desfazer", "approval_id", "confirmacao"}}
    ativa = _hub.ativa()
    if task_id and _hub.obter(task_id) is None:
        _hub.registrar(objetivo or "Tarefa", origem=origem or "sistema",
                       task_id=str(task_id),
                       passo_total=campos.get("passo_total") or 0)
    elif not task_id and objetivo and state == "running" and (
            ativa is None or ativa["fase"] in _execution.FASES_TERMINAIS):
        nova = _hub.registrar(objetivo, origem=origem or "sistema",
                              passo_total=campos.get("passo_total") or 0)
        task_id = nova["task_id"]
    if fase is None and state:
        atual = _hub.obter(task_id) if task_id else (
            _hub._public(ativa) if ativa else None)
        fase_atual = (atual or {}).get("fase")
        if state == "running":
            fase = fase_atual if fase_atual in (
                _execution.AGUARDANDO_APROVACAO,
                _execution.AGUARDANDO_RESPOSTA, _execution.PAUSADA,
                _execution.PLANEJANDO) else _execution.EXECUTANDO
        elif state == "done":
            fase = _execution.CONCLUIDA
        elif state == "error":
            fase = _execution.FALHOU
        elif state == "question":
            fase = _execution.AGUARDANDO_APROVACAO
        elif state == "idle":
            # Fechar cartão terminal dispensa; nunca cancela/finaliza aqui.
            _hub.dispensar(task_id)
            return _hub.snapshot()
    if fase in _execution.FASES_TERMINAIS:
        campos.setdefault("computer_activity", False)
    resultado = _hub.atualizar(task_id, fase=fase, **campos)
    if resultado is None and task_id:
        # Transição recusada (ex.: já terminal): mantém a verdade do hub.
        return _hub.snapshot()
    return _hub.snapshot()


class OpenURL(BaseModel):
    url: str


class SearchGoogle(BaseModel):
    query: str


class ClickElement(BaseModel):
    text: str = None
    selector: str = None


class TypeText(BaseModel):
    selector: str = None
    text: str
    field_text: str = None


class PressKey(BaseModel):
    key: str


class Wait(BaseModel):
    seconds: float


class Confirmation(BaseModel):
    acao: str
    detalhes: str = ""
    acao_pendente: str = ""
    parametros: dict = {}
    origem: str = "chat"
    task_id: str | None = None


# Modelos Email* vivem em tasks/routes_email.py (só usados pelas rotas
# de e-mail e por confirm_and_execute); aliases mantêm agent.Email*.
from tasks.routes_email import (  # noqa: E402,F401
    EmailDelete,
    EmailDeleteBySearch,
    EmailList,
    EmailMark,
    EmailMove,
    EmailRead,
    EmailReply,
    EmailSearch,
    EmailSend,
)


class SaveNote(BaseModel):
    texto: str


class GetWeather(BaseModel):
    cidade: str = ""


class RunPython(BaseModel):
    codigo: str


class ListDir(BaseModel):
    caminho: str = "."


class ReadFile(BaseModel):
    caminho: str
    offset: int = 0
    limit_chars: int = 20000


class WriteFile(BaseModel):
    caminho: str
    conteudo: str


class EditFile(BaseModel):
    caminho: str
    trecho_antigo: str
    trecho_novo: str = ""
    hash_esperado: str = ""


class GlobFiles(BaseModel):
    padrao: str
    limite: int = 100


class WebSearch(BaseModel):
    query: str
    max_resultados: int = 5


class SeeImage(BaseModel):
    pergunta: str = "Descreva em portugues o que voce ve nesta imagem, em 2 frases."


class DeleteFile(BaseModel):
    caminho: str


class CreateDir(BaseModel):
    caminho: str


class MoveFile(BaseModel):
    origem: str
    destino: str


class SearchInFiles(BaseModel):
    termo: str
    extensao: str = ".txt"


class PCMoveMouse(BaseModel):
    x: int
    y: int
    duration: float = 0.3


class PCClick(BaseModel):
    x: int = None
    y: int = None
    button: str = "left"


class PCClickXY(BaseModel):
    x: int = None
    y: int = None


class PCTypeText(BaseModel):
    text: str
    interval: float = 0.02


class PCPressKey(BaseModel):
    key: str


class PCHotkey(BaseModel):
    keys: list


class PCScroll(BaseModel):
    amount: int


class PCScreenshot(BaseModel):
    salvar: bool = True


class PCFocusWindow(BaseModel):
    titulo: str


class ChatList(BaseModel):
    quantidade: int = 20


class ChatDelete(BaseModel):
    indice: int = 0
    chat_id: str = None


class ChatDeleteBySearch(BaseModel):
    termo: str
    limite: int = 20


class ChatDeleteAll(BaseModel):
    confirmar: bool = False


class ChatRename(BaseModel):
    indice: int = 0
    chat_id: str = None
    novo_titulo: str


class CodeInput(BaseModel):
    codigo: str
    contexto: str = ""


class CodeGenerate(BaseModel):
    descricao: str
    linguagem: str = "python"


class CodeRefactor(BaseModel):
    codigo: str
    objetivo: str


class CodeConvert(BaseModel):
    codigo: str
    linguagem_origem: str = "python"
    linguagem_destino: str


class CodeRunFile(BaseModel):
    caminho: str
    args: list = []
    timeout: int = 30


class CodeRun(BaseModel):
    codigo: str
    timeout: int = 15


class CodeTest(BaseModel):
    codigo: str
    framework: str = "pytest"


class CodeDoc(BaseModel):
    codigo: str
    formato: str = "google"


class CodeDiff(BaseModel):
    codigo_antigo: str
    codigo_novo: str


class CodeSQL(BaseModel):
    descricao: str
    dialeto: str = "postgresql"


class CodeRegex(BaseModel):
    descricao: str


class CodeBenchmark(BaseModel):
    codigo: str
    repeticoes: int = 100


class CodeScaffold(BaseModel):
    tipo: str
    nome: str = "meu_projeto"


class YouTubeTranscript(BaseModel):
    url: str
    idiomas: list = ["pt", "en"]


class YouTubeSummarize(BaseModel):
    url: str
    idiomas: list = ["pt", "en"]
    max_pontos: int = 5


class YouTubeAsk(BaseModel):
    url: str
    pergunta: str
    idiomas: list = ["pt", "en"]


class YouTubeSave(BaseModel):
    url: str
    idiomas: list = ["pt", "en"]
    nome: str = ""


class YouTubeList(BaseModel):
    pass


class YouTubeRead(BaseModel):
    video_id: str
    max_chars: int = 5000


class TaskSimple(BaseModel):
    objetivo: str
    max_passos: int = 15
    origem: str = "sistema"
    task_id: str | None = None
    # Token interno do turno dono da fila (chat -> /task_simple por HTTP):
    # executa dentro do mesmo turno, sem deadlock nem furar a fila.
    queue_token: str | None = None

class RemoteTaskRequest(BaseModel):
    objetivo: str = Field(min_length=1, max_length=1200)
    max_passos: int = Field(default=30, ge=1, le=50)


def _contexto_vivo():
    global context, page
    try:
        if context is None or page is None:
            return False
        _ = page.title()
        return True
    except Exception:
        return False


def _fechar_sessao_browser(*, encerrar_processo=False):
    """Desconecta do CDP sem fechar o Chrome pessoal do usuário.

    Só encerra o processo quando foi a Myra que o lançou e o chamador
    pede explicitamente (troca de perfil). Anexar de novo preserva
    abas e logins do perfil persistente.
    """
    global browser, context, page, playwright, browser_process, browser_info
    processo = browser_process
    try:
        if playwright is not None:
            playwright.stop()
    except Exception as e:
        print(f"[START_BROWSER] playwright.stop ignorado: {e}")
    if encerrar_processo and processo is not None:
        try:
            if processo.poll() is None:
                processo.terminate()
        except Exception as e:
            print(f"[START_BROWSER] encerrar Chrome ignorado: {e}")
    browser = None
    context = None
    page = None
    playwright = None
    browser_process = None
    browser_info = {}


def start_browser():
    """Abre/anexa ao Chrome via CDP, sem extensão.

    Padrão: perfil próprio persistente da Myra (login uma vez).
    Opcional nas configurações: perfil pessoal do usuário, com a
    limitação honesta de o Chrome poder recusar a porta de controle.
    """
    global browser, context, page, playwright, browser_process, browser_info
    if _contexto_vivo() and browser_info.get("mode") == browser_cdp.profile_mode():
        return
    if context is not None or playwright is not None:
        _fechar_sessao_browser(encerrar_processo=True)
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        raise RuntimeError(
            "Playwright não instalado: controlo de navegador indisponível. "
            "Instale as dependências (requirements.txt) para ativar."
        ) from e
    playwright = sync_playwright().start()
    try:
        sessao = browser_cdp.connect(playwright)
    except Exception:
        try:
            playwright.stop()
        except Exception:
            pass
        playwright = None
        raise
    browser = sessao["browser"]
    context = sessao["context"]
    page = sessao["page"]
    browser_process = sessao["process"]
    browser_info = {k: sessao[k] for k in
                    ("endpoint", "mode", "profile_dir", "attached_existing",
                     "transport", "extension_required")}
    print(f"[START_BROWSER] CDP sem extensão; perfil={browser_info['mode']} "
          f"pasta={browser_info['profile_dir']}")


def _detectar_captcha():
    try:
        url = page.url
        conteudo = page.content().lower()
        if "sorry/index" in url or "captcha" in url:
            return True
        if "unusual traffic" in conteudo or "not a robot" in conteudo:
            return True
        if "detectamos um trafego" in conteudo or "confirme que voce" in conteudo:
            return True
        return False
    except Exception:
        return False


# _decodificar (só usado pelas rotas de e-mail) vive em
# tasks/routes_email.py; alias mantém agent._decodificar.
from tasks.routes_email import _decodificar  # noqa: E402,F401


def _detectar_cidade_por_ip() -> str:
    """Cidade do próprio usuário: MYRA_CITY ou a salva na primeira execução."""
    return CIDADE_PADRAO or str(_user_data.load_settings().get("city") or "")


def _fix_encoding(texto: str) -> str:
    """Corrige encoding bagunÃƒÆ’Ã‚Â§ado (UTF-8 interpretado como Latin-1)."""
    if not texto:
        return texto
    try:
        return texto.encode("latin-1").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError):
        try:
            return texto.encode("utf-8").decode("latin-1")
        except Exception:
            return texto


@app.get("/")
def home():
    return {"status": "online", "agent": "myra", "version": _identity.VERSION}


@app.post("/open_url")
def open_url(data: OpenURL):
    start_browser()
    print(f"[OPEN_URL] url={data.url}")
    try:
        page.goto(data.url, timeout=15000)

        if _detectar_captcha():
            url_lower = data.url.lower()
            if "google.com/search" in url_lower or "google.com.br/search" in url_lower:
                try:
                    parsed = urllib.parse.urlparse(data.url)
                    qs = urllib.parse.parse_qs(parsed.query)
                    termo = qs.get("q", [""])[0]
                    termo = urllib.parse.unquote(termo)
                    if termo:
                        print(f"[OPEN_URL] Google bloqueou. Buscando '{termo}' no DuckDuckGo...")
                        return _buscar_duckduckgo(termo)
                except Exception as e:
                    print(f"[OPEN_URL] erro ao extrair termo: {e}")

            return {"status": "aviso", "result": f"AVISO: CAPTCHA ou bloqueio detectado em {data.url}. Resolva manualmente ou tente outro site."}

        return {"status": "ok", "result": f"Abri {data.url}"}
    except Exception as e:
        print(f"[OPEN_URL] ERRO: {e}")
        return {"status": "erro", "result": f"Falha ao abrir {data.url}: {type(e).__name__}"}


@app.post("/search_google")
def search_google(data: SearchGoogle):
    start_browser()
    print(f"[SEARCH_GOOGLE] query={data.query}")
    try:
        page.goto("https://www.google.com", timeout=15000)

        if _detectar_captcha():
            print("[SEARCH_GOOGLE] CAPTCHA detectado. Tentando DuckDuckGo...")
            return _buscar_duckduckgo(data.query)

        try:
            campo = page.locator("textarea[name='q'], input[name='q']").first
            campo.fill(data.query)
            campo.press("Enter")
            page.wait_for_timeout(5000)

            if _detectar_captcha():
                print("[SEARCH_GOOGLE] CAPTCHA apos busca. Tentando DuckDuckGo...")
                return _buscar_duckduckgo(data.query)

            return {"status": "ok", "result": f"Pesquisei por: {data.query}"}
        except Exception as e:
            print(f"[SEARCH_GOOGLE] erro no campo: {e}. Tentando DuckDuckGo...")
            return _buscar_duckduckgo(data.query)

    except Exception as e:
        print(f"[SEARCH_GOOGLE] ERRO: {e}")
        return {"status": "erro", "result": f"Falha na busca: {type(e).__name__}"}


@app.post("/search_in_page")
def search_in_page(data: SearchGoogle):
    start_browser()
    print(f"[SEARCH_IN_PAGE] query={data.query}")
    try:
        candidatos = [
            page.locator("input[type='search']:visible").first,
            page.locator("input[name='search_query']:visible").first,
            page.locator("input[aria-label*='Search']:visible").first,
            page.locator("input[aria-label*='Pesquisar']:visible").first,
            page.locator("input[placeholder*='Search']:visible").first,
            page.locator("input[placeholder*='Pesquisar']:visible").first,
            page.locator("textarea[name='q']:visible").first,
            page.locator("input[name='q']:visible").first,
        ]

        campo = None
        for c in candidatos:
            try:
                if c.count() > 0:
                    campo = c
                    print("[SEARCH_IN_PAGE] achou barra de pesquisa")
                    break
            except Exception:
                continue

        if campo is None:
            print("[SEARCH_IN_PAGE] fallback: primeiro input visivel")
            inputs = page.locator("input:visible").all()
            for inp in inputs:
                try:
                    tipo = inp.get_attribute("type") or "text"
                    if tipo in ("text", "search", "email"):
                        campo = inp
                        break
                except Exception:
                    pass

        if campo is None:
            return {"status": "erro", "result": "Nao achei barra de pesquisa na pagina atual"}

        campo.click(timeout=5000)
        page.wait_for_timeout(300)
        campo.press("Control+A")
        page.wait_for_timeout(100)
        campo.press("Delete")
        page.wait_for_timeout(300)
        campo.press_sequentially(data.query, delay=60)
        page.wait_for_timeout(500)
        campo.press("Enter")
        page.wait_for_timeout(5000)

        return {"status": "ok", "result": f"Pesquisei '{data.query}' na pagina atual ({page.url})"}
    except Exception as e:
        print(f"[SEARCH_IN_PAGE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}"}


def _buscar_duckduckgo(query: str):
    try:
        page.goto("https://duckduckgo.com", timeout=20000)
        page.wait_for_timeout(2000)

        seletores = [
            "input[name='q']",
            "#searchbox_input",
            "input[type='text']",
            "input[aria-label*='Search']",
            "input[aria-label*='Pesquisar']",
            "textarea[name='q']",
        ]

        campo = None
        for sel in seletores:
            try:
                loc = page.locator(sel).first
                if loc.count() > 0:
                    campo = loc
                    print(f"[DUCKDUCKGO] usando seletor: {sel}")
                    break
            except Exception:
                continue

        if campo is None:
            return {"status": "erro", "result": "Nao consegui achar o campo de busca do DuckDuckGo"}

        campo.fill(query)
        campo.press("Enter")
        page.wait_for_timeout(5000)
        return {"status": "ok", "result": f"Google bloqueou. Pesquisei por '{query}' no DuckDuckGo."}
    except Exception as e:
        print(f"[DUCKDUCKGO] ERRO: {e}")
        return {"status": "erro", "result": f"Falha na busca: {type(e).__name__}"}


@app.post("/click_element")
def click_element(data: ClickElement):
    start_browser()
    print(f"[CLICK_ELEMENT] text={data.text!r} selector={data.selector!r}")
    try:
        if data.text:
            loc = page.get_by_text(data.text, exact=False)
            if loc.count() > 0:
                loc.first.click(timeout=15000)
                page.wait_for_timeout(1500)
                return {"status": "ok", "result": f"Cliquei em '{data.text}'. URL: {page.url}"}
            return {"status": "erro", "result": f"Nenhum elemento com texto '{data.text}'"}
        elif data.selector:
            loc = page.locator(data.selector)
            if loc.count() > 0:
                loc.first.click(timeout=15000)
                page.wait_for_timeout(1500)
                return {"status": "ok", "result": f"Cliquei em {data.selector}. URL: {page.url}"}
            return {"status": "erro", "result": f"Nenhum elemento com seletor '{data.selector}'"}
        return {"status": "erro", "result": "Precisa de text ou selector"}
    except Exception as e:
        print(f"[CLICK_ELEMENT] ERRO: {e}")
        return {"status": "erro", "result": f"Erro ao clicar: {type(e).__name__}"}


@app.post("/click_by_description")
def click_by_description(data: ClickElement):
    start_browser()
    print(f"[CLICK_BY_DESCRIPTION] text={data.text!r}")
    try:
        texto_busca = data.text.strip()
        estrategias = []

        estrategias.append(("texto exato", lambda: page.get_by_text(texto_busca, exact=True).first))
        estrategias.append(("texto parcial", lambda: page.get_by_text(texto_busca, exact=False).first))

        match = _re.search(r"\b(\d+)\b", texto_busca)
        if match:
            indice = int(match.group(1))
            if indice > 0:
                estrategias.append((
                    f"link de indice {indice-1}",
                    lambda idx=indice-1: page.locator("a").nth(idx)
                ))

        for role in ["link", "button"]:
            estrategias.append((
                f"role={role}",
                lambda r=role: page.get_by_role(r, name=texto_busca).first
            ))

        palavras = [p for p in texto_busca.split() if len(p) > 2 and not p.isdigit()]
        if palavras:
            palavra = palavras[0]
            estrategias.append((
                f"texto contem '{palavra}'",
                lambda p=palavra: page.get_by_text(p, exact=False).first
            ))

        for nome, fn in estrategias:
            try:
                loc = fn()
                if loc.count() > 0:
                    print(f"[CLICK_BY_DESCRIPTION] tentando: {nome}")
                    loc.click(timeout=8000)
                    try:
                        page.wait_for_load_state("networkidle", timeout=10000)
                    except Exception:
                        pass
                    page.wait_for_timeout(2000)
                    print(f"[CLICK_BY_DESCRIPTION] OK via {nome}. URL: {page.url}")
                    return {"status": "ok", "result": f"Cliquei em '{data.text}' (via {nome}). URL: {page.url}"}
            except Exception:
                continue

        print("[CLICK_BY_DESCRIPTION] nenhuma estrategia funcionou, tentando primeiro link")
        try:
            links = page.locator("a").all()
            if len(links) > 0:
                primeiro = links[0]
                txt = primeiro.inner_text().strip()
                primeiro.click(timeout=15000)
                try:
                    page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass
                page.wait_for_timeout(2000)
                return {"status": "ok", "result": f"Cliquei no primeiro link '{txt}'. URL: {page.url}"}
        except Exception as e:
            print(f"[CLICK_BY_DESCRIPTION] erro no fallback: {e}")

        clicaveis = []
        try:
            for i, a in enumerate(page.locator("a").all()[:15]):
                try:
                    txt = a.inner_text().strip()
                    href = a.get_attribute("href") or ""
                    if txt:
                        clicaveis.append(f"[{i}] LINK {txt} -> {href[:80]}")
                except Exception:
                    pass
        except Exception:
            pass

        return {
            "status": "erro",
            "result": f"Nao encontrei nada clicavel com '{data.text}'. Links disponiveis (use o indice ou o texto exato):\n" + "\n".join(clicaveis)
        }
    except Exception as e:
        print(f"[CLICK_BY_DESCRIPTION] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/type_text")
def type_text(data: TypeText):
    start_browser()
    print(f"[TYPE_TEXT] text={data.text!r} field_text={data.field_text!r}")
    try:
        loc = None

        if data.selector:
            loc = page.locator(data.selector).first
        elif data.field_text:
            ft = data.field_text.lower()
            if "senha" in ft or "password" in ft:
                print("[TYPE_TEXT] detectado campo de SENHA")
                loc = page.locator("input[type='password']:visible").first
            elif "email" in ft or "e-mail" in ft or "usuario" in ft or "user" in ft or "phone" in ft or "telefone" in ft:
                print("[TYPE_TEXT] detectado campo de EMAIL/USUARIO")
                loc = page.locator("input[type='email']:visible, input[type='text']:visible").first
            else:
                for tentativa in [
                    lambda: page.get_by_placeholder(data.field_text).first,
                    lambda: page.get_by_label(data.field_text).first,
                    lambda: page.get_by_role("textbox", name=data.field_text).first,
                ]:
                    try:
                        cand = tentativa()
                        if cand.count() > 0:
                            loc = cand
                            break
                    except Exception:
                        continue
        else:
            return {"status": "erro", "result": "Precisa de selector ou field_text"}

        if loc is None:
            return {"status": "erro", "result": f"Nao consegui achar o campo para '{data.field_text}'"}

        loc.click(timeout=5000)
        page.wait_for_timeout(300)
        loc.press("Control+A")
        page.wait_for_timeout(100)
        loc.press("Delete")
        page.wait_for_timeout(300)
        loc.press_sequentially(data.text, delay=80)
        page.wait_for_timeout(500)

        return {"status": "ok", "result": f"Digitei '{data.text}' em '{data.field_text}'"}
    except Exception as e:
        print(f"[TYPE_TEXT] ERRO: {e}")
        return {"status": "erro", "result": f"Erro ao digitar: {type(e).__name__}"}


@app.post("/press_key")
def press_key(data: PressKey):
    start_browser()
    print(f"[PRESS_KEY] key={data.key!r}")
    try:
        page.keyboard.press(data.key)
        return {"status": "ok", "result": f"Pressionei {data.key}"}
    except Exception as e:
        return {"status": "erro", "result": f"Erro: {type(e).__name__}"}


@app.post("/go_back")
def go_back():
    start_browser()
    print("[GO_BACK]")
    try:
        page.go_back(timeout=10000)
        page.wait_for_timeout(1000)
        return {"status": "ok", "result": "Voltei uma pagina"}
    except Exception as e:
        return {"status": "erro", "result": f"Erro: {type(e).__name__}"}


@app.post("/wait")
def wait(data: Wait):
    start_browser()
    print(f"[WAIT] seconds={data.seconds}")
    page.wait_for_timeout(int(data.seconds * 1000))
    return {"status": "ok", "result": f"Esperei {data.seconds}s"}


@app.get("/browser/status")
def browser_status():
    """Estado real do navegador CDP, sem abrir janela nem extensão."""
    return browser_cdp.status(connected=_contexto_vivo())


@app.post("/browser/profile-mode")
def browser_profile_mode(payload: dict = None):
    """Guarda perfil da Myra (padrão) ou perfil pessoal opcional."""
    try:
        mode = browser_cdp.set_profile_mode(str((payload or {}).get("mode") or ""))
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}
    if browser_info.get("mode") not in (None, mode):
        _fechar_sessao_browser(encerrar_processo=True)
    return browser_cdp.status(connected=_contexto_vivo())


@app.post("/browser/open")
def browser_open(payload: dict = None):
    """Abre/anexa ao navegador CDP para login uma vez ou uso imediato."""
    url = str((payload or {}).get("url") or "").strip()
    if url:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return {"status": "erro", "result": "URL inválida: use http:// ou https://."}
    try:
        start_browser()
        if url:
            page.goto(url, timeout=20000)
        page.bring_to_front()
    except Exception as exc:
        return {"status": "erro", "result": str(exc)}
    result = browser_cdp.status(connected=True)
    result.update({"url": page.url, "title": page.title()})
    return result


@app.post("/read_page")
def read_page():
    start_browser()
    try:
        texto = page.inner_text("body")[:2000]
    except Exception:
        texto = ""

    clicaveis = []
    vistos = set()
    try:
        for a in page.locator("a").all()[:30]:
            try:
                txt = a.inner_text().strip()
                href = a.get_attribute("href") or ""
                if txt and txt not in vistos:
                    vistos.add(txt)
                    clicaveis.append(f"LINK {txt} -> {href}")
            except Exception:
                pass
    except Exception:
        pass
    try:
        for b in page.locator("button").all()[:20]:
            try:
                txt = b.inner_text().strip()
                if txt and txt not in vistos:
                    vistos.add(txt)
                    clicaveis.append(f"BOTAO {txt}")
            except Exception:
                pass
    except Exception:
        pass
    try:
        for i in page.locator("input, textarea").all()[:15]:
            try:
                ph = i.get_attribute("placeholder") or ""
                nome = i.get_attribute("name") or ""
                tipo = i.get_attribute("type") or "text"
                if ph or nome:
                    info = f"CAMPO placeholder={ph} name={nome} type={tipo}"
                    if info not in vistos:
                        vistos.add(info)
                        clicaveis.append(info)
            except Exception:
                pass
    except Exception:
        pass
    return {"status": "ok", "result": texto, "clicaveis": clicaveis, "title": page.title(), "url": page.url, "source": "browser_cdp"}


# ============================================================
# WIDGET ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Rotas do status em tempo real
# ============================================================

@app.get("/task_status")
def task_status():
    """Snapshot da fonte única de execução (campos legados + fase/origem)."""
    return _hub.snapshot()


@app.get("/tasks/snapshot")
def tasks_snapshot():
    return {"status": "ok", "snapshot": _hub.snapshot()}


@app.get("/tasks/history")
def tasks_history(limite: int = 30):
    return {"status": "ok", "tarefas": _hub.historico(limite)}


def _controlar_tarefa(task_id, acao, payload=None):
    """Aplica um controle real validado pelo hub. Devolve (dict, http)."""
    payload = payload or {}
    task = _hub.obter(task_id) if task_id else (
        _hub._public(_hub.ativa()) if _hub.ativa() else None)
    if task is None:
        return {"status": "erro", "result": "nenhuma tarefa para controlar"}, 404
    tid = task["task_id"]
    acao = str(acao or "").strip().lower()
    aliases = {"approve": "aprovar", "reject": "recusar", "pause": "pausar",
               "resume": "continuar", "continue": "continuar",
               "stop": "parar", "cancel": "cancelar", "answer": "responder",
               "undo": "desfazer", "repeat": "repetir",
               "dismiss": "dispensar", "copy": "copiar", "steer": "orientar"}
    acao = aliases.get(acao, acao)
    validos = _execution.controles_validos(task)
    if acao not in validos:
        return {"status": "erro",
                "result": f"controle '{acao}' não é válido agora "
                          f"(fase: {task['fase']})",
                "controles_validos": validos,
                "snapshot": _hub.snapshot()}, 409
    if acao == "copiar":
        return {"status": "ok", "texto": task.get("resultado")
                or task.get("erro") or "", "snapshot": _hub.snapshot()}, 200
    if acao == "dispensar":
        _hub.dispensar(tid)
        return {"status": "ok", "result": "Cartão fechado.",
                "snapshot": _hub.snapshot()}, 200
    if acao in ("aprovar", "recusar"):
        aprovado = acao == "aprovar"
        if task.get("approval_id"):
            try:
                _features.decide_approval(task["approval_id"], aprovado)
            except Exception:
                pass
        if task.get("confirmacao") or pending_confirmation is not None:
            if aprovado:
                confirm_action()
                resultado = confirm_and_execute()
                ok = isinstance(resultado, dict) and resultado.get("status") == "ok"
                _hub.atualizar(
                    tid, fase=_execution.CONCLUIDA if ok else _execution.FALHOU,
                    tipo="aprovada" if ok else "falhou",
                    resultado=str((resultado or {}).get("result") or "") if ok else None,
                    erro=None if ok else str((resultado or {}).get("result") or "falha ao executar"),
                    pergunta=None, confirmacao=None, approval_id=None)
                return {"status": "ok" if ok else "erro",
                        "result": (resultado or {}).get("result"),
                        "snapshot": _hub.snapshot()}, 200 if ok else 422
            cancel_confirmation()
            _hub.atualizar(tid, fase=_execution.CANCELADA, tipo="recusada",
                           pergunta=None, confirmacao=None, approval_id=None)
            return {"status": "ok", "result": "Recusado. Nada foi executado.",
                    "snapshot": _hub.snapshot()}, 200
        _hub.atualizar(tid, fase=_execution.EXECUTANDO if aprovado
                       else _execution.CANCELADA,
                       tipo="aprovada" if aprovado else "recusada",
                       pergunta=None, approval_id=None)
        return {"status": "ok",
                "result": "Aprovado." if aprovado else "Recusado.",
                "snapshot": _hub.snapshot()}, 200
    if acao == "orientar":
        mensagem = str(payload.get("mensagem") or payload.get("message")
                       or payload.get("resposta") or "").strip()
        if not mensagem:
            return {"status": "erro", "result": "mensagem vazia"}, 422
        _hub.orientar(tid, mensagem,
                      origem=payload.get("origem") or "chat")
        return {"status": "ok",
                "result": "Orientação recebida; aplico sem parar a tarefa.",
                "task_id": tid, "snapshot": _hub.snapshot()}, 200
    if acao == "responder":
        resposta = str(payload.get("resposta") or "").strip()
        if not resposta:
            return {"status": "erro", "result": "resposta vazia"}, 422
        _hub.responder(tid, resposta)
        return {"status": "ok", "result": "Resposta enviada.",
                "snapshot": _hub.snapshot()}, 200
    if acao == "pausar":
        marcar_pausada(tid)
        _hub.atualizar(tid, fase=_execution.PAUSADA, tipo="pausa_solicitada",
                       detalhe="pausa no próximo ponto seguro",
                       pausa_solicitada=True)
        return {"status": "ok", "result": "Pausa solicitada.",
                "task_id": tid, "snapshot": _hub.snapshot()}, 200
    if acao == "continuar":
        resetar(tid)
        resetar_pausa(tid)
        registo = None
        try:
            registo = _task_store.carregar_task(tid)
        except Exception:
            pass
        if registo and registo.get("estado") in _task_store.ESTADOS_RETOMAVEIS:
            resultado = task_resume(TaskResumeRequest(task_id=tid))
            return {"status": resultado.get("status", "ok"),
                    "result": resultado.get("result"),
                    "task_id": tid, "snapshot": _hub.snapshot()}, 200
        _hub.atualizar(tid, fase=_execution.EXECUTANDO, tipo="retomada",
                       pausa_solicitada=False)
        return {"status": "ok", "result": "Tarefa retomada.",
                "task_id": tid, "snapshot": _hub.snapshot()}, 200
    if acao in ("parar", "cancelar"):
        marcar_cancelada(tid)
        resetar_pausa(tid)
        if task["fase"] in (_execution.RECEBIDA, _execution.PAUSADA,
                            _execution.AGUARDANDO_APROVACAO,
                            _execution.AGUARDANDO_RESPOSTA):
            # Nada executando: cancela já, de verdade.
            try:
                _task_store.salvar_task(
                    tid, estado=_task_store.ESTADO_CANCELADO, terminado=True)
            except Exception:
                pass
            _hub.atualizar(tid, fase=_execution.CANCELADA, tipo="cancelada",
                           pergunta=None, cancelamento_solicitado=True)
            return {"status": "ok", "result": "Tarefa cancelada.",
                    "task_id": tid, "snapshot": _hub.snapshot()}, 200
        # Executando: efeito imediato na flag; o loop confirma no ponto
        # seguro. O widget mostra "cancelando…" sem inventar o fim.
        _hub.atualizar(tid, tipo="cancelamento_solicitado",
                       detalhe="cancelamento solicitado",
                       cancelamento_solicitado=True)
        return {"status": "ok", "result": "Cancelamento solicitado.",
                "task_id": tid, "snapshot": _hub.snapshot()}, 200
    if acao == "desfazer":
        resultado = _features.undo_last(WORKSPACE_DIR)
        if resultado.get("status") == "ok":
            _hub.atualizar(tid, tipo="desfeito", pode_desfazer=False)
        return {**resultado, "snapshot": _hub.snapshot()}, \
            200 if resultado.get("status") == "ok" else 422
    if acao == "repetir":
        objetivo = task.get("objetivo") or ""
        if not objetivo:
            return {"status": "erro", "result": "sem objetivo para repetir"}, 422
        origem = _execution.normalizar_origem(
            payload.get("origem") or "widget")
        _get_task_pool().submit(
            lambda: task_simple(TaskSimple(objetivo=objetivo, origem=origem)))
        return {"status": "ok", "result": "Tarefa repetida.",
                "snapshot": _hub.snapshot()}, 200
    return {"status": "erro", "result": f"controle desconhecido: {acao}"}, 422


@app.post("/tasks/{task_id}/control")
def tasks_control(task_id: str, payload: dict = None):
    from fastapi.responses import JSONResponse as _JR
    resultado, http = _controlar_tarefa(
        task_id, (payload or {}).get("acao") or (payload or {}).get("action"),
        payload)
    return _JR(resultado, status_code=http)


@app.post("/tasks/{task_id}/question")
def tasks_question(task_id: str, payload: dict = None):
    """Registra pergunta pendente da tarefa (aguardando_resposta)."""
    pergunta = str((payload or {}).get("pergunta") or "").strip()
    if not pergunta:
        return {"status": "erro", "result": "pergunta vazia"}
    task = _hub.perguntar(task_id, pergunta)
    if task is None:
        return {"status": "erro", "result": "tarefa não encontrada ou fase inválida"}
    return {"status": "ok", "snapshot": _hub.snapshot()}


@app.post("/task_steer")
def task_steer(payload: dict = None):
    """Steering: orientar a tarefa em curso sem a parar."""
    payload = payload or {}
    resultado, http = _controlar_tarefa(
        payload.get("task_id"), "orientar", payload)
    from fastapi.responses import JSONResponse as _JR
    return _JR(resultado, status_code=http)


@app.post("/task_cancel")
def task_cancel(payload: dict = None):
    """Cancela a tarefa ativa (ou a indicada). Cartão terminal: dispensa.

    Nunca finge idle: quem confirma o fim é o backend/loop.
    """
    task_id = (payload or {}).get("task_id")
    task = _hub.obter(task_id) if task_id else (
        _hub._public(_hub.ativa()) if _hub.ativa() else None)
    if task is None:
        marcar_cancelada()
        resetar_pausa()
        return {"status": "ok", "result": "Nenhuma tarefa ativa.",
                "snapshot": _hub.snapshot()}
    if task["fase"] in _execution.FASES_TERMINAIS:
        _hub.dispensar(task["task_id"])
        return {"status": "ok", "result": "Cartão fechado.",
                "snapshot": _hub.snapshot()}
    resultado, _http = _controlar_tarefa(task["task_id"], "cancelar", payload)
    return resultado


# ============================================================
# FASE 26 - Pausa / retomada de tasks persistidas
# ============================================================

class TaskResumeRequest(BaseModel):
    task_id: str = Field(..., min_length=1, max_length=120)
    max_passos: int | None = None


@app.post("/task_pause")
def task_pause(payload: dict = None):
    """Pausa a tarefa ativa/indicada no próximo ponto seguro."""
    task_id = (payload or {}).get("task_id")
    task = _hub.obter(task_id) if task_id else (
        _hub._public(_hub.ativa()) if _hub.ativa() else None)
    if task is None:
        marcar_pausada()
        return {"status": "ok", "result": "Pausa solicitada.", "task_id": None}
    resultado, _http = _controlar_tarefa(task["task_id"], "pausar", payload)
    return resultado


@app.get("/task_pendentes")
def task_pendentes(limite: int = 20):
    """Lista tasks pausadas/interrompidas/em execucao que podem ser retomadas."""
    return {
        "status": "ok",
        "tasks": _simple_task_module.listar_tasks_pendentes(limite=limite),
    }


@app.post("/task_resume")
def task_resume(data: TaskResumeRequest):
    """Retoma uma task persistida (pausa, reinicio do MYRA ou crash)."""
    try:
        registo = _simple_task_module.task_store.carregar_task(data.task_id)
    except Exception as e:
        return {"status": "erro", "result": f"erro ao carregar task: {e}"}
    if not registo:
        return {"status": "erro", "result": f"task nao encontrada: {data.task_id}"}
    if registo.get("estado") not in _simple_task_module.task_store.ESTADOS_RETOMAVEIS:
        return {
            "status": "erro",
            "result": f"task nao pode ser retomada (estado={registo.get('estado')})",
        }
    resetar(data.task_id)
    resetar_pausa(data.task_id)
    historico_anterior = registo.get("historico") or []
    if _hub.obter(data.task_id) is None:
        _hub.registrar(registo.get("objetivo") or "Tarefa",
                       origem=registo.get("origem") or "sistema",
                       task_id=data.task_id,
                       passo_total=registo.get("max_passos") or 15)
    _hub.atualizar(
        data.task_id, fase=_execution.RECEBIDA, tipo="retomada",
        objetivo=registo.get("objetivo"),
        passo_num=len(historico_anterior),
        passo_total=registo.get("max_passos") or 15,
        iniciado_em=registo.get("criado_em") or time.time(),
        resultado=None, erro=None, pausa_solicitada=False,
        cancelamento_solicitado=False,
        historico=[{"ferramenta": h.get("ferramenta"), "ok": h.get("ok")}
                   for h in historico_anterior])

    def _rodar():
        try:
            with _turn_queue.sequential_turn("retomar:" + data.task_id):
                resultado = _simple_task_module.retomar_task(
                    data.task_id, max_passos=data.max_passos)
            historico = [
                {"ferramenta": h.get("ferramenta"), "ok": h.get("ok")}
                for h in (resultado.get("historico") or [])
            ]
            status = resultado.get("status")
            if status == "ok":
                _hub.atualizar(data.task_id, fase=_execution.CONCLUIDA,
                               tipo="concluida",
                               resultado=resultado.get("resultado_final"),
                               erro=None, historico=historico)
            elif status == "pausado":
                _hub.atualizar(data.task_id, fase=_execution.PAUSADA,
                               tipo="pausada", historico=historico)
            elif status == "cancelado":
                _hub.atualizar(data.task_id, fase=_execution.CANCELADA,
                               tipo="cancelada", historico=historico)
            else:
                _hub.atualizar(
                    data.task_id, fase=_execution.FALHOU, tipo="falhou",
                    erro=resultado.get("erro") or "falha ao retomar a task",
                    historico=historico)
        except Exception as e:
            print(f"[TASK_RESUME] ERRO: {e}")
            _hub.atualizar(data.task_id, fase=_execution.FALHOU,
                           tipo="falhou", erro=f"{type(e).__name__}: {e}")

    _get_task_pool().submit(_rodar)
    return {"status": "ok", "result": "Task retomada.", "task_id": data.task_id}


@app.get("/task_detalhe/{task_id}")
def task_detalhe(task_id: str):
    """Retorna uma task persistida com historico e eventos (auditoria)."""
    try:
        registo = _simple_task_module.task_store.carregar_task(task_id)
        if not registo:
            return {"status": "erro", "result": f"task nao encontrada: {task_id}"}
        registo["eventos"] = _simple_task_module.task_store.listar_eventos(task_id)
        registo["execucao"] = _hub.obter(task_id)
        return {"status": "ok", "task": registo}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.get("/task_events")
async def task_events(request: Request):
    """SSE da fonte única: snapshot inicial, replay por Last-Event-ID e
    eventos ao vivo com seq. Reconectar sincroniza sem inventar estado."""
    from fastapi.responses import StreamingResponse
    import json as _json

    ultimo = request.headers.get("last-event-id") or \
        request.query_params.get("desde") or "0"
    try:
        desde = int(ultimo)
    except (TypeError, ValueError):
        desde = 0

    async def event_generator():
        loop = asyncio.get_running_loop()
        event_queue = asyncio.Queue()
        _hub.subscribe(loop, event_queue)
        try:
            snapshot = _hub.snapshot()
            yield (f"id: {snapshot['seq']}\n"
                   f"event: snapshot\n"
                   f"data: {_json.dumps(snapshot, ensure_ascii=False)}\n\n")
            for evento in _hub.eventos_desde(desde):
                yield (f"id: {evento.get('seq')}\n"
                       f"event: tarefa\n"
                       f"data: {_json.dumps({'evento': evento, 'snapshot': snapshot}, ensure_ascii=False)}\n\n")
            while not await request.is_disconnected():
                try:
                    mensagem = await asyncio.wait_for(event_queue.get(), timeout=15)
                    seq = (mensagem.get("evento") or {}).get("seq") or \
                        mensagem["snapshot"]["seq"]
                    yield (f"id: {seq}\n"
                           f"event: tarefa\n"
                           f"data: {_json.dumps(mensagem, ensure_ascii=False)}\n\n")
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            _hub.unsubscribe(loop, event_queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )



# ============================================================
# VISION LOCATE - acha elementos na tela por descricao textual
# ============================================================

class VisionLocateRequest(BaseModel):
    descricao: str = Field(..., min_length=1, max_length=200)
    screenshot_path: str | None = None

class VisionTypeRequest(BaseModel):
    descricao: str = Field(..., min_length=1, max_length=200)
    texto: str = Field(..., max_length=5000)
    limpar: bool = True

def _overlay_emit_target(resultado: dict, descricao: str = ""):
    """Publica o alvo no SSE consumido pela janela TARS."""
    if resultado.get("encontrado") and resultado.get("x") is not None and resultado.get("y") is not None:
        x, y = int(resultado["x"]), int(resultado["y"])
        label = str(resultado.get("label") or descricao or "Alvo")[:100]
        _widget_set(target_x=x, target_y=y, target_label=label, overlay={"x": x, "y": y, "label": label})
    else:
        _widget_set(target_x=None, target_y=None, target_label=None, overlay=None)
    return resultado

def _overlay_notify_target(resultado: dict, descricao: str = "") -> bool:
    """Publica o alvo e indica se a task ativa pode aguardar o highlight."""
    _overlay_emit_target(resultado, descricao)
    return _widget_status.get("state") == "running"


@app.post("/vision_locate")
def vision_locate_route(data: VisionLocateRequest):
    """Acha um elemento na tela por descricao textual e publica o alvo no overlay."""
    print(f"[VISION_LOCATE] descricao={data.descricao!r}")
    try:
        from computer import vision_locate as vision_module
        resultado = vision_module.vision_locate(data.descricao, data.screenshot_path)
        return _overlay_emit_target(resultado, data.descricao)
    except Exception as e:
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/vision_click")
def vision_click_route(data: VisionLocateRequest):
    """Localiza, destaca no overlay e clica no centro do elemento."""
    print(f"[VISION_CLICK] descricao={data.descricao!r}")
    try:
        from computer.vision_locate import vision_click
        return vision_click(data.descricao)
    except Exception as e:
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/vision_type")
def vision_type_route(data: VisionTypeRequest):
    """Localiza, destaca, clica e digita no campo."""
    print(f"[VISION_TYPE] descricao={data.descricao!r}")
    try:
        from computer.vision_locate import vision_type
        return vision_type(data.descricao, data.texto, data.limpar)
    except Exception as e:
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


# ============================================================
# FASE 24.2 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Rotas auxiliares pras ferramentas estruturadas
# ============================================================

@app.post("/get_current_url")
def get_current_url_route():
    """Retorna a URL atual do navegador controlado."""
    start_browser()
    print("[GET_CURRENT_URL]")
    try:
        url = page.url
        return {"status": "ok", "url": url}
    except Exception as e:
        print(f"[GET_CURRENT_URL] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/read_page_structured")
def read_page_structured_route():
    """Le a pagina e devolve texto, links, botoes, inputs em JSON."""
    start_browser()
    print("[READ_PAGE_STRUCTURED]")
    try:
        url = page.url
        try:
            texto = page.inner_text("body")[:3000]
        except Exception:
            texto = ""

        links = []
        try:
            for a in page.locator("a").all()[:40]:
                try:
                    txt = a.inner_text().strip()[:100]
                    href = a.get_attribute("href") or ""
                    if txt and href:
                        links.append({"texto": txt, "href": href})
                except Exception:
                    pass
        except Exception:
            pass

        botoes = []
        try:
            for b in page.locator("button").all()[:25]:
                try:
                    txt = b.inner_text().strip()[:80]
                    if txt:
                        botoes.append({"texto": txt})
                except Exception:
                    pass
        except Exception:
            pass

        inputs = []
        try:
            for i in page.locator("input, textarea").all()[:20]:
                try:
                    info = {
                        "tipo": i.get_attribute("type") or "text",
                        "name": i.get_attribute("name") or "",
                        "placeholder": i.get_attribute("placeholder") or "",
                    }
                    if info["name"] or info["placeholder"]:
                        inputs.append(info)
                except Exception:
                    pass
        except Exception:
            pass

        return {
            "status": "ok",
            "url": url,
            "texto": texto,
            "links": links,
            "botoes": botoes,
            "inputs": inputs,
            "total_links": len(links),
            "total_botoes": len(botoes),
        }
    except Exception as e:
        print(f"[READ_PAGE_STRUCTURED] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/request_confirmation")
def request_confirmation(data: Confirmation):
    global pending_confirmation
    print(f"[REQUEST_CONFIRMATION] acao={data.acao!r} detalhes={data.detalhes!r}")

    if pending_confirmation is not None:
        idade = time.time() - pending_confirmation["timestamp"]
        if idade < CONFIRMATION_TIMEOUT:
            acao_pendente = pending_confirmation["acao"]
            detalhes_pendentes = pending_confirmation.get("detalhes", "")
            msg = (
                f"JA EXISTE UMA CONFIRMACAO PENDENTE: {acao_pendente} ({detalhes_pendentes}). "
                f"NAO chame request_confirmation de novo! "
                f"Se o usuario ja respondeu 'sim', chame a ferramenta destrutiva DIRETAMENTE agora "
                f"(email_delete, delete_file, move_file, email_reply ou email_send)."
            )
            print(f"[REQUEST_CONFIRMATION] BLOQUEADO (loop detectado)")
            return {"status": "bloqueado", "result": msg}
        else:
            pending_confirmation = None

    pending_confirmation = {
        "acao": data.acao,
        "detalhes": data.detalhes,
        "timestamp": time.time(),
        "confirmada": False,
        "acao_pendente": data.acao_pendente,
        "parametros": data.parametros,
    }

    # Fonte única: a tarefa entra em aguardando_aprovacao e o widget
    # mostra Aprovar/Recusar com efeito real (confirm_and_execute).
    _ativa = _hub.ativa()
    if data.task_id and _hub.obter(data.task_id):
        _hub.perguntar(data.task_id, f"{data.acao} {data.detalhes}".strip(),
                       confirmacao={"acao": data.acao})
        pending_confirmation["task_id"] = data.task_id
    elif _ativa is not None and _ativa["fase"] in _execution.FASES_ATIVAS:
        _hub.perguntar(_ativa["task_id"],
                       f"{data.acao} {data.detalhes}".strip(),
                       confirmacao={"acao": data.acao})
        pending_confirmation["task_id"] = _ativa["task_id"]
    else:
        _nova = _hub.registrar(data.acao, origem=data.origem)
        _hub.perguntar(_nova["task_id"],
                       f"{data.acao} {data.detalhes}".strip(),
                       confirmacao={"acao": data.acao})
        pending_confirmation["task_id"] = _nova["task_id"]

    msg = f"CONFIRMACAO NECESSARIA: {data.acao}"
    if data.detalhes:
        msg += f" ({data.detalhes})"
    msg += ". Aguardando resposta do usuario (sim/nao)."
    msg += " Quando o usuario responder 'sim', chame a ferramenta destrutiva DIRETAMENTE."
    return {"status": "aguardando", "result": msg}


@app.get("/confirmation_status")
def confirmation_status():
    """Estado da confirmação pendente para a plataforma/widget."""
    if pending_confirmation is None:
        return {"status": "ok", "pending": False}
    idade = time.time() - pending_confirmation["timestamp"]
    if idade > CONFIRMATION_TIMEOUT:
        return {"status": "ok", "pending": False, "expired": True}
    return {"status": "ok", "pending": True,
            "acao": pending_confirmation.get("acao", ""),
            "detalhes": pending_confirmation.get("detalhes", ""),
            "timestamp": pending_confirmation["timestamp"],
            "expires_in": max(0, CONFIRMATION_TIMEOUT - idade),
            "executing": bool(pending_confirmation.get("confirmada")),
            "task_id": pending_confirmation.get("task_id")}


@app.post("/confirm_action")
def confirm_action():
    global pending_confirmation
    print("[CONFIRM_ACTION]")

    if pending_confirmation is None:
        return {"status": "erro", "result": "Nenhuma acao pendente de confirmacao."}

    if time.time() - pending_confirmation["timestamp"] > CONFIRMATION_TIMEOUT:
        pending_confirmation = None
        return {"status": "erro", "result": "Confirmacao expirada (mais de 5 minutos). Refaca a solicitacao."}

    pending_confirmation["confirmada"] = True
    acao = pending_confirmation["acao"]
    return {"status": "ok", "result": f"Confirmacao registrada para: {acao}. Agora voce pode executar a acao."}


@app.post("/cancel_confirmation")
def cancel_confirmation():
    global pending_confirmation
    print("[CANCEL_CONFIRMATION]")
    if pending_confirmation is None:
        return {"status": "ok", "result": "Nenhuma acao pendente para cancelar."}
    pending_confirmation = None
    return {"status": "ok", "result": "Confirmacao cancelada."}


@app.post("/confirm_and_execute")
def confirm_and_execute():
    global pending_confirmation
    print("[CONFIRM_AND_EXECUTE]")

    if pending_confirmation is None:
        return {"status": "erro", "result": "Nenhuma acao pendente de confirmacao."}

    if time.time() - pending_confirmation["timestamp"] > CONFIRMATION_TIMEOUT:
        pending_confirmation = None
        return {"status": "erro", "result": "Confirmacao expirada."}

    if not pending_confirmation.get("confirmada"):
        return {"status": "erro", "result": "Acao ainda nao confirmada pelo usuario."}
    acao = pending_confirmation.get("acao_pendente", "") or pending_confirmation.get("acao", "")
    params = pending_confirmation.get("parametros", {})

    if not acao:
        pending_confirmation = None
        return {"status": "erro", "result": "Nenhuma acao pendente configurada."}

    print(f"[CONFIRM_AND_EXECUTE] Executando {acao} com {params}")

    try:
        if acao == "email_delete":
            resultado = email_delete(EmailDelete(**params))
        elif acao == "delete_file":
            resultado = delete_file(DeleteFile(**params))
        elif acao == "move_file":
            resultado = move_file(MoveFile(**params))
        elif acao == "email_reply":
            resultado = email_reply(EmailReply(**params))
        elif acao == "email_send":
            resultado = email_send(EmailSend(**params))
        else:
            pending_confirmation = None
            return {"status": "erro", "result": f"Acao desconhecida: {acao}"}

        pending_confirmation = None
        return resultado
    except Exception as e:
        print(f"[CONFIRM_AND_EXECUTE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro ao executar {acao}: {type(e).__name__}: {e}"}


# E-mail (Gmail IMAP/SMTP): bloco extraído para tasks/routes_email.py,
# incluído nesta mesma posição para manter a ordem de registo das rotas.
# Credenciais injetadas como getters: leem GMAIL_USER/GMAIL_APP_PASSWORD
# atuais deste módulo a cada chamada (monkeypatch em agent.GMAIL_* vale).
from tasks import routes_email as _routes_email

_routes_email.configure(lambda: GMAIL_USER, lambda: GMAIL_APP_PASSWORD)
app.include_router(_routes_email.router)
_conectar_imap = _routes_email._conectar_imap
_get_trash_folder = _routes_email._get_trash_folder
email_list = _routes_email.email_list
email_read = _routes_email.email_read
email_send = _routes_email.email_send
email_mark_read = _routes_email.email_mark_read
email_mark_unread = _routes_email.email_mark_unread
email_move = _routes_email.email_move
email_delete = _routes_email.email_delete
email_search = _routes_email.email_search
email_reply = _routes_email.email_reply


@app.post("/get_current_time")
def get_current_time():
    print("[GET_CURRENT_TIME]")
    agora = datetime.datetime.now()
    dias = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
    dia_semana = dias[agora.weekday()]
    resultado = agora.strftime(f"%d/%m/%Y %H:%M:%S ({dia_semana})")
    return {"status": "ok", "result": resultado}


@app.post("/save_note")
def save_note(data: SaveNote):
    print(f"[SAVE_NOTE] texto={data.texto[:80]!r}")
    try:
        agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(NOTES_FILE, "a", encoding="utf-8-sig") as f:
            f.write(f"[{agora}] {data.texto}\n")
        return {"status": "ok", "result": f"Nota salva em {NOTES_FILE}"}
    except Exception as e:
        print(f"[SAVE_NOTE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/read_notes")
def read_notes():
    print("[READ_NOTES]")
    try:
        if not os.path.exists(NOTES_FILE):
            return {"status": "ok", "result": "(nenhuma nota salva ainda)"}
        with open(NOTES_FILE, "r", encoding="utf-8-sig") as f:
            conteudo = f.read()
        if not conteudo.strip():
            return {"status": "ok", "result": "(nenhuma nota salva ainda)"}
        return {"status": "ok", "result": conteudo[-3000:]}
    except Exception as e:
        print(f"[READ_NOTES] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/get_weather")
def get_weather(data: GetWeather):
    cidade = data.cidade.strip() if data.cidade else ""
    if not cidade:
        cidade = _detectar_cidade_por_ip()
    if not cidade:
        return {"status": "erro", "result": "Qual cidade? Informe a cidade ou salve a sua na primeira execução (MYRA_CITY). / Which city? Tell me the city or save yours in the first-run assistant (MYRA_CITY)."}
    print(f"[GET_WEATHER] cidade={cidade}")
    try:
        # Prioriza o país explicitado para evitar resolver "Roscommon" em outro país.
        nome_busca = cidade
        country_code = ""
        if "irlanda" in cidade.lower() or "ireland" in cidade.lower():
            nome_busca = _re.sub(r"[, ]*(irlanda|ireland)\s*$", "", cidade, flags=_re.IGNORECASE).strip()
            country_code = "&countryCode=IE"
        geo_url = (
            "https://geocoding-api.open-meteo.com/v1/search"
            f"?name={urllib.parse.quote(nome_busca)}&count=5&language=pt&format=json{country_code}"
        )
        with urllib.request.urlopen(geo_url, timeout=10) as r:
            geo = json.loads(r.read().decode())

        resultados_geo = geo.get("results") or []
        if not resultados_geo:
            return {"status": "erro", "result": f"Cidade '{cidade}' nao encontrada"}

        # Quando o usuário informa um país, escolhe o resultado correspondente.
        local = resultados_geo[0]
        if country_code:
            local = next(
                (item for item in resultados_geo if item.get("country_code") == "IE"),
                local,
            )
        lat = local["latitude"]
        lon = local["longitude"]
        nome = local["name"]
        pais = local.get("country", "")

        clima_url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
            "&forecast_days=7&timezone=auto"
        )
        with urllib.request.urlopen(clima_url, timeout=10) as r:
            clima = json.loads(r.read().decode())

        codigos = {
            0: "ceu limpo", 1: "principalmente limpo", 2: "parcialmente nublado", 3: "nublado",
            45: "nevoeiro", 48: "nevoeiro com geada",
            51: "chuvisco leve", 53: "chuvisco moderado", 55: "chuvisco denso",
            56: "chuvisco congelante leve", 57: "chuvisco congelante intenso",
            61: "chuva leve", 63: "chuva moderada", 65: "chuva forte",
            66: "chuva congelante leve", 67: "chuva congelante forte",
            71: "neve leve", 73: "neve moderada", 75: "neve forte", 77: "graos de neve",
            80: "pancadas de chuva leves", 81: "pancadas de chuva moderadas", 82: "pancadas de chuva fortes",
            85: "pancadas de neve leves", 86: "pancadas de neve fortes",
            95: "trovoada", 96: "trovoada com granizo leve", 99: "trovoada com granizo forte",
        }

        atual = clima.get("current") or {}
        descricao_atual = codigos.get(atual.get("weather_code"), "condicao indisponivel")
        resultado = (
            f"Clima atual em {nome}, {pais}: {atual.get('temperature_2m', 'N/D')}°C, "
            f"{descricao_atual}, umidade {atual.get('relative_humidity_2m', 'N/D')}%, "
            f"vento {atual.get('wind_speed_10m', 'N/D')} km/h.\n"
            "Previsao para os proximos 7 dias:"
        )

        diaria = clima.get("daily") or {}
        datas = diaria.get("time") or []
        maximas = diaria.get("temperature_2m_max") or []
        minimas = diaria.get("temperature_2m_min") or []
        codigos_diarios = diaria.get("weather_code") or []
        chuva = diaria.get("precipitation_probability_max") or []
        linhas = []
        for i, data_dia in enumerate(datas[:7]):
            codigo_dia = codigos_diarios[i] if i < len(codigos_diarios) else None
            desc_dia = codigos.get(codigo_dia, "condicao indisponivel")
            minima = minimas[i] if i < len(minimas) else "N/D"
            maxima = maximas[i] if i < len(maximas) else "N/D"
            prob_chuva = chuva[i] if i < len(chuva) and chuva[i] is not None else "N/D"
            linhas.append(
                f"{data_dia}: {desc_dia}; minima {minima}°C, maxima {maxima}°C; "
                f"probabilidade maxima de chuva {prob_chuva}%"
            )
        if not linhas:
            return {"status": "erro", "result": "A fonte meteorologica nao retornou previsao diaria."}
        resultado += "\n" + "\n".join(linhas)
        return {"status": "ok", "result": resultado}
    except Exception as e:
        print(f"[GET_WEATHER] ERRO: {e}")
        return {"status": "erro", "result": f"Erro ao consultar a previsao meteorologica: {type(e).__name__}: {e}"}


@app.post("/run_python")
def run_python(data: RunPython):
    print(f"[RUN_PYTHON] codigo={data.codigo[:80]!r}")
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(data.codigo)
            arquivo = f.name

        resultado = subprocess.run(
            ["python", arquivo],
            capture_output=True,
            text=True,
            timeout=15,
        )

        os.unlink(arquivo)

        saida = resultado.stdout[:3000] if resultado.stdout else ""
        erro = resultado.stderr[:1000] if resultado.stderr else ""

        if erro and not saida:
            return {"status": "erro", "result": f"ERRO:\n{erro}"}

        return {"status": "ok", "result": saida + (f"\n(stderr: {erro})" if erro else "")}
    except subprocess.TimeoutExpired:
        return {"status": "erro", "result": "Timeout: codigo demorou mais de 15 segundos"}
    except Exception as e:
        print(f"[RUN_PYTHON] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/list_dir")
def list_dir(data: ListDir):
    print(f"[LIST_DIR] caminho={data.caminho}")
    try:
        os.makedirs(WORKSPACE_DIR, exist_ok=True)
        try:
            caminho_completo = caminho_no_workspace(data.caminho)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado: {e}"}

        if not os.path.exists(caminho_completo):
            return {"status": "erro", "result": f"Caminho nao encontrado: {data.caminho}"}

        itens = []
        for item in os.listdir(caminho_completo):
            item_path = os.path.join(caminho_completo, item)
            tipo = "DIR" if os.path.isdir(item_path) else "FILE"
            tamanho = os.path.getsize(item_path) if os.path.isfile(item_path) else 0
            itens.append(f"{tipo}: {item} ({tamanho} bytes)")

        return {"status": "ok", "result": "\n".join(itens) if itens else "(pasta vazia)"}
    except Exception as e:
        print(f"[LIST_DIR] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/read_file")
def read_file(data: ReadFile):
    print(f"[READ_FILE] caminho={data.caminho}")
    try:
        try:
            caminho_completo = caminho_no_workspace(data.caminho)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado: {e}"}

        if not os.path.exists(caminho_completo):
            return {"status": "erro", "result": f"Arquivo nao encontrado: {data.caminho}"}

        if not os.path.isfile(caminho_completo):
            return {"status": "erro", "result": f"Nao e um arquivo: {data.caminho}"}

        # Leitura real multi-formato (PDF/DOCX/XLSX/PPTX/CSV/texto/código/
        # imagem OCR-visão/áudio), com segmentos citáveis e paginação.
        # "result" mantém compatibilidade com planner/clientes antigos.
        leitura = _file_reader.read_file(
            caminho_completo, offset=data.offset, limit_chars=data.limit_chars)
        return {**leitura, "result": leitura["texto"]}
    except _file_reader.FileReadError as e:
        return {"status": "erro", "result": str(e)}
    except Exception as e:
        print(f"[READ_FILE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/write_file")
def write_file(data: WriteFile):
    print(f"[WRITE_FILE] caminho={data.caminho}")
    try:
        os.makedirs(WORKSPACE_DIR, exist_ok=True)
        try:
            caminho_completo = caminho_no_workspace(data.caminho)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado: {e}"}

        os.makedirs(os.path.dirname(caminho_completo), exist_ok=True)

        with open(caminho_completo, "w", encoding="utf-8-sig") as f:
            f.write(data.conteudo)

        return {"status": "ok", "result": f"Arquivo salvo: {data.caminho} ({len(data.conteudo)} bytes)"}
    except Exception as e:
        print(f"[WRITE_FILE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/edit_file")
def edit_file(data: EditFile):
    """Edição cirúrgica (trecho único) sem reescrever o ficheiro inteiro."""
    os.makedirs(WORKSPACE_DIR, exist_ok=True)
    return _file_tools.edit_file(WORKSPACE_DIR, data.caminho,
                                 data.trecho_antigo, data.trecho_novo,
                                 data.hash_esperado)


@app.post("/glob_files")
def glob_files(data: GlobFiles):
    """Localiza ficheiros por padrão glob confinado ao workspace."""
    os.makedirs(WORKSPACE_DIR, exist_ok=True)
    return _file_tools.glob_files(WORKSPACE_DIR, data.padrao, data.limite)


@app.post("/web_search")
def web_search(data: WebSearch):
    print(f"[WEB_SEARCH] query={data.query!r}")
    try:
        import urllib.parse as _urlparse

        url = "https://html.duckduckgo.com/html/"
        payload = _urlparse.urlencode({"q": data.query}).encode()
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )

        with urllib.request.urlopen(req, timeout=15) as r:
            html = r.read().decode("utf-8", errors="ignore")

        resultados = []
        padrao = _re.compile(
            r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?'
            r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
            _re.DOTALL,
        )

        for i, match in enumerate(padrao.finditer(html)):
            if i >= data.max_resultados:
                break
            link = match.group(1)
            titulo = _re.sub(r"<[^>]+>", "", match.group(2)).strip()
            snippet = _re.sub(r"<[^>]+>", "", match.group(3)).strip()

            titulo = titulo.replace("&amp;", "&").replace("&#x27;", "'").replace("&quot;", '"')
            snippet = snippet.replace("&amp;", "&").replace("&#x27;", "'").replace("&quot;", '"')

            if "uddg=" in link:
                parsed = _urlparse.parse_qs(_urlparse.urlparse(link).query)
                if "uddg" in parsed:
                    link = parsed["uddg"][0]

            resultados.append(f"[{i+1}] {titulo}\n    URL: {link}\n    {snippet[:200]}")

        if not resultados:
            return {"status": "erro", "result": "Nenhum resultado encontrado"}

        return {"status": "ok", "result": "\n\n".join(resultados)}
    except Exception as e:
        print(f"[WEB_SEARCH] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.get("/browser/live")
def browser_live():
    """Ver a Myra trabalhando no navegador em tempo real: screenshot
    atual da página dela (sem abrir navegador novo). Sem página aberta,
    erro honesto. Interagir: pausar/retomar/cancelar/assumir já existem."""
    if page is None:
        return {"status": "erro", "result": "Navegador da Myra não está aberto agora."}
    try:
        import base64 as _b64
        dados = page.screenshot(type="jpeg", quality=55, full_page=False)
        return {"status": "ok", "url": page.url, "titulo": page.title(),
                "imagem": "data:image/jpeg;base64," + _b64.b64encode(dados).decode()}
    except Exception as e:
        return {"status": "erro", "result": f"Sem imagem ao vivo: {type(e).__name__}"}


@app.post("/screenshot")
def screenshot():
    start_browser()
    print("[SCREENSHOT]")
    try:
        os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
        agora = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        arquivo = os.path.join(SCREENSHOTS_DIR, f"screenshot_{agora}.png")

        page.screenshot(path=arquivo, full_page=False)
        print(f"[SCREENSHOT] salvo em {arquivo}")

        tamanho = os.path.getsize(arquivo)
        return {
            "status": "ok",
            "result": f"Screenshot salvo em {arquivo} ({tamanho} bytes)",
            "arquivo": arquivo,
        }
    except Exception as e:
        print(f"[SCREENSHOT] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/see")
def see(data: SeeImage):
    print("[SEE] analisando tela do PC...")
    try:
        os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

        resultado = _pc_screenshot_fn(salvar=True)
        if resultado.get("status") != "ok":
            return {"status": "erro", "result": f"Falha ao capturar tela: {resultado.get('result')}"}

        # O helper de screenshot pode devolver o caminho como "arquivo" (contrato legado)
        # ou "path" (contrato novo); aceite ambos para não abortar a análise visual.
        arquivo = resultado.get("path") or resultado.get("arquivo")
        if not arquivo or not os.path.exists(arquivo):
            return {"status": "erro", "result": "Screenshot nao foi salvo corretamente"}

        print(f"[SEE] screenshot do PC salvo em {arquivo}")

        import base64 as _base64
        with open(arquivo, "rb") as f:
            img_b64 = _base64.b64encode(f.read()).decode()

        payload = {
            "model": "Qwen3.5-0.8B",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": data.pergunta},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}}
                    ]
                }
            ],
            "max_tokens": 500,
        }

        req = urllib.request.Request(
            LLM_EYES_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                resposta = json.loads(r.read().decode("utf-8"))
            msg = resposta["choices"][0]["message"]
            conteudo = msg.get("content", "") or msg.get("reasoning_content", "")
        except Exception:
            conteudo = ""
        if not conteudo:
            # Fallback: modelo de visão do Ollama (mesmo da leitura de
            # imagem anexada); embedding nunca entra aqui.
            _chat, vision_model = _myra_resolve_models()
            if not vision_model:
                return {"status": "erro", "result":
                        "Nenhum modelo de visão instalado para olhar a tela. "
                        "Instale um grátis no Ollama (ex.: llava ou qwen2.5vl)."}
            payload = {"model": vision_model, "stream": False,
                       "messages": [{"role": "user", "content": data.pergunta,
                                     "images": [img_b64]}],
                       "options": {"temperature": 0.2, "num_predict": 700}}
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/chat",
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"}, method="POST")
            llm_result = _myra_ollama_call(req)
            conteudo = str((llm_result.get("message") or {}).get("content") or "").strip()
            if not conteudo:
                return {"status": "erro",
                        "result": "O modelo de visão retornou uma resposta vazia."}

        if conteudo:
            substituicoes = {
                "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â©": "ÃƒÆ’Ã‚Â©", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â¡": "ÃƒÆ’Ã‚Â¡", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â£": "ÃƒÆ’Ã‚Â£", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â¢": "ÃƒÆ’Ã‚Â¢", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Âª": "ÃƒÆ’Ã‚Âª",
                "ÃƒÆ’Ã†â€™": "ÃƒÆ’Ã‚Â­", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â³": "ÃƒÆ’Ã‚Â³", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â´": "ÃƒÆ’Ã‚Â´", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Âµ": "ÃƒÆ’Ã‚Âµ", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Âº": "ÃƒÆ’Ã‚Âº",
                "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â¼": "ÃƒÆ’Ã‚Â¼", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â§": "ÃƒÆ’Ã‚Â§", "ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â±": "ÃƒÆ’Ã‚Â±",
            }
            for errado, certo in substituicoes.items():
                conteudo = conteudo.replace(errado, certo)

        print(f"[SEE] resposta: {conteudo[:100]}...")
        return {"status": "ok", "result": conteudo, "screenshot": arquivo}
    except Exception as e:
        print(f"[SEE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/delete_file")
def delete_file(data: DeleteFile):
    print(f"[DELETE_FILE] caminho={data.caminho}")
    try:
        try:
            caminho_completo = caminho_no_workspace(data.caminho)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado: {e}"}

        if not os.path.exists(caminho_completo):
            return {"status": "erro", "result": f"Arquivo nao encontrado: {data.caminho}"}

        if not os.path.isfile(caminho_completo):
            return {"status": "erro", "result": f"Nao e um arquivo: {data.caminho}"}

        os.remove(caminho_completo)
        return {"status": "ok", "result": f"Arquivo apagado: {data.caminho}"}
    except Exception as e:
        print(f"[DELETE_FILE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/create_dir")
def create_dir(data: CreateDir):
    print(f"[CREATE_DIR] caminho={data.caminho}")
    try:
        try:
            caminho_completo = caminho_no_workspace(data.caminho)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado: {e}"}

        os.makedirs(caminho_completo, exist_ok=True)
        return {"status": "ok", "result": f"Pasta criada: {data.caminho}"}
    except Exception as e:
        print(f"[CREATE_DIR] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/move_file")
def move_file(data: MoveFile):
    print(f"[MOVE_FILE] origem={data.origem} destino={data.destino}")
    try:
        try:
            origem_completa = caminho_no_workspace(data.origem)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado (origem): {e}"}
        try:
            destino_completo = caminho_no_workspace(data.destino)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado (destino): {e}"}

        if not os.path.exists(origem_completa):
            return {"status": "erro", "result": f"Origem nao encontrada: {data.origem}"}

        os.makedirs(os.path.dirname(destino_completo), exist_ok=True)
        os.replace(origem_completa, destino_completo)
        return {"status": "ok", "result": f"Arquivo movido: {data.origem} -> {data.destino}"}
    except Exception as e:
        print(f"[MOVE_FILE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@app.post("/search_in_files")
def search_in_files(data: SearchInFiles):
    print(f"[SEARCH_IN_FILES] termo={data.termo!r}")
    try:
        os.makedirs(WORKSPACE_DIR, exist_ok=True)
        termo_lower = data.termo.lower()
        resultados = []

        for raiz, dirs, arquivos in os.walk(WORKSPACE_DIR):
            for nome in arquivos:
                if data.extensao and not nome.endswith(data.extensao):
                    continue
                caminho_arquivo = os.path.join(raiz, nome)
                try:
                    with open(caminho_arquivo, "r", encoding="utf-8-sig", errors="ignore") as f:
                        for num_linha, linha in enumerate(f, 1):
                            if termo_lower in linha.lower():
                                relativo = os.path.relpath(caminho_arquivo, WORKSPACE_DIR)
                                resultados.append(f"{relativo}:{num_linha}: {linha.strip()[:120]}")
                                if len(resultados) >= 50:
                                    break
                except Exception:
                    pass
                if len(resultados) >= 50:
                    break
            if len(resultados) >= 50:
                break

        if not resultados:
            return {"status": "ok", "result": f"Nenhuma ocorrencia de {data.termo!r} encontrada."}

        return {"status": "ok", "result": f"{len(resultados)} ocorrencia(s):\n" + "\n".join(resultados)}
    except Exception as e:
        print(f"[SEARCH_IN_FILES] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


# /email_delete_by_search: router tardio de tasks/routes_email.py,
# incluído nesta posição original para manter a ordem de registo.
app.include_router(_routes_email.router_delete_by_search)
email_delete_by_search = _routes_email.email_delete_by_search


from computer.controller import (
    move_mouse as _pc_move_mouse,
    click as _pc_click_fn,
    double_click as _pc_double_click_fn,
    right_click as _pc_right_click_fn,
    type_text as _pc_type_text_fn,
    press_key as _pc_press_key_fn,
    hotkey as _pc_hotkey_fn,
    scroll as _pc_scroll_fn,
)
from computer.screen import screenshot as _pc_screenshot_fn
from computer.windows import (
    get_windows as _pc_get_windows,
    get_active_window as _pc_get_active_window,
    focus_window as _pc_focus_window,
)


@app.post("/pc_move_mouse")
def pc_move_mouse(data: PCMoveMouse):
    print(f"[PC_MOVE_MOUSE] x={data.x} y={data.y}")
    return _pc_move_mouse(data.x, data.y, data.duration)


@app.post("/pc_click")
def pc_click(data: PCClick):
    print(f"[PC_CLICK] x={data.x} y={data.y} button={data.button}")
    return _pc_click_fn(data.x, data.y, data.button)


@app.post("/pc_double_click")
def pc_double_click(data: PCClickXY):
    print(f"[PC_DOUBLE_CLICK] x={data.x} y={data.y}")
    return _pc_double_click_fn(data.x, data.y)


@app.post("/pc_right_click")
def pc_right_click(data: PCClickXY):
    print(f"[PC_RIGHT_CLICK] x={data.x} y={data.y}")
    return _pc_right_click_fn(data.x, data.y)


@app.post("/pc_type_text")
def pc_type_text(data: PCTypeText):
    print(f"[PC_TYPE_TEXT] len={len(data.text)}")
    return _pc_type_text_fn(data.text, data.interval)


@app.post("/pc_press_key")
def pc_press_key(data: PCPressKey):
    print(f"[PC_PRESS_KEY] key={data.key}")
    return _pc_press_key_fn(data.key)


@app.post("/pc_hotkey")
def pc_hotkey(data: PCHotkey):
    print(f"[PC_HOTKEY] keys={data.keys}")
    return _pc_hotkey_fn(*data.keys)


@app.post("/pc_scroll")
def pc_scroll(data: PCScroll):
    print(f"[PC_SCROLL] amount={data.amount}")
    return _pc_scroll_fn(data.amount)


@app.post("/pc_screenshot")
def pc_screenshot(data: PCScreenshot = None):
    salvar = data.salvar if data else True
    print(f"[PC_SCREENSHOT] salvar={salvar}")
    return _pc_screenshot_fn(salvar)


@app.post("/pc_get_windows")
def pc_get_windows():
    print("[PC_GET_WINDOWS]")
    return _pc_get_windows()


@app.post("/pc_get_active_window")
def pc_get_active_window():
    print("[PC_GET_ACTIVE_WINDOW]")
    return _pc_get_active_window()


@app.post("/pc_focus_window")
def pc_focus_window(data: PCFocusWindow):
    print(f"[PC_FOCUS_WINDOW] titulo={data.titulo}")
    return _pc_focus_window(data.titulo)


# Conversas da interface própria MYRA Desktop (sem OpenWebUI).
from tasks import conversations as _conversations


@app.get("/conversations")
def conversations_list():
    return {"status": "ok", "conversations": _conversations.list_chats(200)}


@app.post("/conversations/sync")
async def conversations_sync(request: Request):
    data = await request.json()
    return _conversations.sync(data.get("conversations") or [])


@app.post("/pc_get_chats")
def pc_get_chats(data: ChatList):
    chats = _conversations.list_chats(data.quantidade)
    titulos = [_fix_encoding(c.get("title", ""))[:60] for c in chats]
    return {"status": "ok", "result": "\n".join(titulos) if titulos else "(nenhum chat)"}


@app.post("/pc_remove_chat")
def pc_remove_chat(data: ChatDelete):
    return _conversations.remove(data.indice, data.chat_id)


@app.post("/pc_remove_chats_by_search")
def pc_remove_chats_by_search(data: ChatDeleteBySearch):
    return _conversations.remove_by_search(data.termo, data.limite)


@app.post("/pc_remove_all_chats")
def pc_remove_all_chats(data: ChatDeleteAll):
    return _conversations.remove_all(data.confirmar)


@app.post("/pc_rename_chat")
def pc_rename_chat(data: ChatRename):
    return _conversations.rename(data.novo_titulo, data.indice, data.chat_id)


CODE_MODEL_PRIMARY = "R4C3R/qwen2.5-coder-3b-heretic:latest"
CODE_MODEL_FALLBACK = "qwen2.5-coder:7b"
CODE_WORKSPACE = os.path.join(WORKSPACE_DIR, "code")
def _ollama_generate_url() -> str:
    base = (os.environ.get("MYRA_OLLAMA_URL")
            or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434")
    if "://" not in base:
        base = "http://" + base
    return base.replace("0.0.0.0", "127.0.0.1").rstrip("/") + "/api/generate"


def _llm_generate(prompt: str, system: str = "") -> dict:
    modelos = [CODE_MODEL_PRIMARY, CODE_MODEL_FALLBACK]

    for modelo in modelos:
        try:
            payload = {
                "model": modelo,
                "prompt": prompt,
                "system": system or "Voce e um programador senior. Responda com codigo limpo e comentado em portugues.",
                "stream": False,
                "options": {"temperature": 0.2, "num_ctx": 8192},
            }
            req = urllib.request.Request(
                _ollama_generate_url(),
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as r:
                resposta = json.loads(r.read().decode())
                texto = resposta.get("response", "")
                if texto:
                    return {"status": "ok", "result": texto, "modelo_usado": modelo}
        except Exception as e:
            print(f"[LLM_GENERATE] modelo {modelo} falhou: {e}")
            continue

    return {"status": "erro", "result": "Nenhum modelo disponivel. Rode 'ollama pull qwen2.5-coder:7b'"}


@app.post("/code_generate")
def code_generate(data: CodeGenerate):
    print(f"[CODE_GENERATE] {data.linguagem}: {data.descricao[:80]}")
    prompt = f"Crie um codigo {data.linguagem} que faca o seguinte:\n\n{data.descricao}\n\nResponda APENAS com o codigo, sem explicacoes antes ou depois."
    return _llm_generate(prompt)


@app.post("/code_explain")
def code_explain(data: CodeInput):
    print(f"[CODE_EXPLAIN] len={len(data.codigo)}")
    prompt = f"Explique o seguinte codigo de forma clara e didatica, linha por linha quando relevante:\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_analyze")
def code_analyze(data: CodeInput):
    print(f"[CODE_ANALYZE] len={len(data.codigo)}")
    prompt = f"Analise o codigo abaixo e identifique:\n1. Bugs ou erros logicos\n2. Problemas de seguranca\n3. Problemas de performance\n4. Boas praticas violadas\n5. Sugestoes de melhoria\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_review")
def code_review(data: CodeInput):
    print(f"[CODE_REVIEW] len={len(data.codigo)}")
    prompt = f"Faca um code review profissional do codigo abaixo. Aponte pontos fortes e fracos, sugira melhorias com exemplos.\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_refactor")
def code_refactor(data: CodeRefactor):
    print(f"[CODE_REFACTOR] objetivo={data.objetivo[:80]}")
    prompt = f"Refatore o codigo abaixo com o seguinte objetivo: {data.objetivo}\n\n```\n{data.codigo}\n```\n\nResponda com o codigo refatorado e uma breve explicacao das mudancas."
    return _llm_generate(prompt)


@app.post("/code_optimize")
def code_optimize(data: CodeInput):
    print(f"[CODE_OPTIMIZE] len={len(data.codigo)}")
    prompt = f"Otimize o codigo abaixo para melhor performance, mantendo o comportamento. Explique as otimizacoes.\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_convert")
def code_convert(data: CodeConvert):
    print(f"[CODE_CONVERT] {data.linguagem_origem} -> {data.linguagem_destino}")
    prompt = f"Converta o codigo {data.linguagem_origem} abaixo para {data.linguagem_destino}, mantendo a funcionalidade:\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_test")
def code_test(data: CodeTest):
    print(f"[CODE_TEST] framework={data.framework}")
    prompt = f"Crie testes unitarios usando {data.framework} para o codigo abaixo. Cubra casos normais, extremos e de erro.\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_document")
def code_document(data: CodeDoc):
    print(f"[CODE_DOCUMENT] formato={data.formato}")
    prompt = f"Adicione documentacao no formato {data.formato} (docstrings e comentarios) ao codigo abaixo, sem alterar a logica:\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_diff")
def code_diff(data: CodeDiff):
    print("[CODE_DIFF]")
    prompt = f"Compare os dois codigos abaixo e explique as diferencas:\n\n=== ANTES ===\n```\n{data.codigo_antigo}\n```\n\n=== DEPOIS ===\n```\n{data.codigo_novo}\n```"
    return _llm_generate(prompt)


@app.post("/code_sql")
def code_sql(data: CodeSQL):
    print(f"[CODE_SQL] dialeto={data.dialeto}")
    prompt = f"Crie uma query SQL ({data.dialeto}) para:\n\n{data.descricao}\n\nExplique brevemente a query."
    return _llm_generate(prompt)


@app.post("/code_regex")
def code_regex(data: CodeRegex):
    print(f"[CODE_REGEX] descricao={data.descricao[:80]}")
    prompt = f"Crie uma expressao regular (regex) que atenda a seguinte descricao:\n\n{data.descricao}\n\nExplique cada parte da regex."
    return _llm_generate(prompt)


@app.post("/code_scaffold")
def code_scaffold(data: CodeScaffold):
    print(f"[CODE_SCAFFOLD] tipo={data.tipo} nome={data.nome}")
    prompt = f"Crie a estrutura inicial (scaffold) de um projeto do tipo '{data.tipo}' chamado '{data.nome}'. Liste os arquivos necessarios e o conteudo de cada um."
    return _llm_generate(prompt)


@app.post("/code_run")
def code_run(data: CodeRun):
    print(f"[CODE_RUN] len={len(data.codigo)} timeout={data.timeout}")
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(data.codigo)
            arquivo = f.name

        resultado = subprocess.run(
            ["python", arquivo],
            capture_output=True,
            text=True,
            timeout=data.timeout,
        )

        os.unlink(arquivo)

        saida = resultado.stdout[:5000] if resultado.stdout else ""
        erro = resultado.stderr[:2000] if resultado.stderr else ""
        exit_code = resultado.returncode

        partes = [f"EXIT CODE: {exit_code}"]
        if saida:
            partes.append(f"STDOUT:\n{saida}")
        if erro:
            partes.append(f"STDERR:\n{erro}")

        return {
            "status": "ok" if exit_code == 0 else "erro",
            "result": "\n\n".join(partes),
        }
    except subprocess.TimeoutExpired:
        return {"status": "erro", "result": f"Timeout: codigo demorou mais de {data.timeout}s"}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/code_run_file")
def code_run_file(data: CodeRunFile):
    print(f"[CODE_RUN_FILE] {data.caminho}")
    try:
        os.makedirs(CODE_WORKSPACE, exist_ok=True)
        try:
            caminho_completo = caminho_no_workspace(data.caminho, CODE_WORKSPACE)
        except ValueError as e:
            return {"status": "erro", "result": f"Acesso negado: {e}"}

        if not os.path.exists(caminho_completo):
            return {"status": "erro", "result": f"Arquivo nao encontrado: {data.caminho}"}

        cmd = ["python", caminho_completo] + data.args
        resultado = subprocess.run(cmd, capture_output=True, text=True, timeout=data.timeout)

        saida = resultado.stdout[:5000] if resultado.stdout else ""
        erro = resultado.stderr[:2000] if resultado.stderr else ""

        partes = [f"EXIT CODE: {resultado.returncode}"]
        if saida:
            partes.append(f"STDOUT:\n{saida}")
        if erro:
            partes.append(f"STDERR:\n{erro}")

        return {"status": "ok" if resultado.returncode == 0 else "erro", "result": "\n\n".join(partes)}
    except subprocess.TimeoutExpired:
        return {"status": "erro", "result": f"Timeout: {data.timeout}s"}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/code_benchmark")
def code_benchmark(data: CodeBenchmark):
    print(f"[CODE_BENCHMARK] repeticoes={data.repeticoes}")
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(data.codigo)
            arquivo = f.name

        tempos = []
        for _ in range(min(data.repeticoes, 1000)):
            inicio = time.time()
            subprocess.run(["python", arquivo], capture_output=True, timeout=30)
            tempos.append(time.time() - inicio)

        os.unlink(arquivo)

        if not tempos:
            return {"status": "erro", "result": "Nenhuma execucao completada"}

        media = sum(tempos) / len(tempos)
        minimo = min(tempos)
        maximo = max(tempos)

        resultado = (
            f"Execucoes: {len(tempos)}\n"
            f"Media: {media*1000:.2f}ms\n"
            f"Minimo: {minimo*1000:.2f}ms\n"
            f"Maximo: {maximo*1000:.2f}ms"
        )
        return {"status": "ok", "result": resultado}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/code_dependencies")
def code_dependencies(data: CodeInput):
    print(f"[CODE_DEPENDENCIES] len={len(data.codigo)}")
    prompt = f"Analise o codigo abaixo e liste TODAS as dependencias externas necessarias (bibliotecas, modulos, pacotes). Formato: lista com comando 'pip install' pronto.\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_snippet")
def code_snippet(data: CodeGenerate):
    print(f"[CODE_SNIPPET] {data.descricao[:80]}")
    prompt = f"Crie um pequeno trecho de codigo {data.linguagem} pronto para colar que: {data.descricao}\n\nResponda APENAS com o codigo."
    return _llm_generate(prompt)


@app.post("/code_readme")
def code_readme(data: CodeInput):
    print(f"[CODE_README] len={len(data.codigo)}")
    prompt = f"Gere um arquivo README.md profissional para o seguinte codigo:\n\n```\n{data.codigo}\n```"
    return _llm_generate(prompt)


@app.post("/code_metrics")
def code_metrics(data: CodeInput):
    print(f"[CODE_METRICS] len={len(data.codigo)}")
    linhas = data.codigo.split("\n")
    total_linhas = len(linhas)
    linhas_vazias = sum(1 for l in linhas if not l.strip())
    linhas_comentario = sum(1 for l in linhas if l.strip().startswith("#"))
    linhas_codigo = total_linhas - linhas_vazias - linhas_comentario
    caracteres = len(data.codigo)

    resultado = (
        f"Total de linhas: {total_linhas}\n"
        f"Linhas de codigo: {linhas_codigo}\n"
        f"Linhas em branco: {linhas_vazias}\n"
        f"Linhas de comentario: {linhas_comentario}\n"
        f"Total de caracteres: {caracteres}"
    )
    return {"status": "ok", "result": resultado}


@app.post("/code_lint")
def code_lint(data: CodeInput):
    print(f"[CODE_LINT] len={len(data.codigo)}")
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(data.codigo)
            arquivo = f.name

        resultado = subprocess.run(["python", "-m", "py_compile", arquivo], capture_output=True, text=True, timeout=10)
        os.unlink(arquivo)

        if resultado.returncode == 0:
            return {"status": "ok", "result": "OK - Sem erros de sintaxe."}
        else:
            return {"status": "erro", "result": f"Erros encontrados:\n{resultado.stderr[:2000]}"}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


# ============================================================
# YOUTUBE ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â FASE 20.1: deteccao automatica de idioma via yt-dlp
# ============================================================

YOUTUBE_ID_REGEX = _re.compile(r"(?:v=|youtu\.be/|youtube\.com/embed/|shorts/)([A-Za-z0-9_-]{11})")
YOUTUBE_WORKSPACE = os.path.join(WORKSPACE_DIR, "youtube")

YOUTUBE_LANGS_PADRAO = ["pt", "en", "es", "fr", "de", "it", "ja", "ko", "zh", "ru", "ar", "hi"]


def _yt_extract_video_id(url_or_id: str) -> str:
    candidate = url_or_id.strip()
    if len(candidate) == 11 and _re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate):
        return candidate
    match = YOUTUBE_ID_REGEX.search(candidate)
    if not match:
        raise ValueError("Nao consegui extrair o video ID da URL/ID fornecida.")
    return match.group(1)


def _yt_probe_langs(url: str) -> dict:
    probe_opts = {
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "sleep_requests": 1,
    }
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL(probe_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        return {"ok": False, "manual": [], "auto": [],
                "error": f"Falha ao sondar legendas: {type(e).__name__}: {e}"}

    if not info:
        return {"ok": False, "manual": [], "auto": [], "error": "extract_info retornou vazio"}

    manual_raw = info.get("subtitles") or {}
    auto_raw = info.get("automatic_captions") or {}

    manual = [l for l in manual_raw.keys() if l != "live_chat"]
    auto = [l for l in auto_raw.keys() if l != "live_chat"]

    return {"ok": True, "manual": manual, "auto": auto, "error": None}


def _yt_escolher_idioma(disponiveis_manual: list, disponiveis_auto: list, preferidos: list):
    for lang in preferidos:
        for m in disponiveis_manual:
            if m == lang or m.startswith(lang + "-"):
                return m, "manual"
        for a in disponiveis_auto:
            if a == lang or a.startswith(lang + "-"):
                return a, "auto"

    if disponiveis_manual:
        return disponiveis_manual[0], "manual"
    if disponiveis_auto:
        return disponiveis_auto[0], "auto"

    return None, None


def _yt_download_transcript(url: str, idiomas: list = None) -> dict:
    video_id = _yt_extract_video_id(url)

    if idiomas:
        preferidos = list(idiomas)
        for l in YOUTUBE_LANGS_PADRAO:
            if l not in preferidos:
                preferidos.append(l)
    else:
        preferidos = list(YOUTUBE_LANGS_PADRAO)

    probe = _yt_probe_langs(url)
    if not probe["ok"]:
        return {"status": "erro", "result": probe["error"]}

    manual = probe["manual"]
    auto = probe["auto"]

    if not manual and not auto:
        return {
            "status": "erro",
            "result": (
                "Este video NAO tem nenhuma legenda disponivel "
                "(nem manual, nem automatica). "
                "Numa fase futura (FASE 20.5) podemos usar Whisper "
                "para transcrever o audio."
            ),
        }

    idioma_escolhido, source = _yt_escolher_idioma(manual, auto, preferidos)
    if not idioma_escolhido:
        return {
            "status": "erro",
            "result": "Nenhuma legenda utilizavel encontrada para este video.",
        }

    print(f"[YT] video={video_id} manual={manual} auto={auto} escolhido={idioma_escolhido} ({source})")

    with tempfile.TemporaryDirectory() as tmpdir:
        output_template = os.path.join(tmpdir, f"yt_{video_id}")

        dl_opts = {
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": [idioma_escolhido],
            "subtitlesformat": "vtt",
            "outtmpl": output_template,
            "quiet": True,
            "no_warnings": True,
            "ignoreerrors": False,
            "sleep_requests": 1,
            "extractor_retries": 3,
        }

        try:
            import yt_dlp
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                ydl.download([url])
        except Exception as e:
            return {
                "status": "erro",
                "result": f"Falha ao baixar legenda [{idioma_escolhido}]: {type(e).__name__}: {e}",
            }

        arquivos_vtt = [f for f in os.listdir(tmpdir) if f.endswith(".vtt")]
        if not arquivos_vtt:
            return {
                "status": "erro",
                "result": (
                    f"Baixou mas nao achou .vtt (idioma {idioma_escolhido}). "
                    "Talvez o YouTube tenha retornado vazio (429?)."
                ),
            }

        arquivo_escolhido = None
        for arq in arquivos_vtt:
            if f".{idioma_escolhido}." in arq:
                arquivo_escolhido = arq
                break
        if not arquivo_escolhido:
            arquivo_escolhido = arquivos_vtt[0]

        caminho_vtt = os.path.join(tmpdir, arquivo_escolhido)

        try:
            with open(caminho_vtt, "rb") as f:
                raw_bytes = f.read()
        except Exception as e:
            return {"status": "erro", "result": f"Falha ao ler o .vtt: {e}"}

        try:
            conteudo = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            conteudo = raw_bytes.decode("latin-1", errors="ignore")
            conteudo = _fix_encoding(conteudo)

        if "ÃƒÆ’Ã†â€™" in conteudo or "ÃƒÆ’Ã¢â‚¬Å¡" in conteudo:
            conteudo_fixed = _fix_encoding(conteudo)
            if conteudo_fixed.count("ÃƒÆ’Ã†â€™") < conteudo.count("ÃƒÆ’Ã†â€™"):
                conteudo = conteudo_fixed

        linhas = conteudo.split("\n")
        texto_final = []
        for linha in linhas:
            linha_strip = linha.strip()
            if not linha_strip:
                continue
            if linha_strip.startswith("WEBVTT"):
                continue
            if "-->" in linha_strip:
                continue
            if linha_strip.startswith("Kind:"):
                continue
            if linha_strip.startswith("Language:"):
                continue
            linha_limpa = _re.sub(r"<[^>]+>", "", linha_strip).strip()
            if linha_limpa:
                texto_final.append(linha_limpa)

        texto_unico = []
        anterior = None
        for linha in texto_final:
            if linha != anterior:
                texto_unico.append(linha)
                anterior = linha

        full_text = "\n".join(texto_unico)

        if not full_text.strip():
            return {
                "status": "erro",
                "result": f"A legenda [{idioma_escolhido}] foi baixada mas esta vazia.",
            }

        return {
            "status": "ok",
            "video_id": video_id,
            "idioma": idioma_escolhido,
            "source": source,
            "full_text": full_text,
            "total_caracteres": len(full_text),
        }


@app.post("/youtube_transcript")
def youtube_transcript(data: YouTubeTranscript):
    print(f"[YOUTUBE_TRANSCRIPT] url={data.url} (via yt-dlp Python API)")
    try:
        resultado = _yt_download_transcript(data.url, data.idiomas)

        if resultado.get("status") != "ok":
            return {"status": "erro", "result": resultado.get("result", "Erro desconhecido")}

        full_text = resultado["full_text"]
        total_chars = resultado["total_caracteres"]

        if total_chars > 5000:
            full_text = full_text[:5000] + f"\n\n... [truncado em 5000 de {total_chars} caracteres]"

        print(f"[YOUTUBE_TRANSCRIPT] OK: idioma={resultado['idioma']} ({resultado['source']}), {total_chars} chars")

        return {
            "status": "ok",
            "result": full_text,
            "video_id": resultado["video_id"],
            "idioma": resultado["idioma"],
            "source": resultado["source"],
            "total_caracteres": total_chars,
        }
    except Exception as e:
        print(f"[YOUTUBE_TRANSCRIPT] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/youtube_summarize")
def youtube_summarize(data: YouTubeSummarize):
    print(f"[YOUTUBE_SUMMARIZE] url={data.url}")
    try:
        resultado = _yt_download_transcript(data.url, data.idiomas)

        if resultado.get("status") != "ok":
            return {"status": "erro", "result": resultado.get("result", "Erro desconhecido")}

        full_text = resultado["full_text"]
        video_id = resultado["video_id"]
        idioma = resultado["idioma"]
        source = resultado["source"]

        max_chars = 6000
        texto_para_resumir = full_text[:max_chars] if len(full_text) > max_chars else full_text

        prompt = (
            f"Resuma a transcricao abaixo em no maximo {data.max_pontos} pontos principais. "
            f"Responda em portugues, de forma clara e objetiva. Inclua o tema geral do video.\n\n"
            f"TRANSCRICAO:\n{texto_para_resumir}"
        )

        resumo = _llm_generate(prompt)

        if resumo.get("status") != "ok":
            return {"status": "erro", "result": f"Falha ao resumir: {resumo.get('result')}"}

        texto_resumo = resumo["result"]
        print(f"[YOUTUBE_SUMMARIZE] OK: video={video_id}, resumo {len(texto_resumo)} chars")

        return {
            "status": "ok",
            "result": texto_resumo,
            "video_id": video_id,
            "idioma_transcricao": idioma,
            "source": source,
            "modelo_resumo": resumo.get("modelo_usado", "desconhecido"),
        }
    except Exception as e:
        print(f"[YOUTUBE_SUMMARIZE] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/youtube_ask")
def youtube_ask(data: YouTubeAsk):
    print(f"[YOUTUBE_ASK] url={data.url} pergunta={data.pergunta[:80]!r}")
    try:
        resultado = _yt_download_transcript(data.url, data.idiomas)

        if resultado.get("status") != "ok":
            return {"status": "erro", "result": resultado.get("result", "Erro desconhecido")}

        full_text = resultado["full_text"]
        video_id = resultado["video_id"]
        idioma = resultado["idioma"]
        source = resultado["source"]

        max_chars = 6000
        texto = full_text[:max_chars] if len(full_text) > max_chars else full_text

        prompt = (
            f"Com base APENAS na transcricao abaixo, responda a seguinte pergunta em portugues:\n\n"
            f"PERGUNTA: {data.pergunta}\n\n"
            f"Se a resposta NAO estiver na transcricao, diga exatamente: "
            f"'Essa informacao nao esta na transcricao do video.'\n\n"
            f"TRANSCRICAO:\n{texto}"
        )

        resposta = _llm_generate(prompt)

        if resposta.get("status") != "ok":
            return {"status": "erro", "result": f"Falha ao processar: {resposta.get('result')}"}

        texto_resposta = resposta["result"]
        print(f"[YOUTUBE_ASK] OK: video={video_id}, resposta {len(texto_resposta)} chars")

        return {
            "status": "ok",
            "result": texto_resposta,
            "video_id": video_id,
            "idioma_transcricao": idioma,
            "source": source,
            "modelo": resposta.get("modelo_usado", "desconhecido"),
        }
    except Exception as e:
        print(f"[YOUTUBE_ASK] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/youtube_save")
def youtube_save(data: YouTubeSave):
    print(f"[YOUTUBE_SAVE] url={data.url}")
    try:
        resultado = _yt_download_transcript(data.url, data.idiomas)

        if resultado.get("status") != "ok":
            return {"status": "erro", "result": resultado.get("result", "Erro desconhecido")}

        video_id = resultado["video_id"]
        idioma = resultado["idioma"]
        source = resultado["source"]
        full_text = resultado["full_text"]

        os.makedirs(YOUTUBE_WORKSPACE, exist_ok=True)

        nome_arquivo = data.nome.strip() if data.nome.strip() else video_id
        nome_arquivo = _re.sub(r"[^\w\-.]", "_", nome_arquivo)
        if not nome_arquivo.endswith(".txt"):
            nome_arquivo += ".txt"

        caminho = os.path.join(YOUTUBE_WORKSPACE, nome_arquivo)
        agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with open(caminho, "w", encoding="utf-8-sig") as f:
            f.write(f"# Transcricao do video: {video_id}\n")
            f.write(f"# URL original: {data.url}\n")
            f.write(f"# Idioma: {idioma} ({source})\n")
            f.write(f"# Salvo em: {agora}\n")
            f.write(f"# Total de caracteres: {len(full_text)}\n\n")
            f.write(full_text)

        tamanho = os.path.getsize(caminho)
        print(f"[YOUTUBE_SAVE] OK: {caminho} ({tamanho} bytes)")

        return {
            "status": "ok",
            "result": f"Transcricao salva em {nome_arquivo} ({tamanho} bytes, idioma {idioma})",
            "arquivo": nome_arquivo,
            "video_id": video_id,
            "idioma": idioma,
            "source": source,
        }
    except Exception as e:
        print(f"[YOUTUBE_SAVE] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/youtube_list")
def youtube_list(data: YouTubeList):
    print("[YOUTUBE_LIST]")
    try:
        os.makedirs(YOUTUBE_WORKSPACE, exist_ok=True)
        arquivos = [f for f in os.listdir(YOUTUBE_WORKSPACE) if f.endswith(".txt")]

        if not arquivos:
            return {"status": "ok", "result": "(nenhuma transcricao salva ainda)"}

        linhas = []
        for arq in sorted(arquivos):
            caminho = os.path.join(YOUTUBE_WORKSPACE, arq)
            tamanho = os.path.getsize(caminho)
            mtime = datetime.datetime.fromtimestamp(os.path.getmtime(caminho)).strftime("%d/%m/%Y %H:%M")
            linhas.append(f"{arq} ({tamanho} bytes, salvo em {mtime})")

        resultado = f"{len(arquivos)} transcricao(oes) salva(s):\n" + "\n".join(linhas)
        print(f"[YOUTUBE_LIST] OK: {len(arquivos)} arquivos")
        return {"status": "ok", "result": resultado}
    except Exception as e:
        print(f"[YOUTUBE_LIST] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


@app.post("/youtube_read")
def youtube_read(data: YouTubeRead):
    print(f"[YOUTUBE_READ] video_id={data.video_id}")
    try:
        os.makedirs(YOUTUBE_WORKSPACE, exist_ok=True)

        candidatos = [data.video_id, data.video_id + ".txt"]

        caminho = None
        for c in candidatos:
            p = os.path.join(YOUTUBE_WORKSPACE, c)
            if os.path.exists(p):
                caminho = p
                break

        if caminho is None:
            return {
                "status": "erro",
                "result": f"Transcricao nao encontrada: {data.video_id}. Use youtube_list para ver as disponiveis.",
            }

        with open(caminho, "r", encoding="utf-8-sig") as f:
            conteudo = f.read()

        if len(conteudo) > data.max_chars:
            conteudo = conteudo[:data.max_chars] + f"\n\n... [truncado em {data.max_chars} de {len(conteudo)} chars]"

        print(f"[YOUTUBE_READ] OK: {caminho}")

        return {
            "status": "ok",
            "result": conteudo,
            "arquivo": os.path.basename(caminho),
        }
    except Exception as e:
        print(f"[YOUTUBE_READ] ERRO: {e}")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


# ============================================================
# FASE 22-light ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Task simples com planner + retry
# ============================================================

def _t_search_google(query: str):
    return search_google(SearchGoogle(query=query))

def _t_open_url(url: str):
    return open_url(OpenURL(url=url))

def _t_read_page():
    return read_page()

def _t_web_search(query: str, max_resultados: int = 5):
    return web_search(WebSearch(query=query, max_resultados=max_resultados))

def _t_get_weather(cidade: str = ""):
    return get_weather(GetWeather(cidade=cidade))

def _t_get_current_time():
    return get_current_time()

def _t_youtube_transcript(url: str, idiomas: list = None):
    if idiomas is None:
        idiomas = ["pt", "en"]
    return youtube_transcript(YouTubeTranscript(url=url, idiomas=idiomas))

def _t_responder(pergunta: str):
    resposta = _llm_generate(pergunta)
    if resposta.get("status") == "ok":
        return {"status": "ok", "result": resposta["result"]}
    return resposta

registrar_ferramenta(
    "search_google", _t_search_google,
    "pesquisa no Google (evite; prefira web_search)"
)
registrar_ferramenta(
    "open_url", _t_open_url,
    "abre uma URL especifica no navegador"
)
registrar_ferramenta(
    "read_page", _t_read_page,
    "le o conteudo da pagina atual do navegador"
)
registrar_ferramenta(
    "web_search", _t_web_search,
    "pesquisa na web via DuckDuckGo (use para informacoes gerais, noticias, sites)"
)
registrar_ferramenta(
    "get_weather", _t_get_weather,
    "clima/tempo de uma cidade (use SEMPRE que falar de tempo, temperatura, chuva, previsao)"
)
registrar_ferramenta(
    "get_current_time", _t_get_current_time,
    "hora/data atual (use SEMPRE que falar de horas, datas, dia da semana)"
)
registrar_ferramenta(
    "youtube_transcript", _t_youtube_transcript,
    "transcricao de video do YouTube (use SEMPRE que tiver URL de youtube.com ou youtu.be)"
)
registrar_ferramenta(
    "responder", _t_responder,
    "sintetiza a resposta final em portugues (use como ULTIMO passo sempre)"
)

# FASE 24.2 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Ferramentas estruturadas (devolvem JSON)
# Ferramentas estruturadas (devolvem JSON)
st.registrar_todas(registrar_ferramenta)

# Navegador via CDP, sem extensão: os 12 nomes browser_* ligam ao
# Chrome lançado/anexado por tasks/browser_cdp.py. Padrão é o perfil
# próprio persistente da Myra; perfil pessoal só se o usuário escolher
# nas configurações, com a limitação honesta do Chrome.
def _url_http_valida(url: str) -> str | None:
    raw = str(url or "").strip()
    parsed = urllib.parse.urlparse(raw)
    if len(raw) > 2000 or parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return raw


def _ler_aba_cdp(tab) -> dict:
    titulo = tab.title()
    url = tab.url
    texto = tab.locator("body").inner_text(timeout=10000)[:5000]
    links = tab.locator("a").evaluate_all(
        "(els) => els.slice(0, 25).map(a => ({text: (a.innerText || '').trim(), href: a.href}))"
    )
    linhas = [f"Title: {titulo}", f"URL: {url}", f"Texto visivel:\n{texto}"]
    linhas.extend(f"LINK {x.get('text', '')} -> {x.get('href', '')}" for x in links if x.get("text"))
    return {"status": "ok", "result": "\n".join(linhas), "title": titulo,
            "url": url, "text": texto, "links": links, "source": "browser_cdp"}


def _t_cdp_open_url(url: str):
    raw = _url_http_valida(url)
    if not raw:
        return {"status": "erro", "result": "URL inválida: use uma URL HTTP/HTTPS completa."}
    try:
        return _t_open_url(raw)
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_get_tabs():
    try:
        start_browser()
        tabs = []
        for idx, tab in enumerate(context.pages):
            try:
                tabs.append({"id": idx, "title": tab.title(), "url": tab.url,
                             "active": tab is page})
            except Exception:
                continue
        return {"status": "ok", "result": tabs, "tabs": tabs,
                "profile_mode": browser_info.get("mode"), "source": "browser_cdp"}
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_read_active_tab(url_contains: str = ""):
    global page
    try:
        start_browser()
        alvo = page
        termo = str(url_contains or "").strip().lower()
        if termo:
            alvo = next((tab for tab in context.pages
                         if termo in tab.url.lower()), None)
            if alvo is None:
                return {"status": "erro",
                        "result": f"Nenhuma aba aberta contém {url_contains!r} na URL."}
            page = alvo
            page.bring_to_front()
        return _ler_aba_cdp(alvo)
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_read_page(url: str = ""):
    global page
    try:
        start_browser()
        if not str(url or "").strip():
            return _ler_aba_cdp(page)
        raw = _url_http_valida(url)
        if not raw:
            return {"status": "erro", "result": "URL inválida: use uma URL HTTP/HTTPS completa."}
        anterior = page
        temporaria = context.new_page()
        try:
            temporaria.goto(raw, timeout=20000)
            temporaria.wait_for_timeout(500)
            return _ler_aba_cdp(temporaria)
        finally:
            try:
                temporaria.close()
            except Exception:
                pass
            page = anterior
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_navigate_active_tab(url: str):
    return _t_cdp_open_url(url)


def _t_browser_new_tab(url: str):
    global page
    raw = _url_http_valida(url)
    if not raw:
        return {"status": "erro", "result": "URL inválida: use uma URL HTTP/HTTPS completa."}
    try:
        start_browser()
        page = context.new_page()
        page.goto(raw, timeout=20000)
        page.bring_to_front()
        return {"status": "ok",
                "result": f"Abri {raw} numa nova aba do navegador da Myra.",
                "url": page.url, "title": page.title(),
                "tab_id": list(context.pages).index(page),
                "profile_mode": browser_info.get("mode"), "source": "browser_cdp"}
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_close_tab(tab_id: int = None):
    global page
    try:
        start_browser()
        pages = list(context.pages)
        if not pages:
            page = context.new_page()
            return {"status": "ok", "result": "Criei uma nova aba em branco."}
        if tab_id is None:
            alvo = page if page in pages else pages[-1]
        elif isinstance(tab_id, int) and not isinstance(tab_id, bool) and 0 <= tab_id < len(pages):
            alvo = pages[tab_id]
        else:
            return {"status": "erro",
                    "result": f"ID de aba inválido: {tab_id}. Use browser_get_tabs."}
        alvo.close()
        remaining = list(context.pages)
        page = remaining[-1] if remaining else context.new_page()
        page.bring_to_front()
        return {"status": "ok", "result": "Aba fechada.", "url": page.url,
                "source": "browser_cdp"}
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_type_text(campo: str, texto: str):
    campo = str(campo or "").strip()
    if not campo or len(campo) > 500 or len(str(texto)) > 5000:
        return {"status": "erro",
                "result": "Informe campo (seletor CSS ou label) e texto com até 5000 caracteres."}
    parece_seletor = campo[0] in "#.[" or any(
        marca in campo for marca in ("=", ">", ":", "input", "textarea", "select"))
    try:
        if parece_seletor:
            return type_text(TypeText(text=texto, selector=campo))
        return type_text(TypeText(text=texto, field_text=campo))
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_click_text(text: str):
    alvo = str(text or "").strip()
    if not alvo or len(alvo) > 500:
        return {"status": "erro", "result": "Informe o texto do botão/link (até 500 caracteres)."}
    try:
        start_browser()
        for loc in (page.get_by_role("button", name=alvo, exact=True),
                    page.get_by_role("link", name=alvo, exact=True),
                    page.get_by_text(alvo, exact=True)):
            if loc.count() > 0:
                loc.first.click(timeout=15000)
                page.wait_for_timeout(1000)
                return {"status": "ok",
                        "result": f"Cliquei em '{alvo}'. URL: {page.url}",
                        "url": page.url, "source": "browser_cdp"}
        return {"status": "erro",
                "result": f"Nenhum botão/link visível com texto exato '{alvo}'."}
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_scroll(direcao: str = "down", quantidade: int = 500):
    direcao = str(direcao or "down").strip().lower()
    if direcao not in {"up", "down", "top", "bottom"}:
        return {"status": "erro", "result": 'direcao deve ser "up", "down", "top" ou "bottom".'}
    try:
        quantidade = max(0, min(int(quantidade), 100000))
        start_browser()
        if direcao == "top":
            page.evaluate("window.scrollTo(0, 0)")
        elif direcao == "bottom":
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        else:
            page.mouse.wheel(0, -quantidade if direcao == "up" else quantidade)
        page.wait_for_timeout(300)
        return {"status": "ok", "result": f"Scroll {direcao} executado em {page.url}",
                "url": page.url, "source": "browser_cdp"}
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _pesquisar_google_cdp(termo: str, *, visivel: bool,
                          delay_typing_ms: int = 150,
                          scroll_suave: bool = False):
    global page
    termo = str(termo or "").strip()
    if not termo or len(termo) > 200:
        return {"status": "erro", "result": "termo deve conter de 1 a 200 caracteres."}
    delay = max(0, min(int(delay_typing_ms), 1000))
    try:
        start_browser()
        anterior = page
        aba = context.new_page()
        try:
            aba.goto("https://www.google.com", timeout=20000)
            campo = aba.locator("textarea[name='q'], input[name='q']").first
            campo.click(timeout=10000)
            campo.press_sequentially(termo, delay=delay if visivel else 0)
            campo.press("Enter")
            aba.wait_for_timeout(3000)
            conteudo = aba.content().lower()
            if "sorry/index" in aba.url or "unusual traffic" in conteudo:
                aba.goto("https://duckduckgo.com/?q=" + urllib.parse.quote(termo),
                         timeout=20000)
                aba.wait_for_timeout(2000)
            if visivel:
                page = aba
                page.bring_to_front()
                if scroll_suave:
                    page.evaluate(
                        "window.scrollBy({top: 600, behavior: 'smooth'})")
                    page.wait_for_timeout(800)
                return {"status": "ok",
                        "result": f"Pesquisei por '{termo}' e deixei a aba aberta.",
                        "url": page.url, "title": page.title(),
                        "source": "browser_cdp"}
            resultado = _ler_aba_cdp(aba)
            resultado["result"] = (
                f"Resultados da pesquisa por '{termo}':\n" + resultado["result"])
            return resultado
        finally:
            if not visivel:
                try:
                    aba.close()
                except Exception:
                    pass
                page = anterior
    except Exception as exc:
        return {"status": "erro", "result": f"Navegador CDP: {exc}"}


def _t_browser_search_google(termo: str):
    return _pesquisar_google_cdp(termo, visivel=False)


def _t_browser_search_google_visivel(termo: str, delay_typing_ms: int = 150,
                                     scroll_suave: bool = False):
    return _pesquisar_google_cdp(
        termo, visivel=True, delay_typing_ms=delay_typing_ms,
        scroll_suave=bool(scroll_suave))


def _t_browser_wait(ms: int = 1000):
    if isinstance(ms, bool) or not isinstance(ms, int) or not 100 <= ms <= 30000:
        return {"status": "erro", "result": "ms deve ser um inteiro entre 100 e 30000."}
    time.sleep(ms / 1000.0)
    return {"status": "ok", "result": {"waited": ms}, "waited": ms}


for _name, _fn, _description in (
    ("browser_get_tabs", _t_browser_get_tabs, "Lista as abas reais do navegador da Myra via CDP, sem extensão. Retorna id, título, URL e aba ativa."),
    ("browser_read_active_tab", _t_browser_read_active_tab, "Lê título, URL, texto e links da aba ativa via CDP. Opcional: url_contains seleciona uma aba aberta cuja URL contenha o trecho."),
    ("browser_read_page", _t_browser_read_page, "Lê uma página via CDP; com url, abre aba temporária, lê e fecha. Sem url, lê a aba ativa."),
    ("browser_navigate_active_tab", _t_browser_navigate_active_tab, "Navega a aba ativa do navegador da Myra para uma URL HTTP/HTTPS via CDP, sem extensão."),
    ("browser_new_tab", _t_browser_new_tab, "Abre URL numa nova aba real do navegador da Myra via CDP. Perfil próprio persistente por padrão; login feito uma vez fica salvo nele."),
    ("browser_close_tab", _t_browser_close_tab, "Fecha uma aba pelo tab_id de browser_get_tabs; sem ID, fecha a aba ativa."),
    ("browser_type_text", _t_browser_type_text, "Preenche campo por seletor CSS ou label/placeholder. Obrigatórios: campo e texto."),
    ("browser_click_text", _t_browser_click_text, "Clica em botão/link visível com texto exato. Obrigatório: text."),
    ("browser_scroll", _t_browser_scroll, "Rola a aba ativa; direcao up/down/top/bottom e quantidade em pixels."),
    ("browser_search_google_visivel", _t_browser_search_google_visivel, "Pesquisa no Google numa aba visível via CDP, digitando com delay e mantendo a aba aberta."),
    ("browser_search_google", _t_browser_search_google, "Pesquisa no Google em aba temporária via CDP e retorna os resultados lidos."),
    ("browser_wait", _t_browser_wait, "Aguarda de 100 a 30000 milissegundos."),
):
    registrar_ferramenta(_name, _fn, _description)


# Ferramentas de sistema (arquivos, codigo, email, PC, utilitarias)
import tasks.system_tools as _system_tools
_system_tools.registrar_todas(registrar_ferramenta)

# FASE 27.5 - analise REA opcional, local e restrita a raizes autorizadas.
rea_tools.registrar_todas(registrar_ferramenta)

# ============================================================
# VISION LOCATE - ferramentas do planner
# ============================================================
from computer import vision_locate as _vision_module
from computer.vision_locate import vision_locate as _vision_locate_fn
from computer.vision_locate import vision_click as _vision_click_fn
from computer.vision_locate import vision_type as _vision_type_fn

# Injetar callback antes de registrar as ferramentas para destacar o alvo antes
# de o modulo vision_locate clicar ou digitar.
_vision_module.OVERLAY_TARGET_CALLBACK = _overlay_notify_target


def _t_vision_locate(descricao: str):
    return _overlay_emit_target(_vision_locate_fn(descricao), descricao)


def _t_vision_click(descricao: str):
    return _vision_click_fn(descricao)


def _t_vision_type(descricao: str, texto: str, limpar: bool = True):
    return _vision_type_fn(descricao, texto, limpar)

registrar_ferramenta(
    "vision_locate", _t_vision_locate,
    "Acha um elemento na tela pela descricao textual. Retorna coordenadas x, y. Use quando precisar saber onde clicar em algo que voce ve na tela mas nao sabe a posicao. Obrigatorio: descricao (ex: 'botao de login', 'New Chat')."
)
registrar_ferramenta(
    "vision_click", _t_vision_click,
    "Acha um elemento pela descricao e clica no centro dele. Use quando quiser clicar em algo visivel sem saber as coordenadas. Obrigatorio: descricao."
)
registrar_ferramenta(
    "vision_type", _t_vision_type,
    "Acha um campo pela descricao, clica e digita texto. Use para preencher formularios visualmente. Obrigatorio: descricao e texto."
)

# ============================================================
# VISION LOCATE - ferramentas do planner
# ============================================================



# FASE 24.4 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Injeta _widget_set no simple_task (evita import circular)
import tasks.simple_task as _simple_task_module
_simple_task_module._widget_set_injetado = _widget_set

# FASE 26 - no startup, tasks que ficaram "em_execucao" de um processo anterior
# (crash, fecho forcado, reinicio) viram "interrompido" e podem ser retomadas
# por /task_resume sem perder o historico.
try:
    _interrompidas = _simple_task_module.task_store.marcar_interrompidas()
    if _interrompidas:
        print(f"[STORE] {_interrompidas} task(s) marcada(s) como interrompida(s) - use /task_resume")
except Exception as _e:
    print(f"[STORE] aviso: nao foi possivel marcar tasks interrompidas: {_e}")



def _parcial_para_hub(task_id):
    """Callback de streaming: publica a resposta parcial no hub
    (SSE -> widget) no máximo a cada 80ms, e sempre a primeira
    palavra de imediato. Sem isto o widget só via a resposta no
    fim — parecia travado durante toda a geração."""
    estado = {"ultimo": 0.0, "texto": ""}

    def _on_parcial(texto):
        texto = str(texto or "")
        agora = time.monotonic()
        if texto == estado["texto"]:
            return
        if estado["texto"] and agora - estado["ultimo"] < 0.08:
            return
        estado["ultimo"] = agora
        estado["texto"] = texto
        _hub.atualizar(task_id, tipo="resposta_parcial",
                       resposta_parcial=texto)

    return _on_parcial


@app.post("/task_simple")
def task_simple(data: TaskSimple):
    """Entrada única: entra na fila sequencial global e só executa na
    sua vez (chat/widget/voz/Telegram/remoto/repetir, um de cada vez)."""
    with _turn_queue.sequential_turn(
            "tarefa:" + _execution.normalizar_origem(data.origem),
            bypass_token=data.queue_token):
        return _task_simple_inner(data)


def _task_simple_inner(data: TaskSimple):
    """Executa uma task: recebida -> planejando -> passos -> terminal real.

    A tarefa nasce registrada na fonte única (com origem) antes de rodar,
    então widget/chat/Telegram/voz veem a mesma coisa desde o início.
    """
    origem = _execution.normalizar_origem(data.origem)
    print(f"[TASK_SIMPLE] objetivo={data.objetivo!r} origem={origem}")
    registo = _task_store.criar_task(
        data.objetivo, max_passos=data.max_passos, task_id=data.task_id,
        origem=origem, conversa=not _myra_explicit_action(data.objetivo))
    task_id = registo["task_id"]
    resetar(task_id)
    resetar_pausa(task_id)
    if _hub.obter(task_id) is None:
        _hub.registrar(data.objetivo, origem=origem, task_id=task_id,
                       passo_total=data.max_passos,
                       conversa=not _myra_explicit_action(data.objetivo))
    else:
        _hub.atualizar(task_id, origem=origem,
                       conversa=not _myra_explicit_action(data.objetivo))
    try:
        # Deterministico ANTES de anunciar "Planejando": timer/volume/
        # agenda nao podem ficar 77s em planejando (foto do timer).
        _lem = _deterministic_prompt(data.objetivo)
        if _lem:
            _item, _conf = _lem
            _hub.atualizar(task_id, fase=_execution.CONCLUIDA, tipo="concluida",
                           resultado=_conf, erro=None, historico=[])
            return {"status": "ok", "objetivo": data.objetivo, "task_id": task_id,
                    "origem": origem, "plano": [], "historico": [],
                    "resultado_final": _conf, "agenda_item": _item}
        _hub.atualizar(task_id, fase=_execution.PLANEJANDO,
                       tipo="planejando", objetivo=data.objetivo,
                       passo_num=0, passo_total=data.max_passos,
                       historico=[], resultado=None, erro=None)
        resultado = executar_task(data.objetivo, max_passos=data.max_passos,
                                  task_id=task_id, origem=origem,
                                  on_parcial=_parcial_para_hub(task_id))
        historico = [{"ferramenta": h.get("ferramenta"), "ok": h.get("ok")}
                     for h in resultado.get("historico", [])]
        status = resultado.get("status")
        try:
            pode_desfazer = bool(_features.list_undo())
        except Exception:
            pode_desfazer = False
        if status == "ok":
            _hub.atualizar(task_id, fase=_execution.CONCLUIDA, tipo="concluida",
                           resultado=resultado.get("resultado_final"),
                           resposta_parcial="",
                           erro=None, historico=historico,
                           pode_desfazer=pode_desfazer)
        elif status == "pausado":
            _hub.atualizar(task_id, fase=_execution.PAUSADA, tipo="pausada",
                           historico=historico)
        elif status == "cancelado":
            _hub.atualizar(task_id, fase=_execution.CANCELADA, tipo="cancelada",
                           historico=historico)
        else:
            _hub.atualizar(task_id, fase=_execution.FALHOU, tipo="falhou",
                           erro=resultado.get("erro") or resultado.get("result"),
                           historico=historico, pode_desfazer=pode_desfazer)
        resultado.setdefault("task_id", task_id)
        resultado["origem"] = origem
        return resultado
    except Exception as e:
        print(f"[TASK_SIMPLE] ERRO: {e}")
        _hub.atualizar(task_id, fase=_execution.FALHOU, tipo="falhou",
                       erro=f"{type(e).__name__}: {e}")
        return {
            "status": "erro",
            "objetivo": data.objetivo,
            "task_id": task_id,
            "origem": origem,
            "plano": [],
            "historico": [],
            "resultado_final": None,
            "erro": f"{type(e).__name__}: {e}",
        }



# ============================================================
# FASE 28.3 - API remota autenticada para clientes mobile
# ============================================================
_remote_task_lock = threading.Lock()
_remote_task_scheduled = False

def _require_remote_api(authorization: str | None = Header(default=None)):
    return validar_token_remoto(authorization)

def _run_remote_task(data: TaskSimple):
    global _remote_task_scheduled
    try:
        task_simple(data)
    finally:
        with _remote_task_lock:
            _remote_task_scheduled = False

@app.get("/remote/v1/status")
def remote_v1_status(_authorized: bool = Depends(_require_remote_api)):
    status = _hub.snapshot()
    return {
        "state": status.get("state", "idle"),
        "task_id": status.get("task_id"),
        "objetivo": status.get("objetivo"),
        "passo_atual": status.get("passo_atual"),
        "passo_num": status.get("passo_num", 0),
        "passo_total": status.get("passo_total", 0),
        "resultado": status.get("resultado"),
        "erro": status.get("erro"),
    }

@app.post("/remote/v1/task")
def remote_v1_start_task(data: RemoteTaskRequest, background_tasks: BackgroundTasks, _authorized: bool = Depends(_require_remote_api)):
    global _remote_task_scheduled
    if not data.objetivo.strip():
        raise HTTPException(status_code=422, detail="Informe um objetivo de tarefa nao vazio.")
    # Fila sequencial real: aceita sempre e executa na sua vez, atrás
    # do turno atual — nunca rejeita por já existir tarefa.
    background_tasks.add_task(_run_remote_task, TaskSimple(objetivo=data.objetivo.strip(), max_passos=data.max_passos, origem="remoto"))
    return {"status": "accepted", "result": "Tarefa recebida e enfileirada pela MYRA."}

@app.post("/remote/v1/cancel")
def remote_v1_cancel(_authorized: bool = Depends(_require_remote_api)):
    return task_cancel()


# ============================================================
# FASE 28.2 - Controle remoto Telegram (opt-in por variaveis de ambiente)
# ============================================================

@app.get("/telegram/status")
def telegram_status():
    return telegram_bot.status()


@app.get("/remote_access/status")
def remote_access_status():
    return remote_access.tailscale_status()


@app.post("/telegram/start")
def telegram_start():
    return telegram_bot.start()


@app.post("/telegram/stop")
def telegram_stop():
    return telegram_bot.stop()


# Telegram por usuário: assistente guiado (BotFather -> token local ->
# código de pareamento só da conta do dono). Token nunca sai daqui.
@app.get("/telegram/setup")
def telegram_setup_status():
    from tasks import telegram_setup
    return {**telegram_setup.status(), "running": telegram_bot.running}


@app.post("/telegram/setup/token")
def telegram_setup_token(payload: dict = None):
    from tasks import telegram_setup
    resultado = telegram_setup.salvar_token(
        (payload or {}).get("token"), telegram_bot.test_connection)
    if resultado.get("status") == "ok":
        cfg = telegram_setup.config()
        telegram_bot.configure(cfg["token"], cfg["allowed_chat_ids"])
        telegram_bot.start()  # escuta o código de pareamento
    return resultado


@app.post("/telegram/setup/pair-code")
def telegram_setup_pair_code():
    from tasks import telegram_setup
    return telegram_setup.novo_codigo_pareamento()


@app.post("/telegram/setup/test")
def telegram_setup_test():
    try:
        username = telegram_bot.test_connection()
        return {"status": "ok", "bot_username": username,
                "pareado": bool(telegram_bot.allowed_chat_ids)}
    except Exception:
        return {"status": "erro",
                "erro_pt": "Não consegui falar com o Telegram. Confira token e internet.",
                "erro_en": "Could not reach Telegram. Check token and connection."}


@app.post("/telegram/setup/revoke")
def telegram_setup_revoke():
    from tasks import telegram_setup
    telegram_bot.configure("", set())
    return telegram_setup.revogar()


# ============================================================
# Rota OpenAI-compatible (interface própria MYRA Desktop e clientes locais)
# ============================================================

from fastapi.responses import JSONResponse


@app.post("/v1/chat/completions")
async def openai_chat_completions(request: Request):
    """Rota OpenAI-compatible da interface própria: executa e devolve no formato OpenAI."""
    try:
        data = await request.json()
    except Exception:
        data = {}

    data = _myra_apply_identity_headers(data, request.headers)
    _metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    origem_chat = _execution.normalizar_origem(
        _metadata.get("origem") or _metadata.get("surface")
        or data.get("origem") or "chat")
    messages = data.get("messages", [])
    model = data.get("model", "myra-agent")

    user_msg = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            content = m.get("content", "")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        user_msg = part.get("text", "")
                        break
            else:
                user_msg = content
            break

    print(f"[OPENAI] model={model} msg={user_msg!r}")

    # Clientes podem enviar prompts auxiliares de título/follow-ups/tags.
    # Eles não são tarefas do usuário e não devem sobrescrever o estado do widget.
    _msg_lower = user_msg.lower()
    _marcadores_internos = [
        "### task:",
        "generate a concise title",
        "generate 1-3 broad tags",
        "suggest 3-5 relevant follow-up",
        "suggest 3-5 follow-up questions",
        "summarizing the chat history",
        "categorizing the main themes",
        "<chat_history>",
    ]
    if any(m in _msg_lower for m in _marcadores_internos):
        if "generate a concise title" in _msg_lower:
            _resposta_interna = "MYRA task"
        elif "generate 1-3 broad tags" in _msg_lower:
            _resposta_interna = "MYRA, AI agent, automation"
        elif "suggest 3-5" in _msg_lower:
            _resposta_interna = "How does this work?; Can you explain the next step?; What should I try next?"
        else:
            _resposta_interna = "OK"
        return JSONResponse({
            "id": "chatcmpl-myra-internal",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": _resposta_interna}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        })

    if not user_msg.strip():
        return JSONResponse({
            "id": "chatcmpl-myra",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "Mensagem vazia."}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        })

    if data.get("stream"):
        # SSE OpenAI-compatible com tokens reais: a plataforma mostra
        # progresso durante a espera em vez de um pedido cego que
        # morria aos 120s (backend) / 180s (frontend). Erro a meio vai
        # como evento "error" honesto para a UI limpar estados e
        # oferecer tentar novamente. UTF-8 explicito ponta a ponta.
        from fastapi.responses import StreamingResponse as _SR
        q = asyncio.Queue()

        async def _emit(chunk):
            q.put_nowait(("chunk", chunk))

        async def _run():
            try:
                await _myra_route_message(data, messages, user_msg, model,
                                          origem=origem_chat, emit=_emit)
                q.put_nowait(("done", None))
            except Exception as exc:
                q.put_nowait(("error", exc))

        task = asyncio.ensure_future(_run())

        async def _sse():
            cid = f"chatcmpl-myra-{int(time.time())}"
            inicio = time.monotonic()
            # Feedback imediato: a UI sabe em <50ms que o pedido foi
            # recebido e esta a ser processado (antes: silencio ate
            # ao primeiro token, que com modelo local frio demorava).
            yield ("data: " + json.dumps(
                {"myra": {"stage": "pensando", "elapsed_s": 0}},
                ensure_ascii=False) + "\n\n").encode("utf-8")
            try:
                while True:
                    try:
                        kind, value = await asyncio.wait_for(q.get(), timeout=2)
                    except asyncio.TimeoutError:
                        # Progresso real enquanto nao ha tokens (ex.:
                        # tarefa/ferramenta a correr): segundos
                        # decorridos, nunca animacao inventada.
                        yield ("data: " + json.dumps(
                            {"myra": {"stage": "a_trabalhar",
                                      "elapsed_s": round(time.monotonic() - inicio)}},
                            ensure_ascii=False) + "\n\n").encode("utf-8")
                        continue
                    if kind == "chunk":
                        payload = {"id": cid, "object": "chat.completion.chunk",
                                   "created": int(time.time()), "model": model,
                                   "choices": [{"index": 0, "delta": {
                                       "role": "assistant", "content": value},
                                       "finish_reason": None}]}
                        yield ("data: " + json.dumps(payload, ensure_ascii=False)
                               + "\n\n").encode("utf-8")
                    elif kind == "error":
                        payload = {"error": {
                            "message": ("Não consegui concluir a resposta: "
                                        + str(value)[:300]),
                            "type": type(value).__name__}}
                        yield ("data: " + json.dumps(payload, ensure_ascii=False)
                               + "\n\n").encode("utf-8")
                        break
                    else:
                        payload = {"id": cid, "object": "chat.completion.chunk",
                                   "created": int(time.time()), "model": model,
                                   "choices": [{"index": 0, "delta": {},
                                                "finish_reason": "stop"}]}
                        yield ("data: " + json.dumps(payload, ensure_ascii=False)
                               + "\n\n").encode("utf-8")
                        break
            finally:
                if not task.done():
                    task.cancel()
            yield b"data: [DONE]\n\n"

        return _SR(_sse(), media_type="text/event-stream; charset=utf-8",
                   headers={"Cache-Control": "no-cache",
                            "X-Accel-Buffering": "no"})

    resposta_texto = await _myra_route_message(data, messages, user_msg, model, origem=origem_chat)

    return JSONResponse({
        "id": f"chatcmpl-myra-{int(time.time())}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": resposta_texto}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    })


# FASE 29 — roteamento central do chat MYRA (substitui o Pipe removido)
_MYRA_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "MYRA"
_MYRA_CHAT_MEMORY_PATH = _MYRA_DATA_DIR / "myra_chat_memory.json"
# Migração sem apagar dados: copia a memória antiga (nome legado) uma vez.
_LEGACY_CHAT_MEMORY_PATH = _MYRA_DATA_DIR / "myra_openwebui_chat_memory.json"
if not _MYRA_CHAT_MEMORY_PATH.exists() and _LEGACY_CHAT_MEMORY_PATH.exists():
    try:
        _MYRA_DATA_DIR.mkdir(parents=True, exist_ok=True)
        _MYRA_CHAT_MEMORY_PATH.write_bytes(_LEGACY_CHAT_MEMORY_PATH.read_bytes())
    except OSError:
        pass
_MYRA_CHAT_MEMORY_LOCK = threading.RLock()
_MYRA_CHAT_MAX_TURNS = 12
_MYRA_CHAT_MODEL = os.environ.get("MYRA_CHAT_MODEL", "qwen2.5:3b-instruct-q5_K_M")


def _myra_message_images(messages):
    """Imagens (base64) da última mensagem do usuário."""
    for item in reversed(messages or []):
        if not isinstance(item, dict) or item.get("role") != "user":
            continue
        content = item.get("content")
        if not isinstance(content, list):
            return []
        imgs = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "image_url":
                url = str((part.get("image_url") or {}).get("url") or "")
                if url.startswith("data:") and "," in url:
                    imgs.append(url.split(",", 1)[1])
        return imgs
    return []


def _myra_resolve_models():
    """(chat, visao) a partir dos modelos instalados + seleção salva.
    Embedding selecionado nunca quebra o chat: cai p/ chat válido."""
    try:
        from tasks import local_models as _lm
        from tasks import user_data as _ud
        models = _lm.detect(start_service=False)["models"]
        selected = (_ud.load_settings() or {}).get("chat_model") or ""
        chat = _lm.pick_chat_model(models, selected) or _MYRA_CHAT_MODEL
        vision = _lm.pick_vision_model(models, selected)
        return chat, vision
    except Exception:
        return _MYRA_CHAT_MODEL, None


def _myra_model_chain(messages, options=None, images=None, preferred=""):
    """(cadeia, by_name, msgs, routed) -- escolha de modelo partilhada
    pelo chat sincrono e pelo streaming (mesma rota/fallback)."""
    from tasks import local_models as _lm
    from tasks import model_index as _mi
    from tasks import user_data as _ud
    settings = _ud.load_settings() or {}
    models = _lm.detect(start_service=False)["models"]
    try:
        from tasks import benchmarks as _bench
        _mi.enrich(models, _bench.latest_by_model())
    except Exception:
        _mi.enrich(models, {})
    selected = preferred or settings.get("chat_model") or ""
    last_user = next((str(m.get("content") or "") for m in reversed(messages or [])
                      if isinstance(m, dict) and m.get("role") == "user"), "")
    routed = _mi.route(models, last_user, has_image=bool(images),
                       mode=settings.get("model_mode") or "equilibrio",
                       selected=selected,
                       auto=settings.get("model_routing_auto", True))
    chain = routed["cadeia"] or ([selected] if selected else [])
    by_name = {m["name"]: m for m in models}
    msgs = [dict(m) for m in (messages or [])]
    if images and msgs:
        msgs[-1] = {**msgs[-1], "images": list(images)}

    # Provider remoto é estritamente opt-in (Configurações → Modelos ou
    # ambiente). Ele entra antes da cadeia local para que Ollama/LM Studio
    # sejam fallback automático. Pedidos com imagem permanecem locais;
    # nenhuma imagem é enviada à nuvem. Um modelo local pedido
    # explicitamente (preferred) ou o modo só-local nunca são
    # sobrepostos pelo remoto.
    from tasks import model_provider as _provider
    provider_settings = _provider.runtime_config()
    remote_provider = str(provider_settings["provider"]).strip().lower()
    remote_enabled = remote_provider in ("openai", "openai-compatible", "deepseek") \
        and not images and not preferred \
        and not settings.get("local_only")
    remote_model = str(provider_settings["model"]).strip()
    if remote_enabled and remote_model:
        by_name[remote_model] = {"name": remote_model, "fonte": "remote-openai-compatible"}
        chain = [remote_model] + [name for name in chain if name != remote_model]
    return chain, by_name, msgs, routed


def _myra_engine_for(by_name, model):
    fonte = (by_name.get(model) or {}).get("fonte") or "ollama"
    return {"ollama": "ollama", "lmstudio": "lmstudio",
            "gguf": "llamacpp",
            "remote-openai-compatible": "remote-openai-compatible"}.get(fonte, "ollama")


# Timeout de INATIVIDADE do modelo (sem nenhum token), nao total.
# Frontend espera mais do que isto sem chunk para dar tempo ao
# fallback entre modelos; geracao longa com tokens a fluir conclui.
_MYRA_MODEL_IDLE_TIMEOUT = 180


def _myra_chat_with_fallback(messages, task="conversa", lang="pt",
                             options=None, images=None, preferred=""):
    """Conversa real com roteamento por tarefa + fallback com aviso.

    Escolhe o modelo pelo índice (código/visão/conversa), modo
    qualidade/equilíbrio/velocidade e RAM; se não responder, tenta o
    próximo compatível, regista no histórico e avisa o utilizador.
    Só gera texto — nenhuma ação é repetida noutro modelo.
    """
    from tasks import engines as _engines
    from tasks import model_index as _mi
    chain, by_name, msgs, routed = _myra_model_chain(
        messages, options, images, preferred)

    def call(model):
        return _engines.chat(_myra_engine_for(by_name, model), model, msgs,
                             timeout=_MYRA_MODEL_IDLE_TIMEOUT,
                             config=options or {})["text"]

    return _mi.call_with_fallback(
        call, chain, lang, task=routed["tarefa"], mode=routed["modo"],
        # Com imagem, não troca de modelo por recusa.
        allow_refusal_fallback=not images)


def _myra_chat_stream_with_fallback(messages, lang="pt", options=None,
                                    images=None, preferred=""):
    """Streaming com fallback por erro/vazio e por recusa indevida.

    Com imagem, não troca de modelo por recusa.
    """
    from tasks import engines as _engines
    from tasks import model_index as _mi
    chain, by_name, msgs, routed = _myra_model_chain(
        messages, options, images, preferred)

    def call_stream(model):
        return _engines.chat_stream(
            _myra_engine_for(by_name, model), model, msgs,
            timeout=_MYRA_MODEL_IDLE_TIMEOUT, config=options or {})

    yield from _mi.stream_with_fallback(
        call_stream, chain, lang, task=routed["tarefa"],
        mode=routed["modo"],
        allow_refusal_fallback=not images)

def _myra_message_text(content):
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) for part in content
                         if isinstance(part, dict) and isinstance(part.get("text"), str)).strip()
    return ""


def _myra_apply_identity_headers(data, headers):
    """Incorpora IDs de conversa/usuário quando um cliente os envia em headers."""
    if not isinstance(data, dict):
        data = {}
    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    else:
        metadata = dict(metadata)

    chat_id = (
        metadata.get("chat_id") or metadata.get("conversation_id")
        or data.get("chat_id") or data.get("conversation_id")
    )
    user_id = metadata.get("user_id") or metadata.get("user") or data.get("user")
    if not chat_id:
        chat_id = (
            headers.get("x-myra-chat-id")
            or headers.get("x-chat-id")
            or headers.get("x-conversation-id")
        )
        if chat_id:
            metadata["chat_id"] = str(chat_id)[:256]
    if not user_id:
        user_id = headers.get("x-myra-user-id") or headers.get("x-user-id")
        if user_id:
            metadata["user_id"] = str(user_id)[:256]
    if metadata:
        data["metadata"] = metadata
    return data


def _myra_chat_key(data, messages=None):
    """Retorna uma chave de memória estável mesmo quando o provedor omite chat_id."""
    metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    chat_id = (
        metadata.get("chat_id")
        or metadata.get("conversation_id")
        or data.get("chat_id")
        or data.get("conversation_id")
    )
    user_id = metadata.get("user_id") or metadata.get("user") or data.get("user") or "local-user"
    if isinstance(user_id, dict):
        user_id = user_id.get("id") or user_id.get("email") or "local-user"
    metadata_surface = metadata.get("surface") or metadata.get("origem") or data.get("origem")
    shared = bool(metadata.get("shared_continuity") or data.get("shared_continuity"))
    key = _conv_ctx.conversation_key(user_id, chat_id, metadata_surface or "chat", shared)
    if key:
        return key

    # Um cliente OpenAI-compatible pode omitir o ID da conversa.
    # Nesse caso, ancoramos a chave na primeira mensagem do usuário, que permanece
    # no histórico enviado em turnos posteriores. Não usamos a última mensagem,
    # pois ela muda a cada turno. Conversas com a mesma abertura podem colidir;
    # quando o provedor fornece um ID explícito, ele sempre tem prioridade.
    first_user = next(
        (
            _myra_message_text(item.get("content"))
            for item in (messages or [])
            if isinstance(item, dict) and item.get("role") == "user"
            and _myra_message_text(item.get("content"))
        ),
        "",
    )
    if not first_user:
        return None
    fingerprint = hashlib.sha256(first_user.casefold().encode("utf-8")).hexdigest()[:20]
    return f"{user_id}:derived-{fingerprint}"


def _myra_memory_read():
    try:
        payload = json.loads(_MYRA_CHAT_MEMORY_PATH.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _myra_memory_turn(key, role, content):
    # role pode ser lista de (role, content): grava o turno inteiro
    # numa so leitura+escrita do ficheiro (antes: 2x por resposta).
    pares = role if isinstance(role, list) else [(role, content)]
    pares = [(r, c) for r, c in pares
             if r in {"user", "assistant"} and str(c or "").strip()]
    if not key or not pares:
        return
    with _MYRA_CHAT_MEMORY_LOCK:
        memory = _myra_memory_read()
        entry = memory.get(key, [])
        if isinstance(entry, dict):
            summary, turns = entry.get("summary", ""), entry.get("turns", [])
        else:
            summary, turns = "", entry
        if not isinstance(turns, list):
            turns = []
        for r, c in pares:
            turns.append({"role": r, "content": str(c)[:3900], "ts": int(time.time())})
        summary, turns = _conv_ctx.compact(turns, summary)
        memory[key] = {"summary": summary, "turns": turns}
        try:
            _MYRA_CHAT_MEMORY_PATH.parent.mkdir(parents=True, exist_ok=True)
            temp = _MYRA_CHAT_MEMORY_PATH.with_suffix(".tmp")
            temp.write_text(json.dumps(memory, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(_MYRA_CHAT_MEMORY_PATH)
        except OSError as exc:
            print(f"[CHAT-MEMORY] nao foi possivel salvar historico: {type(exc).__name__}")


_myra_explicit_action = _intent_router.is_explicit_action

def _myra_control_intent(text):
    value = str(text or "").strip().lower()
    if _re.search(r"\b(status|estado)\b.*\b(tarefa|myra)\b|\b(como está|como esta|how is)\b.*\b(tarefa|task)\b", value):
        return "status"
    if _re.match(r"^(por favor,?\s*)?(cancele|cancelar|cancela|cancel|stop)\b.*\b(tarefa|task|execução|execucao|running)\b", value):
        return "cancel"
    if _re.match(r"^(por favor,?\s*)?(pause|pausar|pausa|suspenda|suspender)\b.*\b(tarefa|task|execução|execucao)\b", value):
        return "pause"
    if _re.match(r"^(por favor,?\s*)?(retome|retomar|continue a tarefa|retomar tarefa)\b", value) or (
        _re.match(r"^resume\b", value) and "http" not in value
        and not _re.search(r"\b(video|youtube|texto|artigo)\b", value)):
        match = _re.search(r"\b([A-Za-z0-9_.:-]{6,160})\b$", str(text).strip())
        return "resume:" + match.group(1) if match else "resume"
    return None


def _myra_http_json(path, payload=None, timeout=30):
    url = "http://127.0.0.1:8000" + path
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", **auth_headers()},
                                 method="GET" if payload is None else "POST")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
    return result if isinstance(result, dict) else {"result": result}


def _myra_ollama_call(request):
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


async def _myra_route_message_inner(data, messages, user_msg, model, origem="chat", emit=None, task_id=None):
    key = _myra_chat_key(data, messages)
    incoming = []
    for item in messages[-24:]:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant", "system"}:
            continue
        content = _myra_message_text(item.get("content"))
        if content:
            incoming.append({"role": item["role"], "content": content[:3900]})
    conversation = [m for m in incoming if m["role"] in {"user", "assistant"}]
    _entry = _myra_memory_read().get(key, []) if key else []
    persisted_summary = _entry.get("summary", "") if isinstance(_entry, dict) else ""
    persisted = _entry.get("turns", []) if isinstance(_entry, dict) else _entry
    if len(conversation) > 1:
        persisted_summary, history = _conv_ctx.compact(conversation, persisted_summary)
    else:
        history = [{"role": m.get("role"), "content": m.get("content", "")}
                   for m in persisted if isinstance(m, dict) and m.get("role") in {"user", "assistant"}]
        if conversation and (not history or history[-1] != conversation[-1]):
            history.append(conversation[-1])
        persisted_summary, history = _conv_ctx.compact(history, persisted_summary)

    answer = ""
    control = _myra_control_intent(user_msg)
    time_query = _re.search(
        r"\b(que horas (?:são|sao)|qual (?:é o )?horário|horário atual|hora atual|me diga as horas|what time is it|what's the time|current time|tell me the time)\b",
        user_msg.strip().lower(),
    )

    if control:
        try:
            if control == "status":
                result = await asyncio.to_thread(_myra_http_json, "/task_status")
                answer = "\n".join([
                    f"Estado: {result.get('fase') or result.get('state', 'desconhecido')}"
                    + (f" (origem: {result.get('origem')})" if result.get("origem") else ""),
                    f"Objetivo: {result.get('objetivo') or '—'}",
                    f"Passo: {result.get('passo_atual') or '—'}",
                    *([f"Erro: {result['erro']}"] if result.get("erro") else []),
                    *([f"Resultado: {result['resultado']}"] if result.get("resultado") else []),
                ])
            elif control == "cancel":
                result = await asyncio.to_thread(_myra_http_json, "/task_cancel", {})
                answer = str(result.get("result") or result.get("message") or "Cancelamento solicitado.")
            elif control == "pause":
                result = await asyncio.to_thread(_myra_http_json, "/task_pause", {})
                answer = str(result.get("result") or result.get("message") or "Pausa solicitada.")
            else:
                task_id = control.partition(":")[2]
                if not task_id or task_id.lower() in {"tarefa", "task", "retome", "retomar", "resume"}:
                    answer = "Para retomar uma tarefa pausada, informe também o ID da tarefa."
                elif not _re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", task_id):
                    answer = "O ID da tarefa contém caracteres inválidos."
                else:
                    result = await asyncio.to_thread(_myra_http_json, "/task_resume", {"task_id": task_id, "max_passos": 30})
                    answer = str(result.get("result") or result.get("message") or f"Retomada solicitada para {task_id}.")
        except Exception as exc:
            answer = f"Não consegui controlar a tarefa no backend local ({type(exc).__name__})."
    elif time_query:
        try:
            result = await asyncio.to_thread(_myra_http_json, "/get_current_time", {})
            answer = str(result.get("result") or result.get("hora") or "A ferramenta de horário não retornou um resultado.")
        except Exception as exc:
            answer = f"Não consegui consultar o horário atual ({type(exc).__name__})."
    elif _saudacao(user_msg):
        answer = _saudacao(user_msg)
    elif _identity.user_profile_answer(user_msg):
        answer = _identity.user_profile_answer(user_msg)
    elif _identity.identity_answer(user_msg):
        # Identidade canônica determinística (pt-BR/en), sem depender do modelo.
        answer = _identity.identity_answer(user_msg)
    elif _intent_router.is_capability_query(user_msg):
        # Nunca negar função existente: responde com o catálogo real.
        _lang = _identity.detect_language(user_msg)
        answer = (_intent_router.CAPABILITIES_EN if _lang == "en"
                  else _intent_router.CAPABILITIES)
    elif _myra_message_images(messages):
        images = _myra_message_images(messages)
        chat_model, vision_model = await asyncio.to_thread(_myra_resolve_models)
        if vision_model:
            _lang_v = _identity.detect_language(user_msg)
            _msgs_v = [{"role": "system", "content": _identity.system_prompt(_lang_v, "chat")},
                       {"role": "user", "content": user_msg or "Descreva esta imagem em detalhe, incluindo todo o texto visível."}]
            answer, _used_v, _notices_v = await asyncio.to_thread(
                _myra_chat_with_fallback, _msgs_v, "visao", _lang_v,
                {"temperature": 0.2, "num_predict": 700}, images, vision_model)
            if answer and _notices_v:
                answer = _notices_v[0] + "\n\n" + answer
            if not answer:
                answer = ("Não consegui ler a imagem: nenhum modelo de visão "
                          "respondeu. Verifique se o Ollama está aberto e tente de novo.")
        else:
            answer = ("Recebi sua imagem, mas nenhum modelo de visão está "
                      "instalado neste computador, então não consigo enxergá-la "
                      "ainda. Instale um grátis no Ollama (ex.: llava ou "
                      "qwen2.5vl) e envie de novo — eu passo a ler imagens "
                      "automaticamente.")
    elif (_intent_router.direct_intent(user_msg) or (None,))[0] == "screen_context":
        # Pergunta sobre a tela: com permissão permanente olha direto;
        # sem ela, cria a carta de aprovação no chat/widget (permitir
        # uma vez, sempre ou recusar) em vez de só mandar ativar fora.
        from tasks import permissions as _permissions
        if _permissions.allowed_always("tela"):
            try:
                result = await asyncio.to_thread(
                    screen_context, {"pergunta": user_msg, "confirm": True})
                answer = str(result.get("result") or
                             "Não consegui enxergar a tela agora.")
            except Exception as exc:
                answer = f"Não consegui olhar a tela ({type(exc).__name__})."
        else:
            _permissions.request(
                "tela",
                {"type": "screen_context", "pergunta": user_msg},
                origem=origem)
            answer = ("Posso, com a sua permissão. A carta de aprovação "
                      "está aqui no chat e no widget: permita uma vez, "
                      "permita sempre ou recuse.")
    elif (_lem := _deterministic_prompt(user_msg)):
        # Tudo da Agenda pelo prompt (lembretes, calendário, reuniões com
        # link, trabalhos, consulta, remarcar/concluir): direto na Agenda,
        # sem planner nem depender do modelo.
        answer = _lem[1]
    elif _myra_explicit_action(user_msg):
        try:
            # Fila sequencial global já serializou este turno: nada
            # de "já existe uma tarefa" nem steering que falhava
            # (campo orientacao x mensagem) — executa na sua vez.
            # Mantém o pedido atual como objetivo; contexto só é anexado para referências curtas.
            contextual = _re.search(r"\b(isso|esse|essa|ele|ela|dessa|desse|agora|continue|do that|that|it)\b", user_msg.lower())
            objective = user_msg[:1200]
            if contextual:
                previous = [m for m in history[:-1] if m.get("content")]
                if previous:
                    compact = "\n".join(f"{m['role']}: {m['content'][:500]}" for m in previous[-4:])
                    objective = f"CONTEXTO RECENTE DA CONVERSA:\n{compact}\n\nPEDIDO ATUAL:\n{objective}"
            # Usa a rota central já existente para manter um único ciclo de task,
            # estado, cancelamento, histórico e eventos do widget.
            result = await asyncio.to_thread(
                _myra_http_json, "/task_simple", {"objetivo": objective, "max_passos": 15, "origem": origem, "task_id": task_id, "queue_token": _turn_queue.current_turn_token()}, 1800
            )
            status = result.get("status", "desconhecido")
            if status == "ok":
                answer = str(result.get("resultado_final") or "Tarefa concluída sem texto de resultado.")
            elif status == "pausado":
                answer = f"Tarefa pausada. ID: {result.get('task_id') or 'não informado'}"
            elif status == "cancelado":
                answer = "Tarefa cancelada."
            else:
                answer = f"Tarefa {status}: {result.get('erro') or result.get('result') or 'sem detalhes'}"
        except Exception as exc:
            answer = f"Falha ao executar a ação ({type(exc).__name__}: {str(exc)[:300]})."
            _hub.atualizar(fase=_execution.FALHOU, tipo="falhou", erro=answer)
    else:
        _lang = _identity.detect_language(user_msg)
        system = _identity.system_prompt(_lang, "chat")
        try:
            _memories = _structured_memory.context_for(user_msg, limit=5)
        except Exception:
            _memories = []
        prompt_messages = ([{"role": "system", "content": system}]
                           + _conv_ctx.context_messages(persisted_summary, _memories, _lang)
                           + _conv_ctx.prompt_history(history))
        # Latencia: num_ctx/num_predict adaptativos. Conversa normal
        # nao precisa de janela de 8192 (KV cache maior = prefill e
        # arranque mais lentos) nem de teto de 4096 tokens; so
        # codigo/pedidos longos sobem. Landing page continua a caber.
        _pedido_longo = len(user_msg) > 600 or bool(_re.search(
            r"\b(landing|pagina|site|website|codigo|code|programa|script|"
            r"aplicativo|app|funcao|function|html|css|python|javascript|"
            r"explique|explica|detalhe|detalhado|lista|tipos|compare|"
            r"explain|detail|list|types|compare)\b",
            user_msg.lower()))
        # 700 cortava explicação normal no meio da palavra (foto).
        # Teto maior não atrasa resposta curta (para no fim natural);
        # se ainda truncar, engines continua automaticamente.
        _opts = ({"temperature": 0.2, "num_ctx": 8192, "num_predict": 4096}
                 if _pedido_longo else
                 {"temperature": 0.2, "num_ctx": 4096, "num_predict": 1536})
        if emit is not None:
            parts = []
            async for chunk in _myra_stream_chunks(
                    prompt_messages, _lang, _opts):
                parts.append(chunk)
                await emit(chunk)
            answer = "".join(parts).strip()
        else:
            answer, _used, _notices = await asyncio.to_thread(
                _myra_chat_with_fallback, prompt_messages, "conversa", _lang,
                _opts)
            if answer and _notices:
                answer = _notices[0] + "\n\n" + answer
        if not answer:
            answer = ("Nenhum modelo local respondeu. Verifique se o Ollama "
                      "está aberto com um modelo baixado e tente de novo.")

    if key:
        # Persiste somente o turno atual, sem duplicar o histórico que o cliente enviou.
        _myra_memory_turn(key, [("user", user_msg), ("assistant", answer)], None)
    return answer


async def _myra_stream_chunks(messages, lang, options, preferred=""):
    """Ponte thread->asyncio para o gerador sincrono de streaming."""
    import queue as _queue
    q = _queue.Queue()

    def produce():
        try:
            for chunk in _myra_chat_stream_with_fallback(
                    messages, lang, options, preferred=preferred):
                q.put(("chunk", chunk))
            q.put(("done", None))
        except Exception as exc:  # propaga para a UI limpar estados
            q.put(("error", exc))

    threading.Thread(target=produce, daemon=True,
                     name="myra-chat-stream").start()
    while True:
        kind, value = await asyncio.to_thread(q.get)
        if kind == "done":
            return
        if kind == "error":
            raise value
        yield value


async def _myra_route_message(data, messages, user_msg, model, origem="chat", emit=None):
    """Toda mensagem real entra no hub: widget reage pensando ->
    concluída/falhou pela mesma fonte única (SSE), venha da plataforma,
    interface própria, voz ou widget. Sem animação inventada."""
    # Conversa direta (ex.: "Oi") não é tarefa: sem plano/passos,
    # widget não abre janela de execução — só responde compacto.
    from tasks import latency as _latency
    _timer = _latency.TurnTimer("turno_" + str(origem or "chat"))
    task = _hub.registrar(str(user_msg or "Mensagem")[:500], origem=origem,
                          conversa=not _myra_explicit_action(user_msg))
    task_id = task["task_id"]
    # Recebida = na fila sequencial; planejando só quando chegar a vez.
    emitted = []
    _eh_controle = bool(_myra_control_intent(user_msg))

    _parcial_hub = _parcial_para_hub(task_id)

    async def _emit(chunk):
        if not emitted:
            _timer.mark("primeiro_token_ms")
        emitted.append(chunk)
        _parcial_hub("".join(emitted))
        if emit is not None:
            await emit(chunk)

    async def _executar_turno():
        if not _eh_controle:
            # Controle fica "recebida": o destaque continua sendo a
            # tarefa executando, que e o alvo de cancelar/pausar/status.
            _hub.atualizar(task_id, fase=_execution.PLANEJANDO,
                           tipo="planejando")
        return await _myra_route_message_inner(
            data, messages, user_msg, model, origem=origem,
            emit=_emit, task_id=task_id)

    try:
        if _eh_controle:
            # Cancelar/pausar/status agem sobre o turno atual: nunca
            # esperam atrás dele na fila.
            answer = await _executar_turno()
        else:
            async with _turn_queue.async_sequential_turn(
                    "chat:" + str(origem or "chat")):
                answer = await _executar_turno()
        if emit is not None and not emitted and answer:
            # Ramos deterministicos (identidade, hora, tarefa): a
            # resposta inteira vai como um chunk final.
            await emit(answer)
    except Exception as exc:
        _hub.atualizar(task_id, fase=_execution.FALHOU, tipo="falhou",
                       erro=str(exc)[:500])
        raise
    _timer.report(chars_resposta=len(str(answer or "")))
    atual = _hub.obter(task_id) or {}
    if atual.get("fase") in _execution.FASES_ATIVAS:
        texto = str(answer or "")
        falhou = texto.startswith(("Não consegui", "Falha ao", "Não encontrei",
                                   "Nenhum modelo",
                                   "GPS:", "Tarefa falhou", "Tarefa erro"))
        _hub.atualizar(
            task_id,
            fase=_execution.FALHOU if falhou else _execution.CONCLUIDA,
            tipo="falhou" if falhou else "concluida",
            resultado=None if falhou else texto,
            resposta_parcial="",
            erro=texto[:500] if falhou else None)
    return answer



@app.get("/v1/models")
async def openai_list_models():
    """Lista modelos (formato OpenAI)."""
    return {
        "object": "list",
        "data": [{"id": "myra-agent", "object": "model", "created": int(time.time()), "owned_by": "myra"}]
    }


# ============================================================
# EVOLUÇÃO — timeline, memória estruturada e Remira (voz)
# ============================================================
from tasks.task_timeline import timeline as _task_timeline
from tasks import structured_memory as _structured_memory


@app.get("/task_timeline/{task_id}")
def task_timeline(task_id: str):
    result = _task_timeline(task_id)
    if result is None:
        return JSONResponse({"status": "erro", "result": "tarefa não encontrada"}, status_code=404)
    return {"status": "ok", "timeline": result}


@app.post("/memory/search")
def memory_search(payload: dict):
    try:
        limit = max(1, min(int(payload.get("limit") or 20), 100))
    except (TypeError, ValueError):
        return JSONResponse({"status": "erro", "result": "limit deve ser um número inteiro"}, status_code=422)
    return {"status": "ok", "memories": _structured_memory.search(
        str(payload.get("query") or ""), payload.get("kind"), limit)}


@app.post("/memory/remember")
def memory_remember(payload: dict):
    try:
        item = _structured_memory.remember(
            payload.get("kind") or "nota", payload.get("title") or "",
            payload.get("content") or "", payload.get("source") or "manual")
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)
    return {"status": "ok", "memory": item}



# ============================================================
# NOVAS FUNÇÕES — rotinas, aprovações/undo, conhecimento,
# notificações, backup, plugins, reunião, clipboard, modelos
# ============================================================
from tasks import new_features as _features


def _feature_error(exc):
    return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)


@app.get("/routines")
def routines_list():
    return {"status": "ok", "routines": _features.list_routines(),
            "due": _features.due_routines()}


@app.post("/routines")
def routines_create(payload: dict):
    try:
        return {"status": "ok", "routine": _features.create_routine(
            payload.get("title"), payload.get("objective"), payload.get("schedule"))}
    except ValueError as exc:
        return _feature_error(exc)


@app.post("/routines/{routine_id}/complete")
def routines_complete(routine_id: int):
    routine = _features.complete_routine(routine_id)
    if not routine:
        return JSONResponse({"status": "erro", "result": "rotina não encontrada"}, status_code=404)
    _features.notify("Rotina concluída", routine["title"])
    return {"status": "ok", "routine": routine}


@app.post("/routines/{routine_id}/enabled")
def routines_enabled(routine_id: int, payload: dict):
    return {"status": "ok", "routine": _features.set_routine_enabled(
        routine_id, bool(payload.get("enabled")))}


@app.post("/routines/{routine_id}/delete")
def routines_delete(routine_id: int):
    _features.delete_routine(routine_id)
    return {"status": "ok"}


@app.get("/approvals")
def approvals_list():
    return {"status": "ok", "approvals": _features.list_approvals()}


@app.post("/approvals")
def approvals_create(payload: dict):
    approval = _features.request_approval(
        payload.get("title") or "Aprovação", payload.get("payload") or {})
    task_id = payload.get("task_id") or (payload.get("payload") or {}).get("task_id")
    if task_id and _hub.obter(task_id):
        _hub.perguntar(task_id, payload.get("title") or "Aprovação",
                       approval_id=approval["id"])
    return {"status": "ok", "approval": approval,
            "snapshot": _hub.snapshot()}


@app.post("/approvals/{approval_id}/decide")
def approvals_decide(approval_id: int, payload: dict):
    approval = _features.decide_approval(
        approval_id, bool(payload.get("approved")))
    for task in _hub.snapshot().get("tarefas") or []:
        if task.get("approval_id") == approval_id and \
                task["fase"] == _execution.AGUARDANDO_APROVACAO:
            _hub.atualizar(
                task["task_id"],
                fase=_execution.EXECUTANDO if payload.get("approved")
                else _execution.CANCELADA,
                tipo="aprovada" if payload.get("approved") else "recusada",
                pergunta=None, approval_id=None)
    return {"status": "ok", "approval": approval,
            "snapshot": _hub.snapshot()}


@app.get("/undo")
def undo_list():
    return {"status": "ok", "undo": _features.list_undo()}


@app.post("/undo")
def undo_execute():
    return _features.undo_last(WORKSPACE_DIR)


@app.post("/knowledge/search")
def knowledge_search(payload: dict):
    return {"status": "ok", "results": _features.knowledge_search(
        payload.get("query") or "", WORKSPACE_DIR, payload.get("limit") or 10)}


# ---------------------------------------------------------- leitura de arquivos
def _files_llm(prompt: str) -> str:
    """Síntese opcional com o modelo local; vazio se Ollama indisponível."""
    base = os.environ.get("MYRA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    payload = {"model": _MYRA_CHAT_MODEL, "prompt": prompt, "stream": False,
               "options": {"temperature": 0.2, "num_ctx": 8192}}
    req = urllib.request.Request(
        base + "/api/generate", data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return (json.loads(resp.read().decode("utf-8")).get("response") or "").strip()


def _files_read_payload(caminho: str, payload: dict):
    try:
        completo = caminho_no_workspace(caminho)
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": f"Acesso negado: {exc}"},
                            status_code=403)
    try:
        leitura = _file_reader.read_file(
            completo, offset=int(payload.get("offset") or 0),
            limit_chars=int(payload.get("limit_chars") or 20000))
    except _file_reader.FileReadError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=422)
    except (TypeError, ValueError):
        return JSONResponse({"status": "erro", "result": "offset/limit_chars devem ser números"},
                            status_code=422)
    leitura["caminho"] = caminho
    return leitura


@app.get("/files/formats")
def files_formats():
    return {"status": "ok", **_file_reader.supported_formats()}


@app.post("/files/read")
def files_read(payload: dict):
    return _files_read_payload(str(payload.get("caminho") or ""), payload)


@app.post("/files/upload")
def files_upload(payload: dict):
    """Anexar/arrastar-soltar: salva no workspace (uploads/) e lê na hora.

    O conteúdo vem em base64 no JSON (sem dependência de multipart).
    Nome é sanitizado, tamanho limitado e nada sai do workspace.
    """
    import base64 as _b64
    nome = Path(str(payload.get("filename") or "")).name.strip()
    if not nome:
        return JSONResponse({"status": "erro", "result": "filename é obrigatório"},
                            status_code=422)
    try:
        raw = _b64.b64decode(str(payload.get("content_base64") or ""), validate=True)
    except Exception:
        return JSONResponse({"status": "erro", "result": "content_base64 inválido"},
                            status_code=422)
    if len(raw) > _file_reader.MAX_BYTES:
        return JSONResponse(
            {"status": "erro",
             "result": f"Arquivo grande demais: {len(raw)} bytes "
                       f"(limite {_file_reader.MAX_BYTES})."}, status_code=413)
    destino_dir = Path(WORKSPACE_DIR) / "uploads"
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / nome
    contador = 1
    while destino.exists():
        destino = destino_dir / f"{Path(nome).stem}-{contador}{Path(nome).suffix}"
        contador += 1
    destino.write_bytes(raw)
    leitura = _files_read_payload(f"uploads/{destino.name}", payload)
    if isinstance(leitura, dict):
        pergunta = str(payload.get("question") or "").strip()
        if pergunta:
            leitura["resposta"] = _file_reader.ask(
                leitura.get("segmentos") or [], pergunta,
                llm=_files_llm if payload.get("use_llm") else None,
                lang=str(payload.get("lang") or "pt-BR"))
    return leitura


@app.post("/files/ask")
def files_ask(payload: dict):
    pergunta = str(payload.get("question") or "").strip()
    if not pergunta:
        return JSONResponse({"status": "erro", "result": "question é obrigatória"},
                            status_code=422)
    leitura = _files_read_payload(str(payload.get("caminho") or ""),
                                  {"limit_chars": 200000})
    if not isinstance(leitura, dict):
        return leitura
    resposta = _file_reader.ask(
        leitura.get("segmentos") or [], pergunta,
        llm=_files_llm if payload.get("use_llm", True) else None,
        lang=str(payload.get("lang") or "pt-BR"))
    return {"status": "ok", "arquivo": leitura["arquivo"],
            "caminho": leitura["caminho"], **resposta}


@app.get("/notifications")
def notifications_list():
    return {"status": "ok", "notifications": _features.list_notifications()}


@app.post("/notifications/read")
def notifications_read():
    _features.mark_notifications_read()
    return {"status": "ok"}


@app.post("/daily_summary")
def daily_summary(payload: dict = None):
    pending = 0
    try:
        pending = len(listar_tasks_pendentes(50))
    except Exception:
        pass
    _daily_briefing.claim_today(manual=True)  # pedido manual: nao repetir automatico
    briefing = _daily_briefing.build(pending_tasks=pending)
    return {"status": "ok", "result": briefing["texto"], "briefing": briefing}


@app.get("/daily-briefing/settings")
def daily_briefing_settings():
    return {"status": "ok", "settings": _daily_briefing.load_settings()}


@app.post("/daily-briefing/settings")
def daily_briefing_settings_save(payload: dict = None):
    try:
        settings = _daily_briefing.save_settings(payload or {})
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}
    return {"status": "ok", "settings": settings}


@app.post("/daily-briefing")
def daily_briefing_now(payload: dict = None):
    # 1x/dia automatico (fonte unica no backend); manual sempre que
    # o utilizador acionar, e marca o dia p/ nao insistir depois.
    manual = bool((payload or {}).get("manual"))
    if not _daily_briefing.claim_today(manual=manual):
        return {"status": "ok", "ja_mostrado_hoje": True, "briefing": None}
    pending = 0
    try:
        pending = len(listar_tasks_pendentes(50))
    except Exception:
        pass
    return {"status": "ok", "ja_mostrado_hoje": False,
            "briefing": _daily_briefing.build(pending_tasks=pending)}



@app.get("/agenda/month")
def agenda_month(ano: int = 0, mes: int = 0):
    import datetime as _dt
    hoje = _dt.date.today()
    try:
        return {"status": "ok", **_agenda.month(ano or hoje.year, mes or hoje.month)}
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}

@app.get("/agenda/history")
def agenda_history():
    return {"status": "ok", **_agenda.history()}

@app.post("/gps/suggest")
def gps_suggest(payload: dict = None):
    """GPS: auto-complete de endereços/lugares (Photon/OpenStreetMap).

    Mínimo de 3 caracteres e limite de resultados no backend; o frontend
    faz debounce. Erro do serviço é honesto, não vira "sem resultados"."""
    payload = payload or {}
    perto = None
    try:
        if payload.get("lat") is not None and payload.get("lon") is not None:
            perto = {"lat": float(payload["lat"]), "lon": float(payload["lon"])}
    except (TypeError, ValueError):
        perto = None
    try:
        sugestoes = _gps.suggest_places(str(payload.get("q") or ""),
                                        perto=perto,
                                        limite=payload.get("limite") or 6)
        return {"status": "ok", "sugestoes": sugestoes}
    except ValueError as exc:
        return {"status": "erro", "result": str(exc), "sugestoes": []}



@app.get("/gps/state")
def gps_state():
    """Estado completo do mapa GPS (a Myra e a UI partilham o mesmo)."""
    return {"status": "ok", "estado": _gps.map_state()}


@app.get("/gps/events")
def gps_events(desde: int = 0):
    """Eventos de comandos do agente para a aba GPS aplicar ao vivo."""
    return {"status": "ok", **_gps.map_events(desde)}


@app.post("/gps/state")
def gps_state_sync(payload: dict = None):
    """UI sincroniza centro/campos/localização (com consentimento)."""
    return {"status": "ok", "estado": _gps.sync_map_state(payload or {})}


@app.post("/gps/command")
def gps_command(payload: dict = None):
    """Ferramenta completa do agente sobre o mapa: abrir, mostrar lugar,
    pesquisar/sugestões, rota/alternativas, zoom/centrar, favoritos,
    recentes, POIs perto, clima/obras, passos, modo, trocar, limpar,
    estado. A aba GPS aplica o evento ao vivo."""
    payload = dict(payload or {})
    acao = str(payload.pop("acao", "") or payload.pop("action", ""))
    if not acao:
        return {"status": "erro", "result": "indique a ação do mapa (ex.: mostrar, rota, zoom_in, favoritos, perto, limpar, estado)"}
    try:
        estado, texto = _gps.executar_comando_mapa(acao, **payload)
        return {"status": "ok", "estado": estado, "result": texto}
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}
    except Exception:
        return {"status": "erro",
                "result": "serviço de mapa indisponível agora — tente outra vez daqui a pouco"}

@app.post("/gps/route")
def gps_route(payload: dict = None):
    """GPS: rota saindo agora ou planeamento para chegar a tempo."""
    import datetime as _dt
    payload = payload or {}
    try:
        chegar = None
        if payload.get("chegar_as"):
            h, m = str(payload["chegar_as"]).split(":")[:2]
            chegar = _dt.datetime.now().replace(hour=int(h), minute=int(m), second=0, microsecond=0)
            if chegar <= _dt.datetime.now():
                chegar += _dt.timedelta(days=1)
        plano = _gps.plan(str(payload.get("origem") or ""), str(payload.get("destino") or ""),
                          str(payload.get("modo") or "carro"), chegar=chegar,
                          margem_min=max(0, min(240, int(payload.get("margem_min") or 10))),
                          settings=_daily_briefing.load_settings(),
                          origem_coords=payload.get("origem_coords"),
                          destino_coords=payload.get("destino_coords"))
        _gps._registar_plano_no_mapa(plano)
        return {"status": "ok", "plano": plano, "result": plano["texto"]}
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}


@app.post("/agenda/items")
def agenda_create(payload: dict = None):
    try:
        return {"status": "ok", "item": _agenda.create(payload or {})}
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}

@app.post("/agenda/items/{item_id}")
def agenda_update(item_id: str, payload: dict = None):
    try:
        if (payload or {}).get("apagar"):
            return {"status": "ok", "apagado": _agenda.delete(item_id)}
        return {"status": "ok", "item": _agenda.update(item_id, payload or {})}
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}


@app.post("/agenda/meetings")
def agenda_create_meeting(payload: dict = None):
    try:
        return {"status": "ok", **_agenda.create_meeting(payload or {})}
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}

@app.post("/agenda/import-email-invites")
def agenda_import_invites(payload: dict = None):
    """Lê e-mails conectados, identifica convites e põe na Agenda c/ link."""
    from tasks import routes_email as _re
    if not _re._gmail_user() or not _re._gmail_app_password():
        return {"status": "erro", "result": "Nenhum e-mail conectado. Conecte o Gmail nas Integrações."}
    emails = []
    for indice in range(max(1, min(50, int((payload or {}).get("quantidade", 20))))):
        r = _re.email_read(_re.EmailRead(indice=indice))
        if r.get("status") != "ok":
            break
        texto = r.get("result") or ""
        assunto = ""
        for linha in texto.splitlines():
            if linha.startswith("Assunto:"):
                assunto = linha.split(":", 1)[1].strip()
        emails.append({"assunto": assunto, "corpo": texto})
    return {"status": "ok", **_agenda.import_email_invites(emails)}

@app.post("/agenda/meetings/{item_id}/send-invite")
def agenda_send_invite(item_id: str, payload: dict = None):
    """Envia o convite+link aos contatos pelo e-mail conectado."""
    from tasks import routes_email as _re
    item = next((i for i in _agenda.history()["itens"] if i["id"] == item_id), None)
    if not item:
        return {"status": "erro", "result": "reunião não encontrada"}
    if not (payload or {}).get("confirmado"):
        return {"status": "erro", "result": "confirme o envio aos contatos"}
    try:
        contatos = _agenda._valid_contatos(
            (payload or {}).get("contatos") or item.get("contatos") or [])
    except ValueError as exc:
        return {"status": "erro", "result": str(exc)}
    if not contatos:
        return {"status": "erro", "result": "informe o e-mail dos contatos"}
    if not _re._gmail_user() or not _re._gmail_app_password():
        return {"status": "erro", "result": "E-mail não conectado — copie o link e mande aos contatos.",
                "link": item.get("link", "")}
    corpo = (f"Convite para reunião: {item['titulo']}\nQuando: {item['data']}"
             + (f" às {item['hora']}" if item.get("hora") else "")
             + f"\nEntrar na reunião: {item.get('link','')}\n\nCriado com a Myra.")
    r = _re.email_send(_re.EmailSend(para=", ".join(contatos),
                                     assunto=f"Reunião: {item['titulo']}", corpo=corpo))
    return {"status": r.get("status", "erro"), "result": r.get("result", ""),
            "link": item.get("link", ""), "contatos": contatos}

@app.get("/agenda/google/status")
def agenda_google_status():
    from tasks import google_calendar as _gc
    return {"status": "ok", **_gc.status()}


@app.post("/agenda/google/auth")
def agenda_google_auth(payload: dict = None):
    from tasks import google_calendar as _gc
    return _gc.auth_url()


@app.get("/agenda/google/callback")
def agenda_google_callback(code: str = "", state: str = ""):
    # Redirect do navegador (sem bearer): protegido por state+PKCE,
    # codigo de uso unico. Pagina simples, sem dados da conta.
    from fastapi.responses import HTMLResponse as _HTML
    from tasks import google_calendar as _gc
    r = _gc.callback(code, state)
    titulo = "Google Calendar conectado" if r.get("status") == "ok" else "Conexão não concluída"
    return _HTML("<!doctype html><html lang='pt-BR'><meta charset='utf-8'>"
                 f"<title>{titulo} — Myra</title>"
                 "<body style='font-family:system-ui;background:#0a0a0c;color:#f5f5f4;"
                 "display:grid;place-items:center;min-height:100vh;margin:0'>"
                 f"<main style='max-width:420px;padding:24px;text-align:center'>"
                 f"<h1>{titulo}</h1><p>{r.get('result', '')}</p></main></body></html>")


@app.post("/agenda/google/sync")
def agenda_google_sync(payload: dict = None):
    from tasks import google_calendar as _gc
    return _gc.sync(force=True)


@app.post("/agenda/google/disconnect")
def agenda_google_disconnect(payload: dict = None):
    from tasks import google_calendar as _gc
    return _gc.disconnect()


@app.post("/backup/export")
def backup_export(payload: dict = None):
    settings = {k: v for k, v in os.environ.items() if k.startswith("MYRA_")}
    return {"status": "ok", "backup": _features.export_backup(
        settings, _structured_memory.search("", limit=100))}


@app.post("/backup/import")
def backup_import(payload: dict):
    try:
        return {"status": "ok", "imported": _features.import_backup(
            payload.get("backup") or payload)}
    except ValueError as exc:
        return _feature_error(exc)


@app.get("/plugins")
def plugins_list():
    return {"status": "ok", "plugins": _features.list_plugins()}


@app.post("/plugins")
def plugins_register(payload: dict):
    try:
        return {"status": "ok", "plugin": _features.register_plugin(payload)}
    except ValueError as exc:
        return _feature_error(exc)


@app.post("/plugins/{name}/enabled")
def plugins_enabled(name: str, payload: dict):
    try:
        result = _features.set_plugin_enabled(
            name, bool(payload.get("enabled")), payload.get("granted_scopes") or [])
    except PermissionError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=403)
    if not result:
        return JSONResponse({"status": "erro", "result": "plugin não encontrado"}, status_code=404)
    return {"status": "ok", "plugin": result}


@app.post("/meeting/notes")
def meeting_notes(payload: dict):
    notes = _features.meeting_notes(payload.get("transcript") or "")
    if payload.get("save"):
        _structured_memory.remember("nota", "Reunião", notes["resumo"], "meeting")
    return {"status": "ok", **notes}


@app.post("/clipboard/transform")
def clipboard_transform(payload: dict):
    def _llm(prompt):
        result = _llm_generate(prompt)
        if result.get("status") != "ok":
            raise RuntimeError(result.get("result") or "modelo indisponível")
        return result["result"]
    try:
        return {"status": "ok", **_features.clipboard_transform(
            payload.get("text") or "", payload.get("action") or "resumir", llm=_llm)}
    except (ValueError, RuntimeError) as exc:
        return _feature_error(exc)


@app.post("/screen_context")
def screen_context(payload: dict):
    # Privacidade: confirmação explícita (uma vez) ou permissão
    # permanente concedida na carta de aprovação.
    from tasks import permissions as _permissions
    if payload.get("confirm") is not True and not _permissions.allowed_always("tela"):
        card = _permissions.request(
            "tela", {"type": "screen_context",
                     "pergunta": payload.get("pergunta") or ""},
            origem=str(payload.get("origem") or "chat"))
        return JSONResponse(
            {"status": "aguardando_aprovacao",
             "result": "Preciso da sua permissão para ver a tela.",
             "permission_card": card},
            status_code=403)
    return see(SeeImage(pergunta=payload.get("pergunta") or
                        "Descreva em português o que estou vendo, em 2 frases."))


# Cartas de permissão (chat + widget, mesma fonte): permitir uma
# vez, sempre (persistente, revogável) ou recusar.
@app.get("/permissions")
def permissions_status():
    from tasks import permissions as _permissions
    return {"status": "ok", **_permissions.status()}


@app.post("/permissions/request")
def permissions_request(payload: dict):
    from tasks import permissions as _permissions
    try:
        card = _permissions.request(
            payload.get("permission"), payload.get("action") or {},
            origem=str(payload.get("origem") or "chat"),
            descricao=str(payload.get("descricao") or ""))
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)},
                            status_code=400)
    return {"status": "ok", "permission_card": card,
            **_permissions.status()}


@app.post("/permissions/{request_id}/decide")
def permissions_decide(request_id: str, payload: dict):
    from tasks import permissions as _permissions
    try:
        decided = _permissions.decide(request_id, payload.get("decision"))
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)},
                            status_code=400)
    # Só quem decidiu primeiro executa; o outro lado só lê o estado.
    if not decided.get("already_decided") and decided.get("status") == "executando":
        action = decided.get("action") or {}
        if action.get("type") == "screen_context":
            result = see(SeeImage(
                pergunta=action.get("pergunta") or
                "Descreva em português o que estou vendo, em 2 frases."))
            ok = result.get("status") == "ok"
            _permissions.finish(request_id,
                                str(result.get("result") or ""), ok=ok)
        else:
            _permissions.finish(
                request_id,
                "Permissão concedida." if decided.get("decision") == "uma_vez"
                else "Permissão permanente ativada. Pode revogar nas configurações.")
    return {"status": "ok", "permission_card": _permissions.get_request(request_id),
            **_permissions.status()}


@app.post("/permissions/{permission}/set")
def permissions_set(permission: str, payload: dict):
    from tasks import permissions as _permissions
    try:
        return {"status": "ok",
                **_permissions.set_always(permission, bool(payload.get("always")))}
    except ValueError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)},
                            status_code=400)


@app.post("/models/status")
def models_status(payload: dict = None):
    return {"status": "ok", **_features.model_status()}


@app.post("/models/record")
def models_record(payload: dict):
    return {"status": "ok", **_features.record_model_result(
        payload.get("model") or "", payload.get("latency") or 0,
        payload.get("quality") or 0, payload.get("ok", True))}



# Biblioteca de plugins/conectores/monitores/Ollama: router extraído
# para tasks/routes_plugins.py, incluído na mesma posição para manter
# a ordem de registo (e portanto a precedência) das rotas.
from tasks import routes_plugins as _routes_plugins
_routes_plugins.configure(_hub, caminho_no_workspace)
app.include_router(_routes_plugins.router)


# Identidade/boas-vindas/termos/onboarding/dados/update: router
# extraído para tasks/routes_identity.py, incluído na mesma posição.
from tasks import routes_identity as _routes_identity
app.include_router(_routes_identity.router)
identity_info = _routes_identity.identity_info
welcome = _routes_identity.welcome
settings_save = _routes_identity.settings_save
welcome_popup = _routes_identity.welcome_popup
welcome_popup_seen = _routes_identity.welcome_popup_seen
terms_text = _routes_identity.terms_text
terms_accept = _routes_identity.terms_accept
onboarding_status = _routes_identity.onboarding_status
onboarding_complete = _routes_identity.onboarding_complete
user_data_export = _routes_identity.user_data_export
user_data_reset = _routes_identity.user_data_reset
update_status = _routes_identity.update_status
update_check = _routes_identity.update_check
update_apply = _routes_identity.update_apply


from tasks.routes_phases import router as _phases_router
app.include_router(_phases_router)
from tasks import routes_media as _routes_media
_routes_media.configure(_hub, lambda: WORKSPACE_DIR)
app.include_router(_routes_media.router)
from tasks import routes_platform as _routes_platform
_routes_platform.configure(_hub, lambda: WORKSPACE_DIR, executar_task)
app.include_router(_routes_platform.router)

# Laboratório 0.26.39: traces consentidos, otimização avaliada,
# benchmarks, skills importáveis, presets, doctor, motores e spec.
from tasks import routes_lab as _routes_lab
app.include_router(_routes_lab.router)
from tasks import routes_voice_devices as _routes_voice_devices
app.include_router(_routes_voice_devices.router)


@app.get("/remira/status")
@app.get("/hey-myra/status")
def remira_status():
    from tasks import voice_local as _voice_local
    return {
        "status": "ok",
        "remira": True, "hey_myra": True, "nome": "Hey Myra",
        "model": os.environ.get("MYRA_REMIRA_MODEL", os.environ.get("MYRA_CHAT_MODEL", "qwen2.5:3b-instruct-q5_K_M")),
        "stt": "web_speech_api_no_widget",
        "tts": "speech_synthesis_no_widget",
        "voz_local": _voice_local.status(),
        "fallback": "Se STT/TTS não estiverem disponíveis no WebView, o widget mostra o erro e mantém o chat por texto/tarefa existente.",
    }


@app.get("/hey-myra/voice-local/status")
def voice_local_status():
    from tasks import voice_local as _voice_local
    return {"status": "ok", **_voice_local.status()}


@app.post("/hey-myra/voice-local/transcribe")
def voice_local_transcribe(payload: dict):
    """STT local (Whisper) a partir de áudio base64; erro honesto sem motor."""
    import base64 as _b64
    from tasks import voice_local as _voice_local
    try:
        dados = _b64.b64decode(str(payload.get("audio_base64") or ""),
                               validate=True)
    except Exception:
        return JSONResponse({"status": "erro", "result": "audio_base64 inválido"},
                            status_code=422)
    try:
        return {"status": "ok", **_voice_local.transcrever_audio_bytes(
            dados, payload.get("extensao") or ".wav")}
    except (ValueError, RuntimeError) as exc:
        return JSONResponse({"status": "erro", "result": str(exc)},
                            status_code=422)


@app.post("/hey-myra/voice-local/synthesize")
def voice_local_synthesize(payload: dict):
    """TTS local (Piper); erro honesto se a voz não estiver instalada."""
    from tasks import voice_local as _voice_local
    try:
        return {"status": "ok",
                **_voice_local.sintetizar(payload.get("texto") or "")}
    except (ValueError, RuntimeError) as exc:
        return JSONResponse({"status": "erro", "result": str(exc)},
                            status_code=422)


async def _remira_tool_reply(text, history):
    """Pedidos de ação na voz usam o mesmo roteamento/ferramentas do chat.

    Sem isso, a Remira era só um modelo de conversa e dizia não ter
    funções que a Myra tem (e-mail, tela, clima, arquivos...).
    Retorna None para conversa comum (segue o fluxo de voz normal).
    """
    _ident = _identity.user_profile_answer(text) or _identity.identity_answer(text)
    if _ident:
        return _ident
    _det = _deterministic_prompt(text)
    if _det:
        return _det[1]
    if not (_myra_explicit_action(text) or _myra_control_intent(text)):
        return None
    messages = [
        {"role": item["role"], "content": str(item["content"])[:2000]}
        for item in (history or [])[-12:]
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and item.get("content")
    ]
    messages.append({"role": "user", "content": text[:4000]})
    reply = await _myra_route_message({"origem": "voz"}, messages, text, "myra-agent", origem="voz")
    return str(reply or "").strip()[:2000] or None


@app.post("/remira/turn")
@app.post("/hey-myra/turn")
async def remira_turn(payload: dict):
    """Um turno da chamada Remira: texto transcrito -> resposta curta falável."""
    text = str(payload.get("text") or "").strip()
    if not text:
        return JSONResponse({"status": "erro", "result": "transcrição vazia"}, status_code=422)
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    tool_reply = await _remira_tool_reply(text, history)
    if tool_reply:
        return {"status": "ok", "reply": tool_reply, "model": "myra-tools"}
    messages = [{"role": "system", "content": _identity.system_prompt(_identity.detect_language(text), "remira")}]
    messages.extend(_conv_ctx.prompt_history(
        history, budget_chars=3000, max_turns=8, per_message=800))
    _entry = _myra_memory_read().get("local-user:principal", {})
    _summary = _entry.get("summary", "") if isinstance(_entry, dict) else ""
    memories = _structured_memory.context_for(text, limit=3)
    messages.extend(_conv_ctx.context_messages(
        _summary, memories, _identity.detect_language(text)))
    messages.append({"role": "user", "content": text[:4000]})
    model = os.environ.get("MYRA_REMIRA_MODEL", os.environ.get("MYRA_CHAT_MODEL", "qwen2.5:3b-instruct-q5_K_M"))
    async with _turn_queue.async_sequential_turn("voz:conversa"):
        reply, _used_r, _notices_r = await asyncio.to_thread(
            _myra_chat_with_fallback, messages, "conversa",
            _identity.detect_language(text),
            {"temperature": 0.3, "num_ctx": 4096, "num_predict": 300},
            None, model)
    if reply and _notices_r:
        reply = _notices_r[0] + " " + reply
    if not reply:
        return JSONResponse({
            "status": "erro",
            "result": "Não consegui falar com nenhum modelo local agora. Verifique se o Ollama está rodando e se há um modelo instalado.",
        }, status_code=503)
    model = _used_r or model
    _myra_memory_turn("local-user:principal",
                      [("user", text), ("assistant", reply)], None)
    return {"status": "ok", "reply": reply, "model": model}


@app.post("/remira/stream")
@app.post("/hey-myra/stream")
async def remira_stream(payload: dict):
    """Remira em streaming: SSE com tokens do modelo para fala por frases."""
    from fastapi.responses import StreamingResponse
    text = str(payload.get("text") or "").strip()
    if not text:
        return JSONResponse({"status": "erro", "result": "transcrição vazia"}, status_code=422)
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    if _myra_explicit_action(text) or _myra_control_intent(text):
        # Ack imediato: ela confirma que ouviu ANTES de executar, em vez
        # de silêncio até a ação terminar.
        async def _gen_ack():
            yield "data: " + json.dumps({"token": "Já vou. "}, ensure_ascii=False) + "\n\n"
            reply = await _remira_tool_reply(text, history)
            if reply:
                yield "data: " + json.dumps({"token": reply}, ensure_ascii=False) + "\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(_gen_ack(), media_type="text/event-stream")
    tool_reply = await _remira_tool_reply(text, history)
    if tool_reply:
        def _gen_tool():
            yield "data: " + json.dumps({"token": tool_reply}, ensure_ascii=False) + "\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(_gen_tool(), media_type="text/event-stream")
    messages = [{"role": "system", "content": _identity.system_prompt(_identity.detect_language(text), "remira")}]
    messages.extend(_conv_ctx.prompt_history(
        history, budget_chars=3000, max_turns=8, per_message=800))
    _entry = _myra_memory_read().get("local-user:principal", {})
    _summary = _entry.get("summary", "") if isinstance(_entry, dict) else ""
    memories = _structured_memory.context_for(text, limit=3)
    messages.extend(_conv_ctx.context_messages(
        _summary, memories, _identity.detect_language(text)))
    messages.append({"role": "user", "content": text[:4000]})
    model = os.environ.get("MYRA_REMIRA_MODEL", os.environ.get("MYRA_CHAT_MODEL", "qwen2.5:3b-instruct-q5_K_M"))
    _lang_r = _identity.detect_language(text)
    _opts_r = {"temperature": 0.3, "num_ctx": 4096, "num_predict": 300}

    async def generate():
      async with _turn_queue.async_sequential_turn("voz:stream"):
          # Mesmo streaming/cadeia do chat: keep_alive, fallback entre
          # modelos e primeiro token assim que o modelo o produz; a
          # UI fala por frases (tasks.latency.sentences_from_chunks
          # e o ponto de integracao do lado do backend).
          try:
              async for chunk in _myra_stream_chunks(messages, _lang_r, _opts_r, preferred=model):
                  if chunk:
                      yield "data: " + json.dumps({"token": chunk}, ensure_ascii=False) + "\n\n"
          except Exception as exc:
              yield "data: " + json.dumps({"error": "Ollama indisponível: " + type(exc).__name__}, ensure_ascii=False) + "\n\n"
          yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

if __name__ == "__main__":
    import uvicorn

    bind_host = os.environ.get("MYRA_BIND_HOST", "127.0.0.1").strip() or "127.0.0.1"
    bind_port = int(os.environ.get("MYRA_BIND_PORT", "8000"))
    loopback_hosts = {"127.0.0.1", "localhost", "::1"}
    if bind_host not in loopback_hosts and auth_mode() != "enforce":
        raise SystemExit(
            "MYRA_BIND_HOST não-loopback exige MYRA_AUTH_MODE=enforce "
            "e MYRA_LOCAL_TOKEN configurado."
        )
    uvicorn.run(app, host=bind_host, port=bind_port, workers=1)