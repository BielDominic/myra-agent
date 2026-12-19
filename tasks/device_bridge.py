# -*- coding: utf-8 -*-
"""Ponte entre aparelhos do próprio usuário (próximo bloco local).

Um mouse/teclado, área de transferência e arquivos entre os
aparelhos pareados. Implementação própria da Myra: pareamento por
código curto com validade, token guardado só como hash, permissões
por aparelho (mouse/teclado/clipboard/arquivos) e fila de eventos
validada. O transporte de rede e o agente em cada sistema entram
atrás desta interface; sem aparelho pareado, nada é aceito.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

PERMISSOES = ("mouse", "teclado", "clipboard", "arquivos")
_EVENTOS = {"mouse_move", "mouse_click", "mouse_scroll", "key",
            "clipboard_text", "file_offer"}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class DeviceBridge:
    def __init__(self, agora=time.time, persistir=True):
        self._agora = agora
        self._codigos: dict[str, dict] = {}
        self.aparelhos: dict[str, dict] = {}
        self.fila: list[dict] = []
        self._persistir = persistir
        if persistir:
            try:
                from tasks import user_data
                dados = json.loads((user_data.data_dir() /
                    "device_bridge.json").read_text(encoding="utf-8"))
                self.aparelhos = dados.get("aparelhos") or {}
            except Exception:
                pass

    def _salvar(self):
        if not self._persistir:
            return
        try:
            from tasks import user_data
            caminho = user_data.data_dir() / "device_bridge.json"
            caminho.parent.mkdir(parents=True, exist_ok=True)
            tmp = caminho.with_suffix(".tmp")
            tmp.write_text(json.dumps({"aparelhos": self.aparelhos}),
                           encoding="utf-8")
            tmp.replace(caminho)
        except OSError:
            pass

    def gerar_codigo(self, nome: str, permissoes=PERMISSOES,
                     validade_s: int = 300) -> dict:
        codigo = f"{secrets.randbelow(1_000_000):06d}"
        self._codigos[codigo] = {
            "nome": str(nome)[:60],
            "permissoes": [p for p in permissoes if p in PERMISSOES],
            "expira": self._agora() + validade_s}
        return {"codigo": codigo, "validade_s": validade_s}

    def parear(self, codigo: str) -> dict:
        dados = self._codigos.pop(str(codigo), None)
        if not dados or dados["expira"] < self._agora():
            return {"ok": False, "erro": "código inválido ou expirado"}
        device_id = secrets.token_hex(8)
        token = secrets.token_urlsafe(32)
        self.aparelhos[device_id] = {
            "nome": dados["nome"], "permissoes": dados["permissoes"],
            "token_hash": _hash(token), "criado": self._agora()}
        self._salvar()
        return {"ok": True, "device_id": device_id, "token": token,
                "permissoes": dados["permissoes"]}

    def _autorizado(self, device_id: str, token: str, permissao: str) -> bool:
        ap = self.aparelhos.get(device_id)
        return bool(ap and permissao in ap["permissoes"]
                    and hmac.compare_digest(ap["token_hash"], _hash(token or "")))

    def enviar_evento(self, device_id: str, token: str, evento: dict) -> dict:
        tipo = str(evento.get("tipo", ""))
        if tipo not in _EVENTOS:
            return {"ok": False, "erro": "evento desconhecido"}
        permissao = ("mouse" if tipo.startswith("mouse") else
                     "teclado" if tipo == "key" else
                     "clipboard" if tipo == "clipboard_text" else "arquivos")
        if not self._autorizado(device_id, token, permissao):
            return {"ok": False, "erro": "aparelho sem permissão"}
        if tipo == "clipboard_text" and len(str(evento.get("texto", ""))) > 100_000:
            return {"ok": False, "erro": "clipboard grande demais"}
        if tipo == "file_offer":
            nome = str(evento.get("nome", ""))
            if not nome or "/" in nome or "\\" in nome or nome.startswith("."):
                return {"ok": False, "erro": "nome de arquivo inválido"}
        item = {"de": device_id, "tipo": tipo,
                "dados": {k: v for k, v in evento.items() if k != "tipo"},
                "quando": self._agora()}
        self.fila.append(item)
        return {"ok": True, "na_fila": len(self.fila)}

    def revogar(self, device_id: str) -> bool:
        ok = self.aparelhos.pop(device_id, None) is not None
        if ok:
            self.fila = [i for i in self.fila
                         if i.get("para") != device_id]
            self._salvar()
        return ok

    def enviar_para(self, device_id: str, evento: dict) -> dict:
        """Host -> aparelho: entra na fila que o agente dele busca."""
        tipo = str(evento.get("tipo", ""))
        if tipo not in _EVENTOS:
            return {"ok": False, "erro": "evento desconhecido"}
        permissao = ("mouse" if tipo.startswith("mouse") else
                     "teclado" if tipo == "key" else
                     "clipboard" if tipo == "clipboard_text" else "arquivos")
        ap = self.aparelhos.get(device_id)
        if not ap or permissao not in ap["permissoes"]:
            return {"ok": False, "erro": "aparelho sem permissão"}
        item = {"id": secrets.token_hex(6), "para": device_id,
                "tipo": tipo,
                "dados": {k: v for k, v in evento.items() if k != "tipo"},
                "quando": self._agora()}
        self.fila.append(item)
        return {"ok": True, "id": item["id"]}

    def buscar(self, device_id: str, token: str) -> dict:
        """Agente do aparelho busca (polling) e confirma recebimento."""
        ap = self.aparelhos.get(device_id)
        if not ap or not hmac.compare_digest(
                ap["token_hash"], _hash(token or "")):
            return {"ok": False, "erro": "aparelho não autorizado"}
        meus = [i for i in self.fila if i.get("para") == device_id]
        self.fila = [i for i in self.fila if i.get("para") != device_id]
        ap["ultimo_contato"] = self._agora()
        return {"ok": True, "eventos": meus}

    def status(self) -> dict:
        return {"aparelhos": [
            {"device_id": i, "nome": a["nome"],
             "permissoes": a["permissoes"]}
            for i, a in self.aparelhos.items()],
            "eventos_na_fila": len(self.fila)}
