"""Música não reseta com interações no widget (defeito do Gabriel).

Causa: updateMascotState movia #music-miniplayer entre a view-idle
e a view-running; mover um <iframe> no DOM recarrega-o, por isso
enviar uma mensagem (idle->running) e receber a resposta
(running->done/idle) reiniciava a faixa. O player agora é
persistente: o nó nunca muda de pai e o CSS mostra a barra como
sobreposição durante a tarefa. Provado em headless: iframe com
contador interno sobrevive a switchView running/done/idle,
compacto e configurações com 1 só load e a mesma contentWindow.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/style.css").read_text(encoding="utf-8")


def test_miniplayer_nunca_muda_de_pai():
    assert "after(mini)" not in MAIN
    assert "insertBefore(mini" not in MAIN
    assert "appendChild(mini" not in MAIN
    assert "Player PERSISTENTE" in MAIN


def test_barra_visivel_durante_tarefa_sem_mover_no():
    assert '.island.running .view-idle' in CSS
    assert 'data-music-track="on"' in CSS
    assert "pointer-events:auto" in CSS
