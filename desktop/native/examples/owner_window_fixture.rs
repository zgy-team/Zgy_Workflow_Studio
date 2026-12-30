//! Isolated Windows CI executable, never the distributed Studio binary.
//! Unknown page state must keep the real WebView alive even when P4 arm succeeds.
#[path = "../src/project.rs"]
mod project;

use std::{
    sync::{
        atomic::{AtomicUsize, Ordering},
        mpsc::{sync_channel, RecvTimeoutError},
        Arc, Mutex,
    },
    thread,
    time::{Duration, Instant},
};
use tauri::{AppHandle, Manager, WindowEvent};

fn wait_for(test: impl Fn() -> bool, deadline: Instant) -> Result<(), &'static str> {
    while Instant::now() < deadline {
        if test() {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(10));
    }
    Err("fixture deadline elapsed")
}

fn probe(app: &AppHandle) -> Result<(), &'static str> {
    let exe = std::env::current_exe().and_then(std::fs::canonicalize).map_err(|_| "no fixture executable")?;
    let root = exe.ancestors().nth(4).ok_or("no fixture root")?;
    if std::fs::read_to_string(root.join(".p4-owner-window-fixture")).ok().as_deref() != Some("isolated-ci") {
        return Err("only enabled in the isolated archive");
    }
    let attempt = project::Attempt::new(false);
    project::start_owner_fixture(app.clone(), attempt.clone())
        .map_err(|_| "isolated project startup failed")?;
    wait_for(|| attempt.ready(), Instant::now() + Duration::from_secs(25))?;
    let window = app.get_webview_window(attempt.label).ok_or("missing project window")?;
    let (send, receive) = sync_channel(1);
    let requests = Arc::new(AtomicUsize::new(0));
    let observed = requests.clone();
    // This listener belongs to this actual window, not to a global label match
    // or to a WebView message. No waiting on the UI thread.
    window.on_window_event(move |event| {
        if let WindowEvent::CloseRequested { api, .. } = event {
            api.prevent_close();
            if observed.fetch_add(1, Ordering::SeqCst) == 0 {
                let _ = send.try_send(Instant::now());
            }
        }
    });
    window.show().map_err(|_| "window unavailable")?;
    window.close().map_err(|_| "close request failed")?;
    let started = receive.recv_timeout(Duration::from_secs(5)).map_err(|_| "no native close request")?;
    let deadline = started + Duration::from_secs(10);
    // A second request before the owner has even armed cannot create another intent.
    window.close().map_err(|_| "second close request failed")?;
    wait_for(|| requests.load(Ordering::SeqCst) == 2, deadline)?;
    let mut random = [0u8; 16];
    getrandom::fill(&mut random).map_err(|_| "could not create native challenge")?;
    let close_id = random.iter().map(|b| format!("{b:02x}")).collect::<String>();
    app.state::<project::Session>().arm_fixture(close_id)?;
    // Armed is not sealed. There is no trusted drain/checkpoint in this fixture.
    // Even a subsequent user close must not discard this unknown document.
    window.close().map_err(|_| "final close request failed")?;
    wait_for(|| requests.load(Ordering::SeqCst) == 3, deadline)?;
    if !matches!(receive.recv_timeout(Duration::from_millis(100)), Err(RecvTimeoutError::Timeout))
        || Instant::now() >= deadline || attempt.destroyed.load(Ordering::Acquire)
        || app.get_webview_window(attempt.label).is_none()
        || app.state::<project::Session>().running() != Some(true)
    {
        return Err("unknown page was not retained, or intent was replayed");
    }
    // Teardown, not permission to destroy the document. Prove our privately
    // owned child has actually exited before printing the CI success marker.
    let state = app.state::<project::Session>();
    let child = state.0.lock().map_err(|_| "session poisoned")?.take();
    if !child.is_some_and(|mut guard| guard.shutdown()) {
        return Err("fixture sidecar did not exit");
    }
    Ok(())
}

fn main() {
    let app = tauri::Builder::default()
        .manage(project::Session(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();
            thread::spawn(move || {
                match probe(&handle) {
                    Ok(()) => {
                        // CI requires this marker AND success, so an early 0 exit from
                        // window destruction cannot count as success.
                        println!("P4_WINDOW_HELD");
                        handle.exit(0);
                    }
                    Err(reason) => {
                        eprintln!("P4 window fixture: {reason}");
                        handle.exit(1);
                    }
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("isolated owner-window context");
    app.run(|app, event| {
        if matches!(event, tauri::RunEvent::Exit) {
            let child = app.state::<project::Session>().0.lock().ok().and_then(|mut s| s.take());
            if let Some(mut child) = child {
                let _ = child.shutdown(); // fixture teardown only
            }
        }
    });
}
