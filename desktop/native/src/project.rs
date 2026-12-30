//! Explicit trusted-checkout mode. Nothing in the web frontend can launch a process.
use std::{env, fs, io::{BufRead, BufReader, Read, Write}, path::{Path,PathBuf},
    process::{Child, Command, Stdio}, sync::{mpsc, Mutex}, thread, time::{Duration,Instant}};
use serde::Deserialize;
use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};

pub struct Session(pub Mutex<Option<ChildGuard>>);
pub struct ChildGuard(Child);

impl Session {
    pub fn running(&self) -> Option<bool> {
        let mut slot = self.0.lock().ok()?;
        let child = slot.as_mut()?;
        Some(matches!(child.0.try_wait(), Ok(None)))
    }
}

impl Drop for ChildGuard {
    fn drop(&mut self) {
        drop(self.0.stdin.take()); // EOF requests graceful shutdown; never leave an orphan.
        let until=Instant::now()+Duration::from_secs(2);
        while Instant::now()<until {
            if matches!(self.0.try_wait(),Ok(Some(_))){return}
            thread::sleep(Duration::from_millis(25));
        }
        let _=self.0.kill(); let _=self.0.wait();
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Ready {kind:String,protocol:u8,nonce:String,version:String,mode:String,port:u16}

fn pinned(root:&Path,relative:&str)->Result<PathBuf,String>{
    let file=root.join(relative).canonicalize().map_err(|_| format!("找不到项目文件：{relative}"))?;
    if !file.starts_with(root)||!file.is_file(){return Err(format!("项目文件位置无效：{relative}"))}
    Ok(file)
}
fn checkout()->Result<PathBuf,String>{
    let exe=env::current_exe().and_then(fs::canonicalize).map_err(|_|"无法定位 EXE")?;
    if !exe.ends_with(Path::new("launchers/windows/native/ZgyWorkflowStudio.exe")){return Err("请从项目的 launchers/windows/native 目录启动".into())}
    exe.ancestors().nth(4).map(Path::to_owned).ok_or("找不到项目目录".into())
}
fn version(root:&Path)->Result<String,String>{
    let path=pinned(root,"workflow_studio/version.py")?;
    let data=fs::read_to_string(path).map_err(|_|"无法读取项目版本")?;
    let versions: Vec<_>=data.lines().filter_map(|l|l.trim().strip_prefix("__version__ = \"").and_then(|v|v.strip_suffix('"'))).collect();
    match versions.as_slice(){
        [v] if !v.is_empty()&&v.len()<=48&&v.bytes().all(|b|b.is_ascii_alphanumeric()||b".-+".contains(&b))=>Ok(v.to_string()),
        _=>Err("无法识别项目版本".into()),
    }
}
fn open()->Result<(ChildGuard,u16,String,String),String>{
    let root=checkout()?; let expected=version(&root)?;
    let python=pinned(&root,".venv/Scripts/python.exe")?;
    let entry=pinned(&root,"tools/studio_native_authoring.py")?;
    let mut random=[0u8;16]; getrandom::fill(&mut random).map_err(|_|"无法创建启动握手")?;
    let nonce=random.iter().map(|b|format!("{b:02x}")).collect::<String>();
    let mut cmd=Command::new(python);
    cmd.args(["-I","-S","-B"]).arg(entry).current_dir(root).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)] { use std::os::windows::process::CommandExt; cmd.creation_flags(0x08000000); }
    let mut guard=ChildGuard(cmd.spawn().map_err(|_|"无法启动项目 Python")?);
    let out=guard.0.stdout.take().ok_or("无法读取启动结果")?;
    let (tx,rx)=mpsc::sync_channel(1);
    thread::spawn(move ||{
        let mut line=Vec::new();
        let result=BufReader::new(out).take(1025).read_until(b'\n',&mut line);
        let _=tx.send(if result.is_ok()&&line.ends_with(b"\n")&&line.len()<=1024 { serde_json::from_slice::<Ready>(&line).ok() }else{None});
    });
    let input=guard.0.stdin.as_mut().ok_or("启动管道未连接")?;
    writeln!(input,"{{\"kind\":\"native-hello\",\"protocol\":1,\"nonce\":\"{nonce}\"}}").and_then(|_|input.flush()).map_err(|_|"无法启动项目握手")?;
    let r=rx.recv_timeout(Duration::from_secs(12)).map_err(|_|"项目握手超时")?.ok_or("项目握手格式不正确")?;
    if r.kind!="native-ready"||r.protocol!=1||r.nonce!=nonce||r.version!=expected||r.mode!="authoring"||r.port==0{
        return Err("项目版本或启动握手不匹配".into())
    }
    Ok((guard,r.port,expected,nonce))
}
pub fn start(handle:AppHandle,smoke:bool)->Result<(),String>{
    let (guard,port,version,nonce)=open()?;
    let url=tauri::Url::parse(&format!("http://127.0.0.1:{port}/")).map_err(|_|"无效的本机入口")?;
    let marker=format!("/__studio_native_ready_{nonce}");
    let origin=url.origin(); let done=handle.clone();
    // Signal by intercepting an exact one-time navigation. No remote Tauri capability or IPC.
    let probe=format!(r#"(()=>{{if(window.top!==window||location.href!=={homepage:?})return;
    const id=setInterval(()=>{{const q=s=>document.querySelector(s);
    if(q('meta[name="studio-session"]')?.content &&
       !q('meta[name="studio-execution"][content="enabled"]') &&
       q('.brand small')?.textContent?.split(' · ')[0]==={version:?} &&
       q('.statusbar')?.textContent?.includes('本机工作流基座已连接') &&
       q('[data-testid="library-category"]') && q('.workspace') && (!{smoke} || q('.zgy-gnode'))){{
       clearInterval(id);location.assign({marker:?});}}
    }},100);setTimeout(()=>clearInterval(id),18000);}})();"#,homepage=url.as_str());
    *handle.state::<Session>().0.lock().map_err(|_|"项目进程状态异常")?=Some(guard);
    let window=WebviewWindowBuilder::new(&handle,"project-authoring",WebviewUrl::External(url))
        .title(format!("Zgy Workflow Studio · 项目 {version}")).inner_size(1280.,800.)
        .initialization_script(&probe)
        .on_navigation(move |dest|{
            if dest.origin()!=origin{return false}
            if dest.path()==marker && dest.query().is_none() && dest.fragment().is_none() {
                done.state::<super::Startup>().project_ready.store(true,std::sync::atomic::Ordering::Release);
                if smoke { let app=done.clone(); thread::spawn(move ||app.exit(0)); }
                return false;
            }
            dest.path()=="/" && dest.query().is_none()
        }).on_new_window(|_,_|tauri::webview::NewWindowResponse::Deny)
        .build().map_err(|e|e.to_string())?;
    let close=handle.clone(); window.on_window_event(move |event|{
        if matches!(event,tauri::WindowEvent::Destroyed) && !close.state::<super::Startup>().fallback.load(std::sync::atomic::Ordering::Acquire){close.exit(0);}
    });
    Ok(())
}
