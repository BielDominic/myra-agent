# -*- coding: utf-8 -*-
"""Instalação de plugins com um clique, para qualquer pessoa.

Um clique faz tudo, sem terminal e sem passos manuais:

1. detecta o que falta (pacotes Python, Ollama, Docker, ffmpeg, modelo,
   pasta de notas, conta do usuário...);
2. baixa e configura automaticamente o que é possível baixar/configurar
   (pip no ambiente da Myra, ``ollama pull``, iniciar Docker/Ollama quando
   já instalados, criar a pasta de notas, winget/brew quando disponíveis);
3. quando algo exige a pessoa (ex.: ligar a conta do Instagram, instalar
   o Docker Desktop pela primeira vez), explica em linguagem simples e
   oferece o botão certo — nunca um comando de terminal;
4. testa de verdade no fim (healthcheck real do plugin) e só marca
   "pronto" quando o teste passa;
5. se falhar, mostra o erro em linguagem simples, com "Corrigir e tentar
   de novo" e desfaz o que foi feito (rollback: plugin desativado/
   removido e pacotes recém-instalados desinstalados).

O progresso é publicado como tarefa na fonte única de execução
(tasks.execution), então o widget acompanha passo a passo.
"""
from __future__ import annotations

import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from pathlib import Path

from tasks import new_features

JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()


def _msg(pt, en):
    return {"pt": pt, "en": en}


# ------------------------------------------------------------------ deps
def _pip_instalados() -> set[str]:
    try:
        out = subprocess.run(
            [sys.executable, "-m", "pip", "list", "--format=json"],
            capture_output=True, text=True, timeout=60)
        return {p["name"].lower() for p in json.loads(out.stdout or "[]")}
    except Exception:
        return set()


def _importavel(modulo: str) -> bool:
    try:
        importlib.import_module(modulo)
        return True
    except Exception:
        return False


def _ollama_base() -> str:
    return os.environ.get("MYRA_OLLAMA_URL", os.environ.get(
        "OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/")


def _ollama_no_ar() -> bool:
    try:
        with urllib.request.urlopen(_ollama_base() + "/api/tags",
                                    timeout=4) as resp:
            return resp.status == 200
    except Exception:
        return False


def _docker_no_ar() -> bool:
    exe = shutil.which("docker")
    if not exe:
        return False
    try:
        out = subprocess.run([exe, "info"], capture_output=True,
                             text=True, timeout=15)
        return out.returncode == 0
    except Exception:
        return False


def _tentar_iniciar_app(nome_app: str, comando_windows=None) -> bool:
    """Inicia um app já instalado (Docker Desktop/Ollama) sem terminal."""
    sistema = platform.system()
    try:
        if sistema == "Darwin":
            subprocess.Popen(["open", "-a", nome_app],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            return True
        if sistema == "Windows" and comando_windows:
            subprocess.Popen(comando_windows, shell=True,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            return True
        if sistema == "Linux":
            exe = shutil.which(nome_app.lower())
            if exe:
                subprocess.Popen([exe], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return True
    except Exception:
        pass
    return False


def _instalar_app_sistema(pacote_winget, pacote_brew) -> bool:
    """Instala app do sistema pelo gerenciador disponível (sem terminal
    para a pessoa: é a Myra que chama, em segundo plano)."""
    sistema = platform.system()
    try:
        if sistema == "Windows" and shutil.which("winget") and pacote_winget:
            out = subprocess.run(
                ["winget", "install", "--id", pacote_winget, "-e",
                 "--accept-source-agreements", "--accept-package-agreements",
                 "--silent"],
                capture_output=True, text=True, timeout=1800)
            return out.returncode == 0
        if sistema == "Darwin" and shutil.which("brew") and pacote_brew:
            out = subprocess.run(
                ["brew", "install", "--cask", pacote_brew],
                capture_output=True, text=True, timeout=1800)
            return out.returncode == 0
    except Exception:
        pass
    return False


def _esperar(condicao, segundos=90, intervalo=3) -> bool:
    fim = time.time() + segundos
    while time.time() < fim:
        if condicao():
            return True
        time.sleep(intervalo)
    return condicao()


# ------------------------------------------------------------- healthcheck
def healthcheck(entry: dict) -> dict:
    """Teste real do plugin. Só 'pronto' quando isto passa."""
    nome = entry["name"]
    try:
        if nome == "ollama-modelos":
            if not _ollama_no_ar():
                return {"ok": False, "motivo": _msg(
                    "O Ollama não respondeu.", "Ollama did not respond.")}
            from tasks import connectors_free
            modelos = connectors_free.ollama_models()
            if not modelos:
                return {"ok": False, "motivo": _msg(
                    "Nenhum modelo baixado ainda.",
                    "No model downloaded yet.")}
            return {"ok": True, "detalhe": f"{len(modelos)} modelo(s)"}
        if nome == "docker-local":
            return {"ok": _docker_no_ar(), "motivo": _msg(
                "O Docker não está ligado.", "Docker is not running.")}
        if nome == "home-assistant":
            from tasks import connectors_free
            estado = connectors_free.home_assistant_status()
            return {"ok": bool(estado.get("conectado")),
                    "motivo": _msg(estado.get("motivo") or "não ligado",
                                   estado.get("motivo") or "not connected")}
        if nome == "notas-locais":
            vault = os.environ.get("MYRA_OBSIDIAN_VAULT", "")
            return {"ok": bool(vault and Path(vault).is_dir()),
                    "motivo": _msg("Pasta de notas não encontrada.",
                                   "Notes folder not found.")}
        if nome == "instagram-autopost":
            from tasks import connectors_free
            estado = connectors_free.instagram_status()
            return {"ok": bool(estado.get("conectado")),
                    "motivo": _msg(estado.get("motivo") or "conta não ligada",
                                   "account not connected"),
                    "precisa_usuario": not estado.get("conectado")}
        # Plugins de leitura/mídia/monitores: entrypoint importável e
        # chamável é o teste (não depende de internet para dizer pronto).
        modulo, _, funcao = entry["entrypoint"].partition(":")
        fn = getattr(importlib.import_module(modulo), funcao, None)
        if not callable(fn):
            return {"ok": False, "motivo": _msg(
                "A função do plugin não foi encontrada.",
                "Plugin function not found.")}
        if nome == "video-foto" and not shutil.which("ffmpeg"):
            return {"ok": False, "motivo": _msg(
                "Falta o ffmpeg para vídeo (foto já funciona).",
                "ffmpeg is missing for video (photos already work).")}
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "motivo": _msg(
            f"O teste falhou: {type(exc).__name__}.",
            f"The test failed: {type(exc).__name__}.")}


# ------------------------------------------------------------- instalação
class _FalhaInstalacao(Exception):
    def __init__(self, pt, en, precisa_usuario=False, acao=None):
        super().__init__(pt)
        self.pt, self.en = pt, en
        self.precisa_usuario = precisa_usuario
        self.acao = acao  # {"tipo": "abrir_url"|"configurar", ...}


def _passo(job, hub, task_id, texto_pt, texto_en, estado="executando"):
    job["passos"].append({"texto": _msg(texto_pt, texto_en),
                          "estado": estado, "ts": time.time()})
    job["passo_atual"] = _msg(texto_pt, texto_en)
    if hub is not None and task_id:
        hub.atualizar(task_id, fase="executando", tipo="passo",
                      detalhe=texto_pt, ferramenta=texto_pt,
                      passo_num=len(job["passos"]),
                      passo_total=job.get("total_passos") or 0)


def _resolver_dependencia(dep, job, hub, task_id, instalados_agora):
    tipo = dep.get("tipo")
    if tipo == "python":
        pacote, modulo = dep["pacote"], dep.get("modulo") or dep["pacote"]
        if _importavel(modulo):
            _passo(job, hub, task_id, f"{pacote} já está aqui.",
                   f"{pacote} is already here.", "ok")
            return
        _passo(job, hub, task_id, f"Baixando {pacote}…",
               f"Downloading {pacote}…")
        antes = _pip_instalados()
        out = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
             pacote],
            capture_output=True, text=True, timeout=1200)
        importlib.invalidate_caches()
        if out.returncode != 0 or not _importavel(modulo):
            raise _FalhaInstalacao(
                f"Não consegui baixar {pacote}. Verifique a internet e tente de novo.",
                f"Could not download {pacote}. Check your connection and retry.")
        instalados_agora.extend(sorted(_pip_instalados() - antes))
        _passo(job, hub, task_id, f"{pacote} instalado.",
               f"{pacote} installed.", "ok")
        return
    if tipo == "ollama":
        if _ollama_no_ar():
            _passo(job, hub, task_id, "Ollama ligado.", "Ollama is running.", "ok")
        else:
            if not shutil.which("ollama"):
                _passo(job, hub, task_id, "Baixando o Ollama…",
                       "Downloading Ollama…")
                if not _instalar_app_sistema("Ollama.Ollama", "ollama"):
                    raise _FalhaInstalacao(
                        "Não consegui instalar o Ollama sozinha neste computador. "
                        "Toque em corrigir para abrir a página oficial, instale com "
                        "um clique e depois toque em tentar de novo.",
                        "I could not install Ollama automatically here. Tap fix "
                        "to open the official page, install with one click, then retry.",
                        precisa_usuario=True,
                        acao={"tipo": "abrir_url", "url": "https://ollama.com/download"})
            _passo(job, hub, task_id, "Ligando o Ollama…", "Starting Ollama…")
            _tentar_iniciar_app("Ollama", "start ollama serve")
            if not _esperar(_ollama_no_ar, 60):
                raise _FalhaInstalacao(
                    "O Ollama foi instalado mas não ligou. Abra o app Ollama uma "
                    "vez e toque em tentar de novo.",
                    "Ollama is installed but did not start. Open the Ollama app "
                    "once and retry.", precisa_usuario=True)
        modelo = dep.get("modelo")
        if modelo:
            from tasks import connectors_free
            nomes = [m["nome"] for m in connectors_free.ollama_models()]
            if not any(n == modelo or n.startswith(modelo.split(":")[0])
                       for n in nomes):
                _passo(job, hub, task_id,
                       f"Baixando o modelo {modelo} (pode levar minutos)…",
                       f"Downloading model {modelo} (may take minutes)…")
                connectors_free.ollama_pull(modelo)
            _passo(job, hub, task_id, "Modelo pronto.", "Model ready.", "ok")
        return
    if tipo == "docker":
        if _docker_no_ar():
            _passo(job, hub, task_id, "Docker ligado.", "Docker is running.", "ok")
            return
        if not shutil.which("docker"):
            _passo(job, hub, task_id, "Baixando o Docker…",
                   "Downloading Docker…")
            if not _instalar_app_sistema("Docker.DockerDesktop", "docker"):
                raise _FalhaInstalacao(
                    "Não consegui instalar o Docker sozinha. Toque em corrigir "
                    "para abrir a página oficial, instale com um clique e tente "
                    "de novo.", "I could not install Docker automatically. Tap "
                    "fix to open the official page, install, then retry.",
                    precisa_usuario=True,
                    acao={"tipo": "abrir_url",
                          "url": "https://www.docker.com/products/docker-desktop/"})
        _passo(job, hub, task_id, "Ligando o Docker…", "Starting Docker…")
        _tentar_iniciar_app("Docker", "start \"\" \"%ProgramFiles%\\Docker\\Docker\\Docker Desktop.exe\"")
        if not _esperar(_docker_no_ar, 180, 5):
            raise _FalhaInstalacao(
                "O Docker está instalado mas ainda não ligou. Abra o Docker "
                "Desktop uma vez (aceite o que ele pedir) e tente de novo.",
                "Docker is installed but not running yet. Open Docker Desktop "
                "once and retry.", precisa_usuario=True)
        _passo(job, hub, task_id, "Docker ligado.", "Docker is running.", "ok")
        return
    if tipo == "ffmpeg":
        if shutil.which("ffmpeg"):
            _passo(job, hub, task_id, "ffmpeg já está aqui.",
                   "ffmpeg is already here.", "ok")
            return
        _passo(job, hub, task_id, "Baixando o ffmpeg (vídeo)…",
               "Downloading ffmpeg (video)…")
        # imageio-ffmpeg traz um binário pronto via pip: sem terminal.
        antes = _pip_instalados()
        out = subprocess.run(
            [sys.executable, "-m", "pip", "install", "imageio-ffmpeg"],
            capture_output=True, text=True, timeout=600)
        importlib.invalidate_caches()
        if out.returncode == 0:
            try:
                import imageio_ffmpeg
                exe = imageio_ffmpeg.get_ffmpeg_exe()
                pasta = Path(sys.executable).parent
                destino = pasta / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
                if not destino.exists():
                    shutil.copy(exe, destino)
                    destino.chmod(0o755)
                os.environ["PATH"] = str(pasta) + os.pathsep + os.environ["PATH"]
            except Exception:
                pass
        if not shutil.which("ffmpeg"):
            raise _FalhaInstalacao(
                "Não consegui preparar o vídeo (ffmpeg). As fotos já funcionam; "
                "toque em tentar de novo para o vídeo.",
                "Could not set up video (ffmpeg). Photos already work; retry "
                "for video.")
        instalados_agora.extend(sorted(_pip_instalados() - antes))
        _passo(job, hub, task_id, "Vídeo pronto.", "Video ready.", "ok")
        return
    if tipo == "pasta_notas":
        vault = os.environ.get("MYRA_OBSIDIAN_VAULT", "").strip()
        if vault and Path(vault).is_dir():
            _passo(job, hub, task_id, "Pasta de notas encontrada.",
                   "Notes folder found.", "ok")
            return
        destino = Path.home() / "Documents" / "Myra Notas"
        destino.mkdir(parents=True, exist_ok=True)
        os.environ["MYRA_OBSIDIAN_VAULT"] = str(destino)
        try:
            from tasks import user_data
            user_data.save_settings({"obsidian_vault": str(destino)})
        except Exception:
            pass
        _passo(job, hub, task_id,
               f"Criei a sua pasta de notas em {destino}.",
               f"Created your notes folder at {destino}.", "ok")
        return
    if tipo == "conta":
        # Conta do usuário: nunca inventamos credencial. Configura o que
        # a pessoa colou no formulário do plugin, ou pede em linguagem
        # simples com o botão certo.
        config = job.get("config") or {}
        for campo in dep.get("campos") or []:
            valor = str(config.get(campo["id"]) or "").strip()
            if valor:
                os.environ[campo["env"]] = valor
        faltando = [c for c in dep.get("campos") or []
                    if not os.environ.get(c["env"], "").strip()]
        if faltando:
            raise _FalhaInstalacao(
                dep["instrucao_pt"], dep["instrucao_en"],
                precisa_usuario=True,
                acao={"tipo": "configurar",
                      "campos": [c["id"] for c in faltando],
                      "url": dep.get("url")})
        _passo(job, hub, task_id, "Conta ligada.", "Account connected.", "ok")
        return
    raise _FalhaInstalacao(f"Dependência desconhecida: {tipo}",
                           f"Unknown dependency: {tipo}")


def _rollback(entry, instalados_agora, ja_estava_instalado):
    """Desfaz a instalação que falhou: nada fica meio-instalado."""
    try:
        if ja_estava_instalado:
            new_features.set_plugin_enabled(
                entry["name"], False, entry.get("scopes") or [])
        else:
            conn = new_features._connect()
            try:
                conn.execute("DELETE FROM plugins WHERE name=?",
                             (entry["name"],))
                conn.commit()
            finally:
                conn.close()
    except Exception:
        pass
    if instalados_agora:
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "uninstall", "-y",
                 *instalados_agora],
                capture_output=True, text=True, timeout=600)
        except Exception:
            pass


def instalar(entry, granted_scopes, config=None, hub=None,
             origem="widget") -> dict:
    """Instala com um clique (síncrono; ver instalar_async p/ a interface)."""
    job_id = "plugin-" + uuid.uuid4().hex[:10]
    deps = entry.get("dependencias") or []
    job = {"id": job_id, "plugin": entry["name"], "estado": "instalando",
           "passos": [], "passo_atual": None, "erro": None, "acao": None,
           "config": config or {}, "total_passos": len(deps) + 2,
           "criado_em": time.time(), "terminado_em": None}
    with _JOBS_LOCK:
        JOBS[job_id] = job
    task_id = None
    if hub is not None:
        task = hub.registrar(f"Instalar plugin: {entry['title']}",
                             origem=origem, passo_total=job["total_passos"])
        task_id = task["task_id"]
        job["task_id"] = task_id
    instalados_agora: list[str] = []
    ja_instalado = any(p["name"] == entry["name"]
                       for p in new_features.list_plugins())
    try:
        if not set(entry.get("scopes") or []).issubset(set(granted_scopes or [])):
            raise _FalhaInstalacao(
                "Faltou confirmar as permissões do plugin.",
                "Plugin permissions were not confirmed.")
        for dep in deps:
            _resolver_dependencia(dep, job, hub, task_id, instalados_agora)
        _passo(job, hub, task_id, "Ativando o plugin…", "Enabling the plugin…")
        from tasks import plugin_library
        manifest = dict(entry)
        manifest["sha256"] = plugin_library.manifest_hash(entry)
        new_features.register_plugin(manifest)
        new_features.set_plugin_enabled(entry["name"], True, granted_scopes)
        _passo(job, hub, task_id, "Testando se funciona de verdade…",
               "Testing that it really works…")
        teste = healthcheck(entry)
        if not teste.get("ok"):
            motivo = teste.get("motivo") or _msg("O teste falhou.",
                                                 "The test failed.")
            raise _FalhaInstalacao(
                motivo["pt"], motivo["en"],
                precisa_usuario=bool(teste.get("precisa_usuario")),
                acao={"tipo": "configurar"} if teste.get("precisa_usuario")
                else {"tipo": "tentar_de_novo"})
        job["estado"] = "pronto"
        job["passo_atual"] = _msg(f"{entry['title']} pronto e testado.",
                                  f"{entry['title']} ready and tested.")
        new_features.notify("Plugin pronto", entry["title"])
        if hub is not None and task_id:
            hub.atualizar(task_id, fase="concluida", tipo="concluida",
                          resultado=job["passo_atual"]["pt"],
                          passo_num=job["total_passos"])
    except _FalhaInstalacao as falha:
        _rollback(entry, instalados_agora, ja_instalado)
        job["estado"] = "precisa_voce" if falha.precisa_usuario else "falhou"
        job["erro"] = _msg(falha.pt, falha.en)
        job["acao"] = falha.acao or {"tipo": "tentar_de_novo"}
        job["rollback"] = True
        if hub is not None and task_id:
            hub.atualizar(task_id, fase="falhou", tipo="falhou",
                          erro=falha.pt)
    except Exception as exc:  # erro inesperado: claro + rollback
        _rollback(entry, instalados_agora, ja_instalado)
        job["estado"] = "falhou"
        job["erro"] = _msg(
            f"Algo deu errado ({type(exc).__name__}). Desfiz a instalação; "
            "toque em tentar de novo.",
            f"Something went wrong ({type(exc).__name__}). I undid the "
            "install; tap retry.")
        job["acao"] = {"tipo": "tentar_de_novo"}
        job["rollback"] = True
        if hub is not None and task_id:
            hub.atualizar(task_id, fase="falhou", tipo="falhou",
                          erro=job["erro"]["pt"])
    job["terminado_em"] = time.time()
    return {k: v for k, v in job.items() if k != "config"}


def instalar_async(entry, granted_scopes, config=None, hub=None,
                   origem="widget") -> dict:
    """Dispara a instalação em segundo plano e devolve o job na hora."""
    # Reserva o job para a interface acompanhar desde o primeiro instante.
    placeholder = {"id": "plugin-" + uuid.uuid4().hex[:10],
                   "plugin": entry["name"], "estado": "instalando",
                   "passos": [], "passo_atual": _msg("Começando…",
                                                     "Starting…"),
                   "erro": None, "acao": None}
    with _JOBS_LOCK:
        JOBS[placeholder["id"]] = placeholder

    def _rodar():
        resultado = instalar(entry, granted_scopes, config, hub, origem)
        with _JOBS_LOCK:
            JOBS[placeholder["id"]] = {**resultado, "id": placeholder["id"]}

    threading.Thread(target=_rodar, name="myra-plugin-install",
                     daemon=True).start()
    return placeholder


def job_status(job_id) -> dict | None:
    with _JOBS_LOCK:
        job = JOBS.get(str(job_id))
        return {k: v for k, v in job.items() if k != "config"} if job else None
