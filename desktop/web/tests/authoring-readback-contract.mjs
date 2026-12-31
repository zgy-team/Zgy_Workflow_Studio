import assert from 'node:assert/strict'
import {validAuthoringReadback} from '../src/authoringReadback.js'
const rev='stored:'+'1'.repeat(64),digest='2'.repeat(64)
const port={name:'scene',artifact:'Scene',required:true}
const hostParam={key:'host',kind:'host',label:'Host',default:'maya',description:'',parameterize:false}
const source={ref:'builtin.source@1.0.0',label:'Source',description:'',category:'Context',inputs:[],outputs:[port],parameters:[hostParam],composite:false}
const target={...source,ref:'builtin.target@1.0.0',label:'Target',inputs:[port],outputs:[]}
const graph={schema:2,name:'fixture',nodes:[
 {id:'a',ref:source.ref,params:{host:'maya'},x:0,y:0},{id:'b',ref:target.ref,params:{host:'maya'},x:300,y:50}],
 edges:[{source:'a',output:'scene',target:'b',input:'scene'}],composites:[]}
const layout={groups:[{id:'g',title:'Group',nodeIds:['a','b']}],notes:[{id:'n',text:'Note',x:600,y:50}]}
const state={api:1,host:'maya',revision:rev,graph,layout,canUndo:true,canRedo:false,modules:[source,target],embedded:[],moduleLibraryConfigured:true}
assert.equal(validAuthoringReadback(state,'maya'),true)
assert.equal(validAuthoringReadback(state,'blender'),false)
assert.equal(validAuthoringReadback({...state,revision:'new:'+'1'.repeat(64),canUndo:false},'maya'),true)
assert.equal(validAuthoringReadback({...state,revision:'new:'+'1'.repeat(64)},'maya'),false)
assert.equal(validAuthoringReadback({...state,graph:{schema:2,name:'empty',nodes:[],edges:[],composites:[]},layout:{groups:[],notes:[]},modules:[]},'maya'),true)
const mutate=fn=>{const v=structuredClone(state);fn(v);return v}
for(const bad of [
 {...state,api:2},{...state,host:'blender'},{...state,revision:'not-a-revision'},{...state,canUndo:null},{...state,canRedo:0},
 {...state,moduleLibraryConfigured:'true'},{...state,workspace:'maya-other'}, {...state,graph:null},{...state,layout:null},
 {...state,modules:[]},{...state,embedded:[{}]},
 mutate(s=>s.graph.nodes[0].params={}),mutate(s=>s.graph.nodes[0].params.host=17),mutate(s=>s.graph.nodes[0].x=100001),
 mutate(s=>s.graph.nodes[1].id='a'),mutate(s=>s.graph.edges[0].target='missing'),mutate(s=>s.graph.edges[0].output='other'),
 mutate(s=>s.graph.edges.push({...s.graph.edges[0]})),mutate(s=>s.layout.groups[0].nodeIds=['missing']),
 mutate(s=>s.layout.groups[0].nodeIds=['a','a']),mutate(s=>s.layout.notes[0].id='g'),mutate(s=>s.layout.notes[0].x=NaN),
 mutate(s=>s.modules[0].outputs[0].artifact='unknown'),mutate(s=>s.modules[0].parameters[0].kind='script'),
 mutate(s=>s.modules[0].parameters[0].default={}),mutate(s=>s.modules.push(s.modules[0]))
])assert.equal(validAuthoringReadback(bad,'maya'),false,JSON.stringify(bad))
const manifest={schema:2,module_id:'sample.workflow',version:'1.0.0',name:'Composite',description:'',author:'test',visibility:'private',
 capabilities:[],dependencies:[{ref:source.ref,sha256:digest}],parameters:[hostParam],
 bindings:[{parameter:'host',step_id:'a',field:'host'}],steps:[{id:'a',ref:source.ref,params:{host:'maya'}}],sha256:digest,
 edges:[],inputs:[],outputs:[{...port,source:['a','scene']}],license:'UNLICENSED'}
const composite={...source,ref:'sample.workflow@1.0.0',label:manifest.name,description:manifest.description,category:'组合',composite:true}
const embedded={ref:composite.ref,sha256:digest,label:manifest.name,category:'组合',dcc:'Maya',inputs:[],outputs:[port],canSave:true}
const withComposite={...state,graph:{...graph,nodes:[{...graph.nodes[0],ref:composite.ref},graph.nodes[1]],composites:[manifest]},
 modules:[composite,target],embedded:[embedded]}
assert.equal(validAuthoringReadback(withComposite,'maya'),true)
assert.equal(validAuthoringReadback({...withComposite,embedded:[{...embedded,sha256:'3'.repeat(64)}]},'maya'),false)
assert.equal(validAuthoringReadback({...withComposite,embedded:[{...embedded,canSave:false}]},'maya'),false)
assert.equal(validAuthoringReadback({...withComposite,graph:{...withComposite.graph,composites:[{...manifest,steps:[]}] }},'maya'),false)
console.log('PASS: complete explicit authoring readback shape, graph/module/ports/layout/embedded consistency, host and revision.')
