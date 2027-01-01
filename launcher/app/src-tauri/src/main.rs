// The vNAAATS app: a window around https://vnaaats.com/fdd plus a few jobs a web page cannot do
// (find the plugin, check and replace the DLL, save the key into vnaaats.cfg, start EuroScope and VACS).
// Only pages from vnaaats.com may use these jobs.
//
// FDD Developer: the same app built with `--features developer` (see launcher/DEVELOPER.md). It is a separate install that never updates itself and
// does not make the app's own "before you start" checks (plugin version, airline list, sector pack, access key, first-run setup), so the display
// opens straight away, for testing with something other than EuroScope (for example the vNAAATS Bridge plugin for vatSys). The server's own checks
// (VATSIM sign-in and rating, a live controller position) are NOT touched: nothing here can skip them.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};

const SITE: &str = "https://vnaaats.com";

/// True in the FDD Developer build.
const DEVELOPER: bool = cfg!(feature = "developer");

#[derive(Serialize, Deserialize, Default, Clone)]
struct Saved {
    root: Option<String>,
    euroscope: Option<String>,
    vacs: Option<String>,
    #[serde(default)]
    afv: Option<String>,
    #[serde(default)]
    trackaudio: Option<String>,
    #[serde(default)]
    sector_id: Option<String>,          // which sector pack release was last installed here
    #[serde(default)]
    oceanic_built: Option<String>,      // build time of the TrackAudio for Oceanic installer that was last run here
}

fn config_file(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    let dir = app.path().app_config_dir().map_err(|e| e.to_string())?;
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    Ok(dir.join("settings.json"))
}

fn load(app: &tauri::AppHandle) -> Saved {
    config_file(app).ok().and_then(|f| std::fs::read_to_string(f).ok()).and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default()
}

fn store(app: &tauri::AppHandle, s: &Saved) -> Result<(), String> {
    std::fs::write(config_file(app)?, serde_json::to_string_pretty(s).map_err(|e| e.to_string())?).map_err(|e| e.to_string())
}

/// Only the vNAAATS website may ask this app to do anything.
fn check_origin(w: &WebviewWindow) -> Result<(), String> {
    let url = w.url().map_err(|e| e.to_string())?;
    if url.scheme() == "https" && url.host_str() == Some("vnaaats.com") {
        Ok(())
    } else {
        Err("not allowed from this page".into())
    }
}

const SECTOR_RELEASE: &str = "https://api.github.com/repos/garythms/vatsim-NAAATS-v2/releases/tags/sector-pack";

/// The .sct file name of a pack, from the name of its zip ("PACK.zip" holds "PACK.sct").
fn sector_file_name(zip_name: &str) -> String {
    let stem = zip_name.rsplit_once('.').map(|(a, _)| a).unwrap_or(zip_name);
    format!("{}.sct", stem)
}

/// The sector pack release on GitHub: (zip download address, file name, a label that changes whenever the file is replaced).
fn sector_latest() -> Result<(String, String, String), String> {
    let resp = ureq::get(SECTOR_RELEASE).set("User-Agent", "vnaaats-app").timeout(std::time::Duration::from_secs(10)).call().map_err(|e| format!("could not check for a sector pack: {}", e))?;
    let v: serde_json::Value = serde_json::from_reader(resp.into_reader()).map_err(|e| e.to_string())?;
    let a = v["assets"].as_array().and_then(|l| l.iter().find(|a| a["name"].as_str().map(|n| n.to_ascii_lowercase().ends_with(".zip")).unwrap_or(false))).ok_or("the sector pack release has no zip file")?;
    let url = a["browser_download_url"].as_str().ok_or("no download address")?.to_string();
    if !url.starts_with("https://github.com/garythms/vatsim-NAAATS-v2/") {
        return Err("unexpected sector pack address".into());
    }
    let id = format!("{}:{}", a["id"], a["updated_at"].as_str().unwrap_or(""));
    Ok((url, a["name"].as_str().unwrap_or("sector pack").to_string(), id))
}

/// Ask the server whether this key is accepted. "ok", or why not ("unknown", "expired", "revoked").
/// None when it cannot be told (offline, or an older server without the check): the app then does not warn.
fn key_check(key: &str) -> (Option<String>, Option<i64>) {
    match ureq::get(&format!("{}/KeyCheck", SITE)).query("code", key).timeout(std::time::Duration::from_secs(8)).call() {
        Ok(resp) => {
            let v: Option<serde_json::Value> = serde_json::from_reader(resp.into_reader()).ok();
            (Some("ok".to_string()), v.and_then(|v| v["expires"].as_i64()))      // older servers do not say when the key runs out
        }
        Err(ureq::Error::Status(401, resp)) => {
            let v: Option<serde_json::Value> = serde_json::from_reader(resp.into_reader()).ok();
            (v.and_then(|v| v["reason"].as_str().map(String::from)), None)
        }
        Err(_) => (None, None),
    }
}

/// The VatsimNAAATS.dll files the open EuroScope has actually loaded (asked of Windows, so it is the real file, wherever it lives).
/// Empty when EuroScope is closed or the answer cannot be had. Remembered, so that the update can still replace it after EuroScope is closed.
static LAST_LOADED: std::sync::Mutex<Vec<PathBuf>> = std::sync::Mutex::new(Vec::new());

#[cfg(windows)]
fn loaded_dll_paths(saved: &Saved) -> Vec<PathBuf> {
    use std::os::windows::process::CommandExt;
    let exe = saved.euroscope.as_deref().and_then(|p| Path::new(p).file_stem().map(|n| n.to_string_lossy().to_string())).unwrap_or_else(|| "EuroScope".to_string());
    if !exe.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-' || c == ' ') {
        return Vec::new();
    }
    let script = format!("try {{ Get-Process -Name '{}' -ErrorAction Stop | ForEach-Object {{ $_.Modules }} | Where-Object {{ $_.ModuleName -eq 'VatsimNAAATS.dll' }} | ForEach-Object {{ $_.FileName }} }} catch {{ }}", exe);
    match Command::new("powershell").args(["-NoProfile", "-NonInteractive", "-Command", &script]).creation_flags(0x0800_0000).output() {
        Ok(o) => vnaaats_core::parse_loaded_dll_paths(&String::from_utf8_lossy(&o.stdout)),
        Err(_) => Vec::new(),
    }
}

#[cfg(not(windows))]
fn loaded_dll_paths(_saved: &Saved) -> Vec<PathBuf> {
    Vec::new()
}

/// Every plugin copy to look after: the ones under the EXOCO folder and in the profiles, plus the one EuroScope has loaded (now or last time we saw it).
fn plugin_copies_of(root: &str, saved: &Saved, running: bool) -> Vec<PathBuf> {
    let mut copies = vnaaats_core::all_plugin_copies(Path::new(root), 6);
    let mut loaded = if running { loaded_dll_paths(saved) } else { Vec::new() };
    if let Ok(mut last) = LAST_LOADED.lock() {
        if running && !loaded.is_empty() { *last = loaded.clone(); }
        else if !running { loaded = last.clone(); }      // closed now: the copy it had open is the one to replace
    }
    for p in loaded {
        if p.is_file() && !copies.iter().any(|c| c.to_string_lossy().eq_ignore_ascii_case(&p.to_string_lossy())) {
            copies.push(p);
        }
    }
    copies
}

fn euroscope_running(saved: &Saved) -> bool {
    // On a Mac EuroScope is often started through a script or an app of the Wine/CrossOver setup: the process to look for is still EuroScope.exe
    let name = saved.euroscope.as_deref().and_then(|p| Path::new(p).file_name().map(|n| n.to_string_lossy().to_string())).filter(|n| n.to_ascii_lowercase().ends_with(".exe")).unwrap_or_else(|| "EuroScope.exe".to_string());
    is_running(&name)
}

/// Adds the startup check timings to startup-timings.log in the app's log folder (kept to the last 200 lines), so a slow start can be looked at afterwards.
fn log_timings(app: &tauri::AppHandle, times: &[String]) {
    let Ok(dir) = app.path().app_log_dir() else { return };
    let _ = std::fs::create_dir_all(&dir);
    let file = dir.join("startup-timings.log");
    let mut lines: Vec<String> = std::fs::read_to_string(&file).map(|t| t.lines().map(String::from).collect()).unwrap_or_default();
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    lines.push(format!("{} (unix time): {}", now, times.join(", ")));
    if lines.len() > 200 { lines.drain(0..lines.len() - 200); }
    let _ = std::fs::write(&file, lines.join("\n") + "\n");
}

fn http_get(path: &str, max: u64) -> Result<Vec<u8>, String> {
    use std::io::Read;
    let resp = ureq::get(&format!("{}{}", SITE, path)).timeout(std::time::Duration::from_secs(60)).call().map_err(|e| format!("could not reach vnaaats.com: {}", e))?;
    let mut buf = Vec::new();
    resp.into_reader().take(max).read_to_end(&mut buf).map_err(|e| e.to_string())?;
    Ok(buf)
}

#[derive(Serialize)]
struct Status {
    app_version: String,
    root: Option<String>,
    euroscope: Option<String>,
    vacs: Option<String>,
    afv: Option<String>,
    trackaudio: Option<String>,
    dll_found: bool,
    dll_path: Option<String>,
    dll_sha: Option<String>,
    dll_copies: usize,                  // every VatsimNAAATS.dll found (in the pack folder and named by a EuroScope profile)
    stale_copies: usize,                // how many of them are not the current plugin
    latest_version: Option<String>,
    latest_sha: Option<String>,
    up_to_date: Option<bool>,
    airlines_found: bool,
    airlines_up_to_date: Option<bool>,
    font_found: bool,
    cfg_exists: bool,
    cfg_has_key: bool,
    cfg_contact_key: Option<u32>,       // contactkey= in vnaaats.cfg; None until answered
    euroscope_running: bool,
    sector_name: Option<String>,
    sector_up_to_date: Option<bool>,    // None when it cannot be checked
    key_status: Option<String>,         // "ok", "unknown", "expired", "revoked"; None when there is no key or the server cannot say
    key_expires: Option<i64>,           // when the key runs out (unix seconds); None when the server does not say
    error: Option<String>,
    timings: Vec<String>,               // how long each check took ("sector pack 1.2s"), also written to startup-timings.log
}

/// FDD Developer: the answer to "is everything in order on this computer?" is always yes, without looking (no plugin, sector pack or key is needed).
fn developer_status() -> Status {
    Status {
        app_version: env!("CARGO_PKG_VERSION").to_string(),
        root: Some("FDD Developer (no plugin folder)".to_string()),
        euroscope: None,
        vacs: None,
        afv: None,
        trackaudio: None,
        dll_found: true,
        dll_path: None,
        dll_sha: None,
        dll_copies: 0,
        stale_copies: 0,
        latest_version: None,
        latest_sha: None,
        up_to_date: Some(true),
        airlines_found: true,
        airlines_up_to_date: Some(true),
        font_found: true,
        cfg_exists: true,
        cfg_has_key: true,
        cfg_contact_key: None,
        euroscope_running: false,
        sector_name: None,
        sector_up_to_date: Some(true),
        key_status: Some("ok".to_string()),
        key_expires: None,
        error: None,
        timings: vec!["FDD Developer: startup checks skipped".to_string()],
    }
}

#[tauri::command]
async fn status(window: WebviewWindow, app: tauri::AppHandle) -> Result<Status, String> {
    check_origin(&window)?;
    if DEVELOPER {
        return Ok(developer_status());
    }
    let saved = load(&app);
    let t0 = std::time::Instant::now();
    // The three network questions are asked at the same time, each given 10 seconds at most, so a slow connection (or a slow DNS lookup under Wine)
    // cannot add up to minutes before the display can be used
    let sector_bg = if saved.root.is_some() { Some(vnaaats_core::Bg::start(sector_latest)) } else { None };
    let latest_bg = vnaaats_core::Bg::start(|| http_get("/plugin/latest.json", 4096));
    let es_running = {
        let s2 = saved.clone();
        vnaaats_core::Bg::start(move || euroscope_running(&s2)).get(5).map(|r| r.0).unwrap_or(false)
    };
    let mut times: Vec<String> = vec![format!("EuroScope running check {:.1}s", t0.elapsed().as_secs_f32())];
    let mut st = Status {
        app_version: env!("CARGO_PKG_VERSION").to_string(),
        root: saved.root.clone(),
        euroscope: saved.euroscope.clone(),
        vacs: saved.vacs.clone(),
        afv: saved.afv.clone(),
        trackaudio: saved.trackaudio.clone(),
        dll_found: false,
        dll_path: None,
        dll_sha: None,
        dll_copies: 0,
        stale_copies: 0,
        latest_version: None,
        latest_sha: None,
        up_to_date: None,
        airlines_found: false,
        airlines_up_to_date: None,
        font_found: false,
        cfg_exists: false,
        cfg_has_key: false,
        cfg_contact_key: None,
        euroscope_running: es_running,
        sector_name: None,
        sector_up_to_date: None,
        key_status: None,
        key_expires: None,
        error: None,
        timings: Vec::new(),
    };
    if saved.root.is_some() {
        let sector = match sector_bg.map(|b| b.get(10)) {
            Some(Some((r, d))) => { times.push(format!("sector pack check {:.1}s", d.as_secs_f32())); r }
            _ => { times.push("sector pack check: no answer in 10s".to_string()); Err("no answer".to_string()) }
        };
        let t_files = std::time::Instant::now();
        if let Ok((_, name, id)) = sector {
            st.sector_name = Some(name.clone());
            // "up to date" also needs the pack's files to be there: a deleted folder must not look installed
            let files_there = vnaaats_core::find_plugin_dll(Path::new(saved.root.as_deref().unwrap_or("")), 6).is_some()
                && !vnaaats_core::find_vnaaats_profiles(Path::new(saved.root.as_deref().unwrap_or(""))).is_empty()
                && vnaaats_core::has_sector_pair(Path::new(saved.root.as_deref().unwrap_or("")), 6)
                && vnaaats_core::profiles_off_sector(Path::new(saved.root.as_deref().unwrap_or("")), &sector_file_name(&name)).is_empty();   // a profile still on an older sector file needs the update too
            st.sector_up_to_date = Some(saved.sector_id.as_deref() == Some(id.as_str()) && files_there);
        }
        times.push(format!("sector pack files {:.1}s", t_files.elapsed().as_secs_f32()));
    }
    let saved2 = saved.clone();
    let Some(root) = saved.root else { st.timings = times; return Ok(st) };
    let mut airlines_local: Option<String> = None;
    if let Some(dll) = vnaaats_core::find_plugin_dll(Path::new(&root), 6) {
        st.dll_found = true;
        st.dll_path = Some(dll.to_string_lossy().into_owned());
        if let Ok(bytes) = std::fs::read(&dll) {
            st.dll_sha = Some(vnaaats_core::sha256_hex(&bytes));
        }
        if let Some(dir) = dll.parent() {
            airlines_local = std::fs::read(dir.join("ICAO_Airlines.txt")).ok().map(|b| vnaaats_core::sha256_hex(&b));
            st.airlines_found = airlines_local.is_some();
            st.font_found = dir.join("vNAAATS.ttf").is_file();           // the plugin loads this font from its own folder
            let c = vnaaats_core::read_cfg(dir);
            st.cfg_exists = c.exists;
            st.cfg_has_key = c.has_key;
            st.cfg_contact_key = c.contact_key;
            if c.has_key {
                if let Some(k) = vnaaats_core::read_key(dir) {
                    let tk = std::time::Instant::now();
                    let (status, expires) = match vnaaats_core::Bg::start(move || key_check(&k)).get(8) {
                        Some((r, _)) => r,
                        None => (None, None),           // no answer in time: the app does not warn
                    };
                    times.push(format!("access key check {:.1}s", tk.elapsed().as_secs_f32()));
                    st.key_status = status;
                    st.key_expires = expires;
                }
            }
        }
    }
    let latest = match latest_bg.get(10) {
        Some((r, d)) => { times.push(format!("plugin version check {:.1}s", d.as_secs_f32())); r }
        None => { times.push("plugin version check: no answer in 10s".to_string()); Err("could not reach vnaaats.com (no answer in 10 seconds)".to_string()) }
    };
    let t_copies = std::time::Instant::now();
    match latest.and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).map_err(|e| e.to_string())) {
        Ok(v) => {
            st.latest_version = v["version"].as_str().map(String::from);
            st.latest_sha = v["sha256"].as_str().map(String::from);
            if let Some(b) = &st.latest_sha {
                // every copy EuroScope could load must be the current one, not just the first one found
                let copies = plugin_copies_of(&root, &saved2, st.euroscope_running);
                st.dll_copies = copies.len();
                st.stale_copies = copies.iter().filter(|c| std::fs::read(c).map(|bytes| !vnaaats_core::sha256_hex(&bytes).eq_ignore_ascii_case(b)).unwrap_or(true)).count();
                if st.dll_found {
                    st.up_to_date = Some(st.stale_copies == 0);
                }
            }
            if let Some(want) = v["airlinesSha256"].as_str() {
                st.airlines_up_to_date = Some(airlines_local.as_deref().map(|h| h.eq_ignore_ascii_case(want)).unwrap_or(false));
            }
        }
        Err(e) => st.error = Some(e),
    }
    times.push(format!("plugin copies {:.1}s", t_copies.elapsed().as_secs_f32()));
    times.push(format!("total {:.1}s", t0.elapsed().as_secs_f32()));
    log_timings(&app, &times);
    st.timings = times;
    Ok(st)
}

#[tauri::command]
async fn pick_folder(window: WebviewWindow, app: tauri::AppHandle) -> Result<Option<String>, String> {
    check_origin(&window)?;
    let Some(p) = app.dialog().file().set_title("Choose your EXOCO folder (the one holding Plugins)").blocking_pick_folder() else { return Ok(None) };
    let path = p.into_path().map_err(|e| e.to_string())?;
    let mut s = load(&app);
    s.root = Some(path.to_string_lossy().into_owned());
    store(&app, &s)?;
    Ok(s.root)
}

#[tauri::command]
async fn update_plugin(window: WebviewWindow, app: tauri::AppHandle) -> Result<String, String> {
    check_origin(&window)?;
    let root = load(&app).root.ok_or("choose your EXOCO folder first")?;
    let dll = vnaaats_core::find_plugin_dll(Path::new(&root), 6).ok_or("VatsimNAAATS.dll was not found in that folder")?;
    let info: serde_json::Value = serde_json::from_slice(&http_get("/plugin/latest.json", 4096)?).map_err(|e| e.to_string())?;
    let dir = dll.parent().ok_or("bad folder")?.to_path_buf();
    let mut done: Vec<String> = Vec::new();
    // the airline list (radio callsigns) goes next to the DLL
    if let Some(want) = info["airlinesSha256"].as_str() {
        let list = dir.join("ICAO_Airlines.txt");
        let have = std::fs::read(&list).ok().map(|b| vnaaats_core::sha256_hex(&b));
        if have.as_deref().map(|h| !h.eq_ignore_ascii_case(want)).unwrap_or(true) {
            let bytes = http_get("/ICAO_Airlines.txt", 5 * 1024 * 1024)?;
            vnaaats_core::replace_file(&list, &bytes, want)?;
            done.push("airline list".to_string());
        }
    }
    // the vNAAATS font goes next to the DLL (the plugin loads it from there); an existing one is left alone
    if let Some(want) = info["fontSha256"].as_str() {
        let font = dir.join("vNAAATS.ttf");
        if !font.is_file() {
            let bytes = http_get("/vNAAATS.ttf", 2 * 1024 * 1024)?;
            vnaaats_core::replace_file(&font, &bytes, want)?;
            done.push("vNAAATS font".to_string());
        }
    }
    let sha = info["sha256"].as_str().ok_or("the server did not say which plugin is the latest")?.to_string();
    // Every copy EuroScope could load is replaced, wherever it is (a hand install can leave a second copy that EuroScope loads instead).
    let saved3 = load(&app);
    let mut copies = plugin_copies_of(&root, &saved3, euroscope_running(&saved3));
    if !copies.contains(&dll) { copies.push(dll.clone()); }
    let stale: Vec<PathBuf> = copies.iter().filter(|c| std::fs::read(c).ok().map(|b| !vnaaats_core::sha256_hex(&b).eq_ignore_ascii_case(&sha)).unwrap_or(true)).cloned().collect();
    if !stale.is_empty() {
        if euroscope_running(&load(&app)) {
            return Err("close EuroScope first - it has the plugin open - then update again".into());
        }
        let bytes = http_get("/plugin/VatsimNAAATS.dll", 20 * 1024 * 1024)?;
        for c in &stale { vnaaats_core::replace_dll(c, &bytes, &sha)?; }
        done.push(format!("plugin {}{}", info["version"].as_str().unwrap_or(""), if stale.len() > 1 { format!(" (replaced {} copies)", stale.len()) } else { String::new() }));
    }
    // the other copies get the same companions as the main one: airline list and font, and the config if they have none
    for c in copies.iter().filter(|c| **c != dll) {
        let Some(d2) = c.parent() else { continue };
        for f in ["ICAO_Airlines.txt", "vNAAATS.ttf"] {
            let _ = std::fs::copy(dir.join(f), d2.join(f));
        }
        if !d2.join("vnaaats.cfg").exists() && dir.join("vnaaats.cfg").is_file() {
            let _ = std::fs::copy(dir.join("vnaaats.cfg"), d2.join("vnaaats.cfg"));
        }
    }
    Ok(if done.is_empty() { "already up to date".to_string() } else { done.join(" and ") })
}

/// Download the latest sector pack (a zip on the project's GitHub "sector-pack" release) and unpack it over the EXOCO folder.
#[tauri::command]
async fn update_sector(window: WebviewWindow, app: tauri::AppHandle) -> Result<String, String> {
    check_origin(&window)?;
    let mut saved = load(&app);
    let root = saved.root.clone().ok_or("choose your EXOCO folder first")?;
    if euroscope_running(&saved) {
        return Err("close EuroScope first, then update the sector pack again".into());
    }
    let (url, name, id) = sector_latest()?;
    let files_there = vnaaats_core::find_plugin_dll(Path::new(&root), 6).is_some() && !vnaaats_core::find_vnaaats_profiles(Path::new(&root)).is_empty()
        && vnaaats_core::has_sector_pair(Path::new(&root), 6)     // a sector file without its .ese is not installed (no controller ids)
        && vnaaats_core::profiles_off_sector(Path::new(&root), &sector_file_name(&name)).is_empty();
    if saved.sector_id.as_deref() == Some(id.as_str()) && files_there {
        return Ok("sector pack already up to date".to_string());
    }
    let tmp = std::env::temp_dir().join("vnaaats-sector-pack.zip");
    {
        use std::io::Read;
        let resp = ureq::get(&url).set("User-Agent", "vnaaats-app").timeout(std::time::Duration::from_secs(600)).call().map_err(|e| format!("could not download the sector pack: {}", e))?;
        let mut out = std::fs::File::create(&tmp).map_err(|e| e.to_string())?;
        let n = std::io::copy(&mut resp.into_reader().take(600 * 1024 * 1024), &mut out).map_err(|e| format!("the download stopped: {}", e))?;
        if n == 0 {
            return Err("the sector pack download was empty".into());
        }
    }
    let result = vnaaats_core::pack_dest(&tmp, Path::new(&root)).and_then(|dest| vnaaats_core::extract_pack(&tmp, &dest));
    let _ = std::fs::remove_file(&tmp);
    let count = result?;
    saved.sector_id = Some(id);
    store(&app, &saved)?;
    Ok(format!("sector pack {} ({} files)", name, count))
}

/// Closes the whole app at once, without the "Quit FDD for Windows?" question. Used by the "update required" screen when the controller
/// chooses Quit instead of updating.
#[tauri::command]
async fn quit_app(window: WebviewWindow, app: tauri::AppHandle) -> Result<(), String> {
    check_origin(&window)?;
    app.exit(0);
    Ok(())
}

/// Rewrites vnaaats.cfg from the server's current template (comments and option list), keeping the controller's own values.
#[tauri::command]
async fn refresh_cfg(window: WebviewWindow, app: tauri::AppHandle) -> Result<bool, String> {
    check_origin(&window)?;
    let Some(root) = load(&app).root else { return Ok(false) };
    let Some(dll) = vnaaats_core::find_plugin_dll(Path::new(&root), 6) else { return Ok(false) };
    let dir = dll.parent().ok_or("bad folder")?;
    // The options the app keeps on for everyone (a choice made in Settings is left alone). Done first, so it also happens offline.
    let added = vnaaats_core::ensure_cfg_defaults(dir, &[("autotype", "1")])?;
    let tpl = http_get("/vnaaats.example.cfg", 20000)?;
    Ok(vnaaats_core::refresh_cfg(dir, &String::from_utf8_lossy(&tpl))? || added)
}

#[tauri::command]
async fn save_key(window: WebviewWindow, app: tauri::AppHandle, key: String) -> Result<(), String> {
    check_origin(&window)?;
    let root = load(&app).root.ok_or("choose your EXOCO folder first")?;
    let dll = vnaaats_core::find_plugin_dll(Path::new(&root), 6).ok_or("VatsimNAAATS.dll was not found in that folder")?;
    vnaaats_core::set_cfg_key(dll.parent().ok_or("bad folder")?, &key)
}

#[tauri::command]
async fn save_contact_key(window: WebviewWindow, app: tauri::AppHandle, code: u32) -> Result<(), String> {
    check_origin(&window)?;
    let root = load(&app).root.ok_or("choose your EXOCO folder first")?;
    let dll = vnaaats_core::find_plugin_dll(Path::new(&root), 6).ok_or("VatsimNAAATS.dll was not found in that folder")?;
    vnaaats_core::set_cfg_contact_key(dir_of(&dll)?, code)
}

#[derive(Serialize)]
struct ProfileInfo {
    profiles: usize,                    // how many EuroScope profiles load vNAAATS
    realname: String,
    certificate: String,
    rating: Option<u32>,
    has_password: bool,
    euroscope_running: bool,
}

#[tauri::command]
async fn profile_get(window: WebviewWindow, app: tauri::AppHandle) -> Result<ProfileInfo, String> {
    check_origin(&window)?;
    let saved = load(&app);
    let root = saved.root.clone().ok_or("choose your EXOCO folder first")?;
    let found = vnaaats_core::find_vnaaats_profiles(Path::new(&root));
    let first = found.first().map(|p| vnaaats_core::read_profile_details(p)).transpose()?.unwrap_or_default();
    Ok(ProfileInfo { profiles: found.len(), realname: first.realname, certificate: first.certificate, rating: first.rating, has_password: first.has_password, euroscope_running: euroscope_running(&saved) })
}

/// Open Windows' Sound window on the Recording tab (for "Listen to this device"). A fixed command: nothing from the page is passed on.
// ---- Discord Rich Presence: the "Playing vNAAATS" card on the controller's own Discord profile.
// It talks to the Discord app on this computer (a local connection); nothing goes through any other server. The Application ID is the public id
// of the vNAAATS application made in the Discord developer portal; while it is empty the feature does nothing.
const DISCORD_APP_ID: &str = "1574163478451851394";

static PRESENCE: std::sync::Mutex<Option<discord_rich_presence::DiscordIpcClient>> = std::sync::Mutex::new(None);

/// Show or update the card. Quiet: if Discord is not running or the id is not set, nothing happens and nothing is reported as an error.
#[tauri::command]
async fn presence_set(window: WebviewWindow, details: String, state: String, started: i64) -> Result<bool, String> {
    check_origin(&window)?;
    if DISCORD_APP_ID.is_empty() {
        return Ok(false);
    }
    use discord_rich_presence::{activity, DiscordIpc, DiscordIpcClient};
    let clip = |t: String| -> String { t.chars().take(100).collect() };
    let (details, state) = (clip(details), clip(state));
    let mut guard = PRESENCE.lock().map_err(|_| "presence is busy".to_string())?;
    for _attempt in 0..2 {
        if guard.is_none() {
            let mut c = match DiscordIpcClient::new(DISCORD_APP_ID) { Ok(c) => c, Err(_) => return Ok(false) };
            if c.connect().is_err() {
                return Ok(false);                       // Discord is not running: tried again at the next update
            }
            *guard = Some(c);
        }
        let mut act = activity::Activity::new()
            .details(&details)
            .state(&state)
            .buttons(vec![activity::Button::new("Live Map", "https://ganderoceanic.ca/map"), activity::Button::new("vNAAATS", "https://vnaaats.com")]);
        if started > 0 {
            act = act.timestamps(activity::Timestamps::new().start(started));
        }
        if guard.as_mut().map(|c| c.set_activity(act).is_ok()).unwrap_or(false) {
            return Ok(true);
        }
        *guard = None;                                  // the connection dropped (Discord was restarted): connect again once
    }
    Ok(false)
}

/// Take the card down (signed out, or switched off in Settings).
#[tauri::command]
async fn presence_clear(window: WebviewWindow) -> Result<(), String> {
    check_origin(&window)?;
    use discord_rich_presence::DiscordIpc;
    if let Ok(mut guard) = PRESENCE.lock() {
        if let Some(mut c) = guard.take() {
            let _ = c.clear_activity();
            let _ = c.close();
        }
    }
    Ok(())
}

// ---- TrackAudio for Oceanic: a build of TrackAudio that can send SELCAL tones on the controller's frequency itself.
// It is published as the "trackaudio-oceanic" release of this project (installer + latest.json with its SHA-256). It is only ever downloaded
// when the controller agrees to it in the window, and the installer is only run after its SHA-256 matches latest.json.
const OCEANIC_MANIFEST: &str = "https://github.com/garythms/vatsim-NAAATS-v2/releases/download/trackaudio-oceanic/latest.json";
const OCEANIC_PREFIX: &str = "https://github.com/garythms/vatsim-NAAATS-v2/releases/download/trackaudio-oceanic/";

struct OceanicManifest { url: String, sha256: String, built: String, version: String }

fn oceanic_manifest() -> Result<OceanicManifest, String> {
    let resp = ureq::get(OCEANIC_MANIFEST).set("User-Agent", "vnaaats-app").timeout(std::time::Duration::from_secs(30)).call().map_err(|e| format!("could not check for TrackAudio for Oceanic: {}", e))?;
    let v: serde_json::Value = serde_json::from_reader(resp.into_reader()).map_err(|e| e.to_string())?;
    let url = v["url"].as_str().ok_or("the TrackAudio for Oceanic release has no download address")?.to_string();
    if !url.starts_with(OCEANIC_PREFIX) {
        return Err("unexpected TrackAudio for Oceanic address".into());
    }
    let sha256 = v["sha256"].as_str().ok_or("the TrackAudio for Oceanic release has no checksum")?.to_ascii_lowercase();
    if sha256.len() != 64 || !sha256.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err("the TrackAudio for Oceanic checksum is not valid".into());
    }
    Ok(OceanicManifest { url, sha256, built: v["built"].as_str().unwrap_or("").to_string(), version: v["trackaudioVersion"].as_str().unwrap_or("").to_string() })
}

#[derive(Serialize)]
struct OceanicStatus {
    supported: bool,                    // false on a Mac: TrackAudio for Oceanic is a Windows installer, so nothing there asks for it
    installed: bool,                    // the installer of TrackAudio for Oceanic has been run here
    update_available: Option<bool>,     // None when the release cannot be checked
    latest_version: Option<String>,
    trackaudio_running: bool,
    trackaudio_path: Option<String>,
}

#[tauri::command]
async fn oceanic_status(window: WebviewWindow, app: tauri::AppHandle) -> Result<OceanicStatus, String> {
    check_origin(&window)?;
    let saved = load(&app);
    let latest = vnaaats_core::Bg::start(oceanic_manifest).get(10).and_then(|r| r.0.ok());
    let ta_running = vnaaats_core::Bg::start(|| trackaudio_running()).get(5).map(|r| r.0).unwrap_or(false);
    Ok(OceanicStatus {
        supported: cfg!(windows),
        installed: saved.oceanic_built.is_some(),
        update_available: latest.as_ref().map(|m| saved.oceanic_built.as_deref() != Some(m.built.as_str())),
        latest_version: latest.map(|m| m.version),
        trackaudio_running: ta_running,
        trackaudio_path: saved.trackaudio,
    })
}

/// Where the installer puts TrackAudio: per user (the default) or for all users.
fn trackaudio_candidates() -> Vec<PathBuf> {
    let mut v = Vec::new();
    #[cfg(not(windows))]
    {
        v.push(PathBuf::from("/Applications/TrackAudio.app"));
        if let Ok(h) = std::env::var("HOME") { v.push(PathBuf::from(h).join("Applications").join("TrackAudio.app")); }
    }
    for var in ["LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"] {
        if let Ok(base) = std::env::var(var) {
            let base = PathBuf::from(base);
            v.push(if var == "LOCALAPPDATA" { base.join("Programs").join("TrackAudio").join("trackaudio.exe") } else { base.join("TrackAudio").join("trackaudio.exe") });
        }
    }
    v
}

/// Download TrackAudio for Oceanic, check its SHA-256, run its installer (it replaces an installed TrackAudio and keeps its settings),
/// and remember where TrackAudio is so the FDD for Windows can start it.
#[tauri::command]
async fn oceanic_install(window: WebviewWindow, app: tauri::AppHandle) -> Result<String, String> {
    check_origin(&window)?;
    if trackaudio_running() {
        return Err("close TrackAudio first, then install again".into());
    }
    if cfg!(not(windows)) {
        return Err("TrackAudio for Oceanic is a Windows installer: on a Mac install it by hand (see the install guide at vnaaats.com/guide)".into());
    }
    let m = oceanic_manifest()?;
    let tmp_dir = std::env::temp_dir().join("vnaaats-trackaudio");
    let _ = std::fs::remove_dir_all(&tmp_dir);
    std::fs::create_dir_all(&tmp_dir).map_err(|e| e.to_string())?;
    let exe = tmp_dir.join("TrackAudio-for-Oceanic-Setup.exe");
    let result = (|| -> Result<String, String> {
        use std::io::Read;
        let resp = ureq::get(&m.url).set("User-Agent", "vnaaats-app").timeout(std::time::Duration::from_secs(900)).call().map_err(|e| format!("could not download TrackAudio for Oceanic: {}", e))?;
        let mut bytes = Vec::new();
        resp.into_reader().take(400 * 1024 * 1024).read_to_end(&mut bytes).map_err(|e| format!("the download stopped: {}", e))?;
        if !vnaaats_core::sha256_hex(&bytes).eq_ignore_ascii_case(&m.sha256) {
            return Err("the download did not match its checksum, so nothing was installed. Try again.".into());
        }
        std::fs::write(&exe, &bytes).map_err(|e| e.to_string())?;
        let mut cmd = Command::new(&exe);
        cmd.arg("/S");                      // the installer's silent mode: no questions, it replaces the old TrackAudio in place
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000);
        }
        match cmd.status() {
            Ok(st) if st.success() => {}
            Ok(st) => return Err(format!("the installer stopped (code {}). Close TrackAudio and try again.", st.code().unwrap_or(-1))),
            // Windows wants administrator rights (error 740): show the normal installer window, which asks for them
            Err(e) if e.raw_os_error() == Some(740) => {
                open_like_explorer(&exe)?;
                return Ok("The installer is open: follow it, then start TrackAudio.".to_string());
            }
            Err(e) => return Err(format!("could not start the installer: {}", e)),
        }
        let mut saved = load(&app);
        saved.oceanic_built = Some(m.built.clone());
        if let Some(found) = trackaudio_candidates().into_iter().find(|p| is_prog(p)) {
            saved.trackaudio = Some(found.to_string_lossy().into_owned());
        }
        store(&app, &saved)?;
        Ok(format!("TrackAudio for Oceanic {} is installed", m.version))
    })();
    let _ = std::fs::remove_dir_all(&tmp_dir);
    result
}

/// Write the details into every EuroScope profile that loads vNAAATS. The password goes only into those profile files (where EuroScope keeps it), never anywhere else.
#[tauri::command]
async fn profile_save(window: WebviewWindow, app: tauri::AppHandle, name: String, cid: String, rating: u32, password: String) -> Result<usize, String> {
    check_origin(&window)?;
    let saved = load(&app);
    if euroscope_running(&saved) {
        return Err("close EuroScope first. It rewrites its profile when it closes and would undo the change".into());
    }
    let root = saved.root.clone().ok_or("choose your EXOCO folder first")?;
    vnaaats_core::check_profile_details(&name, &cid, rating, &password)?;
    let found = vnaaats_core::find_vnaaats_profiles(Path::new(&root));
    if found.is_empty() {
        return Err("no EuroScope profile that uses vNAAATS was found next to your EXCXO folder".into());
    }
    for p in &found {
        vnaaats_core::write_profile_details(p, &name, &cid, rating, &password)?;
    }
    Ok(found.len())
}

fn dir_of(dll: &Path) -> Result<&Path, String> { dll.parent().ok_or_else(|| "bad folder".to_string()) }

/// Something the app may start: on Windows an .exe; on a Mac also an .app or a start script (.command, .sh), as Wine and CrossOver users start things that way.
fn is_prog(p: &Path) -> bool {
    if cfg!(windows) { vnaaats_core::is_exe(p) } else { vnaaats_core::is_program(p) }
}

fn kind_ok(kind: &str) -> Result<(), String> {
    if ["euroscope", "vacs", "afv", "trackaudio"].contains(&kind) { Ok(()) } else { Err("unknown program".into()) }
}

#[tauri::command]
async fn pick_exe(window: WebviewWindow, app: tauri::AppHandle, kind: String) -> Result<Option<String>, String> {
    check_origin(&window)?;
    kind_ok(&kind)?;
    let title = match kind.as_str() {
        "euroscope" => "Choose EuroScope.exe",
        "afv" => "Choose the Audio for VATSIM program",
        "trackaudio" => "Choose the TrackAudio program",
        _ => "Choose the VACS program",
    };
    let Some(p) = app.dialog().file().set_parent(&window).set_title(title).add_filter("Program", if cfg!(windows) { &["exe"][..] } else { &["exe", "app", "command", "sh"][..] }).blocking_pick_file() else { return Ok(None) };
    let path = p.into_path().map_err(|e| e.to_string())?;
    if !is_prog(&path) {
        return Err(if cfg!(windows) { "that is not a program (.exe)" } else { "that is not a program (.exe, .app, .command or .sh)" }.into());
    }
    let mut s = load(&app);
    let text = path.to_string_lossy().into_owned();
    match kind.as_str() {
        "euroscope" => s.euroscope = Some(text.clone()),
        "afv" => s.afv = Some(text.clone()),
        "trackaudio" => s.trackaudio = Some(text.clone()),
        _ => s.vacs = Some(text.clone()),
    }
    store(&app, &s)?;
    Ok(Some(text))
}

#[tauri::command]
async fn launch(window: WebviewWindow, app: tauri::AppHandle, kind: String) -> Result<(), String> {
    check_origin(&window)?;
    kind_ok(&kind)?;
    let s = load(&app);
    let path = match kind.as_str() {
        "euroscope" => s.euroscope,
        "afv" => s.afv,
        "trackaudio" => s.trackaudio,
        _ => s.vacs,
    }
    .ok_or("choose the program first")?;
    let p = PathBuf::from(&path);
    if !is_prog(&p) {
        return Err("that program is no longer there - choose it again".into());
    }
    if let Some(name) = p.file_name().map(|n| n.to_string_lossy().to_string()).filter(|n| n.to_ascii_lowercase().ends_with(".exe")) {
        if is_running(&name) {
            return Ok(());                  // already open: a second copy would only get in the way
        }
    }
    start_program(&p)
}

#[cfg(windows)]
fn start_program(p: &Path) -> Result<(), String> {
    let mut cmd = Command::new(p);
    if let Some(dir) = p.parent() {
        cmd.current_dir(dir);
    }
    match cmd.spawn() {
        Ok(_) => Ok(()),
        // Some programs (Audio for VATSIM can) ask Windows for administrator rights; starting them directly then fails with error 740.
        // Opening the file the way Explorer does shows the normal Windows permission prompt instead.
        Err(e) if e.raw_os_error() == Some(740) => open_like_explorer(p),
        Err(e) => Err(format!("could not start it: {}", e)),
    }
}

/// On a Mac: an .app or .command is opened the Mac way, a .sh is run, and a Windows .exe is started through the Wine the program's own folder belongs to.
#[cfg(not(windows))]
fn start_program(p: &Path) -> Result<(), String> {
    use std::process::Stdio;
    let ext = p.extension().map(|e| e.to_string_lossy().to_ascii_lowercase()).unwrap_or_default();
    let dir = p.parent().map(|d| d.to_path_buf());
    let go = |mut cmd: Command| -> Result<(), String> {
        if let Some(d) = &dir { cmd.current_dir(d); }
        cmd.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().map(|_| ()).map_err(|e| format!("could not start it: {}", e))
    };
    match ext.as_str() {
        "app" | "command" => { let mut c = Command::new("open"); c.arg(p); go(c) }
        "sh" => { let mut c = Command::new("/bin/sh"); c.arg(p); go(c) }
        _ => {
            let prefix = p.ancestors().find(|a| a.join("drive_c").is_dir()).map(|a| a.to_path_buf());
            let home = std::env::var("HOME").unwrap_or_default();
            let ptxt = prefix.as_ref().map(|a| a.to_string_lossy().to_string()).unwrap_or_default();
            let first = |list: Vec<String>| list.into_iter().map(PathBuf::from).find(|c| c.is_file());
            let mut c;
            if ptxt.contains("CrossOver/Bottles") {
                let wine = first(vec!["/Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin/wine".into(), format!("{}/Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin/wine", home)])
                    .ok_or("CrossOver was not found in Applications - choose a .command or .app that starts it instead")?;
                let bottle = prefix.as_ref().and_then(|a| a.file_name()).map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
                c = Command::new(wine);
                c.args(["--bottle", &bottle]).arg(p);
            } else {
                let wine = first(vec![
                    format!("{}/Library/Application Support/com.isaacmarovitz.Whisky/Libraries/Wine/bin/wine64", home),
                    "/opt/homebrew/bin/wine64".into(), "/opt/homebrew/bin/wine".into(), "/usr/local/bin/wine64".into(), "/usr/local/bin/wine".into(),
                ]).ok_or("Wine was not found - choose a .command or .app that starts the program instead")?;
                c = Command::new(wine);
                if let Some(pre) = &prefix { c.env("WINEPREFIX", pre); }
                c.arg(p);
            }
            go(c)
        }
    }
}

/// Is a program with this file name already running (started by the user or by an earlier launch)? If the check itself fails, say no.
#[cfg(windows)]
fn is_running(exe_name: &str) -> bool {
    use std::os::windows::process::CommandExt;
    let out = Command::new("tasklist")
        .args(["/FO", "CSV", "/NH", "/FI", &format!("IMAGENAME eq {}", exe_name)])
        .creation_flags(0x0800_0000)        // CREATE_NO_WINDOW
        .output();
    match out {
        Ok(o) => vnaaats_core::tasklist_has(&String::from_utf8_lossy(&o.stdout), exe_name),
        Err(_) => false,
    }
}

#[cfg(not(windows))]
fn is_running(exe_name: &str) -> bool {
    match Command::new("ps").args(["-axo", "command="]).output() {
        Ok(o) => vnaaats_core::ps_has(&String::from_utf8_lossy(&o.stdout), exe_name),
        Err(_) => false,
    }
}

/// Is TrackAudio running? On a Mac it is the native app, not trackaudio.exe.
fn trackaudio_running() -> bool {
    if cfg!(windows) {
        return is_running("trackaudio.exe");
    }
    is_running("TrackAudio.app/Contents/MacOS") || is_running("trackaudio.exe")
}

#[cfg(windows)]
fn open_like_explorer(p: &Path) -> Result<(), String> {
    Command::new("rundll32").arg("url.dll,FileProtocolHandler").arg(p).spawn().map(|_| ()).map_err(|e| format!("could not start it: {}", e))
}

#[cfg(not(windows))]
fn open_like_explorer(p: &Path) -> Result<(), String> {
    Command::new("open").arg(p).spawn().map(|_| ()).map_err(|e| format!("could not open it: {}", e))
}

/// Open a web page in the normal browser. Only a few known sites are allowed, so a page cannot make this open anything else.
#[tauri::command]
async fn open_url(window: WebviewWindow, url: String) -> Result<(), String> {
    check_origin(&window)?;
    let u = tauri::Url::parse(&url).map_err(|_| "not a web address".to_string())?;
    let host = u.host_str().unwrap_or("");
    let ok = u.scheme() == "https" && ["nattrak.vatsim.net", "github.com", "vatsim.net", "vnaaats.com", "vacs.network", "docs.vacs.network", "audio.vatsim.net", "vb-audio.com", "www.vb-audio.com"].contains(&host);
    if !ok {
        return Err("that address is not allowed".into());
    }
    #[cfg(windows)]
    {
        Command::new("rundll32").arg("url.dll,FileProtocolHandler").arg(u.as_str()).spawn().map(|_| ()).map_err(|e| e.to_string())
    }
    #[cfg(not(windows))]
    {
        Command::new("open").arg(u.as_str()).spawn().map(|_| ()).map_err(|e| e.to_string())
    }
}

/// Open natTrak's "new clearance" page in its own window with the given fields filled in. It NEVER presses Create: the controller checks and does that.
/// fields = (id of the form field on natTrak, value). Only known field ids are used, and values are passed as data (JSON), never as code.
#[tauri::command]
async fn open_nattrak(window: WebviewWindow, app: tauri::AppHandle, fields: Vec<(String, String)>) -> Result<(), String> {
    check_origin(&window)?;
    const ALLOWED: [&str; 8] = ["callsign", "destination", "flight_level", "mach", "track_id", "entry_fix", "entry_time", "random_routeing"];
    let clean: Vec<(String, String)> = fields
        .into_iter()
        .filter(|(k, v)| ALLOWED.contains(&k.as_str()) && !v.is_empty() && v.len() <= 200)
        .collect();
    let data = serde_json::to_string(&clean).map_err(|e| e.to_string())?;
    let script = format!(
        r#"(function(){{
  var F={data};
  function note(){{ if(document.getElementById('vnaaats-note')||!document.body) return; var d=document.createElement('div'); d.id='vnaaats-note';
    d.style.cssText='position:fixed;z-index:99999;left:0;right:0;top:0;background:#fef3c7;color:#78350f;border-bottom:2px solid #f59e0b;padding:6px 12px;font:13px Arial,sans-serif';
    d.textContent='vNAAATS filled in the highlighted fields. Check them, then press Create yourself.'; document.body.appendChild(d); }}
  function fill(){{
    F.forEach(function(p){{ var el=document.getElementById(p[0]); if(!el) return; var v=p[1];
      if(el.tagName==='SELECT'){{ var o=Array.prototype.find.call(el.options,function(x){{ var t=(x.text||'').trim().toUpperCase(); return t===v.toUpperCase()||t.indexOf('TRACK '+v.toUpperCase())===0||t.indexOf(v.toUpperCase()+' ')===0; }}); if(!o) return; el.value=o.value; }}
      else {{ el.value=v; }}
      el.dispatchEvent(new Event('input',{{bubbles:true}})); el.dispatchEvent(new Event('change',{{bubbles:true}})); el.dispatchEvent(new Event('blur',{{bubbles:true}}));
      el.style.background='#fef9c3'; el.style.outline='2px solid #eab308'; }});
    note(); }}
  function denied(){{
    if(document.getElementById('vnaaats-denied')||!document.body) return false;
    var t=(document.body.innerText||'').toUpperCase();
    if(t.indexOf('THIS ACTION IS UNAUTHORIZED')<0&&t.indexOf('403')<0) return false;
    if(t.length>400) return false;
    var d=document.createElement('div'); d.id='vnaaats-denied';
    d.style.cssText='position:fixed;z-index:99999;left:0;right:0;top:0;background:#fee2e2;color:#7f1d1d;border-bottom:2px solid #dc2626;padding:8px 12px;font:13px Arial,sans-serif';
    d.textContent='natTrak refused this page (403). It means the account signed in here is not an active oceanic controller on natTrak: you must be online on VATSIM on an oceanic position, and signed in here with your own VATSIM login. Sign in again in this window (log out of natTrak first if needed), wait a minute after connecting, then try Prepare in natTrak again.';
    document.body.appendChild(d); return true; }}
  [800,2000,4000,7000].forEach(function(t){{ setTimeout(function(){{ if(!denied()) fill(); }},t); }});
}})();"#,
        data = data
    );
    if let Some(old) = app.get_webview_window("nattrak") {
        let _ = old.close();
    }
    let url = tauri::Url::parse("https://nattrak.vatsim.net/controllers/clx/create").map_err(|e| e.to_string())?;
    WebviewWindowBuilder::new(&app, "nattrak", WebviewUrl::External(url))
        .title("natTrak - new clearance (vNAAATS)")
        .inner_size(1000.0, 800.0)
        .initialization_script(&script)
        .on_page_load(|_w, payload| {
            nat_mark(payload.url());
        })
        .build()
        .map(|_| ())
        .map_err(|e| e.to_string())
}

/// Set once a natTrak window has reached natTrak's controller area, which it only does after the controller has signed in.
static NAT_SIGNED_IN: AtomicBool = AtomicBool::new(false);

fn nat_mark(url: &tauri::Url) {
    if url.host_str() == Some("nattrak.vatsim.net") && url.path().starts_with("/controllers") {
        NAT_SIGNED_IN.store(true, Ordering::Relaxed);
    }
}

/// Has the controller signed in to natTrak (in the app's own natTrak window) during this run of the app?
#[tauri::command]
async fn nattrak_signed_in(window: WebviewWindow) -> Result<bool, String> {
    check_origin(&window)?;
    Ok(NAT_SIGNED_IN.load(Ordering::Relaxed))
}

/// Open natTrak in the app's own window. With login=true it opens the natTrak home page for the VATSIM sign-in; once the controller is
/// signed in the page moves on by itself to the pending list. Otherwise it opens the pending list. The window keeps its sign-in.
#[tauri::command]
async fn nattrak_open(window: WebviewWindow, app: tauri::AppHandle, login: bool) -> Result<(), String> {
    check_origin(&window)?;
    let target = if login { "https://nattrak.vatsim.net/" } else { "https://nattrak.vatsim.net/controllers/clx/pending" };
    if let Some(w) = app.get_webview_window("nattrak-site") {
        let url = tauri::Url::parse(target).map_err(|e| e.to_string())?;
        let _ = w.navigate(url);
        let _ = w.show();
        let _ = w.set_focus();
        return Ok(());
    }
    let script = r#"(function(){
  function go(){
    if(location.hostname!=='nattrak.vatsim.net') return;
    var p=location.pathname.replace(/\/+$/,'')||'/';
    if((p==='/'||p==='/home')&&document.querySelector('a[href*="deauthenticate"],form[action*="deauthenticate"]')){ location.href='/controllers/clx/pending'; }
  }
  [800,2000,4000].forEach(function(t){ setTimeout(go,t); });
})();"#;
    let url = tauri::Url::parse(target).map_err(|e| e.to_string())?;
    WebviewWindowBuilder::new(&app, "nattrak-site", WebviewUrl::External(url))
        .title("natTrak (vNAAATS)")
        .inner_size(1100.0, 850.0)
        .initialization_script(script)
        .on_page_load(|w, payload| {
            let _ = w;
            nat_mark(payload.url());
        })
        .build()
        .map(|_| ())
        .map_err(|e| e.to_string())
}

#[derive(Serialize)]
struct AppUpdate {
    version: String,
    notes: String,
}

/// Is there a newer version of this app? (Signed update files from the project's own release; the signature is checked against the key built in.)
#[tauri::command]
async fn app_update_check(window: WebviewWindow, app: tauri::AppHandle) -> Result<Option<AppUpdate>, String> {
    check_origin(&window)?;
    if DEVELOPER {
        return Ok(None);            // FDD Developer never offers the normal app's updates (they would replace it with the normal app)
    }
    use tauri_plugin_updater::UpdaterExt;
    let up = app.updater().map_err(|e| e.to_string())?.check().await.map_err(|e| e.to_string())?;
    Ok(up.map(|u| AppUpdate { version: u.version.clone(), notes: u.body.clone().unwrap_or_default() }))
}

/// Download and install the newer version, then start the app again. Only runs when the controller pressed Update.
#[tauri::command]
async fn app_update_install(window: WebviewWindow, app: tauri::AppHandle) -> Result<(), String> {
    check_origin(&window)?;
    if DEVELOPER {
        return Err("FDD Developer does not update itself: install the newer build by hand".into());
    }
    use tauri_plugin_updater::UpdaterExt;
    let up = app.updater().map_err(|e| e.to_string())?.check().await.map_err(|e| e.to_string())?.ok_or("there is no newer version")?;
    up.download_and_install(|_, _| {}, || {}).await.map_err(|e| e.to_string())?;
    app.restart();
}

/// Open one of our own pages (a part of the display) in a separate window that can be dragged to another screen.
#[tauri::command]
async fn open_popout(window: WebviewWindow, app: tauri::AppHandle, which: String, width: f64, height: f64) -> Result<(), String> {
    check_origin(&window)?;
    if !["cpdlc", "audio"].contains(&which.as_str()) {
        return Err("unknown window".into());
    }
    let label = format!("pop-{}", which);
    if let Some(w) = app.get_webview_window(&label) {
        let _ = w.set_focus();
        return Ok(());
    }
    let url = tauri::Url::parse(&format!("{}/fdd/popout?w={}", SITE, which)).map_err(|e| e.to_string())?;
    WebviewWindowBuilder::new(&app, &label, WebviewUrl::External(url))
        .title("vNAAATS")
        .inner_size(width.clamp(300.0, 1600.0), height.clamp(300.0, 1400.0))
        .build()
        .map(|_| ())
        .map_err(|e| e.to_string())
}

// The saved sign-in lives in the Windows Credential Manager (where Windows keeps its own saved passwords), never in a plain file.
#[derive(Serialize, Deserialize)]
struct Login {
    name: String,
    password: String,
}

fn cred_entry() -> Result<keyring::Entry, String> {
    keyring::Entry::new("vNAAATS", "flight-data-display").map_err(|e| e.to_string())
}

#[tauri::command]
async fn cred_get(window: WebviewWindow) -> Result<Option<Login>, String> {
    check_origin(&window)?;
    match cred_entry()?.get_password() {
        Ok(text) => Ok(serde_json::from_str(&text).ok()),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => Err(e.to_string()),
    }
}

#[tauri::command]
async fn cred_save(window: WebviewWindow, name: String, password: String) -> Result<(), String> {
    check_origin(&window)?;
    if name.trim().is_empty() || password.is_empty() || name.len() > 100 || password.len() > 200 {
        return Err("nothing to save".into());
    }
    let text = serde_json::to_string(&Login { name: name.trim().to_string(), password }).map_err(|e| e.to_string())?;
    cred_entry()?.set_password(&text).map_err(|e| e.to_string())
}

#[tauri::command]
async fn cred_forget(window: WebviewWindow) -> Result<(), String> {
    check_origin(&window)?;
    match cred_entry()?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(e) => Err(e.to_string()),
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            if DEVELOPER {
                // The window is not made from the config (it says create: false) so that the first-run setup screen can be marked as done
                // before the page loads: the display then opens straight away.
                let cfg = app.config().app.windows.first().cloned().ok_or("no window in the config")?;
                WebviewWindowBuilder::from_config(app.handle(), &cfg)?
                    .initialization_script("try{localStorage.setItem('vnaaats.appSetupDone','1');sessionStorage.setItem('vnaaats.appSetupSeen','1');}catch(e){}")
                    .build()?;
                return Ok(());
            }
            if cfg!(not(windows)) {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.set_title("FDD for Mac");
                }
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            // Closing the main window asks first: the server vacates the position 3 minutes after the display goes quiet
            if window.label() == "main" {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    let w = window.clone();
                    window.app_handle().dialog()
                        .message("Are you sure you want to quit?\n\nYour position will be vacated within 3 minutes if you do not reopen FDD and sign back in. After 3 minutes you are signed out of FDD and CPDLC, unless another controller has taken over or the position was handed off.")
                        .title(if DEVELOPER { "Quit FDD Developer?" } else if cfg!(windows) { "Quit FDD for Windows?" } else { "Quit FDD for Mac?" })
                        .buttons(MessageDialogButtons::OkCancelCustom("Quit".to_string(), "Stay".to_string()))
                        .show(move |quit| { if quit { let _ = w.destroy(); } });
                }
            }
        })
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![quit_app, status, pick_folder, update_plugin, update_sector, refresh_cfg, save_key, save_contact_key, profile_get, profile_save, oceanic_status, oceanic_install, presence_set, presence_clear, pick_exe, launch, open_url, cred_get, cred_save, cred_forget, open_nattrak, nattrak_open, nattrak_signed_in, open_popout, app_update_check, app_update_install])
        .run(tauri::generate_context!())
        .expect("the vNAAATS app could not start");
}
