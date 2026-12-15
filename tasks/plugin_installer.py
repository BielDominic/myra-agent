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
    from tasks import connectors_free
    exe = connectors_free.docker_exe()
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



def _pip_install(pacote):
    """pip no ambiente da Myra; se sem permissão (ex.: Program Files no
    Windows), tenta --user em vez de falhar."""
    out = subprocess.run(
        [sys.executable, "-m", "pip", "install",
         "--disable-pip-version-check", pacote],
        capture_output=True, text=True, timeout=1200)
    if out.returncode != 0:
        out2 = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--user",
             "--disable-pip-version-check", pacote],
            capture_output=True, text=True, timeout=1200)
        if out2.returncode == 0:
            return out2
    return out


def _dep_estado(dep):
    """Detecção leve (sem rede longa) de uma dependência já existente."""
    tipo = dep.get("tipo")
    if tipo == "python":
        modulo = dep.get("modulo") or dep.get("pacote")
        return {"tipo": tipo, "ok": _importavel(modulo),
                "detalhe": dep.get("pacote")}
    if tipo == "ffmpeg":
        return {"tipo": tipo, "ok": bool(shutil.which("ffmpeg")),
                "detalhe": shutil.which("ffmpeg") or "ffmpeg"}
    if tipo == "ollama":
        instalado = bool(shutil.which("ollama")) or bool(
            os.environ.get("LOCALAPPDATA") and (
                Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama"
                / "ollama.exe").exists()) or Path(
                "/Applications/Ollama.app").exists()
        return {"tipo": tipo, "ok": instalado, "instalado": instalado,
                "detalhe": "Ollama detectado" if instalado else "Ollama não detectado"}
    if tipo == "docker":
        from tasks import connectors_free
        instalado = connectors_free.docker_app_instalado()
        ligado = _docker_no_ar() if instalado else False
        return {"tipo": tipo, "ok": instalado, "instalado": instalado,
                "ligado": ligado,
                "detalhe": ("Docker detectado e ligado" if ligado else
                            "Docker detectado nesta máquina (daemon desligado — Testar verifica)"
                            if instalado else "Docker não detectado")}
    if tipo == "pasta_notas":
        from tasks import connectors_free
        vault = connectors_free._vault_path()
        app = connectors_free.obsidian_app_path()
        return {"tipo": tipo, "ok": bool(str(vault) and vault.is_dir()),
                "instalado": bool(app), "app": app,
                "detalhe": (str(vault) if str(vault) and vault.is_dir() else
                            "Obsidian detectado — escolha o vault na engrenagem"
                            if app else "pasta de notas por escolher")}
    if tipo == "conta":
        faltando = []
        for campo in dep.get("campos") or []:
            if os.environ.get(campo["env"], "").strip():
                continue
            if campo["env"].startswith("MYRA_HOME_ASSISTANT"):
                try:
                    from tasks import home_assistant as _ha
                    cfg = _ha._load()
                    if cfg.get("base_url") and cfg.get("token"):
                        continue
                except Exception:
                    pass
            faltando.append(campo["id"])
        return {"tipo": tipo, "ok": not faltando, "faltando": faltando,
                "detalhe": "conta ligada" if not faltando else "conta não ligada"}
    return {"tipo": tipo, "ok": False, "detalhe": "desconhecido"}


def detectar(entry, instalado=False, ativado=False):
    """Estado real do plugin sem instalar nada: pronto / configurado /
    instalado / precisa_voce / nao_instalado. Só falta o que não existe."""
    deps = [_dep_estado(d) for d in entry.get("dependencias") or []]
    falta_conta = any(d["tipo"] == "conta" and not d["ok"] for d in deps)
    tudo_ok = all(d["ok"] for d in deps)
    if instalado and ativado and tudo_ok:
        estado = "pronto"
    elif falta_conta:
        estado = "precisa_voce"
    elif tudo_ok and deps:
        estado = "configurado"
    elif instalado:
        estado = "instalado"
    else:
        estado = "nao_instalado"
    return {"estado": estado, "instalado": bool(instalado),
            "ativado": bool(ativado), "dependencias": deps,
            "falta": [d["tipo"] for d in deps if not d["ok"]]}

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
            from tasks import connectors_free
            ligado = _docker_no_ar()
            estado = connectors_free.docker_status() if ligado else {}
            return {"ok": ligado,
                    "detalhe": (f"{len(estado.get('containers') or [])} "
                                "container(s) a correr") if ligado else "",
                    "motivo": _msg(
                        "Docker detectado nesta máquina, mas o daemon está "
                        "desligado — abra o Docker Desktop e teste de novo."
                        if connectors_free.docker_app_instalado() else
                        "Docker não detectado nesta máquina.",
                        "Docker is not running.")}
        if nome == "home-assistant":
            from tasks import connectors_free
            estado = connectors_free.home_assistant_status()
            return {"ok": bool(estado.get("conectado")),
                    "motivo": _msg(estado.get("motivo") or "não ligado",
                                   estado.get("motivo") or "not connected")}
        if nome == "notas-locais":
            from tasks import connectors_free
            vault = connectors_free._vault_path()
            ok = bool(str(vault) and vault.is_dir())
            notas = 0
            if ok:
                notas = sum(1 for _ in vault.rglob("*.md"))
            return {"ok": ok,
                    "detalhe": f"{notas} nota(s) em {vault}" if ok else "",
                    "motivo": _msg(
                        "Obsidian detectado, mas nenhum vault escolhido — "
                        "abra a engrenagem e escolha a pasta."
                        if connectors_free.obsidian_app_path() else
                        "Pasta de notas não encontrada — escolha na engrenagem.",
                        "Notes folder not found — pick it in the gear settings.")}
        if nome == "instagram-autopost":
            from tasks import connectors_free
            estado = connectors_free.instagram_status()
            return {"ok": bool(estado.get("conectado")),
                    "motivo": _msg(estado.get("motivo") or "conta não ligada",
                                   "account not connected"),
                    "precisa_usuario": not estado.get("conectado")}
        # Teste real de verdade (não só importável): chama a função
        # com um pedido pequeno e confere a resposta. Sem internet,
        # diz isso — nunca "pronto" fingido.
        from tasks import connectors_free as _cf
        sondas = {
            "rss-reader": lambda: _cf.rss_read(
                "https://hnrss.org/frontpage", limit=1),
            "wikipedia": lambda: _cf.wikipedia_summary("Lisboa"),
            "openstreetmap": lambda: _cf.osm_geocode("Lisboa"),
            "github-publico": lambda: _cf.github_public_repo(
                "BielDominic", "myra-agent"),
            "clima": lambda: _cf.clima("Lisboa"),
            "cambio": lambda: _cf.cambio("EUR", "BRL", 1),
        }
        if nome in sondas:
            try:
                resultado = sondas[nome]()
            except Exception as exc:
                return {"ok": False, "motivo": _msg(
                    "Não consegui testar agora (sem internet ou serviço "
                    f"fora do ar): {type(exc).__name__}.",
                    "Could not test now (offline or service down).")}
            ok = bool(resultado) and not (
                isinstance(resultado, dict)
                and resultado.get("status") == "erro")
            return {"ok": ok,
                    "detalhe": "respondeu ao teste real" if ok else "",
                    "motivo": _msg("O serviço respondeu vazio/erro no teste.",
                                   "Service returned empty/error on test.")}
        if nome == "youtube-transcricao":
            faltam = [m for m in ("youtube_transcript_api", "yt_dlp")
                      if importlib.util.find_spec(m) is None]
            return {"ok": not faltam,
                    "detalhe": "bibliotecas prontas" if not faltam else "",
                    "motivo": _msg(
                        "Falta instalar: " + ", ".join(faltam) +
                        " — use Instalar no cartão.",
                        "Missing libraries — use Install on the card.")}
        if nome in ("monitor-precos", "monitor-voos"):
            monitores = _cf.monitor_list()
            return {"ok": True,
                    "detalhe": f"{len(monitores)} monitor(es) guardado(s)"}
        # Restantes: entrypoint importável e chamável.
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
        out = _pip_install(pacote)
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
        out = _pip_install("imageio-ffmpeg")
        importlib.invalidate_caches()
        if out.returncode == 0:
            try:
                import imageio_ffmpeg
                exe = imageio_ffmpeg.get_ffmpeg_exe()
                nome_exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
                candidatos = [Path(sys.executable).parent]
                base = os.environ.get("LOCALAPPDATA", "").strip()
                candidatos.append((Path(base) / "Myra" / "bin") if base
                                  else Path.home() / ".local" / "share" / "myra" / "bin")
                for pasta in candidatos:
                    try:
                        pasta.mkdir(parents=True, exist_ok=True)
                        destino = pasta / nome_exe
                        if not destino.exists():
                            shutil.copy(exe, destino)
                            destino.chmod(0o755)
                        if str(pasta) not in os.environ.get("PATH", ""):
                            os.environ["PATH"] = str(pasta) + os.pathsep + os.environ.get("PATH", "")
                        break
                    except OSError:
                        continue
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
        if not destino.parent.is_dir():
            destino = Path.home() / "Myra Notas"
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
        if os.environ.get("MYRA_HOME_ASSISTANT_URL") and os.environ.get("MYRA_HOME_ASSISTANT_TOKEN"):
            try:
                from tasks import home_assistant as _ha
                _ha.configure(os.environ["MYRA_HOME_ASSISTANT_URL"],
                              os.environ["MYRA_HOME_ASSISTANT_TOKEN"])
            except Exception:
                pass
        _passo(job, hub, task_id, "Conta ligada.", "Account connected.", "ok")
        return
    raise _FalhaInstalacao(f"Dependência desconhecida: {tipo}",
                           f"Unknown dependency: {tipo}")


def _rollback(entry, instalados_agora, ja_estava_instalado, estava_ativado=False):
    """Desfaz a instalação que falhou: nada fica meio-instalado."""
    try:
        if ja_estava_instalado:
            new_features.set_plugin_enabled(
                entry["name"], bool(estava_ativado), entry.get("scopes") or [])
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
    _existente = next((p for p in new_features.list_plugins()
                       if p["name"] == entry["name"]), None)
    ja_instalado = _existente is not None
    estava_ativado = bool(_existente and _existente.get("enabled"))
    try:
        if (ja_instalado and estava_ativado and healthcheck(entry).get("ok")
                and all(d["ok"] for d in detectar(entry)["dependencias"])):
            job["estado"] = "pronto"
            job["ja_estava_pronto"] = True
            job["passo_atual"] = _msg(
                f"{entry['title']} já estava instalado, configurado e testado — nada foi reinstalado.",
                f"{entry['title']} was already installed, configured and tested — nothing was reinstalled.")
            job["terminado_em"] = time.time()
            return {k: v for k, v in job.items() if k != "config"}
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
        _rollback(entry, instalados_agora, ja_instalado, estava_ativado)
        job["estado"] = "precisa_voce" if falha.precisa_usuario else "falhou"
        job["erro"] = _msg(falha.pt, falha.en)
        job["acao"] = falha.acao or {"tipo": "tentar_de_novo"}
        job["rollback"] = True
        if hub is not None and task_id:
            hub.atualizar(task_id, fase="falhou", tipo="falhou",
                          erro=falha.pt)
    except Exception as exc:  # erro inesperado: claro + rollback
        _rollback(entry, instalados_agora, ja_instalado, estava_ativado)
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
