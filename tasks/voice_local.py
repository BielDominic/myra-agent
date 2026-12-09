# -*- coding: utf-8 -*-
"""Voz 100% local e gratuita para a Hey Myra (STT Whisper + TTS Piper).

Nada é fingido: se o motor não estiver instalado, o estado diz isso e
como instalar de graça; a Web Speech do WebView continua como reserva.
- STT: faster-whisper (pip, requirements-audio.txt) ou whisper.cpp
  (binário whisper-cli + MYRA_WHISPER_CPP_MODEL).
- TTS: Piper (binário ``piper`` + modelo de voz em MYRA_PIPER_MODEL,
  ex.: pt_BR-faber-medium.onnx, gratuito). Sem modelo, sem síntese.
"""
from __future__ import annotations

import base64
import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def _piper_model() -> str:
    return os.environ.get("MYRA_PIPER_MODEL", "").strip()


def status() -> dict:
    whisper_py = importlib.util.find_spec("faster_whisper") is not None
    whisper_cpp = bool(shutil.which("whisper-cli") or shutil.which("whisper-cpp"))
    modelo_cpp = os.environ.get("MYRA_WHISPER_CPP_MODEL", "").strip()
    piper = bool(shutil.which("piper"))
    modelo_piper = _piper_model()
    stt_pronto = whisper_py or (whisper_cpp and bool(modelo_cpp)
                                and Path(modelo_cpp).is_file())
    tts_pronto = piper and bool(modelo_piper) and Path(modelo_piper).is_file()
    return {
        "stt": {
            "pronto": stt_pronto,
            "motor": ("faster-whisper" if whisper_py else
                      "whisper.cpp" if stt_pronto else None),
            "modelo": os.environ.get("MYRA_WHISPER_MODEL", "small"),
            "instalar_pt": "pip install -r requirements/requirements-audio.txt "
                           "(grátis; o modelo baixa uma vez e depois é offline)",
        },
        "tts": {
            "pronto": tts_pronto,
            "motor": "piper" if tts_pronto else None,
            "modelo": Path(modelo_piper).name if modelo_piper else None,
            "instalar_pt": "instale o Piper (grátis, open source) e aponte "
                           "MYRA_PIPER_MODEL para uma voz pt-BR .onnx",
        },
        "reserva": "Web Speech do WebView (grátis, sem chave)",
    }


def transcrever_audio_bytes(dados: bytes, extensao: str = ".wav") -> dict:
    """Transcreve áudio localmente; erro honesto se nenhum motor houver."""
    if not dados:
        raise ValueError("áudio vazio")
    if len(dados) > 25 * 1024 * 1024:
        raise ValueError("áudio maior que 25 MB")
    ext = extensao if extensao.startswith(".") else f".{extensao}"
    if ext not in {".wav", ".mp3", ".ogg", ".webm", ".m4a", ".flac"}:
        raise ValueError(f"formato de áudio não suportado: {ext}")
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        tmp.write(dados)
        caminho = Path(tmp.name)
    try:
        from tasks.file_reader import _transcribe_audio
        texto, motor = _transcribe_audio(caminho)
    finally:
        caminho.unlink(missing_ok=True)
    if not texto:
        raise RuntimeError(
            f"transcrição local indisponível ({motor}). "
            + status()["stt"]["instalar_pt"])
    return {"texto": texto, "motor": motor, "local": True}


def sintetizar(texto: str) -> dict:
    """Sintetiza fala com Piper local; devolve WAV em base64."""
    texto = str(texto or "").strip()
    if not texto:
        raise ValueError("texto vazio")
    estado = status()["tts"]
    if not estado["pronto"]:
        raise RuntimeError("voz local (Piper) não instalada. "
                           + estado["instalar_pt"])
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        destino = Path(tmp.name)
    try:
        proc = subprocess.run(
            ["piper", "--model", _piper_model(), "--output_file", str(destino)],
            input=texto.encode("utf-8"), capture_output=True, timeout=120)
        if proc.returncode != 0 or not destino.is_file() or destino.stat().st_size == 0:
            raise RuntimeError("Piper falhou ao sintetizar a voz")
        dados = destino.read_bytes()
    finally:
        destino.unlink(missing_ok=True)
    return {"audio_base64": base64.b64encode(dados).decode("ascii"),
            "formato": "wav", "motor": "piper", "local": True}
