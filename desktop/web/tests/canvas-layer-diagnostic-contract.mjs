// Synthetic CDP event contract. Actual LayerTree sampling is opt-in benchmark.
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import { createLayerDiagnostic, mapSnapshot } from './canvas-layer-diagnostic.mjs'
const snapshot={strings:['ARTICLE','class','zgy-gnode selected','data-node-id','source0','SVG','wires','DIV','workspace'],
  documents:[{nodes:{backendNodeId:[11,12,13],nodeName:[0,5,7],attributes:[[1,2,3,4],[1,6],[1,8]]}}]}
const map=mapSnapshot(snapshot)
assert.equal(map.get(11).category,'node-card');assert.equal(map.get(11).nodeId,'source0')
assert.equal(map.get(12).category,'wire-svg');assert.equal(map.get(13).category,'workspace')
class Cdp extends EventEmitter {
  async send(command,params){
    if(command==='DOMSnapshot.captureSnapshot')return snapshot
    if(command==='LayerTree.compositingReasons'){
      if(params.layerId==='A')return {compositingReasons:['test reason'],compositingReasonIds:['test-id']}
      throw Error('retired')
    }
    assert(['DOM.enable','LayerTree.enable','LayerTree.disable'].includes(command))
  }
}
const cdp=new Cdp(), diagnosis=await createLayerDiagnostic(cdp)
const layer=(id,backend,paintCount)=>({layerId:id,backendNodeId:backend,drawsContent:true,width:20,height:10,paintCount,offsetX:0,offsetY:0})
cdp.emit('LayerTree.layerTreeDidChange',{layers:[layer('A',11,7),layer('W',12,1)]})
await diagnosis.begin('pan')
cdp.emit('LayerTree.layerTreeDidChange',{})
cdp.emit('LayerTree.layerPainted',{layerId:'A',clip:{width:3,height:4}})
cdp.emit('LayerTree.layerPainted',{layerId:'A',clip:{width:3,height:4}})
cdp.emit('LayerTree.layerPainted',{layerId:'unknown',clip:{width:10,height:10}})
cdp.emit('LayerTree.layerTreeDidChange',{layers:[layer('A',11,9),layer('N',null,1)]})
await diagnosis.end('pan')
const report=await diagnosis.stop(), p=report.stages.pan
assert.equal(p.treeEvents,1)
assert.equal(p.paintEvents,3);assert.equal(p.unmappedPaintEventCount,1)
assert.equal(p.categoryAggregates['node-card'].clipAreaSum,24)
assert.equal(p.categoryAggregates['node-card'].knownPaintCountDelta,2)
assert.equal(p.categoryAggregates['wire-svg'].removed,1)
assert.equal(p.categoryAggregates['anonymous-or-unmapped'].created,1)
assert.equal(p.reasonSamples.find(r=>r.id==='N').unavailable,true)
assert.equal(report.diagnosticOnly,true)
console.log('Canvas LayerTree diagnostic contract passed')
