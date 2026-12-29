#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;
use tauri::{AppHandle, Manager, State, WebviewWindow};

struct Startup {
    smoke: bool,
    ready: AtomicBool,
}

#[tauri::command]
fn studio_ready(
    app: AppHandle,
    window: WebviewWindow,
    startup: State<'_, Startup>,
    product_version: String,
    kit_version: String,
    nodes: u32,
    edges: u32,
) -> Result<(), String> {
    if window.label() != "main"
        || product_version != env!("CARGO_PKG_VERSION")
        || kit_version != "1.13.5"
        || nodes != 4
        || edges != 5
    {
        return Err("Unexpected initial graph or mismatched embedded frontend".into());
    }
    if startup.ready.swap(true, Ordering::AcqRel) {
        return Ok(());
    }
    if startup.smoke {
        app.exit(0);
    } else {
        window.show().map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn main() {
    let smoke = std::env::args().any(|arg| arg == "--smoke-test");
    let result = tauri::Builder::default()
        .manage(Startup { smoke, ready: AtomicBool::new(false) })
        .invoke_handler(tauri::generate_handler![studio_ready])
        .setup(move |app| {
            let handle = app.handle().clone();
            // The hidden window must actually render its bundled graph and report
            // readiness before smoke mode succeeds. No Python/DCC or HTTP server.
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_secs(20));
                if !handle.state::<Startup>().ready.load(Ordering::Acquire) {
                    if smoke {
                        handle.exit(3);
                    } else if let Some(window) = handle.get_webview_window("main") {
                        let _ = window.show();
                        let _ = window.set_title("Zgy Workflow Studio - startup incomplete");
                    }
                }
            });
            Ok(())
        })
        .run(tauri::generate_context!());
    if let Err(error) = result {
        eprintln!("Studio desktop startup failed: {error}");
        std::process::exit(1);
    }
}
