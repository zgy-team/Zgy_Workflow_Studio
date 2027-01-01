// Independent projection contract; no DOM, no mutable graph data writes.
import assert from 'node:assert/strict'
import {wireActivityVisibility,relatedCanvasEdges,exactRenderedWireKeys} from '../src/wireVisibility.js'
const make=(source,output,target,input)=>Object.freeze({key:JSON.stringify([source,output,target,input]),link:Object.freeze({source,output,target,input}),
 get x1(){throw Error('visibility must not subscribe to geometry')}, get y1(){throw Error('visibility must not subscribe to geometry')},
 get x2(){throw Error('visibility must not subscribe to geometry')}, get y2(){throw Error('visibility must not subscribe to geometry')}})
const ab=make('A','scene','B','scene'),bc=make('B','scene','C','scene'),cd=make('C','scene','D','scene'),ax=make('A','scene','X','scene'),yz=make('Y','scene','Z','scene')
const edges=Object.freeze([ab,bc,cd,ax,yz])
assert.strictEqual(relatedCanvasEdges(edges,new Set()),edges)
assert.deepEqual(relatedCanvasEdges(edges,new Set(['A'])),[ab,ax])
assert.deepEqual(relatedCanvasEdges(edges,new Set(['A','C'])),[ab,bc,cd,ax])
assert.deepEqual(relatedCanvasEdges(edges,new Set(['missing'])),[])
assert.deepEqual(relatedCanvasEdges(edges,new Set(['B']),'Y',cd.key),[ab,bc,cd,yz])
const origin=wireActivityVisibility(true,{o:{id:'Y'}},null)
assert.deepEqual(origin,{origin:'Y',edgeKey:'',showAll:false})
assert.deepEqual(relatedCanvasEdges(edges,new Set(['A']),'','',origin),[ab,ax,yz])
const old={kind:'disconnect',...cd.link}
const replacing=wireActivityVisibility(false,null,{type:'replace',ops:[old,{kind:'connect',...ab.link}]})
assert.deepEqual(replacing,{origin:'',edgeKey:cd.key,showAll:false})
assert.deepEqual(relatedCanvasEdges(edges,new Set(['A']),'','',replacing),[ab,cd,ax])
assert.deepEqual(wireActivityVisibility(false,null,{type:'insert',edge:yz.link}),{origin:'',edgeKey:yz.key,showAll:false})
assert.deepEqual(wireActivityVisibility(false,null,{type:'pick',o:{id:'D'}}),{origin:'D',edgeKey:'',showAll:false})
assert.deepEqual(wireActivityVisibility(false,null,null),{origin:'',edgeKey:'',showAll:false})
assert.strictEqual(relatedCanvasEdges(edges,new Set(['A']),'','',wireActivityVisibility(true,null,null)),edges,'malformed active identity must not accidentally hide old edge')
const path=e=>({closest:()=>({getAttribute:name=>e.link[name.replace('data-edge-','')]})})
assert(exactRenderedWireKeys([ab,bc],[path(ab),path(bc)]))
assert(!exactRenderedWireKeys([ab,bc],[path(ab)]))
assert(!exactRenderedWireKeys([ab,bc],[path(ab),path(ab)]))
assert(!exactRenderedWireKeys([ab],[path(cd)]))
assert.deepEqual(edges,[ab,bc,cd,ax,yz])
console.log('PASS wire visual projection exact related edges, original array identity, no geometry subscriptions or topology writes')
