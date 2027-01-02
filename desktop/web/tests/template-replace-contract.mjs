import assert from 'node:assert/strict'
import fs from 'node:fs'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {webcrypto} from 'node:crypto'
import {createAuthoringAdmission,classifyTrustedCloseState} from '../src/authoringAdmission.js'
import {captureReplacementBasis,expectedReplacement} from '../src/templateReplace.js'
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
const data=JSON.parse(fs.readFileSync(new URL('../src/snapshot.json',import.meta.url),'utf8'))
const catalog=new Map(data.modules.map(m=>[m.ref,m])),workspaces=new Map(data.templates.map(t=>[t.id,t.host]))
const repo=fileURLToPath(new URL('../../../',import.meta.url))
const python=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','-c',String.raw`
import sys, json, tempfile, copy, base64
from pathlib import Path
sys.path.insert(0,'tests')
from template_draft_work_fixture import seed
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.inspection import graph_module_specs
from workflow_studio.authoring.installed import catalog_entries
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import Registry
from workflow_studio.catalog import digest
def ref(m): return m['module_id']+'@'+m['version']
fixtures=[]
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    for host in ('maya','blender'):
        directory=root/host
        f=seed(directory,host)
        api=GraphAuthoring(directory,module_directory=root/(host+'-library'))
        def call(action,**kw):return api.dispatch(dict(api=1,action=action,**kw))
        entry=f['entry'];identity=dict(id=entry['id'],snapshotSha256=entry['snapshot_sha256'])
        index=call('template-draft-list');snapshot=call('template-draft-load',**identity)
        before=call('load',workspace=f['workspace'])
        w=call('template-draft-work-load',**identity);row=next(r for r in w['eligible'] if r['kind']=='boolean')
        op=dict(kind='set-step-default',stepId=row['stepId'],field=row['field'],value=not row['baseValue'])
        work=call('template-draft-work-edit',revision=w['revision'],operation=op,**identity)
        overrides=json.loads(base64.b64decode(work['working_base64']))['overrides']
        saved=call('template-draft-work-save-module',revision=work['revision'],**identity)
        proof=call('template-draft-work-module-proof',overrides=overrides,**identity)
        undo=call('template-draft-work-edit',revision=work['revision'],operation={'kind':'undo'},**identity)
        redo=call('template-draft-work-edit',revision=undo['revision'],operation={'kind':'redo'},**identity)
        for x in (work,redo):x.pop('status')
        # Independent Python graph/registry metadata, derived from actual
        # standard installed library proof (no JS projection in this oracle).
        candidate=copy.deepcopy(before['graph'])
        target=next(n for n in candidate['nodes'] if n['id']==f['owner']);target['ref']=saved['ref']
        known={ref(m) for m in candidate['composites']}
        for item in saved['closure']:
            if item['ref'] not in known:
                candidate['composites'].append(json.loads(base64.b64decode(item['body_base64'])))
        graph=GraphWorkflow.parse(candidate);reg=Registry(graph.composites)
        after=dict(before,graph=graph.document(),canUndo=True,canRedo=False,modules=graph_module_specs(graph,reg),
                   embedded=[dict(e,canSave=reg.composites[e['ref']].raw['visibility']=='private') for e in catalog_entries(reg,host) if reg.composites[e['ref']].graph])
        _,store,doc,original=api._load(f['workspace'])
        candidate_doc=store.transition(doc,host,edited=graph.document())
        candidate_doc.pop('generation')
        def transition(work_revision):
            intent=dict(workspace=f['workspace'],baseRevision=before['revision'],workRevision=work_revision,overrides=overrides,
                        nodeId=f['owner'],ref=saved['ref'],sha256=saved['sha256'],**identity)
            return digest(dict(domain='template-work-replace-transition-v1',intent=intent,candidate=candidate_doc))
        fixtures.append(dict(transition=transition(work['revision']),redoTransition=transition(redo['revision']),host=host,workspace=f['workspace'],entry=entry,owner=f['owner'],snapshot=snapshot,index=index,
                             before=before,after=after,work=work,redo=redo,saved=saved,proof=proof,overrides=overrides))
sys.stdout.buffer.write(json.dumps(fixtures,ensure_ascii=False).encode("utf-8"))
`],{cwd:repo,encoding:'utf8',maxBuffer:4*1024*1024})
assert.equal(python.status,0,python.stderr)
const fixtures=JSON.parse(python.stdout)
const copy=v=>JSON.parse(JSON.stringify(v))
let handle,requests=[],release
const admission=createAuthoringAdmission((action,workspace,extra)=>{requests.push({action,workspace,extra});return handle(action,workspace,extra)},undefined,{catalog,workspaces})
const replacements=admission.templateReplacement
const close=()=>classifyTrustedCloseState({pending:[],admission:admission.snapshot()})
async function setup(f){
 handle=action=>action==='template-draft-list'?f.index:action==='template-draft-load'?f.snapshot:action==='template-draft-work-load'?f.work:f.saved
 const i=await admission.templateDrafts.list(),viewer=await admission.templateDrafts.load(i,i.entries.find(r=>r.id===f.entry.id),()=>true)
 const work=await admission.templateWork.load(viewer,()=>true)
 const saved=await admission.templatePromotion.save(viewer,work,()=>true)
 const basis={workspace:f.workspace,selected:f.owner,ids:[f.owner],state:f.before,checkpoint:{graph:f.before.graph,layout:f.before.layout}}
 const witness=admission.templatePromotion.witness(viewer,work)
 assert.equal(saved.ref,witness.ref);assert(captureReplacementBasis(viewer,basis))
 assert.equal(captureReplacementBasis(viewer,{...basis,ids:[f.owner,'qa_peer']}),null)
 assert.equal(captureReplacementBasis(viewer,{...basis,selected:'qa_peer',ids:['qa_peer']}),null)
 const expected=await expectedReplacement(viewer,work,witness,basis,catalog)
 assert.deepEqual(expected.after,f.after)
 return {f,viewer,work,basis,witness,expected}
}
const a=await setup(fixtures[0]),b=await setup(fixtures[1])
const transition=x=>x.work.revision===x.f.redo.revision?x.f.redoTransition:x.f.transition
const preview=x=>({...x.expected.after,workspace:x.expected.workspace,baseRevision:x.expected.before.revision,replacement:x.expected.replacement,transitionSha256:transition(x)})
const after=(x,rev='1')=>({...x.expected.after,revision:'stored:'+rev.repeat(64)})
const ack=(x,rev='1')=>({...preview(x),revision:after(x,rev).revision})
const proof=(x,rev='1')=>({...ack(x,rev),workspaceSha256:after(x,rev).revision.slice(7),undo:{graph:x.f.before.graph,layout:x.f.before.layout}})
const exactRequest=x=>({...x.expected.request,transitionSha256:transition(x)})
// Same content after an undo+redo has a fresh work generation. Reprove the
// already committed immutable module, without saving again.
handle=()=>a.f.redo
const fresh=await admission.templateWork.load(a.viewer,()=>true)
assert.equal(replacements.available(a.viewer,fresh,a.basis),false)
handle=()=>a.f.proof
await admission.templatePromotion.confirmCurrent(a.viewer,fresh,()=>true)
assert.equal(replacements.available(a.viewer,fresh,a.basis),true)
a.work=fresh;a.witness=admission.templatePromotion.witness(a.viewer,fresh);a.expected=await expectedReplacement(a.viewer,fresh,a.witness,a.basis,catalog)
assert.equal(requests.at(-1).action,'template-draft-work-module-proof')
let alive=true,at=requests.length
const cold=replacements.replace(a.viewer,a.work,a.basis,()=>alive);alive=false
await assert.rejects(cold);assert.equal(requests.length,at);assert(!close().unknown)
handle=()=>({...preview(a),layout:{groups:[],notes:[]}})
await assert.rejects(replacements.replace(a.viewer,a.work,a.basis,()=>true));assert(!close().unknown);assert.equal(requests.at(-1).action,'template-draft-work-replace-preview')
let releasePreview
alive=true;handle=()=>new Promise(r=>{releasePreview=r})
const retired=replacements.replace(a.viewer,a.work,a.basis,()=>alive)
while(!releasePreview)await new Promise(r=>setTimeout(r,0))
alive=false;releasePreview(preview(a));await assert.rejects(retired);assert(!close().unknown);assert.equal(requests.at(-1).action,'template-draft-work-replace-preview')
handle=action=>action.endsWith('preview')?preview(a):action.endsWith('instance')?ack(a):proof(a)
const accepted=await replacements.replace(a.viewer,a.work,a.basis,()=>true)
assert(close().unknown);assert(replacements.blocked(a.f.workspace))
let adopted
assert(replacements.adopt(accepted,()=>true,value=>adopted=value));assert.deepEqual(adopted,after(a));assert(!close().unknown)
assert.deepEqual(requests.slice(-3).map(r=>r.action),['template-draft-work-replace-preview','template-draft-work-replace-instance','template-draft-work-replace-proof'])
assert.deepEqual(requests.at(-2).extra,exactRequest(a));assert.deepEqual(requests.at(-1).extra,exactRequest(a))
// A perfect-shape ACK is not sufficient: actual authority rejects proof
// when no write was committed. No ordinary load or retry may undo the block.
handle=action=>action.endsWith('preview')?preview(b):action.endsWith('instance')?ack(b):(()=>{throw Error('proof 409')})()
await assert.rejects(replacements.replace(b.viewer,b.work,b.basis,()=>true));assert(close().unknown);assert(!admission.snapshot().ordinaryUnknown)
at=requests.length
await assert.rejects(replacements.replace(b.viewer,b.work,b.basis,()=>true))
await assert.rejects(admission.ordinary('edit',b.f.workspace,{}))
await assert.rejects(admission.ordinary('preflight',b.f.workspace,{}))
await assert.rejects(admission.ordinary('load',b.f.workspace))
await assert.rejects(admission.drainGesture('gesture-commit',b.f.workspace,{}))
assert.equal(requests.length,at)
handle=()=>a.f.before;assert(await admission.ordinary('load',a.f.workspace))
for(const invalid of [
 b.f.before,
 {...proof(b),undo:{graph:b.f.after.graph,layout:b.f.before.layout}},
 {...proof(b),undo:{graph:b.f.before.graph,layout:{groups:[],notes:[]}}},
 {...proof(b),transitionSha256:'f'.repeat(64)},
 {...proof(b),workspaceSha256:'f'.repeat(64)},
 {...proof(b),canRedo:true},
]){
 handle=()=>invalid
 await assert.rejects(replacements.readback(b.f.workspace,()=>true,()=>assert.fail('unproved state adopted')))
 assert(close().unknown)
}
handle=()=>proof(b,'3') // unproved ACK rev was never authoritative
assert.equal(await replacements.readback(b.f.workspace,()=>true,v=>adopted=v),'matched');assert(!close().unknown)
assert.deepEqual(adopted,after(b,'3'));assert.deepEqual(requests.at(-1).extra,exactRequest(b))
// An actual valid write with held ACK may retire only its view, not its
// independent proof. Generic old-workspace loading stays blocked until
// that proof, then detached recovery requires exact proven revision.
alive=true
handle=action=>action.endsWith('preview')?preview(a):action.endsWith('instance')?new Promise(r=>{release=r}):action==='load'?b.f.before:proof(a,'2')
const held=replacements.replace(a.viewer,a.work,a.basis,()=>alive)
while(!release)await new Promise(r=>setTimeout(r,0))
assert(close().busy);assert.equal(admission.snapshot().ordinaryWrites,1)
assert(replacements.inFlight(a.f.workspace))
at=requests.length;await assert.rejects(admission.ordinary('load',a.f.workspace));await assert.rejects(admission.ordinary('preflight',a.f.workspace,{}));assert.equal(requests.length,at)
assert(await admission.ordinary('load',b.f.workspace))
alive=false;release(ack(a,'2'));const detached=await held;release=null
assert(!replacements.adopt(detached,()=>alive,()=>assert.fail('retired adoption')));assert(close().unknown)
handle=()=>proof(a,'3');assert.equal(await replacements.readback(a.f.workspace,()=>true,()=>assert.fail('wrong committed revision')),'mismatch')
handle=()=>proof(a,'2');assert.equal(await replacements.readback(a.f.workspace,()=>true,v=>adopted=v),'matched');assert(!close().unknown)
assert.deepEqual(adopted,after(a,'2'))
let releaseActualProof
handle=action=>action.endsWith('preview')?preview(a):action.endsWith('instance')?ack(a,'8'):action==='load'?b.f.before:new Promise(r=>{releaseActualProof=r})
const proving=replacements.replace(a.viewer,a.work,a.basis,()=>true)
while(!releaseActualProof)await new Promise(r=>setTimeout(r,0))
assert(close().busy);assert.equal(admission.snapshot().ordinaryWrites,0);assert(replacements.inFlight(a.f.workspace))
at=requests.length;await assert.rejects(admission.ordinary('preflight',a.f.workspace,{}));await assert.rejects(admission.ordinary('load',a.f.workspace));assert.equal(requests.length,at)
assert(await admission.ordinary('load',b.f.workspace))
releaseActualProof(proof(a,'8'));const proofed=await proving;assert(replacements.adopt(proofed,()=>true,()=>{}));assert(!close().unknown)
// Freeze before proof admission: accepted CAS must not launch any new
// proof request while frozen. Later explicit proof may resolve.
handle=action=>action.endsWith('preview')?preview(a):new Promise(r=>{release=r})
const frozenHeld=replacements.replace(a.viewer,a.work,a.basis,()=>true)
while(!release)await new Promise(r=>setTimeout(r,0))
admission.freeze(true);await assert.rejects(replacements.readback(a.f.workspace,()=>true,()=>{}))
at=requests.length;release(ack(a,'4'));await assert.rejects(frozenHeld);assert.equal(requests.length,at);assert(close().unknown);release=null
admission.freeze(false)
handle=()=>proof(a,'4');assert.equal(await replacements.readback(a.f.workspace,()=>true,v=>adopted=v),'matched');assert(!close().unknown)
// A forged new revision ACK paired with an otherwise exact actual proof
// cannot silently adopt; explicit proof afterwards resolves the real rev.
handle=action=>action.endsWith('preview')?preview(a):action.endsWith('instance')?ack(a,'5'):proof(a,'6')
await assert.rejects(replacements.replace(a.viewer,a.work,a.basis,()=>true));assert(close().unknown)
handle=()=>proof(a,'6');assert.equal(await replacements.readback(a.f.workspace,()=>true,v=>adopted=v),'matched');assert(!close().unknown)
handle=action=>action.endsWith('preview')?preview(a):{...ack(a,'7'),transitionSha256:'0'.repeat(64)}
await assert.rejects(replacements.replace(a.viewer,a.work,a.basis,()=>true));assert(close().unknown);assert.equal(requests.at(-1).action,'template-draft-work-replace-instance')
handle=()=>proof(a,'7');assert.equal(await replacements.readback(a.f.workspace,()=>true,()=>{}),'matched');assert(!close().unknown)
console.log('template replace contract: actual Python source/installed closure and full-history transition digest oracle for both DCCs, independent proof, latest undo, blocked generic loads, frozen scope and no replay')
