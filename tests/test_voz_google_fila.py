"""Bug voz: abrir Google com processo em execução + fila/barge-in."""
import pathlib

from tasks import prompt_direct

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_abre_google_foca_chrome_aberto(monkeypatch):
    abertos = []
    monkeypatch.setattr(prompt_direct, "_open_url",
                        lambda u: abertos.append(u) or True)
    monkeypatch.setattr(prompt_direct, "_focus_chrome", lambda: True)
    item, texto = prompt_direct.handle_direct_prompt("abre o Google")
    assert abertos == ["https://www.google.com"]
    assert "já estava aberto" in texto


def test_abre_site_nao_rouba_arquivo():
    assert prompt_direct.handle_direct_prompt("abre o arquivo teste") is None


def test_voz_fila_e_silencio_curto_e_ack():
    main = (ROOT / "src/main.js").read_text(encoding="utf-8")
    agent = (ROOT / "agent.py").read_text(encoding="utf-8")
    assert "hey_myra._queue.push(text)" in main  # nunca descartar prompt
    assert "}, 700);" in main  # envia após 0,7s de silêncio
    assert '"Já vou. "' in agent  # ack antes de executar a ação
