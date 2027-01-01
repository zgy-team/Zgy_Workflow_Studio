import assert from 'node:assert/strict'
import {captureCompositeInspection,sameCompositeInspection,validCompositeInspection} from '../src/compositeInspection.js'
const clone=v=>JSON.parse(JSON.stringify(v)),rev='stored:'+'a'.repeat(64)
const f=(key='frames')=>({key,kind:'frames',label:'帧范围',default:null,description:'',parameterize:true})
const port=(name='frame')=>({name,artifact:'FrameRange',required:true})
const leafRef='builtin.fixture.frames@1.0.0',leaf={ref:leafRef,label:'时间范围',category:'上下文',description:'',inputs:[],outputs:[port()],parameters:[f()],composite:false}
const catalog=new Map([[leafRef,{...leaf,pinSha256:'a'.repeat(64),visible:true,enabled:true,hosts:['maya']} ]])
const inner={schema:2,module_id:'local.inner',version:'1.0.0',sha256:'b'.repeat(64),name:'内层',description:'',parameters:[f('range')],
 steps:[{id:'n1',ref:leafRef,params:{frames:null}}],bindings:[{parameter:'range',step_id:'n1',field:'frames'}],edges:[],inputs:[],
 outputs:[{...port('out'),source:['n1','frame']}]}
const innerRef='local.inner@1.0.0'
const outer={schema:2,module_id:'local.outer',version:'1.0.0',sha256:'c'.repeat(64),name:'外层',description:'',parameters:[f('outer_range')],
 steps:[{id:'n1',ref:innerRef,params:{range:null}}],bindings:[{parameter:'outer_range',step_id:'n1',field:'range'}],edges:[],inputs:[],
 outputs:[{...port('out'),source:['n1','out']}]}
const outerRef='local.outer@1.0.0'
const node={id:'a',ref:outerRef,params:{outer_range:[12,27]},x:0,y:0}
const sibling={id:'b',ref:outerRef,params:{outer_range:[30,40]},x:350,y:0}
const root={schema:2,name:'root',nodes:[node,sibling],edges:[],composites:[inner,outer]}
const drafts={'n1|frames':{kind:'frame-draft',draft:{mode:'custom',start:'99',end:'1',blocked:false}},'x|options':'[invalid-json'}
const state={workspace:'maya-fbx',host:'maya',revision:rev,graph:root,rootGraph:root,rootSpecs:[],detail:null,depth:0,root:{},viewport:{},layout:{groups:[],notes:[]},
 page:'graph',pageEpoch:7,cameraEpoch:3,zoom:1.1,pan:{x:130,y:89},selected:'a',ids:['a'],drafts}
const scope=captureCompositeInspection(node,state,catalog);assert(scope);assert(sameCompositeInspection(scope,state))
const expected={api:1,revision:rev,path:['a'],ref:outerRef,sha256:outer.sha256,graph:{name:outer.name,nodes:[{id:'n1',ref:innerRef,params:{range:[12,27]},x:0,y:0}],edges:[]},
 inputs:outer.inputs,outputs:outer.outputs,bindings:outer.bindings,modules:[{ref:innerRef,label:inner.name,category:'组合',description:'',inputs:[],outputs:[port('out')],parameters:inner.parameters,composite:true}]}
assert(validCompositeInspection(scope,expected));assert.equal(JSON.stringify(scope.expected).includes('invalid-json'),false)
assert.deepEqual(scope.expected.graph.nodes[0].params.range,[12,27])
for(const patch of [{workspace:'maya-abc'},{host:'blender'},{revision:'stored:'+'d'.repeat(64)},{graph:clone(root)},{rootGraph:clone(root)},{rootSpecs:[]},{detail:{}},{depth:1},{root:{}},{viewport:{}},{layout:{}},{page:'updates'},{pageEpoch:8},{cameraEpoch:4},{zoom:1.2},{pan:{...state.pan}},{selected:'b'},{ids:['b']},{ids:['a','b']},{drafts:clone(drafts)}])assert(!sameCompositeInspection(scope,{...state,...patch}),JSON.stringify(patch))
state.pan.x++;assert(!sameCompositeInspection(scope,state));state.pan.x--
drafts['x|options']='{}';assert(!sameCompositeInspection(scope,state));drafts['x|options']='[invalid-json'
assert(sameCompositeInspection(scope,state));assert.equal(captureCompositeInspection({...node},state,catalog),null)
const changed=clone(expected);changed.graph.nodes[0].params.range=[30,40]
for(const bad of [changed,{...expected,path:['b']},{...expected,ref:innerRef},{...expected,sha256:inner.sha256},{...expected,revision:'stored:'+'d'.repeat(64)},{...expected,bindings:[]},{...expected,outputs:[]},{...expected,modules:[]},{...expected,graph:{...expected.graph,edges:[{}]}},{...expected,graph:{...expected.graph,nodes:[{...expected.graph.nodes[0],x:99}]}},{...expected,extra:'unexpected'}])assert(!validCompositeInspection(scope,bad),JSON.stringify(bad))
const childLayer=clone(expected.graph),childDetail=clone(expected)
const childState={...state,graph:childLayer,detail:childDetail,depth:1,ids:['n1'],selected:'n1'}
const sub=captureCompositeInspection(childLayer.nodes[0],childState,catalog);assert(sub)
const innerExpected={api:1,revision:rev,path:['a','n1'],ref:innerRef,sha256:inner.sha256,
 graph:{name:inner.name,nodes:[{id:'n1',ref:leafRef,params:{frames:[12,27]},x:0,y:0}],edges:[]},inputs:inner.inputs,outputs:inner.outputs,bindings:inner.bindings,modules:[leaf]}
assert(validCompositeInspection(sub,innerExpected));assert(sameCompositeInspection(sub,childState));assert(!validCompositeInspection(sub,expected))
assert.deepEqual(drafts['n1|frames'].draft,{mode:'custom',start:'99',end:'1',blocked:false});assert.equal(drafts['x|options'],'[invalid-json')
assert.equal(captureCompositeInspection(childLayer.nodes[0],{...childState,depth:8},catalog),null)
assert.equal(captureCompositeInspection(node,{...state,rootGraph:clone(root)},catalog),null)
// The expected receipt is isolated from live model mutation, not rebuilt on arrival.
node.params.outer_range=[88,99];assert(!sameCompositeInspection(scope,state));assert(validCompositeInspection(scope,expected))
console.log('Composite inspection exact scope + pinned nested projection, sibling instance, stale route/selection/camera/drafts, immutable expected receipt passed')
