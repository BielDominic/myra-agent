# -*- coding: utf-8 -*-
"""Rotas de compatibilidade da plataforma MYRA Desktop.

A janela desktop (src/desktop.html) nasceu antes da auth local e de
várias rotas atuais; ela chamava endpoints que não existiam no backend
(/setup/*, /runtime/*, /voice/*, /workspace/*, ...), o que fazia telas
inteiras mostrarem "indisponível". Este router implementa esses
contratos de verdade sobre os módulos existentes — ou devolve erro
honesto quando o recurso depende de serviço externo não configurado
(ex.: ComfyUI). Nada aqui simula sucesso.
"""
from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from tasks import connectors_free as _connectors
from tasks import credentials_vault as _vault
from tasks import github_account as _github
from tasks import gmail_account as _gmail
from tasks import new_features as _features
from tasks import plugin_library as _plugin_library
from tasks import structured_memory as _memory
from tasks import user_data as _user_data
from tasks import voice_local as _voice
from tasks import turn_queue as _turn_queue

router = APIRouter()
_deps = {"hub": None, "workspace_dir": None, "executar_task": None}


def configure(hub, workspace_dir, executar_task=None):
    _deps["hub"] = hub
    _deps["workspace_dir"] = workspace_dir
    _deps["executar_task"] = executar_task


def _err(message, status=422):
    return JSONResponse({"status": "erro", "detail": str(message),
                         "result": str(message)}, status_code=status)


def _state_file(name):
    path = _user_data.data_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _read_state(name, default):
    try:
        return json.loads(_state_file(name).read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_state(name, value):
    path = _state_file(name)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return value


def _workspace():
    configured = _deps.get("workspace_dir")
    if callable(configured):
        return Path(configured())
    if configured:
        return Path(configured)
    return _user_data.workspace_dir()


# ---------------------------------------------------------------- chat
_chat_activity = {"active": False, "updated_at": 0, "task_id": None}

# ---------------------------------------------------------------- health
@router.get("/health")
def health():
    """Health check real p/ rodapé da sidebar (nada de status falso).

    Backend + versão + modelos locais (sem iniciar serviço: rápido) +
    plugins instalados/ativos + música. Degradado quando o backend
    responde mas falta modelo utilizável; erro só via exceção/HTTP.
    """
    from tasks import local_models
    from tasks.version import VERSION
    checks = {"backend": {"ok": True, "version": VERSION}}
    degraded = []
    try:
        data = local_models.detect(start_service=False)
        disponiveis = [m for m in data["models"] if m.get("disponivel")]
        checks["models"] = {
            "ok": bool(disponiveis), "count": len(data["models"]),
            "available": len(disponiveis),
            "ollama_running": data.get("ollama_running", False),
            "names": [m["name"] for m in data["models"][:30]],
        }
        if not disponiveis:
            degraded.append("nenhum modelo utilizável (abra o Ollama)"
                            if data["models"] else
                            "nenhum modelo local encontrado")
    except Exception as exc:
        checks["models"] = {"ok": False, "error": type(exc).__name__}
        degraded.append("modelos indisponíveis")
    try:
        plugins = _features.list_plugins()
        checks["plugins"] = {
            "ok": True, "installed": len(plugins),
            "enabled": sum(1 for p in plugins if p.get("enabled"))}
    except Exception as exc:
        checks["plugins"] = {"ok": False, "error": type(exc).__name__}
        degraded.append("plugins indisponíveis")
    try:
        from tasks import music as _music
        st = _music.status()
        checks["music"] = {"ok": True, "spotify": bool(
            (st.get("spotify") or {}).get("conectado")),
            "deezer": bool((st.get("deezer") or {}).get("conectado"))}
    except Exception:
        checks["music"] = {"ok": False}
    checks["chat_activity"] = dict(_chat_activity)
    return {"status": "ok", "state": "degraded" if degraded else "ok",
            "version": VERSION, "checks": checks,
            "degraded_reasons": degraded, "checked_at": time.time()}




@router.post("/chat_activity")
def chat_activity(payload: dict = None):
    """Ponte plataforma -> hub (fonte única que o widget escuta via SSE).

    Antes isto só gravava num dict isolado que ninguém lia: a plataforma
    conversava e o widget não reagia. Agora active=true registra/atualiza
    uma tarefa real no hub (pensando/executando) e active=false conclui
    essa tarefa — sem duplicar quando /task_start já registrou a sua.
    """
    from tasks import execution as _execution
    payload = payload or {}
    active = bool(payload.get("active"))
    hub = _deps.get("hub")
    _chat_activity["active"] = active
    _chat_activity["updated_at"] = time.time()
    snapshot = None
    if hub is not None and active and payload.get("task_mode") is False:
        # Chat comum/stream: quem registra é _myra_route_message no
        # backend (origem chat), para não duplicar no hub/widget.
        # Limpa id antigo: o active=false nao pode concluir tarefa
        # de outro pedido/superficie.
        _chat_activity["task_id"] = None
        snapshot = hub.snapshot()
    elif hub is not None and active:
        objetivo = str(payload.get("objetivo") or payload.get("mensagem")
                       or "Mensagem na plataforma").strip()[:500]
        ativa = hub.ativa()
        if ativa and ativa.get("fase") in _execution.FASES_ATIVAS:
            # Já há tarefa real (ex.: /task_start): só reforça o estado.
            _chat_activity["task_id"] = ativa["task_id"]
            snapshot = hub.snapshot()
        else:
            task = hub.registrar(objetivo, origem="plataforma")
            _chat_activity["task_id"] = task["task_id"]
            hub.atualizar(task["task_id"], fase=_execution.PLANEJANDO,
                          tipo="planejando", objetivo=objetivo)
            snapshot = hub.snapshot()
    elif hub is not None and not active:
        task_id = _chat_activity.get("task_id")
        task = hub.obter(task_id) if task_id else None
        if task and task.get("fase") in _execution.FASES_ATIVAS:
            erro = str(payload.get("erro") or "").strip()
            if erro:
                hub.atualizar(task_id, fase=_execution.FALHOU,
                              tipo="falhou", erro=erro[:500])
            else:
                hub.atualizar(
                    task_id, fase=_execution.CONCLUIDA, tipo="concluida",
                    resultado=str(payload.get("resultado")
                                  or "Resposta na plataforma.")[:2000])
        _chat_activity["task_id"] = None
        snapshot = hub.snapshot()
    return {"status": "ok", **_chat_activity, "snapshot": snapshot}


@router.post("/task_start")
def task_start(payload: dict):
    """Inicia tarefa em segundo plano (a plataforma acompanha por
    /task_status). Reusa o executor real injetado por agent.py."""
    objetivo = str((payload or {}).get("objetivo") or "").strip()
    if not objetivo:
        return _err("objetivo é obrigatório")
    executor = _deps.get("executar_task")
    if executor is None:
        return _err("executor de tarefas indisponível", 503)
    import threading
    from tasks import execution as _execution
    origem = _execution.normalizar_origem(payload.get("origem") or "plataforma")
    hub = _deps.get("hub")
    task = hub.registrar(objetivo, origem=origem) if hub else {}
    task_id = task.get("task_id") if isinstance(task, dict) else None

    def _run():
        from tasks import execution as _execution
        try:
            # Fila sequencial global: recebida aguarda a vez; só vira
            # planejando/executando quando o turno chega.
            with _turn_queue.sequential_turn("tarefa:" + origem):
                if hub and task_id:
                    hub.atualizar(task_id, fase=_execution.PLANEJANDO,
                                  tipo="planejando", objetivo=objetivo)
                resultado = executor(
                    objetivo, max_passos=int(payload.get("max_passos") or 20),
                    origem=origem, task_id=task_id)
        except Exception as exc:  # erro real vai para o hub, não some
            if hub and task_id:
                hub.atualizar(task_id, fase=_execution.FALHOU,
                              tipo="falhou", erro=str(exc))
            return
        if hub and task_id and isinstance(resultado, dict):
            status = resultado.get("status")
            fase = {"ok": _execution.CONCLUIDA,
                    "pausado": _execution.PAUSADA,
                    "cancelado": _execution.CANCELADA}.get(
                        status, _execution.FALHOU)
            hub.atualizar(
                task_id, fase=fase, tipo=fase,
                resultado=resultado.get("resultado_final"),
                erro=None if status == "ok" else
                resultado.get("resultado_final"))

    threading.Thread(target=_run, daemon=True).start()
    return {"status": "ok", "task_id": task_id, "state": "queued"}


@router.post("/chat/attachments/{filename}")
async def chat_attachment(filename: str, request: Request):
    safe = Path(filename).name
    if not safe or safe in (".", ".."):
        return _err("nome de arquivo inválido")
    data = await request.body()
    if len(data) > 25 * 1024 * 1024:
        return _err("anexo excede 25 MB", 413)
    dest_dir = _workspace() / "anexos"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / safe
    if dest.exists():
        dest = dest_dir / f"{dest.stem}-{int(time.time())}{dest.suffix}"
    dest.write_bytes(data)
    # Extrai o texto de verdade: a plataforma injeta data.text no prompt.
    texto, formato, avisos = "", dest.suffix.lstrip(".").lower(), []
    try:
        from tasks import file_reader as _fr
        lido = _fr.read_file(dest)
        texto = str(lido.get("texto") or "")[:60000]
        formato = str(lido.get("formato") or formato)
        avisos = lido.get("avisos") or []
    except Exception as exc:
        avisos = [f"não consegui extrair texto ({type(exc).__name__})"]
    return {"status": "ok", "filename": dest.name, "path": str(dest),
            "size": len(data), "format": formato, "text": texto,
            "avisos": avisos, "saved_file": str(dest)}


# ------------------------------------------------------------- modelos
def _ollama_models():
    try:
        result = _connectors.ollama_models()
    except Exception:
        return []  # Ollama desligado: estado honesto, nunca HTTP 500
    models = []
    if isinstance(result, dict):
        raw = result.get("models") or result.get("result") or []
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict):
                    models.append({
                        "name": item.get("name") or item.get("model") or "",
                        "parameter_size": item.get("parameter_size") or
                        (item.get("details") or {}).get("parameter_size", ""),
                        "quantization_level": item.get("quantization_level") or
                        (item.get("details") or {}).get("quantization_level", ""),
                    })
                elif item:
                    models.append({"name": str(item)})
    return [m for m in models if m["name"]]


@router.get("/models/local")
def models_local():
    # Detecção automática: Ollama (inicia o serviço se instalado),
    # LM Studio e arquivos GGUF — sem cadastro manual.
    from tasks import local_models
    settings = _user_data.load_settings()
    data = local_models.detect()
    selected = settings.get("chat_model") or ""
    # Embedding (ex.: nomic-embed-text) nunca é modelo de conversa:
    # se ficou salvo/selecionado, troca sozinha pelo primeiro de chat.
    chat = [m["name"] for m in data["models"] if m.get("chat", True)]
    disponiveis = [m["name"] for m in data["models"]
                   if m.get("chat", True) and m.get("disponivel")]
    if selected not in chat:
        selected = disponiveis[0] if disponiveis else (chat[0] if chat else "")
        if selected != (settings.get("chat_model") or ""):
            _user_data.save_settings({"chat_model": selected})
    data["selected"] = selected
    # Índice transparente por modelo (0.26.42): forças/fraquezas/nota a
    # partir de metadados + benchmark local guardado, sem inventar.
    try:
        from tasks import benchmarks as _bench
        from tasks import model_index as _index
        latest = _bench.latest_by_model()
        data.update(_index.enrich(data["models"], latest))
        data["fallback_ordem"] = _index.fallback_chain(
            data["models"], "geral", selected)
        data["modo"] = settings.get("model_mode") or "equilibrio"
        data["roteamento_automatico"] = settings.get("model_routing_auto", True)
        data["historico_fallback"] = _index.fallback_history()
        data["fallback_por_modelo"] = _index.fallback_settings(settings)
    except Exception:
        data.setdefault("recomendacoes", {})
        data.setdefault("fallback_ordem", [])
    return data


@router.post("/models/test")
def models_test(payload: dict):
    from tasks import local_models
    payload = payload or {}
    return local_models.test_model(payload.get("model"),
                                   payload.get("fonte") or "ollama",
                                   payload.get("caminho") or "")


@router.post("/models/chat")
def models_chat(payload: dict):
    model = str((payload or {}).get("model") or "").strip()
    if not model:
        return _err("modelo é obrigatório")
    from tasks import local_models
    if local_models.is_embedding_model(model):
        return _err("Esse é um modelo de memória (embeddings) e não "
                    "conversa. Escolha um modelo de chat.")
    _user_data.save_settings({"chat_model": model})
    return {"status": "ok", "selected": model}


# ---------------------------------------------------------------- setup
@router.get("/setup/status")
def setup_status():
    models = [m["name"] for m in _ollama_models()]
    voice = _voice.status()
    vision = {"whisper": bool((voice.get("stt") or {}).get("pronto")),
              "piper": bool((voice.get("tts") or {}).get("pronto"))}
    return {"status": "ok", "core": True,
            "vision": vision, "vision_ready": all(vision.values()),
            "ollama_installed": bool(shutil.which("ollama") or models),
            "models": models}


@router.post("/setup/ollama")
def setup_ollama():
    if shutil.which("ollama"):
        return {"status": "ok", "installed": True,
                "message": "Ollama já está instalado."}
    return _err("Ollama não encontrado. Instale em https://ollama.com "
                "e tente de novo; a Myra não baixa instaladores sem "
                "confirmação.", 503)


@router.post("/setup/model")
def setup_model(payload: dict = None):
    model = str((payload or {}).get("model") or
                "qwen2.5:3b-instruct-q5_K_M")
    if not shutil.which("ollama"):
        return _err("Ollama não instalado.", 503)
    proc = subprocess.run(["ollama", "pull", model], capture_output=True,
                          text=True, timeout=3600)
    if proc.returncode != 0:
        return _err((proc.stderr or proc.stdout or "falha no pull")[-500:])
    _user_data.save_settings({"chat_model": model})
    return {"status": "ok", "model": model}


@router.post("/setup/vision")
def setup_vision():
    voice = _voice.status()
    return {"status": "ok", "voice": voice,
            "message": "Estado real dos motores locais de voz/visão."}


# -------------------------------------------------------------- runtime
_DEFAULT_RUNTIME = {
    "mode": "native", "offline_first": True,
    "providers": {"external_enabled": False},
    "servers": {
        "ollama": {"url": "http://127.0.0.1:11434", "enabled": True},
        "comfyui": {"url": "http://127.0.0.1:8188", "enabled": False},
        "searxng": {"url": "http://127.0.0.1:8080", "enabled": False},
    },
    "channels": {"telegram": False, "whatsapp": False},
    "voice": {"wake_word": False, "auto_send": True,
              "auto_speak": False, "continuous": False,
              "stt_language": "pt", "stt_model_path": "",
              "tts_engine": "kokoro", "tts_language": "auto",
              "pt_voice": "pf_dora", "en_voice": "af_sarah",
              "en_gb_voice": "bf_emma", "tts_speed": 1.0,
              "tts_style": "natural", "tts_tone": 0},
}


def _runtime_config():
    cfg = _read_state("runtime-config.json", None)
    if not isinstance(cfg, dict):
        return json.loads(json.dumps(_DEFAULT_RUNTIME))
    merged = json.loads(json.dumps(_DEFAULT_RUNTIME))
    merged.update(cfg)
    voice = dict(_DEFAULT_RUNTIME["voice"])
    if isinstance(cfg.get("voice"), dict):
        voice.update(cfg["voice"])
    merged["voice"] = voice
    return merged


@router.get("/runtime/config")
def runtime_config_get():
    return _runtime_config()


@router.put("/runtime/config")
def runtime_config_put(payload: dict):
    cfg = (payload or {}).get("config") or payload or {}
    if not isinstance(cfg, dict):
        return _err("config inválida")
    return _write_state("runtime-config.json", cfg)


@router.get("/runtime/status")
def runtime_status():
    docker = _connectors.docker_status()
    containers = []
    if isinstance(docker, dict):
        containers = docker.get("containers") or []
        available = bool(docker.get("available") or docker.get("conectado")
                         or docker.get("ok"))
        return {"status": "ok", "docker": {
            "available": available,
            "installed": bool(shutil.which("docker")),
            "version": docker.get("version") or "",
            "error": docker.get("motivo") or docker.get("error") or "",
            "containers": containers}}
    return {"status": "ok", "docker": {"available": False,
            "installed": bool(shutil.which("docker")), "version": "",
            "error": "Docker indisponível", "containers": []}}


@router.post("/runtime/probe/{name}")
def runtime_probe(name: str):
    cfg = _runtime_config()
    server = (cfg.get("servers") or {}).get(name) or {}
    url = str(server.get("url") or "")
    if not url:
        return {"status": "ok", "reachable": False,
                "detail": "servidor não configurado"}
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            return {"status": "ok", "reachable": True,
                    "status_code": resp.status}
    except Exception as exc:
        return {"status": "ok", "reachable": False, "detail": str(exc)}


@router.post("/runtime/service/{service}/{action}")
def runtime_service(service: str, action: str):
    if action not in ("start", "stop", "restart"):
        return _err("ação inválida")
    if not shutil.which("docker"):
        return _err("Docker não instalado nesta máquina.", 503)
    # Só containers conhecidos da Myra, nunca nome livre do cliente.
    container = {"ollama": "myra-ollama", "searxng": "myra-searxng",
                 "comfyui": "myra-comfyui"}.get(service)
    if not container:
        return _err("serviço desconhecido", 404)
    proc = subprocess.run(["docker", action, container],
                          capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        return _err((proc.stderr or "falha no Docker")[-300:], 503)
    return {"status": "ok", "service": service, "action": action}


# ----------------------------------------------------------------- voz
@router.get("/voice/status")
def voice_status():
    _voice.preaquecer()  # modelo em cache antes da 1ª fala
    st = _voice.status()
    return {"status": "ok",
            "stt": {"package_installed": bool((st.get("stt") or {}).get("pronto")),
                    "model_configured": bool((st.get("stt") or {}).get("pronto"))},
            "tts": {"package_installed": bool((st.get("tts") or {}).get("pronto")),
                    "model_configured": bool((st.get("tts") or {}).get("pronto"))},
            "raw": st}


@router.post("/voice/install")
def voice_install():
    """1 clique guiado: instala a voz natural local (grátis, Kokoro)."""
    return {"status": "ok", **_voice.instalar_voz_natural()}


@router.post("/voice/transcribe")
async def voice_transcribe(request: Request):
    data = await request.body()
    if not data:
        return _err("áudio vazio")
    ctype = request.headers.get("content-type", "")
    ext = ".webm" if "webm" in ctype else ".wav"
    try:
        vcfg = (_runtime_config().get("voice") or {})
        result = _voice.transcrever_audio_bytes(
            data, ext, language=vcfg.get("stt_language") or "pt",
            model_path=vcfg.get("stt_model_path") or None)
    except Exception as exc:
        return _err(str(exc), 503)
    text = ""
    if isinstance(result, dict):
        text = result.get("text") or result.get("texto") or \
            result.get("result") or ""
    return {"status": "ok", "text": str(text)}


@router.post("/voice/speak")
def voice_speak(payload: dict):
    text = str((payload or {}).get("text") or "").strip()
    if not text:
        return _err("texto é obrigatório")
    try:
        vcfg = (_runtime_config().get("voice") or {})
        language = str(payload.get("language") or
                       (vcfg.get("tts_language") if vcfg.get("tts_language") != "auto" else None)
                       or "pt-br")
        voice = payload.get("voice") or (
            vcfg.get("pt_voice") if language.startswith("pt") else
            vcfg.get("en_gb_voice") if language == "en-gb" else
            vcfg.get("en_voice"))
        result = _voice.sintetizar(
            text[:12000], language=language, voice=voice,
            speed=payload.get("speed") or vcfg.get("tts_speed") or 0.98,
            estilo=payload.get("estilo") or vcfg.get("tts_style") or "natural",
            tom=payload.get("tom", vcfg.get("tts_tone", 0)))
    except Exception:
        result = {}
    if isinstance(result, dict) and result.get("audio_base64"):
        import base64
        return Response(base64.b64decode(result["audio_base64"]),
                        media_type=result.get("mime") or "audio/wav",
                        headers={"X-Myra-TTS-Motor":
                                 str(result.get("motor") or "")})
    if isinstance(result, dict) and result.get("path"):
        path = Path(result["path"])
        if path.is_file():
            return Response(path.read_bytes(), media_type="audio/wav")
    return _err("síntese local indisponível (Kokoro/Piper não configurado); "
                "a plataforma usa a voz do sistema como reserva.", 503)


# -------------------------------------------------------------- imagens
def _comfy_url():
    cfg = _runtime_config()
    return str(((cfg.get("servers") or {}).get("comfyui") or {})
               .get("url") or "http://127.0.0.1:8188").rstrip("/")


@router.get("/images/status")
def images_status():
    url = _comfy_url()
    try:
        with urllib.request.urlopen(url + "/system_stats", timeout=3):
            return {"status": "ok", "available": True, "provider": "comfyui",
                    "url": url}
    except Exception:
        return {"status": "ok", "available": False, "provider": "comfyui",
                "url": url,
                "message": "ComfyUI não está respondendo em " + url +
                           ". Inicie o serviço local de imagens ou "
                           "configure o endereço em Servidores e Docker."}


def _comfy_json(path, payload=None, timeout=10):
    url = _comfy_url() + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json"}, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def _comfy_checkpoint():
    info = _comfy_json("/object_info/CheckpointLoaderSimple", timeout=5)
    opts = (info.get("CheckpointLoaderSimple", {}).get("input", {})
            .get("required", {}).get("ckpt_name", [[]])[0])
    return opts[0] if opts else ""


def _comfy_run(prompt, width, height, steps, image_name=None, denoise=1.0):
    """Workflow txt2img/img2img padrão do ComfyUI, fila real."""
    ckpt = _comfy_checkpoint()
    if not ckpt:
        return _err("ComfyUI responde, mas não há modelo (checkpoint) "
                    "instalado nele. Coloque um modelo em "
                    "ComfyUI/models/checkpoints e tente de novo.", 503)
    graph = {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": ckpt}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "blurry, low quality", "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": int(time.time()) % 2**31, "steps": steps,
                         "cfg": 7.0, "sampler_name": "euler",
                         "scheduler": "normal", "denoise": denoise,
                         "model": ["4", 0], "positive": ["6", 0],
                         "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "myra", "images": ["8", 0]}},
    }
    if image_name:
        graph["10"] = {"class_type": "LoadImage",
                       "inputs": {"image": image_name}}
        graph["5"] = {"class_type": "VAEEncode",
                      "inputs": {"pixels": ["10", 0], "vae": ["4", 2]}}
    else:
        graph["5"] = {"class_type": "EmptyLatentImage",
                      "inputs": {"width": width, "height": height,
                                 "batch_size": 1}}
    queued = _comfy_json("/prompt", {"prompt": graph}, timeout=15)
    pid = queued.get("prompt_id")
    if not pid:
        return _err("ComfyUI recusou o workflow: " +
                    str(queued.get("error") or queued)[:200], 502)
    deadline = time.time() + 600
    while time.time() < deadline:
        hist = _comfy_json("/history/" + pid, timeout=10)
        entry = hist.get(pid) or {}
        for node in (entry.get("outputs") or {}).values():
            for img in node.get("images") or []:
                q = urllib.parse.urlencode({
                    "filename": img["filename"],
                    "subfolder": img.get("subfolder", ""),
                    "type": img.get("type", "output")})
                with urllib.request.urlopen(
                        _comfy_url() + "/view?" + q, timeout=30) as r:
                    data = r.read()
                from tasks import media_library
                saved = media_library.save_generated(
                    data, img["filename"], "imagem")
                return {"status": "ok", "provider": "comfyui",
                        "model": ckpt, "file": saved}
        if (entry.get("status") or {}).get("status_str") == "error":
            return _err("ComfyUI falhou ao gerar: " +
                        str(entry["status"])[:200], 502)
        time.sleep(2)
    return _err("ComfyUI demorou demais (10 min) e a geração foi "
                "abandonada; verifique a fila dele.", 504)


@router.post("/images/generate")
def images_generate(payload: dict):
    status = images_status()
    if not status["available"]:
        return _err(status["message"], 503)
    prompt = str((payload or {}).get("prompt") or "").strip()
    if not prompt:
        return _err("descreva a imagem que você quer gerar")
    try:
        with _turn_queue.sequential_turn("imagem:gerar"):
            return _comfy_run(
                prompt,
                max(256, min(1536, int(payload.get("width") or 512))),
                max(256, min(1536, int(payload.get("height") or 768))),
                max(5, min(60, int(payload.get("steps") or 25))))
    except Exception as exc:
        return _err("ComfyUI falhou: " + str(exc)[:200], 502)


@router.post("/images/edit")
def images_edit(payload: dict):
    status = images_status()
    if not status["available"]:
        return _err(status["message"], 503)
    prompt = str((payload or {}).get("prompt") or "").strip()
    data_url = str((payload or {}).get("image")
                   or (payload or {}).get("image_data_url") or "")
    if not prompt or "," not in data_url:
        return _err("envie a imagem e descreva a edição")
    import base64
    import uuid
    raw = base64.b64decode(data_url.split(",", 1)[1])
    name = "myra-edit-" + uuid.uuid4().hex[:8] + ".png"
    boundary = "----myra" + uuid.uuid4().hex
    body = (("--" + boundary + "\r\nContent-Disposition: form-data; "
             "name=\"image\"; filename=\"" + name + "\"\r\n"
             "Content-Type: image/png\r\n\r\n").encode() + raw +
            ("\r\n--" + boundary + "--\r\n").encode())
    req = urllib.request.Request(
        _comfy_url() + "/upload/image", data=body, method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            uploaded = json.loads(r.read().decode() or "{}")
        with _turn_queue.sequential_turn("imagem:editar"):
            return _comfy_run(prompt, 512, 768, 25,
                              image_name=uploaded.get("name") or name,
                              denoise=0.65)
    except Exception as exc:
        return _err("ComfyUI falhou na edição: " + str(exc)[:200], 502)


# ------------------------------------------------------------ integrações
def _apis():
    data = _read_state("integrations-apis.json", [])
    return data if isinstance(data, list) else []


@router.get("/integrations/apis")
def apis_list():
    return {"status": "ok", "integrations": _apis()}


@router.post("/integrations/apis")
def apis_create(payload: dict):
    name = str((payload or {}).get("name") or "").strip()
    url = str((payload or {}).get("url") or "").strip()
    if not name or not url.startswith("https://"):
        return _err("nome e URL HTTPS são obrigatórios")
    items = [i for i in _apis() if i.get("name") != name]
    items.append({"name": name, "url": url})
    _write_state("integrations-apis.json", items)
    return {"status": "ok", "integrations": items}


def _public_https(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, 443)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or \
                ip.is_reserved or ip.is_multicast:
            return False
    return True


@router.post("/integrations/apis/test")
def apis_test(payload: dict):
    url = str((payload or {}).get("url") or "").strip()
    if not _public_https(url):
        return {"status": "ok", "ok": False,
                "error": "apenas hosts HTTPS públicos são aceitos"}
    headers = {"User-Agent": "MYRA/1.0"}
    token = str((payload or {}).get("bearer_token") or "")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return {"status": "ok", "ok": True, "status": resp.status,
                    "content_type": resp.headers.get("Content-Type", "")}
    except Exception as exc:
        return {"status": "ok", "ok": False, "error": str(exc)}


# ------------------------------------------------------------- workspace
def _repo_path(raw=""):
    path = Path(str(raw or "")).expanduser() if raw else _workspace()
    return path


def _git(path, *args, timeout=60):
    return subprocess.run(["git", "-C", str(path), *args],
                          capture_output=True, text=True, timeout=timeout)


@router.get("/workspace/status")
def workspace_status(repo_path: str = ""):
    path = _repo_path(repo_path)
    if not path.is_dir():
        return _err(f"pasta não encontrada: {path}", 404)
    branch = _git(path, "rev-parse", "--abbrev-ref", "HEAD")
    remote = _git(path, "remote", "get-url", "origin")
    changes = _git(path, "status", "--porcelain")
    url = remote.stdout.strip() if remote.returncode == 0 else ""
    name = ""
    m = re.search(r"github\.com[:/]([^/]+/[^/.]+)", url)
    if m:
        name = m.group(1)
    gh = shutil.which("gh")
    authenticated = False
    if gh:
        authenticated = subprocess.run(
            [gh, "auth", "status"], capture_output=True,
            timeout=15).returncode == 0
    change_lines = [l for l in changes.stdout.splitlines() if l.strip()]
    return {"status": "ok", "root": str(path),
            "branch": branch.stdout.strip() if branch.returncode == 0
            else "",
            "remote": url, "repository": {"nameWithOwner": name,
                                          "url": url if url.startswith("http")
                                          else (f"https://github.com/{name}"
                                                if name else "")},
            "github_authenticated": authenticated,
            "dirty": bool(change_lines), "changes": change_lines[:50]}


@router.post("/github/sync")
def github_sync(payload: dict):
    action = str((payload or {}).get("action") or "")
    if action not in ("fetch", "pull", "push"):
        return _err("ação inválida")
    path = _repo_path((payload or {}).get("repo_path") or "")
    if action == "pull":
        proc = _git(path, "pull", "--ff-only", timeout=180)
    elif action == "push":
        proc = _git(path, "push", timeout=180)
    else:
        proc = _git(path, "fetch", "--all", timeout=180)
    if proc.returncode != 0:
        return _err((proc.stderr or proc.stdout or "falha no git")[-500:])
    return {"status": "ok", "action": action,
            "output": (proc.stdout or "")[-1000:]}


@router.get("/workspace/export")
def workspace_export(repo_path: str = ""):
    path = _repo_path(repo_path)
    if not path.is_dir():
        return _err("pasta não encontrada", 404)
    buf = io.BytesIO()
    count = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(path.rglob("*")):
            if count >= 2000 or buf.tell() > 50 * 1024 * 1024:
                break
            secret_name = file.name.lower()
            if file.is_file() and ".git" not in file.parts and \
                    "__pycache__" not in file.parts and \
                    "node_modules" not in file.parts and \
                    not secret_name.startswith(".env") and \
                    "credential" not in secret_name and \
                    "secret" not in secret_name and \
                    "token" not in secret_name and \
                    file.suffix.lower() not in (".pem", ".key"):
                zf.write(file, file.relative_to(path))
                count += 1
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition":
                             "attachment; filename=myra-workspace.zip"})


# ------------------------------------------------------- pastas e cofre
@router.get("/files/permissions")
def file_permissions_list():
    return {"status": "ok",
            "folders": _read_state("file-permissions.json", [])}


@router.post("/files/permissions")
def file_permissions_add(payload: dict):
    raw = str((payload or {}).get("path") or "").strip()
    path = Path(raw).expanduser()
    if not raw or not path.is_dir():
        return _err("pasta não encontrada")
    folders = _read_state("file-permissions.json", [])
    if str(path) not in folders:
        folders.append(str(path))
        _write_state("file-permissions.json", folders)
    return {"status": "ok", "folders": folders}


@router.delete("/files/permissions")
def file_permissions_remove(payload: dict = None):
    raw = str((payload or {}).get("path") or "")
    folders = [f for f in _read_state("file-permissions.json", [])
               if f != raw]
    _write_state("file-permissions.json", folders)
    return {"status": "ok", "folders": folders}


@router.get("/credentials")
def credentials_list():
    # Nunca devolve o segredo, só metadados.
    return {"status": "ok", "credentials": _vault.public_list()}


@router.post("/credentials")
def credentials_save(payload: dict):
    service = str((payload or {}).get("service") or
                  (payload or {}).get("service_id") or "").strip()
    secret = str((payload or {}).get("secret") or "")
    if not service or not secret:
        return _err("serviço e segredo são obrigatórios")
    _vault.put(service, secret,
               username=(payload or {}).get("username") or "",
               label=(payload or {}).get("label") or service)
    return {"status": "ok", "service": service, "saved": True}


@router.delete("/credentials/{service}")
def credentials_delete(service: str):
    _vault.remove(service)
    return {"status": "ok", "service": service, "deleted": True}


# ------------------------------------------- contas ligadas (guiadas)
# GitHub/Gmail: colar token/senha de app -> validar no serviço real ->
# só então guardar no cofre. Erros específicos pt/en, segredo nunca volta.
def _account_error(exc):
    return JSONResponse(exc.payload(), status_code=exc.http_status)


@router.get("/github/account")
def github_account_status():
    return _github.status()


@router.post("/github/account/connect")
def github_account_connect(payload: dict = None):
    try:
        return _github.connect((payload or {}).get("token"))
    except _github.GitHubError as exc:
        return _account_error(exc)


@router.post("/github/account/test")
def github_account_test():
    try:
        return _github.test()
    except _github.GitHubError as exc:
        return _account_error(exc)


@router.get("/github/account/repos")
def github_account_repos():
    try:
        return _github.repositories()
    except _github.GitHubError as exc:
        return _account_error(exc)


@router.delete("/github/account")
def github_account_disconnect():
    return _github.disconnect()


@router.get("/integrations/gmail")
def gmail_status():
    return _gmail.status()


@router.post("/integrations/gmail/connect")
def gmail_connect(payload: dict = None):
    payload = payload or {}
    try:
        return _gmail.connect(payload.get("email"),
                              payload.get("app_password"))
    except _gmail.GmailError as exc:
        return _account_error(exc)


@router.post("/integrations/gmail/test")
def gmail_test():
    try:
        return _gmail.test()
    except _gmail.GmailError as exc:
        return _account_error(exc)


@router.delete("/integrations/gmail")
def gmail_disconnect():
    return _gmail.disconnect()


# --------------------------------------------------------------- plugins
def _validate_zip(data: bytes):
    if len(data) > 20 * 1024 * 1024:
        raise ValueError("pacote excede 20 MB")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("arquivo não é um ZIP válido")
    names = zf.namelist()
    for name in names:
        parts = Path(name).parts
        if name.startswith("/") or ".." in parts:
            raise ValueError(f"caminho inseguro no pacote: {name}")
    manifest_name = next((n for n in names
                          if Path(n).name == "manifest.json"), None)
    if not manifest_name:
        raise ValueError("manifest.json não encontrado no pacote")
    manifest = json.loads(zf.read(manifest_name).decode("utf-8"))
    for field in ("name", "version"):
        if not manifest.get(field):
            raise ValueError(f"manifest sem campo {field}")
    return {"id": manifest.get("id") or manifest["name"],
            "name": manifest["name"], "version": manifest["version"],
            "type": manifest.get("type") or "plugin",
            "files": len(names),
            "sha256": hashlib.sha256(data).hexdigest(),
            "manifest": manifest}


@router.post("/plugins/validate")
async def plugins_validate(request: Request):
    try:
        return {"status": "ok", **_validate_zip(await request.body())}
    except Exception as exc:
        return _err(exc)


@router.post("/plugins/create")
def plugins_create(payload: dict):
    name = str((payload or {}).get("name") or "").strip()
    code = str((payload or {}).get("code") or "")
    if not name or not code.strip():
        return _err("nome e código são obrigatórios")
    # Registra como plugin declarativo desativado; código de terceiros
    # não é executado automaticamente (mesma regra da biblioteca).
    manifest = {"name": re.sub(r"[^a-z0-9_-]+", "-",
                               name.lower()).strip("-") or "plugin",
                "title": name, "version": "0.1.0", "type": "tool",
                "description": (payload or {}).get("description") or "",
                "scopes": ["read"], "entrypoint": "local:draft",
                "enabled": False}
    manifest["sha256"] = _plugin_library.manifest_hash(manifest)
    _features.register_plugin(manifest)
    return {"status": "ok", "id": manifest["name"], "name": name,
            "enabled": False}


@router.post("/plugins/{name}/enable")
def plugins_enable(name: str):
    entry = next((e for e in _plugin_library.CATALOG
                  if e["name"] == name), None)
    scopes = entry["scopes"] if entry else ["read"]
    result = _features.set_plugin_enabled(name, True, scopes)
    if not result:
        return _err("plugin não encontrado", 404)
    return {"status": "ok", "enabled": True, "plugin": result}


@router.post("/plugins/{name}/disable")
def plugins_disable(name: str):
    result = _features.set_plugin_enabled(name, False, [])
    if not result:
        return _err("plugin não encontrado", 404)
    return {"status": "ok", "enabled": False, "plugin": result}


@router.delete("/plugins/{name}")
def plugins_delete(name: str, apagar_dados: bool = False):
    return {"status": "ok",
            **_plugin_library.uninstall(name, apagar_dados=apagar_dados)}


def _interval_seconds(schedule):
    import re as _re
    m = _re.search(r"every\s+(\d+)\s*([mh])", str(schedule or ""))
    return int(m.group(1)) * (60 if m.group(2) == "m" else 3600) if m else 3600


# ------------------------------------------------------------- cognitivo
@router.get("/cognitive/status")
def cognitive_status():
    memories = _memory.search("", limit=500)
    plugins = _features.list_plugins()
    routines = []
    try:
        routines = _features.list_routines()  # type: ignore[attr-defined]
    except Exception:
        routines = []
    return {"status": "ok", "memory_count": len(memories),
            "tool_count": len(plugins), "schedule_count": len(routines),
            "success_rate": None,
            "index_path": str(_user_data.data_dir())}


@router.get("/cognitive/memory/index-path")
def cognitive_index_path():
    return {"status": "ok", "path": str(_user_data.data_dir())}


@router.post("/cognitive/memory/search")
def cognitive_memory_search(payload: dict):
    query = str((payload or {}).get("query") or "")
    return {"status": "ok", "results": _memory.search(query, limit=20)}


@router.get("/cognitive/traces/summary")
def cognitive_traces(days: int = 30):
    hub = _deps.get("hub")
    history = hub.historico(100) if hub and hasattr(hub, "historico") else []
    done = sum(1 for t in history
               if str(t.get("fase") or "").startswith("concl"))
    return {"status": "ok", "days": days, "total": len(history),
            "completed": done,
            "success_rate": (done / len(history)) if history else None}


@router.get("/cognitive/schedules")
def cognitive_schedules():
    return {"status": "ok", "schedules": [
        {"id": r["id"], "name": r["title"], "prompt": r["objective"],
         "schedule": r["schedule"], "next_run": r["next_run"],
         "interval_seconds": _interval_seconds(r["schedule"]),
         "last_status": r.get("last_status"),
         "enabled": bool(r["enabled"])}
        for r in _features.list_routines()]}


@router.post("/cognitive/schedules")
def cognitive_schedules_create(payload: dict):
    name = str((payload or {}).get("name") or "").strip()
    prompt = str((payload or {}).get("prompt") or "").strip()
    if not name or not prompt:
        return _err("nome e prompt são obrigatórios")
    seconds = (payload or {}).get("interval_seconds")
    minutes = int(seconds) // 60 if seconds else int(
        (payload or {}).get("interval_minutes") or 60)
    schedule = (payload or {}).get("schedule") or f"every {minutes}m"
    try:
        routine = _features.create_routine(name, prompt, schedule)
    except Exception as exc:
        return _err(exc)
    return {"status": "ok", "schedule": {
        "id": routine["id"], "name": routine["title"],
        "prompt": routine["objective"], "schedule": routine["schedule"],
        "next_run": routine["next_run"]}}


@router.delete("/cognitive/schedules/{schedule_id}")
def cognitive_schedules_delete(schedule_id: str):
    try:
        _features.delete_routine(int(schedule_id))
    except Exception as exc:
        return _err(exc)
    return {"status": "ok", "deleted": schedule_id}


@router.post("/cognitive/schedules/{schedule_id}/toggle")
def cognitive_schedules_toggle(schedule_id: str, payload: dict = None):
    try:
        routine = _features.set_routine_enabled(
            int(schedule_id), bool((payload or {}).get("enabled", True)))
    except Exception as exc:
        return _err(exc)
    if not routine:
        return _err("agendamento não encontrado", 404)
    return {"status": "ok", "schedule": routine}


@router.get("/cognitive/schedules/{schedule_id}/runs")
def cognitive_schedules_runs(schedule_id: str):
    routine = _features.get_routine(int(schedule_id)) \
        if hasattr(_features, "get_routine") else None
    if not routine:
        return _err("agendamento não encontrado", 404)
    runs = []
    if routine.get("last_run"):
        runs.append({"started_at": routine["last_run"],
                     "status": routine.get("last_status") or "concluído",
                     "result": routine.get("last_result") or ""})
    return {"status": "ok", "runs": runs}


@router.post("/cognitive/memory/index-path")
def cognitive_memory_index_path(payload: dict = None):
    from pathlib import Path as _P
    raw = str((payload or {}).get("path") or "").strip()
    root = _P(raw).expanduser() if raw else _workspace()
    if not root.exists():
        return _err("caminho não encontrado", 404)
    files = [root] if root.is_file() else [
        p for p in root.rglob("*") if p.is_file()
        and p.suffix.lower() in {".md", ".txt", ".py", ".json"}][:200]
    indexed, errors = 0, []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")[:8000]
            if text.strip():
                _memory.remember("fact", path.name, text, source=str(path))
                indexed += 1
        except Exception as exc:
            errors.append(f"{path.name}: {type(exc).__name__}")
    return {"status": "ok", "indexed": indexed, "errors": errors}


@router.post("/models/fallback")
def models_fallback(payload: dict = None):
    """Liga/desliga o fallback automático de um modelo (persistido)."""
    payload = payload or {}
    model = str(payload.get("model") or "").strip()
    if not model:
        return _err("modelo é obrigatório")
    if not isinstance(payload.get("enabled"), bool):
        return _err("enabled deve ser true ou false")
    from tasks import model_index as _index
    prefs = _index.set_fallback_enabled(model, payload["enabled"])
    return {"status": "ok", "model": model,
            "fallback_automatico": prefs[model],
            "fallback_por_modelo": prefs}


@router.post("/models/mode")
def models_mode(payload: dict = None):
    payload = payload or {}
    mode = str(payload.get("mode") or "equilibrio")
    if mode not in ("qualidade", "equilibrio", "velocidade"):
        return _err("modo inválido")
    _user_data.save_settings({"model_mode": mode,
                              "model_routing_auto": bool(payload.get("auto", True))})
    return {"status": "ok", "mode": mode,
            "auto": bool(payload.get("auto", True))}


@router.post("/models/benchmark-all")
def models_benchmark_all(payload: dict = None):
    from tasks import benchmarks as _bench
    return _bench.start_test_all(force=bool((payload or {}).get("force")))


@router.get("/models/benchmark-all")
def models_benchmark_all_status():
    from tasks import benchmarks as _bench
    return _bench.test_all_status()
