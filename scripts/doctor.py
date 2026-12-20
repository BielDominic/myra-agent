# -*- coding: utf-8 -*-
"""Diagnóstico multiplataforma da Myra (macOS/Linux/Windows).

Uso: python scripts/doctor.py [--json] [--no-network]

Verifica Python, dependências core e opcionais, pasta de dados e Ollama,
e imprime as permissões que cada plataforma exige. Nunca instala nada e
nunca pede segredos. Exit 0 = core pronto; 1 = falta algo do core.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CORE_MODULES = ("fastapi", "uvicorn", "pydantic", "playwright", "requests",
                "PIL", "psutil", "yaml", "jinja2", "yt_dlp")


def check_python() -> dict:
    version = sys.version_info
    return {"versao": platform.python_version(),
            "ok": version >= (3, 11),
            "executavel": sys.executable,
            "nota": None if version >= (3, 11) else
                    "Instale Python 3.11+ (python.org ou Homebrew: brew install python@3.12)."}


def check_modules() -> dict:
    found = {}
    for name in CORE_MODULES:
        try:
            found[name] = importlib.util.find_spec(name) is not None
        except Exception:
            found[name] = False
    return found


def check_ollama(timeout: float = 2.0) -> dict:
    base = os.environ.get("MYRA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name") for m in data.get("models", [])]
        return {"instalado": bool(shutil.which("ollama")), "rodando": True,
                "modelos": models}
    except Exception:
        return {"instalado": bool(shutil.which("ollama")), "rodando": False,
                "modelos": []}


def platform_notes(system: str | None = None) -> list[str]:
    system = system or platform.system()
    if system == "Darwin":
        return [
            "macOS — permissões em Ajustes do Sistema > Privacidade e Segurança:",
            "  • Microfone: necessário para a hey_myra (o navegador/widget pede na 1ª vez).",
            "  • Acessibilidade: necessário para mouse/teclado (pyautogui) do Terminal/Python.",
            "  • Gravação de Tela: necessário para screenshot/contexto de tela.",
            "  • Automação: o macOS pergunta na 1ª vez que a Myra controlar outro app.",
            "Gatekeeper/quarentena: se baixou o ZIP pelo navegador, os scripts podem "
            "vir com com.apple.quarantine; ver docs/MACOS.md (xattr) ou clique com o "
            "botão direito > Abrir. Clonar com git evita a quarentena.",
            "Dados do usuário: ~/Library/Application Support/MYRA (fora do repositório).",
        ]
    if system == "Windows":
        return ["Windows: use setup.ps1 / scripts\\iniciar_myra.ps1. "
                "Dados em %LOCALAPPDATA%\\MYRA."]
    return ["Linux: dados em ~/.local/share/myra; controle de PC exige display."]


def diagnose(no_network: bool = False) -> dict:
    from tasks import file_reader, user_data

    python = check_python()
    modules = check_modules()
    data_dir = user_data.data_dir()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        writable = os.access(data_dir, os.W_OK)
    except OSError:
        writable = False
    report = {
        "plataforma": platform.system(),
        "arquitetura": platform.machine(),
        "python": python,
        "modulos_core": modules,
        "opcionais": file_reader.optional_status(),
        "pasta_dados": str(data_dir),
        "pasta_dados_gravavel": writable,
        "ollama": {"rodando": None, "nota": "verificação de rede pulada"}
                  if no_network else check_ollama(),
        "notas_plataforma": platform_notes(),
    }
    report["core_pronto"] = bool(python["ok"] and all(modules.values()) and writable)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico da Myra")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--no-network", action="store_true")
    args = parser.parse_args()
    report = diagnose(no_network=args.no_network)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Myra doctor — {report['plataforma']} ({report['arquitetura']})")
        print(f"Python {report['python']['versao']} "
              f"({'ok' if report['python']['ok'] else 'PRECISA 3.11+'})")
        missing = [m for m, ok in report["modulos_core"].items() if not ok]
        print("Módulos core: " + ("todos presentes" if not missing
                                 else "faltando: " + ", ".join(missing) +
                                      " (rode ./setup.sh)"))
        print(f"Pasta de dados: {report['pasta_dados']} "
              f"({'gravável' if report['pasta_dados_gravavel'] else 'SEM ESCRITA'})")
        ollama = report["ollama"]
        if ollama.get("rodando"):
            print(f"Ollama: rodando, modelos: {', '.join(ollama['modelos']) or '(nenhum)'}")
        elif ollama.get("rodando") is False:
            print("Ollama: " + ("instalado mas parado (rode: ollama serve)"
                                if ollama.get("instalado") else
                                "não instalado (https://ollama.com/download) — "
                                "conversa/voz precisam dele; o resto local funciona sem"))
        print("Opcionais: " + json.dumps(report["opcionais"], ensure_ascii=False))
        for note in report["notas_plataforma"]:
            print(note)
        print("Core pronto." if report["core_pronto"]
              else "Core NÃO pronto — veja os itens acima.")
    return 0 if report["core_pronto"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
