#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod project;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Manager, State, WebviewWindow};

struct Startup {
    smoke: bool,
    project: bool,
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

fn stop_sidecar(app: &AppHandle) -> bool {
    let guard = app.state::<project::Session>().0.lock().ok().and_then(|mut slot| slot.take());
    // Don't hold the state lock during shutdown. Only a verified process exit
    // authorizes a replacement authoring context.
    guard.map(|mut child|child.shutdown()).unwrap_or(false)
}

fn destroy_attempt(app:&AppHandle,attempt:&project::Attempt)->bool{
    if let Some(window)=app.get_webview_window(attempt.label) {
        if window.destroy().is_err(){return false}
        let deadline=Instant::now()+Duration::from_secs(5);
        while Instant::now()<deadline {
            if attempt.destroyed.load(Ordering::Acquire) && app.get_webview_window(attempt.label).is_none(){return true}
            std::thread::sleep(Duration::from_millis(25));
        }
        return false
    }
    true
}

fn start_project(app: AppHandle, smoke: bool, expected_status: Option<&'static str>, expect_dom_retry:bool) {
    let mut old_port=None;
    for project_only in [false,true] {
        let attempt=project::Attempt::new(project_only);
        let expected=if project_only {Some("project_requested")} else {expected_status};
        let (stage,error)=match project::start(app.clone(),smoke,expected,attempt.clone(),project_only,old_port){
            Ok(())=>{
                let deadline=Instant::now()+Duration::from_secs(20);
                let mut shown=false;
                loop {
                    if attempt.destroyed.load(Ordering::Acquire)&&!attempt.ready(){
                        break (6,"项目窗口在就绪前关闭".to_owned())
                    }
                    match app.state::<project::Session>().running() {
                        None=>return, // Normal application shutdown.
                        Some(false)=>break (7,"项目服务已退出".to_owned()),
                        Some(true)=>{}
                    }
                    if attempt.ready()&&!shown {
                        if smoke {
                            // The DOM-failure fixture must really fail its first
                            // attempt, then mount the second ordinary project.
                            app.exit(if expect_dom_retry&&!project_only {9}else{0});
                            return
                        }
                        if let Some(window)=app.get_webview_window(attempt.label){
                            if window.show().is_err(){break (6,"项目窗口无法显示".to_owned())}
                            shown=true;
                        }else{break (6,"项目窗口不存在".to_owned())}
                    }
                    if Instant::now()>=deadline&&!attempt.ready(){
                        // Atomic retirement arbitrates a marker racing timeout.
                        if attempt.retire(){break (8,"页面未确认加载完成".to_owned())}
                    }
                    std::thread::sleep(Duration::from_millis(100));
                }
            }
            Err(error)=>error,
        };
        // After DOM confirmation the current document is authoritative even
        // if its service subsequently fails. Do not discard its draft projection.
        if attempt.ready(){
            if smoke {app.exit(stage);return}
            if let Some(window)=app.get_webview_window(attempt.label){
                let _=window.set_title("Zgy Workflow Studio · 本机服务已断开，请先保留未确认的编辑再重启");
                let _=window.show();
            }
            let _=stop_sidecar(&app);
            return
        }
        let _=attempt.retire();
        // A marker can race process failure, not just the timeout.
        if attempt.ready(){
            if let Some(window)=app.get_webview_window(attempt.label){
                let _=window.set_title("Zgy Workflow Studio · 本机服务已断开，请先保留未确认的编辑再重启");
                let _=window.show();
            }
            let _=stop_sidecar(&app);
            if smoke{app.exit(stage);}
            return
        }
        let destroyed=destroy_attempt(&app,&attempt);
        let reaped=stop_sidecar(&app);
        // Exactly one explicit recovery path for a verified snapshot which
        // failed before DOM readiness. Never retry other startup failures.
        if !project_only && attempt.signed.load(Ordering::Acquire) && matches!(stage,6|7|8)
            && (!smoke||(expect_dom_retry&&stage==8)) && destroyed && reaped {
            old_port=attempt.port.lock().ok().and_then(|port|*port);
            if old_port.is_some(){continue}
        }
        if smoke {app.exit(stage);return}
        // A failed launch must never silently present the offline preview as the user's project.
        if let Some(window)=app.get_webview_window("main") {
            let _=window.set_title(&format!("离线预览 0.1.28-dev · 项目打开失败：{error}"));
            let _=window.show();
        }
        return
    }
}

fn main() {
    let has = |flag: &str| std::env::args_os().any(|arg| arg == flag);
    let smoke = has("--smoke-test");
    let generic_smoke = has("--project-authoring-smoke");
    let signed_smoke = has("--project-authoring-signed-smoke");
    let fallback_smoke = has("--project-authoring-selection-unavailable-smoke");
    let dom_retry_smoke = has("--project-authoring-dom-fallback-smoke");
    if [generic_smoke,signed_smoke,fallback_smoke,dom_retry_smoke].iter().filter(|v|**v).count()>1 {
        std::process::exit(2);
    }
    let expected_status = if signed_smoke||dom_retry_smoke {Some("verified_snapshot")} else if fallback_smoke {
        Some("selection_unavailable")} else {None};
    let project_smoke = generic_smoke || signed_smoke || fallback_smoke || dom_retry_smoke;
    let project = project_smoke || has("--project-authoring");
    if project && smoke {
        std::process::exit(2);
    }

    let app = tauri::Builder::default()
        .manage(project::Session(Mutex::new(None)))
        .manage(Startup {
            smoke,
            project,
            ready: AtomicBool::new(false),
        })
        .invoke_handler(tauri::generate_handler![studio_ready])
        .setup(move |app| {
            let handle = app.handle().clone();
            if project {
                std::thread::spawn(move || start_project(handle, project_smoke, expected_status, dom_retry_smoke));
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
                let _=stop_sidecar(handle);
            }
        }),
        Err(error) => {
            eprintln!("Studio desktop startup failed: {error}");
            std::process::exit(1);
        }
    }
}
