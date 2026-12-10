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


def _oauth_page(resultado):
    from fastapi.responses import HTMLResponse as _HR
    ok = resultado.get("status") == "ok"
    titulo = "Conectado ✓" if ok else "Não conectou"
    return _HR(f"<!doctype html><meta charset=utf-8><title>MYRA</title>"
               f"<body style='font-family:system-ui;background:#0a0a0b;color:#fafafa;"
               f"display:grid;place-items:center;height:100vh;margin:0'>"
               f"<main style='text-align:center'><h1>{titulo}</h1>"
               f"<p>{resultado.get('result','')}</p></main></body>",
               status_code=200 if ok else 400)


@router.get("/music/spotify/callback")
def music_spotify_callback(code: str = "", state: str = "", error: str = ""):
    from tasks import music as _music
    if error:
        return _oauth_page({"status": "erro", "result": "Você cancelou no Spotify. Volte à Myra quando quiser conectar."})
    return _oauth_page(_music.spotify_callback(code, state))


@router.get("/music/deezer/callback")
def music_deezer_callback(code: str = "", state: str = "", error_reason: str = ""):
    from tasks import music as _music
    if error_reason:
        return _oauth_page({"status": "erro", "result": "Você cancelou no Deezer. Volte à Myra quando quiser conectar."})
    return _oauth_page(_music.deezer_callback(code, state))


@router.post("/music/{servico}/config")
async def music_config(servico: str, request: Request):
    from tasks import music as _music
    return _music.salvar_config(servico, await request.json())


@router.post("/music/{servico}/test")
def music_test(servico: str):
    from tasks import music as _music
    return _music.testar_conexao(servico)


@router.post("/music/{servico}/disconnect")
def music_disconnect(servico: str):
    from tasks import music as _music
    if servico not in ("spotify", "deezer"):
        return {"status": "erro", "result": "Serviço inválido."}
    return _music.desconectar(servico)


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
        payload.get("volume"), payload.get("device_id"),
        titulo=payload.get("titulo") or "", artista=payload.get("artista") or "",
        origem=payload.get("origem") or "backend")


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
