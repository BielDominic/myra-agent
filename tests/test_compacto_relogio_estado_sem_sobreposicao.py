"""Foto 0.26.49: relogio 15:59 sobrepondo 'Dormindo' no compacto.

Causa: relogio absoluto no centro + largura calculada como soma
linear. Estado longo invadia o centro. A largura agora garante,
dos dois lados do centro: metade do relogio + respiro 14 + bloco
maior (mascote | estado+engrenagem)."""
import math
from pathlib import Path

R = Path(__file__).resolve().parents[1]
rd = lambda p: (R / p).read_text(encoding="utf-8")


def largura(mascote=40, relogio=52, direita=(62, 30)):
    esquerda = 16 + mascote
    dir_ = 12 + sum(direita) + 6 * max(0, len(direita) - 1)
    if relogio > 0:
        return max(264, min(380, 2 * (max(esquerda, dir_)
                                      + math.ceil(relogio / 2) + 14)))
    return max(196, min(380, esquerda + 14 + dir_))


def sem_sobreposicao(total, mascote=40, relogio=52, direita=(62, 30)):
    centro = total / 2
    rel_esq, rel_dir = centro - relogio / 2, centro + relogio / 2
    masc_dir = 16 + mascote
    estado_esq = total - (12 + sum(direita) + 6 * (len(direita) - 1))
    return rel_esq - masc_dir >= 14 and estado_esq - rel_dir >= 14


def test_formula_centrada_no_codigo():
    js = rd("src/main.js")
    assert "blocoEsquerda" in js and "blocoDireita" in js
    assert "Math.ceil(relogio / 2) + 14" in js
    # soma linear antiga (causa da foto) nao volta
    assert "24 + gaps + partes.reduce" not in js
    css = rd("src/widget-design.css")
    assert 'body[data-compact="on"] .widget-clock{order:2;position:absolute;left:50%' in css
    assert 'body[data-compact="on"] .widget-state{font-size:11px' in css


def test_todos_estados_sem_sobreposicao():
    # larguras aprox. do texto a 11px: Pronta..Precisa de voce
    estados = {"Pronta": 40, "Dormindo": 62, "Pensando": 58,
               "Executando": 62, "Concluído": 58, "Pausada": 48,
               "Precisa de você": 86, "Ouvindo": 48, "Erro": 26,
               "Needs you": 58, "Sleeping": 52}
    for nome, w in estados.items():
        total = largura(direita=(w, 30))
        assert sem_sobreposicao(total, direita=(w, 30)), (nome, total)
    # foto: Dormindo nao cabe mais nos 264 antigos
    assert largura(direita=(62, 30)) >= 296
    assert largura(direita=(40, 30)) == 264  # Pronta intocado


def test_tamanhos_e_extras():
    # mascote grande (44) e relogio/timer largo (1:00:00)
    assert sem_sobreposicao(largura(mascote=44, direita=(62, 30)),
                            mascote=44, direita=(62, 30))
    total = largura(relogio=72, direita=(54, 30))  # botoes timer
    assert sem_sobreposicao(total, relogio=72, direita=(54, 30))
    # chamada (telefone+engrenagem) e mostrar player
    for direita in [(30, 30), (62, 30, 30)]:
        assert sem_sobreposicao(largura(direita=direita), direita=direita)
    # sem relogio: mascote -> estado -> engrenagem em linha
    assert largura(relogio=0, direita=(62, 30)) >= 16 + 40 + 14 + 62 + 6 + 30 + 12
    # ponto de atividade soma buffer no codigo
    assert "estadoW + 12" in rd("src/main.js")
