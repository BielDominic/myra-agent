# -*- coding: utf-8 -*-
"""Spec modular da Myra (bloco 0.26.39) — o mapa honesto das camadas.

Cada camada aponta para módulos REAIS do repo. A versão legível para
humanos/programadores vive em docs/MODULAR-SPEC.md; esta função serve
a UI (Laboratório > Spec) e os testes de contrato.
"""
from __future__ import annotations

from tasks.version import VERSION

LAYERS = [
    {"id": "model", "title_pt": "Modelo", "title_en": "Model",
     "modules": ["tasks/local_models.py"],
     "description_pt": "Modelos locais detetados (Ollama/LM Studio/GGUF); "
                       "embedding nunca vira modelo de conversa.",
     "description_en": "Detected local models (Ollama/LM Studio/GGUF); "
                       "an embedding model never becomes the chat model."},
    {"id": "engine", "title_pt": "Motor", "title_en": "Engine",
     "modules": ["tasks/engines.py"],
     "description_pt": "Ollama, LM Studio, llama.cpp (llama-server) e "
                       "OpenAI-compatível local (só loopback).",
     "description_en": "Ollama, LM Studio, llama.cpp (llama-server) and "
                       "local OpenAI-compatible (loopback only)."},
    {"id": "agent", "title_pt": "Agente", "title_en": "Agent",
     "modules": ["agent.py", "tasks/general_planner.py",
                 "tasks/multiagent.py", "tasks/presets.py"],
     "description_pt": "Planeador, executor com aprovação/pausa/cancelar, "
                       "multiagentes e presets prontos.",
     "description_en": "Planner, executor with approval/pause/cancel, "
                       "multi-agents and ready-made presets."},
    {"id": "tools", "title_pt": "Ferramentas", "title_en": "Tools",
     "modules": ["tasks/structured_tools.py", "tasks/connectors_free.py",
                 "tasks/plugin_library.py", "tasks/skills_import.py"],
     "description_pt": "Ferramentas estruturadas, conectores gratuitos, "
                       "plugins com escopos e skills importáveis sem "
                       "executar código não confiável.",
     "description_en": "Structured tools, free connectors, scoped plugins "
                       "and importable skills without running untrusted code."},
    {"id": "memory", "title_pt": "Memória", "title_en": "Memory",
     "modules": ["tasks/structured_memory.py", "tasks/conversations.py",
                 "tasks/user_data.py"],
     "description_pt": "Memória estruturada e conversas só na pasta de "
                       "dados do utilizador.",
     "description_en": "Structured memory and conversations only in the "
                       "user's data folder."},
    {"id": "learning", "title_pt": "Aprendizado", "title_en": "Learning",
     "modules": ["tasks/learning.py", "tasks/traces.py",
                 "tasks/benchmarks.py"],
     "description_pt": "Preferências com consentimento, traces opt-in, "
                       "otimização avaliada com rollback e benchmarks "
                       "locais. Sem treino LoRA/DSPy automático.",
     "description_en": "Consented preferences, opt-in traces, evaluated "
                       "optimization with rollback and local benchmarks. "
                       "No automatic LoRA/DSPy training."},
    {"id": "interface", "title_pt": "Interface", "title_en": "Interface",
     "modules": ["src/desktop.html", "src/overlay.html", "src-tauri/"],
     "description_pt": "Desktop (plataforma), widget só mascote no "
                       "compacto, extras só no widget, música só YouTube, "
                       "identidade M prateado, termos consultáveis e "
                       "atualização automática.",
     "description_en": "Desktop (platform), mascot-only compact widget, "
                       "extras only in the widget, YouTube-only music, "
                       "silver-M identity, consultable terms and "
                       "automatic updates."},
    {"id": "health", "title_pt": "Saúde/instalação",
     "title_en": "Health/install",
     "modules": ["tasks/doctor.py", "scripts/doctor.py",
                 "tasks/updater.py", "tasks/support.py"],
     "description_pt": "Doctor com correções aprovadas, instalação de um "
                       "clique, atualização com rollback e suporte via "
                       "GitHub sem telemetria.",
     "description_en": "Doctor with approved fixes, one-click install, "
                       "updates with rollback and GitHub support without "
                       "telemetry."},
]


def modular_spec() -> dict:
    return {"version": VERSION, "format": "myra-modular-spec/1",
            "principles_pt": [
                "Local e gratuito: conversa não sai da máquina por defeito.",
                "Nada fictício: sem sensor/modelo/fonte, diz-se que falta.",
                "Consentimento visível para aprender e registar traces.",
                "Código importado não executa sem aprovação explícita.",
                "Paridade funcional: camadas novas não removem as antigas."],
            "principles_en": [
                "Local and free: conversation does not leave the machine by default.",
                "Nothing fake: without a sensor/model/source, it says so.",
                "Visible consent for learning and trace recording.",
                "Imported code never runs without explicit approval.",
                "Functional parity: new layers do not remove old ones."],
            "layers": LAYERS}
