# -*- coding: utf-8 -*-
"""Conectores gratuitos reais (sem chave paga).

RSS, Wikipedia, OpenStreetMap/Nominatim, GitHub público, Ollama local
(listar/baixar modelos), Obsidian/notas locais, projetos locais,
Docker local e Home Assistant local (se configurado). Estado real:
cada conector reporta conectado/desconectado e o motivo.
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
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
        return json.loads(response.read(2_000_000).decode("utf-8"))


def _url_publica_https(url):
    """Anti-SSRF: só https público; bloqueia loopback/privado/link-local
    (inclui metadata 169.254.169.254) após resolução DNS."""
    p = urllib.parse.urlparse(str(url or ""))
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        raise ValueError("URL deve ser https pública")
    try:
        infos = socket.getaddrinfo(p.hostname, 443, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        raise ValueError("host não resolve") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local \
                or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise ValueError("URL aponta para rede interna (bloqueado)")
    return p.geturl()


class _RedirectSeguro(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _url_publica_https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def rss_read(url, limit=10):
    url = _url_publica_https(url)
    req = urllib.request.Request(url, headers=UA)
    opener = urllib.request.build_opener(_RedirectSeguro)
    with opener.open(req, timeout=15) as response:
        raw = response.read(2_000_000)
    if b"<!DOCTYPE" in raw[:4096] or b"<!ENTITY" in raw[:8192]:
        raise ValueError("feed com entidades XML recusado")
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


def _home() -> Path:
    try:
        return Path.home()
    except Exception:
        return Path(os.environ.get("USERPROFILE") or os.environ.get("HOME")
                    or ".")


def obsidian_app_path():
    """Obsidian já instalado na máquina, mesmo fora do PATH."""
    exe = shutil.which("obsidian")
    if exe:
        return exe
    candidatos = []
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        candidatos.append(Path(local) / "Programs" / "Obsidian" / "Obsidian.exe")
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(var, "").strip()
        if base:
            candidatos.append(Path(base) / "Obsidian" / "Obsidian.exe")
    candidatos += [Path("/Applications/Obsidian.app"),
                   _home() / "Applications" / "Obsidian.app"]
    for c in candidatos:
        if c.exists():
            return str(c)
    return ""


def obsidian_vaults() -> list:
    """Vaults que o próprio Obsidian conhece (obsidian.json dele)."""
    bases = []
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        bases.append(Path(appdata) / "obsidian" / "obsidian.json")
    bases += [_home() / "Library" / "Application Support" / "obsidian"
              / "obsidian.json",
              _home() / ".config" / "obsidian" / "obsidian.json"]
    vaults = []
    for base in bases:
        try:
            dados = json.loads(base.read_text(encoding="utf-8"))
        except Exception:
            continue
        for info in (dados.get("vaults") or {}).values():
            caminho = str((info or {}).get("path") or "")
            if caminho and Path(caminho).is_dir() and caminho not in vaults:
                vaults.append(caminho)
    return vaults


def _vault_path(vault=None):
    if vault:
        return Path(vault).expanduser()
    env = os.environ.get("MYRA_OBSIDIAN_VAULT", "").strip()
    if env:
        return Path(env).expanduser()
    try:
        from tasks import user_data
        saved = str(user_data.load_settings().get("obsidian_vault") or "").strip()
        if saved:
            return Path(saved).expanduser()
    except Exception:
        pass
    # Reconhecimento automático: vault já existente no Obsidian da
    # máquina entra sozinho (e fica guardado até o utilizador mudar).
    detectados = obsidian_vaults()
    if detectados:
        try:
            from tasks import user_data
            user_data.save_settings({"obsidian_vault": detectados[0]})
        except Exception:
            pass
        os.environ["MYRA_OBSIDIAN_VAULT"] = detectados[0]
        return Path(detectados[0])
    return Path("")


def docker_exe() -> str:
    """Docker CLI mesmo fora do PATH (Docker Desktop no Windows/Mac)."""
    configurado = os.environ.get("MYRA_DOCKER_PATH", "").strip()
    if configurado and Path(configurado).exists():
        return configurado
    exe = shutil.which("docker")
    if exe:
        return exe
    candidatos = []
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(var, "").strip()
        if base:
            candidatos.append(Path(base) / "Docker" / "Docker" / "resources"
                              / "bin" / "docker.exe")
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        candidatos.append(Path(local) / "Programs" / "Docker" / "resources"
                          / "bin" / "docker.exe")
    candidatos += [Path("/usr/local/bin/docker"),
                   Path("/opt/homebrew/bin/docker"),
                   _home() / ".docker" / "bin" / "docker"]
    for c in candidatos:
        if c.exists():
            return str(c)
    return ""


def docker_app_instalado() -> bool:
    if docker_exe():
        return True
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(var, "").strip()
        if base and (Path(base) / "Docker" / "Docker"
                     / "Docker Desktop.exe").exists():
            return True
    return Path("/Applications/Docker.app").exists()


def local_notes_search(query, vault=None, limit=10):
    root = _vault_path(vault)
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
    exe = docker_exe()
    if not exe:
        return {"conectado": False, "instalado": docker_app_instalado(),
                "motivo": "Docker Desktop detectado mas CLI não encontrada"
                if docker_app_instalado() else "Docker não detectado nesta máquina"}
    try:
        out = subprocess.run([exe, "ps", "--format", "{{.Names}}"],
                             capture_output=True, text=True, timeout=15)
        if out.returncode != 0:
            return {"conectado": False, "motivo": (out.stderr or "docker ps falhou")[:200]}
        return {"conectado": True, "instalado": True,
                "containers": [l for l in out.stdout.splitlines() if l.strip()]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"conectado": False, "motivo": type(exc).__name__}


def home_assistant_status():
    url = os.environ.get("MYRA_HOME_ASSISTANT_URL", "").strip().rstrip("/")
    token = os.environ.get("MYRA_HOME_ASSISTANT_TOKEN", "").strip()
    if not url or not token:
        try:
            from tasks import home_assistant as _ha
            cfg = _ha._load()
            url = url or str(cfg.get("base_url") or "").rstrip("/")
            token = token or str(cfg.get("token") or "")
        except Exception:
            pass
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
    try:
        from tasks import gmail_account as _gmail
        _g = _gmail.status()
        status["gmail"] = {"conectado": _g["connected"],
                           "motivo": ("conta ligada em Integrações"
                                      if _g["connected"] else
                                      "ligue em Integrações: e-mail + "
                                      "senha de app (passos guiados)")}
    except Exception:
        status["gmail"] = {"conectado": False,
                           "motivo": "ligue em Integrações (passos guiados)"}
    try:
        from tasks import github_account as _github
        _gh = _github.status()
        status["github"] = {
            "conectado": _gh["connected"],
            "login": _gh.get("login"),
            "motivo": (f"conta @{_gh['login']} ligada; repositórios em "
                       "Integrações" if _gh["connected"] else
                       "conta não ligada: em Integrações, crie um token "
                       "(repo + read:user) e cole — a leitura pública de "
                       "repos continua sem conta")}
    except Exception:
        status["github"] = {"conectado": False,
                            "motivo": "ligue a conta em Integrações"}
    status["rss"] = {"conectado": True, "motivo": "feeds públicos, sem chave"}
    status["wikipedia"] = {"conectado": True, "motivo": "API pública, sem chave"}
    status["openstreetmap"] = {"conectado": True, "motivo": "Nominatim público, sem chave"}
    status["obsidian"] = {"conectado": _vault_path().is_dir(),
                          "motivo": "requer MYRA_OBSIDIAN_VAULT"}
    try:
        from tasks import google_calendar as _gc
        _g = _gc.status()
        status["google_calendar_drive"] = {
            "conectado": _g["conectado"],
            "conta": _g.get("conta", ""),
            "motivo": _g["motivo"]}
    except Exception as exc:
        status["google_calendar_drive"] = {
            "conectado": False, "motivo": type(exc).__name__}
    try:
        from tasks import telegram_setup as _tg
        _t = _tg.status()
        status["telegram"] = {
            "conectado": bool(_t.get("configurado") and _t.get("pareado")),
            "motivo": ("bot ligado e pareado com a sua conta"
                       if _t.get("pareado") else
                       "em Integrações: crie o bot no BotFather, cole o "
                       "token e envie o código de pareamento ao bot")}
    except Exception:
        status["telegram"] = {"conectado": False,
                              "motivo": "ligue em Integrações (passos guiados)"}
    # Mensagem clara do que falta, pt-BR e en, para cada conector desconectado.
    setup = {
        "ollama": ("Instale/inicie o Ollama local e baixe um modelo (sem conta).",
                   "Install/start local Ollama and pull a model (no account)."),
        "gmail": ("Em Integrações: crie uma senha de app do Google, cole e-mail + senha de app e toque em Conectar.",
                  "In Integrations: create a Google app password, paste email + app password and tap Connect."),
        "github": ("Em Integrações: crie um token GitHub (repo + read:user pelo link guiado), cole e toque em Conectar para ver os seus repositórios.",
                   "In Integrations: create a GitHub token (repo + read:user via the guided link), paste it and tap Connect to see your repositories."),
        "telegram": ("Em Integrações: crie o bot no @BotFather, cole o token e envie o código de pareamento ao bot.",
                     "In Integrations: create the bot with @BotFather, paste the token and send the pairing code to the bot."),
        "home_assistant": ("Configure MYRA_HOME_ASSISTANT_URL e MYRA_HOME_ASSISTANT_TOKEN da sua instalação.",
                           "Set MYRA_HOME_ASSISTANT_URL and MYRA_HOME_ASSISTANT_TOKEN for your install."),
        "obsidian": ("Configure MYRA_OBSIDIAN_VAULT com a pasta das suas notas.",
                     "Set MYRA_OBSIDIAN_VAULT to your notes folder."),
        "google_calendar_drive": ("Toque em Conectar Google Calendar (Agenda ou Resumo diário) e entre com a sua própria conta Google; os eventos sincronizam para a Agenda da Myra.",
                                  "Tap Connect Google Calendar (Agenda or Daily summary) and sign in with your own Google account; events sync into Myra's Agenda."),
        "docker": ("Instale/inicie o Docker local (opcional).",
                   "Install/start local Docker (optional)."),
    }
    for name, (pt, en) in setup.items():
        if name in status and not status[name].get("conectado"):
            status[name]["setup_pt"] = pt
            status[name]["setup_en"] = en
    return status


# ------------------------------------------------- plugins de um clique
def youtube_transcript(url_ou_id, lang="pt"):
    """Transcrição real de vídeo do YouTube (sem chave).

    Usa youtube-transcript-api quando instalado; o instalador de plugins
    baixa a dependência automaticamente.
    """
    texto = str(url_ou_id or "").strip()
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{6,})", texto)
    video_id = m.group(1) if m else texto
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,}", video_id):
        raise ValueError("informe o link ou o código do vídeo do YouTube")
    from youtube_transcript_api import YouTubeTranscriptApi
    api = YouTubeTranscriptApi()
    try:
        fetched = api.fetch(video_id, languages=[lang, "pt-BR", "pt", "en"])
    except Exception:
        fetched = api.fetch(video_id)
    trechos = []
    for item in fetched:
        trechos.append({
            "inicio": getattr(item, "start", None),
            "texto": getattr(item, "text", str(item)),
        })
    return {"video_id": video_id, "trechos": trechos,
            "texto": " ".join(t["texto"] for t in trechos)}


def media_process(caminho, acao="miniatura", largura=640):
    """Foto/vídeo local: miniatura/redimensionar/converter (Pillow/ffmpeg)."""
    origem = Path(str(caminho)).expanduser()
    if not origem.is_file():
        raise ValueError("arquivo não encontrado")
    destino_dir = origem.parent / "myra-media"
    destino_dir.mkdir(exist_ok=True)
    if origem.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".avi"}:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg não instalado (o instalador do plugin cuida disso)")
        if acao == "miniatura":
            destino = destino_dir / (origem.stem + "-capa.jpg")
            cmd = [ffmpeg, "-y", "-i", str(origem), "-frames:v", "1", str(destino)]
        else:
            destino = destino_dir / (origem.stem + "-convertido.mp4")
            cmd = [ffmpeg, "-y", "-i", str(origem), "-vf",
                   f"scale={int(largura)}:-2", str(destino)]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if out.returncode != 0 or not destino.is_file():
            raise RuntimeError("ffmpeg falhou: " + (out.stderr or "")[-300:])
        return {"arquivo": str(destino), "acao": acao}
    from PIL import Image
    with Image.open(origem) as img:
        img = img.convert("RGB")
        if acao in ("miniatura", "redimensionar"):
            img.thumbnail((int(largura), int(largura)))
        destino = destino_dir / (origem.stem + f"-{acao}.jpg")
        img.save(destino, "JPEG", quality=88)
    return {"arquivo": str(destino), "acao": acao,
            "largura": img.width, "altura": img.height}


_PRECO_RE = re.compile(
    r"(?:R\$|US\$|€|£|\$)\s*([0-9]{1,3}(?:[.,][0-9]{3})*(?:[.,][0-9]{2})|[0-9]+(?:[.,][0-9]{2})?)")


def extrair_precos(html: str) -> list[float]:
    precos = []
    for bruto in _PRECO_RE.findall(html or ""):
        valor = bruto.replace(".", "").replace(",", ".") \
            if "," in bruto else bruto
        try:
            numero = float(valor)
        except ValueError:
            continue
        if 0 < numero < 10_000_000:
            precos.append(numero)
    return sorted(set(precos))


def _watch_file() -> Path:
    base = os.environ.get("MYRA_DATA_DIR", "").strip()
    root = Path(base).expanduser() if base else \
        Path.home() / ".local" / "share" / "myra"
    root.mkdir(parents=True, exist_ok=True)
    return root / "monitores.json"


def _watches() -> list:
    try:
        return json.loads(_watch_file().read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_watches(items):
    _watch_file().write_text(json.dumps(items, ensure_ascii=False, indent=2),
                             encoding="utf-8")


def monitor_create(tipo, titulo, url, preco_alvo=None):
    """Cria monitor de preço (geral ou voo) sobre uma página real.

    Honesto: lê os preços publicados na página indicada (loja, buscador de
    voos etc.). Sem página, não inventa preço.
    """
    if tipo not in ("preco", "voo"):
        raise ValueError("tipo deve ser 'preco' ou 'voo'")
    if not str(url).startswith(("http://", "https://")):
        raise ValueError("informe o link da página do produto/voo")
    items = _watches()
    item = {"id": f"mon-{len(items) + 1}-{int(__import__('time').time())}",
            "tipo": tipo, "titulo": str(titulo or url)[:120], "url": str(url),
            "preco_alvo": float(preco_alvo) if preco_alvo else None,
            "ultimo_preco": None, "historico": []}
    items.append(item)
    _save_watches(items)
    return item


def monitor_check(monitor_id=None):
    """Verifica agora os monitores (ou um) e registra o menor preço real."""
    import time as _time
    items = _watches()
    resultados = []
    for item in items:
        if monitor_id and item["id"] != monitor_id:
            continue
        req = urllib.request.Request(item["url"], headers=UA)
        with urllib.request.urlopen(req, timeout=25) as response:
            html = response.read(2_000_000).decode("utf-8", "replace")
        precos = extrair_precos(html)
        menor = precos[0] if precos else None
        item["ultimo_preco"] = menor
        item["historico"].append({"ts": _time.time(), "preco": menor})
        item["historico"] = item["historico"][-100:]
        resultados.append({**item, "precos_encontrados": len(precos),
                           "atingiu_alvo": bool(
                               menor is not None and item.get("preco_alvo")
                               and menor <= item["preco_alvo"])})
    _save_watches(items)
    return resultados


def monitor_list():
    return _watches()


def instagram_status():
    """Estado real da autopostagem: exige conta/token do próprio usuário."""
    token = os.environ.get("MYRA_INSTAGRAM_ACCESS_TOKEN", "").strip()
    conta = os.environ.get("MYRA_INSTAGRAM_USER_ID", "").strip()
    if not token or not conta:
        return {"conectado": False,
                "motivo": "falta ligar a sua conta do Instagram (token e ID da conta profissional)"}
    data = _get_json("https://graph.facebook.com/v21.0/me?fields=id,username"
                     f"&access_token={urllib.parse.quote(token)}")
    return {"conectado": True, "usuario": data.get("username"),
            "id": data.get("id")}


def instagram_publish(image_url, legenda="", confirmado=False):
    """Publica foto pela API oficial (Graph) com o token do usuário.

    Publicar é ação externa irreversível: sem ``confirmado=True``
    explícito do usuário, nada é enviado — devolve a prévia para ele
    rever imagem e legenda antes.
    """
    if not confirmado:
        return {"publicado": False, "precisa_confirmacao": True,
                "previa": {"image_url": str(image_url or ""),
                           "legenda": str(legenda or "")},
                "motivo": "confirme a publicação para a Myra postar "
                          "no seu Instagram"}
    token = os.environ.get("MYRA_INSTAGRAM_ACCESS_TOKEN", "").strip()
    conta = os.environ.get("MYRA_INSTAGRAM_USER_ID", "").strip()
    if not token or not conta:
        raise RuntimeError(
            "ligue primeiro a sua conta do Instagram no plugin "
            "(conta profissional + token da Meta)")
    if not str(image_url).startswith(("http://", "https://")):
        raise ValueError("a API oficial exige o link público da imagem")
    def _post(path, params):
        body = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(
            "https://graph.facebook.com/v21.0/" + path, data=body,
            headers=UA, method="POST")
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    container = _post(f"{conta}/media", {
        "image_url": image_url, "caption": legenda, "access_token": token})
    publicado = _post(f"{conta}/media_publish", {
        "creation_id": container["id"], "access_token": token})
    return {"publicado": True, "media_id": publicado.get("id")}


# ------------------------------------------------ catálogo expandido (grátis, sem chave)
def clima(cidade="Lisboa"):
    geo = _get_json("https://geocoding-api.open-meteo.com/v1/search?"
                    + urllib.parse.urlencode(
                        {"name": cidade, "count": 1, "language": "pt"}))
    lugar = (geo.get("results") or [{}])[0]
    if not lugar:
        return {"erro": "cidade não encontrada"}
    dados = _get_json("https://api.open-meteo.com/v1/forecast?"
                      + urllib.parse.urlencode({
                          "latitude": lugar["latitude"],
                          "longitude": lugar["longitude"],
                          "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                          "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                          "forecast_days": 3, "timezone": "auto"}))
    return {"cidade": lugar.get("name"), "pais": lugar.get("country"),
            "agora": dados.get("current"), "dias": dados.get("daily")}



def clima_coords(latitude, longitude, nome="sua localização"):
    """Clima por coordenadas (serviço de localização), sem cidade manual."""
    dados = _get_json("https://api.open-meteo.com/v1/forecast?"
                      + urllib.parse.urlencode({
                          "latitude": latitude, "longitude": longitude,
                          "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                          "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                          "forecast_days": 3, "timezone": "auto"}))
    return {"cidade": nome, "pais": "", "agora": dados.get("current"),
            "dias": dados.get("daily")}


def cambio(de="EUR", para="BRL", valor=1):
    dados = _get_json("https://api.frankfurter.app/latest?"
                      + urllib.parse.urlencode(
                          {"from": de.upper(), "to": para.upper(),
                           "amount": valor}))
    return {"de": de.upper(), "para": para.upper(), "valor": valor,
            "convertido": (dados.get("rates") or {}).get(para.upper()),
            "data": dados.get("date")}


def feriados(pais="PT", ano=None):
    import datetime
    ano = ano or datetime.date.today().year
    dados = _get_json(f"https://date.nager.at/api/v3/PublicHolidays/{ano}/{pais.upper()}")
    return [{"data": d.get("date"), "nome": d.get("localName")}
            for d in dados]


def noticias_tech(termo="", limite=10):
    dados = _get_json("https://hn.algolia.com/api/v1/search?"
                      + urllib.parse.urlencode(
                          {"query": termo, "tags": "front_page",
                           "hitsPerPage": int(limite)}))
    return [{"titulo": h.get("title"), "url": h.get("url"),
             "pontos": h.get("points")} for h in dados.get("hits") or []]


def livros(termo, limite=8):
    dados = _get_json("https://openlibrary.org/search.json?"
                      + urllib.parse.urlencode(
                          {"q": termo, "limit": int(limite)}))
    return [{"titulo": d.get("title"),
             "autor": ", ".join(d.get("author_name") or []),
             "ano": d.get("first_publish_year")}
            for d in dados.get("docs") or []]


def cep_br(cep):
    digitos = re.sub(r"\D", "", str(cep))
    dados = _get_json(f"https://viacep.com.br/ws/{digitos}/json/")
    if dados.get("erro"):
        return {"erro": "CEP não encontrado"}
    return dados


def terremotos(limite=10):
    dados = _get_json("https://earthquake.usgs.gov/earthquakes/feed/v1.0/"
                      "summary/4.5_day.geojson")
    return [{"magnitude": f["properties"].get("mag"),
             "lugar": f["properties"].get("place"),
             "url": f["properties"].get("url")}
            for f in (dados.get("features") or [])[:int(limite)]]


def iss():
    dados = _get_json("http://api.open-notify.org/iss-now.json")
    pos = dados.get("iss_position") or {}
    return {"latitude": pos.get("latitude"), "longitude": pos.get("longitude")}


def cripto(moeda="bitcoin", vs="eur"):
    dados = _get_json("https://api.coingecko.com/api/v3/simple/price?"
                      + urllib.parse.urlencode(
                          {"ids": moeda, "vs_currencies": vs,
                           "include_24hr_change": "true"}))
    return dados.get(moeda) or {"erro": "moeda não encontrada"}


def receitas(termo="chicken"):
    dados = _get_json("https://www.themealdb.com/api/json/v1/1/search.php?"
                      + urllib.parse.urlencode({"s": termo}))
    return [{"nome": m.get("strMeal"), "categoria": m.get("strCategory"),
             "origem": m.get("strArea"), "instrucoes": (m.get("strInstructions") or "")[:600]}
            for m in (dados.get("meals") or [])[:6]]


def traduzir(texto, de="pt", para="en"):
    dados = _get_json("https://api.mymemory.translated.net/get?"
                      + urllib.parse.urlencode(
                          {"q": texto, "langpair": f"{de}|{para}"}))
    return {"traducao": (dados.get("responseData") or {}).get("translatedText")}


def qr_code(texto):
    url = "https://api.qrserver.com/v1/create-qr-code/?" + \
        urllib.parse.urlencode({"size": "512x512", "data": texto})
    return {"url": url, "texto": texto}
