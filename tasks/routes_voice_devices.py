# -*- coding: utf-8 -*-
"""Rotas do próximo bloco local: WhatsApp por voz + ponte de aparelhos.

Autenticação continua no middleware global de agent.py. Contatos vêm
do pedido (agenda do usuário); nada é enviado sem confirmação e o
link wa.me só deixa a mensagem pronta na conta do próprio usuário.
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

import json
import re

from tasks import user_data
from tasks.device_bridge import DeviceBridge
from tasks.whatsapp_voice import WhatsAppVoiceFlow

router = APIRouter()
_bridge = DeviceBridge()
_fluxos: dict[str, WhatsAppVoiceFlow] = {}


class WhatsAppStart(BaseModel):
    frase: str
    contatos: list[dict] = []
    sessao: str = "principal"


class WhatsAppAnswer(BaseModel):
    frase: str
    sessao: str = "principal"


def _contatos_path():
    return user_data.data_dir() / "whatsapp_contacts.json"


def contatos_guardados() -> list[dict]:
    try:
        dados = json.loads(_contatos_path().read_text(encoding="utf-8"))
        return dados if isinstance(dados, list) else []
    except Exception:
        return []


@router.get("/whatsapp-voice/contacts")
def whatsapp_contacts():
    return {"status": "ok", "contatos": contatos_guardados()}


@router.post("/whatsapp-voice/contacts")
def whatsapp_contacts_save(body: dict):
    nome = str((body or {}).get("nome") or "").strip()[:80]
    numero = re.sub(r"\D", "", str((body or {}).get("numero") or ""))
    if not nome or not 8 <= len(numero) <= 15:
        return {"status": "erro",
                "result": "nome e número com código do país são obrigatórios"}
    contatos = [c for c in contatos_guardados()
                if c.get("numero") != numero]
    contatos.append({"nome": nome, "numero": numero})
    caminho = _contatos_path()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(contatos, ensure_ascii=False),
                       encoding="utf-8")
    return {"status": "ok", "contatos": contatos}


@router.post("/whatsapp-voice/contacts/remove")
def whatsapp_contacts_remove(body: dict):
    numero = re.sub(r"\D", "", str((body or {}).get("numero") or ""))
    contatos = [c for c in contatos_guardados()
                if c.get("numero") != numero]
    _contatos_path().write_text(json.dumps(contatos, ensure_ascii=False),
                                 encoding="utf-8")
    return {"status": "ok", "contatos": contatos}


@router.post("/whatsapp-voice/start")
def whatsapp_start(body: WhatsAppStart):
    fluxo = WhatsAppVoiceFlow(body.contatos or contatos_guardados())
    _fluxos[body.sessao] = fluxo
    return fluxo.start(body.frase)


@router.post("/whatsapp-voice/answer")
def whatsapp_answer(body: WhatsAppAnswer):
    fluxo = _fluxos.get(body.sessao)
    if fluxo is None:
        return {"estado": "sem_fluxo", "fala": "Nenhum pedido em curso."}
    return fluxo.answer(body.frase)


class PairCode(BaseModel):
    nome: str
    permissoes: list[str] | None = None


class Pair(BaseModel):
    codigo: str


class DeviceEvent(BaseModel):
    device_id: str
    token: str
    evento: dict


@router.post("/devices/pair-code")
def devices_pair_code(body: PairCode):
    kwargs = {"permissoes": body.permissoes} if body.permissoes is not None else {}
    return _bridge.gerar_codigo(body.nome, **kwargs)


@router.post("/devices/pair")
def devices_pair(body: Pair):
    return _bridge.parear(body.codigo)


@router.post("/devices/event")
def devices_event(body: DeviceEvent):
    return _bridge.enviar_evento(body.device_id, body.token, body.evento)


@router.get("/devices/status")
def devices_status():
    return _bridge.status()


class Revoke(BaseModel):
    device_id: str


@router.post("/devices/revoke")
def devices_revoke(body: Revoke):
    return {"ok": _bridge.revogar(body.device_id)}


class DevicePoll(BaseModel):
    device_id: str
    token: str


@router.post("/devices/poll")
def devices_poll(body: DevicePoll):
    return _bridge.buscar(body.device_id, body.token)


class DeviceSend(BaseModel):
    device_id: str
    evento: dict


@router.post("/devices/send")
def devices_send(body: DeviceSend):
    return _bridge.enviar_para(body.device_id, body.evento)
