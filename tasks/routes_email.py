# -*- coding: utf-8 -*-
"""Rotas de e-mail (Gmail IMAP/SMTP), extraídas de agent.py
(modularização segura).

Paridade: mesmos caminhos/métodos/ordem de registo/respostas/modelos
Pydantic; autenticação continua no middleware global de agent.py.
As credenciais continuam a viver em agent.py (``GMAIL_USER`` /
``GMAIL_APP_PASSWORD``, lidas do ambiente lá) e são injetadas por
``configure`` como getters: cada chamada lê o valor atual em agent.py,
por isso monkeypatch em ``agent.GMAIL_*`` (testes) continua a valer.
Sem ``configure``, os getters leem o ambiente a cada chamada.
``/email_delete_by_search`` vivia longe do bloco principal em agent.py;
fica num segundo router incluído na posição original para a ordem de
registo global não mudar.
"""
from __future__ import annotations

import email as email_lib
import imaplib
import os
import smtplib
from email.header import decode_header
from email.message import EmailMessage

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()
router_delete_by_search = APIRouter()
_deps = {
    "gmail_user": lambda: os.environ.get("GMAIL_USER", ""),
    "gmail_app_password": lambda: os.environ.get("GMAIL_APP_PASSWORD", ""),
}


def configure(gmail_user, gmail_app_password):
    """Injeta getters (callables) ou valores das credenciais do Gmail."""
    _deps["gmail_user"] = gmail_user if callable(gmail_user) else (lambda: gmail_user)
    _deps["gmail_app_password"] = (
        gmail_app_password if callable(gmail_app_password)
        else (lambda: gmail_app_password))


def _vault_gmail():
    """Conta ligada em Integrações (cofre local), sem .env manual."""
    try:
        from tasks import gmail_account
        user, secret, _fonte = gmail_account.credentials()
        return user, secret
    except Exception:
        return "", ""


def _gmail_user():
    return _deps["gmail_user"]() or _vault_gmail()[0]


def _gmail_app_password():
    return _deps["gmail_app_password"]() or _vault_gmail()[1]


class EmailList(BaseModel):
    quantidade: int = 5
    pasta: str = "INBOX"


class EmailRead(BaseModel):
    indice: int = 0
    pasta: str = "INBOX"


class EmailSend(BaseModel):
    para: str
    assunto: str
    corpo: str


class EmailMark(BaseModel):
    indice: int = 0
    pasta: str = "INBOX"


class EmailMove(BaseModel):
    indice: int = 0
    pasta_origem: str = "INBOX"
    pasta_destino: str = "[Gmail]/Trash"


class EmailDelete(BaseModel):
    indice: int = 0
    pasta: str = "INBOX"


class EmailSearch(BaseModel):
    termo: str
    pasta: str = "INBOX"
    quantidade: int = 10


class EmailDeleteBySearch(BaseModel):
    termo: str
    pasta: str = "INBOX"
    limite: int = 50


class EmailReply(BaseModel):
    indice: int = 0
    pasta: str = "INBOX"
    corpo: str


def _decodificar(valor):
    if not valor:
        return "(vazio)"
    try:
        partes = decode_header(valor)
        resultado = ""
        for texto, encoding in partes:
            if isinstance(texto, bytes):
                resultado += texto.decode(encoding or "utf-8", errors="ignore")
            else:
                resultado += texto
        return resultado
    except Exception:
        return valor


def _conectar_imap():
    if not _gmail_user() or not _gmail_app_password():
        raise Exception("GMAIL_USER ou GMAIL_APP_PASSWORD nao configurados")
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    mail.login(_gmail_user(), _gmail_app_password())
    return mail


def _get_trash_folder(mail):
    try:
        status, pastas = mail.list()
        if status != "OK":
            return "[Gmail]/Trash"

        for pasta in pastas:
            nome = pasta.decode("utf-8", errors="ignore")
            if "\\Trash" in nome:
                partes = nome.split('"')
                if len(partes) >= 2:
                    return partes[-2]
        return "[Gmail]/Trash"
    except Exception:
        return "[Gmail]/Trash"


@router.post("/email_list")
def email_list(data: EmailList):
    print(f"[EMAIL_LIST] pasta={data.pasta} quantidade={data.quantidade}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta)
        status, mensagens = mail.search(None, "ALL")
        ids = mensagens[0].split()
        ids_recentes = ids[-data.quantidade:][::-1]

        resultado = []
        for i, eid in enumerate(ids_recentes):
            status, dados = mail.fetch(eid, "(RFC822)")
            msg = email_lib.message_from_bytes(dados[0][1])
            assunto = _decodificar(msg.get("Subject", "(sem assunto)"))
            de = _decodificar(msg.get("From", "(sem remetente)"))
            data_email = msg.get("Date", "(sem data)")
            resultado.append(f"[{i}] De: {de} | Assunto: {assunto} | Data: {data_email}")

        mail.logout()
        return {"status": "ok", "result": "\n".join(resultado)}
    except Exception as e:
        print(f"[EMAIL_LIST] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_read")
def email_read(data: EmailRead):
    print(f"[EMAIL_READ] indice={data.indice} pasta={data.pasta}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta)
        status, mensagens = mail.search(None, "ALL")
        ids = mensagens[0].split()
        ids_recentes = ids[::-1]

        if data.indice >= len(ids_recentes):
            return {"status": "erro", "result": f"Indice {data.indice} fora do range (tem {len(ids_recentes)} emails)"}

        eid = ids_recentes[data.indice]
        status, dados = mail.fetch(eid, "(RFC822)")
        msg = email_lib.message_from_bytes(dados[0][1])

        assunto = _decodificar(msg.get("Subject", "(sem assunto)"))
        de = _decodificar(msg.get("From", "(sem remetente)"))

        corpo = ""
        if msg.is_multipart():
            for parte in msg.walk():
                if parte.get_content_type() == "text/plain":
                    corpo = parte.get_payload(decode=True).decode("utf-8", errors="ignore")
                    break
        else:
            corpo = msg.get_payload(decode=True).decode("utf-8", errors="ignore")

        mail.logout()
        return {"status": "ok", "result": f"De: {de}\nAssunto: {assunto}\n\n{corpo[:3000]}"}
    except Exception as e:
        print(f"[EMAIL_READ] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_send")
def email_send(data: EmailSend):
    print(f"[EMAIL_SEND] para={data.para!r} assunto={data.assunto!r}")
    try:
        msg = EmailMessage()
        msg["From"] = _gmail_user()
        msg["To"] = data.para
        msg["Subject"] = data.assunto
        msg.set_content(data.corpo)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(_gmail_user(), _gmail_app_password())
            smtp.send_message(msg)

        return {"status": "ok", "result": f"Email enviado para {data.para}"}
    except Exception as e:
        print(f"[EMAIL_SEND] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_mark_read")
def email_mark_read(data: EmailMark):
    print(f"[EMAIL_MARK_READ] indice={data.indice}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta)
        status, mensagens = mail.search(None, "ALL")
        ids = mensagens[0].split()
        ids_recentes = ids[::-1]

        if data.indice >= len(ids_recentes):
            return {"status": "erro", "result": f"Indice {data.indice} fora do range"}

        eid = ids_recentes[data.indice]
        mail.store(eid, "+FLAGS", "\\Seen")
        mail.logout()
        return {"status": "ok", "result": f"Email {data.indice} marcado como lido"}
    except Exception as e:
        print(f"[EMAIL_MARK_READ] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_mark_unread")
def email_mark_unread(data: EmailMark):
    print(f"[EMAIL_MARK_UNREAD] indice={data.indice}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta)
        status, mensagens = mail.search(None, "ALL")
        ids = mensagens[0].split()
        ids_recentes = ids[::-1]

        if data.indice >= len(ids_recentes):
            return {"status": "erro", "result": f"Indice {data.indice} fora do range"}

        eid = ids_recentes[data.indice]
        mail.store(eid, "-FLAGS", "\\Seen")
        mail.logout()
        return {"status": "ok", "result": f"Email {data.indice} marcado como NAO lido"}
    except Exception as e:
        print(f"[EMAIL_MARK_UNREAD] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_move")
def email_move(data: EmailMove):
    print(f"[EMAIL_MOVE] indice={data.indice}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta_origem)
        status, mensagens = mail.search(None, "ALL")
        ids = mensagens[0].split()
        ids_recentes = ids[::-1]

        if data.indice >= len(ids_recentes):
            return {"status": "erro", "result": f"Indice {data.indice} fora do range"}

        eid = ids_recentes[data.indice]
        mail.copy(eid, data.pasta_destino)
        mail.store(eid, "+FLAGS", "\\Deleted")
        mail.expunge()
        mail.logout()
        return {"status": "ok", "result": f"Email {data.indice} movido para {data.pasta_destino}"}
    except Exception as e:
        print(f"[EMAIL_MOVE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_delete")
def email_delete(data: EmailDelete):
    print(f"[EMAIL_DELETE] indice={data.indice}")
    try:
        mail = _conectar_imap()
        trash = _get_trash_folder(mail)
        mail.select(data.pasta)
        status, mensagens = mail.search(None, "ALL")
        ids = mensagens[0].split()
        ids_recentes = ids[::-1]

        if data.indice >= len(ids_recentes):
            return {"status": "erro", "result": f"Indice {data.indice} fora do range"}

        eid = ids_recentes[data.indice]
        mail.copy(eid, trash)
        mail.store(eid, "+FLAGS", "\\Deleted")
        mail.expunge()
        mail.logout()
        return {"status": "ok", "result": f"Email {data.indice} movido para a Lixeira"}
    except Exception as e:
        print(f"[EMAIL_DELETE] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_search")
def email_search(data: EmailSearch):
    print(f"[EMAIL_SEARCH] termo={data.termo!r}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta)
        status, mensagens = mail.search(None, f'(OR SUBJECT "{data.termo}" BODY "{data.termo}")')
        if status != "OK" or not mensagens[0]:
            mail.logout()
            return {"status": "ok", "result": f"Nenhum email encontrado com {data.termo!r}"}

        ids = mensagens[0].split()
        ids_recentes = ids[-data.quantidade:][::-1]

        resultado = []
        for i, eid in enumerate(ids_recentes):
            status, dados = mail.fetch(eid, "(RFC822)")
            msg = email_lib.message_from_bytes(dados[0][1])
            assunto = _decodificar(msg.get("Subject", "(sem assunto)"))
            de = _decodificar(msg.get("From", "(sem remetente)"))
            data_email = msg.get("Date", "(sem data)")
            resultado.append(f"[{i}] De: {de} | Assunto: {assunto} | Data: {data_email}")

        mail.logout()
        if not resultado:
            return {"status": "ok", "result": f"Nenhum email encontrado com {data.termo!r}"}
        return {"status": "ok", "result": "\n".join(resultado)}
    except Exception as e:
        print(f"[EMAIL_SEARCH] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router.post("/email_reply")
def email_reply(data: EmailReply):
    print(f"[EMAIL_REPLY] indice={data.indice}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta)
        status, mensagens = mail.search(None, "ALL")
        ids = mensagens[0].split()
        ids_recentes = ids[::-1]

        if data.indice >= len(ids_recentes):
            return {"status": "erro", "result": f"Indice {data.indice} fora do range"}

        eid = ids_recentes[data.indice]
        status, dados = mail.fetch(eid, "(RFC822)")
        msg_original = email_lib.message_from_bytes(dados[0][1])

        assunto_original = _decodificar(msg_original.get("Subject", ""))
        de_original = msg_original.get("From", "")
        message_id_original = msg_original.get("Message-ID", "")

        mail.logout()

        msg = EmailMessage()
        msg["From"] = _gmail_user()
        msg["To"] = de_original
        msg["Subject"] = f"Re: {assunto_original}"
        if message_id_original:
            msg["In-Reply-To"] = message_id_original
            msg["References"] = message_id_original
        msg.set_content(data.corpo)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(_gmail_user(), _gmail_app_password())
            smtp.send_message(msg)

        return {"status": "ok", "result": f"Resposta enviada para {de_original}"}
    except Exception as e:
        print(f"[EMAIL_REPLY] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}


@router_delete_by_search.post("/email_delete_by_search")
def email_delete_by_search(data: EmailDeleteBySearch):
    print(f"[EMAIL_DELETE_BY_SEARCH] termo={data.termo!r}")
    try:
        mail = _conectar_imap()
        mail.select(data.pasta)
        status, mensagens = mail.search(None, f'(OR SUBJECT "{data.termo}" BODY "{data.termo}")')

        if status != "OK" or not mensagens[0]:
            mail.logout()
            return {"status": "ok", "result": f"Nenhum email encontrado com {data.termo!r}"}

        ids = mensagens[0].split()
        ids_recentes = ids[-data.limite:][::-1]
        trash = _get_trash_folder(mail)

        apagados = 0
        for eid in ids_recentes:
            try:
                mail.copy(eid, trash)
                mail.store(eid, "+FLAGS", "\\Deleted")
                apagados += 1
            except Exception:
                pass

        mail.expunge()
        mail.logout()
        return {"status": "ok", "result": f"{apagados} email(s) com {data.termo!r} movidos para a Lixeira"}
    except Exception as e:
        print(f"[EMAIL_DELETE_BY_SEARCH] ERRO: {e}")
        return {"status": "erro", "result": f"Erro: {type(e).__name__}: {e}"}
