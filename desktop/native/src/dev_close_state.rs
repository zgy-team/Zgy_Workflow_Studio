//! Local developer-only native close control. Never a production IPC/router.
use std::time::Instant;

#[derive(Debug,Clone,PartialEq,Eq)]
pub(crate) enum DevPageResult { Blocked(String), Checkpoint(String,String) }

pub(crate) struct DevCloseState {
    id:String,
    deadline:Instant,
    invalidated:bool,
    result:Option<DevPageResult>,
    confirm:Option<String>,
    confirmed:bool,
    releasing:bool,
    released:bool,
    permit:bool,
    consumed:bool,
}
fn valid_hex(value:&str,n:usize)->bool{
    value.len()==n&&value.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))
}
fn valid_workspace(value:&str)->bool{
    !value.is_empty()&&value.len()<=128&&value.as_bytes()[0].is_ascii_lowercase()
        &&value.bytes().all(|b|b.is_ascii_lowercase()||b.is_ascii_digit()||b==b'-')
}
fn valid_revision(value:&str)->bool{
    value.strip_prefix("stored:").or_else(||value.strip_prefix("new:")).is_some_and(|v|valid_hex(v,64))
}
impl DevCloseState {
    pub(crate) fn new(id:String,deadline:Instant)->Self{
        Self{id,deadline,invalidated:false,result:None,confirm:None,confirmed:false,releasing:false,released:false,permit:false,consumed:false}
    }
    pub(crate) fn valid(&self)->bool{!self.invalidated&&Instant::now()<self.deadline}
    pub(crate) fn page_result(&self)->Option<DevPageResult>{self.valid().then(||self.result.clone()).flatten()}
    pub(crate) fn expect_confirmation(&mut self,new_id:String)->bool{
        if !self.valid()||!matches!(self.result,Some(DevPageResult::Checkpoint(_, _)))||
            self.releasing||self.confirm.is_some()||new_id==self.id||!valid_hex(&new_id,32){return false}
        self.confirm=Some(new_id); true
    }
    pub(crate) fn confirmed(&self)->bool{self.valid()&&self.confirmed&&!self.releasing}
    pub(crate) fn expect_release(&mut self){self.releasing=true;self.permit=false}
    // Release acknowledgements may be needed after an unarmed page timeout.
    // They never create permission to close; invalidated documents stay unsafe.
    pub(crate) fn released(&self)->bool{!self.invalidated&&self.releasing&&self.released}
    pub(crate) fn grant(&mut self,id:&str,workspace:&str,revision:&str)->bool{
        if !self.confirmed()||self.id!=id||self.released||self.consumed||self.permit||
            self.result.as_ref()!=Some(&DevPageResult::Checkpoint(workspace.into(),revision.into())) {return false}
        self.permit=true;true
    }
    pub(crate) fn consume(&mut self)->bool{
        if !self.confirmed()||self.released||!self.permit||self.consumed{return false}
        self.permit=false;self.consumed=true;true
    }
    pub(crate) fn consumed(&self)->bool{self.consumed&&!self.invalidated}
    pub(crate) fn revoke(&mut self)->bool{self.permit=false;!self.consumed}
    pub(crate) fn receive(&mut self,dest:&tauri::Url){
        let path=dest.path();
        if path=="/"{self.invalidated=true;return}
        if self.invalidated||!path.starts_with("/__studio_dev_"){return}
        if dest.fragment().is_some(){self.invalidated=true;return}
        if path==format!("/__studio_dev_released_{}",self.id)&&dest.query().is_none()&&self.releasing&&!self.released{
            self.released=true;return
        }
        if !self.valid()||self.releasing{self.invalidated=true;return}
        let rows=dest.query_pairs().collect::<Vec<_>>();
        if path==format!("/__studio_dev_blocked_{}",self.id)&&self.result.is_none(){
            if let [reason]=rows.as_slice(){
                if reason.0=="reason"&&matches!(reason.1.as_ref(),"drafts"|"active"|"busy"|"unknown"|"fault"|"unready"|"drain"){
                    self.result=Some(DevPageResult::Blocked(reason.1.to_string()));return
                }
            }
            self.invalidated=true;return
        }
        let [workspace,revision]=rows.as_slice() else{self.invalidated=true;return};
        if workspace.0!="workspace"||revision.0!="revision"||!valid_workspace(&workspace.1)||!valid_revision(&revision.1){self.invalidated=true;return}
        let pair=DevPageResult::Checkpoint(workspace.1.to_string(),revision.1.to_string());
        if path==format!("/__studio_dev_checkpoint_{}",self.id)&&self.result.is_none(){
            self.result=Some(pair);return
        }
        if let Some(confirm)=&self.confirm{
            if path==format!("/__studio_dev_confirmed_{}_{}",self.id,confirm)
                &&self.result.as_ref()==Some(&pair)&&!self.confirmed{
                self.confirmed=true;return
            }
        }
        // All other reserved control navigation, even malformed/late, retires
        // the current document evidence; never consume a permit after it.
        self.invalidated=true;
    }
}

#[cfg(test)]
mod tests{
    use super::*;
    use std::time::Duration;
    const ID:&str="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    const CONFIRM:&str="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    fn url(path:&str)->tauri::Url{tauri::Url::parse(&format!("http://127.0.0.1:9999{path}")).unwrap()}
    fn rev()->String{format!("stored:{}","c".repeat(64))}
    fn fresh()->DevCloseState{DevCloseState::new(ID.into(),Instant::now()+Duration::from_secs(10))}
    fn checkpoint(c:&mut DevCloseState){c.receive(&url(&format!("/__studio_dev_checkpoint_{ID}?workspace=blender-obj&revision={}",rev())))}
    fn confirm(c:&mut DevCloseState){
        assert!(c.expect_confirmation(CONFIRM.into()));
        c.receive(&url(&format!("/__studio_dev_confirmed_{ID}_{CONFIRM}?workspace=blender-obj&revision={}",rev())));
        assert!(c.confirmed())
    }
    #[test]
    fn exact_current_dynamic_workspace_only_once(){
        let mut c=fresh();checkpoint(&mut c);
        assert_eq!(c.page_result(),Some(DevPageResult::Checkpoint("blender-obj".into(),rev())));
        assert!(!c.grant(ID,"blender-obj",&rev()));confirm(&mut c);
        assert!(!c.grant(ID,"maya-fbx",&rev()));assert!(c.grant(ID,"blender-obj",&rev()));assert!(c.consume());assert!(!c.consume());
    }
    #[test]
    fn malformed_wrong_replayed_release_or_reload_invalidates(){
        for path in ["/__studio_dev_released_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "/__studio_dev_checkpoint_eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee","/","/__studio_dev_checkpoint_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#bad"]{
            let mut c=fresh();checkpoint(&mut c);confirm(&mut c);assert!(c.grant(ID,"blender-obj",&rev()));
            c.receive(&url(path));assert!(!c.consume())
        }
    }
    #[test]
    fn real_blocked_draft_is_not_permission_and_cancel_revokes(){
        let mut c=fresh();c.receive(&url(&format!("/__studio_dev_blocked_{ID}?reason=drafts")));
        assert_eq!(c.page_result(),Some(DevPageResult::Blocked("drafts".into())));
        assert!(!c.grant(ID,"blender-obj",&rev()));
        let mut c=fresh();checkpoint(&mut c);confirm(&mut c);assert!(c.grant(ID,"blender-obj",&rev()));
        assert!(c.revoke());assert!(!c.consume());c.expect_release();
        c.receive(&url(&format!("/__studio_dev_released_{ID}")));assert!(c.released())
    }
}
