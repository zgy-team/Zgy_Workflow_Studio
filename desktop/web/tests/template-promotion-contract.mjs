import assert from 'node:assert/strict'
import fs from 'node:fs'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {webcrypto,createHash} from 'node:crypto'
import {parseExactTemplateJson,canonicalTemplateLexical} from '../src/templateDraft.js'
import {expectedPromotion} from '../src/templatePromotion.js'
import {createAuthoringAdmission,classifyTrustedCloseState} from '../src/authoringAdmission.js'
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
const data=JSON.parse(fs.readFileSync(new URL('../src/snapshot.json',import.meta.url),'utf8'))
const catalog=new Map(data.modules.map(m=>[m.ref,m])),workspaces=new Map(data.templates.map(t=>[t.id,t.host]))
const repo=fileURLToPath(new URL('../../../',import.meta.url))
const py=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','-c',String.raw`
import sys, json, copy, base64, hashlib, tempfile
from pathlib import Path
sys.path.insert(0,'tests')
from template_draft_work_fixture import seed
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.model import Registry
from workflow_studio.catalog import canonical, digest
from workflow_studio.module_paths import dcc_scope, manifest_path
from workflow_studio.storage import ModuleLibrary
def b64(data): return base64.b64encode(data).decode('ascii')
def ref(m): return m['module_id']+'@'+m['version']
result=[]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for host in ('maya','blender'):
        folder=root/host
        fixture=seed(folder,host)
        api=GraphAuthoring(folder)
        def call(action,**kw): return api.dispatch(dict(api=1,action=action,**kw))
        entry=fixture['entry']; identity=dict(id=entry['id'],snapshotSha256=entry['snapshot_sha256'])
        saved=call('template-draft-load',**identity)
        index=call('template-draft-list')
        first=call('template-draft-work-load',**identity)
        row=next(r for r in first['eligible'] if r['kind']=='boolean')
        op=dict(kind='set-step-default',stepId=row['stepId'],field=row['field'],value=not row['baseValue'])
        edited=call('template-draft-work-edit',revision=first['revision'],operation=op,**identity)
        work=json.loads(base64.b64decode(edited['working_base64']))
        overrides=work['overrides']
        snapshot=json.loads(base64.b64decode(saved['snapshot_base64']))
        target=digest(dict(domain='template-work-module-v1',overrides=overrides,**identity))
        definition=copy.deepcopy(snapshot['definition'])
        suffix=' · 副本 '+target[:8]
        definition.update(module_id='local.graph.'+target,version='1.0.0',name=definition['name'][:100-len(suffix)]+suffix)
        steps={s['id']:s for s in definition['steps']}
        for change in overrides: steps[change['stepId']]['params'][change['field']]=change['value']
        definition.pop('sha256')
        definition['sha256']=digest(definition)
        manifests=sorted([definition]+snapshot['dependencies'],key=ref)
        library=ModuleLibrary(root/(host+'-library'))
        library.load();library.save(manifests)
        registry=Registry(manifests)
        raw_index=library.path.read_bytes()
        closure=[]
        for m in manifests:
            r=dict(ref=ref(m),sha256=m['sha256'],dcc=dcc_scope(registry,ref(m)))
            raw=manifest_path(library.root,r['dcc'],r['ref']).read_bytes()
            assert json.loads(raw)==m
            r['body_base64']=b64(canonical(json.loads(raw)))
            closure.append(r)
        common=dict(api=1,ref=ref(definition),sha256=definition['sha256'],indexRevision='stored:'+hashlib.sha256(raw_index).hexdigest(),index_base64=b64(raw_index),closure=closure,**identity)
        receipt=dict(status='saved',added=len(closure),revision=edited['revision'],**common)
        proof=dict(status='available',**common)
        row2=next(r for r in first['eligible'] if r['field']=='fps')
        op2=dict(kind='set-step-default',stepId=row2['stepId'],field=row2['field'],value=24)
        changed=call('template-draft-work-edit',revision=edited['revision'],operation=op2,**identity)
        for value in (edited,changed):value.pop('status')
        result.append(dict(host=host,entry=entry,index=index,snapshot=saved,work=edited,changed=changed,receipt=receipt,proof=proof,overrides=overrides))
# Real Python canonical number spellings and codepoint sorting, not JS Number re-encoding.
value={'😀':1.0,'\ue000':-0.0,'z':1e-7,'x':[0.1,1e-6], 'ctrl':'\n\t\b\x0b'}
print(json.dumps(dict(fixtures=result,lexical=json.dumps(value,ensure_ascii=False,indent=2),canonical=canonical(value).decode()),ensure_ascii=True))
`],{cwd:repo,encoding:'utf8',maxBuffer:4*1024*1024})
assert.equal(py.status,0,py.stderr||py.error)
const {fixtures,lexical,canonical}=JSON.parse(py.stdout)
assert.equal(canonicalTemplateLexical(parseExactTemplateJson(lexical,{lexical:true})),canonical)
assert.throws(()=>parseExactTemplateJson('{"a":1,"a":2}',{lexical:true}))
const clone=v=>JSON.parse(JSON.stringify(v))
let requests=[],handle,release
const admission=createAuthoringAdmission((action,workspace,extra)=>{requests.push({action,workspace,extra});return handle(action,extra)},undefined,{catalog,workspaces})
const controller=admission.templatePromotion,close=()=>classifyTrustedCloseState({pending:[],admission:admission.snapshot()})
async function loaded(f){
 handle=action=>action==='template-draft-list'?f.index:action==='template-draft-load'?f.snapshot:f.work
 const index=await admission.templateDrafts.list(),viewer=await admission.templateDrafts.load(index,index.entries.find(r=>r.id===f.entry.id),()=>true)
 const work=await admission.templateWork.load(viewer,()=>true)
 const expected=await expectedPromotion(viewer,work,catalog)
 assert.equal(expected.ref,f.receipt.ref);assert.equal(expected.sha256,f.receipt.sha256)
 assert.deepEqual(expected.closure.map(({ref,sha256,dcc})=>({ref,sha256,dcc})),f.receipt.closure.map(({ref,sha256,dcc})=>({ref,sha256,dcc})))
 return {viewer,work}
}
const maya=fixtures[0],blender=fixtures[1]
const a=await loaded(maya),b=await loaded(blender)
assert(controller.canSave(a.viewer,a.work))
// A cold retired scope never sends a mutation.
let alive=true;const before=requests.length
const retired=controller.save(a.viewer,a.work,()=>alive);alive=false
await assert.rejects(retired);assert.equal(requests.length,before)
handle=()=>new Promise(r=>{release=r})
const pending=controller.save(a.viewer,a.work,()=>true)
while(!release)await new Promise(r=>setTimeout(r,0))
assert(close().busy);assert.equal(admission.snapshot().ordinaryWrites,1)
await assert.rejects(admission.ordinary('edit','maya-blank',{}),/未接受/)
admission.freeze(true);await assert.rejects(controller.proof(a.viewer,()=>true))
release(maya.receipt);const saved=await pending;admission.freeze(false)
assert.equal(saved.ref,maya.receipt.ref);assert(!close().unknown)
assert(!controller.canSave(a.viewer,a.work));assert.equal(controller.status(a.viewer,a.work).state,'saved')
assert.deepEqual(requests.at(-1),{action:'template-draft-work-save-module',workspace:undefined,extra:{id:maya.entry.id,snapshotSha256:maya.entry.snapshot_sha256,revision:maya.work.revision}})
handle=()=>({...blender.receipt,sha256:'f'.repeat(64)})
await assert.rejects(controller.save(b.viewer,b.work,()=>true));assert.equal(controller.status(b.viewer,b.work).state,'unknown');assert(close().unknown)
const noRetry=requests.length;await assert.rejects(controller.save(b.viewer,b.work,()=>true));assert.equal(requests.length,noRetry)
// The user may independently edit/reload working state; proof must retain
// the earlier intent, not recompute from or silently replay current values.
handle=()=>blender.changed
const newer=await admission.templateWork.load(b.viewer,()=>true)
assert.equal(controller.status(b.viewer,newer).state,'unknown')
handle=()=>({...blender.proof,status:'not-found',indexRevision:'new',index_base64:null,closure:[]})
assert.equal(await controller.proof(b.viewer,()=>true),null);assert(close().unknown)
for(const corrupt of [
 {...blender.proof,indexRevision:'stored:'+'f'.repeat(64)},
 {...blender.proof,closure:blender.proof.closure.slice(1)},
 {...blender.proof,closure:blender.proof.closure.map((r,i)=>i? r:{...r,body_base64:Buffer.from('{}').toString('base64')})},
 {...blender.proof,closure:blender.proof.closure.map((r,i)=>i?r:{...r,body_base64:Buffer.concat([Buffer.from([0xef,0xbb,0xbf]),Buffer.from(r.body_base64,'base64')]).toString('base64')})},
 {...blender.proof,closure:blender.proof.closure.map((r,i)=>i?r:{...r,body_base64:Buffer.from(JSON.stringify(JSON.parse(Buffer.from(r.body_base64,'base64').toString()),null,2)).toString('base64')})},
 {...blender.proof,status:'not-found',closure:[]},
 {...blender.proof,ref:maya.receipt.ref},
]){
 handle=()=>corrupt;await assert.rejects(controller.proof(b.viewer,()=>true));assert(close().unknown)
}
let scope=true,proofRelease
handle=()=>new Promise(r=>{proofRelease=r})
const delayed=controller.proof(b.viewer,()=>scope);scope=false;proofRelease(blender.proof);await delayed;assert(close().unknown)
const bomIndex=Buffer.concat([Buffer.from([0xef,0xbb,0xbf]),Buffer.from(blender.proof.index_base64,'base64')])
const withBom={...blender.proof,indexRevision:'stored:'+createHash('sha256').update(bomIndex).digest('hex'),index_base64:bomIndex.toString('base64')}
handle=()=>withBom
assert(await controller.proof(b.viewer,()=>true));assert(!close().unknown)
assert.equal(controller.status(b.viewer,newer).previous.ref,blender.receipt.ref);assert(controller.canSave(b.viewer,newer))
assert.deepEqual(requests.at(-1),{action:'template-draft-work-module-proof',workspace:undefined,extra:{id:blender.entry.id,snapshotSha256:blender.entry.snapshot_sha256,overrides:blender.overrides}})
assert(!admission.snapshot().ordinaryUnknown)
console.log('template promotion contract: exact Python canonical root / nested closure for both DCCs, actual index raw, cold retirement, close freeze, unknown no replay, independent later work')
