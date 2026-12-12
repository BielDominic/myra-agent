# -*- coding: utf-8 -*-
"""Conta GitHub real: token pessoal (PAT) validado na API oficial.

Antes, a "integração GitHub" era só uma pasta Git local + `gh auth
status`: não ligava conta nenhuma nem listava repositórios. Aqui:

- conectar: valida o token em GET https://api.github.com/user e só
  então guarda no cofre local (credentials_vault, 0600, fora do Git);
- listar: GET /user/repos?per_page=100&sort=updated seguindo o header
  Link (rel="next"), com teto de páginas;
- testar/desconectar/estado sem nunca devolver nem registar o token.

Scopes mínimos (token clássico): `repo` (repositórios privados e
públicos) + `read:user` (identidade). Link de criação já com scopes:
https://github.com/settings/tokens/new?scopes=repo,read:user&description=Myra
Tokens fine-grained também funcionam (sem header de scopes).
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from tasks import credentials_vault as _vault

API_BASE = "https://api.github.com"
TOKEN_URL = ("https://github.com/settings/tokens/new"
             "?scopes=repo,read:user&description=Myra")
REQUIRED_SCOPES = ("repo", "read:user")
MAX_PAGES = 5            # 5 x 100 = 500 repositórios, teto sensato
SERVICE = "github"


class GitHubError(Exception):
    """Erro honesto e específico, pt-BR + en, sem o token."""

    def __init__(self, code, pt, en, http_status=422, reset_at=None):
        super().__init__(pt)
        self.code = code
        self.pt = pt
        self.en = en
        self.http_status = http_status
        self.reset_at = reset_at

    def payload(self):
        data = {"status": "erro", "code": self.code, "detail": self.pt,
                "detail_pt": self.pt, "detail_en": self.en}
        if self.reset_at:
            data["reset_at"] = self.reset_at
        return data


def _no_token():
    return GitHubError(
        "no_token",
        "Nenhum token do GitHub guardado. Crie um token (passo 1), "
        "cole no passo 2 e toque em Conectar.",
        "No GitHub token saved. Create a token (step 1), paste it in "
        "step 2 and tap Connect.", 422)


def _default_opener(url, headers, timeout):
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, \
            exc.read() if hasattr(exc, "read") else b""


def _request(token, url, opener=None, timeout=15):
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "MyraAgent/1.0 (local personal assistant)",
    }
    try:
        status, resp_headers, body = (opener or _default_opener)(
            url, headers, timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GitHubError(
            "network",
            "Não consegui falar com o GitHub (sem internet ou API "
            "indisponível). Confira a ligação e tente de novo.",
            "Could not reach GitHub (no internet or API unavailable). "
            "Check your connection and try again.", 503) from exc
    lower = {str(k).lower(): str(v) for k, v in (resp_headers or {}).items()}
    try:
        data = json.loads(body.decode("utf-8")) if body else None
    except (ValueError, UnicodeDecodeError):
        data = None
    if status == 401:
        raise GitHubError(
            "invalid_token",
            "Token inválido ou expirado: o GitHub recusou (401). Crie "
            "um token novo no passo 1 e cole outra vez.",
            "Invalid or expired token: GitHub refused it (401). Create "
            "a new token in step 1 and paste it again.", 401)
    if status in (403, 429):
        remaining = lower.get("x-ratelimit-remaining")
        message = str((data or {}).get("message") or "").lower()
        if status == 429 or remaining == "0" or "rate limit" in message:
            reset_at = None
            reset = lower.get("x-ratelimit-reset") or ""
            if reset.isdigit():
                reset_at = datetime.fromtimestamp(
                    int(reset), tz=timezone.utc).isoformat()
            when_pt = f" Limite repõe em {reset_at}." if reset_at else ""
            when_en = f" Limit resets at {reset_at}." if reset_at else ""
            raise GitHubError(
                "rate_limited",
                "Limite de pedidos do GitHub atingido (403)." + when_pt +
                " Aguarde e toque em Testar ligação.",
                "GitHub rate limit reached (403)." + when_en +
                " Wait and tap Test connection.", 429, reset_at=reset_at)
        raise GitHubError(
            "missing_scope",
            "O GitHub recusou o acesso (403): o token provavelmente não "
            "tem os scopes repo + read:user, ou a organização exige SSO. "
            "Recrie o token pelo link do passo 1 (scopes já marcados).",
            "GitHub refused access (403): the token probably lacks the "
            "repo + read:user scopes, or the organization requires SSO. "
            "Recreate the token via the step 1 link (scopes pre-checked).",
            403)
    if status >= 400:
        raise GitHubError(
            "github_error",
            f"O GitHub respondeu com erro HTTP {status}. Tente de novo; "
            "se persistir, crie um token novo no passo 1.",
            f"GitHub replied with HTTP {status}. Try again; if it "
            "persists, create a new token in step 1.", 502)
    return data, lower


def validate(token, opener=None):
    """GET /user. Devolve (conta, scopes, avisos). Não guarda nada."""
    token = str(token or "").strip()
    if not token:
        raise _no_token()
    data, headers = _request(token, API_BASE + "/user", opener)
    if not isinstance(data, dict) or not data.get("login"):
        raise GitHubError(
            "github_error",
            "Resposta inesperada do GitHub ao validar o token.",
            "Unexpected GitHub response while validating the token.", 502)
    scopes = [s.strip() for s in
              headers.get("x-oauth-scopes", "").split(",") if s.strip()]
    warnings = []
    # Token clássico anuncia scopes; fine-grained não (header vazio).
    if scopes and "repo" not in scopes:
        raise GitHubError(
            "missing_scope",
            "Token válido, mas sem o scope `repo`: só veria "
            "repositórios públicos. Recrie pelo link do passo 1 "
            "(repo + read:user já marcados) e cole o novo.",
            "Valid token, but missing the `repo` scope: it would only "
            "see public repositories. Recreate it via the step 1 link "
            "(repo + read:user pre-checked) and paste the new one.", 403)
    if scopes and "read:user" not in scopes:
        warnings.append("read:user")
    account = {
        "login": data.get("login"),
        "name": data.get("name") or "",
        "avatar_url": data.get("avatar_url") or "",
        "html_url": data.get("html_url") or
        f"https://github.com/{data.get('login')}",
        "public_repos": data.get("public_repos"),
        "total_private_repos": data.get("total_private_repos"),
    }
    return account, scopes, warnings


def _next_link(link_header):
    for part in str(link_header or "").split(","):
        match = re.search(r'<([^>]+)>\s*;\s*rel="next"', part)
        if match:
            url = match.group(1)
            parsed = urllib.parse.urlparse(url)
            # Só seguir paginação da própria API (nunca outro host).
            if parsed.scheme == "https" and \
                    parsed.hostname == "api.github.com":
                return url
            return None
    return None


def list_repositories(token, opener=None, max_pages=MAX_PAGES):
    """Repos do utilizador, mais recentes primeiro, paginados."""
    token = str(token or "").strip()
    if not token:
        raise _no_token()
    url = API_BASE + "/user/repos?per_page=100&sort=updated"
    repos, truncated = [], False
    for page in range(max(1, int(max_pages))):
        data, headers = _request(token, url, opener)
        for repo in data if isinstance(data, list) else []:
            if not isinstance(repo, dict):
                continue
            repos.append({
                "name": repo.get("name") or "",
                "full_name": repo.get("full_name") or repo.get("name") or "",
                "private": bool(repo.get("private")),
                "language": repo.get("language") or "",
                "updated_at": repo.get("updated_at") or "",
                "html_url": repo.get("html_url") or "",
                "description": repo.get("description") or "",
                "default_branch": repo.get("default_branch") or "",
                "archived": bool(repo.get("archived")),
                "fork": bool(repo.get("fork")),
            })
        url = _next_link(headers.get("link"))
        if not url:
            break
        if page == max_pages - 1:
            truncated = True
    return repos, truncated


def _stored_token():
    entry = _vault.get(SERVICE) or {}
    return str(entry.get("secret") or "").strip(), entry


def status():
    token, entry = _stored_token()
    return {
        "status": "ok",
        "connected": bool(token),
        "login": entry.get("username") or None,
        "connected_at": entry.get("updated_at"),
        "token_url": TOKEN_URL,
        "required_scopes": list(REQUIRED_SCOPES),
    }


def _full_result(token, opener=None):
    account, scopes, warnings = validate(token, opener)
    result = {"status": "ok", "connected": True, "account": account,
              "scopes": scopes, "warnings": warnings,
              "repositories": [], "repository_count": 0,
              "truncated": False}
    try:
        repos, truncated = list_repositories(token, opener)
        result.update(repositories=repos, repository_count=len(repos),
                      truncated=truncated)
    except GitHubError as exc:
        # Conta validada mas lista falhou (ex.: rate-limit): honesto,
        # sem fingir lista vazia.
        result["repositories_error"] = exc.payload()
    return result


def connect(token, opener=None):
    """Valida primeiro; só guarda token que o GitHub aceitou."""
    token = str(token or "").strip()
    if not token:
        raise _no_token()
    account, _scopes, _warnings = validate(token, opener)
    _vault.put(SERVICE, token, username=account["login"],
               label="GitHub")
    return _full_result(token, opener)


def test(opener=None):
    token, _entry = _stored_token()
    if not token:
        raise _no_token()
    return _full_result(token, opener)


def repositories(opener=None):
    token, _entry = _stored_token()
    if not token:
        raise _no_token()
    repos, truncated = list_repositories(token, opener)
    return {"status": "ok", "connected": True, "repositories": repos,
            "repository_count": len(repos), "truncated": truncated}


def disconnect():
    removed = _vault.remove(SERVICE)
    return {"status": "ok", "connected": False, "removed": removed}
