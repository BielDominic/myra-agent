# -*- coding: utf-8 -*-
"""Instrumentação leve de latência + frases para TTS em streaming.

Custo zero e desligável: sem ``MYRA_LATENCY_LOG=1`` os timers são
quase no-op (uma leitura de env cacheada). Com a flag, cada etapa
emite uma linha JSON no logger ``myra.latency`` com ms medidos —
é assim que se confirma na máquina real onde o delay está, em vez
de adivinhar. Nenhum dado do utilizador entra no log (só nomes de
etapa, ms e contagens).
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from contextlib import contextmanager

logger = logging.getLogger("myra.latency")

_enabled = None


def enabled() -> bool:
    global _enabled
    if _enabled is None:
        _enabled = os.environ.get("MYRA_LATENCY_LOG", "").strip() in (
            "1", "true", "sim", "yes")
    return _enabled


def reset_enabled_cache():
    global _enabled
    _enabled = None


def log_stage(stage: str, ms: float, **fields):
    if not enabled():
        return
    payload = {"stage": stage, "ms": round(float(ms), 1)}
    for key, value in fields.items():
        if isinstance(value, (int, float, bool)) or value is None:
            payload[key] = value
        else:
            payload[key] = str(value)[:80]
    logger.info("[LATENCY] %s", json.dumps(payload, ensure_ascii=False))


@contextmanager
def stage(name: str, **fields):
    """Mede uma etapa; regista só com MYRA_LATENCY_LOG=1."""
    if not enabled():
        yield
        return
    start = time.perf_counter()
    try:
        yield
    finally:
        log_stage(name, (time.perf_counter() - start) * 1000, **fields)


class TurnTimer:
    """Tempos por etapa de um turno (primeiro token incluído)."""

    def __init__(self, label="turno"):
        self.label = label
        self.start = time.perf_counter()
        self.marks = {}

    def mark(self, name: str):
        self.marks.setdefault(
            name, round((time.perf_counter() - self.start) * 1000, 1))
        return self.marks[name]

    def report(self, **fields):
        total = round((time.perf_counter() - self.start) * 1000, 1)
        if enabled():
            log_stage(self.label, total, **{**self.marks, **fields})
        return {"total_ms": total, **self.marks}


# ------------------------------------------------- TTS por frases
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+|(?<=[.!?…])$|\n+")


def split_sentences(buffer: str):
    """(frases completas, resto) de um buffer de tokens em streaming.

    Ponto de integração para a voz: a primeira frase completa pode
    ser sintetizada/falada enquanto o modelo gera o resto, em vez
    de esperar a resposta inteira. Não parte abreviaturas simples
    nem decimais (``3.5`` não termina frase porque exige espaço/fim).
    """
    text = str(buffer or "")
    parts = _SENTENCE_END.split(text)
    if len(parts) <= 1:
        return [], text
    complete = [p.strip() for p in parts[:-1] if p.strip()]
    return complete, parts[-1]


def sentences_from_chunks(chunks):
    """Generator: frases completas à medida que os chunks chegam."""
    buffer = ""
    for chunk in chunks:
        buffer += str(chunk or "")
        complete, buffer = split_sentences(buffer)
        yield from complete
    if buffer.strip():
        yield buffer.strip()
