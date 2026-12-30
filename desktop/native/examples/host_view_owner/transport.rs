use std::{
    io::{BufRead, BufReader, Read, Write},
    path::Path,
    process::{Child, ChildStdin, Command, Stdio},
    sync::{Arc, Mutex, atomic::{AtomicU8,Ordering}, mpsc::{self,Receiver}},
    thread,
    time::{Duration,Instant},
};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use serde_json::{json,Value};
pub(super) type Trial<T> = Result<T,&'static str>;
const MAX_FRAME:usize=128*1024;
fn random_id()->Trial<String>{
    let mut bytes=[0u8;16];getrandom::fill(&mut bytes).map_err(|_|"random unavailable")?;
    Ok(bytes.iter().map(|b|format!("{b:02x}")).collect())
}
fn id_valid(s:&str)->bool{s.len()==32&&s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))}
pub(super) fn deadline()->Instant{Instant::now()+Duration::from_secs(8)}
#[derive(Clone,Copy,PartialEq,Eq)]
pub(super) enum PeerRole{SyntheticHost,OwnerA,OwnerB}
impl PeerRole{
    fn name(self)->&'static str{match self{Self::SyntheticHost=>"synthetic host",Self::OwnerA=>"owner A",Self::OwnerB=>"owner B"}}
    fn entry(self)->&'static str{match self{Self::SyntheticHost=>"bridge_native_owner_synthetic_host.py",_=>"bridge_owner_fixture.py"}}
}
// Only an actual clean pipe EOF marks the reader complete; invalid frames or
// I/O failure must not be mistaken for successful teardown.
const READING:u8=0;
const CLEAN_EOF:u8=1;
const READER_FAILURE:u8=2;
fn drained_rx(rx:&Receiver<Vec<u8>>)->bool{matches!(rx.try_recv(),Err(mpsc::TryRecvError::Disconnected))}
pub(super) struct Peer{child:Child,input:Option<ChildStdin>,rx:Receiver<Vec<u8>>,
    reader_state:Arc<AtomicU8>,reader:Option<thread::JoinHandle<()>>,role:PeerRole,finished:bool}
impl Peer{
    pub(super) fn spawn(root:&Path,role:PeerRole)->Trial<Self>{
        let python=if cfg!(windows){root.join(".venv").join("Scripts").join("python.exe")}
            else{root.join(".venv").join("bin").join("python")};
        let fixed=root.join("tests").join(role.entry());
        let mut child=Command::new(python).args(["-I","-S","-B"]).arg(fixed)
            .current_dir(root).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null())
            .spawn().map_err(|_|"private child startup failed")?;
        let input=child.stdin.take().ok_or("private child input absent")?;
        let output=child.stdout.take().ok_or("private child output absent")?;
        let(tx,rx)=mpsc::sync_channel(2);
        let reader_state=Arc::new(AtomicU8::new(READING));let state=reader_state.clone();
        let reader=thread::spawn(move||{
            let mut reader=BufReader::new(output);
            let end=loop{
                let mut line=Vec::new();
                let n=match (&mut reader).take((MAX_FRAME+2) as u64).read_until(b'\n',&mut line){Ok(n)=>n,Err(_)=>break READER_FAILURE};
                if n==0{break CLEAN_EOF}
                if n>MAX_FRAME+1||line.pop()!=Some(b'\n')||tx.try_send(line).is_err(){break READER_FAILURE}
            };
            state.store(end,Ordering::Release);
        });
        Ok(Self{child,input:Some(input),rx,reader_state,reader:Some(reader),role,finished:false})
    }
    fn send(&mut self,msg:&Value)->Trial<()>{
        let mut raw=serde_json::to_vec(msg).map_err(|_|"private message encode failed")?;
        if raw.len()>MAX_FRAME{return Err("private request too large")}
        raw.push(b'\n');self.raw(&raw)
    }
    pub(super) fn raw(&mut self,raw:&[u8])->Trial<()>{
        self.input.as_mut().ok_or("closed private pipe")?.write_all(raw).map_err(|_|"private pipe write failed")
    }
    pub(super) fn recv<T:DeserializeOwned>(&self)->Trial<T>{
        let data=self.rx.recv_timeout(Duration::from_secs(8)).map_err(|_|"private pipe reply missing")?;
        serde_json::from_slice(&data).map_err(|_|"private reply schema mismatch")
    }
    pub(super) fn finish(&mut self)->Trial<()>{
        let role=self.role.name();eprintln!("Host-view cleanup [{role}]: closing owned stdin");
        self.input.take();
        // One absolute deadline, as before. The owned process must really exit
        // 0 AND its stdout must reach clean EOF with no unsolicited frames.
        let end=deadline();let mut exited=false;
        while Instant::now()<end{
            if !exited{
                if let Some(s)=self.child.try_wait().map_err(|_|"private child wait failed")?{
                    if !s.success(){
                        eprintln!("Host-view cleanup [{role}]: child exited unsuccessfully");
                        return Err("private child exited unsuccessfully")
                    }
                    exited=true;
                }
            }
            let state=self.reader_state.load(Ordering::Acquire);
            if state==READER_FAILURE||self.rx.try_recv().is_ok(){
                eprintln!("Host-view cleanup [{role}]: unexpected stdout during EOF");
                return Err("private child stdout invalid at cleanup")
            }
            if exited&&state==CLEAN_EOF{
                if let Some(reader)=self.reader.take(){reader.join().map_err(|_|"private reader join failed")?}
                if !drained_rx(&self.rx){
                    eprintln!("Host-view cleanup [{role}]: unread stdout after reader joined");
                    return Err("private child stdout invalid at cleanup")
                }
                self.finished=true;eprintln!("Host-view cleanup [{role}]: exit=0, stdout EOF, reader joined");
                return Ok(())
            }
            thread::sleep(Duration::from_millis(15));
        }
        eprintln!("Host-view cleanup [{role}]: deadline, exit0={exited}, stdout_eof={}",
            self.reader_state.load(Ordering::Acquire)==CLEAN_EOF);
        Err("private child failed to exit on EOF")
    }
}
impl Drop for Peer{
    fn drop(&mut self){if !self.finished{self.input.take();let _=self.child.kill();let _=self.child.wait();}}
}

#[derive(Deserialize)]#[serde(deny_unknown_fields)]
pub(super) struct SyntheticReady{pub(super) kind:String,pub(super) port:u16,pub(super) pairing_code:String}
#[derive(Deserialize)]#[serde(deny_unknown_fields)]
pub(super) struct SyntheticChanged{pub(super) kind:String}
#[derive(Deserialize)]#[serde(deny_unknown_fields)]
struct OwnerReady{kind:String,nonce:String,window:String}
#[derive(Deserialize,Serialize,PartialEq)]#[serde(rename_all="lowercase")]
enum Host{Blender,Maya}
#[derive(Deserialize,Serialize,PartialEq)]#[serde(rename_all="lowercase")]
enum Mode{Object,Other}
#[derive(Deserialize,Serialize,PartialEq)]#[serde(rename_all="kebab-case")]
enum Format{Fbx,ObjSnapshot}
#[derive(Deserialize,Serialize,PartialEq)]#[serde(rename_all="snake_case")]
enum Status{Eligible,Missing,Hidden,Unselectable,NotMesh}
#[derive(Deserialize,Serialize)]#[serde(deny_unknown_fields)]
struct Check{index:u16,format:Format,status:Status}
fn present_option<'de,D,T>(d:D)->Result<Option<T>,D::Error>
where D:serde::Deserializer<'de>,T:Deserialize<'de>{Option::<T>::deserialize(d)}
#[derive(Deserialize,Serialize)]#[serde(tag="kind",rename_all="lowercase",deny_unknown_fields)]
pub(super) enum View{
    Paired{host:Host,report:bool,targets:bool},
    Snapshot{host:Host,mode:Mode,saved:bool,#[serde(deserialize_with="present_option")]dirty:Option<bool>,
        frame:f64,playback:[f64;2],fps:f64,selection_count:u64,selection_truncated:bool},
    Report{host:Host,meshes:u32,cameras:u32,armatures:u32,libraries:u32},
    Targets{host:Host,checks:Vec<Check>},
    Disconnected,
}
impl View{
    pub(super) fn valid(&self)->bool{match self{
        Self::Paired{host,report,targets}=>(*host==Host::Blender || (!report&&!targets))&&(!targets||*report),
        Self::Snapshot{frame,playback,fps,selection_count,..}=>
            [*frame,playback[0],playback[1]].iter().all(|n|n.is_finite()&&n.abs()<=1e9)&&
            playback[0]<=playback[1]&&fps.is_finite()&&*fps>0.&&*fps<=1e6&&*selection_count<=100_000_000,
        Self::Report{host,meshes,cameras,armatures,libraries}=>*host==Host::Blender&&
            [meshes,cameras,armatures,libraries].iter().all(|n|**n<=100_000),
        Self::Targets{host,checks}=>*host==Host::Blender&&(1..=128).contains(&checks.len())&&
            checks.iter().enumerate().all(|(i,r)|r.index as usize==i+1&&(r.status!=Status::NotMesh||r.format==Format::ObjSnapshot)),
        Self::Disconnected=>true,
    }}
}
#[derive(Deserialize)]#[serde(deny_unknown_fields)]
pub(super) struct Reply{
    pub(super) nonce:String,pub(super) window:String,pub(super) id:String,pub(super) ok:bool,
    #[serde(deserialize_with="present_option")]pub(super) view:Option<View>,
    #[serde(deserialize_with="present_option")]receipt:Option<String>,
    #[serde(deserialize_with="present_option")]error:Option<String>,
}
impl Reply{
    fn validate(&self,nonce:&str,window:&str,id:&str)->Trial<()>{
        if self.nonce!=nonce||self.window!=window||self.id!=id{return Err("private owner scope mismatch")}
        if self.ok {
            let view=self.view.as_ref().ok_or("owner view missing")?;
            let needs=matches!(view,View::Snapshot{..}|View::Report{..}|View::Targets{..});
            if !view.valid()||self.error.is_some()||needs!=self.receipt.is_some()||
                self.receipt.as_ref().is_some_and(|r|!id_valid(r)){return Err("owner view invalid")}
        }else if self.view.is_some()||self.receipt.is_some()||
            !self.error.as_deref().is_some_and(|s|matches!(s,"scope"|"invalid"|"closed"|"replay"|"unpaired"|"stale"|"unsupported"|"mode"|"scene_changed"|"session"|"disconnected"|"busy"|"host_read"|"report_limit"|"auth")){
                return Err("private failure invalid")
            }
        Ok(())
    }
    pub(super) fn expect_error(&self,error:&str)->Trial<()>{if !self.ok&&self.error.as_deref()==Some(error){Ok(())}else{Err("expected private rejection absent")}}
    pub(super) fn receipt(&self)->Trial<String>{self.receipt.clone().ok_or("receipt missing")}
}
pub(super) struct Owner{pub(super) peer:Peer,pub(super) nonce:String,pub(super) window:String,pub(super) latest:Arc<Mutex<Option<(String,Instant)>>>}
impl Owner{
    pub(super) fn new(root:&Path,role:PeerRole)->Trial<Self>{
        if role==PeerRole::SyntheticHost{return Err("unexpected private owner role")}
        let mut peer=Peer::spawn(root,role)?;
        let nonce=random_id()?;let window=random_id()?;
        peer.send(&json!({"kind":"host-view-fixture","nonce":nonce,"window":window}))?;
        let ready:OwnerReady=peer.recv()?;
        if ready.kind!="host-view-fixture-ready"||ready.nonce!=nonce||ready.window!=window{return Err("owner handshake mismatch")}
        Ok(Self{peer,nonce,window,latest:Arc::new(Mutex::new(None))})
    }
    pub(super) fn call(&mut self,op:&str,body:Value,foreign:Option<&str>)->Trial<Reply>{
        *self.latest.lock().map_err(|_|"owner state unavailable")?=None;
        let id=random_id()?;
        self.peer.send(&json!({"nonce":self.nonce,"window":foreign.unwrap_or(&self.window),"id":id,"op":op,"body":body}))?;
        let r:Reply=self.peer.recv()?;r.validate(&self.nonce,&self.window,&id)?;
        if r.ok && !matches!((op,r.view.as_ref()),("pair",Some(View::Paired{..}))|
            ("read",Some(View::Snapshot{..}))|("report",Some(View::Report{..}))|
            ("check",Some(View::Targets{..}))|("disconnect",Some(View::Disconnected))){
            return Err("owner result operation mismatch")
        }
        if r.ok {
            match r.view.as_ref(){
                Some(View::Paired{host,..})|Some(View::Snapshot{host,..}) if *host!=Host::Blender=>
                    return Err("owner host mismatch"),
                Some(View::Targets{checks,..})=>{
                    let asked=body["checks"].as_array().ok_or("target request absent")?;
                    if asked.len()!=checks.len()||asked.iter().zip(checks).any(|(req,row)|{
                        req["format"].as_str()!=Some(match row.format{Format::Fbx=>"fbx",Format::ObjSnapshot=>"obj-snapshot"})
                    }){return Err("target projection order mismatch")}
                },
                _=>{}
            }
        }
        *self.latest.lock().map_err(|_|"owner state unavailable")?=Some((id,deadline()));
        Ok(r)
    }
    pub(super) fn pair(&mut self,code:&str)->Trial<Reply>{self.call("pair",json!({"host":"blender","pairing_code":code}),None)}
}

#[cfg(test)]
mod tests {
    use super::*;
    fn test_reply(view:Value)->Value{json!({"nonce":"a".repeat(32),"window":"b".repeat(32),"id":"c".repeat(32),"ok":true,
        "view":view,"receipt":"d".repeat(32),"error":null})}
    #[test]
    fn clean_reader_end_rejects_any_unconsumed_frame(){
        let(tx,rx)=mpsc::sync_channel(2);
        tx.send(b"unexpected fixture frame".to_vec()).unwrap();drop(tx);
        assert!(!drained_rx(&rx));
        let(tx,rx)=mpsc::sync_channel(2);drop(tx);
        assert!(drained_rx(&rx));
    }

    #[test]
    fn validates_exact_view_and_rejects_secret_fields(){
        let receipt=test_reply(json!({"kind":"report","host":"blender","meshes":4,"cameras":1,"armatures":0,"libraries":0}));
        let r:Reply=serde_json::from_value(receipt.clone()).unwrap();
        assert!(r.validate(&"a".repeat(32),&"b".repeat(32),&"c".repeat(32)).is_ok());
        assert!(r.validate(&"a".repeat(32),&"c".repeat(32),&"c".repeat(32)).is_err());
        let mut extra=receipt.clone();extra["view"]["path"]=json!("fixture");
        assert!(serde_json::from_value::<Reply>(extra).is_err());
        let mut missing=receipt.clone();missing.as_object_mut().unwrap().remove("error");
        assert!(serde_json::from_value::<Reply>(missing).is_err());
        let mut bad=receipt.clone();bad["view"]["meshes"]=json!(100001);
        assert!(serde_json::from_value::<Reply>(bad).unwrap().validate(&"a".repeat(32),&"b".repeat(32),&"c".repeat(32)).is_err());
        let bad=test_reply(json!({"kind":"targets","host":"blender","checks":[{"index":1,"format":"fbx","status":"not_mesh"}]}));
        assert!(serde_json::from_value::<Reply>(bad).unwrap().validate(&"a".repeat(32),&"b".repeat(32),&"c".repeat(32)).is_err());
    }

    #[test]
    #[ignore="requires isolated fixture archive and Python venv"]
    fn actual_private_peer_roundtrip(){
        let root=std::path::PathBuf::from(std::env::var_os("ZGY_HOST_VIEW_NATIVE_TEST_ROOT").expect("explicit fixture root"));
        assert_eq!(std::fs::read_to_string(root.join(".host-view-native-fixture")).unwrap(),"isolated-synthetic");
        let mut host=Peer::spawn(&root,PeerRole::SyntheticHost).unwrap();
        let ready:SyntheticReady=host.recv().unwrap();assert_eq!(ready.kind,"host-view-synthetic-ready");
        let mut a=Owner::new(&root,PeerRole::OwnerA).unwrap();
        assert!(a.pair(&ready.pairing_code).unwrap().ok);
        let s=a.call("read",json!({}),None).unwrap();let r=s.receipt().unwrap();
        let rep=a.call("report",json!({"receipt":r}),None).unwrap();
        assert!(matches!(rep.view,Some(View::Report{meshes:4,cameras:1,..})));
        let result=a.call("check",json!({"receipt":r,"checks":[{"format":"obj-snapshot","name":"PrivateCamera"}]}),None).unwrap();
        assert!(matches!(result.view,Some(View::Targets{ref checks,..}) if checks[0].status==Status::NotMesh));
        host.raw(b"change\n").unwrap();let changed:SyntheticChanged=host.recv().unwrap();assert_eq!(changed.kind,"scene-changed");
        a.call("report",json!({"receipt":r}),None).unwrap().expect_error("scene_changed").unwrap();
        a.peer.finish().unwrap();
        let address=std::net::SocketAddr::from(([127,0,0,1],ready.port));
        let idle=std::net::TcpStream::connect_timeout(&address,Duration::from_secs(2)).unwrap();
        let mut half=std::net::TcpStream::connect_timeout(&address,Duration::from_secs(2)).unwrap();
        half.write_all(b"GET / HTTP/1.0\r\n").unwrap();
        thread::sleep(Duration::from_millis(50));
        host.finish().unwrap();
        drop(half);drop(idle);
    }
}
