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


_preaquecido = False


def preaquecer() -> None:
    """Carrega o motor em fundo (1x) para a 1ª frase não pagar o
    arranque do modelo — parte do delay percebido."""
    global _preaquecido
    if _preaquecido:
        return
    _preaquecido = True
    import threading

    def correr():
        try:
            if importlib.util.find_spec("kokoro") is not None:
                from kokoro import KPipeline
                _pipelines.setdefault("p", KPipeline(lang_code="p"))
            else:
                _piper_em_processo()
        except Exception:
            pass

    threading.Thread(target=correr, daemon=True).start()


def status() -> dict:
    whisper_py = importlib.util.find_spec("faster_whisper") is not None
    whisper_cpp = bool(shutil.which("whisper-cli") or shutil.which("whisper-cpp"))
    modelo_cpp = os.environ.get("MYRA_WHISPER_CPP_MODEL", "").strip()
    piper = bool(shutil.which("piper"))
    kokoro = importlib.util.find_spec("kokoro") is not None
    modelo_piper = _piper_model()
    stt_pronto = whisper_py or (whisper_cpp and bool(modelo_cpp)
                                and Path(modelo_cpp).is_file())
    piper_py = importlib.util.find_spec("piper_tts") is not None or importlib.util.find_spec("piper") is not None
    piper_pronto = (piper or piper_py) and bool(modelo_piper) and Path(modelo_piper).is_file()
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
            "voz_padrao": "pf_dora",
            "voz_padrao_nome": "Dora (feminina pt-BR, Kokoro)",
            "vozes": {"pt-br": ["pf_dora", "pm_alex", "pm_santa"],
                      "en-us": ["af_heart", "af_sarah", "am_michael"],
                      "en-gb": ["bf_emma", "bm_george"]},
            "instalar_pt": "pip install -r requirements/requirements-audio.txt "
                           "(Kokoro-82M grátis; baixa ~327 MB uma vez)",
        },
        "reserva": "Web Speech do WebView (grátis, sem chave)",
        # Estado honesto para a UI: nunca fingir voz natural na reserva.
        "motor_ativo": ("kokoro" if kokoro else
                        "piper" if piper_pronto else "web-speech"),
        "qualidade_pt": ("Voz feminina natural local (Dora, Kokoro-82M, grátis/offline)"
                         if kokoro else
                         "Voz local leve (Piper, grátis/offline)"
                         if piper_pronto else
                         "Voz do sistema (reserva, soa robotizada) — "
                         "instale a voz natural local grátis em "
                         "Configurações > Voz"),
        "custo": "zero: só motores locais/open-source (Kokoro Apache-2.0, "
                 "Piper MIT, Web Speech do sistema); nenhum serviço pago",
        "instalacao": _estado_instalacao(),
    }


# --- Instalação guiada 1-clique da voz natural (grátis, local) --------
_instalacao = {"estado": "idle", "detalhe": ""}


def _estado_instalacao() -> dict:
    return dict(_instalacao)


def instalar_voz_natural() -> dict:
    """pip install kokoro+soundfile no Python do backend, em fundo.

    Comando fixo, sem entrada do utilizador; custo zero (Apache-2.0).
    O modelo Kokoro-82M (~327 MB) baixa uma vez na primeira síntese e
    depois funciona offline. Single-flight: cliques repetidos não
    duplicam a instalação."""
    import sys
    import threading
    if importlib.util.find_spec("kokoro") is not None:
        return {"estado": "pronto", "detalhe": "Kokoro já instalado."}
    if _instalacao["estado"] == "instalando":
        return _estado_instalacao()

    def correr():
        _instalacao.update(estado="instalando",
                           detalhe="A instalar Kokoro (grátis, ~1-2 min)…")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--quiet",
                 "kokoro>=0.9", "soundfile>=0.12"],
                capture_output=True, text=True, timeout=900)
            if proc.returncode == 0:
                importlib.invalidate_caches()
                _instalacao.update(
                    estado="pronto",
                    detalhe="Voz natural instalada. Na primeira fala o "
                            "modelo (~327 MB) baixa uma vez; depois é "
                            "offline.")
            else:
                _instalacao.update(
                    estado="erro",
                    detalhe="Falhou: " + (proc.stderr or "")[-300:])
        except Exception as exc:  # honesto, sem fingir sucesso
            _instalacao.update(estado="erro", detalhe=str(exc)[:300])

    threading.Thread(target=correr, daemon=True).start()
    return {"estado": "instalando",
            "detalhe": "A instalar Kokoro (grátis)…"}


def transcrever_audio_bytes(dados: bytes, extensao: str = ".wav",
                            language: str | None = None,
                            model_path: str | None = None) -> dict:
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
        texto, motor = _transcribe_audio(caminho, language=language,
                                         model_path=model_path)
    finally:
        caminho.unlink(missing_ok=True)
    if not texto:
        raise RuntimeError(
            f"transcrição local indisponível ({motor}). "
            + status()["stt"]["instalar_pt"])
    return {"texto": texto, "motor": motor, "local": True}



# Padrão feminino (decisão do utilizador, 2026-12-13): Dora pt-BR.
VOZES = {"pt-br": ("p", "pf_dora"), "pt": ("p", "pf_dora"),
         "en-us": ("a", "af_heart"), "en": ("a", "af_heart"),
         "en-gb": ("b", "bf_emma")}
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


# --- Normalização do texto falado (pt-BR) ------------------------------
# O motor lê o que recebe: markdown, emojis, URLs, "14:30", "R$ 1.500,00"
# ou "Dra." lidos à letra são metade do som robotizado. Aqui o texto vira
# fala: símbolos fora, números/abreviaturas expandidos, pausas por vírgula.
_ABREV = {
    "sr": "senhor", "sra": "senhora", "dr": "doutor", "dra": "doutora",
    "prof": "professor", "profa": "professora", "etc": "etcétera",
    "ex": "por exemplo", "vs": "versus", "aprox": "aproximadamente",
    "min": "minutos", "seg": "segundos", "h": "horas",
    "km": "quilômetros", "m": "metros", "cm": "centímetros",
    "kg": "quilos", "g": "gramas", "l": "litros", "ml": "mililitros",
    "mb": "megabytes", "gb": "gigabytes", "tb": "terabytes",
    "av": "avenida", "r": "rua", "nº": "número", "pág": "página",
    "obs": "observação", "info": "informação",
}
_UNIDADES = {"km/h": "quilômetros por hora", "m/s": "metros por segundo",
             "°c": "graus", "°": "graus"}
_LEXICO = {r"\bMyra\b": "Maira", r"\bMYRA\b": "Maira",
           r"\bHey Maira\b": "Ei, Maira"}


def _expandir_numero(m: re.Match) -> str:
    """1.500,75 -> '1500 vírgula 75'; 3,14 -> '3 vírgula 14'."""
    inteiro = m.group(1).replace(".", "")
    return f"{inteiro} vírgula {m.group(2)}"


def _limpar_fala(t: str) -> str:
    t = str(t or "")
    t = re.sub(r"```.*?```", " bloco de código. ", t, flags=re.S)
    t = re.sub(r"`([^`]+)`", r"\1", t)                      # código inline
    t = re.sub(r"!\[[^\]]*\]\([^)]+\)", " imagem ", t)   # imagens md
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)      # links md
    t = re.sub(r"https?://\S+|www\.\S+", "link", t)
    t = re.sub(r"\S+@\S+\.\S+", "e-mail", t)
    # tabelas/listas/cabeçalhos markdown viram frases com pausa
    t = re.sub(r"(?m)^\s*\|?[-: |]+\|\s*$", " ", t)
    t = t.replace("|", ", ")
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*[-*+]\s+", "", t)
    t = re.sub(r"(?m)^\s*\d+[.)]\s+", "", t)
    # emojis e símbolos decorativos fora (não se lê "estrela piscando")
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]", " ", t)
    t = re.sub(r"[#*_`>~^\\/]", " ", t)
    t = t.replace("_", " ")
    # horas: 14:30 -> 14 e 30; 14:00 -> 14 horas
    t = re.sub(r"\b(\d{1,2}):00\b", r"\1 horas", t)
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", r"\1 e \2", t)
    # moeda e percentagem com decimais/milhares pt-BR
    t = re.sub(r"R\$\s*([\d.]+)(?:,(\d{1,2}))?",
               lambda m: m.group(1).replace(".", "") + " reais" +
               (f" e {m.group(2)} centavos" if m.group(2)
                and int(m.group(2)) else ""), t)
    t = re.sub(r"\$\s*([\d.]+)(?:,(\d{1,2}))?",
               lambda m: m.group(1).replace(".", "") + " dólares", t)
    t = re.sub(r"([\d.]+),(\d+)\s*%", r"\1 vírgula \2 por cento", t)
    t = t.replace("%", " por cento")
    for simbolo, palavra in _UNIDADES.items():
        t = re.sub(re.escape(simbolo), " " + palavra, t, flags=re.I)
    # decimais/milhares restantes: 1.500 -> 1500; 3,14 -> 3 vírgula 14
    t = re.sub(r"\b(\d{1,3}(?:\.\d{3})+),(\d+)\b", _expandir_numero, t)
    t = re.sub(r"\b(\d+),(\d+)\b", _expandir_numero, t)
    t = re.sub(r"\b\d{1,3}(?:\.\d{3})+\b",
               lambda m: m.group(0).replace(".", ""), t)
    # ordinais: 1º/2ª -> primeiro/segunda (até 10; resto perde o símbolo)
    _ord = {"1º": "primeiro", "2º": "segundo", "3º": "terceiro",
            "4º": "quarto", "5º": "quinto", "1ª": "primeira",
            "2ª": "segunda", "3ª": "terceira", "4ª": "quarta",
            "5ª": "quinta"}
    for simbolo, palavra in _ord.items():
        t = t.replace(simbolo, palavra)
    t = re.sub(r"(\d)[ºª]", r"\1", t)
    # abreviaturas expandidas (com ou sem ponto, sem comer fim de frase)
    def _abrev(m):
        palavra = _ABREV[m.group(1).lower()]
        resto = m.string[m.end():].lstrip()
        if m.group(1).lower() == "etc" and resto[:1].isupper():
            return palavra + "."
        return palavra
    t = re.sub(r"\b(" + "|".join(sorted(_ABREV, key=len, reverse=True)) +
               r")\.(?=\s|$)", _abrev, t, flags=re.I)
    t = re.sub(r"\b(vs|aprox)\b", _abrev, t, flags=re.I)
    # unidades depois de número, sem ponto: "3 km", "500 MB"
    t = re.sub(r"(\d)\s*(km|cm|kg|ml|mb|gb|tb|min|seg)\b",
               lambda m: m.group(1) + " " + _ABREV[m.group(2).lower()],
               t, flags=re.I)
    for padrao, palavra in _LEXICO.items():
        t = re.sub(padrao, palavra, t)
    # parênteses/aspas viram pausa; travessão vira vírgula
    t = re.sub(r"\s*\(([^)]{1,80})\)", r", \1,", t)
    t = re.sub(r"[\"\'«»“”‘’]", "", t)
    t = t.replace("...", "…").replace(" - ", ", ").replace(" — ", ", ")
    t = t.replace(" & ", " e ").replace(" + ", " mais ")
    t = t.replace(" = ", " igual a ").replace(" @ ", " arroba ")
    # GRITO em maiúsculas longas soa soletrado: baixa para palavra normal
    t = re.sub(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{4,}\b",
               lambda m: m.group(0).lower(), t)
    t = re.sub(r"\s+([,.!?…:;])", r"\1", t)
    t = re.sub(r",\s*,", ",", t)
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
        # linhas soltas (listas) viram pausa, não frase colada
        paragrafo = re.sub(r"(?<![.!?…:;,])\n(?!\s*$)", ",\n", paragrafo)
        limpo = _limpar_fala(paragrafo)
        frases = [f.strip() for f in
                  re.split(r"(?<=[.!?…])\x02?\s+", limpo) if f.strip()]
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
    # Sem filtro passa-baixo: a média móvel anterior abafava a voz
    # (metade do som "robotizado" mesmo com Kokoro). Interpolação
    # linear chega para ±3 semitons.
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


_piper_cache = {}


def _piper_em_processo():
    """PiperVoice em cache, ou None se o pacote não estiver instalado."""
    modelo = _piper_model()
    if not modelo or not Path(modelo).is_file():
        return None
    if modelo not in _piper_cache:
        try:
            try:
                from piper_tts import PiperVoice
            except ImportError:
                from piper import PiperVoice
            _piper_cache[modelo] = PiperVoice.load(modelo)
        except Exception:
            _piper_cache[modelo] = None
    return _piper_cache[modelo]


def sintetizar(texto: str, language: str = "pt-br", voice: str | None = None,
               speed: float = 0.98, estilo: str = "natural",
               tom: float = 0.0) -> dict:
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
    # Piper por segmentos: mesmas pausas/prosódia do Kokoro (antes era
    # um bloco único sem respiro = robotizado), velocidade e tom reais.
    # Em processo com modelo em cache: subprocesso por frase recarregava
    # o modelo (~2 s/frase) e matava a latência da 1ª frase.
    amostras, pausas, taxa = [], [], 22050
    voz_piper = _piper_em_processo()
    for seg in preparar_fala(texto, estilo):
        if voz_piper is not None:
            escala = 1.0 / max(0.6, min(1.4, speed * seg["velocidade_rel"]))
            try:
                from piper_tts.config import SynthesisConfig
            except ImportError:
                from piper.config import SynthesisConfig
            for trecho in voz_piper.synthesize(
                    seg["texto"],
                    SynthesisConfig(length_scale=escala)):
                taxa = trecho.sample_rate
                amostras.append(_mudar_tom(
                    list(trecho.audio_float_array), tom))
                pausas.append(seg["pausa_ms"])
            continue
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            destino = Path(tmp.name)
        try:
            escala = 1.0 / max(0.6, min(1.4, speed * seg["velocidade_rel"]))
            proc = subprocess.run(
                ["piper", "--model", _piper_model(),
                 "--length-scale", f"{escala:.3f}",
                 "--output_file", str(destino)],
                input=seg["texto"].encode("utf-8"),
                capture_output=True, timeout=120)
            if proc.returncode != 0 or not destino.is_file() \
                    or destino.stat().st_size == 0:
                raise RuntimeError("Piper falhou ao sintetizar a voz")
            with wave.open(str(destino), "rb") as wav:
                taxa = wav.getframerate()
                quadros = wav.readframes(wav.getnframes())
            import array
            pcm = array.array("h"); pcm.frombytes(quadros)
            amostras.append(_mudar_tom([v / 32767 for v in pcm], tom))
            pausas.append(seg["pausa_ms"])
        finally:
            destino.unlink(missing_ok=True)
    if not amostras:
        raise RuntimeError("Piper não gerou áudio")
    dados = _wav_bytes(amostras, taxa=taxa, pausa_ms=pausas)
    return {"audio_base64": base64.b64encode(dados).decode("ascii"),
            "formato": "wav", "motor": "piper", "local": True,
            "estilo": estilo, "tom": tom,
            "prosodia": preparar_fala(texto, estilo)}
