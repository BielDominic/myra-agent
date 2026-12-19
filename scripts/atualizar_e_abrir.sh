#!/usr/bin/env bash
# Myra — atualizar e abrir a interface ATUALIZADA (macOS/Linux).
# A interface do widget fica embutida no binário Tauri: só dar pull e
# abrir o binário antigo mostra a interface VELHA. Este fluxo guarda
# alterações locais (stash), baixa a main, instala dependências,
# recompila o widget se src/ mudou, para os antigos e sobe os novos.
# Uso: ./scripts/atualizar_e_abrir.sh [--sem-pull] [--forcar-rebuild]
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
SEM_PULL=0; FORCAR=0
for arg in "$@"; do
  case "$arg" in
    --sem-pull) SEM_PULL=1 ;;
    --forcar-rebuild) FORCAR=1 ;;
    *) echo "Opção desconhecida: $arg" >&2; exit 2 ;;
  esac
done
falha() { echo "" >&2; echo "ERRO: $1" >&2; echo "Nada foi apagado. Corrija e rode de novo." >&2; exit 1; }

if [ "$SEM_PULL" -eq 0 ]; then
  echo "==> Atualizando o código (main) sem perder alterações locais"
  command -v git >/dev/null || falha "git não encontrado."
  STASH=0
  if [ -n "$(git status --porcelain)" ]; then
    git stash push --include-untracked -m "myra-auto-$(date +%Y%m%d-%H%M%S)" >/dev/null \
      || falha "não consegui guardar suas alterações (git stash)."
    STASH=1
    echo "  Alterações locais guardadas; serão restauradas."
  fi
  git fetch origin || falha "git fetch falhou (sem internet?). Alterações no stash."
  git checkout main || falha "não consegui mudar para a branch main."
  git pull --ff-only origin main \
    || falha "git pull --ff-only falhou (histórico divergiu). Nada forçado; alterações no stash (git stash list)."
  if [ "$STASH" -eq 1 ]; then
    git stash pop || falha "conflito ao restaurar alterações; elas seguem no stash. A Myra NÃO foi aberta."
    echo "  Alterações locais restauradas."
  fi
  echo "  Código na main, commit $(git rev-parse --short HEAD)."
fi

echo "==> Conferindo dependências Python"
PYTHON=""
for candidato in "venv/bin/python" ".venv/bin/python" "venv/bin/python3" ".venv/bin/python3"; do
  [ -x "$candidato" ] && PYTHON="$candidato" && break
done
if [ -z "$PYTHON" ]; then
  echo "  Ambiente venv/.venv não encontrado; criando venv automaticamente..."
  python3 -m venv venv || falha "não consegui criar o ambiente Python. Instale o Python 3 e tente de novo."
  PYTHON="venv/bin/python"
fi
"$PYTHON" -m pip install -q -r requirements/requirements-core.txt \
  || falha "pip install falhou (internet?)."

WIDGET="src-tauri/target/debug/myra-widget"
echo "==> Conferindo se o widget precisa recompilar (interface embutida)"
PRECISA=0
[ "$FORCAR" -eq 1 ] && PRECISA=1
[ -x "$WIDGET" ] || PRECISA=1
if [ "$PRECISA" -eq 0 ] && [ -n "$(find src src-tauri/src src-tauri/tauri.conf.json -newer "$WIDGET" -type f -print -quit 2>/dev/null)" ]; then
  echo "  Interface mudou depois do binário. Recompilando..."
  PRECISA=1
fi
if [ "$PRECISA" -eq 1 ]; then
  command -v cargo >/dev/null \
    || falha "cargo (Rust) não encontrado e o widget precisa recompilar. Instale em https://rustup.rs. Sem isso, o binário antigo mostraria a interface VELHA."
  # Logo fixa versionada: build usa os icones fixos do repo, sem gerar nada.
  (cd src-tauri && cargo build) || falha "cargo build falhou; widget antigo NÃO foi aberto."
  [ -x "$WIDGET" ] || falha "build terminou mas $WIDGET não existe."
  echo "  Widget recompilado com a interface atual."
else
  echo "  Widget já atualizado."
fi

echo "==> Invalidando cache da interface e bytecode"
# Sem isto o WebView pode servir a UI velha mesmo com codigo/binario novos.
for base in "$HOME/Library/Application Support/com.myra.widget" \
            "$HOME/.local/share/com.myra.widget"; do
  rm -rf "$base/EBWebView/Default/Cache" "$base/EBWebView/Default/Code Cache" \
         "$base/EBWebView/Default/GPUCache" \
         "$base/EBWebView/Default/Service Worker/CacheStorage" 2>/dev/null || true
done
find . -path ./venv -prune -o -path ./.venv -prune -o -path ./.git -prune \
  -o -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

echo "==> Parando Myra antiga e subindo a nova"
pkill -f "myra-widget" 2>/dev/null || true
# Só para o backend antigo se quem ocupa a 8000 for python.
if command -v lsof >/dev/null; then
  PID8000="$(lsof -ti tcp:8000 -sTCP:LISTEN 2>/dev/null | head -1 || true)"
  if [ -n "${PID8000:-}" ]; then
    NOME="$(ps -p "$PID8000" -o comm= 2>/dev/null || true)"
    case "$NOME" in
      *python*) kill "$PID8000" 2>/dev/null || true; echo "  Backend antigo parado." ;;
      *) falha "porta 8000 ocupada por '$NOME', que não é o backend da Myra. Feche esse programa." ;;
    esac
    sleep 2
  fi
fi
LOG_DIR="${HOME}/Library/Logs/MYRA"
[ "$(uname -s)" = "Darwin" ] || LOG_DIR="${HOME}/.local/state/myra"
mkdir -p "$LOG_DIR"
nohup "$PYTHON" agent.py >"$LOG_DIR/backend.log" 2>"$LOG_DIR/backend-erro.log" &
OK=0
for _ in $(seq 1 30); do
  sleep 1
  if curl -fsS --max-time 2 http://127.0.0.1:8000/ >/dev/null 2>&1; then OK=1; break; fi
done
[ "$OK" -eq 1 ] || falha "backend não respondeu em 30s. Veja $LOG_DIR/backend-erro.log"
echo "  Backend respondendo em http://127.0.0.1:8000"
# Widget abre automaticamente por padrão; configurável nas
# Configurações (settings.json widget_autostart=false).
# MYRA_WIDGET=1 força abrir.
AUTOSTART=1
SETTINGS="${MYRA_DATA_DIR:-$HOME/Library/Application Support/MYRA}/settings.json"
[ "$(uname -s)" = "Darwin" ] || SETTINGS="${MYRA_DATA_DIR:-$HOME/.local/share/myra}/settings.json"
if [ -f "$SETTINGS" ] && grep -Eq '"widget_autostart"[[:space:]]*:[[:space:]]*false' "$SETTINGS"; then
  AUTOSTART=0
fi
[ "${MYRA_WIDGET:-}" = "1" ] && AUTOSTART=1
if [ "$AUTOSTART" = "1" ]; then
  nohup "$ROOT/$WIDGET" >"$LOG_DIR/widget.log" 2>&1 &
  sleep 2
  pgrep -f "myra-widget" >/dev/null || falha "widget abriu e fechou. Veja $LOG_DIR/widget.log"
  echo "  Widget aberto automaticamente."
else
  echo "  Widget não aberto: abertura automática desligada nas Configurações. Para abrir: MYRA_WIDGET=1 ./scripts/atualizar_e_abrir.sh"
fi
echo ""
echo "MYRA ATUALIZADA E ABERTA (commit $(git rev-parse --short HEAD 2>/dev/null || echo '?'))."
