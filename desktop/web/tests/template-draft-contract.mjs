import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {readFileSync} from 'node:fs'
import {webcrypto,createHash} from 'node:crypto'
import {captureTemplateDraft,parseExactTemplateJson,templateOriginKey} from '../src/templateDraft.js'
import {createAuthoringAdmission,classifyTrustedCloseState} from '../src/authoringAdmission.js'
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
const repo=fileURLToPath(new URL('../../../',import.meta.url))
const data=JSON.parse(readFileSync(new URL('../src/snapshot.json',import.meta.url),'utf8'))
const catalog=new Map(data.modules.map(m=>[m.ref,m])),workspaces=new Map(data.templates.map(t=>[t.id,t.host]))
const python=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','-c',`
import sys, json, base64, hashlib
sys.path.insert(0,'tests')
from test_template_draft import source_fixture, ref
from workflow_studio.authoring.inspection import inspect_composite
from workflow_studio.authoring.template_draft import capture_template_draft,serialize_template_draft
from workflow_studio.authoring.template_draft_store import _identifier
rev='stored:'+'a'*64
result=[]
for host in ('maya','blender'):
    root,outer,inner,_=source_fixture(host)
    graph=root.document()
    def record(path,raw):
        detail=dict(api=1,revision=rev,**inspect_composite(root,path))
        snapshot=capture_template_draft(workspace=host+'-blank',host=host,stored_revision=rev,expected_revision=rev,doc={'graph':graph,'pending':None},graph=root,path=path,ref=ref(raw),sha256=raw['sha256'])
        data=serialize_template_draft(snapshot,snapshot['origin'])
        entry=dict(id=_identifier(snapshot['origin']),origin=snapshot['origin'],snapshot_sha256=hashlib.sha256(data).hexdigest(),size=len(data),label=raw['name'])
        return {'detail':detail,'snapshot':snapshot,'entry':entry,'snapshot_base64':base64.b64encode(data).decode('ascii')}
    result.append({'host':host,'graph':graph,'outer':record(['outer_a'],outer),'sibling':record(['outer_b'],outer),'nested':record(['outer_a',outer['steps'][0]['id']],inner)})
print(json.dumps(result,ensure_ascii=True,separators=(',',':')))
`],{cwd:repo,encoding:'utf8',maxBuffer:2*1024*1024})
assert.equal(python.status,0,python.stderr||python.error)
const fixtures=JSON.parse(python.stdout),copy=x=>JSON.parse(JSON.stringify(x))
function expected(f,r,stack=[{graph:f.graph,detail:null}]){
 const result=captureTemplateDraft(f.graph,stack,r.detail,r.detail.revision,f.host+'-blank',f.host,catalog,workspaces)
 assert(result,'real Python graph/pin closure must be capturable')
 assert.deepEqual(result,r.snapshot);assert(Object.isFrozen(result)&&Object.isFrozen(result.definition.steps))
 assert.equal(createHash('sha256').update(templateOriginKey(result.origin)).digest('hex'),r.entry.id)
 return result
}
for(const f of fixtures){
 const a=expected(f,f.outer);expected(f,f.sibling);expected(f,f.nested,[{graph:f.graph,detail:null},{graph:copy(f.outer.detail.graph),detail:f.outer.detail}])
 assert(!JSON.stringify(a).includes('PRIVATE_INSTANCE_ONLY_7c864'))
 assert.equal(captureTemplateDraft(f.graph,[{graph:f.graph,detail:null}],f.outer.detail,'new:'+'a'.repeat(64),f.host+'-blank',f.host,catalog,workspaces),null)
 const bad=copy(f.graph);bad.composites.find(m=>m.module_id+'@'+m.version===f.outer.detail.ref).dependencies[0].sha256='f'.repeat(64)
 assert.equal(captureTemplateDraft(bad,[{graph:bad,detail:null}],f.outer.detail,f.outer.detail.revision,f.host+'-blank',f.host,catalog,workspaces),null)
}
for(const bad of ['{"x":1,"x":2}','{"a":9007199254740993}','{"a":0.100000000000000005}', '{"a":1e-400}', '{"a":"\\ud800"}','{"a":01}','{"a":NaN}','{"a":false} garbage'])assert.throws(()=>parseExactTemplateJson(bad))
assert.deepEqual(parseExactTemplateJson('{"zero":-0.0,"x":1e-07,"汉字":"😀","a":[false,null,1.0]}'),{zero:-0,x:1e-7,汉字:'😀',a:[false,null,1]})
const f=fixtures[0],record=f.outer,a=expected(f,record),b=expected(f,f.sibling)
const key=templateOriginKey(a.origin),siblingKey=templateOriginKey(b.origin)
function indexProof(entries,raw=Buffer.from(JSON.stringify({schema:1,entries},null,2)+'\n')){
 return {revision:'stored:'+createHash('sha256').update(raw).digest('hex'),index_base64:raw.toString('base64')}
}
const list=(entries=[],stored=entries.length>0)=>({api:1,entries,...(stored?indexProof(entries):{revision:'new',index_base64:null})})
const receipt=(row=record,over={},entries=[row.entry])=>({api:1,entry:row.entry,status:'saved',snapshot_base64:row.snapshot_base64,...indexProof(entries),...over})
let calls=[],onRequest=()=>{throw Error('unexpected')},release
const admission=createAuthoringAdmission((action,workspace,extra)=>{calls.push({action,workspace,extra});return onRequest(action,workspace,extra)},undefined,{catalog,workspaces})
const drafts=admission.templateDrafts,close=()=>classifyTrustedCloseState({workspace:'maya-blank',revision:a.origin.revision,pending:[],admission:admission.snapshot()})
onRequest=async()=>list()
let index=await drafts.list()
assert.equal(calls.length,1);assert(!close().unknown)
onRequest=()=>new Promise(resolve=>{release=resolve})
const pending=drafts.create(a,index,()=>true);assert.equal(admission.snapshot().ordinaryWrites,1);assert.equal(admission.snapshot().templateDraftInFlight,1)
assert(close().busy)
await assert.rejects(admission.ordinary('edit','maya-blank',{}),/未接受/);assert.equal(calls.length,2)
assert.deepEqual(calls[1],{action:'template-draft-create',workspace:'maya-blank',extra:{revision:a.origin.revision,path:a.origin.path,ref:a.origin.ref,sha256:a.origin.sha256,indexRevision:'new'}})
admission.freeze(true);await assert.rejects(drafts.list(),/关闭检查/);release(receipt());assert.equal((await pending).status,'saved');assert(!close().unknown)
admission.freeze(false)
onRequest=async()=>list([record.entry]);index=await drafts.list()
onRequest=async()=>receipt(record,{status:'already-saved'})
assert.equal((await drafts.create(a,index,()=>true)).status,'already-saved')
// A lost same-source response never changes generic uncertainty and cannot
// replay; another origin remains available.
onRequest=async()=>{throw Error('lost ACK')}
await assert.rejects(drafts.create(a,index,()=>true));assert.equal(drafts.state(key),'unknown');assert(close().unknown)
assert(!admission.snapshot().ordinaryUnknown)
const count=calls.length;await assert.rejects(drafts.create(a,index,()=>true));assert.equal(calls.length,count)
assert.equal(drafts.state(siblingKey),'ready')
onRequest=async()=>list([record.entry]);const next=await drafts.list()
onRequest=async()=>({api:1,entry:record.entry,snapshot_base64:record.snapshot_base64})
assert(await drafts.load(index,index.entries[0],()=>true));assert.equal(drafts.state(key),'unknown','pre-unknown list cannot reconcile')
assert(await drafts.load(next,next.entries[0],()=>true));assert.equal(drafts.state(key),'reconciled');assert(!close().unknown)
const noRetry=calls.length;await assert.rejects(drafts.create(a,next,()=>true));assert.equal(calls.length,noRetry)
onRequest=async()=>receipt(f.sibling,{snapshot_base64:record.snapshot_base64},[record.entry,f.sibling.entry])
await assert.rejects(drafts.create(b,next,()=>true));assert.equal(drafts.state(siblingKey),'unknown')
onRequest=async()=>list([record.entry]);const absent=await drafts.list();assert(equalUnknown(absent))
function equalUnknown(value){return value.entries.length===1&&drafts.state(siblingKey)==='unknown'}
onRequest=async()=>({api:1,entry:record.entry,snapshot_base64:record.snapshot_base64})
await drafts.load(absent,absent.entries[0],()=>true);assert.equal(drafts.state(siblingKey),'unknown')
onRequest=async()=>list([record.entry,f.sibling.entry]);const siblings=await drafts.list()
onRequest=async()=>({api:1,entry:f.sibling.entry,snapshot_base64:f.sibling.snapshot_base64})
let scope=true
await drafts.load(siblings,siblings.entries[1],()=>scope);assert.equal(drafts.state(siblingKey),'reconciled')
onRequest=async()=>{throw Error('generic edit lost')}
await assert.rejects(admission.ordinary('edit','maya-blank',{}));assert(admission.snapshot().ordinaryUnknown);assert(close().unknown)
onRequest=async()=>list([record.entry]);const fresh=await drafts.list()
onRequest=async()=>({api:1,entry:record.entry,snapshot_base64:record.snapshot_base64});await drafts.load(fresh,fresh.entries[0],()=>true)
assert(admission.snapshot().ordinaryUnknown,'template readback must not clear older generic unknown')
// Forged arbitrary stored token, exact digest over wrong index rows, reordered
// append, extra fields, noncanonical/oversized bytes, and malformed JSON are
// all failed writes; no later list alone turns them into success.
const forged=[
 receipt(record,{revision:'stored:'+'0'.repeat(64)}),
 receipt(record,{},[f.sibling.entry]),
 receipt(record,{},[record.entry,f.sibling.entry]),
 receipt(record,{...indexProof([record.entry],Buffer.from('{"schema":1,"schema":1,"entries":[]}'))}),
 receipt(record,{...indexProof([record.entry],Buffer.from(JSON.stringify({schema:1,entries:[record.entry],extra:true})))}),
 receipt(record,{index_base64:receipt().index_base64+' '}),
 receipt(record,{...indexProof([record.entry],Buffer.alloc(256*1024+1,32))}),
 receipt(record,{index_base64:null}),
]
for(const ack of forged){
 const calls=[]
 const adm=createAuthoringAdmission(async(action)=>{calls.push(action);return action==='template-draft-list'?list():ack},undefined,{catalog,workspaces})
 const controller=adm.templateDrafts,idx=await controller.list()
 await assert.rejects(controller.create(a,idx,()=>true))
 assert.equal(controller.state(key),'unknown');assert(adm.snapshot().templateDraftUnknown);assert(!adm.snapshot().ordinaryUnknown)
 await controller.list();assert.equal(controller.state(key),'unknown')
 const n=calls.length;await assert.rejects(controller.create(a,idx,()=>true));assert.equal(calls.length,n)
}
for(const ack of [
 receipt(f.sibling,{},[f.sibling.entry,record.entry]), // reordered append
 receipt(f.sibling,{},[f.sibling.entry]), // missing prior
 receipt(record,{status:'already-saved',...indexProof([record.entry],Buffer.from(JSON.stringify({schema:1,entries:[record.entry]})))}) // same semantic rows, different raw bytes
]){
 const adm=createAuthoringAdmission(async action=>action==='template-draft-list'?list([record.entry]):ack,undefined,{catalog,workspaces})
 const controller=adm.templateDrafts,idx=await controller.list(),candidate=ack.entry.id===record.entry.id?a:b
 await assert.rejects(controller.create(candidate,idx,()=>true));assert.equal(controller.state(templateOriginKey(candidate.origin)),'unknown')
}
for(const value of [
 {...list(),index_base64:'AAAA'},
 {...list([record.entry]),revision:'stored:'+'f'.repeat(64)},
 {...list([record.entry]),...indexProof([f.sibling.entry])},
 {...list([record.entry]),index_base64:null},
 {api:1,revision:'new',entries:[]},
]){
 const adm=createAuthoringAdmission(async()=>value,undefined,{catalog,workspaces})
 await assert.rejects(adm.templateDrafts.list());assert(!adm.snapshot().templateDraftUnknown)
}
console.log('Template draft contract: two actual Python hosts, exact nested/defaults/b64/strict JSON, index CAS, typed close and per-origin sticky unknown/no replay.')
