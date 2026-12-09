# MYRA Desktop platform source

This folder preserves the MYRA Desktop application source recovered from the local
backup-local-before-main-update-2026-12-09 Git stash.

## Technology

- Tauri 2 desktop shell (Rust).
- Frontend: vanilla HTML, CSS and JavaScript.
- The frontend is served from src/; the Tauri project is in src-tauri/.
- The app talks to the MYRA local backend at http://127.0.0.1:8000.
  The backend implementation remains in the repository root (agent.py and its
  current dependencies); it is not duplicated here.

## Build

From this directory, build the desktop shell with:

    cd src-tauri
    cargo build

For the Tauri development workflow, install the Tauri CLI and run cargo tauri dev
from src-tauri. The configured frontend directory is ../src.

## Scope

This snapshot contains application source, static UI assets, Tauri configuration,
Rust sources, installer hook, and the four PowerShell helper scripts referenced by
the Tauri bundle configuration. It intentionally excludes executables, build output,
target/, node_modules/, runtime data, credentials, and user-specific files.
