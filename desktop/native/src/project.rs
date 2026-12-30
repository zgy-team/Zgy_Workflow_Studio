//! Explicit trusted-checkout mode. Nothing in the web frontend can launch a process.
use std::{env, fs, path::{Path,PathBuf},
    process::{Child, Command, Stdio}, sync::{Arc,Mutex,atomic::{AtomicBool,AtomicU8,Ordering}}, thread, time::{Duration,Instant}};
use zgy_native_protocol as protocol;
use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};

#[cfg(feature="owner-window-dev")]
#[path="dev_close_state.rs"]
mod dev_close_state;
#[cfg(feature="owner-window-dev")]
pub(crate) use dev_close_state::{DevCloseState,DevPageResult};

pub struct Session(pub Mutex<Option<ChildGuard>>);
pub struct ChildGuard(Child, Option<protocol::broker::BrokerHandle>);

/// An individual window attempt owns its readiness and destruction callbacks.
/// A late marker from a retired attempt can never confirm a newer document.
pub struct Attempt {
    state: AtomicU8, // pending=0, ready=1, retired=2
    pub signed: AtomicBool,
    pub destroyed: AtomicBool,
    pub port: Mutex<Option<u16>>,
    pub label: &'static str,
    #[cfg(feature="owner-window-fixture")]
    pub(crate) checkpoint: Mutex<Option<FixtureCheckpoint>>,
    #[cfg(feature="owner-window-fixture")]
    fixture_managed_exit: AtomicBool,
    #[cfg(feature="owner-window-dev")]
    pub(crate) dev_close: Mutex<Option<DevCloseState>>,
    #[cfg(feature="owner-window-dev")]
    pub(crate) dev_ci:AtomicBool,
    #[cfg(feature="owner-window-dev")]
    pub(crate) dev_ci_draft:AtomicBool,
    #[cfg(feature="owner-window-dev")]
    pub(crate) dev_ci_saved:AtomicBool,
}
#[cfg(feature="owner-window-fixture")]
pub(crate) struct FixtureCheckpoint {
    challenge:String,
    deadline:Instant,
    invalidated:bool,
    result:Option<(String,String)>,
    releasing:bool,
    released:bool,
    // Diagnostic observations are not accepted checkpoint evidence. Used only
    // by the intentional negative WebView fixture.
    wrong:usize,
    wrong_pair:Option<(String,String)>,
    expired:Option<(String,String)>,
    // Only the explicitly successful-close fixture may set these. Page
    // confirmation alone is not an authorization to dismiss the window.
    confirm_challenge:Option<String>,
    confirmed:bool,
    permit:bool,
    consumed:bool,
}
#[cfg(feature="owner-window-fixture")]
impl FixtureCheckpoint {
    pub(crate) fn new(challenge:String,deadline:Instant)->Self {
        Self{challenge,deadline,invalidated:false,result:None,releasing:false,released:false,wrong:0,wrong_pair:None,expired:None,confirm_challenge:None,confirmed:false,permit:false,consumed:false}
    }
    pub(crate) fn same_document(&self)->bool{!self.invalidated}
    pub(crate) fn valid(&self)->bool{self.same_document()&&Instant::now()<self.deadline}
    pub(crate) fn result(&self)->Option<(String,String)>{if self.valid(){self.result.clone()}else{None}}
    pub(crate) fn expect_release(&mut self){self.releasing=true}
    pub(crate) fn released(&self)->bool{self.valid()&&self.released}
    pub(crate) fn wrong_count(&self)->usize{self.wrong}
    pub(crate) fn wrong_observation(&self)->Option<(String,String)>{self.wrong_pair.clone()}
    pub(crate) fn expired_observation(&self)->Option<(String,String)>{self.expired.clone()}
    pub(crate) fn expect_confirmation(&mut self,challenge:String)->bool{
        if !self.valid()||self.result.is_none()||self.releasing||self.confirm_challenge.is_some(){return false}
        if challenge==self.challenge{return false}
        self.confirm_challenge=Some(challenge);true
    }
    pub(crate) fn confirmed(&self)->bool{self.valid()&&self.confirmed}
    fn grant(&mut self,close_id:&str,revision:&str)->bool {
        if !self.confirmed()||self.releasing||self.released||self.challenge!=close_id
            || self.result.as_ref().is_none_or(|(_,rev)|rev!=revision)
            || self.wrong!=0||self.expired.is_some()||self.permit||self.consumed{return false}
        self.permit=true;true
    }
    pub(crate) fn consume(&mut self)->bool{
        if !self.confirmed()||self.releasing||self.released||!self.permit||self.consumed
            || self.confirm_challenge.is_none()||self.result.is_none()||self.wrong!=0||self.expired.is_some(){return false}
        self.permit=false;self.consumed=true;true
    }
    pub(crate) fn consumed(&self)->bool{self.consumed}
    fn receive(&mut self, dest:&tauri::Url) {
        // A reload/replacement of the current document invalidates evidence.
        if dest.path()=="/"{self.invalidated=true;return}
        if self.invalidated{return}
        // A new independent exact challenge confirms actual frozen state
        // after seal; neither confirmation nor page receipts create a permit.
        if dest.path().starts_with("/__studio_fixture_confirmed_"){
            if self.valid() && !self.releasing && !self.confirmed && self.result.is_some(){
                if let Some(confirm_id)=&self.confirm_challenge {
                    if dest.path()==format!("/__studio_fixture_confirmed_{}_{}",self.challenge,confirm_id)
                        && dest.fragment().is_none(){
                        let rows=dest.query_pairs().collect::<Vec<_>>();
                        if let [workspace,revision]=rows.as_slice(){
                            if workspace.0=="workspace"&&workspace.1=="maya-fbx"&&revision.0=="revision"
                                && self.result.as_ref().is_some_and(|(_,rev)|revision.1.as_ref()==rev){
                                self.confirmed=true;
                                return
                            }
                        }
                    }
                }
            }
            // Unknown, malformed or replayed confirmation is not an alternate
            // path to a permit. Fail closed for this exact document attempt.
            self.invalidated=true;
            return
        }
        if self.valid() && self.releasing && self.result.is_some()
            && dest.path()==format!("/__studio_fixture_released_{}",self.challenge)
            && dest.query().is_none() && dest.fragment().is_none(){self.released=true;return}
        let Some(challenge)=dest.path().strip_prefix("/__studio_fixture_checkpoint_") else{return};
        if dest.fragment().is_some()||challenge.len()!=32
            || !challenge.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)){return}
        let rows=dest.query_pairs().collect::<Vec<_>>();
        let [workspace,old,new]=rows.as_slice() else{return};
        let rev=|s:&str,prefix:&str|s.strip_prefix(prefix).is_some_and(|h|
            h.len()==64&&h.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)));
        if workspace.0!="workspace"||workspace.1!="maya-fbx"||old.0!="old"||new.0!="revision"
            || !(rev(&old.1,"stored:")||rev(&old.1,"new:"))||!rev(&new.1,"stored:")||old.1==new.1{return}
        let pair=(old.1.to_string(),new.1.to_string());
        if challenge!=self.challenge {
            if self.valid(){
                self.wrong=self.wrong.saturating_add(1);
                if self.wrong_pair.is_none(){self.wrong_pair=Some(pair)}
            }
            return
        }
        if !self.valid(){
            if self.expired.is_none(){self.expired=Some(pair)}
            return
        }
        if self.result.is_none(){self.result=Some(pair)}
    }
}
#[cfg(all(test,feature="owner-window-fixture"))]
mod fixture_permit_tests{
    use super::*;
    const CLOSE:&str="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    const SECOND:&str="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    fn path_url(path:&str)->tauri::Url {
        tauri::Url::parse(&format!("http://127.0.0.1:12345{path}")).unwrap()
    }
    fn revision()->String {format!("stored:{}","d".repeat(64))}
    fn candidate()->String{format!("/__studio_fixture_checkpoint_{CLOSE}?workspace=maya-fbx&old=new:{}&revision={}","c".repeat(64),revision())}
    fn confirmation()->String{format!("/__studio_fixture_confirmed_{CLOSE}_{SECOND}?workspace=maya-fbx&revision={}",revision())}
    fn fixture()->FixtureCheckpoint {FixtureCheckpoint::new(CLOSE.into(),Instant::now()+Duration::from_secs(2))}
    fn confirmed()->FixtureCheckpoint {
        let mut c=fixture();
        c.receive(&path_url(&candidate()));
        assert!(c.expect_confirmation(SECOND.into()));
        c.receive(&path_url(&confirmation()));
        assert!(c.confirmed());
        c
    }
    #[test]
    fn proof_is_not_permission_and_consumption_is_one_shot(){
        let mut c=fixture();
        c.receive(&path_url(&candidate()));
        assert!(!c.grant(CLOSE,&revision()));assert!(!c.consume());
        assert!(c.expect_confirmation(SECOND.into()));
        c.receive(&path_url(&confirmation().replace(SECOND,"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee")));
        assert!(!c.confirmed());assert!(!c.grant(CLOSE,&revision()));
        c.receive(&path_url(&confirmation()));
        assert!(!c.confirmed());assert!(!c.consume());
        let mut c=confirmed();
        assert!(c.confirmed());assert!(!c.consume());
        assert!(!c.grant(CLOSE,"stored:wrong"));
        assert!(c.grant(CLOSE,&revision()));assert!(c.consume());
        assert!(!c.consume());assert!(!c.grant(CLOSE,&revision()));
    }
    #[test]
    fn post_grant_wrong_navigation_reload_and_expiry_revoke_permit(){
        let mut wrong=confirmed();
        assert!(wrong.grant(CLOSE,&revision()));
        wrong.receive(&path_url(&candidate().replace(CLOSE,"ffffffffffffffffffffffffffffffff")));
        assert!(!wrong.consume());
        let mut replay=confirmed();
        assert!(replay.grant(CLOSE,&revision()));
        replay.receive(&path_url(&confirmation()));
        assert!(!replay.consume());
        let mut reload=confirmed();
        assert!(reload.grant(CLOSE,&revision()));
        reload.receive(&path_url("/"));
        assert!(!reload.consume());
        let mut expired=confirmed();
        assert!(expired.grant(CLOSE,&revision()));
        expired.deadline=Instant::now();
        assert!(!expired.consume());
    }
}

impl Attempt {
    pub fn new(project_only:bool)->Arc<Self>{
        Arc::new(Self{state:AtomicU8::new(0),signed:AtomicBool::new(false),
            destroyed:AtomicBool::new(false),port:Mutex::new(None),
            label:if project_only {"project-authoring-fallback"}else{"project-authoring"},
            #[cfg(feature="owner-window-fixture")]
            checkpoint:Mutex::new(None),
            #[cfg(feature="owner-window-fixture")]
            fixture_managed_exit:AtomicBool::new(false),
            #[cfg(feature="owner-window-dev")]
            dev_close:Mutex::new(None),
            #[cfg(feature="owner-window-dev")]
            dev_ci:AtomicBool::new(false),
            #[cfg(feature="owner-window-dev")]
            dev_ci_draft:AtomicBool::new(false),
            #[cfg(feature="owner-window-dev")]
            dev_ci_saved:AtomicBool::new(false)})
    }
    pub fn ready(&self)->bool{self.state.load(Ordering::Acquire)==1}
    pub fn retire(&self)->bool{self.state.compare_exchange(0,2,Ordering::AcqRel,Ordering::Acquire).is_ok()}
    fn retired(&self)->bool{self.state.load(Ordering::Acquire)==2}
    fn confirm(&self){let _=self.state.compare_exchange(0,1,Ordering::AcqRel,Ordering::Acquire);}
}

impl Session {
    #[cfg(feature="owner-window-fixture")]
    pub(crate) fn running_fixture_now(&self)->bool{
        self.0.try_lock().ok().is_some_and(|mut slot|slot.as_mut().is_some_and(|child|
            child.1.as_ref().is_some_and(|broker|!broker.failed()) && matches!(child.0.try_wait(),Ok(None))))
    }
    pub fn running(&self) -> Option<bool> {
        let mut slot = self.0.lock().ok()?;
        let child = slot.as_mut()?;
        Some(!child.1.as_ref().is_some_and(|broker| broker.failed()) && matches!(child.0.try_wait(), Ok(None)))
    }
}

impl ChildGuard {
    #[cfg(feature="owner-window-fixture")]
    pub(crate) fn shutdown_fixture_gracefully(&mut self,deadline:Instant)->bool {
        if let Some(broker)=self.1.take(){broker.stop();}
        drop(self.0.stdin.take());
        while Instant::now()<deadline {
            match self.0.try_wait(){
                Ok(Some(status))=>return status.success(),
                Ok(None)=>thread::sleep(Duration::from_millis(25)),
                Err(_)=>return false,
            }
        }
        false // fixture drop still cleans up on test failure; no kill-based pass.
    }
    /// Must prove the owned process has exited before another writer is launched.
    pub fn shutdown(&mut self)->bool {
        if let Some(broker)=self.1.take(){broker.stop();}
        drop(self.0.stdin.take()); // EOF requests graceful shutdown; never leave an orphan.
        let until=Instant::now()+Duration::from_secs(2);
        while Instant::now()<until {
            if matches!(self.0.try_wait(),Ok(Some(_))){return true}
            thread::sleep(Duration::from_millis(25));
        }
        let _=self.0.kill();
        let until=Instant::now()+Duration::from_secs(2);
        while Instant::now()<until {
            if matches!(self.0.try_wait(),Ok(Some(_))){return true}
            thread::sleep(Duration::from_millis(25));
        }
        matches!(self.0.try_wait(),Ok(Some(_)))
    }
}
impl Drop for ChildGuard {
    fn drop(&mut self) {let _=self.shutdown();}
}
fn pinned(root:&Path,relative:&str)->Result<PathBuf,String>{
    let file=root.join(relative).canonicalize().map_err(|_| format!("找不到项目文件：{relative}"))?;
    if !file.starts_with(root)||!file.is_file(){return Err(format!("项目文件位置无效：{relative}"))}
    Ok(file)
}
fn checkout(developer_owner:bool)->Result<PathBuf,String>{
    let exe=env::current_exe().and_then(fs::canonicalize).map_err(|_|"无法定位 EXE")?;
    let relative=if developer_owner {"launchers/windows/native/ZgyWorkflowStudio.DevOwner.exe"}else{"launchers/windows/native/ZgyWorkflowStudio.exe"};
    if !exe.ends_with(Path::new(relative)){return Err("请从项目的独立指定启动路径运行".into())}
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
type Handshake = fn(String, String) -> Result<protocol::Session, &'static str>;

fn open(handshake_factory: Handshake,developer_owner:bool)->Result<(ChildGuard,protocol::Ready,String,bool),String>{
    let root=checkout(developer_owner)?; let expected=version(&root)?;
    if developer_owner && expected!=env!("CARGO_PKG_VERSION"){
        return Err("开发者 EXE 与项目核心版本不一致，请显式重新构建".into())
    }
    let python=pinned(&root,".venv/Scripts/python.exe")?;
    let entry=pinned(&root,"tools/studio_native_authoring.py")?;
    let mut random=[0u8;16]; getrandom::fill(&mut random).map_err(|_|"无法创建启动握手")?;
    let nonce=random.iter().map(|b|format!("{b:02x}")).collect::<String>();
    let mut handshake=handshake_factory(nonce.clone(),expected).map_err(|_|"启动身份无效")?;
    let mut cmd=Command::new(python);
    cmd.args(["-I","-S","-B"]).arg(entry);
    if developer_owner {cmd.arg("--developer-owner");}
    cmd.current_dir(root).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)] { use std::os::windows::process::CommandExt; cmd.creation_flags(0x08000000); }
    let mut guard=ChildGuard(cmd.spawn().map_err(|_|"无法启动项目 Python")?,None);
    let out=guard.0.stdout.take().ok_or("无法读取启动结果")?;
    let input=guard.0.stdin.take().ok_or("启动管道未连接")?;
    let pipes=protocol::broker::PrivatePipes::new(out,input);
    let ready=pipes.startup(&mut handshake,Duration::from_secs(25))
        .map_err(|_|"项目验签或启动握手失败")?;
    // The private broker now owns both endpoints; the WebView receives only
    // the fixed authoring origin and never obtains a process or verifier IPC.
    let expected_manager=handshake.has_issuer() && ready.resource_status!="readiness_rollback";
    guard.1=Some(pipes.broker(handshake));
    Ok((guard,ready,nonce,expected_manager))
}
// Stable smoke-stage exit codes disclose no paths, token, key or raw frame.
pub fn start(handle:AppHandle,smoke:bool,expected_resource_status:Option<&str>,
             attempt:Arc<Attempt>,project_only:bool,old_port:Option<u16>)->Result<(),(i32,String)>{
    // Normal launch always uses P3, including project-only recovery.
    let handshake: Handshake = if project_only {protocol::Session::new_project_only}
                               else {protocol::Session::new_broker};
    start_with(handle, smoke, expected_resource_status, attempt, project_only, old_port, handshake,false)
}

#[cfg(feature="owner-window-fixture")]
pub(crate) fn start_owner_fixture(handle:AppHandle, attempt:Arc<Attempt>)->Result<(),(i32,String)> {
    attempt.fixture_managed_exit.store(true,Ordering::Release);
    start_with(handle, true, Some("publisher_unconfigured"), attempt, false, None, protocol::Session::new_owner,false)
}

#[cfg(feature="owner-window-dev")]
pub(crate) fn start_owner_dev(handle:AppHandle,attempt:Arc<Attempt>)->Result<(),(i32,String)>{
    attempt.fixture_managed_exit.store(true,Ordering::Release);
    start_with(handle, false, Some("publisher_unconfigured"), attempt, false, None, protocol::Session::new_owner,true)
}

#[cfg(feature="owner-window-dev")]
impl Session {
    pub(crate) fn finish_dev_gracefully(&self,deadline:Instant)->bool{
        let Ok(mut slot)=self.0.lock() else{return false};
        let success=slot.as_mut().is_some_and(|guard|guard.shutdown_fixture_gracefully(deadline));
        // On timeout retain the self-owned guard; do not use its forceful
        // Drop fallback merely because the developer cleanup was slow.
        if success{let _=slot.take();}
        success
    }
    pub(crate) fn reap_dev_if_exited(&self)->bool{
        let Ok(mut slot)=self.0.try_lock() else{return false};
        if slot.is_none(){return true}
        if slot.as_mut().is_some_and(|guard|matches!(guard.0.try_wait(),Ok(Some(_)))){
            let _=slot.take();return true
        }
        false
    }
    pub(crate) fn dev_checkpoint(&self,action:protocol::owner::CloseAction,id:&str,
        workspace:&str,revision:&str,deadline:Instant)->Result<protocol::owner::CloseStatus,&'static str>{
        use protocol::owner::CloseRequest;
        let slot=self.0.lock().map_err(|_|"session unavailable")?;
        let broker=slot.as_ref().and_then(|child|child.1.as_ref()).ok_or("broker unavailable")?;
        Ok(broker.close_control_fixture(deadline,CloseRequest::for_checkpoint(action,id.into(),workspace.into(),revision.into())?)?.status())
    }
}

#[cfg(feature="owner-window-fixture")]
impl Session {
    /// The fixture has one private owner; no production close authorization.
    pub(crate) fn arm_fixture(&self, close_id:String,deadline:Instant)->Result<(), &'static str> {
        use protocol::owner::{CloseRequest, CloseStatus};
        let slot=self.0.lock().map_err(|_|"session unavailable")?;
        let broker=slot.as_ref().and_then(|child|child.1.as_ref()).ok_or("broker unavailable")?;
        let reply=broker.close_control_fixture(deadline,CloseRequest::arm(close_id)?)?;
        if reply.status()!=CloseStatus::Armed { return Err("owner refused arm") }
        Ok(())
    }

    // No prepare endpoint is reachable outside this isolated example.
    // The caller must already have obtained the bound current page checkpoint.
    pub(crate) fn checkpoint_fixture(&self, action:protocol::owner::CloseAction, close_id:String,
        revision:String,deadline:Instant)->Result<protocol::owner::CloseStatus,&'static str>{
        use protocol::owner::CloseRequest;
        let slot=self.0.lock().map_err(|_|"session unavailable")?;
        let broker=slot.as_ref().and_then(|child|child.1.as_ref()).ok_or("broker unavailable")?;
        Ok(broker.close_control_fixture(deadline,CloseRequest::for_checkpoint(action,close_id,"maya-fbx".into(),revision)?)?.status())
    }
    // The final independent exact status uses the same private authenticated
    // pipe and the original deadline. Only this isolated native owner can
    // arm the one-shot native-window permit after a fresh page confirmation.
    pub(crate) fn permit_fixture_close(&self,attempt:&Attempt,close_id:&str,revision:&str,deadline:Instant)
        ->Result<(),&'static str>{
        use protocol::owner::{CloseAction,CloseStatus};
        if !attempt.fixture_managed_exit.load(Ordering::Acquire)||!attempt.ready()
            ||attempt.destroyed.load(Ordering::Acquire)||Instant::now()>=deadline{return Err("fixture close unavailable")}
        if self.checkpoint_fixture(CloseAction::Status,close_id.into(),revision.into(),deadline)?!=CloseStatus::Sealed{
            return Err("fixture final status not sealed")
        }
        if Instant::now()>=deadline||!self.running_fixture_now()||attempt.destroyed.load(Ordering::Acquire){
            return Err("fixture close expired or sidecar disconnected")
        }
        let mut c=attempt.checkpoint.lock().map_err(|_|"close fixture state unavailable")?;
        if !c.as_mut().is_some_and(|c|c.deadline==deadline&&c.grant(close_id,revision)){
            return Err("fixture confirmation did not authorize close")
        }
        Ok(())
    }

}

fn start_with(handle:AppHandle,smoke:bool,expected_resource_status:Option<&str>,
              attempt:Arc<Attempt>,project_only:bool,old_port:Option<u16>,handshake:Handshake,developer_owner:bool)->Result<(),(i32,String)>{
    {
        let state=handle.state::<Session>();
        let slot=state.0.lock().map_err(|_|(4,"项目进程状态异常".to_owned()))?;
        if slot.is_some(){return Err((4,"旧项目进程仍在运行".into()))}
    }
    let (guard,ready,nonce,expected_manager)=open(handshake,developer_owner).map_err(|e|(4,e))?;
    attempt.signed.store(ready.resource_status=="verified_snapshot",Ordering::Release);
    *attempt.port.lock().map_err(|_|(4,"项目启动状态异常".to_owned()))?=Some(ready.port);
    if old_port==Some(ready.port){return Err((4,"恢复入口必须使用新端口".into()))}
    if expected_resource_status.is_some_and(|status|status!=ready.resource_status){return Err((5,"资源验收状态不匹配".into()))}
    let version=ready.version.clone(); let port=ready.port;
    let url=tauri::Url::parse(&format!("http://127.0.0.1:{port}/")).map_err(|_|(4,"无效的本机入口".to_owned()))?;
    let marker=format!("/__studio_native_ready_{nonce}");
    let origin=url.origin(); let nav=Arc::clone(&attempt);
    // Signal by intercepting an exact one-time navigation. No remote Tauri capability or IPC.
    let resource_check=if let Some(resource)=&ready.resource {
        format!(r#"meta('studio-resource-version')==={rv:?} &&
        meta('studio-ui-kit-version')==={kit:?} && meta('studio-ui-kit-commit')==={commit:?} &&
        meta('studio-resource-manifest')==={digest:?} && meta('studio-resource-native-api')==='1'"#,
        rv=resource.resource_version,kit=resource.kit_version,commit=resource.kit_commit,digest=resource.manifest_sha256)
    }else {
        "!q('meta[name=studio-resource-version]') && !q('meta[name=studio-resource-manifest]') && !q('meta[name=studio-resource-native-api]')".to_owned()
    };
    let manager_check=if expected_manager {
        "meta('studio-resource-manager')==='enabled' && meta('studio-native-resource-manager')==='enabled'"
    } else {
        "!q('meta[name=studio-resource-manager]') && !q('meta[name=studio-native-resource-manager]')"
    };
    let developer_check=if developer_owner {"meta('studio-owner-dev')==='enabled' && typeof window.__STUDIO_DEV_OWNER_CLOSE__?.begin==='function' && typeof window.__STUDIO_DEV_OWNER_CLOSE__?.confirm==='function' && typeof window.__STUDIO_DEV_OWNER_CLOSE__?.release==='function'"} else {"!q('meta[name=studio-owner-dev]')"};
    let probe=format!(r#"(()=>{{if(window.top!==window||location.href!=={homepage:?})return;
    const id=setInterval(()=>{{const q=s=>document.querySelector(s);const meta=n=>q('meta[name="'+n+'"]')?.content;
    if(q('meta[name="studio-session"]')?.content &&
       meta('studio-core-version')==={version:?} &&
       meta('studio-resource-status')==={status:?} && ({resource_check}) && ({developer_check}) &&
       ({manager_check}) &&
       meta('studio-ui-kit-version') && q('.statusbar')?.textContent?.includes('Web UI Kit '+meta('studio-ui-kit-version')) &&
       !q('meta[name="studio-execution"][content="enabled"]') &&
       q('.brand small')?.textContent?.split(' · ')[0]==={version:?} &&
       q('.statusbar')?.textContent?.includes('本机工作流基座已连接') &&
       q('[data-testid="library-category"]') && q('.workspace') && (!{smoke} || q('.zgy-gnode'))){{
       clearInterval(id);location.assign({marker:?});}}
    }},100);setTimeout(()=>clearInterval(id),18000);}})();"#,homepage=url.as_str(),status=ready.resource_status);
    {
        let state=handle.state::<Session>();let mut slot=state.0.lock().map_err(|_|(4,"项目进程状态异常".to_owned()))?;
        if slot.is_some(){return Err((4,"旧项目进程仍在运行".into()))}
        *slot=Some(guard);
    }
    let window=WebviewWindowBuilder::new(&handle,attempt.label,WebviewUrl::External(url))
        .title(if project_only {format!("Zgy Workflow Studio · 项目 {version} · 已回退项目资源")} else {format!("Zgy Workflow Studio · 项目 {version}")})
        .visible(false).inner_size(1280.,800.)
        .initialization_script(&probe)
        .on_navigation(move |dest|{
            if nav.retired()||dest.origin()!=origin{return false}
            if dest.path()==marker && dest.query().is_none() && dest.fragment().is_none() {
                nav.confirm();
                return false;
            }
            #[cfg(feature="owner-window-fixture")]
            if nav.ready(){
                if let Ok(mut checkpoint)=nav.checkpoint.lock(){
                    if let Some(c)=checkpoint.as_mut(){c.receive(dest);}
                }
            }
            #[cfg(feature="owner-window-dev")]
            if developer_owner && nav.ready() {
                if nav.dev_ci.load(Ordering::Acquire)&&dest.query().is_none()&&dest.fragment().is_none(){
                    if dest.path()=="/__studio_dev_ci_draft_ready"{nav.dev_ci_draft.store(true,Ordering::Release);return false}
                    if dest.path()=="/__studio_dev_ci_saved"{nav.dev_ci_saved.store(true,Ordering::Release);return false}
                }
                if let Ok(mut state)=nav.dev_close.lock(){
                    if let Some(c)=state.as_mut(){c.receive(dest);}
                }
                // Once the developer page reports ready, never replace the
                // current document through navigation. A fresh project is
                // deliberately reopened by the developer in a new session.
                return false
            }
            dest.path()=="/" && dest.query().is_none()
        }).on_new_window(|_,_|tauri::webview::NewWindowResponse::Deny)
        .build().map_err(|e|(6,e.to_string()))?;
    let close=handle.clone(); window.on_window_event(move |event|{
        if matches!(event,tauri::WindowEvent::Destroyed){
            attempt.destroyed.store(true,Ordering::Release);
            #[cfg(feature="owner-window-fixture")]
            if attempt.fixture_managed_exit.load(Ordering::Acquire){return}
            if attempt.ready(){close.exit(0);}
        }
    });
    Ok(())
}
