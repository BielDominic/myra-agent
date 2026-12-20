"""Reprodução automática do YouTube (pedido do Gabriel).

Fim natural da faixa -> próxima da fila ou relacionada, ligada por
padrão, com interruptor visível e respeito por pausa/paragem manual.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIDGET = (ROOT / "src/music.js").read_text(encoding="utf-8")
PLATAFORMA = (ROOT / "src/desktop-platform.js").read_text(encoding="utf-8")
HTML = (ROOT / "src/index.html").read_text(encoding="utf-8")


def test_autoplay_ligado_por_padrao_nas_duas_superficies():
    # Só o '0' guardado desliga; sem preferência = ligado.
    assert "localStorage.getItem('myra-music-autoplay') !== '0'" in WIDGET
    assert 'localStorage.getItem("myra-music-autoplay") !== "0"' in PLATAFORMA


def test_interruptor_visivel_nas_configuracoes_e_no_player():
    assert 'id="music-autoplay" checked' in HTML
    assert "Reprodução automática" in HTML
    assert "Reprodução automática: " in PLATAFORMA
    assert 'setItem("myra-music-autoplay"' in PLATAFORMA
    assert "setItem('myra-music-autoplay'" in WIDGET


def test_fim_da_faixa_avanca_para_proxima_no_widget():
    fim = WIDGET.split("onStateChange")[1].split("audio.addEventListener('pause'")[0]
    assert "autoplay && !pausaManual" in fim
    assert "saltar('proxima')" in fim
    # saltar já cobre fila e, sem fila, relacionadas reais.
    assert "fila[filaIndice + 1]" in WIDGET
    assert "relacionadas reais" in WIDGET


def test_fim_da_faixa_avanca_para_proxima_na_plataforma():
    fim = PLATAFORMA.split("onStateChange")[1].split("musicSync")[0]
    assert "musicAutoplay && !musicPausaManual" in fim
    assert 'musicSkip("proxima")' in fim
    assert "musicQueue[musicQueueIndex + 1]" in PLATAFORMA


def test_pausa_e_encerrar_manuais_nao_avancam():
    assert "pausaManual = true" in WIDGET
    assert "musicPausaManual = true" in PLATAFORMA
    # Autoplay desligado cai no comportamento antigo: para e avisa.
    assert "Terminou — toque ▶ para ouvir de novo." in WIDGET
    assert "Terminou — toque ▶ para ouvir de novo." in PLATAFORMA


def test_fim_duplicado_nao_salta_duas_vezes():
    assert "fimTratado !== chaveFim" in WIDGET
    assert "musicFimTratado !== chaveFim" in PLATAFORMA
