use tauri::Manager;
use std::sync::atomic::{AtomicBool, Ordering};

static WIDGET_USER_HIDDEN: AtomicBool = AtomicBool::new(false);

fn widget_autostart_enabled() -> bool {
    match std::env::var("MYRA_WIDGET").unwrap_or_default().as_str() {
        "1" | "true" | "on" => return true,
        "0" | "false" | "off" => return false,
        _ => {}
    }
    let mut candidates = Vec::new();
    if let Ok(d) = std::env::var("MYRA_DATA_DIR") { candidates.push(std::path::PathBuf::from(d).join("settings.json")); }
    if let Ok(d) = std::env::var("LOCALAPPDATA") { candidates.push(std::path::PathBuf::from(d).join("MYRA").join("settings.json")); }
    if let Ok(h) = std::env::var("HOME") {
        candidates.push(std::path::PathBuf::from(&h).join("Library/Application Support/MYRA/settings.json"));
        candidates.push(std::path::PathBuf::from(h).join(".local/share/myra/settings.json"));
    }
    for path in candidates {
        if let Ok(text) = std::fs::read_to_string(&path) {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(&text) {
                if let Some(on) = v.get("widget_autostart").and_then(|x| x.as_bool()) { return on; }
            }
        }
    }
    true // padrão ligado
}

fn apply_widget_visibility(app: &tauri::AppHandle) -> bool {
    let visible = widget_autostart_enabled() && !WIDGET_USER_HIDDEN.load(Ordering::SeqCst);
    if let Some(win) = app.get_webview_window("main") {
        if visible { let _ = win.show(); let _ = win.set_always_on_top(true); }
        else { let _ = win.hide(); }
    }
    visible
}


// ============================================================
// Win32: GetCursorPos (posicao global do mouse na tela)
// ============================================================
#[cfg(target_os = "windows")]
mod win32 {
    use std::os::raw::c_int;

    #[repr(C)]
    #[derive(Default, Clone, Copy)]
    pub struct POINT {
        pub x: c_int,
        pub y: c_int,
    }

    extern "system" {
        pub fn GetCursorPos(lpPoint: *mut POINT) -> i32;
    }

    pub fn cursor_pos() -> POINT {
        let mut p = POINT::default();
        unsafe {
            GetCursorPos(&mut p);
        }
        p
    }
}

#[cfg(target_os = "macos")]
mod win32 {
    // Cursor global no macOS via CoreGraphics (sem crate extra):
    // CGEventCreate(NULL) + CGEventGetLocation devolve pontos lógicos
    // com origem no canto superior esquerdo da tela principal.
    #[derive(Default, Clone, Copy)]
    pub struct POINT { pub x: i32, pub y: i32 }
    #[repr(C)]
    struct CGPoint { x: f64, y: f64 }
    #[link(name = "ApplicationServices", kind = "framework")]
    extern "C" {
        fn CGEventCreate(source: *const std::ffi::c_void) -> *mut std::ffi::c_void;
        fn CGEventGetLocation(event: *mut std::ffi::c_void) -> CGPoint;
        fn CFRelease(cf: *mut std::ffi::c_void);
    }
    pub fn cursor_pos() -> POINT {
        unsafe {
            let event = CGEventCreate(std::ptr::null());
            if event.is_null() { return POINT::default(); }
            let loc = CGEventGetLocation(event);
            CFRelease(event);
            POINT { x: loc.x as i32, y: loc.y as i32 }
        }
    }
}

#[cfg(not(any(target_os = "windows", target_os = "macos")))]
mod win32 {
    #[derive(Default, Clone, Copy)]
    pub struct POINT { pub x: i32, pub y: i32 }
    pub fn cursor_pos() -> POINT { POINT::default() }
}

// ============================================================
// IPC: posicao global do cursor
// ============================================================
#[tauri::command]
fn get_mouse_pos() -> Result<serde_json::Value, String> {
    let p = win32::cursor_pos();
    Ok(serde_json::json!({ "x": p.x, "y": p.y }))
}

// ============================================================
// IPC: click-through condicional (por label)
// ============================================================
#[tauri::command]
fn set_ignore_cursor_events(
    app: tauri::AppHandle,
    label: String,
    ignore: bool,
) -> Result<(), String> {
    let win = app
        .get_webview_window(&label)
        .ok_or_else(|| format!("janela {} nao encontrada", label))?;
    win.set_ignore_cursor_events(ignore).map_err(|e| e.to_string())?;
    Ok(())
}

// ============================================================
// IPC: widget sizing
// ============================================================

#[tauri::command]
fn resize_window(window: tauri::Window, width: u32, height: u32) -> Result<(), String> {
    window
        .set_size(tauri::LogicalSize::new(width, height))
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn set_widget_size(window: tauri::Window, size: String) -> Result<(), String> {
    let (width, height) = match size.as_str() {
        "idle" => (320.0, 144.0),
        "pill" => (252.0, 44.0),
        "running" | "done" | "error" => (340.0, 340.0),
        "compact" => (84.0, 44.0),
        "compact-playing" => (152.0, 44.0),
        _ => return Err(format!("unknown widget size: {size}")),
    };
    window
        .set_size(tauri::LogicalSize::new(width, height))
        .map_err(|e| e.to_string())
}

// ============================================================
// IPC: recursos do widget vivo (GPU, topmost e cursor global)
// ============================================================
#[tauri::command]
async fn get_gpu_info() -> serde_json::Value {
    let output = std::process::Command::new("nvidia-smi")
        .args(["--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"])
        .output();
    let output = match output {
        Ok(o) if o.status.success() => o,
        _ => return serde_json::json!({ "ok": false, "error": "nvidia-smi indisponivel" }),
    };
    let line = String::from_utf8_lossy(&output.stdout);
    let parts: Vec<&str> = line.lines().next().unwrap_or("").split(',').map(str::trim).collect();
    if parts.len() < 2 {
        return serde_json::json!({ "ok": false, "error": "resposta da GPU invalida" });
    }
    let used = parts[0].parse::<u64>().unwrap_or(0);
    let total = parts[1].parse::<u64>().unwrap_or(0);
    serde_json::json!({ "ok": true, "used": used, "total": total })
}
#[tauri::command]
fn set_widget_visible(app: tauri::AppHandle, visible: bool) -> Result<bool, String> {
    // Toggle explícito do topo/widget: vale nesta sessão. Reabrir a
    // plataforma restaura conforme autostart (não fica preso oculto).
    WIDGET_USER_HIDDEN.store(!visible, Ordering::SeqCst);
    if visible {
        let win = app.get_webview_window("main").ok_or_else(|| "janela main nao encontrada".to_string())?;
        win.show().map_err(|e| e.to_string())?;
        win.set_always_on_top(true).map_err(|e| e.to_string())?;
        Ok(true)
    } else {
        Ok(apply_widget_visibility(&app))
    }
}
#[tauri::command]
fn ensure_backend() -> Result<bool, String> {
    // Supervisor: backend caído -> sobe de novo localmente.
    use std::io::{Read, Write};
    if let Ok(mut stream) = std::net::TcpStream::connect("127.0.0.1:8000") {
        let _ = stream.write_all(b"GET /identity HTTP/1.0\r\nHost: localhost\r\n\r\n");
        let mut buf = [0u8; 64];
        if stream.read(&mut buf).unwrap_or(0) > 0 { return Ok(true); }
    }
    let cwd = std::env::current_dir().unwrap_or_default();
    let python = if cfg!(windows) { cwd.join(".venv/Scripts/python.exe") }
        else { cwd.join(".venv/bin/python") };
    let exe = if python.exists() { python } else {
        std::path::PathBuf::from(if cfg!(windows) { "python" } else { "python3" }) };
    std::process::Command::new(exe)
        .args(["-m", "uvicorn", "agent:app", "--host", "127.0.0.1", "--port", "8000"])
        .current_dir(&cwd)
        .spawn().map_err(|e| e.to_string())?;
    Ok(true)
}
#[tauri::command]
fn open_desktop(app: tauri::AppHandle) -> Result<bool, String> {
    WIDGET_USER_HIDDEN.store(false, Ordering::SeqCst);
    if let Some(desktop) = app.get_webview_window("desktop") {
        desktop.show().map_err(|e| e.to_string())?;
        let _ = desktop.set_focus();
    }
    Ok(apply_widget_visibility(&app))
}
#[tauri::command]
fn get_widget_visible(app: tauri::AppHandle) -> bool {
    app.get_webview_window("main")
        .and_then(|w| w.is_visible().ok()).unwrap_or(false)
}
#[tauri::command]
fn open_external_url(url: String) -> Result<bool, String> {
    // Só http/https; nunca file:// ou esquemas arbitrários da webview.
    if !(url.starts_with("https://") || url.starts_with("http://")) {
        return Err("URL externa inválida".to_string());
    }
    #[cfg(target_os = "windows")]
    let mut cmd = { let mut c = std::process::Command::new("cmd");
        c.args(["/C", "start", "", &url]); c };
    #[cfg(target_os = "macos")]
    let mut cmd = { let mut c = std::process::Command::new("open");
        c.arg(&url); c };
    #[cfg(not(any(target_os = "windows", target_os = "macos")))]
    let mut cmd = { let mut c = std::process::Command::new("xdg-open");
        c.arg(&url); c };
    cmd.spawn().map_err(|e| e.to_string())?;
    Ok(true)
}
#[tauri::command]
fn toggle_always_on_top(app: tauri::AppHandle, on_top: bool) -> Result<bool, String> {
    let win = app.get_webview_window("main").ok_or_else(|| "janela main nao encontrada".to_string())?;
    win.set_always_on_top(on_top).map_err(|e| e.to_string())?;
    Ok(on_top)
}
#[tauri::command]
fn get_cursor_relative_to_window(app: tauri::AppHandle) -> serde_json::Value {
    let win = match app.get_webview_window("main") {
        Some(w) => w,
        None => return serde_json::json!({ "ok": false, "error": "janela main indisponivel" }),
    };
    let cursor = win32::cursor_pos();
    let position = match win.outer_position() {
        Ok(p) => p,
        Err(_) => return serde_json::json!({ "ok": false, "error": "posicao indisponivel" }),
    };
    let size = match win.outer_size() {
        Ok(s) => s,
        Err(_) => return serde_json::json!({ "ok": false, "error": "tamanho indisponivel" }),
    };
    #[cfg(target_os = "macos")]
    let (cx, cy) = {
        let scale = win.scale_factor().unwrap_or(1.0);
        ((position.x as f64 / scale) as i32 + (size.width as f64 / scale / 2.0) as i32,
         (position.y as f64 / scale) as i32 + (size.height as f64 / scale / 2.0) as i32)
    };
    #[cfg(not(target_os = "macos"))]
    let (cx, cy) = (position.x + size.width as i32 / 2,
                    position.y + size.height as i32 / 2);
    let dx = cursor.x - cx;
    let dy = cursor.y - cy;
    let dist = ((dx as f64 * dx as f64) + (dy as f64 * dy as f64)).sqrt();
    serde_json::json!({ "ok": true, "dx": dx, "dy": dy, "dist": dist, "win_w": size.width, "win_h": size.height })
}
// ============================================================
// IPC: TARS overlay visibility
// ============================================================

#[tauri::command]
fn set_overlay_visible(app: tauri::AppHandle, visible: bool) -> Result<(), String> {
    let overlay = app
        .get_webview_window("overlay")
        .ok_or_else(|| "janela overlay nao encontrada".to_string())?;

    if visible {
        overlay.show().map_err(|e| e.to_string())?;
        overlay.set_always_on_top(true).map_err(|e| e.to_string())?;
    } else {
        overlay.hide().map_err(|e| e.to_string())?;
    }
    Ok(())
}


// Token local criado pelo backend fora do repositório. O widget apenas lê o
// mesmo arquivo (ou MYRA_LOCAL_TOKEN) para autenticar suas chamadas locais.
fn local_token() -> Result<String, String> {
    if let Ok(token) = std::env::var("MYRA_LOCAL_TOKEN") {
        let token = token.trim().to_string();
        if !token.is_empty() { return Ok(token); }
    }
    let path = if let Ok(configured) = std::env::var("MYRA_LOCAL_TOKEN_FILE") {
        std::path::PathBuf::from(configured)
    } else if let Ok(local_app_data) = std::env::var("LOCALAPPDATA") {
        std::path::PathBuf::from(local_app_data).join("Myra").join("local_token")
    } else {
        let home = std::env::var("HOME").map_err(|_| "HOME indisponivel".to_string())?;
        let mac = std::path::PathBuf::from(&home).join("Library/Application Support/MYRA/local_token");
        if mac.exists() { mac } else {
            std::path::PathBuf::from(home).join(".local").join("share").join("myra").join("local_token")
        }
    };
    let token = std::fs::read_to_string(path)
        .map_err(|_| "token local ainda nao criado; inicie o backend".to_string())?
        .trim()
        .to_string();
    if token.len() < 32 { return Err("token local invalido".to_string()); }
    Ok(token)
}

#[tauri::command]
fn get_local_token() -> Result<String, String> { local_token() }

fn powershell_auth_header() -> Result<String, String> {
    let token = local_token()?.replace('\'', "''");
    Ok(format!("-Headers @{{ Authorization = 'Bearer {}' }}", token))
}

// ============================================================
// IPC: task status
// ============================================================

#[tauri::command]
async fn get_task_status() -> Result<serde_json::Value, String> {
    let url = "http://127.0.0.1:8000/task_status";
    let auth = powershell_auth_header()?;
    let response = std::thread::spawn(move || {
        std::process::Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                &format!(
                    "(Invoke-WebRequest -Uri '{}' {} -UseBasicParsing -TimeoutSec 3).Content",
                    url, auth
                ),
            ])
            .output()
            .ok()
            .filter(|o| o.status.success())
            .and_then(|o| String::from_utf8(o.stdout).ok())
    })
    .join()
    .map_err(|_| "thread panic".to_string())?
    .ok_or_else(|| "agent offline".to_string())?;

    serde_json::from_str(&response).map_err(|e| e.to_string())
}

// ============================================================
// IPC: cancel task
// ============================================================

#[tauri::command]
async fn cancel_task() -> Result<serde_json::Value, String> {
    let url = "http://127.0.0.1:8000/task_cancel";
    let auth = powershell_auth_header()?;
    let response = std::thread::spawn(move || {
        std::process::Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                &format!(
                    "(Invoke-WebRequest -Uri '{}' -Method POST {} -UseBasicParsing -TimeoutSec 3).Content",
                    url, auth
                ),
            ])
            .output()
            .ok()
            .filter(|o| o.status.success())
            .and_then(|o| String::from_utf8(o.stdout).ok())
    })
    .join()
    .map_err(|_| "thread panic".to_string())?
    .ok_or_else(|| "agent offline".to_string())?;

    serde_json::from_str(&response).map_err(|e| e.to_string())
}

// ============================================================
// RUN
// ============================================================

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_log::Builder::default().build())
        .setup(|app| {
            // Orb/widget sempre acima dos outros apps enquanto a Myra
            // estiver aberta, sem roubar foco (focus=false no conf).
            // Abrir a plataforma => widget aparece (autostart padrão ligado).
            WIDGET_USER_HIDDEN.store(false, Ordering::SeqCst);
            apply_widget_visibility(app.handle());
            if let Some(desktop) = app.get_webview_window("desktop") {
                let _ = desktop.show();
            }
            if let Some(overlay) = app.get_webview_window("overlay") {
                // Native click-through: the transparent window never blocks real clicks.
                overlay.set_ignore_cursor_events(true)?;
                overlay.set_always_on_top(true)?;
                overlay.hide()?;
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                match window.label() {
                    // Fechar a plataforma recolhe para o widget (processo e
                    // backend seguem vivos); reabrir pelo botão do widget
                    // ou relançar restaura plataforma + widget.
                    "desktop" => {
                        api.prevent_close();
                        let _ = window.hide();
                        apply_widget_visibility(window.app_handle());
                    }
                    "main" => {
                        api.prevent_close();
                        WIDGET_USER_HIDDEN.store(true, Ordering::SeqCst);
                        let _ = window.hide();
                    }
                    _ => {}
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            resize_window,
            set_widget_size,
            get_task_status,
            cancel_task,
            get_gpu_info,
            toggle_always_on_top,
            set_widget_visible,
            open_desktop,
            ensure_backend,
            open_external_url,
            get_widget_visible,
            get_cursor_relative_to_window,
            get_mouse_pos,
            set_ignore_cursor_events,
            set_overlay_visible,
            get_local_token
        ])
        .run(tauri::generate_context!())
        .expect("error while building tauri application");
}
