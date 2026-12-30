//! Explicit source-built developer workflow, not the distributed launcher.
#[path="../src/project.rs"]
mod project;

use project::{DevCloseState,DevPageResult};
use std::{sync::{Arc,Mutex,atomic::{AtomicBool,AtomicUsize,Ordering},mpsc::sync_channel},thread,time::{Duration,Instant}};
use tauri::{AppHandle,Manager,WebviewWindow,WindowEvent};
use zgy_native_protocol::owner::{CloseAction,CloseStatus};

const BASE_TITLE:&str="Zgy Workflow Studio · 开发者安全关闭";
fn fresh_id()->Result<String,&'static str>{
    let mut bytes=[0;16];getrandom::fill(&mut bytes).map_err(|_|"无法生成关闭挑战")?;
    Ok(bytes.iter().map(|b|format!("{b:02x}")).collect())
}
fn until<T>(deadline:Instant,mut read:impl FnMut()->Option<T>)->Option<T>{
    while Instant::now()<deadline {
        if let Some(v)=read(){return Some(v)}
        thread::sleep(Duration::from_millis(15));
    }
    None
}
fn fixed_eval(window:&WebviewWindow,home:&str,expression:String)->bool{
    // expression is created only by the fixed native calls below, with
    // random hex ID arguments; no user/page/path/URL-provided code.
    window.eval(format!(r#"(()=>{{if(window.top===window&&location.href==={home:?}){{{expression}}}}})()"#)).is_ok()
}
fn release_page(window:&WebviewWindow,attempt:&project::Attempt,home:&str,id:&str,deadline:Instant)->bool{
    let marked=attempt.dev_close.lock().ok().is_some_and(|mut state|{
        if let Some(c)=state.as_mut(){c.expect_release();true}else{false}
    });
    marked&&fixed_eval(window,home,format!("window.__STUDIO_DEV_OWNER_CLOSE__?.release({id:?})"))
        && until(deadline,||attempt.dev_close.lock().ok().and_then(|c|c.as_ref().filter(|c|c.released()).map(|_|()))).is_some()
}
enum Outcome { Blocked(bool), Closed, CleanupFailed, Uncertain }
fn request_close(app:&AppHandle,window:&WebviewWindow,attempt:&project::Attempt,home:&str,started:Instant)->Outcome{
    let deadline=started+Duration::from_secs(25);
    let recover_deadline=deadline+Duration::from_secs(5); // unarmed page release only
    let current=||!attempt.destroyed.load(Ordering::Acquire)&&window.url().ok().is_some_and(|u|u.as_str()==home)
        && app.get_webview_window(attempt.label).is_some()&&app.state::<project::Session>().running()==Some(true)
        && Instant::now()<deadline&&attempt.dev_close.lock().ok().is_some_and(|c|c.as_ref().is_some_and(|c|c.valid()));
    let Ok(id)=fresh_id() else{return Outcome::Uncertain};
    if let Ok(mut c)=attempt.dev_close.lock(){*c=Some(DevCloseState::new(id.clone(),deadline));}else{return Outcome::Uncertain}
    if !current()||!fixed_eval(window,home,format!("window.__STUDIO_DEV_OWNER_CLOSE__?.begin({id:?})")){return Outcome::Uncertain}
    let response=until(deadline,||attempt.dev_close.lock().ok().and_then(|c|c.as_ref().and_then(|c|c.page_result())));
    let (workspace,revision)=match response{
        Some(DevPageResult::Blocked(reason))=>return Outcome::Blocked(reason=="drafts"), // page never frozen, or has self released before arm
        Some(DevPageResult::Checkpoint(w,r))=>(w,r),
        None=>return if release_page(window,attempt,home,&id,recover_deadline){Outcome::Blocked(false)}else{Outcome::Uncertain},
    };
    // No owner operation has been sent yet. Only this case may release
    // without explicit backend cancellation.
    if !current(){return if release_page(window,attempt,home,&id,recover_deadline){Outcome::Blocked(false)}else{Outcome::Uncertain}}
    let owner=app.state::<project::Session>();
    let call=|action|owner.dev_checkpoint(action,&id,&workspace,&revision,deadline);
    // After attempting arm, even an unknown transport result may be an
    // accepted owner operation. Never thaw based on page evidence alone.
    let accepted=owner.arm_fixture(id.clone(),deadline).is_ok()&&current();
    let sealed=accepted&&call(CloseAction::Prepare)==Ok(CloseStatus::Sealed)
        &&current()&&call(CloseAction::Status)==Ok(CloseStatus::Sealed)&&current();
    if sealed{
        if let Ok(confirm)=fresh_id(){
            let marked=attempt.dev_close.lock().ok().is_some_and(|mut c|c.as_mut().is_some_and(|c|c.expect_confirmation(confirm.clone())));
            if marked&&fixed_eval(window,home,format!("window.__STUDIO_DEV_OWNER_CLOSE__?.confirm({id:?},{confirm:?})"))
                && until(deadline,||attempt.dev_close.lock().ok().and_then(|c|c.as_ref().filter(|c|c.confirmed()).map(|_|()))).is_some()
                && current()&&call(CloseAction::Status)==Ok(CloseStatus::Sealed)&&current() {
                let granted=attempt.dev_close.lock().ok().is_some_and(|mut c|c.as_mut().is_some_and(|c|c.grant(&id,&workspace,&revision)));
                if granted&&current()&&window.close().is_ok(){
                    let destroyed=until(deadline,||{
                        (attempt.destroyed.load(Ordering::Acquire)&&app.get_webview_window(attempt.label).is_none()).then_some(())
                    }).is_some();
                    if destroyed&&attempt.dev_close.lock().ok().is_some_and(|c|c.as_ref().is_some_and(|c|c.consumed()))
                        && owner.running_fixture_now()&&Instant::now()<deadline{
                        if owner.finish_dev_gracefully(deadline){return Outcome::Closed}
                        return Outcome::CleanupFailed
                    }
                    // If permit may have been consumed or window destroyed,
                    // cannot resume editing or claim success. Keep any remaining
                    // window/process, report uncertainty.
                    return Outcome::Uncertain
                }
            }
        }
    }
    // Atomically revoke any unconsumed native permit before attempting
    // cancellation. If a native close might have consumed it, never thaw.
    if !attempt.dev_close.lock().ok().is_some_and(|mut c|c.as_mut().is_some_and(|c|c.revoke())){
        return Outcome::Uncertain
    }
    // Best effort exact cancellation while the original owner deadline and
    // current live broker are still valid. No fallback resend or guessed thaw.
    if current()&&call(CloseAction::Cancel)==Ok(CloseStatus::Released)
        &&call(CloseAction::Status)==Ok(CloseStatus::Released)&&release_page(window,attempt,home,&id,deadline){
        Outcome::Blocked(false)
    }else{Outcome::Uncertain}
}

fn dev_run(app:&AppHandle)->Result<(),&'static str>{
    // Supported source launcher verifies the local identity before passing
    // this fixed build ID. Not a secret or signature: it prevents accidental
    // direct launches and mixed checked/unchecked developer artifacts.
    let built=option_env!("STUDIO_DEV_BUILD_SOURCE_SHA256").filter(|v|v.len()==64&&v.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)));
    if built.is_none()||std::env::var("STUDIO_DEV_OWNER_RUN_SOURCE_SHA256").ok().as_deref()!=built{
        return Err("请先使用 StartDevOwner.cmd build/check/run 验证本地开发构建")
    }
    let exe=std::env::current_exe().and_then(std::fs::canonicalize).map_err(|_|"无法定位开发者程序")?;
    let root=exe.ancestors().nth(4).ok_or("无开发者项目")?;
    let opt_in=root.join(".p4-owner-dev");
    if !std::fs::symlink_metadata(&opt_in).ok().is_some_and(|m|m.is_file()&&m.len()==20)
        || std::fs::read(&opt_in).ok().as_deref()!=Some(b"developer-safe-close"){
        return Err("未显式开启开发者安全关闭")
    }
    let ci=cfg!(feature="owner-window-dev-ci")&&std::fs::read(root.join(".p4-owner-dev-ci")).ok().as_deref()==Some(b"isolated-ci");
    let attempt=project::Attempt::new(false);
    attempt.dev_ci.store(ci,Ordering::Release);
    project::start_owner_dev(app.clone(),attempt.clone()).map_err(|_|"开发者项目服务启动失败")?;
    let window=app.get_webview_window(attempt.label).ok_or("找不到开发者窗口")?;
    // Before readiness, close cannot bypass the native barrier.
    let busy=Arc::new(AtomicBool::new(true));let active=busy.clone();
    let (send,receive)=sync_channel::<Instant>(1);
    let event_attempt=attempt.clone();let event_app=app.clone();
    let denied=Arc::new(AtomicUsize::new(0));let denied_event=denied.clone();
    window.on_window_event(move|event|{
        if let WindowEvent::CloseRequested{api,..}=event{
            let grant=event_attempt.ready()&&!event_attempt.destroyed.load(Ordering::Acquire)
                &&event_app.state::<project::Session>().running_fixture_now()
                &&event_attempt.dev_close.try_lock().ok().is_some_and(|mut c|c.as_mut().is_some_and(|c|c.consume()));
            if grant{return}
            api.prevent_close();denied_event.fetch_add(1,Ordering::Relaxed);
            if event_attempt.ready()&&active.compare_exchange(false,true,Ordering::AcqRel,Ordering::Acquire).is_ok()
                &&send.try_send(Instant::now()).is_err(){active.store(false,Ordering::Release);}
        }
    });
    until(Instant::now()+Duration::from_secs(25),||attempt.ready().then_some(())).ok_or("开发者页面未确认")?;
    let port=attempt.port.lock().map_err(|_|"服务状态未知")?.ok_or("服务入口未知")?;
    let home=format!("http://127.0.0.1:{port}/");
    let _=window.set_title(BASE_TITLE);
    window.show().map_err(|_|"无法显示开发者窗口")?;
    busy.store(false,Ordering::Release);
    // CI auto-driver only in disposable archive, using existing UI widgets
    // rather than synthetic graph writes. Normal users close with native X.
    let mut phase=0;
    if ci {
        fixed_eval(&window,&home,r#"(()=>{const end=performance.now()+5000;let clicked=false;const timer=setInterval(()=>{const input=document.querySelector('[data-testid="annotation-input"]');if(input){clearInterval(timer);input.value='Developer safe close note';input.dispatchEvent(new Event('input',{bubbles:true}));location.assign('/__studio_dev_ci_draft_ready');return}const btn=document.querySelector('[data-testid="create-canvas-note"]');if(!clicked&&btn&&!btn.disabled){clicked=true;btn.click()}else if(performance.now()>end)clearInterval(timer)},30)})()"#.into());
        until(Instant::now()+Duration::from_secs(8),||attempt.dev_ci_draft.load(Ordering::Acquire).then_some(())).ok_or("CI 未打开真实注释草稿")?;
        window.close().map_err(|_|"CI关闭请求失败")?;
    }
    loop {
        let started=if ci {receive.recv_timeout(Duration::from_secs(35)).map_err(|_|"CI关闭请求超时")?}
            else {receive.recv().map_err(|_|"开发者关闭监听已结束")?};
        let _=window.set_title("Zgy Workflow Studio · 正在确认是否可安全关闭");
        match request_close(app,&window,&attempt,&home,started){
            Outcome::Closed=>{
                if ci&&phase!=1{return Err("CI 未验证草稿拒绝关闭")}
                if ci{println!("OWNER_DEV_USER_WORKFLOW_CLOSED");}
                return Ok(())
            }
            Outcome::Blocked(drafts)=>{
                if let Ok(mut c)=attempt.dev_close.lock(){*c=None;}
                busy.store(false,Ordering::Release);
                let _=window.set_title("Zgy Workflow Studio · 关闭已取消，请完成编辑/保存后重试");
                if ci {
                    if phase!=0||!drafts{return Err("CI 未得到真实草稿拒绝关闭")}
                    phase=1;
                    // A blocked close must preserve the real annotation editor.
                    // Save the same existing draft text through its button/input, not private graph APIs.
                    fixed_eval(&window,&home,r#"(()=>{const input=document.querySelector('[data-testid="annotation-input"]');if(!input||input.value!=='Developer safe close note')return;const end=performance.now()+8000;let clicked=false;const timer=setInterval(()=>{const b=document.querySelector('[data-testid="annotation-save"]');if(!clicked&&b&&!b.disabled){clicked=true;b.click()}if(clicked&&!document.querySelector('[data-testid="annotation-input"]')){clearInterval(timer);location.assign('/__studio_dev_ci_saved')}else if(performance.now()>end)clearInterval(timer)},30)})()"#.into());
                    until(Instant::now()+Duration::from_secs(10),||attempt.dev_ci_saved.load(Ordering::Acquire).then_some(())).ok_or("CI 未观察实际注释保存与编辑器关闭")?;
                    if denied.load(Ordering::Acquire)==0{return Err("CI 未观察拒绝关闭事件")}
                    window.close().map_err(|_|"CI保存后关闭失败")?;
                }
            }
            Outcome::CleanupFailed=>{
                if ci{return Err("CI 窗口已关闭但本机子进程未正常退出")}
                if let Some(w)=app.get_webview_window("main"){
                    let _=w.set_title("Zgy Workflow Studio · 已关闭保存的工作区，正在等待本机服务退出");
                    let _=w.show();
                    // Keep the actual owned process; no forceful Drop on timeout.
                    while !app.state::<project::Session>().reap_dev_if_exited(){thread::sleep(Duration::from_millis(250));}
                    let _=w.set_title("Zgy Workflow Studio · 本机服务延迟/异常退出，未报告安全关闭成功");
                    // User may close this visible status window now.
                    loop{thread::sleep(Duration::from_secs(60));}
                }
                return Err("项目已销毁，本机服务回收未确认")
            }
            Outcome::Uncertain=>{
                let message="Zgy Workflow Studio · 关闭状态未知，请保留此窗口与本机服务";
                if app.get_webview_window(attempt.label).is_some(){let _=window.set_title(message);}
                else if let Some(status)=app.get_webview_window("main"){let _=status.set_title(message);let _=status.show();}
                // Keep this window and its private child. No replay or implicit thaw.
                if ci{return Err("CI developer owner 状态未知")}
                loop{thread::sleep(Duration::from_secs(60));}
            }
        }
    }
}
fn main(){
    let args=std::env::args_os().skip(1).collect::<Vec<_>>();
    if args.len()==1&&args[0]=="--build-identity"{
        println!("{}",serde_json::json!({"schema":1,"kind":"source-dev-owner",
            "core":env!("CARGO_PKG_VERSION"),"protocol":4,
            "profile":if cfg!(feature="owner-window-dev-ci"){"ci-fixture"}else{"developer"},
            "sourceSha256":option_env!("STUDIO_DEV_BUILD_SOURCE_SHA256")}));
        return
    }
    if !args.is_empty(){eprintln!("Developer owner does not accept command arguments");std::process::exit(2);}
    let app=tauri::Builder::default().manage(project::Session(Mutex::new(None)))
        .setup(|app|{let handle=app.handle().clone();thread::spawn(move||{
            match dev_run(&handle){
                Ok(())=>handle.exit(0),
                Err(reason)=>{
                    eprintln!("Developer owner: {reason}");
                    // Only disposable CI may exit after a failed user workflow.
                    let ci=cfg!(feature="owner-window-dev-ci")&&std::env::current_exe().ok().and_then(|p|p.ancestors().nth(4).map(|r|r.join(".p4-owner-dev-ci")))
                        .and_then(|p|std::fs::read(p).ok()).as_deref()==Some(b"isolated-ci");
                    if ci{handle.exit(1)}else if let Some(w)=handle.get_webview_window("project-authoring"){
                        let _=w.set_title("Zgy Workflow Studio · 开发者关闭未就绪，请保留窗口");
                        let _=w.show();
                    }else{
                        // No established project window or unconfirmed edits.
                        handle.exit(1);
                    }
                }
            }
        });Ok(())})
        .build(tauri::generate_context!()).expect("developer window context");
    // Explicit user-facing source executable: do not permit implicit runtime
    // exit to discard a still-owned project window.
    app.run(|app,event|{
        if let tauri::RunEvent::ExitRequested{code:None,api,..}=&event{
            if !app.state::<project::Session>().0.try_lock().ok().is_some_and(|slot|slot.is_none()){api.prevent_exit()}
        }
        if matches!(event,tauri::RunEvent::Exit){
            let child=app.state::<project::Session>().0.lock().ok().and_then(|mut s|s.take());
            if let Some(mut child)=child{let _=child.shutdown();}// CI/process exit cleanup, not a successful close path
        }
    });
}
