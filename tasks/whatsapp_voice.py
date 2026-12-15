# -*- coding: utf-8 -*-
"""WhatsApp por voz — fluxo determinístico e seguro (próximo bloco local).

Inspirado apenas na ideia funcional vista em vídeo público; nenhum
código/marca de terceiros. Rota distribuível: resolve contato,
desambigua, lê de volta, exige confirmação falada e abre o link
oficial wa.me pré-preenchido. O link nunca envia sozinho: quem
aperta enviar é o usuário, na conta dele. Envio mãos-livres por
cliente não oficial fica fora: risco de ban do número.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote


def _norm(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[,;.!?]", " ", texto.lower())).strip()


_PADRAO = re.compile(
    r"^(?:manda|envia|mandar|enviar)\s+(?:mensagem\s+)?"
    r"(?:para|pro|pra|ao|a)\s+(.+?)\s+no\s+whatsapp"
    r"(?:\s+(?:pergunta|perguntando|dizendo|fala|falando)\s+(.+))?$")


def parse_intent(frase: str) -> dict | None:
    """Intenção rápida sem LLM; None se não for pedido de WhatsApp."""
    bruto = str(frase or "").strip().rstrip(".!?")
    m = _PADRAO.match(_norm(bruto))
    if not m:
        return None
    contato = m.group(1).strip()
    mensagem = (m.group(2) or "").strip()
    if mensagem:
        mensagem = mensagem[0].upper() + mensagem[1:]
        if not mensagem.endswith(("?", "!", ".")):
            mensagem += "?" if _norm(mensagem).startswith(
                ("voce", "vc", "vai", "quer", "pode", "esta", "ta")) else "."
    return {"intencao": "enviar_whatsapp", "contato": contato,
            "mensagem": mensagem}


def resolve_contacts(nome: str, contatos: list[dict]) -> list[dict]:
    """Candidatos plausíveis, melhores primeiro. Nunca chuta entre iguais."""
    alvo = _norm(nome)
    if not alvo:
        return []
    exatos, comecam, contem = [], [], []
    for c in contatos:
        n = _norm(c.get("nome", ""))
        if n == alvo:
            exatos.append(c)
        elif n.startswith(alvo + " "):
            comecam.append(c)
        elif alvo in n.split():
            contem.append(c)
    ordena = lambda xs: sorted(  # noqa: E731
        xs, key=lambda c: -(c.get("recencia") or 0))
    return ordena(exatos) + ordena(comecam) + ordena(contem)


class WhatsAppVoiceFlow:
    """Estados: contato -> mensagem -> confirmacao -> pronto_para_enviar."""

    def __init__(self, contatos: list[dict]):
        self.contatos = contatos
        self.estado = "inicio"
        self.contato = None
        self.mensagem = ""
        self.candidatos: list[dict] = []

    def _pergunta_contato(self):
        nomes = []
        for c in self.candidatos:
            rotulo = c["nome"]
            if sum(1 for x in self.candidatos if _norm(x["nome"]) == _norm(rotulo)) > 1:
                digitos = "".join(ch for ch in str(c.get("numero") or "") if ch.isdigit())
                if digitos:
                    rotulo += f" (final {digitos[-4:]})"
            nomes.append(rotulo)
        self.estado = "contato"
        return {"estado": self.estado,
                "fala": "Qual deles? " + " ou ".join(nomes) + "?",
                "opcoes": nomes}

    def start(self, frase: str) -> dict:
        intent = parse_intent(frase)
        if not intent:
            return {"estado": "sem_intencao", "fala": ""}
        self.mensagem = intent["mensagem"]
        self.candidatos = resolve_contacts(intent["contato"], self.contatos)
        if not self.candidatos:
            self.estado = "contato"
            return {"estado": self.estado,
                    "fala": f"Não achei {intent['contato']} nos seus contatos. "
                            "Qual é o nome completo?",
                    "opcoes": []}
        if len(self.candidatos) > 1 and (_norm(self.candidatos[0]["nome"]) != _norm(intent["contato"]) or _norm(self.candidatos[1]["nome"]) == _norm(self.candidatos[0]["nome"])):
            return self._pergunta_contato()
        self.contato = self.candidatos[0]
        return self._proximo()

    def _proximo(self):
        if not self.mensagem:
            self.estado = "mensagem"
            return {"estado": self.estado,
                    "fala": f"O que eu mando para {self.contato['nome']}?",
                    "opcoes": []}
        self.estado = "confirmacao"
        return {"estado": self.estado,
                "fala": f"Para {self.contato['nome']}: "
                        f"“{self.mensagem}”. Posso mandar?",
                "opcoes": ["Sim, manda", "Não"]}

    def answer(self, frase: str) -> dict:
        texto = _norm(frase)
        if texto in ("cancela", "cancelar", "nao", "não", "para"):
            self.estado = "cancelado"
            return {"estado": self.estado, "fala": "Cancelado, não mandei nada."}
        if self.estado == "contato":
            escolha = None
            ordinais = {"primeiro": 0, "segundo": 1, "terceiro": 2,
                        "quarto": 3, "ultimo": -1, "último": -1}
            for palavra, idx in ordinais.items():
                if palavra in texto and self.candidatos:
                    escolha = self.candidatos[idx]
                    break
            if escolha is None:
                achados = [c for c in self.candidatos
                           if _norm(c["nome"]) in texto
                           or texto in _norm(c["nome"])]
                if len(achados) == 1:
                    escolha = achados[0]
            if escolha is None:
                return self._pergunta_contato()
            self.contato = escolha
            return self._proximo()
        if self.estado == "mensagem":
            self.mensagem = str(frase).strip()
            return self._proximo()
        if self.estado == "confirmacao":
            if texto in ("sim", "manda", "sim manda", "envia", "confirma",
                         "pode mandar", "isso"):
                numero = re.sub(r"\D", "", str(self.contato.get("numero", "")))
                if not numero:
                    return {"estado": "erro",
                            "fala": "Esse contato não tem número guardado."}
                self.estado = "pronto_para_enviar"
                return {"estado": self.estado,
                        "fala": "Deixei pronto no WhatsApp para você "
                                "apertar enviar.",
                        "url": f"https://wa.me/{numero}?text={quote(self.mensagem)}",
                        "contato": self.contato["nome"]}
            return {"estado": self.estado,
                    "fala": "Não entendi. Diga “manda” para confirmar "
                            "ou “cancela”."}
        return {"estado": self.estado, "fala": ""}
