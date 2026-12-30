//! Developer-only output window. Private parent pipe receives projections,
//! never pairing credentials, owner receipts or DCC object names.
use std::{io::{self,BufRead,Read,Write},sync::{Arc,mpsc,atomic::{AtomicBool,Ordering}},thread,time::{Duration,Instant}};
use serde::{Deserialize,Serialize};
use serde_json::json;
use tauri::{AppHandle,WebviewUrl,WebviewWindow,WebviewWindowBuilder};
#[allow(dead_code)]#[path="host_view_owner/transport.rs"] mod typed_view;
use typed_view::View;

const MAX_FRAME:usize=128*1024;
const VERSION:&str=env!("CARGO_PKG_VERSION");
const USER_CLOSED_EXIT:i32=4;
type Trial<T>=Result<T,&'static str>;
fn valid_id(s:&str)->bool{s.len()==32&&s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))}
fn read<T:serde::de::DeserializeOwned>(reader:&mut impl BufRead)->Trial<Option<T>>{
    let mut raw=Vec::new();
    let n=reader.take((MAX_FRAME+2) as u64).read_until(b'\n',&mut raw).map_err(|_|"private input failed")?;
    if n==0{return Ok(None)}
    if n>MAX_FRAME+1||raw.pop()!=Some(b'\n'){return Err("private input limit")}
    Ok(Some(serde_json::from_slice(&raw).map_err(|_|"private projection invalid")?))
}
fn send<T:Serialize>(value:&T)->Trial<()>{
    let mut out=io::stdout().lock();serde_json::to_writer(&mut out,value).map_err(|_|"private output failed")?;
    out.write_all(b"\n").and_then(|_|out.flush()).map_err(|_|"private output failed")
}
#[derive(Deserialize)]#[serde(deny_unknown_fields)]
struct Hello{kind:String,nonce:String,window:String,version:String}
fn required_view<'de,D:serde::Deserializer<'de>>(d:D)->Result<Option<View>,D::Error>{Option::<View>::deserialize(d)}
#[derive(Deserialize)]#[serde(deny_unknown_fields)]
struct Project{kind:String,nonce:String,window:String,version:String,sequence:u64,#[serde(deserialize_with="required_view")]view:Option<View>}

fn app_home(url:&tauri::Url)->bool{
    matches!(url.scheme(),"http"|"https")&&url.host_str()==Some("tauri.localhost")&&
        url.port().is_none()&&url.username().is_empty()&&url.password().is_none()&&
        matches!(url.path(),"/"|"/index.html")&&url.query().is_none()&&url.fragment().is_none()
}
fn eval_bool(window:&WebviewWindow,script:String,timeout:Duration)->Trial<bool>{
    let(tx,rx)=mpsc::sync_channel(1);
    window.eval_with_callback(script,move|raw|{let _=tx.try_send(raw);}).map_err(|_|"native view unavailable")?;
    let raw=rx.recv_timeout(timeout).map_err(|_|"native view timeout")?;
    serde_json::from_str(&raw).map_err(|_|"native view result invalid")
}
fn run(app:&AppHandle,user_closed:Arc<AtomicBool>)->Trial<()>{
    let stdin=io::stdin();let mut input=stdin.lock();
    let hello:Hello=read(&mut input)?.ok_or("private parent absent")?;
    if hello.kind!="host-view-start"||hello.version!=VERSION||!valid_id(&hello.nonce)||!valid_id(&hello.window){return Err("bad parent scope")}
    let seen=Arc::new(AtomicBool::new(false));let retired=Arc::new(AtomicBool::new(false));
    let nav_seen=seen.clone();let nav_retired=retired.clone();let nav_app=app.clone();
    let window=WebviewWindowBuilder::new(app,"host-view-developer",WebviewUrl::App("index.html".into()))
        .title("宿主只读查看器 · 开发版").visible(false).inner_size(720.,600.)
        .on_navigation(move|dest|{
            if nav_retired.load(Ordering::Acquire){return false}
            if dest.as_str()=="about:blank"&&!nav_seen.load(Ordering::Acquire){return true}
            if app_home(dest)&&!nav_seen.swap(true,Ordering::AcqRel){return true}
            nav_retired.store(true,Ordering::Release);nav_app.exit(3);false
        }).on_new_window(|_,_|tauri::webview::NewWindowResponse::Deny)
        .build().map_err(|_|"native view startup failed")?;
    let normal=Arc::new(AtomicBool::new(false));let normal_end=normal.clone();
    let ended=retired.clone();let close_app=app.clone();let user=user_closed.clone();
    let close_nonce=hello.nonce.clone();let close_window=hello.window.clone();
    window.on_window_event(move|event|{
        if let tauri::WindowEvent::CloseRequested{api,..}=event{
            if normal_end.load(Ordering::Acquire){return}
            api.prevent_close();
            if ended.swap(true,Ordering::AcqRel){return}
            // Native window-manager event only, never renderer data. The
            // parent accepts intentional X only with this exact private notice,
            // real process exit code and EOF. No pairing material in it.
            user.store(true,Ordering::Release);
            let app=close_app.clone();let nonce=close_nonce.clone();let window=close_window.clone();
            thread::spawn(move||{
                let result=send(&json!({"kind":"user-closed","nonce":nonce,"window":window,"version":VERSION}));
                app.exit(if result.is_ok(){USER_CLOSED_EXIT}else{3});
            });
        }else if matches!(event,tauri::WindowEvent::Destroyed){
            ended.store(true,Ordering::Release);
            if !normal_end.load(Ordering::Acquire)&&!user.load(Ordering::Acquire){close_app.exit(3);}
        }
    });
    let limit=Instant::now()+Duration::from_secs(20);
    let home=loop{
        if Instant::now()>=limit||retired.load(Ordering::Acquire){return Err("native document not ready")}
        if let Ok(url)=window.url(){
            if app_home(&url)&&eval_bool(&window,r#"(()=>window.top===window&&typeof window.proveHostView==="function"&&typeof window.__TAURI__==="undefined")()"#.to_owned(),Duration::from_secs(2)).unwrap_or(false){
                seen.store(true,Ordering::Release);break url.to_string()
            }
        }
        thread::sleep(Duration::from_millis(50));
    };
    let current=||!retired.load(Ordering::Acquire)&&window.url().ok().is_some_and(|url|url.as_str()==home);
    window.show().map_err(|_|"native view unavailable")?;
    send(&json!({"kind":"ready","nonce":hello.nonce,"window":hello.window,"version":VERSION,"sequence":0}))?;
    let mut sequence=0u64;
    while let Some(frame)=read::<Project>(&mut input)?{
        if !current()||frame.kind!="project"||frame.nonce!=hello.nonce||frame.window!=hello.window||frame.version!=VERSION||
            frame.sequence!=sequence+1||frame.sequence>100_000||frame.view.as_ref().is_some_and(|v|!v.valid()){
            return Err("private projection scope invalid")
        }
        sequence=frame.sequence;
        let view=serde_json::to_string(&frame.view).map_err(|_|"invalid projection")?;
        let script=format!(r##"(()=>{{if(window.top!==window||location.href!=={home:?}||typeof window.proveHostView!=="function")return false;
         return window.proveHostView({view});}})()"##);
        if !eval_bool(&window,script,Duration::from_secs(5))?||!current(){return Err("native document changed")}
        send(&json!({"kind":"projected","nonce":hello.nonce,"window":hello.window,"version":VERSION,"sequence":sequence}))?;
    }
    // EOF from the trusted parent is normal shutdown. Clear before exit.
    if !current()||!eval_bool(&window,r##"(()=>window.proveHostView(null))()"##.into(),Duration::from_secs(5))?{
        return Err("native clear failed")
    }
    normal.store(true,Ordering::Release);
    send(&json!({"kind":"closed","nonce":hello.nonce,"window":hello.window,"version":VERSION,"sequence":sequence}))?;Ok(())
}
fn main(){
    let app=tauri::Builder::default().setup(|app|{
        let handle=app.handle().clone();
        thread::spawn(move||{
            let user=Arc::new(AtomicBool::new(false));
            match run(&handle,user.clone()){
                Ok(())=>handle.exit(0),
                Err(_) if user.load(Ordering::Acquire)=>{}, // native CloseRequested owns terminal status
                Err(_)=>{eprintln!("Host-view companion retired.");handle.exit(1)}
            }
        });
        Ok(())
    }).build(tauri::generate_context!("host_view_companion/tauri.conf.json")).expect("host view companion context");
    app.run(|_,_|{});
}
