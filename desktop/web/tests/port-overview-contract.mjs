import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildPortOverview} from '../src/portOverview.js'
const snapshot=JSON.parse(readFileSync(new URL('../src/snapshot.json',import.meta.url),'utf8'))
const noGeometry={get x(){throw Error('geometry read')},get y(){throw Error('geometry read')},get params(){throw Error('params read')}}
for(const official of snapshot.modules){
 const spec={ref:official.ref,inputs:official.inputs,outputs:official.outputs,composite:false}
 const graph={nodes:[Object.defineProperties({id:'here',ref:spec.ref},Object.getOwnPropertyDescriptors(noGeometry))],edges:[]}
 const rows=buildPortOverview(graph,'here',spec,official)
 assert(rows&&Object.isFrozen(rows));assert.equal(rows.input.length,spec.inputs.length);assert.equal(rows.output.length,spec.outputs.length)
 for(const [direction,ports] of [['input',spec.inputs],['output',spec.outputs]])for(const [i,row] of rows[direction].entries()){
  assert(Object.isFrozen(row));assert.equal(row.direction,direction);assert.equal(row.name,ports[i].name);assert.equal(row.artifact,ports[i].artifact)
  assert.equal(row.count,0);assert.equal(row.required,direction==='input'?ports[i].required:null)
 }
}
const spec={ref:'example.custom@1',inputs:[{name:'same',artifact:'Scene',required:true},{name:'optional',artifact:'FrameRange',required:false},{name:'u',artifact:'X_Custom'}],
 outputs:[{name:'same',artifact:'Scene',required:true},{name:'very_long_name_'+ 'x'.repeat(120),artifact:'X_Custom',required:false}]}
const graph={nodes:['here','up',...Array.from({length:150},(_,i)=>'down'+i)].map(id=>({id,ref:id==='here'?spec.ref:'other'})),edges:[
 {source:'up',output:'scene',target:'here',input:'same'},
 ...Array.from({length:150},(_,i)=>({source:'here',output:'same',target:'down'+i,input:'scene'}))
]}
const rows=buildPortOverview(graph,'here',spec)
assert.equal(rows.input[0].count,1);assert.equal(rows.output[0].count,150);assert.equal(rows.input[0].label,'same');assert.equal(rows.input[0].artifactLabel,'场景')
assert.equal(rows.input[1].required,false);assert.equal(rows.input[2].required,null);assert.equal(rows.input[2].artifactLabel,'X_Custom')
assert.equal(rows.output[0].required,null);assert.equal(rows.output[1].count,0)
assert.equal(rows.output[1].label,spec.outputs[1].name)
assert.equal(buildPortOverview({...graph,edges:[...graph.edges,graph.edges[0]]},'here',spec),null)
assert.equal(buildPortOverview({...graph,edges:[...graph.edges,{source:'up',output:'unknown',target:'here',input:'same'}]},'here',spec),null)
assert.equal(buildPortOverview({...graph,edges:[{source:'here',output:'missing',target:'up',input:'scene'}]},'here',spec),null)
assert.equal(buildPortOverview(graph,'here',{...spec,inputs:[...spec.inputs,spec.inputs[0]]}),null)
assert.equal(buildPortOverview(graph,'not-here',spec),null)
const official=snapshot.modules.find(m=>m.inputs.some(p=>p.name==='destination'&&p.artifact==='OutputLocation'))
const fixed=buildPortOverview({nodes:[{id:'node',ref:official.ref}],edges:[]},'node',official,official)
assert.equal(fixed.input.find(p=>p.name==='destination').label,'输出位置')
const changed={...official,inputs:official.inputs.map(p=>({...p,required:!p.required}))}
const notExact=buildPortOverview({nodes:[{id:'node',ref:official.ref}],edges:[]},'node',changed,official)
assert.equal(notExact.input.find(p=>p.name==='destination').label,'destination')
console.log('port overview contract PASS (all '+snapshot.modules.length+' builtin definitions, exact counts, unknown type/name, invalid metadata; no geometry/params)')
