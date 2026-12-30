// Source fragment injected ONLY into the explicitly built developer bundle.
// The real App refs and admission actor supply state; no synthetic user action.
let developerClose=null
const devId=value=>typeof value==='string'&&/^[a-f0-9]{32}$/.test(value)
const devReady=s=>/^[a-z][a-z0-9-]{0,127}$/.test(s.workspace)&&/^(new|stored):[a-f0-9]{64}$/.test(s.revision)&&
  s.mode==='memory'&&!s.active&&!s.busy&&!s.drafts&&!s.unknown&&!s.fault
const devClean=s=>devReady(s)&&!s.pending&&!s.undurable
const devBlocked=s=>s.drafts?'drafts':s.active?'active':s.unknown?'unknown':s.fault?'fault':s.busy?'busy':'unready'
const devReply=(kind,id,query)=>location.assign('/__studio_dev_'+kind+'_'+id+(query?'?'+new URLSearchParams(query):''))
Object.defineProperty(window,'__STUDIO_DEV_OWNER_CLOSE__',{value:Object.freeze({
 async begin(id){
  if(window.top!==window||!devId(id)||developerClose!==null)return
  const before=trustedCloseContext.readState()
  if(!devReady(before)){devReply('blocked',id,{reason:devBlocked(before)});return}
  const attempt={id,workspace:before.workspace,revision:null,confirmed:false}
  developerClose=attempt
  trustedCloseContext.freeze(true)
  try{
   const drained=await trustedCloseContext.drain()
   if(developerClose!==attempt)return
   const after=trustedCloseContext.readState()
   if(!drained||!devClean(after)||after.workspace!==attempt.workspace||!authoringAdmission.snapshot().frozen){
     developerClose=null;trustedCloseContext.freeze(false);devReply('blocked',id,{reason:devReady(after)?'drain':devBlocked(after)});return
   }
   attempt.revision=after.revision
   devReply('checkpoint',id,{workspace:after.workspace,revision:after.revision})
  }catch{
   if(developerClose===attempt){developerClose=null;trustedCloseContext.freeze(false);devReply('blocked',id,{reason:'drain'})}
  }
 },
 confirm(id,challenge){
  if(!devId(challenge)||id===challenge||developerClose?.id!==id||developerClose.confirmed||
     !authoringAdmission.snapshot().frozen)return
  const state=trustedCloseContext.readState()
  if(!devClean(state)||state.workspace!==developerClose.workspace||state.revision!==developerClose.revision)return
  developerClose.confirmed=true
  devReply('confirmed',id+'_'+challenge,{workspace:state.workspace,revision:state.revision})
 },
 // Native calls this only before sending any owner arm, or after independently
 // receiving exact private cancel/released status. Not reachable from ordinary
 // Web bundles, public API, user data or arbitrary bridge requests.
 release(id){
  if(!devId(id)||(developerClose!==null&&developerClose.id!==id))return
  developerClose=null;trustedCloseContext.freeze(false)
  devReply('released',id)
 }
}),writable:false,configurable:false})
