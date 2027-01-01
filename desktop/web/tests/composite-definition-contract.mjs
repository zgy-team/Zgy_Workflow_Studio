import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {compositeDefinition,COMPOSITE_DEFINITION_PAGE_SIZE as size} from '../src/compositeDefinition.js'
const repo=fileURLToPath(new URL('../../../',import.meta.url))
const processResult=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','-c',"import runpy;runpy.run_path('tests/composite_definition_fixture.py',run_name='__main__')"],{cwd:repo,encoding:'utf8',maxBuffer:2*1024*1024})
assert.equal(processResult.status,0,processResult.stderr||processResult.error)
const {root,first,second,outer,nested,keys,officialRoot,officialReceipt,officialKey}=JSON.parse(processResult.stdout)
const clone=v=>JSON.parse(JSON.stringify(v)),rev=first.revision
const layers=[{graph:root,detail:null}]
const inspect=(receipt,stack=layers,rootGraph=root)=>compositeDefinition(rootGraph,stack,receipt,rev)
const find=(projection,key)=>projection.rows.find(row=>row.key===key)
const before=clone({root,first,second,outer,nested})
const result=inspect(first);assert(result);assert.equal(size,16)
assert(result.rows.length>16);assert(result.bindings.length>16)
assert.equal(result.bindings.filter(b=>b.parameter===keys.directory).length,20)
const firstOwner=root.nodes.find(n=>n.id==='first')
const raw=root.composites.find(m=>m.module_id+'@'+m.version===first.ref)
assert.deepEqual(result.rows.map(r=>[r.key,r.kind,r.defaultValue,r.currentValue]),raw.parameters.map(p=>[p.key,p.kind,p.default,firstOwner.params[p.key]]))
assert.deepEqual(find(result,keys.targets).currentValue,['\ufeff','甲'])
assert.equal(find(result,keys.zip).defaultValue,true)
assert.equal(find(result,keys.zip).currentValue,false)
assert.equal(find(result,keys.frames).currentValue,null)
assert.equal(find(result,keys.name).currentValue.length,261)
assert.deepEqual(find(result,keys.options).currentValue,{test:[null,false,' ']})
assert.equal(find(inspect(second),keys.directory).currentValue,'second')
assert.deepEqual(find(inspect(second),keys.frames).currentValue,[-1,42])
const nestedLayers=[...layers,{graph:clone(outer.graph),detail:outer}]
assert.equal(find(inspect(nested,nestedLayers),keys.directory).currentValue,'nested projected')
assert.deepEqual(before,{root,first,second,outer,nested})
const official=inspect(officialReceipt,[{graph:officialRoot,detail:null}],officialRoot)
assert(official);assert.deepEqual(find(official,officialKey).currentValue,['\ufeff'])
// Python Unicode strip: FEFF is accepted; Unicode NEL/C0 separator-only
// strings are invalid and must not masquerade as non-empty values.
for(const bad of [['\u0085'],['\u001c'],['\u3000'],[''],['\n']]){
 const badRoot=clone(officialRoot);badRoot.nodes[0].params[officialKey]=bad
 assert.equal(inspect(officialReceipt,[{graph:badRoot,detail:null}],badRoot),null)
}
assert.equal(inspect(nested),null)
for(const patch of [{api:2},{sha256:'2'.repeat(64)},{ref:first.ref},{revision:'stored:'+'2'.repeat(64)},{path:['first']},{inputs:[]},{bindings:[]}]){
 const bad={...outer,...patch}
 assert.equal(inspect(nested,[...layers,{graph:clone(outer.graph),detail:bad}]),null)
}
const changedParent=clone(outer.graph);changedParent.nodes[0].params[keys.directory]='fake'
assert.equal(inspect(nested,[...layers,{graph:changedParent,detail:outer}]),null)
for(const patch of [{sha256:'2'.repeat(64)},{revision:'stored:'+'2'.repeat(64)},{ref:outer.ref},{outputs:[]},{inputs:[]},{bindings:[]},{path:['missing']},{path:[]},{api:2},{modules:[]}]){
 assert.equal(inspect({...first,...patch}),null)
}
function withRoot(change,receipt=first){
 const changed=clone(root);change(changed)
 return inspect(receipt,[{graph:changed,detail:null}],changed)
}
assert.equal(withRoot(g=>g.composites.push(g.composites[0])),null)
assert.equal(withRoot(g=>g.composites[0].schema=1),null)
assert.equal(withRoot(g=>g.nodes.push(g.nodes[0])),null)
assert.equal(withRoot(g=>delete g.nodes[0].params[keys.zip]),null)
assert.equal(withRoot(g=>g.nodes[0].params[keys.zip]='false'),null)
assert.equal(withRoot(g=>g.nodes[0].params[keys.directory]='foo\nbar'),null)
// Matched raw + detail fields alone cannot legitimize impossible Registry
// bindings: refuse missing formal coverage, wrong field kind or duplicates.
const invalid=clone(root),invalidReceipt=clone(first)
const invalidRaw=invalid.composites[0],index=invalidRaw.bindings.findIndex(b=>b.parameter===keys.zip)
invalidRaw.bindings.splice(index,1);invalidReceipt.bindings=clone(invalidRaw.bindings)
assert.equal(inspect(invalidReceipt,[{graph:invalid,detail:null}],invalid),null)
const wrongKind=clone(first)
const zipBinding=wrongKind.bindings.find(b=>b.parameter===keys.zip)
const step=wrongKind.graph.nodes.find(n=>n.id===zipBinding.step_id)
wrongKind.modules.find(m=>m.ref===step.ref).parameters.find(p=>p.key===zipBinding.field).kind='string'
assert.equal(inspect(wrongKind),null)
const badDep=clone(root),outerRaw=badDep.composites.find(m=>m.module_id+'@'+m.version===outer.ref)
outerRaw.dependencies[0].sha256='0'.repeat(64)
assert.equal(inspect(nested,[{graph:badDep,detail:null},nestedLayers[1]],badDep),null)
console.log('Composite definition real Registry + inspect projection: exact typed values including U+FEFF, 20-target fanout, sibling/nested owner, full ancestry + binding coverage gates.')
