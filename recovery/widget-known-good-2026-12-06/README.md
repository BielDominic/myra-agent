# MYRA Widget — known-good recovery snapshot (6 December 2026)

This branch preserves the complete source set used for the working MYRA floating widget after the light-theme capsule and preferences-panel fixes were verified on the connected Windows PC.

## What is backed up

The snapshot mirrors the build inputs under `recovery/widget-known-good-2026-12-06/`:

- `src/index.html`
- `src/main.js`
- `src/style.css` — full 1,119-line stylesheet, including the final light-theme capsule surface, readable controls, preferences-panel rounded rectangle, transparent WebView canvas, and the unchanged dark-theme styling
- Widget UI dependencies: `src/components/ui/`, `src/tauri-widget.js`, `src/features.js`, `src/features-vida.js`, and `src/widget-transparency-fix.css`
- Overlay files: `src/overlay.html`, `src/overlay.css`, and `src/overlay.js`
- MYRA mark SVG and app icon (the PNG is stored as Base64 text so GitHub's text-file backup can preserve it)
- `src-tauri/tauri.conf.json`
- `src-tauri/src/lib.rs`
- `src-tauri/Cargo.toml`
- `src-tauri/Cargo.lock`
- `src-tauri/build.rs`

The snapshot is intentionally kept on its own branch so it can be recovered without overwriting unrelated work on the development branch.

## Restore on the Windows MYRA PC

1. Check out or download this branch into the existing project folder (normally `C:\computer-agent`).
2. Open PowerShell in the repository root.
3. Run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\restore-widget-known-good.ps1
   ```

The script backs up the current source files and installed executable first, restores the snapshot, runs `cargo build --release`, then replaces and launches the installed `myra-widget.exe`. If compilation fails, it puts the pre-restore source files back and does not replace the installed executable.

Default install directory: `%LOCALAPPDATA%\Programs\MYRA`. Override it with `-InstallDir` if MYRA is installed elsewhere. Use `-SkipLaunch` to install without opening the widget.

## Important

- This is a source/build recovery point, not just a CSS fragment.
- It does not contain API keys, tokens, personal data, or other secrets.
- The restore script expects Rust/Cargo and the MYRA project dependencies to be installed on the Windows PC.
- The dark theme was left intact; the verified visual correction applies to the light theme.
