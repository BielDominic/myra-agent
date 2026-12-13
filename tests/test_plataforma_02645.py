# -*- coding: utf-8 -*-
"""Plataforma 0.26.45 — regressões da evidência real 0.26.44.

Resumo diário a invadir a plataforma, degradê cortado, setas nativas,
ícone verde da Biblioteca, encoding "N?o", estados presos após erro,
código ao vivo vazio/planeamento e landing page a morrer no timeout
de 120s sem streaming. Mock fiel ao caminho real (servidor Ollama
falso com NDJSON em streaming) — sem Ollama acessível neste ambiente.
"""
import json
import pathlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def read(name):
    return (SRC / name).read_text(encoding="utf-8")


# 1) Resumo diário: sem disparo automático na plataforma
def test_resumo_diario_sem_disparo_automatico_na_plataforma():
    js = read("daily-briefing.js")
    assert "checkDue(false)" not in js
    assert "setInterval(function () { checkDue(false); }, 60000)" not in js
    # só a pedido explícito, contido no painel
    assert 'id=\'db-preview\'' in js or "db-preview" in js
    assert "daily-briefing-result" in js
    css = read("desktop-fixes.css")
    assert ".daily-briefing-result" in css
    assert "max-height: min(46dvh, 420px)" in css


# 2) Degradê contínuo 100% da vista + 3) sem setas nativas
def test_degrade_continuo_e_sem_setas_nativas():
    css = read("desktop-fixes.css")
    assert "body .app-shell" in css
    assert "linear-gradient(180deg, #0b0b0d" in css
    assert 'body[data-theme="light"] .app-shell' in css
    assert "background-size: 100% 100% !important" in css
    # composer/rodapé/chat transparentes sobre o mesmo degradê
    for sel in ("body #view-chat .chat-scroll", "body #view-chat .composer-wrap",
                ".main-panel > .statusbar"):
        assert sel in css
    assert "scrollbar-width: none !important" in css
    assert ".app-shell *::-webkit-scrollbar" in css
    assert "#message-input::-webkit-scrollbar" in css


# 4) Biblioteca preto/branco na origem
def test_biblioteca_sem_verde_na_origem():
    glass = read("desktop-glass.css")
    for line in glass.splitlines():
        if 'data-view="plugins"' in line:
            assert "#4ade80" not in line and "#16a34a" not in line
            assert "#22c55e" not in line
    assert "currentColor" in glass


# 5) Encoding pt-BR na fonte
def test_sem_strings_corrompidas_no_desktop_js():
    js = read("desktop.js")
    for bad in ("N?o", "voc?", "interrup??", "conclu?da", "inv?lida",
                "hist?rico", "c?digo", "Hor?rio"):
        assert bad not in js, bad
    assert "Não consegui concluir." in js
    assert "Tentar novamente" in js
    html = read("desktop.html")
    assert '<meta charset="UTF-8">' in html


# 6) Estados limpos após erro/timeout + retry
def test_estados_limpos_e_retry_apos_erro():
    js = read("desktop.js")
    assert "chat-retry-button" in js
    assert "__myraProgressSuppressed" in js
    assert 'CustomEvent("myra:chat-finished"' in js
    assert 'prog.hidden=true' in js
    assert 'typing.style.display="none"' in js
    platform = read("desktop-platform.js")
    assert '"myra:chat-finished"' in platform
    assert "__myraCodeLiveSuppressed" in platform


# 7) Código ao vivo só a codar de facto
def test_codigo_ao_vivo_so_a_executar_com_passos():
    from tasks import code_preview as cp
    base = {"objetivo": "criar landing page",
            "historico": [{"ferramenta": "write_file", "ok": True,
                           "resultado": "index.html"}]}
    for fase in ("recebida", "planejando", "aguardando_aprovacao",
                 "aguardando_resposta", "pausada", "concluida",
                 "falhou", "cancelada"):
        assert cp.programando(dict(base, fase=fase)) is False, fase
    assert cp.programando(dict(base, fase="executando")) is True
    # pedido de código ainda não iniciado / só a pensar: sem passos
    assert cp.programando({"fase": "executando",
                           "objetivo": "criar um site",
                           "historico": []}) is False
    assert cp.programando({"fase": "executando", "objetivo": "música",
                           "historico": [{"ferramenta": "youtube_search",
                                          "ok": True}]}) is False
    platform = read("desktop-platform.js")
    assert 'fase !== "executando"' in platform
    assert "codeSteps.length > 0" in platform


# 8a) "faça um landing page" é tarefa real, não chat cego
def test_landing_page_e_acao_explicita():
    from tasks import intent_router as ir
    assert ir.is_explicit_action(
        "faça um landing page para venda de celular") is True
    assert ir.is_explicit_action("monte um site") is True
    assert ir.is_explicit_action("como fazer um site?") is False
    assert ir.is_explicit_action("faça um resumo disso") is False
    js = read("desktop.js")
    assert "landing page|pagina web|site" in js


class _FakeOllama(BaseHTTPRequestHandler):
    """Ollama falso fiel: /api/chat e /api/generate em streaming
    NDJSON, tokens com atraso (total > timeout de inatividade)."""
    plan_calls = 0
    landing = ("<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
               "<title>Celular X</title></head><body><h1>Não perca: "
               "Celular X em promoção</h1><p>Compre já.</p></body></html>")

    def log_message(self, *args):
        pass

    def _stream(self, chunks, key):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.end_headers()
        for chunk in chunks:
            if key == "chat":
                payload = {"message": {"role": "assistant", "content": chunk},
                           "done": False}
            else:
                payload = {"response": chunk, "done": False}
            self.wfile.write((json.dumps(payload, ensure_ascii=False)
                              + "\n").encode("utf-8"))
            self.wfile.flush()
            time.sleep(0.25)
        done = ({"message": {"role": "assistant", "content": ""}, "done": True}
                if key == "chat" else {"response": "", "done": True})
        self.wfile.write((json.dumps(done) + "\n").encode("utf-8"))

    def do_POST(self):
        body = json.loads(self.rfile.read(
            int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
        assert body.get("stream") is True, "caminho real tem de pedir streaming"
        if self.path == "/api/chat":
            text = "Não vou demorar: a landing page está a ser gerada. " * 3
            self._stream([text[i:i + 18] for i in range(0, len(text), 18)],
                         "chat")
            return
        # /api/generate (planner): 1ª chamada escreve, 2ª finaliza,
        # síntese responde texto.
        type(self).plan_calls += 1
        prompt = body.get("prompt") or ""
        if "HISTORICO DE EXECUCAO" in prompt:
            answer = "Criei a landing page de venda de celular (index.html)."
        elif type(self).plan_calls == 1:
            answer = json.dumps({
                "acao": "chamar", "ferramenta": "write_file",
                "args": {"caminho": "index.html", "conteudo": self.landing},
                "motivo": "criar a landing page"}, ensure_ascii=False)
        else:
            answer = json.dumps({"acao": "finalizar",
                                 "motivo": "landing page criada"},
                                ensure_ascii=False)
        self._stream([answer[i:i + 40] for i in range(0, len(answer), 40)],
                     "generate")


def _serve_fake_ollama():
    _FakeOllama.plan_calls = 0
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


# 8b) Streaming: total > timeout de inatividade conclui; UTF-8 intacto
def test_streaming_ollama_timeout_e_de_inatividade():
    from tasks import engines, local_models
    srv, base = _serve_fake_ollama()
    try:
        with mock.patch.object(local_models, "ollama_base", lambda: base):
            started = time.time()
            chunks = list(engines.chat_stream(
                "ollama", "qwen2.5:7b",
                [{"role": "user", "content": "landing page"}],
                timeout=1))  # inatividade 1s; total ~2s+
            elapsed = time.time() - started
        text = "".join(chunks)
        assert elapsed > 1.0
        assert "Não vou demorar" in text
        assert "N?o" not in text
        assert len(chunks) > 3
    finally:
        srv.shutdown()


# 8c) SSE do chat ponta a ponta (mock fiel ao Ollama)
def test_chat_sse_streaming_ponta_a_ponta(monkeypatch):
    import agent
    from fastapi.testclient import TestClient
    from tasks import local_models
    srv, base = _serve_fake_ollama()
    monkeypatch.setattr(local_models, "ollama_base", lambda: base)
    monkeypatch.setattr(
        agent, "_myra_model_chain",
        lambda messages, options=None, images=None, preferred="": (
            ["qwen2.5:7b"],
            {"qwen2.5:7b": {"name": "qwen2.5:7b", "fonte": "ollama"}},
            [dict(m) for m in messages],
            {"cadeia": ["qwen2.5:7b"], "tarefa": "conversa",
             "modo": "equilibrio"}))
    try:
        with TestClient(agent.app, headers={
                "Authorization": "Bearer test-local-token-for-unittest-only"}
        ) as client:
            r = client.post("/v1/chat/completions", json={
                "model": "myra-agent", "stream": True,
                "messages": [{"role": "user",
                              "content": "explica a fotossíntese"}]})
        assert r.status_code == 200
        assert "text/event-stream" in r.headers["content-type"]
        assert "charset=utf-8" in r.headers["content-type"]
        assert "Não vou demorar" in r.text
        assert "N?o" not in r.text
        assert "[DONE]" in r.text
        chunks = [ln for ln in r.text.splitlines()
                  if ln.startswith("data:") and "[DONE]" not in ln]
        assert len(chunks) > 3  # streaming de verdade, não um bloco só
    finally:
        srv.shutdown()


# 8d) Pedido real de landing page conclui via planner (mock fiel)
def test_landing_page_conclui_via_planner(tmp_path, monkeypatch):
    from tasks import model_provider, simple_task
    srv, base = _serve_fake_ollama()
    written = {}

    def write_file(caminho="index.html", conteudo=""):
        target = tmp_path / pathlib.Path(caminho).name
        target.write_text(conteudo, encoding="utf-8")
        written["path"] = target
        return {"status": "ok", "result": f"arquivo {caminho} criado"}

    def llm(prompt, system="", timeout=120, format_json=True):
        # timeout de inatividade curto: a geração total passa dele
        return model_provider.generate(
            prompt, system=system, timeout=1, format_json=format_json,
            default_model="qwen2.5:7b", ollama_url=base + "/api/generate")

    monkeypatch.setenv("MYRA_LLM_PROVIDER", "ollama")
    with mock.patch.object(simple_task, "_llm", llm), \
            mock.patch.object(simple_task, "_observar", lambda *a, **k: None):
        simple_task.registrar_ferramenta("write_file", write_file,
                                         "escreve ficheiro")
        resultado = simple_task.executar_task(
            "faça um landing page para venda de celular", max_passos=6)
    srv.shutdown()
    assert resultado["status"] == "ok", resultado
    html = written["path"].read_text(encoding="utf-8")
    assert "Celular X" in html and "Não perca" in html
    assert any(h.get("ferramenta") == "write_file" and h.get("ok")
               for h in resultado["historico"])
