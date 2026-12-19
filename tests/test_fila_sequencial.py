# -*- coding: utf-8 -*-
"""Segunda mensagem simultânea: fila sequencial, sem concorrência."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "src/desktop.js").read_text(encoding="utf-8")


def test_sem_paralelo_tudo_na_fila():
    assert "processParallelChat" not in JS
    assert "parallel_chat" not in JS
    assert "messageQueue.push(item)" in JS


def test_um_de_cada_vez_e_proxima_apos_terminar():
    assert "let queueProcessing=false" in JS
    assert "if(queueProcessing||busy||queueNeedsResume" in JS
    assert "queueProcessing=false;\n      if(messageQueue.length)processQueue()" in JS


def test_erro_visivel_retry_sem_duplicar():
    assert "chat-retry-button" in JS and "Tentar novamente" in JS
    assert "retry:true" in JS
    assert "if(!queued.retry){c.messages.push" in JS


if __name__ == "__main__":
    test_sem_paralelo_tudo_na_fila()
    test_um_de_cada_vez_e_proxima_apos_terminar()
    test_erro_visivel_retry_sem_duplicar()
    print("3/3 OK")
