use serde::Serialize;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Condvar, Mutex};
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
    restarting: bool,
    pending_spawns: u32,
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
    shutdown_cv: Condvar,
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
                restarting: false,
                pending_spawns: 0,
            }),
            shutting_down: AtomicBool::new(false),
            shutdown_cv: Condvar::new(),
            app_data_dir: Mutex::new(None),
        })
    }

    fn current_data_dir(&self) -> Option<PathBuf> {
        self.app_data_dir
            .lock()
            .expect("app_data_dir mutex poisoned")
            .clone()
    }

    fn finish_pending_spawn(&self, mark_stopped: bool) {
        let mut guard = self.inner.lock().expect("backend mutex poisoned");
        guard.pending_spawns = guard.pending_spawns.saturating_sub(1);
        guard.restarting = false;
        if mark_stopped {
            guard.status = "stopped".to_string();
        }
        self.shutdown_cv.notify_all();
    }

    /// Re-checks `shutting_down` while holding `self.inner` immediately before spawning,
    /// then invokes `spawner` outside the mutex, and ensures any child spawned concurrently
    /// with shutdown is terminated and waited on instead of being assigned to `guard.child`.
    fn spawn_and_install_child<F>(
        &self,
        next_port: u16,
        data_dir: Option<&PathBuf>,
        token: &str,
        status_after_spawn: &str,
        spawner: F,
    ) -> Result<bool, String>
    where
        F: FnOnce(u16, Option<&PathBuf>, &str) -> Result<Child, String>,
    {
        {
            let guard = self.inner.lock().expect("backend mutex poisoned");
            if self.shutting_down.load(Ordering::SeqCst) {
                drop(guard);
                self.finish_pending_spawn(true);
                return Ok(false);
            }
        }

        let spawn_result = spawner(next_port, data_dir, token);
        match spawn_result {
            Ok(new_child) => {
                let stale_to_kill = {
                    let mut guard = self.inner.lock().expect("backend mutex poisoned");
                    if self.shutting_down.load(Ordering::SeqCst) {
                        drop(guard);
                        kill_child_process(new_child);
                        cleanup_stale_runtime_file(data_dir, Some(token));
                        self.finish_pending_spawn(true);
                        return Ok(false);
                    }
                    let displaced = guard.child.take();
                    guard.port = next_port;
                    guard.child = Some(new_child);
                    guard.started_at = Instant::now();
                    guard.status = status_after_spawn.to_string();
                    guard.pending_spawns = guard.pending_spawns.saturating_sub(1);
                    guard.restarting = false;
                    self.shutdown_cv.notify_all();
                    displaced
                };
                if let Some(old) = stale_to_kill {
                    kill_child_process(old);
                }
                Ok(true)
            }
            Err(err) => {
                {
                    let mut guard = self.inner.lock().expect("backend mutex poisoned");
                    guard.pending_spawns = guard.pending_spawns.saturating_sub(1);
                    guard.restarting = false;
                    if self.shutting_down.load(Ordering::SeqCst) {
                        guard.status = "stopped".to_string();
                    } else {
                        guard.status = "degraded".to_string();
                        guard.last_error = Some(err.clone());
                    }
                    self.shutdown_cv.notify_all();
                }
                Err(err)
            }
        }
    }

    /// Gracefully and idempotently shut down all managed backend processes and wait for
    /// any in-flight backend spawns to settle before returning.
    fn shutdown_backend(&self) {
        self.shutting_down.store(true, Ordering::SeqCst);
        let data_dir = self.current_data_dir();

        // Wake any sleeping supervisor or backoff wait and take any existing child.
        let (initial_child, initial_token) = {
            let mut guard = self.inner.lock().expect("backend mutex poisoned");
            self.shutdown_cv.notify_all();
            guard.status = "stopped".to_string();
            (guard.child.take(), guard.ipc_token.clone())
        };

        if let Some(child) = initial_child {
            kill_child_process(child);
        }
        cleanup_stale_runtime_file(data_dir.as_ref(), Some(&initial_token));

        // Wait boundedly without holding lock during child termination for any in-flight spawn.
        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            let (remaining_spawns, extra_child, extra_token) = {
                let mut guard = self.inner.lock().expect("backend mutex poisoned");
                let taken = guard.child.take();
                let tok = guard.ipc_token.clone();
                if taken.is_some() || guard.pending_spawns == 0 {
                    (guard.pending_spawns, taken, tok)
                } else {
                    let now = Instant::now();
                    if now >= deadline {
                        (guard.pending_spawns, None, tok)
                    } else {
                        let (g, _) = self
                            .shutdown_cv
                            .wait_timeout(guard, deadline - now)
                            .expect("backend mutex poisoned");
                        guard = g;
                        let taken_after = guard.child.take();
                        (guard.pending_spawns, taken_after, guard.ipc_token.clone())
                    }
                }
            };

            if let Some(child) = extra_child {
                kill_child_process(child);
                cleanup_stale_runtime_file(data_dir.as_ref(), Some(&extra_token));
                continue;
            }
            if remaining_spawns == 0 || Instant::now() >= deadline {
                break;
            }
        }

        cleanup_stale_runtime_file(data_dir.as_ref(), Some(&initial_token));
    }

    fn restart_with_spawner<F>(
        &self,
        spawner: F,
        health_wait: Duration,
    ) -> Result<RuntimeInfo, String>
    where
        F: FnOnce(u16, Option<&PathBuf>, &str) -> Result<Child, String>,
    {
        if self.shutting_down.load(Ordering::SeqCst) {
            return Ok(self.runtime_info());
        }

        let data_dir = self.current_data_dir();
        let fresh_token = generate_ipc_token();
        let (old_child, dying_token, target_port, is_external) = {
            let mut guard = self.inner.lock().expect("backend mutex poisoned");
            if self.shutting_down.load(Ordering::SeqCst) {
                guard.status = "stopped".to_string();
                return Ok(self.runtime_info());
            }
            if guard.external_dev_server {
                return Ok(self.runtime_info());
            }
            let old = guard.child.take();
            let old_tok = guard.ipc_token.clone();
            guard.restarting = true;
            guard.pending_spawns += 1;
            guard.status = "restarting".to_string();
            guard.restart_count += 1;
            guard.consecutive_health_failures = 0;
            guard.ever_healthy = false;
            guard.last_error = None;
            guard.ipc_token = fresh_token.clone();
            let next_port = pick_available_port(guard.port);
            (old, old_tok, next_port, false)
        };

        if is_external {
            return Ok(self.runtime_info());
        }

        if let Some(old) = old_child {
            kill_child_process(old);
            cleanup_stale_runtime_file(data_dir.as_ref(), Some(&dying_token));
        }

        let spawned = self.spawn_and_install_child(
            target_port,
            data_dir.as_ref(),
            &fresh_token,
            "starting",
            spawner,
        )?;
        if !spawned || self.shutting_down.load(Ordering::SeqCst) {
            return Ok(self.runtime_info());
        }

        if !health_wait.is_zero()
            && wait_until_healthy_or_shutdown(target_port, health_wait, &self.shutting_down)
        {
            let mut guard = self.inner.lock().expect("backend mutex poisoned");
            if !self.shutting_down.load(Ordering::SeqCst) {
                guard.status = "healthy".to_string();
                guard.ever_healthy = true;
            }
        }
        Ok(self.runtime_info())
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

fn wait_until_healthy_or_shutdown(
    port: u16,
    timeout: Duration,
    shutting_down: &AtomicBool,
) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if shutting_down.load(Ordering::SeqCst) {
            return false;
        }
        if check_http_health(port) {
            return true;
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    false
}

impl BackendManager {
    /// Sleep up to `duration` cleanly, waking immediately if `shutting_down` becomes true.
    /// Returns `true` if shutdown was signaled.
    fn sleep_or_shutdown(&self, duration: Duration) -> bool {
        let deadline = Instant::now() + duration;
        let mut guard = self.inner.lock().expect("backend mutex poisoned");
        loop {
            if self.shutting_down.load(Ordering::SeqCst) {
                return true;
            }
            let now = Instant::now();
            if now >= deadline {
                return false;
            }
            let (next_guard, _) = self
                .shutdown_cv
                .wait_timeout(guard, deadline - now)
                .expect("backend mutex poisoned");
            guard = next_guard;
        }
    }

    fn supervisor_tick_with_spawner<F, H>(
        &self,
        restart_attempts_window: &mut u32,
        backoff: Duration,
        health_probe: H,
        spawner: F,
    ) -> bool
    where
        H: Fn(u16) -> bool,
        F: FnOnce(u16, Option<&PathBuf>, &str) -> Result<Child, String>,
    {
        if self.shutting_down.load(Ordering::SeqCst) {
            return false;
        }

        let data_dir = self.current_data_dir();
        let (skip, external, port, exited_msg) = {
            let mut guard = self.inner.lock().expect("backend mutex poisoned");
            if self.shutting_down.load(Ordering::SeqCst) {
                guard.status = "stopped".to_string();
                return false;
            }
            if guard.restarting || guard.pending_spawns > 0 {
                (true, guard.external_dev_server, guard.port, None)
            } else if guard.external_dev_server {
                (false, true, guard.port, None)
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
                (false, false, guard.port, exited)
            }
        };

        if skip {
            return !self.shutting_down.load(Ordering::SeqCst);
        }

        if external {
            let healthy = health_probe(port);
            let mut guard = self.inner.lock().expect("backend mutex poisoned");
            if !self.shutting_down.load(Ordering::SeqCst) {
                guard.status = if healthy {
                    "healthy".to_string()
                } else {
                    "degraded".to_string()
                };
            }
            return !self.shutting_down.load(Ordering::SeqCst);
        }

        let needs_health_restart = if exited_msg.is_some() {
            false
        } else {
            let healthy = health_probe(port);
            let mut guard = self.inner.lock().expect("backend mutex poisoned");
            if self.shutting_down.load(Ordering::SeqCst) {
                guard.status = "stopped".to_string();
                return false;
            }
            if healthy {
                guard.status = "healthy".to_string();
                guard.consecutive_health_failures = 0;
                guard.ever_healthy = true;
                guard.last_error = None;
                *restart_attempts_window = 0;
                false
            } else {
                let past_warmup =
                    guard.ever_healthy || guard.started_at.elapsed() > Duration::from_secs(18);
                let failure_limit = if guard.ever_healthy { 2 } else { 5 };
                if past_warmup {
                    guard.consecutive_health_failures += 1;
                    if guard.consecutive_health_failures >= failure_limit {
                        guard.status = "degraded".to_string();
                        true
                    } else {
                        false
                    }
                } else {
                    guard.status = "starting".to_string();
                    false
                }
            }
        };

        if self.shutting_down.load(Ordering::SeqCst) {
            return false;
        }

        if exited_msg.is_some() || needs_health_restart {
            let fresh_token = generate_ipc_token();
            let (old_child, dying_token, over_limit) = {
                let mut guard = self.inner.lock().expect("backend mutex poisoned");
                if self.shutting_down.load(Ordering::SeqCst) {
                    guard.status = "stopped".to_string();
                    return false;
                }
                if guard.restarting || guard.pending_spawns > 0 {
                    return true;
                }
                if *restart_attempts_window >= 6 {
                    guard.status = "degraded".to_string();
                    guard.last_error = exited_msg.or_else(|| {
                        Some("Backend stopped responding after multiple automatic restarts.".to_string())
                    });
                    (None, String::new(), true)
                } else {
                    *restart_attempts_window += 1;
                    let old = guard.child.take();
                    let old_tok = guard.ipc_token.clone();
                    guard.restarting = true;
                    guard.pending_spawns += 1;
                    guard.status = "restarting".to_string();
                    guard.restart_count += 1;
                    guard.last_error = exited_msg
                        .or_else(|| Some("Unresponsive backend restarted automatically".to_string()));
                    guard.consecutive_health_failures = 0;
                    guard.ever_healthy = false;
                    guard.ipc_token = fresh_token.clone();
                    (old, old_tok, false)
                }
            };

            if over_limit {
                return true;
            }

            if let Some(old) = old_child {
                kill_child_process(old);
                cleanup_stale_runtime_file(data_dir.as_ref(), Some(&dying_token));
            }

            if !backoff.is_zero() && self.sleep_or_shutdown(backoff) {
                self.finish_pending_spawn(true);
                return false;
            }

            if self.shutting_down.load(Ordering::SeqCst) {
                self.finish_pending_spawn(true);
                return false;
            }

            let next_port = if health_probe(port) {
                port
            } else {
                pick_available_port(port)
            };

            let _ = self.spawn_and_install_child(
                next_port,
                data_dir.as_ref(),
                &fresh_token,
                "starting",
                spawner,
            );
        }

        !self.shutting_down.load(Ordering::SeqCst)
    }
}

fn start_supervisor_thread(manager: Arc<BackendManager>) {
    std::thread::spawn(move || {
        let mut restart_attempts_window: u32 = 0;

        while !manager.sleep_or_shutdown(Duration::from_secs(2)) {
            if !manager.supervisor_tick_with_spawner(
                &mut restart_attempts_window,
                Duration::from_millis(600),
                check_http_health,
                spawn_backend_process,
            ) {
                break;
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
    manager.restart_with_spawner(spawn_backend_process, Duration::from_secs(12))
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
                    let mut guard = manager_for_setup
                        .inner
                        .lock()
                        .expect("backend mutex poisoned");
                    guard.pending_spawns += 1;
                    guard.ipc_token.clone()
                };
                let _ = manager_for_setup.spawn_and_install_child(
                    initial_port,
                    resolved_data_dir.as_ref(),
                    &startup_token,
                    "starting",
                    spawn_backend_process,
                );
            }

            // Wait briefly for initial readiness so UI gets healthy state quickly
            let mgr_bg = Arc::clone(&manager_for_setup);
            std::thread::spawn(move || {
                if !dev_external
                    && wait_until_healthy_or_shutdown(
                        initial_port,
                        Duration::from_secs(15),
                        &mgr_bg.shutting_down,
                    )
                {
                    let mut guard = mgr_bg.inner.lock().expect("backend mutex poisoned");
                    if !mgr_bg.shutting_down.load(Ordering::SeqCst) {
                        guard.ever_healthy = true;
                        if guard.status == "starting" {
                            guard.status = "healthy".to_string();
                        }
                    }
                }
                if !mgr_bg.shutting_down.load(Ordering::SeqCst) {
                    start_supervisor_thread(mgr_bg);
                }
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
        if matches!(
            event,
            tauri::RunEvent::ExitRequested { .. } | tauri::RunEvent::Exit
        ) {
            manager_for_exit.shutdown_backend();
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::AtomicUsize;

    fn spawn_dummy_child() -> Child {
        #[cfg(target_os = "windows")]
        {
            let mut cmd = Command::new("ping");
            cmd.args(["-n", "30", "127.0.0.1"])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .creation_flags(CREATE_NO_WINDOW);
            cmd.spawn().expect("spawn dummy ping child")
        }
        #[cfg(not(target_os = "windows"))]
        {
            Command::new("sleep")
                .arg("30")
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .expect("spawn dummy sleep child")
        }
    }

    fn is_pid_alive(pid: u32) -> bool {
        #[cfg(target_os = "windows")]
        {
            let mut cmd = Command::new("tasklist");
            cmd.args(["/FI", &format!("PID eq {pid}"), "/FO", "CSV", "/NH"])
                .creation_flags(CREATE_NO_WINDOW);
            let out = cmd.output().expect("tasklist check");
            let text = String::from_utf8_lossy(&out.stdout);
            text.contains(&format!("\"{pid}\""))
        }
        #[cfg(not(target_os = "windows"))]
        {
            Command::new("kill")
                .args(["-0", &pid.to_string()])
                .status()
                .map(|s| s.success())
                .unwrap_or(false)
        }
    }

    #[test]
    fn restart_followed_immediately_by_shutdown_cleans_all_children_and_runtime_file() {
        let temp_dir = std::env::temp_dir().join(format!("tcv_rs_test1_{}", generate_ipc_token()));
        std::fs::create_dir_all(&temp_dir).unwrap();

        let mgr = BackendManager::new(18101, false);
        *mgr.app_data_dir.lock().unwrap() = Some(temp_dir.clone());

        let child1 = spawn_dummy_child();
        let pid1 = child1.id();
        mgr.inner.lock().unwrap().child = Some(child1);

        let spawned_pids = Arc::new(Mutex::new(Vec::new()));
        let spawned_pids_ref = Arc::clone(&spawned_pids);
        mgr.restart_with_spawner(
            move |_port, dir, tok| {
                let c = spawn_dummy_child();
                spawned_pids_ref.lock().unwrap().push(c.id());
                if let Some(d) = dir {
                    std::fs::write(
                        d.join("runtime.json"),
                        format!("{{\"token\":\"{tok}\"}}"),
                    )
                    .unwrap();
                }
                Ok(c)
            },
            Duration::ZERO,
        )
        .unwrap();

        let pid2 = spawned_pids.lock().unwrap()[0];
        assert!(temp_dir.join("runtime.json").is_file());

        mgr.shutdown_backend();

        assert!(!is_pid_alive(pid1), "initial child pid1 still alive");
        assert!(!is_pid_alive(pid2), "restarted child pid2 still alive");
        assert!(mgr.inner.lock().unwrap().child.is_none());
        assert!(!temp_dir.join("runtime.json").exists());
        let _ = std::fs::remove_dir_all(&temp_dir);
    }

    #[test]
    fn shutdown_while_supervisor_is_sleeping_wakes_immediately_and_never_spawns() {
        let mgr = BackendManager::new(18102, false);
        let spawn_calls = Arc::new(AtomicUsize::new(0));
        let entered_sleep = Arc::new(AtomicBool::new(false));

        let mgr_t = Arc::clone(&mgr);
        let spawn_calls_t = Arc::clone(&spawn_calls);
        let entered_t = Arc::clone(&entered_sleep);

        let handle = std::thread::spawn(move || {
            let mut attempts = 0;
            entered_t.store(true, Ordering::SeqCst);
            // Supervisor enters long 10s backoff sleep on missing child; shutdown must wake it cleanly.
            let keep_going = mgr_t.supervisor_tick_with_spawner(
                &mut attempts,
                Duration::from_secs(10),
                |_| false,
                move |_, _, _| {
                    spawn_calls_t.fetch_add(1, Ordering::SeqCst);
                    Ok(spawn_dummy_child())
                },
            );
            keep_going
        });

        while !entered_sleep.load(Ordering::SeqCst) {
            std::thread::yield_now();
        }
        std::thread::sleep(Duration::from_millis(80));
        let t0 = Instant::now();
        mgr.shutdown_backend();
        let keep_going = handle.join().unwrap();

        assert!(!keep_going);
        assert!(
            t0.elapsed() < Duration::from_secs(2),
            "supervisor sleep did not wake promptly on shutdown"
        );
        assert_eq!(spawn_calls.load(Ordering::SeqCst), 0);
        assert!(mgr.inner.lock().unwrap().child.is_none());
    }

    #[test]
    fn shutdown_during_backend_spawning_terminates_spawned_child_without_assigning() {
        let temp_dir = std::env::temp_dir().join(format!("tcv_rs_test3_{}", generate_ipc_token()));
        std::fs::create_dir_all(&temp_dir).unwrap();

        let mgr = BackendManager::new(18103, false);
        *mgr.app_data_dir.lock().unwrap() = Some(temp_dir.clone());

        let (entered_tx, entered_rx) = std::sync::mpsc::channel::<()>();
        let (release_tx, release_rx) = std::sync::mpsc::channel::<()>();
        let spawned_pid = Arc::new(Mutex::new(None::<u32>));

        let mgr_t = Arc::clone(&mgr);
        let spawned_pid_t = Arc::clone(&spawned_pid);

        let worker = std::thread::spawn(move || {
            let mut attempts = 0;
            mgr_t.supervisor_tick_with_spawner(
                &mut attempts,
                Duration::ZERO,
                |_| false,
                move |_port, _dir, _tok| {
                    let _ = entered_tx.send(());
                    let _ = release_rx.recv();
                    let child = spawn_dummy_child();
                    *spawned_pid_t.lock().unwrap() = Some(child.id());
                    Ok(child)
                },
            )
        });

        entered_rx.recv().unwrap();

        // Trigger shutdown concurrently while spawner is mid-flight, then allow spawner to return.
        let mgr_s = Arc::clone(&mgr);
        let shutdown_thread = std::thread::spawn(move || {
            mgr_s.shutdown_backend();
        });
        std::thread::sleep(Duration::from_millis(120));
        release_tx.send(()).unwrap();

        let keep_going = worker.join().unwrap();
        shutdown_thread.join().unwrap();

        let pid = spawned_pid.lock().unwrap().expect("spawner produced child");
        assert!(!keep_going);
        assert!(mgr.inner.lock().unwrap().child.is_none());
        assert_eq!(mgr.inner.lock().unwrap().pending_spawns, 0);
        assert!(!is_pid_alive(pid), "spawned child during shutdown was not killed");
        let _ = std::fs::remove_dir_all(&temp_dir);
    }

    #[test]
    fn repeated_shutdown_requests_are_idempotent() {
        let temp_dir = std::env::temp_dir().join(format!("tcv_rs_test4_{}", generate_ipc_token()));
        std::fs::create_dir_all(&temp_dir).unwrap();

        let mgr = BackendManager::new(18104, false);
        *mgr.app_data_dir.lock().unwrap() = Some(temp_dir.clone());
        let tok = mgr.inner.lock().unwrap().ipc_token.clone();
        std::fs::write(temp_dir.join("runtime.json"), format!("{{\"token\":\"{tok}\"}}")).unwrap();

        let child = spawn_dummy_child();
        let pid = child.id();
        mgr.inner.lock().unwrap().child = Some(child);

        // Simulate ExitRequested + Exit + concurrent redundant call
        let m1 = Arc::clone(&mgr);
        let m2 = Arc::clone(&mgr);
        let t1 = std::thread::spawn(move || m1.shutdown_backend());
        let t2 = std::thread::spawn(move || m2.shutdown_backend());
        t1.join().unwrap();
        t2.join().unwrap();
        mgr.shutdown_backend();

        assert!(!is_pid_alive(pid));
        assert!(!temp_dir.join("runtime.json").exists());
        assert_eq!(mgr.inner.lock().unwrap().status, "stopped");
        let _ = std::fs::remove_dir_all(&temp_dir);
    }

    #[test]
    fn normal_crash_recovery_replaces_dead_child_and_rotates_token() {
        let mgr = BackendManager::new(18105, false);
        let initial_token = mgr.inner.lock().unwrap().ipc_token.clone();
        let old_child = spawn_dummy_child();
        let old_pid = old_child.id();
        mgr.inner.lock().unwrap().child = Some(old_child);

        let mut attempts = 0;
        let keep_going = mgr.supervisor_tick_with_spawner(
            &mut attempts,
            Duration::from_millis(10),
            |_| false, // health probe unhealthy
            |_, _, _| Ok(spawn_dummy_child()),
        );
        assert!(keep_going);
        assert_eq!(attempts, 0); // first health failure under warmup doesn't restart yet

        // Force dead/missing child crash recovery
        {
            let mut guard = mgr.inner.lock().unwrap();
            let c = guard.child.take().unwrap();
            kill_child_process(c);
        }
        assert!(!is_pid_alive(old_pid));

        let keep_going2 = mgr.supervisor_tick_with_spawner(
            &mut attempts,
            Duration::from_millis(10),
            |_| false,
            |_, _, _| Ok(spawn_dummy_child()),
        );
        assert!(keep_going2);
        assert_eq!(attempts, 1);

        let new_info = mgr.runtime_info();
        assert_ne!(new_info.ipc_token.as_deref(), Some(initial_token.as_str()));
        assert!(new_info.backend_pid.is_some());
        assert_eq!(new_info.restart_count, 1);

        mgr.shutdown_backend();
        assert!(!is_pid_alive(new_info.backend_pid.unwrap()));
    }
}
