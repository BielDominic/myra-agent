"""Voz natural local (custo zero) + streaming por frases.

Regressões do pedido "a voz ainda tá muito robotizada" + "delay
absurdo": normalização pt-BR, estado honesto do motor, tom natural
por omissão (sem pitch-shift que abafa), instalação guiada grátis e
TTS por frases sem esperar a resposta/WAV inteiros.
"""
import inspect
from pathlib import Path
from unittest import mock

from tasks import voice_local

RAIZ = Path(__file__).resolve().parent.parent


def _falado(texto):
    return " ".join(s["texto"] for s in voice_local.preparar_fala(texto))


def test_normalizacao_markdown_emoji_url_codigo():
    falado = _falado("# Olá! 😀 Veja https://exemplo.com/x e `print(1)` **agora**.")
    assert "http" not in falado and "#" not in falado and "`" not in falado
    assert "link" in falado and "agora" in falado


def test_normalizacao_numeros_horas_moeda_percentagem():
    falado = _falado("Às 14:30 custa R$ 1.500,75, com 50% de desconto e 3,14 km.")
    assert "14 e 30" in falado
    assert "1500 reais e 75 centavos" in falado
    assert "50 por cento" in falado
    assert "3 vírgula 14 quilômetros" in falado


def test_normalizacao_abreviaturas_e_ordinais():
    falado = _falado("A Dra. Ana foi a 1ª, etc. O Sr. Bruno chegou às 9:00.")
    assert "doutora Ana" in falado and "primeira" in falado
    assert "etcétera." in falado and "senhor Bruno" in falado
    assert "9 horas" in falado


def test_lista_nao_cola_frases_e_grito_baixa():
    falado = _falado("1. Primeiro item\n2. Segundo MUITO IMPORTANTE")
    assert "Primeiro item, Segundo" in falado
    assert "muito importante" in falado


def test_tom_natural_por_omissao_sem_abafar():
    # O default -1.5 (pitch-shift cru) abafava a voz mesmo com Kokoro.
    assert inspect.signature(voice_local.sintetizar).parameters["tom"].default == 0.0
    base = [0.5, -0.5] * 1200
    assert voice_local._mudar_tom(base, 0) == base


def test_estado_honesto_reserva_robotizada():
    with mock.patch.object(voice_local.importlib.util, "find_spec",
                           return_value=None), \
         mock.patch.object(voice_local.shutil, "which", return_value=None):
        st = voice_local.status()
    assert st["motor_ativo"] == "web-speech"
    assert "robotizada" in st["qualidade_pt"]
    assert "zero" in st["custo"]


def test_estado_honesto_kokoro_natural():
    with mock.patch.object(voice_local.importlib.util, "find_spec",
                           return_value=object()):
        st = voice_local.status()
    assert st["motor_ativo"] == "kokoro"
    assert "natural local" in st["qualidade_pt"]


def test_instalacao_guiada_single_flight_e_gratis():
    voice_local._instalacao.update(estado="instalando", detalhe="x")
    try:
        with mock.patch.object(voice_local.importlib.util, "find_spec",
                               return_value=None):
            r = voice_local.instalar_voz_natural()
        assert r["estado"] == "instalando"  # não duplica
    finally:
        voice_local._instalacao.update(estado="idle", detalhe="")


def test_segmentacao_pausas_prosodia():
    segs = voice_local.preparar_fala(
        "Olá! Tudo bem? Preparei três opções... Quer continuar?")
    assert [s["tipo"] for s in segs] == [
        "exclamacao", "pergunta", "reticencias", "pergunta"]
    assert all(s["pausa_ms"] > 200 for s in segs[:-1])
    assert segs[-1]["pausa_ms"] == 0


def test_frontend_streaming_por_frases_e_sem_pitch_forcado():
    desktop = (RAIZ / "src/desktop.js").read_text(encoding="utf-8")
    widget = (RAIZ / "src/main.js").read_text(encoding="utf-8")
    # Plataforma: fala frases durante a geração + prefetch da próxima.
    assert "voiceStreamPush(full)" in desktop
    assert "splitSpeechChunks" in desktop and "Prefetch" in desktop
    assert "voice-preview" in desktop and "voice-install" in desktop
    # Widget: usa preferências guardadas, sem tom/pitch forçados.
    assert "heyMyraVoicePrefs" in widget and "Prefetch" in widget
    for fonte in (desktop, widget):
        assert "tom:-1.5" not in fonte and "tts_tone??-1.5" not in fonte
        assert "pitch = 0.82" not in fonte and "pitch=0.82" not in fonte


def test_sem_servico_pago_na_voz():
    for rel in ("tasks/voice_local.py", "src/desktop.js", "src/main.js"):
        fonte = (RAIZ / rel).read_text(encoding="utf-8").lower()
        for pago in ("elevenlabs", "openai.com/v1/audio", "api_key"):
            assert pago not in fonte, (rel, pago)
