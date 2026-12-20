# -*- coding: utf-8 -*-
"""Biblioteca real de plugins gratuitos da Myra.

Catálogo inicial só com plugins embutidos, gratuitos e testados (os
conectores livres). Instalar registra manifest + hash SHA-256 de
integridade, declara escopos antes, permite ativar/desativar,
desinstalar e rollback. Importação de pasta local/zip com manifest.json
validado; código importado NÃO é executado automaticamente (sandbox:
fica inativo até ativação explícita com escopos concedidos).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

from tasks import new_features

CATALOG = [
    {"name": "rss-reader", "title": "Leitor RSS", "category": "informação",
     "description": "Lê feeds RSS/Atom públicos, sem chave.", "version": "1.0.0",
     "license": "MIT (embutido)", "scopes": ["read"], "entrypoint": "tasks.connectors_free:rss_read",
     "free": True},
    {"name": "wikipedia", "title": "Wikipedia", "category": "conhecimento",
     "description": "Resumos da Wikipedia em português, sem chave.", "version": "1.0.0",
     "license": "MIT (embutido); conteúdo CC BY-SA", "scopes": ["read"],
     "entrypoint": "tasks.connectors_free:wikipedia_summary", "free": True},
    {"name": "openstreetmap", "title": "OpenStreetMap", "category": "mapas",
     "description": "Geocodificação Nominatim gratuita, sem chave.", "version": "1.0.0",
     "license": "MIT (embutido); dados ODbL", "scopes": ["read"],
     "entrypoint": "tasks.connectors_free:osm_geocode", "free": True},
    {"name": "github-publico", "title": "GitHub público", "category": "desenvolvimento",
     "description": "Consulta repositórios públicos sem chave.", "version": "1.0.0",
     "license": "MIT (embutido)", "scopes": ["read"],
     "entrypoint": "tasks.connectors_free:github_public_repo", "free": True},
    {"name": "ollama-modelos", "title": "Modelos Ollama", "category": "modelos",
     "description": "Lista e baixa modelos gratuitos locais do Ollama.", "version": "1.0.0",
     "license": "MIT (embutido)", "scopes": ["read", "execute"],
     "entrypoint": "tasks.connectors_free:ollama_models", "free": True},
    {"name": "notas-locais", "title": "Notas locais / Obsidian", "category": "conhecimento",
     "description": "Busca no vault local de notas com fontes.", "version": "1.0.0",
     "license": "MIT (embutido)", "scopes": ["read"],
     "entrypoint": "tasks.connectors_free:local_notes_search", "free": True},
    {"name": "docker-local", "title": "Docker local", "category": "sistema",
     "description": "Estado dos containers Docker locais.", "version": "1.0.0",
     "license": "MIT (embutido)", "scopes": ["read"],
     "entrypoint": "tasks.connectors_free:docker_status", "free": True},
    {"name": "home-assistant", "title": "Home Assistant local", "category": "casa",
     "description": "Estado do Home Assistant local configurado pelo usuário.",
     "version": "1.0.0", "license": "MIT (embutido)", "scopes": ["read"],
     "entrypoint": "tasks.connectors_free:home_assistant_status", "free": True},
]

# Dependências e linguagem simples de cada plugin (instalação de um clique).
_DEPS = {
    "rss-reader": [],
    "wikipedia": [],
    "openstreetmap": [],
    "github-publico": [],
    "ollama-modelos": [{"tipo": "ollama", "modelo": "qwen2.5:3b"}],
    "notas-locais": [{"tipo": "pasta_notas"}],
    "docker-local": [{"tipo": "docker"}],
    "home-assistant": [{"tipo": "conta",
        "campos": [{"id": "ha_url", "env": "MYRA_HOME_ASSISTANT_URL"},
                   {"id": "ha_token", "env": "MYRA_HOME_ASSISTANT_TOKEN"}],
        "instrucao_pt": "Falta ligar a sua casa: cole o endereço do Home Assistant e o token de acesso de longa duração (no Home Assistant: seu perfil → Segurança → criar token).",
        "instrucao_en": "Connect your home: paste your Home Assistant address and a long-lived access token (Home Assistant: your profile → Security → create token)."}],
}
for _entry in CATALOG:
    _entry.setdefault("dependencias", _DEPS.get(_entry["name"], []))
    _entry.setdefault("um_clique", True)

CATALOG += [
    {"name": "youtube-transcricao", "title": "Transcrição do YouTube",
     "category": "vídeo",
     "description": "Cole o link do vídeo e receba o texto falado, com tempos. A Myra baixa o que falta sozinha.",
     "description_en": "Paste a video link and get the spoken text with timestamps. Myra downloads what is missing by herself.",
     "version": "1.0.0", "license": "MIT (embutido)", "scopes": ["read", "execute"],
     "entrypoint": "tasks.connectors_free:youtube_transcript", "free": True,
     "um_clique": True,
     "dependencias": [{"tipo": "python", "pacote": "youtube-transcript-api",
                       "modulo": "youtube_transcript_api"},
                      {"tipo": "python", "pacote": "yt-dlp", "modulo": "yt_dlp"}]},
    {"name": "instagram-autopost", "title": "Autopostagem no Instagram",
     "category": "redes sociais",
     "description": "Publique fotos no seu Instagram pela API oficial. Precisa da sua conta profissional ligada (a Myra guia você).",
     "description_en": "Publish photos to your Instagram via the official API. Needs your professional account connected (Myra guides you).",
     "version": "1.0.0", "license": "MIT (embutido)", "scopes": ["read", "write", "execute"],
     "entrypoint": "tasks.connectors_free:instagram_publish", "free": True,
     "um_clique": True,
     "dependencias": [{"tipo": "conta",
        "campos": [{"id": "instagram_token", "env": "MYRA_INSTAGRAM_ACCESS_TOKEN"},
                   {"id": "instagram_user_id", "env": "MYRA_INSTAGRAM_USER_ID"}],
        "url": "https://developers.facebook.com/apps/",
        "instrucao_pt": "Falta ligar a sua conta: o Instagram precisa ser profissional e ligado a uma página do Facebook. Crie um app gratuito na Meta (botão abaixo), gere o token e cole aqui o token e o ID da conta. Sem isso a Myra não publica por você — e nunca pede a sua senha.",
        "instrucao_en": "Connect your account: Instagram must be professional and linked to a Facebook page. Create a free Meta app (button below), generate the token and paste the token and account ID here. Without this Myra cannot post for you — and she never asks for your password."}]},
    {"name": "video-foto", "title": "Vídeo e foto",
     "category": "mídia",
     "description": "Miniaturas, redimensionar e converter fotos e vídeos no seu computador. A Myra prepara tudo sozinha.",
     "description_en": "Thumbnails, resizing and converting photos and videos on your computer. Myra sets everything up by herself.",
     "version": "1.0.0", "license": "MIT (embutido)", "scopes": ["read", "write", "execute"],
     "entrypoint": "tasks.connectors_free:media_process", "free": True,
     "um_clique": True,
     "dependencias": [{"tipo": "python", "pacote": "Pillow", "modulo": "PIL"},
                      {"tipo": "ffmpeg"}]},
    {"name": "monitor-precos", "title": "Monitor de preços",
     "category": "monitores",
     "description": "Acompanhe o preço de um produto pelo link da loja e seja avisado quando baixar ao valor que você quer.",
     "description_en": "Track a product price from the store link and get notified when it drops to your target.",
     "version": "1.0.0", "license": "MIT (embutido)", "scopes": ["read", "write"],
     "entrypoint": "tasks.connectors_free:monitor_check", "free": True,
     "um_clique": True, "dependencias": []},
    {"name": "monitor-voos", "title": "Monitor de preços de voo",
     "category": "monitores",
     "description": "Acompanhe o preço de um voo pelo link da busca (companhia/buscador) e seja avisado quando baixar.",
     "description_en": "Track a flight price from the search link (airline/search site) and get notified when it drops.",
     "version": "1.0.0", "license": "MIT (embutido)", "scopes": ["read", "write"],
     "entrypoint": "tasks.connectors_free:monitor_check", "free": True,
     "um_clique": True, "dependencias": []},
]

CATALOG += [
    {"name": n, "title": t, "category": c, "description": d,
     "version": "1.0.0", "license": "grátis, sem chave", "scopes": ["read"],
     "entrypoint": f"tasks.connectors_free:{f}", "free": True,
     "um_clique": True, "dependencias": []}
    for n, t, c, d, f in [
        ("clima", "Clima (Open-Meteo)", "clima",
         "Temperatura, umidade, vento e previsão de 3 dias de qualquer cidade.", "clima"),
        ("cambio", "Câmbio (Banco Central Europeu)", "finanças",
         "Conversão de moedas com taxas oficiais diárias.", "cambio"),
        ("feriados", "Feriados", "utilidades",
         "Feriados públicos por país e ano.", "feriados"),
        ("noticias-tech", "Notícias de tecnologia", "notícias",
         "Destaques do Hacker News, com busca por tema.", "noticias_tech"),
        ("livros", "Livros (Open Library)", "conhecimento",
         "Busca livros por título/autor com ano e autor.", "livros"),
        ("cep-brasil", "CEP Brasil (ViaCEP)", "utilidades",
         "Endereço completo a partir do CEP.", "cep_br"),
        ("terremotos", "Terremotos (USGS)", "notícias",
         "Terremotos magnitude 4.5+ do último dia no mundo.", "terremotos"),
        ("iss", "Estação Espacial (ISS)", "ciência",
         "Posição atual da Estação Espacial Internacional.", "iss"),
        ("cripto", "Criptomoedas (CoinGecko)", "finanças",
         "Preço e variação 24h de criptomoedas.", "cripto"),
        ("receitas", "Receitas (TheMealDB)", "casa",
         "Receitas por ingrediente/prato com instruções.", "receitas"),
        ("tradutor", "Tradutor", "utilidades",
         "Tradução entre idiomas (MyMemory, grátis).", "traduzir"),
        ("qr-code", "Gerador de QR Code", "utilidades",
         "QR Code de texto/link em imagem 512px.", "qr_code"),
    ]
]


def manifest_hash(manifest: dict) -> str:
    canonical = json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def catalog(query="", category=None):
    installed = {p["name"]: p for p in new_features.list_plugins()}
    items = []
    for entry in CATALOG:
        if category and entry["category"] != category:
            continue
        if query and query.lower() not in (
                entry["name"] + entry["title"] + entry["description"]).lower():
            continue
        item = dict(entry)
        item["sha256"] = manifest_hash(entry)
        item["installed"] = entry["name"] in installed
        item["enabled"] = bool(installed.get(entry["name"], {}).get("enabled"))
        item["pronto"] = bool(item["installed"] and item["enabled"])
        try:
            from tasks import plugin_installer
            det = plugin_installer.detectar(entry, item["installed"], item["enabled"])
        except Exception as exc:
            det = {"estado": "erro", "detalhe": type(exc).__name__, "dependencias": []}
        item["estado"] = det["estado"]
        item["deteccao"] = det
        if det["estado"] == "pronto":
            item["pronto"] = True
        item["precisa"] = [
            {"tipo": d.get("tipo"),
             "campos": [c["id"] for c in d.get("campos") or []]}
            for d in entry.get("dependencias") or []]
        items.append(item)
    return items


def install(name, granted_scopes):
    entry = next((e for e in CATALOG if e["name"] == name), None)
    if not entry:
        raise ValueError(f"plugin não está no catálogo: {name}")
    if not set(entry["scopes"]).issubset(set(granted_scopes or [])):
        raise PermissionError(
            f"escopos necessários antes de instalar: {', '.join(entry['scopes'])}")
    manifest = dict(entry)
    manifest["sha256"] = manifest_hash(entry)
    new_features.register_plugin(manifest)
    new_features.set_plugin_enabled(name, True, granted_scopes)
    new_features.notify("Plugin instalado", f"{entry['title']} ({name})")
    return {"name": name, "installed": True, "enabled": True, "sha256": manifest["sha256"]}


def uninstall(name, apagar_dados=False):
    """Remove o plugin. Dados/arquivos só apagam se o usuário escolher;
    por padrão ficam guardados para reinstalar sem perder configuração."""
    nome = str(name or "").strip()
    if not nome or "/" in nome or "\\" in nome or ".." in nome:
        raise ValueError("nome de plugin inválido")
    conn = new_features._connect()
    try:
        conn.execute("DELETE FROM plugins WHERE name=?", (nome,))
        conn.commit()
    finally:
        conn.close()
    apagados = []
    if apagar_dados:
        try:
            from tasks import plugin_config
            plugin_config.apagar(nome)
        except Exception:
            pass
        for alvo in (_plugins_dir() / nome,
                     _plugins_dir() / f"{nome}.rollback"):
            if alvo.is_dir():
                shutil.rmtree(alvo, ignore_errors=True)
                apagados.append(alvo.name)
    return {"name": nome, "installed": False,
            "dados_apagados": bool(apagar_dados),
            "arquivos_apagados": apagados,
            "dados_mantidos": not apagar_dados}


def _plugins_dir() -> Path:
    configured = os.environ.get("MYRA_PLUGINS_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("LOCALAPPDATA", "").strip()
    return (Path(base) / "Myra" if base else Path.home() / ".local" / "share" / "myra") / "plugins"


def import_local(path, granted_scopes):
    """Importa pasta ou .zip com manifest.json. Não executa código."""
    source = Path(str(path)).expanduser()
    if not source.exists():
        raise ValueError("caminho do plugin não existe")
    target_root = _plugins_dir()
    target_root.mkdir(parents=True, exist_ok=True)
    staging = target_root / "_staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        if source.is_dir():
            shutil.copytree(source, staging, dirs_exist_ok=True)
        elif source.suffix.lower() == ".zip":
            with zipfile.ZipFile(source) as archive:
                for member in archive.namelist():
                    # Anti zip-slip: nada fora da pasta de staging.
                    destination = (staging / member).resolve()
                    if staging.resolve() not in destination.parents and destination != staging.resolve():
                        raise ValueError("zip com caminho inseguro")
                archive.extractall(staging)
        else:
            raise ValueError("importe uma pasta ou arquivo .zip")
        manifest_path = staging / "manifest.json"
        if not manifest_path.is_file():
            raise ValueError("manifest.json não encontrado no plugin")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        name = str(manifest.get("name") or "").strip()
        if not name or "/" in name or "\\" in name or ".." in name:
            raise ValueError("manifest sem name válido")
        if not set(manifest.get("scopes") or []).issubset(set(granted_scopes or [])):
            raise PermissionError("escopos concedidos insuficientes para importar")
        manifest["sha256"] = manifest_hash(
            {k: v for k, v in manifest.items() if k != "sha256"})
        manifest.setdefault("free", True)
        destination = target_root / name
        backup = target_root / f"{name}.rollback"
        if backup.exists():
            shutil.rmtree(backup)
        if destination.exists():
            destination.rename(backup)  # rollback da versão anterior
        staging.rename(destination)
        new_features.register_plugin(manifest)
        return {"name": name, "installed": True, "enabled": False,
                "sha256": manifest["sha256"], "path": str(destination),
                "rollback_disponivel": backup.exists()}
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def rollback(name):
    target_root = _plugins_dir()
    destination = target_root / str(name)
    backup = target_root / f"{name}.rollback"
    if not backup.exists():
        return {"status": "erro", "result": "sem rollback disponível"}
    if destination.exists():
        shutil.rmtree(destination)
    backup.rename(destination)
    return {"status": "ok", "result": f"rollback concluído: {name}"}
