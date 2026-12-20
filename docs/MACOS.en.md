# Myra on macOS (MacBook) — install and use

English guide. Português: [MACOS.md](MACOS.md).

Myra's backend runs on macOS. Windows-only features (listing/focusing
windows by title) return a clear error on a Mac instead of crashing the
program; mouse/keyboard/screenshot work with the macOS permissions
below. Nothing here uses PowerShell or Windows-only packages (pywin32,
PyGetWindow, keyboard are kept out of the Mac path by platform markers
in the requirements files).

## 1. Prerequisites

- **Python 3.11 or newer**: https://www.python.org/downloads/macos/ or,
  with Homebrew, `brew install python@3.12`.
  Note: the bundled `/usr/bin/python3` may just be a stub that asks for
  the Xcode Command Line Tools — `setup.sh` detects this and tells you.
- **Ollama** (free, local model): https://ollama.com/download or
  `brew install ollama`. Without it, chat and hey_myra (voice) do not work;
  files, routines, memory and local search do.
- **Git** (recommended): cloning avoids Gatekeeper quarantine.

## 2. Download and install

```bash
git clone <repository-url> myra-agent
cd myra-agent
./setup.sh
```

Options: `./setup.sh --vision` (OCR/PC control, heavy), `--audio`
(local audio transcription), `--browser` (Playwright Chromium),
`--pull-model` (downloads the Ollama chat model).

Setup creates `.venv/` inside the project folder and installs only
there: core dependencies + document reading (pypdf). Nothing goes into
the system Python.

### If you downloaded the ZIP in a browser (Gatekeeper/quarantine)

Downloaded files get the `com.apple.quarantine` attribute and macOS may
block scripts/apps. Options, cleanest first:

1. Clone with `git clone` (no quarantine).
2. Remove quarantine from this folder only:
   `xattr -dr com.apple.quarantine .` (or `./setup.sh --fix-quarantine`).
3. Right-click the file > **Open** (for apps).

## 3. Start

```bash
./start.sh            # starts Ollama (if installed) + backend on 127.0.0.1:8000
./start.sh --check    # diagnostics only
.venv/bin/python scripts/doctor.py   # full diagnostics
```

User data (memory, settings, workspace, local token) lives in
`~/Library/Application Support/MYRA`, outside the repository. Every
user starts from zero, with nobody else's keys.

The floating widget (Tauri) is built from `src-tauri/` and needs Rust +
Xcode Command Line Tools on a Mac (`cargo tauri build`); there is no
signed/notarized `.app` published yet — unsigned, Gatekeeper requires
right-click > Open the first time. The backend and local features do
not depend on the widget.

## 4. macOS permissions

In **System Settings > Privacy & Security**, grant to Terminal (or the
app running Myra):

| Permission | What for |
|---|---|
| Microphone | hey_myra (voice call) |
| Accessibility | Mouse and keyboard (pyautogui) |
| Screen Recording | Screenshot and screen context |
| Automation | Controlling other apps (macOS asks per app) |

Without a permission, the matching feature returns an error explaining
what to grant — the rest of Myra keeps working.

## 5. Common problems

- **`python3` asks for Xcode / old version** → install Python 3.11+
  (step 1) and rerun `./setup.sh`.
- **`./setup.sh: Permission denied`** → `chmod +x setup.sh start.sh`
  (ZIPs sometimes lose the executable bit).
- **Backend starts but chat fails** → Ollama stopped or no model:
  `ollama serve` and `ollama pull qwen2.5:3b-instruct-q5_K_M`.
- **Mouse/keyboard/screen denied** → step 4 permissions; after granting,
  quit and reopen Terminal.
- **General diagnostics** → `.venv/bin/python scripts/doctor.py --json`.

## .app/.dmg installer without an Apple licence (GitHub)

Myra is published on GitHub precisely to avoid paying Apple's
developer licence, so `Myra.app`/`Myra.dmg` is **not signed or
notarized** — and works for a new user like this: download the DMG,
drag Myra to Applications, then on **first launch** right-click the
app > **Open** > **Open** again (Gatekeeper prompt, once only), or
System Settings > Privacy & Security > "Open Anyway". First run
bootstraps dependencies automatically; no manual package installs.
Build on a Mac with `./scripts/build-macos-app.sh`.
