//! Explicit trusted-checkout mode. Nothing in the web frontend can launch a process.
use std::{env, fs, io::{BufReader, Write}, path::{Path,PathBuf},
    process::{Child, Command, Stdio}, sync::{mpsc, Mutex}, thread, time::{Duration,Instant}};
use zgy_native_protocol as protocol;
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
fn open()->Result<(ChildGuard,protocol::Ready,String),String>{
    let root=checkout()?; let expected=version(&root)?;
    let python=pinned(&root,".venv/Scripts/python.exe")?;
    let entry=pinned(&root,"tools/studio_native_authoring.py")?;
    let mut random=[0u8;16]; getrandom::fill(&mut random).map_err(|_|"无法创建启动握手")?;
    let nonce=random.iter().map(|b|format!("{b:02x}")).collect::<String>();
    let mut handshake=protocol::Session::new(nonce.clone(),expected).map_err(|_|"启动身份无效")?;
    let mut cmd=Command::new(python);
    cmd.args(["-I","-S","-B"]).arg(entry).current_dir(root).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)] { use std::os::windows::process::CommandExt; cmd.creation_flags(0x08000000); }
    let mut guard=ChildGuard(cmd.spawn().map_err(|_|"无法启动项目 Python")?);
    let out=guard.0.stdout.take().ok_or("无法读取启动结果")?;
    let (tx,rx)=mpsc::sync_channel(1);
    thread::spawn(move ||{
        let mut reader=BufReader::new(out);
        loop {
            let result=protocol::read_frame(&mut reader);
            let end=result.as_ref().map(|line|line.is_empty()||line.len()>protocol::LARGE_LIMIT).unwrap_or(true);
            if tx.send(result).is_err()||end{return}
        }
    });
    let input=guard.0.stdin.as_mut().ok_or("启动管道未连接")?;
    writeln!(input,"{}",handshake.hello()).and_then(|_|input.flush()).map_err(|_|"无法启动项目握手")?;
    let deadline=Instant::now()+Duration::from_secs(25);
    let ready=loop {
        let remaining=deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero(){return Err("项目握手超时".into())}
        let line=rx.recv_timeout(remaining).map_err(|_|"项目握手超时")?.map_err(|_|"项目握手读取失败")?;
        match handshake.consume(&line).map_err(|_|"项目验签或启动握手格式不正确")? {
            protocol::Response::Verification(reply)=>{
                writeln!(input,"{reply}").and_then(|_|input.flush()).map_err(|_|"项目验签回复失败")?;
            }
            protocol::Response::Ready(r)=>break r,
        }
    };
    Ok((guard,ready,nonce))
}
// Stable smoke-stage exit codes disclose no paths, token, key or raw frame.
pub fn start(handle:AppHandle,smoke:bool,expected_resource_status:Option<&str>)->Result<(),(i32,String)>{
    let (guard,ready,nonce)=open().map_err(|e|(4,e))?;
    if expected_resource_status.is_some_and(|status|status!=ready.resource_status){return Err((5,"资源验收状态不匹配".into()))}
    let version=ready.version.clone(); let port=ready.port;
    let url=tauri::Url::parse(&format!("http://127.0.0.1:{port}/")).map_err(|_|(4,"无效的本机入口".to_owned()))?;
    let marker=format!("/__studio_native_ready_{nonce}");
    let origin=url.origin(); let done=handle.clone();
    // Signal by intercepting an exact one-time navigation. No remote Tauri capability or IPC.
    let resource_check=if let Some(resource)=&ready.resource {
        format!(r#"meta('studio-resource-version')==={rv:?} &&
        meta('studio-ui-kit-version')==={kit:?} && meta('studio-ui-kit-commit')==={commit:?} &&
        meta('studio-resource-manifest')==={digest:?} && meta('studio-resource-native-api')==='1'"#,
        rv=resource.resource_version,kit=resource.kit_version,commit=resource.kit_commit,digest=resource.manifest_sha256)
    }else {
        "!q('meta[name=studio-resource-manifest]') && !q('meta[name=studio-resource-native-api]')".to_owned()
    };
    let probe=format!(r#"(()=>{{if(window.top!==window||location.href!=={homepage:?})return;
    const id=setInterval(()=>{{const q=s=>document.querySelector(s);const meta=n=>q('meta[name="'+n+'"]')?.content;
    if(q('meta[name="studio-session"]')?.content &&
       meta('studio-core-version')==={version:?} &&
       meta('studio-resource-status')==={status:?} && ({resource_check}) &&
       meta('studio-ui-kit-version') && q('.statusbar')?.textContent?.includes('Web UI Kit '+meta('studio-ui-kit-version')) &&
       !q('meta[name="studio-execution"][content="enabled"]') &&
       q('.brand small')?.textContent?.split(' · ')[0]==={version:?} &&
       q('.statusbar')?.textContent?.includes('本机工作流基座已连接') &&
       q('[data-testid="library-category"]') && q('.workspace') && (!{smoke} || q('.zgy-gnode'))){{
       clearInterval(id);location.assign({marker:?});}}
    }},100);setTimeout(()=>clearInterval(id),18000);}})();"#,homepage=url.as_str(),status=ready.resource_status);
    *handle.state::<Session>().0.lock().map_err(|_|(4,"项目进程状态异常".to_owned()))?=Some(guard);
    let window=WebviewWindowBuilder::new(&handle,"project-authoring",WebviewUrl::External(url))
        .title(format!("Zgy Workflow Studio · 项目 {version}")).inner_size(1280.,800.)
        .initialization_script(&probe)
        .on_navigation(move |dest|{
            if dest.origin()!=origin{return false}
            if dest.path()==marker && dest.query().is_none() && dest.fragment().is_none() {
                if done.state::<super::Startup>().project_ready.swap(true,std::sync::atomic::Ordering::AcqRel){return false}
                if smoke { let app=done.clone(); thread::spawn(move ||app.exit(0)); }
                return false;
            }
            dest.path()=="/" && dest.query().is_none()
        }).on_new_window(|_,_|tauri::webview::NewWindowResponse::Deny)
        .build().map_err(|e|(6,e.to_string()))?;
    let close=handle.clone(); window.on_window_event(move |event|{
        if matches!(event,tauri::WindowEvent::Destroyed) && !close.state::<super::Startup>().fallback.load(std::sync::atomic::Ordering::Acquire){close.exit(0);}
    });
    Ok(())
}
