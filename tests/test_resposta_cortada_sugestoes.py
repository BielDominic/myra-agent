# -*- coding: utf-8 -*-
"""Foto: resposta cortada a meio da palavra + chips = trechos dela."""
import io
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _labels(text):
    script = ("global.window={};"
              f"require({json.dumps(str(ROOT / 'src/reply-suggestions.js'))});"
              "console.log(JSON.stringify(window.MyraReplySuggestions"
              f".suggestionsFor({json.dumps(text)},'pt-BR'))) ")
    out = subprocess.run(["node", "-e", script], capture_output=True,
                         text=True, check=True)
    return [s["label"] for s in json.loads(out.stdout)]


def test_lista_de_conteudo_nao_vira_sugestao():
    txt = ("2. Ransomware\n"
           "- O que é: Criptografa seus arquivos e exige resgate.\n"
           "- Como rouba dados:\n"
           "- Pode copiar arquivos sensíveis para servidores externos.\n"
           "- Prevenção:\n- Use antivírus atualizado.")
    assert _labels(txt) == []


def test_opcoes_reais_continuam():
    assert _labels("Como quer seguir?\n- Publicar agora\n- Ajustar antes") == \
        ["Publicar agora", "Ajustar antes"]


def test_continuacao_automatica_se_truncar(monkeypatch=None):
    from tasks import engines
    respostas = [
        [json.dumps({"message": {"content": "A prevenção é "},
                     "done_reason": "length"})],
        [json.dumps({"message": {"content": "usar antivírus."},
                     "done_reason": "stop"})],
    ]
    pedidos = []

    def opener(req, timeout=None):
        pedidos.append(json.loads(req.data.decode()))
        return io.BytesIO(("\n".join(respostas.pop(0))).encode())

    texto = "".join(engines.chat_stream(
        "ollama", "m", [{"role": "user", "content": "explique"}],
        config={"num_predict": 700}, opener=opener))
    assert texto == "A prevenção é usar antivírus."
    assert len(pedidos) == 2
    assert pedidos[1]["messages"][-1]["content"].startswith("Continue exatamente")


def test_teto_conversa_normal_maior():
    agent = (ROOT / "agent.py").read_text(encoding="utf-8")
    assert '"num_predict": 1536' in agent
    assert '"num_predict": 700}' not in agent.split("_pedido_longo")[1][:600]


if __name__ == "__main__":
    test_lista_de_conteudo_nao_vira_sugestao()
    test_opcoes_reais_continuam()
    test_continuacao_automatica_se_truncar()
    test_teto_conversa_normal_maior()
    print("4/4 OK")
