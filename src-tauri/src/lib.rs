use serde::Serialize;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::Manager;
use tauri_plugin_dialog::DialogExt;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Serialize, Clone)]
pub struct RuntimeInfo {
    pub is_tauri: bool,
    pub os: String,
    pub arch: String,
    pub app_data_dir: Option<String>,
    pub api_base_url: String,
    pub backend_status: String,
    pub backend_pid: Option<u32>,
    pub restart_count: u32,
    pub last_error: Option<String>,
    pub ipc_token: Option<String>,
}

struct BackendInner {
    child: Option<Child>,
    port: u16,
    status: String,
    restart_count: u32,
    last_error: Option<String>,
    external_dev_server: bool,
    consecutive_health_failures: u32,
    ever_healthy: bool,
    started_at: Instant,
    ipc_token: String,
}

fn generate_ipc_token() -> String {
    let mut bytes = [0u8; 32];
    if getrandom::fill(&mut bytes).is_ok() {
        let mut hex = String::with_capacity(64);
        for b in bytes {
            use std::fmt::Write as _;
            let _ = write!(&mut hex, "{:02x}", b);
        }
        return hex;
    }
    panic!("OS CSPRNG unavailable for IPC token generation");
}

fn cleanup_stale_runtime_file(data_dir: Option<&PathBuf>, expected_token: Option<&str>) {
    let Some(dir) = data_dir else { return };
    let runtime_path = dir.join("runtime.json");
    if !runtime_path.is_file() {
        return;
    }
    if let Some(token) = expected_token.filter(|t| !t.is_empty()) {
        if let Ok(raw) = std::fs::read_to_string(&runtime_path) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                if val.get("token").and_then(|v| v.as_str()) != Some(token) {
                    return;
                }
            }
        }
    }
    let _ = std::fs::remove_file(&runtime_path);
}

struct BackendManager {
    inner: Mutex<BackendInner>,
    shutting_down: AtomicBool,
    app_data_dir: Mutex<Option<PathBuf>>,
}

impl BackendManager {
    fn new(port: u16, external_dev_server: bool) -> Arc<Self> {
        Arc::new(Self {
            inner: Mutex::new(BackendInner {
                child: None,
                port,
                status: if external_dev_server {
                    "external".to_string()
                } else {
                    "starting".to_string()
                },
                restart_count: 0,
                last_error: None,
                external_dev_server,
                consecutive_health_failures: 0,
                ever_healthy: false,
                started_at: Instant::now(),
                ipc_token: if external_dev_server {
                    String::new()
                } else {
                    generate_ipc_token()
                },
            }),
            shutting_down: AtomicBool::new(false),
            app_data_dir: Mutex::new(None),
        })
    }

    fn runtime_info(&self) -> RuntimeInfo {
        let app_data_dir = self
            .app_data_dir
            .lock()
            .expect("app_data_dir mutex poisoned")
            .as_ref()
            .map(|p| p.to_string_lossy().to_string());
        let guard = self.inner.lock().expect("backend mutex poisoned");
        RuntimeInfo {
            is_tauri: true,
            os: std::env::consts::OS.to_string(),
            arch: std::env::consts::ARCH.to_string(),
            app_data_dir,
            api_base_url: format!("http://127.0.0.1:{}", guard.port),
            backend_status: guard.status.clone(),
            backend_pid: guard.child.as_ref().map(|c| c.id()),
            restart_count: guard.restart_count,
            last_error: guard.last_error.clone(),
            ipc_token: if guard.ipc_token.is_empty() {
                None
            } else {
                Some(guard.ipc_token.clone())
            },
        }
    }
}

fn check_http_health(port: u16) -> bool {
    let addr: SocketAddr = match format!("127.0.0.1:{port}").parse() {
        Ok(a) => a,
        Err(_) => return false,
    };
    let mut stream = match TcpStream::connect_timeout(&addr, Duration::from_millis(400)) {
        Ok(s) => s,
        Err(_) => return false,
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(800)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(400)));
    let req = format!(
        "GET /health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = String::new();
    let _ = stream.read_to_string(&mut buf);
    buf.contains("200 OK") && (buf.contains("\"status\":\"ok\"") || buf.contains("\"status\": \"ok\""))
}

fn pick_available_port(preferred: u16) -> u16 {
    if let Ok(listener) = TcpListener::bind(("127.0.0.1", preferred)) {
        return listener.local_addr().map(|a| a.port()).unwrap_or(preferred);
    }
    if let Ok(listener) = TcpListener::bind(("127.0.0.1", 0)) {
        return listener.local_addr().map(|a| a.port()).unwrap_or(preferred);
    }
    preferred
}

fn find_sidecar_executable() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let exe_dir = exe.parent()?;
    let candidates = if cfg!(target_os = "windows") {
        vec![
            "tailorcv-backend.exe",
            "tailorcv-backend-x86_64-pc-windows-gnu.exe",
            "tailorcv-backend-x86_64-pc-windows-msvc.exe",
        ]
    } else if cfg!(target_os = "macos") {
        vec![
            "tailorcv-backend",
            "tailorcv-backend-aarch64-apple-darwin",
            "tailorcv-backend-x86_64-apple-darwin",
        ]
    } else {
        vec![
            "tailorcv-backend",
            "tailorcv-backend-x86_64-unknown-linux-gnu",
            "tailorcv-backend-aarch64-unknown-linux-gnu",
        ]
    };

    for name in candidates {
        let p = exe_dir.join(name);
        if p.is_file() {
            return Some(p);
        }
    }
    None
}

fn find_dev_backend_dir() -> Option<PathBuf> {
    let cwd = std::env::current_dir().ok()?;
    for candidate in [cwd.join("backend"), cwd.join("..").join("backend")] {
        if candidate.join("app").join("main.py").is_file() {
            return candidate.canonicalize().ok();
        }
    }
    None
}

fn spawn_backend_process(
    port: u16,
    data_dir: Option<&PathBuf>,
    ipc_token: &str,
) -> Result<Child, String> {
    let mut cmd = if let Some(sidecar) = find_sidecar_executable() {
        let mut c = Command::new(sidecar);
        c.env("TAILORCV_ENV", "production");
        c
    } else if let Some(backend_dir) = find_dev_backend_dir() {
        let venv_python = if cfg!(target_os = "windows") {
            backend_dir.join(".venv").join("Scripts").join("python.exe")
        } else {
            backend_dir.join(".venv").join("bin").join("python")
        };
        if !venv_python.is_file() {
            return Err("Python backend virtual environment was not found.".to_string());
        }
        let mut c = Command::new(venv_python);
        c.args(["-m", "app.main"]).current_dir(backend_dir);
        c.env("TAILORCV_ENV", "development");
        c
    } else {
        return Err("Neither packaged tailorcv-backend nor development backend was found.".to_string());
    };

    cmd.args(["--host", "127.0.0.1", "--port", &port.to_string()]);
    cmd.env("TAILORCV_HOST", "127.0.0.1");
    cmd.env("TAILORCV_PORT", port.to_string());
    if !ipc_token.is_empty() {
        cmd.env("TAILORCV_IPC_TOKEN", ipc_token);
        cmd.env("TAILORCV_REQUIRE_AUTH", "true");
    }
    if let Some(dir) = data_dir {
        cmd.args(["--data-dir", &dir.to_string_lossy()]);
        cmd.env("TAILORCV_DATA_DIR", dir);
    }
    cmd.stdin(Stdio::null());
    cmd.stdout(Stdio::null());
    cmd.stderr(Stdio::null());

    #[cfg(target_os = "windows")]
    {
        cmd.creation_flags(CREATE_NO_WINDOW);
    }

    cmd.spawn()
        .map_err(|e| format!("Failed to spawn local backend process: {e}"))
}

fn kill_child_process(mut child: Child) {
    #[cfg(target_os = "windows")]
    {
        let pid = child.id();
        // Run taskkill /T BEFORE child.kill() so Windows walks the full bootloader -> Python tree.
        let mut tk = Command::new("taskkill");
        tk.args(["/PID", &pid.to_string(), "/T", "/F"]);
        tk.stdin(Stdio::null());
        tk.stdout(Stdio::null());
        tk.stderr(Stdio::null());
        tk.creation_flags(CREATE_NO_WINDOW);
        let _ = tk.status();
        let _ = child.kill();
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = child.kill();
    }
    let _ = child.wait();
}

fn wait_until_healthy(port: u16, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if check_http_health(port) {
            return true;
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    false
}

fn start_supervisor_thread(manager: Arc<BackendManager>) {
    std::thread::spawn(move || {
        let mut restart_attempts_window: u32 = 0;

        loop {
            std::thread::sleep(Duration::from_secs(2));
            if manager.shutting_down.load(Ordering::SeqCst) {
                break;
            }

            let data_dir = manager
                .app_data_dir
                .lock()
                .expect("app_data_dir mutex poisoned")
                .clone();

            let (external, port, exited_msg, needs_health_restart) = {
                let mut guard = manager.inner.lock().expect("backend mutex poisoned");
                if guard.external_dev_server {
                    let healthy = check_http_health(guard.port);
                    guard.status = if healthy {
                        "healthy".to_string()
                    } else {
                        "degraded".to_string()
                    };
                    (true, guard.port, None, false)
                } else {
                    let mut exited: Option<String> = None;
                    if let Some(ref mut child) = guard.child {
                        match child.try_wait() {
                            Ok(Some(status)) => {
                                exited = Some(format!("Backend exited unexpectedly with {status}"));
                                guard.child = None;
                            }
                            Ok(None) => {}
                            Err(e) => {
                                exited = Some(format!("Failed querying backend process: {e}"));
                                guard.child = None;
                            }
                        }
                    } else {
                        exited = Some("Backend process handle missing".to_string());
                    }

                    if exited.is_some() {
                        (false, guard.port, exited, false)
                    } else {
                        let healthy = check_http_health(guard.port);
                        if healthy {
                            guard.status = "healthy".to_string();
                            guard.consecutive_health_failures = 0;
                            guard.ever_healthy = true;
                            guard.last_error = None;
                            restart_attempts_window = 0;
                            (false, guard.port, None, false)
                        } else {
                            let past_warmup = guard.ever_healthy
                                || guard.started_at.elapsed() > Duration::from_secs(18);
                            let failure_limit = if guard.ever_healthy { 2 } else { 5 };
                            if past_warmup {
                                guard.consecutive_health_failures += 1;
                                if guard.consecutive_health_failures >= failure_limit {
                                    guard.status = "degraded".to_string();
                                    (false, guard.port, None, true)
                                } else {
                                    (false, guard.port, None, false)
                                }
                            } else {
                                guard.status = "starting".to_string();
                                (false, guard.port, None, false)
                            }
                        }
                    }
                }
            };

            if external || manager.shutting_down.load(Ordering::SeqCst) {
                continue;
            }

            if exited_msg.is_some() || needs_health_restart {
                if restart_attempts_window >= 6 {
                    let mut guard = manager.inner.lock().expect("backend mutex poisoned");
                    guard.status = "degraded".to_string();
                    guard.last_error = exited_msg.or_else(|| {
                        Some("Backend stopped responding after multiple automatic restarts.".to_string())
                    });
                    continue;
                }

                restart_attempts_window += 1;
                let fresh_token = generate_ipc_token();
                {
                    let mut guard = manager.inner.lock().expect("backend mutex poisoned");
                    let dying_token = guard.ipc_token.clone();
                    if let Some(old) = guard.child.take() {
                        kill_child_process(old);
                        cleanup_stale_runtime_file(data_dir.as_ref(), Some(&dying_token));
                    }
                    guard.status = "restarting".to_string();
                    guard.restart_count += 1;
                    guard.last_error = exited_msg
                        .or_else(|| Some("Unresponsive backend restarted automatically".to_string()));
                    guard.consecutive_health_failures = 0;
                    guard.ever_healthy = false;
                    guard.ipc_token = fresh_token.clone();
                }

                std::thread::sleep(Duration::from_millis(600));
                let next_port = if check_http_health(port) {
                    port
                } else {
                    pick_available_port(port)
                };
                match spawn_backend_process(next_port, data_dir.as_ref(), &fresh_token) {
                    Ok(new_child) => {
                        let mut guard = manager.inner.lock().expect("backend mutex poisoned");
                        guard.port = next_port;
                        guard.child = Some(new_child);
                        guard.started_at = Instant::now();
                        guard.status = "starting".to_string();
                    }
                    Err(err) => {
                        let mut guard = manager.inner.lock().expect("backend mutex poisoned");
                        guard.status = "degraded".to_string();
                        guard.last_error = Some(err);
                    }
                }
            }
        }
    });
}

#[tauri::command]
fn get_runtime_info(manager: tauri::State<Arc<BackendManager>>) -> RuntimeInfo {
    manager.runtime_info()
}

#[tauri::command]
fn restart_backend(manager: tauri::State<Arc<BackendManager>>) -> Result<RuntimeInfo, String> {
    let data_dir = manager
        .app_data_dir
        .lock()
        .expect("app_data_dir mutex poisoned")
        .clone();

    let fresh_token = generate_ipc_token();
    let target_port = {
        let mut guard = manager.inner.lock().expect("backend mutex poisoned");
        if guard.external_dev_server {
            return Ok(manager.runtime_info());
        }
        if let Some(old) = guard.child.take() {
            let dying_token = guard.ipc_token.clone();
            kill_child_process(old);
            cleanup_stale_runtime_file(data_dir.as_ref(), Some(&dying_token));
        }
        guard.status = "restarting".to_string();
        guard.restart_count += 1;
        guard.consecutive_health_failures = 0;
        guard.ever_healthy = false;
        guard.last_error = None;
        guard.ipc_token = fresh_token.clone();
        pick_available_port(guard.port)
    };

    let child = spawn_backend_process(target_port, data_dir.as_ref(), &fresh_token)?;
    {
        let mut guard = manager.inner.lock().expect("backend mutex poisoned");
        guard.port = target_port;
        guard.child = Some(child);
        guard.started_at = Instant::now();
    }

    if wait_until_healthy(target_port, Duration::from_secs(12)) {
        let mut guard = manager.inner.lock().expect("backend mutex poisoned");
        guard.status = "healthy".to_string();
        guard.ever_healthy = true;
    }
    Ok(manager.runtime_info())
}

#[tauri::command]
async fn pick_export_directory(
    app: tauri::AppHandle,
    initial_dir: Option<String>,
) -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut builder = app
            .dialog()
            .file()
            .set_title("Select TailorCV Export Directory");

        if let Some(dir) = initial_dir.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
            let candidate = PathBuf::from(dir);
            if candidate.is_dir() {
                builder = builder.set_directory(candidate);
            } else if let Some(parent) = candidate.parent() {
                if parent.is_dir() {
                    builder = builder.set_directory(parent);
                }
            }
        }

        match builder.blocking_pick_folder() {
            Some(file_path) => file_path
                .into_path()
                .map(|path| Some(path.to_string_lossy().into_owned()))
                .map_err(|err| format!("Failed to resolve selected directory: {err}")),
            None => Ok(None),
        }
    })
    .await
    .map_err(|err| format!("Folder picker task failed: {err}"))?
}

#[tauri::command]
fn open_export_folder(path: String) -> Result<(), String> {
    let trimmed = path.trim();
    if trimmed.is_empty() || trimmed.contains('\0') {
        return Err("Export folder path is invalid.".to_string());
    }

    let candidate = PathBuf::from(trimmed);
    let resolved = candidate
        .canonicalize()
        .map_err(|err| format!("Export folder does not exist or is inaccessible: {err}"))?;

    if !resolved.is_dir() {
        return Err("Target path is not a directory.".to_string());
    }

    #[cfg(target_os = "windows")]
    {
        // Strip Windows UNC extended prefix (\\?\) before passing to explorer.exe so it opens cleanly.
        let raw = resolved.to_string_lossy();
        let clean = raw.strip_prefix(r"\\?\").unwrap_or(&raw).to_string();
        Command::new("explorer")
            .arg(clean)
            .spawn()
            .map_err(|err| format!("Failed to open export folder: {err}"))?;
    }

    #[cfg(target_os = "macos")]
    {
        Command::new("open")
            .arg(&resolved)
            .spawn()
            .map_err(|err| format!("Failed to open export folder: {err}"))?;
    }

    #[cfg(all(unix, not(target_os = "macos")))]
    {
        Command::new("xdg-open")
            .arg(&resolved)
            .spawn()
            .map_err(|err| format!("Failed to open export folder: {err}"))?;
    }

    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let dev_external = cfg!(debug_assertions) && check_http_health(8000);
    let initial_port = if dev_external {
        8000
    } else {
        pick_available_port(8000)
    };
    let manager = BackendManager::new(initial_port, dev_external);
    let manager_for_setup = Arc::clone(&manager);

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(Arc::clone(&manager))
        .setup(move |app| {
            let resolved_data_dir = app.path().app_data_dir().ok();
            if let Some(ref dir) = resolved_data_dir {
                let _ = std::fs::create_dir_all(dir);
            }
            {
                let mut dir_guard = manager_for_setup
                    .app_data_dir
                    .lock()
                    .expect("app_data_dir mutex poisoned");
                *dir_guard = resolved_data_dir.clone();
            }

            if !dev_external {
                let startup_token = {
                    let guard = manager_for_setup
                        .inner
                        .lock()
                        .expect("backend mutex poisoned");
                    guard.ipc_token.clone()
                };
                match spawn_backend_process(
                    initial_port,
                    resolved_data_dir.as_ref(),
                    &startup_token,
                ) {
                    Ok(child) => {
                        let mut guard = manager_for_setup
                            .inner
                            .lock()
                            .expect("backend mutex poisoned");
                        guard.child = Some(child);
                        guard.started_at = Instant::now();
                    }
                    Err(err) => {
                        let mut guard = manager_for_setup
                            .inner
                            .lock()
                            .expect("backend mutex poisoned");
                        guard.status = "degraded".to_string();
                        guard.last_error = Some(err);
                    }
                }
            }

            // Wait briefly for initial readiness so UI gets healthy state quickly
            let mgr_bg = Arc::clone(&manager_for_setup);
            std::thread::spawn(move || {
                if !dev_external && wait_until_healthy(initial_port, Duration::from_secs(15)) {
                    let mut guard = mgr_bg.inner.lock().expect("backend mutex poisoned");
                    guard.ever_healthy = true;
                    if guard.status == "starting" {
                        guard.status = "healthy".to_string();
                    }
                }
                start_supervisor_thread(mgr_bg);
            });

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_runtime_info,
            restart_backend,
            pick_export_directory,
            open_export_folder
        ])
        .build(tauri::generate_context!())
        .expect("error while building TailorCV desktop application");

    let manager_for_exit = Arc::clone(&manager);
    app.run(move |_app_handle, event| {
        match event {
            tauri::RunEvent::ExitRequested { .. } | tauri::RunEvent::Exit => {
                manager_for_exit.shutting_down.store(true, Ordering::SeqCst);
                let data_dir = manager_for_exit
                    .app_data_dir
                    .lock()
                    .expect("app_data_dir mutex poisoned")
                    .clone();
                let mut guard = manager_for_exit
                    .inner
                    .lock()
                    .expect("backend mutex poisoned");
                let dying_token = guard.ipc_token.clone();
                if let Some(child) = guard.child.take() {
                    kill_child_process(child);
                    cleanup_stale_runtime_file(data_dir.as_ref(), Some(&dying_token));
                } else {
                    cleanup_stale_runtime_file(data_dir.as_ref(), Some(&dying_token));
                }
                guard.status = "stopped".to_string();
            }
            _ => {}
        }
    });
}
