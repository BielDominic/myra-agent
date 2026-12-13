# -*- coding: utf-8 -*-
"""Rotas código/preview + música, extraídas de agent.py (modularização).

Paridade: mesmos caminhos/métodos/respostas; autenticação continua no
middleware global de agent.py. Dependências do widget (hub de execução
e workspace) são injetadas por ``configure`` a partir de agent.py.
"""
from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter()
_deps = {"hub": None, "workspace_dir": lambda: "."}


def configure(hub, workspace_dir):
    _deps["hub"] = hub
    _deps["workspace_dir"] = workspace_dir


@router.get("/code/panel")
def code_panel(task_id: str = None):
    """Painel código/preview ao vivo na conversa (passos reais + preview)."""
    from tasks import code_preview as _code_preview
    task = _deps["hub"].obter(task_id) if task_id else (
        _deps["hub"]._public(_deps["hub"].ativa()) if _deps["hub"].ativa() else None)
    if task is None:
        # Ocioso: painel explicitamente oculto (programando/visivel
        # False), para o frontend esconder um painel antigo em vez de
        # o manter visivel por passos/preview persistidos.
        return {"status": "ok", "result": "nenhuma tarefa ativa",
                "painel": _code_preview.painel({}, _deps["workspace_dir"]())}
    return {"status": "ok",
            "painel": _code_preview.painel(task, _deps["workspace_dir"]())}


@router.get("/code/preview")
def code_preview_html():
    """Preview interativo do projeto (iframe sandbox na conversa)."""
    from fastapi.responses import HTMLResponse as _HR
    from tasks import code_preview as _code_preview
    conteudo = _code_preview.preview_html(_deps["workspace_dir"]())
    if conteudo is None:
        return _HR("<p>Ainda não há preview do projeto.</p>",
                   status_code=404)
    return _HR(conteudo)


@router.get("/music/status")
def music_status():
    from tasks import music as _music
    return _music.status()


@router.get("/music/search")
def music_search(q: str = "", fonte: str = "auto", limit: int = 10):
    """Busca por nome/artista no YouTube (sem pedir link)."""
    from tasks import music as _music
    return _music.buscar(q, fonte, limit)


@router.get("/music/youtube/browse")
def music_youtube_browse(categoria: str = "tendencias", limit: int = 12,
                         relacionado: str = ""):
    """Navegar no YouTube sem pesquisar: tendências, categorias e
    relacionados do que está a tocar (yt-dlp, custo zero)."""
    from tasks import music as _music
    return _music.navegar_youtube(categoria, limit, relacionado)


@router.get("/music/preferences")
def music_preferences():
    from tasks import music as _music
    return _music.preferencias()


@router.post("/music/preferences")
async def music_preferences_save(request: Request):
    from tasks import music as _music
    payload = await request.json()
    fonte = (payload.get("music_fonte_predominante")
             or payload.get("fonte_predominante")
             or payload.get("fonte") or "")
    return _music.definir_preferencias(fonte)


@router.get("/music/youtube/embed")
def music_youtube_embed(url: str, autoplay: bool = False, start: int = 0):
    from tasks import music as _music
    return _music.youtube_embed(url, autoplay, start)


@router.post("/music/queue")
async def music_queue(request: Request):
    from tasks import music as _music
    payload = await request.json()
    acao = payload.get("acao", "listar")
    if acao == "adicionar":
        return _music.fila_adicionar(payload.get("item") or {})
    if acao == "proxima":
        return _music.fila_proxima()
    return _music.fila_listar()




@router.get("/music/state")
def music_state(destino: str = "", desde: int = 0):
    """Estado compartilhado plataforma<->widget + comandos p/ o dono."""
    from tasks import music as _music
    if destino:
        return _music.comandos_reproducao(destino, desde)
    estado = _music.estado_reproducao()
    return {"status": "ok", "tocando_agora": estado, "now_playing": estado}


@router.post("/music/state")
async def music_state_save(request: Request):
    from tasks import music as _music
    return _music.definir_estado_reproducao(await request.json())


@router.post("/music/command")
async def music_command(request: Request):
    from tasks import music as _music
    return _music.enviar_comando_reproducao(await request.json())


@router.get("/system/volume")
def system_volume_get():
    """Volume real do sistema (Windows/Mac), p/ sincronizar sliders."""
    from tasks import system_volume
    return {"status": "ok", **system_volume.get_volume()}


@router.post("/system/volume")
async def system_volume_set(request: Request):
    from tasks import system_volume
    payload = await request.json()
    return {"status": "ok", **system_volume.set_volume(
        payload.get("volume"), payload.get("muted"))}


@router.get("/widget/lyrics")
def widget_lyrics(titulo: str = "", artista: str = ""):
    from tasks import widget_extras
    return widget_extras.lyrics(titulo, artista)


@router.post("/widget/download")
async def widget_download(request: Request):
    from tasks import widget_extras
    return widget_extras.download_start((await request.json()).get("url"))


@router.get("/widget/download/{job_id}")
def widget_download_status(job_id: str):
    from tasks import widget_extras
    return widget_extras.download_status(job_id)


@router.post("/widget/capture-area")
async def widget_capture_area(request: Request):
    from tasks import widget_extras
    p = await request.json()
    return widget_extras.capture_area(
        float(p.get("x") or 0), float(p.get("y") or 0),
        float(p.get("w") or 1), float(p.get("h") or 1))
