# -*- coding: utf-8 -*-
"""Configuração própria de cada plugin (engrenagem no cartão).

Chave/acesso/conta/pasta conforme o plugin, permissões, testar e
remover no mesmo sítio. Guardado localmente (0600, fora do repo) e
persistente: sobrevive a reinício/update e a desativar o plugin; só
sai quando o utilizador apaga o campo ou remove o plugin com dados.
Segredos nunca são devolvidos à interface — só "configurado: sim/não"
(campo vazio ao guardar mantém o segredo anterior).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from tasks import user_data

# Campos por plugin: (id, rotulo, tipo, env) tipo: texto|segredo|pasta|url
CAMPOS = {
    "notas-locais": [
        ("vault", "Pasta do vault (Obsidian/notas)", "pasta",
         "MYRA_OBSIDIAN_VAULT")],
    "home-assistant": [
        ("ha_url", "Endereço do Home Assistant", "url",
         "MYRA_HOME_ASSISTANT_URL"),
        ("ha_token", "Token de acesso de longa duração", "segredo",
         "MYRA_HOME_ASSISTANT_TOKEN")],
    "instagram-autopost": [
        ("instagram_token", "Token de acesso do Instagram", "segredo",
         "MYRA_INSTAGRAM_ACCESS_TOKEN"),
        ("instagram_user_id", "ID da conta Instagram", "texto",
         "MYRA_INSTAGRAM_USER_ID")],
    "ollama-modelos": [
        ("ollama_url", "Endereço do Ollama", "url", "MYRA_OLLAMA_URL")],
    "docker-local": [
        ("docker_path", "Caminho do Docker (opcional, se não for detectado)",
         "texto", "MYRA_DOCKER_PATH")],
}
SEM_CHAVE = ("Este plugin não precisa de chave, conta nem pasta: "
             "funciona como está. Aqui gere permissões, teste e remoção.")


def _path() -> Path:
    return user_data.data_dir() / "plugin_config.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)


def campos_de(name: str) -> list:
    return CAMPOS.get(name, [])


def aplicar_ambiente() -> None:
    """Config guardada entra no ambiente do processo (healthchecks)."""
    dados = _load()
    for nome, cfg in dados.items():
        for campo_id, _rotulo, _tipo, env in campos_de(nome):
            valor = str((cfg.get("campos") or {}).get(campo_id) or "")
            if valor:
                os.environ[env] = valor


def obter(name: str, entry: dict) -> dict:
    """Vista segura para a interface: segredo nunca sai daqui."""
    cfg = _load().get(name) or {}
    valores = cfg.get("campos") or {}
    campos = []
    for campo_id, rotulo, tipo, env in campos_de(name):
        guardado = str(valores.get(campo_id) or "")
        ambiente = os.environ.get(env, "").strip()
        campos.append({
            "id": campo_id, "rotulo": rotulo, "tipo": tipo,
            "configurado": bool(guardado or ambiente),
            # Segredo: nunca exibido. Outros: valor atual p/ editar.
            "valor": "" if tipo == "segredo" else (guardado or ambiente),
            "placeholder": ("•••••••• (guardado — deixe vazio para manter)"
                            if tipo == "segredo" and (guardado or ambiente)
                            else "")})
    permissoes_guardadas = cfg.get("permissoes") or {}
    permissoes = [{"id": s, "ativo": bool(permissoes_guardadas.get(s, True))}
                  for s in entry.get("scopes") or []]
    return {"plugin": name, "titulo": entry.get("title") or name,
            "campos": campos, "sem_chave": not campos,
            "nota": SEM_CHAVE if not campos else
                    "Guardado só neste computador. Segredos nunca são "
                    "mostrados; campo de segredo vazio mantém o atual.",
            "permissoes": permissoes}


def guardar(name: str, entry: dict, payload: dict) -> dict:
    payload = payload or {}
    dados = _load()
    cfg = dados.setdefault(name, {"campos": {}, "permissoes": {}})
    valores = cfg.setdefault("campos", {})
    apagar = set(payload.get("apagar_campos") or [])
    for campo_id, rotulo, tipo, env in campos_de(name):
        if campo_id in apagar:
            valores.pop(campo_id, None)
            os.environ.pop(env, None)
            continue
        if campo_id not in (payload.get("campos") or {}):
            continue
        valor = str(payload["campos"][campo_id] or "").strip()
        if tipo == "segredo" and not valor:
            continue  # vazio mantém o segredo guardado
        if tipo == "url" and valor and not valor.startswith(
                ("http://", "https://")):
            raise ValueError(f"{rotulo}: use um endereço http(s) válido")
        if tipo == "pasta" and valor and not Path(valor).expanduser().is_dir():
            raise ValueError(f"{rotulo}: pasta não encontrada: {valor}")
        if valor:
            valores[campo_id] = valor
            os.environ[env] = valor
        else:
            valores.pop(campo_id, None)
            os.environ.pop(env, None)
    if name == "notas-locais" and valores.get("vault"):
        try:
            user_data.save_settings({"obsidian_vault": valores["vault"]})
        except Exception:
            pass
    if name == "home-assistant" and valores.get("ha_url") \
            and valores.get("ha_token"):
        try:
            from tasks import home_assistant as _ha
            _ha.configure(valores["ha_url"], valores["ha_token"])
        except Exception:
            pass
    permissoes = payload.get("permissoes")
    if isinstance(permissoes, dict):
        cfg["permissoes"] = {
            s: bool(permissoes.get(s, True))
            for s in entry.get("scopes") or []}
        # Permissão necessária desligada = plugin desativado (honesto);
        # religar todas reativa se estiver instalado.
        try:
            from tasks import new_features
            instalado = any(p["name"] == name
                            for p in new_features.list_plugins())
            if instalado:
                new_features.set_plugin_enabled(
                    name, all(cfg["permissoes"].values()),
                    entry.get("scopes") or [])
        except Exception:
            pass
    _save(dados)
    # Read-back: só confirma o que o disco devolve.
    relido = obter(name, entry)
    return relido


def apagar(name: str) -> None:
    dados = _load()
    cfg = dados.pop(name, None)
    if cfg:
        for campo_id, _r, _t, env in campos_de(name):
            os.environ.pop(env, None)
        _save(dados)
