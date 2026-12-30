#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod project;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Manager, State, WebviewWindow};

struct Startup {
    smoke: bool,
    project: bool,
    project_ready: AtomicBool,
    fallback: AtomicBool,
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
        || product_version != "0.1.28-dev"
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
    } else if !startup.project {
        window.show().map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn stop_sidecar(app: &AppHandle) {
    let guard = app.state::<project::Session>().0.lock().ok().and_then(|mut slot| slot.take());
    drop(guard); // Don't hold the state lock during the shutdown grace period.
}

fn start_project(app: AppHandle, smoke: bool, expected_status: Option<&'static str>) {
    let (stage,error) = match project::start(app.clone(), smoke, expected_status) {
        Ok(()) => {
            let deadline = Instant::now() + Duration::from_secs(20);
            loop {
                match app.state::<project::Session>().running() {
                    None => return, // Normal application shutdown.
                    Some(false) => break (7,"项目服务已退出".to_owned()),
                    Some(true) => {}
                }
                if Instant::now() >= deadline && !app.state::<Startup>().project_ready.load(Ordering::Acquire) {
                    break (8,"页面未确认加载完成".to_owned());
                }
                std::thread::sleep(Duration::from_millis(400));
            }
        }
        Err(error) => error,
    };
    if smoke {
        app.exit(stage);
        return;
    }
    // After a real project has rendered, a verifier/sidecar failure must not
    // silently destroy its live draft projection or in-memory recovery evidence.
    // The service is reaped, but the existing document remains available for
    // inspection/export and its requests fail normally. No automatic restart.
    if stage == 7 && app.state::<Startup>().project_ready.load(Ordering::Acquire) {
        if let Some(window) = app.get_webview_window("project-authoring") {
            let _ = window.set_title("Zgy Workflow Studio · 本机服务已断开，请先保留未确认的编辑再重启");
        }
        stop_sidecar(&app);
        return;
    }
    // A failed launch must never silently present the offline preview as the user's project.
    app.state::<Startup>().fallback.store(true, Ordering::Release);
    if let Some(window) = app.get_webview_window("project-authoring") {
        let _ = window.destroy();
    }
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.set_title(&format!("离线预览 0.1.28-dev · 项目打开失败：{error}"));
        let _ = window.show();
    }
    stop_sidecar(&app);
}

fn main() {
    let has = |flag: &str| std::env::args_os().any(|arg| arg == flag);
    let smoke = has("--smoke-test");
    let generic_smoke = has("--project-authoring-smoke");
    let signed_smoke = has("--project-authoring-signed-smoke");
    let fallback_smoke = has("--project-authoring-selection-unavailable-smoke");
    if [generic_smoke,signed_smoke,fallback_smoke].iter().filter(|v|**v).count()>1 {
        std::process::exit(2);
    }
    let expected_status = if signed_smoke {Some("verified_snapshot")} else if fallback_smoke {
        Some("selection_unavailable")} else {None};
    let project_smoke = generic_smoke || signed_smoke || fallback_smoke;
    let project = project_smoke || has("--project-authoring");
    if project && smoke {
        std::process::exit(2);
    }

    let app = tauri::Builder::default()
        .manage(project::Session(Mutex::new(None)))
        .manage(Startup {
            smoke,
            project,
            project_ready: AtomicBool::new(false),
            fallback: AtomicBool::new(false),
            ready: AtomicBool::new(false),
        })
        .invoke_handler(tauri::generate_handler![studio_ready])
        .setup(move |app| {
            let handle = app.handle().clone();
            if project {
                std::thread::spawn(move || start_project(handle, project_smoke, expected_status));
            } else {
                // Embedded graph rendering is required; smoke never starts Python or a DCC.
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
            }
            Ok(())
        })
        .build(tauri::generate_context!());

    match app {
        Ok(app) => app.run(|handle, event| {
            if matches!(event, tauri::RunEvent::Exit) {
                stop_sidecar(handle);
            }
        }),
        Err(error) => {
            eprintln!("Studio desktop startup failed: {error}");
            std::process::exit(1);
        }
    }
}
