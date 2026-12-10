# -*- coding: utf-8 -*-
"""Voz 100% local e gratuita para a Hey Myra (Whisper + Kokoro/Piper).

Nada é fingido: se o motor não estiver instalado, o estado diz isso e
como instalar de graça; a Web Speech do WebView continua como reserva.
- STT: faster-whisper (pip, requirements-audio.txt) ou whisper.cpp
  (binário whisper-cli + MYRA_WHISPER_CPP_MODEL).
- TTS preferido: Kokoro-82M (Apache-2.0, pt-BR/en, CPU/GPU/MPS),
  voz natural com prosódia por frases e pausas. Piper é reserva leve.
"""
from __future__ import annotations

import base64
import importlib.util
import os
import shutil
import subprocess
import io
import re
import tempfile
import wave
from pathlib import Path


def _piper_model() -> str:
    return os.environ.get("MYRA_PIPER_MODEL", "").strip()


def status() -> dict:
    whisper_py = importlib.util.find_spec("faster_whisper") is not None
    whisper_cpp = bool(shutil.which("whisper-cli") or shutil.which("whisper-cpp"))
    modelo_cpp = os.environ.get("MYRA_WHISPER_CPP_MODEL", "").strip()
    piper = bool(shutil.which("piper"))
    kokoro = importlib.util.find_spec("kokoro") is not None
    modelo_piper = _piper_model()
    stt_pronto = whisper_py or (whisper_cpp and bool(modelo_cpp)
                                and Path(modelo_cpp).is_file())
    piper_pronto = piper and bool(modelo_piper) and Path(modelo_piper).is_file()
    tts_pronto = kokoro or piper_pronto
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
            "motor": "kokoro" if kokoro else "piper" if piper_pronto else None,
            "modelo": "Kokoro-82M" if kokoro else Path(modelo_piper).name if modelo_piper else None,
            "licenca": "Apache-2.0" if kokoro else None,
            "vozes": {"pt-br": ["pf_dora", "pm_alex", "pm_santa"],
                      "en-us": ["af_heart", "af_sarah", "am_michael"],
                      "en-gb": ["bf_emma", "bm_george"]},
            "instalar_pt": "pip install -r requirements/requirements-audio.txt "
                           "(Kokoro-82M grátis; baixa ~327 MB uma vez)",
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



VOZES = {"pt-br": ("p", "pm_santa"), "pt": ("p", "pm_santa"),
         "en-us": ("a", "am_michael"), "en": ("a", "am_michael"),
         "en-gb": ("b", "bm_george")}
_pipelines = {}

# --- Prosódia: pausas, ritmo e ênfase variáveis por pontuação ---------
# O Kokoro não aceita SSML nem emoção; a naturalidade vem de segmentar
# o texto e variar pausa/velocidade por tipo de frase. Não fingimos
# emoção humana: é entonação de pergunta/afirmação/exclamação e respiro.
ESTILOS_FALA = {
    "natural": {"velocidade": 1.0, "pausa": 1.0},
    "calma": {"velocidade": 0.94, "pausa": 1.4},
    "animada": {"velocidade": 1.04, "pausa": 0.78},
    "direta": {"velocidade": 1.02, "pausa": 0.62},
}
_PAUSA_BASE = {",": 130, ";": 210, ":": 230, ".": 330, "?": 400,
               "!": 350, "…": 470}
_INTERROGATIVAS = ("como", "quando", "onde", "quem", "qual", "quais",
                   "por que", "porque", "quantos", "quantas", "quanto",
                   "você quer", "voce quer", "quer", "posso",
                   "how", "when", "where", "who", "what", "why", "which")


def _limpar_fala(t: str) -> str:
    t = re.sub(r"```.*?```", " bloco de código. ", t, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"https?://\S+", "link", t)
    t = re.sub(r"R\$\s*([\d.,]+)", r"\1 reais", t)
    t = t.replace("%", " por cento").replace("km/h", " quilômetros por hora")
    t = t.replace("°C", " graus").replace(" & ", " e ")
    t = re.sub(r"[#*_`>|]", " ", t)
    t = t.replace("...", "…").replace(" - ", ", ").replace(" — ", ", ")
    t = re.sub(r"\b(Sr|Sra|Dr|Dra|etc)\.", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def preparar_fala(texto: str, estilo: str = "natural") -> list[dict]:
    """Segmentos faláveis com pausa/ritmo próprios.

    Cada segmento: {texto, pausa_ms (depois dele), velocidade_rel, tipo}.
    **ênfase** e MAIÚSCULAS viram segmento mais lento com respiro em
    volta; pergunta ganha pausa maior e ritmo levemente menor (a
    entonação ascendente vem do '?' que o Kokoro lê); exclamação acelera
    um pouco; reticências alongam a pausa.
    """
    cfg = ESTILOS_FALA.get(str(estilo or "natural").lower(),
                           ESTILOS_FALA["natural"])
    bruto = str(texto or "")
    # **ênfase** preservada como marcador antes da limpeza
    bruto = re.sub(r"\*\*([^*]+)\*\*",
                   lambda m: "\x01" + m.group(1) + "\x02", bruto)
    segmentos: list[dict] = []

    def adicionar(frase: str, enfase: bool = False, paragrafo=False):
        frase = frase.strip()
        if not frase:
            return
        if frase[-1] not in ".!?…,:;":
            baixa = frase.lower()
            frase += "?" if baixa.startswith(_INTERROGATIVAS) else "."
        fim = frase[-1]
        tipo = {"?": "pergunta", "!": "exclamacao", "…": "reticencias",
                ",": "virgula", ";": "ponto-virgula", ":": "dois-pontos"
                }.get(fim, "afirmacao")
        pausa = _PAUSA_BASE.get(fim, 330)
        if paragrafo:
            pausa = max(pausa, 560)
        # variação determinística leve: respiro não é metrônomo
        pausa += (len(frase) * 7) % 41 - 20
        vel = {"pergunta": 0.96, "exclamacao": 1.04,
               "reticencias": 0.92}.get(tipo, 1.0)
        if len(frase) > 160:
            vel *= 0.97
        if enfase:
            vel = max(0.88, vel * 0.92)
            pausa = max(pausa, 300)
            if segmentos:
                segmentos[-1]["pausa_ms"] = max(
                    segmentos[-1]["pausa_ms"], 110)
            tipo = "enfase"
        segmentos.append({
            "texto": frase, "tipo": tipo,
            "pausa_ms": int(pausa * cfg["pausa"]),
            "velocidade_rel": round(vel * cfg["velocidade"], 3)})

    for pi, paragrafo in enumerate(re.split(r"\n\s*\n", bruto)):
        limpo = _limpar_fala(paragrafo)
        frases = [f.strip() for f in
                  re.split(r"(?<=[.!?…])\s+", limpo) if f.strip()]
        for frase in frases:
            # ênfase na frase inteira: fragmentar quebraria a entonação
            enfase = "\x01" in frase
            frase = frase.replace("\x01", "").replace("\x02", "")
            while len(frase) > 150:
                corte = max(frase.rfind(",", 60, 150),
                            frase.rfind(";", 60, 150),
                            frase.rfind(":", 60, 150))
                if corte < 0:
                    break
                adicionar(frase[:corte + 1], enfase)
                frase = frase[corte + 1:].strip()
            adicionar(frase, enfase, paragrafo=pi > 0)
    if segmentos:
        segmentos[-1]["pausa_ms"] = 0
    return segmentos


def preparar_texto_fala(texto: str) -> list[str]:
    """Compatibilidade: só os textos dos segmentos de prosódia."""
    return [s["texto"] for s in preparar_fala(texto)] or \
        ([_limpar_fala(str(texto))] if str(texto).strip() else [])


def _wav_bytes(amostras, taxa=24000, pausa_ms=180) -> bytes:
    """pausa_ms: int fixo ou lista de pausas depois de cada trecho."""
    import array
    pausas = pausa_ms if isinstance(pausa_ms, (list, tuple)) else \
        [pausa_ms] * len(amostras)
    pcm = array.array("h")
    for i, trecho in enumerate(amostras):
        for valor in trecho:
            pcm.append(max(-32767, min(32767, int(float(valor) * 32767))))
        pausa = pausas[i] if i < len(pausas) else 0
        if pausa and i < len(amostras) - 1:
            pcm.extend([0] * int(taxa * pausa / 1000))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(taxa)
        wav.writeframes(pcm.tobytes())
    return buf.getvalue()


def _mudar_tom(amostras, semitons: float):
    """Tom por reamostragem linear (-3..+3 semitons).

    O Kokoro não tem parâmetro de pitch; reamostrar sobe/desce o tom e
    encurta/alonga na mesma proporção (compensado na velocidade)."""
    if not semitons:
        return list(amostras)
    fator = 2 ** (float(semitons) / 12)
    # média móvel curta: engrossar sem chiado/aliasing audível
    amostras = [sum(float(v) for v in amostras[max(0, i-1):i+2]) /
                len(amostras[max(0, i-1):i+2])
                for i in range(len(amostras))]
    n = int(len(amostras) / fator)
    if n < 2:
        return list(amostras)
    saida = []
    for i in range(n):
        pos = i * fator
        j = int(pos)
        frac = pos - j
        a = float(amostras[j])
        b = float(amostras[min(j + 1, len(amostras) - 1)])
        saida.append(a + (b - a) * frac)
    return saida


def _sintetizar_kokoro(texto, language="pt-br", voice=None, speed=0.98,
                       estilo="natural", tom=0.0):
    from kokoro import KPipeline
    lang, padrao = VOZES.get(str(language).lower(), VOZES["pt-br"])
    voz = voice if voice and voice[0] in "pab" else padrao
    if lang not in _pipelines:
        _pipelines[lang] = KPipeline(lang_code=lang)
    tom = min(3.0, max(-3.0, float(tom or 0)))
    # compensa a duração que a mudança de tom altera
    compensa = 2 ** (tom / 12)
    amostras, pausas = [], []
    for seg in preparar_fala(texto, estilo):
        vel = min(1.3, max(0.7, speed * seg["velocidade_rel"] * compensa))
        gerou = False
        for _, _, audio in _pipelines[lang](seg["texto"], voice=voz,
                                            speed=vel):
            trecho = audio.tolist() if hasattr(audio, "tolist") \
                else list(audio)
            amostras.append(_mudar_tom(trecho, tom))
            pausas.append(seg["pausa_ms"] if not gerou else 60)
            gerou = True
    if not amostras:
        raise RuntimeError("Kokoro não gerou áudio")
    return _wav_bytes(amostras, pausa_ms=pausas), voz


FRASE_AMOSTRA = ("Olá! Tudo bem? Preparei **três opções** para "
                 "você... A primeira é a mais rápida, mas a segunda "
                 "parece melhor. Quer que eu continue?")


def amostras_prosodia() -> dict:
    """Plano de prosódia da frase de amostra em cada estilo.

    Serve para comparar estilos antes de ouvir; o áudio real sai de
    sintetizar(FRASE_AMOSTRA, estilo=...) na máquina com Kokoro."""
    return {nome: preparar_fala(FRASE_AMOSTRA, nome)
            for nome in ESTILOS_FALA}


def sintetizar(texto: str, language: str = "pt-br", voice: str | None = None,
               speed: float = 0.98, estilo: str = "natural",
               tom: float = -1.5) -> dict:
    """Kokoro natural preferido; Piper reserva. WAV em base64."""
    texto = str(texto or "").strip()
    if not texto:
        raise ValueError("texto vazio")
    estado = status()["tts"]
    if not estado["pronto"]:
        raise RuntimeError("voz local não instalada. " + estado["instalar_pt"])
    speed = min(1.15, max(0.85, float(speed or 0.98)))
    if estado["motor"] == "kokoro":
        try:
            dados, voz = _sintetizar_kokoro(texto, language, voice, speed,
                                            estilo, tom)
            return {"audio_base64": base64.b64encode(dados).decode("ascii"),
                    "formato": "wav", "motor": "kokoro", "voz": voz,
                    "local": True, "estilo": estilo, "tom": tom,
                    "prosodia": preparar_fala(texto, estilo)}
        except Exception:
            if not (shutil.which("piper") and Path(_piper_model()).is_file()):
                raise
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        destino = Path(tmp.name)
    try:
        proc = subprocess.run(
            ["piper", "--model", _piper_model(), "--output_file", str(destino)],
            input=" ".join(preparar_texto_fala(texto)).encode("utf-8"), capture_output=True, timeout=120)
        if proc.returncode != 0 or not destino.is_file() or destino.stat().st_size == 0:
            raise RuntimeError("Piper falhou ao sintetizar a voz")
        dados = destino.read_bytes()
    finally:
        destino.unlink(missing_ok=True)
    return {"audio_base64": base64.b64encode(dados).decode("ascii"),
            "formato": "wav", "motor": "piper", "local": True}
