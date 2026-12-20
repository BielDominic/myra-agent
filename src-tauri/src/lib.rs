use tauri::{Emitter, Manager};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
static BACKEND_CHILD: Mutex<Option<std::process::Child>> = Mutex::new(None);
static DESKTOP_MINIMIZED: AtomicBool = AtomicBool::new(false);
static SHUTTING_DOWN: AtomicBool = AtomicBool::new(false);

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
    // Obrigatorio: abrir o Desktop abre o widget junto. Estado oculto de
    // sessao anterior/config antiga nao pode prender o orb invisivel;
    // so o toggle explicito NESTA sessao esconde.
    let _ = widget_autostart_enabled();
    let visible = !WIDGET_USER_HIDDEN.load(Ordering::SeqCst)
        && !DESKTOP_MINIMIZED.load(Ordering::SeqCst)
        && !SHUTTING_DOWN.load(Ordering::SeqCst);
    if let Some(win) = app.get_webview_window("main") {
        if visible {
            // Garante dentro da tela (posicao antiga pode estar fora).
            if let Ok(Some(monitor)) = win.current_monitor() {
                let m = monitor.size(); let pos = win.outer_position().unwrap_or_default();
                let size = win.outer_size().unwrap_or_default();
                if pos.x < 0 || pos.y < 0 || pos.x + 40 > m.width as i32 || pos.y + 40 > m.height as i32 {
                    let x = (m.width as i32 - size.width as i32 - 24).max(0);
                    let y = (m.height as i32 - size.height as i32 - 64).max(0);
                    let _ = win.set_position(tauri::PhysicalPosition::new(x, y));
                }
            }
            let _ = win.show(); let _ = win.set_always_on_top(true);
        } else { let _ = win.hide(); }
    }
    visible
}

fn hide_console(cmd: &mut std::process::Command) {
    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let _ = cmd;
}
fn backend_healthy() -> bool {
    use std::io::{Read, Write};
    let addr: std::net::SocketAddr = "127.0.0.1:8000".parse().unwrap();
    if let Ok(mut stream) = std::net::TcpStream::connect_timeout(&addr, std::time::Duration::from_millis(400)) {
        let _ = stream.set_read_timeout(Some(std::time::Duration::from_millis(600)));
        let _ = stream.write_all(b"GET /identity HTTP/1.0\r\nHost: localhost\r\n\r\n");
        let mut buf=[0u8;64]; return stream.read(&mut buf).unwrap_or(0)>0;
    }
    false
}
fn project_root() -> std::path::PathBuf {
    let mut starts=vec![std::env::current_dir().unwrap_or_default()];
    if let Ok(exe)=std::env::current_exe() { if let Some(d)=exe.parent(){starts.push(d.to_path_buf());} }
    for start in starts { let mut cur=Some(start.as_path());
        while let Some(d)=cur { if d.join("agent.py").exists(){return d.to_path_buf();}
            // instalado: exe em Programs/MYRA, projeto ao lado
            if d.join("app/agent.py").exists(){return d.join("app");}
            cur=d.parent(); } }
    std::env::current_dir().unwrap_or_default()
}
fn stop_managed_backend() {
    if let Ok(mut slot)=BACKEND_CHILD.lock() {
        if let Some(mut child)=slot.take() { let _=child.kill(); let _=child.wait(); }
    }
}
#[tauri::command]
fn restart_app(app: tauri::AppHandle) {
    // Reinicia o MESMO executavel instalado apos atualizar: sem
    // duplicar o app e preservando dados/configuracoes.
    if let Ok(exe) = std::env::current_exe() {
        let mut cmd = std::process::Command::new(exe);
        hide_console(&mut cmd);
        let _ = cmd.spawn();
    }
    shutdown_app(&app);
}
fn shutdown_app(app:&tauri::AppHandle){
    if SHUTTING_DOWN.swap(true,Ordering::SeqCst){return;}
    for label in ["main","overlay","desktop"] {
        if let Some(w)=app.get_webview_window(label){let _=w.hide();}
    }
    stop_managed_backend(); // só o backend que NÓS iniciamos
    app.exit(0);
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

/// Depois de crescer (resultados YouTube, balao do hover), garante a
/// janela inteira dentro da area util do monitor: perto da borda
/// inferior/direita ela sobe/volta em vez de sair da tela e cortar
/// a lista. Unidades fisicas (DPI real do monitor).
fn clamp_to_monitor(window: &tauri::Window) {
    let (Ok(Some(monitor)), Ok(pos), Ok(size)) = (
        window.current_monitor(),
        window.outer_position(),
        window.outer_size(),
    ) else { return };
    let area = monitor.work_area();
    let max_x = area.position.x + area.size.width as i32 - size.width as i32;
    let max_y = area.position.y + area.size.height as i32 - size.height as i32;
    let x = pos.x.clamp(area.position.x, max_x.max(area.position.x));
    let y = pos.y.clamp(area.position.y, max_y.max(area.position.y));
    if x != pos.x || y != pos.y {
        let _ = window.set_position(tauri::PhysicalPosition::new(x, y));
    }
}

#[tauri::command]
fn resize_window(window: tauri::Window, width: u32, height: u32) -> Result<(), String> {
    window
        .set_size(tauri::LogicalSize::new(width, height))
        .map_err(|e| e.to_string())?;
    clamp_to_monitor(&window);
    Ok(())
}

#[tauri::command]
fn set_widget_size(window: tauri::Window, size: String) -> Result<(), String> {
    let (width, height) = match size.as_str() {
        "idle" => (380.0, 196.0),
        "pill" => (252.0, 44.0),
        "running" => (540.0, 340.0),
        "done" | "error" => (340.0, 340.0),
        // Compacto com cabecalho completo (mascote, MYRA+estado,
        // relogio, telefone, minimizar, engrenagem); a largura real
        // e medida no JS (larguraCompacto) via resize_window.
        "compact" => (264.0, 64.0),
        "compact-timer" => (420.0, 64.0),
        "compact-no-clock" => (264.0, 64.0),
        "compact-hover" => (264.0, 106.0),
        "compact-timer-hover" => (420.0, 106.0),
        "compact-playing" => (356.0, 58.0),
        "compact-playing-more" => (356.0, 98.0),
        _ => return Err(format!("unknown widget size: {size}")),
    };
    window
        .set_size(tauri::LogicalSize::new(width, height))
        .map_err(|e| e.to_string())?;
    clamp_to_monitor(&window);
    Ok(())
}

#[tauri::command]
fn set_widget_position(window: tauri::Window, x: f64, y: f64) -> Result<(), String> {
    window
        .set_position(tauri::LogicalPosition::new(x, y))
        .map_err(|e| e.to_string())
}

// ============================================================
// IPC: recursos do widget vivo (GPU, topmost e cursor global)
// ============================================================
#[tauri::command]
async fn get_gpu_info() -> serde_json::Value {
    let mut gpu_cmd = std::process::Command::new("nvidia-smi");
    gpu_cmd.args(["--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"]);
    hide_console(&mut gpu_cmd);
    let output = gpu_cmd.output();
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
    if backend_healthy() { return Ok(true); } // já existe: não duplicar
    let mut slot = BACKEND_CHILD.lock().map_err(|e| e.to_string())?;
    if let Some(child) = slot.as_mut() {
        if child.try_wait().map_err(|e| e.to_string())?.is_none() {
            drop(slot);
            for _ in 0..20 { if backend_healthy(){return Ok(true);} std::thread::sleep(std::time::Duration::from_millis(250)); }
            return Ok(false);
        }
        *slot = None;
    }
    let root = project_root();
    // Descoberta do ambiente: "venv" E ".venv" (Windows usa venv;
    // procurar so .venv deixava o backend morto e o widget ausente).
    let candidatos: Vec<std::path::PathBuf> = if cfg!(windows) {
        vec![root.join("venv/Scripts/pythonw.exe"), root.join(".venv/Scripts/pythonw.exe"),
             root.join("venv/Scripts/python.exe"), root.join(".venv/Scripts/python.exe")]
    } else {
        vec![root.join("venv/bin/python"), root.join(".venv/bin/python"),
             root.join("venv/bin/python3"), root.join(".venv/bin/python3")]
    };
    let venv_py = candidatos.iter().find(|c| c.exists()).cloned()
        .unwrap_or_else(|| candidatos[0].clone());
    let venv_py2 = venv_py.clone();
    // Identidade MYRA do backend: nunca processo/icone "Python" na
    // barra de tarefas. No Windows usa copia do pythonw do venv como
    // MyraBackend.exe (criada/refrescada aqui e no updater).
    let exe = if cfg!(windows) && venv_py.exists() {
        let myra_backend = venv_py.with_file_name("MyraBackend.exe");
        // Só copia se faltar/estiver velho: recopiar sempre trazia de
        // volta o ícone embutido do Python por cima do oficial.
        // Só copia se faltar: o tamanho muda ao embutir o ícone, e
        // comparar tamanhos recopiar pythonw (ícone Python) por cima
        // do oficial a cada arranque.
        if !myra_backend.exists() {
            let _ = std::fs::copy(&venv_py, &myra_backend);
        }
        // Embute/repara o ícone oficial antes de arrancar (backend
        // parado aqui; se falhar, tenta no próximo arranque).
        let ico = root.join("src-tauri/icons/icon.ico");
        let script = root.join("scripts/embed_icon.py");
        if myra_backend.exists() && ico.exists() && script.exists() {
            let mut c = std::process::Command::new(&venv_py);
            c.args([script.to_string_lossy().as_ref(),
                    myra_backend.to_string_lossy().as_ref(),
                    ico.to_string_lossy().as_ref()]);
            hide_console(&mut c);
            let _ = c.status();
        }
        if myra_backend.exists() { myra_backend } else { venv_py }
    } else if venv_py.exists() { venv_py } else if venv_py2.exists() { venv_py2 }
        else { std::path::PathBuf::from(if cfg!(windows) { "pythonw" } else { "python3" }) };
    let mut cmd = std::process::Command::new(exe);
    cmd.args(["-m", "uvicorn", "agent:app", "--host", "127.0.0.1", "--port", "8000"])
        .current_dir(&root)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    hide_console(&mut cmd);
    *slot = Some(cmd.spawn().map_err(|e| e.to_string())?);
    drop(slot);
    for _ in 0..40 { if backend_healthy(){return Ok(true);} std::thread::sleep(std::time::Duration::from_millis(250)); }
    Ok(false)
}
#[tauri::command]
fn open_desktop(app: tauri::AppHandle) -> Result<bool, String> {
    WIDGET_USER_HIDDEN.store(false, Ordering::SeqCst);
    if let Some(desktop) = app.get_webview_window("desktop") {
        let _ = desktop.set_title("MYRA");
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
fn abrir_url_externa(url: &str) -> Result<bool, String> {
    // Só http/https; nunca file:// ou esquemas arbitrários da webview.
    if !(url.starts_with("https://") || url.starts_with("http://")) {
        return Err("URL externa inválida".to_string());
    }
    let url = url.to_string();
    #[cfg(target_os = "windows")]
    let mut cmd = { let mut c = std::process::Command::new("rundll32");
        c.args(["url.dll,FileProtocolHandler", &url]); c };
    #[cfg(target_os = "macos")]
    let mut cmd = { let mut c = std::process::Command::new("open");
        c.arg(&url); c };
    #[cfg(not(any(target_os = "windows", target_os = "macos")))]
    let mut cmd = { let mut c = std::process::Command::new("xdg-open");
        c.arg(&url); c };
    hide_console(&mut cmd);
    cmd.spawn().map_err(|e| e.to_string())?;
    Ok(true)
}
#[tauri::command]
fn open_external_url(url: String) -> Result<bool, String> {
    abrir_url_externa(&url)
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

fn backend_http(method:&str,path:&str)->Result<serde_json::Value,String>{
    use std::io::{Read,Write};
    let token=local_token()?;
    let addr:std::net::SocketAddr="127.0.0.1:8000".parse().unwrap();
    let mut stream=std::net::TcpStream::connect_timeout(&addr,std::time::Duration::from_secs(3))
        .map_err(|_|"agent offline".to_string())?;
    let _=stream.set_read_timeout(Some(std::time::Duration::from_secs(5)));
    let req=format!("{} {} HTTP/1.0
Host: localhost
Authorization: Bearer {}
Content-Length: 0

",method,path,token);
    stream.write_all(req.as_bytes()).map_err(|e|e.to_string())?;
    let mut raw=String::new(); stream.read_to_string(&mut raw).map_err(|e|e.to_string())?;
    let body=raw.split("

").nth(1).ok_or("resposta invalida")?;
    serde_json::from_str(body).map_err(|e|e.to_string())
}

// ============================================================
// IPC: task status
// ============================================================

#[tauri::command]
async fn get_task_status() -> Result<serde_json::Value, String> { backend_http("GET","/task_status") }

// ============================================================
// IPC: cancel task
// ============================================================

#[tauri::command]
async fn cancel_task() -> Result<serde_json::Value, String> { backend_http("POST","/task_cancel") }


// ============================================================
// YouTube real dentro da Myra (webview filha nativa)
// ============================================================
// O utilizador rejeitou a réplica "Explorar": quer o próprio
// YouTube. youtube.com recusa iframe (X-Frame-Options), por isso
// a via real é uma webview filha (multiwebview, feature
// "unstable") posicionada sobre o palco da aba Música. É o site
// verdadeiro: home, recomendações, pesquisa, canais, playlists.
// Sem IPC para a página remota (nada de token/comandos expostos
// ao youtube.com): o estado do vídeo (id/título/posição/a tocar)
// volta por uma ponte mínima via document.title, lida em
// on_document_title_changed e emitida só para a janela desktop.

const YOUTUBE_LABEL: &str = "youtube";
const YOUTUBE_HOME: &str = "https://www.youtube.com/";

fn youtube_host_permitido(host: &str) -> bool {
    // YouTube + fluxo de login/consentimento Google. Qualquer outro
    // destino (links externos em descrições etc.) abre no navegador
    // do sistema, nunca dentro da Myra.
    host == "youtube.com" || host.ends_with(".youtube.com")
        || host == "youtu.be"
        || matches!(host,
            "accounts.google.com" | "consent.google.com"
            | "www.google.com" | "myaccount.google.com")
}

fn youtube_url_permitida(url: &str) -> bool {
    let Some(resto) = url.strip_prefix("https://") else { return false };
    let host = resto.split(['/', '?', '#', ':']).next().unwrap_or("");
    youtube_host_permitido(host)
}

// Ponte de estado injetada só em páginas do YouTube: lê o <video>
// real e publica id/título/posição/a tocar via document.title.
// Também expõe __myraYtControl para pause/play/seek/next vindos
// dos comandos Rust (ações fixas, nunca JS arbitrário do frontend).
const YOUTUBE_BRIDGE: &str = r#"
(() => {
  if (!/(^|\.)youtube\.com$/.test(location.hostname)) return;
  if (window.__myraYtBridge) return;
  window.__myraYtBridge = true;
  const videoId = () => {
    const u = new URL(location.href);
    if (u.pathname === '/watch') return u.searchParams.get('v') || '';
    const m = u.pathname.match(/^\/(shorts|live|embed)\/([\w-]{6,})/);
    return m ? m[2] : '';
  };
  window.__myraYtControl = (acao, valor) => {
    const v = document.querySelector('video');
    if (acao === 'pause') v && v.pause();
    else if (acao === 'play') v && v.play();
    else if (acao === 'seek' && v && isFinite(valor)) v.currentTime = valor;
    else if (acao === 'next') {
      const b = document.querySelector('.ytp-next-button');
      if (b) b.click();
    }
  };
  let ultimo = '';
  const publicar = () => {
    try {
      const v = document.querySelector('video');
      const estado = {
        video_id: videoId(),
        titulo: document.title.replace(/ - YouTube$/, ''),
        url: location.href,
        playing: !!(v && !v.paused && !v.ended && v.readyState > 2),
        posicao_seg: v ? Math.floor(v.currentTime || 0) : 0,
        duracao_seg: v && isFinite(v.duration) ? Math.floor(v.duration) : 0,
      };
      const chave = [estado.video_id, estado.titulo, estado.playing,
        Math.floor(estado.posicao_seg / 2)].join('|');
      if (chave === ultimo) return;
      ultimo = chave;
      const original = document.title;
      document.title = 'MYRA_YT_STATE:' +
        encodeURIComponent(JSON.stringify(estado));
      setTimeout(() => {
        if (document.title.startsWith('MYRA_YT_STATE:'))
          document.title = original;
      }, 60);
    } catch (_) {}
  };
  setInterval(publicar, 1000);
  document.addEventListener('yt-navigate-finish', publicar);
})();
"#;

fn percent_decode(texto: &str) -> String {
    let bytes = texto.as_bytes();
    let mut out: Vec<u8> = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            let hex = std::str::from_utf8(&bytes[i + 1..i + 3]).unwrap_or("");
            if let Ok(b) = u8::from_str_radix(hex, 16) {
                out.push(b); i += 3; continue;
            }
        }
        out.push(bytes[i]); i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn youtube_webview(app: &tauri::AppHandle)
    -> Result<tauri::webview::Webview, String> {
    app.get_webview(YOUTUBE_LABEL)
        .ok_or_else(|| "YouTube ainda não foi aberto".to_string())
}

/// Mostra (criando se preciso) o youtube.com real sobre o palco da
/// aba Música. Async de propósito: criar webview em comando
/// síncrono faz deadlock no Windows (WebView2).
#[tauri::command]
async fn youtube_show(app: tauri::AppHandle, x: f64, y: f64,
                      width: f64, height: f64,
                      url: Option<String>) -> Result<bool, String> {
    let pos = tauri::LogicalPosition::new(x.max(0.0), y.max(0.0));
    let size = tauri::LogicalSize::new(width.max(50.0), height.max(50.0));
    if let Some(webview) = app.get_webview(YOUTUBE_LABEL) {
        webview.set_position(pos).map_err(|e| e.to_string())?;
        webview.set_size(size).map_err(|e| e.to_string())?;
        webview.show().map_err(|e| e.to_string())?;
        if let Some(url) = url.filter(|u| youtube_url_permitida(u)) {
            let parsed: tauri::Url = url.parse::<tauri::Url>().map_err(|e| e.to_string())?;
            webview.navigate(parsed).map_err(|e| e.to_string())?;
        }
        return Ok(true);
    }
    let janela = app.get_window("desktop")
        .ok_or_else(|| "janela da plataforma não encontrada".to_string())?;
    let inicial = url.filter(|u| youtube_url_permitida(u))
        .unwrap_or_else(|| YOUTUBE_HOME.to_string());
    let parsed: tauri::Url = inicial.parse::<tauri::Url>()
        .map_err(|e| e.to_string())?;
    let app_nav = app.clone();
    let app_titulo = app.clone();
    let app_janela = app.clone();
    let builder = tauri::webview::WebviewBuilder::new(
            YOUTUBE_LABEL, tauri::WebviewUrl::External(parsed))
        .initialization_script(YOUTUBE_BRIDGE)
        .on_navigation(move |url| {
            let texto = url.to_string();
            let _ = app_nav.emit_to("desktop", "myra-youtube-nav",
                serde_json::json!({ "url": texto }));
            if texto == "about:blank" { return true; }
            if youtube_url_permitida(&texto) { return true; }
            // Link externo: navegador do sistema, nunca aqui dentro.
            let _ = abrir_url_externa(&texto);
            false
        })
        .on_new_window(move |url, _features| {
            let texto = url.to_string();
            if youtube_url_permitida(&texto) {
                // target=_blank do próprio YouTube navega na mesma vista.
                let _ = app_janela.emit_to("desktop",
                    "myra-youtube-new-window",
                    serde_json::json!({ "url": texto }));
            } else {
                let _ = abrir_url_externa(&texto);
            }
            tauri::webview::NewWindowResponse::Deny
        })
        .on_document_title_changed(move |_webview, titulo| {
            if let Some(payload) = titulo.strip_prefix("MYRA_YT_STATE:") {
                if let Ok(estado) = serde_json::from_str::<serde_json::Value>(
                        &percent_decode(payload)) {
                    let _ = app_titulo.emit_to("desktop",
                        "myra-youtube-state", estado);
                }
            }
        });
    janela.add_child(builder, pos, size).map_err(|e| e.to_string())?;
    Ok(true)
}

#[tauri::command]
fn youtube_bounds(app: tauri::AppHandle, x: f64, y: f64,
                  width: f64, height: f64) -> Result<bool, String> {
    let webview = youtube_webview(&app)?;
    webview.set_position(tauri::LogicalPosition::new(x.max(0.0), y.max(0.0)))
        .map_err(|e| e.to_string())?;
    webview.set_size(tauri::LogicalSize::new(width.max(50.0), height.max(50.0)))
        .map_err(|e| e.to_string())?;
    Ok(true)
}

#[tauri::command]
fn youtube_hide(app: tauri::AppHandle) -> Result<bool, String> {
    if let Some(webview) = app.get_webview(YOUTUBE_LABEL) {
        webview.hide().map_err(|e| e.to_string())?;
    }
    Ok(true)
}

#[tauri::command]
fn youtube_navigate(app: tauri::AppHandle, url: String)
    -> Result<bool, String> {
    if !youtube_url_permitida(&url) {
        return Err("só URLs do YouTube podem abrir nesta vista".to_string());
    }
    let parsed: tauri::Url = url.parse::<tauri::Url>()
        .map_err(|e| e.to_string())?;
    youtube_webview(&app)?.navigate(parsed).map_err(|e| e.to_string())?;
    Ok(true)
}

/// Voltar/avançar/recarregar e controlo do vídeo real. Ações fixas
/// mapeadas aqui — o frontend nunca injeta JS arbitrário.
#[tauri::command]
fn youtube_control(app: tauri::AppHandle, acao: String,
                   valor: Option<f64>) -> Result<bool, String> {
    let webview = youtube_webview(&app)?;
    let script = match acao.as_str() {
        "back" => "history.back()".to_string(),
        "forward" => "history.forward()".to_string(),
        "reload" => { webview.reload().map_err(|e| e.to_string())?;
                      return Ok(true); }
        "pause" | "play" | "next" =>
            format!("window.__myraYtControl && __myraYtControl('{acao}')"),
        "seek" => format!(
            "window.__myraYtControl && __myraYtControl('seek', {})",
            valor.unwrap_or(0.0).max(0.0)),
        _ => return Err(format!("ação do YouTube inválida: {acao}")),
    };
    webview.eval(script).map_err(|e| e.to_string())?;
    Ok(true)
}

// ============================================================
// RUN
// ============================================================

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    // Já há uma instância? Pede-lhe para mostrar Desktop+widget e sai,
    // sem abrir segundo processo/janela/widget.
    {
        use std::io::Write;
        let addr: std::net::SocketAddr = "127.0.0.1:47831".parse().unwrap();
        if let Ok(mut st) = std::net::TcpStream::connect_timeout(&addr, std::time::Duration::from_millis(300)) {
            let _ = st.write_all(b"show\n");
            return;
        }
    }
    // AppUserModelID próprio: barra de tarefas agrupa como MYRA com o
    // ícone oficial, nunca como Python/processo genérico.
    #[cfg(windows)]
    unsafe {
        #[link(name = "shell32")]
        extern "system" {
            fn SetCurrentProcessExplicitAppUserModelID(app_id: *const u16) -> i32;
        }
        let id: Vec<u16> = "Myra.Desktop.1\0".encode_utf16().collect();
        SetCurrentProcessExplicitAppUserModelID(id.as_ptr());
    }
    tauri::Builder::default()
        .plugin(tauri_plugin_log::Builder::default().build())
        .plugin(tauri_plugin_global_shortcut::Builder::new()
            .with_handler(|app, shortcut, event| {
                if event.state() == tauri_plugin_global_shortcut::ShortcutState::Pressed {
                    let nome = shortcut.to_string();
                    let _ = app.emit("myra-global-shortcut", nome);
                }
            })
            .build())
        .setup(|app| {
            // Orb/widget sempre acima dos outros apps enquanto a Myra
            // estiver aberta, sem roubar foco (focus=false no conf).
            // Abrir a plataforma => widget aparece (autostart padrão ligado).
            WIDGET_USER_HIDDEN.store(false, Ordering::SeqCst);
            apply_widget_visibility(app.handle());
            // Atalhos globais: Ctrl+Shift+M compacto/expandido,
            // Ctrl+Shift+Espaço pergunta rápida (frontend reage).
            {
                use tauri_plugin_global_shortcut::GlobalShortcutExt;
                let _ = app.global_shortcut().register("ctrl+shift+m");
                let _ = app.global_shortcut().register("ctrl+shift+space");
            }
            // Backend automático em segundo plano, sem terminal e sem duplicar.
            // widget abre mesmo com backend recuperando: ensure_backend roda em
            // thread separada e nunca bloqueia mostrar desktop/widget.
            std::thread::spawn(|| { let _ = ensure_backend(); });
            // Instância única: segunda abertura só traz esta janela à frente.
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                use std::io::Read;
                if let Ok(listener) = std::net::TcpListener::bind("127.0.0.1:47831") {
                    for stream in listener.incoming() {
                        if let Ok(mut st) = stream {
                            let mut b=[0u8;16]; let _=st.read(&mut b);
                            DESKTOP_MINIMIZED.store(false, Ordering::SeqCst);
                            if let Some(d)=handle.get_webview_window("desktop"){
                                let _=d.unminimize(); let _=d.show(); let _=d.set_focus();
                            }
                            apply_widget_visibility(&handle);
                        }
                    }
                }
            });
            if let Some(desktop) = app.get_webview_window("desktop") {
                // Título da janela/barra de tarefas é sempre MYRA,
                // nunca o nome do processo backend (Python).
                let _ = desktop.set_title("MYRA");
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
            match event {
                tauri::WindowEvent::CloseRequested { api, .. } => {
                    match window.label() {
                        // Fechar a interface (X) fecha o widget junto e sai
                        // por completo: sem widget órfão nem processo invisível.
                        "desktop" => { api.prevent_close(); shutdown_app(window.app_handle()); }
                        // Widget NUNCA fecha sozinho: X/Alt+F4/foco/timeout
                        // não ocultam. Só o toggle da plataforma
                        // (set_widget_visible) oculta/ativa o widget.
                        "main" => { api.prevent_close(); }
                        _ => {}
                    }
                }
                tauri::WindowEvent::Resized(_) if window.label() == "desktop" => {
                    // Minimizar a plataforma NÃO esconde o widget (música
                    // e mascote continuam); restaurar reafirma a
                    // visibilidade do toggle/autostart.
                    let minimized = window.is_minimized().unwrap_or(false);
                    if minimized != DESKTOP_MINIMIZED.swap(minimized, Ordering::SeqCst)
                        && !minimized && !SHUTTING_DOWN.load(Ordering::SeqCst) {
                        apply_widget_visibility(window.app_handle());
                    }
                }
                _ => {}
            }
        })
        .invoke_handler(tauri::generate_handler![
            resize_window,
            set_widget_size,
            set_widget_position,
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
            get_local_token,
            restart_app,
            youtube_show,
            youtube_bounds,
            youtube_hide,
            youtube_navigate,
            youtube_control
        ])
        .run(tauri::generate_context!())
        .expect("error while building tauri application");
}
