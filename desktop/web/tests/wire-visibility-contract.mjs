import assert from 'node:assert/strict'
import {wireActivityVisibility,relatedCanvasEdges,exactRenderedWireKeys} from '../src/wireVisibility.js'
const edge=(source,output,target,input)=>{const link={source,output,target,input},key=JSON.stringify([source,output,target,input]);return {key,link,get x1(){throw Error('unexpected geometry read')},get y1(){throw Error('unexpected geometry read')},get x2(){throw Error('unexpected geometry read')},get y2(){throw Error('unexpected geometry read')}}}
const ab=edge('a','scene','b','source'),bc=edge('b','file','c','input'),de=edge('d','result','e','input'),ef=edge('e','scene','f','source'),edges=[ab,bc,de,ef]
assert.equal(relatedCanvasEdges(edges,new Set()),edges)
assert.deepEqual(relatedCanvasEdges(edges,new Set(['b'])),[ab,bc]);assert.deepEqual(relatedCanvasEdges(edges,new Set(['a','b'])),[ab,bc]);assert.deepEqual(relatedCanvasEdges(edges,new Set(['a','c'])),[ab,bc])
assert.deepEqual(relatedCanvasEdges(edges,new Set(['b']),'e'),[ab,bc,de,ef]);assert.deepEqual(relatedCanvasEdges(edges,new Set(['b']),'',de.key),[ab,bc,de])
const drag=wireActivityVisibility(true,{o:{id:'e'}},null);assert.deepEqual(drag,{origin:'e',edgeKey:'',showAll:false});assert.deepEqual(relatedCanvasEdges(edges,new Set(['b']),'','',drag),[ab,bc,de,ef])
const insert=wireActivityVisibility(false,null,{type:'insert',edge:ef.link});assert.deepEqual(insert,{origin:'',edgeKey:ef.key,showAll:false});assert.deepEqual(relatedCanvasEdges(edges,new Set(['b']),'','',insert),[ab,bc,ef])
const replace=wireActivityVisibility(false,null,{type:'replace',ops:[{kind:'disconnect',...de.link},{kind:'connect',...ef.link}]});assert.equal(replace.edgeKey,de.key);assert.deepEqual(relatedCanvasEdges(edges,new Set(['b']),'','',replace),[ab,bc,de])
for(const bad of [wireActivityVisibility(true,null,null),wireActivityVisibility(false,null,{type:'replace',ops:[]}),wireActivityVisibility(false,null,{type:'insert'}),wireActivityVisibility(false,null,{type:'pick'})]){assert(bad.showAll);assert.equal(relatedCanvasEdges(edges,new Set(['b']),'','',bad),edges)}
assert.equal(relatedCanvasEdges(edges,new Set(['b']),'','',{edgeKey:'unknown'}),edges)
assert.deepEqual(relatedCanvasEdges(edges,new Set(['b']),'','',wireActivityVisibility(false,null,{type:'palette'})),[ab,bc])
const path=e=>({closest:()=>({getAttribute:k=>e.link[k.slice('data-edge-'.length)]})})
assert(exactRenderedWireKeys([ab,bc],[path(ab),path(bc)]));assert(exactRenderedWireKeys([] ,[]));assert(!exactRenderedWireKeys([ab,bc],[path(ab)]));assert(!exactRenderedWireKeys([ab,bc],[path(ab),path(de)]));assert(!exactRenderedWireKeys([ab,bc],[path(ab),path(ab)]));assert(!exactRenderedWireKeys([ab,ab],[path(ab)]))
console.log('wire visibility contract OK: exact stable subset, active old edge, conservative all fallback, native key membership')
