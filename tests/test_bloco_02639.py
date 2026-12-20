# -*- coding: utf-8 -*-
"""0.26.39: traces consentidos, otimização avaliada, benchmarks,
skills importáveis, presets, doctor, motores além do Ollama e spec."""
import json
import os
import pathlib
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("MYRA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MYRA_TRACES_DB", str(tmp_path / "traces.sqlite3"))
    monkeypatch.setenv("MYRA_BENCHMARKS_DB", str(tmp_path / "bench.sqlite3"))
    monkeypatch.setenv("MYRA_SKILLS_DIR", str(tmp_path / "skills"))
    monkeypatch.setenv("MYRA_PROACTIVE_DB", str(tmp_path / "proactive.sqlite3"))
    monkeypatch.delenv("MYRA_OPENAI_COMPAT_HOST", raising=False)
    yield


def test_versao_02639():
    from tasks.version import VERSION
    assert f'VERSION = "{VERSION}"' in read("tasks/version.py")
    assert json.loads(read("src-tauri/tauri.conf.json"))["version"] == VERSION


# ------------------------------------------------------------------- traces
def test_traces_desligados_por_omissao_e_nao_gravam():
    from tasks import traces
    assert traces.consent()["enabled"] is False
    result = traces.record_trace("chat", "oi", "olá")
    assert result["recorded"] is False
    assert traces.list_traces() == []


def test_traces_consentidos_ver_corrigir_exportar_apagar():
    from tasks import traces
    traces.set_consent(True)
    recorded = traces.record_trace(
        "chat", "token=segredo123456789012345678901234", "resposta",
        tool="web", model="qwen", latency_ms=12)
    assert recorded["recorded"] is True
    trace = recorded["trace"]
    assert "segredo123" not in trace["input"]  # redigido
    corrected = traces.correct_trace(trace["id"], output="corrigido",
                                     rating=5, note="bom")
    assert corrected["output"] == "corrigido" and corrected["rating"] == 5
    exported = traces.export_traces()
    assert exported["format"] == "myra-traces/1"
    assert len(exported["traces"]) == 1
    assert traces.delete_trace(trace["id"])["deleted"] is True
    traces.record_trace("chat", "a", "b")
    assert traces.delete_all_traces()["deleted"] == 1
    with pytest.raises(ValueError):
        traces.correct_trace(999, rating=9) if False else traces.correct_trace(
            traces.record_trace("chat", "x", "y")["trace"]["id"], rating=9)


def test_otimizacao_antes_depois_e_rollback():
    from tasks import traces
    cases = [{"input": "diz olá", "expected_contains": ["olá"]},
             {"input": "diz tchau", "expected_contains": ["tchau"]}]
    weak = traces.create_candidate("prompt", "fraco", "resposta fixa")
    first = traces.optimize(weak["id"], cases)
    assert first["activated"] is True and first["candidate"]["score"] == 0.0
    strong = traces.create_candidate("prompt", "bom", "{input}")
    second = traces.optimize(strong["id"], cases)
    assert second["activated"] is True
    assert second["candidate"]["score"] == 1.0
    assert second["baseline"]["score"] == 0.0
    worse = traces.create_candidate("prompt", "pior", "nada")
    third = traces.optimize(worse["id"], cases)
    assert third["activated"] is False  # não piora em silêncio
    assert traces.active_config("prompt")["name"] == "bom"
    rolled = traces.rollback("prompt")
    assert rolled["rolled_back"] is True
    assert traces.active_config("prompt")["name"] == "fraco"
    assert traces.config_history("prompt")


def test_otimizacao_tool_e_modelo_sem_motor_honesto():
    from tasks import traces
    tool = traces.create_candidate(
        "tool", "rotas", json.dumps({"clima": "clima", "default": "chat"}))
    result = traces.evaluate_config(
        tool["id"], [{"input": "clima hoje?", "expected_contains": ["clima"]}])
    assert result["score"] == 1.0
    model = traces.create_candidate("model", "m", "qwen")
    result = traces.evaluate_config(
        model["id"], [{"input": "oi", "expected_contains": ["oi"]}])
    assert result["score"] == 0.0
    assert "motor local" in result["details"][0]["error"]


def test_lora_dspy_gancho_honesto():
    from tasks import traces
    status = traces.training_hook_status()
    assert status["automatic_training"] is False
    assert "não treina LoRA" in status["note_pt"]


# --------------------------------------------------------------- benchmarks
def test_benchmark_com_runner_e_energia_honesta():
    from tasks import benchmarks
    def runner(target, case):
        return {"text": "42 Lisboa good morning",
                "usage": {"completion_tokens": 5}}
    result = benchmarks.run_benchmark(
        targets=[{"engine": "ollama", "model": "a"},
                 {"engine": "llamacpp", "model": "b",
                  "config": {"temperature": 0}}],
        cases=benchmarks.DEFAULT_CASES, runner=runner)
    assert result["status"] == "ok" and len(result["results"]) == 2
    top = result["results"][0]
    assert top["quality"] == 1.0 and top["completion_tokens"] == 15
    assert top["cost"]["amount"] == 0
    if not benchmarks.energy_status()["measurable"]:
        assert top["energy"]["joules"] is None
        assert top["energy"]["label_pt"] == "não mensurável"
    assert benchmarks.list_runs()[0]["id"] == result["run_id"]


def test_benchmark_sem_modelo_nao_inventa(monkeypatch):
    from tasks import benchmarks
    monkeypatch.setattr(benchmarks, "installed_targets", lambda: [])
    result = benchmarks.run_benchmark()
    assert result["status"] == "erro" and result["results"] == []


# ------------------------------------------------------------------- skills
def test_skills_catalogo_importar_ativar_testar_remover():
    from tasks import skills_import as skills
    catalog = skills.catalog()
    names = {entry["name"] for entry in catalog}
    assert {"pesquisa-citada", "resumo-diario"} <= names
    record = skills.import_bundled("resumo-diario")
    assert record["enabled"] is False and len(record["hash"]) == 64
    with pytest.raises(ValueError):
        skills.set_enabled("resumo-diario", True, granted_permissions=[])
    enabled = skills.set_enabled("resumo-diario", True,
                                 granted_permissions=["read"])
    assert enabled["enabled"] is True
    tested = skills.test_skill("resumo-diario")
    assert tested["ok"] is True and tested["executed"] is False
    assert skills.remove_skill("resumo-diario")["removed"] is True


def test_skills_zip_com_script_bloqueado(tmp_path):
    from tasks import skills_import as skills
    archive = tmp_path / "skill.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("SKILL.md",
                    "---\nname: teste-zip\ndescription: skill de teste\n"
                    "permissions: read\n---\nPassos.")
        zf.writestr("run.py", "print('nunca executa')")
    record = skills.import_local(archive)
    assert record["scripts"] == ["run.py"]
    assert record["scripts_blocked"] is True
    assert skills.test_skill("teste-zip")["executed"] is False


def test_skills_github_url_e_import_sem_rede():
    from tasks import skills_import as skills
    urls = skills.github_raw_urls("https://github.com/dono/repo/tree/main/skills/x")
    assert urls[0].endswith("/main/skills/x/SKILL.md")
    payload = (b"---\nname: do-github\ndescription: vinda do GitHub\n"
               b"permissions: read, network\n---\nPassos.")
    record = skills.import_github(
        "https://github.com/dono/repo", fetcher=lambda url: payload)
    assert record["name"] == "do-github"
    assert record["source"].startswith("github:")
    with pytest.raises(ValueError):
        skills.github_raw_urls("https://example.com/x")


# ------------------------------------------------------------------ presets
def test_preset_pesquisa_com_citacoes_e_sem_fonte():
    from tasks import presets
    def searcher(query):
        return [{"title": "Fonte", "url": "https://example.org",
                 "text": "Facto verificável."}]
    result = presets.deep_research("tema", searcher=searcher)
    assert "[1]" in result["answer"] and "https://example.org" in result["answer"]
    empty = presets.deep_research("tema", searcher=lambda q: [])
    assert empty["sources"] == [] and "Não encontrei" in empty["answer_pt"]


def test_preset_codeact_aprovacao_e_sandbox():
    from tasks import presets
    waiting = presets.codeact("print(6*7)")
    assert waiting["executed"] is False and waiting["needs_approval"] is True
    done = presets.codeact("print(6*7)", approved=True)
    assert done["returncode"] == 0 and done["stdout"].strip() == "42"
    with pytest.raises(ValueError):
        presets.codeact("import os; print(os.getcwd())", approved=True)
    with pytest.raises(ValueError):
        presets.codeact("print(open('/etc/passwd').read())", approved=True)


def test_preset_monitor_e_orquestrador_e_resumo():
    from tasks import presets
    waiting = presets.continuous_monitor("site", "https://example.org")
    assert waiting["created"] is False
    created = presets.continuous_monitor(
        "site", "https://example.org", approved=True)
    assert created["created"] is True
    plan = presets.orchestrator("criar um site simples")
    assert plan["plan"]["subtasks"]
    summary = presets.spoken_daily_summary(speak=True,
                                           synthesizer=lambda text: {"audio": "x"})
    assert summary["text"] and summary["audio"] == {"audio": "x"}


# ------------------------------------------------------------------- doctor
def test_doctor_diagnostico_e_correcoes_com_aprovacao(tmp_path):
    from tasks import doctor
    report = doctor.diagnose(check_engines=False)
    ids = {check["id"] for check in report["checks"]}
    assert {"python", "modules", "data-dir", "disk", "identity"} <= ids
    waiting = doctor.fix("create-data-dir")
    assert waiting["applied"] is False and waiting["needs_approval"] is True
    applied = doctor.fix("create-data-dir", approved=True)
    assert applied["applied"] is True
    manual = doctor.fix("install-model", approved=True)
    assert manual["manual"] is True and manual["instruction_pt"]
    one_click = doctor.one_click_install(approved=False)
    assert one_click["applied"] is False


def test_doctor_instala_modulos_so_lista_fechada(monkeypatch):
    from tasks import doctor
    calls = []
    class Proc:
        returncode = 0
    monkeypatch.setattr(doctor.importlib.util, "find_spec", lambda name: None)
    result = doctor.fix("install-modules", approved=True,
                        runner=lambda cmd: calls.append(cmd) or Proc())
    assert result["applied"] is True
    assert calls and calls[0][1:4] == ["-m", "pip", "install"]
    assert "fastapi" in calls[0]


# ------------------------------------------------------------------ motores
def test_motores_llamacpp_e_loopback():
    from tasks import engines
    def getter(url, timeout=2):
        assert url.endswith("/v1/models")
        return {"data": [{"id": "gguf-model"}]}
    models, running = engines._openai_models(
        "http://127.0.0.1:8080", "llamacpp", getter=getter)
    assert running is True and models[0]["name"] == "gguf-model"
    with pytest.raises(ValueError):
        engines._loopback_base("http://192.168.1.10:8080", "")


def test_motores_chat_openai_compat(monkeypatch):
    from tasks import engines
    monkeypatch.setenv("MYRA_LLAMACPP_HOST", "http://127.0.0.1:8080")
    def poster(url, body, timeout):
        assert url == "http://127.0.0.1:8080/v1/chat/completions"
        return {"choices": [{"message": {"content": "olá"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2}}
    reply = engines.chat("llamacpp", "m", [{"role": "user", "content": "oi"}],
                         poster=poster)
    assert reply["text"] == "olá" and reply["usage"]["completion_tokens"] == 2


def test_spec_modular_aponta_modulos_reais():
    from tasks import spec
    data = spec.modular_spec()
    ids = {layer["id"] for layer in data["layers"]}
    assert {"model", "engine", "agent", "tools", "memory", "learning"} <= ids
    for layer in data["layers"]:
        for module in layer["modules"]:
            assert (ROOT / module).exists(), module


# ------------------------------------------------------------------ rotas/UI
def test_rotas_lab_registadas_e_ui_desktop():
    agent = read("agent.py")
    assert "routes_lab" in agent and "include_router(_routes_lab.router)" in agent
    parity = read("docs/parity-routes.txt")
    for route in ("GET /lab/status", "POST /lab/benchmarks/run",
                  "POST /lab/skills/import", "POST /lab/presets/run",
                  "POST /lab/doctor/fix"):
        assert route in parity
    html = read("src/desktop.html")
    assert 'data-view="lab"' in html and 'id="view-lab"' in html
    assert "lab.js" in html and "lab.css" in html
    lab_js = read("src/lab.js")
    for endpoint in ("/lab/traces", "/lab/optimize/run", "/lab/benchmarks/run",
                     "/lab/skills", "/lab/presets", "/lab/doctor", "/lab/engines"):
        assert endpoint in lab_js
    assert '"Laboratório": "Lab"' in read("src/i18n.js")


def test_rotas_lab_via_testclient():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from tasks import routes_lab
    app = FastAPI()
    app.include_router(routes_lab.router)
    client = TestClient(app)
    status = client.get("/lab/status")
    assert status.status_code == 200
    assert status.json()["traces"]["consent"]["enabled"] is False
    consent = client.post("/lab/traces/consent", json={"enabled": True})
    assert consent.json()["consent"]["enabled"] is True
    recorded = client.post("/lab/traces/record",
                           json={"input": "oi", "output": "olá"})
    assert recorded.json()["recorded"] is True
    preset = client.post("/lab/presets/run",
                         json={"preset": "codeact", "code": "print(1)"})
    assert preset.json()["needs_approval"] is True
    from tasks.version import VERSION
    assert client.get("/lab/spec").json()["version"] == VERSION


def test_lab_escopos_auth():
    from tasks import local_auth
    assert local_auth.required_scope("GET", "/lab/status") == "read"
    assert local_auth.required_scope("POST", "/lab/presets/run") == "execute"
    assert local_auth.required_scope("POST", "/lab/doctor/fix") == "execute"
    assert local_auth.required_scope("POST", "/lab/traces/consent") == "write"


def test_widget_sem_spotify_deezer_visivel():
    for path in ("src/index.html", "src/desktop.html"):
        html = read(path).lower()
        assert "spotify" not in html and "deezer" not in html
        assert "predominante" not in html and "music-tab" not in html
    music_js = read("src/music.js")
    assert "fonte predominante)…" not in music_js
    assert "st.fonte !== 'youtube'" in music_js
    lab_js = read("src/lab.js")
    for tab in ("overview", "learning", "bench", "skills", "presets",
                "doctor", "engines"):
        assert f'data-lab-panel' in lab_js and f'"{tab}"' in lab_js
