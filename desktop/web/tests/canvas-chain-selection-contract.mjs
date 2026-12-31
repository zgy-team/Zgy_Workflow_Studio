import assert from 'node:assert/strict'
import {ref} from 'vue'
import {canvasChainSelections,canvasChainMenuItems,resolveCanvasChainSelection} from '../src/canvasChainSelection.js'
import {useCanvasSelection} from '../src/useCanvasSelection.js'
const frozen=(ids,edges)=>Object.freeze({
 nodes:Object.freeze(ids.map(id=>Object.freeze({id,get x(){throw Error('chain read coordinate')},get y(){throw Error('chain read coordinate')}}))),
 edges:Object.freeze(edges.map(([source,target])=>Object.freeze({source,target}))),
 get composites(){throw Error('chain must not traverse nested graph')}
})
// Fork, join, parallel typed edges, disconnected component/cycle.
const graph=frozen(['a','b','c','d','e','f','x','y'],[
 ['a','b'],['a','c'],['b','d'],['c','d'],['b','d'],['d','e'],['e','f'],['x','y'],['y','x']
])
assert.deepEqual(canvasChainSelections(graph,['d']),{upstream:['d','b','c','a'],downstream:['d','e','f']})
assert.deepEqual(canvasChainSelections(graph,['b','e']),{upstream:['b','e','a','d','c'],downstream:['b','e','d','f']})
assert.deepEqual(canvasChainSelections(graph,['c','b','c']),{upstream:['c','b','a'],downstream:['c','b','d','e','f']})
assert.deepEqual(canvasChainSelections(graph,['x']),{upstream:['x','y'],downstream:['x','y']})
assert.deepEqual(canvasChainSelections(frozen(['root','only'],[['root','root']]),['root']),{upstream:['root'],downstream:['root']})
// Seeds already cover a complete direction: disable no-op selection. A root
// can expand only downstream, a sink only upstream, and isolated both off.
const disabled=(g,ids)=>canvasChainMenuItems(g,ids).map(row=>[row.id,row.disabled])
const expected=(up,down)=>[['select-upstream',up],['select-downstream',down]]
assert.deepEqual(disabled(graph,['a']),expected(true,false))
assert.deepEqual(disabled(graph,['f']),expected(false,true))
assert.deepEqual(disabled(graph,['x','y']),expected(true,true))
assert.deepEqual(disabled(frozen(['alone'],[]),['alone']),expected(true,true))
assert.deepEqual(canvasChainMenuItems(graph,['d']).map(row=>row.label),['选择上游链','选择下游链'])
assert.deepEqual(resolveCanvasChainSelection(graph,['d'],'select-upstream'),['d','b','c','a'])
assert.deepEqual(resolveCanvasChainSelection(graph,['d'],'select-downstream'),['d','e','f'])
assert.equal(resolveCanvasChainSelection(graph,['a'],'select-upstream'),null)
assert.equal(resolveCanvasChainSelection(graph,['a'],'delete'),null)
// Fresh activation uses the current edge set, not a previously resolved row.
assert.equal(resolveCanvasChainSelection(frozen(['a','b'],[]),['a'],'select-downstream'),null)
for(const [bad,seeds] of [[null,['a']],[graph,[]],[graph,['missing']],[graph,null],[graph,123],
 [frozen(['a','a'],[]),['a']],[frozen(['a'],[['a','foreign']]),['a']],
 [frozen(['a'],[['foreign','a']]),['a']],[frozen(Array.from({length:129},(_,i)=>String(i)),[]),['0']],
 [frozen(['a','b'],Array.from({length:1025},()=>['a','b'])),['a']]]){
 assert.equal(canvasChainSelections(bad,seeds),null)
 assert.deepEqual(disabled(bad,seeds),expected(true,true))
 assert.equal(resolveCanvasChainSelection(bad,seeds,'select-upstream'),null)
}
// Largest valid graph: iterative bounded walk; no recursive overflow or
// duplicates on a closed cycle. Also ensure all multi-seed closures stay <=128.
const largest=Array.from({length:128},(_,i)=>'n'+i)
const cycle=frozen(largest,largest.map((id,i)=>[id,largest[(i+1)%128]]))
for(const seeds of [['n0'],['n1','n63','n127'],largest]){
 const both=canvasChainSelections(cycle,seeds)
 assert.equal(both.upstream.length,128);assert.equal(new Set(both.upstream).size,128)
 assert.equal(both.downstream.length,128);assert.equal(new Set(both.downstream).size,128)
 assert.deepEqual(both.upstream.slice(0,seeds.length),seeds);assert.deepEqual(both.downstream.slice(0,seeds.length),seeds)
}
// Actual selection controller's existing set operation retains focus on the
// invoked menu anchor, doesn't alter graph or camera and invokes no write.
const model=ref({nodes:['a','b','c','d'].map(id=>({id,x:0,y:0})),edges:[{source:'a',target:'b'},{source:'b',target:'d'},{source:'c',target:'d'}]})
const selected=ref(''),canEdit=ref(true),zoom=ref(.75),viewport=ref({}),workspace=ref({}),notice=ref(''),commits=[]
const actor=useCanvasSelection({graph:model,selected,viewport,workspace,zoom,edges:ref([]),editable:()=>canEdit.value,
 preview:()=>false,commit:ops=>{commits.push(ops)},measure:()=>{},notice})
actor.set(['b','d'],'d')
const source=JSON.stringify(model.value),picked=resolveCanvasChainSelection(model.value,actor.ids.value,'select-upstream')
actor.set(picked,'d')
assert.deepEqual(actor.ids.value,['b','d','a','c']);assert.equal(selected.value,'d')
assert.equal(JSON.stringify(model.value),source);assert.equal(zoom.value,.75);assert.deepEqual(commits,[])
const sparse=Array(2);sparse[0]='a'
assert.equal(canvasChainSelections(model.value,sparse),null)
assert.ok(canvasChainMenuItems(model.value,sparse).every(x=>x.disabled))
console.log('PASS: bounded current-layer directional closure, multi-seed/cycles/forks/joins, disabled and recheck, local selection focus/no writes.')
