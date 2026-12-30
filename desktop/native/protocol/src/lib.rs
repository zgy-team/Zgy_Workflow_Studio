//! Private native-launch protocols 2 and 3. No URL, path, command, or arbitrary key is accepted.
pub mod broker;
pub mod owner;
use owner::{CloseRequest,CloseResult};

use base64::{engine::general_purpose::STANDARD, Engine};
use ed25519_dalek::{Signature, VerifyingKey};
use serde::{Deserialize, Deserializer};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{collections::{HashSet,HashMap}, io::{BufRead, Read}};

pub const SMALL_LIMIT: usize = 1024;
pub const LARGE_LIMIT: usize = 180 * 1024;
const MANIFEST_LIMIT: usize = 128 * 1024;
const MAX_VERIFIES: usize = 8;
const MAX_BROKER_VERIFIES: usize = 4096;
// The initial development shell deliberately has no approved official issuer.
// A later reviewed issuer change requires a new trusted native binary.
const PUBLISHER_KEY: Option<[u8; 32]> = None;

fn lower_hex(value: &str, len: usize) -> bool {
    value.len() == len && value.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}
fn numbered(value: &str, max: usize) -> bool {
    !value.is_empty() && value.len() <= max && value.bytes().all(|b| b.is_ascii_digit()) &&
        (value == "0" || !value.starts_with('0'))
}
fn core_version(value: &str) -> bool {
    value.strip_prefix("0.1.").and_then(|v| v.strip_suffix("-dev")).is_some_and(|v| numbered(v, 6))
}
fn kit_version(value: &str) -> bool {
    let mut pieces = value.split('.');
    pieces.next() == Some("1") && pieces.next().is_some_and(|v| numbered(v, 4)) &&
        pieces.next().is_some_and(|v| numbered(v, 4)) && pieces.next().is_none()
}
fn resource_version(value: &str) -> bool {
    value.strip_prefix("web-").is_some_and(|v| numbered(v, 9) && v != "0")
}
fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}
fn decode(value: &str, min: usize, max: usize) -> Result<Vec<u8>, &'static str> {
    if value.len() > ((max + 2) / 3) * 4 { return Err("encoded payload too large"); }
    let data = STANDARD.decode(value).map_err(|_| "invalid base64")?;
    if !(min..=max).contains(&data.len()) || STANDARD.encode(&data) != value {
        return Err("noncanonical payload");
    }
    Ok(data)
}
fn required_option<'de, D, T>(deserializer: D) -> Result<Option<T>, D::Error>
where D: Deserializer<'de>, T: Deserialize<'de> {
    Option::deserialize(deserializer)
}

/// Independently pin the signed declaration's identity. Python separately
/// validates canonical serialization, every archive/file and HTML identity.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct ManifestIdentity {
    schema: u8,
    native_api: u16,
    version: String,
    core_version: String,
    kit_version: String,
    kit_commit: String,
    commit: String,
    archive: String,
    #[serde(rename = "archive_size")]
    _archive_size: serde::de::IgnoredAny,
    #[serde(rename = "archive_sha256")]
    _archive_sha256: serde::de::IgnoredAny,
    #[serde(rename = "files")]
    _files: serde::de::IgnoredAny,
}
impl ManifestIdentity {
    fn valid(&self) -> bool {
        self.schema==2 && self.native_api>0 && resource_version(&self.version) &&
        core_version(&self.core_version) && kit_version(&self.kit_version) &&
        lower_hex(&self.kit_commit,40) && lower_hex(&self.commit,40) &&
        self.archive==format!("studio-web-{}.zip",self.version)
    }
    fn matches(&self,s:&Resource) -> bool {
        self.version==s.resource_version && self.core_version==s.core_version &&
        self.kit_version==s.kit_version && self.kit_commit==s.kit_commit &&
        self.native_api==u16::from(s.native_api)
    }
}

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Resource {
    pub resource_version: String,
    pub kit_version: String,
    pub kit_commit: String,
    pub manifest_sha256: String,
    pub native_api: u8,
    pub core_version: String,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Ready {
    pub protocol: u8,
    pub nonce: String,
    pub version: String,
    pub mode: String,
    pub port: u16,
    pub resource_status: String,
    #[serde(deserialize_with = "required_option")]
    pub resource: Option<Resource>,
    #[serde(default,deserialize_with="explicit_u8")]
    pub close_control: Option<u8>,
}

fn explicit_u8<'de,D:Deserializer<'de>>(d:D)->Result<Option<u8>,D::Error>{
    u8::deserialize(d).map(Some)
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Verify {
    protocol: u8,
    nonce: String,
    request_id: String,
    manifest_sha256: String,
    manifest_base64: String,
    signature_base64: String,
}

#[derive(Debug, Deserialize)]
#[serde(tag = "kind", deny_unknown_fields)]
enum Frame {
    #[serde(rename = "native-verify")]
    Verify(Verify),
    #[serde(rename = "native-ready")]
    Ready(Ready),
    #[serde(rename = "native-close-result")]
    CloseResult(CloseResult),
}
pub enum Response {
    Verification(Value),
    Ready(Ready),
    Close(CloseResult),
}
pub struct Session {
    nonce: String,
    core: String,
    key: Option<VerifyingKey>,
    seen: HashSet<String>,
    verified: HashMap<String,ManifestIdentity>,
    finished: bool,
    protocol: u8,
    failed: bool,
    project_only: bool,
}
impl Session {
    pub fn new(nonce: String, core: String) -> Result<Self, &'static str> {
        Self::with_key(nonce, core, PUBLISHER_KEY)
    }
    /// Protocol 3 explicitly supports the same private verifier after readiness.
    /// Older protocol 2 sessions keep their startup-only behavior.
    pub fn new_broker(nonce: String, core: String) -> Result<Self, &'static str> {
        Self::with_protocol(nonce, core, PUBLISHER_KEY, 3)
    }
    /// Explicit P4 owner trial. Production window startup remains P3 until
    /// actual native CloseRequested and durable recovery are independently proven.
    pub fn new_owner(nonce:String,core:String)->Result<Self,&'static str>{
        Self::with_protocol(nonce,core,PUBLISHER_KEY,4)
    }
    pub(crate) fn owner_enabled(&self)->bool{self.protocol==4&&self.finished&&!self.failed}
    pub(crate) fn owner_frame(&self,request:&CloseRequest)->Result<Value,&'static str>{
        if !self.owner_enabled(){return Err("native close owner is not negotiated")}
        request.frame(&self.nonce)
    }
    /// Retry the trusted checkout only, without publisher/selection activation.
    /// This mode is not configurable through the web UI.
    pub fn new_project_only(nonce: String, core: String) -> Result<Self, &'static str> {
        let mut session = Self::with_protocol(nonce, core, None, 3)?;
        session.project_only = true;
        Ok(session)
    }
    // Not accessible via runtime input; tests inject a fixture key only here.
    fn with_key(nonce: String, core: String, key: Option<[u8; 32]>) -> Result<Self, &'static str> {
        Self::with_protocol(nonce, core, key, 2)
    }
    fn with_protocol(nonce: String, core: String, key: Option<[u8; 32]>, protocol: u8) -> Result<Self, &'static str> {
        if !lower_hex(&nonce, 32) || !core_version(&core) { return Err("invalid launch identity"); }
        let key = key.map(|v| VerifyingKey::from_bytes(&v).map_err(|_| "invalid compiled issuer")).transpose()?;
        Ok(Self { nonce, core, key, seen: HashSet::new(), verified: HashMap::new(), finished: false, protocol, failed: false, project_only: false })
    }
    pub fn has_issuer(&self) -> bool { self.key.is_some() }
    pub fn hello(&self) -> Value {
        let mut hello = json!({"kind":"native-hello","protocol":self.protocol,"nonce":self.nonce,
               "publisherKey":self.key.as_ref().map(|k| hex(k.as_bytes()))});
        if self.protocol==4 {hello["closeControl"]=json!(1);}
        if self.project_only { hello["startupMode"] = json!("project-only"); }
        hello
    }
    pub fn consume(&mut self, line: &[u8]) -> Result<Response, &'static str> {
        if self.failed { return Err("native broker already failed"); }
        let result = self.consume_frame(line);
        // A normal signature/identity refusal produces verified:false, not an
        // error. Any transport/protocol violation irrevocably closes P3.
        if self.protocol >= 3 && result.is_err() { self.failed = true; }
        result
    }
    fn consume_frame(&mut self, line: &[u8]) -> Result<Response, &'static str> {
        if (self.finished && self.protocol < 3) || line.is_empty() || line.len() > LARGE_LIMIT || !line.ends_with(b"\n") {
            return Err("unexpected or oversized native frame");
        }
        let frame: Frame = serde_json::from_slice(line).map_err(|_| "invalid native frame")?;
        match frame {
            Frame::Verify(v) => self.verify(v),
            Frame::Ready(r) => {
                if self.finished || line.len() > SMALL_LIMIT { return Err("unexpected or oversized ready frame"); }
                self.ready(r)
            }
            Frame::CloseResult(result)=>{
                if !self.owner_enabled()||line.len()>SMALL_LIMIT||!result.valid(&self.nonce){
                    return Err("invalid native close owner result");
                }
                Ok(Response::Close(result))
            }
        }
    }
    fn verify(&mut self, msg: Verify) -> Result<Response, &'static str> {
        let key = self.key.as_ref().ok_or("publisher not configured")?;
        let limit = if self.finished { MAX_BROKER_VERIFIES } else { MAX_VERIFIES };
        if msg.protocol != self.protocol || msg.nonce != self.nonce || !lower_hex(&msg.request_id,32) ||
            !lower_hex(&msg.manifest_sha256,64) || self.seen.len() >= limit ||
            !self.seen.insert(msg.request_id.clone()) { return Err("invalid verification identity"); }
        let manifest = decode(&msg.manifest_base64,1,MANIFEST_LIMIT)?;
        let signature = decode(&msg.signature_base64,64,64)?;
        let digest = hex(&Sha256::digest(&manifest));
        if digest != msg.manifest_sha256 { return Err("manifest digest mismatch"); }
        // Standard Ed25519 verification; reject noncanonical/weak signatures.
        let signature = Signature::from_slice(&signature).map_err(|_|"invalid signature")?;
        let declaration = if key.verify_strict(&manifest,&signature).is_ok() {
            serde_json::from_slice::<ManifestIdentity>(&manifest).ok().filter(ManifestIdentity::valid)
        } else { None };
        let verified=declaration.is_some();
        if !self.finished {
            if let Some(identity)=declaration { self.verified.insert(digest.clone(),identity); }
        }
        Ok(Response::Verification(json!({"kind":"native-verified","protocol":self.protocol,"nonce":self.nonce,
            "requestId":msg.request_id,"manifestSha256":digest,"verified":verified})))
    }
    fn ready(&mut self, r: Ready) -> Result<Response, &'static str> {
        if r.protocol != self.protocol || r.nonce != self.nonce || r.version != self.core ||
            r.mode != "authoring" || r.port == 0 { return Err("native readiness identity mismatch"); }
        if r.close_control != (if self.protocol==4{Some(1)}else{None}){
            return Err("native close owner readiness mismatch");
        }
        if self.project_only != (r.resource_status == "project_requested") {
            return Err("native project-only readiness mismatch");
        }
        match (&self.key,r.resource_status.as_str(),&r.resource) {
            (None,"project_requested",None) if self.project_only => {},
            (None,"publisher_unconfigured",None) => {},
            (Some(_),"no_selection"|"selection_unavailable"|"readiness_rollback",None) => {},
            (Some(_),"verified_snapshot",Some(s)) if resource_version(&s.resource_version) &&
                kit_version(&s.kit_version) && lower_hex(&s.kit_commit,40) &&
                lower_hex(&s.manifest_sha256,64) && self.verified.get(&s.manifest_sha256).is_some_and(|m|m.matches(s)) &&
                s.native_api == 1 && s.core_version == self.core => {},
            _ => return Err("unsupported native resource readiness"),
        }
        self.finished = true;
        self.verified.clear(); // readiness is immutable; long-lived broker stores no manifest declarations
        Ok(Response::Ready(r))
    }
}
/// Read one bounded line from the private pipe, not a caller-selected path.
pub fn read_frame<R:BufRead>(reader:&mut R) -> std::io::Result<Vec<u8>> {
    let mut line=Vec::new();
    reader.take((LARGE_LIMIT+1) as u64).read_until(b'\n',&mut line)?;
    Ok(line)
}

#[cfg(test)]
mod tests {
    use super::*;
    use ed25519_dalek::{Signer, SigningKey};
    fn session() -> Session {
        Session::with_key("a".repeat(32),"0.1.58-dev".into(),Some(*SigningKey::from_bytes(&[7;32]).verifying_key().as_bytes())).unwrap()
    }
    fn line(v:Value)->Vec<u8> {let mut data=serde_json::to_vec(&v).unwrap();data.push(b'\n');data}
    fn req(n:u8)->Value {
        let raw=serde_json::to_vec(&json!({"schema":2,"native_api":1,"version":"web-1",
            "core_version":"0.1.58-dev","kit_version":"1.18.2","kit_commit":"c".repeat(40),
            "commit":"d".repeat(40),"archive":"studio-web-web-1.zip","archive_size":1,
            "archive_sha256":"e".repeat(64),"files":[]})).unwrap();
        let sig=SigningKey::from_bytes(&[7;32]).sign(&raw);
        json!({"kind":"native-verify","protocol":2,"nonce":"a".repeat(32),
            "requestId":format!("{n:032x}"),"manifestSha256":hex(&Sha256::digest(&raw)),
            "manifestBase64":STANDARD.encode(&raw),"signatureBase64":STANDARD.encode(sig.to_bytes())})
    }
    fn ready(status:&str, resource:Value)->Value {
        json!({"kind":"native-ready","protocol":2,"nonce":"a".repeat(32),"version":"0.1.58-dev",
            "mode":"authoring","port":1234,"resourceStatus":status,"resource":resource})
    }
    fn identity()->Value {
        json!({"resourceVersion":"web-1","kitVersion":"1.18.2","kitCommit":"c".repeat(40),
            "manifestSha256":req(0)["manifestSha256"],"nativeApi":1,"coreVersion":"0.1.58-dev"})
    }
    #[test] fn explicit_project_only_has_no_publisher_or_resource() {
        let mut s=Session::new_project_only("a".repeat(32),"0.1.58-dev".into()).unwrap();
        assert_eq!(s.hello(),json!({"kind":"native-hello","protocol":3,"nonce":"a".repeat(32),
            "publisherKey":null,"startupMode":"project-only"}));
        assert!(matches!(s.consume(&line(p3(ready("project_requested",Value::Null)))),Ok(Response::Ready(_))));
        assert!(s.consume(&line(p3(req(1)))).is_err());
        for status in ["publisher_unconfigured","selection_unavailable","verified_snapshot"] {
            let mut s=Session::new_project_only("a".repeat(32),"0.1.58-dev".into()).unwrap();
            assert!(s.consume(&line(p3(ready(status,Value::Null)))).is_err());
        }
        let mut s=Session::new_project_only("a".repeat(32),"0.1.58-dev".into()).unwrap();
        assert!(s.consume(&line(p3(ready("project_requested",identity())))).is_err());
        let mut normal=Session::new_broker("a".repeat(32),"0.1.58-dev".into()).unwrap();
        assert!(normal.hello().get("startupMode").is_none());
        assert!(normal.consume(&line(p3(ready("project_requested",Value::Null)))).is_err());
    }
    #[test] fn default_issuer_disabled() {
        let mut s=Session::new("a".repeat(32),"0.1.58-dev".into()).unwrap();
        assert!(s.hello()["publisherKey"].is_null());
        assert!(s.consume(&line(req(1))).is_err());
        assert!(matches!(s.consume(&line(ready("publisher_unconfigured",Value::Null))),Ok(Response::Ready(_))));
        assert!(s.consume(&line(ready("publisher_unconfigured",Value::Null))).is_err());
    }
    #[test] fn real_signature_and_ready() {
        let mut s=session();
        assert!(matches!(s.consume(&line(req(1))),Ok(Response::Verification(v)) if v["verified"]==true));
        assert!(matches!(s.consume(&line(ready("verified_snapshot",identity()))),Ok(Response::Ready(_))));
    }
    #[test] fn mismatch_and_failed_verification_cannot_ready() {
        assert!(session().consume(&line(ready("verified_snapshot",identity()))).is_err());
        let mut s=session();let mut invalid=req(1);invalid["signatureBase64"]=json!(STANDARD.encode([1;64]));
        assert!(matches!(s.consume(&line(invalid)),Ok(Response::Verification(v)) if v["verified"]==false));
        assert!(s.consume(&line(ready("verified_snapshot",identity()))).is_err());
        let mut s=session();
        assert!(s.consume(&line(req(1))).is_ok());
        let mut bad=identity();bad["coreVersion"]=json!("0.1.57-dev");
        assert!(s.consume(&line(ready("verified_snapshot",bad))).is_err());
        for (field,value) in [("kitVersion",json!("1.18.3")),("kitCommit",json!("f".repeat(40))),
                             ("resourceVersion",json!("web-2")),("nativeApi",json!(2))] {
            let mut bad=identity();bad[field]=value;
            assert!(s.consume(&line(ready("verified_snapshot",bad))).is_err());
        }
    }
    #[test] fn strict_shapes_and_bounds() {
        for (field,value) in [("nonce",json!("b".repeat(32))),("requestId",json!("BAD")),
            ("manifestSha256",json!("f".repeat(64))),("manifestBase64",json!("x")),
            ("signatureBase64",json!(STANDARD.encode([1;63]))),("protocol",json!(true)),
            ("path",json!("arbitrary")),("publisherKey",json!("d".repeat(64)))] {
            let mut bad=req(1);bad[field]=value;
            assert!(session().consume(&line(bad)).is_err());
        }
        let bad=br#"{"kind":"native-verify","kind":"native-ready"}"#;
        let mut data=bad.to_vec();data.push(b'\n');
        assert!(session().consume(&data).is_err());
        let mut large=vec![b'a';LARGE_LIMIT+1];large.push(b'\n');
        assert!(session().consume(&large).is_err());
        let mut reader=std::io::Cursor::new(large);
        assert_eq!(read_frame(&mut reader).unwrap().len(),LARGE_LIMIT+1);
        let mut bad=ready("no_selection",Value::Null);bad.as_object_mut().unwrap().remove("resource");
        assert!(session().consume(&line(bad)).is_err());
    }
    #[test] fn signed_duplicate_identity_rejected() {
        let mut message=req(1);
        let raw=STANDARD.decode(message["manifestBase64"].as_str().unwrap()).unwrap();
        let data=String::from_utf8(raw).unwrap().replacen('{',"{\"version\":\"web-2\",",1);
        let sig=SigningKey::from_bytes(&[7;32]).sign(data.as_bytes());
        message["manifestBase64"]=json!(STANDARD.encode(data.as_bytes()));
        message["manifestSha256"]=json!(hex(&Sha256::digest(data.as_bytes())));
        message["signatureBase64"]=json!(STANDARD.encode(sig.to_bytes()));
        assert!(matches!(session().consume(&line(message)),Ok(Response::Verification(v)) if v["verified"]==false));
    }
    #[test] fn request_count_and_repetition() {
        let mut s=session();assert!(s.consume(&line(req(1))).is_ok());
        assert!(s.consume(&line(req(1))).is_err());
        let mut s=session();for n in 0..8 {assert!(s.consume(&line(req(n))).is_ok())}
        assert!(s.consume(&line(req(9))).is_err());
    }
    fn broker_session() -> Session {
        Session::with_protocol("a".repeat(32), "0.1.58-dev".into(),
            Some(*SigningKey::from_bytes(&[7;32]).verifying_key().as_bytes()), 3).unwrap()
    }
    fn p3(mut frame:Value)->Value {frame["protocol"]=json!(3);frame}
    #[test] fn broker_rejects_only_bad_signature_and_keeps_verifying() {
        let mut s=broker_session();
        assert_eq!(s.hello()["protocol"],3);
        assert!(matches!(s.consume(&line(p3(req(1)))),Ok(Response::Verification(v)) if v["verified"]==true));
        assert!(matches!(s.consume(&line(p3(ready("verified_snapshot",identity())))),Ok(Response::Ready(_))));
        let mut bad=p3(req(2));
        bad["signatureBase64"]=json!(STANDARD.encode([1;64]));
        assert!(matches!(s.consume(&line(bad)),Ok(Response::Verification(v)) if v["verified"]==false));
        for i in 3..20 {
            assert!(matches!(s.consume(&line(p3(req(i)))),Ok(Response::Verification(v)) if v["verified"]==true));
        }
        // A request identity cannot be reused across readiness.
        assert!(s.consume(&line(p3(req(1)))).is_err());
        assert!(s.consume(&line(p3(req(22)))).is_err());
    }
    #[test] fn broker_lifetime_and_terminal_errors() {
        let mut s=broker_session();
        assert!(matches!(s.consume(&line(p3(ready("no_selection",Value::Null)))),Ok(Response::Ready(_))));
        // This bounded-state test avoids thousands of redundant signatures.
        for i in 0..MAX_BROKER_VERIFIES {
            s.seen.insert(format!("{i:032x}"));
        }
        let mut extra=p3(req(0));extra["requestId"]=json!("f".repeat(32));
        assert!(s.consume(&line(extra)).is_err());assert!(s.failed);
        let mut s=broker_session();
        assert!(s.consume(&line(p3(ready("no_selection",Value::Null)))).is_ok());
        assert!(s.consume(&line(p3(ready("no_selection",Value::Null)))).is_err());
        assert!(s.consume(&line(p3(req(1)))).is_err());
        let mut s=Session::new_broker("a".repeat(32),"0.1.58-dev".into()).unwrap();
        assert!(s.hello()["publisherKey"].is_null());
        assert!(s.consume(&line(p3(ready("publisher_unconfigured",Value::Null)))).is_ok());
        assert!(s.consume(&line(p3(req(1)))).is_err());assert!(s.failed);
    }
    #[test] fn explicit_p4_owner_negotiation_is_exact() {
        use owner::{CloseRequest,CloseAction};
        let mut s=Session::new_owner("a".repeat(32),"0.1.58-dev".into()).unwrap();
        assert_eq!(s.hello(),json!({"kind":"native-hello","protocol":4,"nonce":"a".repeat(32),
            "publisherKey":null,"closeControl":1}));
        let arm=CloseRequest::arm("b".repeat(32)).unwrap();
        assert!(s.owner_frame(&arm).is_err());
        let mut accepted=ready("publisher_unconfigured",Value::Null);
        accepted["protocol"]=json!(4);accepted["closeControl"]=json!(1);
        assert!(matches!(s.consume(&line(accepted.clone())),Ok(Response::Ready(_))));
        assert_eq!(s.owner_frame(&arm).unwrap(),json!({"kind":"native-close-control",
            "protocol":1,"nonce":"a".repeat(32),"action":"arm","closeId":"b".repeat(32)}));
        assert!(s.owner_frame(&CloseRequest::arm("a".repeat(32)).unwrap()).is_err());
        assert!(CloseRequest::for_checkpoint(CloseAction::Prepare,"b".repeat(32),"../bad".into(),"new:".to_owned()+&"a".repeat(64)).is_err());
        for invalid in [json!(null),json!(true),json!(0),json!(2)]{
            let mut s=Session::new_owner("a".repeat(32),"0.1.58-dev".into()).unwrap();
            let mut bad=accepted.clone();bad["closeControl"]=invalid;
            assert!(s.consume(&line(bad)).is_err());
        }
        let mut s=Session::new_owner("a".repeat(32),"0.1.58-dev".into()).unwrap();
        accepted.as_object_mut().unwrap().remove("closeControl");
        assert!(s.consume(&line(accepted)).is_err());
        for protocol in [2,3]{
            let mut s=Session::with_protocol("a".repeat(32),"0.1.58-dev".into(),None,protocol).unwrap();
            let mut bad=ready("publisher_unconfigured",Value::Null);bad["protocol"]=json!(protocol);bad["closeControl"]=json!(1);
            assert!(s.consume(&line(bad)).is_err());
        }
    }

    #[test]
    fn actual_p4_broker_process_interleave_and_mismatch(){
        use owner::{CloseRequest,CloseAction,CloseStatus};
        use std::{process::{Command,Stdio},thread,time::{Duration,Instant}};
        let python=std::env::var_os("STUDIO_BROKER_FIXTURE_PYTHON").unwrap_or_else(||"python".into());
        let script=r#"
import json,sys
fixture=json.loads(sys.argv[1]); mode=sys.argv[2]
hello=json.loads(sys.stdin.buffer.readline())
assert hello['protocol']==4 and hello['closeControl']==1 and hello['publisherKey']
def write(frame):
    print(json.dumps(frame,separators=(',',':')),flush=True)
write(fixture['ready'])
for i, action in enumerate(['arm','prepare','status','cancel']):
    frame=json.loads(sys.stdin.buffer.readline())
    assert frame['kind']=='native-close-control' and frame['protocol']==1 and frame['action']==action
    assert frame['nonce']=='a'*32 and frame['closeId']=='b'*32
    if i==0:
        write(fixture['verify'])
        verified=json.loads(sys.stdin.buffer.readline())
        assert verified['kind']=='native-verified' and verified['protocol']==4 and verified['verified'] is True
    result=dict(frame,kind='native-close-result',status=['armed','sealed','sealed','released'][i])
    if mode=='partial':
        sys.stdout.write('{');sys.stdout.flush()
        break
    if mode=='mismatch':
        result['closeId']='c'*32
        write(result)
        break
    if mode=='unsolicited':
        write(result);write(result);break
    write(result)
assert sys.stdin.buffer.read(1)==b''
"#;
        let mut ready4=p3(ready("no_selection",Value::Null));ready4["protocol"]=json!(4);ready4["closeControl"]=json!(1);
        let mut verify4=req(1);verify4["protocol"]=json!(4);
        let fixture=json!({"ready":ready4,"verify":verify4}).to_string();
        for mode in ["normal","mismatch","unsolicited","partial"]{
            let mut child=Command::new(&python).args(["-I","-S","-B","-c",script,&fixture,mode])
                .stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();
            let pipes=broker::PrivatePipes::new(child.stdout.take().unwrap(),child.stdin.take().unwrap());
            let mut session=Session::with_protocol("a".repeat(32),"0.1.58-dev".into(),
                Some(*SigningKey::from_bytes(&[7;32]).verifying_key().as_bytes()),4).unwrap();
            let result=||{
                assert_eq!(pipes.startup(&mut session,Duration::from_secs(8)).unwrap().close_control,Some(1));
                let handle=pipes.broker(session);
                let deadline=Instant::now()+Duration::from_secs(25);
                let arm=handle.close_control_fixture(deadline,CloseRequest::arm("b".repeat(32)).unwrap());
                if mode=="normal"{
                    assert_eq!(arm.unwrap().status(),CloseStatus::Armed);
                    for (action,status) in [(CloseAction::Prepare,CloseStatus::Sealed),(CloseAction::Status,CloseStatus::Sealed),(CloseAction::Cancel,CloseStatus::Released)]{
                        let result=handle.close_control_fixture(deadline,CloseRequest::for_checkpoint(action,"b".repeat(32),
                            "maya-fbx".into(),"stored:".to_owned()+&"d".repeat(64)).unwrap()).unwrap();
                        assert_eq!(result.status(),status);
                    }
                    assert!(!handle.failed());handle.stop();
                }else{
                    if mode=="mismatch"||mode=="partial"{assert!(arm.is_err());}
                    let end=Instant::now()+Duration::from_secs(6);
                    while !handle.failed()&&Instant::now()<end{thread::sleep(Duration::from_millis(10))}
                    assert!(handle.failed());
                }
            };
            let test=std::panic::catch_unwind(std::panic::AssertUnwindSafe(result));
            let until=Instant::now()+Duration::from_secs(3);
            while child.try_wait().unwrap().is_none()&&Instant::now()<until{thread::sleep(Duration::from_millis(20))}
            if child.try_wait().unwrap().is_none(){let _=child.kill();}
            let exited=child.wait().unwrap();
            test.unwrap();
            assert!(exited.success(),"isolated P4 fixture {mode}");
        }
    }

    /// Actual production Python sidecar entry and HTTP graph admission, with
    /// an explicit isolated checkout. No Tauri closure or real user data.
    #[test]
    #[ignore = "requires an explicit isolated P4 checkout and trusted Python"]
    fn actual_owner_pipe(){
        use owner::{CloseRequest,CloseAction,CloseStatus};
        use std::{env,fs,io::{Read,Write},net::{TcpStream,SocketAddr},path::PathBuf,
                  process::{Child,Command,Stdio},thread,time::{Duration,Instant}};
        let root=fs::canonicalize(PathBuf::from(env::var_os("STUDIO_PROTOCOL4_FIXTURE_ROOT")
            .expect("isolated P4 fixture root"))).unwrap();
        assert!(!root.join("config/workflow_studio/web_graph").exists(),"fresh isolated fixture required");
        let python=env::var_os("STUDIO_PROTOCOL4_FIXTURE_PYTHON").unwrap_or_else(||"python".into());
        let core=fs::read_to_string(root.join("workflow_studio/version.py")).unwrap().lines()
            .find_map(|l|l.trim().strip_prefix("__version__ = \"").and_then(|v|v.strip_suffix('"'))).unwrap().to_owned();
        fn http(port:u16,path:&str,payload:Option<(&str,&Value)>)->(u16,Vec<u8>){
            let mut stream=TcpStream::connect_timeout(&SocketAddr::from(([127,0,0,1],port)),Duration::from_secs(3)).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
            stream.set_write_timeout(Some(Duration::from_secs(3))).unwrap();
            if let Some((token,value))=payload{
                let body=serde_json::to_vec(value).unwrap();
                write!(stream,"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: http://127.0.0.1:{port}\r\nX-Studio-Session: {token}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",body.len()).unwrap();
                stream.write_all(&body).unwrap();
            }else{write!(stream,"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n").unwrap();}
            let mut bytes=Vec::new();stream.take(2*1024*1024+1).read_to_end(&mut bytes).unwrap();
            let split=bytes.windows(4).position(|w|w==b"\r\n\r\n").unwrap();
            let header=std::str::from_utf8(&bytes[..split]).unwrap();
            let status=header.lines().next().unwrap().split_whitespace().nth(1).unwrap().parse::<u16>().unwrap();
            (status,bytes[split+4..].to_vec())
        }
        struct OwnedChild(Child,Option<broker::BrokerHandle>);
        impl Drop for OwnedChild{
            fn drop(&mut self){
                if let Some(h)=self.1.take(){h.stop();}
                let until=Instant::now()+Duration::from_secs(5);
                while self.0.try_wait().ok().flatten().is_none()&&Instant::now()<until{thread::sleep(Duration::from_millis(20))}
                if self.0.try_wait().ok().flatten().is_none(){let _=self.0.kill();let _=self.0.wait();}
            }
        }
        let entry=fs::canonicalize(root.join("tools/studio_native_authoring.py")).unwrap();
        let mut child=OwnedChild(Command::new(python).args(["-I","-S","-B"]).arg(entry).current_dir(&root)
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit()).spawn().unwrap(),None);
        let pipes=broker::PrivatePipes::new(child.0.stdout.take().unwrap(),child.0.stdin.take().unwrap());
        let mut session=Session::new_owner("a".repeat(32),core).unwrap();
        let ready=pipes.startup(&mut session,Duration::from_secs(25)).unwrap();
        assert_eq!((ready.protocol,ready.close_control,ready.resource_status.as_str()),(4,Some(1),"publisher_unconfigured"));
        child.1=Some(pipes.broker(session));
        let (code,html)=http(ready.port,"/",None);assert_eq!(code,200);
        let html=String::from_utf8(html).unwrap();assert!(!html.contains("closeControl"));
        let token=html.split("name=\"studio-session\" content=\"").nth(1).unwrap().split('"').next().unwrap();
        let load=json!({"api":1,"action":"load","workspace":"maya-fbx"});
        let (code,raw)=http(ready.port,"/api/authoring",Some((token,&load)));assert_eq!(code,200);
        let loaded:Value=serde_json::from_slice(&raw).unwrap();
        let edit=json!({"api":1,"action":"edit","workspace":"maya-fbx","revision":loaded["revision"],
            "operations":[{"kind":"rename","name":"actual Rust P4 owner"}]});
        let (code,raw)=http(ready.port,"/api/authoring",Some((token,&edit)));assert_eq!(code,200);
        let edited:Value=serde_json::from_slice(&raw).unwrap();
        let rev=edited["revision"].as_str().unwrap();
        let disk=root.join("config/workflow_studio/web_graph/maya-fbx/workspace.json");
        let before=fs::read(&disk).unwrap();
        let handle=child.1.as_ref().unwrap();
        let id="b".repeat(32);
        let deadline=Instant::now()+Duration::from_secs(25);
        assert_eq!(handle.close_control_fixture(deadline,CloseRequest::arm(id.clone()).unwrap()).unwrap().status(),CloseStatus::Armed);
        let call=|action|handle.close_control_fixture(deadline,CloseRequest::for_checkpoint(action,id.clone(),"maya-fbx".into(),rev.into()).unwrap()).unwrap().status();
        assert_eq!(call(CloseAction::Prepare),CloseStatus::Sealed);
        assert_eq!(http(ready.port,"/api/authoring",Some((token,&load))).0,409);
        assert_eq!(http(ready.port,"/api/native-close",Some((token,&load))).0,404);
        assert_eq!(call(CloseAction::Status),CloseStatus::Sealed);
        assert_eq!(call(CloseAction::Prepare),CloseStatus::Blocked);
        assert_eq!(call(CloseAction::Cancel),CloseStatus::Released);
        assert_eq!(call(CloseAction::Status),CloseStatus::Released);
        let (code,raw)=http(ready.port,"/api/authoring",Some((token,&load)));
        assert_eq!(code,200);assert_eq!(serde_json::from_slice::<Value>(&raw).unwrap()["revision"],edited["revision"]);
        assert_eq!(fs::read(disk).unwrap(),before);assert!(!handle.failed());
        // EOF is fixture cleanup only, not a close command or real window.
        child.1.take().unwrap().stop();
        let until=Instant::now()+Duration::from_secs(5);
        while child.0.try_wait().unwrap().is_none()&&Instant::now()<until{thread::sleep(Duration::from_millis(20))}
        assert!(child.0.try_wait().unwrap().expect("isolated child EOF").success());
    }

    /// Exercise actual anonymous OS pipes, isolated interpreter, serialized
    /// post-ready requests, normal false responses, malformed/partial frame
    /// termination, and EOF shutdown. No external service or publisher key.
    #[test]
    fn actual_broker_process() {
        use std::{io::{BufRead,BufReader},process::{Command,Stdio},sync::mpsc,thread,time::{Duration,Instant}};
        let python=std::env::var_os("STUDIO_BROKER_FIXTURE_PYTHON").unwrap_or_else(||"python".into());
        let script=r#"
import json,sys
fixture=json.loads(sys.argv[1]); mode=sys.argv[2]
hello=json.loads(sys.stdin.buffer.readline())
assert hello['protocol']==3 and hello['nonce']=='a'*32 and hello['publisherKey']
def write(frame):
    print(json.dumps(frame,separators=(',',':')),flush=True)
write(fixture['ready'])
for expected, frame in zip([True,False,True],fixture['requests']):
    write(frame)
    value=json.loads(sys.stdin.buffer.readline())
    assert value==dict(kind='native-verified',protocol=3,nonce=frame['nonce'],
                       requestId=frame['requestId'],manifestSha256=frame['manifestSha256'],verified=expected)
if mode=='malformed':
    write(fixture['requests'][0])
elif mode=='partial':
    sys.stdout.write('{');sys.stdout.flush()
print('done',file=sys.stderr,flush=True)
assert sys.stdin.buffer.read(1)==b''
"#;
        let mut bad=p3(req(2));bad["signatureBase64"]=json!(STANDARD.encode([1;64]));
        let fixture=json!({"ready":p3(ready("no_selection",Value::Null)),
            "requests":[p3(req(1)),bad,p3(req(3))]}).to_string();
        for mode in ["normal","malformed","partial"] {
            let mut child=Command::new(&python).args(["-I","-S","-B","-c",script,&fixture,mode])
                .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()
                .expect("fixture Python");
            let pipes=broker::PrivatePipes::new(child.stdout.take().unwrap(),child.stdin.take().unwrap());
            let mut session=broker_session();
            let (done_tx,done_rx)=mpsc::sync_channel(1);
            let stderr=child.stderr.take().unwrap();
            thread::spawn(move||{
                let mut line=String::new();
                let result=BufReader::new(stderr).read_line(&mut line);
                let _=done_tx.send(result.map(|_|line));
            });
            let result=(|| -> Result<(),String>{
                let ready=pipes.startup(&mut session,Duration::from_secs(10)).map_err(str::to_owned)?;
                if ready.protocol!=3{return Err("invalid fixture ready".into())}
                let handle=pipes.broker(session);
                let marker=done_rx.recv_timeout(Duration::from_secs(10)).map_err(|e|e.to_string())?
                    .map_err(|e|e.to_string())?;
                if marker.trim()!="done"{return Err("fixture verification failed".into())}
                if mode=="normal" {
                    if handle.failed(){return Err("normal broker failed".into())}
                    handle.stop();
                }else {
                    let until=Instant::now()+Duration::from_secs(8);
                    while !handle.failed()&&Instant::now()<until {thread::sleep(Duration::from_millis(20));}
                    if !handle.failed(){return Err("invalid frame did not terminate broker".into())}
                }
                Ok(())
            })();
            let until=Instant::now()+Duration::from_secs(3);
            while Instant::now()<until {
                if child.try_wait().unwrap().is_some(){break}
                thread::sleep(Duration::from_millis(20));
            }
            if child.try_wait().unwrap().is_none(){let _=child.kill();}
            let exit=child.wait().unwrap();
            result.expect("actual post-ready private fixture");
            assert!(exit.success(),"{mode}: fixture failed");
        }
    }

    /// Actual -I -S child entry through the manager's bounded offline transport
    /// fixture. An isolated checkout contains test_transport.py, manifest.json,
    /// manifest.sig signed by test seed [7;32], bundle.zip, and project dist.
    /// Generate from NativeLiveResourceTests.setUp in the matching Python
    /// test, replace only the temporary signature with the fixture seed,
    /// and copy the new fixture before cleanup. The cache must initially be absent.
    /// Never run against the real user's checkout or production signer.
    #[test]
    #[ignore = "requires an explicit isolated P3 manager fixture"]
    fn actual_live_manager_pipe() {
        use std::{env,fs,io::{Read,Write},net::{TcpStream,SocketAddr},path::PathBuf,
                  process::{Child,Command,Stdio},thread,time::{Duration,Instant}};
        let root=fs::canonicalize(PathBuf::from(env::var_os("STUDIO_PROTOCOL3_FIXTURE_ROOT")
            .expect("isolated P3 fixture root"))).unwrap();
        let python=env::var_os("STUDIO_PROTOCOL3_FIXTURE_PYTHON").unwrap_or_else(||"python".into());
        let core=fs::read_to_string(root.join("workflow_studio/version.py")).unwrap().lines()
            .find_map(|l|l.trim().strip_prefix("__version__ = \"").and_then(|v|v.strip_suffix('"'))).unwrap().to_owned();
        let manifest=fs::read(root.join("manifest.json")).unwrap();
        let signature=fs::read(root.join("manifest.sig")).unwrap();
        let fixture_key=SigningKey::from_bytes(&[7;32]).verifying_key();
        fixture_key.verify_strict(&manifest,&Signature::from_slice(&signature).unwrap()).unwrap();
        let issuer=Some(*fixture_key.as_bytes());
        fn http(port:u16, path:&str, payload:Option<(&str,&Value)>)->Vec<u8>{
            let address=SocketAddr::from(([127,0,0,1],port));
            let mut stream=TcpStream::connect_timeout(&address,Duration::from_secs(3)).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
            stream.set_write_timeout(Some(Duration::from_secs(3))).unwrap();
            if let Some((token,value))=payload {
                let body=serde_json::to_vec(value).unwrap();
                write!(stream,"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: http://127.0.0.1:{port}\r\nX-Studio-Session: {token}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",body.len()).unwrap();
                stream.write_all(&body).unwrap();
            } else {
                write!(stream,"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n").unwrap();
            }
            let mut bytes=Vec::new();
            stream.take(2*1024*1024+1).read_to_end(&mut bytes).unwrap();
            let split=bytes.windows(4).position(|w|w==b"\r\n\r\n").unwrap();
            let headers=std::str::from_utf8(&bytes[..split]).unwrap();
            assert!(headers.starts_with("HTTP/1.0 200 ")||headers.starts_with("HTTP/1.1 200 "),"{headers}");
            let length=headers.lines().find_map(|l|l.split_once(':').filter(|(k,_)|k.eq_ignore_ascii_case("Content-Length")).map(|(_,v)|v.trim().parse::<usize>().unwrap())).unwrap();
            let body=bytes[split+4..].to_vec();assert_eq!(body.len(),length);body
        }
        fn api(port:u16,token:&str,action:Value)->Value {
            serde_json::from_slice(&http(port,"/api/web-resources",Some((token,&action)))).unwrap()
        }
        fn wait_operation(port:u16,token:&str)->Value {
            let end=Instant::now()+Duration::from_secs(10);
            loop {
                let status=api(port,token,json!({"api":1,"action":"status"}));
                if status["state"]!="running"{return status}
                assert!(Instant::now()<end,"live manager operation timed out");
                thread::sleep(Duration::from_millis(30));
            }
        }
        fn token(port:u16)->String {
            let html=String::from_utf8(http(port,"/",None)).unwrap();
            assert!(html.contains("name=\"studio-native-resource-manager\" content=\"enabled\""));
            html.split("name=\"studio-session\" content=\"").nth(1).unwrap().split('"').next().unwrap().to_owned()
        }
        struct OwnedChild(Child, Option<broker::BrokerHandle>);
        impl Drop for OwnedChild {
            fn drop(&mut self){
                if let Some(handle)=self.1.take(){handle.stop();}
                let end=Instant::now()+Duration::from_secs(5);
                while Instant::now()<end {
                    if self.0.try_wait().ok().flatten().is_some(){return}
                    thread::sleep(Duration::from_millis(20));
                }
                let _=self.0.kill();let _=self.0.wait();
            }
        }
        let launch=|nonce:&str| {
            let mut child=OwnedChild(Command::new(&python).args(["-I","-S","-B"])
                .arg(root.join("test_transport.py")).current_dir(&root)
                .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit()).spawn().unwrap(),None);
            let pipes=broker::PrivatePipes::new(child.0.stdout.take().unwrap(), child.0.stdin.take().unwrap());
            let mut session=Session::with_protocol(nonce.to_owned(),core.clone(),issuer,3).unwrap();
            let ready=pipes.startup(&mut session,Duration::from_secs(25)).unwrap();
            child.1=Some(pipes.broker(session));
            (child,ready)
        };
        let (mut child,ready)=launch(&"a".repeat(32));
        assert_eq!(ready.resource_status,"no_selection");
        let port=ready.port;let capability=token(port);
        assert_eq!(api(port,&capability,json!({"api":1,"action":"status"}))["state"],"idle");
        fs::write(root.join("manifest.sig"),[1;64]).unwrap();
        api(port,&capability,json!({"api":1,"action":"check"}));
        assert_eq!(wait_operation(port,&capability)["entries"][0]["state"],"unverified");
        assert!(!child.1.as_ref().unwrap().failed());
        fs::write(root.join("manifest.sig"),&signature).unwrap();
        api(port,&capability,json!({"api":1,"action":"check"}));
        assert_eq!(wait_operation(port,&capability)["entries"][0]["state"],"verified_compatible_manifest");
        let manifest_sha=hex(&Sha256::digest(&manifest));
        api(port,&capability,json!({"api":1,"action":"prepare","version":"web-1","manifestSha256":manifest_sha}));
        assert_eq!(wait_operation(port,&capability)["entries"][0]["prepared"],true);
        api(port,&capability,json!({"api":1,"action":"select","version":"web-1","manifestSha256":manifest_sha}));
        let selected=wait_operation(port,&capability);
        assert_eq!(selected["selectionState"],"verified_pending");
        assert!(selected["loaded"].is_null());
        let pointer=root.join("config/workflow_studio/web_resource_cache/selection/pending.json");
        let before=fs::read(&pointer).unwrap();
        child.1.take().unwrap().stop();
        let end=Instant::now()+Duration::from_secs(5);
        while child.0.try_wait().unwrap().is_none()&&Instant::now()<end {thread::sleep(Duration::from_millis(20));}
        assert!(child.0.try_wait().unwrap().expect("EOF shutdown").success());
        let (reopened,ready)=launch(&"b".repeat(32));
        assert_eq!(ready.resource_status,"verified_snapshot");
        assert_eq!(ready.resource.as_ref().unwrap().manifest_sha256,manifest_sha);
        assert_eq!(api(ready.port,&token(ready.port),json!({"api":1,"action":"status"}))["loaded"]["resourceVersion"],"web-1");
        assert_eq!(fs::read(pointer).unwrap(),before);
        drop(reopened);
    }

    /// The caller supplies an isolated copy of the trusted project's source+dist;
    /// this fixture launches the actual Python entry with its production flags.
    #[test]
    #[ignore = "requires an explicit isolated checkout and trusted Python"]
    fn actual_python_pipe() {
        use std::{env,io::{BufReader,Write},path::PathBuf,process::{Command,Stdio},sync::mpsc,thread,time::Duration};
        // Mirror the actual Rust launcher: canonical Windows paths are verbatim.
        let root=std::fs::canonicalize(PathBuf::from(env::var_os("STUDIO_PROTOCOL2_FIXTURE_ROOT")
            .expect("isolated fixture root"))).expect("canonical isolated fixture root");
        let entry=std::fs::canonicalize(root.join("tools/studio_native_authoring.py"))
            .expect("canonical isolated fixture entry");
        let python=PathBuf::from(env::var_os("STUDIO_PROTOCOL2_FIXTURE_PYTHON").unwrap_or_else(||"python".into()));
        let python=if python.is_absolute() {std::fs::canonicalize(python).expect("canonical fixture Python")} else {python};
        let core=std::fs::read_to_string(root.join("workflow_studio/version.py")).unwrap().lines()
            .find_map(|l|l.trim().strip_prefix("__version__ = \"").and_then(|v|v.strip_suffix('"'))).unwrap().to_owned();
        let signed=env::var_os("STUDIO_PROTOCOL2_FIXTURE_SIGNED").is_some();
        let compiled=env::var_os("STUDIO_PROTOCOL2_FIXTURE_COMPILED_ISSUER").is_some();
        assert!(!(signed && compiled),"choose exactly one fixture issuer");
        let mut session=if signed {
            Session::with_key("a".repeat(32),core,Some(*SigningKey::from_bytes(&[7;32]).verifying_key().as_bytes())).unwrap()
        } else {Session::new("a".repeat(32),core).unwrap()};
        if compiled { assert!(!session.hello()["publisherKey"].is_null(),"isolated compiled issuer required"); }
        let mut child=Command::new(python).args(["-I","-S","-B"]).arg(entry)
            .current_dir(root).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit()).spawn().unwrap();
        let input=child.stdin.as_mut().unwrap();
        let (tx,rx)=mpsc::sync_channel(1);
        let out=child.stdout.take().unwrap();
        thread::spawn(move ||{let mut reader=BufReader::new(out);loop {
            let next=read_frame(&mut reader);let end=next.as_ref().map(|v|v.is_empty()).unwrap_or(true);
            if tx.send(next).is_err()||end{return}
        }});
        let result=(||->Result<Ready,String>{
            writeln!(input,"{}",session.hello()).and_then(|_|input.flush()).map_err(|e|e.to_string())?;
            let deadline=std::time::Instant::now()+Duration::from_secs(25);
            loop {
                let line=rx.recv_timeout(deadline.saturating_duration_since(std::time::Instant::now()))
                    .map_err(|e|e.to_string())?.map_err(|e|e.to_string())?;
                match session.consume(&line).map_err(str::to_owned)?{
                    Response::Verification(reply)=>writeln!(input,"{reply}").and_then(|_|input.flush()).map_err(|e|e.to_string())?,
                    Response::Ready(ready)=>return Ok(ready),
                    Response::Close(_)=>return Err("unexpected owner response on P2 startup".into()),
                }
            }
        })();
        drop(child.stdin.take());
        let until=std::time::Instant::now()+Duration::from_secs(3);
        while std::time::Instant::now()<until {
            if child.try_wait().unwrap().is_some(){break;}
            thread::sleep(Duration::from_millis(20));
        }
        if child.try_wait().unwrap().is_none(){let _=child.kill();}
        let exit=child.wait().unwrap();
        let ready=result.expect("actual Python protocol 2");
        let expected=env::var("STUDIO_PROTOCOL2_FIXTURE_EXPECT_STATUS").unwrap_or_else(|_|if signed||compiled{"verified_snapshot".into()}else{"publisher_unconfigured".into()});
        assert_eq!(ready.resource_status,expected);
        assert_eq!(ready.resource.is_some(),expected=="verified_snapshot");
        assert!(exit.success());
    }

}
