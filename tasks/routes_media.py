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
        return {"status": "erro", "result": "nenhuma tarefa ativa"}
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


@router.get("/music/spotify/auth")
def music_spotify_auth(redirect_uri: str):
    from tasks import music as _music
    return _music.spotify_auth_url(redirect_uri)


@router.get("/music/deezer/auth")
def music_deezer_auth(redirect_uri: str):
    from tasks import music as _music
    return _music.deezer_auth_url(redirect_uri)


@router.get("/music/search")
def music_search(q: str = "", fonte: str = "auto", limit: int = 10):
    """Busca por nome/artista (sem pedir link): spotify|deezer|youtube|auto.

    ``auto`` usa a fonte predominante das configurações do widget e,
    se ela estiver desconectada, cai para o YouTube com aviso.
    """
    from tasks import music as _music
    return _music.buscar(q, fonte, limit)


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


@router.get("/music/spotify/search")
def music_spotify_search(q: str, limit: int = 10):
    from tasks import music as _music
    return _music.spotify_buscar(q, limit)


@router.post("/music/spotify/control")
async def music_spotify_control(request: Request):
    from tasks import music as _music
    payload = await request.json()
    return _music.spotify_control(
        payload.get("acao", ""), payload.get("uri"),
        payload.get("volume"), payload.get("device_id"))


@router.get("/music/youtube/embed")
def music_youtube_embed(url: str, autoplay: bool = False):
    from tasks import music as _music
    return _music.youtube_embed(url, autoplay)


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


