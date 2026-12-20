# -*- coding: utf-8 -*-
"""Gmail guiado: e-mail + senha de app validada por IMAP antes de guardar.

Antes, guardar no cofre não ligava nada (o e-mail lia só variáveis de
ambiente GMAIL_USER/GMAIL_APP_PASSWORD — .env manual). Agora a ligação
feita em Integrações guarda no cofre local e routes_email lê daí
(ambiente continua a valer como legado). Senha normal nunca é pedida:
só senha de app (https://myaccount.google.com/apppasswords), que
exige verificação em 2 passos ativa.
"""
from __future__ import annotations

import imaplib
import os
import re

from tasks import credentials_vault as _vault

SERVICE = "gmail"
APP_PASSWORD_URL = "https://myaccount.google.com/apppasswords"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class GmailError(Exception):
    def __init__(self, code, pt, en, http_status=422):
        super().__init__(pt)
        self.code, self.pt, self.en = code, pt, en
        self.http_status = http_status

    def payload(self):
        return {"status": "erro", "code": self.code, "detail": self.pt,
                "detail_pt": self.pt, "detail_en": self.en}


def credentials():
    """(email, senha_de_app, fonte) — ambiente legado ou cofre local."""
    env_user = os.environ.get("GMAIL_USER", "").strip()
    env_pass = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if env_user and env_pass:
        return env_user, env_pass, "ambiente"
    entry = _vault.get(SERVICE) or {}
    user = str(entry.get("username") or "").strip()
    secret = str(entry.get("secret") or "").strip()
    if user and secret:
        return user, secret, "cofre"
    return "", "", None


def status():
    user, _secret, fonte = credentials()
    return {"status": "ok", "connected": bool(user), "email": user or None,
            "fonte": fonte, "app_password_url": APP_PASSWORD_URL}


def _validate(email, app_password, imap_factory=None):
    factory = imap_factory or (
        lambda: imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=15))
    try:
        mail = factory()
    except OSError as exc:
        raise GmailError(
            "network",
            "Não consegui falar com o Gmail (sem internet?). Confira a "
            "ligação e tente de novo.",
            "Could not reach Gmail (no internet?). Check your "
            "connection and try again.", 503) from exc
    try:
        mail.login(email, app_password)
    except imaplib.IMAP4.error as exc:
        raise GmailError(
            "invalid_credentials",
            "O Gmail recusou o acesso: confira o e-mail e use uma "
            "senha de app (não a senha normal da conta), criada no "
            "passo 1 com a verificação em 2 passos ativa.",
            "Gmail refused access: check the email and use an app "
            "password (not your normal account password), created in "
            "step 1 with 2-step verification on.", 401) from exc
    except OSError as exc:
        raise GmailError(
            "network",
            "Ligação ao Gmail interrompida. Tente de novo.",
            "Connection to Gmail was interrupted. Try again.",
            503) from exc
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def connect(email, app_password, imap_factory=None):
    email = str(email or "").strip()
    # Senhas de app são mostradas em grupos com espaços; aceitar colar
    # tal como o Google mostra.
    app_password = re.sub(r"\s+", "", str(app_password or ""))
    if not _EMAIL_RE.match(email):
        raise GmailError(
            "invalid_email",
            "Informe o seu endereço Gmail completo (ex.: voce@gmail.com).",
            "Enter your full Gmail address (e.g. you@gmail.com).", 422)
    if not app_password:
        raise GmailError(
            "no_app_password",
            "Cole a senha de app criada no passo 1 (não a senha normal).",
            "Paste the app password created in step 1 (not your normal "
            "password).", 422)
    _validate(email, app_password, imap_factory)
    _vault.put(SERVICE, app_password, username=email, label="Gmail")
    return {"status": "ok", "connected": True, "email": email,
            "fonte": "cofre"}


def test(imap_factory=None):
    email, app_password, fonte = credentials()
    if not email:
        raise GmailError(
            "not_connected",
            "Nenhuma conta Gmail ligada. Siga os passos 1 a 3 acima.",
            "No Gmail account connected. Follow steps 1 to 3 above.", 422)
    _validate(email, app_password, imap_factory)
    return {"status": "ok", "connected": True, "email": email,
            "fonte": fonte}


def disconnect():
    removed = _vault.remove(SERVICE)
    user, _secret, fonte = credentials()
    result = {"status": "ok", "connected": bool(user), "removed": removed,
              "fonte": fonte}
    if user and fonte == "ambiente":
        result["detail_pt"] = ("Credencial do cofre removida, mas o "
                               "ambiente (GMAIL_USER) continua a ligar "
                               "esta conta.")
        result["detail_en"] = ("Vault credential removed, but the "
                               "environment (GMAIL_USER) still connects "
                               "this account.")
    return result
