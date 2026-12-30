//! Private native-launch protocol 2. No URL, path, command, or arbitrary key is accepted.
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
}
pub enum Response {
    Verification(Value),
    Ready(Ready),
}
pub struct Session {
    nonce: String,
    core: String,
    key: Option<VerifyingKey>,
    seen: HashSet<String>,
    verified: HashMap<String,ManifestIdentity>,
    finished: bool,
}
impl Session {
    pub fn new(nonce: String, core: String) -> Result<Self, &'static str> {
        Self::with_key(nonce, core, PUBLISHER_KEY)
    }
    // Not accessible via runtime input; tests inject a fixture key only here.
    fn with_key(nonce: String, core: String, key: Option<[u8; 32]>) -> Result<Self, &'static str> {
        if !lower_hex(&nonce, 32) || !core_version(&core) { return Err("invalid launch identity"); }
        let key = key.map(|v| VerifyingKey::from_bytes(&v).map_err(|_| "invalid compiled issuer")).transpose()?;
        Ok(Self { nonce, core, key, seen: HashSet::new(), verified: HashMap::new(), finished: false })
    }
    pub fn hello(&self) -> Value {
        json!({"kind":"native-hello","protocol":2,"nonce":self.nonce,
               "publisherKey":self.key.as_ref().map(|k| hex(k.as_bytes()))})
    }
    pub fn consume(&mut self, line: &[u8]) -> Result<Response, &'static str> {
        if self.finished || line.is_empty() || line.len() > LARGE_LIMIT || !line.ends_with(b"\n") {
            return Err("unexpected or oversized native frame");
        }
        let frame: Frame = serde_json::from_slice(line).map_err(|_| "invalid native frame")?;
        match frame {
            Frame::Verify(v) => self.verify(v),
            Frame::Ready(r) => {
                if line.len() > SMALL_LIMIT { return Err("ready frame too large"); }
                self.ready(r)
            }
        }
    }
    fn verify(&mut self, msg: Verify) -> Result<Response, &'static str> {
        let key = self.key.as_ref().ok_or("publisher not configured")?;
        if msg.protocol != 2 || msg.nonce != self.nonce || !lower_hex(&msg.request_id,32) ||
            !lower_hex(&msg.manifest_sha256,64) || self.seen.len() >= MAX_VERIFIES ||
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
        if let Some(identity)=declaration { self.verified.insert(digest.clone(),identity); }
        Ok(Response::Verification(json!({"kind":"native-verified","protocol":2,"nonce":self.nonce,
            "requestId":msg.request_id,"manifestSha256":digest,"verified":verified})))
    }
    fn ready(&mut self, r: Ready) -> Result<Response, &'static str> {
        if r.protocol != 2 || r.nonce != self.nonce || r.version != self.core ||
            r.mode != "authoring" || r.port == 0 { return Err("native readiness identity mismatch"); }
        match (&self.key,r.resource_status.as_str(),&r.resource) {
            (None,"publisher_unconfigured",None) => {},
            (Some(_),"no_selection"|"selection_unavailable"|"readiness_rollback",None) => {},
            (Some(_),"verified_snapshot",Some(s)) if resource_version(&s.resource_version) &&
                kit_version(&s.kit_version) && lower_hex(&s.kit_commit,40) &&
                lower_hex(&s.manifest_sha256,64) && self.verified.get(&s.manifest_sha256).is_some_and(|m|m.matches(s)) &&
                s.native_api == 1 && s.core_version == self.core => {},
            _ => return Err("unsupported native resource readiness"),
        }
        self.finished = true;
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
