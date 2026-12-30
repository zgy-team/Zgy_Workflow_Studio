//! Disposable native WebView2 proof of the private local read owner.
//! Not linked to the normal Studio launcher and no renderer command handler.
use std::{io::Write,net::{SocketAddr,TcpStream},sync::{Arc,Mutex,mpsc,atomic::{AtomicBool,Ordering}},thread,time::{Duration,Instant}};
use serde_json::json;
use tauri::{AppHandle,Manager,WebviewUrl,WebviewWindow,WebviewWindowBuilder};
#[path="host_view_owner/transport.rs"] mod owner_transport;
use owner_transport::*;

struct WindowState{seen:AtomicBool,ready:AtomicBool,retired:AtomicBool}
struct OutputWindow{window:WebviewWindow,home:String,owner_window:String,owner_nonce:String,latest:Arc<Mutex<Option<(String,Instant)>>>,state:Arc<WindowState>}
fn wait(test:impl Fn()->bool,end:Instant)->Trial<()>{
    while Instant::now()<end {if test(){return Ok(())}thread::sleep(Duration::from_millis(10));}
    Err("native view deadline elapsed")
}
fn eval_bool(window:&WebviewWindow,script:String,limit:Duration)->Trial<bool>{
    let(tx,rx)=mpsc::sync_channel(1);
    window.eval_with_callback(script,move|raw|{let _=tx.try_send(raw);}).map_err(|_|"native eval callback unavailable")?;
    let raw=rx.recv_timeout(limit).map_err(|_|"native eval callback deadline")?;
    serde_json::from_str::<bool>(&raw).map_err(|_|"native eval callback invalid")
}
impl OutputWindow{
    fn new(app:&AppHandle,home:&str,label:&str,owner:&Owner)->Trial<Self>{
        let url=tauri::Url::parse(home).map_err(|_|"test origin invalid")?;
        let root=home.to_owned();
        let state=Arc::new(WindowState{seen:AtomicBool::new(false),ready:AtomicBool::new(false),
            retired:AtomicBool::new(false)});
        let nav=state.clone();
        let window=WebviewWindowBuilder::new(app,label,WebviewUrl::External(url))
            .title("Host view isolated fixture").visible(false).inner_size(720.,480.)
            .on_navigation(move|dest|{
                if nav.retired.load(Ordering::Acquire){return false}
                if dest.as_str()=="about:blank"&&!nav.seen.load(Ordering::Acquire){return true}
                if dest.as_str()==root && !nav.seen.swap(true,Ordering::AcqRel){return true}
                nav.retired.store(true,Ordering::Release);false
            }).on_new_window(|_,_|tauri::webview::NewWindowResponse::Deny)
            .build().map_err(|_|"fixture window unavailable")?;
        // Actual native WebView2 callback is an observation, never a transport
        // into the private owner or source of permission. Initial exact document
        // identity and static renderer checked before projecting.
        let end=Instant::now()+Duration::from_secs(20);
        let probe=format!(r##"(()=>window.top===window&&location.href==={home:?}&&typeof window.projectHostView==="function"&&
            Boolean(document.querySelector("#view"))&&document.title==="宿主只读结果验证"&&typeof window.__TAURI__==="undefined")()"##);
        while Instant::now()<end {
            if state.retired.load(Ordering::Acquire){return Err("fixture page retired")}
            if eval_bool(&window,probe.clone(),Duration::from_secs(2)).unwrap_or(false){
                state.seen.store(true,Ordering::Release);state.ready.store(true,Ordering::Release);break
            }
            thread::sleep(Duration::from_millis(50));
        }
        if !state.ready.load(Ordering::Acquire){return Err("native fixture document not ready")}
        window.show().map_err(|_|"fixture window unavailable")?;
        Ok(Self{window,home:home.into(),owner_window:owner.window.clone(),owner_nonce:owner.nonce.clone(),latest:owner.latest.clone(),state})
    }
    fn current(&self)->bool{
        !self.state.retired.load(Ordering::Acquire)&&self.state.ready.load(Ordering::Acquire)&&
            self.window.url().ok().is_some_and(|u|u.as_str()==self.home)
    }
    fn accept(&self,r:&Reply)->Trial<()>{
        if !self.current()||r.window!=self.owner_window||r.nonce!=self.owner_nonce{return Err("window scope rejected")}
        let mut latest=self.latest.lock().map_err(|_|"owner state unavailable")?;
        if !latest.as_ref().is_some_and(|(id,expiry)|id==&r.id&&Instant::now()<*expiry){return Err("stale owner projection")}
        latest.take();Ok(())
    }
    fn show(&self,r:&Reply,_n:usize,expected:&[&str])->Trial<()>{
        if !r.ok{return Err("owner view rejected")}
        self.accept(r)?;
        let view=r.view.as_ref().ok_or("private view absent")?;
        // No raw reply, owner identity, receipt, pairing material or host names
        // are serialized. Only the strictly parsed enum and fixture text.
        let projected=serde_json::to_string(view).map_err(|_|"view encode failed")?;
        let proof=serde_json::to_string(expected).map_err(|_|"fixture proof encode failed")?;
        let script=format!(r##"(()=>{{if(window.top!==window||location.href!=={home:?}||typeof window.projectHostView!=="function")return false;
          if(!window.projectHostView({projected}))return false;
          const rows=document.querySelector("#view"),expected={proof};
          return Boolean(rows)&&rows.children.length===expected.length&&
            Array.from(rows.children).every((row,i)=>row.tagName==="LI"&&row.textContent===expected[i]);}})()"##,home=self.home);
        if !eval_bool(&self.window,script,Duration::from_secs(5))?{return Err("native view content mismatch")}
        if !self.current(){return Err("fixture document changed")}
        Ok(())
    }
    fn clear(&self,r:&Reply,_n:usize)->Trial<()>{
        if r.ok{return Err("expected owner error")}
        self.accept(r)?;
        let script=format!(r##"(()=>{{if(window.top!==window||location.href!=={home:?}||typeof window.projectHostView!=="function")return false;
         return !window.projectHostView(null)&&document.querySelector("#view")?.textContent==="";}})()"##,home=self.home);
        if !eval_bool(&self.window,script,Duration::from_secs(5))?{return Err("native view clear mismatch")}
        if !self.current(){return Err("fixture document changed")}
        Ok(())
    }
    fn retire(&self,foreign:bool)->Trial<()>{
        let script=if foreign{format!("location.assign({:?})",format!("{}foreign",self.home))}else{"location.reload()".to_string()};
        self.window.eval(script).map_err(|_|"fixture navigation probe unavailable")?;
        wait(||self.state.retired.load(Ordering::Acquire),deadline())
    }
}

fn trial(app:&AppHandle)->Trial<()>{
    let exe=std::env::current_exe().and_then(std::fs::canonicalize).map_err(|_|"missing fixture root")?;
    let root=exe.ancestors().nth(4).ok_or("missing fixture root")?;
    if std::fs::read_to_string(root.join(".host-view-native-fixture")).ok().as_deref()!=Some("isolated-synthetic"){return Err("fixture archive not authorized")}
    let mut host=Peer::spawn(root,PeerRole::SyntheticHost)?;
    let ready:SyntheticReady=host.recv()?;
    if ready.kind!="host-view-synthetic-ready"||ready.port==0||!ready.pairing_code.starts_with("ZGY1-"){return Err("synthetic host handshake invalid")}
    let home=format!("http://127.0.0.1:{}/",ready.port);
    let mut a=Owner::new(root,PeerRole::OwnerA)?;
    let view_a=OutputWindow::new(app,&home,"isolated-host-view-a",&a)?;
    view_a.show(&a.pair(&ready.pairing_code)?,1,&["Blender","已配对 · 只读"])?;
    let old=a.call("read",json!({}),None)?;
    view_a.show(&old,2,&["Blender","当前帧：102.5","播放范围：101 – 105","FPS：30","选择对象：1","已保存场景","有未保存修改"])?;
    let receipt=old.receipt()?;
    let report=a.call("report",json!({"receipt":receipt}),None)?;
    view_a.show(&report,3,&["Blender","网格：4","相机：1","骨架：0","文件外部库：0"])?;
    let checks=a.call("check",json!({"receipt":receipt,"checks":[{"format":"obj-snapshot","name":"PrivateMesh"},{"format":"obj-snapshot","name":"PrivateCamera"}]}),None)?;
    view_a.show(&checks,4,&["Blender","目标 1 · OBJ：当前资格通过","目标 2 · OBJ：不是网格"])?;
    let mut b=Owner::new(root,PeerRole::OwnerB)?;
    let view_b=OutputWindow::new(app,&home,"isolated-host-view-b",&b)?;
    let wrong=a.call("report",json!({"receipt":receipt}),Some(&b.window))?;wrong.expect_error("scope")?;view_a.clear(&wrong,5)?;
    if view_b.show(&report,5,&["Blender","网格：4","相机：1","骨架：0","文件外部库：0"]).is_ok()||view_a.show(&report,6,&["Blender","网格：4","相机：1","骨架：0","文件外部库：0"]).is_ok(){return Err("wrong window or old owner reply accepted")}
    view_a.retire(false)?;
    if view_a.show(&report,7,&["Blender","网格：4","相机：1","骨架：0","文件外部库：0"]).is_ok(){return Err("reloaded document accepted private owner view")}
    view_b.show(&b.pair(&ready.pairing_code)?,1,&["Blender","已配对 · 只读"])?;
    a.call("report",json!({"receipt":receipt}),None)?.expect_error("session")?;
    let snap=b.call("read",json!({}),None)?;view_b.show(&snap,2,&["Blender","当前帧：102.5","播放范围：101 – 105","FPS：30","选择对象：1","已保存场景","有未保存修改"])?;
    host.raw(b"change\n")?;
    let changed:SyntheticChanged=host.recv()?;
    if changed.kind!="scene-changed"{return Err("scene fixture did not change")}
    let stale=b.call("report",json!({"receipt":snap.receipt()?}),None)?;stale.expect_error("scene_changed")?;view_b.clear(&stale,3)?;
    let fresh=b.call("read",json!({}),None)?;view_b.show(&fresh,4,&["Blender","当前帧：112.5","播放范围：111 – 115","FPS：30","选择对象：1","已保存场景","有未保存修改"])?;
    view_b.show(&b.call("disconnect",json!({}),None)?,5,&["已断开连接"])?;
    let disconnected=b.call("report",json!({"receipt":fresh.receipt()?}),None)?;disconnected.expect_error("unpaired")?;view_b.clear(&disconnected,6)?;
    view_b.retire(true)?;
    if view_b.show(&fresh,7,&["Blender","当前帧：112.5","播放范围：111 – 115","FPS：30","选择对象：1","已保存场景","有未保存修改"]).is_ok(){return Err("foreign navigation accepted view")}
    a.peer.finish()?;b.peer.finish()?;
    // A native browser may keep a preconnection or a partially written
    // request. Reproduce that old fixture-server failure deterministically
    // against this fixed private loopback page, keeping the two sockets live
    // during actual EOF cleanup (including Windows redirector wait).
    let address=SocketAddr::from(([127,0,0,1],ready.port));
    let idle=TcpStream::connect_timeout(&address,Duration::from_secs(2)).map_err(|_|"fixture idle connection failed")?;
    let mut partial=TcpStream::connect_timeout(&address,Duration::from_secs(2)).map_err(|_|"fixture partial connection failed")?;
    partial.write_all(b"GET / HTTP/1.0\r\n").map_err(|_|"fixture partial request failed")?;
    thread::sleep(Duration::from_millis(50));
    host.finish()?;
    drop(partial);drop(idle);
    // Keep both disposable fixtures until after child exits, then app.exit.
    Ok(())
}

fn main(){
    let app=tauri::Builder::default().setup(|app|{
        let handle=app.handle().clone();
        thread::spawn(move||match trial(&handle){
            Ok(())=>{println!("HOST_VIEW_NATIVE_ISOLATED_PASS");handle.exit(0);}
            Err(reason)=>{eprintln!("Host view isolated fixture: {reason}");handle.exit(1);}
        });
        Ok(())
    }).build(tauri::generate_context!("host_view_fixture/tauri.conf.json")).expect("isolated context");
    app.run(|_,_|{});
}
