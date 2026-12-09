# -*- coding: utf-8 -*-
"""Conectores gratuitos reais (sem chave paga).

RSS, Wikipedia, OpenStreetMap/Nominatim, GitHub público, Ollama local
(listar/baixar modelos), Obsidian/notas locais, projetos locais,
Docker local e Home Assistant local (se configurado). Estado real:
cada conector reporta conectado/desconectado e o motivo.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

UA = {"User-Agent": "MyraAgent/1.0 (local personal assistant)"}


def _get_json(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def rss_read(url, limit=10):
    req = urllib.request.Request(str(url), headers=UA)
    with urllib.request.urlopen(req, timeout=20) as response:
        raw = response.read(2_000_000)
    root = ET.fromstring(raw)
    items = []
    for item in root.iter("item"):
        items.append({
            "titulo": (item.findtext("title") or "").strip(),
            "link": (item.findtext("link") or "").strip(),
            "data": (item.findtext("pubDate") or "").strip(),
        })
        if len(items) >= int(limit):
            break
    if not items:  # Atom
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns)[: int(limit)]:
            link = entry.find("a:link", ns)
            items.append({
                "titulo": (entry.findtext("a:title", default="", namespaces=ns) or "").strip(),
                "link": link.get("href") if link is not None else "",
                "data": entry.findtext("a:updated", default="", namespaces=ns),
            })
    return items


def wikipedia_summary(title, lang="pt"):
    safe = urllib.parse.quote(str(title).replace(" ", "_"))
    data = _get_json(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{safe}")
    return {"titulo": data.get("title"), "resumo": data.get("extract"),
            "url": (data.get("content_urls") or {}).get("desktop", {}).get("page")}


def osm_geocode(query, limit=5):
    params = urllib.parse.urlencode({"q": query, "format": "json", "limit": int(limit)})
    data = _get_json(f"https://nominatim.openstreetmap.org/search?{params}")
    return [{"nome": d.get("display_name"), "lat": d.get("lat"), "lon": d.get("lon")}
            for d in data]


def github_public_repo(owner, repo):
    data = _get_json(f"https://api.github.com/repos/{owner}/{repo}")
    return {"nome": data.get("full_name"), "descricao": data.get("description"),
            "estrelas": data.get("stargazers_count"), "url": data.get("html_url"),
            "branch_padrao": data.get("default_branch")}


def ollama_base():
    return os.environ.get("MYRA_OLLAMA_URL", os.environ.get(
        "OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/")


def ollama_models():
    data = _get_json(ollama_base() + "/api/tags", timeout=10)
    return [{"nome": m.get("name"), "tamanho": m.get("size")}
            for m in data.get("models") or []]


def ollama_pull(model):
    """Baixa modelo gratuito da biblioteca do Ollama (streaming até o fim)."""
    body = json.dumps({"name": str(model), "stream": True}).encode()
    req = urllib.request.Request(ollama_base() + "/api/pull", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    last = {}
    with urllib.request.urlopen(req, timeout=3600) as response:
        for line in response:
            if line.strip():
                last = json.loads(line.decode("utf-8"))
    if last.get("error"):
        raise RuntimeError(str(last["error"]))
    return {"modelo": str(model), "status": last.get("status") or "concluído"}


def local_notes_search(query, vault=None, limit=10):
    root = Path(vault or os.environ.get("MYRA_OBSIDIAN_VAULT", "")).expanduser()
    if not str(root) or not root.is_dir():
        return {"status": "erro",
                "result": "vault de notas não configurado (MYRA_OBSIDIAN_VAULT)"}
    from tasks.new_features import knowledge_search
    return {"status": "ok", "results": knowledge_search(query, root, limit)}


def local_projects(root=None, limit=50):
    base = Path(root or os.environ.get("MYRA_PROJECTS_DIR", Path.home())).expanduser()
    projects = []
    if base.is_dir():
        for child in sorted(base.iterdir()):
            if child.is_dir() and (child / ".git").exists():
                projects.append({"nome": child.name, "caminho": str(child)})
            if len(projects) >= int(limit):
                break
    return projects


def docker_status():
    exe = shutil.which("docker")
    if not exe:
        return {"conectado": False, "motivo": "Docker não encontrado no PATH"}
    try:
        out = subprocess.run([exe, "ps", "--format", "{{.Names}}"],
                             capture_output=True, text=True, timeout=15)
        if out.returncode != 0:
            return {"conectado": False, "motivo": (out.stderr or "docker ps falhou")[:200]}
        return {"conectado": True,
                "containers": [l for l in out.stdout.splitlines() if l.strip()]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"conectado": False, "motivo": type(exc).__name__}


def home_assistant_status():
    url = os.environ.get("MYRA_HOME_ASSISTANT_URL", "").strip().rstrip("/")
    token = os.environ.get("MYRA_HOME_ASSISTANT_TOKEN", "").strip()
    if not url or not token:
        return {"conectado": False,
                "motivo": "configure MYRA_HOME_ASSISTANT_URL e MYRA_HOME_ASSISTANT_TOKEN"}
    req = urllib.request.Request(url + "/api/", headers={
        **UA, "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=10) as response:
        data = json.loads(response.read().decode("utf-8"))
    return {"conectado": True, "mensagem": data.get("message")}


def connectors_status():
    """Estado real de cada conector, sem fingir conexão."""
    status = {}
    try:
        status["ollama"] = {"conectado": True, "modelos": len(ollama_models())}
    except Exception as exc:
        status["ollama"] = {"conectado": False, "motivo": type(exc).__name__}
    status["docker"] = docker_status()
    try:
        status["home_assistant"] = home_assistant_status()
    except Exception as exc:
        status["home_assistant"] = {"conectado": False, "motivo": type(exc).__name__}
    status["gmail"] = {"conectado": bool(
        os.environ.get("GMAIL_USER") and os.environ.get("GMAIL_APP_PASSWORD")),
        "motivo": "requer GMAIL_USER + senha de app do usuário"}
    status["github"] = {"conectado": True,
                        "motivo": "leitura pública sem chave; escrita usa a conta do usuário"}
    status["rss"] = {"conectado": True, "motivo": "feeds públicos, sem chave"}
    status["wikipedia"] = {"conectado": True, "motivo": "API pública, sem chave"}
    status["openstreetmap"] = {"conectado": True, "motivo": "Nominatim público, sem chave"}
    status["obsidian"] = {"conectado": bool(os.environ.get("MYRA_OBSIDIAN_VAULT")),
                          "motivo": "requer MYRA_OBSIDIAN_VAULT"}
    status["google_calendar_drive"] = {
        "conectado": False,
        "motivo": "requer OAuth do usuário; fluxo ainda não configurado nesta instalação"}
    status["telegram"] = {
        "conectado": bool(os.environ.get("MYRA_TELEGRAM_BOT_TOKEN")
                          and os.environ.get("MYRA_TELEGRAM_ALLOWED_CHAT_IDS")),
        "motivo": "requer MYRA_TELEGRAM_BOT_TOKEN + MYRA_TELEGRAM_ALLOWED_CHAT_IDS do próprio usuário"}
    # Mensagem clara do que falta, pt-BR e en, para cada conector desconectado.
    setup = {
        "ollama": ("Instale/inicie o Ollama local e baixe um modelo (sem conta).",
                   "Install/start local Ollama and pull a model (no account)."),
        "gmail": ("Configure GMAIL_USER e a senha de app da sua própria conta.",
                  "Set GMAIL_USER and your own account's app password."),
        "telegram": ("Crie seu bot e configure MYRA_TELEGRAM_BOT_TOKEN e MYRA_TELEGRAM_ALLOWED_CHAT_IDS.",
                     "Create your bot and set MYRA_TELEGRAM_BOT_TOKEN and MYRA_TELEGRAM_ALLOWED_CHAT_IDS."),
        "home_assistant": ("Configure MYRA_HOME_ASSISTANT_URL e MYRA_HOME_ASSISTANT_TOKEN da sua instalação.",
                           "Set MYRA_HOME_ASSISTANT_URL and MYRA_HOME_ASSISTANT_TOKEN for your install."),
        "obsidian": ("Configure MYRA_OBSIDIAN_VAULT com a pasta das suas notas.",
                     "Set MYRA_OBSIDIAN_VAULT to your notes folder."),
        "google_calendar_drive": ("Requer OAuth da sua conta Google; fluxo ainda não configurado nesta instalação.",
                                  "Requires your Google account OAuth; flow not configured in this install yet."),
        "docker": ("Instale/inicie o Docker local (opcional).",
                   "Install/start local Docker (optional)."),
    }
    for name, (pt, en) in setup.items():
        if name in status and not status[name].get("conectado"):
            status[name]["setup_pt"] = pt
            status[name]["setup_en"] = en
    return status
