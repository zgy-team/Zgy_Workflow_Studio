//! P4 private owner-only close control. No WebView IPC or window termination.
use crate::lower_hex;
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::{json, Value};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all="kebab-case")]
pub enum CloseAction { Arm, Prepare, Status, Cancel }

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all="kebab-case")]
pub enum CloseStatus { Armed, Blocked, Sealed, NotSealed, Released }

fn workspace(value:&str)->bool {
    let bytes=value.as_bytes();
    !bytes.is_empty() && bytes.len()<=128 && bytes[0].is_ascii_lowercase() &&
        bytes.iter().all(|b|b.is_ascii_lowercase()||b.is_ascii_digit()||*b==b'-')
}
fn revision(value:&str)->bool {
    value.strip_prefix("stored:").or_else(||value.strip_prefix("new:"))
        .is_some_and(|v|lower_hex(v,64))
}
fn explicit_string<'de,D:Deserializer<'de>>(d:D)->Result<Option<String>,D::Error>{
    String::deserialize(d).map(Some)
}
fn identity(action:CloseAction, workspace_value:Option<&str>, revision_value:Option<&str>)->bool{
    match action {
        CloseAction::Arm=>workspace_value.is_none()&&revision_value.is_none(),
        _=>workspace_value.is_some_and(workspace)&&revision_value.is_some_and(revision),
    }
}

#[derive(Debug)]
#[cfg_attr(any(test, feature="owner-window-fixture"), derive(Clone))]
pub struct CloseRequest {
    action: CloseAction,
    close_id: String,
    workspace: Option<String>,
    revision: Option<String>,
}
impl CloseRequest {
    pub fn arm(close_id:String)->Result<Self,&'static str>{
        Self::new(CloseAction::Arm,close_id,None,None)
    }
    pub fn for_checkpoint(action:CloseAction,close_id:String,workspace:String,revision:String)->Result<Self,&'static str>{
        Self::new(action,close_id,Some(workspace),Some(revision))
    }
    fn new(action:CloseAction,close_id:String,workspace:Option<String>,revision:Option<String>)->Result<Self,&'static str>{
        if !lower_hex(&close_id,32)||!identity(action,workspace.as_deref(),revision.as_deref()){
            return Err("invalid close owner request");
        }
        Ok(Self{action,close_id,workspace,revision})
    }
    pub(crate) fn frame(&self,nonce:&str)->Result<Value,&'static str>{
        if self.close_id==nonce{return Err("close identity equals launch nonce")}
        let mut frame=json!({"kind":"native-close-control","protocol":1,"nonce":nonce,
            "action":self.action,"closeId":self.close_id});
        if let (Some(workspace),Some(revision))=(&self.workspace,&self.revision){
            frame["workspace"]=json!(workspace);frame["revision"]=json!(revision);
        }
        Ok(frame)
    }
    pub(crate) fn matches(&self,result:&CloseResult)->bool{
        self.action==result.action&&self.close_id==result.close_id&&
            self.workspace==result.workspace&&self.revision==result.revision
    }
}

/// Strict echoed response; unknown/duplicate fields, null optional identity,
/// invalid status for the action, or stale identity are rejected.
#[derive(Debug,Deserialize)]
#[serde(rename_all="camelCase",deny_unknown_fields)]
pub struct CloseResult {
    protocol:u8,
    nonce:String,
    action:CloseAction,
    close_id:String,
    #[serde(default,deserialize_with="explicit_string")]
    workspace:Option<String>,
    #[serde(default,deserialize_with="explicit_string")]
    revision:Option<String>,
    status:CloseStatus,
}
impl CloseResult {
    pub fn status(&self)->CloseStatus{self.status}
    pub(crate) fn valid(&self,nonce:&str)->bool{
        self.protocol==1&&self.nonce==nonce&&lower_hex(&self.close_id,32)&&self.close_id!=nonce&&
            identity(self.action,self.workspace.as_deref(),self.revision.as_deref())&&
            matches!((self.action,self.status),
                (_,CloseStatus::Blocked)|
                (CloseAction::Arm,CloseStatus::Armed)|
                (CloseAction::Prepare,CloseStatus::Sealed)|
                (CloseAction::Status,CloseStatus::Sealed|CloseStatus::NotSealed|CloseStatus::Released)|
                (CloseAction::Cancel,CloseStatus::Released))
    }
}
