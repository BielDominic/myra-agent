#!/usr/bin/env bash
# Gera Myra.app (+ Myra.dmg quando hdiutil existe) SEM licença Apple.
# Publicação é pelo GitHub; na 1ª abertura o macOS mostra o aviso do
# Gatekeeper (desenvolvedor não identificado) — instruções simples em
# docs/MACOS.md. O .app traz o backend e, na 1ª execução, baixa/instala
# as dependências automaticamente (bootstrap) para usuário leigo:
# ninguém instala Python/pacotes à mão se já houver Python 3.11+;
# sem Python, o launcher abre a página oficial e explica em pt-BR.
# Uso: ./scripts/build-macos-app.sh [pasta-saida]   (MYRA_BUILD_DRY_RUN=1)
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-dist}"
MYRA_VERSION="$(sed -n 's/^VERSION = "\([^"]*\)"/\1/p' tasks/version.py)"
APP="$OUT/Myra.app"
DRY="${MYRA_BUILD_DRY_RUN:-0}"
run() { if [ "$DRY" = "1" ]; then printf '[dry-run] %s\n' "$*"; else "$@"; fi; }

echo "== Myra.app (sem assinatura/notarização paga) =="
# Logo fixa versionada: usa o icon.icns fixo do repo, sem gerar nada.
[ -f src-tauri/icons/icon.icns ] || { echo "Icone fixo da logo oficial ausente (src-tauri/icons/icon.icns); build abortado."; exit 1; }
run mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$APP/Contents/Resources/myra"
if [ "$DRY" != "1" ]; then
  # Backend + interface (sem .git, venv, caches nem dados do usuário)
  rsync -a --exclude .git --exclude .venv --exclude __pycache__ \
    --exclude dist --exclude node_modules \
    agent.py tasks src clients docs requirements requirements.txt \
    setup.sh start.sh scripts \
    "$APP/Contents/Resources/myra/"
  cp src-tauri/icons/icon.icns "$APP/Contents/Resources/icon.icns"
  cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Myra</string>
<key>CFBundleDisplayName</key><string>Myra</string>
<key>CFBundleIdentifier</key><string>local.myra.agent</string>
<key>CFBundleVersion</key><string>$MYRA_VERSION</string>
<key>CFBundleShortVersionString</key><string>$MYRA_VERSION</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleIconFile</key><string>icon.icns</string>
<key>CFBundleExecutable</key><string>myra-launcher</string>
<key>LSMinimumSystemVersion</key><string>12.0</string>
<key>NSMicrophoneUsageDescription</key><string>Hey Myra usa o microfone para a chamada de voz.</string>
</dict></plist>
PLIST
  cat > "$APP/Contents/MacOS/myra-launcher" <<'LAUNCH'
#!/usr/bin/env bash
# 1ª execução: bootstrap automático de dependências (leigo, sem terminal).
set -u
DIR="$(cd "$(dirname "$0")/../Resources/myra" && pwd)"
cd "$DIR"
if [ ! -x .venv/bin/python ]; then
  osascript -e 'display notification "Preparando a Myra (1ª vez): baixando dependências…" with title "Myra"' 2>/dev/null || true
  if ! ./setup.sh --pull-model > /tmp/myra-bootstrap.log 2>&1; then
    osascript -e 'display alert "Myra" message "Não consegui preparar as dependências. Veja /tmp/myra-bootstrap.log e docs/MACOS.md (Gatekeeper/Python)."' 2>/dev/null || true
    open "https://www.python.org/downloads/macos/" 2>/dev/null || true
    exit 1
  fi
fi
exec ./start.sh
LAUNCH
  chmod +x "$APP/Contents/MacOS/myra-launcher"
  # Assinatura ad-hoc local (grátis, sem conta Apple): ajuda o Gatekeeper
  # a tratar o bundle como íntegro; NÃO é notarização.
  codesign --force --deep --sign - "$APP" 2>/dev/null || \
    echo "aviso: codesign ad-hoc indisponível; .app segue sem assinatura."
fi
if command -v hdiutil >/dev/null 2>&1; then
  run hdiutil create -volname Myra -srcfolder "$APP" -ov -format UDZO "$OUT/Myra.dmg"
  [ "$DRY" = "1" ] || shasum -a 256 "$OUT/Myra.dmg" | tee "$OUT/Myra.dmg.sha256"
else
  echo "hdiutil indisponível (não é macOS): .app gerado, .dmg fica para o CI macOS (docs/ci/macos-workflow.yml)."
fi
echo "Pronto: $APP — 1ª abertura: botão direito > Abrir (Gatekeeper, sem licença Apple)."
