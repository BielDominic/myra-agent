#!/usr/bin/env bash
# Setup da Myra para macOS/Linux. Uso:
#   ./setup.sh [--vision] [--audio] [--browser] [--pull-model]
#              [--no-documents] [--fix-quarantine]
# Windows: use .\setup.ps1 (este script não é para Windows).
# MYRA_SETUP_DRY_RUN=1 mostra os comandos sem executar (testes/CI).
set -euo pipefail
cd "$(dirname "$0")"

PLATFORM="${MYRA_PLATFORM_OVERRIDE:-$(uname -s)}"
case "$PLATFORM" in
  Darwin|Linux) ;;
  *)
    echo "Plataforma não suportada por este script: $PLATFORM" >&2
    echo "No Windows use: .\\setup.ps1" >&2
    exit 1
    ;;
esac

WANT_VISION=0; WANT_AUDIO=0; WANT_BROWSER=0; PULL_MODEL=0
WANT_DOCUMENTS=1; FIX_QUARANTINE=0
for arg in "$@"; do
  case "$arg" in
    --vision) WANT_VISION=1 ;;
    --audio) WANT_AUDIO=1 ;;
    --browser) WANT_BROWSER=1 ;;
    --pull-model) PULL_MODEL=1 ;;
    --no-documents) WANT_DOCUMENTS=0 ;;
    --fix-quarantine) FIX_QUARANTINE=1 ;;
    -h|--help)
      echo "Uso: ./setup.sh [--vision] [--audio] [--browser] [--pull-model] [--no-documents] [--fix-quarantine]"
      exit 0 ;;
    *) echo "Opção desconhecida: $arg" >&2; exit 2 ;;
  esac
done

run() {
  if [ "${MYRA_SETUP_DRY_RUN:-0}" = "1" ]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

# --- Gatekeeper/quarentena (macOS): ZIP baixado pelo navegador marca os
# arquivos; o script avisa e só remove com --fix-quarantine explícito.
if [ "$PLATFORM" = "Darwin" ] && command -v xattr >/dev/null 2>&1; then
  if xattr -p com.apple.quarantine ./setup.sh >/dev/null 2>&1; then
    if [ "$FIX_QUARANTINE" = "1" ]; then
      echo "Removendo quarentena desta pasta (pedido explícito --fix-quarantine)…"
      run xattr -dr com.apple.quarantine .
    else
      echo "AVISO: esta pasta está em quarentena do Gatekeeper (ZIP do navegador)."
      echo "Opções: clonar com git, ou rodar:  xattr -dr com.apple.quarantine ."
      echo "         ou repetir com:          ./setup.sh --fix-quarantine"
    fi
  fi
fi

# --- Python 3.11+ (o python3 do macOS sem Xcode CLT é um stub: detecta)
PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
      PYTHON="$candidate"
      break
    fi
  fi
done
if [ -z "$PYTHON" ]; then
  echo "Python 3.11+ não encontrado." >&2
  if [ "$PLATFORM" = "Darwin" ]; then
    echo "Instale de https://www.python.org/downloads/macos/ ou: brew install python@3.12" >&2
    echo "(O /usr/bin/python3 do macOS pode ser só um stub que pede o Xcode Command Line Tools.)" >&2
  fi
  exit 1
fi
echo "Python: $PYTHON ($("$PYTHON" --version 2>&1))"

# --- venv local (.venv) — nada é instalado no Python do sistema
if [ ! -x ".venv/bin/python" ]; then
  run "$PYTHON" -m venv .venv
fi
VENV_PY=".venv/bin/python"
run "$VENV_PY" -m pip install --upgrade pip
# Core + documentos (pypdf): sem pywin32/PowerShell/PyGetWindow no caminho Mac.
run "$VENV_PY" -m pip install -r requirements/requirements-core.txt
if [ "$WANT_DOCUMENTS" = "1" ]; then
  run "$VENV_PY" -m pip install -r requirements/requirements-documents.txt
fi
if [ "$WANT_VISION" = "1" ]; then
  # Visão/OCR/controle de PC (pesado; marcadores excluem o que é só-Windows)
  run "$VENV_PY" -m pip install -r requirements/requirements-vision.txt
fi
if [ "$WANT_AUDIO" = "1" ]; then
  run "$VENV_PY" -m pip install -r requirements/requirements-audio.txt
fi
if [ "$WANT_BROWSER" = "1" ]; then
  run "$VENV_PY" -m playwright install chromium
fi

# --- Ollama (modelo local gratuito): avisa, não instala sem pedir
if command -v ollama >/dev/null 2>&1; then
  echo "Ollama encontrado: $(command -v ollama)"
  if [ "$PULL_MODEL" = "1" ]; then
    MODEL="${MYRA_CHAT_MODEL:-qwen2.5:3b-instruct-q5_K_M}"
    echo "Baixando modelo local $MODEL (pode levar minutos e ocupar GBs)…"
    run ollama pull "$MODEL"
  else
    echo "Modelo de conversa sugerido (baixe quando quiser):"
    echo "  ollama pull ${MYRA_CHAT_MODEL:-qwen2.5:3b-instruct-q5_K_M}"
  fi
else
  echo "AVISO: Ollama não encontrado — conversa/hey_myra precisam dele."
  echo "Instale grátis em https://ollama.com/download (macOS: app ou 'brew install ollama')."
  echo "O restante local (arquivos, rotinas, memória, busca) funciona sem ele."
fi

if [ "$PLATFORM" = "Darwin" ]; then
  cat <<'EOF'
Permissões do macOS (Ajustes do Sistema > Privacidade e Segurança):
  • Microfone        — hey_myra (voz)
  • Acessibilidade   — mouse/teclado (Terminal/Python)
  • Gravação de Tela — screenshot/contexto de tela
  • Automação        — o macOS pergunta na 1ª vez por app
Dados do usuário ficam em ~/Library/Application Support/MYRA.
EOF
fi

echo
echo "Setup concluído. Diagnóstico:  .venv/bin/python scripts/doctor.py"
echo "Iniciar a Myra:                 ./start.sh"
