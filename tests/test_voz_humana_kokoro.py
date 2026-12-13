from unittest import mock
from tasks import voice_local

def test_prepara_fala_sem_markdown_e_frases():
    partes = voice_local.preparar_texto_fala("# Olá! **Tudo bem?** Veja https://x.y agora.")
    assert partes[0].startswith("Olá!")
    assert "http" not in " ".join(partes) and "*" not in " ".join(partes)

def test_status_prefere_kokoro():
    with mock.patch.object(voice_local.importlib.util, "find_spec", return_value=object()):
        st = voice_local.status()["tts"]
    assert st["motor"] == "kokoro" and st["licenca"] == "Apache-2.0"

def test_wav_com_pausa():
    dados = voice_local._wav_bytes([[0.1]*240, [0.1]*240])
    assert dados[:4] == b"RIFF" and len(dados) > 44 + 960

def test_prosodia_pausas_variaveis_e_tipos():
    segs = voice_local.preparar_fala(
        "Olá! Tudo bem? Preparei três opções... Quer continuar")
    tipos = [s["tipo"] for s in segs]
    assert tipos[:3] == ["exclamacao", "pergunta", "reticencias"]
    assert segs[-1]["tipo"] == "pergunta"  # '?' inferido
    pausas = [s["pausa_ms"] for s in segs[:-1]]
    assert len(set(pausas)) > 1 and segs[1]["pausa_ms"] > 300

def test_enfase_mais_lenta_com_respiro():
    segs = voice_local.preparar_fala("Isso é **muito importante** para você.")
    enf = [s for s in segs if s["tipo"] == "enfase"][0]
    assert enf["velocidade_rel"] < 0.95 and "muito importante" in enf["texto"]

def test_estilos_calma_vs_direta():
    texto = "Primeiro isto. Depois aquilo, sem pressa nenhuma."
    calma = voice_local.preparar_fala(texto, "calma")
    direta = voice_local.preparar_fala(texto, "direta")
    assert calma[0]["pausa_ms"] > direta[0]["pausa_ms"]
    assert calma[0]["velocidade_rel"] < direta[0]["velocidade_rel"]

def test_tom_grave_alonga_sem_explodir():
    base = [0.2] * 2400
    grave = voice_local._mudar_tom(base, -2.0)
    agudo = voice_local._mudar_tom(base, 2.0)
    assert len(grave) > len(base) > len(agudo)
    assert all(abs(v) <= 0.21 for v in grave)

def test_voz_padrao_feminina():
    # Decisão do Gabriel: voz padrão da Myra é feminina (Dora pt-BR).
    assert voice_local.VOZES["pt-br"][1] == "pf_dora"
    assert voice_local.VOZES["pt"][1] == "pf_dora"
    assert voice_local.VOZES["en-us"][1] == "af_heart"
    assert voice_local.VOZES["en-gb"][1] == "bf_emma"
    assert voice_local.status()["tts"]["voz_padrao"] == "pf_dora"

def test_amostras_todos_estilos():
    amostras = voice_local.amostras_prosodia()
    assert set(amostras) == set(voice_local.ESTILOS_FALA)
    assert all(amostras.values())
