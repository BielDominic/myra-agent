# -*- coding: utf-8 -*-
"""Extras de vida diária da Myra (bloco aprovado por Gabriel).

Hold-to-talk (frontend), retorno de ausência, modo reunião, clipboard
inteligente, dormir/resumo, reagir ao contexto, personalidade, posição
por tela e aprendizagem de comportamento diário — esta última só com
consentimento visível (tasks.learning), corrigível e esquecível, e
aplicada no widget e na plataforma via /daily-life/status.
Tudo local, em JSON na pasta de dados; nada sai da máquina.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from tasks.user_data import data_dir

PERSONALIDADES = ("equilibrada", "direta", "calorosa", "engracada",
                  "formal", "coach")
_TOM = {
    "equilibrada": "tom equilibrado, claro e prestativo",
    "direta": "respostas curtas e diretas, sem rodeios",
    "calorosa": "tom caloroso e acolhedor",
    "engracada": "leve, com humor ocasional sem perder a precisão",
    "formal": "tom formal e profissional",
    "coach": "tom de coach: motivador, com próximos passos concretos",
}


def _path() -> Path:
    return data_dir() / "daily_life.json"


def _load() -> dict:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(state: dict) -> dict:
    _path().parent.mkdir(parents=True, exist_ok=True)
    _path().write_text(json.dumps(state, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    return state


def registrar_evento(tipo: str, texto: str) -> dict:
    state = _load()
    eventos = state.setdefault("eventos", [])
    eventos.append({"tipo": str(tipo)[:40], "texto": str(texto)[:300],
                    "ts": time.time()})
    state["eventos"] = eventos[-300:]
    state["ultima_atividade"] = time.time()
    _save(state)
    return {"ok": True}


def definir_personalidade(nome: str) -> dict:
    nome = str(nome or "").strip().lower()
    if nome not in PERSONALIDADES:
        raise ValueError("personalidade inválida; opções: " +
                         ", ".join(PERSONALIDADES))
    state = _load()
    state["personalidade"] = nome
    _save(state)
    return {"personalidade": nome, "tom": _TOM[nome]}


def instrucao_personalidade() -> str:
    nome = _load().get("personalidade") or "equilibrada"
    return f"Personalidade escolhida pelo usuário ({nome}): {_TOM[nome]}."


def modo_reuniao(ativo: bool | None = None) -> dict:
    """Reunião: mascote quieto, avisos segurados, notas no fim."""
    state = _load()
    if ativo is not None:
        state["reuniao"] = {"ativo": bool(ativo),
                            "desde": time.time() if ativo else None}
        _save(state)
        registrar_evento("reuniao",
                         "Modo reunião ligado" if ativo else
                         "Modo reunião desligado")
    atual = _load().get("reuniao") or {"ativo": False, "desde": None}
    return {**atual, "avisos_segurados": bool(atual.get("ativo"))}


def clipboard_registrar(texto: str) -> dict:
    """Histórico inteligente só se o usuário ligou (opt-in visível)."""
    state = _load()
    if not state.get("clipboard_ativo"):
        return {"guardado": False,
                "motivo": "histórico da área de transferência desligado"}
    texto = str(texto or "").strip()
    if not texto:
        return {"guardado": False, "motivo": "vazio"}
    hist = state.setdefault("clipboard", [])
    if not hist or hist[-1]["texto"] != texto[:2000]:
        hist.append({"texto": texto[:2000], "ts": time.time()})
    state["clipboard"] = hist[-50:]
    _save(state)
    return {"guardado": True, "total": len(state["clipboard"])}


def clipboard_definir(ativo: bool) -> dict:
    state = _load()
    state["clipboard_ativo"] = bool(ativo)
    if not ativo:
        state["clipboard"] = []  # desligar apaga o histórico
    _save(state)
    return {"clipboard_ativo": bool(ativo)}


def posicao_tela(tela: str, x=None, y=None) -> dict:
    """Lembra a posição do widget por tela/monitor."""
    state = _load()
    posicoes = state.setdefault("posicoes", {})
    chave = str(tela or "principal")[:80]
    if x is not None and y is not None:
        posicoes[chave] = {"x": int(x), "y": int(y), "ts": time.time()}
        _save(state)
    return {"tela": chave, "posicao": posicoes.get(chave),
            "todas": posicoes}


def _resumo_eventos(desde: float, titulo: str) -> dict:
    eventos = [e for e in _load().get("eventos", []) if e["ts"] >= desde]
    if not eventos:
        texto = f"{titulo}: nada aconteceu nesse período."
    else:
        linhas = [f"- {e['texto']}" for e in eventos[-20:]]
        texto = f"{titulo} ({len(eventos)} evento(s)):\n" + "\n".join(linhas)
    return {"resumo": texto, "eventos": len(eventos)}


def retorno_ausencia(ausente_desde: float | None = None) -> dict:
    state = _load()
    ultima = state.get("ultima_atividade") or time.time()
    desde = float(ausente_desde if ausente_desde is not None else ultima)
    minutos = max(0, int((time.time() - desde) / 60))
    out = _resumo_eventos(desde, f"Enquanto você esteve fora "
                                 f"(~{minutos} min)")
    state["ultima_atividade"] = time.time()
    _save(state)
    return {**out, "ausencia_minutos": minutos}


def dormir_resumo() -> dict:
    """Resumo do dia ao dormir + marca o sono; acordar mostra o resumo."""
    hoje = time.time() - (time.time() % 86400)
    out = _resumo_eventos(hoje, "Resumo do dia")
    state = _load()
    state["dormindo_desde"] = time.time()
    state["ultimo_resumo_dia"] = out["resumo"]
    _save(state)
    return {**out, "dormindo": True}


def acordar() -> dict:
    state = _load()
    desde = state.pop("dormindo_desde", None)
    _save(state)
    if not desde:
        return {"dormindo": False, "resumo": "A Myra não estava dormindo."}
    return {"dormindo": False,
            **_resumo_eventos(desde, "Enquanto a Myra dormia")}


def reagir_contexto(contexto: str) -> dict:
    """Reação curta e honesta ao contexto atual (sem inventar tela)."""
    texto = str(contexto or "").strip()
    if not texto:
        return {"reacao": "Sem contexto visível agora — diga o que "
                          "você está fazendo e eu acompanho."}
    baixo = texto.lower()
    if any(p in baixo for p in ("reunião", "reuniao", "call", "meet",
                                "zoom", "teams")):
        reacao = ("Parece reunião: fico quieta, seguro avisos e posso "
                  "gerar notas no fim.")
        sugestao = "reuniao"
    elif any(p in baixo for p in ("código", "codigo", "erro", "bug",
                                  "terminal")):
        reacao = "Contexto de código: posso revisar, explicar o erro ou testar."
        sugestao = "codigo"
    elif any(p in baixo for p in ("música", "musica", "spotify",
                                  "youtube", "deezer")):
        reacao = "Música tocando: danço no compacto e controlo o player."
        sugestao = "musica"
    else:
        reacao = f"Entendi o contexto: {texto[:120]}. Posso ajudar nisso."
        sugestao = "geral"
    registrar_evento("contexto", texto[:200])
    return {"reacao": reacao, "sugestao": sugestao}


# --- Aprendizagem de comportamento diário (consentimento visível) ---

def aprender_comportamento(titulo: str, conteudo: str) -> dict:
    """Só aprende com consentimento ligado; senão erro claro."""
    from tasks import learning
    return learning.aprender(titulo, conteudo, fonte="comportamento-diario",
                             confianca=0.8)


def corrigir_comportamento(memory_id, titulo: str, conteudo: str) -> dict:
    from tasks import learning
    learning.esquecer(memory_id)
    return learning.aprender(titulo, conteudo,
                             fonte="comportamento-diario-corrigido",
                             confianca=1.0)


def esquecer_comportamento(memory_id) -> dict:
    from tasks import learning
    return learning.esquecer(memory_id)


def status() -> dict:
    from tasks import learning
    state = _load()
    consent = learning.estado_consentimento()
    return {
        "personalidade": state.get("personalidade") or "equilibrada",
        "personalidades": list(PERSONALIDADES),
        "tom": instrucao_personalidade(),
        "reuniao": modo_reuniao(),
        "clipboard_ativo": bool(state.get("clipboard_ativo")),
        "clipboard_total": len(state.get("clipboard") or []),
        "posicoes": state.get("posicoes") or {},
        "dormindo": bool(state.get("dormindo_desde")),
        "aprendizagem": {
            **consent,
            "visivel": True,
            "comportamentos": [p for p in learning.listar_preferencias()
                               if "comportamento" in
                               str(p.get("fonte") or "")],
            "pendentes": learning.listar_pendentes(),
        },
    }
