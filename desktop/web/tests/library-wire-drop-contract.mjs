// Pure deterministic controller: exact native path index, unique typed/pinned
// candidate, dwell, read budget, late response and real-release permit.
import assert from 'node:assert/strict'
import {makeSpliceOps} from '../src/insertReceipt.js'
import {indexLibraryWireHits,classifyLibraryHit,classifyPlainLibraryHit,canSpliceLibraryModule,canTryWire,uniqueWireChoice,createLibraryWireDrop} from '../src/libraryWireDrop.js'
const rev='stored:'+'1'.repeat(64),sha='2'.repeat(64),keys=['source','output','target','input']
const edge={source:'src',output:'scene',target:'dst',input:'scene'},keyFor=e=>JSON.stringify(keys.map(k=>e[k]))
const graph={nodes:[{id:'src',ref:'source'},{id:'dst',ref:'target'},{id:'other',ref:'target'}],edges:[edge]}
const authority={graph,rev,workspace:'maya-blank'},line={id:'edge-1',key:keyFor(edge),revision:rev,link:edge}
const descriptor=ref=>ref==='source'?{outputs:[{name:'scene',artifact:'Scene'}]}:{inputs:[{name:'scene',artifact:'Scene'}]}
function fakeWire(e,l){
 const wrapper={getAttribute:n=>n==='data-insert-edge'?l.id:e[n.replace('data-edge-','')]}
 const path={isConnected:true,matches:s=>s==='.zgy-gedge__hit',closest:s=>s==='[data-insert-edge]'?wrapper:null}
 return {path,wrapper}
}
const first=fakeWire(edge,line),viewport={contains:el=>el!==outside},root={querySelectorAll:()=>[first.path]}
const outside={},blank=viewport,covered={matches:()=>false,closest:()=>({})}
const index=indexLibraryWireHits({root,viewport,edges:[line],authority,describe:descriptor})
assert.equal(index.size,1);const entry=index.get(first.path)
assert.deepEqual(entry.tuple,edge);assert.equal(entry.artifact,'Scene')
assert.deepEqual(classifyLibraryHit([first.path,blank],viewport,index),{mode:'wire',entry})
assert.deepEqual(classifyLibraryHit([blank],viewport,index),{mode:'blank'})
assert.deepEqual(classifyLibraryHit([outside],viewport,index),{mode:'outside'})
assert.deepEqual(classifyPlainLibraryHit(first.path,viewport),{mode:'blocked'})
assert.deepEqual(classifyPlainLibraryHit(covered,viewport),{mode:'blocked'})
assert.deepEqual(classifyPlainLibraryHit({matches:()=>false,closest:()=>null},viewport),{mode:'blocked'})
assert.deepEqual(classifyPlainLibraryHit(blank,viewport),{mode:'blank'})
assert.deepEqual(classifyPlainLibraryHit(outside,viewport),{mode:'outside'})




for(const hits of [[covered,first.path],[first.path,fakeWire(edge,line).path],[fakeWire(edge,line).path],[covered]])assert.deepEqual(classifyLibraryHit(hits,viewport,index),{mode:'blocked'})
first.path.isConnected=false;assert.deepEqual(classifyLibraryHit([first.path],viewport,index),{mode:'blocked'});first.path.isConnected=true
assert.equal(indexLibraryWireHits({root:{querySelectorAll:()=>[first.path,fakeWire(edge,line).path]},viewport,edges:[line],authority,describe:descriptor}).size,0)
assert.equal(indexLibraryWireHits({root,viewport,edges:[line,{...line}],authority,describe:descriptor}).size,0)
assert.equal(indexLibraryWireHits({root,viewport,edges:[{...line,link:{...edge}}],authority,describe:descriptor}).size,0)
const identity={source:'builtin',ref:'builtin.example@1.0.0',choiceSha:sha,revision:rev,workspace:'maya-blank',
 inputs:[{name:'scene-in',artifact:'Scene'}],outputs:[{name:'scene-out',artifact:'Scene'}]}
const choice={source:identity.source,ref:identity.ref,sha256:sha,input:'scene-in',output:'scene-out',artifact:'Scene'}
const response={api:1,revision:rev,message:'',choices:[choice]}
assert.ok(canSpliceLibraryModule(identity));assert.equal(canSpliceLibraryModule({...identity,outputs:[{name:"location",artifact:"OutputLocation"}]}),false);assert.ok(canTryWire(identity,entry));assert.deepEqual(uniqueWireChoice(response,identity,entry),((({artifact,...x})=>x)(choice)))
for(const bad of [
 {...response,revision:'stored:'+'9'.repeat(64)},
 {...response,message:'truncated'},
 {...response,choices:[choice,choice]},
 {...response,choices:[{...choice,sha256:'0'.repeat(64)}]},
 {...response,choices:[{...choice,source:'installed'}]},
 {...response,choices:[{...choice,input:'missing'}]},
 {...response,choices:[{...choice,artifact:'FrameRange'}]},
 {...response,choices:[choice,{}]}
])assert.equal(uniqueWireChoice(bad,identity,entry),null)
assert.equal(canTryWire({...identity,outputs:[]},entry),false)
const splice=makeSpliceOps(edge,choice,'middle',{x:500,y:-50})
assert.deepEqual(splice,[{kind:'disconnect',...edge},{kind:'add',id:'middle',ref:choice.ref,params:{},x:500,y:-50},
 {kind:'connect',...edge,target:'middle',input:choice.input,replace:false},
 {kind:'connect',...edge,source:'middle',output:choice.output,replace:false}])
const installedOps=makeSpliceOps(edge,{...choice,source:'installed'},'middle',{x:500,y:-50})
assert.equal(installedOps[1].kind,'add-installed');assert.equal(installedOps[1].sha256,sha)
assert.equal(makeSpliceOps(edge,{...choice,sha256:'bad'},'middle',{x:500,y:-50}),null)
assert.equal(makeSpliceOps(edge,choice,'middle',{x:100001,y:-50}),null)


const edge2={...edge,target:'other'},entry2={...entry,key:keyFor(edge2),tuple:edge2}
let enabled=true,idCounter=0,now=0,probes=0
const pending=new Map(),calls=[],published=[]
const probe=p=>{
 probes++
 if(p.x<0)return null
 if(p.x===0)return {mode:'blank',valid:true,position:p}
 if(p.x===3)return {mode:'blocked',valid:false,position:p}
 if(p.x===4)return {mode:'wire',entry,eligible:true,valid:false,position:p}
 return {mode:'wire',entry:p.x===2?entry2:entry,eligible:true,valid:true,position:p}
}
const ctl=createLibraryWireDrop({probe,scopeCurrent:()=>enabled,publish:(p,id)=>published.push([p,id]),
 request:(action,workspace,args)=>new Promise(resolve=>calls.push({action,workspace,args,resolve})),
 dwell:120,maxReads:1,schedule:(fn,d)=>{pending.set(++idCounter,{at:now+d,fn});return idCounter},cancel:id=>pending.delete(id)})
function advance(ms){now+=ms;for(const [id,t] of [...pending])if(t.at<=now){pending.delete(id);t.fn()}}
const at=x=>({x,y:0}),move=(x,id=identity)=>ctl.observe(at(x),id),release=(x,id=identity)=>ctl.observe(at(x),id,'release')
const flush=()=>new Promise(r=>setImmediate(r))
ctl.start(identity);assert.equal(move(1).phase,'dwell');advance(119)
assert.equal(calls.length,0);assert.equal(release(1).permit,undefined)
advance(1);assert.equal(calls.length,1);assert.deepEqual(calls[0].args,{revision:rev,edge})
assert.equal(release(1).permit,undefined);assert.equal(move(1).phase,'checking')
calls[0].resolve(response);await flush();assert.equal(published.at(-1)[0].phase,'ready')
assert.equal(move(1).highlight,entry.key);assert.equal(calls.length,1);assert.deepEqual(release(1).permit.position,at(1));assert.deepEqual(release(1).permit.choice,((({artifact,...x})=>x)(choice)))
for(const x of [2,3,4,-1])assert.equal(release(x)?.permit,undefined)
assert.equal(release(0).mode,'blank');assert.equal(release(0).valid,true)
assert.equal(move(2).phase,'dwell');advance(120);assert.equal(calls.length,1);assert.equal(published.at(-1)[0].phase,'invalid')
assert.equal(move(1).phase,'dwell');advance(120);assert.equal(calls.length,1);assert.equal(published.at(-1)[0].phase,'ready','move away and back reuses cached authority')
ctl.retire(identity);assert.equal(release(1),null);assert.equal(pending.size,0)
// A pending result from the old drag can never mark a new epoch ready.
// One global read is allowed; when it resolves the new target may request
// its own fresh result, but still requires dwell + authority + real release.
const other={...identity};ctl.start(identity);move(1);advance(120);assert.equal(calls.length,2)
ctl.retire(identity);ctl.start(other);move(2,other);advance(120);assert.equal(calls.length,2)
calls[1].resolve(response);await flush();assert.equal(calls.length,3);assert.deepEqual(calls[2].args.edge,edge2)
assert.equal(release(2,other).permit,undefined)
calls[2].resolve(response);await flush();assert.equal(move(2,other).phase,'ready')
enabled=false;assert.equal(release(2,other),null);ctl.retire(other);enabled=true
// Invalid or absent candidate is cached, never retried on rehover.
ctl.start(identity);move(1);advance(120);assert.equal(calls.length,4)
calls[3].resolve({...response,choices:[]});await flush();assert.equal(move(1).phase,'invalid')
move(0);move(1);advance(120);assert.equal(calls.length,4);assert.equal(release(1).permit,undefined)
ctl.retire();assert.equal(pending.size,0)
// Physical pointer moved before the next coalesced renderer frame. A timer
// may still wake on the former target, but must hit-test the latest point.
ctl.start(identity);move(1);ctl.track(at(2),identity);advance(120)
assert.equal(calls.length,4,'old edge must not request from an obsolete point')
assert.equal(published.at(-1)[0].phase,'dwell');advance(120);assert.equal(calls.length,5)
assert.deepEqual(calls[4].args.edge,edge2);ctl.retire();calls[4].resolve(response);await flush()
assert.equal(pending.size,0);assert.ok(probes>0)
console.log('PASS: native unique indexed hit, pinned typed authority, dwell/no-write release, one-read budget, retired/late result isolation.')
