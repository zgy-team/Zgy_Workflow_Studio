//! Isolated Windows CI executable, never the distributed Studio binary.
//! Unknown page state must keep the real WebView alive even when P4 arm succeeds.
#[path = "../src/project.rs"]
mod project;

use std::{
    sync::{
        atomic::{AtomicUsize, Ordering},
        mpsc::{sync_channel, Receiver, RecvTimeoutError},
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

// A successful Destroyed event removes its runtime listener table, which
// owns our one-shot notification sender. After Destroyed + window-map absence,
// both timeout (listener still retiring) and disconnection (already retired)
// mean no second notification; an actual queued notification is never allowed.
// The retention cases below keep their stricter timeout-only condition.
#[derive(Debug,Clone,Copy,PartialEq,Eq)]
enum CloseChannel {
    NoMessageWhileConnected,
    ListenerDisconnected,
    UnexpectedMessage,
}
fn observe_close_channel(receive:&Receiver<Instant>,timeout:Duration)->CloseChannel {
    match receive.recv_timeout(timeout) {
        Err(RecvTimeoutError::Timeout)=>CloseChannel::NoMessageWhileConnected,
        Err(RecvTimeoutError::Disconnected)=>CloseChannel::ListenerDisconnected,
        Ok(_)=>CloseChannel::UnexpectedMessage,
    }
}

#[derive(Debug,Clone,Copy)]
struct SuccessfulCloseEvidence {
    observed_in_time:bool,
    requests:usize,
    permits:usize,
    consumed:bool,
    same_document:bool,
    destroyed:bool,
    window_absent:bool,
    child_live:bool,
    before_deadline:bool,
    notifications:CloseChannel,
}
impl SuccessfulCloseEvidence {
    fn exact(&self)->bool{
        self.observed_in_time && self.requests==4 && self.permits==1
            && self.consumed && self.same_document && self.destroyed && self.window_absent
            && self.child_live && self.before_deadline
            && self.notifications!=CloseChannel::UnexpectedMessage
    }
}

#[cfg(test)]
mod close_lifecycle_tests {
    use super::*;
    fn exact(channel:CloseChannel)->SuccessfulCloseEvidence{
        SuccessfulCloseEvidence{observed_in_time:true,requests:4,permits:1,consumed:true,
            same_document:true,destroyed:true,window_absent:true,child_live:true,before_deadline:true,
            notifications:channel}
    }
    #[test]
    fn listener_can_disconnect_after_destroyed_without_duplicate_notification(){
        let (tx,rx)=sync_channel(1);
        tx.send(Instant::now()).unwrap();
        assert!(rx.try_recv().is_ok());
        drop(tx);
        let observed=observe_close_channel(&rx,Duration::ZERO);
        assert_eq!(observed,CloseChannel::ListenerDisconnected);
        assert!(exact(observed).exact());
        // Listener disconnection is never a substitute for actual Destroyed
        // or window removal.
        assert!(!SuccessfulCloseEvidence{destroyed:false,..exact(observed)}.exact());
        assert!(!SuccessfulCloseEvidence{window_absent:false,..exact(observed)}.exact());
    }
    #[test]
    fn listener_still_retiring_with_no_notification_is_not_a_duplicate(){
        let (_tx,rx)=sync_channel(1);
        let observed=observe_close_channel(&rx,Duration::ZERO);
        assert_eq!(observed,CloseChannel::NoMessageWhileConnected);
        assert!(exact(observed).exact());
    }
    #[test]
    fn duplicate_notification_is_rejected_even_if_sender_has_disconnected(){
        let (tx,rx)=sync_channel(1);
        tx.send(Instant::now()).unwrap();
        drop(tx);
        let observed=observe_close_channel(&rx,Duration::ZERO);
        assert_eq!(observed,CloseChannel::UnexpectedMessage);
        assert!(!exact(observed).exact());
    }
    #[test]
    fn channel_retirement_does_not_relax_other_independent_close_evidence(){
        for observed in [CloseChannel::NoMessageWhileConnected,CloseChannel::ListenerDisconnected] {
            let base=exact(observed);
            for e in [
                SuccessfulCloseEvidence{observed_in_time:false,..base},
                SuccessfulCloseEvidence{requests:5,..base},
                SuccessfulCloseEvidence{permits:0,..base},
                SuccessfulCloseEvidence{permits:2,..base},
                SuccessfulCloseEvidence{consumed:false,..base},
                SuccessfulCloseEvidence{same_document:false,..base},
                SuccessfulCloseEvidence{destroyed:false,..base},
                SuccessfulCloseEvidence{window_absent:false,..base},
                SuccessfulCloseEvidence{child_live:false,..base},
                SuccessfulCloseEvidence{before_deadline:false,..base},
            ] {assert!(!e.exact());}
        }
    }
}

fn probe(app: &AppHandle) -> Result<&'static str, &'static str> {
    use zgy_native_protocol::owner::{CloseAction,CloseStatus};
    let exe = std::env::current_exe().and_then(std::fs::canonicalize).map_err(|_| "no fixture executable")?;
    let root = exe.ancestors().nth(4).ok_or("no fixture root")?;
    let fixture=std::fs::read_to_string(root.join(".p4-owner-window-fixture")).map_err(|_|"missing isolated archive marker")?;
    let (checkpoint_mode,negative_mode,success_mode)=match fixture.as_str(){
        "isolated-ci"=>(false,false,false),
        "isolated-checkpoint"=>(true,false,false),
        "isolated-negative-checkpoint"=>(false,true,false),
        "isolated-successful-close"=>(true,false,true),
        _=>return Err("only enabled in the isolated archive"),
    };
    let attempt = project::Attempt::new(false);
    project::start_owner_fixture(app.clone(), attempt.clone())
        .map_err(|_| "isolated project startup failed")?;
    wait_for(|| attempt.ready(), Instant::now() + Duration::from_secs(25))?;
    let window = app.get_webview_window(attempt.label).ok_or("missing project window")?;
    let (send, receive) = sync_channel(1);
    let requests = Arc::new(AtomicUsize::new(0));
    let observed = requests.clone();
    let permitted = Arc::new(AtomicUsize::new(0));
    let observed_permitted = permitted.clone();
    let close_attempt = attempt.clone();
    let close_app = app.clone();
    // This listener belongs to this actual window, not to a global label match
    // or to a WebView message. No waiting on the UI thread.
    window.on_window_event(move |event| {
        if let WindowEvent::CloseRequested { api, .. } = event {
            let index=observed.fetch_add(1,Ordering::SeqCst);
            // The successful trial allows only the fourth real close event.
            // Do not wait for private IPC or a lock on the UI event loop.
            let grant=success_mode && index==3 && close_attempt.ready()
                && !close_attempt.destroyed.load(Ordering::Acquire)
                && close_app.state::<project::Session>().running_fixture_now()
                && close_attempt.checkpoint.try_lock().ok().is_some_and(|mut c|
                    c.as_mut().is_some_and(|c|c.consume()));
            if grant{
                observed_permitted.fetch_add(1,Ordering::SeqCst);
                // Default WindowEvent handling closes this very window.
                // No destroy(), forced exit, or command from the page.
            }else{
                api.prevent_close();
            }
            if index==0 {let _=send.try_send(Instant::now());}
        }
    });
    window.show().map_err(|_| "window unavailable")?;
    window.close().map_err(|_| "close request failed")?;
    let started = receive.recv_timeout(Duration::from_secs(5)).map_err(|_| "no native close request")?;
    let deadline = started + Duration::from_secs(if checkpoint_mode||negative_mode {25} else {10});
    // A second request before the owner has even armed cannot create another intent.
    window.close().map_err(|_| "second close request failed")?;
    wait_for(|| requests.load(Ordering::SeqCst) == 2, deadline)?;
    let mut random = [0u8; 16];
    getrandom::fill(&mut random).map_err(|_| "could not create native challenge")?;
    let close_id = random.iter().map(|b| format!("{b:02x}")).collect::<String>();
    let marker=if negative_mode {
        let port=attempt.port.lock().map_err(|_|"port unavailable")?.ok_or("port unknown")?;
        let home=format!("http://127.0.0.1:{port}/");
        // Runtime of the deliberately expired challenge is independent of the
        // outer fixture liveness deadline and never extends an owner command.
        let expiry=started+Duration::from_secs(10);
        let retained=||window.url().ok().is_some_and(|u|u.as_str()==home)
            && !attempt.destroyed.load(Ordering::Acquire) && Instant::now()<deadline
            && app.get_webview_window(attempt.label).is_some()
            && app.state::<project::Session>().running()==Some(true)
            && attempt.checkpoint.lock().ok().is_some_and(|c|c.as_ref().is_none_or(|c|c.same_document()));
        if !retained(){return Err("negative fixture lost its current page")}
        *attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?=Some(project::FixtureCheckpoint::new(close_id.clone(),expiry));
        window.eval(format!(r#"(()=>{{if(window.top===window&&location.href==={home:?})window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT__?.({close_id:?},'negative')}})()"#))
            .map_err(|_|"negative challenge unavailable")?;
        wait_for(||attempt.checkpoint.lock().ok().is_some_and(|c|c.as_ref().is_some_and(|c|c.wrong_count()==1)),expiry)?;
        let wrong_pair=attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?.as_ref()
            .and_then(|c|c.wrong_observation()).ok_or("wrong challenge observation absent")?;
        if !retained() || attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?.as_ref()
            .and_then(|c|c.result()).is_some(){return Err("wrong challenge was accepted")}
        window.close().map_err(|_|"close after wrong challenge failed")?;
        wait_for(||requests.load(Ordering::SeqCst)==3,expiry)?;
        // Deliberately request the held, exact candidate only after the
        // challenge expires. Its navigation is real; timeout is not simulated.
        wait_for(||Instant::now()>=expiry,deadline)?;
        if !retained(){return Err("page lost during challenge expiry")}
        window.eval(format!(r#"(()=>{{if(window.top===window&&location.href==={home:?})window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT___LATE?.({close_id:?})}})()"#))
            .map_err(|_|"late challenge unavailable")?;
        wait_for(||attempt.checkpoint.lock().ok().is_some_and(|c|c.as_ref().is_some_and(|c|c.expired_observation().is_some())),deadline)?;
        {
            let c=attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?;
            let c=c.as_ref().ok_or("negative state disappeared")?;
            if c.valid()||c.result().is_some()||c.expired_observation()!=Some(wrong_pair.clone())||c.wrong_count()!=1 {
                return Err("late or wrong challenge accepted")
            }
        }
        // A test-only read-only probe, with the outer fixture deadline, checks
        // that the private owner never armed this challenge. Do not prepare,
        // cancel, unfreeze, or treat an expired observation as current proof.
        let owner=app.state::<project::Session>();
        if owner.checkpoint_fixture(CloseAction::Status,close_id.clone(),wrong_pair.1,deadline)?!=CloseStatus::Blocked
            || !retained(){return Err("rejected challenge acquired owner authority")}
        "P4_WINDOW_WRONG_EXPIRED_HELD"
    }else if checkpoint_mode {
        let port=attempt.port.lock().map_err(|_|"port unavailable")?.ok_or("port unknown")?;
        let home=format!("http://127.0.0.1:{port}/");
        // Narrow test-only challenge: our current window's known homepage,
        // not a route, token, command argument, or production page context.
        let current=||window.url().ok().is_some_and(|u|u.as_str()==home)
            && !attempt.destroyed.load(Ordering::Acquire)
            && Instant::now()<deadline && app.get_webview_window(attempt.label).is_some()
            && attempt.checkpoint.lock().ok().is_some_and(|c|c.as_ref().is_none_or(|c|c.valid()));
        if !current(){return Err("current page unknown")}
        *attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?=Some(project::FixtureCheckpoint::new(close_id.clone(),deadline));
        window.eval(format!(r#"(()=>{{if(window.top===window&&location.href==={home:?})window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT__?.({close_id:?})}})()"#))
            .map_err(|_|"test challenge unavailable")?;
        wait_for(|| attempt.checkpoint.lock().ok().and_then(|c|c.as_ref().and_then(|c|c.result())).is_some(),deadline)?;
        let (_,revision)=attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?.as_ref()
            .and_then(|c|c.result()).ok_or("page checkpoint unknown")?;
        // No arm if the actual page is missing/unknown/late. Proof from the
        // page alone cannot seal or even enable destroying the window.
        if !current(){return Err("page changed or challenge expired")}
        let owner=app.state::<project::Session>();
        owner.arm_fixture(close_id.clone(),deadline)?;
        let call=|action|owner.checkpoint_fixture(action,close_id.clone(),revision.clone(),deadline);
        if !current(){return Err("challenge expired before prepare")}
        if call(CloseAction::Prepare)?!=CloseStatus::Sealed||!current(){return Err("prepare not sealed")}
        if call(CloseAction::Status)?!=CloseStatus::Sealed||!current(){return Err("checkpoint unknown")}
        window.close().map_err(|_| "close while sealed failed")?;
        wait_for(|| requests.load(Ordering::SeqCst) == 3, deadline)?;
        if !current() { return Err("sealed window unexpectedly replaced") }
        if success_mode {
            let mut fresh=[0u8;16];
            getrandom::fill(&mut fresh).map_err(|_|"could not create final page challenge")?;
            let confirmation=fresh.iter().map(|b|format!("{b:02x}")).collect::<String>();
            if !attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?.as_mut()
                .is_some_and(|c|c.expect_confirmation(confirmation.clone())){
                return Err("could not establish independent page confirmation")
            }
            window.eval(format!(r#"(()=>{{if(window.top===window&&location.href==={home:?})window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT___CONFIRM?.({close_id:?},{confirmation:?})}})()"#))
                .map_err(|_|"final page challenge unavailable")?;
            wait_for(||attempt.checkpoint.lock().ok().is_some_and(|c|c.as_ref().is_some_and(|c|c.confirmed())),deadline)?;
            if !current(){return Err("final page proof not current")}
            // The page cannot grant a permit. Re-read private exact sealed
            // status after this new frozen/zero-pending page confirmation.
            owner.permit_fixture_close(&attempt,&close_id,&revision,deadline)?;
            if !current(){return Err("final fixture close lost current document")}
            // This is a normal native close request; the one-shot listener
            // decides synchronously whether to prevent or allow it.
            window.close().map_err(|_|"authorized fixture close request failed")?;
            let observed_in_time=wait_for(|| permitted.load(Ordering::Acquire)==1
                && attempt.destroyed.load(Ordering::Acquire)
                && app.get_webview_window(attempt.label).is_none(),deadline).is_ok();
            // The Destroyed handler runs before the runtime discards this
            // window's callbacks. The sender may disappear during that
            // interval; distinguish disconnection from a queued duplicate.
            let notifications=observe_close_channel(&receive,
                if observed_in_time {Duration::from_millis(50)} else {Duration::ZERO});
            let (consumed,same_document)=attempt.checkpoint.lock().ok().and_then(|c|
                c.as_ref().map(|c|(c.consumed(),c.same_document()))).unwrap_or((false,false));
            let evidence=SuccessfulCloseEvidence {
                observed_in_time,requests:requests.load(Ordering::SeqCst),permits:permitted.load(Ordering::Acquire),
                consumed,same_document,destroyed:attempt.destroyed.load(Ordering::Acquire),
                window_absent:app.get_webview_window(attempt.label).is_none(),
                child_live:owner.running_fixture_now(),before_deadline:Instant::now()<deadline,
                notifications,
            };
            // Only booleans/counts/channel lifecycle; no path, origin, token,
            // nonce, close id, revision, sidecar packet or graph contents.
            eprintln!("P4 successful native close evidence: {evidence:?}");
            if !evidence.exact(){return Err("successful native close proof not exact")}
            // No implicit auto-exit from the Destroyed observer. Require
            // our owned sidecar to terminate normally on the private EOF.
            let child=owner.0.lock().map_err(|_|"fixture session poisoned")?.take();
            if !child.is_some_and(|mut guard|guard.shutdown_fixture_gracefully(deadline)){
                return Err("authorized fixture child did not exit gracefully")
            }
            return Ok("P4_WINDOW_EXACT_DESTROYED");
        }
        if call(CloseAction::Cancel)?!=CloseStatus::Released||!current(){return Err("release not confirmed")}
        if call(CloseAction::Status)?!=CloseStatus::Released||!current(){return Err("released checkpoint unknown")}
        attempt.checkpoint.lock().map_err(|_|"fixture state unavailable")?.as_mut().ok_or("checkpoint absent")?.expect_release();
        window.eval(format!(r#"(()=>{{if(window.top===window&&location.href==={home:?})window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT___RELEASE?.({close_id:?})}})()"#))
            .map_err(|_|"page release unavailable")?;
        wait_for(||attempt.checkpoint.lock().ok().is_some_and(|c|c.as_ref().is_some_and(|c|c.released())),deadline)?;
        if !current(){return Err("page release expired")}
        "P4_WINDOW_CHECKPOINT_RELEASED"
    }else{
        app.state::<project::Session>().arm_fixture(close_id,deadline)?;
        // Armed is not sealed, and unknown page remains retained.
        "P4_WINDOW_HELD"
    };
    // Neither known nor unknown proof can authorize destruction in this trial.
    window.close().map_err(|_| "final close request failed")?;
    wait_for(|| requests.load(Ordering::SeqCst) == if checkpoint_mode||negative_mode {4} else {3}, deadline)?;
    if !matches!(receive.recv_timeout(Duration::from_millis(100)), Err(RecvTimeoutError::Timeout))
        || permitted.load(Ordering::Acquire)!=0
        || Instant::now() >= deadline || attempt.destroyed.load(Ordering::Acquire)
        || app.get_webview_window(attempt.label).is_none()
        || app.state::<project::Session>().running() != Some(true)
        || ((checkpoint_mode||negative_mode) &&
            !attempt.checkpoint.lock().ok().is_some_and(|c|c.as_ref().is_some_and(|c|c.same_document())))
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
    Ok(marker)
}

fn main() {
    let app = tauri::Builder::default()
        .manage(project::Session(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();
            thread::spawn(move || {
                match probe(&handle) {
                    Ok(marker) => {
                        // CI requires this marker AND success, so an early 0 exit from
                        // window destruction cannot count as success.
                        println!("{marker}");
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
        if let tauri::RunEvent::ExitRequested { code, .. } = &event {
            eprintln!("P4 fixture exit requested: explicit={}",code.is_some());
        }
        if matches!(event, tauri::RunEvent::Exit) {
            let child = app.state::<project::Session>().0.lock().ok().and_then(|mut s| s.take());
            eprintln!("P4 fixture exit cleanup: owned_child_remaining={}",child.is_some());
            if let Some(mut child) = child {
                let _ = child.shutdown(); // fixture teardown only
            }
        }
    });
}
