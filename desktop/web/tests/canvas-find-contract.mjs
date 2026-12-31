import assert from 'node:assert/strict'
import {indexCanvasNodes,findCanvasNodes,isCanvasFindKey} from '../src/canvasFind.js'
const nodes=[{id:'Scene1',ref:'scene',params:{secret:'NEVER_SEARCH'},get x(){throw Error('position read')}},{id:'Scene10',ref:'scene'},{id:'frames',ref:'time'}]
const specs={scene:{label:'打开源场景',category:'上下文'},time:{label:'时间范围',category:'上下文'}}
let calls=0
const rows=indexCanvasNodes(nodes,ref=>{calls++;return specs[ref]},[{title:'动画 交付',nodeIds:['Scene10','frames']},{title:'审核',nodeIds:['frames']}])
const found=q=>findCanvasNodes(rows,q).map(r=>r.id)
assert.deepEqual(found(''),nodes.map(n=>n.id));assert.deepEqual(found('ＳＣＥＮＥ１'),['Scene1','Scene10']);assert.deepEqual(found('打开源场景'),['Scene1','Scene10']);assert.deepEqual(found('场景 动画'),['Scene10']);assert.deepEqual(found('审核 时间'),['frames']);assert.deepEqual(found('NEVER_SEARCH'),[]);assert.deepEqual(found('上下文'),['Scene1','Scene10','frames'])
assert.equal(calls,3);assert(Object.isFrozen(rows));assert(Object.isFrozen(rows[0]));assert(Object.isFrozen(rows[1].groupNames));assert(!Object.hasOwn(rows[0],'params'))
const thousand=indexCanvasNodes(Array.from({length:1000},(_,i)=>({id:'N'+i,ref:i%2?'scene':'time'})),ref=>specs[ref],[])
for(let i=0;i<1000;i++)assert.equal(findCanvasNodes(thousand,'ｎ'+i)[0].id,'N'+i)
const viewport={contains:n=>n===article},article={matches:s=>s==='article[data-node-id]'},port={matches:()=>false},e={isTrusted:true,target:viewport,ctrlKey:true,key:'f'}
assert(isCanvasFindKey(e,viewport,viewport));assert(isCanvasFindKey({...e,target:article,ctrlKey:false,metaKey:true},viewport,article))
for(const extra of [{isTrusted:false},{defaultPrevented:true},{isComposing:true},{keyCode:229},{altKey:true},{shiftKey:true},{ctrlKey:false},{key:'c'},{target:article}])assert(!isCanvasFindKey({...e,...extra},viewport,viewport))
assert(!isCanvasFindKey({...e,target:port},viewport,port))
console.log('canvas find metadata-only indexing, NFKC/multiterm/ranking, 1000-node extension and focused trusted key contract passed')
