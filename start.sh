#!/usr/bin/env bash
# Inicia a Myra no macOS/Linux: Ollama (se instalado) + backend FastAPI.
# Uso: ./start.sh [--check]   (--check só roda o diagnóstico)
# Windows: use .\start.ps1 / scripts\iniciar_myra.ps1.
set -euo pipefail
cd "$(dirname "$0")"

PLATFORM="${MYRA_PLATFORM_OVERRIDE:-$(uname -s)}"
case "$PLATFORM" in
  Darwin|Linux) ;;
  *)
    echo "Plataforma não suportada por este script: $PLATFORM" >&2
    echo "No Windows use: .\\start.ps1" >&2
    exit 1
    ;;
esac

if [ ! -x ".venv/bin/python" ]; then
  echo "Ambiente não instalado. Rode primeiro: ./setup.sh" >&2
  exit 1
fi

if [ "${1:-}" = "--check" ]; then
  exec .venv/bin/python scripts/doctor.py
fi

# Ollama: sobe em segundo plano só se estiver instalado e parado.
if command -v ollama >/dev/null 2>&1; then
  if ! curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Iniciando Ollama em segundo plano…"
    nohup ollama serve >/tmp/myra-ollama.log 2>&1 &
  else
    echo "Ollama já está rodando."
  fi
else
  echo "AVISO: Ollama não encontrado; conversa/hey_myra ficam indisponíveis"
  echo "até instalar (https://ollama.com/download). O backend sobe mesmo assim."
fi

HOST="${MYRA_HOST:-127.0.0.1}"
PORT="${MYRA_PORT:-8000}"
echo "Myra backend em http://${HOST}:${PORT} (Ctrl+C para parar)"
exec .venv/bin/python -m uvicorn agent:app --host "$HOST" --port "$PORT"
