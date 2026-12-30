use std::fmt;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::menu::{
    CheckMenuItem, CheckMenuItemBuilder, MenuBuilder, MenuItem, MenuItemBuilder, PredefinedMenuItem,
};
use tauri::tray::TrayIconBuilder;
use tauri::{
    AppHandle, Emitter, LogicalSize, Manager, PhysicalPosition, PhysicalSize, Position, Size,
    State, WebviewWindow,
};

const DEFAULT_API_URL: &str = "http://localhost:8000";
const DEFAULT_DASHBOARD_URL: &str = "http://localhost:3000";
const VALID_CHARACTERS: &[&str] = &["sentinel", "nova", "pixel", "luna", "byte"];
#[cfg(any(target_os = "linux", target_os = "macos"))]
const CREDENTIAL_SERVICE: &str = "ai.sentinel.companion";
#[cfg(any(target_os = "linux", target_os = "macos"))]
const CREDENTIAL_ACCOUNT: &str = "device_token";
const PROGRAMMATIC_MOVE_GUARD_MS: u64 = 600;

fn default_event_filters() -> Vec<String> {
    vec![
        "approval".into(),
        "cost".into(),
        "incident".into(),
        "verification".into(),
    ]
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub struct CompanionSettings {
    #[serde(default)]
    pub pos_x: Option<i32>,
    #[serde(default)]
    pub pos_y: Option<i32>,
    #[serde(default = "default_true")]
    pub always_on_top: bool,
    #[serde(default)]
    pub quiet_mode: bool,
    #[serde(default = "default_true")]
    pub allow_critical_in_quiet: bool,
    #[serde(default)]
    pub reduced_motion: bool,
    #[serde(default = "default_character")]
    pub active_character: String,
    #[serde(default = "default_event_filters")]
    pub event_filters: Vec<String>,
    #[serde(default = "default_bubble_ms")]
    pub bubble_duration_ms: u32,
    #[serde(default = "default_warning_ms")]
    pub warning_duration_ms: u32,
    #[serde(default = "default_scale")]
    pub sprite_scale: u8,
}

fn default_true() -> bool {
    true
}
fn default_character() -> String {
    "sentinel".into()
}
fn default_bubble_ms() -> u32 {
    6000
}
fn default_warning_ms() -> u32 {
    9000
}
fn default_scale() -> u8 {
    4
}

impl Default for CompanionSettings {
    fn default() -> Self {
        Self {
            pos_x: None,
            pos_y: None,
            always_on_top: true,
            quiet_mode: false,
            allow_critical_in_quiet: true,
            reduced_motion: false,
            active_character: default_character(),
            event_filters: default_event_filters(),
            bubble_duration_ms: default_bubble_ms(),
            warning_duration_ms: default_warning_ms(),
            sprite_scale: default_scale(),
        }
    }
}

impl CompanionSettings {
    fn sanitize(mut self) -> Self {
        let candidate = self.active_character.trim().to_lowercase();
        self.active_character = if VALID_CHARACTERS.contains(&candidate.as_str()) {
            candidate
        } else {
            "sentinel".into()
        };
        self.sprite_scale = self.sprite_scale.clamp(2, 6);
        self.bubble_duration_ms = self.bubble_duration_ms.clamp(2000, 30000);
        self.warning_duration_ms = self.warning_duration_ms.clamp(3000, 60000);
        let mut filters: Vec<String> = self
            .event_filters
            .into_iter()
            .map(|f| f.trim().to_lowercase())
            .filter(|f| !f.is_empty())
            .collect();
        filters.sort();
        filters.dedup();
        self.event_filters = filters;
        self
    }
}

#[derive(Clone, Serialize)]
pub struct RuntimeConfig {
    pub api_url: String,
    pub dashboard_url: String,
    pub device_token: String,
    pub session_type: String,
    pub is_wayland: bool,
    pub platform: String,
}

impl fmt::Debug for RuntimeConfig {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("RuntimeConfig")
            .field("api_url", &self.api_url)
            .field("dashboard_url", &self.dashboard_url)
            .field(
                "device_token",
                &if self.device_token.is_empty() {
                    ""
                } else {
                    "[REDACTED]"
                },
            )
            .field("session_type", &self.session_type)
            .field("is_wayland", &self.is_wayland)
            .field("platform", &self.platform)
            .finish()
    }
}

struct RedactedToken(String);

impl fmt::Debug for RedactedToken {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.0.is_empty() {
            f.write_str("RedactedToken(<empty>)")
        } else {
            f.write_str("RedactedToken([REDACTED])")
        }
    }
}

struct TrayHandles {
    status_item: Mutex<Option<MenuItem<tauri::Wry>>>,
    quiet_item: Mutex<Option<CheckMenuItem<tauri::Wry>>>,
    top_item: Mutex<Option<CheckMenuItem<tauri::Wry>>>,
    dashboard_url: Mutex<String>,
}

impl Default for TrayHandles {
    fn default() -> Self {
        let initial_url = std::env::var("SENTINEL_PUBLIC_WEB_URL")
            .ok()
            .filter(|s| validate_http_url(s).is_ok())
            .map(|s| s.trim().to_string())
            .unwrap_or_else(|| DEFAULT_DASHBOARD_URL.into());
        Self {
            status_item: Mutex::new(None),
            quiet_item: Mutex::new(None),
            top_item: Mutex::new(None),
            dashboard_url: Mutex::new(initial_url),
        }
    }
}

#[derive(Default)]
struct WindowMoveGuard {
    programmatic_until: Mutex<Option<Instant>>,
    anchor_bottom_right: Mutex<Option<(i32, i32)>>,
}

impl WindowMoveGuard {
    fn mark_programmatic(&self, duration_ms: u64) {
        if let Ok(mut guard) = self.programmatic_until.lock() {
            *guard = Some(Instant::now() + Duration::from_millis(duration_ms));
        }
    }

    fn is_programmatic(&self) -> bool {
        if let Ok(guard) = self.programmatic_until.lock() {
            return guard.is_some_and(|until| Instant::now() < until);
        }
        false
    }

    fn set_anchor(&self, right: i32, bottom: i32) {
        if let Ok(mut guard) = self.anchor_bottom_right.lock() {
            *guard = Some((right, bottom));
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
struct MonitorRect {
    x: i32,
    y: i32,
    width: u32,
    height: u32,
    scale_factor: f64,
}

fn config_dir() -> PathBuf {
    #[cfg(target_os = "windows")]
    let base = std::env::var("APPDATA")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(PathBuf::from)
        .or_else(|| {
            std::env::var("USERPROFILE")
                .ok()
                .map(|h| PathBuf::from(h).join("AppData").join("Roaming"))
        })
        .unwrap_or_else(|| PathBuf::from("."));

    #[cfg(not(target_os = "windows"))]
    let base = std::env::var("XDG_CONFIG_HOME")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(PathBuf::from)
        .or_else(|| {
            std::env::var("HOME")
                .ok()
                .map(|h| PathBuf::from(h).join(".config"))
        })
        .unwrap_or_else(|| PathBuf::from("."));

    base.join("sentinel")
}

fn settings_path() -> PathBuf {
    config_dir().join("companion.json")
}

#[cfg(not(target_os = "macos"))]
fn credential_file_path() -> PathBuf {
    #[cfg(target_os = "windows")]
    {
        config_dir().join(".device_credential.dpapi")
    }
    #[cfg(not(target_os = "windows"))]
    {
        config_dir().join(".device_credential")
    }
}

fn validate_http_url(url: &str) -> Result<String, String> {
    let trimmed = url.trim();
    let rest = if let Some(r) = trimmed.strip_prefix("http://") {
        r
    } else if let Some(r) = trimmed.strip_prefix("https://") {
        r
    } else {
        return Err("Only http:// and https:// URLs are permitted".into());
    };
    if rest.is_empty() || trimmed.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return Err("Invalid URL".into());
    }
    let host = rest.split(['/', '?', '#']).next().unwrap_or("");
    if host.is_empty() {
        return Err("URL host must not be empty".into());
    }
    Ok(trimmed.to_string())
}

fn validate_device_token(token: &str) -> Result<RedactedToken, String> {
    let trimmed = token.trim();
    if trimmed.is_empty() {
        return Err("Device token must not be empty".into());
    }
    if trimmed.chars().any(|c| c.is_control()) {
        return Err("Device token contains invalid control characters".into());
    }
    Ok(RedactedToken(trimmed.to_string()))
}

fn spawn_and_reap(mut cmd: Command) -> Result<(), String> {
    cmd.stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Failed spawning helper process: {e}"))?;
    std::thread::spawn(move || {
        let _ = child.wait();
    });
    Ok(())
}

#[cfg(any(target_os = "linux", test))]
fn write_credential_file(path: &Path, token: &str) -> Result<(), String> {
    let redacted = validate_device_token(token)?;
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("Failed creating credential dir: {e}"))?;
    }
    let tmp = path.with_extension("cred.tmp");
    let mut opts = OpenOptions::new();
    opts.write(true).create(true).truncate(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut file = opts
        .open(&tmp)
        .map_err(|e| format!("Failed opening temp credential file: {e}"))?;

    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = fs::set_permissions(&tmp, fs::Permissions::from_mode(0o600)) {
            let _ = fs::remove_file(&tmp);
            return Err(format!("Failed restricting temp credential permissions: {e}"));
        }
    }

    if let Err(e) = file
        .write_all(redacted.0.as_bytes())
        .and_then(|_| file.sync_all())
    {
        let _ = fs::remove_file(&tmp);
        return Err(format!("Failed writing credential file: {e}"));
    }
    drop(file);

    fs::rename(&tmp, path).map_err(|e| {
        let _ = fs::remove_file(&tmp);
        format!("Failed replacing credential file: {e}")
    })?;

    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(path, fs::Permissions::from_mode(0o600));
    }
    Ok(())
}

#[cfg(any(target_os = "linux", test))]
fn read_credential_file(path: &Path) -> Result<Option<String>, String> {
    if !path.exists() {
        return Ok(None);
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Ok(meta) = fs::metadata(path) {
            if meta.permissions().mode() & 0o077 != 0 {
                let _ = fs::set_permissions(path, fs::Permissions::from_mode(0o600));
            }
        }
    }
    let raw = fs::read_to_string(path).map_err(|e| format!("Failed reading credential file: {e}"))?;
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Ok(None);
    }
    Ok(Some(trimmed.to_string()))
}

#[cfg(not(target_os = "macos"))]
fn clear_credential_file(path: &Path) -> Result<(), String> {
    if path.exists() {
        fs::remove_file(path).map_err(|e| format!("Failed clearing credential file: {e}"))?;
    }
    Ok(())
}

#[cfg(target_os = "linux")]
fn store_credential_os(token: &RedactedToken) -> Result<(), String> {
    let mut stored_in_keyring = false;
    if let Ok(mut child) = Command::new("secret-tool")
        .args([
            "store",
            "--label=Sentinel Companion Device Token",
            "service",
            CREDENTIAL_SERVICE,
            "account",
            CREDENTIAL_ACCOUNT,
        ])
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
    {
        if let Some(mut stdin) = child.stdin.take() {
            let _ = stdin.write_all(token.0.as_bytes());
        }
        if let Ok(status) = child.wait() {
            stored_in_keyring = status.success();
        }
    }

    let fallback = credential_file_path();
    if stored_in_keyring {
        let _ = clear_credential_file(&fallback);
        return Ok(());
    }
    write_credential_file(&fallback, &token.0)
}

#[cfg(target_os = "linux")]
fn load_credential_os() -> Result<Option<String>, String> {
    if let Ok(output) = Command::new("secret-tool")
        .args([
            "lookup",
            "service",
            CREDENTIAL_SERVICE,
            "account",
            CREDENTIAL_ACCOUNT,
        ])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
    {
        if output.status.success() {
            if let Ok(val) = String::from_utf8(output.stdout) {
                let trimmed = val.trim();
                if !trimmed.is_empty() {
                    return Ok(Some(trimmed.to_string()));
                }
            }
        }
    }
    read_credential_file(&credential_file_path())
}

#[cfg(target_os = "linux")]
fn clear_credential_os() -> Result<(), String> {
    let _ = Command::new("secret-tool")
        .args([
            "clear",
            "service",
            CREDENTIAL_SERVICE,
            "account",
            CREDENTIAL_ACCOUNT,
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
    clear_credential_file(&credential_file_path())
}

#[cfg(target_os = "macos")]
fn store_credential_os(token: &RedactedToken) -> Result<(), String> {
    let escaped = token.0.replace('\\', "\\\\").replace('"', "\\\"");
    let script = format!(
        "add-generic-password -U -s {CREDENTIAL_SERVICE} -a {CREDENTIAL_ACCOUNT} -w \"{escaped}\"\n"
    );
    let mut child = Command::new("security")
        .arg("-i")
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("Failed launching macOS Keychain helper: {e}"))?;
    if let Some(mut stdin) = child.stdin.take() {
        stdin
            .write_all(script.as_bytes())
            .map_err(|_| "Failed writing credential to Keychain helper".to_string())?;
    }
    let status = child
        .wait()
        .map_err(|e| format!("Failed waiting for Keychain helper: {e}"))?;
    if !status.success() {
        return Err("macOS Keychain refused to store device credential".into());
    }
    Ok(())
}

#[cfg(target_os = "macos")]
fn load_credential_os() -> Result<Option<String>, String> {
    let output = Command::new("security")
        .args([
            "find-generic-password",
            "-s",
            CREDENTIAL_SERVICE,
            "-a",
            CREDENTIAL_ACCOUNT,
            "-w",
        ])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .map_err(|e| format!("Failed launching macOS Keychain helper: {e}"))?;
    if !output.status.success() {
        if output.status.code() == Some(44) {
            return Ok(None);
        }
        return Ok(None);
    }
    let val = String::from_utf8(output.stdout)
        .map_err(|_| "Stored Keychain credential is not valid UTF-8".to_string())?;
    let trimmed = val.trim();
    if trimmed.is_empty() {
        Ok(None)
    } else {
        Ok(Some(trimmed.to_string()))
    }
}

#[cfg(target_os = "macos")]
fn clear_credential_os() -> Result<(), String> {
    let _ = Command::new("security")
        .args([
            "delete-generic-password",
            "-s",
            CREDENTIAL_SERVICE,
            "-a",
            CREDENTIAL_ACCOUNT,
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
    Ok(())
}

#[cfg(target_os = "windows")]
fn store_credential_os(token: &RedactedToken) -> Result<(), String> {
    let path = credential_file_path();
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("Failed creating credential dir: {e}"))?;
    }
    let script = "$raw = [Console]::In.ReadToEnd().TrimEnd([char]13,[char]10); $sec = ConvertTo-SecureString -String $raw -AsPlainText -Force; $sec | ConvertFrom-SecureString | Set-Content -LiteralPath $env:SENTINEL_CRED_PATH -NoNewline";
    let mut child = Command::new("powershell")
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .env("SENTINEL_CRED_PATH", &path)
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("Failed launching DPAPI credential helper: {e}"))?;
    if let Some(mut stdin) = child.stdin.take() {
        stdin
            .write_all(token.0.as_bytes())
            .map_err(|_| "Failed writing credential to DPAPI helper".to_string())?;
    }
    let status = child
        .wait()
        .map_err(|e| format!("Failed waiting for DPAPI helper: {e}"))?;
    if !status.success() {
        return Err("Windows DPAPI failed to store device credential".into());
    }
    Ok(())
}

#[cfg(target_os = "windows")]
fn load_credential_os() -> Result<Option<String>, String> {
    let path = credential_file_path();
    if !path.exists() {
        return Ok(None);
    }
    let script = "$enc = Get-Content -LiteralPath $env:SENTINEL_CRED_PATH -Raw; if ([string]::IsNullOrWhiteSpace($enc)) { exit 0 }; $sec = ConvertTo-SecureString $enc.Trim(); $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec); try { [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }";
    let output = Command::new("powershell")
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .env("SENTINEL_CRED_PATH", &path)
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .map_err(|e| format!("Failed launching DPAPI credential helper: {e}"))?;
    if !output.status.success() {
        return Err("Windows DPAPI failed to decrypt stored device credential".into());
    }
    let val = String::from_utf8(output.stdout)
        .map_err(|_| "Stored DPAPI credential is not valid UTF-8".to_string())?;
    let trimmed = val.trim();
    if trimmed.is_empty() {
        Ok(None)
    } else {
        Ok(Some(trimmed.to_string()))
    }
}

#[cfg(target_os = "windows")]
fn clear_credential_os() -> Result<(), String> {
    clear_credential_file(&credential_file_path())
}

fn read_settings_file() -> CompanionSettings {
    let path = settings_path();
    let Ok(raw) = fs::read_to_string(&path) else {
        return CompanionSettings::default();
    };
    serde_json::from_str::<CompanionSettings>(&raw)
        .map(|s| s.sanitize())
        .unwrap_or_default()
}

fn write_settings_file(settings: &CompanionSettings) -> Result<(), String> {
    let path = settings_path();
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("Failed creating config dir: {e}"))?;
    }
    let tmp = path.with_extension("tmp");
    let json = serde_json::to_string_pretty(settings)
        .map_err(|e| format!("Failed serializing settings: {e}"))?;
    fs::write(&tmp, json).map_err(|e| format!("Failed writing temp settings: {e}"))?;
    fs::rename(&tmp, &path).map_err(|e| format!("Failed replacing settings file: {e}"))?;
    Ok(())
}

fn detect_session() -> (String, bool) {
    let wayland_display = std::env::var("WAYLAND_DISPLAY").unwrap_or_default();
    let xdg_type = std::env::var("XDG_SESSION_TYPE").unwrap_or_default();
    let session = if !xdg_type.trim().is_empty() {
        xdg_type.trim().to_lowercase()
    } else if !wayland_display.trim().is_empty() {
        "wayland".into()
    } else if std::env::var("DISPLAY").is_ok() {
        "x11".into()
    } else {
        "unknown".into()
    };
    let is_wayland = session == "wayland" || !wayland_display.trim().is_empty();
    (session, is_wayland)
}

fn clamp_rect_to_single_monitor(m: &MonitorRect, x: i32, y: i32, w: u32, h: u32) -> (i32, i32) {
    let margin: i64 = 8;
    let mx = m.x as i64;
    let my = m.y as i64;
    let mw = m.width as i64;
    let mh = m.height as i64;
    let ww = w as i64;
    let wh = h as i64;
    let min_x = mx + margin;
    let min_y = my + margin;
    let max_x = (mx + mw - ww - margin).max(min_x);
    let max_y = (my + mh - wh - margin).max(min_y);
    let cx = (x as i64).clamp(min_x, max_x) as i32;
    let cy = (y as i64).clamp(min_y, max_y) as i32;
    (cx, cy)
}

fn find_monitor_containing(monitors: &[MonitorRect], px: i64, py: i64) -> Option<&MonitorRect> {
    monitors.iter().find(|m| {
        let mx = m.x as i64;
        let my = m.y as i64;
        px >= mx && px < mx + m.width as i64 && py >= my && py < my + m.height as i64
    })
}

fn clamp_rect_to_monitors(
    monitors: &[MonitorRect],
    x: i32,
    y: i32,
    w: u32,
    h: u32,
) -> (i32, i32) {
    if monitors.is_empty() {
        return (x, y);
    }
    let cx = x as i64 + (w as i64) / 2;
    let cy = y as i64 + (h as i64) / 2;
    let chosen = find_monitor_containing(monitors, cx, cy)
        .or_else(|| find_monitor_containing(monitors, x as i64, y as i64))
        .unwrap_or(&monitors[0]);
    clamp_rect_to_single_monitor(chosen, x, y, w, h)
}

fn default_bottom_right_position(monitor: &MonitorRect, win_w: u32, win_h: u32) -> (i32, i32) {
    let scale = if monitor.scale_factor.is_finite() && monitor.scale_factor > 0.0 {
        monitor.scale_factor
    } else {
        1.0
    };
    let margin = (24.0 * scale).round() as i64;
    let raw_x = monitor.x as i64 + monitor.width as i64 - win_w as i64 - margin;
    let raw_y = monitor.y as i64 + monitor.height as i64 - win_h as i64 - margin;
    clamp_rect_to_single_monitor(
        monitor,
        raw_x.clamp(i32::MIN as i64, i32::MAX as i64) as i32,
        raw_y.clamp(i32::MIN as i64, i32::MAX as i64) as i32,
        win_w,
        win_h,
    )
}

fn window_monitors(window: &WebviewWindow) -> Vec<MonitorRect> {
    window
        .available_monitors()
        .unwrap_or_default()
        .into_iter()
        .map(|m| {
            let pos = m.position();
            let sz = m.size();
            MonitorRect {
                x: pos.x,
                y: pos.y,
                width: sz.width,
                height: sz.height,
                scale_factor: m.scale_factor(),
            }
        })
        .collect()
}

fn clamp_position_to_monitors(
    window: &WebviewWindow,
    x: i32,
    y: i32,
    w: u32,
    h: u32,
) -> (i32, i32) {
    let monitors = window_monitors(window);
    clamp_rect_to_monitors(&monitors, x, y, w, h)
}

#[tauri::command]
fn get_runtime_config() -> RuntimeConfig {
    let (session_type, is_wayland) = detect_session();
    RuntimeConfig {
        api_url: std::env::var("SENTINEL_API_URL")
            .ok()
            .filter(|s| !s.trim().is_empty())
            .unwrap_or_else(|| DEFAULT_API_URL.into()),
        dashboard_url: std::env::var("SENTINEL_PUBLIC_WEB_URL")
            .ok()
            .filter(|s| !s.trim().is_empty())
            .unwrap_or_else(|| DEFAULT_DASHBOARD_URL.into()),
        // Device token is read straight from environment and never persisted to companion.json.
        device_token: std::env::var("SENTINEL_DEVICE_TOKEN").unwrap_or_default(),
        session_type,
        is_wayland,
        platform: std::env::consts::OS.into(),
    }
}

#[tauri::command]
fn load_settings() -> CompanionSettings {
    read_settings_file()
}

#[tauri::command]
fn save_settings(settings: CompanionSettings) -> Result<CompanionSettings, String> {
    let clean = settings.sanitize();
    write_settings_file(&clean)?;
    Ok(clean)
}

#[tauri::command]
fn open_external(url: String) -> Result<(), String> {
    let validated = validate_http_url(&url)?;
    #[cfg(target_os = "linux")]
    let mut cmd = {
        let mut c = Command::new("xdg-open");
        c.arg(&validated);
        c
    };
    #[cfg(target_os = "macos")]
    let mut cmd = {
        let mut c = Command::new("open");
        c.arg(&validated);
        c
    };
    #[cfg(target_os = "windows")]
    let mut cmd = {
        let mut c = Command::new("cmd");
        c.args(["/c", "start", "", &validated]);
        c
    };

    // Suppress unused_mut warning on single-target builds while keeping Command ready.
    let _ = &mut cmd;
    spawn_and_reap(cmd).map_err(|e| format!("Failed to open browser: {e}"))
}

#[tauri::command]
fn store_device_token(token: String) -> Result<(), String> {
    let redacted = validate_device_token(&token)?;
    store_credential_os(&redacted)
}

#[tauri::command]
fn load_device_token() -> Result<Option<String>, String> {
    load_credential_os()
}

#[tauri::command]
fn clear_device_token() -> Result<(), String> {
    clear_credential_os()
}

#[tauri::command]
fn send_native_notification(title: String, body: String, critical: bool) -> Result<bool, String> {
    let clean_title: String = title.chars().filter(|&c| c != '\0').collect::<String>().trim().to_string();
    let clean_body: String = body.chars().filter(|&c| c != '\0').collect::<String>().trim().to_string();
    if clean_title.is_empty() && clean_body.is_empty() {
        return Ok(false);
    }

    #[cfg(target_os = "linux")]
    {
        let mut cmd = Command::new("notify-send");
        cmd.arg("--app-name=Sentinel")
            .arg(if critical {
                "--urgency=critical"
            } else {
                "--urgency=normal"
            })
            .arg("--")
            .arg(if clean_title.is_empty() { "Sentinel" } else { &clean_title })
            .arg(&clean_body);
        return Ok(spawn_and_reap(cmd).is_ok());
    }

    #[cfg(target_os = "macos")]
    {
        let script = if critical {
            "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv) sound name \"Basso\"\nend run"
        } else {
            "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run"
        };
        let mut cmd = Command::new("osascript");
        cmd.args([
            "-e",
            script,
            if clean_title.is_empty() { "Sentinel" } else { &clean_title },
            &clean_body,
        ]);
        return Ok(spawn_and_reap(cmd).is_ok());
    }

    #[cfg(target_os = "windows")]
    {
        let script = "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; $t = [Security.SecurityElement]::Escape($env:SENTINEL_NOTIF_TITLE); $b = [Security.SecurityElement]::Escape($env:SENTINEL_NOTIF_BODY); $xml = New-Object Windows.Data.Xml.Dom.XmlDocument; $xml.LoadXml(\"<toast><visual><binding template='ToastText02'><text id='1'>$t</text><text id='2'>$b</text></binding></visual></toast>\"); $toast = [Windows.UI.Notifications.ToastNotification]::new($xml); [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Sentinel Companion').Show($toast)";
        let mut cmd = Command::new("powershell");
        cmd.args(["-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script])
            .env(
                "SENTINEL_NOTIF_TITLE",
                if clean_title.is_empty() { "Sentinel" } else { &clean_title },
            )
            .env("SENTINEL_NOTIF_BODY", &clean_body);
        return Ok(spawn_and_reap(cmd).is_ok());
    }
}

#[tauri::command]
fn set_dashboard_url(handles: State<'_, TrayHandles>, url: String) -> Result<(), String> {
    let validated = validate_http_url(&url)?;
    if let Ok(mut guard) = handles.dashboard_url.lock() {
        *guard = validated;
    }
    Ok(())
}

#[tauri::command]
fn is_programmatic_move(guard: State<'_, WindowMoveGuard>) -> bool {
    guard.is_programmatic()
}

#[tauri::command]
fn save_anchor_position(
    app: AppHandle,
    guard: State<'_, WindowMoveGuard>,
    x: Option<i32>,
    y: Option<i32>,
) -> Result<CompanionSettings, String> {
    let current = read_settings_file();
    if guard.is_programmatic() {
        return Ok(current);
    }
    let Some(win) = app.get_webview_window("companion") else {
        return Ok(current);
    };
    let (raw_x, raw_y) = match (x, y) {
        (Some(px), Some(py)) => (px, py),
        _ => {
            let pos = win
                .outer_position()
                .map_err(|e| format!("Failed reading window position: {e}"))?;
            (pos.x, pos.y)
        }
    };
    let sz = win.outer_size().unwrap_or(PhysicalSize {
        width: 168,
        height: 164,
    });
    let (cx, cy) = clamp_position_to_monitors(&win, raw_x, raw_y, sz.width, sz.height);
    guard.set_anchor(cx.saturating_add(sz.width as i32), cy.saturating_add(sz.height as i32));
    let mut updated = current;
    updated.pos_x = Some(cx);
    updated.pos_y = Some(cy);
    let clean = updated.sanitize();
    write_settings_file(&clean)?;
    Ok(clean)
}

#[tauri::command]
fn sync_tray_state(
    app: AppHandle,
    handles: State<'_, TrayHandles>,
    status_label: String,
    quiet_mode: bool,
    always_on_top: bool,
) {
    if let Ok(guard) = handles.status_item.lock() {
        if let Some(item) = guard.as_ref() {
            let _ = item.set_text(&status_label);
        }
    }
    if let Ok(guard) = handles.quiet_item.lock() {
        if let Some(item) = guard.as_ref() {
            let _ = item.set_checked(quiet_mode);
        }
    }
    if let Ok(guard) = handles.top_item.lock() {
        if let Some(item) = guard.as_ref() {
            let _ = item.set_checked(always_on_top);
        }
    }
    if let Some(tray) = app.tray_by_id("sentinel-tray") {
        let _ = tray.set_tooltip(Some(format!("Sentinel — {status_label}")));
    }
}

#[tauri::command]
fn resize_companion_window(
    app: AppHandle,
    guard: State<'_, WindowMoveGuard>,
    width: f64,
    height: f64,
    anchor_bottom_right: bool,
) -> Result<(), String> {
    let Some(win) = app.get_webview_window("companion") else {
        return Ok(());
    };
    let (_, is_wayland) = detect_session();
    let target_w = width.max(100.0).round();
    let target_h = height.max(100.0).round();

    let prev_pos = win.outer_position().ok();
    let prev_size = win.outer_size().ok();
    let scale = win.scale_factor().unwrap_or(1.0);

    guard.mark_programmatic(PROGRAMMATIC_MOVE_GUARD_MS);

    win.set_size(Size::Logical(LogicalSize {
        width: target_w,
        height: target_h,
    }))
    .map_err(|e| format!("Failed resizing window: {e}"))?;

    // Keep the cat anchored in place on X11/macOS/Windows where setPosition is honored.
    // On native Wayland, compositors ignore client top-level positioning requests.
    if anchor_bottom_right && !is_wayland {
        if let (Some(p), Some(s)) = (prev_pos, prev_size) {
            let old_right = p.x as i64 + s.width as i64;
            let old_bottom = p.y as i64 + s.height as i64;
            let new_pw = (target_w * scale).round().max(1.0) as u32;
            let new_ph = (target_h * scale).round().max(1.0) as u32;
            let raw_x = (old_right - new_pw as i64).clamp(i32::MIN as i64, i32::MAX as i64) as i32;
            let raw_y = (old_bottom - new_ph as i64).clamp(i32::MIN as i64, i32::MAX as i64) as i32;
            let monitors = window_monitors(&win);
            let (cx, cy) = if let Some(mon) = find_monitor_containing(
                &monitors,
                old_right.saturating_sub(1),
                old_bottom.saturating_sub(1),
            ) {
                clamp_rect_to_single_monitor(mon, raw_x, raw_y, new_pw, new_ph)
            } else {
                clamp_rect_to_monitors(&monitors, raw_x, raw_y, new_pw, new_ph)
            };
            guard.set_anchor(cx.saturating_add(new_pw as i32), cy.saturating_add(new_ph as i32));
            let _ = win.set_position(Position::Physical(PhysicalPosition { x: cx, y: cy }));
        }
    }
    Ok(())
}

#[tauri::command]
fn restore_companion_position(
    app: AppHandle,
    guard: State<'_, WindowMoveGuard>,
) -> Result<(), String> {
    let Some(win) = app.get_webview_window("companion") else {
        return Ok(());
    };
    let (_, is_wayland) = detect_session();
    if is_wayland {
        // Wayland compositors manage top-level window placement; do not issue futile set_position.
        return Ok(());
    }
    let settings = read_settings_file();
    let sz = win.outer_size().unwrap_or(PhysicalSize {
        width: 168,
        height: 164,
    });
    let monitors = window_monitors(&win);

    guard.mark_programmatic(PROGRAMMATIC_MOVE_GUARD_MS);

    if let (Some(px), Some(py)) = (settings.pos_x, settings.pos_y) {
        let (cx, cy) = clamp_rect_to_monitors(&monitors, px, py, sz.width, sz.height);
        guard.set_anchor(cx.saturating_add(sz.width as i32), cy.saturating_add(sz.height as i32));
        let _ = win.set_position(Position::Physical(PhysicalPosition { x: cx, y: cy }));
    } else if let Some(mon) = win.current_monitor().ok().flatten() {
        let pos = mon.position();
        let msz = mon.size();
        let rect = MonitorRect {
            x: pos.x,
            y: pos.y,
            width: msz.width,
            height: msz.height,
            scale_factor: mon.scale_factor(),
        };
        let (rx, ry) = default_bottom_right_position(&rect, sz.width, sz.height);
        guard.set_anchor(rx.saturating_add(sz.width as i32), ry.saturating_add(sz.height as i32));
        let _ = win.set_position(Position::Physical(PhysicalPosition { x: rx, y: ry }));
    }
    Ok(())
}

#[tauri::command]
fn set_always_on_top(app: AppHandle, enabled: bool) -> Result<(), String> {
    if let Some(win) = app.get_webview_window("companion") {
        win.set_always_on_top(enabled)
            .map_err(|e| format!("Failed toggling always-on-top: {e}"))?;
    }
    Ok(())
}

#[tauri::command]
fn set_window_visible(app: AppHandle, visible: bool) -> Result<(), String> {
    if let Some(win) = app.get_webview_window("companion") {
        if visible {
            win.show().map_err(|e| format!("Failed showing window: {e}"))?;
            let _ = win.set_focus();
        } else {
            win.hide().map_err(|e| format!("Failed hiding window: {e}"))?;
        }
    }
    Ok(())
}

fn setup_tray(app: &AppHandle, initial: &CompanionSettings) -> tauri::Result<()> {
    let status_item = MenuItemBuilder::with_id("status", "Sentinel — Starting…")
        .enabled(false)
        .build(app)?;
    let show_item = MenuItemBuilder::with_id("show", "Show Companion").build(app)?;
    let hide_item = MenuItemBuilder::with_id("hide", "Hide Companion").build(app)?;
    let quiet_item = CheckMenuItemBuilder::with_id("quiet", "Quiet Mode")
        .checked(initial.quiet_mode)
        .build(app)?;
    let top_item = CheckMenuItemBuilder::with_id("always_on_top", "Always on Top")
        .checked(initial.always_on_top)
        .build(app)?;
    let dashboard_item = MenuItemBuilder::with_id("dashboard", "Open Sentinel Dashboard").build(app)?;
    let settings_item = MenuItemBuilder::with_id("settings", "Settings…").build(app)?;
    let quit_item = MenuItemBuilder::with_id("quit", "Quit Sentinel").build(app)?;

    let sep1 = PredefinedMenuItem::separator(app)?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let sep3 = PredefinedMenuItem::separator(app)?;

    let menu = MenuBuilder::new(app)
        .items(&[
            &status_item,
            &sep1,
            &show_item,
            &hide_item,
            &quiet_item,
            &top_item,
            &sep2,
            &dashboard_item,
            &settings_item,
            &sep3,
            &quit_item,
        ])
        .build()?;

    let handles = app.state::<TrayHandles>();
    *handles.status_item.lock().unwrap() = Some(status_item);
    *handles.quiet_item.lock().unwrap() = Some(quiet_item);
    *handles.top_item.lock().unwrap() = Some(top_item);

    let mut builder = TrayIconBuilder::with_id("sentinel-tray")
        .menu(&menu)
        .tooltip("Sentinel — AI Desktop Companion")
        .on_menu_event(|app, event| match event.id().as_ref() {
            "show" => {
                if let Some(win) = app.get_webview_window("companion") {
                    let _ = win.show();
                    let _ = win.set_focus();
                }
                let _ = app.emit("tray://show", ());
            }
            "hide" => {
                if let Some(win) = app.get_webview_window("companion") {
                    let _ = win.hide();
                }
                let _ = app.emit("tray://hide", ());
            }
            "quiet" => {
                let _ = app.emit("tray://toggle-quiet", ());
            }
            "always_on_top" => {
                let _ = app.emit("tray://toggle-top", ());
            }
            "dashboard" => {
                let handles = app.state::<TrayHandles>();
                let url = handles
                    .dashboard_url
                    .lock()
                    .ok()
                    .map(|g| g.clone())
                    .filter(|s| validate_http_url(s).is_ok())
                    .or_else(|| {
                        std::env::var("SENTINEL_PUBLIC_WEB_URL")
                            .ok()
                            .filter(|s| validate_http_url(s).is_ok())
                    })
                    .unwrap_or_else(|| DEFAULT_DASHBOARD_URL.into());
                let _ = open_external(url);
            }
            "settings" => {
                if let Some(win) = app.get_webview_window("companion") {
                    let _ = win.show();
                    let _ = win.set_focus();
                }
                let _ = app.emit("tray://open-settings", ());
            }
            "quit" => {
                app.exit(0);
            }
            _ => {}
        });

    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }

    builder.build(app)?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let initial = read_settings_file();
    tauri::Builder::default()
        .manage(TrayHandles::default())
        .manage(WindowMoveGuard::default())
        .setup(move |app| {
            let handle = app.handle();
            setup_tray(handle, &initial)?;
            if let Some(win) = app.get_webview_window("companion") {
                let _ = win.set_always_on_top(initial.always_on_top);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_runtime_config,
            load_settings,
            save_settings,
            open_external,
            store_device_token,
            load_device_token,
            clear_device_token,
            send_native_notification,
            set_dashboard_url,
            is_programmatic_move,
            save_anchor_position,
            sync_tray_state,
            resize_companion_window,
            restore_companion_position,
            set_always_on_top,
            set_window_visible,
        ])
        .run(tauri::generate_context!())
        .expect("error while running Sentinel Tauri companion");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sanitize_clamps_values_and_dedups_filters() {
        let dirty = CompanionSettings {
            pos_x: Some(120),
            pos_y: Some(240),
            always_on_top: false,
            quiet_mode: true,
            allow_critical_in_quiet: false,
            reduced_motion: true,
            active_character: "  UNKNOWN_CAT  ".into(),
            event_filters: vec![
                " Cost ".into(),
                "incident".into(),
                "COST".into(),
                "   ".into(),
                "approval".into(),
            ],
            bubble_duration_ms: 100,
            warning_duration_ms: 999_999,
            sprite_scale: 99,
        };
        let clean = dirty.sanitize();
        assert_eq!(clean.active_character, "sentinel");
        assert_eq!(clean.sprite_scale, 6);
        assert_eq!(clean.bubble_duration_ms, 2000);
        assert_eq!(clean.warning_duration_ms, 60000);
        assert_eq!(clean.event_filters, vec!["approval", "cost", "incident"]);

        let valid = CompanionSettings {
            active_character: "  LuNa ".into(),
            sprite_scale: 1,
            bubble_duration_ms: 50_000,
            warning_duration_ms: 500,
            ..CompanionSettings::default()
        }
        .sanitize();
        assert_eq!(valid.active_character, "luna");
        assert_eq!(valid.sprite_scale, 2);
        assert_eq!(valid.bubble_duration_ms, 30000);
        assert_eq!(valid.warning_duration_ms, 3000);
    }

    #[test]
    fn clamp_handles_negative_and_nonzero_origins() {
        let monitors = vec![
            MonitorRect {
                x: 0,
                y: 0,
                width: 1920,
                height: 1080,
                scale_factor: 1.0,
            },
            MonitorRect {
                x: -1920,
                y: -200,
                width: 1920,
                height: 1080,
                scale_factor: 1.5,
            },
            MonitorRect {
                x: 1920,
                y: 120,
                width: 2560,
                height: 1440,
                scale_factor: 2.0,
            },
        ];

        // Inside negative-origin monitor, near left/top edge -> clamped with 8px margin.
        let (x_neg, y_neg) = clamp_rect_to_monitors(&monitors, -1918, -199, 168, 164);
        assert_eq!((x_neg, y_neg), (-1912, -192));

        // Inside positive non-zero origin HiDPI monitor -> stays in physical coords on that monitor.
        let (x_pos, y_pos) = clamp_rect_to_monitors(&monitors, 4400, 1500, 336, 328);
        assert_eq!((x_pos, y_pos), (1920 + 2560 - 336 - 8, 120 + 1440 - 328 - 8));

        // Disconnected monitor coordinates -> clamped back onto primary monitor[0].
        let (x_disc, y_disc) = clamp_rect_to_monitors(&monitors, 9000, -4000, 168, 164);
        assert_eq!((x_disc, y_disc), (1920 - 168 - 8, 8));
    }

    #[test]
    fn default_bottom_right_uses_physical_pixels_for_mixed_dpi() {
        let hidpi = MonitorRect {
            x: 1920,
            y: 0,
            width: 3840,
            height: 2160,
            scale_factor: 2.0,
        };
        let (rx, ry) = default_bottom_right_position(&hidpi, 336, 328);
        // Logical margin 24 * 2.0 = 48 physical px.
        assert_eq!(rx, 1920 + 3840 - 336 - 48);
        assert_eq!(ry, 2160 - 328 - 48);

        let neg = MonitorRect {
            x: -2560,
            y: -1440,
            width: 2560,
            height: 1440,
            scale_factor: 1.5,
        };
        let (nx, ny) = default_bottom_right_position(&neg, 252, 246);
        assert_eq!(nx, -252 - 36);
        assert_eq!(ny, -246 - 36);
    }

    #[test]
    fn clamp_handles_empty_monitor_list() {
        assert_eq!(clamp_rect_to_monitors(&[], -50, 75, 168, 164), (-50, 75));
    }

    #[test]
    fn validate_http_url_rejects_unsafe_schemes_and_control_chars() {
        assert!(validate_http_url("http://localhost:3000").is_ok());
        assert!(validate_http_url("https://sentinel.example.com/path?a=1").is_ok());
        assert!(validate_http_url("file:///etc/passwd").is_err());
        assert!(validate_http_url("javascript:alert(1)").is_err());
        assert!(validate_http_url("https://example.com\nX-Injected: 1").is_err());
        assert!(validate_http_url("https://").is_err());
    }

    #[test]
    fn credential_file_enforces_0600_and_redacts_tokens() {
        let dir = std::env::temp_dir().join(format!(
            "sentinel_cred_test_{}",
            std::process::id()
        ));
        let path = dir.join(".device_credential");
        let secret = "cat_test_secret_token_do_not_log";

        write_credential_file(&path, secret).expect("write credential file");
        let loaded = read_credential_file(&path).expect("read credential file");
        assert_eq!(loaded.as_deref(), Some(secret));

        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = fs::metadata(&path).expect("metadata").permissions().mode() & 0o777;
            assert_eq!(mode, 0o600);
        }

        // Verify redaction in Debug output for both RedactedToken and RuntimeConfig.
        let dbg_tok = format!("{:?}", RedactedToken(secret.into()));
        assert!(!dbg_tok.contains(secret));
        assert!(dbg_tok.contains("[REDACTED]"));

        let cfg = RuntimeConfig {
            api_url: DEFAULT_API_URL.into(),
            dashboard_url: DEFAULT_DASHBOARD_URL.into(),
            device_token: secret.into(),
            session_type: "x11".into(),
            is_wayland: false,
            platform: "linux".into(),
        };
        let dbg_cfg = format!("{:?}", cfg);
        assert!(!dbg_cfg.contains(secret));
        assert!(dbg_cfg.contains("[REDACTED]"));

        // Verify invalid token errors never echo the token.
        let err = validate_device_token("cat_bad\ntoken_xyz").unwrap_err();
        assert!(!err.contains("token_xyz"));

        clear_credential_file(&path).expect("clear credential file");
        assert_eq!(read_credential_file(&path).expect("read after clear"), None);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn window_move_guard_tracks_programmatic_window() {
        let guard = WindowMoveGuard::default();
        assert!(!guard.is_programmatic());
        guard.mark_programmatic(500);
        assert!(guard.is_programmatic());
    }
}
