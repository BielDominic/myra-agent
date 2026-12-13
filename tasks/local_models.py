"""Detecção automática de modelos de IA locais (sem cadastro manual).

Fontes: Ollama (API local; inicia `ollama serve` se instalado e parado),
LM Studio (API local compatível OpenAI) e arquivos .gguf em pastas
conhecidas do Windows/Mac/Linux. Nada sai da máquina; erro simples com
como corrigir quando nada é encontrado.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

def _normalize_base(value, default):
    """OLLAMA_HOST costuma vir "0.0.0.0:11434" ou sem esquema: sem
    normalizar, urlopen falha e nenhum modelo baixado é reconhecido."""
    raw = str(value or "").strip().rstrip("/") or default
    if "://" not in raw:
        raw = "http://" + raw
    raw = raw.replace("://0.0.0.0", "://127.0.0.1").replace("://[::]", "://127.0.0.1")
    return raw


def ollama_base():
    return _normalize_base(os.environ.get("OLLAMA_HOST"), "http://127.0.0.1:11434")


def lmstudio_base():
    return _normalize_base(os.environ.get("LMSTUDIO_HOST"), "http://127.0.0.1:1234")


OLLAMA_BASE = ollama_base()
LMSTUDIO_BASE = lmstudio_base()

# Modelos de embedding servem à memória vetorial, não conversam.
# Sem classificar, o primeiro da lista (ex.: nomic-embed-text) virava
# o "modelo de conversa" selecionado e o chat quebrava.
_EMBEDDING_RE = re.compile(
    r"(embed|embedding|nomic-embed|mxbai|all-minilm|bge[-_]|e5[-_]|"
    r"paraphrase|jina-embed|snowflake-arctic-embed|rerank)", re.I)


def is_embedding_model(name, details=None):
    if _EMBEDDING_RE.search(str(name or "")):
        return True
    family = str((details or {}).get("family") or "").lower()
    return family in {"bert", "nomic-bert", "embedding"}


_VISION_RE = re.compile(
    r"(llava|bakllava|moondream|minicpm-v|qwen2(\.5)?-?vl|qwen3-?vl|"
    r"llama3\.2-vision|gemma3|pixtral|vision|multimodal)", re.I)


def is_vision_model(name):
    return bool(_VISION_RE.search(str(name or ""))) and not is_embedding_model(name)


def pick_chat_model(models, selected=""):
    """Modelo de conversa válido: nunca embedding."""
    chat = [m for m in models if m.get("chat", True)
            and not is_embedding_model(m.get("name"))]
    for m in chat:
        if m.get("name") == selected:
            return selected
    disp = [m["name"] for m in chat if m.get("disponivel")]
    return disp[0] if disp else (chat[0]["name"] if chat else "")


def pick_vision_model(models, selected=""):
    """Modelo que enxerga imagem; None se nenhum instalado."""
    vis = [m for m in models if is_vision_model(m.get("name"))]
    for m in vis:
        if m.get("name") == selected:
            return selected
    disp = [m["name"] for m in vis if m.get("disponivel")]
    return disp[0] if disp else (vis[0]["name"] if vis else None)


def _classify(model, details=None):
    embedding = is_embedding_model(model.get("name"), details)
    model["tipo"] = "embedding" if embedding else "chat"
    model["chat"] = not embedding
    model["visao"] = is_vision_model(model.get("name"))
    if embedding:
        model["nota"] = "Memória (embeddings) — não é modelo de conversa."
    return model


def _get_json(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _ollama_bin():
    found = shutil.which("ollama")
    if found:
        return found
    candidates = []
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA", "")
        candidates += [Path(local) / "Programs/Ollama/ollama.exe",
                       Path(os.environ.get("ProgramFiles", "")) / "Ollama/ollama.exe"]
    elif sys.platform == "darwin":
        candidates += [Path("/Applications/Ollama.app/Contents/Resources/ollama"),
                       Path("/usr/local/bin/ollama"), Path("/opt/homebrew/bin/ollama")]
    return next((str(c) for c in candidates if c.exists()), None)


def _start_ollama():
    """Inicia o serviço local se seguro: binário conhecido, sem shell."""
    binary = _ollama_bin()
    if not binary:
        return False
    try:
        kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                  "stdin": subprocess.DEVNULL}
        if sys.platform.startswith("win"):
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen([binary, "serve"], **kwargs)
    except OSError:
        return False
    for _ in range(10):
        time.sleep(0.5)
        try:
            _get_json(ollama_base() + "/api/tags", timeout=1)
            return True
        except Exception:
            continue
    return False


def _ollama_models(start_service=True):
    try:
        data = _get_json(ollama_base() + "/api/tags")
    except Exception:
        if not (start_service and _start_ollama()):
            return [], bool(_ollama_bin()), False
        try:
            data = _get_json(ollama_base() + "/api/tags")
        except Exception:
            return [], True, False
    models = []
    for item in data.get("models") or []:
        name = item.get("name") or item.get("model") or ""
        if not name:
            continue
        details = item.get("details") or {}
        models.append(_classify({
            "name": name, "fonte": "ollama", "disponivel": True,
            "parameter_size": details.get("parameter_size", ""),
            "quantization_level": details.get("quantization_level", ""),
            "tamanho_bytes": item.get("size") or 0,
        }, details))
    return models, True, True


def _lmstudio_models():
    try:
        data = _get_json(lmstudio_base() + "/v1/models")
    except Exception:
        return [], _lmstudio_installed(), False
    models = [_classify({"name": item.get("id", ""), "fonte": "lmstudio",
               "disponivel": True, "parameter_size": "LM Studio",
               "quantization_level": ""})
              for item in data.get("data") or [] if item.get("id")]
    return models, True, True


def _lmstudio_installed():
    home = Path.home()
    paths = [home / ".lmstudio", home / ".cache/lm-studio"]
    if sys.platform.startswith("win"):
        paths.append(Path(os.environ.get("LOCALAPPDATA", "")) / "LM-Studio")
    elif sys.platform == "darwin":
        paths.append(Path("/Applications/LM Studio.app"))
    return any(p.exists() for p in paths)


def _gguf_folders():
    home = Path.home()
    folders = [home / ".lmstudio/models", home / ".cache/lm-studio/models",
               home / "models", home / "Models",
               home / "Documents/models"]
    if sys.platform.startswith("win"):
        folders.append(Path(os.environ.get("USERPROFILE", str(home))) / ".lmstudio/models")
    return [f for f in folders if f.is_dir()]


def _gguf_models(known_names):
    models, seen = [], set()
    for folder in _gguf_folders():
        try:
            files = list(folder.rglob("*.gguf"))[:200]
        except OSError:
            continue
        for path in files:
            if path.name in seen or path.stem in known_names:
                continue
            seen.add(path.name)
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            models.append(_classify({
                "name": path.stem, "fonte": "gguf", "disponivel": False,
                "parameter_size": "GGUF local", "quantization_level": "",
                "caminho": str(path), "tamanho_bytes": size,
                "nota": "Arquivo encontrado; abra no LM Studio/Ollama "
                        "para usar no chat.",
            }))
    return models


def _ollama_manifest_models():
    """Modelos já baixados lidos dos manifests locais do Ollama.

    Mesmo com o serviço parado/API inacessível, a Myra lista os nomes
    baixados (ex.: os 17 do usuário) em vez de fingir que não há modelo.
    """
    roots = []
    configured = os.environ.get("OLLAMA_MODELS", "").strip()
    if configured:
        roots.append(Path(configured).expanduser() / "manifests")
    roots.append(Path.home() / ".ollama" / "models" / "manifests")
    models, seen = [], set()
    for root in roots:
        if not root.is_dir():
            continue
        try:
            files = [f for f in root.rglob("*") if f.is_file()][:500]
        except OSError:
            continue
        for path in files:
            parts = path.relative_to(root).parts
            # .../registry.ollama.ai/library/<nome>/<tag> ou .../<ns>/<nome>/<tag>
            if len(parts) < 3:
                continue
            name, tag = parts[-2], parts[-1]
            full = name if tag == "latest" else f"{name}:{tag}"
            if full in seen:
                continue
            seen.add(full)
            models.append(_classify({"name": full, "fonte": "ollama",
                           "disponivel": False, "parameter_size": "",
                           "quantization_level": "",
                           "nota": "Baixado; abra o Ollama para usar."}))
    return sorted(models, key=lambda m: m["name"])


# Cache da deteção no caminho quente: cada mensagem de chat chamava
# detect() (Ollama + LM Studio + scan de GGUFs no disco) antes de
# sequer falar com o modelo. TTL curto; a UI que pede refresh usa
# start_service=True/force e vê sempre o estado fresco.
_DETECT_CACHE = {"quando": 0.0, "resultado": None}


def _detect_ttl():
    try:
        return max(0.0, float(os.environ.get("MYRA_MODELS_CACHE_TTL", "30")))
    except ValueError:
        return 30.0


def detect(start_service=True, force=False):
    if not start_service and not force and _detect_ttl() > 0:
        cached = _DETECT_CACHE["resultado"]
        if cached is not None and time.monotonic() - _DETECT_CACHE["quando"] < _detect_ttl():
            return copy.deepcopy(cached)
    resultado = _detect_sem_cache(start_service)
    if not start_service:
        _DETECT_CACHE["quando"] = time.monotonic()
        _DETECT_CACHE["resultado"] = copy.deepcopy(resultado)
    return resultado


def _detect_sem_cache(start_service=True):
    ollama, ollama_installed, ollama_running = _ollama_models(start_service)
    if not ollama:
        baixados = _ollama_manifest_models()
        if baixados:
            ollama, ollama_installed = baixados, True
    lmstudio, lm_installed, lm_running = _lmstudio_models()
    known = {m["name"] for m in ollama + lmstudio}
    gguf = _gguf_models(known)
    models = sorted(ollama + lmstudio + gguf,
                    key=lambda m: (not m.get("chat", True),
                                   not m.get("disponivel")))
    if models:
        message = ""
    elif ollama_installed or lm_installed:
        message = ("Ollama/LM Studio instalado, mas nenhum modelo baixado. "
                   "Baixe um modelo nele e toque em atualizar — a Myra "
                   "reconhece sozinha.")
    else:
        message = ("Nenhum modelo local encontrado. Instale o Ollama "
                   "(ollama.com) ou o LM Studio, baixe um modelo e "
                   "atualize — sem cadastro manual.")
    return {
        "status": "ok", "models": models, "message": message,
        "ollama_available": bool(ollama), "ollama_installed": ollama_installed,
        "ollama_running": ollama_running,
        "lmstudio_installed": lm_installed, "lmstudio_running": lm_running,
        "fontes": {"ollama": len(ollama), "lmstudio": len(lmstudio),
                   "gguf": len(gguf)},
    }


def test_model(name, fonte="ollama", caminho=""):
    name = str(name or "").strip()
    if not name:
        return {"status": "erro", "message": "Escolha um modelo primeiro."}
    try:
        if fonte == "lmstudio":
            body = json.dumps({"model": name, "max_tokens": 1, "messages": [
                {"role": "user", "content": "oi"}]}).encode()
            req = urllib.request.Request(
                lmstudio_base() + "/v1/chat/completions", data=body,
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                resp.read()
        elif fonte == "gguf":
            path = Path(caminho or "")
            if not path.is_file():
                return {"status": "erro",
                        "message": "Arquivo do modelo não encontrado. "
                                   "Atualize a lista e tente de novo."}
            with path.open("rb") as fh:
                if fh.read(4) != b"GGUF":
                    return {"status": "erro",
                            "message": "Este arquivo não é um GGUF válido."}
            return {"status": "ok",
                    "message": "Arquivo GGUF válido. Abra no LM Studio/"
                               "Ollama para usar no chat."}
        else:
            body = json.dumps({"model": name, "prompt": "oi",
                               "stream": False,
                               "options": {"num_predict": 1}}).encode()
            req = urllib.request.Request(
                ollama_base() + "/api/generate", data=body,
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                resp.read()
    except Exception as exc:
        return {"status": "erro",
                "message": "O modelo não respondeu (" + type(exc).__name__ +
                           "). Como corrigir: abra o Ollama/LM Studio, "
                           "confirme que o modelo terminou de baixar e "
                           "teste de novo."}
    return {"status": "ok", "message": "Modelo respondeu. Pronto para usar."}
